"""Two short setup pages, reused by Settings on Linux."""

import os
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk

from account import Account, INSTALL_URL, MESSAGES
from preferences import DEFAULTS, POSITIONS, save_settings, startup_enabled
from runtime import ROOT


def text(value, style=""):
    widget = Gtk.Label(label=value, justify=Gtk.Justification.CENTER, wrap=True, max_width_chars=54)
    if style:
        widget.add_css_class(style)
    return widget


def action(caption, handler, style=""):
    button = Gtk.Button(label=caption)
    button.connect("clicked", lambda _: handler())
    if style:
        button.add_css_class(style)
    return button


class Setup(Gtk.Box):
    def __init__(self, initial, finish, cancel):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add_css_class("welcome")
        self.finish = finish
        self.initial = initial
        values = initial or DEFAULTS
        self.provider = values["provider"]
        self.account = Account(lambda result: GLib.idle_add(self.account_changed, result))
        self.disposed = False
        self.state = "checking"
        self.step = text("", "step")
        self.append(self.step)
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["sky"])
        icon = Gtk.Image.new_from_file(str(ROOT / "desktop/airmate.svg"))
        icon.set_pixel_size(82)
        hero.append(icon)
        self.title = text("", "headline")
        hero.append(self.title)
        self.append(hero)
        self.login = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.append(self.login)
        self.login.append(text("Connect ChatGPT to get help with what’s on your screen."))
        self.message = text("", "dim-label")
        self.login.append(self.message)
        self.primary = action("Sign in with Codex", self.connect_account, "suggested-action")
        self.login.append(self.primary)
        self.retry = action("Check again", lambda: self.account.check(), "flat")
        self.login.append(self.retry)
        other = Gtk.Box(spacing=10, homogeneous=True)
        self.demo = action("Try offline demo", lambda: self.choose(0))
        other.append(self.demo)
        other.append(action("Use Ollama", lambda: self.choose(2)))
        self.login.append(other)
        self.login.append(text("You choose when to share your screen or microphone.", "dim-label"))

        self.options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.append(self.options)
        self.model = Gtk.Entry(placeholder_text="Installed Ollama vision model")
        self.model.set_text(values["model"])
        self.options.append(self.model)
        self.position = Gtk.DropDown.new_from_strings(POSITIONS)
        self.position.set_selected(values["position"])
        row = Gtk.Box(spacing=10)
        caption = Gtk.Label(label="Companion position", xalign=0, hexpand=True)
        row.append(caption)
        row.append(self.position)
        self.options.append(row)
        self.small = Gtk.CheckButton(label="Use the smaller companion", active=values["small"])
        self.options.append(self.small)
        self.position.connect("notify::selected", self.position_changed)
        self.startup = Gtk.CheckButton(label="Open Airmate when I sign in to Linux", active=startup_enabled())
        self.options.append(self.startup)
        self.options.append(text("Starting Airmate never starts recording or controlling the desktop.", "dim-label"))
        self.error = text("", "warning")
        self.options.append(self.error)
        self.save = action("Save settings" if initial else "Finish setup", self.complete, "suggested-action")
        self.options.append(self.save)
        self.back = action("Back", self.first, "flat")
        self.options.append(self.back)
        if initial:
            self.append(action("Cancel", cancel, "flat"))
        self.first()

    def first(self):
        self.login.set_visible(True)
        self.options.set_visible(False)
        self.step.set_text("1 of 2    Account")
        self.title.set_text("Choose your assistant" if self.initial else "Welcome to Airmate")
        self.account.check()

    def account_changed(self, state):
        if self.disposed or not self.login.get_visible():
            return
        self.state = state
        self.message.set_text(MESSAGES[state])
        self.primary.set_label({
            "checking": "Checking Codex…", "connected": "Continue with Codex",
            "waiting": "Cancel sign-in", "missing": "Get Codex",
        }.get(state, "Sign in with Codex"))
        self.primary.set_sensitive(state != "checking")
        self.retry.set_visible(state in ("missing", "failed", "signed-out", "api-key"))

    def connect_account(self):
        if self.state == "connected":
            self.choose(1)
        elif self.state == "missing":
            try:
                Gio.AppInfo.launch_default_for_uri(INSTALL_URL, None)
            except GLib.Error:
                self.message.set_text(INSTALL_URL)
        else:
            self.account.check(login=self.state != "waiting")

    def position_changed(self, *_):
        self.small.set_sensitive(self.position.get_selected() != 3 and bool(os.getenv("DISPLAY")))

    def choose(self, provider):
        self.account.cancel()
        self.provider = provider
        self.step.set_text("2 of 2    Desktop")
        self.title.set_text("Make Airmate yours")
        self.login.set_visible(False)
        self.options.set_visible(True)
        self.error.set_visible(False)
        self.model.set_visible(provider == 2)
        self.position.set_sensitive(bool(os.getenv("DISPLAY")))
        self.position_changed()
        if not os.getenv("DISPLAY"):
            self.error.set_text("The floating companion needs X11 or XWayland.")
            self.error.set_visible(True)

    def complete(self):
        try:
            values = save_settings(self.provider, self.position.get_selected(), self.small.get_active(),
                                   self.model.get_text(), self.startup.get_active())
        except (OSError, ValueError) as exc:
            self.error.set_text(str(exc))
            self.error.set_visible(True)
            return
        self.finish(values)

    def dispose_setup(self):
        self.disposed = True
        self.account.cancel()
