"""Stage 0a: batch speech-to-text for call recordings.

Walks audio_dir recursively, transcribes every .mp3 with Whisper and writes
timestamped .txt transcripts mirroring the folder structure. Resumable —
already-transcribed files are skipped, so the job can be interrupted freely.

Filename convention (optional): if files are named
YYYY-MM-DD_HH-MM-SS_<caller>_<office>_*.mp3 the caller/office numbers are
lifted into the transcript header, where the anonymizer later hashes them.
"""
import re
import time

import mlx_whisper

from config import load_config, resolve_path

cfg = load_config()
AUDIO_DIR = resolve_path(cfg, "audio_dir")
TRANSCRIPTS_DIR = resolve_path(cfg, "transcripts_dir")
WHISPER_MODEL = cfg["models"]["whisper"]
LANGUAGE = cfg["language"]["code"]

FILENAME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})_(\d+)_(\d+)_")


def format_timestamp(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def header(filename: str) -> str:
    match = FILENAME_RE.match(filename)
    if not match:
        return f"# {filename}\n\n"
    date, clock, caller, office = match.groups()
    return (
        f"# Call {date} {clock.replace('-', ':')}\n"
        f"# Caller: {caller}  |  Office: {office}\n"
        f"# File: {filename}\n\n"
    )


def main():
    files = sorted(AUDIO_DIR.rglob("*.mp3"))
    todo = []
    for audio in files:
        target = TRANSCRIPTS_DIR / audio.relative_to(AUDIO_DIR).with_suffix(".txt")
        if not target.exists():
            todo.append((audio, target))
    print(f"Files: {len(files)} | to do: {len(todo)} | done: {len(files) - len(todo)}", flush=True)

    start = time.time()
    for i, (audio, target) in enumerate(todo, 1):
        try:
            result = mlx_whisper.transcribe(
                str(audio),
                path_or_hf_repo=WHISPER_MODEL,
                language=LANGUAGE,
                word_timestamps=False,
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            lines = [header(audio.name)]
            for segment in result["segments"]:
                lines.append(f"[{format_timestamp(segment['start'])}] {segment['text'].strip()}")
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
            elapsed = time.time() - start
            eta_min = elapsed / i * (len(todo) - i) / 60
            print(f"[{i}/{len(todo)}] OK {audio.name}  (ETA {eta_min:.0f} min)", flush=True)
        except Exception as exc:
            print(f"[{i}/{len(todo)}] ERROR {audio.name}: {exc}", flush=True)

    print(f"DONE in {(time.time() - start) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
