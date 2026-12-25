"""Native FrameStat desktop interface; no web service or external packages."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .desktop import AnalysisRequest, AnalysisResult, analyze, save_report

INK = "#172937"
MUTED = "#4F6876"
SURFACE = "#F1F5F7"
WHITE = "#FFFFFF"
ACCENT = "#176A70"
MONO = ("TkFixedFont", 10)


class FrameStatWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.baseline: list[Path] = []
        self.candidate: list[Path] = []
        self.result: AnalysisResult | None = None
        self.inbox: queue.Queue[AnalysisResult | Exception] = queue.Queue()
        self.busy = False
        self.mode = tk.StringVar(value="summary")
        self.app = tk.StringVar()
        self.trim_start = tk.StringVar(value="0")
        self.trim_end = tk.StringVar(value="0")
        self.status = tk.StringVar(value="Add recordings to begin.")
        root.title("FrameStat | Performance lab")
        root.geometry("1040x760")
        root.minsize(780, 680)
        root.configure(background=SURFACE)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("TkDefaultFont", 10), foreground=INK, background=SURFACE)
        style.configure("TButton", padding=(12, 7))
        style.configure("Accent.TButton", foreground=WHITE, background=ACCENT)
        style.map("Accent.TButton", background=[("disabled", "#9AB3B6"), ("active", "#10585D")])
        style.configure("Card.TFrame", background=WHITE)
        style.configure("Card.TLabel", background=WHITE, foreground=INK)
        style.configure("Muted.TLabel", background=SURFACE, foreground=MUTED)
        style.configure("Results.Treeview", rowheight=28, background=WHITE, fieldbackground=WHITE)
        style.configure("Results.Treeview.Heading", font=("TkDefaultFont", 10, "bold"))

        head = tk.Frame(root, bg=INK, padx=24, pady=18)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(head, text="FRAMESTAT", fg="#9BDBD5", bg=INK, font=("TkDefaultFont", 10, "bold")).pack(
            anchor="w"
        )
        tk.Label(
            head,
            text="Did that change make your game smoother?",
            fg=WHITE,
            bg=INK,
            font=("TkDefaultFont", 19, "bold"),
            justify="left",
        ).pack(anchor="w", pady=(4, 2))
        tk.Label(
            head,
            text="Compare real frame-time recordings. All analysis stays on this device.",
            fg="#BCD0D7",
            bg=INK,
            justify="left",
        ).pack(anchor="w")

        body = ttk.Frame(root, padding=18)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(4, weight=1)

        mode = ttk.Frame(body)
        mode.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        ttk.Label(mode, text="1  Choose a workflow", font=("TkDefaultFont", 12, "bold")).pack(side="left")
        self.mode_buttons = [
            ttk.Radiobutton(mode, text=label, variable=self.mode, value=value, command=self._mode_changed)
            for label, value in (("Summary", "summary"), ("Compare before / after", "compare"))
        ]
        for button in self.mode_buttons:
            button.pack(side="left", padx=(18, 0))

        self.base_list, self.base_buttons = self._file_card(body, 0, "Recordings / baseline", self.baseline)
        self.cand_list, self.cand_buttons = self._file_card(
            body, 1, "Candidate / after change", self.candidate
        )

        options = ttk.Frame(body, padding=(0, 10))
        options.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Label(options, text="2  Optional settings", font=("TkDefaultFont", 12, "bold")).grid(
            row=0, column=0, columnspan=6, sticky="w", pady=(0, 7)
        )
        self.entries = []
        for col, (label, variable, width) in enumerate(
            (
                ("Application", self.app, 24),
                ("Trim first (s)", self.trim_start, 9),
                ("Trim last (s)", self.trim_end, 9),
            )
        ):
            ttk.Label(options, text=label).grid(row=1, column=col * 2, sticky="w", padx=(0, 5))
            entry = ttk.Entry(options, textvariable=variable, width=width)
            entry.grid(row=1, column=col * 2 + 1, sticky="w", padx=(0, 16))
            self.entries.append(entry)

        controls = ttk.Frame(body)
        controls.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        self.go = ttk.Button(
            controls, text="3  Analyze recordings", style="Accent.TButton", command=self._start
        )
        self.go.pack(side="left")
        self.progress = ttk.Progressbar(controls, orient="horizontal", mode="indeterminate", length=90)
        self.progress.pack(side="left", padx=12)
        ttk.Label(controls, textvariable=self.status, style="Muted.TLabel").pack(
            side="left", fill="x", expand=True
        )

        card = ttk.Frame(body, style="Card.TFrame", padding=12)
        card.grid(row=4, column=0, columnspan=2, sticky="nsew")
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=2)
        card.rowconfigure(3, weight=1)
        ttk.Label(card, text="4  Results", style="Card.TLabel", font=("TkDefaultFont", 12, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )
        self.table = ttk.Treeview(card, show="headings", height=5, style="Results.Treeview")
        self.table.tag_configure("improved", foreground="#176641")
        self.table.tag_configure("regressed", foreground="#AA2E2E")
        table_scroll = ttk.Scrollbar(card, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=table_scroll.set)
        self.table.grid(row=1, column=0, sticky="nsew")
        table_scroll.grid(row=1, column=1, sticky="ns")
        ttk.Label(card, text="Details and input notes", style="Card.TLabel").grid(
            row=2, column=0, sticky="w", pady=(8, 3)
        )
        scroll = ttk.Scrollbar(card, orient="vertical")
        horizontal = ttk.Scrollbar(card, orient="horizontal")
        self.output = tk.Text(
            card,
            wrap="none",
            height=5,
            font=MONO,
            bg=WHITE,
            fg=INK,
            relief="flat",
            padx=8,
            pady=8,
            yscrollcommand=scroll.set,
            xscrollcommand=horizontal.set,
        )
        self.output.grid(row=3, column=0, sticky="nsew")
        scroll.grid(row=3, column=1, sticky="ns")
        horizontal.grid(row=4, column=0, sticky="ew")
        scroll.config(command=self.output.yview)
        horizontal.config(command=self.output.xview)
        self._show(
            "Summary: add one or more recordings.\n"
            "Compare: add separate recordings from before and after one change.\n"
            "For a meaningful verdict, record at least four comparable runs per group.\n\n"
            "Use the same benchmark scene, settings, and capture duration."
        )

        export = ttk.Frame(body)
        export.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.export_buttons = [
            ttk.Button(export, text="Save HTML report", command=lambda: self._save("html")),
            ttk.Button(export, text="Save JSON data", command=lambda: self._save("json")),
            ttk.Button(export, text="Copy results", command=self._copy),
        ]
        for export_button in self.export_buttons:
            export_button.pack(side="left", padx=(0, 8))
        for variable in (self.app, self.trim_start, self.trim_end):
            variable.trace_add("write", self._settings_changed)
        self._refresh_state()

    def _settings_changed(self, *_args: str) -> None:
        self._invalidate()

    def _file_card(
        self, parent: ttk.Frame, column: int, title: str, paths: list[Path]
    ) -> tuple[tk.Listbox, list[ttk.Button]]:
        card = ttk.Frame(parent, style="Card.TFrame", padding=12)
        card.grid(row=1, column=column, sticky="nsew", padx=(0, 6) if column == 0 else (6, 0))
        card.columnconfigure(0, weight=1)
        ttk.Label(card, text=title, style="Card.TLabel", font=("TkDefaultFont", 11, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 6)
        )
        listing = tk.Listbox(
            card,
            height=5,
            selectmode="extended",
            exportselection=False,
            bg=WHITE,
            fg=INK,
            selectbackground=ACCENT,
            selectforeground=WHITE,
            relief="flat",
        )
        listing.grid(row=1, column=0, sticky="ew")
        scroll = ttk.Scrollbar(card, orient="vertical", command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        scroll.grid(row=1, column=1, sticky="ns")
        tools = ttk.Frame(card, style="Card.TFrame")
        tools.grid(row=2, column=0, sticky="w", pady=(7, 0))

        def add() -> None:
            files = filedialog.askopenfilenames(
                parent=self.root,
                title="Select frame-time recordings",
                filetypes=[("Captures", "*.csv *.json *.txt *.gz"), ("All files", "*")],
            )
            for filename in files:
                path = Path(filename)
                if path not in paths:
                    paths.append(path)
                    listing.insert("end", str(path))
            self._invalidate()

        def remove() -> None:
            for index in reversed(listing.curselection()):  # type: ignore[no-untyped-call]
                del paths[index]
                listing.delete(index)
            self._invalidate()

        buttons = [
            ttk.Button(tools, text="Add files", command=add),
            ttk.Button(tools, text="Remove selected", command=remove),
        ]
        for button in buttons:
            button.pack(side="left", padx=(0, 6))
        return listing, buttons

    def _invalidate(self) -> None:
        self.result = None
        self.table.delete(*self.table.get_children())
        self.status.set("Ready to analyze." if self.baseline else "Add recordings to begin.")
        self._show("Run an analysis to update the results.")
        self._refresh_state()

    def _mode_changed(self) -> None:
        self._invalidate()

    def _refresh_state(self) -> None:
        comparable = self.mode.get() == "compare"
        for widget in self.mode_buttons + self.base_buttons + self.entries:
            widget.configure(state="disabled" if self.busy else "normal")
        self.base_list.configure(state="disabled" if self.busy else "normal")
        for widget in self.cand_buttons:
            widget.configure(state="normal" if comparable and not self.busy else "disabled")
        self.cand_list.configure(state="normal" if comparable and not self.busy else "disabled")
        ready = bool(self.baseline and (not comparable or self.candidate)) and not self.busy
        self.go.configure(state="normal" if ready else "disabled")
        for button in self.export_buttons:
            button.configure(state="normal" if self.result is not None and not self.busy else "disabled")

    def _show(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def _start(self) -> None:
        try:
            compare_mode = self.mode.get() == "compare"
            request = AnalysisRequest(
                tuple(self.baseline),
                tuple(self.candidate) if compare_mode else (),
                compare_mode,
                self.app.get(),
                float(self.trim_start.get()),
                float(self.trim_end.get()),
            )
        except ValueError:
            messagebox.showerror("Invalid settings", "Enter numeric trim times in seconds.", parent=self.root)
            return
        self.result = None
        self.table.delete(*self.table.get_children())
        self.busy = True
        self.status.set("Analyzing locally…")
        self._refresh_state()
        self.progress.start(12)
        self._show("Reading recordings and calculating run-level metrics…")

        def worker() -> None:
            try:
                self.inbox.put(analyze(request))
            except Exception as exc:
                self.inbox.put(exc)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(100, self._poll)

    def _poll(self) -> None:
        try:
            outcome = self.inbox.get_nowait()
        except queue.Empty:
            self.root.after(100, self._poll)
            return
        self.busy = False
        self.progress.stop()
        if isinstance(outcome, Exception):
            self.status.set("Analysis failed.")
            self._show(f"Could not analyze these files.\n\n{outcome}")
        else:
            self.result = outcome
            self.status.set("Complete. Export or copy the results.")
            self._show(outcome.text)
            self.table.configure(columns=tuple(str(i) for i in range(len(outcome.headers))))
            compare = self.mode.get() == "compare"
            for index, header in enumerate(outcome.headers):
                key = str(index)
                self.table.heading(key, text=header)
                self.table.column(
                    key,
                    width=236 if index == 0 else 110,
                    minwidth=70,
                    anchor="w" if index == 0 or (compare and index == 5) else "e",
                )
            for row in outcome.rows:
                self.table.insert("", "end", values=row, tags=(row[-1],) if compare else ())
        self._refresh_state()

    def _save(self, kind: str) -> None:
        if self.result is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title=f"Save {kind.upper()} report",
            defaultextension=f".{kind}",
            filetypes=[(kind.upper(), f"*.{kind}")],
            initialfile=f"framestat-report.{kind}",
        )
        if not path:
            return
        try:
            save_report(Path(path), self.result, kind, tuple(self.baseline + self.candidate))
        except FileExistsError:
            messagebox.showerror(
                "Choose a new filename", "Existing files are never overwritten.", parent=self.root
            )
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Could not save", str(exc), parent=self.root)
        else:
            self.status.set(f"Saved {Path(path).name}.")

    def _copy(self) -> None:
        if self.result is not None:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.result.text)
            self.status.set("Results copied.")


def run() -> None:
    root = tk.Tk()
    FrameStatWindow(root)
    root.mainloop()
