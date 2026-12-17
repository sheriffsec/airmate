"""Top-center companion for the Windows Tk window, independent of minimization."""

import ctypes
import os
import sys
import tkinter as tk
from ctypes import wintypes

from PIL import Image, ImageTk
from companion import FRAMES, SPRITES, STATES


class Overlay:
    def __init__(self, root):
        self.root = root
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.title("Airmate companion")
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.background = "#ff00ff"
        self.label = tk.Label(self.window, bg=self.background, bd=0, highlightthickness=0, takefocus=0)
        self.label.pack()
        self.timer = None
        self.state = None
        self.size = 76
        if os.name == "nt":
            self.window.attributes("-transparentcolor", self.background)
            self.window.update_idletasks()
            api = ctypes.windll.user32
            api.GetParent.restype = wintypes.HWND
            api.GetParent.argtypes = [wintypes.HWND]
            self.hwnd = api.GetParent(self.window.winfo_id()) or self.window.winfo_id()
            api.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            api.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
            style = api.GetWindowLongW(self.hwnd, -20)
            # WS_EX_NOACTIVATE, TOOLWINDOW, LAYERED and TRANSPARENT
            api.SetWindowLongW(self.hwnd, -20, style | 0x080800A0)
            if hasattr(api, "GetDpiForWindow"):
                self.size = round(76 * (api.GetDpiForWindow(wintypes.HWND(self.hwnd)) or 96) / 96)

    def place(self):
        x, top = (self.root.winfo_screenwidth() - self.size) // 2, 4
        if os.name == "nt":
            area = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0):
                x, top = (area.left + area.right - self.size) // 2, area.top + 4
        self.window.geometry(f"{self.size}x{self.size}+{x}+{top}")

    def set(self, state, compact):
        if self.state == (state, compact):
            return
        self.state = (state, compact)
        if self.timer:
            self.window.after_cancel(self.timer)
            self.timer = None
        if state not in STATES:
            self.window.withdraw()
            return
        self.images = []
        for i in range(FRAMES):
            with Image.open(SPRITES / f"{state}-{i}.png") as frame:
                picture = frame.convert("RGBA").resize((self.size, self.size), Image.Resampling.LANCZOS)
                # Windows color-key transparency needs fully transparent borders.
                picture.putalpha(picture.getchannel("A").point(lambda n: 255 if n >= 115 else 0))
                self.images.append(ImageTk.PhotoImage(picture, master=self.window))
        self.place()
        self.delay = 200 if compact or state == "ready" else 90
        self.index = 0
        self.advance()
        self.window.deiconify()
        if os.name == "nt" and sys.getwindowsversion().build >= 19041:
            ctypes.windll.user32.SetWindowDisplayAffinity(wintypes.HWND(self.hwnd), 0x11)

    def advance(self):
        self.label.configure(image=self.images[self.index])
        self.index = (self.index + 1) % FRAMES
        self.timer = self.window.after(self.delay, self.advance)
