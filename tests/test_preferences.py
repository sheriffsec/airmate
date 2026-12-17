"""Setup is local, opt-in and independent of any real Codex session."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import account
from companion import placement
from preferences import preferences_path, read_settings, save_settings, startup_enabled, startup_path


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch("preferences.config_dir", return_value=Path(temp.name)))
        self.enterContext(patch("preferences.WINDOWS", False))

    def test_first_run_and_next_launch(self):
        self.assertIsNone(read_settings())
        self.assertFalse(startup_enabled())
        result = save_settings(1, 0, True, "", False)
        self.assertEqual(read_settings(), result)
        self.assertFalse(startup_path().exists())
        data = json.loads(preferences_path().read_text())
        self.assertEqual(set(data), {"version", "provider", "position", "small", "model"})
        preferences_path().write_text("not valid")
        self.assertIsNone(read_settings())

    def test_autostart_toggle(self):
        save_settings(0, 1, False, "", True)
        self.assertTrue(startup_enabled())
        content = startup_path().read_text(encoding="utf-8")
        self.assertIn('Exec="', content)
        self.assertIn("Name=Airmate", content)
        self.assertNotIn("--drive", content)
        save_settings(0, 1, False, "", False)
        self.assertFalse(startup_path().exists())

    def test_windows_startup(self):
        path = preferences_path().parent.parent / "Startup" / "Airmate.lnk"
        with patch("preferences.WINDOWS", True), patch("preferences.startup_path", return_value=path), patch(
            "preferences.windows_shortcut", side_effect=lambda p: p.touch()
        ) as shortcut:
            save_settings(0, 0, True, "", True)
            shortcut.assert_called_once_with(path)
            self.assertTrue(startup_enabled())
            save_settings(0, 0, True, "", False)
            self.assertFalse(path.exists())

    def test_ollama_requires_model_before_registering_startup(self):
        with self.assertRaises(ValueError):
            save_settings(2, 0, True, "  ", True)
        self.assertIsNone(read_settings())
        self.assertFalse(startup_path().exists())

    def test_placement(self):
        self.assertEqual(placement(0, 32, 1100, 52, 0), (524, 38))
        self.assertEqual(placement(-1920, 24, 1920, 52, 0), (-986, 30))
        self.assertEqual(placement(0, 0, 1920, 72, 1), (14, 6))
        self.assertEqual(placement(0, 0, 1920, 72, 2), (1834, 6))

    def test_no_login_during_status_check(self):
        with patch("freefall.providers.chatgpt.find_codex", return_value="/test/codex"), patch(
            "freefall.providers.chatgpt.login_status", return_value="signed-out"
        ), patch("account.subprocess.Popen") as start:
            self.assertEqual(account.authenticate(False), "signed-out")
            start.assert_not_called()

    def test_login_only_starts_trusted_cli(self):
        with patch("freefall.providers.chatgpt.find_codex", return_value="/test/codex"), patch(
            "freefall.providers.chatgpt.login_status", side_effect=["signed-out", "chatgpt"]
        ), patch("freefall.providers.chatgpt.child_env", return_value={}), patch(
            "account.subprocess.Popen"
        ) as start, patch("account.threading.Thread"), patch.dict(os.environ, OPENAI_API_KEY="unused"):
            self.assertEqual(account.authenticate(True), "connected")
            self.assertEqual(start.call_args.args[0], ["/test/codex", "login"])
            self.assertNotIn("OPENAI_API_KEY", start.call_args.kwargs["env"])
            self.assertEqual(start.call_args.kwargs["stdout"], subprocess.DEVNULL)
            self.assertEqual(start.call_args.kwargs["stderr"], subprocess.DEVNULL)

    def test_cli_missing_or_signed_in(self):
        with patch("freefall.providers.chatgpt.find_codex", side_effect=[None, "/test/codex"]), patch(
            "freefall.providers.chatgpt.login_status", return_value="chatgpt"
        ), patch("account.subprocess.Popen") as start:
            self.assertEqual(account.authenticate(False), "missing")
            self.assertEqual(account.authenticate(True), "connected")
            start.assert_not_called()
