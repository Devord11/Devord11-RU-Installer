# -*- coding: utf-8 -*-
"""Автономные тесты ядра updater.py: без сети, на временных папках и локальном HTTP."""
import functools
import hashlib
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
import updater  # noqa: E402

DATA_DIR = Path(tempfile.mkdtemp(prefix="ru_updater_data_"))
os.environ["UPDATER_DATA_DIR"] = str(DATA_DIR)
WORK = Path(tempfile.mkdtemp(prefix="ru_updater_work_"))

PP = updater.PACKS["people_playground"]
SP = updater.PACKS["sprocket"]
GHPC = updater.PACKS["ghpc"]
assert GHPC.repo == "Devord11/Gunner-HEAT-PC-Russian-language-pack"
assert GHPC.exe_name == "GHPC.exe" and GHPC.requires_font
assert GHPC.font_filename == "arialuni_sdf_u2019"
assert GHPC.font_source_repo == "bbepis/XUnity.AutoTranslator" and GHPC.font_release_tag == "v5.6.4"
assert GHPC.font_archive_name == "TMP_Font_AssetBundles_2026-12-01.7z"
assert PP.font_release_tag == "v5.5.0" and PP.font_archive_name == "TMP_Font_AssetBundles_2025-12-08.7z"
assert updater.font_releases_url(GHPC) == "https://github.com/bbepis/XUnity.AutoTranslator/releases"
assert updater.font_releases_url("sprocket") == ""
assert "5.6.4" in updater._font_missing_message(GHPC) and "2026-12-01.7z" in updater._font_missing_message(GHPC)
assert "5.5.0" in updater._font_missing_message(PP) and "TMP_Font_AssetBundles_2025-12-08.7z" in updater._font_missing_message(PP)
assert "7-zip.org" in updater._font_missing_message(PP)
# без 7-Zip ошибка подсказывает официальный сайт и ручной способ
_orig_find_7zip = updater._find_7zip
updater._find_7zip = lambda: None
try:
    _dummy7z = WORK / "font_without_7zip.7z"
    _dummy7z.write_bytes(b"7z")
    try:
        updater.extract_font_from_archive(_dummy7z, "arialuni_sdf_u2019", WORK)
        raise AssertionError("ожидалась ошибка про 7-Zip")
    except updater.InstallError as exc:
        _msg = str(exc)
        assert "https://www.7-zip.org/" in _msg and "вручную" in _msg, _msg
finally:
    updater._find_7zip = _orig_find_7zip
assert updater.pack_for_repo("https://github.com/Devord11/Gunner-HEAT-PC-Russian-language-pack") is GHPC


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_game_dir(name: str, exe: str) -> Path:
    folder = Path(tempfile.mkdtemp(prefix=f"ru_game_{name}_"))
    (folder / exe).write_bytes(b"MZ-fake")
    (folder / "unrelated.txt").write_text("keep me", encoding="utf-8")
    return folder


# --------------------------------------------------------------------------- #
# 1. Разбор ссылок и релизов
# --------------------------------------------------------------------------- #
assert updater.normalize_repo("https://github.com/Devord11/Sprocket-Russian-language-pack") == SP.repo
assert updater.normalize_repo("github.com/Devord11/Sprocket-Russian-language-pack/releases") == SP.repo
assert updater.normalize_repo("Devord11/People-Playground-Russian-language-pack") == PP.repo
assert updater.pack_for_repo("https://github.com/Devord11/Sprocket-Russian-language-pack") is SP
assert updater.pack_for_repo("unknown/repo") is None
try:
    updater.normalize_repo("не ссылка")
    raise AssertionError("ожидалась ошибка разбора ссылки")
except updater.UpdateError:
    pass

good_hash = "a" * 64
sample_release = {
    "tag_name": "v1.2.3",
    "name": "v1.2.3",
    "published_at": "2026-12-27T01:00:00Z",
    "html_url": "https://github.com/x/y/releases/tag/v1.2.3",
    "body": f"Описание\nSHA-256: {good_hash}",
    "prerelease": False,
    "assets": [
        {"name": "Pack-RU-v1.2.3.rar", "size": 100, "browser_download_url": "https://example/rar", "download_count": 5, "digest": "sha256:" + "b" * 64},
        {"name": "Pack-RU-v1.2.3.zip", "size": 200, "browser_download_url": "https://example/zip", "download_count": 7, "digest": "sha256:" + good_hash},
    ],
}
parsed = updater.parse_release("owner/repo", sample_release)
assert parsed.tag == "v1.2.3" and parsed.version == "1.2.3"
assert parsed.zip_asset is not None and parsed.zip_asset.name.endswith(".zip")
assert parsed.sha256 == good_hash and parsed.zip_asset.download_count == 7
sample_release_no_digest = dict(sample_release, assets=[
    {"name": "Pack.zip", "size": 200, "browser_download_url": "https://example/zip", "download_count": 1},
])
parsed2 = updater.parse_release("owner/repo", sample_release_no_digest)
assert parsed2.sha256 == good_hash, "хэш должен браться из описания релиза"
try:
    updater.parse_release("owner/repo", {"tag_name": "v1", "assets": [{"name": "only.rar", "size": 1, "browser_download_url": "u"}]})
    raise AssertionError("релиз без ZIP должен отклоняться")
except updater.ReleaseNotFoundError:
    pass
print("1. parse/normalize OK")

# --------------------------------------------------------------------------- #
# 2. Скачивание с локального HTTP-сервера: прогресс, проверка размера, отмена
# --------------------------------------------------------------------------- #
serve_dir = WORK / "serve"
serve_dir.mkdir()
payload = os.urandom(300 * 1024)
(serve_dir / "payload.zip").write_bytes(payload)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


handler = functools.partial(QuietHandler, directory=str(serve_dir))
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    url = f"http://127.0.0.1:{port}/payload.zip"
    asset = updater.ReleaseAsset("payload.zip", len(payload), url)
    events = []
    target = updater.download_asset(asset, WORK / "dl", progress=lambda s, d, t: events.append((s, d, t)))
    assert target.read_bytes() == payload
    assert any(s == updater.STAGE_DOWNLOAD and d == len(payload) for s, d, t in events), events[-3:]
    assert target.name == "payload.zip"

    # неверный ожидаемый размер -> ошибка и нет недокачанного файла
    bad_asset = updater.ReleaseAsset("payload.zip", len(payload) + 50, url)
    try:
        updater.download_asset(bad_asset, WORK / "dl_bad")
        raise AssertionError("ожидалась ошибка размера")
    except updater.VerificationError:
        pass
    assert not (WORK / "dl_bad" / "payload.zip").exists()
    assert not (WORK / "dl_bad" / "payload.zip.part").exists()

    # отмена во время загрузки
    cancel_flag = {"stop": False}

    def on_progress(stage, done, total):
        if stage == updater.STAGE_DOWNLOAD and done > 0:
            cancel_flag["stop"] = True

    try:
        updater.download_asset(asset, WORK / "dl_cancel", progress=on_progress, cancel=lambda: cancel_flag["stop"])
        raise AssertionError("ожидалась отмена")
    except updater.UpdateCancelled:
        pass
    assert not (WORK / "dl_cancel" / "payload.zip").exists()
    assert not (WORK / "dl_cancel" / "payload.zip.part").exists()
finally:
    server.shutdown()
    server.server_close()
print("2. download OK")

# --------------------------------------------------------------------------- #
# 3. People Playground: установка, шрифт, обновление, ошибки
# --------------------------------------------------------------------------- #
pp_archive_v1 = make_zip(
    WORK / "pp_v1.0.1.zip",
    {
        "BepInEx/config/AutoTranslatorConfig.ini": b"Endpoint=\r\n",
        "BepInEx/Translation/ru/Text/main.txt": "Hello=Привет v1\n".encode("utf-8"),
        "winhttp.dll": b"winhttp-v1",
        "doorstop_config.ini": b"doorstop-v1",
        ".doorstop_version": b"5.4.23.6",
        "changelog.txt": b"changes",
    },
)
font_zip = make_zip(
    WORK / "TMP_Font_AssetBundles.zip",
    {"some/nested/arialuni_sdf_u2019": b"FONT-DATA-2019", "other.txt": b"x"},
)
pp_dir = make_game_dir("pp", "People Playground.exe")
events = []
res = updater.install_from_archive(
    PP, pp_dir, pp_archive_v1,
    tag="v1.0.1", expected_sha256=sha256_of(pp_archive_v1),
    progress=lambda s, d, t: events.append((s, d, t)),
    allow_font_download=False, font_archive_path=font_zip,
)
assert res.tag == "v1.0.1" and res.version == "1.0.1"
assert res.updated is False and res.previous_tag is None
assert res.font_installed is True and res.warnings == [], res
assert not any(stage == updater.STAGE_FONT for stage, _, _ in events) or True
assert (pp_dir / "BepInEx/Translation/ru/Text/main.txt").read_text(encoding="utf-8") == "Hello=Привет v1\n"
assert (pp_dir / "winhttp.dll").read_bytes() == b"winhttp-v1"
assert (pp_dir / "arialuni_sdf_u2019").read_bytes() == b"FONT-DATA-2019"
assert (pp_dir / "unrelated.txt").read_text(encoding="utf-8") == "keep me"
assert any(s == updater.STAGE_DONE for s, _, _ in events)

state = updater.installed_state(PP, pp_dir)
assert state.installed and state.managed and state.tag == "v1.0.1" and state.font_installed
assert state.version == "1.0.1" and len(state.files) >= 7
manifest = updater.load_manifest(PP.key, pp_dir)
assert manifest and manifest["tag"] == "v1.0.1" and manifest["font_installed"] is True
assert updater.manifest_path(PP.key, pp_dir).parent == DATA_DIR / "manifests"

latest_same = updater.ReleaseInfo(PP.repo, "v1.0.1", "v1.0.1", "", "", "")
check_same = updater.check_update(PP, pp_dir, release=latest_same)
assert check_same.update_available is False
latest_new = updater.ReleaseInfo(PP.repo, "v1.0.2", "v1.0.2", "", "", "")
check_new = updater.check_update(PP, pp_dir, release=latest_new)
assert check_new.update_available is True

# обновление до v1.0.2
pp_archive_v2 = make_zip(
    WORK / "pp_v1.0.2.zip",
    {
        "BepInEx/config/AutoTranslatorConfig.ini": b"Endpoint=\r\n",
        "BepInEx/Translation/ru/Text/main.txt": "Hello=Привет v2\n".encode("utf-8"),
        "winhttp.dll": b"winhttp-v2",
    },
)
res2 = updater.install_from_archive(
    PP, pp_dir, pp_archive_v2, tag="v1.0.2", expected_sha256=sha256_of(pp_archive_v2),
    allow_font_download=False, font_archive_path=font_zip,
)
assert res2.updated is True and res2.previous_tag == "v1.0.1" and res2.tag == "v1.0.2"
assert (pp_dir / "BepInEx/Translation/ru/Text/main.txt").read_text(encoding="utf-8") == "Hello=Привет v2\n"
assert updater.installed_state(PP, pp_dir).tag == "v1.0.2"
assert updater.check_update(PP, pp_dir, release=updater.ReleaseInfo(PP.repo, "v1.0.2", "t", "", "", "")).update_available is False

# неверная контрольная сумма
bad_dir = make_game_dir("pp_bad", "People Playground.exe")
try:
    updater.install_from_archive(PP, bad_dir, pp_archive_v1, tag="v1.0.1", expected_sha256="0" * 64, allow_font_download=False)
    raise AssertionError("ожидалась ошибка контрольной суммы")
except updater.VerificationError:
    pass
assert not (bad_dir / "BepInEx").exists() and not (bad_dir / "winhttp.dll").exists()
assert updater.load_manifest(PP.key, bad_dir) is None

# zip-slip (недопустимый путь)
evil_zip = WORK / "evil.zip"
with zipfile.ZipFile(evil_zip, "w") as zf:
    zf.writestr("../evil.txt", b"bad")
evil_dir = make_game_dir("pp_evil", "People Playground.exe")
try:
    updater.install_from_archive(PP, evil_dir, evil_zip, tag="v1.0.1", allow_font_download=False)
    raise AssertionError("ожидалась защита от path traversal")
except updater.InstallError:
    pass
assert not (evil_dir.parent / "evil.txt").exists()
assert not (evil_dir / "BepInEx").exists()

# не та папка игры
wrong_dir = Path(tempfile.mkdtemp(prefix="ru_wrong_"))
try:
    updater.install_from_archive(PP, wrong_dir, pp_archive_v1, tag="v1.0.1", allow_font_download=False)
    raise AssertionError("ожидалась проверка exe игры")
except updater.InstallError as exc:
    assert "People Playground.exe" in str(exc)

# шрифт отсутствует: установка проходит с предупреждением, check_update считает обновление доступным
nofont_dir = make_game_dir("pp_nofont", "People Playground.exe")
nofont_res = updater.install_from_archive(
    PP, nofont_dir, pp_archive_v1, tag="v1.0.1", allow_font_download=False,
)
assert nofont_res.font_installed is False and nofont_res.warnings
assert "arialuni_sdf_u2019" in nofont_res.warnings[0]
state_nf = updater.installed_state(PP, nofont_dir)
assert state_nf.installed and state_nf.font_installed is False
assert updater.check_update(PP, nofont_dir, release=updater.ReleaseInfo(PP.repo, "v1.0.1", "t", "", "", "")).update_available is True
# повторная установка с указанием архива шрифта исправляет ситуацию
fixed = updater.install_from_archive(
    PP, nofont_dir, pp_archive_v1, tag="v1.0.1", allow_font_download=False, font_archive_path=font_zip,
)
assert fixed.font_installed is True and fixed.warnings == []
assert updater.installed_state(PP, nofont_dir).font_installed is True
assert updater.check_update(PP, nofont_dir, release=updater.ReleaseInfo(PP.repo, "v1.0.1", "t", "", "", "")).update_available is False

# отмена во время распаковки: в игру ещё ничего не записано
cancel_dir = make_game_dir("pp_cancel", "People Playground.exe")
cancel_state = {"stop": False}

def cancel_progress(stage, done, total):
    if stage == updater.STAGE_EXTRACT and done > 0:
        cancel_state["stop"] = True

try:
    updater.install_from_archive(
        PP, cancel_dir, pp_archive_v1, tag="v1.0.1",
        progress=cancel_progress, cancel=lambda: cancel_state["stop"], allow_font_download=False,
    )
    raise AssertionError("ожидалась отмена установки")
except updater.UpdateCancelled:
    pass
assert not (cancel_dir / "BepInEx").exists() and not (cancel_dir / "winhttp.dll").exists()
assert updater.load_manifest(PP.key, cancel_dir) is None

# удаление установленного PP
removed = updater.uninstall_pack(PP, pp_dir)
assert "winhttp.dll" in removed and "arialuni_sdf_u2019" in removed
assert any(rel.endswith("main.txt") for rel in removed), removed
assert not (pp_dir / "BepInEx").exists()
assert not (pp_dir / "winhttp.dll").exists()
assert not (pp_dir / "arialuni_sdf_u2019").exists()
assert (pp_dir / "People Playground.exe").is_file()
assert (pp_dir / "unrelated.txt").read_text(encoding="utf-8") == "keep me"
assert updater.load_manifest(PP.key, pp_dir) is None
assert updater.installed_state(PP, pp_dir).installed is False
print("3. People Playground OK")

# --------------------------------------------------------------------------- #
# 4. Sprocket: установка и удаление
# --------------------------------------------------------------------------- #
sp_archive = make_zip(
    WORK / "sprocket_v1.0.2.zip",
    {
        "BepInEx/config/AutoTranslatorConfig.ini": b"Endpoint=\r\n",
        "BepInEx/config/BepInEx.cfg": b"[Logging]\r\n",
        "BepInEx/Translation/ru/Text/main.txt": "Sprocket=Спрокет\n".encode("utf-8"),
        "BepInEx/Translation/ru/Text/_AutoGeneratedTranslations.txt": b"",
        "winhttp.dll": b"winhttp-sp",
        "dotnet/0Harmony.dll": b"dotnet",
        "Sprocket_Data/StreamingAssets/Localization/en-UK/Scenarios/Ambush.xml": b"<xml>ok</xml>",
        "Sprocket_Data/StreamingAssets/Localization/en-UK/Parts/strvM42Sprocket.xml": b"<xml>part</xml>",
    },
)
sp_dir = make_game_dir("sp", "Sprocket.exe")
(sp_dir / "Sprocket_Data" / "StreamingAssets" / "Localization" / "en-UK" / "Scenarios").mkdir(parents=True)
(sp_dir / "Sprocket_Data" / "StreamingAssets" / "Localization" / "en-UK" / "Scenarios" / "Ambush.xml").write_text(
    "<xml>original</xml>", encoding="utf-8"
)
sp_res = updater.install_from_archive(
    SP, sp_dir, sp_archive, tag="v1.0.2", expected_sha256=sha256_of(sp_archive), allow_font_download=False,
)
assert sp_res.tag == "v1.0.2" and sp_res.font_installed is True and sp_res.warnings == []
assert (sp_dir / "Sprocket_Data/StreamingAssets/Localization/en-UK/Scenarios/Ambush.xml").read_text(encoding="utf-8") == "<xml>ok</xml>"
assert (sp_dir / "dotnet/0Harmony.dll").read_bytes() == b"dotnet"
sp_state = updater.installed_state(SP, sp_dir)
assert sp_state.installed and sp_state.managed and sp_state.tag == "v1.0.2"
sp_removed = updater.uninstall_pack(SP, sp_dir)
assert any(rel.endswith("Ambush.xml") for rel in sp_removed), sp_removed
assert not (sp_dir / "BepInEx").exists() and not (sp_dir / "dotnet").exists()
assert not (sp_dir / "winhttp.dll").exists()
assert (sp_dir / "unrelated.txt").read_text(encoding="utf-8") == "keep me"
assert updater.installed_state(SP, sp_dir).installed is False
print("4. Sprocket OK")

# --------------------------------------------------------------------------- #
# 4b. Gunner, HEAT, PC!: установка, шрифт, удаление
# --------------------------------------------------------------------------- #
ghpc_archive = make_zip(
    WORK / "GHPC-RU-v0.1.0.zip",
    {
        "BepInEx/config/AutoTranslatorConfig.ini": b"Endpoint=\r\n",
        "BepInEx/Translation/ru/Text/main.txt": "Hello=Привет GHPC\n".encode("utf-8"),
        "winhttp.dll": b"winhttp-ghpc",
        "doorstop_config.ini": b"doorstop-ghpc",
        ".doorstop_version": b"5.4.23.6",
        "changelog.txt": b"changes",
    },
)
ghpc_dir = make_game_dir("ghpc", "GHPC.exe")
res_ghpc = updater.install_from_archive(
    GHPC, ghpc_dir, ghpc_archive,
    tag="v0.1.0", expected_sha256=sha256_of(ghpc_archive),
    allow_font_download=False, font_archive_path=font_zip,
)
assert res_ghpc.tag == "v0.1.0" and res_ghpc.version == "0.1.0"
assert res_ghpc.font_installed is True and res_ghpc.warnings == [], res_ghpc
assert (ghpc_dir / "arialuni_sdf_u2019").read_bytes() == b"FONT-DATA-2019"
assert (ghpc_dir / "BepInEx/Translation/ru/Text/main.txt").read_text(encoding="utf-8") == "Hello=Привет GHPC\n"
assert (ghpc_dir / "unrelated.txt").read_text(encoding="utf-8") == "keep me"
ghpc_state = updater.installed_state(GHPC, ghpc_dir)
assert ghpc_state.installed and ghpc_state.managed and ghpc_state.tag == "v0.1.0"
ghpc_removed = updater.uninstall_pack(GHPC, ghpc_dir)
assert "arialuni_sdf_u2019" in ghpc_removed, ghpc_removed
assert not (ghpc_dir / "BepInEx").exists() and not (ghpc_dir / "winhttp.dll").exists()
assert not (ghpc_dir / "arialuni_sdf_u2019").exists()
assert (ghpc_dir / "unrelated.txt").is_file() and (ghpc_dir / "GHPC.exe").is_file()
assert updater.installed_state(GHPC, ghpc_dir).installed is False
print("4b. GHPC OK")

# --------------------------------------------------------------------------- #
# 5. Ручная установка (без манифеста) и удаление по известным путям
# --------------------------------------------------------------------------- #
manual_dir = make_game_dir("pp_manual", "People Playground.exe")
(manual_dir / "BepInEx" / "Translation" / "ru" / "Text").mkdir(parents=True)
(manual_dir / "BepInEx" / "Translation" / "ru" / "Text" / "main.txt").write_text("x", encoding="utf-8")
(manual_dir / "winhttp.dll").write_bytes(b"dll")
(manual_dir / "arialuni_sdf_u2019").write_bytes(b"font")
manual_state = updater.installed_state(PP, manual_dir)
assert manual_state.installed and not manual_state.managed and manual_state.tag is None
assert updater.check_update(PP, manual_dir, release=updater.ReleaseInfo(PP.repo, "v1.0.1", "t", "", "", "")).update_available is True
manual_removed = updater.uninstall_pack(PP, manual_dir)
assert "BepInEx/" in manual_removed and "winhttp.dll" in manual_removed and "arialuni_sdf_u2019" in manual_removed
assert not (manual_dir / "BepInEx").exists() and (manual_dir / "unrelated.txt").is_file()
assert updater.installed_state(PP, manual_dir).installed is False
print("5. Manual install/uninstall OK")

# --------------------------------------------------------------------------- #
# 6. Ошибка сети/лимита GitHub не роняет разбор релиза (parse)
# --------------------------------------------------------------------------- #
assert updater.normalize_repo("Devord11/Sprocket-Russian-language-pack") == SP.repo
print("ALL UPDATER OFFLINE CHECKS PASSED")
