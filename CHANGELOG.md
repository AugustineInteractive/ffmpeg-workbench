# Changelog

## 1.5.0

**A new, modern look.** The whole window has been rebuilt on Qt, from the
sidebar to every one of the tools. Everything 1.4.7 does, 1.5 does too: the
same tools with the same settings, your presets, job files, custom tabs,
sidebar layout, hotkeys and all 39 languages carry straight over.

> **On an older system?** 1.5 needs Windows 10 (version 1809 or newer) or 11,
> or a Linux distribution from 2022 on (Ubuntu 22.04, Debian 12, Fedora 36 or
> newer). For anything older, keep using **1.4.7 Classic**, which will still
> get fixes if anyone reports any issues with it.

### The window

- A cleaner design throughout: cards for each part of a tool, clear icons,
  rounded controls and calmer colours, in every skin (Classic, Space, Night,
  Dark Mode, Low Blue, Mystical, Light and High Contrast).
- Sharp at any screen scaling: text and icons are drawn for the screen, and
  **Settings › Behaviour › Size of everything** scales the whole window on top.
- Long words and right-to-left languages fit: every page is checked in German
  and Arabic at a small window size, and stacks its rows rather than cutting
  text off.
- Before/after views with a slider you drag across the picture, previews that
  play inside the page, and progress shown on each tool's own button.
- Pop-ups, questions and the crash report in the same style as the window.

### Also new

- Job files (`ffmpeg-workbench --job FILE`) now run without any display, so
  they work over SSH and on servers.
- Desktop notifications only appear when the window isn't in front.

### Under the hood

- The window is Qt Quick 6.12 through PySide6, bundled with the app (only the
  parts it uses). The engine is unchanged, so every tool makes the same files
  as in 1.4.7.

## 1.4.7

Your own presets in every tool, drop-downs in your own order, a sidebar you can
arrange, job files and a Watch Folder, a Subtitle Editor, video decoded on the
graphics card, surround sound kept or mixed down, and five new languages.

### ★ Your own presets, job files and drop-downs

- **★ My presets** at the top right of every tool: save the current settings
  under a name ("Under 8 MB with sound"), put them back with one click, and
  rename, delete or order them. A tool's own preset drop-down lists them too.
- **Job files:** save a tool's settings and files as a `.ffwjob` file, open it
  again later, or run it from a terminal:
  `ffmpeg-workbench --job FILE [--input FILE ...] [--output PATH]`.
- **Reorder any drop-down:** the small ⇅ beside a drop-down opens "Reorder
  drop-down menu?". Whatever is at the top is chosen whenever the tool opens -
  a built-in preset or one of your own. The order survives a language change.

### Arrange the sidebar

- Rename any tab or category, make your own categories, move any tab to any
  category, and reorder tabs and categories (right-click, or **Customise
  sidebar…** at the end of the sidebar and in the View menu).
- Hide tabs you don't use; **Hidden tabs (n)** at the bottom brings them back,
  and search still finds them.
- Starred tabs appear in **FAVOURITES** at the top of the sidebar - the same
  stars as on Home.
- **Reset sidebar…** puts everything back.

### Automate

- **Watch Folder** (new tool): choose what to run - a tool with a preset, a job
  file or one of your custom tabs - a folder to watch and where results go.
  Each new file is processed once it has finished copying; originals can move
  to a "done" folder.
- **Batch Processor:** run any tool, preset, job file or custom tab on every
  file in its list, named by a pattern (`{name}`, `{tool}`, `{n}`, `{date}`).
  Add Folder takes the file types you type ("video, audio", "mp4 mov").
- Custom tabs: **Run on a folder…** in their ⋯ menu.
- **Encode Queue:** save the queue to a file and load it back; jobs left
  unfinished when the app closed (or crashed) are offered back at the next
  start; and **When the queue finishes:** quit the app, sleep or shut down the
  computer, after a 60-second countdown you can cancel (only if every job
  succeeded).

### Subtitle Editor (new tool)

- Open an SRT, WebVTT or ASS/SSA file beside its video (each finds the other
  when they sit together), see the subtitles drawn on the picture, and fix the
  words and times as you type - or set them to the preview's moment.
- Add, delete, split and join lines; move a selection, everything after a
  line, or every line earlier or later; overlapping lines are marked.
- Undo and redo; saving keeps the file's format, encoding and line endings
  (an ASS file's styles and untouched lines stay byte for byte); Save As
  converts between the formats.
- **📝 Edit** beside the Hard-Subber's subtitle file, and **📝 Edit them** after
  Auto-Subtitles.

### Faster and better sound and picture

- **Video is decoded on the graphics card** in every tool when the computer
  has one that works (NVIDIA, Intel, AMD, Apple), and on the processor when it
  can't - automatically, job by job. Settings › Behaviour › "Decode video with"
  chooses the method.
- **Surround sound:** the Codec Cruncher, Format Converter, Audio Extractor and
  the command line's `convert` keep 5.1 / 7.1 sound, or mix it down to stereo
  with the dialogue kept clear, or Pro Logic II style. The Audio Converter's
  "Stereo" keeps dialogue clear too, and it has a "Stereo - Pro Logic II".
- **Keep AC-3, E-AC-3, DTS and TrueHD untouched:** copied as they are when the
  format holds them, encoded otherwise. "Copy" now also copies DTS and TrueHD
  into MKV.
- HDR10 video put side by side or in a grid now stays HDR10.
- **Video Collage:** up to 100 clips (was 25), grids up to 10 × 10, clips read
  in the background, several clips moved or removed at once, and a gentler mix
  for many soundtracks.
- **Webcam Studio:** 1440p and 4K video sizes, 4K cameras recorded smoothly,
  and a note when a USB 2 port holds a camera back.
- **Text Blurrer:** leaves, grass and other scenery are offered as sure finds
  much less often; real text is found just as well.

### Drag and drop

- A dropped file goes to the box made for it: subtitles on the Hard-Subber
  fill its subtitle box, a picture fills a page's picture box, and sound
  dropped once a video is loaded becomes the music (Music Ducker) or the new
  audio (Audio Replacer).
- Files dragged from some file managers (with spaces, accents or drive letters
  in their names) open properly.

### Languages

- **Norsk bokmål, Dansk, Suomi, עברית (Hebrew, right to left) and Català**:
  39 languages, and every new string is translated.

### Fixes

- Webcams, microphone recording and screen recording on Windows and X11 work
  again (FFmpeg 9 had stopped accepting an option they used).
- Encoding a film's 5.1 sound to Opus (MKV/WebM) failed in every tool; it works.
- Very long commands (a big collage, many inputs) work on every system: the
  filter graph goes to a file when Windows or Linux would refuse it.
- The app no longer crashes when a background job lets go of a page's setting
  or picture.
- Start's recent tools list no longer breaks after a custom tab was used.

## 1.4.6

Make your own tabs, something new in every tool, two new skins, two new
languages, a Privacy page, and FFmpeg 9.1.

### 🧩 Your own tabs

- **＋ New custom tab** (in the sidebar's new **My tabs** section, on Home and in
  the menu bar) makes a tab of your own, as many as you like. Each can be
  renamed, given an icon and a line about what it's for, moved to any section,
  favourited, copied, shared as a file, or deleted.
- A tab is made of **blocks** you add, order and set up with **✏ Edit tab**:
  - **files in and out**, and a **time range**;
  - **values** your commands use: a slider, a number, a choice, words, a tick
    box, another file;
  - **actions that run in order**, each working on what the one before made:
    any **tool of the app** (set up in its own window, as a Builder step),
    **your own FFmpeg command** (`{source}`, `{output}`, `{value:name}`,
    `{start}`, `{end}` filled in; only FFmpeg or ffprobe can run, never a
    shell), or **your own Python code** (only when turned on in Settings ›
    Privacy);
  - **previews**: a frame with a slider, the file playing, before and after, the
    waveform, or the file's facts;
  - **buttons** (run, try on 5 seconds, run one action, open the folder or the
    result, copy the commands, cancel), **notes** and a **log**.
- Custom tabs show up in favourites, recent tools, the Start page's search, the
  menus, and - with one file in and one out - as **All-in-One Builder steps**.

### Something new in every tool

**Cutting room**
- **Crossfader:** fade the whole result in from black and out at the end.
- **Quick Trimmer:** keyframes shown on the timeline; start a lossless cut exactly on one.
- **Manual Multi-Splitter:** a clip per chapter, or per time in a list copied to the clipboard.
- **The Splicer:** take the next part of the same clip in one click; remove a segment; the total length.
- **Batch Joiner:** even out the volume of clips recorded at different levels.
- **Rotate & Flip:** turn several files the same way at once.
- **Side-by-Side:** start each clip from its own moment, to line them up.
- **Beat Sync Cutter:** cut to just part of the song, and fade it out.
- **Smart Reframe:** place a still window anywhere, not only in the centre.
- **Manual Crop:** the crop can glide from one place to another (a pan).
- **Video Reverser:** play the backwards part faster or slower.
- **Freeze Frame:** freeze at several moments in one go.
- **Clip Looper:** repeat until the loop lasts a set time.
- **Multi-Clip Sequencer:** fade through black between clips.
- **Scene Detector:** save a picture of each scene.
- **Timeline Editor:** save the frame at the playhead as a picture.

**Social & format**
- **The Shortifier:** choose where the short starts.
- **Auto-Cropper:** trim a few more pixels off every edge.
- **Pro GIF Maker:** a smooth loop that fades the end into the start.
- **WebM Maker:** AV1 as well as VP9 and VP8.
- **Watermarker:** the text tiled across the whole picture.
- **Image Watermark:** a logo's plain white or black backdrop made see-through.
- **Hard-Subber:** shift subtitles that are out of step with the speech.
- **Auto-Subtitles:** subtitles for just part of a video.
- **Subtitle Converter:** leave out the text for the hard of hearing ([door slams], JOHN:).
- **Animated Titles:** a title card at each of the video's chapters.
- **Frame Extractor:** the sharpest frame near the moment chosen.
- **Contact Sheet:** skip dark frames (fades, black gaps between scenes).
- **Snapshot:** jump to the sharpest frame nearby.
- **Intro/Outro Maker:** a logo on the card.
- **Slideshow Maker:** fade in from black and out at the end.
- **Chapter Markers:** start from the chapters a video already has.
- **Thumbnail Maker:** fill another shape without black bars (crop, or over a blurred copy).
- **Video Collage:** each clip's name on its picture.
- **Video Downloader:** pick some of a playlist's videos, and skip ones downloaded before.
- **Webcam Studio:** a countdown before recording, and stop after a set time.
- **Auto Highlights:** make one reel of the highlights.
- **Screen Recorder:** a countdown before recording, and hide the window while it records.

**Audio**
- **Silence Remover:** speed the pauses up instead of cutting them.
- **Audio Extractor:** save every sound track at once, one file each.
- **Audio Replacer:** add the new sound as an extra track, keeping the original.
- **Loudness Normalizer:** normalise every sound track at once.
- **Audio Sync Shifter:** fix sound that drifts further out of sync over time.
- **The Muter:** turn chosen moments down instead of silencing them.
- **Audio Dynamics:** a rumble & hiss filter at the start of the chain.
- **Audio Mixer:** duck the music under the voices automatically.
- **Voice Isolation:** hear just what the clean-up takes away.
- **Voice Changer:** change the voice only between two times.
- **TTS Voice-Over:** lower the video's sound only while the voice speaks.
- **Waveform Editor:** bleep out a word, and hear the selection with the changes.
- **Laugh Track Remover:** clean only between two times, leaving the theme tunes alone.
- **Music Ducker:** start the music anywhere in the track, and fade it in and out.
- **Karaoke Generator:** see the next line coming (two-line karaoke).
- **Audio Converter:** change the speed, keeping the pitch.
- **MIDIfier:** a melody as one clean line of notes, on any of the 128 instruments.

**Transcoder**
- **Universal Downsizer:** split a long video into parts that each fit the limit.
- **Proxy Generator:** burn the clip name and timecode in; skip clips already done.
- **Codec Cruncher:** test 10 seconds first to see how big the file will be and how long it takes.
- **HDR to SDR:** brightness and colour sliders for the converted picture.
- **Tracks & Remux:** keep or leave out every track in a language with one tick.
- **Compare & Quality:** save any moment as a picture, side by side or as the difference.
- **Format Converter:** choose the audio quality (up to 320 kb/s), and add a whole folder.
- **Resolution Scaler:** fill the sides with a blurred copy instead of black bars.
- **Framerate Interpolator:** make a variable frame rate steady in one click; and
  **smooth motion on the graphics card** (NVIDIA optical flow, new in FFmpeg 9.1)
  where the card can do it.
- **Encode Queue:** retry failed jobs, and move waiting jobs up or down.
- **Preset Manager:** try a preset on 10 seconds and see how big the whole file would be.
- **Media Inspector:** check a whole file for damage.
- **Metadata Cleaner:** cleans photos too (JPEG, PNG, WebP), the picture untouched.
- **Batch Processor:** take in subfolders, and skip files already done.

**Colour & visuals**
- **Media Generator:** an A/V sync test, and burnt-in timecode.
- **Special Effects:** comic-book speed lines.
- **LUT Applicator:** convert log footage with a camera LUT before the look.
- **Basic Color Corrector:** auto levels and auto white balance.
- **Colour Match:** match the whole histogram, shadows to highlights.
- **Video Scopes:** check the whole video for exposure and level problems.
- **Speed Ramper:** make the result last exactly as long as you say.
- **Deshaker:** try other settings without analysing the video again.
- **Background Remover:** colour pop, and the mask on its own for editors.
- **Beauty & Skin:** tint the lips, and choose how much skin texture stays.
- **Green Screen Keyer:** shrink and soften the keyed edge.
- **Denoise:** also smooth out blockiness and colour banding.
- **Deinterlace:** check whether the video really is interlaced.
- **Sharpen:** sharpen edges only, leaving grain, skin and sky alone.
- **Picture-in-Picture:** crop the inset's own edges.
- **Privacy Blur:** oval regions, for faces.
- **Text Blurrer:** keep each box hidden a little longer, for text that fades.
- **Animated Zoom:** a handheld camera shake on any move.
- **Transition Studio:** choose where the cut happens.

### Settings › Privacy

- **Keep a log** can be turned off: nothing more is written to the log.
- **Delete securely**: the logs - or any files or folder you choose - are written
  over, then deleted (with an honest note on what SSDs and copy-on-write
  filesystems can't promise).
- Custom tabs may run **Python code** only when you turn it on here.

### Skins and languages

- Two new skins: **Light** (dark text on white, for bright rooms) and **High
  Contrast** (white and yellow on black, every text at least 4.5:1).
- Two new languages: **Telugu (తెలుగు)** and **Swedish (Svenska)** - 34 in all.
- Every new string translated into every language.

### FFmpeg 9.1

- The bundled FFmpeg is **9.1**: its rewritten AAC encoder gives better sound at
  the same size in everything the app makes, Voice Isolation's non-local means
  is back (9.1 fixed the crash it was hidden for), and 9.0.3's fixes are in.
- 9.1's AAC encoder can stall on a tone in silence in its default rate control;
  the app always uses its average-bitrate control, which never does.

### Under the hood

- Every page is now made of parts that own their own settings, no class is
  over 400 lines, and what the settings mean is plain, tested code; each page's
  look and settings are checked on every change.
- Fixes: Freeze Frame's white flash no longer whitens the video before the
  freeze; the Splicer understands times like 01:23.4; Snapshot works in every
  language; the Video Downloader fetches subtitles without freezing the window
  and its batch queue no longer stops on an item with no title; TTS
  Voice-Over's video box sits where it belongs; more labels are translated.

## 1.4.5

A bigger Timeline Editor, ten new effects, a "Surprise me" button, and work on
every page.

### Timeline Editor

- **Copy, paste and duplicate** clips (Ctrl+C, Ctrl+V, Ctrl+D).
- **Ripple delete** (Shift+Backspace) removes a clip and closes the gap it
  leaves; **Close gaps** (G) closes every gap on a track.
- **Detach sound** (Ctrl+Shift+D) puts a clip's sound on a track of its own.
- **More tracks:** add video and sound tracks as you need them.
- **Zoom to fit** (Shift+Z) shows the whole project.
- Clips show **picture thumbnails**, and sound clips their **waveform**.
- The project's name is marked **• not saved** while there are unsaved
  changes, and the project is **kept safe in the background**: after a crash,
  the next start offers to bring your work back.

### Special Effects

- **Ten new effects:** VHS tape, Retro console, Cinema widescreen, Light leaks,
  Chromatic aberration, Camera shake, Zoom pulse, Heat haze, Delay grid and
  Tiny planet.
- **🎲 Surprise me** picks a random effect.

### Surprise me

- Also on Animated Titles, Intro Maker, Slideshow Maker, LUT Applicator,
  Crossfader, Voice Changer and Karaoke: it picks a random style, look or
  transition to try.

### Screen Recorder

- On Linux desktops that need permission to record (Wayland), recording now
  works out of the box: a recorder that asks the system for permission comes
  with the app. **Full screen** can remember the screen you chose, so it doesn't
  ask every time; **Area** and **Window** ask each time.
- The **Stop** button is always in view at the top of the page.

### Fixes

- **WMV, AVI and other files with a cover picture** showed as a still frame
  in many tools: the cover was taken for the video. The real video is used now.
- Some WMV files reported **1000 frames per second**; the real frame rate is
  measured now.
- A still **picture used as a source** (a JPEG, say) gave no frame when a tool
  asked for a moment after the start.
- **FFmpeg stops when the app does**, even if the app is closed suddenly; it
  could keep running in the background before.
- **Mystical theme:** the falling stars flickered after switching themes while
  the app was open.
- On the command line, `thumbnail -o picture.png` saved a JPEG unless
  `--format png` was given; the format now follows the file name.
- After choosing another tool, **, and .** (step a frame) could go to a box on
  the page left behind.
- **Video Downloader:** only the settings that apply show - the Encode page when
  re-encoding, the Audio Only page when saving sound only, and the subtitle
  options when there is a picture. A link with no picture at all (a podcast, a
  music site) is saved as sound only by itself.
- **Laugh Track Remover:** its laugh sample, EQ band and aggressive stereo
  option now do what they say (they were ignored): the noise reduction learns
  the laughter from the sample when one is given, the EQ dips the band set, and
  aggressive keeps only the centre of the mix. Each step's settings now show
  under its own heading. It also opens in an installed copy (it tried to write
  into the app's own folder).
- **Timeline Editor:** Render, the output settings and the log always show; on
  a screen under about 1130 px tall they were pushed off the page.
- **Thumbnail Maker** scrolls: on a 1080p screen its output and its button
  were cut off.
- **Quick adjustments** (All-in-One Builder): a section's settings are greyed
  while it is off, and the frame rate can be typed in once it is on.
- **Screen Recorder** on Wayland: "Capture mouse cursor" is honoured.

### Every page

- Settings that don't apply right now are greyed out instead of looking active:
  in the Audio Exporter, Beat Sync, Screen Recorder, Thumbnail Maker,
  Watermarker, Metadata Cleaner, Proxy Generator, Frame Rate Interpolator,
  Audio Mixer, Background Remover, Compare & Quality, Text to Speech, Crop and
  the Video Downloader. The Audio Exporter's "Overwrite without asking" box,
  which did nothing, is gone (Settings decides what happens to an existing file).
- Pages fit with the fonts of a plain Debian or Ubuntu install too: long header
  lines wrap, file rows never cut off their buttons, and rows of buttons wrap.

- Every page was checked for text that's cut off or controls that are hidden,
  in English and in German (whose words run long), and fixed where needed.
  Tests now check this for every page.
- About 300 bits of text that were English-only are translated now, in all 32
  languages.

### Licence

- FFmpeg Workbench is now under the **PolyForm Noncommercial License 1.0.0**:
  free to use, study, change and share for any noncommercial purpose; commercial
  use needs permission. See LICENSE.

## 1.4.4

Fixes.

- **Exports that never finished:** now and then (about one in 25 times) an
  export with sound could keep running forever at the end instead of
  finishing. The sound is made the video's exact length by adding silence and
  cutting the rest, and the silence occasionally carried on past the cut. It
  now stops by itself. This affected the Timeline Editor most, and could also
  hit the Joiner, Grid, Crossfader, Side by Side, Picture in Picture and
  Webcam Studio recordings.

## 1.4.3

Fixes.

- **Webcam Studio:** the layer settings on the Sources page were invisible -
  what each layer shows, the camera, and the **Choose…** buttons for videos and
  pictures - and so were some on the Look, Title & logo, Sound and Photo pages.
  They all show now. A file dropped on a layer's box now goes to that layer, so
  either source can be swapped by dragging.
- **, and . step a frame** again right after picking a tool from the sidebar's
  search: the search box kept the keys, so they typed into it. Clicking a
  position slider or a timeline now always gives it the keys.
- **All-in-One Builder:** a step window closed the moment it opened could leave
  the rest of the app ignoring the mouse.

## 1.4.2

### Text Blurrer

- **Remove text instead of blurring it.** Two new kinds in "How to hide" fill
  the letters in from the picture around them, so no blurred box gives them
  away: **Remove - quick fill**, in one pass (a soft patch can show over
  detail), and **Remove - best quality**, which rebuilds the lines and texture
  behind the letters frame by frame (takes longer; uses the Vision pack). Only
  the letters themselves are filled - the picture between them is untouched.
  Blur, Pixelate and Black box are still there, marked as the quick ones.
  On the command line: `blur-text --type fill` or `--type remove`.
- Fixed: text that went faint for a while - white letters over white clouds,
  say - was only found up to that point, so it showed for the rest of the
  video. It's followed through faint stretches now, and two finds in the same
  place a few seconds apart become one.

### Everywhere

- **Open folder** next to where every tool saves: it opens your file manager
  with the result selected (or the folder, before anything is saved) - as the
  Video Downloader already did.
- Fixed: on Linux the desktop could show an "FFmpeg crashed" notice now and
  then. It came from a quick self-test the app runs on one of FFmpeg's sound
  filters; the test no longer reports to the system.

## 1.4.1

A more streamlined Video Downloader, and tools that keep themselves up to date.

### Video Downloader

- **Sign-in & bot checks** (new tab): downloads get past more "are you a bot?"
  checks on their own (on by default; the tab can switch it off).
- **Your own login, optional:** choose a browser you're signed in to (**Find my
  browsers** looks for Firefox, LibreWolf, Zen, Floorp, Waterfox, Chrome,
  Chromium, Brave, Edge, Vivaldi and Opera, Snap and Flatpak too), or give a
  cookies.txt file - Browse, or drop it on the page. If enabled, the
  downloader will use it.
- Fixed: **Fetch info** ignored the cookies.txt file (only the download used
  it), so a sign-in check stopped it even with a login given.
- **Updates itself:** when the Video Downloader opens and a newer version of
  its engine is out, it's installed in the background, checked before it's
  swapped in (only copies the app installed, and only with "Check for
  updates" on - the default). Clicking the version in the status bar still
  updates at once.

### Also

- New **DISCLAIMER.md**, in every package and shown by the Windows installer:
  FFmpeg Workbench is a tool, and what it's used for is the user's
  responsibility - only download what you own or have permission to save.
- Fixed: some pop-up windows could fail to open on KDE and a few other
  desktops ("grab failed: window not viewable").
- The new text is in all 32 languages.

## 1.4.0

The biggest release yet: a Timeline Editor, Webcam Studio, AI tools that need
no green screen, hotkeys for everything, 54 new effects and a tidier Settings.

**FFmpeg Workbench is open source, under the MIT licence** (see LICENSE): use it,
change it, share it or build on it, for anything. This covers earlier versions too.

### 🎬 Timeline Editor (new, pinned at the top)

- Edit a whole video on tracks: a main track of clips and pictures, an overlay
  track, a titles track and a music track. Drag clips to move them (between
  tracks too) or by their ends to trim them; they snap to each other and to the
  playhead.
- Split at the playhead, delete, undo and redo (100 steps), zoom the tracks.
- Each clip: in and out points, speed (the sound keeps its pitch), volume,
  fades, a crossfade from the clip before, any of the 54 Special Effects with its
  settings, and - for overlays and titles - size, place, opacity and
  **keyframes** so they move, grow, turn and fade over time.
- The preview shows any moment exactly as it will render, and **▶ Play** plays
  it live. One render makes the whole video with your chosen encoder.
- Projects save as `.ffwtl` files (open one by dropping it on the window).

### 📷 Webcam Studio (new)

- **Two layers**, each a camera, a video (or several in a row, looping) or a
  picture - so two webcams, you over a video, a video over you, side by side,
  in a corner or stacked, each with its own size, place, opacity and effects.
- **Camera controls:** mirror, turn, zoom and pan, *keep my face centred*
  (auto-framing), brightness, contrast, colour, warmth, tint, exposure,
  sharpness and a low-light boost.
- **24 live effects** (cartoon, comic book, neon, thermal, night vision, VHS,
  time-warp scan, ghost trails, kaleidoscope...).
- **Face stickers that follow you** - 24 drawn ones (sunglasses, crowns, hats,
  ears, masks, beards, heart eyes...) that move, grow and tilt with your head,
  your own PNG stickers, and **reactions**: open your mouth for a rainbow, fire
  or bubbles; close your eyes for hearts or a sleepy "Zzz".
- **Beauty**, **background removal** (AI, or a green screen), a blurred
  background, and **Match the scene**: you are lit and coloured like the video
  behind you, with its light wrapping round your edges.
- **Face Replacer:** click a face in a video and it becomes yours, live -
  warped to its angle, coloured to its light, moving as you talk.
- A **title strip** and a **logo**; a **teleprompter** and a framing grid that
  show on the preview only.
- **Voice changer** on your microphone (with *Try my voice*), and the videos'
  own sound mixed in, in sync.
- **Recording:** *editable* (the default) keeps your camera and microphone as
  they came, so you can change the look, layout, effects and voice afterwards
  and the result is always smooth; *instant* saves exactly what you see.
- **🎬 React full screen:** the video plays full screen while you are recorded;
  it stops when the video ends (or when you press Esc, if it loops), then you
  finish the look before saving.
- **Photos** with a timer, bursts, JPEG/PNG/WebP and a photo-booth strip.

### AI tools - no green screen needed (the Vision pack)

- **🪄 Background Remover (new):** cut out the person (or, with the *Anything*
  model, the main subject) and make the background see-through (.webm, .mov,
  .mkv) or replace it with a colour, a blurred copy, a picture or a video - with
  **Match the scene** lighting.
- **💄 Beauty & Skin (new):** smoother skin that keeps its texture, an even
  tone, brighter eyes and teeth - only on faces, found and followed
  automatically.
- **✨ Auto Highlights (new):** finds the best moments of a long video - laughs,
  cheering, shouting, loud moments, fast cuts, faces on screen - lists them with
  the reasons, lets you watch them, and saves them as clips, makes a short of
  one, or puts them on the Timeline Editor. Clips start and end between
  sentences when a speech model is installed.
- **🎯 Motion tracking** in Privacy Blur: draw a box round a face, number plate
  or screen and press *Follow it* - the blur follows it through the video.
- The **Vision pack** (OpenCV, NumPy, ONNX Runtime and the models: YuNet,
  MediaPipe Face Mesh, MODNet, IS-Net, VitTrack, YAMNet - all MIT or Apache
  licensed) comes with the app. Installed versions have it ready; portable
  copies unpack it once, the first time a tool needs it, and then delete the
  archive. Everything runs on this computer.

### ⌨ Hotkeys

- **Settings > Hotkeys:** every shortcut can be changed - press the new key -
  and each action can have two. 142 actions: everywhere (open, Settings, find a
  tool, back and forward between tools, full screen, quit...), a key to jump to
  every tool, keys for every tool with a player (play, frame steps, ±1 and ±10
  seconds, in and out points, render) and keys of each tool's own (the Timeline
  Editor's split, delete, undo, add title...).
- A tool's own keys only work while it is open, so they may repeat another
  tool's. The defaults never use the number pad or the Insert/Home/End/Page
  keys, which compact keyboards lack. **F1** lists the keys of the tool on show.

### Settings

- **Behaviour (new tab):** the size of everything, hardware encoding, what to do
  when the output file exists, jobs at once, low priority, notifications, the
  startup sound, the system's own file dialogs and update checks - settings the
  app had but no page showed.
- **Storage (new tab):** what the app keeps on this computer and how big it is -
  temporary files, the cache, logs, downloaded models and add-ons - emptied or
  removed safely.

- **One Settings page.** Advanced Settings and Quick Settings are now a single
  **Settings** page with tabs: FFmpeg, Defaults, Network, Skins, Language, System
  Info and Developer. "Start the app on" moved into Defaults. The sidebar section
  and the menu bar's "System" are now called **Settings**, and the Edit menu has
  one Settings entry. Favourites and recent tools saved as Advanced Settings
  still open it.
- **Tools moved to where they belong.** Media Inspector, Metadata Cleaner and
  Batch Processor are now in **Transcoder**; Screen Recorder is in **Social &
  format**, next to the Video Downloader.

### Special Effects: 54 new effects

- Two new pages, **🎨 Stylize** and **🌀 Distort & time**, in sections:
  - Colour looks: Noir, Sepia, Duotone, Film looks (vintage, cross-processed,
    bleach bypass, lomo...), Teal & orange, Colour splash, Infrared, Solarize,
    Negative, Thermal camera, Rainbow colour cycle.
  - Cameras & screens: Old film, Old TV (CRT), Night vision, Security camera,
    Hologram, Underwater.
  - Art: Posterize, Cartoon, Pencil sketch, Watercolour, Halftone dots, Pop art,
    Neon edges, Emboss, LED screen, Pixelate.
  - Light & focus: Glow, Dreamy soft focus, Spotlight, Miniature (tilt-shift).
  - Mirrors & patterns: Kaleidoscope, Kaleido tiles (a kaleidoscope made of a
    part of the picture), Mirror, Video wall, Shuffled tiles, Droste.
  - Warps & moves: Swirl, Ripple, Fisheye / pinch, Frosted glass, Pixel smear,
    Spin, Zoom blur.
  - Time: Light trails, Ghosting, Time echo, Motion X-ray, Strobe, Step-print.
  - Glitch & weather: Digital glitch, TV static, Rain, Snow.
- Every effect has its own settings - colours, speed, centre, style, pulse,
  colour cycling and more - with the same look as before as the default.
- **Where:** the whole video, or only between two times, fading the effect in
  and out. A **strength** slider mixes it with the original.
- **▶ Play** in the preview plays the effect live, as video, before you render.
  Every tool with a before/after preview can now play it live.

### More in the tools

- **Quick Trimmer:** cut the selection *out* and keep the rest; fade in and out
  (or dip to black where the cut is joined).
- **Manual Multi-Splitter:** fill the list with equal parts or a part every N
  seconds; up to 50 clips instead of 10.
- **Batch Joiner:** sort by name or date; a chapter for each clip, named after
  its file. **Multi-Clip Sequencer:** a chapter for each clip too. Joins that
  re-encode fade the sound for a few milliseconds at each join, so a cut never
  clicks.
- **Rotate & Flip:** straighten a tilted horizon by up to 10°, zoomed just enough
  that no corners show.
- **Freeze Frame:** a slow zoom in while the picture is frozen.
- **Beat Sync Cutter:** a white flash or a zoom punch on every cut.
- **Pro GIF Maker:** speed, boomerang (forwards then backwards) and a meme
  caption.
- **The Shortifier:** a video that's too long for the platform can be sped up to
  fit (up to 4×) instead of trimmed.
- **Thumbnail Maker:** *Suggest frames* finds good moments across the video.
- **Batch Processor:** run any saved preset on every file, or fit every file
  under a size limit (the Universal Downsizer's engine).
- **Denoise:** a *Flicker* method for time-lapses and flickering lights (also
  `denoise --method flicker` on the command line).
- **Open folder** now opens the folder with the saved file selected (Video
  Downloader, File > Open output folder, and after a render) - on Windows,
  KDE, GNOME, Cinnamon, MATE and Xfce.
- **Auto-Subtitles:** animated word-by-word captions burned into the video -
  highlight, pop, karaoke sweep or one big word at a time (also
  `subtitles --words STYLE`).
- **Picture-in-Picture:** a round or soft-edged picture, blend modes, and
  keyframed movement. **Image Watermark** and **Text Watermarker** can move along
  keyframes too.
- **The computer stays awake while a job runs** (a render, the Encode Queue or
  the command line), so a long render can't stop half way because it went to
  sleep. The screen still turns off and locks as usual.

## 1.3.5

### Fixed

- **Video Downloader: sound only is one choice.** A new "Save as" at the top of
  the Quality page picks MP4, MKV, WebM or MOV video, or sound only as MP3,
  M4A, Opus, FLAC or WAV. Picking sound anywhere - "Save as", the Download Mode,
  the filter, the Audio Only page, or typing a name ending in .mp3 - now
  switches everything else to match. Before, a sound format chosen in one place
  could still be saved as an MP4 with no picture. The file name follows the
  choice, and the batch queue uses it too.
- **Video Downloader: the Quality list can be read.** Its entries are short
  ("1080p 60fps · VP9 · ~120 MB"), the list opens as wide as its longest entry,
  and what the chosen entry means is written under it.
- **Video Downloader: MKV, WebM and MOV are really what you get.** A download
  that comes as a single file is now remuxed into the container you chose too,
  not only one made from separate picture and sound.
- **Ctrl+A selects everything in any text box** - the link box, file names,
  every entry in every tool and dialog - so it can be replaced or deleted in
  one go. On Linux it used to jump to the start of the line.
- **No stray menu at launch on Linux.** Since 1.3.2 the app's menu could
  appear as a small window in the screen's top-left corner when it started,
  staying until something in it was clicked. Drag-and-drop was being switched
  on for the menu too, which made it show.
- **Command line:** `download --format` also takes `mov`, `mp3`, `m4a`, `opus`,
  `flac` and `wav` (a sound format means sound only).

## 1.3.4

### New

- **Subtitle Converter.** Turns a subtitle file - or a text subtitle track
  inside a video - into SRT, WebVTT, ASS or LRC (song lyrics), whatever
  encoding it was written in. It can move every line earlier or later, and fix
  subtitles made for another frame rate (23.976 ↔ 25 and the like). Lyrics
  files with several times per line and an `[offset:]` are understood.
- **Metadata Cleaner: keep what you choose, and add tags.** Everything it finds
  is still removed by default; untick a line (click it, or press Space) to keep
  that one - the title, say, or the date. "Also add or change tags" writes a
  title, artist, album, date, genre, comment, description or copyright into
  every cleaned file.
- **Scene Detector: black and frozen parts, and EDL lists.** "Look for" can now
  find black stretches or a frozen picture instead of scene changes - a check
  before delivering a video. Any list can be saved as an EDL, which Resolve,
  Premiere and other editors import, as well as CSV.
- **Encode Queue: low priority.** A tickbox runs jobs at low priority, so the
  computer stays responsive during a long encode.
- **Audio Dynamics: stereo width.** A new stage (off until you switch it on)
  makes stereo sound narrower, down to mono, or wider. The limiter is now
  stage 6.

## 1.3.3

### New

- **The All-in-One Builder is rebuilt around the tools themselves.** Add any of
  about fifty tools as steps, in any order and as many times as you like - blur
  text, put a logo over it, crop, resize, crop again, make a GIF. Each step
  opens that tool, whole, in a window over the builder (its preview, its
  options, its buttons); "Save and return" keeps its settings, and ⚙ opens it
  again. A step after the first works on, and shows, the video as the earlier
  steps leave it. Steps can be moved, copied and removed; a step that depends
  on positions or times is flagged when an earlier step changes.
- **One encode, however the steps are mixed.** Rendering joins the steps into
  as few FFmpeg runs as it can - usually one - and says so above the Render
  button. Where a step has to run on its own (it does several passes, or works
  in Python), the video is handed to it lossless, so the picture is still only
  compressed once. If a joined command ever fails its quick check, those steps
  simply run one at a time.
- **Recipes.** Save a step list and open it again, on the same video or another
  (steps are set up for the new video when you render).
- **Text Blurrer: your own logo or text on top** of what it hides - optional,
  under "How to hide them", with size and opacity, shown in the preview.

### Changed

- The old builder's sections (trim, size, speed, colour, sound, caption,
  fades) are now one step, "Quick adjustments".

## 1.3.2

### New

- **Text Blurrer.** Finds the text laid over a video - names, handles,
  captions, phone numbers, logos - with the times each is on screen, and blurs,
  pixelates or blacks out the ones you click. It needs no download: overlaid
  text keeps its edges still while the picture behind it moves, even when it's
  half see-through. A chosen box can be resized, and you can draw your own.
  Also on the command line as `blur-text` (`--find` lists what's there).

### Fixed

- **Drag and drop works.** Dropping files on the window never worked in the
  release packages (the drag-and-drop library was there but never loaded, and
  registering the window threw). Now a file dropped on any tool loads there,
  and seven more tools take one (The Splicer, Contact Sheet, Intro/Outro Maker,
  Audio Mixer, TTS Voice-Over, Special Effects, Encode Queue).
- **HDR video stays right in every tool.** Re-encoding a phone's HDR video with
  most tools wrote an 8-bit file still labelled HDR (banding, wrong colours on
  many players). Now HEVC, AV1 and VP9 outputs keep the HDR in 10-bit, with its
  brightness information, and other outputs are converted to normal video
  properly.
- In other languages, Special Effects' split-open always went horizontal; the
  cinema-bars and downloader audio-quality defaults weren't among their own
  choices.

### Changed

- **Boxes on the picture are easier to drag.** Manual Crop has a handle in the
  middle of each edge as well as the corners; an edge can be grabbed anywhere
  along it and moves only that edge; the cursor shows what a drag will do.
  Privacy Blur's boxes can now be moved and resized on the picture too.
- **Every drop-down is translated.** About 120 sets of choices, hints and
  sample texts across 70 tools were still in English; they're now in all 32
  languages, and a test builds every tool in a made-up language to keep it so.

## 1.3.1

### Changed

- **The whole app is translated.** Every label, button, message, log line and
  page description added or opened up for translation in 1.3.0 is now
  translated into all 31 other languages, as is the Video Downloader's notice.
  The languages that were behind (Romanian, Swahili, Malay, Bengali, Urdu,
  Persian, Filipino and Nigerian Pidgin) are now complete too. Commands, file
  names, codec and program names stay exactly as they are.
- **Older translations checked line by line.** Many earlier machine
  translations were wrong: shown against the wrong label, using the wrong
  sense of a word ("duck" as the bird, "crop" as a plant), cut short, or with a
  command-line option or filter name translated. Romanian, Swahili, Malay,
  Bengali, Urdu, Persian and Filipino were re-translated in full; the other
  languages had their mistakes corrected. British English now matches the
  current English everywhere.

## 1.3.0

### Fixed

- **Mystical's falling stars on Linux.** They were drawn behind the window's
  panels, so they never showed. They now fall over the whole window (an
  overlay cut to the stars themselves, so every click still reaches the app).
- **Switching theme without restarting** left some colours from the old theme
  behind: buttons, text boxes, menus and drop-downs. Every colour now follows
  the theme.

### Changed

- **Much more of the app can be translated.** About 1,100 labels, titles,
  messages and log lines (and the Start page's goals and suggestions) were fixed
  in English; they now come from the language files, ready for translating. About
  1,200 old entries nothing used are gone from every language file. The Video
  Downloader's notice is translated too (Chinese (Traditional), Czech, Greek and
  Hungarian so far), with each translation saying the English text is the one
  that counts.

## 1.2.9

### Changed

- The Video Downloader is described in general terms (on its page, on the
  Start page, on the command line and in the README): it saves videos and audio
  you have the right to download.

### Updated

- yt-dlp 2026.11.23 (site fixes), whisper.cpp b5907 (1.9.6) for speech to
  text, FluidSynth 2.6.3 on Windows. FFmpeg stays at 9.0.2.

## 1.2.8

### New

- **Four new languages:** Traditional Chinese (繁體中文), Czech (Čeština),
  Greek (Ελληνικά) and Hungarian (Magyar), every string translated. A
  computer set to Taiwanese, Hong Kong, Czech, Greek or Hungarian starts in
  that language. Settings → Language switches at any time.
- **Paste a video link on the Start page** and the Video Downloader opens and
  starts downloading it with your current settings. A playlist or channel link opens there with its
  details fetched, so you can choose what to download.

### Changed

- **Downloads are shareable by default.** The Video Downloader's first
  Quality choice is now *Best for sharing*: H.264 video with AAC sound, which
  every site, phone and editor accepts. The best a site offers is often AV1 or
  VP9 with Opus, which many sites, phones and TVs refuse. *Highest quality* is
  still the next choice down. The command line's `download` does
  the same. A video-only format picked from the list gets AAC sound when it is
  H.264.

### Fixed

- Video Downloader: with the Quality list filtered (say to 720p), the
  download used the row at the same position in the whole list instead of the
  one chosen.
- Bengali: a label that showed the wrong text now shows the English until it
  is translated.

## 1.2.7

### Fixed

- TTS Voice-Over: the offline voice gave up whenever it took more than half a
  second, which on Windows it nearly always does. It now waits for the voice
  as long as it needs (up to its usual time limit).
- Screen Recorder: a recording that didn't stop when asked kept running; it
  is now stopped.

## 1.2.6

### A new name: FFmpeg Workbench

The app is now called **FFmpeg Workbench** - a plainer name for what it is,
in a new repository. On the command line the program is `ffmpeg-workbench`;
on Windows the helper is `ffw-cli.bat`. The Windows installer replaces 1.2.5;
on Linux the package has a new name, so remove the old package first if you
have it.

### New

- **Contact Sheet** (Social & Format): a grid of frames from a video with its
  details on top - file name, size, duration, resolution, frame rate, bit
  rate, video and audio codecs - and each frame's time. It appears as soon as
  a video is opened and changes as you go:
  - any grid from 1×1 to 12×20 (or a preset), tile width, gaps, margin,
    borders and colours;
  - **Previous set / Next set** show other moments from the video - each set
    lands between the ones before, so none repeats;
  - frames evenly spread or **at shot changes**, and the start and end (titles,
    credits) can be left out;
  - choose which details show, or give the sheet a title; times in any corner
    or off; tile numbers; font, size and colour;
  - PNG, JPEG or WebP. Frames are taken with fast seeking, so a two-hour film
    takes seconds. Also on the command line: `contact-sheet`.
- **Slideshow Maker, much bigger:**
  - slides can be photos, **animated GIFs** (they play, looping to fill their
    time), **video clips** (any part, with or without their own sound) and
    **title or ending cards**;
  - every slide can have its own time, transition, motion and caption;
  - **61 transitions** in groups - fades, wipes, slides, soft edges, shapes,
    slices and effects - including two new ones, **fading squares** (the
    picture changes square by square) and **swirl**, or a random one per
    slide; **Preview** plays the selected slide into the next;
  - **music**: several tracks one after another, starting part-way into the
    first, fade in and out, quieter while a video clip speaks; **fit the
    slideshow to the music**, and **change slides on the beat**;
  - sort by name or date, shuffle; bars in any colour; an Instagram portrait
    size.
- **Crossfader**: the same 61 transitions, including fading squares and swirl.

### Easier

- Every time box in the app works the same way: type 12.5, 1:02.5 or
  1:02:03, press 🎞 to find the moment by looking at the frames, or ◉ to take
  the frame the preview shows. A time that can't be read says which box and
  what to type, instead of a general error.

### Fixed

- Video Downloader: in languages other than English, choosing a custom
  re-encode size didn't show the box to type it in.
- Screen Recorder: "Auto (GPU when available)" was the starting codec but
  missing from the list, so it couldn't be chosen again.
- TTS Voice-Over: a saved AAC file now gets the usual .m4a extension.
- Start page: long goal names ("Convert to another format", "Inspect, batch &
  automate") were cut off; they now wrap.
- The Output box's title is translated like the rest of the page, and a few
  labels (mostly in Settings) that showed an internal name instead of their
  text now read properly in every language.
- Audio Converter: asking for variable bitrate on a format that has none no
  longer produces a broken command.

### Under the hood

- **Pages only build the window.** Every FFmpeg command now comes from the
  engine (`core/ops`), so the window and the command line share one version
  of each; a page never builds a command or imports another page, and tests
  keep it that way. Every move was checked by comparing the old and new
  commands.
- **One kit for every page**: the title, the scrolling body, form rows, file
  and folder rows, the Output box (encoder and where the result goes), the
  render button, the log and the colour picker each come from one place,
  checked by tests - a fix there reaches all 83 tools.
- **Short, named steps**: no function is longer than 80 lines or 35
  statements, more complex than 15 or takes more than 8 settings, with no
  exceptions. Pure logic found inside pages moved to the engine: chapter
  parsing and video sites' chapter rules, the media inspector's notes, the
  built-in LUT looks, preset import checks, subtitle encoding fixes, the
  audio converter's formats and the voice presets.
- **Strictly typed**: the whole app (engine, window and every page) passes
  pyright's strict mode with zero errors, and every function's parameters
  and result are annotated - both checked in CI. Lists of widgets are small
  typed classes instead of dictionaries.
- Lambdas are one step; anything more has a name (checked by a test).
- Every drop-down that the code acts on is read by what was chosen, never by
  its (translated) text - checked by a test.

## 1.2.5

### Smoother

- **No more short freezes when opening a tool.** What the bundled FFmpeg can
  do (its filters, whether your graphics card's Vulkan driver works, whether
  one noise filter is safe on this build) is now checked in the background
  when the app starts and remembered between sessions. HDR to SDR, Voice
  Isolation, the Resolution Scaler, Denoise and Animated Zoom open at once.
- The Media Inspector, HDR to SDR, the Video Downloader and Advanced Settings
  read files and ask programs in the background instead of pausing the window.
- Frame previews of 10-bit and HDR video are about a quarter of the size, so
  scrubbing is lighter.
- The TTS page no longer loads the online voice engine until it is used.
- An idle window wakes the processor far less often (kinder to laptop
  batteries).

### Sturdier

- Every program the app starts now has a time limit, can be stopped, and is
  stopped when the app closes - nothing is left running in the background.
- A broken settings file can no longer overwrite the good backup copy.
- Settings edited by hand with a wrong value fall back to the default for that
  setting (with a note in the log) instead of misbehaving.
- Problems that used to be silently ignored are now written to the log.

### Fixed

- Special Effects: Emoji, Subscribe reminder and Camera shake renders read
  their settings safely (they could fail or use stale values).
- HDR to SDR: pressing Render straight after choosing a file could use the
  previous file's details.
- TTS Voice-Over: playing the result works on Linux and macOS.
- The Encode Queue's job editor is spaced correctly on HiDPI screens.
- Recently used tools and favourites are stored by tool id, so they survive
  tool renames (lists saved by earlier versions are read as before).

### Under the hood

- The code was reorganised along the lines of *Robust Python*, *Effective
  Python*, *Fluent Python* and *High Performance Python*: an engine that
  never touches the window, typed settings and tool ids, page contracts,
  one gateway for programs and one for background work, a typed error tree,
  and tests that keep the structure from eroding. See
  [ARCHITECTURE.md](ARCHITECTURE.md).
- The type checker (pyright) reports no errors anywhere in the code, and CI
  keeps it that way.
- Python 3.11 or newer is needed to run from source.

## 1.2.4

### New

- **Snapshot** (Social & format): save any frame of a video as a full-size
  PNG. Step to the exact frame, see on the right exactly how the picture will
  look, and save (Ctrl+S) or Quick save. It makes stills look their best by
  default: colours converted with the video's own colour standard in full
  range with full-detail colour edges, the pixel shape corrected for
  anamorphic video, HDR tone-mapped to normal colours, and interlacing combs
  removed. Optional: crop black bars, sharpen, reduce noise, brightness /
  contrast / saturation, half or double size, 16-bit PNG.
- **, and . step one frame** back and forward (with Shift, one second) in
  every tool that picks a moment in a video: the Trimmer, the timelines of
  the Multi-Splitter and Splicer (click the in or out handle first to move
  it), every before / after preview, and the position sliders of Freeze
  Frame, Clip Looper, GIF Maker, Frame Extractor, Manual Crop and more. Steps
  land exactly on frames, so cuts can be frame-accurate. Typing a comma or
  full stop in a text box still types it.
- **Set a start or end from the frame shown** wherever a tool has a preview:
  the i and o keys and ◉ buttons in GIF Maker (new End here button, which
  sets the length), Clip Looper, The Muter, the Multi-Clip Sequencer, Privacy
  Blur (new To here), Image Watermark and Picture-in-Picture ("only from /
  to"), Animated Zoom (its from / to / at times) and Animated Titles (each
  card's start and end); i adds a chapter in Chapter Markers. i and o now
  also work straight after stepping with , and . (they were ignored while the
  position slider had the keyboard).
- **🎞 Pick a frame** for the start / end times of tools without a preview
  (WebM Maker, Universal Downsizer, the All-in-One Builder's trim and text
  times, and every Special Effects "at" time): a small window with the
  frame, a slider, ◀ ▶ and the , and . keys; Enter uses that frame.
- Video Scopes and Chapter Markers' sliders step frame by frame too.

### Fixed

- **Manual Multi-Splitter**: the timeline did nothing - every new clip was
  0:00 to 0:10. Add Split Range now takes the range selected on the
  timeline, each clip has a From timeline button, and a dropped or opened
  file loads the timeline too (before, only Browse did).
- **Thumbnail Maker** shows the thumbnail itself as you change it (the frame,
  size, colour and text); before, there was no preview in the app at all.
- The Trimmer and Thumbnail Maker sliders were too coarse to reach every
  frame.
- **Thumbnail Maker, Chapter Markers and Laugh Track Remover** only filled in
  the file name when a video was dropped on them or opened with File > Open;
  its length (and now the preview) wasn't loaded until you typed the path.
- Manual Multi-Splitter numbers the clips 1, 2, 3... again after one is
  removed, and its time boxes are wide enough for milliseconds.
- Some tool names in Bengali, Persian and Urdu were wrong (Frame Extractor
  showed as "Video", "Audio Replacer" and "Slideshow Maker").

## 1.2.3

### Fixed

- **The app closed straight away on HiDPI Linux screens** (display scaling of
  150% or more, e.g. GNOME at 200%) with "X Error of failed request: BadValue
  ... X_CreatePixmap". The Start page kept widening itself until the window
  was too big for the X server.
- **The preview stayed empty in Image Watermark** whenever a logo was chosen
  ("Could not decode a frame here"). The same happened in the Green Screen
  Keyer with a photo as the background, and in Picture-in-Picture with a photo
  as the inset. Renders were never affected.

### Changed

- **Proper HiDPI support.** On a scaled screen (125%, 150%, 200%...) the whole
  interface now grows with the text: spacing, borders, panels, previews,
  timelines, waveforms, graphs, table rows, scrollbars and the window itself.
  Before, only the text grew, so it was cramped and cut off. Linux picks up
  the scale from the desktop (GNOME, KDE, Xfce, MATE...), Windows from its
  display settings. The `ui_scale` setting (e.g. `1.5`) overrides it, and on
  Linux it now makes the text bigger too, not just the spacing.
- The README shows a full-size screenshot of every tool, grouped by category,
  taken with footage from the 4K version of *Big Buck Bunny*.

## 1.2.2

### New

- **Portable downloads for Windows and Linux.** Unpack the `.zip` (Windows) or
  `.tar.gz` (Linux) anywhere, e.g. your Documents or a USB stick, and run it:
  nothing is installed, no administrator password is needed, and nothing has
  to be on the computer first. Settings, cache and logs stay in a `userdata`
  folder next to the app, so it can be carried between computers. If that
  folder can't be written to (a read-only drive), the usual user folders are
  used instead.
- On Linux, `add-to-menu.sh` puts the portable app in your applications menu,
  just for you (`--remove` takes it out again). The portable Linux version also
  brings the few X11 libraries it uses (libXft, libXrender, libXcursor,
  libXfixes) for systems that lack them; the system's own are used when present.

The installers and Linux packages are still available for anyone who prefers
them.

## 1.2.1

### Fixed

- **The mouse wheel scrolled the wrong way on Linux**, in the sidebar and on
  every page. Wheel down now scrolls down everywhere.
- **Scrolling a page could change a setting.** When the pointer passed over a
  drop-down or number box while scrolling, the wheel changed its value (in
  Universal Downsizer, the size target jumped from 8 MB to 10 MB). Now they only
  respond to the wheel after you click them, as on Windows, and the page scrolls.
- A long list or log inside a page scrolls on its own instead of dragging the
  page with it, and a window in front of the sidebar scrolls itself, not the
  sidebar.
- Touchpads and smooth-scrolling mice on Windows now scroll the pages (small
  steps were ignored). Some pages also scrolled twice as far as others, and the
  Audio Exporter page scrolled even while another tool was showing.

### Changed

- **The Linux packages include their own Python** (3.14.10), so Python and Tk
  no longer need to be installed, and the online voices, system certificates and
  proxy support come included instead of being downloaded on first use. The
  packages only need the basic X11 and font libraries every Linux desktop has,
  and work on any distribution from 2018 on (glibc 2.28). Text uses your
  desktop's fonts, smoothed, as before.
- **Windows:** the bundled Python is updated from 3.14.3 to 3.14.10 (security
  and bug fixes), with Tk 9.
- Mouse back/forward buttons no longer zoom the Waveform Editor (Tk 9 reports
  them as buttons 4 and 5).

## 1.2.0

This is the biggest update yet. Every tool was rebuilt and tested on real
files, there are new tools, and the bundled programs are up to date.

### New

- **Start page.** The app opens on *"What do you want to do?"*. Pick an everyday
  goal (make a file smaller, fix the sound, post on social media, privacy...),
  search in plain words ("too big", "vertical", "hiss", "captions"), or drop in a
  file to get suggestions for it, such as *"It's 1.3 GB - shrink it"* or *"It
  contains a GPS location - remove it before sharing"*. Home still lists every
  tool.
- **HDR to SDR.** Fixes washed-out HDR video from phones and cameras. It
  detects HDR10, HDR10+, HLG and Dolby Vision. Tone mapping runs on the graphics
  card (it also handles Dolby Vision profile 5), or on the processor when there
  is no graphics card support. A before/after preview is included.
- **Tracks & Remux.** Keep, drop, reorder and label audio and subtitle tracks
  (language, title, default/forced), add tracks from other files, save any
  track on its own, and switch between MKV, MP4, MOV and WebM. Nothing is
  re-encoded.
- **Compare & Quality.** See how much quality an encode lost: VMAF, SSIM and
  PSNR, a score-over-time graph, the worst moments, and both videos side by
  side.
- **Metadata Cleaner.** Removes GPS location, phone model, dates, names and
  camera telemetry before you share a file. Nothing is re-encoded, and the file
  is checked afterwards.
- **Upscaling with FSR, NIS and AI.** The Resolution Scaler can now upscale with
  AMD FSR 1.0, NVIDIA Image Scaling, ArtCNN or Anime4K on the graphics card.
- **Video Collage, automatic layout.** Put any number of clips on one screen.
  The layout keeps every clip as large as possible. Shorter clips can loop, or
  the others can take over their space when they end.
- **Command line and AGENTS.md.** `--cli` runs 35 operations without opening the
  window, for scripts and AI assistants. AGENTS.md explains how to use them.

### Rebuilt and improved

- **Cutting room:** Crossfader, Quick Trimmer (frame-exact or instant lossless
  cuts, preview inside the app), joiners and splitters, Beat Sync, Smart
  Reframe, Side-by-Side, Crop, Rotate, Reverser, Freeze Frame, Looper, Scene
  Detector and Sequencer.
- **Social & format:** a WebM Maker Simple mode, plus rebuilt Shortifier, GIF
  maker, watermarks, titles, intro cards, frame extraction, hard subtitles,
  slideshows, chapters, thumbnails and the Video Downloader. Cancelling a
  download no longer closes the app. Downloads use the bundled Deno.
- **Auto-Subtitles** run fully offline on the bundled whisper.cpp.
- **Audio:**
  - loudness to streaming and broadcast standards
  - voice isolation with neural noise models
  - text-to-speech with online voices or the computer's own
  - mixer, music ducking, karaoke, laugh-track removal, converter
  - MIDIfier with a bundled SoundFont
  - waveform editor, dynamics, silence remover, sync shifter and more
- **Transcoder:** Universal Downsizer (fits any size limit), smart Format
  Converter (copies what fits), Codec Cruncher, Resolution Scaler, smooth frame
  rates and slow motion, proxies, Encode Queue and Preset Manager.
- **Colour & visuals:**
  - colour correction, LUTs, Colour Match, scopes, stabiliser and green screen
  - speed ramps, denoise (on the graphics card when possible) and sharpen
  - deinterlace, Privacy Blur, picture-in-picture, animated zoom and transitions
  - all 25 Special Effects work on any source
- **System:** a screen recorder (Windows, macOS, X11 and Wayland, with system
  sound), Batch Processor, settings pages, and System Info that keeps your
  details private.

### Under the hood

- One render queue for every tool, with real progress and cancelling.
- Results are written to a temporary file first. A failed or cancelled job never
  leaves half a file, and existing files are never replaced without asking.
- Graphics card encoding (NVIDIA, Intel, AMD, VA-API, Apple) is detected
  automatically, with 10-bit and HDR-aware encoding.
- Drag and drop works everywhere. Tools load only when opened, so one broken
  tool can't stop the app from starting.
- The network works in every situation: system and PAC proxies, proxy apps,
  VPNs, corporate certificates, mirrors, an offline mode and more. Everything
  happens on your computer; only downloads and online voices use the network.
- Bundled and pinned: FFmpeg 9.0.2, yt-dlp 2026.10.26, Deno 2.9.8,
  whisper.cpp, FluidSynth, the GeneralUser GS SoundFont, RNNoise models and the
  upscaling shaders. Their licences are in THIRD_PARTY_NOTICES.md.
- Over 600 automated tests render real files through every tool.

### Fixes worth knowing about

- HDR-to-SDR conversions no longer leave HDR metadata in the result, which made
  some TVs treat the converted file as HDR. This affects the Downsizer and
  Codec Cruncher too.
- Previews could get stuck on "Loading preview..." when a file was loaded
  twice in quick succession.
- Codec Cruncher could fail to open, and loading a file left the Waveform Editor and
  Universal Downsizer half set up.
- Sliders had no visible track in the dark themes, and hover and selection colours
  ignored the theme.
- Long encodes no longer fill the log with progress lines that pushed the real
  error message out of view.
- Fonts that couldn't legally be redistributed were removed and replaced with
  open alternatives.

### Packages

- **Windows:** an installer with its own Python. It upgrades earlier versions in
  place.
- **Debian, Ubuntu, Arch and Fedora:** the packages run on the system's Python
  (3.10 or newer, with Tk) and include the tested FFmpeg and other tools, so
  every distribution behaves the same.
