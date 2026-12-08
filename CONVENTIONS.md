# Conventions

The house rules, short. [ARCHITECTURE.md](ARCHITECTURE.md) explains the
structure they protect. **(enforced)** means a test or CI checks it.

## Python

* **Python 3.11+.** `from __future__ import annotations` at the top of every
  module. A module docstring says what belongs in the module.
* **Type every function** - parameters and return - in `core`, `gui`
  and `main.py` **(enforced: ruff ANN)**. The engine is in pyright's
  strict mode, the window in standard mode (Qt's stubs are loose), both with
  zero errors **(enforced)**. Prefer precise types: `ToolId`
  not `str`, `Timecode` not `float`, `Mapping` for read-only arguments,
  `Literal` / `StrEnum` for closed sets, frozen `@dataclass(slots=True)` for
  values. A row of widgets is a small class or dataclass, never a dict of
  mixed values; JSON from outside (yt-dlp) is `dict[str, Any]`.
* **Qt properties for QML** are `Property(type, getter, notify=signal)` on the
  class; a `Property(QObject, ...)` getter never returns None (PySide6 crashes
  on it). QML calls only `@Slot`s.
* **Values are immutable** unless they must change. `MediaInfo`, `Stream`,
  `ProcResult`, `ToolSpec`, `Timecode` and `Setting` are frozen.
* **Parse at the boundary.** Data from outside (settings.json, ffprobe JSON,
  a typed box) is converted once into typed values; past that point nothing
  re-checks it. Use `info.require_video()` rather than `info.video` when the
  file must have a picture.
* **Names**: `logger = logging.getLogger("crossfader.<area>")` per module;
  `_private` for module/class internals - other objects never read them
  **(enforced: SLF001)**; no `__dunder` mangling.
* **No compatibility shims** inside the codebase: when a name changes,
  change every caller (we own them all).
* **Small functions.** Complexity 15, 8 parameters, 35 statements and 80
  lines at most **(enforced, no exceptions)**. Past that, split into named
  steps, group the options into a spec dataclass, or move the logic to
  `core/ops` - never add an ignore.
* **A lambda is one step** (`lambda _e: self._changed()`). Anything more -
  several actions, an if/else of actions, several lines - gets a name: a
  method, `functools.partial`, or `widget.after(0, fn, *args)` **(enforced)**.

## Errors and logging

* Raise an `AppError` subclass (`core/errors.py`) for anything a person
  could cause or fix; always `raise New(...) from exc`.
* Catch the narrowest exception that can happen. A blind
  `except Exception` is allowed only at a boundary and must log with the
  traceback **(enforced: BLE001, S110)**.
* `contextlib.suppress(X)` for "this may fail and that's fine".
* Log for the person debugging, never for the person using the app. No
  personal paths or names in log lines that leave the machine.

## Threads and programs

* Start programs only with `core.proc` **(enforced)** - `proc.run(argv,
  timeout=...)` for a result, `proc.spawn(...)` for something you will
  stream or stop. Never `subprocess` directly, never `taskkill /IM`.
* Start background work only with `core.tasks` **(enforced)** -
  `tasks.submit(fn, on_done=..., on_error=...)`. `fn` must not touch the
  window: read Vars first, pass values in (a Var set from a worker hands itself
  to the window's thread, but don't rely on it for logic).
* Nothing that runs a program may run on the UI thread **(enforced)**. For
  "can this FFmpeg do X?" use `core.capabilities` (`peek` while building a
  page, `on_ready` to update it).
* Renders go through the queue: `self.run_ffmpeg(...)` or
  `self.enqueue_render(...)` - progress, cancel, atomic outputs for free.

## Settings

* Declare every setting once in `core/settings.py` (`Setting(key, default,
  choices)`), then use it as `settings.NAME.get()` / `.set(value)`. Reading
  an undeclared key fails a test **(enforced)**.
* Choices are `StrEnum`s; show them with `ChoiceBox` (never compare a
  widget's displayed text with a literal - it is translated, and the code
  breaks in other languages) **(enforced)**. A list that is data (devices,
  people's own categories) is read through a lookup table instead.

## Pages

* A tool is a `gui.kit.page.Page` in `gui/pages/<section>/<tool>.py` plus its
  QML (`<Tool>.qml`, root `PageView`), registered with one line in
  `gui/registry.py` and one `ToolSpec` in `core/tools.py`
  **(enforced: tests/test_tools.py)**.
* Settings are `Var`s (`gui/kit/var.py`) and parts (file boxes, previews,
  encoder...) are attributes made in `__init__`: QML sees them as
  `page.vars.<name>` / `page.parts.<name>`, and presets, job files and Builder
  recipes save them by name. Never rename a saved setting; when one moves into a
  part, map the old name in `RECIPE_KEYS` **(enforced: settings parity with 1.4)**.
* Build FFmpeg commands in `core/ops/<tool>.py` as pure functions; the page
  maps its settings to arguments and calls them. The CLI uses the same
  functions. A page never builds a command or imports another page **(enforced)**.
* Build a page from the `Wb` library (`Section`, `FormRow`, `FileRow`,
  `OutputSection`, `Choice`, `Slider`, `Check`, `Preview`, `RenderButton`,
  `LogView`...) and the kit (`gui/kit`: `FileBox`, `SaveBox`, `EncoderBox`,
  `Preview`, `Compare`, `TimeRange`, `Moment`/`Span`, `ChoiceBox`...). Colours
  only from `Skin.c`; text only through `qsTr("key")`. If a page needs
  something the library lacks, add it there (and run `scripts/qmldir.py`).
* Every page fits: in German and right-to-left, at a small window, no text is
  cut short and nothing runs off the page **(enforced: tests/gui/test_layout.py)**.
* Text: through `t()` / `qsTr()` (locale/), display only - never into an
  FFmpeg argument. New keys go in `locale/fragments/` with their English.

## Tests

* `python -m pytest -q -n auto` (FFmpeg on PATH or in `bin/`). Page tests drive
  the real Qt window offscreen through `tests/qt_harness.py` (the `qt` fixture).
* Test behaviour through public contracts; arrange-act-assert; parametrize
  tables of cases; Hypothesis for anything with a round trip, an invariant or
  a state machine.
* A bug fix comes with the test that would have caught it.

## Tooling

```sh
python -m ruff check main.py core gui tests scripts devtools
python scripts/check_types.py            # pyright ratchet (--update after an improvement)
python -m pytest -q
```

Commits: one logical change each, imperative subject line, body says why.
