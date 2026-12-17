"""Offline checks for both launchers. No real display or microphone."""

import io
import os
import tempfile
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from runtime import DEMO, disclosure, low_memory, request
from storage import sizes
from companion import FRAMES, SPRITES, STATES, expression
from freefall.providers.windows_codex import safe_acl
from worker import Guide
from menu import APP_ID, install, install_windows
from freefall.commands import parse_line
from freefall.platforms import local_platform
from freefall.types import Frame


class DesktopTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux launcher")
    def test_shortcuts_and_existing_command(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp, XDG_DATA_HOME=tmp), patch("builtins.print"):
            root = Path(tmp)
            command = root / ".local/bin/airmate"
            with patch("menu.ROOT", root / "My Apps"):
                install()
                install()
                self.assertEqual(command.readlink(), root / "My Apps/airmate")
                entry = root / "applications" / (APP_ID + ".desktop")
                self.assertIn(f'Exec="{root}/My Apps/airmate"', entry.read_text())
                command.unlink()
                command.write_text("another program")
                install()
                self.assertEqual(command.read_text(), "another program")

    def test_windows_menu_points_to_desktop(self):
        client, api = MagicMock(), MagicMock()
        programs = Path("Home with spaces") / "Programs"
        api.shell.SHGetFolderPath.return_value = str(programs)
        root = Path("Apps") / "Air Mate"
        with patch.dict(sys.modules, {"win32com.client": client, "win32com.shell": api}), patch("menu.ROOT", root), patch("builtins.print"):
            install_windows()
        create = client.Dispatch.return_value.CreateShortcut
        create.assert_called_once_with(str(programs / "Airmate.lnk"))
        self.assertEqual(create.return_value.TargetPath, str(root / ".venv/Scripts/pythonw.exe"))
        self.assertEqual(create.return_value.Arguments, f'"{root / "desktop/windows_ui.py"}"')
        create.return_value.Save.assert_called_once_with()

    def test_local_platform(self):
        self.assertEqual(local_platform(), "windows" if sys.platform == "win32" else "linux")

    def test_low_memory_auto_and_overrides(self):
        with patch("runtime.WINDOWS", False), patch.dict(os.environ, FREEFALL_LOW_MEMORY="auto"):
            for total, free, expected in [(2, 1, True), (8, 0.5, True), (8, 4, False)]:
                info = f"MemTotal: {int(total * 1024**2)} kB\nMemAvailable: {int(free * 1024**2)} kB"
                with patch.object(Path, "read_text", return_value=info):
                    self.assertEqual(low_memory(), expected)
            for mode in ("0", "1"):
                os.environ["FREEFALL_LOW_MEMORY"] = mode
                self.assertEqual(low_memory(), mode == "1")

    def test_codex_windows_permissions(self):
        sid = "current-user"
        self.assertTrue(safe_acl(sid, sid, [((0, 0), 0x1f01ff, sid), ((0, 0), 0x1200a9, "users")]))
        self.assertFalse(safe_acl(sid, sid, None))
        self.assertFalse(safe_acl(sid, sid, [((0, 0), 2, "everyone")]))
        self.assertFalse(safe_acl("other", sid, []))

    def test_character(self):
        for status, state in (("Ready", "ready"), ("Starting…", "work"), ("Listening…", "listen"),
                              ("Waiting for approval", "approve"), ("Done", "done"), ("Request failed", "error")):
            self.assertEqual(expression(status), state)
        for state in STATES:
            frames = set()
            for i in range(FRAMES):
                with Image.open(SPRITES / f"{state}-{i}.png") as image:
                    self.assertEqual(image.size, (96, 96))
                    self.assertEqual(image.getpixel((0, 0))[3], 0)
                    frames.add(image.tobytes())
            self.assertGreaterEqual(len(frames), 6)

    def test_storage_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in (".models/test", ".venv", "clients/target/release", "src"):
                (root / folder).mkdir(parents=True)
                (root / folder / "dummy").write_bytes(b"abc")
            totals = sizes(root)
            self.assertEqual(totals["Speech models"], 3)
            self.assertEqual(totals["Developer builds"], 3)
            self.assertEqual(sum(totals.values()), 12)

    def test_demo_cannot_share_or_act(self):
        req = request(DEMO, "drive", "", "editor")
        self.assertIsNone(req["target"])
        self.assertEqual(req["mode"], "dry-run")
        self.assertNotIn("control", req)
        self.assertNotIn("share", req)

    def test_no_unbound_background_or_window_drive(self):
        for mode, app in (("background", " "), ("drive", "editor")):
            with self.assertRaises(ValueError):
                request("chatgpt:", mode, "hi", app)

    def test_disclosure(self):
        req = request("chatgpt:", "background", "hi", "editor")
        self.assertIn("OpenAI", disclosure(req, True))
        self.assertIn("editor", disclosure(req, True))
        self.assertIn("Escape twice", disclosure(req, False))
        self.assertIn("127.0.0.1", disclosure(request("ollama:vision", "guide", "hi"), True))

    def test_guide_draws_on_exact_frame(self):
        jpeg = io.BytesIO()
        Image.new("RGB", (200, 100), "white").save(jpeg, "JPEG")
        guide = Guide()
        frame = Frame(jpeg.getvalue(), 200, 100, 0, seq=1)
        with patch("worker.emit") as output:
            for command in ("highlight 10 20 80 30", "circle 40 50 20", "arrow 10 10 60 60"):
                guide(frame, parse_line(command))
                self.assertTrue(output.call_args.kwargs["preview"])
            self.assertNotEqual(guide.image.getpixel((10, 20)), (255, 255, 255))
            guide(frame, parse_line("clear"))
            self.assertIsNone(guide.image)
            output.assert_called_with(preview="")
