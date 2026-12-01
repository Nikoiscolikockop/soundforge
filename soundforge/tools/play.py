"""Play a Sound through the speakers using whatever the OS provides (no dependencies)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time

from ..core import as_sound
from ..export import write_wav


def _player():
    if sys.platform == "win32":
        return "winsound"
    if sys.platform == "darwin":
        return "afplay" if shutil.which("afplay") else None
    for name in ("aplay", "paplay", "ffplay"):
        if shutil.which(name):
            return name
    return None


def play(sound, block=True):
    """Play ``sound`` now. Returns True if a player was found and started, False otherwise."""
    sound = as_sound(sound)
    player = _player()
    if player is None:
        return False
    fd, path = tempfile.mkstemp(prefix="soundforge_", suffix=".wav")
    os.close(fd)
    try:
        write_wav(sound, path)
        if player == "winsound":
            import winsound

            flags = winsound.SND_FILENAME if block else winsound.SND_FILENAME | winsound.SND_ASYNC
            winsound.PlaySound(path, flags)
            if not block:
                time.sleep(min(0.5, sound.duration))
            return True
        cmd = {"afplay": ["afplay", path], "aplay": ["aplay", "-q", path],
               "paplay": ["paplay", path],
               "ffplay": ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", path]}[player]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if block:
            proc.wait()
        else:
            time.sleep(0.5)
        return True
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
