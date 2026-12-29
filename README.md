# Omarchy Gemini Voice

![Omarchy Gemini Voice preview](preview.png)

Real-time **Gemini 4 Live** (`models/gemini-4-live`) voice assistant plugin for **Omarchy (Hyprland + Quickshell)**. An open-source alternative to OpenAI Skydive that runs on Linux, on Hyprland and Omarchy.

Talk to your desktop. It looks at your screen, clicks, switches workspaces, moves windows, plays music and drives your coding agents, all by voice.

> **Bring your own API key:** no credentials are included in this repository. Each user generates their own Gemini API key at [Google AI Studio](https://aistudio.google.com/apikey) and saves it locally (`chmod 600`) with the `set-key` command below.

## Demo

![Gemini Voice demo: switching workspaces, playing music, checking Herdr agents, volume and night light in Spanish, and describing a screenshot](docs/demo.gif)

[Full-resolution video (MP4, 48 s)](docs/demo.mp4) · _Illustrated walkthrough: the desktop is recreated for the video ([source](docs/demo-source.html)); the spoken requests and tool names are the real ones the plugin handles._

## An open-source Skydive for Hyprland and Omarchy

OpenAI Skydive lets ChatGPT see and operate your computer by voice, but it only runs on macOS and Windows. Most open-source clones on Linux need X11 or GNOME. Gemini Voice is built for Hyprland and plugs into the Omarchy bar.

| | OpenAI Skydive | Gemini Voice |
|---|---|---|
| Linux | No | Yes, Hyprland (Omarchy) on Wayland |
| Source | Closed | MIT |
| Voice | Yes | Live, full duplex (Gemini Live), with barge-in |
| Sees the screen | Live video | Screenshots on demand (`grim`) |
| Mouse | Yes | Yes, opt-in and experimental (wlr virtual pointer, no root) |
| Keyboard | Yes | Yes, opt-in (`wtype`) |
| Windows and workspaces | Yes | Native Hyprland calls, no clicking needed |
| Price | ChatGPT Pro or Business Premium | Your own Gemini API key, pay per use |

Not affiliated with OpenAI.

## Features

- **Native Omarchy bar widget** (`BarWidget.qml` + `PopupCard`) with live i18n (`en` / `es`), theme integration, Start/Stop and Mute/Unmute controls, and live transcript display.
- **Clean PipeWire audio** — uses native independent PipeWire mic and speaker clocks (avoiding USB-mic/HDMI clock-slaving XRUNs), an 85 Hz DC-blocking high-pass filter on capture, contiguous 24 kHz playback (`--latency 180ms`), and a digital echo gate with barge-in and stop words.
- **Hyprland (Omarchy Lua) control** — switch/move local workspaces `1..10`, list/focus/close/fullscreen/float windows, launch installed GUI apps, open public `http(s)` URLs, capture live screenshots (`grim`), clipboard, volume, mute, brightness, night light, themes, and screen lock.
- **Direct music playback** — search & play music via `yt-dlp` + headless `mpv` IPC (with playlist queue and `playerctl` MPRIS fallback).
- **Herdr integration** — list open agent chats and live statuses (`working`/`idle`/`done`/`blocked`), read recent terminal output, prompt existing agents, launch new agents (`agy`, `claude`, `codex`, `opencode`, etc.), focus, rename, send keys (`ctrl+c`), or close tabs.
- **Mouse control (opt-in, experimental)** — it often misses small targets such as list rows by one line, so check what it clicked. With `allowMouse`, the assistant takes a screenshot and clicks, double-clicks, right-clicks, scrolls or drags where you ask. It uses the wlr virtual pointer protocol, with no daemon or root. The assistant acts on what it sees on screen, so leave it off if untrusted content is often visible.
- **Opt-in power tools** — optionally enable bash execution (`allowShell`), Wayland keyboard injection (`allowKeyboard`), and a sandboxed Codex background worker (`allowWorker`).

## Install

```bash
omarchy plugin add https://github.com/juan-LARRAYA/omarchy-gemini-voice.git --enable
omarchy bar put juanlarraya.gemini-voice --section centerBegin
```

The plugin has no installer and never edits your Hyprland or shell configuration. Everything it writes stays in `~/.config/omarchy-gemini-voice/` (directory `700`, files `600`).

1. Save your Gemini API key (input hidden; `GEMINI_API_KEY` in the environment also works):

   ```bash
   node ~/.config/omarchy/plugins/juanlarraya.gemini-voice/bin/omarchy-gemini-voice.mjs set-key
   ```

2. Check dependencies and the key:

   ```bash
   node ~/.config/omarchy/plugins/juanlarraya.gemini-voice/bin/omarchy-gemini-voice.mjs doctor
   ```

3. Optional hotkey: add this line yourself to `~/.config/hypr/bindings.lua`, then run `hyprctl reload`:

   ```lua
   o.bind("SUPER + SHIFT + V", "Gemini Voice", "node $HOME/.config/omarchy/plugins/juanlarraya.gemini-voice/bin/omarchy-gemini-voice.mjs toggle")
   ```

   Without it, click the bar icon to start and stop.

4. Optional settings and tools (opt-in tools off by default; Herdr, screenshots and clipboard on by default):

   ```bash
   ENGINE=~/.config/omarchy/plugins/juanlarraya.gemini-voice/bin/omarchy-gemini-voice.mjs
   node $ENGINE config language es
   node $ENGINE config allowShell true         # also: allowWorker, allowKeyboard, allowMouse
   node $ENGINE config allowScreenshots false  # also: allowClipboard, allowHerdr (disabling screenshots also disables mouse)
   node $ENGINE config                         # print the effective configuration
   ```

### Dependencies

- **Required:** `node` (22+), `pipewire` (`pw-record`, `pw-play`), `hyprctl` (Omarchy Hyprland)
- **Optional (for extra tools):** `mpv`, `yt-dlp`, `playerctl`, `grim`, `ffmpeg`, `wtype`, `wl-clipboard`, `herdr`, `codex`

## Uninstall

```bash
node ~/.config/omarchy/plugins/juanlarraya.gemini-voice/bin/omarchy-gemini-voice.mjs stop
omarchy plugin remove juanlarraya.gemini-voice --yes
```

If you added the hotkey, delete that `Gemini Voice` line from `~/.config/hypr/bindings.lua` and run `hyprctl reload`. To also delete your API key and settings:

```bash
rm -rf ~/.config/omarchy-gemini-voice
```

## Configuration (`~/.config/omarchy-gemini-voice/config.json`)

```json
{
  "language": "auto",
  "voiceName": "Aoede",
  "model": "models/gemini-4-live",
  "defaultAgent": "agy",
  "allowHerdr": true,
  "allowScreenshots": true,
  "allowClipboard": true,
  "allowShell": false,
  "allowWorker": false,
  "allowKeyboard": false,
  "allowMouse": false,
  "allowLocalUrls": false,
  "workerUnsafeBypassSandbox": false,
  "logTranscripts": false
}
```

- **API key:** stored at `~/.config/omarchy-gemini-voice/gemini-key` (`chmod 600`) or `GEMINI_API_KEY` env var.
- **Language:** `"auto"` (matches your spoken language), `"es"`, or `"en"`.
- **Safe defaults:** `allowShell`, `allowWorker`, `allowKeyboard`, `allowLocalUrls`, `workerUnsafeBypassSandbox`, and `logTranscripts` are all **off by default**.

## Usage

- **Toggle:** `Super+Shift+V` or left-click the mic icon in the bar.
- **Details / Mute:** right-click the bar icon to open the card (transcript, active tool, Start/Stop, Mute/Unmute).
- **CLI:**
  ```bash
  node ~/.config/omarchy/plugins/juanlarraya.gemini-voice/bin/omarchy-gemini-voice.mjs toggle|start|stop|mute|status
  ```

## Privacy & Security

- **Cloud streaming:** while active, live microphone audio (16 kHz PCM) and on-demand screenshots (`take_screenshot`) are streamed over TLS (`wss://`) to Google's Gemini Live API (`generativelanguage.googleapis.com`). Set `allowScreenshots: false` or `allowClipboard: false` in `config.json` (or via `config`) to disable screenshots or clipboard access completely (disabling `allowScreenshots` also disables mouse control). Transcripts are cleared from runtime state on stop and are not written to log files unless `logTranscripts: true` is explicitly set.
- **Credential isolation:** API keys are stored locally (`0600`), removed from child process environments (`safeChildEnv`), and redacted from logs and uncaught error handlers.
- **Safe defaults & containment:** `launch_app` only launches installed GUI desktop applications (never CLI interpreters or arbitrary arguments). `allowShell`, `allowKeyboard`, and `allowWorker` are disabled by default; when `allowWorker` is enabled, Codex runs sandboxed (`--full-auto`) unless `workerUnsafeBypassSandbox: true` is explicitly configured. Note that `control_herdr` can interact with open coding agents in Herdr.
- **Injection & SSRF defenses:** strict validation on Hyprland hex addresses, Herdr IDs, theme names, `yt-dlp` arguments (`--`), and public-only `http(s)` URLs (blocking `file://`, `javascript:`, loopback, and private/link-local IPs). All tool outputs are wrapped with per-call random nonces as untrusted data.
- **Runtime files:** state, PID, lockfile, log, and `mpv` IPC socket live inside private `0700` `$XDG_RUNTIME_DIR` with `0600` permissions and `O_NOFOLLOW`.

## Tests

```bash
node tests/test.mjs
```

## Contributing

Contributions are welcome — bug reports, new voice tools, translations and fixes. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the dev setup, project layout and how to add a tool, then [open an issue](https://github.com/juan-LARRAYA/omarchy-gemini-voice/issues/new/choose) or a pull request. Security problems go through [SECURITY.md](SECURITY.md). Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

MIT
