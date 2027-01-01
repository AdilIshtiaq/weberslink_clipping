"""Score the default clip selection, so changes to it can be compared.

    uv run python scripts/highlight_eval.py talk.txt [--labels talk.labels.json]

``talk.txt`` holds ``[MM:SS - MM:SS] Speaker A: ...`` transcript lines. Labels are
the moments a person would pick: ``[["01:10", "01:45"], ...]``. Needs the API key
for your ``LLM``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

LINE = re.compile(r"\[(\d+:\d+) - (\d+:\d+)\]\s*(?:Speaker \w+:\s*)?(.*)")
WEAK_OPENERS = ("and ", "but ", "so ", "because ", "or ", "then ", "yeah", "um", "uh")
SENTENCE_END = (".", "!", "?", '"', "\u201d", "\u3002", "\u0964", "\u06d4", "\u061f")


def seconds(stamp: str) -> int:
    total = 0
    for part in stamp.split(":"):
        total = total * 60 + int(part)
    return total


def score_clips(clips, transcript: str, labels=()) -> dict:
    """Mechanical checks on (start, end) clips: lower is better except recall."""
    lines = [
        (seconds(m[1]), seconds(m[2]), m[3].strip())
        for m in map(LINE.match, transcript.splitlines())
        if m
    ]
    report = {"clips": len(clips), "mid_sentence_starts": 0, "mid_sentence_ends": 0,
              "weak_openings": 0, "overlaps": 0}
    spans = [(seconds(start), seconds(end)) for start, end in clips]
    for index, (start, end) in enumerate(spans):
        inside = [i for i, line in enumerate(lines) if line[0] < end and line[1] > start]
        if inside:
            first, last = inside[0], inside[-1]
            if first and not lines[first - 1][2].endswith(SENTENCE_END):
                report["mid_sentence_starts"] += 1
            if not lines[last][2].endswith(SENTENCE_END):
                report["mid_sentence_ends"] += 1
            if lines[first][2].lower().startswith(WEAK_OPENERS):
                report["weak_openings"] += 1
        report["overlaps"] += sum(
            start < other_end and other_start < end
            for other_start, other_end in spans[index + 1:]
        )
    if labels:
        # A labelled moment counts as found when a clip covers at least half of it.
        found = sum(
            any(
                min(end, seconds(b)) - max(start, seconds(a)) >= (seconds(b) - seconds(a)) / 2
                for start, end in spans
            )
            for a, b in labels
        )
        report["recall"] = round(found / len(labels), 2)
    return report


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path, nargs="+")
    parser.add_argument("--labels", type=Path, help="only with a single transcript")
    args = parser.parse_args()
    from src.ai import get_most_relevant_parts_by_transcript

    labels = json.loads(args.labels.read_text()) if args.labels else []
    for path in args.transcript:
        transcript = path.read_text(encoding="utf-8")
        analysis = await get_most_relevant_parts_by_transcript(transcript)
        clips = [(s.start_time, s.end_time) for s in analysis.most_relevant_segments]
        print(path.name, json.dumps(score_clips(clips, transcript, labels)))
        for segment in analysis.most_relevant_segments:
            print(f"  {segment.start_time}-{segment.end_time}  {segment.hook_title or segment.text[:60]}")


if __name__ == "__main__":
    asyncio.run(main())
