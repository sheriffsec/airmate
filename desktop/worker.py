"""One ephemeral, authenticated loopback brain and its native client."""

import asyncio
import base64
import io
import json
import math
import os
import secrets
import subprocess
import sys
import tempfile

from runtime import native_binary


def emit(**event):
    print(json.dumps(event), flush=True)


class Guide:
    """Paint on a copy of the exact frame the model saw, in memory only."""

    def __init__(self):
        self.seq = None
        self.image = None

    def __call__(self, frame, command):
        from PIL import Image, ImageDraw

        a = command.args
        if command.verb == "clear":
            self.image = None
            emit(preview="")
            return
        if self.seq != frame.seq or self.image is None:
            self.seq = frame.seq
            self.image = Image.open(io.BytesIO(frame.jpeg)).convert("RGB")
        draw = ImageDraw.Draw(self.image)
        for color, width in (("#182744", 9), ("#ffbb31", 5)):
            if command.verb == "highlight":
                x, y = a["x"], a["y"]
                draw.rectangle((x, y, x + a["w"], y + a["h"]), outline=color, width=width)
            elif command.verb == "circle":
                x, y, r = a["x"], a["y"], a["r"]
                draw.ellipse((x - r, y - r, x + r, y + r), outline=color, width=width)
            elif command.verb == "arrow":
                x, y = a["x2"], a["y2"]
                angle = math.atan2(a["y1"] - y, a["x1"] - x)
                draw.line((a["x1"], a["y1"], x, y), fill=color, width=width)
                for delta in (-0.52, 0.52):
                    end = (x + 24 * math.cos(angle + delta), y + 24 * math.sin(angle + delta))
                    draw.line([(x, y), end], fill=color, width=width)
        data = io.BytesIO()
        self.image.save(data, "JPEG", quality=88)
        emit(preview=base64.b64encode(data.getvalue()).decode("ascii"))


async def run(provider, data_dir):
    from websockets.asyncio.server import serve
    from freefall.config import Config
    from freefall.providers.chatgpt import find_codex, login_status
    from freefall.server import Hub

    cli = ""
    if provider.startswith("chatgpt:"):
        cli = find_codex()
        if not cli:
            raise ValueError("Install the Codex CLI in a trusted directory, then run codex login.")
        if login_status(cli) != "chatgpt":
            raise ValueError("Run codex login and choose Sign in with ChatGPT.")
    elif provider.startswith("ollama:"):
        # The consent dialog describes exactly this endpoint.
        os.environ["FREEFALL_OLLAMA_BASE_URL"] = "http://127.0.0.1:11434/v1"
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    elif provider != "fake:demo":
        raise ValueError("Choose the offline demo, ChatGPT or Ollama.")
    cfg = Config(provider=provider, decider="local", stt="off", data_dir=data_dir, app_notes=False, codex_bin=cli)
    if os.environ.get("FREEFALL_LOW_MEMORY") == "1":
        cfg.ring_size = 2
        cfg.fps = 1.5
    cfg.desktop_guide = Guide()
    token = secrets.token_hex(32)
    hub = Hub(cfg, owner_token=token)
    client = native_binary()
    if not client.is_file():
        raise ValueError("Run Setup.cmd first." if os.name == "nt" else "Build the Linux client with ./setup first.")
    async with serve(hub.websocket, "127.0.0.1", 0, max_size=8 << 20, origins=[None]) as server:
        port = server.sockets[0].getsockname()[1]
        env = dict(os.environ, FREEFALL_OWNER_TOKEN=token, FREEFALL_OWNER_BRAIN=f"ws://127.0.0.1:{port}/v1/session")
        # The desktop window owns stdin. Keep all output serialized here, including Guide frames.
        child = await asyncio.create_subprocess_exec(
            str(client), env=env, stdin=sys.stdin.buffer, stdout=asyncio.subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            async for line in child.stdout:
                emit(**json.loads(line))
            return await child.wait()
        finally:
            if child.returncode is None:
                child.terminate()
                await child.wait()


async def transcribe():
    from freefall.audio.local_speech import LocalTranscription, downloaded

    model = downloaded()
    if not model:
        setup = "Setup.cmd --voice" if os.name == "nt" else "./setup --voice"
        raise ValueError(f"Local dictation needs a speech model. Run {setup} first.")
    pcm = sys.stdin.buffer.read(16000 * 2 * 45)
    if len(pcm) < 6400:
        raise ValueError("No microphone audio received. Check your input in Sound settings.")
    text = await LocalTranscription(model).transcribe(pcm, 16000)
    if not text:
        raise ValueError("No words detected. Try speaking again.")
    emit(transcript=text)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "--dictate":
            asyncio.run(transcribe())
        else:
            with tempfile.TemporaryDirectory(prefix="airmate-") as folder:
                sys.exit(asyncio.run(run(sys.argv[1], folder)))
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        emit(error=str(exc))
        sys.exit(1)
