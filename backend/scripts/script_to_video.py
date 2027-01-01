"""Turn a script into a vertical video with a voiceover, footage and captions.

    uv run --with edge-tts python scripts/script_to_video.py script.txt -o video.mp4

Each non-empty line of the script is one scene. Start a line with ``[search words]``
(in English) to say what footage it needs:

    [busy market] Small shops are moving online.
    [mobile phone] آج ہر دکان فون پر ہے۔

Footage comes from ``--media`` (your own videos and images, used in order), else
from Pexels when ``PEXELS_API_KEY`` is set, else a plain background. The voice is
Microsoft Edge's read-aloud service through ``edge-tts``: free and keyless, but
unofficial, so the script text is sent to Microsoft and it may stop working.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.broll import ensure_footage_file, search_footage  # noqa: E402
from src.config import get_config  # noqa: E402
from src.media.ffmpeg import (  # noqa: E402
    build_final_video_encode_args,
    ffprobe_duration,
    subtitles_filter_fragment,
)

VOICES = {"en": "en-US-AriaNeural", "ur": "ur-PK-UzmaNeural"}
IMAGES = {".jpg", ".jpeg", ".png", ".webp"}
VIDEOS = {".mp4", ".mov", ".mkv", ".webm"}
CAPTION_WORDS = 5


def parse_script(text: str) -> list[tuple[str, str]]:
    """(footage search words, spoken text) for every non-empty line."""
    scenes = []
    for line in text.splitlines():
        match = re.match(r"\s*(?:\[([^\]]*)\])?\s*(.*?)\s*$", line)
        keywords, spoken = (match[1] or "").strip(), match[2]
        if not spoken:
            continue
        if not keywords:
            # English lines can search on their own longer words.
            keywords = " ".join(re.findall(r"[A-Za-z]{4,}", spoken)[:3])
        scenes.append((keywords, spoken))
    return scenes


def _ass_time(seconds: float) -> str:
    centis = round(seconds * 100)
    return f"{centis // 360000}:{centis // 6000 % 60:02}:{centis // 100 % 60:02}.{centis % 100:02}"


def build_captions(text: str, duration: float) -> str:
    """ASS captions: short phrases, each timed by its share of the characters."""
    words = text.replace("{", "(").replace("}", ")").split()
    phrases = [" ".join(words[i:i + CAPTION_WORDS]) for i in range(0, len(words), CAPTION_WORDS)]
    total = sum(map(len, phrases))
    events, start = [], 0.0
    for phrase in phrases:
        end = start + duration * len(phrase) / total
        events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Caption,,0,0,0,,{phrase}")
        start = end
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, Bold, "
        "BorderStyle, Outline, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Caption,Noto Sans,72,&H00FFFFFF,&H00000000,-1,1,5,2,80,80,420,-1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events, "",
    ])


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def render_scene(visual: Path | None, voice: Path, text: str, output: Path) -> None:
    duration = ffprobe_duration(voice) + 0.3
    captions = output.with_suffix(".ass")
    captions.write_text(build_captions(text, duration), encoding="utf-8")
    if visual is None:
        source = ["-f", "lavfi", "-i", "color=c=0x101828:s=1080x1920:r=30"]
    elif visual.suffix.lower() in IMAGES:
        source = ["-loop", "1", "-i", str(visual)]
    else:
        source = ["-stream_loop", "-1", "-i", str(visual)]
    _ffmpeg(
        *source, "-i", str(voice),
        "-map", "0:v:0", "-map", "1:a:0", "-t", f"{duration:.3f}",
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
               f"setsar=1,{subtitles_filter_fragment(captions)}",
        *build_final_video_encode_args(),
        "-af", "apad", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(output),
    )


def join_scenes(scenes: list[Path], output: Path, music: Path | None) -> None:
    listing = scenes[0].parent / "scenes.txt"
    listing.write_text("".join(f"file '{scene.name}'\n" for scene in scenes))
    concat = ["-f", "concat", "-safe", "0", "-i", str(listing)]
    if music is None:
        _ffmpeg(*concat, "-c", "copy", "-movflags", "+faststart", str(output))
        return
    _ffmpeg(
        *concat, "-stream_loop", "-1", "-i", str(music),
        "-filter_complex",
        "[1:a]volume=0.12[bg];[0:a][bg]amix=inputs=2:duration=first:normalize=0[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-shortest",
        "-movflags", "+faststart", str(output),
    )


async def speak(text: str, voice: str, output: Path) -> None:
    try:
        import edge_tts
    except ImportError:
        raise SystemExit("The voice needs edge-tts: run with `uv run --with edge-tts ...`")
    await edge_tts.Communicate(text, voice).save(str(output))


async def pexels_visual(keywords: str, used: set[int]) -> Path | None:
    if not keywords or not get_config().pexels_api_key:
        return None
    for footage in await search_footage(keywords):
        if footage["id"] not in used:
            path = await ensure_footage_file(footage)
            if path:
                used.add(footage["id"])
                print(f"  footage by {footage['credit']} on Pexels: {footage['pageUrl']}")
                return path
    return None


async def make_video(args: argparse.Namespace) -> None:
    scenes = parse_script(args.script.read_text(encoding="utf-8-sig"))
    if not scenes:
        raise SystemExit("The script has no text.")
    own = sorted(
        path for path in (args.media.iterdir() if args.media else [])
        if path.suffix.lower() in IMAGES | VIDEOS
    )
    used: set[int] = set()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        rendered = []
        for index, (keywords, text) in enumerate(scenes):
            print(f"Scene {index + 1}/{len(scenes)}")
            voice = Path(directory) / f"voice_{index}.mp3"
            urdu = re.search(r"[\u0600-\u06ff]", text)
            await speak(text, args.voice or VOICES["ur" if urdu else "en"], voice)
            visual = own[index % len(own)] if own else await pexels_visual(keywords, used)
            if visual is None:
                print("  no footage found, using a plain background")
            scene = Path(directory) / f"scene_{index}.mp4"
            render_scene(visual, voice, text, scene)
            rendered.append(scene)
        join_scenes(rendered, args.output, args.music)
    print(f"Saved {args.output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("script", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("video.mp4"))
    parser.add_argument("--media", type=Path, help="folder of your own videos and images")
    parser.add_argument("--music", type=Path, help="background track you are allowed to use")
    parser.add_argument("--voice", help="edge-tts voice name, e.g. ur-PK-AsadNeural")
    asyncio.run(make_video(parser.parse_args()))


if __name__ == "__main__":
    main()
