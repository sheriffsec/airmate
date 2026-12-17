"""Bundle only tracked runtime files and the compiled helper for one target."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def package(target):
    windows = target == "windows"
    binary = "dist/desktop-session" + (".exe" if windows else "")
    launchers = {"Setup.cmd", "Airmate.cmd"} if windows else {"setup", "airmate"}
    include = launchers | {"LICENSE", "README.md", "pyproject.toml"}
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    files = [p for p in tracked if p in include or p.startswith(("src/freefall/", "desktop/"))]
    if not include.issubset(files):
        raise SystemExit("Missing runtime files in the Git index")
    files.append(binary)
    if windows:
        output = ROOT / "dist/Airmate-Windows-x64.zip"
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for path in files:
                name = "Airmate/" + path
                if path.endswith(".cmd"):
                    content = (ROOT / path).read_text().replace("\n", "\r\n")
                    bundle.writestr(name, content)
                else:
                    bundle.write(ROOT / path, name)
    else:
        output = ROOT / "dist/Airmate-Linux-x64.tar.gz"
        with tarfile.open(output, "w:gz") as bundle:
            for path in files:
                src = ROOT / path
                info = bundle.gettarinfo(str(src), arcname="airmate/" + path)
                info.mode = 0o755 if path in launchers or path == binary else 0o644
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                with src.open("rb") as data:
                    bundle.addfile(info, data)
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("linux", "windows"))
    package(parser.parse_args().target)
