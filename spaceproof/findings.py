"""Browse the complete in-memory report without putting every path into Tk."""

import sys
import tkinter as tk
from tkinter import ttk

from .report import LABELS, visible

PAGE_SIZE = 200


def size_cell(value):
    if value is None:
        return "—"
    return f"{value:,}"


class Findings(ttk.Frame):
    def __init__(self, parent, lang, unit, on_select):
        super().__init__(parent)
        self.lang = lang
        self.words = LABELS[lang]
        self.on_select = on_select
        self.items = []
        self.matches = []
        self.kinds = []
        self.page = 0
        self.pending = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        u = unit
        t = self.t
        bar = ttk.Frame(self)
        bar.grid(column=0, row=0, sticky="ew", pady=(0, u(10)))
        bar.columnconfigure(2, weight=1)
        self.category = ttk.Combobox(bar, width=26, state="readonly", takefocus=True)
        self.category.grid(row=0, column=0, sticky="w")
        self.category.bind("<<ComboboxSelected>>", self.filter)
        ttk.Label(bar, text=t("Find path", "搜索路径")).grid(
            row=0, column=1, padx=(u(18), u(8))
        )
        self.term = tk.StringVar()
        self.search = ttk.Entry(bar, textvariable=self.term, width=12)
        self.search.grid(row=0, column=2, sticky="ew")
        self.term.trace_add("write", self.schedule)
        self.search.bind("<Escape>", lambda _: self.term.set(""))
        self.search.bind("<Return>", self.filter)
        self.copy = ttk.Button(
            bar, text=t("Copy path", "复制路径"), command=self.copy_paths
        )
        self.copy.grid(row=0, column=3, padx=(u(10), 0))

        grid = ttk.Frame(self)
        grid.grid(row=1, column=0, sticky="nsew")
        columns = ("kind", "path", "source", "destination")
        self.table = ttk.Treeview(grid, columns=columns, show="headings", height=6)
        titles = [
            self.words["issue"],
            self.words["path"],
            t("Original (bytes)", "原件（字节）"),
            t("Copy (bytes)", "副本（字节）"),
        ]
        for idx, (column, label, width) in enumerate(
            zip(columns, titles, (188, 180, 136, 138))
        ):
            anchor = "w" if idx < 2 else "e"
            self.table.heading(column, text=label, anchor=anchor)
            self.table.column(
                column,
                width=u(width),
                minwidth=u(55),
                anchor=anchor,
                stretch=(column == "path"),
            )
        self.table.tag_configure("tint", background="#fafafa")
        self.table.tag_configure("plain", background="white")
        scroll = ttk.Scrollbar(grid, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.selected)
        self.table.bind("<Control-c>", self.copy_paths)
        self.table.bind("<Control-a>", self.select_page)
        if self.tk.call("tk", "windowingsystem") == "aqua":
            self.table.bind("<Command-c>", self.copy_paths)
        self.table.bind("<Prior>", lambda _: self.flip(-1))
        self.table.bind("<Next>", lambda _: self.flip(1))
        self.nothing = ttk.Label(
            grid, text=t("No matching paths", "没有匹配的路径"), style="Muted.TLabel"
        )
        nav = ttk.Frame(self)
        nav.grid(row=2, column=0, sticky="ew", pady=(u(7), 0))
        self.previous = ttk.Button(
            nav, text=t("Previous", "上一页"), width=9, command=lambda: self.flip(-1)
        )
        self.next = ttk.Button(
            nav, text=t("Next", "下一页"), width=9, command=lambda: self.flip(1)
        )
        self.counter = ttk.Label(nav, style="Muted.TLabel")
        self.counter.grid(row=0, column=0, sticky="w")
        self.feedback = ttk.Label(nav, style="Muted.TLabel")
        nav.columnconfigure(1, weight=1)
        self.feedback.grid(row=0, column=1, sticky="w", padx=u(16))
        self.previous.grid(row=0, column=2, padx=u(5))
        self.next.grid(row=0, column=3)

    def t(self, english, chinese):
        return chinese if self.lang == "zh" else english

    def populate(self, result):
        self.items = result["issues"]
        self.kinds = list(dict.fromkeys(row["kind"] for row in self.items))
        options = [self.t("All findings", "全部差异") + f"  ({len(self.items):,})"]
        options.extend(
            f"{self.words[k]}  ({result['counts'][k]:,})" for k in self.kinds
        )
        self.category.configure(values=options)
        self.category.current(0)
        self.term.set("")
        self.filter()

    def clear(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        self.items = []
        self.matches = []
        self.table.delete(*self.table.get_children())
        self.kinds = []
        self.page = 0

    def schedule(self, *_):
        if self.pending is not None:
            self.after_cancel(self.pending)
        self.pending = self.after(120, self.filter)

    def filter(self, event=None):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        q = self.term.get().casefold()
        if sys.platform == "win32":
            q = q.replace("\\", "/")
        idx = self.category.current()
        kind = self.kinds[idx - 1] if idx > 0 else None
        self.matches = [
            n
            for n, row in enumerate(self.items)
            if (not kind or row["kind"] == kind)
            and (not q or q in row["path"].casefold())
        ]
        self.page = 0
        self.refresh()

    def refresh(self):
        self.table.delete(*self.table.get_children())
        self.feedback.configure(text="")
        start = self.page * PAGE_SIZE
        rows = self.matches[start : start + PAGE_SIZE]
        total = len(self.matches)
        for n, index in enumerate(rows):
            row = self.items[index]
            self.table.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    self.words[row["kind"]],
                    visible(row["path"]),
                    size_cell(row.get("source_bytes")),
                    size_cell(row.get("destination_bytes")),
                ),
                tags=("tint" if n % 2 else "plain",),
            )
        count = f"{total:,}"
        if total > PAGE_SIZE:
            count = f"{start + 1:,}–{start + len(rows):,} / {count}"
        self.counter.configure(
            text=count + " " + self.t("path" if total == 1 else "paths", "项")
        )
        for button, allowed in [
            (self.previous, start > 0),
            (self.next, start + len(rows) < total),
        ]:
            if total > PAGE_SIZE:
                button.grid()
                button.configure(state="normal" if allowed else "disabled")
            else:
                button.grid_remove()
        if rows:
            self.nothing.place_forget()
            self.table.selection_set(str(rows[0]))
            self.table.focus(str(rows[0]))
            self.table.yview_moveto(0)
        else:
            self.nothing.place(relx=0.5, rely=0.58, anchor="center")
        self.selected()

    def flip(self, amount):
        if 0 <= (self.page + amount) * PAGE_SIZE < len(self.matches):
            self.page += amount
            self.refresh()
            self.table.focus_set()
            return "break"
        return None

    def selected(self, event=None):
        selection = self.table.selection()
        self.feedback.configure(text="")
        self.copy.configure(
            state="normal" if selection else "disabled",
            text=self.t("Copy paths", "复制路径")
            if len(selection) > 1
            else self.t("Copy path", "复制路径"),
        )
        if self.items:
            self.on_select(self.items[int(selection[0])] if selection else None)

    def select_page(self, event=None):
        self.table.selection_set(self.table.get_children())
        return "break"

    def copy_paths(self, event=None):
        selection = self.table.selection()
        if selection:
            rows = [visible(self.items[int(i)]["path"]) for i in selection]
            try:
                self.clipboard_clear()
                self.clipboard_append("\n".join(rows))
            except tk.TclError:
                self.feedback.configure(
                    text=self.t("Clipboard unavailable", "剪贴板不可用")
                )
                return "break"
            self.feedback.configure(
                text=self.t(f"Copied {len(rows):,}", f"已复制 {len(rows):,} 项")
            )
        return "break"

    def destroy(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
        super().destroy()
