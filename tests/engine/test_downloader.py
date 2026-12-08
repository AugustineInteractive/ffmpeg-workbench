"""Video Downloader: cancel must kill only the download, never the app."""

from core import ytdlp


def test_base_argv_has_runtime_and_ffmpeg():
    argv = ytdlp.base_argv("/x/yt-dlp", network=False)
    assert argv[:2] == ["/x/yt-dlp", "--ignore-config"]
    assert "--ffmpeg-location" in argv
    red = ytdlp.redact(["yt-dlp", "--password", "hunter2", "--proxy", "socks5://u:p@h:1", "URL"])
    assert "hunter2" not in red and "socks5://u:p@h:1" not in red
