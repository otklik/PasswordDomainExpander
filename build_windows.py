"""Build the portable Windows x64 GUI executable with PyInstaller."""

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

from build_release import source_contents


def build(output):
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or sys.maxsize < 2**32:
        raise SystemExit("Build on Windows with an x64 Python interpreter.")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(output)

    with tempfile.TemporaryDirectory(prefix="PDE-build-") as directory:
        stage = Path(directory)
        for name, data in source_contents().items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        exe_name = "PasswordDomainExpander"
        command = [
            sys.executable, "-m", "PyInstaller", "--onefile", "--windowed",
            "--name", exe_name, "--noupx", "--distpath", str(stage / "out"),
        ]
        for asset in ("rules.default.json", "apple_shared.json", "APPLE-LICENSE.md", "LICENSE", "THIRD-PARTY-NOTICES.txt"):
            command.extend(("--add-data", f"{asset}:."))
        command.append("app.py")
        env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(stage / "cache"))
        subprocess.run(command, cwd=stage, env=env, check=True)

        output.parent.mkdir(parents=True, exist_ok=True)
        executable = stage / "out" / f"{exe_name}.exe"
        with executable.open("rb") as source, output.open("xb") as target:
            try:
                shutil.copyfileobj(source, target)
            except OSError:
                target.close()
                output.unlink()
                raise


if __name__ == "__main__":
    default = Path(__file__).resolve().parent / "dist" / "PasswordDomainExpander-Windows-x64.exe"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=default, help="Path to a new executable")
    build(parser.parse_args().output)
