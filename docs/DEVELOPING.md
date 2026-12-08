# Developing FFmpeg Workbench

This guide covers the shared building blocks every tool uses, and how to
test changes. The structure and its reasons are in
[ARCHITECTURE.md](../ARCHITECTURE.md); the house rules in
[CONVENTIONS.md](../CONVENTIONS.md).

## Layout

```
main.py                 entry point: --cli -> core/cli/, --job -> gui/job_cli.py, otherwise gui/app.py
core/                   the engine - no window code (see below); core/ops = command builders
core/tools.py           every tool's id, name, section and search words
gui/app.py              starts Qt: services, the QML singletons (App, Tools, Skin, Lang...), the window
gui/shell.py            the window's brain (QML's App): pages, status, files, keys, closing
gui/registry.py         which page class and QML file build each tool
gui/kit/                what pages are made of: Var, Page and its parts (FileBox, SaveBox, Log,
                        Job), EncoderBox, Compare, Preview, TimeRange, dialogs, popups
gui/qml/Main.qml        the window: sidebar, page area, status bar
gui/qml/Wb/             the QML library every page uses (Section, FormRow, Choice, Slider,
                        FileRow, OutputSection, RenderButton, LogView... - see its qmldir)
gui/pages/<section>/    one tool = foo.py (a Page subclass) + Foo.qml (its layout)
locale/<lang>.json      UI strings; locale/fragments/*.json = new English strings
bin/<platform>/         bundled tools (scripts/fetch_binaries.py); never committed
tests/                  pytest; tests/qt_harness.py drives the real window offscreen
packaging/              release.py (all packages), qt.py (the trimmed Qt), installers
```

## Golden rules for tools

1. **Never build a command by hand where a helper exists.** Use these:
   - `core.ffmpeg` for probing, timing, and running commands.
   - `core.encoders` for codec arguments.
   - `core.filters` for escaping paths and text inside filtergraphs.
2. **Never touch the window from a worker thread, never run a program on the UI
   thread.** Background work goes through `core.tasks.submit(fn, on_done=...,
   on_error=...)` (`on_done` runs on the UI thread); read values first and pass
   them in. Setting a `Var` from a worker is safe: it hands the change over. Programs start only
   through `core.proc` (tests enforce both).
3. **Every render goes through the queue**: `self.run_ffmpeg(...)` or
   `self.enqueue_render(...)`. That gives the user progress, a Cancel
   button, atomic outputs and error messages for free. Never spawn ffmpeg
   yourself, and never `taskkill /IM`.
4. **Never overwrite the input, and never silently overwrite anything.** Call
   `out = self.confirm_output(out, inputs=[src, ...])` right before
   rendering. It returns `None` when the user cancels.
5. **i18n is for display text only.** Never pass `t(...)` output to FFmpeg,
   and never compare a widget's displayed text with an English literal.
   Keep an internal key for every choice and map key → label for display (see
   [Choices](#choices-display-labels-vs-internal-values)).
6. **Paths must survive anything**, including spaces, quotes, brackets,
   commas, `%`, colons, non-ASCII names and Windows drive letters. Pass paths
   as separate argv items. Inside filters, use `core.filters.filter_path()`.
7. **Cross-platform by default.** Don't hard-code Windows-only fonts, paths or
   commands. Use `core.filters.find_font()`, `core.dialogs`,
   `core.hardware.reveal_file()` and `core.paths`.

## Core API cheat-sheet

### `core.ffmpeg`
```python
from core import ffmpeg as ff
info = ff.probe(path)                 # MediaInfo (cached); raises ff.ProbeError
info = ff.try_probe(path)             # or None
info.duration, info.width, info.height, info.fps, info.has_audio, info.has_video
info.video.codec / .pix_fmt / .bit_depth / .is_hdr / .rotation / .field_order
info.audio.codec / .sample_rate / .channels / .channel_layout
info.summary()                        # "1920×1080 · 29.97 fps · H264 · AAC stereo · 02:03"
ff.ffmpeg_path(), ff.ffprobe_path(), ff.ffplay_path()
ff.parse_time("1:02.5") -> 62.5      # accepts SS, MM:SS, HH:MM:SS(.ms), "," decimals
ff.format_time(62.5) -> "01:02.500"
ff.ts(62.5) -> "62.500"               # for -ss / -t / -to arguments
ff.grab_frame_png(path, t, width=640) # PNG bytes of one frame (frame-accurate)
ff.run(cmd, duration=..., on_line=..., on_progress=..., cancel=...)  # RunResult
ff.check(cmd, ...)                    # raises ff.CommandError / ff.CancelledError
ff.format_cmd(cmd)                    # copy-pasteable command line
```

### `core.encoders`
```python
from core import encoders as enc
v = enc.video("h264", "high", speed="balanced", hw="auto", ten_bit=False, container="mp4")
cmd = [ff.ffmpeg_path(), "-y", *v.pre_input, "-i", src, *v.vf_args("scale=-2:720"),
       *v.args, *enc.audio("aac", "192k", container="mp4"), out]
# quality: very_high|high|good|low|lowest (or legacy "Very High"...); speed: fastest..slowest
# codecs: h264 hevc av1 vp9 vp8 prores dnxhr ffv1 mpeg4 mjpeg; hw: auto|off|nvenc|qsv|vaapi|amf|videotoolbox
enc.two_pass_args(v.encoder, 1, passlog)   # target-size encodes (software encoders)
enc.audio_ok_for("mp4", "opus"); enc.default_audio_for("webm"); enc.audio_key_from_probe("aac")
enc.hw_available() / enc.working_hw_kinds()  # functional GPU encoder probe (cached)
```
`v.args` already contains `-pix_fmt` (yuv420p by default, so the output plays
everywhere), `-movflags +faststart` for MP4/MOV, and `-tag:v hvc1` for HEVC
in MP4. If you build a `-filter_complex` graph, append `v.filter_suffix` to
the final video chain. It's empty except with VAAPI.

### `core.filters`
```python
from core import filters as fl
fl.subtitles_filter(srt_path, force_style=fl.AssStyle(font="Inter", size=28).force_style())
fl.lut3d_filter(cube_path);  fl.movie_source(png_path)
fl.DrawText(textfile=fl.drawtext_text_file(user_text), font="Montserrat-Bold",
            fontsize=48, x="(w-text_w)/2", y="h-th-40", box=True,
            enable=fl.enable_between(1.0, 4.0)).filter()
fl.filter_value(any_text)   # escape any value for a filter option
fl.filter_path(path)        # escape a path for a filter option
fl.write_concat_list(paths, list_path)          # -f concat -safe 0 -i list_path
fl.write_ffmetadata(path, chapters=[(0, 5.0, "Intro"), ...], tags={...})
fl.find_font("Impact")      # bundled → system (fontconfig/Windows Fonts) → fallback
```

### `core.outputs`, `core.dialogs`, `core.paths`
```python
self.suggest_output(src, "trimmed", ".mp4")      # "<src dir>/<name>_trimmed.mp4", unique
out = self.confirm_output(out, inputs=[src])     # None => user cancelled (message shown)
src = self.pick_source("video")                  # native dialog on Linux, case-insensitive
out = self.pick_output("clip_trimmed.mp4", kind="video", ext=".mp4")
core.paths.temp_dir(), cache_dir(), data_dir(), config_dir(), models_dir()
```
File kinds: video, audio, media, image, visual, subtitle, lut, midi,
soundfont, font, preset, text, any.

### A tool page

A tool is a `Page` (gui/kit/page.py) and a QML file, joined in `gui/registry.py`.
The Python side holds the values and does the work; the QML only lays them out:

```python
class SharpenPage(Page):
    TOOL = ToolId.SHARPEN

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()                         # every Var is page.vars.src_var in QML
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)  # page.parts.src_row
        self.amount_var = DoubleVar(0.45)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "sharp"))
        self.main_action = self._render                    # Ctrl+S, the Render button
```
```qml
PageView {
    subtitle: qsTr("toolinfo.sharpen")
    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Slider { label: qsTr("sharpen.amount"); variable: page.vars.amount_var; from: 0.05; to: 1 }
    }
    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("sharpen.sharpen_2") }
    LogView { Layout.fillWidth: true; log: page.log }
}
```
- `Var`s (`StringVar`, `IntVar`, `DoubleVar`, `BooleanVar`) have `get`/`set`/`trace_add`;
  QML binds to `.value`. Anything else QML needs is a Qt `Property` or `Slot` on the page.
- Lay out with the Wb library only (`Section`, `FormRow`, `Choice`, ...): it keeps every
  page fitting a small window in long languages and right-to-left (`tests/gui/test_layout.py`).
- `qsTr("key")` looks the key up in `locale/` (gui/bridge.py); build text in JS with `Lang.t`.

### Rendering from a page
```python
self.run_ffmpeg(cmd, on_done=lambda rc: self.show_result(rc, out),
                duration=expected_output_seconds, output=out, inputs=[src])
# (gui/kit/common.py's render() does this for a page with one source and an EncoderBox)
```
- While the job runs, the page's `RenderButton` shows progress and works as a Cancel button;
  `page.log` gets FFmpeg's output.
- `on_done(rc)` gets 0 on success. After a cancel it gets a non-zero value,
  but `show_result` stays quiet.
- `show_result` shows FFmpeg's actual error text.

For multi-step jobs, use a worker function that accepts a context:
```python
def job(progress_cb, cancel_fn, ctx):
    tmp = ctx.tempdir()                                   # deleted afterwards
    ctx.span(0.0, 0.5).run(cmd1, duration=d)              # raises on failure/cancel
    ctx.span(0.5, 1.0).run(cmd2, duration=d)
    return 0
self.enqueue_render("Crossfader", out, work=job, inputs=[...],
                    hooks=Hooks(on_complete=lambda tid, rc: ...))   # core.queue_manager.Hooks
```

### Threads and the UI
```python
tasks.submit(partial(work, path), on_done=show, on_error=fail)   # core.tasks
core.ui.call_soon(fn)                                # run fn on the UI thread, from any thread
self.after(250, fn); core.ui.after_cancel(job)       # timers (debounce a slider)
capabilities.peek("vulkan", False)                   # never blocks (core.capabilities)
proc.run([exe, "--version"], timeout=10)             # core.proc: a ProcResult
```

### Loading files
Override `load_file(path) -> bool`. The window calls it for drag-and-drop,
File > Open and recent files; accept the file only if your page can use it.
A page with a second file box (subtitles, music) says so with the box's `kind`
and `drops`, and `gui/kit/drop_route.py` sends a dropped file to the right box.

### Choices: display labels vs internal values
```python
METHODS = Labels("sharpen.methods", {"cas": "Smart sharpen (CAS)", "unsharp": "Unsharp mask"})
self.method_var = StringVar(METHODS["cas"])               # shows the translated label
key = next(k for k, v in METHODS.items() if v == self.method_var.get())   # compare keys
```
`Labels` and `Choices` (core.i18n) are translated and checked by `scripts/harvest_strings.py`.

## Strings

New English strings go into **your own** fragment file,
`locale/fragments/<group>.json`, as `{"key": "English text"}`. They are
loaded automatically and merged into `en_US.json` at release time.
Don't edit `locale/<lang>.json` directly; the translation pass handles
those files.

## Testing

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q -n auto               # everything (the window runs offscreen)
.venv/bin/python -m pytest -q tests/gui/test_sharpen.py
.venv/bin/python devtools/qt_shot.py shot.png sharpen --file clip.mp4   # a screenshot of a page
```
- `tests/qt_harness.py` builds the real window offscreen with Qt's software renderer,
  stubs every dialog and records every message. See its docstring.
- Fixtures in `tests/conftest.py`: `media` (synthetic test clips), `qt` (the harness:
  `qt.open(tool)`, `qt.click(...)`, `qt.wait_idle()`, `qt.messages(...)`) and `outdir`.
- Every page should have an end-to-end test: open it, load a file, set options,
  render, wait with `qt.wait_idle()`, and check the output with `ff.probe`.
- `tests/gui/test_settings_parity.py` checks each page still has 1.4's settings
  (recorded in `tests/settings_14/`).

## Making a release

1. Set the version in `core/__init__.py` (`APP_VERSION`) and `pyproject.toml`, add it to
   `CHANGELOG.md` and to `packaging/linux/io.github.ffmpeg_workbench.FFmpegWorkbench.metainfo.xml`.
2. Fetch the pinned tools for each platform (checked against `scripts/binaries.lock.json`):
   `python scripts/fetch_binaries.py --platform linux-x64` and `--platform windows-x64`.
   `--refresh` resolves newer versions into the lock file first.
3. Linux packages (Debian and Ubuntu `.deb`, Arch and Fedora `.tar.gz`):
   `python packaging/release.py --linux` (needs Python 3.14+ to run, and podman or docker).
   They include `bin/linux-x64`, the add-ons from `packaging/bundled-libs.txt`, Qt (PySide6,
   trimmed to what the app uses by `packaging/qt.py`: the wheels' files are listed in
   `packaging/qt-libs-*.txt` and `qt-addons-*.txt`; when moving to a newer PySide6 run the app's
   tests and update those lists) and their own Python in `/opt/ffmpeg-workbench/python`: CPython
   from python-build-standalone (pinned with SHA-256 in `LINUX_PYTHON` in `release.py`). X11
   libraries Qt needs that older or minimal systems lack go into `python/lib/fallback` (from
   Debian 11 packages, SHA-pinned in `qt.py`) and are used only when the system has none.
   Qt needs glibc 2.34, so the packages run on distributions from 2022 on. Try them in
   containers before publishing, including ones with no Python at all, e.g.
   `podman run --rm -v ./dist/release:/r:Z debian:12 sh -c "apt update && apt install -y /r/*debian*.deb && ffmpeg-workbench --cli tools"`.
4. Windows installer: `python packaging/release.py --windows --python-embed DIR --iscc "ISCC.exe"`.
   DIR is python.org's embeddable package (`python-3.14.x-embed-amd64.zip`, checked against the
   SHA-256 python.org publishes). Replace `python314._pth` with these lines: `python314.zip`, `.`,
   `Lib`, `../libs`, `..`, `import site`. Qt for Windows goes into `app\libs`.
   On Linux, Inno Setup runs under Wine:
   `--iscc "wine '<prefix>/drive_c/users/<you>/AppData/Local/Programs/Inno Setup 7/ISCC.exe'"`.
   The installer keeps the AppId of earlier releases, so it upgrades them in place, and it
   replaces the `python` folder as a whole.
   Both `--linux` and `--windows` also make the portable download for that system (a `.tar.gz`
   and a `.zip`): the app at the top of one folder with its Python in `python/`, a start script,
   and `portable.txt`, which makes `core/paths.py` keep all user data in `userdata/` there.
5. Everything lands in `dist/release/` with its SHA-256 printed; upload those files to the GitHub release.
