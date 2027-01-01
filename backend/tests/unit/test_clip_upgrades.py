import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.clip_editor import EXPORT_PRESETS, _matches_preset
from src.media.ffmpeg import ffprobe_video_size
from src.media.timeline import _loudness_peaks, detect_audio_peak_times
from src.video_utils import create_optimized_clip

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from highlight_eval import score_clips  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")


def _video(path, size, extra=()):
    import subprocess

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration=2",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", *extra, str(path)],
        check=True,
    )
    return path


@needs_ffmpeg
def test_real_clip_render_honours_the_resolution_cap(tmp_path):
    source = _video(tmp_path / "source.mp4", "1280x720")
    output = tmp_path / "clip.mp4"

    assert create_optimized_clip(
        source, 0.0, 2.0, output, add_subtitles=False, output_format="vertical_fit",
        extend_to_sentence=False, max_short_side=720,
    )
    assert ffprobe_video_size(output) == (720, 1280)


@needs_ffmpeg
def test_only_a_clip_that_meets_the_preset_is_copied(tmp_path):
    ready = _video(tmp_path / "ready.mp4", "1080x1920", ["-b:v", "2M"])
    small = _video(tmp_path / "small.mp4", "720x1280")

    assert _matches_preset(ready, EXPORT_PRESETS["tiktok"])
    assert not _matches_preset(small, EXPORT_PRESETS["tiktok"])


def test_peaks_are_loud_against_their_surroundings():
    samples = [(float(t), -30.0) for t in range(120)]
    samples[70] = (70.0, -12.0)

    assert _loudness_peaks(samples, 8) == [70.0]


@needs_ffmpeg
def test_audio_peak_is_found_in_a_real_file(tmp_path, monkeypatch):
    import subprocess

    path = tmp_path / "audio.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=duration=20",
         "-af", "volume='if(between(t,10,11),1,0.05)':eval=frame", "-c:a", "aac", str(path)],
        check=True,
    )

    assert detect_audio_peak_times(path) == [pytest.approx(10.0, abs=1.0)]


def test_highlight_eval_counts_bad_cuts_and_recall():
    transcript = "\n".join([
        "[00:00 - 00:05] Speaker A: This is the setup and",
        "[00:05 - 00:10] Speaker A: but here is the point.",
        "[00:10 - 00:15] Speaker A: Another full thought.",
    ])

    report = score_clips([("00:05", "00:10")], transcript, [["00:05", "00:10"], ["00:10", "00:15"]])

    assert report["mid_sentence_starts"] == 1
    assert report["weak_openings"] == 1
    assert report["mid_sentence_ends"] == 0
    assert report["recall"] == 0.5


def test_rerank_attaches_caption_cues_to_its_candidates():
    from src.ai import CandidateRanking, TranscriptSegment, apply_candidate_ranking

    candidate = TranscriptSegment(start_time="00:00", end_time="00:20", text="Save money first")
    ranking = CandidateRanking.model_validate({"ranking": [
        {"candidate_id": 0, "score": 80, "emphasis": [{"keyword": "money", "emoji": "\U0001F4B0"}]}
    ]})

    (ranked,) = apply_candidate_ranking([candidate], ranking)

    assert ranked.caption_cues == [{"keyword": "money", "emoji": "\U0001F4B0"}]
    assert "caption_cues" not in TranscriptSegment.model_json_schema()["properties"]
