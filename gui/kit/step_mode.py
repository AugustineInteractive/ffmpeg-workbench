"""gui/kit/step_mode.py - a tool, whole, as one step of the All-in-One Builder
(and as an action of a custom tab, a job of the Batch Processor).

:class:`StepHost` makes the tool's own Qt page for the step: everything the
tool normally has (its preview, its options, its buttons) except the file it
reads (the step gives it that), where it saves and its Render button.  It is
shown over the page that owns it, on that page's :class:`StepStage`
(QML: ``StepPanel { stage: page.parts.stage }``), with "Discard changes" and
"Save and return" at the bottom.

Saving doesn't render.  It runs the tool's main action with the render queue
switched off: what the tool would have queued - its FFmpeg commands, or its
Python job - is *captured* instead (gui/kit/step_capture.py), and becomes the
step.  So every tool keeps all its checks and messages ("choose a LUT file
first") and the Builder never needs to know how a tool works.

The page stays alive (hidden) as long as the step: opening its settings again
shows it as it was left, and a Python job captured from it can still read the
tool's settings when the Builder runs it.  :meth:`StepHost.snapshot` and
:meth:`StepHost.restore` read and set the tool's settings (gui/kit/capture.py:
the names 1.4 saved them under, so 1.4 recipes load) - for "Discard changes"
and for recipes.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtQml import QQmlEngine

from core import step_catalog as catalog
from core import tasks, ui
from core.i18n import t
from gui.kit import capture, dialogs, step_view
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.step_capture import Capture, Captured
from gui.kit.var import StringVar

logger = logging.getLogger("crossfader.builder")

#: every step's host, by its step's uid (tests find a host from its step)
HOSTS: dict[str, StepHost] = {}
_GONE: list[StepHost] = []


class StepStage(QObject):
    """Where a page shows its steps' tools, one at a time, over itself."""

    page_part = True
    changed = Signal()
    dropped = Signal(str)  # a step's uid: its page is gone (QML lets its item go)

    def __init__(self) -> None:
        super().__init__()
        self._host: StepHost | None = None
        self._title = ""
        self._banner = ""
        self._saving = False

    # Python ────────────────────────────────────────────────────────────────
    @property
    def shown(self) -> StepHost | None:
        return self._host

    def show(self, host: StepHost, title: str, banner: str) -> None:
        self._host, self._title, self._banner = host, title, banner
        self.changed.emit()

    def hide(self, host: StepHost) -> None:
        if self._host is host:
            self._host = None
            self._saving = False
            self.changed.emit()

    def set_saving(self, on: bool) -> None:
        self._saving = on
        self.changed.emit()

    # QML ───────────────────────────────────────────────────────────────────
    def _g_open(self) -> bool:
        return self._host is not None

    def _g_title(self) -> str:
        return self._title

    def _g_banner(self) -> str:
        return self._banner

    def _g_saving(self) -> bool:
        return self._saving

    def _g_uid(self) -> str:
        return self._host.uid if self._host is not None else ""

    open = Property(bool, _g_open, notify=changed)  # type: ignore[assignment]
    title = Property(str, _g_title, notify=changed)  # type: ignore[assignment]
    banner = Property(str, _g_banner, notify=changed)  # type: ignore[assignment]
    saving = Property(bool, _g_saving, notify=changed)  # type: ignore[assignment]
    uid = Property(str, _g_uid, notify=changed)  # type: ignore[assignment]

    @Slot(result=QObject)
    def host(self) -> StepHost | None:
        """The step shown now (None when none is)."""
        return self._host

    @Slot()
    def save(self) -> None:
        if self._host is not None and not self._saving:
            self._host.save_pressed()

    @Slot()
    def discard(self) -> None:
        if self._host is not None and not self._saving:
            self._host.close_asked()

    @Slot(QObject)
    def adapt(self, item: QObject) -> None:
        """The shown step's page was drawn as *item*: hide what the step takes care of."""
        if self._host is not None:
            self._host.adapt_view(item)


class StepHost(QObject):
    """One tool's page, set up as a step (shown on *stage* when asked)."""

    def __init__(self, stage: StepStage, kind: str, workdir: str, uid: str) -> None:
        super().__init__()
        from gui import registry

        self.kind = kind
        self.uid = uid
        self.workdir = workdir
        self.input = ""
        self.stage = stage
        spec = registry.spec_for(kind)
        if spec is None:
            raise LookupError(f"{catalog.name(kind)} has no page in this window yet")
        self._qml = QUrl.fromLocalFile(spec.qml_path).toString()
        self.page: Page = spec.make(None, kind)
        for obj in (self, self.page):  # handed to QML, never its to delete
            QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
        self.captured: list[Captured] = []
        self._managed: set[str] = set()  # the settings the step sets (input, output)
        self._opened: dict[str, Any] = {}
        self._on_save: Callable[[], object] | None = None
        self._on_close: Callable[[], object] | None = None
        self._install()
        HOSTS[uid] = self

    # QML ───────────────────────────────────────────────────────────────────
    def _g_qml(self) -> str:
        return self._qml

    def _g_page(self) -> QObject:
        return self.page

    def _g_uid(self) -> str:
        return self.uid

    qml = Property(str, _g_qml, constant=True)  # type: ignore[assignment]
    view = Property(QObject, _g_page, constant=True)  # type: ignore[assignment]
    key = Property(str, _g_uid, constant=True)  # type: ignore[assignment]

    # ── building ────────────────────────────────────────────────────────────
    def _out(self, suffix: str = "out", ext: str | None = None) -> str:
        return os.path.join(self.workdir, f"{self.uid}-{suffix}{ext or '.mp4'}")

    def _install(self) -> None:
        """Point the tool's saving at the step's folder, and its queue at us."""
        page = self.page

        def suggest_output(src: str, suffix: str = "edited", ext: str | None = None) -> str:
            del src
            return self._out(suffix, ext)

        def pick_output(
            default_name: str = "", kind: str = "video", ext: str = ".mp4", title: str | None = None
        ) -> str:
            del default_name, kind, title
            return self._out("out", ext)

        def confirm_output(out: str, inputs: object = (), default_ext: str = ".mp4") -> str:
            del inputs
            return out if os.path.splitext(out)[1] else out + default_ext

        def enqueue_render(task_name: str, output_path: str = "", *, work: Any, **_kw: Any) -> str:
            if callable(work):
                self.captured.append(Captured(None, work, output_path, task_name))
            else:
                cmds = [[str(a) for a in c] for c in work]
                out = output_path or (cmds[-1][-1] if cmds and cmds[-1] else "")
                self.captured.append(Captured(cmds, None, out, task_name))
            return f"step-{self.uid}"

        for name, fn in (
            ("suggest_output", suggest_output),
            ("pick_output", pick_output),
            ("confirm_output", confirm_output),
            ("enqueue_render", enqueue_render),
        ):
            setattr(page, name, fn)

    def load(self, path: str, done: Callable[[], object]) -> None:
        """Give the tool *path* as its video, then call *done* once it settles."""
        self.input = path
        try:
            accepted = self.page.load_file(path)
        except Exception:  # the tool's own bug: logged, and the step says it couldn't load
            logger.exception("step %s: load_file failed", self.kind)
            accepted = False
        if not accepted:
            logger.info("step %s didn't take the file through load_file", self.kind)
        for box in _boxes(self.page):  # a box waits for typing to pause: not now
            if not isinstance(box, SaveBox):
                box.flush()
        self._settle(done)

    def _settle(self, then: Callable[[], object], waited: float = 0.0, quiet: int = 0) -> None:
        """Wait until the tool's background work (probing, thumbnails) is done."""
        quiet = 0 if tasks.busy() > 0 else quiet + 1
        if quiet >= 5 or waited > 8.0:
            self._adapt()
            then()
            return
        ui.after(120, lambda: self._settle(then, waited + 0.12, quiet))

    def _adapt(self) -> None:
        """The settings the step looks after: the input, and where the tool saves."""
        found = capture.variables(self.page)
        self._managed = {
            k
            for k, v in found.items()
            if str(v.get()) == self.input or str(v.get()).startswith(self.workdir)
        }
        for box in _boxes(self.page):
            if isinstance(box, SaveBox):
                box.set(self._out("out", str(getattr(box, "_ext", ".mp4"))))
                self._managed.update(k for k, v in found.items() if v is box.var)
        for name, var in found.items():
            if "out" in name.lower() and isinstance(var, StringVar) and _path_like(var.get()):
                var.set(self._out("out", os.path.splitext(var.get())[1] or ".mp4"))
                self._managed.add(name)

    def adapt_view(self, item: QObject) -> None:
        """Hide what the step takes care of from the page's QML *item*."""
        step_view.adapt(item, self.input, own_format=catalog.own_format(self.kind))

    # ── settings ────────────────────────────────────────────────────────────
    def snapshot(self) -> dict[str, Any]:
        """The tool's settings now (JSON-friendly)."""
        return capture.snapshot(self.page, self._managed)

    def restore(self, state: dict[str, Any]) -> None:
        """Put the settings *state* (from :meth:`snapshot`) back."""
        capture.restore(self.page, state, self._managed)

    # ── capturing ───────────────────────────────────────────────────────────
    def capture(
        self, done: Callable[[Captured | None, str], object], *, quiet: bool = False
    ) -> None:
        """Run the tool's main action with the queue switched off; *done(captured,
        message)* gets what it would have queued (or None and what it said)."""
        self.captured.clear()
        Capture(self.page, self.captured, done, quiet).start()

    # ── showing ─────────────────────────────────────────────────────────────
    def show(
        self, title: str, banner: str, on_save: Callable[[], object], on_close: Callable[[], object]
    ) -> None:
        """Show the tool over the page that owns the stage."""
        self._on_save, self._on_close = on_save, on_close
        self._opened = self.snapshot()
        self.stage.show(self, title, banner)
        self.page.on_show()

    def hide(self) -> None:
        self.stage.hide(self)
        try:
            self.page.on_hide()
        except Exception:  # the tool's own bug: logged; the step goes on
            logger.exception("step %s: on_hide failed", self.kind)

    @property
    def shown(self) -> bool:
        return self.stage.shown is self

    def changed(self) -> bool:
        return self.snapshot() != self._opened

    def save_pressed(self) -> None:
        if self._on_save is not None:
            self._on_save()

    def close_asked(self) -> None:
        if self.changed() and not dialogs.askyesno(
            t("builder.discard_title"), t("builder.discard_ask")
        ):
            return
        self.restore(self._opened)
        if self._on_close is not None:
            self._on_close()

    def busy(self, on: bool) -> None:
        """While saving: the buttons wait, and say so."""
        self.stage.set_saving(on)

    def destroy(self) -> None:
        self.stage.hide(self)
        self.stage.dropped.emit(self.uid)
        try:
            self.page.stop_preview()
            self.page.on_app_closing()
        except Exception:  # the tool's own bug: logged; the step goes anyway
            logger.exception("step %s: closing failed", self.kind)
        if HOSTS.get(self.uid) is self:
            del HOSTS[self.uid]
        _GONE.append(self)  # kept a moment: its QML item is let go first
        ui.after(5000, _GONE.clear)


def _boxes(page: Page) -> list[FileBox]:
    """The page's file boxes (its own, and its parts')."""
    out: list[FileBox] = []
    for value in list(vars(page).values()):
        inner = (
            list(vars(value).values())
            if type(value).__module__.startswith("gui.") and hasattr(value, "__dict__")
            else []
        )
        for found in (value, *inner):
            if isinstance(found, FileBox) and found not in out:
                out.append(found)
    return out


def _path_like(text: str) -> bool:
    return bool(text) and (os.sep in text or "/" in text) and bool(os.path.splitext(text)[1])


__all__ = ["HOSTS", "Captured", "StepHost", "StepStage"]
