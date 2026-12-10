#!/usr/bin/env python3
"""Music playback controller for Omarchy Gemini Voice (mpv + yt-dlp IPC + MPRIS)."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

MAX_IPC_BYTES = 256 * 1024
ALLOWED_ACTIONS = {"play", "pause", "stop", "resume", "next", "previous", "prev", "status"}
URL_RE = re.compile(r"^https?://", re.IGNORECASE)


def resolve_runtime_dir() -> Path:
    uid = os.getuid()
    cand = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{uid}"))
    try:
        st = cand.lstat()
        if not cand.is_symlink() and cand.is_dir() and st.st_uid == uid and (st.st_mode & 0o077) == 0:
            return cand
    except OSError:
        pass
    fallback = Path.home() / ".cache" / "omarchy-gemini-voice-run"
    fallback.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(fallback, 0o700)
    return fallback


RUNTIME_DIR = resolve_runtime_dir()
SOCK_PATH = RUNTIME_DIR / "omarchy-gemini-music.sock"


def out(payload: dict) -> int:
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload.get("ok") else 1


def is_safe_http_url(url: str) -> bool:
    if not url or any(ord(c) <= 0x20 or ord(c) == 0x7F for c in url):
        return False
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    except ValueError:
        pass
    return True


def playerctl(*args: str) -> subprocess.CompletedProcess[str]:
    if not shutil.which("playerctl"):
        return subprocess.CompletedProcess(["playerctl", *args], 1, "", "playerctl not installed")
    return subprocess.run(
        ["playerctl", *args],
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )


def mpv_ipc(command: list, timeout: float = 1.5) -> dict | None:
    if not SOCK_PATH.exists() or SOCK_PATH.is_symlink():
        return None
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(SOCK_PATH))
        req_id = 1
        s.sendall((json.dumps({"command": command, "request_id": req_id}) + "\n").encode("utf-8"))
        buf = b""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and len(buf) < MAX_IPC_BYTES:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line.decode("utf-8", errors="replace"))
                except json.JSONDecodeError:
                    continue
                if obj.get("request_id") == req_id:
                    return obj
        return None
    except OSError:
        return None
    finally:
        try:
            s.close()
        except OSError:
            pass


def mpv_alive() -> bool:
    resp = mpv_ipc(["get_property", "pid"], timeout=0.6)
    return bool(resp and resp.get("error") == "success")


def ensure_mpv() -> bool:
    if mpv_alive():
        return True
    if not shutil.which("mpv"):
        return False
    if SOCK_PATH.is_symlink():
        return False
    try:
        SOCK_PATH.unlink(missing_ok=True)
    except OSError:
        pass
    old_umask = os.umask(0o077)
    try:
        subprocess.Popen(
            [
                "mpv",
                "--no-config",
                "--load-unsafe-playlists=no",
                "--no-video",
                "--no-terminal",
                "--force-window=no",
                "--idle=yes",
                "--keep-open=no",
                "--ytdl-format=bestaudio/best",
                "--audio-client-name=omarchy-gemini-music",
                f"--input-ipc-server={SOCK_PATH}",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    finally:
        os.umask(old_umask)
    deadline = time.monotonic() + 4.0
    while time.monotonic() < deadline:
        if mpv_alive():
            if not SOCK_PATH.is_symlink():
                try:
                    os.chmod(SOCK_PATH, 0o600)
                except OSError:
                    pass
            return True
        time.sleep(0.1)
    return False


def mpv_state() -> dict | None:
    if not mpv_alive():
        return None
    path_r = mpv_ipc(["get_property", "path"])
    if not path_r or path_r.get("error") != "success" or not path_r.get("data"):
        return {"active": False, "paused": True, "title": "", "count": 0}
    paused_r = mpv_ipc(["get_property", "pause"])
    title_r = mpv_ipc(["get_property", "media-title"])
    count_r = mpv_ipc(["get_property", "playlist-count"])
    pos_r = mpv_ipc(["get_property", "time-pos"])
    return {
        "active": True,
        "paused": bool(paused_r and paused_r.get("data") is True),
        "title": str((title_r or {}).get("data") or ""),
        "count": int((count_r or {}).get("data") or 0),
        "time_pos": (pos_r or {}).get("data"),
    }


def search_youtube(query: str, limit: int = 5) -> list[tuple[str, str, str]]:
    clean = query.strip()[:240]
    if URL_RE.match(clean):
        if not is_safe_http_url(clean):
            raise ValueError("Blocked or invalid URL (only public http/https URLs allowed).")
        return [(clean, clean, "")]
    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp is not installed (install mpv and yt-dlp).")
    proc = subprocess.run(
        [
            "yt-dlp",
            "--no-playlist",
            "--flat-playlist",
            "--no-warnings",
            "--print",
            "%(id)s\t%(title)s\t%(uploader)s",
            "--",
            f"ytsearch{limit}:{clean}",
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    results: list[tuple[str, str, str]] = []
    for raw in proc.stdout.splitlines():
        parts = raw.split("\t")
        vid = parts[0].strip() if parts else ""
        if not vid:
            continue
        if URL_RE.match(vid):
            if not is_safe_http_url(vid):
                continue
            url = vid
        elif re.fullmatch(r"[A-Za-z0-9_-]{6,32}", vid):
            url = f"https://www.youtube.com/watch?v={vid}"
        else:
            continue
        title = parts[1].strip()[:160] if len(parts) > 1 else clean
        uploader = parts[2].strip()[:100] if len(parts) > 2 else ""
        results.append((url, title, uploader))
    return results


def wait_for_mpv_start(timeout: float = 15.0) -> tuple[bool, str]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pos_r = mpv_ipc(["get_property", "time-pos"], timeout=0.6)
        if pos_r and pos_r.get("error") == "success":
            val = pos_r.get("data")
            if isinstance(val, (int, float)) and val >= 0.05:
                title_r = mpv_ipc(["get_property", "media-title"], timeout=0.6)
                return True, str((title_r or {}).get("data") or "")[:160]
        time.sleep(0.2)
    return False, ""


def main() -> int:
    if len(sys.argv) < 2:
        return out({"ok": False, "error": "Usage: omarchy-gemini-music.py <play|pause|stop|resume|next|previous|status> [query]"})

    action = sys.argv[1].strip().lower()
    if action not in ALLOWED_ACTIONS:
        return out({"ok": False, "error": f"Unknown action: {action}"})
    query = " ".join(sys.argv[2:]).strip()[:240]

    if action == "status":
        ms = mpv_state()
        if ms and ms.get("active"):
            return out({
                "ok": True,
                "backend": "mpv",
                "status": "Paused" if ms["paused"] else "Playing",
                "track": ms["title"],
                "queued": ms["count"],
            })
        st = playerctl("status")
        meta = playerctl("metadata", "--format", "{{artist}} - {{title}}")
        return out({
            "ok": True,
            "backend": "mpris",
            "status": st.stdout.strip() or "Stopped",
            "track": meta.stdout.strip()[:160],
        })

    if action in {"pause", "stop"}:
        if mpv_alive():
            if action == "stop":
                mpv_ipc(["stop"])
            else:
                mpv_ipc(["set_property", "pause", True])
        playerctl("-a", "pause")
        return out({"ok": True, "action": action})

    if action in {"resume", "play"} and not query:
        ms = mpv_state()
        if ms and ms.get("active"):
            playerctl("-a", "pause")
            mpv_ipc(["set_property", "pause", False])
            return out({"ok": True, "action": "resume", "backend": "mpv", "track": ms["title"]})
        r = playerctl("play")
        if r.returncode == 0:
            meta = playerctl("metadata", "--format", "{{artist}} - {{title}}")
            return out({"ok": True, "action": "resume", "backend": "mpris", "track": meta.stdout.strip()[:160]})
        return out({"ok": False, "error": "No paused track available to resume."})

    if action in {"next", "previous", "prev"}:
        ms = mpv_state()
        if ms and ms.get("active") and not ms.get("paused"):
            cmd = "playlist-prev" if action in {"previous", "prev"} else "playlist-next"
            res = mpv_ipc([cmd])
            if res and res.get("error") == "success":
                ok, title = wait_for_mpv_start(timeout=10.0)
                return out({"ok": True, "action": action, "backend": "mpv", "track": title, "started": ok})
        pc_action = "previous" if action in {"previous", "prev"} else "next"
        r = playerctl(pc_action)
        if r.returncode == 0:
            time.sleep(0.3)
            meta = playerctl("metadata", "--format", "{{artist}} - {{title}}")
            return out({"ok": True, "action": pc_action, "backend": "mpris", "track": meta.stdout.strip()[:160]})
        return out({"ok": False, "error": "No next/previous track available."})

    if action == "play":
        try:
            tracks = search_youtube(query, limit=5)
        except Exception as exc:
            return out({"ok": False, "error": f"Search failed: {exc}"})
        if not tracks:
            return out({"ok": False, "error": f"No results found for '{query}'."})

        playerctl("-a", "pause")
        if not ensure_mpv():
            return out({"ok": False, "error": "Could not start mpv (install mpv)."})

        first_url, first_title, first_artist = tracks[0]
        mpv_ipc(["set_property", "pause", False])
        load_r = mpv_ipc(["loadfile", first_url, "replace"], timeout=2.0)
        if not load_r or load_r.get("error") != "success":
            return out({"ok": False, "error": "mpv rejected the track."})

        for extra_url, _, _ in tracks[1:]:
            mpv_ipc(["loadfile", extra_url, "append"], timeout=1.0)

        started, actual_title = wait_for_mpv_start(timeout=16.0)
        if not started:
            return out({"ok": False, "error": f"Could not confirm audio start for '{first_title}'.", "url": first_url})

        return out({
            "ok": True,
            "action": "play",
            "backend": "mpv+youtube",
            "track": actual_title or first_title,
            "artist": first_artist,
            "url": first_url,
            "queued": len(tracks),
        })

    return out({"ok": False, "error": f"Unknown action: {action}"})


if __name__ == "__main__":
    raise SystemExit(main())
