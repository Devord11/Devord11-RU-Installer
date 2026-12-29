# -*- coding: utf-8 -*-
"""Темы оформления установщика и сохранение выбранной темы."""
from __future__ import annotations

import json
import os
from pathlib import Path

import core
import ui_kit
from ui_kit import Palette, blend_hex

DEFAULT_THEME = "classic"
ORDER = ["classic", "terminal", "military", "satellite", "clean"]


def _luminance(color: str) -> float:
    value = color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    r, g, b = (int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _derive(seed: dict) -> dict:
    """Достраивает производные цвета темы из основных."""
    p = dict(seed)
    bg = p["BG"]
    panel = p["PANEL"]
    card = p["CARD"]
    border = p["BORDER"]
    accent = p["ACCENT"]
    text = p["TEXT"]
    text_dim = p["TEXT_DIM"]
    muted = p["MUTED"]
    green = p.get("GREEN", "#35c98f")
    red = p.get("RED", "#ef5b63")
    red_hover = p.get("RED_HOVER", blend_hex(red, "#ffffff", 0.15))
    zip_color = p.get("ZIP", accent)
    rar_color = p.get("RAR", green)

    p.setdefault("GREEN", green)
    p.setdefault("RED", red)
    p.setdefault("RED_HOVER", red_hover)
    p.setdefault("TRACK_OFF", blend_hex(muted, bg, 0.4))
    p.setdefault("ZIP", zip_color)
    p.setdefault("RAR", rar_color)
    p.setdefault("ACCENT_HOVER", blend_hex(accent, "#ffffff", 0.16))
    p.setdefault("ON_ACCENT", "#0d0d0d" if _luminance(accent) > 0.5 else "#ffffff")
    p.setdefault("ON_DANGER", "#ffffff")
    p.setdefault("ACCENT_DIM", blend_hex(accent, card, 0.72))
    p.setdefault("CARD_INSET", blend_hex(card, bg, 0.35))
    p.setdefault("INSET_BORDER", blend_hex(border, accent, 0.12))
    p.setdefault("BUTTON_DANGER", red)
    p.setdefault("BUTTON_DANGER_HOVER", red_hover)
    p.setdefault("DANGER_OUTLINE_FG", blend_hex(red, "#ffffff", 0.25))
    p.setdefault("DANGER_OUTLINE_BORDER", blend_hex(red, card, 0.55))
    p.setdefault("DANGER_OUTLINE_BORDER_HOVER", blend_hex(red, card, 0.3))
    p.setdefault("GHOST_FG", text_dim)
    p.setdefault("GHOST_HOVER_CARD", blend_hex(card, accent, 0.15))
    p.setdefault("GHOST_HOVER_PANEL", blend_hex(panel, accent, 0.13))
    p.setdefault("GHOST_HOVER_BG", blend_hex(bg, accent, 0.13))
    p.setdefault("GHOST_DANGER_FG", blend_hex(red, text, 0.3))
    p.setdefault("GHOST_DANGER_HOVER_BG", blend_hex(red, card, 0.82))
    p.setdefault("DISABLED_BG", blend_hex(card, bg, 0.4))
    p.setdefault("DISABLED_FG", blend_hex(muted, bg, 0.35))
    p.setdefault("DISABLED_GHOST_FG", blend_hex(muted, bg, 0.45))
    p.setdefault("TOGGLE_DISABLED_TRACK", blend_hex(p["TRACK_OFF"], bg, 0.4))
    p.setdefault("TOGGLE_DISABLED_KNOB", blend_hex(text, muted, 0.45))
    p.setdefault("KNOB", "#ffffff")
    p.setdefault("PULSE_BORDER", blend_hex(accent, "#ffffff", 0.55))
    p.setdefault("STATUS_ON_TEXT", blend_hex(green, "#ffffff", 0.45))
    p.setdefault("STATUS_OFF_DOT", blend_hex(muted, card, 0.15))
    p.setdefault("STATUS_ERROR_TEXT", blend_hex(red, "#ffffff", 0.3))
    p.setdefault("BADGE_BG", p["ACCENT_DIM"])
    p.setdefault("BADGE_TEXT", blend_hex(accent, "#ffffff", 0.55))
    p.setdefault("LINK", blend_hex(accent, "#ffffff", 0.25))
    p.setdefault("LINK_HOVER", p["ACCENT_HOVER"])
    p.setdefault("ZIP_TEXT", blend_hex(zip_color, "#ffffff", 0.35))
    p.setdefault("RAR_TEXT", blend_hex(rar_color, "#ffffff", 0.35))
    p.setdefault("ROW_SEPARATOR", blend_hex(border, card, 0.5))
    p.setdefault("RED_DIM", blend_hex(red, card, 0.72))
    p.setdefault("RED_DARK", blend_hex(red, card, 0.8))
    p.setdefault("GREEN_DIM", blend_hex(green, card, 0.7))
    p.setdefault("TRACK_BG", blend_hex(bg, "#000000", 0.25))
    p.setdefault("CHIP", blend_hex(bg, "#000000", 0.25))
    p.setdefault("CHIP_BORDER", blend_hex(accent, border, 0.55))
    p.setdefault("CHIP_TEXT", blend_hex(accent, "#ffffff", 0.55))
    p.setdefault("CHIP_BG", blend_hex(card, accent, 0.10))
    p.setdefault("TOAST_BG", blend_hex(green, bg, 0.22))
    p.setdefault("TOAST_BORDER", green)
    p.setdefault("TOAST_TEXT", blend_hex(green, "#ffffff", 0.78))
    p.setdefault("BANNER_BG", p["RED_DARK"])
    p.setdefault("BANNER_BORDER", blend_hex(red, bg, 0.5))
    p.setdefault("BANNER_TEXT", blend_hex(red, "#ffffff", 0.78))
    p.setdefault("ERROR_TEXT", blend_hex(red, "#ffffff", 0.3))
    p.setdefault("BADGE_ICON", blend_hex(accent, "#ffffff", 0.55))
    p.setdefault("HAZARD_BG", panel)
    p.setdefault("HAZARD_FG", accent)
    p.setdefault("TITLEBAR_BG", panel)
    p.setdefault("TITLEBAR_FG", text)
    p.setdefault("TITLEBAR_BORDER", blend_hex(border, accent, 0.25))
    return p


_CLASSIC = {
    "BG": "#10131b",
    "PANEL": "#161b26",
    "CARD": "#1b2231",
    "CARD_HOVER": "#212a3c",
    "CARD_SELECTED": "#24304a",
    "CARD_INSET": "#151c2a",
    "INSET_BORDER": "#253049",
    "BORDER": "#28324a",
    "BORDER_HOVER": "#3c4b6e",
    "TEXT": "#eef1f8",
    "TEXT_DIM": "#c3cbdc",
    "MUTED": "#8b95ad",
    "ACCENT": "#5b7cfa",
    "ACCENT_HOVER": "#6f8dff",
    "ACCENT_DIM": "#26355f",
    "ON_ACCENT": "#ffffff",
    "ON_DANGER": "#ffffff",
    "BUTTON_DANGER": "#d9454f",
    "BUTTON_DANGER_HOVER": "#ff6f76",
    "DANGER_OUTLINE_FG": "#ff8a91",
    "DANGER_OUTLINE_BORDER": "#6e3038",
    "DANGER_OUTLINE_BORDER_HOVER": "#8a3b45",
    "GHOST_FG": "#c3cbdc",
    "GHOST_HOVER_CARD": "#263147",
    "GHOST_HOVER_PANEL": "#1e2636",
    "GHOST_HOVER_BG": "#1a2233",
    "GHOST_DANGER_FG": "#c98a92",
    "GHOST_DANGER_HOVER_BG": "#2c1c24",
    "DISABLED_BG": "#1f2736",
    "DISABLED_FG": "#5b657c",
    "DISABLED_GHOST_FG": "#576176",
    "TOGGLE_DISABLED_TRACK": "#2a3242",
    "TOGGLE_DISABLED_KNOB": "#768096",
    "KNOB": "#ffffff",
    "PULSE_BORDER": "#b7c7ff",
    "STATUS_ON_TEXT": "#93e3c4",
    "STATUS_OFF_DOT": "#5d6982",
    "STATUS_ERROR_TEXT": "#ff9da3",
    "BADGE_BG": "#26355f",
    "BADGE_TEXT": "#bfd0ff",
    "LINK": "#8fa9ff",
    "LINK_HOVER": "#6f8dff",
    "ZIP_TEXT": "#a9c0ff",
    "RAR_TEXT": "#8fe3c5",
    "ROW_SEPARATOR": "#232d42",
    "TOAST_BG": "#1c2a33",
    "TOAST_BORDER": "#35c98f",
    "TOAST_TEXT": "#d7f5e8",
    "BANNER_BG": "#3b2026",
    "BANNER_BORDER": "#6e3038",
    "BANNER_TEXT": "#ffc0c4",
    "ERROR_TEXT": "#ff9da3",
    "BADGE_ICON": "#b8c9ff",
    "GREEN": "#35c98f",
    "GREEN_DIM": "#1f5c47",
    "RED": "#ef5b63",
    "RED_HOVER": "#ff6f76",
    "RED_DIM": "#5a262b",
    "RED_DARK": "#3b2026",
    "TRACK_OFF": "#3a4458",
    "TRACK_BG": "#111826",
    "CHIP": "#0d131f",
    "CHIP_BORDER": "#2a3a5e",
    "CHIP_TEXT": "#9fc2ff",
    "CHIP_BG": "#1f293d",
    "ZIP": "#6b8cff",
    "RAR": "#35c98f",
    "HAZARD_BG": "#23262f",
    "HAZARD_FG": "#e6a817",
    "TITLEBAR_BG": "#161b26",
    "TITLEBAR_FG": "#eef1f8",
    "TITLEBAR_BORDER": "#354576",
}

_TERMINAL = _derive(
    {
        "BG": "#050907",
        "PANEL": "#08110b",
        "CARD": "#0c1a11",
        "CARD_HOVER": "#102517",
        "CARD_SELECTED": "#0f2a1a",
        "BORDER": "#1c3a25",
        "BORDER_HOVER": "#2b6a45",
        "TEXT": "#d7ffe3",
        "TEXT_DIM": "#a9e6bd",
        "MUTED": "#5f9a74",
        "ACCENT": "#23e37a",
        "ACCENT_HOVER": "#4fff9b",
        "ACCENT_DIM": "#0f3a22",
        "GREEN": "#23e37a",
        "RED": "#ff5c5c",
        "RED_HOVER": "#ff7b7b",
        "TRACK_OFF": "#1e3527",
        "ZIP": "#23e37a",
        "RAR": "#e6c84f",
        "CHIP": "#04120a",
        "CHIP_BORDER": "#1f4c31",
        "CHIP_TEXT": "#7dffb0",
        "CHIP_BG": "#0e2417",
    }
)

_MILITARY = _derive(
    {
        "BG": "#0c0b08",
        "PANEL": "#12110c",
        "CARD": "#191710",
        "CARD_HOVER": "#211e14",
        "CARD_SELECTED": "#2a2414",
        "BORDER": "#332d1e",
        "BORDER_HOVER": "#5a4c2a",
        "TEXT": "#f2ecd9",
        "TEXT_DIM": "#d8cfb4",
        "MUTED": "#9b9072",
        "ACCENT": "#e6a817",
        "ACCENT_HOVER": "#ffbe33",
        "ACCENT_DIM": "#3b2f10",
        "GREEN": "#a8c256",
        "RED": "#e0554d",
        "RED_HOVER": "#ef6e66",
        "TRACK_OFF": "#3a3322",
        "ZIP": "#e6a817",
        "RAR": "#a8c256",
        "CHIP": "#0d0c07",
        "CHIP_BORDER": "#4a3d20",
        "CHIP_TEXT": "#f2c14e",
        "CHIP_BG": "#241f12",
        "HAZARD_BG": "#17140c",
        "HAZARD_FG": "#e6a817",
    }
)

_SATELLITE = _derive(
    {
        "BG": "#070a16",
        "PANEL": "#0c1020",
        "CARD": "#12182c",
        "CARD_HOVER": "#18203a",
        "CARD_SELECTED": "#1d2545",
        "BORDER": "#232b4c",
        "BORDER_HOVER": "#3e4a7a",
        "TEXT": "#eef1ff",
        "TEXT_DIM": "#c5cbe8",
        "MUTED": "#818ab5",
        "ACCENT": "#f2b632",
        "ACCENT_HOVER": "#ffcb52",
        "ACCENT_DIM": "#3a2f14",
        "GREEN": "#45d6a0",
        "RED": "#ff6470",
        "RED_HOVER": "#ff7f89",
        "TRACK_OFF": "#2a3358",
        "ZIP": "#f2b632",
        "RAR": "#8b6cff",
        "CHIP": "#060915",
        "CHIP_BORDER": "#3b3358",
        "CHIP_TEXT": "#ffd77a",
        "CHIP_BG": "#1b2140",
        "BADGE_BG": "#2a2358",
        "BADGE_TEXT": "#cfc3ff",
        "LINK": "#c1b2ff",
        "LINK_HOVER": "#d7ccff",
        "ZIP_TEXT": "#ffe08a",
        "RAR_TEXT": "#c3b3ff",
    }
)

_CLEAN = _derive(
    {
        "BG": "#16171a",
        "PANEL": "#1c1d21",
        "CARD": "#232429",
        "CARD_HOVER": "#2a2c32",
        "CARD_SELECTED": "#2c3038",
        "BORDER": "#2e3037",
        "BORDER_HOVER": "#444852",
        "TEXT": "#f4f5f7",
        "TEXT_DIM": "#c8cbd2",
        "MUTED": "#8a8e99",
        "ACCENT": "#3b82f6",
        "ACCENT_HOVER": "#5b9bff",
        "ACCENT_DIM": "#1e3a66",
        "GREEN": "#3ecf8e",
        "RED": "#ef5b63",
        "RED_HOVER": "#ff6f76",
        "TRACK_OFF": "#3a3d45",
        "ZIP": "#3b82f6",
        "RAR": "#3ecf8e",
        "CHIP": "#141519",
        "CHIP_BORDER": "#343a44",
        "CHIP_TEXT": "#a8c7ff",
        "CHIP_BG": "#2a2d34",
    }
)

THEMES: dict[str, dict] = {
    "classic": {
        "id": "classic",
        "name": "Классическая",
        "description": "Тёмно-синяя классика оформления",
        "palette": dict(_CLASSIC),
        "font": "Segoe UI",
        "radius": 9,
        "hazard": False,
    },
    "terminal": {
        "id": "terminal",
        "name": "Терминал",
        "description": "Чёрно-зелёный терминал с моноширинным шрифтом",
        "palette": _TERMINAL,
        "font": "Consolas",
        "radius": 3,
        "hazard": False,
    },
    "military": {
        "id": "military",
        "name": "Военный",
        "description": "Хаки, янтарный акцент и сигнальная лента",
        "palette": _MILITARY,
        "font": "Bahnschrift",
        "radius": 3,
        "hazard": True,
    },
    "satellite": {
        "id": "satellite",
        "name": "Спутник",
        "description": "Космическая синева с золотым акцентом",
        "palette": _SATELLITE,
        "font": "Segoe UI",
        "radius": 8,
        "hazard": False,
    },
    "clean": {
        "id": "clean",
        "name": "Чистый",
        "description": "Графит и чистый синий без лишнего",
        "palette": _CLEAN,
        "font": "Segoe UI",
        "radius": 6,
        "hazard": False,
    },
}


def apply_theme(theme_id: str) -> str:
    """Применяет тему к палитре и настройкам шрифтов/скруглений."""
    if theme_id not in THEMES:
        theme_id = DEFAULT_THEME
    meta = THEMES[theme_id]
    for key, value in meta["palette"].items():
        setattr(Palette, key, value)
    Palette.THEME_ID = theme_id
    Palette.THEME_NAME = meta["name"]
    Palette.RADIUS = meta.get("radius", 9)
    Palette.HAZARD = bool(meta.get("hazard", False))
    ui_kit.set_font_family(meta.get("font", "Segoe UI"))
    return theme_id


def _settings_file() -> Path:
    return core.app_home() / "settings.json"


def load_saved_theme() -> str:
    path = _settings_file()
    if not path.is_file():
        return DEFAULT_THEME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_THEME
    theme_id = data.get("theme") if isinstance(data, dict) else None
    return theme_id if theme_id in THEMES else DEFAULT_THEME


def save_theme(theme_id: str) -> None:
    if theme_id not in THEMES:
        return
    path = _settings_file()
    data: dict = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError):
            data = {}
    data["theme"] = theme_id
    tmp = path.with_suffix(".json.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


apply_theme(DEFAULT_THEME)
