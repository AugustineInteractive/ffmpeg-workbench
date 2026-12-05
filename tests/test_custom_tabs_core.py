"""Custom tabs as data (core/custom_tabs.py): kept and read back, shared, and the
person's own FFmpeg commands filled in - only FFmpeg or ffprobe, never a shell."""

import json

import pytest

from core import custom_tabs as ct
from core.ops import chain


def test_a_new_tab_is_ready_to_use_and_kept(tmp_path):
    design = ct.starter("Make it smaller", "📉", "TRANSCODER")
    assert ct.is_custom(design.id) and not ct.is_custom("trimmer")
    kinds = [b.kind for b in design.blocks]
    assert kinds[0] == ct.BlockKind.SOURCE and ct.BlockKind.COMMAND in kinds
    assert design.is_step
    path = str(tmp_path / "tabs.json")
    ct.save([design], path)
    (back,) = ct.load(path)
    assert back.to_json() == design.to_json()


def test_missing_or_broken_files_mean_no_tabs(tmp_path):
    assert ct.load(str(tmp_path / "none.json")) == []
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert ct.load(str(bad)) == []


def test_a_block_from_a_newer_version_is_left_out(tmp_path):
    path = tmp_path / "tabs.json"
    data = {
        "tabs": [
            {
                "id": "custom:abc",
                "name": "Mine",
                "blocks": [{"kind": "hologram"}, {"kind": "note", "options": {"text": "hi"}}],
            },
            {"id": "custom:abc", "name": "Copy"},  # the same id twice: both kept
        ]
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    first, second = ct.load(str(path))
    assert [b.kind for b in first.blocks] == [ct.BlockKind.NOTE]
    assert first.id == "custom:abc" and second.id != first.id and ct.is_custom(second.id)


def test_shared_and_duplicated_tabs_get_their_own_ids():
    design = ct.starter("Mine")
    shared = ct.import_text(ct.export_text(design))
    assert shared.id != design.id and shared.name == "Mine"
    assert [b.kind for b in shared.blocks] == [b.kind for b in design.blocks]
    copy = ct.duplicate(design, "Mine 2")
    assert copy.id != design.id and copy.name == "Mine 2"
    assert not {b.uid for b in copy.blocks} & {b.uid for b in design.blocks}
    with pytest.raises(ValueError):
        ct.import_text('{"something": "else"}')


def test_a_command_is_filled_in():
    done = ct.fill_command(
        'ffmpeg -i {source} -i {source2} -vf "eq=contrast={value:contrast}" '
        "-ss {start} -to {end} {output:gif}",
        values={"contrast": "1.2"},
        sources=["/media/logo.png"],
        start="1.5",
        end="4",
    )
    assert done.program == "ffmpeg" and done.out_ext == ".gif"
    assert done.argv == [
        "ffmpeg",
        "-i",
        chain.IN,
        "-i",
        "/media/logo.png",
        "-vf",
        "eq=contrast=1.2",
        "-ss",
        "1.5",
        "-to",
        "4",
        chain.OUT,
    ]
    # "ffmpeg" may be left out; quotes keep a value with spaces together
    plain = ct.fill_command("-i {source} -metadata 'title={value:t}' {output}", values={"t": "A B"})
    assert plain.argv[0] == "ffmpeg" and "title=A B" in plain.argv and plain.out_ext == ".mp4"
    assert ct.placeholders("-i {source} {value:t} {output:.mkv}") == [
        "source",
        "value:t",
        "output:.mkv",
    ]


@pytest.mark.parametrize(
    "text,why",
    [
        ("rm -rf / {output}", "Only FFmpeg"),
        ("bash -c 'echo hi' {output}", "Only FFmpeg"),
        ("-i {source} -c copy out.mp4", "must write {output}"),
        ("-i {source} {value:nope} {output}", "No value named"),
        ("-i {source} -i {source3} {output}", "{source3}"),
        ("-i {source} -to {end} {output}", "{end}"),
        ("-i {source} {whatever} {output}", "Unknown placeholder"),
        ("-i 'unclosed {output}", "quotes"),
        ("   ", "empty"),
    ],
)
def test_a_command_that_cant_be_used_says_why(text, why):
    with pytest.raises(ct.CommandError, match=why.replace("{", r"\{").replace("}", r"\}")):
        ct.fill_command(text)


def test_shell_characters_are_just_words():
    """Nothing runs through a shell: ; | and $() are passed to FFmpeg as they are."""
    done = ct.fill_command("-i {source} -metadata 'comment=a; rm -rf ~ | $(x)' {output}")
    assert "comment=a; rm -rf ~ | $(x)" in done.argv
    assert done.argv[0] == "ffmpeg"


def test_ffprobe_needs_no_output():
    done = ct.fill_command("ffprobe -show_streams {source}")
    assert done.program == "ffprobe" and done.argv == ["ffprobe", "-show_streams", chain.IN]


def test_the_command_as_the_person_reads_it():
    done = ct.fill_command("-i {source} -c copy {output}")
    assert ct.shown(done.argv, "/v/my clip.mp4", "/v/out.mp4") == (
        "ffmpeg -i '/v/my clip.mp4' -c copy /v/out.mp4"
    )


def test_python_progress_lines():
    assert ct.progress_of("@@progress 0.25") == 0.25
    assert ct.progress_of("@@progress 7") == 1.0
    assert ct.progress_of("@@progress soon") is None
    assert ct.progress_of("hello") is None
