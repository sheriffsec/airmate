"""Windows desktop window. Model, capture and recording run outside Tk's UI loop."""

import base64
import io
import json
import os
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from companion import expression
from windows_overlay import Overlay
from windows_setup import Setup
from preferences import MODE_NAMES, PROVIDERS, read_settings
from runtime import DEMO, DESCRIPTIONS, MODES, Job, disclosure, environment, low_memory, request, worker


class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Airmate")
        self.geometry("590x625")
        self.minsize(490, 520)
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        self.job = self.dialog = self.recording = None
        self.closing = False
        self.preferences = read_settings()
        self.setup_page = None
        self.events = queue.Queue()
        self.images = []
        self.eco = tk.BooleanVar(value=low_memory())
        self.state_text = tk.StringVar(value="Ready")
        style = ttk.Style(self)
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TButton", padding=(10, 6))
        self.body = body = ttk.Frame(self, padding=20)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1, uniform="half")
        body.columnconfigure(1, weight=1, uniform="half")
        body.rowconfigure(8, weight=1)
        ttk.Label(body, text="Airmate", font=("Segoe UI", 19, "bold")).grid(row=0, column=0, sticky="w")
        top = ttk.Frame(body)
        top.grid(row=0, column=1, sticky="e")
        self.preferences_button = ttk.Button(top, text="Settings", command=self.open_setup)
        self.preferences_button.pack(side="left")
        self.clear = ttk.Button(top, text="Clear", command=self.reset)
        self.clear.pack(side="left", padx=(6, 0))
        for col, name in enumerate(("Assistant", "What should Airmate do?")):
            ttk.Label(body, text=name).grid(row=1, column=col, sticky="w", pady=(14, 4))
        self.provider = ttk.Combobox(body, values=PROVIDERS, state="readonly")
        self.mode = ttk.Combobox(body, values=MODE_NAMES, state="readonly")
        for col, box in enumerate((self.provider, self.mode)):
            box.grid(row=2, column=col, sticky="ew", padx=(0, 10) if col == 0 else 0)
            box.current(0)
            box.bind("<<ComboboxSelected>>", self.refresh)
        self.model = self.field(body, 3, "Ollama vision model")
        self.target = self.field(body, 4, "Limit sharing to one app")
        self.hint = ttk.Label(body, wraplength=445, justify="left")
        self.hint.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 6))
        self.compact = ttk.Checkbutton(body, text="Low memory", variable=self.eco)
        self.compact.grid(row=6, column=0, sticky="w")
        self.show_character = tk.BooleanVar(value=True)
        ttk.Checkbutton(body, text="Show character", variable=self.show_character).grid(row=6, column=1, sticky="w")
        ttk.Label(body, textvariable=self.state_text, font=("Segoe UI", 11, "bold")).grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(12, 5)
        )
        journal = ttk.Frame(body)
        journal.grid(row=8, column=0, columnspan=2, sticky="nsew")
        self.log = tk.Text(journal, width=32, height=6, wrap="word", relief="flat", padx=12, pady=10,
                           font=("Segoe UI", 10), state="disabled")
        bar = ttk.Scrollbar(journal, command=self.log.yview)
        self.log.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        controls = ttk.Frame(body)
        controls.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(12, 6))
        self.entry = ttk.Entry(controls)
        self.entry.pack(side="left", fill="both", expand=True)
        self.entry.bind("<Return>", self.submit)
        self.mic = ttk.Button(controls, text="Dictate", command=self.dictate)
        self.mic.pack(side="left", padx=6)
        self.go = ttk.Button(controls, command=self.submit)
        self.go.pack(side="right")
        self.footer = ttk.Label(body, text="Screen sharing is off.")
        self.footer.grid(row=10, column=0, columnspan=2, sticky="w")
        self.bind("<Escape>", self.cancel)
        self.bind("<Control-d>", lambda _: self.mic.invoke())
        self.companion = Overlay(self)
        for var in (self.state_text, self.show_character, self.eco):
            var.trace_add("write", self.animate)
        if self.preferences:
            self.apply_preferences(self.preferences)
        else:
            self.open_setup()
        self.after(50, self.drain)

    def open_setup(self):
        if self.setup_page or self.job or self.recording:
            return
        self.companion.set(None, False)
        self.body.pack_forget()
        self.setup_page = Setup(self, self.preferences, self.apply_preferences, self.dismiss_setup)
        self.setup_page.pack(fill="both", expand=True)

    def dismiss_setup(self):
        if self.setup_page:
            self.setup_page.dispose_setup()
            self.setup_page = None
        self.body.pack(fill="both", expand=True)
        self.animate()
        self.entry.focus_set()

    def apply_preferences(self, values):
        self.preferences = values
        self.provider.current(values["provider"])
        self.mode.current(1 if values["provider"] else 0)
        self.show_character.set(values["position"] != 3)
        self.model.delete(0, "end")
        self.model.insert(0, values["model"])
        self.reset()
        self.dismiss_setup()

    def set_character(self, state):
        if self.setup_page or not self.preferences:
            return
        pos = self.preferences["position"]
        self.companion.set(state, self.eco.get(), 0 if pos == 3 else pos, self.preferences["small"])

    def animate(self, *_):
        state = expression(self.state_text.get()) if self.show_character.get() else None
        self.set_character(state)

    def ask(self, title, text):
        if self.show_character.get():
            self.set_character("approve")
        try:
            return messagebox.askyesno(title, text, default="no", parent=self)
        finally:
            self.animate()

    @staticmethod
    def field(body, row, name):
        group = ttk.Frame(body)
        group.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Label(group, text=name).pack(side="left", padx=(0, 10))
        entry = ttk.Entry(group)
        entry.pack(side="left", fill="x", expand=True)
        return entry

    def refresh(self, *_):
        busy = self.job is not None or self.recording is not None
        demo = self.provider.current() == 0
        if demo:
            self.mode.current(0)
        i = self.mode.current()
        for field, visible in ((self.model, self.provider.current() == 2), (self.target, not demo and i != 3)):
            field.master.grid() if visible else field.master.grid_remove()
        self.hint.configure(text="Try a scripted plan on a simulated desktop. No account needed." if demo else DESCRIPTIONS[i])
        for widget in (self.model, self.target, self.compact, self.entry, self.clear, self.preferences_button):
            widget.configure(state="disabled" if busy else "normal")
        self.provider.configure(state="disabled" if busy else "readonly")
        self.mode.configure(state="disabled" if busy or demo else "readonly")
        self.go.configure(text="Stop" if busy else ("Try demo" if demo else "Start"), command=self.cancel if busy else self.submit)
        self.mic.configure(state="disabled" if self.job or (self.recording and self.recording.is_set()) else "normal",
                           text="Finish" if self.recording else "Dictate")
        if not busy:
            self.footer.configure(text="Screen sharing is off. Press Ctrl+D to dictate locally.")
            self.entry.focus_set()

    def add(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def reset(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.images.clear()
        self.entry.delete(0, "end")
        self.state_text.set("Ready")
        self.add("Press Try demo to see a sample. To open apps or websites, choose ChatGPT or Ollama and select Control desktop."
                 if self.provider.current() == 0 else
                 "Type a request or press Dictate. Choose Control desktop if you want Airmate to click or type.")
        self.refresh()

    def submit(self, *_):
        if self.setup_page or self.job or self.recording:
            return
        provider = (DEMO, "chatgpt:", "ollama:" + self.model.get().strip())[self.provider.current()]
        try:
            req = request(provider, MODES[self.mode.current()], self.entry.get(),
                          "" if self.mode.current() == 3 else self.target.get())
        except ValueError as exc:
            self.add(str(exc))
            return
        if provider != DEMO and not self.ask("Allow this request?", disclosure(req, False)):
            return
        self.reset()
        self.add(req["text"])
        req.update(share=provider != DEMO, control=req["mode"] in ("background", "drive"))
        try:
            self.job = Job(provider, self.report, self.eco.get())
            self.state_text.set("Starting…")
            self.refresh()
            if req["share"]:
                self.footer.configure(text="Sharing for this request. Press Escape twice to stop.")
                if req["mode"] != "background":
                    self.iconify()
            self.job.start(req)
        except OSError as exc:
            self.add(str(exc))
            self.job = None
            self.refresh()

    def report(self, source, event):
        self.events.put((source, event))

    def drain(self):
        while not self.events.empty():
            source, event = self.events.get_nowait()
            if source is self.job:
                self.on_event(source, event)
            elif source is self.recording:
                self.recording = None
                self.refresh()
                if "transcript" in event:
                    self.entry.insert("end", (" " if self.entry.get() else "") + event["transcript"])
                    self.state_text.set("Review your transcript")
                else:
                    self.state_text.set("Dictation unavailable")
                    self.add(event["error"])
        if self.closing and not self.job:
            self.destroy()
            return
        self.after(50, self.drain)

    def confirm(self, job, event):
        self.deiconify()
        self.state_text.set("Waiting for approval")
        dialog = self.dialog = tk.Toplevel(self)
        dialog.title("Allow this action?")
        dialog.transient(self)
        dialog.protocol("WM_DELETE_WINDOW", lambda: answer(False))
        dialog.bind("<Escape>", lambda _: answer(False))
        ttk.Label(dialog, text=event["confirm"] + "\n\nNo reply within 60 seconds cancels it.",
                  wraplength=380, padding=20).pack()

        def answer(approved):
            if self.dialog is not dialog:
                return
            dialog.destroy()
            self.dialog = None
            if self.mode.current() == 3:
                self.iconify()
            self.state_text.set("Working…")
            reply = {"id": event["id"], "approved": approved}
            self.after(350, lambda: job.write(reply) if self.job is job and not job.stopped else None)

        cancel = ttk.Button(dialog, text="Cancel", command=lambda: answer(False))
        cancel.pack(side="left", padx=16, pady=12)
        ttk.Button(dialog, text="Allow once", command=lambda: answer(True)).pack(side="right", padx=16, pady=12)
        dialog.grab_set()
        cancel.focus_set()

    def on_event(self, job, event):
        if "exit" in event:
            if self.dialog:
                self.dialog.destroy()
                self.dialog = None
            if job.stopped:
                self.state_text.set("Stopped")
            self.job = None
            self.deiconify()
            self.refresh()
        elif job.stopped:
            return
        elif "confirm" in event:
            self.confirm(job, event)
        elif "status" in event:
            self.state_text.set(event["status"])
        elif "say" in event:
            self.add(event["say"])
        elif "preview" in event and event["preview"]:
            image = Image.open(io.BytesIO(base64.b64decode(event["preview"])))
            image.thumbnail((max(300, self.log.winfo_width() - 40), 350))
            self.images.append(ImageTk.PhotoImage(image))
            self.log.configure(state="normal")
            self.log.image_create("end", image=self.images[-1])
            self.add("")
        elif "command" in event and not event["command"].startswith(("say ", "done ")):
            self.add(event["command"])
        elif "warning" in event:
            self.add(event["warning"])
        elif "error" in event:
            self.state_text.set("Request failed")
            self.add(event["error"])
        elif "finished" in event:
            self.state_text.set("Review results" if event["warnings"] else event["finished"].capitalize())
            for note in event["notes"]:
                self.add(note)
        elif "stopped" in event:
            self.state_text.set("Stopped")

    def cancel(self, *_):
        if self.job:
            self.state_text.set("Stopping…")
            self.job.stop()
        if self.recording:
            self.recording.cancelled = True
            self.recording.set()
            proc = getattr(self.recording, "speech", None)
            if proc is not None and proc.poll() is None:
                proc.terminate()
            self.recording = None
            self.state_text.set("Dictation cancelled")
            self.refresh()

    def close_window(self):
        self.closing = True
        if self.setup_page:
            self.setup_page.dispose_setup()
            self.setup_page = None
        self.cancel()

    def dictate(self):
        if self.setup_page or self.job:
            return
        if self.recording:
            self.recording.set()
            self.state_text.set("Transcribing locally…")
            self.refresh()
            return
        if self.eco.get() and not self.ask(
            "Start local dictation?", "Whisper uses extra memory. On a 2 GB PC typing is lighter."
        ):
            return
        self.recording = threading.Event()
        self.recording.cancelled = False
        self.state_text.set("Listening…")
        self.footer.configure(text="Click Finish to transcribe. Recording stops after 45 seconds.")
        self.refresh()
        threading.Thread(target=self.record, args=(self.recording,), daemon=True).start()

    def record(self, stop):
        try:
            import sounddevice as sd
        except (ImportError, OSError):
            self.report(stop, {"error": "Install local speech with Setup.cmd --voice."})
            return

        try:
            pcm = bytearray()
            with sd.RawInputStream(samplerate=16000, dtype="int16", channels=1) as stream:
                while not stop.is_set() and len(pcm) < 45 * 32000:
                    data, _ = stream.read(1600)
                    pcm.extend(data)
            if stop.cancelled:
                return
            proc = subprocess.Popen(worker("--dictate"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    env=environment(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            stop.speech = proc
            if stop.cancelled:
                proc.terminate()
            try:
                data, _ = proc.communicate(pcm, timeout=90)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            result = json.loads(data)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, sd.PortAudioError):
            result = {"error": "Check Windows microphone permissions and run Setup.cmd --voice."}
        self.report(stop, result)


if __name__ == "__main__":
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    Window().mainloop()
