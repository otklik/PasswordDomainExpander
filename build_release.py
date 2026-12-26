"""Build an isolated source distribution from an explicit allowlist."""
import argparse
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

FILES = ("app.py", "appearance.py", "language.py", "workspace.py", "core.py", "README.md", "run.bat",
         ".gitignore", ".gitattributes", "AGENTS.md", "LICENSE", "SECURITY.md", "CHANGELOG.md",
         "build_windows.py", "build_release.py", "THIRD-PARTY-NOTICES.txt", "licenses/TCL-8.6.15.txt", "apple_catalog.py", "apple_shared.json", "APPLE-LICENSE.md",
         "tests/test_apple_catalog.py", "tests/test_workspace.py", "tests/test_ui.py")
SENSITIVE = re.compile(rb"(?i)(?:[a-z]:[\\/](?:users|repo)[\\/]|/[h]ome/|BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[a-z0-9]{30,}|github[_]pat_|AKIA[A-Z0-9]{16}|sk-[a-z0-9_-]{30,}|[\w.+-]+@[\w.-]+\.[a-z]{2,})")


def source_contents():
    root = Path(__file__).resolve().parent
    contents = {name: (root / name).read_bytes() for name in FILES}
    contents["rules.default.json"] = json.dumps({
        "version": 1, "rules": [{"name": "Example", "enabled": False,
                                "domains": ["https://example.org", "https://login.example.org"]}]
    }, indent=2).encode()
    for name, data in contents.items():
        # Keep the public bzip2 attribution verbatim in the CPython notice.
        checked = data
        if name == "THIRD-PARTY-NOTICES.txt":
            checked = data.replace(b"Julian Seward, jseward" + b"@acm.org", b"")
        if SENSITIVE.search(checked):
            raise ValueError(f"Review {name} before packaging")
    return contents


def build(output=None):
    root = Path(__file__).resolve().parent
    contents = source_contents()
    target = output or root / "dist" / "PasswordDomainExpander.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    if output is None and target.exists():
        target = target.with_name("PasswordDomainExpander-RU-EN.zip")
    with ZipFile(target, "x", ZIP_DEFLATED) as archive:
        for name, data in contents.items():
            archive.writestr(name, data)
    with ZipFile(target) as archive:
        assert set(archive.namelist()) == set(contents)
        assert archive.testzip() is None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Path to a new ZIP file")
    build(parser.parse_args().output)
