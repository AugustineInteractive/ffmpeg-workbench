"""gui/registry.py - which page each tool opens: its Python class and its QML.

A tool's module is imported the first time its page is opened (start-up stays
quick, and one broken tool can't stop the app: the window shows an error page
for it instead)."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Any

from core import custom_tabs
from core.tools import ToolId, parse

QML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages")


@dataclass(frozen=True)
class PageSpec:
    module: str  # gui.pages.<section>.<tool>
    cls: str  # its Page class
    qml: str  # its QML, under gui/pages
    keyed: bool = False  # made with its key too (a custom tab: its id)

    def load(self) -> type[Any]:
        return getattr(importlib.import_module(self.module), self.cls)

    def make(self, shell: Any, key: str) -> Any:
        """The page, for *key* (a tool's id, "quick", a custom tab's id)."""
        cls = self.load()
        return cls(shell, key) if self.keyed else cls(shell)

    @property
    def qml_path(self) -> str:
        return os.path.join(QML, self.qml)


def _p(module: str, cls: str, qml: str) -> PageSpec:
    return PageSpec("gui.pages." + module, cls, qml)


PAGES: dict[ToolId, PageSpec] = {
    ToolId.AUDIO_REPLACER: _p("audio.replacer", "AudioReplacerPage", "audio/Replacer.qml"),
    ToolId.SILENCE_REMOVER: _p("audio.silence", "SilencePage", "audio/Silence.qml"),
    ToolId.AUDIO_EXTRACTOR: _p("audio.extractor", "AudioExtractorPage", "audio/Extractor.qml"),
    ToolId.LOUDNESS_NORMALIZER: _p("audio.loudness", "LoudnessPage", "audio/Loudness.qml"),
    ToolId.AUDIO_SYNC_SHIFTER: _p("audio.sync", "AudioSyncPage", "audio/Sync.qml"),
    ToolId.MUTER: _p("audio.muter", "MuterPage", "audio/Muter.qml"),
    ToolId.VOICE_CHANGER: _p("audio.voice_changer", "VoiceChangerPage", "audio/VoiceChanger.qml"),
    ToolId.AUDIO_DYNAMICS: _p("audio.dynamics", "AudioDynamicsPage", "audio/Dynamics.qml"),
    ToolId.AUDIO_MIXER: _p("audio.mixer.page", "AudioMixerPage", "audio/Mixer.qml"),
    ToolId.VOICE_ISOLATION: _p(
        "audio.voice_isolation", "VoiceIsolationPage", "audio/VoiceIsolation.qml"
    ),
    ToolId.MUSIC_DUCKER: _p("audio.ducker", "MusicDuckerPage", "audio/Ducker.qml"),
    ToolId.KARAOKE_GENERATOR: _p("audio.karaoke", "KaraokePage", "audio/Karaoke.qml"),
    ToolId.MIDIFIER: _p("audio.midifier", "MidifierPage", "audio/Midifier.qml"),
    ToolId.AUDIO_CONVERTER: _p("audio.exporter.page", "AudioExporterPage", "audio/Exporter.qml"),
    ToolId.LAUGH_TRACK_REMOVER: _p(
        "audio.laugh_track.page", "LaughTrackPage", "audio/LaughTrack.qml"
    ),
    ToolId.TTS_VOICE_OVER: _p("audio.tts.page", "TTSPage", "audio/Tts.qml"),
    ToolId.WAVEFORM_EDITOR: _p("audio.waveform.page", "WaveformPage", "audio/Waveform.qml"),
    ToolId.SHARPEN: _p("visuals.sharpen", "SharpenPage", "visuals/Sharpen.qml"),
    ToolId.TIMELINE_EDITOR: _p("timeline.page", "TimelineEditorPage", "timeline/Timeline.qml"),
    ToolId.HOME: _p("system.home", "HomePage", "system/Home.qml"),
    ToolId.START: _p("system.start.page", "StartPage", "system/Start.qml"),
    ToolId.SETTINGS: _p("system.settings.page", "SettingsPage", "system/settings/Settings.qml"),
    ToolId.BACKGROUND_REMOVER: _p(
        "visuals.bg_remove", "BackgroundRemoverPage", "visuals/BgRemove.qml"
    ),
    ToolId.BEAUTY: _p("visuals.beauty", "BeautyPage", "visuals/Beauty.qml"),
    ToolId.DENOISE: _p("visuals.denoise", "DenoisePage", "visuals/Denoise.qml"),
    ToolId.GREEN_SCREEN_KEYER: _p("visuals.green_key", "GreenKeyerPage", "visuals/GreenKey.qml"),
    ToolId.PICTURE_IN_PICTURE: _p("visuals.pip", "PIPPage", "visuals/Pip.qml"),
    ToolId.PRIVACY_BLUR: _p(
        "visuals.region_blur.page", "RegionBlurPage", "visuals/region_blur/RegionBlur.qml"
    ),
    ToolId.TEXT_BLURRER: _p(
        "visuals.text_blur.page", "TextBlurPage", "visuals/text_blur/TextBlur.qml"
    ),
    ToolId.DEINTERLACE: _p("visuals.deinterlace", "DeinterlacePage", "visuals/Deinterlace.qml"),
    ToolId.SNAPSHOT: _p("social.snapshot", "SnapshotPage", "social/snapshot/Snapshot.qml"),
    ToolId.SCREEN_RECORDER: _p(
        "social.screen_recorder", "ScreenRecorderPage", "social/screen_recorder/ScreenRecorder.qml"
    ),
    ToolId.WEBCAM_STUDIO: _p("social.webcam", "WebcamStudioPage", "social/webcam/Webcam.qml"),
    ToolId.AUTO_HIGHLIGHTS: _p("social.highlights", "AutoHighlightsPage", "social/Highlights.qml"),
    # Social & Format (part C)
    ToolId.SHORTIFIER: _p("social.shortifier", "ShortifierPage", "social/Shortifier.qml"),
    ToolId.AUTO_CROPPER: _p("social.auto_cropper", "AutoCropperPage", "social/AutoCropper.qml"),
    ToolId.PRO_GIF_MAKER: _p("social.gif_maker", "GifMakerPage", "social/GifMaker.qml"),
    ToolId.WATERMARKER: _p("social.watermark", "WatermarkPage", "social/Watermark.qml"),
    ToolId.IMAGE_WATERMARK: _p(
        "social.image_watermark", "ImageWatermarkPage", "social/ImageWatermark.qml"
    ),
    ToolId.CONTACT_SHEET: _p("social.contact_sheet", "ContactSheetPage", "social/ContactSheet.qml"),
    ToolId.WEBM_MAKER: _p("social.webm_maker", "WebMPage", "social/WebmMaker.qml"),
    ToolId.VIDEO_COLLAGE: _p("social.collage", "CollagePage", "social/Collage.qml"),
    ToolId.SLIDESHOW_MAKER: _p("social.slideshow", "SlideshowPage", "social/Slideshow.qml"),
    ToolId.THUMBNAIL_MAKER: _p("social.thumbnail", "ThumbnailPage", "social/Thumbnail.qml"),
    ToolId.BASIC_COLOUR_CORRECTOR: _p(
        "visuals.color_correct", "ColourCorrectorPage", "visuals/ColorCorrect.qml"
    ),
    ToolId.COLOUR_MATCH: _p("visuals.color_match", "ColourMatchPage", "visuals/ColorMatch.qml"),
    ToolId.DESHAKER: _p("visuals.deshaker", "DeshakerPage", "visuals/Deshaker.qml"),
    ToolId.MEDIA_GENERATOR: _p("visuals.media_gen", "MediaGeneratorPage", "visuals/MediaGen.qml"),
    ToolId.VIDEO_SCOPES: _p("visuals.scopes", "VideoScopesPage", "visuals/Scopes.qml"),
    ToolId.SPEED_RAMPER: _p("visuals.speed_ramp", "SpeedRamperPage", "visuals/SpeedRamp.qml"),
    ToolId.ANIMATED_ZOOM: _p("visuals.zoom", "AnimatedZoomPage", "visuals/Zoom.qml"),
    ToolId.TRANSITION_STUDIO: _p(
        "visuals.transitions", "TransitionStudioPage", "visuals/Transitions.qml"
    ),
    ToolId.SPECIAL_EFFECTS: _p("visuals.effects", "SpecialEffectsPage", "visuals/Effects.qml"),
    ToolId.LUT_APPLICATOR: _p("visuals.lut", "LUTApplicatorPage", "visuals/Lut.qml"),
    ToolId.ALL_IN_ONE_BUILDER: _p("builder.all_in_one", "AllInOnePage", "builder/AllInOne.qml"),
    ToolId.UNIVERSAL_DOWNSIZER: _p(
        "transcoder.downsizer", "UniversalDownsizerPage", "transcoder/Downsizer.qml"
    ),
    ToolId.PROXY_GENERATOR: _p("transcoder.proxy", "ProxyGenPage", "transcoder/Proxy.qml"),
    ToolId.CODEC_CRUNCHER: _p("transcoder.codec", "CodecCruncherPage", "transcoder/Codec.qml"),
    ToolId.HDR_TO_SDR: _p("transcoder.hdr", "HdrToSdrPage", "transcoder/Hdr.qml"),
    ToolId.TRACKS_AND_REMUX: _p("transcoder.tracks", "TracksRemuxPage", "transcoder/Tracks.qml"),
    ToolId.COMPARE_AND_QUALITY: _p(
        "transcoder.compare", "CompareQualityPage", "transcoder/Compare.qml"
    ),
    ToolId.RESOLUTION_SCALER: _p(
        "transcoder.scaler", "ResolutionScalerPage", "transcoder/Scaler.qml"
    ),
    ToolId.FRAMERATE_INTERPOLATOR: _p(
        "transcoder.fps_interpolator", "FPSInterpolatorPage", "transcoder/FpsInterpolator.qml"
    ),
    ToolId.ENCODE_QUEUE: _p(
        "transcoder.encode_queue.page", "EncodeQueuePage", "transcoder/encode_queue/EncodeQueue.qml"
    ),
    ToolId.PRESET_MANAGER: _p("transcoder.presets", "PresetManagerPage", "transcoder/Presets.qml"),
    ToolId.MEDIA_INSPECTOR: _p(
        "transcoder.media_inspector", "MediaInspectorPage", "transcoder/MediaInspector.qml"
    ),
    ToolId.METADATA_CLEANER: _p(
        "transcoder.metadata_cleaner", "MetadataCleanerPage", "transcoder/MetadataCleaner.qml"
    ),
    ToolId.BATCH_PROCESSOR: _p("transcoder.batch", "BatchPage", "transcoder/Batch.qml"),
    ToolId.WATCH_FOLDER: _p(
        "transcoder.watch_folder", "WatchFolderPage", "transcoder/WatchFolder.qml"
    ),
    ToolId.FORMAT_CONVERTER: _p(
        "transcoder.converter", "FormatConverterPage", "transcoder/Converter.qml"
    ),
    ToolId.AUTO_SUBTITLES: _p("social.auto_subs.page", "AutoSubsPage", "social/AutoSubs.qml"),
    ToolId.CHAPTER_MARKERS: _p(
        "social.chapter_markers.page", "ChapterMarkersPage", "social/ChapterMarkers.qml"
    ),
    ToolId.FRAME_EXTRACTOR: _p(
        "social.frame_extractor", "FrameExtractorPage", "social/FrameExtractor.qml"
    ),
    ToolId.ANIMATED_TITLES: _p("social.titles", "TitlesPage", "social/Titles.qml"),
    ToolId.HARD_SUBBER: _p("social.hard_subber", "HardSubberPage", "social/HardSubber.qml"),
    ToolId.INTRO_OUTRO_MAKER: _p(
        "social.intro_maker.page", "IntroMakerPage", "social/IntroMaker.qml"
    ),
    ToolId.VIDEO_DOWNLOADER: _p(
        "social.youtube.page", "DownloaderPage", "social/VideoDownloader.qml"
    ),
    ToolId.SUBTITLE_EDITOR: _p(
        "social.subtitle_editor.page", "SubtitleEditorPage", "social/SubtitleEditor.qml"
    ),
    ToolId.SUBTITLE_CONVERTER: _p(
        "social.subtitle_converter", "SubtitleConverterPage", "social/SubtitleConverter.qml"
    ),
    # the Cutting Room
    ToolId.CROSSFADER: _p("cutting.crossfader", "CrossfaderPage", "cutting/Crossfader.qml"),
    ToolId.QUICK_TRIMMER: _p("cutting.trimmer", "TrimmerPage", "cutting/Trimmer.qml"),
    ToolId.MANUAL_MULTI_SPLITTER: _p(
        "cutting.splitter", "MultiSplitterPage", "cutting/Splitter.qml"
    ),
    ToolId.SPLICER: _p("cutting.splicer", "SplicerPage", "cutting/Splicer.qml"),
    ToolId.BATCH_JOINER: _p("cutting.batch_joiner", "BatchJoinerPage", "cutting/BatchJoiner.qml"),
    ToolId.ROTATE_AND_FLIP: _p("cutting.rotate_flip", "RotateFlipPage", "cutting/RotateFlip.qml"),
    ToolId.BEAT_SYNC_CUTTER: _p("cutting.beat_sync", "BeatSyncPage", "cutting/BeatSync.qml"),
    ToolId.SMART_REFRAME: _p(
        "cutting.smart_reframe", "SmartReframePage", "cutting/SmartReframe.qml"
    ),
    ToolId.SIDE_BY_SIDE: _p("cutting.side_by_side", "SideBySidePage", "cutting/SideBySide.qml"),
    ToolId.MULTI_CLIP_SEQUENCER: _p("cutting.sequencer", "SequencerPage", "cutting/Sequencer.qml"),
    ToolId.SCENE_DETECTOR: _p("cutting.scene_detect", "SceneDetectPage", "cutting/SceneDetect.qml"),
    ToolId.MANUAL_CROP: _p("cutting.crop", "ManualCropPage", "cutting/Crop.qml"),
    ToolId.VIDEO_REVERSER: _p("cutting.reverser", "ReverserPage", "cutting/Reverser.qml"),
    ToolId.FREEZE_FRAME: _p("cutting.freeze_frame", "FreezeFramePage", "cutting/FreezeFrame.qml"),
    ToolId.CLIP_LOOPER: _p("cutting.clip_looper", "ClipLooperPage", "cutting/ClipLooper.qml"),
}

#: the Builder's own "Quick adjustments" step (core/step_catalog.py QUICK)
QUICK = _p("builder.quick", "QuickAdjustPage", "builder/Quick.qml")
#: every custom tab (``custom:...``): one page class, made with the tab's id
CUSTOM = PageSpec("gui.pages.custom.page", "CustomPage", "custom/CustomTab.qml", keyed=True)


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)


def spec_for(key: str) -> PageSpec | None:
    """The page *key* opens: a tool's, a custom tab's, or the Builder's Quick
    adjustments ("quick"); None when it has no Qt page yet."""
    if custom_tabs.is_custom(key):
        return CUSTOM
    if key == "quick":
        return QUICK
    tool = parse(key)
    return PAGES.get(tool) if tool is not None else None
