"""Recover words Whisper dropped, without voicing again: ``relisten.py demos/<series>/<slug>``.

``voice.py`` refuses a narration whose transcript misses a stretch of the script. Usually the
voice did speak it and Whisper, on a long file, skipped it. For every missing stretch this
transcribes only the few seconds around it and splices the words into ``audio/words.json``.
When nothing is missing any more it writes ``audio/voice.json``. If a stretch is still missing,
the voice really skipped it: run ``voice.py`` again.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import subprocess
import tempfile

from voice import DROPPED_RUN

from explain.openrouter import transcribe
from explain.paths import Video, load_dotenv
from explain.plan import narration_digest
from explain.report import write_report
from explain.script import load_script
from explain.styles import load_style
from explain.timing import (
    Transcript,
    Word,
    align,
    matching_tokens,
    normalize,
    unheard_phrases,
)

MARGIN_S = 2.5
LONGEST_WORD_S = 0.9


def heard_end(word: Word) -> float:
    """When a word really ends: before a hole, Whisper stretches the last word over it.

    Args:
        word: The last word heard before the hole.

    Returns:
        Its end, at most ``LONGEST_WORD_S`` after its start.
    """
    return min(word.end, word.start + LONGEST_WORD_S)


def holes(beat_texts: list[tuple[str, str]], transcript: Transcript) -> list[tuple[float, float]]:
    """The time spans of the missing stretches, between the last word heard and the next one.

    Args:
        beat_texts: ``(beat id, say text)`` in script order.
        transcript: The narration's words.

    Returns:
        ``(start, end)`` seconds per stretch.
    """
    _, matched, units = align(beat_texts, transcript)
    count = sum(len(matching_tokens(text)) for _, text in beat_texts)
    words, spans, run = transcript.words, [], []
    for i in range(count + 1):
        if i < count and i not in matched:
            run.append(i)
            continue
        if len(run) >= DROPPED_RUN:
            before, after = matched.get(run[0] - 1), matched.get(run[-1] + 1)
            spans.append((heard_end(words[units[before].last]) if before is not None else 0.0,
                          words[units[after].first].start if after is not None else transcript.duration))
        run = []
    return spans


def main() -> None:
    """Fill every hole, then check the transcript again.

    Raises:
        SystemExit: If a stretch is still missing.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", help="demos/<series>/<slug>")
    video = Video.at(parser.parse_args().video)
    load_dotenv(video.project)
    style, script = load_style(video.style_name), load_script(video.script)
    beat_texts = [(b.id, b.say) for b in script.beats]
    for lo, hi in holes(beat_texts, Transcript.load(video.words)):
        start = max(lo - MARGIN_S, 0.0)
        with tempfile.NamedTemporaryFile(suffix=".mp3") as clip:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-to", str(hi + MARGIN_S),
                            "-i", str(video.narration_wav), clip.name], check=True)
            heard = transcribe(Path(clip.name))
        fresh = [{"word": w["word"], "start": round(w["start"] + start, 3), "end": round(w["end"] + start, 3)}
                 for w in heard]
        fresh = [w for w in fresh if lo - 0.05 <= w["start"] and w["end"] <= hi + 0.15]
        data = json.loads(video.words.read_text())
        kept = [{**w, "end": lo} if w["start"] < lo < w["end"] else w
                for w in data["words"] if not lo <= w["start"] < hi]
        after = next((w for w in data["words"] if w["start"] >= hi), None)
        if fresh and after and normalize(fresh[-1]["word"]) == normalize(after["word"]):
            fresh.pop()
        data["words"] = sorted(kept + fresh, key=lambda w: w["start"])
        video.words.write_text(json.dumps(data, indent=1) + "\n")
        print(f"  {lo:.1f}-{hi:.1f} s: {' '.join(w['word'] for w in fresh)}")
    transcript = Transcript.load(video.words)
    missing = unheard_phrases(beat_texts, transcript, DROPPED_RUN)
    if missing:
        raise SystemExit(f"Still missing: {missing}. Run voice.py again.")
    write_report(video.voice_report, narration_digest(script, style.voice), [], words=len(transcript.words))
    print(f"relisten {video.series}/{video.slug}: complete, {len(transcript.words)} words")


if __name__ == "__main__":
    main()
