"""Smoke-test the exact same pipes and brain as the desktop without opening GTK."""

import sys
import threading

from runtime import DEMO, Job, request

done = threading.Event()
passed = False


def output(job, event):
    global passed
    if "exit" in event:
        done.set()
    else:
        print(event, flush=True)
        passed |= event.get("finished") == "done" and not event.get("warnings")


session = Job(DEMO, output)
session.start(dict(request(DEMO, "dry-run", ""), share=False, control=False))
if not done.wait(20):
    session.stop()
    sys.exit("Demo timed out")
sys.exit(0 if passed else 1)
