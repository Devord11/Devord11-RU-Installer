# -*- coding: utf-8 -*-
"""Общие элементы интерфейса установщика: палитра, кнопки, тумблер, карточки, анимации."""
from __future__ import annotations

import ctypes
import math
import sys
import tkinter as tk
from ctypes import wintypes
from functools import lru_cache
from pathlib import Path
from tkinter import font as tkfont, ttk

from PIL import Image, ImageTk

import core

SCALE = 1.0
FONT_FAMILY = "Segoe UI"


def set_font_family(family: str) -> None:
    global FONT_FAMILY
    FONT_FAMILY = family


def px(value: float) -> int:
    return int(round(value * SCALE))


def font(size: int, weight: str = "normal", family: str | None = None):
    return (family or FONT_FAMILY, size, weight)


class Palette:
    THEME_ID = "classic"
    THEME_NAME = "Классическая"
    RADIUS = 9
    HAZARD = False
    HAZARD_BG = "#23262f"
    HAZARD_FG = "#e6a817"
    TITLEBAR_BG = "#161b26"
    TITLEBAR_FG = "#eef1f8"
    TITLEBAR_BORDER = "#354576"

    BG = "#10131b"
    PANEL = "#161b26"
    CARD = "#1b2231"
    CARD_HOVER = "#212a3c"
    CARD_SELECTED = "#24304a"
    CARD_INSET = "#151c2a"
    INSET_BORDER = "#253049"
    BORDER = "#28324a"
    BORDER_HOVER = "#3c4b6e"
    TEXT = "#eef1f8"
    TEXT_DIM = "#c3cbdc"
    MUTED = "#8b95ad"
    ACCENT = "#5b7cfa"
    ACCENT_HOVER = "#6f8dff"
    ACCENT_DIM = "#26355f"
    ON_ACCENT = "#ffffff"
    ON_DANGER = "#ffffff"
    BUTTON_DANGER = "#d9454f"
    BUTTON_DANGER_HOVER = "#ff6f76"
    DANGER_OUTLINE_FG = "#ff8a91"
    DANGER_OUTLINE_BORDER = "#6e3038"
    DANGER_OUTLINE_BORDER_HOVER = "#8a3b45"
    GHOST_FG = "#c3cbdc"
    GHOST_HOVER_CARD = "#263147"
    GHOST_HOVER_PANEL = "#1e2636"
    GHOST_HOVER_BG = "#1a2233"
    GHOST_DANGER_FG = "#c98a92"
    GHOST_DANGER_HOVER_BG = "#2c1c24"
    DISABLED_BG = "#1f2736"
    DISABLED_FG = "#5b657c"
    DISABLED_GHOST_FG = "#576176"
    TOGGLE_DISABLED_TRACK = "#2a3242"
    TOGGLE_DISABLED_KNOB = "#768096"
    KNOB = "#ffffff"
    PULSE_BORDER = "#b7c7ff"
    STATUS_ON_TEXT = "#93e3c4"
    STATUS_OFF_DOT = "#5d6982"
    STATUS_ERROR_TEXT = "#ff9da3"
    BADGE_BG = "#26355f"
    BADGE_TEXT = "#bfd0ff"
    LINK = "#8fa9ff"
    LINK_HOVER = "#6f8dff"
    ZIP_TEXT = "#a9c0ff"
    RAR_TEXT = "#8fe3c5"
    ROW_SEPARATOR = "#232d42"
    TOAST_BG = "#1c2a33"
    TOAST_BORDER = "#35c98f"
    TOAST_TEXT = "#d7f5e8"
    BANNER_BG = "#3b2026"
    BANNER_BORDER = "#6e3038"
    BANNER_TEXT = "#ffc0c4"
    ERROR_TEXT = "#ff9da3"
    BADGE_ICON = "#b8c9ff"
    GREEN = "#35c98f"
    GREEN_DIM = "#1f5c47"
    RED = "#ef5b63"
    RED_HOVER = "#ff6f76"
    RED_DIM = "#5a262b"
    RED_DARK = "#3b2026"
    TRACK_OFF = "#3a4458"
    TRACK_BG = "#111826"
    CHIP = "#0d131f"
    CHIP_BORDER = "#2a3a5e"
    CHIP_TEXT = "#9fc2ff"
    CHIP_BG = "#1f293d"
    ZIP = "#6b8cff"
    RAR = "#35c98f"


@lru_cache(maxsize=256)
def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def blend_hex(color_a: str, color_b: str, amount: float) -> str:
    if amount <= 0:
        return color_a
    if amount >= 1:
        return color_b
    a, b = _rgb(color_a), _rgb(color_b)
    return "#%02x%02x%02x" % tuple(
        int(round(a[i] + (b[i] - a[i]) * amount)) for i in range(3)
    )


def ease_out(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1 - (1 - value) ** 3


def resource_path(name: str) -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidate = Path(base) / "assets" / name
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent / "assets" / name


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def set_window_icon(window: tk.Misc) -> None:
    try:
        window.iconbitmap(str(resource_path("app.ico")))
    except (tk.TclError, OSError):
        pass


def _to_colorref(hex_color: str) -> int:
    value = hex_color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    r = int(value[0:2], 16)
    g = int(value[2:4], 16)
    b = int(value[4:6], 16)
    return r | (g << 8) | (b << 16)


_dwm_api = None


def _get_dwm_api():
    global _dwm_api
    if _dwm_api is None:
        try:
            dwmapi = ctypes.WinDLL("dwmapi")
            dwmapi.DwmSetWindowAttribute.argtypes = [
                wintypes.HWND,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
            user32 = ctypes.WinDLL("user32")
            user32.GetParent.argtypes = [wintypes.HWND]
            user32.GetParent.restype = wintypes.HWND
            _dwm_api = (dwmapi, user32)
        except Exception:
            _dwm_api = False
    return _dwm_api


def apply_titlebar_theme(window: tk.Misc) -> None:
    """Окрашивает системный заголовок окна в цвета текущей темы (Windows 10/11)."""
    if not sys.platform.startswith("win"):
        return
    api = _get_dwm_api()
    if not api:
        return
    dwmapi, user32 = api
    try:
        window.update_idletasks()
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        dark = ctypes.c_int(1)
        # 20 — DWMWA_USE_IMMERSIVE_DARK_MODE (Windows 10 2004+), 19 — старый вариант
        if dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark)) != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark), ctypes.sizeof(dark))
        for attribute, color in (
            (35, _to_colorref(Palette.TITLEBAR_BG)),   # DWMWA_CAPTION_COLOR
            (36, _to_colorref(Palette.TITLEBAR_FG)),   # DWMWA_TEXT_COLOR
            (34, _to_colorref(Palette.TITLEBAR_BORDER)),  # DWMWA_BORDER_COLOR
        ):
            value = ctypes.c_uint(color)
            dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def fade_in(window: tk.Misc, steps: int = 8, delay: int = 16, start: float = 0.05) -> None:
    """Плавное появление окна (работает для Toplevel на Windows)."""
    try:
        window.attributes("-alpha", start)
    except tk.TclError:
        return

    def step(index: int) -> None:
        try:
            window.attributes("-alpha", min(1.0, start + (1.0 - start) * index / steps))
            if index < steps:
                window.after(delay, step, index + 1)
        except tk.TclError:
            pass

    window.after(delay, step, 1)


def fill_round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, fill: str) -> None:
    """Рисует прямоугольник со скруглёнными углами (без обводки)."""
    if x2 <= x1 or y2 <= y1:
        return
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    if r <= 0:
        canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline="")
        return
    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="")
    canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline="")
    canvas.create_oval(x1, y1, x1 + 2 * r, y1 + 2 * r, fill=fill, outline="")
    canvas.create_oval(x2 - 2 * r, y1, x2, y1 + 2 * r, fill=fill, outline="")
    canvas.create_oval(x1, y2 - 2 * r, x1 + 2 * r, y2, fill=fill, outline="")
    canvas.create_oval(x2 - 2 * r, y2 - 2 * r, x2, y2, fill=fill, outline="")


def draw_glyph(canvas: tk.Canvas, name: str, cx: float, cy: float, color: str) -> None:
    """Простые векторные значки для кнопок."""
    s = px(6)
    w = max(2, px(1.8))
    if name == "plus":
        r = px(4.5)
        canvas.create_line(cx - r, cy, cx + r, cy, fill=color, width=w, capstyle="round")
        canvas.create_line(cx, cy - r, cx, cy + r, fill=color, width=w, capstyle="round")
    elif name == "play":
        r = px(5.5)
        canvas.create_polygon(
            cx - r * 0.55, cy - r, cx - r * 0.55, cy + r, cx + r * 0.85, cy, fill=color, outline=""
        )
    elif name == "folder":
        canvas.create_polygon(
            cx - s, cy - s * 0.55,
            cx - s * 0.15, cy - s * 0.55,
            cx + s * 0.12, cy - s * 0.18,
            cx + s, cy - s * 0.18,
            cx + s, cy + s * 0.75,
            cx - s, cy + s * 0.75,
            fill=color, outline="",
        )
    elif name == "trash":
        canvas.create_line(cx - s, cy - s * 0.55, cx + s, cy - s * 0.55, fill=color, width=w, capstyle="round")
        canvas.create_line(
            cx - s * 0.35, cy - s * 0.55, cx - s * 0.35, cy - s * 0.9,
            cx + s * 0.35, cy - s * 0.9, cx + s * 0.35, cy - s * 0.55,
            fill=color, width=w, capstyle="round",
        )
        canvas.create_line(
            cx - s * 0.7, cy - s * 0.35, cx - s * 0.52, cy + s * 0.9,
            cx + s * 0.52, cy + s * 0.9, cx + s * 0.7, cy - s * 0.35,
            fill=color, width=w, capstyle="round",
        )
        canvas.create_line(cx - s * 0.18, cy - s * 0.05, cx - s * 0.14, cy + s * 0.55,
                           fill=color, width=max(1, w - 1), capstyle="round")
        canvas.create_line(cx + s * 0.18, cy - s * 0.05, cx + s * 0.14, cy + s * 0.55,
                           fill=color, width=max(1, w - 1), capstyle="round")
    elif name == "external":
        k = px(5)
        canvas.create_line(
            cx - k, cy - k * 0.15, cx - k, cy + k,
            cx + k * 0.6, cy + k, cx + k * 0.6, cy + k * 0.35,
            fill=color, width=w, joinstyle="round", capstyle="round",
        )
        canvas.create_line(cx - k * 0.15, cy + k * 0.15, cx + k, cy - k, fill=color, width=w, capstyle="round")
        canvas.create_line(
            cx + k * 0.3, cy - k, cx + k, cy - k, cx + k, cy - k * 0.3,
            fill=color, width=w, joinstyle="round", capstyle="round",
        )
    elif name == "refresh":
        k = px(5)
        canvas.create_arc(
            cx - k, cy - k, cx + k, cy + k, start=45, extent=280, style="arc", outline=color, width=w
        )
        ax, ay = cx + k * 0.72, cy - k * 0.62
        canvas.create_polygon(
            ax + px(2.4), ay + px(0.4), ax - px(2.0), ay - px(2.0), ax + px(1.2), ay + px(3.0),
            fill=color, outline="",
        )
    elif name == "theme":
        k = px(5)
        w = max(2, px(1.6))
        r = px(1.8)
        for offset, knob_x in ((-k * 0.65, -k * 0.25), (0.0, k * 0.45), (k * 0.65, -k * 0.5)):
            y = cy + offset
            canvas.create_line(cx - k, y, cx + k, y, fill=color, width=w, capstyle="round")
            canvas.create_oval(
                cx + knob_x - r, y - r, cx + knob_x + r, y + r, fill=color, outline=""
            )
    elif name == "code":
        k = px(5)
        w = max(2, px(1.7))
        canvas.create_line(
            cx - k * 0.45, cy - k * 0.7, cx - k, cy, cx - k * 0.45, cy + k * 0.7,
            fill=color, width=w, joinstyle="round", capstyle="round",
        )
        canvas.create_line(
            cx + k * 0.45, cy - k * 0.7, cx + k, cy, cx + k * 0.45, cy + k * 0.7,
            fill=color, width=w, joinstyle="round", capstyle="round",
        )
        canvas.create_line(
            cx + k * 0.25, cy - k * 0.85, cx - k * 0.25, cy + k * 0.85,
            fill=color, width=w, capstyle="round",
        )
    elif name == "notes":
        k = px(4.5)
        w = max(2, px(1.6))
        canvas.create_line(
            cx - k * 0.65, cy - k, cx + k * 0.65, cy - k,
            cx + k * 0.65, cy + k, cx - k * 0.65, cy + k,
            cx - k * 0.65, cy - k,
            fill=color, width=w, joinstyle="round", capstyle="round",
        )
        for row_y in (-0.36, 0.0, 0.36):
            canvas.create_line(
                cx - k * 0.25, cy + k * row_y, cx + k * 0.32, cy + k * row_y,
                fill=color, width=max(1, w - 1), capstyle="round",
            )
    elif name == "chevron_right":
        k = px(4)
        w = max(2, px(1.8))
        canvas.create_line(
            cx - k * 0.4, cy - k, cx + k * 0.55, cy, cx - k * 0.4, cy + k,
            fill=color, width=w, joinstyle="round", capstyle="round",
        )
    elif name == "chevron_down":
        k = px(4)
        w = max(2, px(1.8))
        canvas.create_line(
            cx - k, cy - k * 0.4, cx, cy + k * 0.55, cx + k, cy - k * 0.4,
            fill=color, width=w, joinstyle="round", capstyle="round",
        )


def ellipsize(text: str, max_width: int, size: int, weight: str = "normal") -> str:
    measure = tkfont.Font(family=FONT_FAMILY, size=size, weight=weight)
    if measure.measure(text) <= max_width:
        return text
    shortened = text
    while len(shortened) > 1 and measure.measure(shortened + "…") > max_width:
        shortened = shortened[:-1]
    return shortened.rstrip() + "…"


def make_dot(parent: tk.Misc, bg: str, color: str, size: int = 9) -> tuple[tk.Canvas, int]:
    d = px(size)
    canvas = tk.Canvas(parent, width=d, height=d, bg=bg, highlightthickness=0, bd=0)
    item = canvas.create_oval(1, 1, d - 1, d - 1, fill=color, outline="")
    return canvas, item


# --------------------------------------------------------------------------- #
#  Кнопка со скруглёнными углами и плавным hover
# --------------------------------------------------------------------------- #
class RoundedButton(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command=None,
        kind: str = "primary",
        icon: str | None = None,
        width: int | None = None,
        height: int = 38,
        bg: str | None = None,
        text_size: int = 10,
        font_weight: str = "bold",
    ):
        self.kind = kind
        self.text = text
        self.command = command
        self.icon = icon
        self.bg_color = bg if bg is not None else parent.cget("bg")
        self.text_size = text_size
        self.font_weight = font_weight
        self.disabled = False
        self._hover = False
        self._pressed = False
        self._hover_amt = 0.0
        self._hover_after = None

        measure = tkfont.Font(family=FONT_FAMILY, size=text_size, weight=font_weight)
        self._text_w = measure.measure(text)
        self._icon_w = px(13) if icon else 0
        self._gap = px(7) if icon else 0
        auto_width = self._text_w + (self._icon_w + self._gap if icon else 0) + px(32)
        self._fixed_width = int(width) if width else None
        self._bw = self._fixed_width if self._fixed_width else int(auto_width)
        self._bh = px(height)

        super().__init__(
            parent,
            width=self._bw,
            height=self._bh,
            bg=self.bg_color,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _colors(self):
        if self.disabled:
            if self.kind in ("secondary", "danger_outline"):
                return Palette.CARD, Palette.CARD, Palette.DISABLED_FG, Palette.BORDER, Palette.BORDER
            if self.kind in ("ghost", "ghost_danger"):
                return self.bg_color, self.bg_color, Palette.DISABLED_GHOST_FG, None, None
            return Palette.DISABLED_BG, Palette.DISABLED_BG, Palette.DISABLED_FG, None, None
        if self.kind == "primary":
            return Palette.ACCENT, Palette.ACCENT_HOVER, Palette.ON_ACCENT, None, None
        if self.kind == "secondary":
            return Palette.CARD, Palette.CARD_HOVER, Palette.TEXT, Palette.BORDER, Palette.BORDER_HOVER
        if self.kind == "danger":
            return (
                Palette.BUTTON_DANGER,
                Palette.BUTTON_DANGER_HOVER,
                Palette.ON_DANGER,
                None,
                None,
            )
        if self.kind == "danger_outline":
            return (
                Palette.CARD,
                Palette.RED_DARK,
                Palette.DANGER_OUTLINE_FG,
                Palette.DANGER_OUTLINE_BORDER,
                Palette.DANGER_OUTLINE_BORDER_HOVER,
            )
        if self.kind == "ghost":
            if self.bg_color == Palette.CARD:
                hover = Palette.GHOST_HOVER_CARD
            elif self.bg_color == Palette.PANEL:
                hover = Palette.GHOST_HOVER_PANEL
            else:
                hover = Palette.GHOST_HOVER_BG
            return self.bg_color, hover, Palette.GHOST_FG, None, None
        if self.kind == "ghost_danger":
            return (
                self.bg_color,
                Palette.GHOST_DANGER_HOVER_BG,
                Palette.GHOST_DANGER_FG,
                None,
                None,
            )
        return Palette.CARD, Palette.CARD_HOVER, Palette.TEXT, Palette.BORDER, Palette.BORDER_HOVER

    def _draw(self) -> None:
        self.delete("all")
        fill, hover, fg, border, border_hover = self._colors()
        amount = ease_out(self._hover_amt)
        active_fill = blend_hex(fill, hover, amount)
        active_border = blend_hex(border, border_hover, amount) if border and border_hover else border
        inset = px(1) if (self._pressed and not self.disabled) else 0
        x1, y1, x2, y2 = inset, inset, self._bw - inset, self._bh - inset
        radius = px(Palette.RADIUS)
        if active_border:
            fill_round_rect(self, x1, y1, x2, y2, radius, active_border)
            fill_round_rect(self, x1 + 1, y1 + 1, x2 - 1, y2 - 1, max(0, radius - 1), active_fill)
        else:
            fill_round_rect(self, x1, y1, x2, y2, radius, active_fill)
        content_w = self._text_w + (self._icon_w + self._gap if self.icon else 0)
        start_x = (self._bw - content_w) / 2
        if self.icon:
            draw_glyph(self, self.icon, start_x + self._icon_w / 2, self._bh / 2, fg)
        self.create_text(
            start_x + (self._icon_w + self._gap if self.icon else 0),
            self._bh / 2,
            text=self.text,
            anchor="w",
            fill=fg,
            font=font(self.text_size, self.font_weight),
        )

    def _animate_hover(self, target: float) -> None:
        if self._hover_after is not None:
            try:
                self.after_cancel(self._hover_after)
            except tk.TclError:
                pass
            self._hover_after = None
        start = self._hover_amt
        steps = 5
        index = 0

        def step() -> None:
            nonlocal index
            index += 1
            self._hover_amt = start + (target - start) * ease_out(index / steps)
            self._hover_after = None
            try:
                if not self.winfo_exists():
                    return
                self._draw()
            except tk.TclError:
                return
            if index < steps:
                self._hover_after = self.after(16, step)

        step()

    def _on_destroy(self, event) -> None:
        if event.widget is self and self._hover_after is not None:
            try:
                self.after_cancel(self._hover_after)
            except tk.TclError:
                pass
            self._hover_after = None

    def set_disabled(self, disabled: bool) -> None:
        if self.disabled == disabled:
            return
        self.disabled = disabled
        self._hover = False
        self._pressed = False
        self._hover_amt = 0.0
        self.configure(cursor="arrow" if disabled else "hand2")
        self._draw()

    def set_text(self, text: str) -> None:
        """Меняет подпись кнопки и, если ширина не задана вручную, пересчитывает её."""
        if self.text == text:
            return
        self.text = text
        measure = tkfont.Font(family=FONT_FAMILY, size=self.text_size, weight=self.font_weight)
        self._text_w = measure.measure(text)
        if self._fixed_width is None:
            new_w = int(self._text_w + (self._icon_w + self._gap if self.icon else 0) + px(32))
            if new_w != self._bw:
                self._bw = new_w
                self.configure(width=self._bw)
        self._draw()

    def _on_enter(self, _event):
        if self.disabled:
            return
        self._hover = True
        self._animate_hover(1.0)

    def _on_leave(self, _event):
        self._hover = False
        self._pressed = False
        if not self.disabled:
            self._animate_hover(0.0)

    def _on_press(self, _event):
        if self.disabled:
            return
        self._pressed = True
        self._hover_amt = 1.0
        self._draw()

    def _on_release(self, event):
        if self.disabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        self._hover_amt = 1.0
        self._draw()
        if was_pressed and 0 <= event.x <= self._bw and 0 <= event.y <= self._bh:
            if self.command:
                self.command()


# --------------------------------------------------------------------------- #
#  Переключатель с плавной анимацией
# --------------------------------------------------------------------------- #
class ToggleSwitch(tk.Canvas):
    def __init__(self, parent: tk.Misc, command=None, bg: str = Palette.CARD, value: bool = False):
        self._sw = px(54)
        self._sh = px(28)
        super().__init__(
            parent, width=self._sw, height=self._sh, bg=bg, highlightthickness=0, bd=0, cursor="hand2"
        )
        self.command = command
        self.value = bool(value)
        self.enabled = True
        self._pos = 1.0 if value else 0.0
        self._bump = 0.0
        self._anim_after = None
        self.bind("<Button-1>", self._on_click)
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        if not self.enabled:
            track = Palette.TOGGLE_DISABLED_TRACK
        else:
            track = blend_hex(Palette.TRACK_OFF, Palette.GREEN, ease_out(self._pos))
        fill_round_rect(self, 0, 0, self._sw, self._sh, self._sh / 2, track)
        pad = px(4)
        d = self._sh - 2 * pad
        travel = self._sw - 2 * pad - d
        center = pad + d / 2 + travel * self._pos
        stretch = self._bump * px(7)
        knob_w = d + stretch
        x = center - knob_w / 2
        knob = Palette.KNOB if self.enabled else Palette.TOGGLE_DISABLED_KNOB
        self.create_oval(x, pad, x + knob_w, pad + d, fill=knob, outline="")

    def _on_destroy(self, event) -> None:
        if event.widget is self and self._anim_after is not None:
            try:
                self.after_cancel(self._anim_after)
            except tk.TclError:
                pass
            self._anim_after = None

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def set_state(self, value: bool, animate: bool = True) -> None:
        if self._anim_after is not None:
            try:
                self.after_cancel(self._anim_after)
            except tk.TclError:
                pass
            self._anim_after = None
        self.value = bool(value)
        target = 1.0 if value else 0.0
        if not animate or not self.enabled:
            self._pos = target
            self._bump = 0.0
            self._draw()
            return
        start = self._pos
        steps = 10
        index = 0

        def step() -> None:
            nonlocal index
            index += 1
            t = index / steps
            self._pos = start + (target - start) * ease_out(t)
            self._bump = math.sin(math.pi * t)
            self._anim_after = None
            try:
                if not self.winfo_exists():
                    return
                self._draw()
            except tk.TclError:
                return
            if index < steps:
                self._anim_after = self.after(14, step)
            else:
                self._pos = target
                self._bump = 0.0
                self._draw()

        step()

    def _on_click(self, _event) -> None:
        if not self.enabled:
            return
        new_value = not self.value
        self.set_state(new_value, animate=True)
        if self.command:
            self.command(new_value)


# --------------------------------------------------------------------------- #
#  Спиннер загрузки
# --------------------------------------------------------------------------- #
class Spinner(tk.Canvas):
    def __init__(self, parent: tk.Misc, bg: str, color: str = Palette.ACCENT, size: int = 14):
        self._size = px(size)
        super().__init__(
            parent, width=self._size, height=self._size, bg=bg, highlightthickness=0, bd=0
        )
        self._color = color
        self._width = max(2, px(2))
        self._angle = 0
        self._after = None
        self.bind("<Destroy>", self._on_destroy)
        self._tick()

    def _tick(self) -> None:
        try:
            if not self.winfo_exists():
                return
            self.delete("all")
            pad = self._width / 2 + 1
            self.create_arc(
                pad, pad, self._size - pad, self._size - pad,
                start=self._angle, extent=100, style="arc",
                outline=self._color, width=self._width,
            )
            self._angle = (self._angle - 32) % 360
            self._after = self.after(65, self._tick)
        except tk.TclError:
            self._after = None

    def _on_destroy(self, event) -> None:
        if event.widget is self and self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None


# --------------------------------------------------------------------------- #
#  Полоса соотношения ZIP / RAR
# --------------------------------------------------------------------------- #
class SplitBar(tk.Canvas):
    def __init__(self, parent: tk.Misc, bg: str = Palette.CARD, height: int = 8):
        self._bar_h = px(height)
        super().__init__(parent, height=self._bar_h, bg=bg, highlightthickness=0, bd=0)
        self._zip = 0
        self._rar = 0
        self._progress = 1.0
        self._after = None
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _on_destroy(self, event) -> None:
        if event.widget is self and self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def set_values(self, zip_count: int, rar_count: int, animate: bool = True) -> None:
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        self._zip = int(zip_count)
        self._rar = int(rar_count)
        if not animate or (self._zip + self._rar) == 0:
            self._progress = 1.0
            self._draw()
            return
        self._progress = 0.0
        steps = 14
        index = 0

        def step() -> None:
            nonlocal index
            index += 1
            self._after = None
            try:
                if not self.winfo_exists():
                    return
                self._progress = ease_out(index / steps)
                self._draw()
            except tk.TclError:
                return
            if index < steps:
                self._after = self.after(22, step)
            else:
                self._progress = 1.0
                self._draw()

        step()

    def _draw(self) -> None:
        try:
            width = self.winfo_width()
            self.delete("all")
        except tk.TclError:
            return
        height = self._bar_h
        if width <= 1:
            return
        radius = height / 2
        fill_round_rect(self, 0, 0, width, height, radius, Palette.TRACK_BG)
        total = self._zip + self._rar
        if total <= 0 or self._progress <= 0:
            return
        gap = px(2) if (self._zip > 0 and self._rar > 0) else 0
        usable = width - gap
        zip_w = usable * (self._zip / total) * self._progress
        rar_w = usable * (self._rar / total) * self._progress
        x = 0.0
        if self._zip > 0 and zip_w > 0.5:
            fill_round_rect(self, x, 0, x + zip_w, height, min(radius, zip_w / 2), Palette.ZIP)
            x += zip_w
        if self._rar > 0 and rar_w > 0.5:
            x += gap
            fill_round_rect(self, x, 0, x + rar_w, height, min(radius, rar_w / 2), Palette.RAR)


# --------------------------------------------------------------------------- #
#  Прокручиваемая область
# --------------------------------------------------------------------------- #
class ScrollFrame(tk.Frame):
    def __init__(self, parent: tk.Misc, bg: str):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview, style="Dark.Vertical.TScrollbar"
        )
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y", padx=(px(2), 0))
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

    def _on_scroll(self, first: str, last: str) -> None:
        self.scrollbar.set(first, last)

    def _on_inner_configure(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all") or (0, 0, 0, 0))

    def _on_canvas_configure(self, event) -> None:
        self.canvas.itemconfigure(self.window_id, width=event.width)


# --------------------------------------------------------------------------- #
#  Карточка игры в боковом списке
# --------------------------------------------------------------------------- #
class GameCard(tk.Frame):
    def __init__(self, parent: tk.Misc, game: core.Game, icon_photo, selected: bool, on_click):
        self.game = game
        self.game_id = game.id
        self._selected = selected
        self._hover = False
        self._pulse = 1.0
        self._pulse_after = None
        self._on_click = on_click
        super().__init__(
            parent,
            bg=Palette.CARD,
            highlightthickness=1,
            highlightbackground=Palette.BORDER,
            cursor="hand2",
        )
        self.grid_columnconfigure(1, weight=1)

        self.icon_label = tk.Label(self, image=icon_photo, bg=Palette.CARD, bd=0)
        self.icon_label.image = icon_photo
        self.icon_label.grid(row=0, column=0, rowspan=2, padx=(px(10), px(10)), pady=px(9))

        self.name_label = tk.Label(
            self,
            text=ellipsize(game.name, px(205), 10, "bold"),
            font=font(10, "bold"),
            bg=Palette.CARD,
            fg=Palette.TEXT,
            anchor="w",
            justify="left",
        )
        self.name_label.grid(row=0, column=1, sticky="ew", padx=(0, px(10)), pady=(px(9), 0))

        self.status_frame = tk.Frame(self, bg=Palette.CARD)
        self.status_frame.grid(row=1, column=1, sticky="ew", padx=(0, px(10)), pady=(px(3), px(8)))
        self.dot, self.dot_item = make_dot(self.status_frame, Palette.CARD, Palette.MUTED, 8)
        self.dot.pack(side="left", padx=(0, px(6)))
        self.status_label = tk.Label(
            self.status_frame,
            text="",
            font=font(8),
            bg=Palette.CARD,
            fg=Palette.MUTED,
            anchor="w",
        )
        self.status_label.pack(side="left")

        self._bind_clicks(self)
        self._apply_colors()

    def _bind_clicks(self, widget: tk.Misc) -> None:
        widget.bind("<Button-1>", self._clicked)
        widget.bind("<Enter>", self._entered)
        widget.bind("<Leave>", self._left)
        for child in widget.winfo_children():
            self._bind_clicks(child)

    def _clicked(self, _event):
        if self._on_click:
            self._on_click(self.game_id)

    def _entered(self, _event):
        self._hover = True
        self._apply_colors()

    def _left(self, _event):
        try:
            widget = self.winfo_containing(*self.winfo_pointerxy())
        except (KeyError, tk.TclError):
            widget = None
        node = widget
        while node is not None:
            if node is self:
                return
            node = getattr(node, "master", None)
        self._hover = False
        self._apply_colors()

    def _apply_colors(self) -> None:
        if self._selected:
            border = blend_hex(Palette.PULSE_BORDER, Palette.ACCENT, ease_out(self._pulse))
            bg = Palette.CARD_SELECTED
        elif self._hover:
            bg, border = Palette.CARD_HOVER, Palette.BORDER_HOVER
        else:
            bg, border = Palette.CARD, Palette.BORDER
        try:
            self.configure(bg=bg, highlightbackground=border)
            for widget in (
                self.icon_label,
                self.name_label,
                self.status_frame,
                self.dot,
                self.status_label,
            ):
                widget.configure(bg=bg)
        except tk.TclError:
            pass

    def set_selected(self, selected: bool) -> None:
        if self._selected == selected:
            return
        self._selected = selected
        if self._pulse_after is not None:
            try:
                self.after_cancel(self._pulse_after)
            except tk.TclError:
                pass
            self._pulse_after = None
        if selected:
            self._pulse = 0.0
            self._animate_pulse()
        else:
            self._pulse = 1.0
            self._apply_colors()

    def _animate_pulse(self) -> None:
        steps = 9
        index = 0

        def step() -> None:
            nonlocal index
            index += 1
            self._pulse = ease_out(index / steps)
            self._pulse_after = None
            try:
                if not self.winfo_exists():
                    return
                self._apply_colors()
            except tk.TclError:
                return
            if index < steps:
                self._pulse_after = self.after(16, step)
            else:
                self._pulse = 1.0
                self._apply_colors()

        step()

    def set_status(self, state: str, text: str) -> None:
        if state == "on":
            color, fg = Palette.GREEN, Palette.STATUS_ON_TEXT
        elif state == "off":
            color, fg = Palette.STATUS_OFF_DOT, Palette.MUTED
        else:
            color, fg = Palette.RED, Palette.STATUS_ERROR_TEXT
        try:
            self.dot.itemconfigure(self.dot_item, fill=color)
            self.status_label.configure(text=text, fg=fg)
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- #
#  Строка таблицы с наведением и кликом (используется в карточке репозитория)
# --------------------------------------------------------------------------- #
def bind_row_hover(row: tk.Frame, widgets: list[tk.Misc], normal_bg: str, hover_bg: str, command=None) -> None:
    def enter(_event=None):
        try:
            row.configure(bg=hover_bg)
            for widget in widgets:
                widget.configure(bg=hover_bg)
        except tk.TclError:
            pass

    def leave(_event=None):
        try:
            pointer = row.winfo_containing(*row.winfo_pointerxy())
        except (KeyError, tk.TclError):
            pointer = None
        node = pointer
        while node is not None:
            if node is row:
                return
            node = getattr(node, "master", None)
        try:
            row.configure(bg=normal_bg)
            for widget in widgets:
                widget.configure(bg=normal_bg)
        except tk.TclError:
            pass

    def click(_event=None):
        if command:
            command()

    targets = [row] + widgets
    for widget in targets:
        widget.bind("<Enter>", enter)
        widget.bind("<Leave>", leave)
        if command:
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", click)


# --------------------------------------------------------------------------- #
#  Сигнальная лента (декоративный элемент военной темы)
# --------------------------------------------------------------------------- #
class HazardStripe(tk.Canvas):
    def __init__(self, parent: tk.Misc, bg: str | None = None):
        self._h = px(6)
        super().__init__(
            parent,
            height=self._h,
            bg=Palette.HAZARD_BG if bg is None else bg,
            highlightthickness=0,
            bd=0,
        )
        self.bind("<Configure>", lambda _e: self._draw())

    def _draw(self) -> None:
        try:
            width = self.winfo_width()
            self.delete("all")
        except tk.TclError:
            return
        height = self._h
        if width <= 1:
            return
        try:
            self.configure(bg=Palette.HAZARD_BG)
        except tk.TclError:
            pass
        step = px(9)
        for x in range(-height - step, width + step, step * 2):
            self.create_polygon(
                x, height,
                x + height, 0,
                x + height + step, 0,
                x + step, height,
                fill=Palette.HAZARD_FG,
                outline="",
            )
