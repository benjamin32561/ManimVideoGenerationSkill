"""Give a voiced video a new opening and ending without voicing the middle again.

``revoice_ends.py demos/<series>/<slug> <story.yaml>``: the story file maps the slug to ``open`` (a new first
beat, spoken before the current narration), ``end`` (replaces the payoff, or its tail from the phrase
``keep_until``), ``open_show`` and ``end_show``. Only the new words are voiced. The middle keeps its exact
audio and word times, shifted by the length of the opening, and the film ends with a silent hold.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import re
import shutil
import tempfile
import wave

import numpy as np
import yaml
from voice import DROPPED_RUN

from explain.media import encode_pcm
from explain.openrouter import speak, transcribe
from explain.paths import Video, load_dotenv
from explain.plan import narration_digest
from explain.problems import Problem
from explain.report import write_report
from explain.script import load_script
from explain.styles import load_style
from explain.timing import Transcript, locate_beats, resolve_anchor, unheard_phrases

PAUSE_S = 0.55
HOLD_S = 2.8


def loudness(samples: np.ndarray) -> float:
    """RMS of the voiced part of some audio.

    Args:
        samples: 16-bit samples as floats.

    Returns:
        The RMS of samples above a small floor.
    """
    voiced = samples[np.abs(samples) > 300]
    return float(np.sqrt(np.mean(voiced ** 2))) if len(voiced) else 1.0


def edit_script(text: str, story: dict) -> str:
    """Insert the opening beat and replace the ending in ``script.yaml``, leaving the rest as written.

    Args:
        text: The script file.
        story: The slug's entry of the story file.

    Returns:
        The new file text.
    """
    def folded(words: str) -> str:
        """Words as a folded YAML block body.

        Args:
            words: The text.

        Returns:
            One indented line.
        """
        return "      " + " ".join(words.split()) + "\n"

    opening = ("  - id: previously\n    narrative_role: hook\n    unit: u0\n    say: >-\n" + folded(story["open"])
               + "    show: >-\n" + folded(story["open_show"]) + "\n")
    data = yaml.safe_load(text)
    last = data["beats"][-1]
    said = " ".join(last["say"].split())
    kept = said[:said.index(story["keep_until"])] if story.get("keep_until") else ""
    shown = (" ".join(last["show"].split()) + " ") if kept else ""
    start = [m.start() for m in re.finditer(r"^  - id: ", text, re.MULTILINE)]
    head, tail = text[:start[-1]], text[start[-1]:]
    fields = re.match(r"(?s)(.*?)    say:", tail).group(1)
    ending = (fields + "    say: >-\n" + folded(kept + story["end"]) + "    show: >-\n" + folded(shown + "NEW ENDING: " + story["end_show"]))
    first = start[0]
    return head[:first] + opening + head[first:] + ending


def main() -> None:
    """Voice the two ends, splice them on, and check every word is there.

    Raises:
        SystemExit: If the video was already done, or a stretch of the new narration is missing.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("story", type=Path)
    args = parser.parse_args()
    video = Video.at(args.video)
    load_dotenv(video.project)
    style, old = load_style(video.style_name), load_script(video.script)
    if old.beats[0].id == "previously":
        raise SystemExit("This video already has its new opening.")
    story = yaml.safe_load(args.story.read_text())[video.slug]
    transcript = Transcript.load(video.words)
    if story.get("keep_until"):
        cut_word = resolve_anchor(story["keep_until"], transcript, len(transcript.words) - 160)[0]
    else:
        payoff = locate_beats([(b.id, b.say) for b in old.beats], transcript)[-1]
        cut_word = payoff.first_word
    cut = (transcript.words[cut_word - 1].end + transcript.words[cut_word].start) / 2
    rate = style.voice.sample_rate
    with wave.open(str(video.narration_wav)) as source:
        assert source.getframerate() == rate and source.getnchannels() == 1
        middle = np.frombuffer(source.readframes(int(cut * rate)), np.int16).astype(float)
    level, pieces, times = loudness(middle), [], []
    for text in (story["open"], story["end"]):
        raw = np.frombuffer(speak(" ".join(text.split()), style.voice), np.int16).astype(float)
        pieces.append(np.clip(raw * level / loudness(raw), -32000, 32000))
        with tempfile.NamedTemporaryFile(suffix=".mp3") as clip:
            encode_pcm(pieces[-1].astype(np.int16).tobytes(), rate, Path(clip.name), "96k")
            times.append(transcribe(Path(clip.name)))
    gap = np.zeros(int(PAUSE_S * rate))
    before = (len(pieces[0]) + len(gap)) / rate
    after = before + (len(middle) + len(gap)) / rate
    joined = np.concatenate([pieces[0], gap, middle, gap, pieces[1], np.zeros(int(HOLD_S * rate))])
    words = [{"word": w["word"], "start": round(w["start"], 3), "end": round(w["end"], 3)} for w in times[0]]
    words += [{"word": w.text if hasattr(w, "text") else w.word, "start": round(w.start + before, 3), "end": round(w.end + before, 3)}
              for w in transcript.words[:cut_word]]
    words += [{"word": w["word"], "start": round(w["start"] + after, 3), "end": round(w["end"] + after, 3)} for w in times[1]]
    backup = video.audio_dir / "before_story"
    backup.mkdir(exist_ok=True)
    for path in (video.script, video.narration_wav, video.narration_mp3, video.words, video.voice_report):
        shutil.copy2(path, backup / path.name)
    pcm = joined.astype(np.int16).tobytes()
    encode_pcm(pcm, rate, video.narration_wav)
    encode_pcm(pcm, rate, video.narration_mp3, "96k")
    video.words.write_text(json.dumps({"duration": round(len(joined) / rate, 3), "words": words}, indent=1) + "\n")
    video.script.write_text(edit_script(video.script.read_text(), story))
    script = load_script(video.script)
    dropped = [Problem("unheard_speech", "error", beat, detail=f'"{text}"')
               for beat, text in unheard_phrases([(b.id, b.say) for b in script.beats], Transcript.load(video.words), DROPPED_RUN)]
    write_report(video.voice_report, narration_digest(script, style.voice), dropped, words=len(words))
    print(f"{video.slug}: opening 0-{before:.2f} s, middle shifted by {before:.2f} s, ending from {after:.2f} s, "
          f"film {len(joined) / rate:.2f} s, last {HOLD_S} s silent")
    if dropped:
        raise SystemExit("Missing speech: " + "; ".join(f"{p.subject}: {p.detail}" for p in dropped) + ". Run relisten.py.")


if __name__ == "__main__":
    main()
