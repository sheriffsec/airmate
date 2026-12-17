"""Native GTK 4 window. Only a positive, per-request decision starts real capture."""

import base64
import json
import os
import signal
import subprocess
import threading

# Keep the rendering choices local to Airmate. Older system themes can ship
# GTK 3-only rules in their GTK 4 stylesheet.
os.environ.setdefault("GSK_RENDERER", "cairo")
import gi
from gi.repository import Gio

if "GTK_THEME" not in os.environ:
    schema = Gio.SettingsSchemaSource.get_default()
    interface = schema.lookup("org.gnome.desktop.interface", True) if schema else None
    dark = interface and interface.has_key("color-scheme") and Gio.Settings.new(
        "org.gnome.desktop.interface"
    ).get_string("color-scheme") == "prefer-dark"
    os.environ["GTK_THEME"] = "Adwaita:dark" if dark else "Adwaita"

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from companion import LinuxCompanion, expression
from linux_setup import Setup
from preferences import MODE_NAMES, PROVIDERS, read_settings
from runtime import DEMO, DESCRIPTIONS, MODES, ROOT, Job, disclosure, environment, low_memory, recorder, request, worker

WAYLAND = bool(os.getenv("WAYLAND_DISPLAY")) or os.getenv("XDG_SESSION_TYPE") == "wayland"


def box(vertical=False, gap=10):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap)


def label(text, style=""):
    item = Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
    if style:
        item.add_css_class(style)
    return item


def button(text, action, style=""):
    item = Gtk.Button(label=text)
    item.connect("clicked", action)
    if style:
        item.add_css_class(style)
    return item


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Airmate", default_width=540, default_height=552)
        self.job = self.dialog = self.recording = self.speech = None
        self.preferences = read_settings()
        self.setup_page = None
        self.connect("close-request", self.close_window)
        header = Gtk.HeaderBar()
        self.set_titlebar(header)
        header.set_title_widget(Gtk.Label(label="Airmate", css_classes=["title"]))
        logo = Gtk.Image.new_from_file(str(ROOT / "desktop/airmate.svg"))
        logo.set_pixel_size(28)
        header.pack_start(logo)
        self.preferences_button = button("Settings", self.open_setup, "flat")
        header.pack_start(self.preferences_button)
        self.clear = button("Clear", self.reset, "flat")
        header.pack_end(self.clear)

        content = box(True, 13)
        content.add_css_class("content")
        self.stack = Gtk.Stack(hhomogeneous=False, vhomogeneous=False)
        self.set_child(self.stack)
        self.content = content
        self.stack.add_named(content, "main")
        self.settings = box(True)
        content.append(self.settings)
        choices = box()
        self.settings.append(choices)
        self.provider = Gtk.DropDown.new_from_strings(PROVIDERS)
        self.mode = Gtk.DropDown.new_from_strings(MODE_NAMES)
        for name, menu in (("Assistant", self.provider), ("What should Airmate do?", self.mode)):
            field = box(True, 5)
            field.set_hexpand(True)
            field.append(label(name, "caption"))
            field.append(menu)
            choices.append(field)
            menu.connect("notify::selected", self.configure)
        self.model = Gtk.Entry(placeholder_text="Installed Ollama vision model, e.g. qwen3-vl:8b")
        self.target = Gtk.Entry(placeholder_text="Optional private app name or pid:N")
        self.settings.append(self.model)
        self.private = Gtk.Expander(label="Limit sharing to one app")
        self.private.set_child(self.target)
        self.settings.append(self.private)
        self.hint = label("", "dim-label")
        self.settings.append(self.hint)
        self.eco = Gtk.CheckButton(label="Low memory", active=low_memory())
        self.eco.set_tooltip_text("Smaller screenshots, fewer captures and a shorter frame history")
        options = box(False, 18)
        options.append(self.eco)
        self.show_character = Gtk.CheckButton(label="Show character", active=bool(os.getenv("DISPLAY")))
        self.show_character.set_sensitive(bool(os.getenv("DISPLAY")))
        self.show_character.set_tooltip_text("Adjust the companion position in Settings. Requires X11 or XWayland.")
        options.append(self.show_character)
        self.settings.append(options)

        self.panel = box(True, 8)
        self.panel.add_css_class("journal")
        self.panel.set_vexpand(True)
        content.append(self.panel)
        state = box()
        self.spinner = Gtk.Spinner()
        state.append(self.spinner)
        self.status = label("Ready", "title")
        state.append(self.status)
        self.panel.append(state)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, min_content_height=116)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.log = box(True, 8)
        self.scroll.set_child(self.log)
        self.panel.append(self.scroll)
        composer = box(False, 8)
        content.append(composer)
        self.entry = Gtk.Entry(hexpand=True, placeholder_text="What would you like to do?")
        self.entry.connect("activate", self.submit)
        self.mic = button("Dictate", self.dictate)
        self.mic.set_tooltip_text("Transcribe locally for review before starting (Ctrl+D)")
        self.go = button("Start", self.submit, "suggested-action")
        self.stop = button("Stop", self.cancel, "destructive-action")
        for control in (self.entry, self.mic, self.go, self.stop):
            composer.append(control)
        self.foot = label("", "caption")
        content.append(self.foot)
        shortcuts = Gtk.EventControllerKey()
        shortcuts.connect("key-pressed", self.key)
        self.add_controller(shortcuts)
        self.companion = LinuxCompanion()
        self.status.connect("notify::label", self.animate)
        self.show_character.connect("toggled", self.animate)
        self.eco.connect("toggled", self.animate)
        if self.preferences:
            self.apply_preferences(self.preferences)
        else:
            self.open_setup()

    def open_setup(self, *_):
        if self.setup_page or self.job or self.recording or self.speech:
            return
        self.companion.close()
        self.preferences_button.hide()
        self.clear.hide()
        self.setup_page = Setup(self.preferences, self.apply_preferences, self.dismiss_setup)
        self.stack.add_named(self.setup_page, "setup")
        self.stack.set_visible_child(self.setup_page)

    def dismiss_setup(self):
        if self.setup_page:
            self.setup_page.dispose_setup()
            self.stack.set_visible_child(self.content)
            self.stack.remove(self.setup_page)
            self.setup_page = None
        self.preferences_button.show()
        self.clear.show()
        self.animate()
        self.entry.grab_focus()

    def apply_preferences(self, values):
        self.preferences = values
        self.provider.set_selected(values["provider"])
        self.model.set_text(values["model"])
        self.mode.set_selected(1 if values["provider"] else 0)
        self.show_character.set_active(bool(os.getenv("DISPLAY")) and values["position"] != 3)
        self.reset()
        self.dismiss_setup()

    def set_character(self, state):
        if self.setup_page or not self.preferences:
            return
        pos = self.preferences["position"]
        self.companion.set(state, self.eco.get_active(), 0 if pos == 3 else pos, self.preferences["small"])

    def animate(self, *_):
        state = expression(self.status.get_text()) if self.show_character.get_active() else None
        self.set_character(state)

    def configure(self, *_):
        demo = self.provider.get_selected() == 0
        if demo:
            self.mode.set_selected(0)
        self.mode.set_sensitive(not demo)
        self.model.set_visible(self.provider.get_selected() == 2)
        selected = self.mode.get_selected()
        self.private.set_visible(not demo and selected != 3)
        if selected == 2:
            self.private.set_expanded(True)
        self.private.set_label("Choose an app" if selected == 2 else "Limit sharing to one app")
        self.target.set_placeholder_text(("Required" if selected == 2 else "Optional") + " app name or pid:N")
        self.go.set_label("Try demo" if demo else "Start")
        self.hint.set_text("See a scripted plan on a simulated desktop. No model account needed." if demo else DESCRIPTIONS[selected])
        self.foot.set_text("Screen sharing is off. Dictation runs locally.")
        self.entry.set_placeholder_text("Try a sample request" if demo else "What would you like to do?")

    def key(self, _, key, code, modifiers):
        if self.setup_page:
            return False
        if key == Gdk.KEY_Escape:
            self.cancel()
            return True
        if key == Gdk.KEY_d and modifiers & Gdk.ModifierType.CONTROL_MASK and self.mic.get_sensitive():
            self.dictate()
            return True
        return False

    def reset(self, *_):
        while child := self.log.get_first_child():
            self.log.remove(child)
        self.entry.set_text("")
        self.busy(False, "Ready")
        self.add("Press Try demo to see a sample. To open apps or websites, choose ChatGPT or Ollama and select Control desktop."
                 if self.provider.get_selected() == 0 else
                 "Type a request or press Dictate. Choose Control desktop if you want Airmate to click or type.", "dim-label")
        self.entry.grab_focus()

    def busy(self, active, state, recording=False):
        self.status.set_text(state)
        self.spinner.set_visible(active)
        self.spinner.set_spinning(active)
        if active:
            self.stop.set_visible(True)
            self.stop.grab_focus()
        self.settings.set_sensitive(not active)
        self.clear.set_sensitive(not active)
        self.preferences_button.set_sensitive(not active)
        self.go.set_visible(not active)
        self.stop.set_visible(active)
        self.entry.set_sensitive(not active)
        self.mic.set_sensitive(not active or recording)
        self.mic.set_label("Finish" if recording else "Dictate")
        if not active:
            self.configure()

    def add(self, message, style=""):
        item = label(message, style)
        item.set_selectable(True)
        item.set_max_width_chars(54)
        self.log.append(item)
        GLib.idle_add(self.scroll_end)

    def scroll_end(self):
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_upper())

    def ask(self, title, body, accept, callback):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, text=title, secondary_text=body)
        self.dialog = dialog
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button(accept, Gtk.ResponseType.YES)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)

        def respond(_, answer):
            dialog.destroy()
            if self.dialog is dialog:
                self.dialog = None
                self.animate()
                callback(answer == Gtk.ResponseType.YES)

        dialog.connect("response", respond)
        if self.show_character.get_active():
            self.set_character("approve")
        dialog.present()

    def submit(self, *_):
        if self.setup_page or self.job or self.dialog or self.recording or self.speech:
            return
        provider = (DEMO, "chatgpt:", "ollama:" + self.model.get_text().strip())[self.provider.get_selected()]
        try:
            req = request(provider, MODES[self.mode.get_selected()], self.entry.get_text(),
                          self.target.get_text() if self.private.get_visible() and self.private.get_expanded() else "")
        except ValueError as exc:
            self.status.set_text("Check your request")
            self.add(str(exc))
            return
        if provider == DEMO:
            self.start(req, True)
        else:
            title = "Allow desktop control?" if req["mode"] == "drive" else "Start this request?"
            self.ask(title, disclosure(req, WAYLAND), "Allow once", lambda yes: self.start(req, yes))

    def start(self, req, accepted):
        if not accepted:
            return
        while child := self.log.get_first_child():
            self.log.remove(child)
        req.update(share=req["provider"] != DEMO, control=req["mode"] in ("drive", "background"))
        self.busy(True, "Starting…")
        self.add(req["text"], "title")
        self.entry.set_text("")
        if req["share"]:
            self.foot.set_text("Sharing for this request. Stop ends the session.")
            if req["mode"] != "background":
                self.minimize()
        try:
            self.job = Job(req["provider"], lambda job, event: GLib.idle_add(self.event, job, event), self.eco.get_active())
            self.job.start(req)
        except OSError as exc:
            self.job = None
            self.busy(False, "Could not start")
            self.add(str(exc))
            self.present()

    def event(self, job, event):
        if self.job is not job:
            return
        if "exit" in event:
            if self.dialog:
                self.dialog.destroy()
                self.dialog = None
            self.job = None
            if getattr(job, "closing", False):
                self.companion.close()
                self.destroy()
                return
            self.busy(False, "Stopped" if job.stopped else self.status.get_text())
            self.unminimize()
            self.present()
            self.entry.grab_focus()
        elif job.stopped:
            return
        elif "confirm" in event:
            self.unminimize()
            self.present()
            self.status.set_text("Waiting for approval")

            def answer(yes):
                def reply():
                    if self.job is job and not job.stopped:
                        job.write(dict(id=event["id"], approved=yes))
                if self.mode.get_selected() == 3:
                    self.minimize()
                self.status.set_text("Working…")
                GLib.timeout_add(350, reply)

            self.ask("Allow this action?", event["confirm"] + "\n\nNo response within 60 seconds cancels it.", "Allow once", answer)
        elif "status" in event:
            self.status.set_text(event["status"])
        elif "command" in event:
            if not event["command"].startswith(("say ", "done ")):
                self.add(event["command"], "monospace")
        elif "preview" in event:
            if event["preview"]:
                raw = GLib.Bytes.new(base64.b64decode(event["preview"]))
                picture = Gtk.Picture.new_for_paintable(Gdk.Texture.new_from_bytes(raw))
                picture.set_size_request(240, 175)
                self.log.append(picture)
        elif "say" in event:
            self.add(event["say"])
        elif "warning" in event:
            self.add(event["warning"], "warning")
        elif "error" in event:
            self.status.set_text("Request failed")
            self.add(event["error"], "warning")
        elif "finished" in event:
            self.status.set_text("Review results" if event["warnings"] else event["finished"].capitalize())
            for note in event["notes"]:
                self.add(note)
        elif "stopped" in event:
            self.status.set_text("Stopped")

    def dictate(self, *_):
        if self.setup_page or self.job or self.speech:
            return
        if self.recording:
            self.recording.send_signal(signal.SIGINT)
            return
        if self.eco.get_active():
            self.ask("Start local dictation?", "Whisper needs extra memory. On a 2 GB computer, typing is lighter.", "Record", lambda yes: self.record() if yes else None)
            return
        self.record()

    def record(self):
        try:
            proc = subprocess.Popen(recorder(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            self.add("Install pw-record, parec or arecord for microphone input.", "warning")
            return
        self.recording = proc
        self.busy(True, "Listening…", recording=True)
        self.foot.set_text("Click Finish to transcribe locally. Recording stops after 45 seconds.")

        def record():
            try:
                pcm = proc.communicate(timeout=45)[0]
            except subprocess.TimeoutExpired:
                proc.terminate()
                pcm = proc.communicate()[0]
            GLib.idle_add(self.transcribe, proc, pcm)

        threading.Thread(target=record, daemon=True).start()

    def transcribe(self, proc, pcm):
        if proc is not self.recording:
            return
        self.recording = None
        if len(pcm) < 6400:
            self.busy(False, "No microphone input")
            self.add("Check your selected input device and microphone permissions.", "warning")
            return
        self.busy(True, "Transcribing locally…")
        try:
            speech = subprocess.Popen(worker("--dictate"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=environment())
        except OSError as exc:
            self.busy(False, "Dictation unavailable")
            self.add(str(exc), "warning")
            return
        self.speech = speech

        def recognize():
            try:
                result = json.loads(speech.communicate(pcm, timeout=90)[0])
            except (OSError, ValueError, subprocess.TimeoutExpired):
                speech.kill()
                speech.wait()
                result = {"error": "Local speech failed. Check ./setup --voice."}
            GLib.idle_add(self.recognized, speech, result)

        threading.Thread(target=recognize, daemon=True).start()

    def recognized(self, proc, result):
        if proc is not self.speech:
            return
        self.speech = None
        if "transcript" in result:
            self.entry.set_text((self.entry.get_text() + " " + result["transcript"]).strip())
            self.busy(False, "Review your transcript")
            self.entry.grab_focus()
        else:
            self.busy(False, "Dictation unavailable")
            self.add(result["error"], "warning")

    def cancel(self, *_):
        if self.job:
            self.status.set_text("Stopping…")
            self.job.stop()
        elif self.recording or self.speech:
            (self.recording or self.speech).terminate()
            self.recording = self.speech = None
            self.busy(False, "Dictation cancelled")

    def close_window(self, *_):
        if self.setup_page:
            self.setup_page.dispose_setup()
        self.cancel()
        if self.job:
            # Keep the event loop alive until the child has released input.
            self.hide()
            self.job.closing = True
            return True
        self.companion.close()
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.airmate.Desktop", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        if self.get_active_window():
            self.get_active_window().present()
            return
        css = Gtk.CssProvider()
        css.load_from_data(b"""
            .welcome { padding: 16px 34px 22px; }
            .sky { border-radius: 22px; padding: 12px 8px 18px; color: #0f3560;
                background-image: linear-gradient(120deg, #d2f6ff, #badaff 60%, #d7dcff); }
            .headline { font-size: 1.48em; font-weight: 800; }
            .step { font-weight: 600; opacity: .75; font-size: .94em; }
            .welcome button { min-height: 32px; border-radius: 12px; }
            .welcome button.suggested-action { background: #185dd1; color: #fff; font-weight: 700; }
            .content { padding: 18px 22px 16px; }
            .title { font-weight: 700; font-size: 1.04em; }
            .caption { font-weight: 600; font-size: 0.92em; opacity: 0.76; }
            .journal { padding: 16px; border-radius: 14px; background: alpha(@theme_fg_color, .048); }
            .journal label { margin-bottom: 2px; }
            .warning { color: @error_color; }
            entry, dropdown > button, .content button { min-height: 32px; border-radius: 9px; }
        """)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Window(self).present()


if __name__ == "__main__":
    GLib.set_application_name("Airmate")
    App().run(None)
