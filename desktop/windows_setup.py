"""First-run and preferences screens for the Tk desktop."""

import queue
import tkinter as tk
from tkinter import ttk
import webbrowser

from account import Account, INSTALL_URL, MESSAGES
from companion import SPRITES
from preferences import DEFAULTS, POSITIONS, save_settings, startup_enabled


class Setup(ttk.Frame):
    def __init__(self, parent, initial, finish, cancel):
        super().__init__(parent, padding=(30, 16))
        self.finish = finish
        self.initial = initial
        self.events = queue.SimpleQueue()
        self.account = Account(self.events.put)
        values = initial or DEFAULTS
        self.provider = values["provider"]
        self.state = "checking"
        self.step = ttk.Label(self, font=("Segoe UI", 10, "bold"))
        self.step.pack(pady=(0, 12))
        sky = tk.Frame(self, bg="#d4ecff", pady=9)
        sky.pack(fill="x", pady=(0, 14))
        self.logo = tk.PhotoImage(file=str(SPRITES / "ready-0.png"))
        tk.Label(sky, image=self.logo, bg="#d4ecff", bd=0).pack()
        self.heading = tk.Label(sky, font=("Segoe UI", 17, "bold"), bg="#d4ecff", fg="#10345e")
        self.heading.pack()
        self.login = ttk.Frame(self)
        self.note(self.login, "Connect ChatGPT to get help with what’s on your screen.")
        self.message = self.note(self.login, "")
        self.primary = tk.Button(self.login, text="Sign in with Codex", command=self.connect_account, **self.blue())
        self.primary.pack(fill="x", pady=8)
        self.retry = ttk.Button(self.login, text="Check again", command=self.account.check)
        self.alternatives = ttk.Frame(self.login)
        self.alternatives.pack(fill="x", pady=10)
        self.demo = ttk.Button(self.alternatives, text="Try offline demo", command=lambda: self.choose(0))
        self.demo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(self.alternatives, text="Use Ollama", command=lambda: self.choose(2)).pack(
            side="right", fill="x", expand=True, padx=(6, 0)
        )
        self.note(self.login, "You choose when to share your screen or microphone.")
        self.options = ttk.Frame(self)
        self.field = ttk.Frame(self.options)
        ttk.Label(self.field, text="Ollama vision model").pack(side="left", padx=(0, 8))
        self.model = ttk.Entry(self.field)
        self.model.pack(fill="x", expand=True)
        self.model.insert(0, values["model"])
        self.row = ttk.Frame(self.options)
        self.row.pack(fill="x", pady=8)
        ttk.Label(self.row, text="Companion position").pack(side="left")
        self.position = ttk.Combobox(self.row, values=POSITIONS, state="readonly", width=14)
        self.position.current(values["position"])
        self.position.pack(side="right")
        self.small = tk.BooleanVar(value=values["small"])
        self.size_option = ttk.Checkbutton(self.options, text="Use the smaller companion", variable=self.small)
        self.size_option.pack(anchor="w", pady=8)
        self.position.bind("<<ComboboxSelected>>", self.position_changed)
        self.position_changed()
        self.startup = tk.BooleanVar(value=startup_enabled())
        ttk.Checkbutton(self.options, text="Open Airmate when I sign in to Windows", variable=self.startup).pack(
            anchor="w", pady=8
        )
        self.note(self.options, "Starting Airmate never starts recording or controlling the desktop.")
        self.error = ttk.Label(self.options, foreground="#af303b", wraplength=410)
        self.save = tk.Button(self.options, text="Save settings" if initial else "Finish setup",
                              command=self.complete, **self.blue())
        self.save.pack(fill="x", pady=10)
        ttk.Button(self.options, text="Back", command=self.first).pack(fill="x")
        if initial:
            ttk.Button(self, text="Cancel", command=cancel).pack(side="bottom", pady=(6, 0))
        self.first()
        self.poll = self.after(80, self.drain)

    @staticmethod
    def blue():
        return dict(bg="#185dd1", fg="white", activebackground="#104eb4", activeforeground="white",
                    font=("Segoe UI", 11, "bold"), bd=0, pady=9, cursor="hand2")

    @staticmethod
    def note(parent, words):
        item = ttk.Label(parent, text=words, wraplength=410, justify="center", anchor="center")
        item.pack(fill="x", pady=5)
        return item

    def first(self):
        self.options.pack_forget()
        self.login.pack(fill="x")
        self.step.config(text="1 of 2    Account")
        self.heading.config(text="Choose your assistant" if self.initial else "Welcome to Airmate")
        self.account.check()

    def drain(self):
        while not self.events.empty():
            state = self.events.get()
            self.state = state
            self.message.config(text=MESSAGES[state])
            caption = {"checking": "Checking Codex…", "connected": "Continue with Codex",
                       "waiting": "Cancel sign-in", "missing": "Get Codex"}.get(state, "Sign in with Codex")
            self.primary.config(text=caption, state="disabled" if state == "checking" else "normal")
            self.retry.pack_forget()
            if state in ("missing", "signed-out", "failed", "api-key"):
                self.retry.pack(before=self.alternatives)
        self.poll = self.after(80, self.drain)

    def connect_account(self):
        if self.state == "connected":
            self.choose(1)
        elif self.state == "missing":
            if not webbrowser.open(INSTALL_URL):
                self.message.config(text=INSTALL_URL)
        elif self.state != "checking":
            self.account.check(login=self.state != "waiting")

    def position_changed(self, *_):
        self.size_option.config(state="disabled" if self.position.current() == 3 else "normal")

    def choose(self, provider):
        self.account.cancel()
        self.provider = provider
        self.step.config(text="2 of 2    Desktop")
        self.heading.config(text="Make Airmate yours")
        self.login.pack_forget()
        self.options.pack(fill="x")
        self.field.pack_forget()
        self.error.pack_forget()
        if provider == 2:
            self.field.pack(fill="x", before=self.row)
            self.model.focus_set()

    def complete(self):
        try:
            values = save_settings(self.provider, self.position.current(), self.small.get(),
                                   self.model.get(), self.startup.get())
        except Exception as exc:
            # Both filesystem errors and Windows shell COM failures need a visible explanation.
            self.error.config(text=str(exc))
            self.error.pack(before=self.save)
            return
        self.finish(values)

    def dispose_setup(self):
        self.after_cancel(self.poll)
        self.account.cancel()
        self.destroy()
