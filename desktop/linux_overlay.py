"""A small transparent X11 or XWayland surface with no keyboard or pointer input."""

import os
import sys

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from companion import FRAMES, SPRITES, STATES


class Overlay(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_title("Airmate companion")
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_app_paintable(True)
        self.set_resizable(False)
        self.set_size_request(76, 76)
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        self.set_visual(self.get_screen().get_rgba_visual() or self.get_screen().get_system_visual())
        self.connect("realize", lambda widget: widget.get_window().set_pass_through(True))
        self.connect("draw", self.paint)
        self.display = self.get_display()
        self.display.connect("monitor-added", self.position)
        self.display.connect("monitor-removed", self.position)
        self.timer = None
        self.frames = []
        self.pending = b""
        GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.receive)

    def position(self, *_):
        monitor = self.display.get_primary_monitor() or self.display.get_monitor(0)
        if monitor:
            area = monitor.get_workarea()
            geometry = monitor.get_geometry()
            inset = 30 if os.getenv("WAYLAND_DISPLAY") and "GNOME" in os.getenv("XDG_CURRENT_DESKTOP", "") else 0
            self.move(area.x + (area.width - 76) // 2, max(area.y, geometry.y + inset) + 4)

    def paint(self, _, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        if self.frames:
            cr.scale(76 / 96, 76 / 96)
            cr.set_source_surface(self.frames[self.index], 0, 0)
            cr.paint()
        return True

    def advance(self):
        self.index = (self.index + 1) % FRAMES
        self.queue_draw()
        return True

    def receive(self, source, condition):
        data = os.read(source.fileno(), 4096)
        if not data:
            Gtk.main_quit()
            return False
        self.pending += data
        if b"\n" not in self.pending:
            return True
        *lines, self.pending = self.pending.split(b"\n")
        state, eco = lines[-1].decode("ascii").split()
        if state not in STATES:
            Gtk.main_quit()
            return False
        self.frames = [cairo.ImageSurface.create_from_png(str(SPRITES / f"{state}-{i}.png")) for i in range(FRAMES)]
        self.index = 0
        self.position()
        self.show_all()
        self.queue_draw()
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(200 if eco == "1" or state == "ready" else 90, self.advance)
        return True


if __name__ == "__main__":
    overlay = Overlay()
    Gtk.main()
