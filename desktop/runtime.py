"""GTK-independent process lifecycle. Screens, prompts and PCM stay out of files and argv."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = sys.platform == "win32"
PYTHON = ROOT / (".venv/Scripts/python.exe" if WINDOWS else ".venv/bin/python")
WORKER = ROOT / "desktop/worker.py"
DEMO = "fake:demo"
MODES = ("dry-run", "guide", "background", "drive")
DESCRIPTIONS = (
    "Preview the actions Airmate would take. Nothing is clicked or typed.",
    "Get instructions and see highlighted areas on a snapshot. You stay in control.",
    "Act in one app through accessibility. Your mouse and keyboard stay free.",
    "Let Airmate move the pointer, type and switch apps. Keep watching while it works.",
)


def low_memory():
    """Default to smaller frames on small machines and under memory pressure."""
    override = os.getenv("FREEFALL_LOW_MEMORY")
    if override in ("1", "0"):
        return override == "1"
    if WINDOWS:
        import ctypes
        # MEMORYSTATUSEX contains two DWORDs followed by seven DWORDLONGs.
        buf = (ctypes.c_uint64 * 8)()
        buf[0] = ctypes.sizeof(buf)
        return bool(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(buf)) and (
            buf[1] <= 3 * 1024**3 or buf[2] < 1024**3
        ))
    try:
        mem = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        return int(mem["MemTotal"].split()[0]) <= 3 * 1024**2 or int(mem["MemAvailable"].split()[0]) < 1024**2
    except (OSError, ValueError, IndexError, KeyError):
        return False


def native_binary():
    name = "desktop-session.exe" if WINDOWS else "desktop-session"
    for folder in ("dist", "clients/target/release", "clients/target/debug"):
        path = ROOT / folder / name
        if path.is_file():
            return path
    return ROOT / "dist" / name


def environment():
    env = dict(os.environ)
    if low_memory():
        env.setdefault("OMP_NUM_THREADS", "1")
        env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.pop("PYTHONHOME", None)
    env["PYTHONPATH"] = str(ROOT / "src")
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["FREEFALL_APP_ID"] = "io.github.airmate.Desktop"
    env.setdefault("FREEFALL_MODELS_DIR", str(ROOT / ".models"))
    return env


def worker(option):
    return [str(PYTHON if PYTHON.exists() else sys.executable), str(WORKER), option]


def request(provider, mode, text, target=""):
    demo = provider == DEMO
    if demo:
        mode, target = "dry-run", ""
        text = text.strip() or "Show me the demo"
    if not text.strip() or len(text.encode()) > 8192:
        raise ValueError("Enter a request of up to 8192 bytes.")
    if mode == "drive" and target.strip():
        raise ValueError("Drive needs the whole screen. Choose Background to work in one app.")
    if mode == "background" and not target.strip():
        raise ValueError("Enter a running application name for Background.")
    if mode not in MODES or provider == "ollama:":
        raise ValueError("Choose a mode and enter an installed vision model name.")
    return dict(provider=provider, mode=mode, target=target.strip() or None, text=text.strip())


def disclosure(req, wayland):
    recipient = "OpenAI through your ChatGPT account" if req["provider"].startswith("chatgpt:") else (
        "Ollama at 127.0.0.1:11434. Use a local model if you want to keep data on this computer"
    )
    scope = "your full display"
    if req["target"]:
        scope = f"the windows and accessibility text of {req['target']}"
    if wayland and req["target"]:
        scope = f"the window you select and accessibility text of {req['target']}"
    details = f"Airmate will share your request and {scope} with {recipient}."
    if wayland and req["target"]:
        details += " Choose that same app in the window picker."
    if req["mode"] == "drive":
        details += " Input goes to the focused window. It can affect other apps and displays."
    stop = "Use the stop shortcut you bind in GNOME or KDE." if wayland else "Press Escape twice to stop."
    if WINDOWS:
        stop += " Escape may not reach Airmate in an administrator window."
    return details + "\n\n" + DESCRIPTIONS[MODES.index(req["mode"])] + (" " + stop if req["mode"] in MODES[2:] else "")


def recorder():
    if shutil.which("pw-record"):
        return ["pw-record", "--raw", "--rate", "16000", "--channels", "1", "--format", "s16", "-"]
    if shutil.which("parec"):
        return ["parec", "--raw", "--format=s16le", "--rate=16000", "--channels=1"]
    return ["arecord", "-q", "-t", "raw", "-r", "16000", "-c", "1", "-f", "S16_LE"]


class Job:
    def __init__(self, option, report, eco=None):
        self.report = report
        self.stopped = False
        env = environment()
        env["FREEFALL_LOW_MEMORY"] = "1" if (low_memory() if eco is None else eco) else "0"
        self.proc = subprocess.Popen(
            worker(option), stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, cwd=ROOT,
            start_new_session=not WINDOWS, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def start(self, req):
        self.write(req)
        threading.Thread(target=self.read, daemon=True).start()

    def write(self, obj):
        try:
            self.proc.stdin.write(json.dumps(obj).encode() + b"\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            self.stop()

    def read(self):
        complete = False
        try:
            for line in self.proc.stdout:
                event = json.loads(line)
                complete |= bool(event.keys() & {"error", "finished", "stopped"})
                self.report(self, event)
        except (OSError, ValueError):
            self.stop()
        finally:
            self.proc.stdout.close()
            self.proc.wait()
            self.proc.stdin.close()
            if not complete and not self.stopped:
                self.report(self, {"error": "The session ended unexpectedly. Run setup and try again."})
            self.report(self, {"exit": True})

    def stop(self):
        self.stopped = True
        self.proc.stdin.close()  # The Rust client lets go of keys and buttons on EOF.
        timer = threading.Timer(2, self.force_stop)
        timer.daemon = True
        timer.start()

    def force_stop(self):
        # Handles a blocked portal picker or a hung model process.
        if self.proc.poll() is None:
            try:
                if WINDOWS:
                    self.proc.terminate()
                else:
                    os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
