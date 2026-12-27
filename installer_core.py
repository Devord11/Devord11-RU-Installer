# -*- coding: utf-8 -*-
"""Логика установщика русификаторов Devord11 без tkinter.

Настройки установщика (выбранные папки игр и тема), поиск игр в Steam,
запуск игры и открытие папки. Использует общее ядро updater.py.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import updater


# --------------------------------------------------------------------------- #
#  Настройки установщика
# --------------------------------------------------------------------------- #
def settings_path() -> Path:
    return updater.data_dir() / "installer_settings.json"


def load_settings() -> dict:
    path = settings_path()
    data: dict = {}
    try:
        if path.is_file():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
    except (OSError, ValueError):
        data = {}
    raw_dirs = data.get("game_dirs")
    game_dirs: dict[str, str] = {}
    if isinstance(raw_dirs, dict):
        for key, value in raw_dirs.items():
            if key and value:
                game_dirs[str(key)] = str(value)
    theme = data.get("theme")
    if not isinstance(theme, str) or not theme:
        theme = "classic"
    return {"game_dirs": game_dirs, "theme": theme}


def save_settings(settings: dict) -> None:
    path = settings_path()
    raw_dirs = settings.get("game_dirs") if isinstance(settings, dict) else {}
    game_dirs = {}
    if isinstance(raw_dirs, dict):
        for key, value in raw_dirs.items():
            if key and value:
                game_dirs[str(key)] = str(value)
    payload = {
        "game_dirs": game_dirs,
        "theme": str(settings.get("theme") or "classic") if isinstance(settings, dict) else "classic",
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    tmp = path.with_suffix(".json.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def is_valid_game_dir(pack: updater.PackConfig, folder: str | Path | None) -> bool:
    if not folder:
        return False
    try:
        path = Path(folder)
        return path.is_dir() and (path / pack.exe_name).is_file()
    except OSError:
        return False


# --------------------------------------------------------------------------- #
#  Поиск Steam и папок игр
# --------------------------------------------------------------------------- #
def _read_registry_steam_path() -> str | None:
    if not sys.platform.startswith("win"):
        return None
    try:
        import winreg
    except ImportError:
        return None
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for key_path in (r"Software\Valve\Steam", r"SOFTWARE\WOW6432Node\Valve\Steam"):
            try:
                with winreg.OpenKey(root, key_path) as key:
                    for value_name in ("SteamPath", "InstallPath"):
                        try:
                            value, _ = winreg.QueryValueEx(key, value_name)
                        except OSError:
                            continue
                        if value:
                            candidate = Path(str(value).replace("\\", "/"))
                            if candidate.is_dir():
                                return str(candidate)
            except OSError:
                continue
    return None


def parse_library_folders(text: str) -> list[str]:
    paths: list[str] = []
    for match in re.finditer(r'"path"\s+"([^"]+)"', text or ""):
        raw = match.group(1).replace("\\\\", "\\")
        if raw and raw not in paths:
            paths.append(raw)
    return paths


def find_steam_libraries(steam_root: str | Path | None = None) -> list[Path]:
    roots: list[Path] = []
    if steam_root is not None:
        roots.append(Path(steam_root))
    else:
        registry_path = _read_registry_steam_path()
        if registry_path:
            roots.append(Path(registry_path))
        else:
            for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
                if base:
                    candidate = Path(base) / "Steam"
                    try:
                        if candidate.is_dir():
                            roots.append(candidate)
                            break
                    except OSError:
                        continue

    libraries: list[Path] = []
    seen: set[str] = set()

    def add_library(path: Path) -> None:
        try:
            if not path.is_dir():
                return
        except OSError:
            return
        key = str(path).replace("\\", "/").rstrip("/").casefold()
        if key not in seen:
            seen.add(key)
            libraries.append(path)

    for root in roots:
        add_library(root)
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                text = vdf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            for raw_path in parse_library_folders(text):
                add_library(Path(raw_path))
    return libraries


def detect_game_dirs(
    packs: dict[str, updater.PackConfig] | None = None,
    steam_root: str | Path | None = None,
) -> dict[str, str]:
    """Ищет папки игр в библиотеках Steam (по наличию exe игры)."""
    packs = packs or updater.PACKS
    found: dict[str, str] = {}
    for library in find_steam_libraries(steam_root):
        common = library / "steamapps" / "common"
        try:
            if not common.is_dir():
                continue
            subdirs = [item for item in common.iterdir() if item.is_dir()]
        except OSError:
            continue
        for pack in packs.values():
            if pack.key in found:
                continue
            for subdir in subdirs:
                try:
                    if (subdir / pack.exe_name).is_file():
                        found[pack.key] = str(subdir)
                        break
                except OSError:
                    continue
    return found


def resolve_game_dirs(
    packs: dict[str, updater.PackConfig] | None = None,
    settings: dict | None = None,
    steam_root: str | Path | None = None,
    detect: bool = True,
) -> dict[str, str]:
    """Возвращает папки игр: сохранённые вручную важнее найденных в Steam."""
    packs = packs or updater.PACKS
    settings = settings if settings is not None else load_settings()
    saved = settings.get("game_dirs") if isinstance(settings, dict) else {}
    if not isinstance(saved, dict):
        saved = {}
    detected = detect_game_dirs(packs, steam_root=steam_root) if detect else {}
    result: dict[str, str] = {}
    for key, pack in packs.items():
        manual = saved.get(key)
        if is_valid_game_dir(pack, manual):
            result[key] = str(manual)
        elif key in detected:
            result[key] = detected[key]
    return result


# --------------------------------------------------------------------------- #
#  Запуск игры и открытие папок
# --------------------------------------------------------------------------- #
def launch_game(game_dir: str | Path, exe_name: str) -> None:
    folder = Path(game_dir)
    exe = folder / exe_name
    if not exe.is_file():
        raise updater.InstallError(f"Исполняемый файл игры не найден: {exe}")
    try:
        subprocess.Popen([str(exe)], cwd=str(folder))
    except OSError as exc:
        raise updater.InstallError(f"Не удалось запустить игру: {exc}") from exc


def open_folder(path: str | Path) -> None:
    folder = Path(path)
    if not folder.is_dir():
        raise updater.InstallError(f"Папка не найдена: {folder}")
    try:
        os.startfile(str(folder))  # type: ignore[attr-defined]
    except OSError as exc:
        raise updater.InstallError(f"Не удалось открыть папку: {exc}") from exc
