# -*- coding: utf-8 -*-
"""Модальное окно «Что нового» для актуального релиза русификатора."""
from __future__ import annotations

import tkinter as tk

import core
import release_notes
from ui_kit import (
    Palette,
    RoundedButton,
    ScrollFrame,
    apply_titlebar_theme,
    fade_in,
    font,
    px,
    set_window_icon,
)


class ReleaseNotesDialog(tk.Toplevel):
    """Показывает описание актуального релиза русификатора."""

    def __init__(
        self,
        parent: tk.Misc,
        game_name: str,
        repo: str,
        release: dict,
        *,
        on_open_url=None,
    ):
        super().__init__(parent)
        self.withdraw()
        self._parent = parent
        self.game_name = game_name
        self.repo = repo
        self.release = release if isinstance(release, dict) else {}
        self.on_open_url = on_open_url or core.open_url
        self._open_url = ""

        self.title("Что нового в релизе")
        self.configure(bg=Palette.BG)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())
        self.bind("<MouseWheel>", self._on_mousewheel)
        self.bind("<Button-4>", lambda _e: self._scroll_by(-1))
        self.bind("<Button-5>", lambda _e: self._scroll_by(1))
        set_window_icon(self)
        self._build()
        self._size_and_center(parent)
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
        outer = tk.Frame(self, bg=Palette.BG)
        outer.pack(fill="both", expand=True, padx=px(20), pady=px(18))

        head = tk.Frame(outer, bg=Palette.BG)
        head.pack(fill="x")
        tk.Label(
            head,
            text="Что нового в релизе",
            font=font(14, "bold"),
            bg=Palette.BG,
            fg=Palette.TEXT,
            anchor="w",
        ).pack(anchor="w")
        subtitle = self.game_name or "Русификатор"
        if self.repo:
            subtitle += f" · github.com/{self.repo}"
        tk.Label(
            head,
            text=subtitle,
            font=font(9),
            bg=Palette.BG,
            fg=Palette.MUTED,
            anchor="w",
            justify="left",
            wraplength=px(560),
        ).pack(anchor="w", pady=(px(3), 0))

        card = tk.Frame(
            outer,
            bg=Palette.CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
        )
        card.pack(fill="both", expand=True, pady=(px(12), 0))

        meta = tk.Frame(card, bg=Palette.CARD)
        meta.pack(fill="x", padx=px(16), pady=(px(14), px(8)))
        tag_text = str(self.release.get("tag") or "—")
        tk.Label(
            meta,
            text=tag_text,
            font=font(9, "bold"),
            bg=Palette.ACCENT_DIM,
            fg=Palette.BADGE_TEXT,
            padx=px(8),
            pady=px(2),
        ).pack(side="left")
        if self.release.get("prerelease"):
            tk.Label(
                meta,
                text="pre-release",
                font=font(8),
                bg=Palette.CARD,
                fg=Palette.MUTED,
                padx=px(6),
            ).pack(side="left")
        date_text = core.format_date(self.release.get("published_at") or "")
        if date_text:
            tk.Label(
                meta,
                text=date_text,
                font=font(8),
                bg=Palette.CARD,
                fg=Palette.MUTED,
            ).pack(side="left", padx=(px(8), 0))

        title = str(self.release.get("title") or "")
        if title and title != tag_text:
            tk.Label(
                card,
                text=title,
                font=font(11, "bold"),
                bg=Palette.CARD,
                fg=Palette.TEXT,
                anchor="w",
                justify="left",
                wraplength=px(520),
            ).pack(fill="x", padx=px(16), pady=(0, px(6)))

        self.body_scroll = ScrollFrame(card, Palette.CARD)
        self.body_scroll.pack(fill="both", expand=True, padx=(px(8), 0), pady=(0, px(8)))
        self.body_host = self.body_scroll.inner

        if "body" not in self.release:
            body_text = "Описание релиза не загружено."
            body_fg = Palette.MUTED
        else:
            plain = release_notes.plain_text(str(self.release.get("body") or ""))
            if plain:
                body_text = plain
                body_fg = Palette.TEXT_DIM
            else:
                body_text = "Описание релиза не заполнено."
                body_fg = Palette.MUTED
        body_label = tk.Label(
            self.body_host,
            text=body_text,
            font=font(9),
            bg=Palette.CARD,
            fg=body_fg,
            anchor="nw",
            justify="left",
            wraplength=px(520),
        )
        body_label.pack(fill="x", padx=(px(8), px(10)), pady=(px(4), px(12)))

        def fit_body(event, label=body_label):
            try:
                label.configure(wraplength=max(px(240), event.width - px(18)))
            except tk.TclError:
                pass

        self.body_scroll.bind("<Configure>", fit_body)

        footer = tk.Frame(outer, bg=Palette.BG)
        footer.pack(fill="x", pady=(px(12), 0))
        tk.Label(
            footer,
            text="Описание актуальной версии",
            font=font(8),
            bg=Palette.BG,
            fg=Palette.MUTED,
            anchor="w",
        ).pack(side="left", pady=(px(8), 0))
        RoundedButton(
            footer,
            "Закрыть",
            kind="primary",
            command=self._close,
            bg=Palette.BG,
            height=36,
            text_size=9,
        ).pack(side="right")
        self.open_btn = RoundedButton(
            footer,
            "Открыть на GitHub",
            kind="secondary",
            icon="external",
            command=self._on_open,
            bg=Palette.BG,
            height=36,
            text_size=9,
            width=px(176),
        )
        self.open_btn.pack(side="right", padx=(0, px(8)))
        self._open_url = str(self.release.get("html_url") or "")
        self.open_btn.set_disabled(not bool(self._open_url))

    def _scroll_by(self, steps: int) -> str:
        try:
            self.body_scroll.canvas.yview_scroll(steps, "units")
        except tk.TclError:
            pass
        return "break"

    def _on_mousewheel(self, event):
        delta = getattr(event, "delta", 0)
        if not delta:
            return "break"
        steps = int(-delta / 120)
        if steps == 0:
            steps = -1 if delta > 0 else 1
        return self._scroll_by(steps)

    def _on_open(self) -> None:
        if not self._open_url:
            return
        try:
            self.on_open_url(self._open_url)
        except Exception:
            pass

    def _size_and_center(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        sw = max(320, self.winfo_screenwidth())
        sh = max(320, self.winfo_screenheight())
        w = max(min(px(660), sw - px(80)), px(500))
        h = max(min(px(500), sh - px(100)), px(360))
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        x = max(0, min(x, sw - w))
        y = max(0, min(y, sh - h))
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(px(480), px(340))

    def _close(self) -> None:
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass

    def show(self) -> None:
        self.wait_window(self)
