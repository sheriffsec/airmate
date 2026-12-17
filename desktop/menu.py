"""Install a per-user app entry for GNOME's portal registry and app search."""

import os
from pathlib import Path
from runtime import ROOT

APP_ID = "io.github.airmate.Desktop"


def install():
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    applications = data / "applications"
    applications.mkdir(parents=True, exist_ok=True)
    launcher = str(ROOT / "airmate")
    if any(ch in launcher for ch in '\n\r'):
        raise ValueError("Choose a checkout path without newlines.")
    # Desktop Entry Exec quoting also interprets field codes such as %f.
    for char in ('\\', '"', '$', '`'):
        launcher = launcher.replace(char, '\\\\' + char)
    launcher = launcher.replace('%', '%%')
    entry = applications / (APP_ID + ".desktop")
    entry.write_text(f"""[Desktop Entry]
Type=Application
Name=Airmate
Comment=Guide and control your desktop with text or voice
Exec="{launcher}"
Icon={ROOT}/desktop/airmate.svg
Categories=Utility;Accessibility;
Terminal=false
StartupNotify=true
""")
    print(f"Installed {entry}")


if __name__ == "__main__":
    install()
