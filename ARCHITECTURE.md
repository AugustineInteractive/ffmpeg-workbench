# Architecture

How FFmpeg Workbench is put together, and why. Read this before
changing anything structural; read [CONVENTIONS.md](CONVENTIONS.md) before
changing anything at all. Every rule marked **(enforced)** is checked by a
test or by CI, so it cannot quietly erode.

The design follows four books, chapter references inline:
*Robust Python* (Viafore), *Effective Python*, 3rd ed. (Slatkin),
*Fluent Python*, 2nd ed. (Ramalho) and *High Performance Python*, 3rd ed.
(Gorelick & Ozsvald). [docs/knowledge/](docs/knowledge/) records what was
taken from each and where it lives.

## 1. Three layers, one direction

```
            ┌──────────────────────────────────────────────┐
  gui/      │  the window (Qt Quick, PySide6): the shell   │   composition root
  app.py    │  (sidebar, menus, status, shortcuts, files), │
  shell.py  │  gui/kit (what pages share), gui/qml/Wb      │
            │  (the component library), gui/pages (94)     │
            └──────────────────────┬───────────────────────┘
                                   │ imports
            ┌──────────────────────▼───────────────────────┐
  core/     │  the engine: FFmpeg, processes, tasks,       │   no GUI
            │  settings, tools, errors, ops (builders)     │
            └──────────────────────────────────────────────┘
  main.py   picks one: core/cli/ (no window) or gui/app.py
```

* **core/ never imports the GUI** (PySide6, gui, main) **(enforced:
  tests/test_architecture.py)**.
* **Tool pages never import one another** **(enforced)**: what two pages share
  lives in `core/` or `gui/kit/`. A page reaches the window only through what
  `gui/kit/page.Page` gives it (`shell()`, `goto_tool()`, dialogs, the queue).
* **The command line is the engine plus argparse.** `core/cli/` imports no
  page: the FFmpeg recipes it shares with the window live in `core/ops/`.

Dependencies point downwards only, so the bottom layer is the most stable
and the most tested (Robust Python ch. 16: high fan-in at the bottom).

1.4.x (FFmpeg Workbench Classic) had a Tk window in the same place (`tabs/`,
`shell/`); 1.5 replaced it whole, and kept the engine as it was.

## 2. The engine (`core/`)

| Module | What it owns |
|---|---|
| `errors.py` | One exception root, `AppError`: an expected failure whose message is fit to show. Anything else is a bug. (Effective Python item 121) |
| `proc.py` | **The only place a program starts** **(enforced)**. `spawn()` / `run(..., timeout=...)` (the timeout has no default on purpose), cancelling, process groups, `kill_all()` at exit, a frozen `ProcResult`. (Effective Python item 67) |
| `tasks.py` | **The only place a thread starts** **(enforced)**. A bounded `ThreadPoolExecutor`; `submit(fn, on_done=, on_error=)` delivers on the UI thread; unhandled errors are logged, never lost. `start_service()` for the few long-lived loops. (Effective Python items 72-74; Fluent Python ch. 20) |
| `ui.py` | The bridge from any thread to the window's thread: `call_soon()`, `after()` (on Qt through `gui/kit/loop.py`). |
| `capabilities.py` | Facts about the installed FFmpeg (filters, Vulkan, anlmdn) learned once **off the UI thread** and cached on disk keyed by the binary's identity. `get` / `peek` / `on_ready`. |
| `settings.py` | Every setting declared once as `Setting[T]` with its type and choices; values checked at the boundary; atomic writes with a backup that is never a broken file. (Robust Python ch. 14) |
| `tools.py` | `ToolId` (stable ids, what settings store) and `ToolSpec` (name, section, words). |
| `sidebar_layout.py` | The person's own sidebar as data - names, order, their own sections, moved and hidden tools - kept by id and laid over the app's list (`arrange`), so new tools still appear. |
| `timecode.py` | `Timecode`, a value type: milliseconds, `__format__`, ordering, frame snapping. (Fluent Python ch. 11) |
| `ffmpeg.py` | Probing (frozen `MediaInfo` / `Stream`, cached), running with progress, frame grabs. |
| `ops/` | Pure command builders, one module per tool family: values in, FFmpeg arguments out. Shared by the pages and the CLI. |
| `queue_manager.py` | The render queue: jobs with a `TaskStatus` enum, progress, atomic `.part` outputs. |
| the rest | One concern each: `network` (proxies, certificates), `encoders` (GPU/CPU choice), `filters`, `whisper`, `tts`, `metaclean`, `catalog`... |

### Processes, threads and the UI thread

The window has one thread, and must never wait on a program. So:

1. A page reads what it needs from its settings **on the UI thread**, into
   plain values (ideally a frozen dataclass).
2. It hands a function of those values to `tasks.submit()`; the function
   may run programs through `proc`, but never touches the window (a `Var` set
   from a worker hands itself to the UI thread).
3. The result (or the error) comes back to `on_done` / `on_error` on the UI
   thread.

`tests/test_perf.py` starts a fresh app, opens every page, loads a file into
each, and fails if any program starts on the UI thread **(enforced; the
allow-list is empty)**. It also fails if start-up imports a heavy optional
library or takes longer than its budget. (High Performance Python ch. 2:
measure, then guard what you measured.)

Every test also fails if it leaves a program running (`tests/conftest.py`).

### Errors

* Expected failures raise an `AppError` subclass, chained with
  `raise ... from exc`. The window shows their message as it is.
* No `except Exception` swallows silently **(enforced: ruff BLE001, S110)**:
  each one either handles a named exception, logs with the traceback, or is a
  deliberate boundary (a batch job reporting one file's failure) that logs.
* Callbacks into page code (`on_line`, `on_progress`, `on_show`...) are
  boundaries: a bug in one is logged and the caller carries on.

## 3. The pages (`gui/pages/`)

Each tool page is two halves, registered in `gui/registry.py` (`ToolId` → module,
class, QML file; imported the first time the page is opened, so start-up stays
quick and a broken tool shows an error page instead of stopping the app):

* **Python** - a `gui.kit.page.Page`: its settings as `Var`s (`gui/kit/var.py`:
  tk.Variable's `get`/`set`/`trace_add`, seen by QML as `.value`), its parts
  (file boxes, previews, encoder, time fields...), and what its buttons do
  (`main_action`, run through `run_ffmpeg` / `enqueue_render`).  What the
  settings *mean* - a number typed, a size budget, the command they make - is
  plain functions in `core/` with their own tests.
* **QML** - how it looks: a `PageView` built from the `Wb` library
  (`gui/qml/Wb`: `Section`, `FormRow`, `FileRow`, `Choice`, `Slider`, `Check`,
  `Preview`, `CompareView`, `RangeBar`, `EncoderBox`, `OutputSection`,
  `RenderButton`, `LogView`...), bound to `page.vars.<name>` and
  `page.parts.<name>`.  Colours come only from `Skin.c` (the chosen theme,
  `gui/bridge.py`), text only through `qsTr("key")` (core.i18n's languages),
  icons are Lucide SVGs (`gui/qml/icons`).

A big page is a package (`gui/pages/social/youtube/`, `gui/pages/timeline/`...):
`page.py` is the page, made of parts - one file per job, each handed what it
needs.  No class may exceed 400 lines and no page imports another
**(enforced)**.  When a setting moves into a part, the page's `RECIPE_KEYS` maps
its new name to the one recipes, presets and job files saved it under.

**Settings parity (enforced: tests/gui/test_settings_parity.py):** every page
keeps the setting names and starting values the 1.4 page had
(`tests/settings_14/`), so whatever a person saved with 1.4 opens in 1.5.
**Layout (enforced: tests/gui/test_layout.py):** every page fits in German and
right-to-left Arabic at a small window size - no text cut short, nothing
running off the page.

### What the window asks of a page

Hooks a page has or hasn't (`getattr` on the page, never a private name):
`transport()` (a playhead: Home / End / arrows), `mark_in` / `mark_out` (I and
O), `render()` (Ctrl+S: its `main_action`), `load_file` / `on_source_loaded`
(drag and drop, File › Open, Recent Files - a file goes first to the box made
for its kind, `gui/kit/drop_route.py`), `hotkey_actions()` (its own keys),
`on_show` / `on_hide` (previews stop), `on_app_closing`, `may_close`,
`step_state` / `set_step_state` (settings kept outside Vars).

### What every page gets from the window

"★ My presets" (`gui/kit/my_presets.py`: presets and job files, read and set
with `gui/kit/capture.py`), the ⇅ on every fixed drop-down
(`gui/kit/reorder.py`, the person's order, the top one chosen), and its
messages (`gui/kit/dialogs.py`: themed, but asked synchronously -
`if askyesno(...)` - so page logic reads straight through).

## 4. The window (`gui/`)

`gui/app.py` is the composition root (Effective Python item 54): it makes the
`QApplication`, installs core.ui on Qt's loop, registers what QML sees
(`Skin`, `Tools`, `App`, `Lang`, `Messages`, `Popups`) and loads
`gui/qml/Main.qml`.

```
Main.qml ─┬─ Sidebar / SidebarMenus / CustomiseSidebar   gui/tools.py, gui/sidebar_edits.py
          ├─ the page host (made on first open, kept)    gui/shell.py (App)
          ├─ AppMenuBar                                  core/tools, core/hotkeys
          ├─ StatusBar (status, FFmpeg / yt-dlp)         gui/versions.py
          ├─ MessageBox, Notice, popups/ (countdown,     gui/kit/dialogs.py, popups.py,
          │  progress, crash)                            crash.py, gui/queue_watch.py
          └─ keys no page used → shortcuts               gui/shortcuts.py
```

A key goes to whatever has the focus first; only a key nothing used reaches
the window's shortcuts, so typing never fires one.

## 5. Data flow of a render

```
page Vars ──(UI thread)──► values / spec ──► core/ops builder ──► argv
     │                                                                 │
     └── run_ffmpeg / enqueue_render ──► queue_manager (worker) ──► core.proc
                                              │ progress, status (TaskStatus)
                                              ▼
                            the status bar  +  the page's button (its Job)
```

Outputs are written to `name.part.ext` and renamed only on success, so a
failed or cancelled job never leaves a broken file. Inputs are never
overwritten.

### Tools as steps (the All-in-One Builder)

Because every render goes through `enqueue_render`, any page can be a step
without knowing it. `gui/kit/step_mode.py` makes the page in a panel over
the Builder, gives it the video, and on "Save and return" presses its Render with
`enqueue_render` replaced: what the page *would* have queued - its commands,
or its Python job - is captured, with its input and output paths turned into
tokens. `core/ops/chain.py` reads captured commands into filtergraph fragments
and joins neighbours into one command (a step it can't read, or one with
several commands, runs alone, fed lossless); `core/ops/chain_run.py` runs the
plan, re-planning steps one at a time if a joined command fails a short dry
run. The page's settings are read and restored generically (every Var on it,
plus `step_state()`/`set_step_state()` where a page keeps more).  The Batch
Processor, Watch Folder and `--job` run a tool on files the same way
(`gui/kit/job_runner.py`), out of sight.

## 6. Quality gates

| Gate | Where | Rule |
|---|---|---|
| ruff | CI | the book-recommended rule set with **no exceptions**: every function under complexity 15, 8 parameters and 35 statements; `ruff format` is the one style |
| pyright | CI (`scripts/check_types.py`) | **zero errors**: **strict** for the engine (`core`, `main.py`), standard mode for the window (`gui`, where Qt's stubs are loose), tests and tools; the baseline (`tests/typing_baseline.json`) is empty, so any new error fails CI. Every function in the app is annotated (ruff ANN) |
| architecture | `tests/test_architecture.py` | layers (no engine exceptions, no Tk anywhere), process gateway, task service and its pools, no function over 80 lines, no class over 400, lambdas do one thing, pages build no commands and import no other page, no hidden imports |
| settings | `tests/test_settings_keys.py` | every key the code reads is declared |
| performance | `tests/test_perf.py` | no program on the UI thread; start-up budget; no heavy imports |
| properties | `tests/test_properties.py` | Hypothesis: Timecode round-trips and rounding, tool-id parsing, a stateful model of the settings store |
| pages | `tests/gui/` | every page driven in the real window offscreen (`tests/qt_harness.py`): its settings, a bad input explained, real renders checked with ffprobe; settings parity with 1.4; every page fits (German, right-to-left) |
| behaviour | the rest of `tests/` | the engine, the command line, packaging, with real FFmpeg on generated media |

## 7. Decisions, and what was deliberately not done

* **Qt Quick, not Qt Widgets.** Widgets would have looked like a tidier Tk;
  Qt Quick draws everything on the graphics card, animates, plays video with
  sound, shapes every script and scales to any screen.  PySide6 (LGPL), never
  PyQt (GPL/commercial).  The pages' logic came across from 1.4 nearly line for
  line, because `Var` keeps tk.Variable's API.
* **No asyncio.** The work is programs and files; threads plus a pool are
  the simplest correct tool, and Qt has its own loop.
* **No pydantic, no plug-in framework, no message bus.** One process, one
  JSON file, tools shipped together: typed dataclasses, a typed registry and
  plain callables give the same guarantees without the dependencies.
* **One base for pages, no mixins.** `Page` gives the queue, files and results;
  everything else a page has is a part it owns.
* **Pure builders first.** Anything that turns choices into an FFmpeg
  command belongs in `core/ops`, where it is testable without a display.
