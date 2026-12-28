"""SpaceProof desktop UI. Only the main thread touches Tk widgets."""

import locale
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.font import nametofont

from spaceproof import verify
from spaceproof.engine import save_report
from spaceproof.findings import Findings
from spaceproof.report import LABELS, describe, disk_note, error_message, visible

INK = "#1a1a1a"
MUTED = "#626262"
ACTION = "#242424"
BG = "#ffffff"
LINE = "#dedede"
SOFT = "#f4f4f4"
ERROR = "#922626"
GREEN = "#226140"


def set_dpi():
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.SetProcessDPIAware()


class Window:
    def __init__(self, root):
        self.root = root
        self.zh = (locale.getlocale()[0] or "").lower().startswith(("zh", "chinese"))
        root.title("SpaceProof")
        self.scale = max(1.0, float(root.tk.call("tk", "scaling")) * 0.75)
        self.compact = root.winfo_screenheight() / self.scale < 815
        self.paths = [tk.StringVar() for _ in range(5)]
        self.options = tk.BooleanVar(value=False)
        self.events = queue.SimpleQueue()
        self.stop = threading.Event()
        self.running = self.closing = False
        self.latest = None
        self.last_report = None
        self.written = []
        self.mark = self.read_icon()
        if self.mark:
            root.iconphoto(True, self.mark)
        root.configure(bg=BG)
        width = min(self.unit(946), root.winfo_screenwidth() - 28)
        self.result_height = self.unit(726)
        self.layout_mode = None
        root.geometry(f"{width}x{self.unit(245)}")
        self.render()
        for field in self.paths[:2]:
            field.trace_add("write", self.reset_result)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-f>", self.find)
        root.bind("<Control-s>", lambda event: self.save())
        root.bind("<Escape>", self.escape)
        root.bind("<Control-Return>", lambda event: self.start())

    def unit(self, value):
        return round(value * self.scale)

    def read_icon(self):
        size = min((32, 48, 64), key=lambda n: abs(n - self.unit(32)))
        name = Path(__file__).with_name(f"mark{size}.png")
        try:
            return tk.PhotoImage(file=name)
        except tk.TclError:
            return None

    def escape(self, event):
        if self.running:
            self.stop.set()

    def find(self, event):
        if self.last_report and self.last_report["issues"]:
            if self.layout_mode == "settings":
                self.toggle_panel()
            self.findings.search.focus_set()
            self.findings.search.select_range(0, tk.END)
        return "break"

    def reset_result(self, *_, starting=False):
        if self.running:
            return
        self.last_report = None
        self.written.clear()
        self.findings.clear()
        self.findings.grid_remove()
        self.save_button.configure(state="disabled")
        self.progress["value"] = 0
        self.progress.grid_remove()
        self.status.configure(text="", fg=MUTED)
        self.show("")
        self.footer.configure(
            text=self.t(
                "Compares file contents and relative paths, including empty folders. Ctrl+Enter to start.",
                "逐字节核对文件，同时检查相对路径和空文件夹。按 Ctrl+Enter 开始。",
            )
        )
        if not starting:
            self.layout("ready")

    def swap_folders(self):
        if self.running:
            return
        left, right = (field.get() for field in self.paths[:2])
        self.paths[0].set(right)
        self.paths[1].set(left)

    def t(self, en, zh):
        return zh if self.zh else en

    def styles(self):
        u = self.unit
        style = ttk.Style(self.root)
        style.theme_use("clam")
        family = nametofont("TkDefaultFont").actual("family")
        if sys.platform == "win32":
            family = self.t("Segoe UI", "Microsoft YaHei UI")
        self.font = (family, 10)
        self.bold = (family, 10, "bold")
        self.minor = (family, 9)
        self.root.option_add("*TCombobox*Listbox.font", self.font)
        style.configure(
            ".",
            font=self.font,
            foreground=INK,
            background=BG,
            bordercolor=LINE,
            focuscolor=ACTION,
        )
        style.configure("Muted.TLabel", font=self.minor, foreground=MUTED)
        style.configure(
            "TButton",
            padding=(u(11), u(6)),
            relief="flat",
            background="#f5f5f5",
            lightcolor="#f5f5f5",
            darkcolor="#f5f5f5",
            bordercolor="#c9c9c9",
            width=0,
        )
        style.map(
            "TButton",
            background=[("disabled", SOFT), ("active", "#e8e8e8")],
            foreground=[("disabled", "#898989"), ("active", ACTION)],
        )
        style.configure(
            "Start.TButton",
            font=self.bold,
            padding=(u(20), u(7)),
            background=ACTION,
            foreground="white",
            focuscolor="white",
            bordercolor=ACTION,
            lightcolor=ACTION,
            darkcolor=ACTION,
        )
        style.map(
            "Start.TButton",
            background=[("disabled", "#838383"), ("active", "#404040")],
            foreground=[("disabled", "white"), ("active", "white")],
        )
        style.configure(
            "TEntry",
            padding=(u(9), u(6)),
            fieldbackground=BG,
            bordercolor="#c9c9c9",
            lightcolor=BG,
            darkcolor=BG,
        )
        style.map("TEntry", bordercolor=[("focus", ACTION)])
        style.configure("TCombobox", padding=(u(8), u(6)), arrowcolor=MUTED)
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG)],
            selectbackground=[("readonly", BG)],
            selectforeground=[("readonly", INK)],
        )
        style.configure(
            "Treeview",
            font=self.font,
            fieldbackground=BG,
            background=BG,
            rowheight=u(32),
            bordercolor=LINE,
            lightcolor=BG,
            darkcolor=BG,
        )
        style.configure(
            "Treeview.Heading",
            font=self.minor,
            padding=(u(8), u(6)),
            foreground=MUTED,
            background=SOFT,
            bordercolor=LINE,
            lightcolor=SOFT,
            darkcolor=SOFT,
        )
        style.map(
            "Treeview",
            background=[("selected", "#dfdfdf")],
            foreground=[("selected", "#131313")],
        )
        style.configure(
            "Horizontal.TProgressbar",
            background=ACTION,
            lightcolor=ACTION,
            darkcolor=ACTION,
            troughcolor=SOFT,
            bordercolor=SOFT,
            thickness=u(4),
        )

    def render(self, view=None):
        t = self.t
        u = self.unit
        for widget in self.root.winfo_children():
            widget.destroy()
        self.styles()
        margin = u(16 if self.compact else 23)
        gap = u(7 if self.compact else 12)
        self.layout_mode = None
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=margin, pady=(gap, gap))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(5, weight=1)
        head = ttk.Frame(frame)
        head.grid(row=0, column=0, sticky="ew", pady=(0, gap))
        tk.Label(
            head,
            text="SpaceProof",
            image=self.mark or "",
            compound="left",
            background=BG,
            foreground=INK,
            font=(self.font[0], 17, "bold"),
            padx=u(8),
            anchor="w",
        ).pack(side="left")
        ttk.Label(
            head, text=t("Read-only comparison", "只读核对"), style="Muted.TLabel"
        ).pack(side="left", padx=u(10))
        self.language = ttk.Button(head, text=t("中文", "English"), command=self.switch)
        self.language.pack(side="right")
        self.panel_switch = ttk.Button(head, command=self.toggle_panel)
        self.panel_save = ttk.Button(
            head, text=t("Save report…", "另存报告…"), command=self.save
        )
        self.pair = ttk.Label(frame, style="Muted.TLabel", width=1)
        self.pair.grid(row=1, column=0, sticky="ew", pady=(0, gap))
        self.pair.grid_remove()
        self.form = form = ttk.Frame(frame)
        form.grid(row=1, column=0, sticky="ew")
        form.columnconfigure(1, weight=1)
        self.controls = [self.language]
        self.optional = []
        self.entries = []
        for i, label in enumerate(
            (
                t("Original", "原件目录"),
                t("Copy", "副本目录"),
                t("HTML report", "HTML 报告"),
                t("Save progress", "保存进度"),
                t("Resume from", "读取进度"),
            )
        ):
            box = ttk.Label(form, text=label, font=self.bold if i < 2 else self.font)
            box.grid(row=i, column=0, sticky="w", padx=(0, u(16)))
            entry = ttk.Entry(form, font=self.font, textvariable=self.paths[i])
            entry.grid(row=i, column=1, sticky="ew", pady=u(3))
            self.entries.append(entry)
            button = ttk.Button(
                form, text=t("Browse…", "浏览…"), command=lambda i=i: self.choose(i)
            )
            button.grid(row=i, column=2, sticky="ew", padx=(u(9), 0))
            self.controls.extend((entry, button))
            if i >= 2:
                self.optional.extend((entry, box, button))
        hint = ttk.Label(
            form,
            text=t(
                "Use new output files outside both folders.",
                "报告和进度须保存为新文件，放在两个目录之外。",
            ),
            style="Muted.TLabel",
        )
        hint.grid(row=5, column=1, sticky="w")
        self.optional.append(hint)

        self.actions = actions = ttk.Frame(frame)
        actions.grid(row=2, column=0, sticky="ew", pady=gap)
        self.start_button = ttk.Button(
            actions,
            text=t("Compare folders", "开始核对"),
            style="Start.TButton",
            command=self.start,
        )
        self.start_button.pack(side="left")
        self.save_button = ttk.Button(
            actions,
            text=t("Save report…", "另存报告…"),
            command=self.save,
            state="disabled",
        )
        swap = ttk.Button(
            actions, text=t("Swap folders", "交换目录"), command=self.swap_folders
        )
        swap.pack(side="left", padx=(u(9), 0))
        self.controls.append(swap)
        self.save_button.pack(side="left", padx=u(9))
        self.cancel = ttk.Button(
            actions, text=t("Stop", "停止"), command=self.stop.set, state="disabled"
        )
        self.more = ttk.Button(actions, command=self.change_options)
        self.more.pack(side="right")
        self.controls.extend((self.start_button, self.more))
        self.progress = ttk.Progressbar(frame)
        self.progress.grid(row=3, column=0, sticky="ew")
        self.progress.grid_remove()
        separator = ttk.Separator(frame, orient="horizontal")
        separator.grid(row=3, column=0, sticky="ew")
        self.progress.lift()
        self.status = tk.Label(
            frame, anchor="w", text="", bg=BG, fg=INK, font=(self.font[0], 12, "bold")
        )
        self.status.grid(row=4, column=0, sticky="ew", pady=gap)
        self.findings = Findings(frame, t("en", "zh"), u, self.detail)
        self.findings.grid(row=5, column=0, sticky="nsew")
        self.findings.grid_remove()

        self.tray = tray = ttk.Frame(frame)
        tray.grid(row=6, column=0, sticky="ew", pady=(gap, 0))
        self.details = tk.Text(
            tray,
            font=self.font,
            foreground=INK,
            background=SOFT,
            width=1,
            height=3 if self.compact else 4,
            relief="flat",
            padx=u(12),
            pady=u(8),
            wrap="word",
            selectbackground="#d8d8d8",
            state="disabled",
            borderwidth=0,
        )
        scroll = ttk.Scrollbar(tray, command=self.details.yview)
        scroll.pack(side="right", fill="y")
        self.details.configure(yscrollcommand=scroll.set)
        self.details.pack(fill="both", expand=True)
        self.details.tag_configure("totals", foreground=MUTED, font=self.minor)
        self.details.tag_configure("path", font=self.bold, foreground=INK)
        self.footer = ttk.Label(frame, text="", style="Muted.TLabel", wraplength=u(850))
        self.footer.grid(row=7, column=0, sticky="ew", pady=(u(7), 0))
        self.footer.bind(
            "<Configure>",
            lambda e: self.footer.configure(wraplength=max(e.width - 3, u(350))),
        )
        self.toggle_options()
        if self.last_report:
            self.summary(self.last_report, view=view)
        else:
            self.reset_result()

    def change_options(self):
        self.options.set(not self.options.get())
        self.toggle_options()

    def toggle_options(self):
        self.more.configure(
            text=self.t("−  Disable reports and checkpoints", "−  停用报告和进度")
            if self.options.get()
            else self.t("+  Reports and checkpoints", "+  报告和进度")
        )
        for widget in self.optional:
            if self.options.get():
                widget.grid()
            else:
                widget.grid_remove()
        if self.layout_mode:
            self.layout(self.layout_mode, resize=True)

    def toggle_panel(self):
        if self.layout_mode == "settings":
            self.layout("results" if self.last_report["issues"] else "message")
        else:
            self.layout("settings")

    def panels(self, mode):
        # On short screens, give the results the space used by the folder form.
        for widget in (self.panel_switch, self.panel_save):
            widget.pack_forget()
        self.pair.grid_remove()
        self.form.grid()
        self.actions.grid()
        if mode == "results":
            self.findings.grid()
        else:
            self.findings.grid_remove()
        if not self.compact:
            return
        if mode == "running":
            self.form.grid_remove()
        if not self.last_report:
            return
        if mode == "settings":
            self.panel_switch.configure(text=self.t("Back to results", "返回结果"))
        else:
            self.form.grid_remove()
            self.actions.grid_remove()
            self.panel_switch.configure(text=self.t("Folders & settings", "目录与设置"))
            self.panel_save.pack(side="right", padx=(0, self.unit(8)))
            labels = []
            for path in self.paths[:2]:
                value = visible(path.get())
                labels.append(
                    value[:8] + "…" + value[-23:] if len(value) > 32 else value
                )
            self.pair.configure(text="   →   ".join(labels))
            self.pair.grid()
        self.panel_switch.pack(side="right", padx=(0, self.unit(8)))

    def layout(self, mode, *, resize=False):
        """Fit the controls at startup. Only a list of differences needs a tall window."""
        if self.layout_mode == mode and not resize:
            return
        previous = self.layout_mode
        self.layout_mode = mode
        self.panels(mode)
        if mode in ("ready", "settings"):
            self.status.grid_remove()
            self.tray.grid_remove()
        else:
            self.status.grid()
            self.tray.grid()
        root = self.root
        root.update_idletasks()
        if previous == "results" and root.state() == "normal":
            self.result_height = root.winfo_height()
        max_w = root.winfo_screenwidth() - 28
        max_h = root.winfo_screenheight() - 90
        natural = root.winfo_reqheight()
        if mode == "results":
            # Let the user shrink the six-row table down to two visible rows.
            minimum = min(max_h, natural - self.unit(4 * 32))
            height = min(max_h, max(self.result_height, minimum))
        else:
            minimum = height = min(max_h, natural)
        root.minsize(min(self.unit(755), max_w), minimum)
        if root.state() == "zoomed":
            return
        width = min(max_w, max(root.winfo_width(), self.unit(755)))
        if mode == "running" and previous == "results":
            height = min(max_h, max(height, self.result_height))
        size = f"{width}x{height}"
        if root.winfo_y() + height > max_h + 50:
            size += f"+{max(0, root.winfo_x())}+{max(0, max_h - height)}"
        root.geometry(size)

    def switch(self):
        view = None
        if self.last_report and self.last_report["issues"]:
            view = self.findings.view()
            if self.root.state() == "normal":
                self.result_height = self.root.winfo_height()
        editing = self.layout_mode == "settings"
        self.zh = not self.zh
        self.render(view)
        if editing and self.last_report:
            self.layout("settings")

    def choose(self, index):
        if index < 2:
            path = filedialog.askdirectory(mustexist=True)
        elif index == 4:
            path = filedialog.askopenfilename(filetypes=[("JSON Lines", "*.jsonl")])
        else:
            ext = ".html" if index == 2 else ".jsonl"
            path = filedialog.asksaveasfilename(
                defaultextension=ext, filetypes=[(ext, "*" + ext)]
            )
        if path:
            self.paths[index].set(path)

    def show(self, text):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("end", text)
        self.details.yview_moveto(0)
        self.details.configure(state="disabled")

    def save(self):
        if not self.last_report or self.running:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".html", filetypes=[("HTML", "*.html")]
        )
        if not path:
            return
        lang = self.t("en", "zh")
        try:
            save_report(self.last_report, path, lang)
        except (ValueError, OSError, RuntimeError) as exc:
            messagebox.showerror(
                self.t("Could not save", "保存失败"), error_message(exc, lang)
            )
            return
        self.written.append(path)
        self.summary(self.last_report, keep_filter=True)

    def start(self):
        if self.running:
            return
        if sys.platform == "win32":
            # Windows Explorer's Copy as path puts quotes around each path.
            for field in self.paths:
                value = field.get()
                if len(value) >= 2 and value[0] == value[-1] == '"':
                    field.set(value[1:-1])
        src, dst, report, checkpoint, resume = [p.get() for p in self.paths]
        self.reset_result(starting=True)
        if not src or not dst:
            self.status.configure(
                text=self.t("Select both folders", "请选择两个文件夹"), fg=ERROR
            )
            self.show(self.footer["text"])
            self.footer.configure(text="")
            self.layout("message")
            self.entries[0 if not src else 1].focus_set()
            return
        if not self.options.get():
            report = checkpoint = resume = ""
        self.stop.clear()
        self.running = True
        self.latest = None
        for control in self.controls:
            control.configure(state="disabled")
        self.save_button.pack_forget()
        self.cancel.configure(state="normal")
        self.cancel.pack(side="left", padx=self.unit(9))
        self.progress.grid()
        self.status.configure(text=self.t("Scanning…", "扫描中…"), fg=ACTION)
        self.show("")
        self.footer.configure(text=self.t("Press Esc to stop.", "按 Esc 停止核对。"))
        self.layout("running")
        opts = {
            "report": report or None,
            "checkpoint": checkpoint or None,
            "resume": resume or None,
            "lang": self.t("en", "zh"),
            "progress": self.update_progress,
            "cancel": self.stop,
        }

        def work():
            try:
                self.events.put((verify(src, dst, **opts), None))
            except Exception as exc:  # noqa: BLE001 - the worker must unblock the UI on failure
                self.events.put((None, error_message(exc, opts["lang"])))

        threading.Thread(target=work, daemon=True).start()
        self.root.after(80, self.tick)

    def update_progress(self, data):
        self.latest = data

    def tick(self):
        try:
            result, error = self.events.get_nowait()
        except queue.Empty:
            p = self.latest
            if p:
                phase = {
                    "scan": self.t("Scanning", "扫描中"),
                    "compare": self.t("Comparing", "核对中"),
                    "rescan": self.t("Rechecking", "复查中"),
                }.get(p["phase"], "")
                count = (
                    f"    {min(p['done'] + 1, p['total']):,} / {p['total']:,}"
                    if p["total"]
                    else "…"
                )
                fraction = p["offset"] / p["pair_bytes"] if p["pair_bytes"] else 0
                self.progress["value"] = (
                    99
                    if p["phase"] == "rescan"
                    else min(99, 100 * (p["done"] + fraction) / max(1, p["total"]))
                )
                if p["pair_bytes"]:
                    count += self.t(
                        f"     {int(100 * fraction)}% of this file",
                        f"     当前文件 {int(100 * fraction)}%",
                    )
                self.status.configure(text=phase + count)
                self.show(visible(p["path"]))
            if self.stop.is_set():
                self.status.configure(text=self.t("Stopping…", "正在停止…"))
            self.root.after(100, self.tick)
            return
        self.running = False
        self.progress.grid_remove()
        if self.closing:
            self.root.destroy()
            return
        for control in self.controls:
            control.configure(state="normal")
        self.cancel.configure(state="disabled")
        self.cancel.pack_forget()
        self.save_button.pack(side="left", padx=self.unit(9))
        if result is None:
            self.status.configure(
                text=self.t("Could not finish", "未完成核对"), fg=ERROR
            )
            self.show(error)
            self.footer.configure(text="")
            self.layout("message")
            return
        if self.options.get():
            for field in self.paths[2:4]:
                if field.get():
                    self.written.append(field.get())
                    field.set("")
        self.last_report = result
        self.summary(result)

    def summary(self, result, *, keep_filter=False, view=None):
        t = self.t
        state = result["status"]
        count = result["counts"]
        words = LABELS[t("en", "zh")]
        title = {
            "verified": t("Verified", "核对通过"),
            "different": t("Differences found", "发现差异"),
            "review": t("Review needed", "需要复核"),
            "incomplete": t("Incomplete check", "核对未完成"),
        }[state]
        if result["cancelled"]:
            title = t("Stopped", "已停止")
        fresh = f"{count['matched']:,}"
        if state != "incomplete" and not count["resumed"] and result["source_files"]:
            fresh += f" / {result['source_files']:,}"
        matched = t(f"{fresh} files matched", f"内容一致 {fresh} 个文件")
        if self.zh and state != "incomplete" and not count["resumed"]:
            matched = f"{count['matched']:,} / {result['source_files']:,} 个文件一致"
        if not result["source_files"] and state == "review":
            matched = t("No regular files in the original", "原件目录中没有普通文件")
        if count["resumed"]:
            matched = t(
                f"{fresh} fresh matches     {count['resumed']:,} reused",
                f"本次核对一致 {fresh} 个     沿用 {count['resumed']:,} 个",
            )
        self.status.configure(
            text=f"{title}     {matched}",
            fg=ERROR
            if state == "incomplete"
            else GREEN
            if state == "verified"
            else INK,
        )
        self.progress["value"] = 100 if state != "incomplete" else 0
        self.save_button.configure(state="normal")
        lines = []
        if result["cancelled"]:
            lines.append(words["cancel"])
        elif not result["source_files"]:
            lines.append(words["empty"])
        if count["resumed"]:
            lines.append(words["reuse"])
        if warning := disk_note(result, t("en", "zh")):
            lines.append(warning)
        if not lines:
            lines.append(words["safety"])
        self.footer.configure(text="  ".join(lines))
        if result["issues"]:
            if not keep_filter:
                self.findings.populate(result, view)
            else:
                self.findings.selected()
        else:
            self.detail(None)
        self.layout("results" if result["issues"] else "message", resize=keep_filter)

    def detail(self, item):
        result = self.last_report
        if not result:
            return
        lang = self.t("en", "zh")
        words = LABELS[lang]
        details = self.details
        self.show("")
        details.configure(state="normal")
        if item:
            details.insert("end", visible(item["path"]) + "\n", "path")
            details.insert("end", visible(describe(item, lang)) + "\n")
        if result["issues"]:
            counts = result["counts"]
            counts_line = "    ".join(
                f"{words[k]} {counts[k]:,}" for k in self.findings.kinds
            )
            details.insert("end", counts_line + "\n", "totals")
        else:
            details.insert("end", words["scope"] + "\n")
            details.insert("end", words["safety"] + "\n")
        if result["cancelled"] and any(
            p.lower().endswith(".jsonl") for p in self.written
        ):
            details.insert(
                "end",
                self.t(
                    "Pick the saved progress file under Resume from to reuse matches.\n",
                    "在“读取进度”中选择已有的进度文件可继续核对。\n",
                ),
            )
        for path in self.written:
            details.insert(
                "end", self.t("Saved", "已保存") + "   " + visible(path) + "\n"
            )
        details.configure(state="disabled")

    def close(self):
        if self.running:
            self.closing = True
            self.stop.set()
        else:
            self.root.destroy()


def main():
    set_dpi()
    root = tk.Tk()
    Window(root)
    root.mainloop()


if __name__ == "__main__":
    main()
