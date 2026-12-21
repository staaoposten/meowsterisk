"""List local Asterisk recordings, including titles from the old phonebook."""

import wave
from pathlib import Path


def titles(directory):
    path = directory / "numbersbot.txt"
    if path.is_symlink() or not path.is_file():
        return {}
    result = {}
    with path.open(encoding="utf-8-sig", errors="replace") as lines:
        for line in lines:
            number, _, title = line.partition(" - ")
            if title.strip():
                result[number.strip()] = title.strip()[:64]
    return result


def recordings(directory=Path("soundpacks")):
    labels = titles(directory)
    rows = []
    for path in sorted(directory.glob("90[0-9][0-9].wav")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            with wave.open(str(path)) as clip:
                if clip.getparams()[:3] != (1, 2, 8000) or not clip.getnframes():
                    continue
                seconds = max(1, round(clip.getnframes() / 8000))
        except (OSError, EOFError, wave.Error):
            continue
        minutes, seconds = divmod(seconds, 60)
        title = labels.get(path.stem)
        name = f"{path.stem} · {title}" if title else path.stem
        rows.append(f"{name} · {minutes}:{seconds:02}")
    return rows
