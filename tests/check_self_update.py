# -*- coding: utf-8 -*-
"""Автономные тесты self_update.py: версии, API, скачивание, замена exe.

Только локальный HTTP-сервер и временные папки.
"""
import functools
import hashlib
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

DATA = Path(tempfile.mkdtemp(prefix="ru_selfupd_data_"))
os.environ["UPDATER_DATA_DIR"] = str(DATA)

import self_update  # noqa: E402
import updater  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="ru_selfupd_work_"))

# --------------------------------------------------------------------------- #
# 1. Версии
# --------------------------------------------------------------------------- #
assert self_update.APP_VERSION == "1.0.0"
assert self_update.UPDATE_REPO == "Devord11/Devord11-RU-Installer"
assert self_update.parse_version("v1.2.3") == (1, 2, 3)
assert self_update.parse_version("1.0.0") == (1, 0, 0)
assert self_update.is_newer("1.0.1", "1.0.0") is True
assert self_update.is_newer("v1.0.01", "1.0.1") is False
assert self_update.is_newer("1.0.0", "1.0.0") is False
assert self_update.is_newer("v1.0.0", "1.0") is False
assert self_update.is_newer("0.9.9", "1.0.0") is False
assert self_update.is_newer("1.10.0", "1.9.9") is True
assert self_update.is_newer("v2.0", "1.0.0") is True
assert self_update.is_newer("1.0.0-beta", "1.0.0") is False
assert self_update.is_newer("1.0.1", "1.0.0-beta") is True
print("1. version compare OK")

# --------------------------------------------------------------------------- #
# 2. Локальный HTTP: API релиза и сам exe
# --------------------------------------------------------------------------- #
serve_dir = WORK / "serve"
serve_dir.mkdir()
exe_bytes = os.urandom(220 * 1024)
exe_file = serve_dir / "Devord11-RU-Installer.exe"
exe_file.write_bytes(exe_bytes)
exe_sha = hashlib.sha256(exe_bytes).hexdigest()

api_dir = serve_dir / "repos" / "Devord11" / "Devord11-RU-Installer" / "releases"
api_dir.mkdir(parents=True)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


handler = functools.partial(QuietHandler, directory=str(serve_dir))
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
API_BASE = f"http://127.0.0.1:{port}"


def write_latest(payload: dict) -> None:
    (api_dir / "latest").write_text(json.dumps(payload), encoding="utf-8")


def make_payload(tag: str, digest: str | None = None, body: str = "", with_asset: bool = True) -> dict:
    assets = []
    if with_asset:
        asset = {
            "name": "Devord11-RU-Installer.exe",
            "size": len(exe_bytes),
            "browser_download_url": f"http://127.0.0.1:{port}/Devord11-RU-Installer.exe",
        }
        if digest is not None:
            asset["digest"] = "sha256:" + digest if len(digest) == 64 else digest
        assets.append(asset)
    return {
        "tag_name": tag,
        "name": tag,
        "html_url": f"https://github.com/{self_update.UPDATE_REPO}/releases/tag/{tag}",
        "published_at": "2026-12-27T12:00:00Z",
        "body": body,
        "draft": False,
        "prerelease": False,
        "assets": assets,
    }


# 2a. Свежий релиз с digest ассета
write_latest(make_payload("v1.0.1", digest=exe_sha))
release = self_update.fetch_latest_update(api_base=API_BASE)
assert release.tag == "v1.0.1" and release.version == "1.0.1"
assert release.asset is not None and release.asset.name == "Devord11-RU-Installer.exe"
assert release.sha256 == exe_sha
assert release.html_url == f"https://github.com/{self_update.UPDATE_REPO}/releases/tag/v1.0.1"

# 2b. check_update: 1.0.0 -> есть обновление, 1.0.1 -> нет
assert self_update.check_update(current="1.0.0", api_base=API_BASE) is not None
assert self_update.check_update(current="1.0.1", api_base=API_BASE) is None
assert self_update.check_update(current="1.0.2", api_base=API_BASE) is None

# 2c. SHA-256 из описания релиза, если digest не заполнен
write_latest(make_payload("v1.0.2", digest=None, body="Обновление\nSHA-256: " + exe_sha))
release2 = self_update.fetch_latest_update(api_base=API_BASE)
assert release2.sha256 == exe_sha, release2.sha256

# 2d. Релиз без EXE-ассета
write_latest(make_payload("v1.0.3", digest=None, with_asset=False))
release3 = self_update.fetch_latest_update(api_base=API_BASE)
assert release3.asset is None and release3.sha256 == ""
try:
    self_update.download_update(release3, dest_dir=WORK / "dl_noasset")
    raise AssertionError("ожидалась ошибка: нет EXE в релизе")
except self_update.SelfUpdateError as exc:
    assert "EXE" in str(exc), exc

# 2e. 404 -> понятная ошибка
try:
    self_update.fetch_latest_update(repo="Devord11/No-Such-Repo-123", api_base=API_BASE)
    raise AssertionError("ожидалась ошибка 404")
except self_update.SelfUpdateError as exc:
    assert "не найден" in str(exc).lower(), exc
print("2. GitHub API parsing/check OK")

# --------------------------------------------------------------------------- #
# 3. Скачивание обновления с проверкой SHA-256 и прогрессом
# --------------------------------------------------------------------------- #
events = []


def progress(stage, done, total):
    events.append((stage, done, total))


dl_dir = WORK / "dl"
target = self_update.download_update(release, dest_dir=dl_dir, progress=progress)
assert target.is_file() and target.name == "Devord11-RU-Installer.exe"
assert target.read_bytes() == exe_bytes
assert any(stage == updater.STAGE_DOWNLOAD and done == len(exe_bytes) for stage, done, total in events)

# неверный SHA-256 -> ошибка и файл удалён
write_latest(make_payload("v1.0.4", digest="0" * 64))
bad_release = self_update.fetch_latest_update(api_base=API_BASE)
bad_dir = WORK / "dl_bad"
try:
    self_update.download_update(bad_release, dest_dir=bad_dir)
    raise AssertionError("ожидалась ошибка контрольной суммы")
except self_update.SelfUpdateError as exc:
    assert "контрольная сумма" in str(exc).lower() or "контрольной суммы" in str(exc).lower(), exc
assert not (bad_dir / "Devord11-RU-Installer.exe").exists()
print("3. download + SHA-256 OK")

# --------------------------------------------------------------------------- #
# 4. Замена exe и уборка старого файла
# --------------------------------------------------------------------------- #
app_dir = WORK / "app"
app_dir.mkdir()
current = app_dir / "Devord11-RU-Installer.exe"
current.write_bytes(b"OLD-EXE-CONTENT")
new_exe = WORK / "new" / "Devord11-RU-Installer.exe"
new_exe.parent.mkdir()
new_exe.write_bytes(b"NEW-EXE-CONTENT-123")

old_path = self_update.replace_running_exe(new_exe, current_exe=current)
assert old_path == current.with_name(current.name + ".old")
assert old_path.read_bytes() == b"OLD-EXE-CONTENT"
assert current.read_bytes() == b"NEW-EXE-CONTENT-123"

# повторная замена при существующем .old — старый .old перезаписывается
old_path2 = self_update.replace_running_exe(new_exe, current_exe=current)
assert old_path2 == old_path and current.read_bytes() == b"NEW-EXE-CONTENT-123"

assert self_update.cleanup_old_executable(current_exe=current) is True
assert not old_path.exists()
assert self_update.cleanup_old_executable(current_exe=current) is True

# запуск новой версии (без реального процесса)
launched = []
orig_popen = self_update.subprocess.Popen


def fake_popen(args, **kwargs):
    launched.append((args, kwargs))
    return None


self_update.subprocess.Popen = fake_popen
try:
    self_update.launch_replacement(current_exe=current)
finally:
    self_update.subprocess.Popen = orig_popen
assert launched and launched[0][0] == [str(current)]
assert launched[0][1].get("cwd") == str(current.parent)

# ошибки
try:
    self_update.replace_running_exe(WORK / "missing.exe", current_exe=current)
    raise AssertionError("ожидалась ошибка отсутствующего файла")
except self_update.SelfUpdateError:
    pass
assert self_update.can_self_replace() is False, "в тесте установщик запущен из исходников, не exe"
print("4. replace/cleanup/launch OK")

server.shutdown()
print("SELF UPDATE TESTS OK")
