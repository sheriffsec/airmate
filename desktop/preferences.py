"""Per-user preferences. Account credentials remain with the Codex CLI."""

import json
import os
from pathlib import Path
import tempfile

from menu import APP_ID, desktop_entry, windows_shortcut
from runtime import WINDOWS

PROVIDERS = ("Offline demo", "ChatGPT via Codex", "Ollama")
MODE_NAMES = ("Preview", "Guide me", "One app", "Control desktop")
POSITIONS = ("Top center", "Top left", "Top right", "Hidden")
DEFAULTS = {"provider": 0, "position": 0, "small": True, "model": ""}


def config_dir():
    if WINDOWS:
        return Path(os.getenv("APPDATA") or Path.home() / "AppData/Roaming")
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")


def preferences_path():
    return config_dir() / "airmate" / "preferences.json"


def read_settings():
    try:
        values = json.loads(preferences_path().read_text(encoding="utf-8"))
        if not isinstance(values, dict) or values.get("version") != 1:
            return None
        for key, default in DEFAULTS.items():
            if type(values.get(key)) is not type(default):
                return None
        if values["provider"] not in range(len(PROVIDERS)) or values["position"] not in range(len(POSITIONS)):
            return None
        return {key: values[key] for key in DEFAULTS}
    except (OSError, ValueError):
        return None


def write_file(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(content.encode("utf-8"))
    try:
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def startup_path():
    if WINDOWS:
        from win32com.shell import shell, shellcon
        return Path(shell.SHGetFolderPath(0, shellcon.CSIDL_STARTUP, 0, 0)) / "Airmate.lnk"
    return config_dir() / "autostart" / (APP_ID + ".desktop")


def startup_enabled():
    path = startup_path()
    if WINDOWS:
        return path.is_file()
    try:
        content = path.read_text(encoding="utf-8").lower().splitlines()
        return "hidden=true" not in content and "x-gnome-autostart-enabled=false" not in content
    except (OSError, ValueError):
        return False


def set_startup(enabled):
    path = startup_path()
    if not enabled:
        path.unlink(missing_ok=True)
    elif WINDOWS:
        path.parent.mkdir(parents=True, exist_ok=True)
        windows_shortcut(path)
    else:
        write_file(path, desktop_entry())


def save_settings(provider, position, small, model, startup):
    values = dict(provider=provider, position=position, small=small, model=model.strip())
    if provider == 2 and not values["model"]:
        raise ValueError("Enter the name of your installed Ollama vision model.")
    # Do not touch an existing startup entry unless the user changes the toggle.
    if startup != startup_enabled():
        set_startup(startup)
    write_file(preferences_path(), json.dumps(dict(version=1, **values), indent=2) + "\n")
    return values
