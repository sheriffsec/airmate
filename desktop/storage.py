"""Report logical file sizes without following symlinks or touching user caches."""

import os
from pathlib import Path
import shutil

from runtime import ROOT

MIB = 1024**2


def sizes(root):
    labels = {
        ".models": "Speech models",
        ".venv": "Python environment",
        "dist": "Compiled helpers and archives",
        "clients/target": "Developer builds",
        ".scratch": "Test files",
        ".git": "Local Git history",
    }
    totals = {}
    for folder, _, files in os.walk(root):
        directory = Path(folder)
        rel = directory.relative_to(root).as_posix()
        name = next((value for key, value in labels.items() if rel == key or rel.startswith(key + "/")), "Source and other files")
        for file in files:
            path = directory / file
            try:
                if not path.is_symlink():
                    totals[name] = totals.get(name, 0) + path.stat().st_size
            except FileNotFoundError:
                continue
    return totals


if __name__ == "__main__":
    totals = sizes(ROOT)
    print("Airmate folder (file sizes, including local development files)")
    for item, size in sorted(totals.items()):
        print(f"{item:<35}{size / MIB:>9.1f} MiB")
    print(f"{'Total':<35}{sum(totals.values()) / MIB:>9.1f} MiB")
    print(f"{'Free on this drive':<35}{shutil.disk_usage(ROOT).free / 1024**3:>9.2f} GiB")
    print("External caches, custom model folders, Codex and Ollama are excluded.")
