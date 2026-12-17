"""Click through the offline demo and reject a real request, without opening any portal."""

import os
import subprocess

from ui import App, GLib, Gtk

app = App()
passed = False


def test():
    win = app.get_active_window()
    if not win:
        return True
    assert win.mode.get_selected() == 0
    win.go.emit("clicked")
    GLib.timeout_add(200, verify)
    return False


def verify():
    global passed
    win = app.get_active_window()
    if win.job:
        return True
    assert win.status.get_text() == "Done", win.status.get_text()
    if os.getenv("AIR_MASCOT_TEST"):
        assert win.companion.proc and win.companion.proc.poll() is None
        assert win.companion.last[0] == "done"
        tree = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True)
        print(next(line for line in tree.splitlines() if "Airmate companion" in line))
        win.show_character.set_active(False)
        assert win.companion.proc is None
    win.provider.set_selected(1)
    win.mode.set_selected(3)
    win.entry.set_text("Find the name field")
    win.go.emit("clicked")
    assert win.dialog and not win.job
    win.dialog.response(Gtk.ResponseType.CANCEL)
    assert not win.job
    print("GTK demo and consent cancellation passed on", win.get_display().get_name())
    passed = True
    win.close()
    return False


GLib.timeout_add(550, test)
GLib.timeout_add(15000, app.quit)
app.run(None)
assert passed
