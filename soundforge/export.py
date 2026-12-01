"""Exporters: WAV (pure Python), compressed formats via ffmpeg, JSON manifests, data URIs."""

from __future__ import annotations

import base64
import json
import os
import shutil
import struct
import subprocess
import tempfile
from array import array

from . import analyze
from .core import DEFAULT_SR, Sound, as_sound

FFMPEG_FORMATS = (".mp3", ".ogg", ".oga", ".flac", ".aac", ".m4a", ".opus", ".wma", ".aiff", ".aif", ".caf", ".ac3", ".amr")
EXPORT_FORMATS = (".wav", ".raw", ".f32", ".json") + FFMPEG_FORMATS


def _ensure_dir(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def _interleaved(sound):
    left, right = sound._layers()
    if not sound.stereo:
        return list(left)
    out = []
    for l, r in zip(left, right):
        out.append(l)
        out.append(r)
    return out


def write_wav(sound, path, sr=None, bits=16):
    """Write a 16- or 8-bit PCM WAV file (standard library only). Returns ``path``."""
    sound = as_sound(sound)
    if sr and int(sr) != sound.sr:
        sound = sound.resample_to(int(sr))
    _ensure_dir(path)
    channels = sound.channels
    if bits == 16:
        data = array("h", (max(-32768, min(32767, int(v * 32767))) for v in _interleaved(sound)))
        if struct.pack("=H", 1) != struct.pack("<H", 1):  # pragma: no cover - big-endian hosts
            data.byteswap()
        payload = data.tobytes()
    elif bits == 8:
        payload = bytes(max(0, min(255, int(v * 127) + 128)) for v in _interleaved(sound))
    else:
        raise ValueError("bits must be 8 or 16")
    block_align = channels * (bits // 8)
    with open(path, "wb") as fh:
        fh.write(b"RIFF")
        fh.write(struct.pack("<I", 36 + len(payload)))
        fh.write(b"WAVEfmt ")
        fh.write(struct.pack("<IHHIIHH", 16, 1, channels, sound.sr,
                             sound.sr * block_align, block_align, bits))
        fh.write(b"data")
        fh.write(struct.pack("<I", len(payload)))
        fh.write(payload)
    return path


def read_wav(path):
    """Read a WAV file (8/16/32-bit PCM or 32-bit float) into a Sound."""
    import wave

    with wave.open(path, "rb") as w:
        n, ch, width, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if width == 2:
        data = array("h")
        data.frombytes(raw)
        if struct.pack("=H", 1) != struct.pack("<H", 1):  # pragma: no cover
            data.byteswap()
        flat = [v / 32768.0 for v in data]
    elif width == 1:
        flat = [(v - 128) / 128.0 for v in raw]
    elif width == 4:
        try:
            floats = struct.unpack("<%df" % (len(raw) // 4), raw)
            if max((abs(v) for v in floats), default=0.0) <= 1.5:
                flat = list(floats)
            else:
                raise struct.error
        except struct.error:
            ints = struct.unpack("<%di" % (len(raw) // 4), raw)
            flat = [v / 2147483648.0 for v in ints]
    else:
        raise ValueError("unsupported WAV sample width %d" % width)
    if ch == 1:
        return Sound(flat, sr)
    return Sound(flat[0::2], sr, flat[1::2])


def write_float32(sound, path):
    """Write raw 32-bit float PCM (headerless) - for game engines and DSP tools."""
    sound = as_sound(sound)
    _ensure_dir(path)
    left, right = sound._layers()
    payload = struct.pack("<%df" % (len(left) * sound.channels),
                          *[s for pair in zip(left, right) for s in pair]) if sound.stereo \
        else struct.pack("<%df" % len(left), *left)
    with open(path, "wb") as fh:
        fh.write(payload)
    return path


def ffmpeg_available():
    """True when the ``ffmpeg`` binary is on PATH (needed only for compressed formats)."""
    return shutil.which("ffmpeg") is not None


def write_ffmpeg(sound, path, bitrate="192k"):
    """Encode to any ffmpeg format (mp3, ogg, flac, m4a ...). Raises if ffmpeg is missing."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg is not installed - export .wav instead or install ffmpeg")
    sound = as_sound(sound)
    _ensure_dir(path)
    tmp = tempfile.mktemp(suffix=".wav")
    try:
        write_wav(sound, tmp)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", tmp]
        if path.lower().endswith((".mp3", ".ogg", ".oga", ".aac", ".m4a", ".opus", ".wma")):
            cmd += ["-b:a", bitrate]
        cmd += [path]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError("ffmpeg failed: %s" % (proc.stderr.strip() or "unknown error"))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def to_data_uri(sound, fmt="wav"):
    """Return ``data:audio/wav;base64,...`` - lets a chatbot embed audio straight into HTML."""
    import io

    sound = as_sound(sound)
    tmp = tempfile.mktemp(suffix="." + fmt)
    try:
        if fmt == "wav":
            write_wav(sound, tmp)
        else:
            write_ffmpeg(sound, tmp)
        with open(tmp, "rb") as fh:
            mime = "audio/mpeg" if fmt == "mp3" else "audio/" + fmt
            return "data:%s;base64,%s" % (mime, base64.b64encode(fh.read()).decode("ascii"))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def manifest(sound, include_samples=False):
    """JSON-serialisable description: stats, validation and (optionally) the peak waveform."""
    sound = as_sound(sound)
    info = analyze.stats(sound)
    info["name"] = sound.name
    info["validation"] = analyze.validate(sound)
    info["waveform"] = analyze.waveform(sound, 96)
    if include_samples:
        info["samples"] = [round(s, 5) for s in sound.mono().samples]
    return info


def write_json(sound, path, include_samples=False):
    """Write a JSON manifest next to your audio so a host app can show stats/waveforms."""
    _ensure_dir(path)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(manifest(sound, include_samples), fh, indent=2)
    return path


def export(sound, path, **kwargs):
    """Export by file extension: ``.wav`` (always), ``.json``, ``.raw``/``.f32``,
    and ``.mp3``/``.ogg``/``.flac``/``.m4a``/``.aac``/``.opus`` when ffmpeg is installed.
    A stereo export always keeps both channels; mono stays mono. Returns ``path``."""
    sound = as_sound(sound)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".wav":
        return write_wav(sound, path, sr=kwargs.get("sr"), bits=kwargs.get("bits", 16))
    if ext in (".raw", ".f32"):
        return write_float32(sound, path)
    if ext == ".json":
        return write_json(sound, path, include_samples=kwargs.get("include_samples", False))
    if ext in FFMPEG_FORMATS:
        return write_ffmpeg(sound, path, bitrate=kwargs.get("bitrate", "192k"))
    raise ValueError("unsupported export format %r (use %s)" % (ext, ", ".join(EXPORT_FORMATS)))
