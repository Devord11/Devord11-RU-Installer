# -*- coding: utf-8 -*-
"""Диалог выбора темы оформления с живым предпросмотром."""
from __future__ import annotations

import tkinter as tk

import themes
from ui_kit import (
    Palette,
    RoundedButton,
    apply_titlebar_theme,
    bind_row_hover,
    blend_hex,
    fade_in,
    fill_round_rect,
    font,
    px,
    set_window_icon,
)


class _ThemePreview(tk.Canvas):
    """Миниатюра интерфейса в цветах темы."""

    def __init__(self, parent: tk.Misc, palette: dict, bg: str):
        self._palette = palette
        super().__init__(
            parent, width=px(96), height=px(56), bg=bg, highlightthickness=0, bd=0
        )
        self.bind("<Configure>", lambda _e: self._draw())

    def _draw(self) -> None:
        try:
            self.delete("all")
        except tk.TclError:
            return
        p = self._palette
        w, h = px(96), px(56)
        fill_round_rect(self, 0, 0, w, h, px(7), p.get("BORDER", p["BG"]))
        fill_round_rect(self, 1, 1, w - 1, h - 1, px(6), p["BG"])
        panel_w = int(w * 0.34)
        fill_round_rect(self, 1, 1, panel_w, h - 1, px(6), p["PANEL"])
        self.create_rectangle(panel_w - px(6), 1, panel_w, h - 1, fill=p["PANEL"], outline="")
        fill_round_rect(self, px(7), px(8), px(17), px(18), px(2), p["ACCENT"])
        self.create_line(px(7), px(25), panel_w - px(7), px(25), fill=p["BORDER"], width=1)
        self.create_line(px(7), px(32), panel_w - px(7), px(32), fill=p["BORDER"], width=1)
        self.create_line(px(7), px(39), panel_w - px(12), px(39), fill=p["BORDER"], width=1)
        x1 = panel_w + px(7)
        card_r = w - px(6)
        fill_round_rect(self, x1, px(7), card_r, px(27), px(3), p["CARD"])
        self.create_line(x1 + px(5), px(13), card_r - px(16), px(13), fill=p["TEXT"], width=2)
        self.create_line(x1 + px(5), px(19), card_r - px(26), px(19), fill=p["MUTED"], width=1)
        fill_round_rect(self, x1, px(31), card_r, px(49), px(3), p["CARD"])
        fill_round_rect(self, x1 + px(5), px(36), x1 + px(23), px(44), px(2), p["ACCENT"])
        self.create_line(x1 + px(28), px(40), card_r - px(8), px(40), fill=p["MUTED"], width=1)


class ThemeDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, current: str, on_apply):
        super().__init__(parent)
        self.withdraw()
        self._parent = parent
        self.on_apply = on_apply
        self.current = current if current in themes.THEMES else themes.DEFAULT_THEME
        self._outer: tk.Frame | None = None
        self.result: str | None = None
        self.title("Темы оформления")
        self.configure(bg=Palette.BG)
        self.resizable(False, False)
        self.transient(parent)
        set_window_icon(self)
        self.protocol("WM_DELETE_WINDOW", self._done)
        self.bind("<Escape>", lambda _e: self._done())
        self._build()
        self._center(parent)
        self.deiconify()
        self.update_idletasks()
        apply_titlebar_theme(self)
        try:
            self.grab_set()
            self.focus_set()
        except tk.TclError:
            pass
        fade_in(self)

    def _build(self) -> None:
        try:
            self.configure(bg=Palette.BG)
        except tk.TclError:
            return
        if self._outer is not None:
            try:
                self._outer.destroy()
            except tk.TclError:
                pass
        outer = tk.Frame(self, bg=Palette.BG)
        outer.pack(padx=px(24), pady=px(22))
        self._outer = outer

        tk.Label(
            outer,
            text="Тема оформления",
            font=font(13, "bold"),
            bg=Palette.BG,
            fg=Palette.TEXT,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            outer,
            text="Нажмите на тему — интерфейс сразу изменится. Выбор сохраняется автоматически.",
            font=font(9),
            bg=Palette.BG,
            fg=Palette.MUTED,
            anchor="w",
            justify="left",
            wraplength=px(430),
        ).pack(fill="x", pady=(px(4), px(14)))

        for theme_id in themes.ORDER:
            meta = themes.THEMES[theme_id]
            active = theme_id == self.current
            normal_bg = Palette.ACCENT_DIM if active else Palette.CARD
            hover_bg = blend_hex(normal_bg, Palette.ACCENT, 0.18) if active else Palette.CARD_HOVER
            border = Palette.ACCENT if active else Palette.BORDER
            row = tk.Frame(
                outer,
                bg=normal_bg,
                highlightthickness=1,
                highlightbackground=border,
                cursor="hand2",
            )
            row.pack(fill="x", pady=px(4))

            preview = _ThemePreview(row, meta["palette"], normal_bg)
            preview.pack(side="left", padx=(px(10), px(12)), pady=px(8))

            text_col = tk.Frame(row, bg=normal_bg)
            text_col.pack(side="left", fill="x", expand=True, pady=px(8))
            name_label = tk.Label(
                text_col,
                text=meta["name"],
                font=font(10, "bold"),
                bg=normal_bg,
                fg=Palette.TEXT,
                anchor="w",
            )
            name_label.pack(anchor="w")
            desc_label = tk.Label(
                text_col,
                text=meta["description"],
                font=font(8),
                bg=normal_bg,
                fg=Palette.MUTED,
                anchor="w",
                justify="left",
                wraplength=px(265),
            )
            desc_label.pack(anchor="w", pady=(px(2), 0))

            radio = tk.Canvas(
                row, width=px(22), height=px(22), bg=normal_bg, highlightthickness=0, bd=0
            )
            radio.pack(side="right", padx=(px(10), px(14)))
            radio.create_oval(
                px(3), px(3), px(19), px(19),
                outline=Palette.ACCENT if active else Palette.MUTED,
                width=2,
            )
            if active:
                radio.create_oval(
                    px(7), px(7), px(15), px(15), fill=Palette.ACCENT, outline=""
                )
            widgets = [preview, text_col, name_label, desc_label, radio]
            bind_row_hover(
                row,
                widgets,
                normal_bg,
                hover_bg,
                command=lambda tid=theme_id: self._select(tid),
            )

        footer = tk.Frame(outer, bg=Palette.BG)
        footer.pack(fill="x", pady=(px(14), 0))
        tk.Label(
            footer,
            text=f"Сейчас выбрана: {themes.THEMES[self.current]['name']}",
            font=font(8),
            bg=Palette.BG,
            fg=Palette.MUTED,
            anchor="w",
        ).pack(side="left", pady=(px(8), 0))
        RoundedButton(
            footer,
            "Готово",
            kind="primary",
            command=self._done,
            bg=Palette.BG,
            height=36,
            text_size=9,
        ).pack(side="right")

    def _select(self, theme_id: str) -> None:
        if theme_id not in themes.THEMES or theme_id == self.current:
            return
        self.current = theme_id
        try:
            self.on_apply(theme_id)
        except Exception:
            pass
        self._build()
        try:
            self.update_idletasks()
            self._center(self._parent)
            apply_titlebar_theme(self)
            self.lift()
            self.focus_set()
        except tk.TclError:
            pass

    def _center(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _done(self) -> None:
        self.result = self.current
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def show(self) -> str | None:
        self.wait_window(self)
        return self.result
