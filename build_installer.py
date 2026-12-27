# -*- coding: utf-8 -*-
"""Сборка Devord11-RU-Installer.exe одной командой: python build_installer.py"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXE_NAME = "Devord11-RU-Installer"


def main() -> int:
    icon = ROOT / "assets" / "installer.ico"
    logo = ROOT / "assets" / "installer.png"
    version_file = ROOT / "installer_version_info.txt"
    for required in (icon, logo, version_file, ROOT / "installer.py"):
        if not required.is_file():
            print(f"Не найден обязательный файл: {required}")
            return 1
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        EXE_NAME,
        "--icon",
        str(icon),
        "--version-file",
        str(version_file),
        "--add-data",
        f"{icon};assets",
        "--add-data",
        f"{logo};assets",
        str(ROOT / "installer.py"),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0:
        print("Сборка не удалась.")
        return result.returncode
    exe = ROOT / "dist" / f"{EXE_NAME}.exe"
    shutil.rmtree(ROOT / "build", ignore_errors=True)
    spec = ROOT / f"{EXE_NAME}.spec"
    try:
        spec.unlink()
    except OSError:
        pass
    if not exe.is_file():
        print("PyInstaller завершился без ошибок, но exe не найден.")
        return 1
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    print(f"Готово: {exe}")
    print(f"Размер: {exe.stat().st_size} байт")
    print(f"SHA-256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
