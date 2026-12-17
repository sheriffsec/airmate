"""Read-only preflight. Never requests or opens a screencast or microphone."""

import os
from pathlib import Path
import shutil
import subprocess

from menu import APP_ID
from runtime import environment, native_binary, recorder, worker


def check(name, ok, hint=""):
    print(f"{'OK' if ok else 'CHECK'}  {name}" + (f" · {hint}" if not ok and hint else ""))


def main():
    wayland = bool(os.getenv("WAYLAND_DISPLAY")) or os.getenv("XDG_SESSION_TYPE") == "wayland"
    print(os.getenv("XDG_CURRENT_DESKTOP", "Linux"), "Wayland" if wayland else "X11")
    check("Graphical session", os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"))
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
        check("GTK 4", Gtk.get_major_version() == 4)
    except (ImportError, ValueError):
        check("GTK 4", False, "Install GTK 4 and PyGObject")
    companion = subprocess.run(
        ["/usr/bin/python3", "-c", "import gi,cairo,gi._gi_cairo; gi.require_version('Gtk','3.0'); from gi.repository import Gtk; assert Gtk.init_check()[0]"],
        env=dict(os.environ, GDK_BACKEND="x11", NO_AT_BRIDGE="1"), stderr=subprocess.DEVNULL,
    )
    check("Optional desktop character", os.getenv("DISPLAY") and companion.returncode == 0,
          "Install GTK 3, python3-gi-cairo and XWayland or use X11")
    binary = native_binary()
    check("Linux client", binary.is_file(), "Run ./setup")
    if wayland:
        if binary.is_file():
            check("PipeWire build", b"libpipewire-0.3.so" in binary.read_bytes(), "Rebuild with libpipewire development files")
        try:
            interfaces = subprocess.check_output(
                ["gdbus", "introspect", "--session", "--dest", "org.freedesktop.portal.Desktop",
                 "--object-path", "/org/freedesktop/portal/desktop"], timeout=8, text=True
            )
        except (OSError, subprocess.SubprocessError):
            interfaces = ""
        for interface in ("ScreenCast", "RemoteDesktop", "GlobalShortcuts"):
            check(interface, f"interface org.freedesktop.portal.{interface} " in interfaces, "Check your desktop portal backend")
        data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
        check("Portal app registration file", (data / "applications" / (APP_ID + ".desktop")).is_file(), "Run ./setup --menu-only")
    check("Microphone recorder", shutil.which(recorder()[0]), "Install PipeWire tools or ALSA utilities")
    python = worker("--dictate")[0]
    for name, expr, hint in (
        ("Brain", "import freefall.server", "Run ./setup"),
        ("Local dictation", "from freefall.audio.local_speech import downloaded; assert downloaded()", "Run ./setup --voice"),
        ("Optional ChatGPT login", "from freefall.providers.chatgpt import find_codex,login_status; assert find_codex() and login_status(find_codex())=='chatgpt'", "Install Codex and run codex login"),
    ):
        result = subprocess.run([python, "-c", expr], env=environment(), stderr=subprocess.DEVNULL)
        check(name, result.returncode == 0, hint)


if __name__ == "__main__":
    main()
