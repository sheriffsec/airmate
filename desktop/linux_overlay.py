"""A small transparent X11 or XWayland surface with no keyboard or pointer input."""

import os
import sys

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from companion import FRAMES, SPRITES, STATES, placement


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
        self.size = 52
        self.anchor = 0
        self.set_size_request(self.size, self.size)
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        self.set_visual(self.get_screen().get_rgba_visual() or self.get_screen().get_system_visual())
        self.connect("realize", lambda widget: widget.get_window().set_pass_through(True))
        self.connect("draw", self.paint)
        self.display = self.get_display()
        self.display.connect("monitor-added", self.position)
        self.display.connect("monitor-removed", self.position)
        self.get_screen().connect("monitors-changed", self.position)
        self.get_screen().connect("size-changed", self.position)
        self.timer = None
        self.masks = []
        self.frames = []
        self.pending = b""
        GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.receive)

    def position(self, *_):
        monitor = self.display.get_primary_monitor() or self.display.get_monitor(0)
        if monitor:
            area = monitor.get_workarea()
            geometry = monitor.get_geometry()
            top = area.y
            if top == geometry.y and "GNOME" in os.getenv("XDG_CURRENT_DESKTOP", "").upper():
                # XWayland can report the whole monitor, including the GNOME panel.
                top += 32
            self.move(*placement(area.x, top, area.width, self.size, self.anchor))

    def paint(self, _, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        if self.frames:
            cr.scale(self.size / 96, self.size / 96)
            cr.set_source_surface(self.frames[self.index], 0, 0)
            cr.paint()
        return True

    def advance(self):
        self.index = (self.index + 1) % FRAMES
        if self.masks:
            self.get_window().shape_combine_region(self.masks[self.index], 0, 0)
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
        state, eco, anchor, small = lines[-1].decode("ascii").split()
        self.anchor = int(anchor)
        self.size = 52 if small == "1" else 72
        self.set_size_request(self.size, self.size)
        self.resize(self.size, self.size)
        if state not in STATES:
            Gtk.main_quit()
            return False
        self.frames = [cairo.ImageSurface.create_from_png(str(SPRITES / f"{state}-{i}.png")) for i in range(FRAMES)]
        self.index = 0
        self.position()
        self.show_all()
        # X11 desktops without compositing cannot blend the transparent margins.
        self.masks = []
        if not self.get_screen().is_composited():
            for image in self.frames:
                scaled = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.size, self.size)
                context = cairo.Context(scaled)
                context.scale(self.size / 96, self.size / 96)
                context.set_source_surface(image, 0, 0)
                context.paint()
                self.masks.append(Gdk.cairo_region_create_from_surface(scaled))
            self.get_window().shape_combine_region(self.masks[0], 0, 0)
        self.queue_draw()
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(200 if eco == "1" or state == "ready" else 90, self.advance)
        return True


if __name__ == "__main__":
    overlay = Overlay()
    Gtk.main()
