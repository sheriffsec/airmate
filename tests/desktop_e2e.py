"""Run the actual desktop session and model adapter on a fresh, isolated Xvfb display."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def process(args, env, **kwargs):
    child = subprocess.Popen(args, env=env, cwd=ROOT, **kwargs)
    try:
        yield child
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=5)


def test_session(mode, env):
    # Inject a response only in the test interpreter. No hosted model or local server.
    adapter = """
import asyncio, os, sys, tempfile
from freefall.providers.openai_compatible import OpenAICompatibleProvider
from worker import run

async def stream(self, *args, **kwargs):
    assert kwargs["images"]
    self.timing.mark_token()
    width = kwargs["images"][-1].width
    assert width == (512 if os.getenv("FREEFALL_LOW_MEMORY") == "1" else 1024), width
    yield sys.argv[1].replace("185 133", "92 66").replace("112 111 200 42", "56 55 100 21") if width == 512 else sys.argv[1]
    self.timing.mark_done()
OpenAICompatibleProvider.stream = stream
with tempfile.TemporaryDirectory() as d:
    sys.exit(asyncio.run(run("ollama:fixture", d)))
"""
    line = 'click 185 133\ntype "Orbit"\ndone "typed"\n'
    if mode == "guide":
        line = 'highlight 112 111 200 42\nsay "The name field is here."\ndone "marked"\n'
    with process([sys.executable, "-c", adapter, line], env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
        req = dict(provider="ollama:fixture", mode=mode, text="Help me with the name field",
                   share=True, control=mode == "drive", target=None)
        print(json.dumps(req), file=child.stdin, flush=True)
        events = []
        for data in child.stdout:
            event = json.loads(data)
            print(mode, str(event)[:130], flush=True)
            events.append(event)
            if "confirm" in event:
                print(json.dumps({"id": event["id"], "approved": True}), file=child.stdin, flush=True)
        assert child.wait(timeout=5) == 0
        assert events[-1].get("finished") == "done" and not events[-1]["warnings"]
        if mode == "guide":
            assert any("preview" in event for event in events)


def main():
    env = dict(os.environ, XDG_SESSION_TYPE="x11", GDK_BACKEND="x11", GTK_A11Y="none", NO_AT_BRIDGE="1",
               PYTHONPATH=f"{ROOT}/src:{ROOT}/desktop")
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DBUS_SESSION_BUS_ADDRESS"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory() as tmp, process(
        ["Xvfb", "-displayfd", "1", "-nolisten", "tcp", "-screen", "0", "1024x768x24"], env, stdout=subprocess.PIPE
    ) as server:
        display = server.stdout.readline().strip()
        if not display.isdigit():
            raise RuntimeError("No virtual display")
        env["DISPLAY"] = ":" + display.decode()
        state = Path(tmp) / "fixture.json"
        with process(["/usr/bin/python3", "clients/linux/fixtures/gtk_fixture.py", str(state)], env, stdout=subprocess.PIPE) as fixture:
            assert fixture.stdout.readline().strip() == b"READY"
            time.sleep(0.3)
            for mode in ("dry-run", "guide", "drive"):
                test_session(mode, env)
                assert json.loads(state.read_text())["name"] == ("Orbit" if mode == "drive" else "")


if __name__ == "__main__":
    main()
