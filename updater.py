# -*- coding: utf-8 -*-
"""Общее ядро установки и обновления русификаторов Devord11.

Не зависит от tkinter и используется установщиком для игроков. Умеет:
  • узнавать последний релиз репозитория на GitHub;
  • скачивать ZIP-архив с прогрессом и отменой;
  • проверять SHA-256 и безопасно распаковывать архив в папку игры;
  • устанавливать/обновлять русификатор и запоминать установленную версию;
  • проверять наличие обновлений;
  • устанавливать шрифт для People Playground (из ZIP или 7z);
  • удалять установленный русификатор.

Публичные функции:
  fetch_latest_release(repo)
  check_update(pack, game_dir)
  install_pack(pack, game_dir, ...)
  install_from_archive(pack, game_dir, archive_path, ...)
  uninstall_pack(pack, game_dir)
  installed_state(pack, game_dir)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

ProgressCallback = Callable[[str, int, int], None]
CancelFlag = Callable[[], bool]

USER_AGENT = "Devord11-RU-Updater/1.0 (shared updater core)"
CHUNK_SIZE = 256 * 1024
GH_API = "https://api.github.com"

# Этапы, которые передаются в progress(stage, done, total)
STAGE_METADATA = "metadata"
STAGE_DOWNLOAD = "download"
STAGE_VERIFY = "verify"
STAGE_EXTRACT = "extract"
STAGE_INSTALL = "install"
STAGE_FONT = "font"
STAGE_DONE = "done"


class UpdateError(Exception):
    """Ошибка установки/обновления, которую можно показать пользователю."""


class UpdateCancelled(UpdateError):
    """Операция отменена пользователем."""


class ReleaseNotFoundError(UpdateError):
    """Релиз или подходящий архив не найден."""


class VerificationError(UpdateError):
    """Скачанный файл не прошёл проверку."""


class InstallError(UpdateError):
    """Ошибка распаковки/записи файлов."""


# --------------------------------------------------------------------------- #
#  Описания русификаторов
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PackConfig:
    key: str
    name: str
    repo: str
    exe_name: str
    description: str = ""
    requires_font: bool = False
    font_filename: str = ""
    font_source_repo: str = ""
    font_release_tag: str = ""
    font_archive_name: str = ""
    # Файлы/папки, которые удаляются при удалении русификатора без манифеста
    extra_uninstall_paths: tuple[str, ...] = ()


PACKS: dict[str, PackConfig] = {
    "people_playground": PackConfig(
        key="people_playground",
        name="People Playground",
        repo="Devord11/People-Playground-Russian-language-pack",
        exe_name="People Playground.exe",
        description="Русификатор интерфейса и предметов People Playground",
        requires_font=True,
        font_filename="arialuni_sdf_u2019",
        font_source_repo="bbepis/XUnity.AutoTranslator",
        font_release_tag="v5.5.0",
        font_archive_name="TMP_Font_AssetBundles_2025-12-08.7z",
        extra_uninstall_paths=(
            "BepInEx",
            "winhttp.dll",
            "doorstop_config.ini",
            ".doorstop_version",
            "changelog.txt",
        ),
    ),
    "sprocket": PackConfig(
        key="sprocket",
        name="Sprocket",
        repo="Devord11/Sprocket-Russian-language-pack",
        exe_name="Sprocket.exe",
        description="Русификатор интерфейса и локализации Sprocket",
        extra_uninstall_paths=(
            "BepInEx",
            "dotnet",
            "winhttp.dll",
            "doorstop_config.ini",
            ".doorstop_version",
            "changelog.txt",
        ),
    ),
    "ghpc": PackConfig(
        key="ghpc",
        name="Gunner, HEAT, PC!",
        repo="Devord11/Gunner-HEAT-PC-Russian-language-pack",
        exe_name="GHPC.exe",
        description="Русификатор интерфейса и реплик Gunner, HEAT, PC!",
        requires_font=True,
        font_filename="arialuni_sdf_u2019",
        font_source_repo="bbepis/XUnity.AutoTranslator",
        font_release_tag="v5.6.4",
        font_archive_name="TMP_Font_AssetBundles_2026-12-01.7z",
        extra_uninstall_paths=(
            "BepInEx",
            "winhttp.dll",
            "doorstop_config.ini",
            ".doorstop_version",
            "changelog.txt",
        ),
    ),
}


def get_pack(pack: PackConfig | str) -> PackConfig:
    if isinstance(pack, PackConfig):
        return pack
    if pack in PACKS:
        return PACKS[pack]
    raise UpdateError(f"Неизвестный русификатор: {pack}")


def normalize_repo(repo: str) -> str:
    """Приводит ссылку GitHub или 'owner/repo' к виду owner/repo."""
    value = str(repo or "").strip()
    value = re.sub(r"^https?://", "", value, flags=re.IGNORECASE)
    value = re.sub(r"^www\.", "", value, flags=re.IGNORECASE)
    match = re.match(r"^github\.com/([^/\s?#]+)/([^/\s?#]+)", value, re.IGNORECASE)
    if match is None:
        match = re.match(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?$", value)
    if match is None:
        raise UpdateError("Некорректная ссылка на репозиторий GitHub.")
    owner, name = match.group(1), match.group(2)
    if name.lower().endswith(".git"):
        name = name[:-4]
    if owner in (".", "..") or name in (".", ".."):
        raise UpdateError("Некорректная ссылка на репозиторий GitHub.")
    return f"{owner}/{name}"


def pack_for_repo(repo: str) -> PackConfig | None:
    try:
        slug = normalize_repo(repo).casefold()
    except UpdateError:
        return None
    for pack in PACKS.values():
        if pack.repo.casefold() == slug:
            return pack
    return None


# --------------------------------------------------------------------------- #
#  Модели данных
# --------------------------------------------------------------------------- #
@dataclass
class ReleaseAsset:
    name: str
    size: int
    download_url: str
    download_count: int = 0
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
class ReleaseInfo:
    repo: str
    tag: str
    title: str
    published_at: str
    body: str
    html_url: str
    assets: list[ReleaseAsset] = field(default_factory=list)
    zip_asset: ReleaseAsset | None = None
    sha256: str = ""
    prerelease: bool = False

    @property
    def version(self) -> str:
        return self.tag.lstrip("vV") or self.tag


@dataclass
class InstalledState:
    pack_key: str
    game_dir: str
    installed: bool
    tag: str | None = None
    managed: bool = False
    installed_at: float = 0.0
    files: list[str] = field(default_factory=list)
    font_installed: bool = False

    @property
    def version(self) -> str | None:
        if not self.tag:
            return None
        return self.tag.lstrip("vV") or self.tag


@dataclass
class UpdateCheck:
    pack_key: str
    game_dir: str
    latest: ReleaseInfo
    installed: InstalledState
    update_available: bool


@dataclass
class InstallResult:
    pack_key: str
    game_dir: str
    tag: str
    version: str
    previous_tag: str | None = None
    updated: bool = False
    files_count: int = 0
    archive_path: str = ""
    font_installed: bool = False
    warnings: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
#  Манифест установленной версии
# --------------------------------------------------------------------------- #
def data_dir() -> Path:
    override = os.environ.get("UPDATER_DATA_DIR")
    if override:
        path = Path(override)
    else:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        path = Path(base) / "Devord11RU" if base else Path.home() / ".devord11_ru"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _path_key(game_dir: Path) -> str:
    normalized = os.path.normcase(os.path.abspath(str(game_dir)))
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:12]


def manifest_path(pack_key: str, game_dir: Path) -> Path:
    folder = data_dir() / "manifests"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{pack_key}_{_path_key(game_dir)}.json"


def load_manifest(pack_key: str, game_dir: Path) -> dict | None:
    path = manifest_path(pack_key, game_dir)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def save_manifest(pack: PackConfig, game_dir: Path, tag: str, version: str, files: list[str], font_installed: bool) -> Path:
    path = manifest_path(pack.key, game_dir)
    payload = {
        "pack": pack.key,
        "repo": pack.repo,
        "tag": tag,
        "version": version,
        "installed_at": time.time(),
        "game_dir": str(game_dir.resolve()),
        "files": files,
        "font_installed": bool(font_installed),
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    tmp = path.with_suffix(".json.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
    return path


def remove_manifest(pack_key: str, game_dir: Path) -> None:
    path = manifest_path(pack_key, game_dir)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


# --------------------------------------------------------------------------- #
#  GitHub API и релизы
# --------------------------------------------------------------------------- #
def _emit(progress: ProgressCallback | None, stage: str, done: int, total: int) -> None:
    if progress is None:
        return
    try:
        progress(stage, int(done), int(total))
    except Exception:
        pass


def _check_cancel(cancel: CancelFlag | None) -> None:
    if cancel is not None and cancel():
        raise UpdateCancelled("Операция отменена.")


def _api_get(url: str, timeout: float = 15.0) -> object:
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
            raise ReleaseNotFoundError("Релиз или репозиторий не найден на GitHub.") from exc
        if exc.code in (403, 429):
            remaining = exc.headers.get("X-RateLimit-Remaining") if exc.headers else None
            if remaining == "0":
                raise UpdateError(
                    "GitHub временно ограничил запросы (не более 60 в час). Попробуйте позже."
                ) from exc
            raise UpdateError("GitHub отклонил запрос. Попробуйте немного позже.") from exc
        raise UpdateError(f"GitHub вернул ошибку {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError("Не удалось связаться с GitHub. Проверьте подключение к интернету.") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise UpdateError("GitHub вернул неожиданный ответ.") from exc


def _parse_assets(raw_assets) -> list[ReleaseAsset]:
    assets: list[ReleaseAsset] = []
    for item in raw_assets or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        try:
            size = int(item.get("size") or 0)
            downloads = int(item.get("download_count") or 0)
        except (TypeError, ValueError):
            size, downloads = 0, 0
        assets.append(
            ReleaseAsset(
                name=str(item.get("name")),
                size=size,
                download_url=str(item.get("browser_download_url") or ""),
                download_count=downloads,
                digest=str(item.get("digest") or ""),
            )
        )
    return assets


def _sha256_from_body(body: str) -> str:
    match = re.search(r"SHA-?256[:\s`*]+([0-9a-fA-F]{64})", body or "")
    return match.group(1).lower() if match else ""


def parse_release(repo: str, data) -> ReleaseInfo:
    """Разбирает ответ GitHub Releases API в ReleaseInfo."""
    if not isinstance(data, dict):
        raise UpdateError("GitHub вернул неожиданный ответ.")
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    if not tag:
        raise ReleaseNotFoundError("Не удалось определить версию релиза.")
    assets = _parse_assets(data.get("assets"))
    zip_assets = [asset for asset in assets if asset.name.lower().endswith(".zip")]
    zip_asset = zip_assets[0] if zip_assets else None
    if zip_asset is None:
        raise ReleaseNotFoundError("В последнем релизе нет ZIP-архива для установки.")
    body = str(data.get("body") or "")
    sha256 = zip_asset.sha256 or _sha256_from_body(body)
    return ReleaseInfo(
        repo=repo,
        tag=tag,
        title=str(data.get("name") or tag),
        published_at=str(data.get("published_at") or ""),
        body=body,
        html_url=str(data.get("html_url") or ""),
        assets=assets,
        zip_asset=zip_asset,
        sha256=sha256,
        prerelease=bool(data.get("prerelease")),
    )


def fetch_latest_release(repo: str, timeout: float = 15.0) -> ReleaseInfo:
    slug = normalize_repo(repo)
    data = _api_get(f"{GH_API}/repos/{slug}/releases/latest", timeout=timeout)
    return parse_release(slug, data)


def fetch_release_assets(repo: str, tag: str, timeout: float = 15.0) -> list[ReleaseAsset]:
    slug = normalize_repo(repo)
    quoted = urllib.parse.quote(tag, safe="")
    data = _api_get(f"{GH_API}/repos/{slug}/releases/tags/{quoted}", timeout=timeout)
    if not isinstance(data, dict):
        raise UpdateError("GitHub вернул неожиданный ответ.")
    return _parse_assets(data.get("assets"))


# --------------------------------------------------------------------------- #
#  Скачивание и проверка
# --------------------------------------------------------------------------- #
def download_asset(
    asset: ReleaseAsset,
    dest_dir: str | Path,
    progress: ProgressCallback | None = None,
    cancel: CancelFlag | None = None,
    timeout: float = 30.0,
    stage: str = STAGE_DOWNLOAD,
) -> Path:
    """Скачивает ассет релиза GitHub (обычная ссылка браузера — загрузка учитывается GitHub)."""
    folder = Path(dest_dir)
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(asset.name).name
    target = folder / name
    part = folder / (name + ".part")
    _check_cancel(cancel)
    _emit(progress, stage, 0, asset.size or 0)
    request = urllib.request.Request(asset.download_url, headers={"User-Agent": USER_AGENT})
    done = 0
    total = asset.size or 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, open(part, "wb") as out:
            header = response.headers.get("Content-Length")
            if header and header.isdigit():
                total = int(header)
            last_report = 0.0
            while True:
                _check_cancel(cancel)
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last_report >= 0.05 or (total and done >= total):
                    _emit(progress, stage, done, total)
                    last_report = now
        if asset.size and done != asset.size:
            raise VerificationError("Размер скачанного архива не совпадает с ожидаемым.")
        os.replace(part, target)
        _emit(progress, stage, done, total)
        return target
    except UpdateCancelled:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    except VerificationError:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    except urllib.error.HTTPError as exc:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise UpdateError(f"Не удалось скачать архив (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise UpdateError("Не удалось скачать архив. Проверьте подключение к интернету.") from exc


def sha256_file(
    path: str | Path,
    progress: ProgressCallback | None = None,
    cancel: CancelFlag | None = None,
) -> str:
    target = Path(path)
    total = target.stat().st_size
    digest = hashlib.sha256()
    done = 0
    last_report = 0.0
    _emit(progress, STAGE_VERIFY, 0, total)
    with open(target, "rb") as fh:
        while True:
            _check_cancel(cancel)
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
            done += len(chunk)
            now = time.monotonic()
            if now - last_report >= 0.05 or done == total:
                _emit(progress, STAGE_VERIFY, done, max(1, total))
                last_report = now
    _emit(progress, STAGE_VERIFY, total, max(1, total))
    return digest.hexdigest()


def verify_archive(
    archive_path: str | Path,
    expected_sha256: str | None = None,
    progress: ProgressCallback | None = None,
    cancel: CancelFlag | None = None,
) -> str:
    actual = sha256_file(archive_path, progress=progress, cancel=cancel)
    if expected_sha256 and actual.lower() != expected_sha256.strip().lower():
        raise VerificationError(
            "Контрольная сумма архива не совпала: файл повреждён или скачан не полностью."
        )
    return actual

# --------------------------------------------------------------------------- #
#  Установка в папку игры
# --------------------------------------------------------------------------- #
def is_game_running(exe_name: str) -> bool:
    if not exe_name or not sys.platform.startswith("win"):
        return False
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/NH"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return exe_name.casefold() in (result.stdout or "").casefold()


def _validate_game_dir(pack: PackConfig, game_dir: Path) -> None:
    if not game_dir.is_dir():
        raise InstallError("Папка игры не найдена.")
    if pack.exe_name and not (game_dir / pack.exe_name).is_file():
        raise InstallError(
            f"В выбранной папке нет «{pack.exe_name}». Похоже, это не папка игры {pack.name}."
        )
    if is_game_running(pack.exe_name):
        raise InstallError(f"Игра «{pack.name}» запущена. Закройте её и повторите установку.")


def _safe_rel_parts(rel: str) -> list[str] | None:
    name = str(rel).replace("\\", "/")
    if not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return None
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return parts


def _safe_join(base: Path, rel: str) -> Path | None:
    parts = _safe_rel_parts(rel)
    if parts is None:
        return None
    candidate = base.joinpath(*parts)
    try:
        base_resolved = base.resolve()
        candidate_resolved = candidate.resolve()
    except OSError:
        return None
    if candidate_resolved != base_resolved and base_resolved not in candidate_resolved.parents:
        return None
    return candidate


def _safe_members(zf: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, str]]:
    members: list[tuple[zipfile.ZipInfo, str]] = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        name = info.filename.replace("\\", "/")
        parts = _safe_rel_parts(name)
        if parts is None:
            raise InstallError("Архив содержит недопустимый путь файла.")
        members.append((info, "/".join(parts)))
    if not members:
        raise InstallError("Архив русификатора пуст.")
    return members


def _extract_to_staging(
    archive: Path,
    staging: Path,
    progress: ProgressCallback | None,
    cancel: CancelFlag | None,
) -> list[str]:
    try:
        zf = zipfile.ZipFile(archive)
    except (zipfile.BadZipFile, OSError) as exc:
        raise InstallError("Не удалось открыть ZIP-архив русификатора.") from exc
    with zf:
        members = _safe_members(zf)
        total_bytes = sum(max(0, info.file_size) for info, _ in members)
        done_bytes = 0
        last_report = 0.0
        paths: list[str] = []
        _emit(progress, STAGE_EXTRACT, 0, max(1, total_bytes))
        for info, rel in members:
            _check_cancel(cancel)
            dest = staging.joinpath(*rel.split("/"))
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                with zf.open(info) as src, open(dest, "wb") as out:
                    while True:
                        _check_cancel(cancel)
                        chunk = src.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        out.write(chunk)
                        done_bytes += len(chunk)
                        now = time.monotonic()
                        if now - last_report >= 0.05 or done_bytes >= total_bytes:
                            _emit(progress, STAGE_EXTRACT, done_bytes, max(1, total_bytes))
                            last_report = now
            except UpdateCancelled:
                raise
            except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
                raise InstallError(f"Не удалось распаковать файл «{rel}»: {exc}") from exc
            paths.append(rel)
        _emit(progress, STAGE_EXTRACT, max(1, total_bytes), max(1, total_bytes))
        return paths


def _merge_staging(
    staging: Path,
    rel_paths: list[str],
    game_dir: Path,
    progress: ProgressCallback | None,
    cancel: CancelFlag | None,
) -> list[str]:
    total = len(rel_paths)
    installed: list[str] = []
    for index, rel in enumerate(rel_paths, start=1):
        _check_cancel(cancel)
        src = staging.joinpath(*rel.split("/"))
        dest = _safe_join(game_dir, rel)
        if dest is None:
            raise InstallError(f"Недопустимый путь в архиве: {rel}")
        tmp_dest = dest.with_name(dest.name + f".{os.getpid()}.tmp")
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, tmp_dest)
            os.replace(tmp_dest, dest)
        except OSError as exc:
            try:
                tmp_dest.unlink(missing_ok=True)
            except OSError:
                pass
            raise InstallError(f"Не удалось записать файл «{rel}»: {exc}") from exc
        installed.append(rel)
        _emit(progress, STAGE_INSTALL, index, total)
    return installed


# --------------------------------------------------------------------------- #
#  Шрифт для People Playground
# --------------------------------------------------------------------------- #
def _find_7zip() -> str | None:
    for name in ("7z", "7za", "7zr"):
        found = shutil.which(name)
        if found:
            return found
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if not base:
            continue
        candidate = Path(base) / "7-Zip" / "7z.exe"
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return None


def font_releases_url(pack: PackConfig | str) -> str:
    """Ссылка на страницу релизов репозитория со шрифтом (XUnity.AutoTranslator)."""
    pack = get_pack(pack)
    if not pack.font_source_repo:
        return ""
    return f"https://github.com/{pack.font_source_repo}/releases"


def _font_missing_message(pack: PackConfig) -> str:
    if pack.font_source_repo and pack.font_release_tag:
        archive = pack.font_archive_name or "TMP_Font_AssetBundles"
        version = pack.font_release_tag.lstrip("vV")
        return (
            f"Нужен шрифт {pack.font_filename}: скачайте {archive} из релиза {version} "
            f"репозитория {pack.font_source_repo} и положите {pack.font_filename} в корень папки игры. "
            f"7-Zip для .7z-архивов: https://www.7-zip.org/"
        )
    return f"Файл шрифта {pack.font_filename} не найден в папке игры."


def extract_font_from_archive(archive_path: str | Path, font_filename: str, game_dir: str | Path) -> Path:
    archive = Path(archive_path)
    destination = Path(game_dir) / font_filename
    if not archive.is_file():
        raise InstallError("Архив шрифта не найден.")
    suffix = archive.suffix.lower()
    if suffix == ".zip":
        try:
            with zipfile.ZipFile(archive) as zf:
                matches = [
                    info for info in zf.infolist()
                    if not info.is_dir()
                    and info.filename.replace("\\", "/").split("/")[-1] == font_filename
                ]
                if not matches:
                    raise InstallError(f"В архиве шрифта нет файла {font_filename}.")
                with zf.open(matches[0]) as src, open(destination, "wb") as out:
                    shutil.copyfileobj(src, out)
        except zipfile.BadZipFile as exc:
            raise InstallError("Не удалось открыть архив шрифта.") from exc
        except OSError as exc:
            raise InstallError(f"Не удалось записать шрифт: {exc}") from exc
        return destination
    if suffix == ".7z":
        seven = _find_7zip()
        if not seven:
            raise InstallError(
                "Для распаковки архива шрифта нужен 7-Zip. Скачайте его с официального сайта "
                "https://www.7-zip.org/ или установите шрифт вручную по инструкции из окна «Установить шрифт…»."
            )
        with tempfile.TemporaryDirectory(prefix="ru_font_") as tmp:
            command = [seven, "e", str(archive), font_filename, f"-o{tmp}", "-y"]
            try:
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise InstallError(f"Не удалось запустить 7-Zip: {exc}") from exc
            extracted = Path(tmp) / font_filename
            if result.returncode != 0 or not extracted.is_file():
                raise InstallError("Не удалось извлечь шрифт из 7z-архива.")
            shutil.copyfile(extracted, destination)
        return destination
    raise InstallError("Поддерживаются только архивы шрифта .zip и .7z.")


def ensure_font(
    pack: PackConfig | str,
    game_dir: str | Path,
    progress: ProgressCallback | None = None,
    cancel: CancelFlag | None = None,
    archive_path: str | Path | None = None,
    allow_download: bool = True,
) -> tuple[bool, str]:
    """Проверяет наличие шрифта и при необходимости устанавливает его.

    Возвращает (установлен, сообщение). Для шрифта из GitHub поддерживаются
    ZIP и 7z (7z — если в системе установлен 7-Zip).
    """
    pack = get_pack(pack)
    folder = Path(game_dir)
    if not pack.requires_font or not pack.font_filename:
        return True, ""
    if (folder / pack.font_filename).is_file():
        return True, ""
    if archive_path:
        _check_cancel(cancel)
        _emit(progress, STAGE_FONT, 0, 1)
        extract_font_from_archive(archive_path, pack.font_filename, folder)
        _emit(progress, STAGE_FONT, 1, 1)
        return True, ""
    if not allow_download or not pack.font_source_repo or not pack.font_release_tag:
        return False, _font_missing_message(pack)
    try:
        assets = fetch_release_assets(pack.font_source_repo, pack.font_release_tag)
    except UpdateError as exc:
        return False, f"Не удалось получить архив шрифта: {exc} {_font_missing_message(pack)}"
    candidates = [
        asset for asset in assets
        if "tmp_font_assetbundles" in asset.name.lower()
        and asset.name.lower().endswith((".zip", ".7z"))
    ]
    candidates.sort(key=lambda asset: 0 if asset.name.lower().endswith(".zip") else 1)
    if not candidates:
        return False, _font_missing_message(pack)
    asset = candidates[0]
    if asset.name.lower().endswith(".7z") and _find_7zip() is None:
        return False, (
            "Шрифт не установлен автоматически: архив TMP_Font_AssetBundles в формате 7z, "
            "а 7-Zip не найден. Скачайте его с https://www.7-zip.org/ или установите шрифт вручную "
            "по инструкции из окна «Установить шрифт…». " + _font_missing_message(pack)
        )
    try:
        with tempfile.TemporaryDirectory(prefix="ru_font_dl_") as tmp:
            _emit(progress, STAGE_FONT, 0, asset.size)
            font_archive = download_asset(
                asset, Path(tmp), progress=progress, cancel=cancel, stage=STAGE_FONT
            )
            expected = asset.sha256
            if expected:
                actual = sha256_file(font_archive, cancel=cancel)
                if actual.lower() != expected.lower():
                    return False, (
                        "Архив шрифта скачан с ошибкой (не совпала контрольная сумма). "
                        + _font_missing_message(pack)
                    )
            extract_font_from_archive(font_archive, pack.font_filename, folder)
        _emit(progress, STAGE_FONT, 1, 1)
        return True, ""
    except UpdateError as exc:
        return False, f"Не удалось установить шрифт: {exc} {_font_missing_message(pack)}"


# --------------------------------------------------------------------------- #
#  Состояние установки и проверка обновлений
# --------------------------------------------------------------------------- #
def installed_state(pack: PackConfig | str, game_dir: str | Path) -> InstalledState:
    pack = get_pack(pack)
    folder = Path(game_dir)
    if not folder.is_dir():
        return InstalledState(pack.key, str(folder), False, font_installed=False)
    font_ok = True
    if pack.requires_font and pack.font_filename:
        font_ok = (folder / pack.font_filename).is_file()
    manifest = load_manifest(pack.key, folder)
    if manifest and isinstance(manifest.get("files"), list):
        files = [str(item) for item in manifest["files"]]
        existing: list[str] = []
        for rel in files:
            target = _safe_join(folder, rel)
            if target is not None and target.is_file():
                existing.append(rel)
        if existing or (folder / "BepInEx").is_dir():
            return InstalledState(
                pack_key=pack.key,
                game_dir=str(folder),
                installed=True,
                tag=str(manifest.get("tag") or "") or None,
                managed=True,
                installed_at=float(manifest.get("installed_at") or 0.0),
                files=files,
                font_installed=font_ok,
            )
    marker = folder / "BepInEx" / "Translation" / "ru" / "Text" / "main.txt"
    config = folder / "BepInEx" / "config" / "AutoTranslatorConfig.ini"
    plugins = folder / "BepInEx" / "plugins" / "XUnity.AutoTranslator"
    installed = marker.is_file() or config.is_file() or plugins.is_dir()
    return InstalledState(
        pack_key=pack.key,
        game_dir=str(folder),
        installed=installed,
        tag=None,
        managed=False,
        files=[],
        font_installed=font_ok if installed else False,
    )


def check_update(
    pack: PackConfig | str,
    game_dir: str | Path,
    timeout: float = 15.0,
    release: ReleaseInfo | None = None,
) -> UpdateCheck:
    pack = get_pack(pack)
    folder = Path(game_dir)
    if release is None:
        release = fetch_latest_release(pack.repo, timeout=timeout)
    installed = installed_state(pack, folder)
    font_missing = pack.requires_font and installed.installed and not installed.font_installed
    if not installed.installed or installed.tag is None or font_missing:
        available = True
    else:
        available = installed.tag.lstrip("vV") != release.tag.lstrip("vV")
    return UpdateCheck(pack.key, str(folder), release, installed, available)


# --------------------------------------------------------------------------- #
#  Установка и обновление
# --------------------------------------------------------------------------- #
def install_from_archive(
    pack: PackConfig | str,
    game_dir: str | Path,
    archive_path: str | Path,
    *,
    tag: str = "",
    version: str = "",
    expected_sha256: str | None = None,
    progress: ProgressCallback | None = None,
    cancel: CancelFlag | None = None,
    allow_font_download: bool = True,
    font_archive_path: str | Path | None = None,
) -> InstallResult:
    """Устанавливает русификатор из готового ZIP-архива в папку игры."""
    pack = get_pack(pack)
    folder = Path(game_dir)
    archive = Path(archive_path)
    if not archive.is_file():
        raise InstallError("Архив русификатора не найден.")
    _validate_game_dir(pack, folder)
    _check_cancel(cancel)
    previous = installed_state(pack, folder)
    verify_archive(archive, expected_sha256 or None, progress=progress, cancel=cancel)

    staging_dir = Path(tempfile.mkdtemp(prefix="ru_stage_"))
    try:
        relative_paths = _extract_to_staging(archive, staging_dir, progress, cancel)
        installed_files = _merge_staging(staging_dir, relative_paths, folder, progress, cancel)
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)

    warnings: list[str] = []
    font_installed = True
    if pack.requires_font:
        font_installed, font_message = ensure_font(
            pack,
            folder,
            progress=progress,
            cancel=cancel,
            archive_path=font_archive_path,
            allow_download=allow_font_download,
        )
        if font_installed:
            if pack.font_filename and pack.font_filename not in installed_files:
                installed_files.append(pack.font_filename)
        elif font_message:
            warnings.append(font_message)

    final_tag = (tag or version or "unknown").strip() or "unknown"
    final_version = (version or final_tag.lstrip("vV") or final_tag).strip()
    save_manifest(pack, folder, final_tag, final_version, installed_files, font_installed)
    previous_tag = previous.tag if previous.installed else None
    updated = bool(
        previous.installed
        and previous_tag is not None
        and previous_tag.lstrip("vV") != final_tag.lstrip("vV")
    )
    _emit(progress, STAGE_DONE, 1, 1)
    return InstallResult(
        pack_key=pack.key,
        game_dir=str(folder),
        tag=final_tag,
        version=final_version,
        previous_tag=previous_tag,
        updated=updated,
        files_count=len(installed_files),
        archive_path=str(archive),
        font_installed=font_installed,
        warnings=warnings,
    )


def install_pack(
    pack: PackConfig | str,
    game_dir: str | Path,
    *,
    progress: ProgressCallback | None = None,
    cancel: CancelFlag | None = None,
    allow_font_download: bool = True,
    font_archive_path: str | Path | None = None,
    release: ReleaseInfo | None = None,
    archive_path: str | Path | None = None,
) -> InstallResult:
    """Скачивает последний релиз (или берёт готовый архив) и устанавливает его."""
    pack = get_pack(pack)
    folder = Path(game_dir)
    _validate_game_dir(pack, folder)
    _check_cancel(cancel)
    if release is None:
        _emit(progress, STAGE_METADATA, 0, 1)
        release = fetch_latest_release(pack.repo)
        _emit(progress, STAGE_METADATA, 1, 1)
    if archive_path is not None:
        return install_from_archive(
            pack,
            folder,
            archive_path,
            tag=release.tag,
            version=release.version,
            expected_sha256=release.sha256 or None,
            progress=progress,
            cancel=cancel,
            allow_font_download=allow_font_download,
            font_archive_path=font_archive_path,
        )
    if release.zip_asset is None or not release.zip_asset.download_url:
        raise ReleaseNotFoundError("В релизе нет ZIP-архива для установки.")
    with tempfile.TemporaryDirectory(prefix="ru_download_") as tmp:
        archive = download_asset(release.zip_asset, Path(tmp), progress=progress, cancel=cancel)
        expected = release.sha256 or release.zip_asset.sha256 or None
        return install_from_archive(
            pack,
            folder,
            archive,
            tag=release.tag,
            version=release.version,
            expected_sha256=expected,
            progress=progress,
            cancel=cancel,
            allow_font_download=allow_font_download,
            font_archive_path=font_archive_path,
        )


# --------------------------------------------------------------------------- #
#  Удаление
# --------------------------------------------------------------------------- #
def _remove_empty_dirs(root: Path) -> None:
    if not root.is_dir():
        return
    try:
        children = sorted(root.rglob("*"), key=lambda item: len(item.parts), reverse=True)
    except OSError:
        return
    for child in children:
        if child.is_dir():
            try:
                child.rmdir()
            except OSError:
                pass
    try:
        root.rmdir()
    except OSError:
        pass


def uninstall_pack(pack: PackConfig | str, game_dir: str | Path, *, remove_font: bool = True) -> list[str]:
    """Удаляет установленный русификатор. Возвращает список удалённых путей."""
    pack = get_pack(pack)
    folder = Path(game_dir)
    removed: list[str] = []
    if not folder.is_dir():
        remove_manifest(pack.key, folder)
        return removed
    manifest = load_manifest(pack.key, folder)
    if manifest and isinstance(manifest.get("files"), list):
        files = [str(item) for item in manifest["files"]]
        if remove_font and pack.requires_font and pack.font_filename:
            files.append(pack.font_filename)
        seen: set[str] = set()
        for rel in files:
            if rel in seen:
                continue
            seen.add(rel)
            target = _safe_join(folder, rel)
            if target is None or not target.is_file():
                continue
            try:
                target.unlink()
                removed.append(rel)
            except OSError as exc:
                raise InstallError(f"Не удалось удалить файл «{rel}»: {exc}") from exc
        for top in ("BepInEx", "dotnet"):
            _remove_empty_dirs(folder / top)
        remove_manifest(pack.key, folder)
        return removed

    # Манифеста нет (установлено вручную) — удаляем по известным путям из README
    for rel in pack.extra_uninstall_paths:
        target = _safe_join(folder, rel)
        if target is None:
            continue
        try:
            if target.is_dir():
                shutil.rmtree(target)
                removed.append(rel + "/")
            elif target.is_file():
                target.unlink()
                removed.append(rel)
        except OSError as exc:
            raise InstallError(f"Не удалось удалить «{rel}»: {exc}") from exc
    if remove_font and pack.requires_font and pack.font_filename:
        font_path = folder / pack.font_filename
        if font_path.is_file():
            try:
                font_path.unlink()
                removed.append(pack.font_filename)
            except OSError as exc:
                raise InstallError(f"Не удалось удалить шрифт: {exc}") from exc
    remove_manifest(pack.key, folder)
    return removed


__all__ = [
    "PACKS",
    "PackConfig",
    "ReleaseAsset",
    "ReleaseInfo",
    "InstalledState",
    "UpdateCheck",
    "InstallResult",
    "UpdateError",
    "UpdateCancelled",
    "ReleaseNotFoundError",
    "VerificationError",
    "InstallError",
    "get_pack",
    "pack_for_repo",
    "normalize_repo",
    "data_dir",
    "manifest_path",
    "load_manifest",
    "save_manifest",
    "remove_manifest",
    "parse_release",
    "fetch_latest_release",
    "fetch_release_assets",
    "download_asset",
    "sha256_file",
    "verify_archive",
    "is_game_running",
    "extract_font_from_archive",
    "ensure_font",
    "installed_state",
    "check_update",
    "install_from_archive",
    "install_pack",
    "uninstall_pack",
]
