"""
tab_chaptermarkers.py  ─  YouTube Chapter Marker Generator
Build a list of chapter timestamps and titles, then export in
YouTube-ready format to paste into your video description.

Features:
  • Load a video and scrub the timeline to find chapter points
  • Click "Mark Here" to stamp the current position
  • Edit chapter names inline
  • Export as:
      - YouTube description text (MM:SS Title)
      - SRT chapter file  (for video players)
      - JSON  (for programmatic use)
      - VTT WebVTT chapters
  • Import from existing SRT or plain-text chapter files
  • Validates YouTube's requirements (≥3 chapters, first at 0:00)
"""

from __future__ import annotations

import json
import math
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import font as tkfont
from tkinter import messagebox, ttk

from core.i18n import t, t_or
from core.ops import chapters as cm
from core.ops.chapters import Chapter, fmt_yt, parse_chapter_text, youtube_issues
from core.scaling import px
from tabs import framestep
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, make_header
from tabs.kit import dialogs
from tabs.kit.tktyped import grab_when_shown, linked_scrollbar, on_write, set_scale
from tabs.widgets import FlowBar, scroll_body


def edit_dialog(owner: tk.Misc, c: Chapter, saved: Callable[[], object]) -> None:
    """A small window to change chapter *c*'s time and title (*saved* after)."""
    dlg = tk.Toplevel(owner)
    dlg.title("Edit Chapter")
    dlg.geometry(f"{px(400)}x{px(150)}")
    grab_when_shown(dlg)
    tk.Label(dlg, text=t("chapter_markers.timestamp_s")).pack(pady=px(14, 2))
    ts_var = tk.StringVar(value=str(c.time))
    tk.Entry(dlg, textvariable=ts_var, width=12, relief="flat").pack()
    tk.Label(dlg, text=t("chapter_markers.title")).pack(pady=px(8, 2))
    ti_var = tk.StringVar(value=c.title)
    tk.Entry(dlg, textvariable=ti_var, width=34).pack()

    def _save() -> None:
        from core import ffmpeg as ff

        try:
            c.time = ff.parse_time(ts_var.get())
            c.auto = False
            c.title = ti_var.get().strip()
            saved()
            dlg.destroy()
        except ValueError:
            messagebox.showerror(
                t("common.error"), t("chapter_markers.enter_a_valid_number_for_timestamp")
            )

    tk.Button(
        dlg,
        text=t("btn.save"),
        command=_save,
        bg=CLR["green"],
        fg="white",
        cursor="hand2",
        relief="flat",
    ).pack(pady=px(10))


class Scrubber:
    """The "Timeline" box: the position (a slider, frame-steppable), where it is,
    a time to jump to, and quick jumps by tenths."""

    def __init__(
        self, body: tk.Frame, source: Callable[[], str], duration: Callable[[], float]
    ) -> None:
        self._duration = duration
        scrub_lf = tk.LabelFrame(
            body, text=f"  {t('chapter_markers.timeline_section')}  ", padx=px(14), pady=px(10)
        )
        scrub_lf.pack(fill="x", padx=px(16), pady=px(6))

        self.scale = tk.Scale(
            scrub_lf,
            from_=0,
            to=100,
            orient="horizontal",
            length=px(700),
            resolution=0.001,
            command=self._scrubbed,
        )
        self.scale.pack(fill="x")
        framestep.slider(self.scale, lambda: framestep.fps_of(source()))

        ts_row = tk.Frame(scrub_lf)
        ts_row.pack(fill="x", pady=px(4))
        tk.Label(ts_row, text=t("chapter_markers.current_position_label")).pack(side="left")
        self.pos_lbl = tk.Label(
            ts_row, text="0:00", fg=CLR["accent"], font=(UI_FONT, 14, "bold"), width=10
        )
        self.pos_lbl.pack(side="left", padx=px(8))

        tk.Label(ts_row, text=f"  {t('chapter_markers.jump_to_label')}").pack(side="left")
        self.jump = tk.StringVar()
        jump_e = tk.Entry(ts_row, textvariable=self.jump, width=7, relief="flat")
        jump_e.pack(side="left", padx=px(4))
        jump_e.bind("<Return>", lambda e: self._jump())
        tk.Button(
            ts_row, text="Go", command=self._jump, width=4, cursor="hand2", relief="flat"
        ).pack(side="left", padx=px(2))

        # Quick jump %
        for pct in [0, 10, 25, 50, 75, 90, 100]:
            tk.Button(
                ts_row,
                text=f"{pct}%",
                width=4,
                bg="#333",
                fg=CLR["fg"],
                font=(UI_FONT, 8),
                command=lambda p=pct: self._jump_pct(p),
            ).pack(side="left", padx=px(1))

    def _scrubbed(self, val: str) -> None:
        self.pos_lbl.config(text=fmt_yt(float(val)))

    def _jump(self) -> None:
        from core import ffmpeg as ff

        try:
            secs = ff.parse_time(self.jump.get())
            set_scale(self.scale, min(secs, self._duration()))
        except ValueError:
            pass

    def _jump_pct(self, pct: float) -> None:
        set_scale(self.scale, self._duration() * pct / 100)


class ExportBox:
    """The "Export" box: the chapter list copied for a description, saved as
    text, subtitles, WebVTT or JSON, or written into the video (*embed*)."""

    def __init__(
        self,
        body: tk.Misc,
        chapters: Callable[[], list[Chapter]],
        duration: Callable[[], float],
        *,
        embed: Callable[[], object],
    ) -> None:
        self._owner = body
        self._chapters = chapters
        self._duration = duration
        export_lf = tk.LabelFrame(
            body, text=f"  {t('chapter_markers.export_section')}  ", padx=px(14), pady=px(8)
        )
        export_lf.pack(fill="x", padx=px(16), pady=px(6))

        exp_row = FlowBar(export_lf, gap=8)  # wraps when the labels run long
        exp_row.pack(fill="x")
        buttons = [
            (f"📋  {t('chapter_markers.copy_youtube_button')}", self._copy_youtube),
            (f"📄  {t('chapter_markers.save_txt_button')}", self._save_txt),
            (f"📄  {t('chapter_markers.save_srt_button')}", self._save_srt),
            ("📄  Save .vtt", self._save_vtt),
            ("📄  Save .json", self._save_json),
            (t_or("chapter_markers.embed_into_video", "🎞  Embed into video…"), embed),
        ]
        font = tkfont.Font(family=UI_FONT, size=9, weight="bold")
        # all one width: 18 characters, or the widest label as this font draws it
        width = max(
            18, *(math.ceil(font.measure(text) / font.measure("0")) + 2 for text, _ in buttons)
        )
        for fmt, cmd in buttons:
            exp_row.add(
                tk.Button(
                    exp_row,
                    text=fmt,
                    bg=CLR["accent"],
                    fg="black",
                    font=(UI_FONT, 9, "bold"),
                    width=width,
                    command=cmd,
                )
            )

    def _copy_youtube(self) -> None:
        self._owner.clipboard_clear()
        self._owner.clipboard_append(cm.youtube_text(self._chapters()))
        messagebox.showinfo(t("msg.copied_title"), t("msg.chapters_copied"))

    def _write(self, ext: str, kind: tuple[str, str], text: str) -> str:
        """*text* saved where the person says (*kind*: the dialog's file type);
        the file's name, "" when nothing was chosen."""
        p = dialogs.asksaveasfilename(defaultextension=ext, filetypes=[kind])
        if not p:
            return ""
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return os.path.basename(p)

    def _save_txt(self) -> None:
        name = self._write(".txt", ("Text", "*.txt"), cm.youtube_text(self._chapters()) + "\n")
        if name:
            messagebox.showinfo(t("presets.saved"), t("chapter_markers.saved_to_p", p=name))

    def _save_srt(self) -> None:
        name = self._write(
            ".srt", ("SRT", "*.srt"), cm.srt_text(self._chapters(), self._duration())
        )
        if name:
            messagebox.showinfo(
                t("presets.saved"), t("chapter_markers.srt_saved_to_p", p=name), parent=self._owner
            )

    def _save_vtt(self) -> None:
        name = self._write(
            ".vtt", ("WebVTT", "*.vtt"), cm.vtt_text(self._chapters(), self._duration())
        )
        if name:
            messagebox.showinfo(
                t("presets.saved"), t("chapter_markers.vtt_saved_to_p", p=name), parent=self._owner
            )

    def _save_json(self) -> None:
        text = json.dumps(cm.json_data(self._chapters()), indent=2, ensure_ascii=False)
        name = self._write(".json", ("JSON", t("chapter_markers.json")), text)
        if name:
            messagebox.showinfo(t("presets.saved"), t("chapter_markers.json_saved_to_p", p=name))


class ChapterMarkersTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self._duration = 0.0
        self.chapters: list[Chapter] = []
        self._own: list[tuple[float, str]] = []  # the chapters the video already has
        self._build_ui()

    def _build_ui(self) -> None:
        body = self._build_header()
        self._build_source_video(body)
        self.scrub = Scrubber(body, lambda: self.file_path, lambda: self._duration)
        self.timeline = self.scrub.scale
        self._build_mark_name(body)
        self._build_chapter_list(body)
        self._build_preview_pane(body)
        self._build_export(body)

    def _build_header(self) -> tk.Frame:
        make_header(self, t("tab.chapter_markers"), t("chapter_markers.subtitle"), icon="📑")

        body = scroll_body(self)
        return body

    def _build_source_video(self, body: tk.Frame) -> None:
        """Source video."""
        sf = tk.Frame(body)
        sf.pack(pady=px(10))
        tk.Label(sf, text=t("common.source_video"), font=(UI_FONT, 10, "bold")).pack(side="left")
        self.src_var = tk.StringVar()
        tk.Entry(sf, textvariable=self.src_var, width=58, relief="flat").pack(
            side="left", padx=px(8)
        )
        on_write(self.src_var, lambda: self.after(400, self._src_typed))
        tk.Button(
            sf, text=t("btn.browse"), command=self._browse, cursor="hand2", relief="flat"
        ).pack(side="left")
        self.dur_lbl = tk.Label(sf, text="", fg=CLR["fgdim"])
        self.dur_lbl.pack(side="left", padx=px(8))

    def _build_mark_name(self, body: tk.Frame) -> None:
        """Mark + name."""
        mark_row = tk.Frame(body)
        mark_row.pack(fill="x", padx=px(16), pady=px(4))
        tk.Label(mark_row, text=t("chapter_markers.chapter_title_label")).pack(side="left")
        self.new_title_var = tk.StringVar(value=t_or("chapter_markers.sample.chapter", "Chapter"))
        title_entry = tk.Entry(mark_row, textvariable=self.new_title_var, width=30, relief="flat")
        title_entry.pack(side="left", padx=px(8))

        self.btn_mark = tk.Button(
            mark_row,
            text=f"📌  {t('chapter_markers.mark_here_button')}",
            bg=CLR["green"],
            fg="white",
            font=(UI_FONT, 11, "bold"),
            width=14,
            command=self._mark_here,
        )
        self.btn_mark.pack(side="left", padx=px(8))
        tk.Button(
            mark_row,
            text=f"➕ {t('chapter_markers.add_at_zero_button')}",
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=lambda: self._add_chapter(0.0, "Intro"),
        ).pack(side="left", padx=px(4))

        # Auto-number
        auto_row = tk.Frame(body)
        auto_row.pack(anchor="w", padx=px(16), pady=px(2))
        self.autonumber_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            auto_row, text=t("chapter_markers.auto_number_checkbox"), variable=self.autonumber_var
        ).pack(side="left")
        self.prefix_var = tk.StringVar(value=t_or("chapter_markers.sample.chapter", "Chapter"))
        tk.Entry(auto_row, textvariable=self.prefix_var, width=12, relief="flat").pack(
            side="left", padx=px(6)
        )

    def _build_chapter_list(self, body: tk.Frame) -> None:
        """Chapter list."""
        list_hdr = tk.Frame(body)
        list_hdr.pack(fill="x", padx=px(16), pady=px(8, 0))
        tk.Label(
            list_hdr,
            text=t("chapter_markers.chapter_list"),
            font=(UI_FONT, 9, "bold"),
            fg=CLR["fgdim"],
        ).pack(side="left")
        self.count_lbl = tk.Label(
            list_hdr, text=t("chapter_markers.0_chapters"), fg=CLR["fgdim"], font=(UI_FONT, 9)
        )
        self.count_lbl.pack(side="left", padx=px(10))

        # The list with its scrollbar and buttons is one row; everything else
        # goes below it at full width
        list_row = tk.Frame(body)
        list_row.pack(fill="x")
        cols = ("timestamp", "title")
        self.tree = ttk.Treeview(
            list_row, columns=cols, show="headings", selectmode="browse", height=8
        )
        self.tree.heading("timestamp", text=t("chapter_markers.timestamp_col"))
        self.tree.heading("title", text=t("chapter_markers.title_col"))
        self.tree.column("timestamp", width=px(120), anchor="center")
        self.tree.column("title", width=px(500))
        tree_sb = linked_scrollbar(list_row, self.tree)
        self.tree.pack(side="left", fill="both", expand=False, padx=px(16, 0), pady=px(4))
        tree_sb.pack(side="left", fill="y", pady=px(4))
        self.tree.bind("<Double-Button-1>", self._edit_selected)
        self.tree.bind("<Delete>", lambda e: self._remove_selected())

        # List action buttons
        list_btns = tk.Frame(list_row)
        list_btns.pack(side="left", padx=px(8), anchor="n", pady=px(4))
        for txt, cmd, bg in [
            (t_or("chapter_markers.edit_title", "✏  Edit Title"), self._edit_selected, "#3A3A3A"),
            (f"🗑  {t('chapter_markers.remove_button')}", self._remove_selected, "#3A3A3A"),
            (f"⬆  {t('chapter_markers.move_up_button')}", self._move_up, "#3A3A3A"),
            (f"⬇  {t('chapter_markers.move_down_button')}", self._move_down, "#3A3A3A"),
            (f"🧹  {t('chapter_markers.clear_all_button')}", self._clear_all, "#3A3A3A"),
            ("📂  Import .srt", self._import_srt, "#3A3A3A"),
            (f"📥  {t('chapter_markers.from_the_video')}", self._from_video, "#3A3A3A"),
        ]:
            tk.Button(list_btns, text=txt, bg=bg, fg=CLR["fg"], width=16, command=cmd).pack(
                pady=px(2)
            )

    def _build_preview_pane(self, body: tk.Frame) -> None:
        """Preview pane."""
        # ── Validation ────────────────────────────────────────────────────
        self.valid_lbl = tk.Label(
            body, text="", font=(UI_FONT, 9), fg=CLR["fgdim"], justify="left", anchor="w"
        )
        self.valid_lbl.pack(anchor="w", padx=px(16))

    def _build_export(self, body: tk.Frame) -> None:
        """The export buttons, then the preview of the description text."""
        self.export = ExportBox(
            body, lambda: self.chapters, lambda: self._duration, embed=self._embed
        )
        preview_lf = tk.LabelFrame(
            body, text=f"  {t('chapter_markers.preview_section')}  ", padx=px(10), pady=px(6)
        )
        preview_lf.pack(fill="x", padx=px(16), pady=px(4))
        self.preview_text = tk.Text(
            preview_lf, height=8, bg=CLR["bg"], fg="#EEEEEE", font=(MONO_FONT, 10)
        )
        self.preview_text.pack(fill="x")

    # ─────────────────────────────────────────────────────────────────────
    def _browse(self) -> None:
        p = dialogs.ask_open("video", parent=self)
        if p:
            self.src_var.set(p)
            self._src_typed()

    def on_source_loaded(self, path: str) -> None:
        """Drag and drop / File > Open: the shared loader has already set the
        path, so load it here (the typed-path check would think it was done)."""
        self._src_typed(force=True)

    def _src_typed(self, force: bool = False) -> None:
        p = self.src_var.get().strip()
        if p and os.path.isfile(p) and (force or p != getattr(self, "file_path", "")):
            from core import ffmpeg as ff

            info = ff.try_probe(p)
            self.file_path = p
            self._duration = info.duration if info else 0.0
            self._own = cm.from_video(info) if info else []
            m, sec = divmod(int(self._duration), 60)
            text = f"{m}m {sec}s"
            if self._own and not self.chapters:  # a fresh list starts from the video's own
                self._merge(self._own)
                text += "  ·  " + t("chapter_markers.n_read_from_the_video", n=len(self._own))
            self.dur_lbl.config(text=text, fg=CLR["fgdim"])
            self.timeline.config(to=max(self._duration, 0.01))
            self._validate()

    def mark_in(self) -> None:
        """i: a chapter starts at the position shown."""
        self._mark_here()

    def _mark_here(self) -> None:
        secs = float(self.timeline.get())
        title = self.new_title_var.get().strip()
        prefix = self.prefix_var.get().strip() or "Chapter"
        auto = self.autonumber_var.get() and (not title or title == prefix)
        self._add_chapter(secs, title or prefix, auto=auto)

    def _add_chapter(self, ts: float, title: str, auto: bool = False) -> None:
        # Prevent duplicate timestamps
        if any(abs(c.time - ts) < 0.5 for c in self.chapters):
            messagebox.showwarning(
                t("common.warning"),
                t("chapter_markers.a_chapter_already_exists_near_ts", ts=fmt_yt(ts)),
            )
            return
        c = Chapter(ts, title, auto)
        self.chapters.append(c)
        self.chapters.sort(key=lambda x: x.time)
        self._refresh_tree()

    def _refresh_tree(self) -> None:
        prefix = self.prefix_var.get().strip() or "Chapter"
        for i, c in enumerate(self.chapters, 1):
            if c.auto:
                c.title = f"{prefix} {i}"
        self.tree.delete(*self.tree.get_children())
        for i, c in enumerate(self.chapters):
            self.tree.insert("", tk.END, iid=str(i), values=(fmt_yt(c.time), c.title))
        n = len(self.chapters)
        self.count_lbl.config(
            text=t("chapter_markers.n_chapter_value", n=n, value="s" if n != 1 else "")
        )
        self._validate()
        self._update_preview()

    def _validate(self) -> None:
        issues = youtube_issues(self.chapters, self._duration)
        if not issues:
            self.valid_lbl.config(
                text=t("chapter_markers.valid_for_youtube_chapters"), fg=CLR["green"]
            )
        else:
            self.valid_lbl.config(text="\n".join("⚠  " + i for i in issues), fg=CLR["orange"])

    def _update_preview(self) -> None:
        self.preview_text.config(state="normal")
        self.preview_text.delete("1.0", tk.END)
        for c in self.chapters:
            self.preview_text.insert(tk.END, f"{fmt_yt(c.time)} {c.title}\n")
        self.preview_text.config(state="disabled")

    def _edit_selected(self, _: object = None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        c = self.chapters[idx]
        edit_dialog(self, c, self._edited)

    def _edited(self) -> None:
        self.chapters.sort(key=lambda x: x.time)
        self._refresh_tree()

    def _remove_selected(self) -> None:
        sel = self.tree.selection()
        if sel:
            del self.chapters[int(sel[0])]
            self._refresh_tree()

    def _move_up(self) -> None:
        sel = self.tree.selection()
        if not sel or int(sel[0]) == 0:
            return
        i = int(sel[0])
        self.chapters[i], self.chapters[i - 1] = self.chapters[i - 1], self.chapters[i]
        self._refresh_tree()
        self.tree.selection_set(str(i - 1))

    def _move_down(self) -> None:
        sel = self.tree.selection()
        if not sel or int(sel[0]) >= len(self.chapters) - 1:
            return
        i = int(sel[0])
        self.chapters[i], self.chapters[i + 1] = self.chapters[i + 1], self.chapters[i]
        self._refresh_tree()
        self.tree.selection_set(str(i + 1))

    def _clear_all(self) -> None:
        if messagebox.askyesno(t("msg.clear_title"), t("msg.remove_all_chapters")):
            self.chapters.clear()
            self._refresh_tree()

    def _import_srt(self) -> None:
        p = dialogs.ask_open("subtitle", parent=self)
        if not p:
            return
        try:
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                content = f.read()
        except OSError as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        found = parse_chapter_text(content)
        if not found:
            messagebox.showwarning(
                t("common.warning"),
                t("chapter_markers.no_chapter_times_found_in_that_file"),
                parent=self,
            )
            return
        self._merge(found)

    def _merge(self, found: list[tuple[float, str]]) -> None:
        """*found* (seconds, title) added to the list, leaving out any within half
        a second of one already there; an untitled one is numbered."""
        prefix = self.prefix_var.get().strip() or "Chapter"
        for secs, title in found:
            if not any(abs(c.time - secs) < 0.5 for c in self.chapters):
                self.chapters.append(Chapter(secs, title or prefix, auto=not title))
        self.chapters.sort(key=lambda x: x.time)
        self._refresh_tree()

    def _from_video(self) -> None:
        """The chapters the video already has, added to the list."""
        if not self.file_path:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return
        if not self._own:
            messagebox.showinfo(
                t("tab.chapter_markers"),
                t("chapter_markers.this_video_has_no_chapters"),
                parent=self,
            )
            return
        self._merge(self._own)

    def _embed(self) -> None:
        """Write the chapters into a copy of the video (lossless remux)."""
        from core import ffmpeg as ff
        from core import filters as fl
        from core.ops.shared import chapters_cmd
        from core.paths import temp_dir

        src = self.src_var.get().strip()
        if not src or not os.path.isfile(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return
        if not self.chapters:
            messagebox.showwarning(
                t("common.warning"), t("chapter_markers.add_some_chapters_first"), parent=self
            )
            return
        ext = os.path.splitext(src)[1].lower()
        if ext not in (".mp4", ".m4v", ".mov", ".mkv"):
            ext = ".mkv"
        out = self.confirm_output(self.suggest_output(src, "chapters", ext), [src], default_ext=ext)
        if not out:
            return
        dur = self._duration or ff.duration_of(src)
        chaps = cm.spans(self.chapters, dur)
        meta = fl.write_ffmetadata(os.path.join(temp_dir("chapters_"), "meta.txt"), chapters=chaps)
        cmd = chapters_cmd(src, meta, out)
        self.run_ffmpeg(
            cmd,
            None,
            on_done=lambda rc: self.show_result(rc, out),
            duration=dur,
            output=out,
            inputs=[src],
            name="Embed chapters",
        )
