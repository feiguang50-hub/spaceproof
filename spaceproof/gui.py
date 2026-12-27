"""Desktop entry point. The worker never touches Tk widgets."""

import locale
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from spaceproof import verify
from spaceproof.engine import save_report
from spaceproof.report import LABELS, describe, error_message, visible

INK = "#162d40"
MUTED = "#466175"
TEAL = "#006c63"
BG = "#f3f7f9"


class Window:
    def __init__(self, root):
        self.root = root
        self.zh = (locale.getlocale()[0] or "").lower().startswith(("zh", "chinese"))
        root.title("SpaceProof")
        root.geometry(f"820x{min(640, root.winfo_screenheight() - 88)}")
        root.configure(bg=BG)
        self.paths = [tk.StringVar() for _ in range(5)]
        self.options = tk.BooleanVar(value=False)
        self.events = queue.SimpleQueue()
        self.stop = threading.Event()
        self.running = self.closing = False
        self.latest = None
        self.last_report = None
        self.written = []
        self.render()
        for field in self.paths[:2]:
            field.trace_add("write", self.reset_result)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def reset_result(self, *_):
        if self.running:
            return
        self.last_report = None
        self.written.clear()
        self.save_button.configure(state="disabled")
        self.progress["value"] = 0
        self.status.configure(text=self.t("Ready to compare", "等待核对"), fg=TEAL)
        self.show(self.t("Keep an independent backup.", "请保留独立备份。"))

    def t(self, en, zh):
        return zh if self.zh else en

    def label(self, parent, text, size=10, color=INK, bold=False):
        font = (
            "Microsoft YaHei UI" if self.zh else "Segoe UI",
            size,
            "bold" if bold else "normal",
        )
        return tk.Label(
            parent, text=text, font=font, fg=color, bg=parent["bg"], anchor="w"
        )

    def render(self):
        t = self.t
        for widget in self.root.winfo_children():
            widget.destroy()
        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True, padx=24, pady=16)
        head = tk.Frame(frame, bg=BG)
        head.pack(fill="x")
        self.label(head, "SpaceProof", 19, INK, True).pack(side="left")
        self.language = ttk.Button(head, text=t("中文", "English"), command=self.switch)
        self.language.pack(side="right")
        self.label(
            frame,
            t(
                "Compare two folders by content. No files are copied or removed.",
                "按内容核对两份文件夹。不会复制或删除文件。",
            ),
            10,
            MUTED,
        ).pack(fill="x", pady=(0, 12))
        card = tk.Frame(frame, bg="white", padx=14, pady=8)
        card.pack(fill="x")
        card.columnconfigure(1, weight=1)
        self.optional = []
        titles = [
            t("Original folder", "原文件夹"),
            t("Copied folder", "复制到的文件夹"),
            t("HTML report", "HTML 报告"),
            t("Save progress", "保存进度"),
            t("Resume from", "读取旧进度"),
        ]
        self.controls = [self.language]
        for n, title in enumerate(titles):
            if n == 2:
                options = tk.Checkbutton(
                    card,
                    text=t("Report and progress options", "自动保存报告与断点续验选项"),
                    bg="white",
                    fg=TEAL,
                    activebackground="white",
                    variable=self.options,
                    command=self.toggle_options,
                )
                options.grid(row=2, column=0, columnspan=3, sticky="w", pady=3)
                self.controls.append(options)
                hint = self.label(
                    card,
                    t(
                        "Save to new files outside both folders.",
                        "请将新文件保存在两个文件夹之外。",
                    ),
                    9,
                    MUTED,
                )
                hint.grid(row=3, column=0, columnspan=3, sticky="w")
                self.optional.append(hint)
            row = n + (2 if n >= 2 else 0)
            label = self.label(card, title, 10, INK, n < 2)
            label.grid(row=row, column=0, sticky="w", padx=(0, 12))
            entry = ttk.Entry(card, textvariable=self.paths[n], font=("Segoe UI", 10))
            entry.grid(row=row, column=1, sticky="ew", ipady=3, pady=4)
            pick = ttk.Button(
                card, text=t("Choose…", "选择…"), command=lambda i=n: self.choose(i)
            )
            pick.grid(row=row, column=2, padx=(8, 0))
            self.controls.extend([pick, entry])
            if n >= 2:
                self.optional.extend([label, pick, entry])
        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill="x", pady=(14, 8))
        self.start_button = tk.Button(
            bar,
            text=t("Compare files", "开始核对"),
            bg=TEAL,
            fg="white",
            activebackground=INK,
            activeforeground="white",
            relief="flat",
            padx=18,
            pady=6,
            command=self.start,
        )
        self.start_button.pack(side="left")
        self.controls.append(self.start_button)
        self.cancel = ttk.Button(
            bar, text=t("Stop", "停止"), command=self.stop.set, state="disabled"
        )
        self.cancel.pack(side="left", padx=8)
        self.save_button = ttk.Button(
            bar,
            text=t("Save report…", "另存报告…"),
            command=self.save,
            state="disabled",
        )
        self.save_button.pack(side="left")
        self.progress = ttk.Progressbar(bar)
        self.progress.pack(side="right", fill="x", expand=True, padx=(8, 0))
        self.status = self.label(
            frame, t("Ready to compare", "等待核对"), 11, TEAL, True
        )
        self.status.pack(fill="x")
        self.details = tk.Text(
            frame,
            bg="white",
            fg=INK,
            font=("Segoe UI", 10),
            height=8,
            width=1,
            relief="flat",
            padx=10,
            pady=8,
            wrap="word",
            state="disabled",
        )
        scroll = ttk.Scrollbar(frame, command=self.details.yview)
        scroll.pack(side="right", fill="y", pady=(6, 0))
        self.details.configure(yscrollcommand=scroll.set)
        self.details.pack(fill="both", expand=True, pady=(6, 0))
        self.details.tag_configure("totals", foreground="#983217", spacing3=6)
        self.details.tag_configure("path", foreground=TEAL)
        self.show(
            t(
                "A match checks regular file content only. Keep an independent backup.",
                "一致仅表示普通文件内容相同。请保留独立备份。",
            )
        )
        if self.last_report:
            self.summary(self.last_report)
        self.toggle_options()

    def toggle_options(self):
        for widget in self.optional:
            if self.options.get():
                widget.grid()
            else:
                widget.grid_remove()
        # Size from measured widgets, particularly at 150–200% Windows scaling.
        root = self.root
        root.update_idletasks()
        width = min(max(680, root.winfo_reqwidth()), root.winfo_screenwidth() - 32)
        height = root.winfo_reqheight() - self.details.winfo_reqheight() // 2
        root.minsize(width, min(height, root.winfo_screenheight() - 88))
        if root.winfo_width() < width or root.winfo_height() < max(560, height):
            w = max(root.winfo_width(), 820, width)
            h = max(root.winfo_height(), 560, root.winfo_reqheight())
            w = min(w, root.winfo_screenwidth() - 32)
            h = min(h, root.winfo_screenheight() - 88)
            root.geometry(f"{w}x{h}")
            if root.winfo_y() + h > root.winfo_screenheight() - 48:
                root.geometry(
                    f"+{max(0, root.winfo_x())}+{root.winfo_screenheight() - h - 88}"
                )

    def switch(self):
        self.zh = not self.zh
        self.render()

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
        self.summary(self.last_report)

    def start(self):
        src, dst, report, checkpoint, resume = [p.get() for p in self.paths]
        if self.running:
            return
        self.last_report = None
        self.save_button.configure(state="disabled")
        self.written.clear()
        self.progress["value"] = 0
        if not src or not dst:
            self.status.configure(
                text=self.t("Select both folders", "请选择两个文件夹"), fg="#993d16"
            )
            self.show("")
            return
        if not self.options.get():
            report = checkpoint = resume = ""
        self.stop.clear()
        self.running = True
        self.latest = None
        for control in self.controls:
            control.configure(state="disabled")
        self.cancel.configure(state="normal")
        self.status.configure(text=self.t("Scanning…", "扫描中…"), fg=TEAL)
        self.show("")
        opts = dict(
            report=report or None,
            checkpoint=checkpoint or None,
            resume=resume or None,
            lang=self.t("en", "zh"),
            progress=self.update_progress,
            cancel=self.stop,
        )

        def work():
            try:
                self.events.put((verify(src, dst, **opts), None))
            except Exception as exc:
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
                count = f"   {p['done']:,} / {p['total']:,}" if p["total"] else "…"
                self.status.configure(text=phase + count)
                self.progress["value"] = 100 * p["done"] / max(p["total"], 1)
                self.show(visible(p["path"]))
            if self.stop.is_set():
                self.status.configure(text=self.t("Stopping…", "正在停止…"))
            self.root.after(100, self.tick)
            return
        self.running = False
        if self.closing:
            self.root.destroy()
            return
        for control in self.controls:
            control.configure(state="normal")
        self.cancel.configure(state="disabled")
        if result is None:
            self.status.configure(
                text=self.t("Could not finish", "未完成核对"), fg="#983217"
            )
            self.show(error)
            return
        if self.options.get():
            for field in self.paths[2:4]:
                if field.get():
                    self.written.append(field.get())
                    field.set("")
        self.last_report = result
        self.summary(result)

    def summary(self, result):
        t = self.t
        state = result["status"]
        title = {
            "verified": t("File contents match", "普通文件内容一致"),
            "review": t("Review needed", "需要复核"),
            "different": t("Differences found", "发现差异"),
            "incomplete": t("Incomplete", "核对未完成"),
        }[state]
        if result.get("cancelled"):
            title = t("Stopped", "已停止")
        count = result["counts"]
        title += f"    {t('Matched', '本次读取一致')} {count['matched']:,}"
        if state != "incomplete":
            title += f" / {result['source_files']:,}"
        if count["resumed"]:
            title += f"    {t('Reused', '沿用旧结果')} {count['resumed']:,}"
        self.status.configure(text=title, fg=TEAL if state == "verified" else "#983217")
        self.save_button.configure(state="normal")
        self.progress["value"] = 100 if state != "incomplete" else 0
        lang = t("en", "zh")
        words = LABELS[lang]
        lines = []
        if result["cancelled"]:
            lines.append(words["cancel"])
        elif not result["source_files"]:
            lines.append(words["empty"])
        if result["issues"]:
            totals = "    ".join(
                f"{words[kind]} {count[kind]:,}"
                for kind in dict.fromkeys(row["kind"] for row in result["issues"])
            )
            lines.append(totals)
            if len(result["issues"]) > 500:
                lines.append(
                    t(
                        "Showing the first 500 findings. Save a report for the full list.",
                        "仅显示前 500 项。点击“另存报告”查看完整清单，无需重新核对。",
                    )
                )
        for path in self.written:
            lines.append(t("Saved", "已保存") + "   " + visible(path))
        if result["cancelled"] and any(
            p.lower().endswith(".jsonl") for p in self.written
        ):
            lines.append(
                t(
                    "Choose the saved progress file under Resume from to reuse completed matches.",
                    "在“读取旧进度”选择刚保存的进度文件，可沿用已核对一致的结果。",
                )
            )
        if count["resumed"]:
            lines.append(words["reuse"])
        if result.get("same_volume"):
            lines.append(words["same"])
        lines.append(words["safety"])
        self.show("\n".join(lines))
        self.details.configure(state="normal")
        if result["issues"]:
            row = 2 if result["cancelled"] or not result["source_files"] else 1
            self.details.tag_add("totals", f"{row}.0", f"{row}.end")
        for item in result["issues"][:500]:
            self.details.insert("end", f"\n\n{words[item['kind']]}    ")
            self.details.insert("end", visible(item["path"]), "path")
            self.details.insert("end", "\n" + visible(describe(item, lang)))
        self.details.configure(state="disabled")

    def close(self):
        if self.running:
            self.closing = True
            self.stop.set()
        else:
            self.root.destroy()


def main():
    root = tk.Tk()
    Window(root)
    root.mainloop()


if __name__ == "__main__":
    main()
