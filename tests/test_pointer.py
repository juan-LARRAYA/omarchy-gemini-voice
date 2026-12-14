#!/usr/bin/env python3
"""Runs the pointer helper against a fake compositor; touches no real desktop."""

import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading

HELPER = os.path.join(os.path.dirname(__file__), "..", "bin", "omarchy-gemini-pointer.py")
MANAGER = b"zwlr_virtual_pointer_manager_v1\0"


def serve(server, seen):
    conn, _ = server.accept()
    buffer = b""
    while True:
        chunk = conn.recv(65536)
        if not chunk:
            return
        buffer += chunk
        while len(buffer) >= 8:
            obj, word = struct.unpack_from("<II", buffer)
            size, opcode = word >> 16, word & 0xFFFF
            if len(buffer) < size:
                break
            payload, buffer = buffer[8:size], buffer[size:]
            if obj == 1 and opcode == 1:  # get_registry
                name = MANAGER + b"\0" * (-len(MANAGER) % 4)
                body = struct.pack("<II", 7, len(MANAGER)) + name + struct.pack("<I", 2)
                conn.sendall(struct.pack("<II", 2, (8 + len(body)) << 16) + body)
            elif obj == 1:  # sync: answer the callback
                callback = struct.unpack("<I", payload)[0]
                conn.sendall(struct.pack("<III", callback, 12 << 16, 0))
            elif obj == 5:
                seen.append((opcode, payload))


def run(*args):
    with tempfile.TemporaryDirectory() as tmp:
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(os.path.join(tmp, "wayland-test"))
        server.listen(1)
        seen = []
        thread = threading.Thread(target=serve, args=(server, seen), daemon=True)
        thread.start()
        fake = os.path.join(tmp, "hyprctl")
        with open(fake, "w") as handle:
            handle.write("#!/bin/sh\nexit 0\n")
        os.chmod(fake, 0o755)
        env = dict(os.environ, XDG_RUNTIME_DIR=tmp, WAYLAND_DISPLAY="wayland-test", PATH=tmp + ":" + os.environ["PATH"])
        subprocess.run([sys.executable, "-I", HELPER, *args], env=env, check=True, timeout=20)
        thread.join(5)
        server.close()
        buttons = [struct.unpack("<III", p)[1:] for op, p in seen if op == 2]
        wheel = [struct.unpack("<IIii", p)[1:] for op, p in seen if op == 7]
        return buttons, wheel


assert run("click", "left")[0] == [(0x110, 1), (0x110, 0)]
assert run("click", "left", "2")[0] == [(0x110, 1), (0x110, 0)] * 2
assert run("click", "right")[0] == [(0x111, 1), (0x111, 0)]
assert run("drag", "0", "0", "100", "100")[0] == [(0x110, 1), (0x110, 0)]
assert run("scroll", "down", "2")[1] == [(0, 15 * 256, 1)] * 2
assert run("scroll", "up", "1")[1] == [(0, -15 * 256, -1)]
print("ALL POINTER TESTS PASSED")
