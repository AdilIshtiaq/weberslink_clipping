"""Turn a script into a vertical video with a voiceover, footage and captions.

Double-click START.bat on Windows (see README.txt). Each non-empty line of
script.txt is one scene; ``[search words]`` at the start picks its footage.

The voice is Microsoft Edge's read-aloud service through ``edge-tts``: free and
keyless, but unofficial, so the script text is sent to Microsoft.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import subprocess
import tempfile
from pathlib import Path

try:  # START.bat installs a ready-made ffmpeg; otherwise use the system one.
    import imageio_ffmpeg

    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FFMPEG = "ffmpeg"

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


def _ffmpeg(*args: str, folder: Path | None = None) -> None:
    subprocess.run([FFMPEG, "-y", "-v", "error", *args], check=True, cwd=folder)


def duration_of(path: Path) -> float:
    report = subprocess.run(
        [FFMPEG, "-hide_banner", "-i", str(path)],
        capture_output=True, encoding="utf-8", errors="replace",
    ).stderr
    hours, minutes, seconds = re.search(r"Duration: (\d+):(\d+):([\d.]+)", report).groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def render_scene(visual: Path | None, voice: Path, text: str, output: Path) -> None:
    duration = duration_of(voice) + 0.3
    captions = output.with_suffix(".ass")
    captions.write_text(build_captions(text, duration), encoding="utf-8")
    if visual is None:
        source = ["-f", "lavfi", "-i", "color=c=0x101828:s=1080x1920:r=30"]
    elif visual.suffix.lower() in IMAGES:
        source = ["-loop", "1", "-i", str(visual.resolve())]
    else:
        source = ["-stream_loop", "-1", "-i", str(visual.resolve())]
    _ffmpeg(
        *source, "-i", str(voice.resolve()),
        "-map", "0:v:0", "-map", "1:a:0", "-t", f"{duration:.3f}",
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
               # A bare file name avoids escaping Windows paths in the filter.
               f"setsar=1,subtitles={captions.name}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
        "-af", "apad", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(output.resolve()),
        folder=output.parent,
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


async def pexels_visual(keywords: str, key: str, used: set[int], folder: Path) -> Path | None:
    """The first unused portrait stock video for the search words, or None."""
    if not keywords or not key:
        return None
    import httpx

    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            found = await client.get(
                "https://api.pexels.com/videos/search",
                params={"query": keywords, "orientation": "portrait", "per_page": 10},
                headers={"Authorization": key},
            )
            found.raise_for_status()
            for video in found.json()["videos"]:
                files = [f for f in video["video_files"] if f["file_type"] == "video/mp4" and f["width"]]
                if video["id"] in used or not files:
                    continue
                best = min(files, key=lambda f: abs(f["width"] - 1080))
                clip = await client.get(best["link"])
                clip.raise_for_status()
                used.add(video["id"])
                path = folder / f"stock_{video['id']}.mp4"
                path.write_bytes(clip.content)
                print(f"  footage by {video['user']['name']} on Pexels: {video['url']}")
                return path
    except (httpx.HTTPError, KeyError, ValueError) as error:
        print(f"  Pexels did not work ({type(error).__name__}); check pexels_key.txt")
    return None


async def make_video(args: argparse.Namespace) -> None:
    scenes = parse_script(args.script.read_text(encoding="utf-8-sig"))
    if not scenes:
        raise SystemExit("The script has no text.")
    own = sorted(
        path for path in (args.media.iterdir() if args.media and args.media.is_dir() else [])
        if path.suffix.lower() in IMAGES | VIDEOS
    )
    used: set[int] = set()
    key = ""
    if args.key_file and args.key_file.is_file():
        key = args.key_file.read_text(encoding="utf-8-sig").strip()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        rendered = []
        for index, (keywords, text) in enumerate(scenes):
            print(f"Scene {index + 1}/{len(scenes)}")
            voice = Path(directory) / f"voice_{index}.mp3"
            urdu = re.search(r"[\u0600-\u06ff]", text)
            await speak(text, args.voice or VOICES["ur" if urdu else "en"], voice)
            visual = own[index % len(own)] if own else await pexels_visual(keywords, key, used, Path(directory))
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
    parser.add_argument("--key-file", type=Path, help="text file holding a Pexels API key")
    parser.add_argument("--voice", help="edge-tts voice name, e.g. ur-PK-AsadNeural")
    asyncio.run(make_video(parser.parse_args()))


if __name__ == "__main__":
    main()
