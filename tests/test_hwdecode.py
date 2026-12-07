"""Video is decoded on the graphics card when one works (Settings › Behaviour,
"Decode video with"), for every tool's command, only where that is safe - and a
command that fails because of it runs again on the processor by itself."""

from __future__ import annotations

import os

import pytest

from core import capabilities, hwdecode, settings
from core import ffmpeg as ff
from core.ffmpeg import MediaInfo, Stream
from core.hwdecode import MAX_INPUTS, VideoDecode, choose, cpu_retry, gpu_failed, plan

CUDA, VAAPI, QSV, VULKAN = VideoDecode.CUDA, VideoDecode.VAAPI, VideoDecode.QSV, VideoDecode.VULKAN


def _video(codec: str = "h264", pix: str = "yuv420p", *, audio: bool = True) -> MediaInfo:
    streams = [Stream(index=0, type="video", codec=codec, pix_fmt=pix, width=64, height=64)]
    if audio:
        streams.append(Stream(index=1, type="audio", codec="aac"))
    return MediaInfo(path="x", format_name="mov,mp4", duration=5.0, streams=tuple(streams))


def _h264(_path: str) -> MediaInfo | None:
    return _video()


def _with(api: VideoDecode | None, *args: str) -> list[str]:
    return plan(list(args), api, _h264)


# ── Which API ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("mode", "working", "platform", "chosen"),
    [
        (VideoDecode.AUTO, (VULKAN, CUDA), "linux", CUDA),  # the best, not the first found
        (VideoDecode.AUTO, (VAAPI, VULKAN), "linux", VAAPI),
        (VideoDecode.AUTO, (), "linux", None),  # no card: the processor
        (VideoDecode.AUTO, (CUDA, VideoDecode.D3D11VA), "win32", CUDA),
        (VideoDecode.AUTO, (VideoDecode.D3D11VA, VideoDecode.DXVA2), "win32", VideoDecode.D3D11VA),
        (VideoDecode.AUTO, (VideoDecode.VIDEOTOOLBOX,), "darwin", VideoDecode.VIDEOTOOLBOX),
        (VideoDecode.AUTO, (CUDA,), "darwin", None),  # not a Mac's
        (VideoDecode.CPU, (CUDA,), "linux", None),
        (VULKAN, (CUDA, VULKAN), "linux", VULKAN),  # chosen: used even when not the best
        (VAAPI, (CUDA,), "linux", None),  # chosen, but doesn't work here: the processor
    ],
)
def test_choose(mode, working, platform, chosen):
    assert choose(mode, working, platform) is chosen


def test_every_api_has_its_codecs_and_a_system():
    apis = {a for a in VideoDecode if a not in (VideoDecode.AUTO, VideoDecode.CPU)}
    assert set(hwdecode.CODECS) == apis
    assert set().union(*hwdecode.PREFERENCE.values()) == apis
    assert hwdecode.platform_apis("freebsd14") == ()


# ── Which inputs ───────────────────────────────────────────────────────────────


def test_hwaccel_goes_just_before_each_files_input():
    out = _with(CUDA, "-y", "-ss", "3", "-i", "a.mp4", "-i", "b.mkv", "-c:v", "libx264", "o.mp4")
    assert out == [
        *("-y", "-ss", "3", "-hwaccel", "cuda", "-i", "a.mp4"),
        *("-hwaccel", "cuda", "-i", "b.mkv", "-c:v", "libx264", "o.mp4"),
    ]


def test_only_decoding_moves_to_the_card():
    out = _with(CUDA, "-i", "a.mp4", "-vf", "scale=640:-2", "o.mp4")
    assert "-hwaccel_output_format" not in out  # frames come back for the CPU filters


def test_the_processor_leaves_the_command_alone():
    cmd = ["-i", "a.mp4", "o.mp4"]
    assert _with(None, *cmd) == cmd


@pytest.mark.parametrize(
    "cmd",
    [
        ("-i", "a.mp4", "-c", "copy", "o.mkv"),  # nothing decoded
        ("-i", "a.mp4", "-c:v", "copy", "-c:a", "aac", "o.mp4"),
        ("-i", "a.mp4", "-vn", "o.wav"),  # sound only
        ("-i", "a.mp4", "-frames:v", "1", "o.png"),  # one frame: starting the card costs more
        ("-ss", "2", "-i", "a.mp4", "-vframes", "3", "o%d.png"),
        ("-hwaccel", "vaapi", "-i", "a.mp4", "-i", "b.mp4", "o.mp4"),  # the tool chose
    ],
)
def test_commands_that_decode_no_video_or_choose_themselves_are_left_alone(cmd):
    assert _with(CUDA, *cmd) == list(cmd)


def test_copy_of_everything_but_the_video_is_decoded():
    assert "-hwaccel" in _with(CUDA, "-i", "a.mp4", "-c", "copy", "-c:v", "libx264", "o.mp4")


def test_sound_only_with_a_graph_still_counts():
    out = _with(CUDA, "-i", "a.mp4", "-filter_complex", "[0:v]null[v]", "-vn", "o.mp4")
    assert "-hwaccel" in out


@pytest.mark.parametrize(
    "inp",
    [
        ("-f", "lavfi", "-i", "testsrc2"),  # generated
        ("-f", "concat", "-safe", "0", "-i", "list.txt"),  # a list
        ("-f", "x11grab", "-i", ":0.0"),  # captured
        ("-i", "-"),  # a pipe
        ("-i", "pipe:0"),
        ("-i", "https://example.com/a.mp4"),  # a link
        ("-i", "cover.png"),  # a picture
        ("-loop", "1", "-i", "still.JPG"),
        ("-i", "song.mp3"),
        ("-c:v", "libvpx-vp9", "-i", "alpha.webm"),  # a decoder of its own (alpha)
    ],
)
def test_inputs_that_are_not_plain_video_files_are_skipped(inp):
    out = _with(CUDA, *inp, "-i", "clip.mp4", "-c:v", "libx264", "o.mp4")
    assert out.count("-hwaccel") == 1
    assert out[out.index("-hwaccel") + 3] == "clip.mp4"


def test_at_most_a_few_inputs_are_decoded_on_the_card():
    files = [a for n in range(MAX_INPUTS + 3) for a in ("-i", f"c{n}.mp4")]
    out = _with(CUDA, *files, "-filter_complex", "concat", "o.mp4")
    assert out.count("-hwaccel") == MAX_INPUTS
    assert out[out.index("-hwaccel") + 3] == "c0.mp4"  # the first ones


@pytest.mark.parametrize(
    ("info", "api", "decoded"),
    [
        (_video("h264"), CUDA, True),
        (_video("hevc", "yuv420p10le"), CUDA, True),
        (_video("hevc", "yuv444p"), CUDA, True),  # FFmpeg steps aside itself if the card can't
        (_video("prores", "yuv422p10le"), CUDA, False),  # not a codec NVDEC has
        (_video("prores", "yuv422p10le"), VideoDecode.VIDEOTOOLBOX, True),
        (_video("prores", "yuva444p10le"), VideoDecode.VIDEOTOOLBOX, False),  # alpha
        (_video("vp8"), VULKAN, False),
        (_video("h264", "yuv422p"), QSV, False),  # Quick Sync's own decoder can't step aside
        (_video("hevc", "p010le"), QSV, True),
        (MediaInfo(path="s.wav", streams=(Stream(index=0, type="audio"),)), CUDA, False),
        (None, CUDA, False),  # not readable
    ],
)
def test_decodable(info, api, decoded):
    assert hwdecode.decodable(info, api) is decoded


def test_a_picture_is_not_decoded_on_the_card():
    still = MediaInfo(
        path="p.jpg",
        format_name="image2",
        streams=(Stream(index=0, type="video", codec="h264", pix_fmt="yuv420p"),),
    )
    assert not hwdecode.decodable(still, CUDA)


# ── The setting, in every command ──────────────────────────────────────────────


@pytest.fixture
def card(monkeypatch):
    """A machine whose graphics card decodes with CUDA (whatever this one has)."""
    monkeypatch.setattr(capabilities, "get", lambda name: ["cuda"])
    monkeypatch.setattr(capabilities, "peek", lambda name, default=None: ["cuda"])
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setattr(ff, "try_probe", lambda *_a, **_k: _video())
    yield
    settings.HW_DECODE.set(VideoDecode.AUTO)


def test_every_ffmpeg_command_is_decoded_as_the_setting_says(card, tmp_path):
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"")
    cmd = [ff.ffmpeg_path(), "-i", str(clip), "-c:v", "libx264", str(tmp_path / "o.mp4")]
    auto = ff.prepare_ffmpeg_cmd(cmd)
    assert auto[auto.index("-hwaccel") + 1] == "cuda"
    assert ff.prepare_ffmpeg_cmd(auto) == auto  # still idempotent
    settings.HW_DECODE.set(VideoDecode.CPU)
    assert "-hwaccel" not in ff.prepare_ffmpeg_cmd(cmd)
    settings.HW_DECODE.set(VideoDecode.VAAPI)  # chosen, not found here
    assert "-hwaccel" not in ff.prepare_ffmpeg_cmd(cmd)


def test_a_missing_file_is_not_probed(card, tmp_path, monkeypatch):
    monkeypatch.setattr(ff, "try_probe", lambda *_a, **_k: pytest.fail("probed"))
    cmd = [ff.ffmpeg_path(), "-i", str(tmp_path / "gone.mp4"), "o.mp4"]
    assert "-hwaccel" not in ff.prepare_ffmpeg_cmd(cmd)


def test_the_setting_is_a_choice_and_auto_by_default():
    assert settings.HW_DECODE.default is VideoDecode.AUTO
    assert settings.HW_DECODE.read("vdpau") is VideoDecode.AUTO  # a hand-edited typo


# ── When the card fails ────────────────────────────────────────────────────────

_NO_DEVICE = [
    "[CUDA @ 0x5] cu->cuInit(0) failed -> CUDA_ERROR_NO_DEVICE: no CUDA-capable device",
    "Device creation failed: -542398533.",
    "[vist#0:0/h264 @ 0x5] [dec:h264 @ 0x6] No device available for decoder: device type cuda",
    "[vist#0:0/h264 @ 0x5] [dec:h264 @ 0x6] Hardware device setup failed for decoder: Generic",
    "Error opening output file o.mp4.",
    "Error opening output files: Generic error in an external library",
]
_MID_STREAM = [
    "[h264 @ 0x5] hardware accelerator failed to decode picture",
    "[vist#0:0/h264 @ 0x5] [dec:h264 @ 0x6] Error submitting packet to decoder: Invalid data",
    "Conversion failed!",
]


@pytest.mark.parametrize(
    ("log", "rc", "encoders", "failed"),
    [
        (_NO_DEVICE, 187, (), True),
        (_MID_STREAM, 1, (), True),
        (["[dec:hevc @ 0x1] Failed to create Vulkan decode session: VK_ERROR"], 1, (), True),
        ([], -11, (), True),  # crashed (a driver)
        ([], 3221225477, (), True),  # crashed (Windows)
        (
            ["[in#0 @ 0x1] Error opening input: Invalid data found when processing input"],
            1,
            (),
            False,
        ),
        (
            ["[vost#0:0/h264_nvenc @ 0x1] OpenEncodeSessionEx failed: unsupported device"],
            1,
            (),
            False,
        ),
        (
            ["[h264_nvenc @ 0x1] cuInit(0) failed -> CUDA_ERROR_NO_DEVICE"],
            1,
            ("h264_nvenc",),
            False,
        ),
        (["[Parsed_libplacebo_0 @ 0x1] Failed creating Vulkan device"], 1, (), False),
        (["[Parsed_hwupload_1 @ 0x1] Failed to upload frame to hardware"], 1, (), False),
    ],
)
def test_gpu_failed(log, rc, encoders, failed):
    assert gpu_failed(log, rc, encoders) is failed


def test_retry_takes_the_card_out():
    original = ["ffmpeg", "-i", "a.mp4", "-c:v", "libx264", "o.mp4"]
    argv = ["ffmpeg", "-nostdin", "-hwaccel", "cuda", "-i", "a.mp4", "-c:v", "libx264", "o.mp4"]
    assert cpu_retry(original, argv, 187, _NO_DEVICE) == [
        *("ffmpeg", "-nostdin", "-i", "a.mp4", "-c:v", "libx264", "o.mp4"),
    ]  # nothing was written: no -y (a file that was there stays safe)


def test_a_retry_after_a_mid_stream_failure_writes_the_output_again():
    argv = ["ffmpeg", "-hwaccel", "cuda", "-i", "a.mp4", "o.mp4"]
    assert cpu_retry(["ffmpeg", "-i", "a.mp4", "o.mp4"], argv, 1, _MID_STREAM) == [
        *("ffmpeg", "-y", "-i", "a.mp4", "o.mp4"),
    ]
    with_n = ["ffmpeg", "-n", "-hwaccel", "cuda", "-i", "a.mp4", "o.mp4"]
    assert "-y" not in (
        cpu_retry(["ffmpeg", "-n", "-i", "a.mp4", "o.mp4"], with_n, 1, _MID_STREAM) or []
    )


@pytest.mark.parametrize(
    ("original", "rc", "log"),
    [
        (["ffmpeg", "-i", "a.mp4", "o.mp4"], 0, _NO_DEVICE),  # it worked
        (["ffmpeg", "-hwaccel", "cuda", "-i", "a.mp4", "o.mp4"], 187, _NO_DEVICE),  # its own
        (["ffmpeg", "-i", "a.mp4", "o.mp4"], 1, ["Invalid data found when processing input"]),
    ],
)
def test_no_retry(original, rc, log):
    argv = ["ffmpeg", "-hwaccel", "cuda", "-i", "a.mp4", "o.mp4"]
    if "-hwaccel" in original:
        argv = original
    assert cpu_retry(original, argv, rc, log) is None


# ── With the real FFmpeg ───────────────────────────────────────────────────────


@pytest.mark.ffmpeg
def test_learning_finds_only_apis_of_this_system():
    found = hwdecode.learn(ff.ffmpeg_path())
    order = [a.value for a in hwdecode.platform_apis()]
    assert found == [a for a in order if a in found]  # best first, nothing else


@pytest.mark.ffmpeg
def test_a_render_decodes_on_the_card_when_one_works(media, outdir):
    found = hwdecode.working()
    if not found:
        pytest.skip("no graphics card decoding on this machine")
    out = str(outdir / "gpu.mp4")
    cmd = [ff.ffmpeg_path(), "-i", media["h264"], "-c:v", "libx264", "-preset", "ultrafast", out]
    argv = ff.prepare_ffmpeg_cmd(cmd)
    chosen = choose(VideoDecode.AUTO, found)
    assert chosen is not None
    assert argv[argv.index("-hwaccel") + 1] == chosen.value
    res = ff.run(cmd)
    assert res.ok, res.error_summary
    assert ff.probe(out, use_cache=False).duration > 1


@pytest.mark.ffmpeg
def test_a_card_that_fails_hands_the_file_to_the_processor(media, outdir, monkeypatch):
    """CUDA said to work, then the card is hidden: the first try fails to open its
    decoder, the second - on the processor - makes the file, with no help."""
    monkeypatch.setattr(hwdecode, "working", lambda: (CUDA,))
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    out = str(outdir / "fallback.mp4")
    cmd = [ff.ffmpeg_path(), "-i", media["h264"], "-c:v", "libx264", "-preset", "ultrafast", out]
    assert "-hwaccel" in ff.prepare_ffmpeg_cmd(cmd)
    lines: list[str] = []
    fractions: list[float] = []
    res = ff.run(
        cmd,
        on_line=lines.append,
        on_progress=lambda p: fractions.append(p.fraction or 0.0),
    )
    assert res.ok, res.error_summary
    notice = next(n for n, line in enumerate(lines) if "decoded again on the processor" in line)
    assert any("device" in line.lower() for line in lines[:notice])  # why, in the log
    assert res.log_tail[0] == lines[notice]
    assert fractions[-1] == 1.0
    assert os.path.getsize(out) > 0
