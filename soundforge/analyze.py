"""Analysis and self-checks - how an AI "listens" to the sound it just made.

``describe()`` gives a human/AI readable summary, ``validate()`` returns a list of problems
(fix them until the list is empty) and ``spectrogram()`` gives a text image of the spectrum.
"""

from __future__ import annotations

import math

TWO_PI = 2.0 * math.pi

from .core import Sound, as_sound

_BARS = " .:-=+*#%@"


def _db(v):
    return float("-inf") if v <= 1e-9 else 20.0 * math.log10(v)


def _finite(x):
    return x == x and x not in (float("inf"), float("-inf"))


def stats(sound):
    """Return a dict of measurements: duration, peak/RMS in linear and dBFS, DC, ZCR, centroid."""
    sound = as_sound(sound)
    mono = sound.mono().samples
    n = len(mono)
    peak = rms = dc = zc = bad = clipped = 0.0
    peak_at = 0
    if n:
        acc = 0.0
        prev = 0.0
        for i, s in enumerate(mono):
            if not _finite(s):
                bad += 1
                continue
            a = abs(s)
            if a > peak:
                peak, peak_at = a, i
            if a >= 0.999:
                clipped += 1
            acc += s
            rms += s * s
            if (s >= 0.0) != (prev >= 0.0):
                zc += 1
            prev = s
        dc = acc / n
        rms = math.sqrt(rms / n)
    return {
        "samples": n,
        "sample_rate": sound.sr,
        "channels": sound.channels,
        "duration": round(sound.duration, 4),
        "peak": round(peak, 4),
        "peak_dbfs": round(_db(peak), 1) if peak else None,
        "peak_at": round(peak_at / float(sound.sr), 4),
        "rms": round(rms, 4),
        "rms_dbfs": round(_db(rms), 1) if rms else None,
        "dc_offset": round(dc, 4),
        "zero_crossings_per_sec": round(zc / sound.duration, 1) if n else 0.0,
        "spectral_centroid_hz": round(spectral_centroid(sound), 1) if peak else None,
        "clipped_samples": int(clipped),
        "non_finite_samples": int(bad),
    }


def _bands(sr, bands):
    lo, hi = 40.0, min(16000.0, sr * 0.45)
    ratio = (hi / lo) ** (1.0 / max(1, bands - 1))
    return [lo * ratio ** i for i in range(bands)]


def _goertzel(x, freq, sr, win=None):
    """Magnitude of ``freq`` in ``x`` (optionally windowed by ``win``)."""
    n = len(x)
    if n == 0:
        return 0.0
    w = 2.0 * math.pi * freq / sr
    coeff = 2.0 * math.cos(w)
    s0 = s1 = s2 = 0.0
    if win is None:
        for v in x:
            s0 = v + coeff * s1 - s2
            s2 = s1
            s1 = s0
    else:
        for v, g in zip(x, win):
            v *= g
            s0 = v + coeff * s1 - s2
            s2 = s1
            s1 = s0
    return math.sqrt(s1 * s1 + s2 * s2 - coeff * s1 * s2)


def _hann(n):
    return [0.5 - 0.5 * math.cos(TWO_PI * i / n) for i in range(n)]


def spectrum(sound, bands=48, windows=3, size=2048):
    """Coarse log-spaced magnitude spectrum: returns ``(freqs, mags)``.

    Hann-windowed Goertzel over up to ``windows`` evenly spaced chunks of ``size`` samples
    (powers summed), so long sounds are characterised as a whole without aliasing.
    """
    sound = as_sound(sound)
    x = sound.mono().samples
    if not x:
        return [], []
    sr = sound.sr
    freqs = _bands(sr, bands)
    size = min(size, len(x))
    win = _hann(size)
    count = max(1, min(windows, len(x) // size))
    acc = [0.0] * bands
    for c in range(count):
        start = (len(x) - size) * c // count
        seg = x[start:start + size]
        for i, f in enumerate(freqs):
            m = _goertzel(seg, f, sr, win)
            acc[i] += m * m
    return freqs, [math.sqrt(v) / count for v in acc]


def dominant_freq(sound):
    """Dominant frequency in Hz (parabolic peak interpolation on the log spectrum)."""
    freqs, mags = spectrum(sound)
    if not mags or max(mags) <= 1e-12:
        return 0.0
    i = max(range(len(mags)), key=mags.__getitem__)
    ratio = freqs[1] / freqs[0] if len(freqs) > 1 else 1.0
    if 0 < i < len(mags) - 1:
        a, b, c = math.log(mags[i - 1] + 1e-12), math.log(mags[i] + 1e-12), math.log(mags[i + 1] + 1e-12)
        den = a - 2.0 * b + c
        delta = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
        delta = max(-0.5, min(0.5, delta))
    else:
        delta = 0.0
    return freqs[i] * ratio ** delta


def spectral_centroid(sound, bands=48):
    """Approximate spectral centroid in Hz (brightness: hiss is high, booms are low).

    Energy-weighted mean over log-spaced bands; when one narrow peak dominates the sound
    (a tone) its interpolated peak frequency is returned instead so pure notes read true.
    """
    freqs, mags = spectrum(sound, bands)
    total = 0.0
    weighted = 0.0
    for i, (f, m) in enumerate(zip(freqs, mags)):
        lo = freqs[i - 1] if i else f * 0.8
        hi = freqs[i + 1] if i + 1 < len(freqs) else f * 1.25
        mass = m * m * (hi - lo)  # energy-weighted
        total += mass
        weighted += f * mass
    if total <= 1e-12:
        return 0.0
    i = max(range(len(mags)), key=mags.__getitem__)
    peak_mass = mags[i] ** 2 * (freqs[min(i + 1, len(freqs) - 1)] - freqs[max(i - 1, 0)])
    if peak_mass / total > 0.6:
        return dominant_freq(sound)
    return weighted / total


def spectrogram(sound, frames=40, bands=24, floor_db=-70.0):
    """Return ``frames`` rows of ``bands`` dB values (time left to right, low to high freq)."""
    sound = as_sound(sound)
    x = sound.mono().samples
    frames = max(1, int(frames))
    if not x:
        return [[floor_db] * bands for _ in range(frames)]
    win = max(8, len(x) // frames)
    freqs = _bands(sound.sr, bands)
    rows = []
    for fi in range(frames):
        start = fi * len(x) // frames
        seg = x[start:start + win]
        if len(seg) < 8:
            seg = seg + [0.0] * (8 - len(seg))
        hann = _hann(len(seg))
        vals = [_db(_goertzel(seg, f, sound.sr, hann) / len(seg)) for f in freqs]
        top = max(vals)
        row = [max(floor_db, v - top) for v in vals]
        rows.append(row)
    return rows


def ascii_spectrogram(sound, frames=48, bands=14, floor_db=-60.0):
    """Text spectrogram - low frequencies at the bottom. An AI can read this to verify a sound."""
    rows = spectrogram(sound, frames, bands, floor_db)
    lines = []
    for b in range(bands - 1, -1, -1):
        line = ""
        for r in rows:
            v = r[b]
            idx = int((v - floor_db) / (-floor_db) * (len(_BARS) - 1))
            line += _BARS[max(0, min(len(_BARS) - 1, idx))]
        lines.append(line)
    return "\n".join(lines)


def waveform(sound, points=64):
    """Peak envelope resampled to ``points`` values in 0..1."""
    sound = as_sound(sound)
    x = sound.mono().samples
    points = max(1, int(points))
    if not x:
        return [0.0] * points
    peak = max((abs(v) for v in x), default=0.0) or 1.0
    out = []
    for i in range(points):
        a = i * len(x) // points
        b = max(a + 1, (i + 1) * len(x) // points)
        out.append(round(max(abs(v) for v in x[a:b]) / peak, 3))
    return out


_WAVE_BARS = "▁▂▃▄▅▆▇█"


def ascii_waveform(sound, points=48):
    """Text waveform strip, e.g. ``▁▃█▆▃▁▁``."""
    return "".join(_WAVE_BARS[min(len(_WAVE_BARS) - 1, int(v * (len(_WAVE_BARS) - 0.001)))]
                   for v in waveform(sound, points))


def describe(sound):
    """Human-readable summary string - always print this before exporting."""
    sound = as_sound(sound)
    st = stats(sound)
    name = " '%s'" % sound.name if sound.name else ""
    head = "Sound%s: %.3f s, %d samples, %s, %d Hz" % (
        name, st["duration"], st["samples"], "stereo" if st["channels"] == 2 else "mono", st["sample_rate"])
    peak = st["peak_dbfs"]
    if peak is None:
        body = "  silent (all zeros)"
    else:
        body = "  peak %.2f (%.1f dBFS)  rms %.3f (%s dBFS)  dc %+.3f" % (
            st["peak"], peak, st["rms"], st["rms_dbfs"] if st["rms_dbfs"] is not None else "-inf",
            st["dc_offset"])
        body += "\n  zero crossings %.0f/s  spectral centroid ~%s Hz  loudest at %.3f s" % (
            st["zero_crossings_per_sec"], st["spectral_centroid_hz"], st["peak_at"])
        body += "\n  waveform " + ascii_waveform(sound)
    return head + "\n" + body


def validate(sound):
    """Return a list of problem strings. An empty list means the sound is safe to ship."""
    sound = as_sound(sound)
    st = stats(sound)
    problems = []
    if st["non_finite_samples"]:
        problems.append("%d samples are NaN/Inf - check for division by zero or bad frequencies"
                        % st["non_finite_samples"])
    if st["samples"] == 0:
        problems.append("empty sound (0 samples) - give your oscillators a duration")
        return problems
    if st["duration"] < 0.01:
        problems.append("very short (%.1f ms) - probably a duration mistake" % (st["duration"] * 1000))
    if st["duration"] > 60.0:
        problems.append("very long (%.1f s) - sound effects are usually under 10 s" % st["duration"])
    if st["peak"] == 0.0:
        problems.append("silent (all zeros) - raise the gain or fix the envelope")
    elif st["peak"] < 0.05:
        problems.append("very quiet (peak %.1f dBFS) - call .normalize()" % st["peak_dbfs"])
    if st["clipped_samples"]:
        problems.append("%d samples clip (|x| >= 1) - call .gain(0.8) or .normalize()"
                        % st["clipped_samples"])
    if abs(st["dc_offset"]) > 0.02:
        problems.append("DC offset %+.3f - call .highpass(20)" % st["dc_offset"])
    mono = sound.mono().samples
    if mono and (abs(mono[0]) > 0.05 or abs(mono[-1]) > 0.05):
        problems.append("starts/ends abruptly (|x| > 0.05 at the edge) - call .fade()")
    return problems


def save_spectrogram_png(sound, path, width=640, height=240, waveform_points=160):
    """Render waveform + spectrogram to PNG (requires Pillow). Returns ``path``."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        raise RuntimeError("Pillow is required for PNG output: pip install pillow")
    sound = as_sound(sound)
    rows = spectrogram(sound, width, 64, -70.0)
    img = Image.new("RGB", (width, height), (18, 20, 28))
    px = img.load()
    spec_h = height - 70
    for x, row in enumerate(rows):
        for b, v in enumerate(row):
            y = height - 1 - int(b / 63.0 * (spec_h - 1))
            t = max(0.0, min(1.0, 1.0 - (-v / 70.0)))
            r = int(255 * t)
            g = int(200 * t * t)
            bl = int(90 * (1.0 - t) + 60 * t)
            if y < height and x < width:
                px[x, y] = (r, g, bl)
    draw = ImageDraw.Draw(img)
    wave = waveform(sound, waveform_points)
    mid = height - 36
    for i, v in enumerate(wave):
        x0 = int(i * width / len(wave))
        x1 = int((i + 1) * width / len(wave))
        draw.line((x0, mid - int(v * 26), x1, mid - int(v * 26)), fill=(120, 220, 255))
        draw.line((x0, mid + int(v * 26), x1, mid + int(v * 26)), fill=(120, 220, 255))
    draw.text((8, 4), describe(sound).splitlines()[0], fill=(230, 230, 230))
    draw.text((8, height - 66), "spectrogram (low -> high)", fill=(200, 200, 200))
    draw.text((8, height - 16), "waveform", fill=(200, 200, 200))
    import os
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    img.save(path)
    return path
