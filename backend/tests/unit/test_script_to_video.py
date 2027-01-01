import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from script_to_video import build_captions, join_scenes, parse_script, render_scene  # noqa: E402

from src.media.ffmpeg import ffprobe_has_audio, ffprobe_video_size  # noqa: E402


def test_each_line_is_a_scene_with_footage_words():
    assert parse_script("[busy market] Shops move online.\n\nPeople order from phones\n") == [
        ("busy market", "Shops move online."),
        ("People order from", "People order from phones"),
    ]


def test_captions_cover_the_whole_scene_in_short_phrases():
    captions = build_captions("one two three four five six", 6.0)

    assert captions.count("Dialogue:") == 2
    assert "0:00:06.00,Caption" in captions


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_scenes_render_and_join_with_music(tmp_path):
    voice = tmp_path / "voice.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", str(voice)],
        check=True,
    )
    scenes = [tmp_path / "a.mp4", tmp_path / "b.mp4"]
    for scene in scenes:
        render_scene(None, voice, "Hello there", scene)

    join_scenes(scenes, tmp_path / "out.mp4", voice)

    assert ffprobe_video_size(tmp_path / "out.mp4") == (1080, 1920)
    assert ffprobe_has_audio(tmp_path / "out.mp4")
