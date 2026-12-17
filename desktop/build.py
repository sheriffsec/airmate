"""Build the platform helper without keeping a second copy of every Rust crate."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from runtime import ROOT, WINDOWS, low_memory, native_binary


def build():
    name = native_binary().name
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    args = ["cargo", "build", "--locked", "--release", "-p", "desktop-session",
            "--manifest-path", str(ROOT / "clients/Cargo.toml")]
    if "--pipewire" in sys.argv:
        args += ["--features", "pipewire"]
    if low_memory():
        args += ["--jobs", "1"]
    env = os.environ.copy()
    env.setdefault("CARGO_BUILD_JOBS", "2")
    env.setdefault("CARGO_PROFILE_RELEASE_LTO", "false")
    env.setdefault("CARGO_PROFILE_RELEASE_CODEGEN_UNITS", "8")
    # Build on the project's filesystem. /tmp can be backed by RAM.
    with tempfile.TemporaryDirectory(dir=dist, prefix="build-") as target:
        subprocess.run(args + ["--target-dir", target], env=env, cwd=ROOT, check=True)
        os.replace(Path(target) / "release" / name, dist / name)


if __name__ == "__main__":
    if not shutil.which("cargo"):
        sys.exit("Install the stable Rust toolchain with Cargo and reopen the terminal.")
    if WINDOWS and "--pipewire" in sys.argv:
        sys.exit("PipeWire is a Linux option.")
    build()
