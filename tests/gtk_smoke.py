"""Click through the offline demo and reject a real request, without opening any portal."""

import os
import subprocess
import tempfile

temp = tempfile.TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"] = temp.name
os.environ["FREEFALL_CODEX_BIN"] = temp.name + "/missing-codex"

from preferences import startup_enabled, read_settings

from ui import App, GLib, Gtk

app = App()
passed = False


def test():
    win = app.get_active_window()
    if not win:
        return True
    page = win.setup_page
    if page.state == "checking":
        return True
    assert page.state == "missing"
    assert win.companion.proc is None
    page.demo.emit("clicked")
    assert not page.startup.get_active()
    page.startup.set_active(True)
    page.save.emit("clicked")
    assert startup_enabled() and read_settings()["position"] == 0
    win.preferences_button.emit("clicked")
    page = win.setup_page
    page.demo.emit("clicked")
    assert page.startup.get_active()
    page.startup.set_active(False)
    page.save.emit("clicked")
    assert not startup_enabled()
    assert win.mode.get_selected() == 0
    win.go.emit("clicked")
    GLib.timeout_add(1200, verify)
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
        line = next((line for line in tree.splitlines() if "Airmate companion" in line), None)
        if line is None:
            return True  # XWayland can start after the demo has completed.
        assert "52x52" in line, line
        print(line)
        win.show_character.set_active(False)
        assert win.companion.proc is None
    win.provider.set_selected(1)
    win.mode.set_selected(3)
    win.entry.set_text("Find the name field")
    win.go.emit("clicked")
    assert win.dialog and not win.job
    win.dialog.response(Gtk.ResponseType.CANCEL)
    assert not win.job
    print("GTK setup, autostart toggle, demo and consent cancellation passed on", win.get_display().get_name())
    passed = True
    win.close()
    return False


GLib.timeout_add(550, test)
GLib.timeout_add(15000, app.quit)
app.run(None)
assert passed
