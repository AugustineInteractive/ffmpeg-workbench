"""Video Downloader: reading a link - the video's facts, formats, chapters,
subtitles and thumbnail - and the controls that follow from them."""

from __future__ import annotations

import http.client
import logging
import os
import re
import tkinter as tk
import webbrowser
from functools import partial
from tkinter import messagebox
from typing import Any

from core import proc as _proc
from core import tasks
from core import ytdlp as ytdlp_core
from core.errors import ToolError
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import dialogs
from tabs.kit.tktyped import draw_image, selected_rows
from tabs.social.youtube.history import HistoryPart
from tabs.social.youtube.shared import (
    AUDIO_TYPES,
    CODEC_NAMES,
    QUALITY_NOTES,
    SAVE_AS,
    TOP_CHOICES,
    TOP_LABELS,
    fmt_dur,
)

logger = logging.getLogger("crossfader.social.youtube")


class FetchPart(HistoryPart):
    """Video Downloader: reading a link - the video's facts, formats, chapters,"""

    def _check_ytdlp(self) -> None:
        p = ytdlp_core.ytdlp_path()
        if p:
            tasks.submit(
                partial(ytdlp_core.version, p),
                on_done=partial(self._ytdlp_found, p),
                on_error=lambda _e: self.log_tagged(
                    self.console, t("youtube.yt_dlp_found"), "success"
                ),
                name="yt-dlp version",
            )
        else:
            self.log_tagged(
                self.console,
                t("youtube.yt_dlp_not_found_options_pip_install"),
                "warn",
            )

    def _ytdlp_found(self, path: str, version: str) -> None:
        self.log_tagged(
            self.console, t("youtube.yt_dlp_found_v_version", version=version), "success"
        )
        setter = getattr(
            self.winfo_toplevel(), "set_ytdlp_status", None
        )  # the main window's status bar
        if setter is not None:
            setter(version, path)

    def _on_trim_toggle(self) -> None:
        state = "normal" if self._trim_var.get() else "disabled"
        self._start_ent.config(state=state)
        self._end_ent.config(state=state)

    def _open_browser(self) -> None:
        url = self._url_var.get().strip()
        if url:
            webbrowser.open(url)

    def _on_paste(self, event: object) -> None:
        self.after(200, self._auto_fetch_after_paste)

    def paste_and_fetch(self) -> None:
        """Ctrl+Shift+V: the link on the clipboard into the box, then fetch it."""
        try:
            text = str(self.clipboard_get()).strip()
        except tk.TclError:
            return
        if text:
            self._url_var.set(text)
            self._on_fetch()

    def _auto_fetch_after_paste(self) -> None:
        if yto.site_link(self._url_var.get()):
            self._on_fetch()

    def take_link(self, url: str) -> None:
        """A link pasted elsewhere (the Start page): fetch it and, when it is
        one video, download it with the current settings straight away."""
        if self._btn_dl.cget("state") == "disabled":  # a download is running
            self._batch_tree.insert("", tk.END, values=("-", url, "Queued"))
            self.log_tagged(
                self.console,
                t("youtube.a_download_is_running_so_url_was", url=url),
                "warn",
            )
            return
        self._url_var.set(url)
        self._start_after_fetch = yto.is_one_video(url)
        if not self._start_after_fetch:
            self.log(self.console, t("youtube.this_link_has_several_videos_choose_then"))
        self._on_fetch()

    def _chosen_format(self) -> str:
        """The yt-dlp format of the chosen Quality row, found by its label: the
        list may be filtered, so its position says nothing."""
        return dict(self._format_options).get(self._format_cb.get(), yto.SHARE)

    def _on_format_selected(self, event: object = None) -> None:
        m = re.search(r"~([\d.]+\s*\w+)", self._format_cb.get())
        self._size_var.set(f"~{m.group(1)}" if m else "")
        self._show_quality_note()

    def _save_as_code(self) -> str:
        """What the download is saved as: a _VIDEO_TYPES or _AUDIO_TYPES code."""
        return SAVE_AS.code_of(self._save_as_var.get(), "mp4")

    def _audio_wanted(self) -> bool:
        return self._save_as_code() in AUDIO_TYPES

    def _set_save_as(self, code: str) -> None:
        """Save as *code* (a container or a sound format): the Download Mode,
        the Encode and Audio pages and the file name follow."""
        self._auto_audio = False
        self._syncing = True
        try:
            self._save_as_var.set(SAVE_AS[code])
            if code in AUDIO_TYPES:
                self._audio_fmt_var.set(code)
                self._dl_mode.set("audio")
                self._filter_var.set("audio")
            else:
                self._container_var.set(code)
                if self._dl_mode.get() == "audio":
                    self._dl_mode.set("copy")
                if self._filter_var.get() == "audio":
                    self._filter_var.set("all")
                    self._apply_format_filter()
            self._retype_out(code)
        finally:
            self._syncing = False
        if code in AUDIO_TYPES:  # the picture list doesn't apply to sound
            self._format_cb.config(state="normal")
            self._format_cb.set(t_or("youtube.best_sound", "Best sound the site has"))
            self._format_cb.config(state="disabled")
        else:
            self._format_cb.config(state="readonly")
            if not self._format_options:
                self._format_cb.set(t_or("youtube.fetch_info_first", "(fetch video info first)"))
            elif self._format_cb.get() not in dict(self._format_options):
                self._apply_format_filter()
        self._show_quality_note()

    def _picked_elsewhere(self, code: str) -> None:
        if not self._syncing and code != self._save_as_code():
            self._set_save_as(code)

    def _mode_clicked(self) -> None:
        if self._dl_mode.get() == "audio":
            self._set_save_as(self._audio_fmt_var.get())
        elif self._audio_wanted():
            self._set_save_as(self._container_var.get())

    def _filter_clicked(self) -> None:
        if self._filter_var.get() == "audio":
            if not self._audio_wanted():
                self._set_save_as(self._audio_fmt_var.get())
            return
        if self._audio_wanted():  # a picture size: a video is wanted after all
            self._set_save_as(self._container_var.get())
        self._apply_format_filter()

    def _retype_out(self, ext: str) -> None:
        """The file to save gets *ext*'s extension (a name pattern stays)."""
        out = self._out_var.get().strip()
        if not out or "%(" in out:
            return
        new = os.path.splitext(out)[0] + "." + ext
        if out == self._last_auto_out:
            self._last_auto_out = new
        self._out_var.set(new)

    def _show_quality_note(self) -> None:
        if self._audio_wanted():
            text = QUALITY_NOTES["audio"].format(fmt=self._save_as_code().upper())
        elif not self._format_options:
            text = ""
        else:
            top = dict(TOP_CHOICES)
            fmt = self._chosen_format()
            code = next((c for c, f in top.items() if f == fmt), "stream")
            text = QUALITY_NOTES[code]
        self._quality_note.config(text=text)

    def _on_chapter_select(self, event: object = None) -> None:
        sel = selected_rows(self._chapters_lb)
        if not sel:
            return
        idx = sel[0]
        if idx < len(self._chapters_data):
            chap = self._chapters_data[idx]
            self._trim_var.set(True)
            self._on_trim_toggle()
            self._start_var.set(fmt_dur(chap.get("start_time", 0)))
            self._end_var.set(fmt_dur(chap.get("end_time", 0)))

    def _save_thumbnail(self) -> None:
        if self._thumb_photo is None:
            messagebox.showwarning(t("common.warning"), t("youtube.fetch_video_info_first"))
            return
        p = dialogs.asksaveasfilename(
            defaultextension=".png", filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")]
        )
        if not p:
            return
        data = getattr(self, "_thumb_bytes", None)
        if not data:
            messagebox.showwarning(
                t("common.warning"), t("youtube.fetch_video_info_first"), parent=self
            )
            return

        res = _proc.run(
            yto.thumbnail_save_cmd(p),
            timeout=30,
            text=False,
            input=data,
        )
        if res.returncode == 0 and os.path.isfile(p):
            self.log_tagged(self.console, t("youtube.thumbnail_saved_p", p=p), "success")
        else:
            messagebox.showerror(
                t("common.error"),
                "Could not save the thumbnail:\n"
                + (res.stderr or b"").decode("utf-8", "replace")[-300:],
                parent=self,
            )

    def _apply_format_filter(self) -> None:
        flt = self._filter_var.get()
        if not self._format_options:
            return

        def shown(label: str) -> bool:
            if flt in ("all", "audio"):
                return True
            return label.startswith(f"{flt}p")

        filtered = [label for label, _fmt_str in self._format_options if shown(label)]
        if not filtered:
            filtered = [self._format_options[0][0]]
        self._format_cb["values"] = filtered
        self._format_cb.current(0)
        self._size_var.set("")
        self._show_quality_note()

    def _on_fetch(self) -> None:
        url = self._url_var.get().strip()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(
                t("common.error"),
                t("youtube.yt_dlp_is_required_install_pip_install"),
            )
            return
        self._btn_fetch.config(state="disabled", text=t("youtube.fetching"))
        self.log(self.console, t("youtube.fetching_info_url", url=url))
        tasks.submit(
            partial(ytdlp_core.fetch_info, ytdlp, url, playlist=bool(self._playlist_var.get())),
            on_done=self._fetched,
            on_error=self._fetch_failed,
            name="yt-dlp info",
        )

    def _fetched(self, info: dict[str, Any]) -> None:
        self._btn_fetch.config(state="normal", text=t("youtube.fetch_info"))
        self._populate_info(info)
        if self._start_after_fetch:
            self._start_after_fetch = False
            self._download()

    def _fetch_failed(self, exc: BaseException) -> None:
        self._btn_fetch.config(state="normal", text=t("youtube.fetch_info"))
        self._start_after_fetch = False
        if isinstance(exc, _proc.ProcessTimeout):
            msg = "⚠ Timed out fetching video info."
        elif isinstance(exc, ToolError):
            msg = f"⚠ {exc}"
        else:
            msg = f"⚠ Fetch error: {exc}"
        self.log_tagged(self.console, msg, "error")

    def _populate_info(self, info: dict[str, Any]) -> None:
        self._video_info = info
        title = info.get("title") or "Unknown"
        dur = info.get("duration") or 0
        channel = info.get("uploader") or info.get("channel") or "-"
        views = info.get("view_count")
        is_live = bool(info.get("is_live"))

        self._title_var.set(title)
        self._dur_var.set(fmt_dur(dur))
        self._channel_var.set(channel)
        self._views_var.set(f"{views:,}" if isinstance(views, int) else "-")

        # Live badge + record button
        if is_live:
            self._live_var.set("  ⏺ LIVE  ")
            self._live_badge.pack(side="left", padx=px(4))
            self._btn_record.config(state="normal")
            self.log_tagged(self.console, t("youtube.live_stream_detected"), "warn")
        else:
            self._live_var.set("")
            self._live_badge.pack_forget()
            self._btn_record.config(state="disabled")

        self._populate_formats(info.get("formats", []))
        self._populate_chapters(info.get("chapters") or [])
        self._populate_subtitle_langs(info)
        self._follow_picture(info)

        self._suggest_out(title)

        if dur:
            self._end_var.set(fmt_dur(dur))

        thumb_url = info.get("thumbnail")
        if thumb_url:
            tasks.submit(partial(self._load_thumbnail, thumb_url))

        self.log_tagged(self.console, f"✔ {title}  [{fmt_dur(dur)}]", "success")

    def _follow_picture(self, info: dict[str, Any]) -> None:
        """A link with no picture (a podcast, a music site) is saved as sound only;
        the next link with a picture goes back to video, unless the person chose
        sound only themselves."""
        if yto.sound_only(info):
            if not self._audio_wanted():
                self._set_save_as(self._audio_fmt_var.get())
                self._auto_audio = True
        elif self._auto_audio and self._audio_wanted():
            self._set_save_as(self._container_var.get())

    def _suggest_out(self, title: str) -> None:
        """Name the download after the video (or the playlist pattern)."""
        # Auto-suggest output filename. Refresh on every fetch unless the
        # user has manually edited the field since our last suggestion -
        # otherwise the first download's name would stick for every URL
        # afterwards.
        current = self._out_var.get().strip()
        if (not current) or current == self._last_auto_out:
            safe = "".join(c if c.isalnum() or c in " _-." else "_" for c in title)[:64]
            dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
            if self._playlist_var.get():
                new_out = os.path.join(dl_dir, "%(title)s.%(ext)s")
            else:
                new_out = os.path.join(dl_dir, f"{safe.strip('_')}.{self._save_as_code()}")
            self._out_var.set(new_out)
            self._last_auto_out = new_out

    def _populate_formats(self, formats: list[dict[str, Any]]) -> None:
        if not formats:
            return

        vfmts = sorted(
            [f for f in formats if (f.get("vcodec") or "none") != "none" and f.get("height")],
            key=lambda f: (f.get("height", 0), f.get("fps") or 0),
            reverse=True,
        )

        self._format_options = [(TOP_LABELS[code], fmt) for code, fmt in TOP_CHOICES]
        seen: set[tuple[int, int, str]] = set()
        for f in vfmts:
            fid = f.get("format_id", "?")
            h = f.get("height", 0)
            fps = int(f.get("fps") or 0)
            vc = (f.get("vcodec") or "?").split(".")[0]
            ac = f.get("acodec") or "none"
            fs = f.get("filesize") or f.get("filesize_approx")

            key = (h, fps, vc)
            if key in seen:
                continue
            seen.add(key)

            has_audio = ac and ac != "none"
            fps_s = f"  {fps}fps" if fps else ""
            size_s = f"  ~{fs / 1_000_000:.0f} MB" if fs else ""
            label = f"{h}p{fps_s}  ·  {CODEC_NAMES.get(vc, vc)}{size_s}"
            fmt_str = fid if has_audio else yto.with_audio(fid, vc)
            self._format_options.append((label, fmt_str))

        self._format_cb["values"] = [o[0] for o in self._format_options]
        self._format_cb.current(0)
        self._size_var.set("")
        self._show_quality_note()

    def _populate_chapters(self, chapters: list[dict[str, Any]]) -> None:
        self._chapters_data = chapters
        self._chapters_lb.delete(0, tk.END)
        for ch in chapters:
            st = fmt_dur(ch.get("start_time", 0))
            title = ch.get("title", "")
            self._chapters_lb.insert(tk.END, f"{st}  {title}")

    def _populate_subtitle_langs(self, info: dict[str, Any]) -> None:
        manual_langs = set(info.get("subtitles", {}).keys())
        auto_langs = set(info.get("automatic_captions", {}).keys())
        all_langs = sorted(manual_langs | auto_langs)
        labeled: list[str] = []
        for lang in all_langs:
            if lang in manual_langs:
                labeled.append(lang)
            else:
                labeled.append(f"(auto) {lang}")
        if labeled:
            self._sub_lang_cb["values"] = labeled
            if "en" in manual_langs:
                self._sub_lang_var.set("en")
            elif labeled:
                self._sub_lang_var.set(labeled[0])

    def _load_thumbnail(self, thumb_url: str) -> None:
        """Worker thread: fetch the thumbnail (through the app's network settings)
        and let FFmpeg decode it - Tk shows PNG natively, so no Pillow needed."""
        import base64

        from core import network as _net

        try:
            with _net.urlopen(thumb_url, timeout=12, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                data = resp.read()
            self._thumb_bytes = data
            tw, th = px(256), px(144)  # the thumbnail box, in screen pixels
            res = _proc.run(
                yto.thumbnail_preview_cmd(tw, th),
                timeout=20,
                text=False,
                input=data,
            )
            if res.returncode != 0 or not res.stdout:
                raise RuntimeError(
                    (res.stderr or b"").decode("utf-8", "replace").strip()[-80:] or "decode failed"
                )
            png = base64.b64encode(res.stdout).decode("ascii")
            self.after(0, lambda: self._set_thumbnail(tk.PhotoImage(master=self, data=png)))
        except (OSError, ValueError, http.client.HTTPException, tk.TclError) as exc:
            logger.debug("_load_thumbnail: best-effort step failed", exc_info=True)
            err = str(exc) or type(exc).__name__
            self.after(0, partial(self._set_thumbnail_message, f"Thumbnail failed:\n{err[:80]}"))
            self.after(
                0,
                partial(self.log_tagged, self.console, f"⚠ Thumbnail load error: {err}", "warn"),
            )

    def _set_thumbnail(self, photo: tk.PhotoImage) -> None:
        self._thumb_photo = photo
        self._thumb_canvas.delete("all")
        draw_image(self._thumb_canvas, 0, 0, photo, anchor="nw")

    def _set_thumbnail_message(self, msg: str) -> None:
        """Render a short status message into the thumbnail canvas."""
        try:
            self._thumb_canvas.delete("all")
            self._thumb_canvas.create_text(
                px(128),
                px(72),
                text=msg,
                fill=CLR["fgdim"],
                font=(UI_FONT, 9),
                justify="center",
                width=px(240),
            )
        except tk.TclError:
            logger.debug("_set_thumbnail_message: best-effort step failed", exc_info=True)
