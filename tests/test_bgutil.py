"""PO tokens (core/bgutil.py), the person's own login (core/browsers.py,
core/ytdlp.login_args) and the Video Downloader's "Sign-in & bot checks" page."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tarfile
import zipfile

import pytest

from core import bgutil, browsers, settings, ytdlp


@pytest.fixture(autouse=True)
def login_settings():
    """Each test starts with PO tokens on and no login, and leaves it so."""
    settings.YTDLP_PO_TOKENS.set(True)
    settings.YTDLP_COOKIES_FILE.set("")
    settings.YTDLP_COOKIES_BROWSER.set("")
    yield
    settings.YTDLP_PO_TOKENS.set(True)
    settings.YTDLP_COOKIES_FILE.set("")
    settings.YTDLP_COOKIES_BROWSER.set("")


def _touch(path, data: bytes = b"x") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def make_copy(root, version: str = "2.0.2") -> bgutil.Install:
    """A complete-looking copy of bgutil in *root*."""
    install = bgutil.Install(str(root))
    _touch(install.script)
    _touch(
        os.path.join(
            install.plugins, bgutil.PLUGIN_NAME, "yt_dlp_plugins", "extractor",
            "getpot_bgutil_script.py",
        )
    )  # fmt: skip
    _touch(
        os.path.join(install.server, "node_modules", "canvas", "build", "Release", "canvas.node")
    )
    _touch(os.path.join(install.server, "deno.json"), bgutil.DENO_JSON.encode())
    _touch(os.path.join(install.server, "package.json"), json.dumps({"version": version}).encode())
    _touch(os.path.join(install.server, "package-lock.json"), b'{"lock": 1}')
    return install


@pytest.fixture
def copies(tmp_path, monkeypatch):
    """bgutil looks for copies in tmp_path/user and tmp_path/bundled."""
    user, bundled = tmp_path / "user", tmp_path / "bundled"
    monkeypatch.setattr(bgutil, "_candidates", lambda: [str(user), str(bundled)])
    return user, bundled


# ── finding a copy, and yt-dlp's options ─────────────────────────────────────


def test_the_newest_complete_copy_is_used(copies):
    user, bundled = copies
    assert bgutil.locate() is None
    make_copy(bundled, "2.0.2")
    assert bgutil.locate() == bgutil.Install(str(bundled))
    make_copy(user, "2.1.0")
    assert bgutil.locate() == bgutil.Install(str(user))
    make_copy(user, "1.9.0")  # an old update loses to a newer app's own copy
    assert bgutil.locate() == bgutil.Install(str(bundled))
    os.remove(bgutil.Install(str(bundled)).script)  # broken: not used
    assert bgutil.locate() == bgutil.Install(str(user))


def test_ytdlp_gets_the_plugin_only_while_po_tokens_are_on(copies):
    user, _bundled = copies
    assert bgutil.ytdlp_args() == []  # no copy
    install = make_copy(user)
    assert bgutil.ytdlp_args() == [
        "--plugin-dirs",
        install.plugins,
        "--extractor-args",
        f"youtubepot-bgutilscript:server_home={install.server}",
    ]
    settings.YTDLP_PO_TOKENS.set(False)
    assert bgutil.ytdlp_args() == []


def test_every_online_ytdlp_run_gets_the_tokens_and_the_login(copies, tmp_path, monkeypatch):
    from core import network

    monkeypatch.setattr(network, "build_yt_dlp_args", lambda url="": [])
    monkeypatch.setattr(network, "wrapper_prefix", lambda: [])
    install = make_copy(copies[0])
    jar = tmp_path / "cookies.txt"
    jar.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    settings.YTDLP_COOKIES_FILE.set(str(jar))
    argv = ytdlp.base_argv("yt-dlp")
    assert argv[argv.index("--plugin-dirs") + 1] == install.plugins
    assert argv[argv.index("--cookies") + 1] == str(jar)
    assert "--plugin-dirs" not in ytdlp.base_argv("yt-dlp", network=False)  # e.g. --version
    settings.YTDLP_COOKIES_BROWSER.set("firefox:/home/someone/.mozilla/firefox")
    argv = ytdlp.base_argv("yt-dlp")
    assert "--cookies" not in argv  # yt-dlp would write the browser's cookies into the file
    assert argv[argv.index("--cookies-from-browser") + 1].startswith("firefox:")
    shown = ytdlp.redact(argv)
    assert "/home/someone" not in " ".join(shown)


def test_a_missing_cookies_file_is_left_out(tmp_path):
    settings.YTDLP_COOKIES_FILE.set(str(tmp_path / "gone.txt"))
    assert ytdlp.login_args() == []


# ── putting a copy together ──────────────────────────────────────────────────


def _zip(path, files: dict[str, bytes]) -> str:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return str(path)


def _tar(path, files: dict[str, bytes]) -> str:
    with tarfile.open(path, "w:gz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return str(path)


def test_the_plugin_and_the_script_come_out_of_the_release(tmp_path):
    root = tmp_path / "copy"
    plugin = _zip(
        tmp_path / "p.zip",
        {
            "yt_dlp_plugins/extractor/getpot_bgutil_script.py": b"# plugin",
            "../evil.py": b"no",
            "README.md": b"not needed",
        },
    )
    source = _tar(
        tmp_path / "s.tar.gz",
        {
            "Brainicism-bgutil-abc/LICENSE": b"GPL",
            "Brainicism-bgutil-abc/server/src/generate_once.ts": b"// script",
            "Brainicism-bgutil-abc/server/package.json": b"{}",
            "Brainicism-bgutil-abc/server/package-lock.json": b"{}",
            "Brainicism-bgutil-abc/server/Dockerfile": b"not needed",
            "Brainicism-bgutil-abc/server/../../escape": b"no",
        },
    )
    bgutil.extract_plugin(plugin, str(root))
    bgutil.extract_server(source, str(root))
    found = sorted(_rel(os.path.join(d, f), root) for d, _s, fs in os.walk(root) for f in fs)
    assert found == sorted(
        [
            "plugins/bgutil-ytdlp-pot-provider/yt_dlp_plugins/extractor/getpot_bgutil_script.py",
            "server/LICENSE",
            "server/package-lock.json",
            "server/package.json",
            "server/src/generate_once.ts",
        ]
    )
    assert not (tmp_path / "evil.py").exists() and not (tmp_path / "escape").exists()


def _rel(path, root) -> str:
    return os.path.relpath(path, root).replace(os.sep, "/")


def test_finishing_the_packages_leaves_no_links_or_extras(tmp_path):
    server = tmp_path / "server"
    modules = server / "node_modules"
    _touch(modules / "axios" / "index.js")
    _touch(modules / "axios" / "index.js.map")
    _touch(modules / "axios" / "index.d.ts")
    _touch(modules / ".bin" / "tool")
    with contextlib.suppress(OSError):  # Windows allows links only in Developer Mode
        os.symlink(modules / "axios", modules / "linked")
    _touch(
        modules / "canvas" / "package.json", json.dumps({"binary": {"napi_versions": [7]}}).encode()
    )
    canvas = _tar(
        tmp_path / "canvas.tar.gz",
        {"build/Release/canvas.node": b"lib", "build/Release/libcairo.so.2": b"lib", "../x": b"no"},
    )
    bgutil.finish_server(str(server), canvas)
    left = sorted(_rel(os.path.join(d, f), server) for d, _s, fs in os.walk(server) for f in fs)
    assert left == [
        "deno.json",
        "node_modules/axios/index.js",
        "node_modules/canvas/build/Release/canvas.node",
        "node_modules/canvas/build/Release/libcairo.so.2",
        "node_modules/canvas/package.json",
    ]
    assert json.loads((server / "deno.json").read_text()) == {
        "nodeModulesDir": "manual",
        "lock": False,
    }


def test_canvas_comes_from_the_version_the_lock_pins(tmp_path):
    lock = {"packages": {"node_modules/canvas": {"version": "3.2.3"}}}
    _touch(tmp_path / "package-lock.json", json.dumps(lock).encode())
    assert bgutil.canvas_asset(str(tmp_path), "linux-x64") == (
        "v3.2.3",
        "canvas-v3.2.3-napi-v7-linux-x64.tar.gz",
    )
    assert bgutil.canvas_asset(str(tmp_path), "windows-x64")[1].endswith("-win32-x64.tar.gz")


def test_npm_installs_exactly_the_locked_production_packages():
    argv = bgutil.npm_argv("/x/deno", "windows-x64")
    assert argv[:4] == ["/x/deno", "run", "-A", f"npm:{bgutil.NPM}"]
    assert {"ci", "--omit=dev", "--ignore-scripts", "--os=win32", "--cpu=x64"} <= set(argv)
    env = bgutil.npm_env({"PATH": "/bin"}, "/cache")
    assert env["npm_config_cache"] == os.path.join("/cache", "npm") and env["PATH"] == "/bin"


def test_the_script_runs_with_the_plugins_permissions(tmp_path):
    install = bgutil.Install(str(tmp_path))
    argv = bgutil.script_argv("deno", install, "/c", "--version")
    modules = os.path.join(install.server, "node_modules")
    assert f"--allow-ffi={modules}" in argv and argv[-2:] == [install.script, "--version"]
    assert bgutil.script_env({}, "/c")["XDG_CACHE_HOME"] == "/c"


# ── updating ─────────────────────────────────────────────────────────────────


class FakeNet:
    """GitHub and npm as the updater sees them."""

    def __init__(self, tmp_path, tag: str = "v2.1.0", lock: bytes = b'{"lock": 1}') -> None:
        self.tmp = tmp_path
        self.tag = tag
        self.lock = lock
        self.npm_runs = 0
        self.release = {
            "tag_name": tag,
            "tarball_url": "https://api.github.com/tarball",
            "assets": [
                {
                    "name": bgutil.PLUGIN_ZIP,
                    "browser_download_url": "https://x/p.zip",
                    "digest": "sha256:" + "a" * 64,
                }
            ],
        }

    def get_json(self, url):
        if url.startswith(bgutil.CANVAS_API):
            name = "canvas-v3.2.3-napi-v7-linux-x64.tar.gz"
            return {
                "assets": [
                    {
                        "name": name,
                        "browser_download_url": "https://x/c",
                        "digest": "sha256:" + "b" * 64,
                    }
                ]
            }
        return self.release

    def download(self, url, dest, sha, log):
        if url.endswith("p.zip"):
            _zip(dest, {"yt_dlp_plugins/extractor/getpot_bgutil_script.py": b"#"})
        elif url.endswith("tarball"):
            version = json.dumps({"version": self.tag.lstrip("v")}).encode()
            _tar(
                dest,
                {
                    "top/server/src/generate_once.ts": b"//",
                    "top/server/package.json": version,
                    "top/server/package-lock.json": self.lock,
                },
            )
        else:
            _tar(dest, {"build/Release/canvas.node": b"lib"})

    def run(self, argv, **kw):
        from core.proc import ProcResult

        if "ci" in argv:
            self.npm_runs += 1
            _touch(os.path.join(kw["cwd"], "node_modules", "canvas", "package.json"), b"{}")
            return ProcResult(tuple(argv), 0, "", "", 0.0)
        return ProcResult(tuple(argv), 0, self.tag.lstrip("v") + "\n", "", 0.0)


@pytest.fixture
def updating(tmp_path, monkeypatch, copies):
    from core import hardware, proc, updater

    net = FakeNet(tmp_path)
    tools = tmp_path / "user-tools"
    monkeypatch.setattr(updater, "offline", lambda: False)
    monkeypatch.setattr(updater, "get_json", net.get_json)
    monkeypatch.setattr(updater, "download", net.download)
    monkeypatch.setattr(proc, "run", net.run)
    monkeypatch.setattr(hardware, "user_tools_dir", lambda: str(tools))
    monkeypatch.setattr(hardware, "find_binary", lambda name: "/x/deno")
    monkeypatch.setattr(hardware, "platform_tag", lambda: "linux-x64")
    monkeypatch.setattr(bgutil, "_candidates", lambda: [str(tools / "bgutil"), str(copies[1])])
    return net, tools


def test_an_update_reuses_the_packages_when_the_list_is_unchanged(updating):
    net, tools = updating
    make_copy(updating[1].parent / "bundled", "2.0.2")
    log: list[str] = []
    assert bgutil.update(log.append)
    assert net.npm_runs == 0  # same package-lock.json: node_modules copied
    new = bgutil.locate()
    assert new is not None and new.root == str(tools / "bgutil") and new.version == "2.1.0"
    assert os.path.isfile(
        os.path.join(new.server, "node_modules", "canvas", "build", "Release", "canvas.node")
    )
    assert not os.path.exists(str(tools / "bgutil.new"))
    assert bgutil.update(log.append) and net.npm_runs == 0  # already newest: nothing to do


def test_an_update_installs_new_packages_and_canvas(updating):
    net, tools = updating
    make_copy(tools.parent / "bundled", "2.0.2")
    net.lock = json.dumps({"packages": {"node_modules/canvas": {"version": "3.2.3"}}}).encode()
    assert bgutil.update(lambda _m: None)
    assert net.npm_runs == 1
    new = bgutil.locate()
    assert new is not None and new.version == "2.1.0" and new.complete()


def test_a_failed_update_keeps_the_working_copy(updating, monkeypatch):
    _net, tools = updating
    bundled = make_copy(tools.parent / "bundled", "2.0.2")
    from core import proc
    from core.proc import ProcResult

    monkeypatch.setattr(proc, "run", lambda argv, **kw: ProcResult(tuple(argv), 1, "", "boom", 0.0))
    log: list[str] = []
    assert not bgutil.update(log.append)
    assert bgutil.locate() == bundled and "❌" in log[-1]
    assert not os.path.exists(str(tools / "bgutil.new"))


def test_the_background_check_follows_the_settings(updating, monkeypatch):
    from core import updater

    _net, tools = updating
    make_copy(tools.parent / "bundled", "2.0.2")
    monkeypatch.setattr(updater, "checks_enabled", lambda: False)
    assert not bgutil.auto_update(lambda _m: None)  # automatic checks off
    monkeypatch.setattr(updater, "checks_enabled", lambda: True)
    settings.YTDLP_PO_TOKENS.set(False)
    assert not bgutil.auto_update(lambda _m: None)  # PO tokens off
    settings.YTDLP_PO_TOKENS.set(True)
    assert bgutil.auto_update(lambda _m: None)
    assert not bgutil.auto_update(lambda _m: None)  # up to date now


# ── browsers and cookies files ───────────────────────────────────────────────


def test_browsers_with_a_login_are_found(tmp_path):
    home = tmp_path / "home"
    _touch(home / ".mozilla/firefox/abc.default-release/cookies.sqlite")
    _touch(home / ".var/app/io.gitlab.librewolf-community/.librewolf/x.default/cookies.sqlite")
    _touch(home / ".config/google-chrome/Default/Network/Cookies")
    _touch(home / "snap/chromium/common/chromium/Default/Cookies")
    (home / ".config/BraveSoftware/Brave-Browser").mkdir(parents=True)  # installed, never used
    found = browsers.find({"HOME": str(home)}, windows=False)
    assert [b.name for b in found] == [
        "Firefox",
        "LibreWolf (Flatpak)",
        "Chrome",
        "Chromium (Snap)",
    ]
    assert found[0].arg == f"firefox:{home / '.mozilla/firefox'}"
    assert found[2].arg.startswith("chrome:") and not any(b.locked for b in found)
    assert browsers.name_of(found[1].arg, found) == "LibreWolf (Flatpak)"
    assert browsers.name_of("vivaldi:/gone", found) == "Vivaldi"


def test_on_windows_the_chrome_family_is_marked_locked(tmp_path):
    env = {"APPDATA": str(tmp_path / "Roaming"), "LOCALAPPDATA": str(tmp_path / "Local")}
    _touch(tmp_path / "Roaming/Mozilla/Firefox/Profiles/x.default/cookies.sqlite")
    _touch(tmp_path / "Local/Microsoft/Edge/User Data/Default/Network/Cookies")
    found = browsers.find(env, windows=True)
    assert [(b.name, b.locked) for b in found] == [("Firefox", False), ("Edge", True)]


def test_only_cookies_files_are_taken(tmp_path):
    from tabs.kit.youtube_login import is_cookies_file

    netscape = tmp_path / "a.txt"
    netscape.write_text("# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tX\ty\n")
    bare = tmp_path / "b.txt"
    bare.write_text(".youtube.com\tTRUE\t/\tTRUE\t0\tX\ty\n")
    notes = tmp_path / "c.txt"
    notes.write_text("my shopping list\n")
    video = tmp_path / "d.mp4"
    video.write_bytes(b"\0")
    assert is_cookies_file(str(netscape)) and is_cookies_file(str(bare))
    assert not is_cookies_file(str(notes)) and not is_cookies_file(str(video))


@pytest.mark.gui
def test_the_downloader_page_sets_the_login_for_every_run(ui, tmp_path, monkeypatch):
    from core.tools import ToolId, spec

    home = tmp_path / "home"
    _touch(home / ".mozilla/firefox/p.default/cookies.sqlite")
    real_find = browsers.find

    def find_in_fake_home() -> list[browsers.Browser]:  # the Linux layout, on any system
        return real_find({"HOME": str(home)}, windows=False)

    monkeypatch.setattr(browsers, "find", find_in_fake_home)
    tab = ui.open(spec(ToolId.VIDEO_DOWNLOADER).name)
    panel = tab.settings.login
    panel.find_browsers(announce=False)  # the page may have looked before HOME was changed
    fake = f"firefox:{home / '.mozilla/firefox'}"
    ui.wait_for(lambda: fake in panel._args.values(), timeout=10)
    panel._browser_var.set("Firefox")
    panel._browser_chosen()
    assert settings.YTDLP_COOKIES_BROWSER.get() == f"firefox:{home / '.mozilla/firefox'}"
    jar = tmp_path / "cookies.txt"
    jar.write_text("# Netscape HTTP Cookie File\n")
    assert tab.load_file(str(jar))  # dropped on the page
    assert settings.YTDLP_COOKIES_FILE.get() == str(jar)
    assert settings.YTDLP_COOKIES_BROWSER.get() == ""  # one login at a time
    assert not tab.load_file(str(tmp_path))
    panel._po_var.set(False)
    panel._po_changed()
    assert settings.YTDLP_PO_TOKENS.get() is False


@pytest.mark.skipif(
    os.environ.get("CROSSFADER_LIVE_YOUTUBE") != "1",
    reason="talks to YouTube: set CROSSFADER_LIVE_YOUTUBE=1",
)
def test_live_the_bundled_copy_makes_a_token(tmp_path):
    """The bundled bgutil, run by the bundled Deno, answers --version."""
    from core.hardware import find_binary

    install = bgutil.locate()
    deno = find_binary("deno")
    assert install is not None and deno
    assert bgutil.verify(install, deno, install.version) == install.version


# ── automatic updates (shell/versions.py) ────────────────────────────────────


class _Bar:
    def __init__(self) -> None:
        from types import SimpleNamespace

        self.skin = {k: k for k in ("fgdim", "orange", "green", "red")}
        self.texts: list[str] = []
        self.ytdlp = SimpleNamespace(config=lambda **kw: self.texts.append(kw.get("text", "")))


@pytest.fixture
def versions(monkeypatch):
    """ToolVersions with the window, workers and network faked."""
    from core import tasks, updater
    from shell import versions as v

    ran: list[str] = []

    def submit(fn, on_done=None, **_kw):
        name = getattr(fn, "func", fn).__name__
        ran.append(name)
        result = None if name in ("auto_update", "_install") else fn()
        if on_done is not None:
            on_done(result if name not in ("auto_update",) else False)

    monkeypatch.setattr(tasks, "submit", submit)
    monkeypatch.setattr(updater, "checks_enabled", lambda: True)
    monkeypatch.setattr(updater, "latest_ytdlp_release", lambda force=False: "2026.12.01")
    tv = v.ToolVersions(None, _Bar(), lambda *a: None)  # pyright: ignore[reportArgumentType]
    return tv, ran


def test_a_newer_ytdlp_installs_itself_once_a_session(versions, monkeypatch):
    from core import updater

    tv, ran = versions
    monkeypatch.setattr(updater, "replaceable", lambda path: True)
    tv.set_ytdlp("2026.11.23", "/app/bin/yt-dlp")
    assert ran.count("_install") == 1 and "auto_update" not in ran  # bgutil comes with yt-dlp
    tv.set_ytdlp("2026.11.23", "/app/bin/yt-dlp")
    assert ran.count("_install") == 1  # not again this session


def test_a_ytdlp_the_person_installed_is_only_offered(versions, monkeypatch):
    from core import updater

    tv, ran = versions
    monkeypatch.setattr(updater, "replaceable", lambda path: False)
    tv.set_ytdlp("2026.11.23", "/usr/bin/yt-dlp")
    assert "_install" not in ran and "auto_update" in ran  # bgutil still checked
    assert any("2026.12.01" in text for text in tv._bar.texts)  # the update is offered


def test_no_automatic_updates_when_checks_are_off(versions, monkeypatch):
    from core import updater

    tv, ran = versions
    monkeypatch.setattr(updater, "checks_enabled", lambda: False)
    tv.set_ytdlp("2026.11.23", "/app/bin/yt-dlp")
    assert "_install" not in ran and "auto_update" not in ran


def test_only_the_apps_own_ytdlp_is_replaceable(tmp_path, monkeypatch):
    from core import hardware, updater

    monkeypatch.setattr(updater, "user_tools_dir", lambda: str(tmp_path / "tools"))
    assert updater.replaceable(os.path.join(hardware.APP_ROOT, "bin", "linux-x64", "yt-dlp"))
    assert updater.replaceable(str(tmp_path / "tools" / "yt-dlp"))
    assert not updater.replaceable("/usr/bin/yt-dlp")
