"""Only a small set of animation names travels to the Linux overlay."""

import os
import subprocess
import threading
from pathlib import Path

SPRITES = Path(__file__).resolve().parent / "sprites"
STATES = ("ready", "work", "listen", "approve", "done", "error")
FRAMES = 12


def expression(status):
    if "Listening" in status:
        return "listen"
    if status in ("Done", "Review your transcript"):
        return "done"
    if status == "Waiting for approval":
        return "approve"
    if status in ("Ready", "Stopped", "Dictation cancelled"):
        return "ready"
    if any(word in status for word in ("failed", "unavailable", "Review results", "Check", "No microphone", "Could not")):
        return "error"
    return "work"


def placement(left, top, width, size, position):
    margin = min(14, max(0, (width - size) // 2))
    offsets = ((width - size) // 2, margin, width - size - margin)
    return left + max(0, offsets[position]), top + 6


class LinuxCompanion:
    def __init__(self):
        self.proc = None
        self.last = None

    def set(self, state, compact, position=0, small=True):
        self.close_if_exited()
        if not state or position == 3:
            self.close()
            return
        if not os.getenv("DISPLAY"):
            return
        if state not in STATES or (state, compact, position, small) == self.last:
            return
        try:
            if self.proc is None:
                # Only the non-interactive sprite uses XWayland. Airmate stays on
                # native Wayland and still uses the desktop portals for capture.
                self.proc = subprocess.Popen(
                    ["/usr/bin/python3", str(SPRITES.parent / "linux_overlay.py")],
                    env=dict(os.environ, GDK_BACKEND="x11", NO_AT_BRIDGE="1"),
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                )
            self.proc.stdin.write(f"{state} {int(compact)} {position} {int(small)}\n".encode("ascii"))
            self.proc.stdin.flush()
            self.last = (state, compact, position, small)
        except OSError:
            self.close()

    def close_if_exited(self):
        if self.proc is not None and self.proc.poll() is not None:
            self.close()

    def close(self):
        if self.proc is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            threading.Thread(target=self.proc.wait, daemon=True).start()
            self.proc = None
        self.last = None
