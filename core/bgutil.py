"""
core/bgutil.py - bgutil-ytdlp-pot-provider: YouTube's proof-of-origin ("PO")
tokens for yt-dlp, made on this computer.

YouTube asks some connections to "Sign in to confirm you're not a bot".  A web
browser proves itself with PO tokens; this yt-dlp plugin (GPL-3.0, by
Brainicism and contributors) makes them by running Google's BotGuard script
in the bundled Deno, so yt-dlp's requests carry them too.  It signs nothing
in and unlocks nothing: age-restricted, private and members-only videos still
need an account that may watch them.

Layout (bundled as ``bin/<platform>/bgutil``; updates go to the per-user tools
folder, and the newer of the two is used)::

    bgutil/plugins/bgutil-ytdlp-pot-provider/yt_dlp_plugins/extractor/*.py   the yt-dlp plugin
    bgutil/server/src/generate_once.ts                                       the token script
    bgutil/server/node_modules/                                              its npm packages
    bgutil/server/package.json, package-lock.json, deno.json, LICENSE

The npm packages come from the release's ``package-lock.json`` (npm checks
their integrity hashes), installed by npm run in Deno - so no Node.js - with
no install scripts and in npm's flat layout (no links, which Windows archives
can't hold).  canvas's native library comes from its published prebuilt
archive, checked against the SHA-256 GitHub lists for it.

yt-dlp runs the script with Deno when it needs a token ("script" mode: no
server is left running).  A bgutil HTTP server the person runs themselves
(port 4416) is preferred by the plugin when there is one.

The functions that put a copy together (:func:`extract_plugin`,
:func:`extract_server`, :func:`npm_argv`, :func:`canvas_asset`,
:func:`finish_server`) are shared with ``scripts/fetch_binaries.py``, which
builds the bundled copy: they import only the standard library.
"""

from __future__ import annotations

import http.client
import json
import logging
import os
import re
import shutil
import tarfile
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger("crossfader.bgutil")
Log = Callable[[str], None]

REPO = "Brainicism/bgutil-ytdlp-pot-provider"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
CANVAS_API = "https://api.github.com/repos/Automattic/node-canvas/releases/tags/"
PLUGIN_ZIP = "bgutil-ytdlp-pot-provider.zip"
PLUGIN_NAME = "bgutil-ytdlp-pot-provider"
#: the npm that installs the packages (run by Deno)
NPM = "npm@10.9.2"
#: canvas's name for each platform the app ships for
CANVAS_PLATFORM = {"linux-x64": "linux-x64", "windows-x64": "win32-x64"}
#: npm's name for each (so the Windows copy can be put together on Linux)
NPM_PLATFORM = {"linux-x64": ("linux", "x64"), "windows-x64": ("win32", "x64")}
#: Deno: use node_modules as it is, and never write a lock file (the folder may be read-only)
DENO_JSON = '{\n  "nodeModulesDir": "manual",\n  "lock": false\n}\n'
_SERVER_FILES = ("src/", "package.json", "package-lock.json")
_PRUNE = (".map", ".d.ts", ".d.mts", ".d.cts")


@dataclass(frozen=True, slots=True)
class Install:
    """One copy of bgutil (a folder laid out as above)."""

    root: str

    @property
    def plugins(self) -> str:
        """What yt-dlp's ``--plugin-dirs`` takes."""
        return os.path.join(self.root, "plugins")

    @property
    def server(self) -> str:
        """The plugin's ``server_home``."""
        return os.path.join(self.root, "server")

    @property
    def script(self) -> str:
        return os.path.join(self.server, "src", "generate_once.ts")

    @property
    def version(self) -> str:
        try:
            with open(os.path.join(self.server, "package.json"), encoding="utf-8") as fh:
                return str(json.load(fh).get("version", ""))
        except (OSError, ValueError):
            return ""

    def complete(self) -> bool:
        plugin = os.path.join(
            self.plugins, PLUGIN_NAME, "yt_dlp_plugins", "extractor", "getpot_bgutil_script.py"
        )
        canvas = os.path.join(self.server, "node_modules", "canvas", "build", "Release")
        deno_json = os.path.join(self.server, "deno.json")
        return all(os.path.exists(p) for p in (self.script, plugin, canvas, deno_json))


def version_tuple(version: str | None) -> tuple[int, ...]:
    """``"v2.0.2"`` -> ``(2, 0, 2)`` (empty for no version)."""
    return tuple(int(x) for x in re.findall(r"\d+", version or ""))


def _candidates() -> list[str]:
    from core.hardware import APP_ROOT, platform_tag, user_tools_dir

    user = user_tools_dir()
    bundled = os.path.join(APP_ROOT, "bin", platform_tag(), "bgutil")
    return [os.path.join(user, "bgutil"), bundled] if user else [bundled]


def locate() -> Install | None:
    """The newest complete copy (the updated one wins a tie), or None."""
    found = [i for i in map(Install, _candidates()) if i.complete()]
    return max(found, key=_version_key, default=None)


def _version_key(install: Install) -> tuple[int, ...]:
    return version_tuple(install.version)


def ytdlp_args() -> list[str]:
    """yt-dlp options that load the plugin (none when PO tokens are switched off
    or there is no copy)."""
    from core import settings

    if not settings.YTDLP_PO_TOKENS.get():
        return []
    install = locate()
    if install is None:
        return []
    return [
        "--plugin-dirs",
        install.plugins,
        "--extractor-args",
        f"youtubepot-bgutilscript:server_home={install.server}",
    ]


# ── Putting a copy together (also used by scripts/fetch_binaries.py) ─────────


def _safe(name: str) -> str:
    """An archive member's path, or "" when it would leave the folder."""
    name = name.replace("\\", "/")
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if name.startswith("/") or ".." in parts or (parts and ":" in parts[0]):
        return ""
    return "/".join(parts)


def _write(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def extract_plugin(zip_path: str, root: str) -> None:
    """The release's plugin zip into ``root/plugins/bgutil-ytdlp-pot-provider``."""
    dest = os.path.join(root, "plugins", PLUGIN_NAME)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = _safe(info.filename)
            if name.startswith("yt_dlp_plugins/") and not info.is_dir():
                _write(os.path.join(dest, name), zf.read(info))


def _server_target(member: str, server: str) -> str:
    """Where a source-archive member goes in *server* ("" for files not needed)."""
    parts = member.split("/", 1)
    rel = _safe(parts[1]) if len(parts) == 2 else ""
    if rel == "LICENSE":
        return os.path.join(server, "LICENSE")
    if rel.startswith("server/") and rel[len("server/") :].startswith(_SERVER_FILES):
        return os.path.join(server, rel[len("server/") :])
    return ""


def extract_server(tarball: str, root: str) -> None:
    """The token script, its package lists and the licence from the release's
    source archive into ``root/server``."""
    server = os.path.join(root, "server")
    with tarfile.open(tarball, "r:gz") as tf:
        for member in tf.getmembers():
            target = _server_target(member.name, server) if member.isfile() else ""
            fh = tf.extractfile(member) if target else None
            if fh is not None:
                _write(target, fh.read())


def npm_argv(deno: str, plat: str) -> list[str]:
    """npm installing exactly package-lock.json's production packages for
    *plat* (run in the server folder)."""
    os_name, cpu = NPM_PLATFORM[plat]
    return [
        deno,
        "run",
        "-A",
        f"npm:{NPM}",
        "ci",
        "--omit=dev",
        "--ignore-scripts",
        "--no-audit",
        "--no-fund",
        "--loglevel=error",
        f"--os={os_name}",
        f"--cpu={cpu}",
    ]


def npm_env(base: Mapping[str, str], cache: str) -> dict[str, str]:
    """*base* plus npm and Deno kept quiet, with npm's cache in *cache*."""
    env = dict(base)
    env.update(
        {
            "npm_config_cache": os.path.join(cache, "npm"),
            "npm_config_update_notifier": "false",
            "DENO_NO_UPDATE_CHECK": "1",
            "DENO_NO_PROMPT": "1",
            "NO_COLOR": "1",
        }
    )
    return env


def canvas_asset(server: str, plat: str) -> tuple[str, str]:
    """(release tag, archive name) of canvas's prebuilt library for *plat*, for
    the canvas version package-lock.json pins."""
    with open(os.path.join(server, "package-lock.json"), encoding="utf-8") as fh:
        version = str(json.load(fh)["packages"]["node_modules/canvas"]["version"])
    napi = 7
    try:
        with open(os.path.join(server, "node_modules", "canvas", "package.json"), "rb") as fh:
            napi = int(json.load(fh)["binary"]["napi_versions"][0])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        pass  # before npm has run: canvas 3 builds for N-API 7
    return f"v{version}", f"canvas-v{version}-napi-v{napi}-{CANVAS_PLATFORM[plat]}.tar.gz"


def _prune(folder: str) -> None:
    """No links (Windows archives can't hold them), npm's .bin, or type and map files."""
    shutil.rmtree(os.path.join(folder, ".bin"), ignore_errors=True)
    for dirpath, dirs, files in os.walk(folder):
        for name in [d for d in dirs if os.path.islink(os.path.join(dirpath, d))]:
            os.remove(os.path.join(dirpath, name))
            dirs.remove(name)
        for name in files:
            path = os.path.join(dirpath, name)
            if os.path.islink(path) or name.endswith(_PRUNE):
                os.remove(path)


def finish_server(server: str, canvas_tar: str) -> None:
    """After npm: canvas's native library in place, the extras removed, and
    Deno told to use node_modules as it is."""
    modules = os.path.join(server, "node_modules")
    _prune(modules)
    canvas = os.path.join(modules, "canvas")
    with tarfile.open(canvas_tar, "r:gz") as tf:
        for member in tf.getmembers():
            name = _safe(member.name)
            fh = tf.extractfile(member) if member.isfile() and name.startswith("build/") else None
            if fh is not None:
                _write(os.path.join(canvas, name), fh.read())
    with open(os.path.join(server, "deno.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(DENO_JSON)


def script_argv(deno: str, install: Install, cache: str, *args: str) -> list[str]:
    """The token script run as the plugin runs it (the same Deno permissions)."""
    modules = os.path.join(install.server, "node_modules")
    mine = os.path.join(cache, PLUGIN_NAME)
    return [
        deno,
        "run",
        "--allow-env",
        "--allow-net",
        f"--allow-ffi={modules}",
        f"--allow-write={mine}",
        f"--allow-read={mine},{modules}",
        install.script,
        *args,
    ]


def script_env(base: Mapping[str, str], cache: str) -> dict[str, str]:
    """The script keeps its token cache in *cache*/bgutil-ytdlp-pot-provider."""
    env = dict(base)
    env.update({"XDG_CACHE_HOME": cache, "DENO_NO_PROMPT": "1", "DENO_NO_UPDATE_CHECK": "1"})
    return env


# ── Updating (into the per-user tools folder) ────────────────────────────────


def latest_release(force: bool = False) -> dict[str, Any] | None:
    """The newest release's details (automatic checks respect "check for updates")."""
    from core import updater

    if updater.offline() or (not force and not updater.checks_enabled()):
        return None
    try:
        return dict(updater.get_json(API_LATEST))
    except (OSError, ValueError, http.client.HTTPException) as exc:
        logger.info("bgutil update check failed: %s", exc, exc_info=True)
        return None


def newer(release: Mapping[str, Any] | None) -> bool:
    """True when *release* is newer than every copy here (or there is none)."""
    if not release:
        return False
    install = locate()
    tag = str(release.get("tag_name") or "")
    return install is None or version_tuple(tag) > version_tuple(install.version)


def _asset(release: Mapping[str, Any], name: str) -> tuple[str, str]:
    """(download URL, SHA-256) of *release*'s file *name*."""
    for a in release.get("assets", []):
        if a.get("name") == name:
            digest = str(a.get("digest") or "")
            if not digest.startswith("sha256:"):
                raise RuntimeError(f"GitHub lists no checksum for {name}.")
            return str(a["browser_download_url"]), digest[len("sha256:") :]
    raise RuntimeError(f"{name} is missing from the release.")


def _fetch_release(release: Mapping[str, Any], work: str, log: Log) -> None:
    """The plugin (checked against GitHub's SHA-256) and the token script's
    source (GitHub publishes no checksum for source archives: fetched over
    verified HTTPS only) into *work*."""
    from core import updater

    tag = str(release["tag_name"])
    url, sha = _asset(release, PLUGIN_ZIP)
    zip_path = os.path.join(work, PLUGIN_ZIP)
    tar_path = os.path.join(work, "source.tar.gz")
    os.makedirs(work, exist_ok=True)
    log(f"Downloading bgutil {tag}…")
    updater.download(url, zip_path, sha, log)
    updater.download(str(release["tarball_url"]), tar_path, None, log)
    extract_plugin(zip_path, work)
    extract_server(tar_path, work)
    os.remove(zip_path)
    os.remove(tar_path)


def _same_packages(a: str, b: str) -> bool:
    try:
        with (
            open(os.path.join(a, "package-lock.json"), "rb") as fa,
            open(os.path.join(b, "package-lock.json"), "rb") as fb,
        ):
            return fa.read() == fb.read()
    except OSError:
        return False


def _npm_install(server: str, deno: str, plat: str, log: Log) -> None:
    from core import network, proc
    from core.paths import cache_dir

    log("Installing bgutil's packages (npm)…")
    env = npm_env(network.subprocess_env(url="https://registry.npmjs.org/"), cache_dir())
    r = proc.run(npm_argv(deno, plat), timeout=900, cwd=server, env=env)
    if r.returncode != 0:
        raise RuntimeError("npm failed: " + (r.stderr or r.stdout).strip()[-400:])


def _canvas(server: str, plat: str, log: Log) -> str:
    """canvas's prebuilt library for *plat*, checked, in the cache folder."""
    from core import updater
    from core.paths import cache_dir

    tag, name = canvas_asset(server, plat)
    url, sha = _asset(updater.get_json(CANVAS_API + tag), name)
    path = os.path.join(cache_dir(), name)
    log(f"Downloading canvas {tag}…")
    updater.download(url, path, sha, log)
    return path


def _packages(work: str, deno: str, plat: str, log: Log) -> None:
    """node_modules for the new copy: the current copy's when the package list
    is unchanged (most updates), else installed afresh."""
    server = os.path.join(work, "server")
    current = locate()
    if current is not None and _same_packages(current.server, server):
        shutil.copytree(
            os.path.join(current.server, "node_modules"), os.path.join(server, "node_modules")
        )
        with open(os.path.join(server, "deno.json"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(DENO_JSON)
        return
    _npm_install(server, deno, plat, log)
    canvas_tar = _canvas(server, plat, log)
    finish_server(server, canvas_tar)
    os.remove(canvas_tar)


def verify(install: Install, deno: str, expect: str = "") -> str:
    """Run the token script's ``--version``; its version, or raises RuntimeError."""
    from core import proc
    from core.paths import cache_dir
    from core.procenv import child_env

    cache = cache_dir()
    r = proc.run(
        script_argv(deno, install, cache, "--version"),
        timeout=120,
        env=script_env(child_env(), cache),
    )
    lines = r.stdout.strip().splitlines()
    got = lines[-1].strip() if lines else ""
    if r.returncode != 0 or not got or (expect and version_tuple(got) != version_tuple(expect)):
        raise RuntimeError("The token script does not run: " + (r.stderr or r.stdout)[-300:])
    return got


def _swap(work: str, target: str) -> None:
    old = target + ".old"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(target):
        os.replace(target, old)
    os.replace(work, target)
    shutil.rmtree(old, ignore_errors=True)


def update(log: Log, release: Mapping[str, Any] | None = None) -> bool:
    """Install the newest bgutil into the user tools folder when it is newer
    than every copy here: built in a side folder, run, then swapped in, so a
    failed update leaves the working copy alone.  True when up to date after."""
    from core import updater
    from core.hardware import find_binary, platform_tag, user_tools_dir

    root, deno, plat = user_tools_dir(), find_binary("deno"), platform_tag()
    if updater.offline() or not root or not deno or plat not in CANVAS_PLATFORM:
        log("bgutil can't be updated here (offline, or no Deno for this platform).")
        return False
    work = os.path.join(root, "bgutil.new")
    try:
        rel = release or updater.get_json(API_LATEST)
        if not newer(rel):
            return True
        shutil.rmtree(work, ignore_errors=True)
        _fetch_release(rel, work, log)
        _packages(work, deno, plat, log)
        got = verify(Install(work), deno, str(rel["tag_name"]))
        _swap(work, os.path.join(root, "bgutil"))
        log(f"✅ bgutil {got} installed")
        return True
    # an update failing must never break the app: logged, the old copy stays
    except Exception as exc:
        logger.exception("bgutil update failed")
        shutil.rmtree(work, ignore_errors=True)
        log(f"❌ bgutil update failed: {exc}")
        return False


def auto_update(log: Log) -> bool:
    """The background check: update when PO tokens are on, automatic checks
    are on and a newer release is out.  True when something was installed."""
    from core import settings

    if not settings.YTDLP_PO_TOKENS.get():
        return False
    rel = latest_release()
    return newer(rel) and update(log, rel)
