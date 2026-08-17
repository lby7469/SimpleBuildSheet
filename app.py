from __future__ import annotations

import csv
import json
import os
import sys
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import colorchooser, messagebox, ttk
from typing import Callable


APP_NAME = "简配单"
APP_VERSION = "1.0.0"
ACCENT = "#2F80ED"
HEADER_BLUE = "#9CCCF3"
SIDE_BLUE = "#E3F1FC"
TEXT = "#172033"
MUTED = "#697386"
BORDER = "#B8C3D1"
BG = "#F4F7FB"
WHITE = "#FFFFFF"
COLUMN_WEIGHTS = (16, 62, 15, 20)
IMPORT_SCAN_INTERVAL_MS = 3000

DEFAULT_ROWS = [
    "CPU", "显卡", "散热", "主板", "硬盘", "内存", "电源", "机箱",
    "网卡", "机箱风扇", "配件", "装机服务费", "快递费",
]


def app_data_dir() -> Path:
    base = os.getenv("LOCALAPPDATA") or str(Path.home())
    path = Path(base) / "SimpleBuildSheet"
    path.mkdir(parents=True, exist_ok=True)
    return path


def preset_import_dir() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent
    path = base / "预设导入"
    try:
        path.mkdir(parents=True, exist_ok=True)
        return path
    except OSError:
        fallback = app_data_dir() / "预设导入"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _read_text_with_fallback(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", raw, 0, len(raw), "文件不是 UTF-8 或 GB18030 编码")


def read_preset_file(path: Path) -> list[tuple[str, str]]:
    text = _read_text_with_fallback(path)
    rows: list[list[str]] = []
    if path.suffix.casefold() == ".csv":
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel
        rows = [list(row) for row in csv.reader(text.splitlines(), dialect)]
    else:
        for line in text.splitlines():
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue
            if "\t" in clean:
                rows.append(clean.split("\t"))
            elif "|" in clean:
                rows.append(clean.split("|"))
            else:
                rows.extend([list(row) for row in csv.reader([clean])])

    cleaned: list[tuple[str, str]] = []
    header_names = {"名称", "配件名称", "name", "product", "product_name"}
    header_prices = {"价格", "price"}
    for index, row in enumerate(rows):
        if len(row) < 2:
            continue
        name, price = str(row[0]).strip(), str(row[1]).strip()
        if index == 0 and (
            name.casefold() in header_names or price.casefold() in header_prices
        ):
            continue
        if name and price:
            cleaned.append((name, price))
    return cleaned


def parse_price(value: str) -> float:
    text = value.strip().replace(",", "").replace("￥", "").replace("¥", "")
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def format_price(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def history_matches(history: dict[str, dict], query: str, limit: int = 8) -> list[dict]:
    q = query.strip().casefold()
    if not q:
        return []
    items = list(history.values())
    prefix = [item for item in items if str(item.get("name", "")).casefold().startswith(q)]
    contains = [
        item for item in items
        if q in str(item.get("name", "")).casefold() and item not in prefix
    ]
    key = lambda item: int(item.get("updated", 0))
    return sorted(prefix, key=key, reverse=True)[:limit] + sorted(
        contains, key=key, reverse=True
    )[: max(0, limit - len(prefix))]


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or app_data_dir() / "data.json"
        self.data = self._load()

    def _default(self) -> dict:
        return {
            "history": {},
            "imports": {},
            "draft": {
                "title": "电脑 DIY 配置单",
                "headers": ["配件", "配件名称", "价格", "备注"],
                "total_label": "总计",
                "total_note": "价格仅供参考",
                "total_extra": "",
                "title_color": TEXT,
                "header_colors": [TEXT] * 4,
                "row_colors": [[TEXT] * 4 for _ in DEFAULT_ROWS],
                "total_colors": [TEXT] * 4,
                "rows": [[name, "", "", ""] for name in DEFAULT_ROWS],
            },
        }

    def _load(self) -> dict:
        fallback = self._default()
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                return fallback
            fallback.update(loaded)
            if not isinstance(fallback.get("history"), dict):
                fallback["history"] = {}
            if not isinstance(fallback.get("imports"), dict):
                fallback["imports"] = {}
            if not isinstance(fallback.get("draft"), dict):
                fallback["draft"] = self._default()["draft"]
            return fallback
        except (OSError, json.JSONDecodeError):
            return fallback

    def save(self) -> None:
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.path)

    def remember(self, name: str, price: str) -> None:
        clean_name = name.strip()
        clean_price = price.strip()
        if not clean_name or not clean_price:
            return
        # Case-insensitive identity for Latin names; the newest price overwrites the old one.
        key = clean_name.casefold()
        import time
        self.data["history"][key] = {
            "name": clean_name,
            "price": clean_price,
            "updated": int(time.time() * 1000),
        }

    def forget(self, name: str) -> bool:
        key = name.strip().casefold()
        if not key or key not in self.data["history"]:
            return False
        del self.data["history"][key]
        return True


class SuggestionPopup:
    def __init__(
        self,
        root: tk.Tk,
        entry: tk.Entry,
        history_getter: Callable[[], dict[str, dict]],
        on_pick: Callable[[dict], None],
        on_delete: Callable[[dict], None],
    ) -> None:
        self.root = root
        self.entry = entry
        self.history_getter = history_getter
        self.on_pick = on_pick
        self.on_delete = on_delete
        self.items: list[dict] = []
        self.popup = tk.Toplevel(root)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.attributes("-topmost", True)
        self.listbox = tk.Listbox(
            self.popup,
            activestyle="none",
            bg=WHITE,
            fg=TEXT,
            selectbackground=ACCENT,
            selectforeground=WHITE,
            relief="solid",
            bd=1,
            highlightthickness=0,
            font=("Microsoft YaHei UI", 12),
            cursor="hand2",
        )
        self.listbox.pack(fill="both", expand=True)
        entry.bind("<KeyRelease>", self._on_key_release, add="+")
        entry.bind("<Down>", self._move_down, add="+")
        entry.bind("<Up>", self._move_up, add="+")
        entry.bind("<Return>", self._accept, add="+")
        entry.bind("<Tab>", self._accept, add="+")
        entry.bind("<Escape>", self.hide, add="+")
        entry.bind("<FocusOut>", self._delayed_hide, add="+")
        self.listbox.bind("<ButtonRelease-1>", self._click)
        self.listbox.bind("<Button-3>", self._right_click)

    def _on_key_release(self, event: tk.Event) -> None:
        if event.keysym in {"Up", "Down", "Return", "Tab", "Escape"}:
            return
        self.show()

    def show(self) -> None:
        self.items = history_matches(self.history_getter(), self.entry.get())
        if not self.items:
            self.hide()
            return
        self.listbox.delete(0, "end")
        for item in self.items:
            price = item.get("price", "")
            self.listbox.insert("end", f"  {item.get('name', '')}    ¥ {price}")
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(0)
        self.entry.update_idletasks()
        x = self.entry.winfo_rootx()
        y = self.entry.winfo_rooty() + self.entry.winfo_height()
        width = max(self.entry.winfo_width(), 360)
        height = min(230, 40 * len(self.items))
        self.popup.geometry(f"{width}x{height}+{x}+{y}")
        self.popup.deiconify()
        self.popup.lift()

    def hide(self, _event: tk.Event | None = None) -> None:
        self.popup.withdraw()

    def _delayed_hide(self, _event: tk.Event | None = None) -> None:
        self.root.after(120, self.hide)

    def _selected(self) -> int:
        selected = self.listbox.curselection()
        return selected[0] if selected else 0

    def _move_down(self, _event: tk.Event) -> str:
        if not self.popup.winfo_viewable():
            self.show()
            return "break"
        idx = min(len(self.items) - 1, self._selected() + 1)
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(idx)
        self.listbox.see(idx)
        return "break"

    def _move_up(self, _event: tk.Event) -> str:
        if not self.popup.winfo_viewable():
            self.show()
            return "break"
        idx = max(0, self._selected() - 1)
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(idx)
        self.listbox.see(idx)
        return "break"

    def _accept(self, _event: tk.Event | None = None) -> str | None:
        if not self.popup.winfo_viewable() or not self.items:
            return None
        self.on_pick(self.items[self._selected()])
        self.hide()
        return "break"

    def _click(self, _event: tk.Event) -> None:
        self._accept()
        self.entry.focus_set()

    def _right_click(self, event: tk.Event) -> str:
        if not self.items:
            return "break"
        index = self.listbox.nearest(event.y)
        if index < 0 or index >= len(self.items):
            return "break"
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(index)
        item = self.items[index]
        menu = tk.Menu(self.root, tearoff=False, font=("Microsoft YaHei UI", 10))
        menu.add_command(label="删除此预设", command=lambda: self._delete_item(item))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def _delete_item(self, item: dict) -> None:
        self.on_delete(item)
        self.show()

    def destroy(self) -> None:
        self.popup.destroy()


@dataclass
class ConfigRow:
    frame: tk.Frame
    category: tk.StringVar
    name: tk.StringVar
    price: tk.StringVar
    note: tk.StringVar
    colors: list[str]
    popup: SuggestionPopup


class BuildSheetApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.store = Store()
        self.import_dir = preset_import_dir()
        self.rows: list[ConfigRow] = []
        self.save_job: str | None = None
        self.import_job: str | None = None
        self._configure_window()
        self._build_styles()
        self._build_ui()
        self._load_draft()
        self.root.bind("<FocusIn>", lambda _event: self.scan_preset_files(), add="+")
        self.import_job = self.root.after(500, self._scheduled_import_scan)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _configure_window(self) -> None:
        self.root.title(f"{APP_NAME} {APP_VERSION}")
        self.root.geometry("1080x800")
        self.root.minsize(820, 560)
        self.root.configure(bg=BG)
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    def _build_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")

    def _build_ui(self) -> None:
        table = tk.Frame(self.root, bg=WHITE)
        table.pack(fill="both", expand=True)

        self.title_var = tk.StringVar()
        self.title_colors = [TEXT]
        self._trace(self.title_var)
        self.title_entry = tk.Entry(
            table, textvariable=self.title_var, justify="center", relief="flat",
            bg=WHITE, fg=TEXT, font=("Microsoft YaHei UI", 24, "bold"),
            insertbackground=TEXT, highlightbackground=BORDER,
            highlightcolor=ACCENT, highlightthickness=1,
        )
        self.title_entry.pack(fill="x", ipady=11)
        self._bind_cell_menu(self.title_entry, self.title_colors, 0)

        self.header_vars = [tk.StringVar() for _ in range(4)]
        self.header_colors = [TEXT] * 4
        self.header_widgets: list[tk.Entry] = []
        for var in self.header_vars:
            self._trace(var)
        header = tk.Frame(table, bg=HEADER_BLUE)
        header.pack(fill="x")
        for col, (var, width) in enumerate(zip(self.header_vars, COLUMN_WEIGHTS)):
            header.grid_columnconfigure(col, weight=width, uniform="table")
            entry = tk.Entry(
                header, textvariable=var, justify="center", relief="flat", bd=0,
                bg=HEADER_BLUE, fg=TEXT, font=("Microsoft YaHei UI", 14, "bold"),
                highlightbackground=BORDER, highlightcolor=ACCENT, highlightthickness=1,
            )
            entry.grid(row=0, column=col, sticky="nsew", ipady=12)
            self.header_widgets.append(entry)
            self._bind_cell_menu(entry, self.header_colors, col)

        body_wrap = tk.Frame(table, bg=WHITE)
        body_wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body_wrap, bg=WHITE, bd=0, highlightthickness=0)
        self.rows_frame = tk.Frame(self.canvas, bg=WHITE)
        self.rows_window = self.canvas.create_window((0, 0), window=self.rows_frame, anchor="nw")
        self.canvas.pack(fill="both", expand=True)
        self.rows_frame.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.rows_window, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        total_row = tk.Frame(table, bg="#EEF7FF")
        total_row.pack(fill="x")
        self.total_label_var = tk.StringVar()
        self.total_note_var = tk.StringVar()
        self.total_extra_var = tk.StringVar()
        self.total_colors = [TEXT] * 4
        self.total_widgets: list[tk.Widget] = []
        self._trace(self.total_label_var)
        self._trace(self.total_note_var)
        self._trace(self.total_extra_var)
        for col, weight in enumerate(COLUMN_WEIGHTS):
            total_row.grid_columnconfigure(col, weight=weight, uniform="table")
        total_bg = "#EEF7FF"
        total_entry_options = {
            "relief": "flat", "bd": 0, "justify": "center", "bg": total_bg,
            "fg": TEXT, "highlightbackground": BORDER, "highlightcolor": ACCENT,
            "highlightthickness": 1, "insertbackground": TEXT,
        }
        total_label_entry = tk.Entry(
            total_row, textvariable=self.total_label_var,
            font=("Microsoft YaHei UI", 15, "bold"), **total_entry_options,
        )
        total_label_entry.grid(row=0, column=0, sticky="nsew", ipady=13)
        total_note_entry = tk.Entry(
            total_row, textvariable=self.total_note_var,
            font=("Microsoft YaHei UI", 13), **total_entry_options,
        )
        total_note_entry.grid(row=0, column=1, sticky="nsew", ipady=13)
        self.total_value = tk.StringVar(value="¥ 0")
        total_value_label = tk.Label(
            total_row, textvariable=self.total_value, justify="center", bg=total_bg,
            fg=TEXT, font=("Microsoft YaHei UI", 15, "bold"),
            highlightbackground=BORDER, highlightthickness=1,
        )
        total_value_label.grid(row=0, column=2, sticky="nsew")
        total_extra_entry = tk.Entry(
            total_row, textvariable=self.total_extra_var,
            font=("Microsoft YaHei UI", 13), **total_entry_options,
        )
        total_extra_entry.grid(row=0, column=3, sticky="nsew", ipady=13)
        self.total_widgets = [total_label_entry, total_note_entry, total_value_label, total_extra_entry]
        for index, widget in enumerate(self.total_widgets):
            self._bind_cell_menu(widget, self.total_colors, index)

    def _load_draft(self) -> None:
        draft = self.store.data.get("draft", {})
        self.title_var.set(str(draft.get("title", "电脑 DIY 配置单")))
        self.title_colors[0] = self._safe_color(draft.get("title_color", TEXT))
        self.title_entry.configure(fg=self.title_colors[0])
        headers = draft.get("headers", ["配件", "配件名称", "价格", "备注"])
        for i, var in enumerate(self.header_vars):
            var.set(str(headers[i] if i < len(headers) else ""))
        saved_header_colors = draft.get("header_colors", [])
        for index, widget in enumerate(self.header_widgets):
            color = saved_header_colors[index] if isinstance(saved_header_colors, list) and index < len(saved_header_colors) else TEXT
            self.header_colors[index] = self._safe_color(color)
            widget.configure(fg=self.header_colors[index])
        self.total_label_var.set(str(draft.get("total_label", "总计")))
        self.total_note_var.set(str(draft.get("total_note", "价格仅供参考")))
        self.total_extra_var.set(str(draft.get("total_extra", "")))
        saved_total_colors = draft.get("total_colors", [])
        for index, widget in enumerate(self.total_widgets):
            color = saved_total_colors[index] if isinstance(saved_total_colors, list) and index < len(saved_total_colors) else TEXT
            self.total_colors[index] = self._safe_color(color)
            widget.configure(fg=self.total_colors[index])
        rows = draft.get("rows") or [[name, "", "", ""] for name in DEFAULT_ROWS]
        saved_row_colors = draft.get("row_colors", [])
        for row_index, values in enumerate(rows):
            padded = [str(x) for x in list(values)[:4]]
            padded += [""] * (4 - len(padded))
            colors = saved_row_colors[row_index] if isinstance(saved_row_colors, list) and row_index < len(saved_row_colors) else None
            self.add_row(*padded, colors=colors)
        self.update_total()
        self.save_job = None

    def _trace(self, var: tk.StringVar) -> None:
        var.trace_add("write", lambda *_args: self.schedule_save())

    def _safe_color(self, value: object) -> str:
        color = str(value or TEXT)
        try:
            self.root.winfo_rgb(color)
            return color
        except tk.TclError:
            return TEXT

    def _bind_cell_menu(
        self,
        widget: tk.Widget,
        colors: list[str],
        index: int,
        name_getter: Callable[[], str] | None = None,
    ) -> None:
        widget.bind(
            "<Button-3>",
            lambda event: self._show_cell_menu(event, widget, colors, index, name_getter),
            add="+",
        )

    def _show_cell_menu(
        self,
        event: tk.Event,
        widget: tk.Widget,
        colors: list[str],
        index: int,
        name_getter: Callable[[], str] | None,
    ) -> str:
        menu = tk.Menu(self.root, tearoff=False, font=("Microsoft YaHei UI", 10))
        menu.add_command(
            label="设置字体颜色…",
            command=lambda: self._choose_cell_color(widget, colors, index),
        )
        menu.add_command(
            label="恢复默认颜色",
            command=lambda: self._apply_cell_color(widget, colors, index, TEXT),
        )
        if name_getter is not None:
            menu.add_separator()
            menu.add_command(label="删除当前名称预设", command=lambda: self.delete_preset(name_getter()))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def _choose_cell_color(self, widget: tk.Widget, colors: list[str], index: int) -> None:
        chosen = colorchooser.askcolor(
            color=colors[index], parent=self.root, title="选择字体颜色"
        )[1]
        if chosen:
            self._apply_cell_color(widget, colors, index, chosen)

    def _apply_cell_color(
        self, widget: tk.Widget, colors: list[str], index: int, color: str
    ) -> None:
        safe = self._safe_color(color)
        colors[index] = safe
        widget.configure(fg=safe)
        self.schedule_save()

    def delete_preset(self, name: str) -> None:
        clean_name = name.strip()
        if not clean_name or clean_name.casefold() not in self.store.data["history"]:
            messagebox.showinfo("删除预设", "当前名称没有已保存的预设。", parent=self.root)
            return
        if not messagebox.askyesno(
            "删除预设", f"确定删除“{clean_name}”的历史预设吗？", parent=self.root
        ):
            return
        if self.store.forget(clean_name):
            try:
                self.store.save()
            except OSError:
                pass

    def scan_preset_files(self) -> int:
        imported = self.store.data.setdefault("imports", {})
        changed = False
        imported_count = 0
        try:
            files = sorted(
                path for path in self.import_dir.iterdir()
                if path.is_file() and path.suffix.casefold() in {".csv", ".txt"}
            )
        except OSError:
            return 0

        existing_keys = {path.name.casefold() for path in files}
        for old_key in list(imported):
            if old_key not in existing_keys:
                del imported[old_key]
                changed = True

        for path in files:
            key = path.name.casefold()
            try:
                stat = path.stat()
                signature = f"{stat.st_size}:{stat.st_mtime_ns}"
                if imported.get(key) == signature:
                    continue
                presets = read_preset_file(path)
            except (OSError, UnicodeError, csv.Error):
                continue
            for name, price in presets:
                self.store.remember(name, price)
                imported_count += 1
            imported[key] = signature
            changed = True

        if changed:
            try:
                self.store.save()
            except OSError:
                pass
        return imported_count

    def _scheduled_import_scan(self) -> None:
        self.scan_preset_files()
        self.import_job = self.root.after(
            IMPORT_SCAN_INTERVAL_MS, self._scheduled_import_scan
        )

    def add_row(
        self,
        category: str,
        name: str,
        price: str,
        note: str,
        colors: list[str] | None = None,
    ) -> ConfigRow:
        index = len(self.rows)
        frame = tk.Frame(self.rows_frame, bg=WHITE)
        frame.pack(fill="x")
        variables = [tk.StringVar(value=x) for x in (category, name, price, note)]
        for var in variables:
            self._trace(var)
        saved_colors = [
            self._safe_color(colors[col]) if isinstance(colors, list) and col < len(colors) else TEXT
            for col in range(4)
        ]
        backgrounds = (SIDE_BLUE, WHITE, WHITE, WHITE)
        entries: list[tk.Entry] = []
        for col, (var, weight, background) in enumerate(
            zip(variables, COLUMN_WEIGHTS, backgrounds)
        ):
            frame.grid_columnconfigure(col, weight=weight, uniform="table")
            entry = tk.Entry(
                frame, textvariable=var, relief="flat", bd=0,
                justify="center", bg=background, fg=saved_colors[col],
                font=("Microsoft YaHei UI", 13, "bold" if col == 0 else "normal"),
                highlightbackground="#CFD8E3", highlightcolor=ACCENT, highlightthickness=1,
                insertbackground=TEXT,
            )
            entry.grid(row=0, column=col, sticky="nsew", ipady=12)
            entries.append(entry)

        def pick(item: dict) -> None:
            variables[1].set(str(item.get("name", "")))
            variables[2].set(str(item.get("price", "")))
            self.update_total()
            self.schedule_save()

        popup = SuggestionPopup(
            self.root,
            entries[1],
            lambda: self.store.data["history"],
            pick,
            lambda item: self.delete_preset(str(item.get("name", ""))),
        )
        config_row = ConfigRow(
            frame, variables[0], variables[1], variables[2], variables[3], saved_colors, popup
        )
        self.rows.append(config_row)
        for col, entry in enumerate(entries):
            name_getter = variables[1].get if col == 1 else None
            self._bind_cell_menu(entry, config_row.colors, col, name_getter)
        entries[1].bind("<FocusOut>", lambda _e, r=config_row: self.root.after(150, lambda: self.commit_row(r)), add="+")
        entries[2].bind("<FocusOut>", lambda _e, r=config_row: self.commit_row(r), add="+")
        entries[2].bind("<Return>", lambda _e, r=config_row: self.commit_row(r), add="+")
        variables[2].trace_add("write", lambda *_args: self.update_total())
        if index % 2:
            # Keep the table airy while preserving the blue category column.
            for entry in entries[1:]:
                entry.configure(bg="#FBFCFE")
        return config_row

    def commit_row(self, row: ConfigRow) -> None:
        self.store.remember(row.name.get(), row.price.get())
        self.schedule_save()

    def update_total(self) -> None:
        total = sum(parse_price(row.price.get()) for row in self.rows)
        self.total_value.set(f"¥ {format_price(total)}")

    def collect_draft(self) -> dict:
        return {
            "title": self.title_var.get(),
            "title_color": self.title_colors[0],
            "headers": [var.get() for var in self.header_vars],
            "header_colors": list(self.header_colors),
            "total_label": self.total_label_var.get(),
            "total_note": self.total_note_var.get(),
            "total_extra": self.total_extra_var.get(),
            "total_colors": list(self.total_colors),
            "rows": [[r.category.get(), r.name.get(), r.price.get(), r.note.get()] for r in self.rows],
            "row_colors": [list(r.colors) for r in self.rows],
        }

    def schedule_save(self) -> None:
        if not hasattr(self, "rows"):
            return
        if self.save_job:
            self.root.after_cancel(self.save_job)
        self.save_job = self.root.after(500, self.save_now)

    def save_now(self) -> None:
        self.save_job = None
        self.store.data["draft"] = self.collect_draft()
        try:
            self.store.save()
        except OSError:
            pass

    def _on_mousewheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-event.delta / 120), "units")

    def close(self) -> None:
        if self.import_job:
            try:
                self.root.after_cancel(self.import_job)
            except tk.TclError:
                pass
        for row in self.rows:
            self.store.remember(row.name.get(), row.price.get())
        self.store.data["draft"] = self.collect_draft()
        try:
            self.store.save()
        except OSError:
            pass
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    BuildSheetApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
