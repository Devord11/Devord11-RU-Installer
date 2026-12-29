# -*- coding: utf-8 -*-
"""Модальное окно с пошаговой инструкцией по установке шрифта."""
from __future__ import annotations

import tkinter as tk

import core
from ui_kit import (
    Palette,
    RoundedButton,
    apply_titlebar_theme,
    fade_in,
    font,
    px,
    set_window_icon,
)

SEVEN_ZIP_URL = "https://www.7-zip.org/"


class FontHelpDialog(tk.Toplevel):
    """Пошаговая инструкция по шрифту: автоматический способ и установка вручную."""

    def __init__(
        self,
        parent: tk.Misc,
        game_name: str,
        font_filename: str,
        release_version: str,
        archive_name: str,
        releases_url: str,
        *,
        game_dir: str = "",
        exe_name: str = "",
        on_open_url=None,
        on_open_folder=None,
        on_choose_archive=None,
        seven_zip_url: str = SEVEN_ZIP_URL,
    ):
        super().__init__(parent)
        self.withdraw()
        self._parent = parent
        self.game_name = game_name
        self.font_filename = font_filename
        self.release_version = release_version
        self.archive_name = archive_name
        self.releases_url = releases_url
        self.game_dir = game_dir or ""
        self.exe_name = exe_name or ""
        self.seven_zip_url = seven_zip_url
        self.on_open_url = on_open_url or core.open_url
        self.on_open_folder = on_open_folder
        self.on_choose_archive = on_choose_archive

        self.title("Установка шрифта")
        self.configure(bg=Palette.BG)
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())
        set_window_icon(self)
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

    def _add_step(self, parent: tk.Misc, prefix: str, text: str) -> tk.Frame:
        row = tk.Frame(parent, bg=Palette.BG)
        row.pack(fill="x", pady=px(4))
        tk.Label(
            row,
            text=prefix,
            font=font(9, "bold"),
            bg=Palette.BG,
            fg=Palette.ACCENT,
            anchor="nw",
            width=7,
        ).pack(side="left", anchor="n", padx=(0, px(8)))
        content = tk.Frame(row, bg=Palette.BG)
        content.pack(side="left", fill="x", expand=True)
        tk.Label(
            content,
            text=text,
            font=font(9),
            bg=Palette.BG,
            fg=Palette.TEXT,
            anchor="w",
            justify="left",
            wraplength=px(500),
        ).pack(fill="x")
        return content

    def _add_link_row(self, parent: tk.Misc, text: str, url: str, command) -> RoundedButton:
        button = RoundedButton(
            parent,
            text,
            kind="secondary",
            icon="external",
            command=command,
            bg=Palette.BG,
            height=34,
            text_size=9,
        )
        button.pack(anchor="w", pady=(px(6), 0))
        if url:
            tk.Label(
                parent,
                text=url,
                font=font(8),
                bg=Palette.BG,
                fg=Palette.MUTED,
                anchor="w",
            ).pack(anchor="w", pady=(px(3), 0))
        return button

    def _build(self) -> None:
        outer = tk.Frame(self, bg=Palette.BG)
        outer.pack(padx=px(24), pady=px(20))

        tk.Label(
            outer,
            text=f"Шрифт для {self.game_name}",
            font=font(14, "bold"),
            bg=Palette.BG,
            fg=Palette.TEXT,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            outer,
            text="Без шрифта часть заглавных русских букв будет отображаться квадратиками.",
            font=font(9),
            bg=Palette.BG,
            fg=Palette.MUTED,
            anchor="w",
            justify="left",
            wraplength=px(580),
        ).pack(fill="x", pady=(px(4), px(12)))

        tk.Label(
            outer,
            text="Способ 1 — автоматически",
            font=font(10, "bold"),
            bg=Palette.BG,
            fg=Palette.TEXT,
            anchor="w",
        ).pack(fill="x", pady=(0, px(4)))

        step1 = self._add_step(
            outer,
            "Шаг 1.",
            f"Откройте релизы XUnity.AutoTranslator и скачайте архив {self.archive_name} "
            f"из релиза {self.release_version}.",
        )
        self.link_btn = self._add_link_row(
            step1,
            "Открыть релизы XUnity.AutoTranslator",
            self.releases_url,
            self._open_link,
        )

        is_7z = self.archive_name.lower().endswith(".7z")
        if is_7z:
            step2_text = (
                "Для архива .7z нужен 7-Zip. Если его нет — скачайте с официального сайта "
                f"({self.seven_zip_url}). Затем распакуйте архив и возьмите файл "
                f"{self.font_filename} (без расширения)."
            )
        else:
            step2_text = (
                f"Распакуйте архив и возьмите файл {self.font_filename} (без расширения)."
            )
        step2 = self._add_step(outer, "Шаг 2.", step2_text)
        if is_7z:
            self.zip_btn = self._add_link_row(
                step2,
                "Открыть сайт 7-Zip",
                self.seven_zip_url,
                self._open_zip_site,
            )

        self._add_step(
            outer,
            "Шаг 3.",
            "Нажмите «Выбрать архив шрифта…» и укажите скачанный архив — установщик сам "
            "достанет шрифт и положит его в папку игры.",
        )

        tk.Frame(outer, bg=Palette.BORDER, height=1).pack(fill="x", pady=(px(10), px(8)))

        tk.Label(
            outer,
            text="Способ 2 — вручную",
            font=font(10, "bold"),
            bg=Palette.BG,
            fg=Palette.TEXT,
            anchor="w",
        ).pack(fill="x", pady=(0, px(2)))

        if is_7z:
            archive_hint = "Распакуйте скачанный архив (7-Zip или WinRAR)."
        else:
            archive_hint = "Распакуйте скачанный архив."
        self._add_step(outer, "1.", archive_hint)
        self._add_step(
            outer,
            "2.",
            f"Возьмите из архива файл {self.font_filename} (без расширения).",
        )
        if self.exe_name:
            target_text = (
                f"Скопируйте его в папку игры рядом с {self.exe_name}: "
                f"{self.game_dir or 'папка игры'}."
            )
        else:
            target_text = f"Скопируйте его в корень папки игры: {self.game_dir or 'папка игры'}."
        step3_manual = self._add_step(outer, "3.", target_text)
        if self.on_open_folder is not None and self.game_dir:
            self.folder_btn = RoundedButton(
                step3_manual,
                "Открыть папку игры",
                kind="secondary",
                icon="folder",
                command=self._open_folder,
                bg=Palette.BG,
                height=30,
                text_size=8,
            )
            self.folder_btn.pack(anchor="w", pady=(px(4), 0))
        self._add_step(
            outer,
            "4.",
            "Вернитесь в установщик и нажмите «Проверить обновления» — установщик увидит шрифт.",
        )

        footer = tk.Frame(outer, bg=Palette.BG)
        footer.pack(fill="x", pady=(px(14), 0))
        RoundedButton(
            footer,
            "Закрыть",
            kind="secondary",
            command=self._close,
            bg=Palette.BG,
            height=36,
            text_size=9,
        ).pack(side="right")
        self.choose_btn = RoundedButton(
            footer,
            "Выбрать архив шрифта…",
            kind="primary",
            command=self._choose,
            bg=Palette.BG,
            height=36,
            text_size=9,
        )
        self.choose_btn.pack(side="right", padx=(0, px(8)))

    def _open_url(self, url: str) -> None:
        if not url:
            return
        try:
            self.on_open_url(url)
        except Exception:
            pass

    def _open_link(self) -> None:
        self._open_url(self.releases_url)

    def _open_zip_site(self) -> None:
        self._open_url(self.seven_zip_url)

    def _open_folder(self) -> None:
        if self.on_open_folder is None:
            return
        try:
            self.on_open_folder()
        except Exception:
            pass

    def _choose(self) -> None:
        if self.on_choose_archive is None:
            return
        try:
            chosen = bool(self.on_choose_archive())
        except Exception:
            chosen = False
        if chosen:
            self._close()

    def _center(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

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
