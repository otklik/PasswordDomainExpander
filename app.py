"""Local desktop GUI for expanding password CSV login domains without exposing secrets."""

from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime

import ctypes
import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from appearance import (
    LATTE, MOCHA, ThemedCombobox, apply_styles, draw_brand_icon, draw_import_icon,
    make_fonts, system_dark, user_dir, window_caption,
)
from apple_catalog import AppleCatalog, suggestions
from language import tr
from workspace import Analysis, Row, additions, master, read_table, write_table

from core import (
    DEFAULT_HEADERS,
    DomainRule,
    load_rules,
    map_origin_to_rules,
    normalize_domain_input,
    save_rules,
)

APP_DIR = Path(__file__).resolve().parent
DEFAULT_RULES_PATH = APP_DIR / "rules.default.json"
APPLE_CATALOG_PATH = APP_DIR / "apple_shared.json"
LOCAL_RULES_PATH = user_dir() / "rules.local.json"
LEGACY_RULES_PATH = APP_DIR / "rules.local.json"
LANGUAGE_PATH = user_dir() / "language.txt"


def preferred_language():
    try:
        return LANGUAGE_PATH.read_text(encoding="ascii").strip() == "EN"
    except (OSError, UnicodeError):
        return False


def _enable_dpi_awareness() -> None:
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def place_dialog(window, parent):
    width, height = window.winfo_reqwidth(), window.winfo_reqheight()
    x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    window.geometry(f"+{max(0, x)}+{max(0, y)}")


class RuleDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        initial: Optional[DomainRule] = None,
        prefill_domains: Optional[list[str]] = None,
    ) -> None:
        super().__init__(parent)
        self.english = parent.english
        self.title(title)
        self.transient(parent)
        self.configure(background=parent.colors.background)
        def on_map(event):
            if event.widget is self:
                place_dialog(self, parent)
                window_caption(self, parent.colors)
        self.bind("<Map>", on_map)
        self.grab_set()
        self.resizable(True, True)
        self.minsize(460, 320)
        self.result: Optional[DomainRule] = None

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text=tr(self, 'Название группы (например: Google, VK):')).pack(anchor=tk.W)
        self.name_var = tk.StringVar(value=initial.name if initial else "")
        name_entry = ttk.Entry(frame, textvariable=self.name_var)
        name_entry.pack(fill=tk.X, pady=(4, 10))

        self.enabled_var = tk.BooleanVar(value=initial.enabled if initial else True)
        ttk.Checkbutton(frame, text=tr(self, 'Правило включено'), variable=self.enabled_var).pack(anchor=tk.W, pady=(0, 10))

        ttk.Label(frame, text=tr(self, 'Домены (по одному на строку, например https://google.com):')).pack(anchor=tk.W)
        self.text = tk.Text(frame, height=9, wrap=tk.NONE, font=("Consolas", 10))
        self.text.pack(fill=tk.BOTH, expand=True, pady=(4, 10))

        if initial:
            self.text.insert("1.0", "\n".join(initial.domains))
        elif prefill_domains:
            self.text.insert("1.0", "\n".join(prefill_domains))

        btn_row = ttk.Frame(frame)
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text=tr(self, 'Отмена'), command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(btn_row, text=tr(self, 'Сохранить'), command=self._on_save, style="Accent.TButton").pack(side=tk.RIGHT, padx=(0, 8))

        self.bind("<Escape>", lambda event: self.destroy())
        name_entry.focus_set()
        self.wait_window(self)

    def _on_save(self) -> None:
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning(tr(self, 'Проверка'), tr(self, 'Укажи название группы.'), parent=self)
            return
        raw_lines = self.text.get("1.0", tk.END).splitlines()
        normalized: list[str] = []
        seen: set[str] = set()
        invalid: list[str] = []
        for line in raw_lines:
            clean = line.strip()
            if not clean:
                continue
            origin = normalize_domain_input(clean)
            if not origin:
                invalid.append(clean)
                continue
            if origin not in seen:
                seen.add(origin)
                normalized.append(origin)

        if invalid:
            messagebox.showwarning(
                tr(self, 'Некорректные адреса'),
                tr(self, 'Не удалось распознать строки:\n') + "\n".join(invalid[:10]),
                parent=self,
            )
            return
        if len(normalized) < 2:
            messagebox.showwarning(
                tr(self, 'Мало доменов'),
                tr(self, 'Добавь минимум 2 разных домена, чтобы было между чем размножать записи.'),
                parent=self,
            )
            return

        self.result = DomainRule(name=name, domains=normalized, enabled=self.enabled_var.get())
        self.destroy()



def event_text(key, *args):
    return key, args


PAGES = ("Файлы", "Сравнение", "Записи", "Дубликаты", "Конфликты", "Домены", "Правила", "Журнал")
PAGE_NOTES = (
    "Добавляйте экспорты браузеров в общую рабочую таблицу.",
    "Отфильтруйте совпадения по числу источников.",
    "Откройте строку, чтобы посмотреть данные записи.",
    "Удаление точных копий сохраняет строки с отличиями в полях.",
    "Выберите, какие версии пароля оставить для одного аккаунта.",
    "Проверьте адреса и настройте расширение по связанным доменам.",
    "Объединяйте адреса одного сервиса в группы.",
    "Действия и счётчики за текущий сеанс.",
)
EMPTY_TITLES = (
    "Откройте экспорт браузера", "Пока нечего сравнивать", "В таблице пока нет записей",
    "Дубликатов нет", "Конфликтов нет", "Нет доменов для просмотра",
    "Групп доменов пока нет", "В журнале пока пусто",
)


class App(tk.Tk):
    def __init__(self, testing=False):
        super().__init__()
        self.title("Password Domain Expander")
        self.protocol("WM_DELETE_WINDOW", self.close_session)
        self.scale = float(self.tk.call("tk", "scaling")) / (96 / 72)
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width = min(self.px(1180), screen_w - 32)
        height = min(self.px(740), screen_h - 96)
        self.minsize(min(self.px(950), width), min(self.px(590), height))
        self.geometry(f"{width}x{height}+{(screen_w - width)//2}+{max(0, (screen_h - height)//2 - 20)}")
        self.rows, self.history, self.events = [], [], []
        self.files, self.accepted = {}, set()
        self.testing = testing
        self.english = False if testing else preferred_language()
        self.rules = []
        self.catalog_view = False
        try:
            self.apple_catalog = AppleCatalog.load(APPLE_CATALOG_PATH)
        except (OSError, ValueError):
            self.apple_catalog = None
        if not testing:
            try:
                fallback = LEGACY_RULES_PATH if LEGACY_RULES_PATH.exists() else DEFAULT_RULES_PATH
                self.rules = load_rules(LOCAL_RULES_PATH, fallback_path=fallback)
            except (OSError, ValueError, TypeError, AttributeError):
                self.after_idle(lambda: messagebox.showwarning(tr(self, 'Правила'), tr(self, 'Не удалось загрузить правила.')))
        self.editable = tk.BooleanVar()
        self.dark = tk.BooleanVar(value=system_dark())
        self.search = tk.StringVar()
        self.filter = tk.StringVar()
        self.style = ttk.Style(self)
        self.style.theme_use("clam")
        self.fonts = make_fonts(self)
        self.tiles = {}
        self.theme()
        self.build(0)
        self.bind("<Control-o>", lambda event: self.main_shortcut(event, self.load))
        self.bind("<Control-f>", lambda event: self.main_shortcut(event, self.focus_search))
        self.bind("<Control-Shift-S>", lambda event: self.main_shortcut(event, self.export))
        self.bind("<Map>", self.caption, add=True)
        # Tk emits TraverseIn for Tab navigation, so pointer focus can stay unmarked.
        self.bind_all("<<TraverseIn>>", self.show_keyboard_focus, add=True)
        self.bind_all("<FocusOut>", self.clear_keyboard_focus, add=True)
        self.bind_all("<ButtonPress-1>", self.clear_keyboard_focus, add=True)

    @staticmethod
    def show_keyboard_focus(event):
        if isinstance(event.widget, (ttk.Button, ttk.Checkbutton)):
            event.widget.state(["user1"])

    @staticmethod
    def clear_keyboard_focus(event):
        if isinstance(event.widget, (ttk.Button, ttk.Checkbutton)):
            event.widget.state(["!user1"])

    def px(self, value):
        return round(value * self.scale)

    def main_shortcut(self, event, action):
        if event.widget.winfo_toplevel() is self and self.grab_current() is None:
            action()
            return "break"

    def focus_search(self):
        if self.bar.winfo_ismapped():
            self.search_entry.focus_set()
            self.search_entry.selection_range(0, "end")

    def caption(self, event):
        if event.widget is self:
            window_caption(self, self.colors)

    def switch(self, english):
        if english == self.english:
            return
        self.english = english
        if not self.testing:
            try:
                LANGUAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
                LANGUAGE_PATH.write_text("EN" if english else "RU", encoding="ascii")
            except OSError:
                pass
        query, selection = self.search.get(), self.box.current()
        for child in self.winfo_children():
            child.destroy()
        self.build(self.index)
        self.search.set(query)
        self.box.current(selection)
        self.refresh()

    def build(self, index):
        rail = ttk.Frame(self, padding=(self.px(14), self.px(18)), style="Rail.TFrame")
        rail.pack(side="left", fill="y")
        brand = ttk.Frame(rail, style="Brand.TFrame", padding=(self.px(10), self.px(9)))
        brand.pack(fill="x", pady=(0, self.px(14)))
        self.brand_size = self.px(28)
        self.brand_icon = tk.Canvas(brand, width=self.brand_size, height=self.brand_size,
                                    borderwidth=0, highlightthickness=0)
        self.brand_icon.pack(side="left", padx=(0, self.px(8)))
        draw_brand_icon(self.brand_icon, self.colors, self.brand_size)
        ttk.Label(brand, text="Domain Expander", style="Brand.TLabel").pack(side="left")

        self.nav = []
        for i, name in enumerate(PAGES):
            if i in (0, 5):
                if i == 5:
                    divider = ttk.Frame(rail, style="Divider.TFrame", height=1)
                    divider.pack(fill="x", pady=(self.px(10), self.px(8)))
                group = "Рабочая таблица" if i == 0 else "Инструменты"
                ttk.Label(rail, text=tr(self, group).upper(), style="Group.TLabel").pack(
                    anchor="w", padx=self.px(3), pady=(0, self.px(5)),
                )
            button = ttk.Button(rail, text=tr(self, name), command=lambda n=i: self.page(n))
            button.pack(fill="x", pady=(0, self.px(3)))
            self.nav.append(button)

        settings = ttk.Frame(rail, style="Rail.TFrame")
        settings.pack(side="bottom", fill="x", before=brand)
        ttk.Frame(settings, style="Divider.TFrame", height=1).pack(fill="x", pady=(0, self.px(10)))
        ttk.Checkbutton(settings, style="Rail.TCheckbutton", text=tr(self, "Тёмная тема"),
                        variable=self.dark, command=self.theme).pack(anchor="w", padx=self.px(5))
        languages = ttk.Frame(settings, style="Rail.TFrame")
        languages.pack(fill="x", pady=(self.px(8), 0))
        for code in ("RU", "EN"):
            style = "SelectedLanguage.TButton" if self.english == (code == "EN") else "Language.TButton"
            ttk.Button(languages, text=code, width=5, style=style,
                       command=lambda c=code: self.switch(c == "EN")).pack(side="left", padx=2)

        compact = None

        def fit_sidebar(event):
            nonlocal compact
            needs_compact = event.height < self.px(505)
            if needs_compact == compact:
                return
            compact = needs_compact
            rail.configure(padding=(self.px(14), self.px(8 if compact else 18)))
            brand.pack_configure(pady=(0, self.px(7 if compact else 14)))
            divider.pack_configure(pady=(self.px(5), self.px(4)) if compact else (self.px(10), self.px(8)))
            languages.pack_configure(pady=(self.px(4 if compact else 8), 0))

        rail.bind("<Configure>", fit_sidebar)
        body = ttk.Frame(self, padding=(self.px(26), self.px(20)))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(6, weight=1)
        top = ttk.Frame(body)
        top.grid(row=0, column=0, sticky="ew")
        self.title_label = ttk.Label(top, style="Title.TLabel")
        self.title_label.pack(side="left")
        self.export_button = ttk.Button(top, text=tr(self, "Экспорт CSV"), command=self.export)
        self.load_button = ttk.Button(top, text=tr(self, "Добавить CSV"), command=self.load)
        self.undo_button = ttk.Button(top, text=tr(self, "Отменить"), command=self.undo)
        self.page_note = ttk.Label(body, style="Muted.TLabel")
        self.page_note.grid(row=1, column=0, sticky="w", pady=(2, self.px(16)))
        body.bind("<Configure>", lambda event: self.page_note.configure(wraplength=max(1, event.width - self.px(52))))

        cards = self.metrics = ttk.Frame(body)
        cards.grid(row=2, column=0, sticky="ew", pady=(0, self.px(16)))
        self.cards = []
        for i, (label, role) in enumerate(zip(
            ("Записи", "Точные дубли", "Конфликты", "Ошибки"), ("Total", "Copies", "Pending", "Invalid")
        )):
            cards.columnconfigure(i, weight=1, uniform="metric")
            card = ttk.Frame(cards, style="Metric.TFrame", padding=(self.px(14), self.px(9)))
            card.grid(row=0, column=i, sticky="nsew", padx=(0, self.px(8) if i < 3 else 0))
            value = ttk.Label(card, style=role + ".TLabel")
            value.pack(anchor="w")
            ttk.Label(card, text=tr(self, label), style="MetricName.TLabel").pack(anchor="w")
            self.cards.append(value)

        self.rule_tabs = ttk.Frame(body)
        self.rule_tabs.grid(row=3, column=0, sticky="ew", pady=(0, self.px(12)))
        self.local_tab = ttk.Button(self.rule_tabs, text=tr(self, "Локальные правила"),
                                    command=lambda: self.show_rules_tab(False))
        self.local_tab.pack(side="left", padx=(0, self.px(6)))
        group_count = len(self.apple_catalog.groups) if self.apple_catalog else 0
        self.apple_tab = ttk.Button(self.rule_tabs, text=tr(self, "Каталог Apple ({})", group_count),
                                    command=lambda: self.show_rules_tab(True))
        self.apple_tab.pack(side="left")

        self.bar = ttk.Frame(body)
        self.bar.grid(row=4, column=0, sticky="ew", pady=(0, self.px(9)))
        ttk.Label(self.bar, style="Muted.TLabel", text=tr(self, "Поиск")).pack(side="left")
        self.search_entry = ttk.Entry(self.bar, textvariable=self.search, width=19)
        self.search_entry.pack(side="left", padx=(self.px(8), self.px(12)))
        self.search_entry.bind("<KeyRelease>", lambda event: self.refresh())
        self.search_entry.bind("<Escape>", self.clear_search)
        self.box = ThemedCombobox(self.bar, self, state="readonly", textvariable=self.filter, width=15,
                                values=tuple(tr(self, key) for key in ("Все", "Только в одном", "В нескольких", "Некорректные")))
        self.box.bind("<<ComboboxSelected>>", lambda event: self.refresh())
        self.edit_box = ttk.Checkbutton(self.bar, text=tr(self, "Разрешить редактирование"),
                                        variable=self.editable, command=self.refresh)
        self.actions = ttk.Frame(body)
        self.actions.grid(row=5, column=0, sticky="ew", pady=(0, self.px(9)))

        region = ttk.Frame(body)
        region.grid(row=6, column=0, sticky="nsew")
        self.table = ttk.Frame(region, style="Surface.TFrame")
        self.table.columnconfigure(0, weight=1)
        self.table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self.table, show="headings", padding=(4, 0))
        self.tree.grid(row=0, column=0, sticky="nsew")
        xscroll = ttk.Scrollbar(self.table, orient="horizontal", command=self.tree.xview)
        xscroll.grid(row=1, column=0, sticky="ew")
        yscroll = ttk.Scrollbar(self.table, orient="vertical", command=self.tree.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(xscrollcommand=lambda first, last: self.set_scroll(xscroll, first, last),
                            yscrollcommand=lambda first, last: self.set_scroll(yscroll, first, last))
        self.tree.bind("<Double-1>", self.open_selected)
        self.tree.bind("<Return>", self.open_selected)
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.update_actions())

        self.empty = ttk.Frame(region, style="Well.TFrame", padding=self.px(16))
        center = ttk.Frame(self.empty, style="Surface.TFrame")
        center.place(relx=.5, rely=.5, anchor="center")
        self.icon_size = self.px(64)
        self.empty_icon = tk.Canvas(center, width=self.icon_size, height=self.icon_size,
                                    borderwidth=0, highlightthickness=0)
        self.empty_icon.pack(pady=(0, self.px(12)))
        self.empty_title = ttk.Label(center, style="EmptyTitle.TLabel")
        self.empty_title.pack()
        self.empty_note = ttk.Label(center, style="EmptyNote.TLabel", justify="center")
        self.empty_note.pack(pady=(self.px(6), self.px(18)))
        self.empty_button = ttk.Button(center, style="SurfaceAccent.TButton")
        self.empty_button.pack()
        self.status = ttk.Label(body, style="Footer.TLabel")
        self.status.grid(row=7, column=0, sticky="w", pady=(self.px(12), 0))
        self.table_headers = None
        self.paint_table()
        self.page(index)

    @staticmethod
    def set_scroll(scroll, first, last):
        scroll.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            scroll.grid_remove()
        else:
            scroll.grid()

    def clear_search(self, event=None):
        self.search.set("")
        self.refresh()

    def close_session(self):
        if not self.rows or messagebox.askyesno(tr(self, "Завершить сеанс"), tr(self, "Закрыть таблицу без дополнительного экспорта?")):
            self.destroy()

    def theme(self):
        self.colors = MOCHA if self.dark.get() else LATTE
        apply_styles(self)
        if hasattr(self, "tree"):
            draw_brand_icon(self.brand_icon, self.colors, self.brand_size)
            self.paint_table()
            window_caption(self, self.colors)

    def paint_table(self):
        self.tree.tag_configure("alternate", background=self.colors.stripe)
        draw_import_icon(self.empty_icon, self.colors, self.icon_size)

    def page(self, index):
        self.index = index
        self.title_label.configure(text=tr(self, PAGES[index]))
        self.search.set("")
        self.box.current(0)
        self.box.pack_forget()
        self.edit_box.pack_forget()
        if 1 <= index <= 4:
            self.box.pack(side="left")
            self.edit_box.pack(side="right")
        for i, button in enumerate(self.nav):
            button.configure(style="Current.TButton" if i == index else "Nav.TButton")
        self.refresh()

    def show_rules_tab(self, show_catalog):
        if self.catalog_view != show_catalog:
            self.catalog_view = show_catalog
            self.search.set("")
            self.refresh()

    def log(self, event):
        self.events.append((datetime.now().strftime("%H:%M:%S"), event))

    def change(self, event, rows, files=None, accepted=None):
        self.history = self.history[-19:] + [(self.rows, self.files, self.accepted)]
        self.rows = rows
        if files is not None:
            self.files = files
        self.accepted = accepted if accepted is not None else set()
        self.log(event)
        self.refresh()

    def undo(self):
        if self.history:
            self.rows, self.files, self.accepted = self.history.pop()
            self.log(event_text('Отменено изменение записей'))
            self.refresh()

    def refresh(self):
        if getattr(self, "_analyzed_rows", None) is not self.rows:
            self.analysis = Analysis(self.rows)
            self._analyzed_rows = self.rows
            self.apple_groups = (
                list(suggestions(self.apple_catalog, self.rows, self.files, include_complete=True))
                if self.apple_catalog else []
            )
            self.apple_suggestions = [match for match in self.apple_groups if match.copies]
        a = self.analysis
        pending = a.conflicts - self.accepted
        for card, count in zip(self.cards, (len(self.rows), len(a.extra), len(pending), len(a.invalid))):
            card.configure(text=f"{count:,}".replace(",", " ") if not self.english else f"{count:,}")
        for widget in self.actions.winfo_children():
            widget.destroy()
        self.selection_actions = []

        def action(label, command, minimum=0, maximum=None):
            button = ttk.Button(self.actions, text=label, command=command)
            button.pack(side="left", padx=(0, self.px(5)))
            if minimum:
                self.selection_actions.append((button, minimum, maximum))

        i = self.index
        info = ""
        if i == 0:
            action(tr(self, 'Исключить выбранные'), self.exclude, 1)
            action(tr(self, 'Сравнить'), lambda: self.page(1))
            action(tr(self, 'Расширить домены…'), self.expand)
            action(tr(self, "Каталог Apple ({})", len(self.apple_suggestions)), self.review_apple)
            info = tr(self, "Изменения применяются к рабочей таблице.")
            headers = (tr(self, 'Источник'), tr(self, 'Формат'), tr(self, 'Строк при загрузке'), tr(self, 'Доменов'))
            data = [(src, (src, fmt, n, d)) for src, (_, _, fmt, n, d) in self.files.items()]
        elif i == 5:
            action(tr(self, 'Создать правило'), lambda: self.rule(new=True))
            action(tr(self, 'Расширить…'), self.expand)
            action(tr(self, 'Сохранить TXT'), self.domains_txt)
            action(tr(self, 'Копировать'), self.copy_domains)
            if self.files:
                action(tr(self, "Каталог Apple ({})", len(self.apple_suggestions)), self.review_apple)
            headers = (tr(self, 'Адрес'), tr(self, 'Записей'), tr(self, 'Группы'))
            groups = map_origin_to_rules(self.rules)
            counts = Counter(r.origin for r in self.rows if r.origin)
            data = [(k, (k, v, ", ".join(groups.get(k, [])))) for k, v in sorted(counts.items())]
        elif i == 6 and self.catalog_view:
            action(tr(self, "Открыть группу"), self.open_selected, 1, 1)
            headers = (tr(self, "Группа"), tr(self, "В CSV"), tr(self, "Новых строк"), tr(self, "Адреса"))
            data = [
                (match, (
                    (match.sources or match.group)[0].removeprefix("https://"),
                    len(match.sources), len(match.copies), ", ".join(match.group),
                ))
                for match in sorted(self.apple_groups, key=lambda match: (not match.sources, match.group[0]))
            ]
            info = tr(self, "Новые строки рассчитаны по загруженным CSV.")
        elif i == 6:
            for label, fn in [(tr(self, 'Добавить'), lambda: self.rule(new=True)), (tr(self, 'Изменить'), self.rule),
                              (tr(self, 'Вкл / выкл'), self.toggle), (tr(self, 'Удалить'), self.drop_rule),
                              (tr(self, 'Сбросить'), self.reset_rules), (tr(self, 'Расширить…'), self.expand)]:
                needs_rule = fn in (self.rule, self.toggle, self.drop_rule)
                action(label, fn, 1 if needs_rule else 0, 1 if needs_rule else None)
            headers = (tr(self, 'Активно'), tr(self, 'Группа'), tr(self, 'Адреса'))
            data = [(r, (tr(self, 'Да') if r.enabled else tr(self, 'Нет'), r.name, ", ".join(r.domains))) for r in self.rules]
            info = tr(self, 'Правила сохраняются отдельно. Отмена действует только на изменения рабочей таблицы.')
        elif i == 7:
            headers = (tr(self, 'Время'), tr(self, 'Операция'))
            data = [(None, (time, tr(self, event[0], *event[1]) if isinstance(event, tuple) else event))
                    for time, event in reversed(self.events)]
            info = tr(self, 'Журнал текущего сеанса. На диск не записывается.')
        else:
            action(tr(self, 'Открыть'), self.open_selected, 1, 1)
            if i == 4:
                action(tr(self, 'Оставить выбранную'), self.resolve, 1, 1)
                action(tr(self, 'Оставить все варианты'), self.keep, 1, 1)
                info = tr(self, 'Выберите одну строку. Чтобы отложить решение, оставьте группу без изменений.')
            elif i == 3:
                action(tr(self, 'Удалить точные дубли'), self.dedup)
                info = tr(self, 'Совпадают сайт, логин и пароль. Автоматически удаляются только полные копии.')
            else:
                action(tr(self, 'Расширить…'), self.expand)
            if self.editable.get():
                action(tr(self, 'Добавить'), lambda: self.editor(None))
                action(tr(self, 'Удалить'), self.delete, 1)
            headers = (tr(self, 'Сайт'), tr(self, 'Логин'), tr(self, 'Источник'), tr(self, 'В файлах'), tr(self, 'Статус'))
            data = []
            filter_index = max(0, self.box.current())
            for r in self.rows:
                if i == 3 and r not in a.duplicates or i == 4 and r.account not in pending:
                    continue
                sources = a.sources[r.key]
                if not (True, len(sources) == 1, len(sources) > 1, r in a.invalid)[filter_index]:
                    continue
                state = (tr(self, 'Ошибка') if r in a.invalid else tr(self, 'Конфликт') if r.account in pending else
                         tr(self, 'Копия') if r in a.extra else tr(self, 'Совпадение') if r in a.duplicates else tr(self, 'Готово'))
                data.append((r, (r.origin or tr(self, 'Другой URL'), r.data["username"], self.source_label(r.source),
                                 sum(bool(source) for source in sources) or "—", state)))
            data.sort(key=lambda item: item[0].account)
        tree = self.tree
        previous = {obj if isinstance(obj, str) else id(obj) for obj in self.selected()} \
            if getattr(self, "table_page", None) == i else set()
        self.table_page = i
        tree.delete(*tree.get_children())
        widths, wide_columns, numeric = {
            0: ((275, 95, 119, 90), (0,), (2, 3)),
            5: ((265, 85, 235), (0, 2), (1,)),
            6: ((90, 160, 340), (2,), ()),
            7: ((110, 475), (1,), ()),
        }.get(i, ((164, 112, 134, 98, 102), (0, 1, 2, 4), (3,)))
        if i == 6 and self.catalog_view:
            widths, wide_columns, numeric = (155, 67, 109, 255), (3,), (1, 2)
        if getattr(self, "table_headers", None) != headers:
            self.table_headers = headers
            # Keep stable IDs independent of translated labels and of duplicate labels.
            columns = tuple(f"col{n}" for n in range(len(headers)))
            tree.configure(columns=columns)
            self.sort_column, self.sort_reverse = None, False
            for n, (col, title, width) in enumerate(zip(columns, headers, widths)):
                anchor = "e" if n in numeric else "w"
                tree.heading(col, text=title, anchor=anchor, command=lambda c=col: self.sort(c))
                tree.column(col, width=self.px(width), minwidth=self.px(width),
                            anchor=anchor, stretch=n in wide_columns)
            tree.xview_moveto(0)
            tree.yview_moveto(0)
        self.items = {}
        query = self.search.get().strip().casefold()
        for obj, values in data:
            if query not in " ".join(map(str, values)).casefold():
                continue
            item = tree.insert("", "end", values=values)
            self.items[item] = obj
        tree.selection_set(*(item for item, obj in self.items.items() if obj is not None and (obj if isinstance(obj, str) else id(obj)) in previous))
        self.apply_sort()
        self.update_actions()
        self.update_layout(bool(data), info)

    def update_actions(self):
        count = len(self.tree.selection())
        for button, minimum, maximum in getattr(self, "selection_actions", ()):
            enabled = count >= minimum and (maximum is None or count <= maximum)
            button.state(["!disabled" if enabled else "disabled"])

    def update_layout(self, has_data, info):
        i = self.index
        start = i == 0 and not self.files and not self.rows
        if i == 6:
            self.rule_tabs.grid()
            self.apple_tab.configure(style="Accent.TButton" if self.catalog_view else "TButton")
            self.local_tab.configure(style="TButton" if self.catalog_view else "Accent.TButton")
        else:
            self.rule_tabs.grid_remove()
        note = ("Группы общего входа из Apple Password Manager Resources."
                if i == 6 and self.catalog_view else PAGE_NOTES[i])
        self.page_note.configure(text=tr(self, note))
        if start:
            self.page_note.grid_remove()
        else:
            self.page_note.grid()
        for button in (self.export_button, self.load_button, self.undo_button):
            button.pack_forget()
        if not start or self.history:
            self.export_button.configure(style="Accent.TButton")
            self.export_button.pack(side="right")
            self.export_button.state(["!disabled" if self.rows else "disabled"])
        if not start:
            self.load_button.pack(side="right", padx=(0, self.px(8)))
        if self.history:
            self.undo_button.pack(side="right", padx=(0, self.px(8)))

        if self.rows and 0 <= i <= 5:
            self.metrics.grid()
        else:
            self.metrics.grid_remove()
        if has_data or self.search.get() or i == 2 or 1 <= i <= 4 and self.rows:
            self.bar.grid()
        else:
            self.bar.grid_remove()
        if self.actions.winfo_children() and (has_data or i == 6 or i == 2 and self.editable.get() or 1 <= i <= 4 and self.rows):
            self.actions.grid()
        else:
            self.actions.grid_remove()

        if self.items:
            self.empty.place_forget()
            self.table.place(relwidth=1, relheight=1)
        else:
            self.table.place_forget()
            self.empty.place(relwidth=1, relheight=1)
            self.empty_icon.pack_forget()
            self.empty_note.pack_forget()
            self.empty_button.pack_forget()
            if start:
                self.empty_icon.pack(before=self.empty_title, pady=(0, self.px(16)))
                self.empty_title.configure(text=tr(self, EMPTY_TITLES[0]))
                self.empty_note.configure(text=tr(self, "Выберите один или несколько CSV с паролями."))
                self.empty_note.pack(pady=(self.px(8), self.px(20)))
                self.empty_button.configure(text=tr(self, "Добавить CSV"), command=self.load)
                self.empty_button.pack()
            elif self.search.get().strip():
                self.empty_title.configure(text=tr(self, "Ничего не найдено"))
                self.empty_button.configure(text=tr(self, "Очистить поиск"), command=self.clear_search)
                self.empty_button.pack(pady=(self.px(14), 0))
            elif 1 <= i <= 4 and self.box.current() > 0:
                self.empty_title.configure(text=tr(self, "По этому фильтру записей нет"))
            elif i == 0:
                self.empty_title.configure(text=tr(self, "Файлов в таблице нет"))
            elif i == 6 and self.catalog_view:
                self.empty_title.configure(text=tr(self, "Каталог Apple недоступен"))
            else:
                self.empty_title.configure(text=tr(self, EMPTY_TITLES[i]))
        footer = tr(self, "Исходные файлы сохраняются. Обработка выполняется на этом компьютере.") if start else (
            tr(self, "Показано {}    {}", len(self.items), info).rstrip()
        )
        self.status.configure(text=footer, wraplength=max(self.px(520), self.winfo_width() - self.px(250)))

    def sort(self, col):
        self.sort_reverse = not self.sort_reverse if self.sort_column == col else False
        previous = self.sort_column
        self.sort_column = col
        if previous:
            n = self.tree["columns"].index(previous)
            self.tree.heading(previous, text=self.table_headers[n])
        n = self.tree["columns"].index(col)
        arrow = "↓" if self.sort_reverse else "↑"
        self.tree.heading(col, text=f"{self.table_headers[n]}  {arrow}")
        self.apply_sort()

    def apply_sort(self):
        col = self.sort_column

        def key(item):
            value = self.tree.set(item, col)
            if value.isdecimal() and len(value) < 20:
                return 0, int(value)
            return 1, value.casefold()

        items = self.tree.get_children()
        if col:
            items = sorted(items, key=key, reverse=self.sort_reverse)
        for n, item in enumerate(items):
            if col:
                self.tree.move(item, "", n)
            self.tree.item(item, tags=("alternate",) if n % 2 else ())

    def selected(self):
        return [self.items[k] for k in self.tree.selection() if k in getattr(self, "items", {})]

    def one(self):
        if len(self.selected()) == 1:
            return self.selected()[0]
        messagebox.showinfo(tr(self, 'Выбор'), tr(self, 'Выберите одну строку.'))

    def load(self):
        files, rows = self.files.copy(), self.rows.copy()
        for name in filedialog.askopenfilenames(filetypes=[("CSV", "*.csv")]):
            path = Path(name).resolve()
            if any(path == f[0] for f in files.values()):
                continue
            src = f"{len(files)+1} · {path.name}"
            while src in files:
                src = "+" + src
            try:
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    fmt, batch = read_table(stream, src)
            except (OSError, ValueError, csv.Error):
                messagebox.showerror(tr(self, 'Импорт'), tr(self, '{}\nПроверьте UTF-8, заголовки и количество полей.', src))
                continue
            kind = "login" if "login" in map(str.lower, fmt.labels) else "username"
            files[src] = path, fmt, kind, len(batch), len({r.origin for r in batch if r.origin})
            rows.extend(batch)
        if files != self.files:
            self.change(event_text('Добавлено файлов {}, записей {}', len(files) - len(self.files), len(rows) - len(self.rows)), rows, files)
            self.log(event_text('Точных дублей {}, конфликтов {}', len(self.analysis.extra), len(self.analysis.conflicts)))
            self.page(0)

    def exclude(self):
        gone = set(self.selected())
        if gone:
            self.change(event_text('Исключено файлов {}', len(gone)), [r for r in self.rows if r.source not in gone],
                        {k:v for k,v in self.files.items() if k not in gone})

    def dedup(self):
        extra = self.analysis.extra
        if not extra:
            messagebox.showinfo(tr(self, 'Дубликаты'), tr(self, 'Полных копий нет. Проверьте различия вручную.'))
        elif messagebox.askyesno(tr(self, 'Все файлы'), tr(self, 'Удалить полные копии во всей таблице ({})?', len(extra))):
            self.change(event_text('Удалено копий {}', len(extra)), [r for r in self.rows if r not in extra], accepted=self.accepted)

    def resolve(self):
        row = self.one()
        if row:
            rows = [r for r in self.rows if r is row or r.account != row.account]
            n = len(self.rows)-len(rows)
            if messagebox.askyesno(tr(self, 'Конфликт'), tr(self, 'Удалить остальные записи аккаунта ({}), включая их заметки?', n)):
                self.change(event_text('Выбран один вариант, удалено {}', n), rows, accepted=self.accepted)

    def keep(self):
        row = self.one()
        if row:
            self.change(event_text('Сохранены все варианты аккаунта'), self.rows, accepted=self.accepted | {row.account})

    def delete(self):
        gone = set(self.selected())
        if self.editable.get() and gone and messagebox.askyesno(tr(self, 'Удаление'), tr(self, 'Удалить записей {}?', len(gone))):
            self.change(event_text('Удалено записей {}', len(gone)), [r for r in self.rows if r not in gone])

    def open_selected(self, event=None):
        if event and event.num == 1 and self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.index == 6:
            if self.catalog_view:
                group = self.one()
                if group:
                    self.review_apple(group)
            else:
                self.rule()
        elif 1 <= self.index <= 4:
            row = self.one()
            if row:
                self.editor(row)

    def dialog(self, title):
        win = tk.Toplevel(self)
        win.title(title)
        win.transient(self)
        win.configure(background=self.colors.background)
        def on_map(event):
            if event.widget is win:
                place_dialog(win, self)
                window_caption(win, self.colors)
        win.bind("<Map>", on_map)
        win.grab_set()
        win.bind("<Escape>", lambda e: win.destroy())
        frame = ttk.Frame(win, padding=18)
        frame.pack(fill="both", expand=True)
        return win, frame

    def source_label(self, source):
        return source or tr(self, "Вручную")

    def editor(self, row):
        edit = self.editable.get()
        win, frame = self.dialog(tr(self, 'Изменить запись') if edit else tr(self, 'Просмотр записи'))
        data = row.data if row else dict.fromkeys(DEFAULT_HEADERS, "")
        if row:
            sources = sorted(self.source_label(src) for src in self.analysis.sources[row.key])
            ttk.Label(frame, text=tr(self, "Совпадения в источниках") + "\n" + ", ".join(sources),
                      style="Muted.TLabel", wraplength=self.px(476)).pack(anchor="w", pady=(0, self.px(12)))
        fields = {}
        for k, label in zip(DEFAULT_HEADERS, (tr(self, 'Название'), "URL", tr(self, 'Логин'), tr(self, 'Пароль'), tr(self, 'Заметка'))):
            ttk.Label(frame, text=label).pack(anchor="w")
            if k == "note":
                w = tk.Text(frame, width=55, height=4, wrap="word", font=self.fonts["body"],
                            relief="flat", borderwidth=0, padx=8, pady=6, highlightthickness=1,
                            highlightbackground=self.colors.border, highlightcolor=self.colors.accent)
                w.insert("1.0", data[k])
            else:
                w = ttk.Entry(frame, width=54, show="•" if k == "password" else "")
                w.insert(0, data[k])
            fields[k] = w
            w.pack(fill="x", pady=(2, 8))
            if not edit:
                w.config(state="disabled" if k == "note" else "readonly")
        reveal = tk.BooleanVar()
        ttk.Checkbutton(frame, text=tr(self, 'Показать пароль'), variable=reveal,
                        command=lambda: fields["password"].config(show="" if reveal.get() else "•")).pack(anchor="w")

        def save():
            values = {k: w.get("1.0", "end-1c") if k == "note" else w.get() for k,w in fields.items()}
            updated = Row(row.source if row else "", data | values, generated=row.generated if row else False)
            if not updated.valid:
                messagebox.showwarning(tr(self, 'Проверка'), tr(self, 'Проверьте URL и наличие пароля.'), parent=win)
                return
            rows = [updated if r is row else r for r in self.rows] if row else self.rows + [updated]
            win.destroy()
            self.change(event_text('Запись изменена') if row else event_text('Добавлена запись'), rows)
        if edit:
            self.dialog_actions(frame, win, tr(self, "Сохранить"), save)
            fields["name"].focus_set()
        else:
            self.dialog_actions(frame, win, tr(self, "Закрыть"), win.destroy, cancel=False)

    def dialog_actions(self, frame, window, text, command, *, cancel=True):
        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(self.px(16), 0))
        ttk.Button(actions, text=text, style="Accent.TButton", command=command).pack(side="right")
        if cancel:
            ttk.Button(actions, text=tr(self, "Отмена"), command=window.destroy).pack(
                side="right", padx=(0, self.px(8)),
            )

    def review_apple(self, group=None):
        title = tr(self, "Каталог Apple")
        if self.apple_catalog is None:
            messagebox.showwarning(title, tr(self, "Не удалось открыть встроенный каталог."))
            return
        results = [group] if group is not None else self.apple_suggestions
        if not results:
            messagebox.showinfo(title, tr(self, "В загруженных файлах нет записей, которые можно дополнить по каталогу."))
            return

        win, frame = self.dialog(title)
        source = tr(self, "Источник")
        ttk.Label(frame, text=f"{source} · Apple Password Manager Resources ({self.apple_catalog.revision[:8]})",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, self.px(8)))
        if group is None:
            prompt = "Выберите группу и проверьте адреса перед добавлением."
        elif group.copies:
            prompt = "Проверьте адреса перед добавлением."
        else:
            prompt = "Адреса общего входа для этой группы."
        ttk.Label(frame, text=tr(self, prompt),
                  wraplength=self.px(600)).pack(anchor="w", pady=(0, self.px(12)))
        panes = ttk.Frame(frame)
        panes.pack(fill="both", expand=True)
        panes.columnconfigure((0, 1), weight=1)
        panes.rowconfigure(0, weight=1)
        available_height = self.winfo_height() - self.px(235)
        row_height = int(self.style.lookup("Treeview", "rowheight"))
        visible_rows = max(3, min(7, available_height // row_height))

        def table(pane, columns, widths):
            pane.columnconfigure(0, weight=1)
            pane.rowconfigure(0, weight=1)
            ids = tuple(f"col{n}" for n in range(len(columns)))
            tree = ttk.Treeview(pane, columns=ids, show="headings", selectmode="browse", height=visible_rows)
            for n, (col, label, width) in enumerate(zip(ids, columns, widths)):
                anchor = "w" if n == 0 else "center"
                tree.heading(col, text=label, anchor=anchor)
                tree.column(col, width=width, minwidth=width, stretch=n == 0, anchor=anchor)
            tree.grid(row=0, column=0, sticky="nsew")
            vbar = ttk.Scrollbar(pane, orient="vertical", command=tree.yview)
            vbar.grid(row=0, column=1, sticky="ns")
            hbar = ttk.Scrollbar(pane, orient="horizontal", command=tree.xview)
            hbar.grid(row=1, column=0, sticky="ew")
            tree.configure(yscrollcommand=lambda first, last: self.set_scroll(vbar, first, last),
                           xscrollcommand=lambda first, last: self.set_scroll(hbar, first, last))
            return tree

        left, right = ttk.Frame(panes), ttk.Frame(panes)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, self.px(12)))
        right.grid(row=0, column=1, sticky="nsew")
        groups = table(left, (tr(self, "Группа" if group else "Адрес из CSV"), tr(self, "Новых")),
                       (self.px(173), self.px(62)))
        longest = max(self.fonts["body"].measure(origin)
                      for match in results for origin in match.group)
        origin_width = max(self.px(205), longest + self.px(16))
        addresses = table(right, (tr(self, "Адрес"), tr(self, "В CSV"), tr(self, "Новых")),
                          (origin_width, self.px(58), self.px(62)))
        for index, result in enumerate(results):
            groups.insert("", "end", iid=str(index),
                          values=((result.sources or result.group)[0].removeprefix("https://"), len(result.copies)))
        details = ttk.Label(frame, style="Muted.TLabel", wraplength=self.px(600))
        details.pack(anchor="w", pady=(self.px(9), 0))

        def update_preview(event=None):
            selected = groups.selection()
            addresses.delete(*addresses.get_children())
            if not selected:
                details.configure(text="")
                return
            result = results[int(selected[0])]
            counts = Counter(row.origin for row in result.copies)
            ordered = sorted(result.group, key=lambda origin: (origin not in result.sources, origin))
            for origin in ordered:
                matched = tr(self, "Да") if origin in result.sources else "—"
                addresses.insert("", "end", values=(origin, matched, counts.get(origin) or "—"))
            addresses.yview_moveto(0)
            summary = tr(self, "Новых строк: {} · целевых адресов: {}", len(result.copies), len(counts))
            if result.conflicts:
                summary += "\n" + tr(self, "Конфликты в затронутых аккаунтах: {}", result.conflicts)
            details.configure(text=summary)

        def apply():
            selected = groups.selection()
            if not selected:
                return
            result = results[int(selected[0])]
            if not result.copies:
                return
            targets = len({row.origin for row in result.copies})
            question = tr(self, "Добавить записей: {}. Целевых адресов: {}. Продолжить?",
                          len(result.copies), targets)
            if messagebox.askyesno(title, question, parent=win):
                win.destroy()
                self.change(event_text("Добавлено из каталога Apple: {}", len(result.copies)),
                            self.rows + list(result.copies))

        groups.bind("<<TreeviewSelect>>", update_preview)
        groups.selection_set("0")
        groups.focus("0")
        groups.focus_set()
        update_preview()
        if group and not group.copies:
            self.dialog_actions(frame, win, tr(self, "Закрыть"), win.destroy, cancel=False)
        else:
            self.dialog_actions(frame, win, tr(self, "Добавить в таблицу"), apply)

    def expand(self):
        new = list(additions(self.rows, self.rules))
        if not new:
            messagebox.showinfo(tr(self, 'Домены'), tr(self, 'По активным правилам добавлять нечего.'))
            return
        win, frame = self.dialog(tr(self, 'Проверка доменов'))
        ttk.Label(frame, text=tr(self, 'Будет добавлено записей {}. Проверьте каждый адрес.\nПересекающиеся группы объединяются. Продолжайте только для доверенных сайтов.', len(new))).pack()
        listing = tk.Text(frame, width=72, height=16)
        listing.pack(pady=10)
        for domain, n in sorted(Counter(r.origin for r in new).items()):
            listing.insert("end", f"{n:6}    {domain}\n")
        listing.config(state="disabled")

        def apply():
            win.destroy()
            self.change(event_text('Добавлено по правилам {}', len(new)), self.rows + new)
        self.dialog_actions(frame, win, tr(self, "Добавить в таблицу"), apply)

    def save_rules(self):
        try:
            save_rules(LOCAL_RULES_PATH, self.rules)
        except OSError:
            messagebox.showwarning(tr(self, 'Правила'), tr(self, 'Изменения правил доступны только в этом сеансе.'))
            self.refresh()
            return
        self.log(event_text('Обновлены правила'))
        self.refresh()

    def rule(self, new=False):
        old = None if new else self.one()
        if not new and not old:
            return
        dlg = RuleDialog(self, tr(self, 'Группа доменов'), old, self.selected() if self.index == 5 else [])
        if dlg.result:
            if old:
                self.rules[self.rules.index(old)] = dlg.result
            else:
                self.rules.append(dlg.result)
            self.save_rules()

    def toggle(self):
        rule = self.one()
        if rule:
            rule.enabled = not rule.enabled
            self.save_rules()

    def drop_rule(self):
        rule = self.one()
        if rule and messagebox.askyesno(tr(self, 'Правила'), tr(self, 'Удалить группу?')):
            self.rules.remove(rule)
            self.save_rules()

    def reset_rules(self):
        if messagebox.askyesno(tr(self, 'Правила'), tr(self, 'Заменить локальные правила стандартными?')):
            self.rules = load_rules(DEFAULT_RULES_PATH)
            self.save_rules()

    def domain_list(self):
        return "\n".join(sorted(self.selected() or self.items.values()))

    def copy_domains(self):
        if self.items:
            self.clipboard_clear()
            self.clipboard_append(self.domain_list())

    def domains_txt(self):
        if self.items:
            self.output(".txt", lambda stream: stream.write(self.domain_list()+"\n"))

    def output(self, suffix, write):
        name = filedialog.asksaveasfilename(defaultextension=suffix, confirmoverwrite=False,
                                            filetypes=[(suffix.upper(), "*"+suffix)])
        if not name:
            return False
        path = Path(name)
        if path.suffix.lower() != suffix:
            messagebox.showerror(tr(self, 'Экспорт'), tr(self, 'Выберите файл с расширением {}.', suffix))
            return False
        try:
            with path.open("x", encoding="utf-8", newline="") as stream:
                try:
                    write(stream)
                    stream.flush()
                except Exception:
                    stream.close()
                    path.unlink(missing_ok=True)
                    raise
        except (OSError, ValueError, csv.Error):
            messagebox.showerror(tr(self, 'Экспорт'), tr(self, 'Не удалось создать файл. Укажите новое имя и проверьте доступ.'))
            return False
        self.log(event_text('Сохранён файл {}', suffix))
        self.refresh()
        messagebox.showinfo(tr(self, 'Экспорт'), tr(self, 'Файл сохранён.'))
        return True

    def export(self):
        if not self.rows:
            messagebox.showinfo(tr(self, 'Экспорт'), tr(self, 'Добавьте записи.'))
            return
        win, frame = self.dialog(tr(self, 'Экспорт CSV'))
        formats = {tr(self, 'Общий CSV — все столбцы'): master(self.rows)}
        formats.update({tr(self, 'Как в ')+src: f[1] for src,f in self.files.items()})
        ttk.Label(frame, text=tr(self, "Формат файла"), style="Muted.TLabel").pack(anchor="w")
        choice = ThemedCombobox(frame, self, values=list(formats), state="readonly", width=56)
        choice.current(0)
        choice.pack(fill="x", pady=(4, self.px(14)))
        a = self.analysis
        ttk.Label(frame, text=tr(self, "Будет сохранено записей: {}", len(self.rows)),
                  font=self.fonts["button"]).pack(anchor="w")
        summary = tr(self, "Ошибки {}   Дубли {}   Конфликты {}",
                     len(a.invalid), len(a.extra), len(a.conflicts - self.accepted))
        ttk.Label(frame, text=summary, style="Muted.TLabel").pack(anchor="w", pady=(4, self.px(12)))
        ttk.Frame(frame, style="Divider.TFrame", height=1).pack(fill="x")
        ttk.Label(frame, text=tr(self, "CSV содержит пароли в открытом виде."),
                  style="Muted.TLabel").pack(anchor="w", pady=(self.px(12), 0))

        def save():
            fmt = formats[choice.get()]
            loss = sum(any(k not in fmt.keys and v for k,v in r.data.items()) for r in self.rows)
            if loss and not messagebox.askyesno(tr(self, 'Потеря полей'), tr(self, 'В {} записях часть полей будет пропущена. Продолжить?', loss), parent=win):
                return
            win.destroy()
            if self.output(".csv", lambda stream: write_table(stream, self.rows, fmt)):
                self.log(event_text('Экспортировано записей {}', len(self.rows)))
                self.refresh()
        self.dialog_actions(frame, win, tr(self, "Сохранить новый файл"), save)

    def report_callback_exception(self, *args):
        messagebox.showerror(tr(self, 'Ошибка'), tr(self, 'Операция прервана. Проверьте данные и доступ к файлам.'))


if __name__ == "__main__":
    _enable_dpi_awareness()
    App().mainloop()
