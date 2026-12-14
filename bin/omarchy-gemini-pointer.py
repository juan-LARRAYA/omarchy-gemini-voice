#!/usr/bin/env python3
"""Mouse buttons and wheel through the wlr virtual pointer protocol.

The caller positions the cursor with Hyprland; this only presses, releases and
scrolls where the cursor already is. No daemon, no root, no dependencies.

usage: omarchy-gemini-pointer.py click left|right|middle [count]
       omarchy-gemini-pointer.py down|up left|right|middle
       omarchy-gemini-pointer.py scroll up|down|left|right [steps]
       omarchy-gemini-pointer.py drag x1 y1 x2 y2    (cursor already at x1 y1)
"""

import os
import socket
import struct
import subprocess
import sys
import time

BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112}
MANAGER = "zwlr_virtual_pointer_manager_v1"


def message(obj, opcode, payload=b""):
    return struct.pack("<II", obj, (8 + len(payload)) << 16 | opcode) + payload


def string(text):
    data = text.encode() + b"\0"
    return struct.pack("<I", len(data)) + data + b"\0" * (-len(data) % 4)


class Pointer:
    def __init__(self):
        display = os.environ.get("WAYLAND_DISPLAY", "wayland-1")
        path = display if display.startswith("/") else os.path.join(os.environ["XDG_RUNTIME_DIR"], display)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect(path)
        self.buffer = b""
        # ids: 1 display, 2 registry, 3 sync, 4 manager, 5 pointer, 6 sync
        self.send(message(1, 1, struct.pack("<I", 2)) + message(1, 0, struct.pack("<I", 3)))
        name = self.find_manager()
        self.send(
            message(2, 0, struct.pack("<I", name) + string(MANAGER) + struct.pack("<II", 1, 4))
            + message(4, 0, struct.pack("<II", 0, 5))
        )
        self.sync(6)

    def send(self, data):
        self.sock.sendall(data)

    def events(self):
        while True:
            while len(self.buffer) >= 8:
                obj, word = struct.unpack_from("<II", self.buffer)
                size = word >> 16
                if len(self.buffer) < size:
                    break
                payload, self.buffer = self.buffer[8:size], self.buffer[size:]
                if obj == 1 and word & 0xFFFF == 0:
                    raise RuntimeError("Wayland protocol error")
                yield obj, word & 0xFFFF, payload
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("Wayland connection closed")
            self.buffer += chunk

    def find_manager(self):
        found = None
        for obj, opcode, payload in self.events():
            if obj == 2 and opcode == 0:
                name, length = struct.unpack_from("<II", payload)
                if payload[8 : 8 + length - 1].decode() == MANAGER:
                    found = name
            elif obj == 3:
                break
        if found is None:
            raise RuntimeError("Compositor has no virtual pointer support")
        return found

    def sync(self, new_id):
        self.send(message(1, 0, struct.pack("<I", new_id)))
        for obj, _opcode, _payload in self.events():
            if obj == new_id:
                return

    @staticmethod
    def now():
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def frame(self, data):
        self.send(data + message(5, 4))
        time.sleep(0.02)

    def nudge(self):
        """Tell the window under a warped cursor that the pointer is there."""
        self.frame(message(5, 0, struct.pack("<Iii", self.now(), 256, 0)))
        self.frame(message(5, 0, struct.pack("<Iii", self.now(), -256, 0)))

    def button(self, name, pressed):
        self.frame(message(5, 2, struct.pack("<III", self.now(), BUTTONS[name], int(pressed))))

    def scroll(self, direction, steps):
        axis = 0 if direction in ("up", "down") else 1
        sign = -1 if direction in ("up", "left") else 1
        for _ in range(steps):
            self.send(message(5, 5, struct.pack("<I", 0)))  # axis source: wheel
            self.frame(message(5, 7, struct.pack("<IIii", self.now(), axis, sign * 15 * 256, sign)))

    def close(self):
        self.send(message(5, 8))
        self.sync(7)
        self.sock.close()


def warp(x, y):
    subprocess.run(
        ["hyprctl", "eval", f"hl.dispatch(hl.dsp.cursor.move({{ x = {int(x)}, y = {int(y)} }}))"],
        check=True,
        stdout=subprocess.DEVNULL,
        timeout=3,
    )


def main(argv):
    action = argv[0]
    pointer = Pointer()
    pointer.nudge()
    try:
        if action == "click":
            for _ in range(int(argv[2]) if len(argv) > 2 else 1):
                pointer.button(argv[1], True)
                pointer.button(argv[1], False)
        elif action in ("down", "up"):
            pointer.button(argv[1], action == "down")
        elif action == "scroll":
            pointer.scroll(argv[1], int(argv[2]) if len(argv) > 2 else 3)
        elif action == "drag":
            x1, y1, x2, y2 = (int(v) for v in argv[1:5])
            pointer.button("left", True)
            try:
                for step in range(1, 13):
                    warp(x1 + (x2 - x1) * step / 12, y1 + (y2 - y1) * step / 12)
                    pointer.nudge()
            finally:
                pointer.button("left", False)
        else:
            raise SystemExit(f"unknown action: {action}")
    finally:
        pointer.close()


if __name__ == "__main__":
    main(sys.argv[1:])
