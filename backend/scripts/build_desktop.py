"""Freeze the backend and built frontend for the local desktop target."""

import os
import tomllib
from pathlib import Path

from PyInstaller.__main__ import run

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "desktop"


def main() -> None:
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Build the frontend before packaging the desktop app.")
    if os.getenv("GITHUB_REF_TYPE") == "tag":
        manifest = (DESKTOP / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
        version = tomllib.loads(manifest)["package"]["version"]
        if os.environ["GITHUB_REF_NAME"] != f"v{version}":
            raise SystemExit(f"The release tag must match the desktop version v{version}.")

    run([
        "--noconfirm",
        "--distpath", str(DESKTOP / "src-tauri"),
        "--workpath", str(DESKTOP / "build"),
        str(ROOT / "backend" / "scripts" / "desktop_server.spec"),
    ])


if __name__ == "__main__":
    main()
