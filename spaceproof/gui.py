"""Desktop entry point. The worker never touches Tk widgets."""

import locale
import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from spaceproof import verify
from spaceproof.report import LABELS, explain, visible

INK = "#162d40"
MUTED = "#466175"
TEAL = "#006c63"
BG = "#f3f7f9"


class Window:
    def __init__(self, root):
        self.root = root
        self.zh = (locale.getlocale()[0] or "").lower().startswith(("zh", "chinese"))
        root.title("SpaceProof")
        root.geometry("810x650")
        root.minsize(680, 570)
        root.configure(bg=BG)
        self.paths = [tk.StringVar() for _ in range(5)]
        self.events = queue.SimpleQueue()
        self.stop = threading.Event()
        self.running = self.closing = False
        self.latest = None
        self.last_report = None
        self.render()
        for field in self.paths:
            field.trace_add("write", self.reset_result)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def reset_result(self, *_):
        if self.running:
            return
        self.last_report = None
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
                self.label(
                    card,
                    t(
                        "OPTIONAL   /   Save to new files outside both folders",
                        "选填   /   请将新文件保存在两个文件夹之外",
                    ),
                    9,
                    MUTED,
                ).grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 2))
            row = n + int(n >= 2)
            self.label(card, title, 10, INK, n < 2).grid(
                row=row, column=0, sticky="w", padx=(0, 12)
            )
            entry = ttk.Entry(card, textvariable=self.paths[n], font=("Segoe UI", 10))
            entry.grid(row=row, column=1, sticky="ew", ipady=3, pady=4)
            pick = ttk.Button(
                card, text=t("Choose…", "选择…"), command=lambda i=n: self.choose(i)
            )
            pick.grid(row=row, column=2, padx=(8, 0))
            self.controls.extend([pick, entry])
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
            height=5,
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
        self.show(
            t(
                "A match checks regular file content only. Keep an independent backup.",
                "一致仅表示普通文件内容相同。请保留独立备份。",
            )
        )
        if self.last_report:
            self.summary(self.last_report)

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
        self.details.configure(state="disabled")

    def start(self):
        src, dst, report, checkpoint, resume = [p.get() for p in self.paths]
        if self.running:
            return
        self.last_report = None
        self.progress["value"] = 0
        if not src or not dst:
            self.status.configure(
                text=self.t("Select both folders", "请选择两个文件夹"), fg="#993d16"
            )
            self.show("")
            return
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
                self.events.put((None, str(exc)))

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
                self.status.configure(text=f"{phase}   {p['done']} / {p['total']}")
                self.progress["value"] = 100 * p["done"] / max(p["total"], 1)
                self.show(p["path"])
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
        title += f"    {t('Matched', '一致')} {count.get('matched', 0)} / {result['source_files']}"
        title += f"    {t('Reused', '沿用旧结果')} {count.get('resumed', 0)}"
        self.status.configure(text=title, fg=TEAL if state == "verified" else "#983217")
        self.progress["value"] = 100 if state != "incomplete" else 0
        lines = [
            t(
                "Keep an independent backup. Only regular file contents are compared.",
                "请保留独立备份。本次仅核对普通文件内容。",
            )
        ]
        if result.get("same_volume"):
            lines.append(
                t(
                    "Both folders appear to be on the same volume.",
                    "两个文件夹可能位于同一卷。",
                )
            )
        if count.get("resumed"):
            lines.append(
                t(
                    "Reused files were not reread. Run without resume to verify all contents.",
                    "沿用旧结果的文件未重新读取。清空旧进度路径再运行可全量核对。",
                )
            )
        lang = t("en", "zh")
        for item in result["issues"][:500]:
            kind = item["kind"]
            fields = {
                k: v for k, v in item.items() if k not in {"path", "kind", "detail"}
            }
            detail = explain(lang, kind, **fields)
            lines.append(
                f"{LABELS[lang][kind]}    {visible(item['path'])}    {visible(detail)}"
            )
        if len(result["issues"]) > 500:
            lines.append(
                t(
                    "Only the first 500 issues shown. Use HTML for all issues.",
                    "仅显示前 500 项。可使用 HTML 报告查看完整结果。",
                )
            )
        self.show("\n".join(lines))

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
