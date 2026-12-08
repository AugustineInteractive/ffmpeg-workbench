"""gui/pages/transcoder/encode_queue/parts.py - parts of the Encode Queue page:

* :class:`JobEditor` - a new encode job's source, output and settings;
* :class:`QueueFiles` - Save queue… / Load queue… (core/queue_store.py);
* :class:`WhenDone` - what happens when the queue finishes: nothing, quit the
  app, sleep or shut down (core/power.py; the window does it when the time
  comes, with a countdown - the page only sets the choice, which the queue keeps).
"""

from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import Property, QObject, Signal

from core import power, queue_store
from core.i18n import t, t_or
from core.ops import encode_queue as eq
from core.power import WhenDone as Action
from core.queue_manager import RenderQueueManager
from gui.kit import dialogs
from gui.kit.page import FileBox, SaveBox
from gui.kit.var import StringVar
from gui.kit.widgets import ChoiceBox

RESOLUTIONS = ["Source", "3840x2160", "2560x1440", "1920x1080", "1280x720", "854x480", "640x360"]
RATES = ["Source", "23.976", "24", "25", "29.97", "30", "50", "60"]
BITRATES = ["64k", "96k", "128k", "192k", "256k", "320k"]


class JobEditor(QObject):
    """A new job's source and output and its encode settings (``editor[...]``,
    the names 1.4 saved them under)."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.src = StringVar()
        self.out = StringVar()
        self.src_box = FileBox(self.src, kind="video", on_change=self._source_chosen)
        self.out_box = SaveBox(self.out)
        self.editor: dict[str, StringVar] = {
            "ed_vcodec_var": StringVar("libx264"),
            "ed_crf_var": StringVar("18"),
            "ed_preset_var": StringVar("fast"),
            "ed_res_var": StringVar("Source"),
            "ed_fps_var": StringVar("Source"),
            "ed_acodec_var": StringVar("aac"),
            "ed_abitrate_var": StringVar("192k"),
            "ed_evf_var": StringVar(),
            "ed_eargs_var": StringVar(),
        }

    def _g_fields(self) -> list[dict[str, Any]]:
        """Each setting: its label, its Var, and its choices ([] for a box to type in)."""
        e = self.editor
        return [
            {"label": t("encode_queue.video_codec"), "var": e["ed_vcodec_var"], "choices": eq.VIDEO_CODECS},
            {"label": t("common.crf"), "var": e["ed_crf_var"], "choices": []},
            {"label": t("common.preset"), "var": e["ed_preset_var"], "choices": eq.PRESETS},
            {"label": t("common.resolution"), "var": e["ed_res_var"], "choices": RESOLUTIONS},
            {"label": t("batch_joiner.lbl_fps"), "var": e["ed_fps_var"], "choices": RATES},
            {"label": t_or("encode_queue.audio_codec", "Audio codec:"), "var": e["ed_acodec_var"], "choices": eq.AUDIO_CODECS},
            {"label": t_or("encode_queue.audio_bitrate", "Audio bitrate:"), "var": e["ed_abitrate_var"], "choices": BITRATES},
            {"label": t_or("encode_queue.extra_vf", "Extra -vf:"), "var": e["ed_evf_var"], "choices": []},
            {"label": t_or("encode_queue.extra_args", "Extra args:"), "var": e["ed_eargs_var"], "choices": []},
        ]  # fmt: skip

    def _g_src(self) -> QObject:
        return self.src_box

    def _g_out(self) -> QObject:
        return self.out_box

    fields = Property("QVariantList", _g_fields, constant=True)  # type: ignore[assignment]
    sourceBox = Property(QObject, _g_src, constant=True)  # type: ignore[assignment]
    outputBox = Property(QObject, _g_out, constant=True)  # type: ignore[assignment]

    def _source_chosen(self, path: str) -> None:
        if path and not self.out.get():
            self.out.set(os.path.splitext(path)[0] + "_encoded.mp4")

    def default_ext(self) -> str:
        return eq.DEFAULT_EXT.get(self.editor["ed_vcodec_var"].get(), ".mp4")

    def read(self) -> eq.EncodeJob:
        """The job as set up (its source and output are the queue's to set)."""
        j = eq.EncodeJob()
        e = self.editor
        j.vcodec = e["ed_vcodec_var"].get()
        j.crf = e["ed_crf_var"].get()
        j.preset = e["ed_preset_var"].get()
        j.resolution = e["ed_res_var"].get()
        j.fps = e["ed_fps_var"].get()
        j.acodec = e["ed_acodec_var"].get()
        j.abitrate = e["ed_abitrate_var"].get()
        j.extra_vf = e["ed_evf_var"].get()
        j.extra_args = e["ed_eargs_var"].get()
        return j


class QueueFiles:
    """Save queue… and Load queue…"""

    def __init__(self, queue: RenderQueueManager) -> None:
        self._queue = queue

    def ask_save(self) -> str:
        """Ask where, and save every job that can be.  The file saved ("" if none)."""
        shot = queue_store.snapshot(self._queue.get_all_tasks())
        if not shot.jobs:
            dialogs.showinfo(
                t("encode_queue.nothing_to_save_title"),
                "\n\n".join(
                    [t("encode_queue.nothing_to_save_message"), *self._left_out(shot.left_out)]
                ),
            )
            return ""
        path = dialogs.ask_save(
            "encode-queue.json",
            kind="queue",
            defaultextension=".json",
            title=t("encode_queue.save_queue_title"),
        )
        if not path:
            return ""
        return path if self.save(path, shot) else ""

    def save(self, path: str, shot: queue_store.Snapshot) -> bool:
        try:
            queue_store.save(path, shot.jobs)
        except OSError as exc:
            dialogs.showerror(
                t("encode_queue.save_queue_title"), t("encode_queue.save_failed", error=exc)
            )
            return False
        lines = [
            t("encode_queue.saved_message", count=len(shot.jobs), name=os.path.basename(path)),
            *self._left_out(shot.left_out),
        ]
        dialogs.showinfo(t("encode_queue.saved_title"), "\n\n".join(lines))
        return True

    @staticmethod
    def _left_out(count: int) -> list[str]:
        return [t("encode_queue.left_out", count=count)] if count else []

    def ask_load(self) -> queue_store.RestoreReport | None:
        path = dialogs.ask_open("queue", title=t("encode_queue.load_queue_title"))
        return self.load(path) if path else None

    def load(self, path: str) -> queue_store.RestoreReport | None:
        """Put the jobs saved in *path* in the queue, and say what happened."""
        try:
            jobs = queue_store.load(path)
        except queue_store.QueueFileError as exc:
            dialogs.showerror(t("encode_queue.load_failed_title"), str(exc))
            return None
        if not jobs:
            dialogs.showinfo(t("encode_queue.loaded_title"), t("encode_queue.empty_file"))
            return None
        report = queue_store.restore(jobs, self._queue)
        lines = [
            t(
                "encode_queue.loaded_message",
                queued=report.queued,
                done=report.done,
                failed=report.failed,
            )
        ]
        if report.skipped:
            lines.append(
                t(
                    "encode_queue.skipped_missing",
                    count=len(report.skipped),
                    names="\n".join(report.skipped[:10]),
                )
            )
        show = dialogs.showwarning if report.skipped else dialogs.showinfo
        show(t("encode_queue.loaded_title"), "\n\n".join(lines))
        return report


class WhenDone(QObject):
    """ "When the queue finishes:" and its choice, which the queue keeps (one
    choice for the whole app; it goes back to "Do nothing" once used)."""

    page_part = True
    changed = Signal()

    def __init__(self, queue: RenderQueueManager) -> None:
        super().__init__()
        self._queue = queue
        self.box = ChoiceBox(
            {
                Action.NOTHING: t("encode_queue.when_done.nothing"),
                Action.QUIT: t("encode_queue.when_done.quit"),
                Action.SLEEP: t("encode_queue.when_done.sleep"),
                Action.SHUTDOWN: t("encode_queue.when_done.shutdown"),
            },
            queue.run.when_done,
            on_change=self._chosen,
        )

    def _g_box(self) -> QObject:
        return self.box

    def _g_hint(self) -> str:
        return t("encode_queue.when_done_hint", seconds=power.COUNTDOWN_SECONDS)

    choices = Property(QObject, _g_box, constant=True)  # type: ignore[assignment]
    hint = Property(str, _g_hint, constant=True)  # type: ignore[assignment]

    def _chosen(self, action: Action) -> None:
        self._queue.set_when_done(action)

    def choose(self, action: Action) -> None:
        """Pick *action* as a person would."""
        self.box.value = action
        self._chosen(action)

    def sync(self) -> None:
        """Show the queue's choice (it changes back to "Do nothing" once used)."""
        if self.box.value is not self._queue.run.when_done:
            self.box.value = self._queue.run.when_done
