# -*- coding: utf-8 -*-
"""Установщик русификаторов Devord11 для игроков.

Интерфейс на tkinter; логика установки — в общем ядре updater.py.
"""
from __future__ import annotations

import os
import queue
import shutil
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import installer_core as icore
import self_update
import themes
import ui_kit
import updater
from font_dialog import FontHelpDialog
from release_notes_dialog import ReleaseNotesDialog
from theme_dialog import ThemeDialog
from ui_kit import (
    HazardStripe,
    Palette,
    RoundedButton,
    ScrollFrame,
    Spinner,
    apply_titlebar_theme,
    blend_hex,
    ease_out,
    enable_dpi_awareness,
    fill_round_rect,
    font,
    make_dot,
    px,
    set_window_icon,
)

APP_TITLE = "Установщик русификаторов Devord11"
ICON_NAME = "installer.ico"
LOGO_NAME = "installer.png"


def asset_path(name: str) -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidate = Path(base) / "assets" / name
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent / "assets" / name


def set_icon(window: tk.Misc) -> None:
    try:
        window.iconbitmap(str(asset_path(ICON_NAME)))
    except (tk.TclError, OSError):
        pass


def game_icon_image(pack: updater.PackConfig, game_dir: str, size: int = 256) -> Image.Image:
    if game_dir:
        exe = Path(game_dir) / pack.exe_name
        if exe.is_file():
            try:
                import core

                image = core.extract_exe_icon(exe, 256)
                if image is not None:
                    return image
            except Exception:
                pass
    try:
        import core

        return core.placeholder_icon(pack.name, size)
    except Exception:
        return Image.new("RGBA", (size, size), (60, 80, 140, 255))


class ProgressBar(tk.Canvas):
    def __init__(self, parent: tk.Misc, bg: str, width: int = 220, height: int = 8):
        self._bw = px(width)
        self._bh = px(height)
        super().__init__(parent, width=self._bw, height=self._bh, bg=bg, highlightthickness=0, bd=0)
        self._value = 0.0
        self.bind("<Configure>", self._on_resize)
        self._draw()

    def _on_resize(self, event) -> None:
        if event.width > 1:
            self._bw = event.width
            self._draw()

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(1.0, float(value)))
        self._draw()

    def _draw(self) -> None:
        try:
            self.delete("all")
        except tk.TclError:
            return
        h = self._bh
        fill_round_rect(self, 0, 0, self._bw, h, h / 2, Palette.TRACK_BG)
        if self._value > 0:
            w = max(h, self._bw * self._value)
            fill_round_rect(self, 0, 0, min(self._bw, w), h, h / 2, Palette.ACCENT)


class GameCard(tk.Frame):
    """Карточка игры: иконка, название, версия, статус, кнопки, прогресс."""

    def __init__(
        self,
        parent: tk.Misc,
        app: "InstallerApp",
        pack: updater.PackConfig,
        game_dir: str | None,
    ):
        self.app = app
        self.pack_cfg = pack
        self.pack_key = pack.key
        self.game_dir = game_dir
        self._hover = False
        self._icons: dict[int, ImageTk.PhotoImage] = {}

        super().__init__(
            parent,
            bg=Palette.CARD,
            highlightthickness=1,
            highlightbackground=Palette.BORDER,
        )
        self.grid_columnconfigure(1, weight=1)

        self.icon_label = tk.Label(self, bg=Palette.CARD, bd=0)
        self.icon_label.grid(row=0, column=0, rowspan=3, padx=(px(16), px(14)), pady=px(14), sticky="n")

        # --- заголовок ---
        head = tk.Frame(self, bg=Palette.CARD)
        head.grid(row=0, column=1, sticky="ew", padx=(0, px(16)), pady=(px(14), 0))
        self.name_label = tk.Label(
            head, text=pack.name, font=font(13, "bold"), bg=Palette.CARD, fg=Palette.TEXT, anchor="w"
        )
        self.name_label.pack(side="left")
        self.version_badge = tk.Label(
            head, text="", font=font(8, "bold"), bg=Palette.ACCENT_DIM, fg=Palette.BADGE_TEXT, padx=px(8), pady=px(2)
        )
        self.version_badge.pack(side="left", padx=(px(10), 0))
        self.latest_label = tk.Label(
            head, text="", font=font(8), bg=Palette.CARD, fg=Palette.MUTED
        )
        self.latest_label.pack(side="left", padx=(px(8), 0))
        self.notes_btn = RoundedButton(
            head,
            "Что нового",
            kind="secondary",
            icon="notes",
            command=self._on_notes,
            bg=Palette.CARD,
            height=30,
            text_size=8,
        )
        self.notes_btn.pack(side="right", padx=(px(8), 0))

        self.desc_label = tk.Label(
            self,
            text=pack.description,
            font=font(9),
            bg=Palette.CARD,
            fg=Palette.MUTED,
            anchor="w",
            justify="left",
        )
        self.desc_label.grid(row=1, column=1, sticky="ew", padx=(0, px(16)), pady=(px(4), 0))

        # --- статус ---
        self.status_row = tk.Frame(self, bg=Palette.CARD)
        self.status_row.grid(row=2, column=1, sticky="ew", padx=(0, px(16)), pady=(px(6), 0))
        self.dot, self._dot_item = make_dot(self.status_row, Palette.CARD, Palette.MUTED, 9)
        self.dot.pack(side="left", padx=(0, px(6)))
        self.status_label = tk.Label(
            self.status_row, text="", font=font(9, "bold"), bg=Palette.CARD, fg=Palette.MUTED, anchor="w"
        )
        self.status_label.pack(side="left")
        self.detail_label = tk.Label(
            self.status_row, text="", font=font(8), bg=Palette.CARD, fg=Palette.MUTED, anchor="w"
        )
        self.detail_label.pack(side="left", padx=(px(8), 0))

        # --- путь к игре ---
        path_row = tk.Frame(self, bg=Palette.CARD)
        path_row.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(0, px(16)), pady=(px(6), 0))
        self.path_label = tk.Label(
            path_row, text="", font=font(8), bg=Palette.CARD, fg=Palette.MUTED, anchor="w", justify="left"
        )
        self.path_label.pack(side="left", fill="x", expand=True)

        # --- прогресс ---
        self.progress_row = tk.Frame(self, bg=Palette.CARD)
        self.progress_row.grid(row=4, column=1, columnspan=2, sticky="ew", padx=(0, px(16)), pady=(px(8), 0))
        self.progress_stage = tk.Label(
            self.progress_row, text="", font=font(8), bg=Palette.CARD, fg=Palette.MUTED, anchor="w"
        )
        self.progress_stage.pack(side="left")
        self.progress_percent = tk.Label(
            self.progress_row, text="", font=font(8, "bold"), bg=Palette.CARD, fg=Palette.TEXT, anchor="e"
        )
        self.progress_percent.pack(side="right")
        self.progress_bar = ProgressBar(self, bg=Palette.CARD, width=520, height=8)
        self.progress_bar.grid(row=5, column=1, columnspan=2, sticky="ew", padx=(0, px(16)), pady=(px(4), 0))
        self.progress_row.grid_remove()
        self.progress_bar.grid_remove()

        # --- сообщение/предупреждение ---
        self.message_frame = tk.Frame(self, bg=Palette.CARD)
        self.message_frame.grid(row=6, column=1, columnspan=2, sticky="ew", padx=(0, px(16)), pady=(px(6), 0))
        self.message_frame.grid_columnconfigure(0, weight=1)
        self.message_label = tk.Label(
            self.message_frame,
            text="",
            font=font(8),
            bg=Palette.CARD,
            fg=Palette.MUTED,
            anchor="w",
            justify="left",
            wraplength=px(680),
        )
        self.message_label.grid(row=0, column=0, sticky="ew")
        self.message_frame.grid_remove()

        # --- действия ---
        actions = tk.Frame(self, bg=Palette.CARD)
        actions.grid(row=7, column=1, columnspan=2, sticky="ew", padx=(0, px(16)), pady=(px(12), px(14)))
        self.primary_btn = RoundedButton(
            actions, "Установить", kind="primary", command=self._on_primary, bg=Palette.CARD, height=38, text_size=9
        )
        self.primary_btn.pack(side="left")
        self.remove_btn = RoundedButton(
            actions, "Удалить", kind="danger_outline", command=self._on_remove, bg=Palette.CARD, height=38, text_size=9
        )
        self.remove_btn.pack(side="left", padx=(px(8), 0))
        self.launch_btn = RoundedButton(
            actions, "Запустить игру", kind="secondary", icon="play", command=self._on_launch, bg=Palette.CARD,
            height=38, text_size=9,
        )
        self.launch_btn.pack(side="left", padx=(px(8), 0))
        self.folder_btn = RoundedButton(
            actions, "Открыть папку", kind="secondary", icon="folder", command=self._on_folder, bg=Palette.CARD,
            height=38, text_size=9,
        )
        self.folder_btn.pack(side="left", padx=(px(8), 0))
        self.change_btn = RoundedButton(
            actions, "Выбрать папку…", kind="secondary", command=self._on_choose_dir, bg=Palette.CARD,
            height=38, text_size=9,
        )
        self.change_btn.pack(side="left", padx=(px(8), 0))
        self.font_btn = RoundedButton(
            self.message_frame, "Установить шрифт…", kind="secondary", command=self._on_font, bg=Palette.CARD,
            height=32, text_size=9,
        )
        self.font_btn.grid(row=0, column=1, padx=(px(10), 0), sticky="e")
        self.font_btn.grid_remove()
        self.cancel_btn = RoundedButton(
            actions, "Отмена", kind="danger_outline", command=self._on_cancel, bg=Palette.CARD,
            height=38, text_size=9,
        )
        self.repo_btn = RoundedButton(
            actions, "На GitHub", kind="ghost", icon="external", command=self._on_repo, bg=Palette.CARD,
            height=34, text_size=8,
        )
        self.repo_btn.pack(side="right")

        self._set_icon(56)
        self._bind_clicks(self)
        self._set_actions_state()

    # ---- иконки и цвета ---------------------------------------------------- #
    def _bind_clicks(self, widget: tk.Misc) -> None:
        widget.bind("<Enter>", self._entered)
        widget.bind("<Leave>", self._left)
        for child in widget.winfo_children():
            self._bind_clicks(child)

    def _entered(self, _event):
        self._hover = True
        self._apply_bg()

    def _left(self, _event):
        try:
            pointer = self.winfo_containing(*self.winfo_pointerxy())
        except (KeyError, tk.TclError):
            pointer = None
        node = pointer
        while node is not None:
            if node is self:
                return
            node = getattr(node, "master", None)
        self._hover = False
        self._apply_bg()

    def _apply_bg(self) -> None:
        bg = Palette.CARD_HOVER if self._hover else Palette.CARD
        try:
            self.configure(bg=bg)
        except tk.TclError:
            return
        stack = [self]
        while stack:
            widget = stack.pop()
            for child in widget.winfo_children():
                if child.__class__.__name__ in ("RoundedButton", "Canvas"):
                    continue
                try:
                    if child.cget("bg") in (Palette.CARD, Palette.CARD_HOVER):
                        child.configure(bg=bg)
                except tk.TclError:
                    pass
                if child.__class__.__name__ not in ("RoundedButton",):
                    stack.append(child)

    def _set_icon(self, size: int) -> None:
        if size not in self._icons:
            image = game_icon_image(self.pack_cfg, self.game_dir or "", 256)
            if size != 256:
                image = image.resize((size, size), Image.Resampling.LANCZOS)
            self._icons[size] = ImageTk.PhotoImage(image)
            self._icons[256] = self._icons.get(256) or ImageTk.PhotoImage(image.resize((256, 256), Image.Resampling.LANCZOS))
        self.icon_label.configure(image=self._icons[size])
        self.icon_label.image = self._icons[size]

    # ---- обновление данных ------------------------------------------------- #
    def bind_events(self) -> None:
        self.primary_btn.command = self._on_primary
        self.remove_btn.command = self._on_remove
        self.launch_btn.command = self._on_launch
        self.folder_btn.command = self._on_folder
        self.change_btn.command = self._on_choose_dir
        self.font_btn.command = self._on_font
        self.repo_btn.command = self._on_repo
        self.notes_btn.command = self._on_notes
        self.cancel_btn.command = self._on_cancel

    def _on_font(self) -> None:
        self.app.install_font_dialog(self.pack_key)

    def _on_notes(self) -> None:
        self.app.open_release_notes(self.pack_key)

    def _on_cancel(self) -> None:
        self.app.cancel_install(self.pack_key)

    def _on_primary(self) -> None:
        self.app.start_install(self.pack_key)

    def _on_remove(self) -> None:
        self.app.start_uninstall(self.pack_key)

    def _on_launch(self) -> None:
        self.app.run_launch(self.pack_key)

    def _on_folder(self) -> None:
        self.app.run_open_folder(self.pack_key)

    def _on_choose_dir(self) -> None:
        self.app.choose_game_dir(self.pack_key)

    def _on_repo(self) -> None:
        self.app.open_repo(self.pack_key)

    def _set_actions_state(self) -> None:
        state = self.app.card_state(self.pack_key)
        busy = state.get("busy", False)
        game_dir = state.get("game_dir")
        installed = state.get("installed", False)
        has_latest = state.get("latest") is not None
        update_available = state.get("update_available", False)
        font_missing = state.get("font_missing", False)

        if busy:
            primary_text = state.get("busy_label", "Установка…")
        elif game_dir and not installed:
            primary_text = "Установить"
        elif update_available:
            if state.get("unmanaged"):
                primary_text = "Установить v" + (state.get("latest_version") or "")
            else:
                primary_text = "Обновить до v" + (state.get("latest_version") or "")
        else:
            primary_text = "Переустановить"
        self.primary_btn.set_text(primary_text)
        self.primary_btn.set_disabled(busy or not game_dir or (not installed and not has_latest))

        if busy:
            if not self.cancel_btn.winfo_manager():
                self.cancel_btn.pack(side="left", padx=(px(8), 0), after=self.primary_btn)
            cancelling = state.get("cancelling", False)
            cancel_text = "Отменяем…" if cancelling else "Отмена"
            self.cancel_btn.set_text(cancel_text)
            self.cancel_btn.set_disabled(bool(cancelling))
        else:
            if self.cancel_btn.winfo_manager():
                self.cancel_btn.pack_forget()

        self.remove_btn.set_disabled(busy or not installed)
        self.launch_btn.set_disabled(busy or not game_dir)
        self.folder_btn.set_disabled(busy or not game_dir)
        self.change_btn.set_disabled(busy)
        if state.get("font_missing"):
            if not self.font_btn.winfo_manager():
                self.font_btn.grid()
        else:
            if self.font_btn.winfo_manager():
                self.font_btn.grid_remove()
        self.font_btn.set_disabled(busy or not game_dir)
        self.repo_btn.set_disabled(False)
        self.notes_btn.set_disabled(not has_latest or busy)

    def refresh(self, state: dict) -> None:
        new_dir = state.get("game_dir")
        if new_dir != self.game_dir:
            self.game_dir = new_dir
            self._icons.clear()
            self._set_icon(56)
        busy = state.get("busy", False)
        installed = state.get("installed", False)
        game_dir = self.game_dir

        # бейдж установленной версии
        version_tag = state.get("installed_tag")
        if installed and version_tag:
            self.version_badge.configure(text=version_tag)
            self.version_badge.pack(side="left", padx=(px(10), 0))
        else:
            self.version_badge.pack_forget()

        latest = state.get("latest")
        if latest is not None:
            self.latest_label.configure(text=f"Актуальная: {latest.tag}")
        else:
            self.latest_label.configure(text="Проверяем обновления…" if state.get("checking") else "")

        # статус
        status, color, fg = self._status_text(state)
        self.dot.itemconfigure(self._dot_item, fill=color)
        self.status_label.configure(text=status, fg=fg)
        self.detail_label.configure(text=state.get("status_detail") or "")

        # путь
        if game_dir:
            self.path_label.configure(text=game_dir)
        else:
            self.path_label.configure(text="Папка игры не найдена — выберите её вручную")

        # прогресс
        progress = state.get("progress")
        if busy and progress is not None:
            stage, done, total = progress
            stage_names = {
                updater.STAGE_METADATA: "Получаем данные релиза…",
                updater.STAGE_DOWNLOAD: "Скачиваем архив…",
                updater.STAGE_VERIFY: "Проверяем контрольную сумму…",
                updater.STAGE_EXTRACT: "Распаковываем архив…",
                updater.STAGE_INSTALL: "Устанавливаем файлы…",
                updater.STAGE_FONT: "Проверяем шрифт…",
                updater.STAGE_DONE: "Готово",
            }
            self.progress_stage.configure(text=stage_names.get(stage, stage))
            if total > 0 and stage in (updater.STAGE_DOWNLOAD, updater.STAGE_VERIFY, updater.STAGE_EXTRACT, updater.STAGE_INSTALL):
                ratio = done / total
                text = f"{int(ratio * 100)}%"
                if stage == updater.STAGE_DOWNLOAD and total > 1024 * 1024:
                    text = f"{done / 1024 / 1024:.1f} / {total / 1024 / 1024:.1f} МБ"
            else:
                ratio = 0.0
                text = ""
            self.progress_stage.pack(side="left")
            self.progress_percent.configure(text=text)
            self.progress_bar.set_value(ratio if busy and stage != updater.STAGE_METADATA else (1.0 if stage == updater.STAGE_DONE else 0.0))
            self.progress_row.grid()
            self.progress_bar.grid()
        else:
            self.progress_row.grid_remove()
            self.progress_bar.grid_remove()

        # сообщение или ошибка
        if state.get("error"):
            self.message_label.configure(text=state["error"], fg=Palette.ERROR_TEXT)
            self.message_frame.grid()
        elif state.get("warning") or state.get("font_missing"):
            if state.get("font_missing"):
                text = (
                    f"Для перевода нужен шрифт {self.pack_cfg.font_filename}: без него часть заглавных "
                    "русских букв будет квадратиками. Нажмите «Установить шрифт…» — откроется "
                    "пошаговая инструкция и выбор архива."
                )
                warning = str(state.get("warning") or "")
                if warning and "шрифт" not in warning.lower():
                    text += " " + warning
            else:
                text = state["warning"]
            self.message_label.configure(text=text, fg=Palette.BANNER_TEXT)
            self.message_frame.grid()
        elif state.get("message"):
            self.message_label.configure(text=state["message"], fg=Palette.STATUS_ON_TEXT)
            self.message_frame.grid()
        else:
            self.message_frame.grid_remove()

        self._set_actions_state()

    def _status_text(self, state: dict):
        game_dir = state.get("game_dir")
        if not game_dir:
            return "Игра не найдена", Palette.RED, Palette.STATUS_ERROR_TEXT
        if state.get("busy"):
            return state.get("busy_label", "Работаем…"), Palette.ACCENT, Palette.STATUS_OFF_DOT
        installed = state.get("installed", False)
        if not installed:
            return "Не установлен", Palette.STATUS_OFF_DOT, Palette.MUTED
        if state.get("font_missing"):
            return "Установлен, нужен шрифт", Palette.ACCENT, Palette.BADGE_TEXT
        if state.get("unmanaged"):
            return "Установлен вручную", Palette.ACCENT, Palette.BADGE_TEXT
        if state.get("update_available"):
            return "Доступно обновление", Palette.ACCENT, Palette.BADGE_TEXT
        return "Установлена последняя версия", Palette.GREEN, Palette.STATUS_ON_TEXT


class InstallerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cards: dict[str, GameCard] = {}
        self.settings = icore.load_settings()
        saved_theme = self.settings.get("theme") or themes.DEFAULT_THEME
        if saved_theme not in themes.THEMES:
            saved_theme = themes.DEFAULT_THEME
        themes.apply_theme(saved_theme)
        self.game_dirs: dict[str, str] = icore.resolve_game_dirs(updater.PACKS, self.settings)
        self._toast_frame: tk.Frame | None = None
        self._toast_after = None
        self._self_state: dict = {
            "checking": False,
            "latest": None,
            "downloading": False,
            "progress": None,
            "downloaded": None,
            "dismissed": False,
            "message": "",
            "error": "",
        }
        self.states: dict[str, dict] = {}
        self._latest_releases: dict[str, updater.ReleaseInfo | None] = {}
        self._latest_errors: dict[str, str] = {}
        self._checking: set[str] = set()
        self._worker_queue: queue.Queue = queue.Queue()
        self._workers: dict[str, dict] = {}
        self._cancel_flags: dict[str, dict] = {}
        self._polling = False
        self._installer_notes_loading = False
        self._hazard_bar: HazardStripe | None = None

        for key, pack in updater.PACKS.items():
            self.states[key] = {
                "pack_key": key,
                "game_dir": self.game_dirs.get(key),
                "installed": False,
                "installed_tag": None,
                "managed": False,
                "font_missing": False,
                "latest": None,
                "update_available": False,
                "checking": False,
                "busy": False,
                "busy_label": "",
                "progress": None,
                "error": "",
                "warning": "",
                "message": "",
                "manual_font_note": "",
                "status_detail": "",
                "unmanaged": False,
                "latest_version": "",
                "cancelling": False,
            }

        self._setup_window()
        self._build_ui()
        self._refresh_all_local()
        self.root.bind("<MouseWheel>", self._on_mousewheel)
        self.root.after(100, self._poll_queue)
        self.root.after(200, self._start_checks)
        self.root.after(500, self._start_self_update_check)
        self.root.after(1500, self._cleanup_old_exe)
        self.root.after(30, lambda: apply_titlebar_theme(self.root))

    # ----------------------------- окно ------------------------------------- #
    def _setup_window(self) -> None:
        self.root.title(APP_TITLE)
        self.root.configure(bg=Palette.BG)
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w = min(px(1040), max(px(760), sw - px(48)))
        h = min(px(740), max(px(560), sh - px(90)))
        x, y = max(0, (sw - w) // 2), max(0, (sh - h) // 2 - px(20))
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(px(920), px(600))
        set_icon(self.root)
        self._configure_scrollbar_style()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_scrollbar_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        thumb = blend_hex(Palette.PANEL, Palette.TEXT_DIM, 0.22)
        thumb_hover = blend_hex(thumb, Palette.TEXT_DIM, 0.25)
        thumb_pressed = blend_hex(thumb, Palette.ACCENT, 0.45)
        style.configure(
            "Dark.Vertical.TScrollbar",
            troughcolor=Palette.PANEL,
            background=thumb,
            bordercolor=Palette.PANEL,
            lightcolor=thumb,
            darkcolor=thumb,
            arrowcolor=Palette.PANEL,
            relief="flat",
            borderwidth=0,
            arrowsize=0,
        )
        style.map(
            "Dark.Vertical.TScrollbar",
            background=[("active", thumb_hover), ("pressed", thumb_pressed)],
        )

    def _build_ui(self) -> None:
        for row in range(4):
            self.root.grid_rowconfigure(row, weight=0)
        self.root.grid_columnconfigure(0, weight=1)

        self._hazard_bar = None
        base_row = 0
        if Palette.HAZARD:
            self._hazard_bar = HazardStripe(self.root)
            self._hazard_bar.grid(row=0, column=0, sticky="ew")
            base_row = 1
        self.root.grid_rowconfigure(base_row + 1, weight=1)

        # ----- шапка -----
        header = tk.Frame(self.root, bg=Palette.BG)
        header.grid(row=base_row, column=0, sticky="ew", padx=px(28), pady=(px(22), px(10)))
        header.grid_columnconfigure(1, weight=1)
        try:
            logo_img = Image.open(asset_path(LOGO_NAME)).convert("RGBA").resize(
                (px(46), px(46)), Image.Resampling.LANCZOS
            )
            self._logo_photo = ImageTk.PhotoImage(logo_img)
            tk.Label(header, image=self._logo_photo, bg=Palette.BG, bd=0).grid(row=0, column=0, rowspan=2, padx=(0, px(14)))
        except Exception:
            pass
        tk.Label(
            header, text="Установщик русификаторов", font=font(19, "bold"), bg=Palette.BG, fg=Palette.TEXT, anchor="w"
        ).grid(row=0, column=1, sticky="w")
        tk.Label(
            header,
            text="Автоматическая установка и обновление из GitHub-релизов",
            font=font(9),
            bg=Palette.BG,
            fg=Palette.MUTED,
            anchor="w",
        ).grid(row=1, column=1, sticky="w", pady=(px(2), 0))

        header_btns = tk.Frame(header, bg=Palette.BG)
        header_btns.grid(row=0, column=2, rowspan=2, sticky="e")
        self.refresh_btn = RoundedButton(
            header_btns, "Проверить обновления", kind="secondary", icon="refresh", command=self._check_all,
            bg=Palette.BG, height=36, text_size=9,
        )
        self.refresh_btn.pack(side="left", padx=(0, px(8)))
        self.theme_btn = RoundedButton(
            header_btns, f"Темы · {Palette.THEME_NAME}", kind="ghost", icon="theme", command=self._open_themes,
            bg=Palette.BG, height=36, text_size=9, font_weight="normal",
        )
        self.theme_btn.pack(side="left")

        # ----- прокручиваемые карточки -----
        self.scroll = ScrollFrame(self.root, Palette.BG)
        self.scroll.grid(row=base_row + 1, column=0, sticky="nsew", padx=(px(28), px(20)), pady=(0, px(16)))
        self.cards_host = self.scroll.inner
        self.cards_host.grid_columnconfigure(0, weight=1)

        # ----- баннер обновления установщика -----
        self.update_banner = tk.Frame(
            self.cards_host,
            bg=Palette.CARD,
            highlightbackground=Palette.ACCENT_DIM,
            highlightthickness=1,
        )
        self.update_banner.grid_columnconfigure(0, weight=1)
        update_left = tk.Frame(self.update_banner, bg=Palette.CARD)
        update_left.grid(row=0, column=0, sticky="ew", padx=px(16), pady=(px(12), px(10)))
        self.update_title = tk.Label(
            update_left, text="", font=font(10, "bold"), bg=Palette.CARD, fg=Palette.TEXT, anchor="w"
        )
        self.update_title.pack(anchor="w")
        self.update_text = tk.Label(
            update_left,
            text="",
            font=font(8),
            bg=Palette.CARD,
            fg=Palette.MUTED,
            anchor="w",
            justify="left",
            wraplength=px(620),
        )
        self.update_text.pack(anchor="w", pady=(px(3), 0))
        update_btns = tk.Frame(self.update_banner, bg=Palette.CARD)
        update_btns.grid(row=0, column=1, sticky="e", padx=(px(12), px(16)), pady=(px(12), px(10)))
        self.update_btn = RoundedButton(
            update_btns, "Обновить", kind="primary", command=self._start_self_update_download,
            bg=Palette.CARD, height=34, text_size=9,
        )
        self.update_btn.pack(side="left")
        self.update_later_btn = RoundedButton(
            update_btns, "Позже", kind="ghost", command=self._dismiss_self_update,
            bg=Palette.CARD, height=34, text_size=9,
        )
        self.update_later_btn.pack(side="left", padx=(px(8), 0))
        self.update_progress = ProgressBar(self.update_banner, bg=Palette.CARD, width=600, height=8)
        self.update_progress.grid(row=1, column=0, columnspan=2, sticky="ew", padx=px(16), pady=(0, px(12)))
        self.update_progress.grid_remove()
        self.update_banner.grid(row=0, column=0, sticky="ew", pady=(0, px(12)))
        self.update_banner.grid_remove()

        for index, pack in enumerate(updater.PACKS.values()):
            card = GameCard(self.cards_host, self, pack, self.game_dirs.get(pack.key))
            card.grid(row=index + 1, column=0, sticky="ew", pady=(0, px(12)))
            card.bind_events()
            self.cards[pack.key] = card

        tk.Label(
            self.cards_host,
            text="Архивы скачиваются только с официальных GitHub-релизов автора и проверяются по SHA-256.",
            font=font(8),
            bg=Palette.BG,
            fg=Palette.MUTED,
        ).grid(row=len(updater.PACKS) + 1, column=0, sticky="w", pady=(px(2), px(10)))

        # ----- нижняя строка -----
        footer = tk.Frame(self.root, bg=Palette.BG)
        footer.grid(row=base_row + 2, column=0, sticky="ew", padx=px(28), pady=(0, px(16)))
        self.footer_status = tk.Label(
            footer, text="Проверяем версии на GitHub…", font=font(8), bg=Palette.BG, fg=Palette.MUTED, anchor="w"
        )
        self.footer_status.pack(side="left")
        self.footer_spinner = Spinner(footer, bg=Palette.BG, color=Palette.ACCENT, size=14)
        self.footer_spinner.pack(side="left", padx=(px(8), 0), before=self.footer_status)
        RoundedButton(
            footer, "Закрыть", kind="secondary", command=self._on_close, bg=Palette.BG, height=36, text_size=9
        ).pack(side="right")
        self.installer_notes_btn = RoundedButton(
            footer,
            "Что нового",
            kind="secondary",
            icon="notes",
            command=self._open_installer_notes,
            bg=Palette.BG,
            height=34,
            text_size=8,
        )
        self.installer_notes_btn.pack(side="right", padx=(0, px(10)))
        self.version_label = tk.Label(
            footer, text=f"Версия {self_update.APP_VERSION}", font=font(8), bg=Palette.BG, fg=Palette.MUTED
        )
        self.version_label.pack(side="right", padx=(0, px(12)))

        self._toast_frame: tk.Frame | None = None
        self._toast_after = None
        self._render_self_update()

    # ----------------------------- состояния --------------------------------- #
    def _on_mousewheel(self, event) -> None:
        try:
            widget = self.root.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return
        node = widget
        while node is not None:
            if node is self.scroll.canvas:
                if event.delta:
                    self.scroll.canvas.yview_scroll(int(-event.delta / 120), "units")
                return
            node = getattr(node, "master", None)

    def _refresh_all_local(self) -> None:
        for key, pack in updater.PACKS.items():
            state = self.states[key]
            state["game_dir"] = self.game_dirs.get(key)
            game_dir = state["game_dir"]
            if game_dir and Path(game_dir).is_dir():
                installed = updater.installed_state(pack, game_dir)
                state["installed"] = installed.installed
                state["installed_tag"] = installed.tag
                state["managed"] = installed.managed
                state["font_missing"] = bool(
                    pack.requires_font and installed.installed and not installed.font_installed
                )
                state["unmanaged"] = bool(installed.installed and not installed.managed)
            else:
                state["installed"] = False
                state["installed_tag"] = None
                state["managed"] = False
                state["font_missing"] = False
                state["unmanaged"] = False
            self._recompute_state(key)
        self._render_cards()

    def _recompute_state(self, key: str) -> None:
        state = self.states[key]
        latest = self._latest_releases.get(key)
        state["latest"] = latest
        state["latest_version"] = latest.version if latest is not None else ""
        if latest is not None and state["game_dir"]:
            if not state["installed"]:
                available = True
            elif state["installed_tag"] is None or state["unmanaged"]:
                available = True
            else:
                available = state["installed_tag"].lstrip("vV") != latest.tag.lstrip("vV")
            state["update_available"] = available
        else:
            state["update_available"] = False
        state["checking"] = key in self._checking

    def card_state(self, key: str) -> dict:
        return self.states[key]

    def _render_card(self, key: str) -> None:
        card = self.cards.get(key)
        if card is None:
            return
        state = dict(self.states[key])
        state["progress"] = state.get("progress")
        card.refresh(state)

    def _render_cards(self) -> None:
        for key in self.cards:
            self._render_card(key)
        if not self._checking and not any(self.states[k]["busy"] for k in self.states):
            self.footer_status.configure(text="Готово")
            self.footer_spinner.pack_forget()
        elif self._checking:
            self.footer_status.configure(text="Проверяем версии на GitHub…")
            if not self.footer_spinner.winfo_manager():
                self.footer_spinner.pack(side="left", padx=(px(8), 0), before=self.footer_status)
        else:
            self.footer_status.configure(text="Выполняется установка…")
            if not self.footer_spinner.winfo_manager():
                self.footer_spinner.pack(side="left", padx=(px(8), 0), before=self.footer_status)

    # ----------------------------- проверка версий --------------------------- #
    def _start_checks(self) -> None:
        self._check_all()

    def _check_all(self) -> None:
        for key in updater.PACKS:
            self._check_pack(key)

    def _check_pack(self, key: str) -> None:
        state = self.states[key]
        if state["busy"] or key in self._checking:
            return
        self._checking.add(key)
        state["checking"] = True
        state["error"] = ""
        pack = updater.PACKS[key]
        self._render_card(key)
        if self._checking:
            self.footer_status.configure(text="Проверяем версии на GitHub…")
            if not self.footer_spinner.winfo_manager():
                self.footer_spinner.pack(side="left", padx=(px(8), 0), before=self.footer_status)

        def worker() -> None:
            try:
                release = updater.fetch_latest_release(pack.repo)
                self._worker_queue.put(("check", key, True, release))
            except Exception as exc:  # noqa: BLE001
                self._worker_queue.put(("check", key, False, str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    # ----------------------------- установка --------------------------------- #
    def start_install(self, key: str) -> None:
        state = self.states[key]
        if state["busy"]:
            return
        game_dir = state["game_dir"]
        pack = updater.PACKS[key]
        if not game_dir or not Path(game_dir).is_dir():
            self.choose_game_dir(key)
            game_dir = self.states[key]["game_dir"]
            if not game_dir:
                return
        if not (Path(game_dir) / pack.exe_name).is_file():
            self._show_toast(f"В папке нет {pack.exe_name} — выберите папку игры")
            self.choose_game_dir(key)
            return
        state["busy"] = True
        state["busy_label"] = "Установка…"
        state["cancelling"] = False
        state["error"] = ""
        state["warning"] = ""
        state["message"] = ""
        state["progress"] = (updater.STAGE_METADATA, 0, 1)
        cancel_flag = {"stop": False}
        self._cancel_flags[key] = cancel_flag
        self._render_card(key)

        def progress(stage: str, done: int, total: int) -> None:
            self._worker_queue.put(("progress", key, stage, done, total))

        def worker() -> None:
            try:
                result = updater.install_pack(
                    pack,
                    game_dir,
                    progress=progress,
                    cancel=lambda: cancel_flag["stop"],
                    allow_font_download=True,
                    release=self._latest_releases.get(key),
                )
                self._worker_queue.put(("install", key, True, result))
            except updater.UpdateCancelled as exc:
                self._worker_queue.put(("install", key, False, ("cancelled", str(exc))))
            except updater.UpdateError as exc:
                self._worker_queue.put(("install", key, False, ("error", str(exc))))
            except Exception as exc:  # noqa: BLE001
                self._worker_queue.put(("install", key, False, ("error", f"Непредвиденная ошибка: {exc}")))

        threading.Thread(target=worker, daemon=True).start()

    def start_uninstall(self, key: str) -> None:
        state = self.states[key]
        if state["busy"] or not state["game_dir"] or not state["installed"]:
            return
        pack = updater.PACKS[key]
        if updater.is_game_running(pack.exe_name):
            self._set_error(key, f"Игра «{pack.name}» запущена. Закройте её и повторите.")
            return
        try:
            confirmed = messagebox.askyesno(
                "Удалить русификатор?",
                f"Удалить русификатор для «{pack.name}» из папки игры?\n{state['game_dir']}",
                parent=self.root,
                icon="warning",
            )
        except tk.TclError:
            confirmed = False
        if not confirmed:
            return
        try:
            removed = updater.uninstall_pack(pack, state["game_dir"])
        except updater.UpdateError as exc:
            self._set_error(key, str(exc))
            return
        self.states[key]["error"] = ""
        self.states[key]["message"] = f"Удалено файлов: {len(removed)}"
        self._refresh_all_local()
        self._show_toast(f"Русификатор для «{pack.name}» удалён")

    def cancel_install(self, key: str) -> None:
        state = self.states[key]
        if not state.get("busy"):
            return
        flag = self._cancel_flags.get(key)
        if flag is not None:
            flag["stop"] = True
        state["cancelling"] = True
        self._render_card(key)

    def install_font_dialog(self, key: str) -> None:
        pack = updater.PACKS[key]
        state = self.states[key]
        if state.get("busy") or not pack.requires_font:
            return
        game_dir = state.get("game_dir")
        if not game_dir or not Path(game_dir).is_dir():
            self.choose_game_dir(key)
            game_dir = self.states[key].get("game_dir")
            if not game_dir:
                return
        archive_name = pack.font_archive_name or "TMP_Font_AssetBundles.zip"
        release_version = pack.font_release_tag.lstrip("vV") or "—"
        FontHelpDialog(
            self.root,
            game_name=pack.name,
            font_filename=pack.font_filename,
            release_version=release_version,
            archive_name=archive_name,
            releases_url=updater.font_releases_url(pack),
            game_dir=game_dir,
            exe_name=pack.exe_name,
            on_open_folder=lambda: icore.open_folder(game_dir),
            on_choose_archive=lambda: self._choose_font_archive(key),
        ).show()

    def _choose_font_archive(self, key: str) -> bool:
        pack = updater.PACKS[key]
        state = self.states[key]
        if state.get("busy"):
            return False
        game_dir = state.get("game_dir")
        if not game_dir or not Path(game_dir).is_dir():
            return False
        try:
            selected = filedialog.askopenfilename(
                parent=self.root,
                title=f"Архив шрифта для {pack.name}",
                filetypes=[("Архивы шрифта", "*.zip *.7z"), ("Все файлы", "*.*")],
            )
        except tk.TclError:
            selected = ""
        if not selected:
            return False
        if not Path(selected).is_file():
            self._set_error(key, "Файл архива шрифта не найден.")
            return False
        state["busy"] = True
        state["busy_label"] = "Установка шрифта…"
        state["cancelling"] = False
        state["error"] = ""
        state["warning"] = ""
        state["message"] = ""
        state["progress"] = (updater.STAGE_FONT, 0, 1)
        cancel_flag = {"stop": False}
        self._cancel_flags[key] = cancel_flag
        self._render_card(key)

        def progress(stage: str, done: int, total: int) -> None:
            self._worker_queue.put(("progress", key, stage, done, total))

        def worker() -> None:
            try:
                ok, text = updater.ensure_font(
                    pack,
                    game_dir,
                    progress=progress,
                    cancel=lambda: cancel_flag["stop"],
                    archive_path=selected,
                    allow_download=False,
                )
                self._worker_queue.put(("font", key, ok, text))
            except updater.UpdateCancelled as exc:
                self._worker_queue.put(("font", key, False, ("cancelled", str(exc))))
            except updater.UpdateError as exc:
                self._worker_queue.put(("font", key, False, ("error", str(exc))))
            except Exception as exc:  # noqa: BLE001
                self._worker_queue.put(("font", key, False, ("error", f"Непредвиденная ошибка: {exc}")))

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _on_close(self) -> None:
        busy = [key for key, state in self.states.items() if state.get("busy")]
        if busy:
            names = ", ".join(f"«{updater.PACKS[key].name}»" for key in busy)
            try:
                confirmed = messagebox.askyesno(
                    "Установка ещё выполняется",
                    f"Идёт установка: {names}.\nОтменить и закрыть программу?",
                    parent=self.root,
                    icon="warning",
                )
            except tk.TclError:
                confirmed = False
            if not confirmed:
                return
            for key in busy:
                flag = self._cancel_flags.get(key)
                if flag is not None:
                    flag["stop"] = True
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _set_error(self, key: str, message: str) -> None:
        self.states[key]["error"] = message
        self.states[key]["busy"] = False
        self.states[key]["progress"] = None
        self.states[key]["cancelling"] = False
        self._render_card(key)

    # ----------------------------- очередь воркеров -------------------------- #
    def _poll_queue(self) -> None:
        try:
            while True:
                message = self._worker_queue.get_nowait()
                self._handle_message(message)
        except queue.Empty:
            pass
        try:
            self.root.after(80, self._poll_queue)
        except tk.TclError:
            pass

    def _handle_message(self, message) -> None:
        kind = message[0]
        if kind == "check":
            _, key, ok, payload = message
            self._checking.discard(key)
            state = self.states[key]
            state["checking"] = False
            if ok:
                self._latest_releases[key] = payload
                self._latest_errors.pop(key, None)
                if state["error"].startswith("Не удалось проверить обновления"):
                    state["error"] = ""
            else:
                self._latest_errors[key] = str(payload)
                if str(payload):
                    state["error"] = f"Не удалось проверить обновления: {payload}"
            self._recompute_state(key)
            self._render_cards()
        elif kind == "progress":
            _, key, stage, done, total = message
            state = self.states[key]
            state["progress"] = (stage, done, total)
            state["busy"] = True
            state["busy_label"] = {
                updater.STAGE_METADATA: "Получаем данные…",
                updater.STAGE_DOWNLOAD: "Скачивание…",
                updater.STAGE_VERIFY: "Проверка…",
                updater.STAGE_EXTRACT: "Распаковка…",
                updater.STAGE_INSTALL: "Установка…",
                updater.STAGE_FONT: "Шрифт…",
            }.get(stage, "Установка…")
            self._render_card(key)
        elif kind == "install":
            _, key, ok, payload = message
            state = self.states[key]
            state["busy"] = False
            state["progress"] = None
            state["busy_label"] = ""
            state["cancelling"] = False
            if ok:
                result: updater.InstallResult = payload
                state["error"] = ""
                state["warning"] = "; ".join(result.warnings) if result.warnings else ""
                state["message"] = f"Установлено v{result.version}" if not result.updated else f"Обновлено до v{result.version}"
                self._refresh_all_local()
                # после успешной установки подтягиваем данные релиза, если ещё не было
                if self._latest_releases.get(key) is None:
                    self._check_pack(key)
                self._show_toast(
                    f"«{updater.PACKS[key].name}»: русификатор установлен (v{result.version})"
                )
            else:
                reason, text = payload
                if reason == "cancelled":
                    state["message"] = "Установка отменена"
                    state["error"] = ""
                    self._refresh_all_local()
                else:
                    state["error"] = text
                    self._render_card(key)
        elif kind == "font":
            _, key, ok, payload = message
            state = self.states[key]
            state["busy"] = False
            state["progress"] = None
            state["busy_label"] = ""
            state["cancelling"] = False
            if ok:
                state["error"] = ""
                state["warning"] = ""
                state["message"] = "Шрифт установлен"
                self._refresh_all_local()
                self._show_toast(f"«{updater.PACKS[key].name}»: шрифт установлен")
            else:
                if isinstance(payload, tuple):
                    reason, text = payload
                    if reason == "cancelled":
                        state["error"] = ""
                        state["message"] = "Установка шрифта отменена"
                    else:
                        state["message"] = ""
                        state["error"] = text or "Не удалось установить шрифт"
                else:
                    state["message"] = ""
                    state["error"] = str(payload or "Не удалось установить шрифт")
                self._refresh_all_local()
        elif kind == "installer_notes":
            _, ok, payload = message
            self._installer_notes_loading = False
            if not ok:
                self._show_toast(f"Не удалось загрузить изменения: {payload}")
                return
            self._show_installer_notes(payload)
        elif kind == "selfcheck":
            _, ok, payload = message
            self._self_state["checking"] = False
            if ok and payload is not None:
                self._self_state["latest"] = payload
                self._self_state["dismissed"] = False
                self._self_state["error"] = ""
            self._render_self_update()
        elif kind == "selfprogress":
            _, stage, done, total = message
            self._self_state["downloading"] = True
            self._self_state["progress"] = (stage, done, total)
            self._render_self_update()
        elif kind == "selfdownload":
            _, ok, payload = message
            self._self_state["downloading"] = False
            self._self_state["progress"] = None
            if ok:
                self._self_state["downloaded"] = payload
                self._self_state["error"] = ""
                self._apply_self_update(Path(payload))
            else:
                self._self_state["error"] = str(payload)
                self._render_self_update()

    # ----------------------------- самообновление ----------------------------- #
    def _open_installer_notes(self) -> None:
        if self._installer_notes_loading:
            return
        self._installer_notes_loading = True
        self._show_toast("Загружаем изменения установщика…")

        def worker() -> None:
            try:
                release = self_update.fetch_latest_update()
                self._worker_queue.put(("installer_notes", True, release))
            except Exception as exc:  # noqa: BLE001
                self._worker_queue.put(("installer_notes", False, str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _show_installer_notes(self, release) -> None:
        self._hide_toast()
        data = {
            "tag": release.tag,
            "title": release.title,
            "published_at": release.published_at,
            "body": release.notes,
            "html_url": release.html_url,
            "prerelease": False,
        }
        ReleaseNotesDialog(
            self.root,
            "Установщик русификаторов Devord11",
            self_update.UPDATE_REPO,
            data,
        ).show()

    def _start_self_update_check(self) -> None:
        state = self._self_state
        if state.get("checking") or state.get("downloading"):
            return
        state["checking"] = True

        def worker() -> None:
            try:
                release = self_update.check_update()
                self._worker_queue.put(("selfcheck", True, release))
            except Exception as exc:  # noqa: BLE001
                self._worker_queue.put(("selfcheck", False, str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _dismiss_self_update(self) -> None:
        if self._self_state.get("downloading"):
            return
        self._self_state["dismissed"] = True
        self._render_self_update()

    def _start_self_update_download(self) -> None:
        state = self._self_state
        release = state.get("latest")
        if release is None or state.get("downloading"):
            return
        state["downloading"] = True
        state["error"] = ""
        state["message"] = ""
        state["progress"] = (updater.STAGE_DOWNLOAD, 0, 1)

        def progress(stage: str, done: int, total: int) -> None:
            self._worker_queue.put(("selfprogress", stage, done, total))

        def worker() -> None:
            try:
                path = self_update.download_update(release, progress=progress)
                self._worker_queue.put(("selfdownload", True, path))
            except Exception as exc:  # noqa: BLE001
                self._worker_queue.put(("selfdownload", False, str(exc)))

        threading.Thread(target=worker, daemon=True).start()
        self._render_self_update()

    def _apply_self_update(self, new_exe: Path) -> None:
        state = self._self_state
        release = state.get("latest")
        if not self_update.can_self_replace():
            url = release.html_url if release is not None else self_update.RELEASES_PAGE
            try:
                import webbrowser

                webbrowser.open(url, new=2)
            except Exception:  # noqa: BLE001
                pass
            tag = release.tag if release is not None else ""
            state["message"] = f"Версия {tag} скачана. Открываю страницу релиза."
            self._show_toast("Открываю страницу релиза с обновлением")
            self._render_self_update()
            return
        try:
            self_update.replace_running_exe(new_exe)
            self_update.launch_replacement()
        except Exception as exc:  # noqa: BLE001
            state["error"] = (
                f"Не удалось установить обновление автоматически: {exc} "
                f"Файл новой версии сохранён: {new_exe}"
            )
            self._render_self_update()
            return
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _cleanup_old_exe(self, attempt: int = 0) -> None:
        try:
            done = self_update.cleanup_old_executable()
        except Exception:  # noqa: BLE001
            done = True
        if not done and attempt < 5:
            try:
                self.root.after(1500, lambda: self._cleanup_old_exe(attempt + 1))
            except tk.TclError:
                pass

    def _render_self_update(self) -> None:
        banner = getattr(self, "update_banner", None)
        if banner is None:
            return
        state = self._self_state
        release = state.get("latest")
        if release is None or state.get("dismissed"):
            if banner.winfo_manager():
                banner.grid_remove()
            return
        if not banner.winfo_manager():
            banner.grid()
        downloading = bool(state.get("downloading"))
        progress = state.get("progress")
        self.update_title.configure(text=f"Доступна новая версия установщика {release.tag}")
        text = f"У вас установлена версия {self_update.APP_VERSION}."
        fg = Palette.MUTED
        if state.get("error"):
            text = str(state["error"])
            fg = Palette.ERROR_TEXT
        elif downloading and progress is not None:
            stage, done, total = progress
            if stage == updater.STAGE_DOWNLOAD and total > 0:
                if total > 1024 * 1024:
                    text += f" Скачиваем обновление… {done / 1024 / 1024:.1f} / {total / 1024 / 1024:.1f} МБ"
                else:
                    text += f" Скачиваем обновление… {int(done / total * 100)}%"
            else:
                text += " Скачиваем обновление…"
        elif state.get("message"):
            text = str(state["message"])
        else:
            text += " Нажмите «Обновить» — новая версия скачается, и установщик перезапустится."
        self.update_text.configure(text=text, fg=fg)
        if downloading:
            self.update_btn.set_text("Скачиваем…")
            self.update_btn.set_disabled(True)
            self.update_later_btn.set_disabled(True)
            ratio = 0.0
            if progress is not None:
                stage, done, total = progress
                if total > 0 and stage == updater.STAGE_DOWNLOAD:
                    ratio = max(0.0, min(1.0, done / total))
            self.update_progress.set_value(ratio)
            if not self.update_progress.winfo_manager():
                self.update_progress.grid()
        else:
            self.update_btn.set_text("Обновить")
            self.update_btn.set_disabled(False)
            self.update_later_btn.set_disabled(False)
            if self.update_progress.winfo_manager():
                self.update_progress.grid_remove()

    # ----------------------------- темы -------------------------------------- #
    def _open_themes(self) -> None:
        ThemeDialog(self.root, current=Palette.THEME_ID, on_apply=self.apply_theme).show()

    def apply_theme(self, theme_id: str) -> None:
        if theme_id not in themes.THEMES:
            return
        themes.apply_theme(theme_id)
        self.settings["theme"] = theme_id
        icore.save_settings(self.settings)
        self._rebuild_ui()

    def _rebuild_ui(self) -> None:
        self._hide_toast()
        for child in list(self.root.winfo_children()):
            try:
                child.destroy()
            except tk.TclError:
                pass
        self.root.configure(bg=Palette.BG)
        self._configure_scrollbar_style()
        self.cards.clear()
        self._build_ui()
        self._refresh_all_local()
        apply_titlebar_theme(self.root)

    # ----------------------------- мелочи ------------------------------------ #
    def choose_game_dir(self, key: str) -> None:
        pack = updater.PACKS[key]
        state = self.states[key]
        initial = state.get("game_dir") or ""
        try:
            selected = filedialog.askdirectory(
                parent=self.root,
                title=f"Выберите папку игры {pack.name}",
                initialdir=initial or None,
                mustexist=True,
            )
        except tk.TclError:
            selected = ""
        if not selected:
            return
        if not icore.is_valid_game_dir(pack, selected):
            self._set_error(key, f"В выбранной папке нет «{pack.exe_name}». Похоже, это не папка игры {pack.name}.")
            return
        self.game_dirs[key] = selected
        self.settings.setdefault("game_dirs", {})[key] = selected
        icore.save_settings(self.settings)
        self.states[key]["error"] = ""
        self.states[key]["message"] = ""
        self._refresh_all_local()
        self._show_toast(f"Папка игры «{pack.name}» сохранена")

    def run_launch(self, key: str) -> None:
        pack = updater.PACKS[key]
        game_dir = self.states[key].get("game_dir")
        if not game_dir:
            self.choose_game_dir(key)
            game_dir = self.states[key].get("game_dir")
            if not game_dir:
                return
        try:
            icore.launch_game(game_dir, pack.exe_name)
        except updater.InstallError as exc:
            self._set_error(key, str(exc))
            return
        self._show_toast(f"Запуск игры «{pack.name}»…")

    def run_open_folder(self, key: str) -> None:
        game_dir = self.states[key].get("game_dir")
        if not game_dir:
            return
        try:
            icore.open_folder(game_dir)
        except updater.InstallError as exc:
            self._set_error(key, str(exc))

    def open_repo(self, key: str) -> None:
        import webbrowser

        pack = updater.PACKS[key]
        try:
            webbrowser.open(f"https://github.com/{pack.repo}", new=2)
        except Exception:
            pass

    def open_release_notes(self, key: str) -> None:
        release = self._latest_releases.get(key)
        if release is None:
            self._show_toast("Описание релиза появится после проверки обновлений")
            return
        pack = updater.PACKS[key]
        data = {
            "tag": release.tag,
            "title": release.title,
            "published_at": release.published_at,
            "body": release.body,
            "html_url": release.html_url,
            "prerelease": release.prerelease,
        }
        ReleaseNotesDialog(
            self.root,
            pack.name,
            release.repo or pack.repo,
            data,
        ).show()

    def _show_toast(self, message: str) -> None:
        self._hide_toast()
        frame = tk.Frame(
            self.root,
            bg=Palette.TOAST_BG,
            highlightbackground=Palette.TOAST_BORDER,
            highlightthickness=1,
        )
        dot, _ = make_dot(frame, Palette.TOAST_BG, Palette.TOAST_BORDER, 8)
        dot.pack(side="left", padx=(px(12), px(8)), pady=px(9))
        tk.Label(frame, text=message, font=font(9), bg=Palette.TOAST_BG, fg=Palette.TOAST_TEXT).pack(
            side="left", padx=(0, px(14)), pady=px(8)
        )
        frame.place(relx=0.5, rely=1.0, y=-px(58), anchor="s")
        frame.lift()
        self._toast_frame = frame
        try:
            self._toast_after = self.root.after(3200, self._hide_toast)
        except tk.TclError:
            self._toast_after = None

    def _hide_toast(self) -> None:
        if self._toast_after is not None:
            try:
                self.root.after_cancel(self._toast_after)
            except tk.TclError:
                pass
            self._toast_after = None
        if self._toast_frame is not None:
            try:
                self._toast_frame.destroy()
            except tk.TclError:
                pass
            self._toast_frame = None


def main() -> None:
    enable_dpi_awareness()
    root = tk.Tk()
    try:
        ui_kit.SCALE = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except Exception:
        ui_kit.SCALE = 1.0
    try:
        root.attributes("-alpha", 0.0)
    except tk.TclError:
        pass
    InstallerApp(root)

    def fade(index: int = 1) -> None:
        try:
            root.attributes("-alpha", min(1.0, index / 10))
            if index < 10:
                root.after(16, fade, index + 1)
        except tk.TclError:
            pass

    root.after(30, fade, 1)
    root.mainloop()


if __name__ == "__main__":
    main()
