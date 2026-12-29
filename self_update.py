# -*- coding: utf-8 -*-
"""Проверка и установка обновлений самого установщика из GitHub-релизов.

Использует общее ядро updater.py для скачивания и проверки SHA-256.
Замена запущенного exe: переименование текущего файла в *.exe.old,
копирование нового на его место и запуск новой версии; старая версия
удаляется при следующем запуске.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import updater

APP_VERSION = "1.0.2"
UPDATE_REPO = "Devord11/Devord11-RU-Installer"
RELEASES_PAGE = f"https://github.com/{UPDATE_REPO}/releases"
USER_AGENT = "Devord11-RU-Installer"
OLD_SUFFIX = ".old"


class SelfUpdateError(Exception):
    """Ошибка проверки или установки обновления установщика."""


@dataclass
class UpdateAsset:
    name: str
    size: int
    download_url: str
    digest: str = ""

    @property
    def sha256(self) -> str:
        value = (self.digest or "").strip().lower()
        if value.startswith("sha256:"):
            candidate = value.split(":", 1)[1].strip()
            if re.fullmatch(r"[0-9a-f]{64}", candidate):
                return candidate
        return ""


@dataclass
class UpdateRelease:
    repo: str
    tag: str
    version: str
    title: str
    notes: str
    html_url: str
    published_at: str
    asset: UpdateAsset | None
    sha256: str = ""


def parse_version(text: str) -> tuple[int, ...]:
    raw = str(text or "").strip().lstrip("vV")
    match = re.match(r"(\d+(?:\.\d+)*)", raw)
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(candidate: str, current: str = APP_VERSION) -> bool:
    """True, если версия candidate строго новее current (сравнение по числам)."""
    left = list(parse_version(candidate))
    right = list(parse_version(current))
    length = max(len(left), len(right))
    left += [0] * (length - len(left))
    right += [0] * (length - len(right))
    return tuple(left) > tuple(right)


def _sha256_from_notes(notes: str) -> str:
    match = re.search(r"SHA-?256[:\s`*]+([0-9a-fA-F]{64})", notes or "")
    return match.group(1).lower() if match else ""


def _parse_asset(raw_assets) -> UpdateAsset | None:
    assets: list[UpdateAsset] = []
    for item in raw_assets or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        name = str(item.get("name"))
        if not name.lower().endswith(".exe"):
            continue
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        assets.append(
            UpdateAsset(
                name=name,
                size=size,
                download_url=str(item.get("browser_download_url") or ""),
                digest=str(item.get("digest") or ""),
            )
        )
    if not assets:
        return None
    preferred = "Devord11-RU-Installer.exe".lower()
    for asset in assets:
        if asset.name.lower() == preferred:
            return asset
    return assets[0]


def parse_update_release(repo: str, data) -> UpdateRelease:
    if not isinstance(data, dict) or data.get("draft"):
        raise SelfUpdateError("GitHub вернул неожиданный ответ.")
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    if not tag:
        raise SelfUpdateError("Не удалось определить версию обновления.")
    asset = _parse_asset(data.get("assets"))
    notes = str(data.get("body") or "")
    sha256 = (asset.sha256 if asset is not None else "") or _sha256_from_notes(notes)
    html_url = str(data.get("html_url") or "") or f"https://github.com/{repo}/releases/tag/{tag}"
    return UpdateRelease(
        repo=repo,
        tag=tag,
        version=tag.lstrip("vV") or tag,
        title=str(data.get("name") or tag),
        notes=notes,
        html_url=html_url,
        published_at=str(data.get("published_at") or ""),
        asset=asset,
        sha256=sha256,
    )


def fetch_latest_update(
    repo: str = UPDATE_REPO,
    timeout: float = 15.0,
    api_base: str = "https://api.github.com",
) -> UpdateRelease:
    url = f"{api_base.rstrip('/')}/repos/{repo}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise SelfUpdateError("Релиз обновлений установщика не найден на GitHub.") from exc
        if exc.code in (403, 429):
            raise SelfUpdateError("GitHub временно ограничил запросы. Попробуйте позже.") from exc
        raise SelfUpdateError(f"GitHub вернул ошибку {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SelfUpdateError("Не удалось связаться с GitHub. Проверьте подключение к интернету.") from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise SelfUpdateError("GitHub вернул неожиданный ответ.") from exc
    return parse_update_release(repo, data)


def check_update(
    current: str = APP_VERSION,
    repo: str = UPDATE_REPO,
    timeout: float = 15.0,
    api_base: str = "https://api.github.com",
    fetcher=None,
) -> UpdateRelease | None:
    """Возвращает свежий релиз, если он новее current, иначе None."""
    fetch = fetcher or fetch_latest_update
    release = fetch(repo, timeout=timeout, api_base=api_base)
    if is_newer(release.tag, current):
        return release
    return None


def download_update(release: UpdateRelease, dest_dir=None, progress=None, cancel=None) -> Path:
    """Скачивает EXE-файл обновления и сверяет SHA-256. Возвращает путь к файлу."""
    asset = release.asset
    if asset is None or not asset.download_url:
        raise SelfUpdateError("В релизе обновления нет EXE-файла установщика.")
    folder = Path(dest_dir) if dest_dir else (updater.data_dir() / "updates")
    folder.mkdir(parents=True, exist_ok=True)
    safe_name = Path(asset.name).name
    if not safe_name.lower().endswith(".exe"):
        safe_name = "Devord11-RU-Installer.exe"
    expected = release.sha256 or asset.sha256
    download_asset = updater.ReleaseAsset(
        name=safe_name,
        size=asset.size,
        download_url=asset.download_url,
        digest=("sha256:" + expected) if expected else asset.digest,
    )
    try:
        target = updater.download_asset(
            download_asset,
            folder,
            progress=progress,
            cancel=cancel,
            stage=updater.STAGE_DOWNLOAD,
        )
    except updater.UpdateError as exc:
        raise SelfUpdateError(str(exc)) from exc
    if expected:
        try:
            actual = updater.sha256_file(target, cancel=cancel)
        except updater.UpdateError as exc:
            raise SelfUpdateError(str(exc)) from exc
        if actual.lower() != expected.lower():
            try:
                target.unlink()
            except OSError:
                pass
            raise SelfUpdateError("Файл обновления скачан с ошибкой (не совпала контрольная сумма).")
    return target


def can_self_replace() -> bool:
    """True, если установщик запущен как собранный exe и может заменить сам себя."""
    return bool(getattr(sys, "frozen", False)) and Path(sys.executable).is_file()


def executable_path(current_exe=None) -> Path | None:
    if current_exe is not None:
        return Path(current_exe)
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    return None


def old_executable_path(current_exe=None) -> Path | None:
    current = executable_path(current_exe)
    if current is None:
        return None
    return current.with_name(current.name + OLD_SUFFIX)


def replace_running_exe(new_exe, current_exe=None) -> Path:
    """Заменяет текущий exe новой версией. Возвращает путь к старому файлу (*.old)."""
    new = Path(new_exe)
    if not new.is_file():
        raise SelfUpdateError("Файл новой версии не найден.")
    current = executable_path(current_exe)
    if current is None or not current.is_file():
        raise SelfUpdateError("Не удалось определить путь к текущему установщику.")
    old = current.with_name(current.name + OLD_SUFFIX)
    if old.exists():
        try:
            old.unlink()
        except OSError:
            pass
    try:
        os.replace(current, old)
    except OSError as exc:
        raise SelfUpdateError(
            f"Не удалось заменить файл установщика (возможно, нет прав на запись): {exc}"
        ) from exc
    try:
        shutil.copyfile(new, current)
    except OSError as exc:
        # откатываем переименование, чтобы установщик остался рабочим
        try:
            if old.exists() and not current.exists():
                os.replace(old, current)
        except OSError:
            pass
        raise SelfUpdateError(f"Не удалось скопировать новую версию: {exc}") from exc
    return old


def launch_replacement(current_exe=None) -> None:
    current = executable_path(current_exe)
    if current is None or not current.is_file():
        raise SelfUpdateError("Файл установщика для запуска не найден.")
    try:
        subprocess.Popen([str(current)], cwd=str(current.parent), close_fds=True)
    except OSError as exc:
        raise SelfUpdateError(f"Не удалось запустить новую версию: {exc}") from exc


def cleanup_old_executable(current_exe=None) -> bool:
    """Удаляет оставшийся после обновления файл *.old; True — файла больше нет."""
    old = old_executable_path(current_exe)
    if old is None:
        return True
    try:
        if old.exists():
            old.unlink()
        return True
    except OSError:
        return not old.exists()
