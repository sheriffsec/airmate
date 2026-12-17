"""Asynchronous Codex sign-in. Only a status code crosses the worker pipe."""

import os
from pathlib import Path
import subprocess
import sys
import threading

from runtime import PYTHON, ROOT, environment

INSTALL_URL = "https://developers.openai.com/codex/cli/"
MESSAGES = {
    "checking": "Checking for an existing Codex login…",
    "connected": "You’re signed in to Codex with ChatGPT.",
    "missing": "Install the Codex CLI, then check again. You can also try the demo.",
    "waiting": "Finish signing in with ChatGPT in your browser.",
    "signed-out": "Sign in through your browser to use ChatGPT.",
    "api-key": "Codex is using an API key. Airmate needs a ChatGPT login.",
    "failed": "Couldn’t connect. Run codex login in a terminal, then check again.",
}


class Account:
    def __init__(self, report):
        self.report = report
        self.proc = None

    def check(self, login=False):
        self.cancel()
        self.report("waiting" if login else "checking")
        try:
            command = [str(PYTHON), str(Path(__file__).resolve()), "login" if login else "check"]
            current = self.proc = subprocess.Popen(
                command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env=environment(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            self.report("failed")
            return

        def watch():
            with current.stdout:
                result = current.stdout.read().decode("ascii", errors="replace").strip()
            current.wait()
            current.stdin.close()
            if self.proc is current:
                self.report(result if result in MESSAGES else "failed")

        threading.Thread(target=watch, daemon=True).start()

    def cancel(self):
        proc, self.proc = self.proc, None
        if proc:
            proc.stdin.close()


def authenticate(login):
    from freefall.providers.chatgpt import child_env, find_codex, login_status

    cli = find_codex()
    if not cli:
        return "missing"
    status = login_status(cli)
    if login and status != "chatgpt":
        env = child_env(cli)
        for key in ("WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "XDG_CURRENT_DESKTOP",
                    "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY", "XDG_DATA_DIRS", "XDG_CONFIG_HOME"):
            if key in os.environ:
                env[key] = os.environ[key]
        with subprocess.Popen(
            [cli, "login"], env=env, cwd=Path.home(), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as proc:
            def on_close():
                os.read(0, 1)
                if proc.poll() is None:
                    proc.terminate()

            threading.Thread(target=on_close, daemon=True).start()
            try:
                proc.wait(timeout=240)
            except subprocess.TimeoutExpired:
                proc.kill()
                return "failed"
        status = login_status(cli)
        if status != "chatgpt":
            return "failed"
    if status == "chatgpt":
        return "connected"
    return status if status in ("api-key", "signed-out") else "failed"


if __name__ == "__main__":
    print(authenticate(sys.argv[1] == "login"), flush=True)
