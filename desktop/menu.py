"""Install per-user Airmate shortcuts without changing the system PATH."""

import os
from pathlib import Path
from runtime import ROOT

APP_ID = "io.github.airmate.Desktop"


def install_command():
    directory = Path.home() / ".local/bin"
    directory.mkdir(parents=True, exist_ok=True)
    command = directory / "airmate"
    target = ROOT / "airmate"
    try:
        command.symlink_to(target)
    except FileExistsError:
        if not command.is_symlink() or command.readlink() != target:
            print(f"Kept existing command at {command}. Use {target} to launch Airmate.")
            return
    print(f"Installed {command}")
    if str(directory) not in os.get_exec_path():
        print(f"Add {directory} to PATH to run airmate from any folder.")


def windows_shortcut(path):
    from win32com.client import Dispatch

    shortcut = Dispatch("WScript.Shell").CreateShortcut(str(path))
    shortcut.TargetPath = str(ROOT / ".venv/Scripts/pythonw.exe")
    shortcut.Arguments = f'"{ROOT / "desktop/windows_ui.py"}"'
    shortcut.WorkingDirectory = str(ROOT)
    shortcut.Description = "Airmate desktop assistant"
    shortcut.Save()


def install_windows():
    from win32com.shell import shell, shellcon

    programs = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PROGRAMS, 0, 0))
    path = programs / "Airmate.lnk"
    windows_shortcut(path)
    print(f"Installed {path}")


def desktop_entry():
    launcher = str(ROOT / "airmate")
    if any(ch in launcher for ch in '\n\r'):
        raise ValueError("Choose a checkout path without newlines.")
    # Desktop Entry Exec quoting also interprets field codes such as %f.
    for char in ('\\', '"', '$', '`'):
        launcher = launcher.replace(char, '\\\\' + char)
    launcher = launcher.replace('%', '%%')
    return f"""[Desktop Entry]
Type=Application
Name=Airmate
Comment=Guide and control your desktop with text or voice
Exec="{launcher}"
Icon={ROOT}/desktop/airmate.svg
Categories=Utility;Accessibility;
Terminal=false
StartupNotify=true
"""


def install():
    if os.name == "nt":
        install_windows()
        return
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    applications = data / "applications"
    applications.mkdir(parents=True, exist_ok=True)
    entry = applications / (APP_ID + ".desktop")
    entry.write_text(desktop_entry(), encoding="utf-8")
    print(f"Installed {entry}")
    install_command()


if __name__ == "__main__":
    install()
