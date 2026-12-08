"""The Timeline Editor (Qt): clips, pictures, titles and music laid out on
tracks, previewed at the playhead (or played live, with sound) and rendered in
one go.

The project and its rendering are core/timeline.py.  The page (page.py) holds
its parts, one file each: session.py (the project, undo and redo, autosave),
files.py (new, open, save, restore), playback.py and sound.py (the preview and
playing live), tracks.py and looks.py (the tracks and what clips show inside),
editing.py (everything done to clips), media_bin.py, inspector.py (the chosen
clip's settings) and stills.py (saving the frame at the playhead).
"""
