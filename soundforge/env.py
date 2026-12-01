"""Envelopes - amplitude shapes over time. All functions return plain sample lists."""

from __future__ import annotations

import math

from .core import DEFAULT_SR, Sound, n_samples

SHAPES = ("decay", "adsr", "ar", "perc", "flat", "tremolo", "gate", "swell")


def _check(n):
    if n <= 0:
        raise ValueError("envelope length must be positive")


def decay(n, tau=0.2, sr=DEFAULT_SR, floor=0.0):
    """Exponential decay; ``tau`` is the time constant in seconds (drops to 37 % after tau)."""
    _check(n)
    k = -1.0 / (tau * sr)
    return [math.exp(k * i) * (1.0 - floor) + floor for i in range(n)]


def adsr(n, attack=0.01, decay_=0.1, sustain=0.7, release=0.1, sr=DEFAULT_SR):
    """Classic ADSR: attack/decay/release in seconds, ``sustain`` is a 0..1 level.

    The release phase is taken from the end of the buffer, so the sound always ends at zero.
    """
    _check(n)
    a = min(n, max(1, n_samples(attack, sr)))
    d = min(n - a, n_samples(decay_, sr))
    r = min(n, max(1, n_samples(release, sr)))
    out = [sustain] * n
    for i in range(a):
        out[i] = (i + 1.0) / (a + 1.0)
    for i in range(d):
        out[a + i] = 1.0 + (sustain - 1.0) * (i + 1.0) / (d + 1.0)
    for i in range(r):
        level = sustain * (r - 1 - i) / float(r)
        idx = n - r + i
        out[idx] = min(out[idx], level)
    return out


def ar(n, attack=0.01, release=0.2, sr=DEFAULT_SR, curve=1.0):
    """Attack/release swell: rises for ``attack`` seconds, falls for ``release`` seconds."""
    _check(n)
    a = min(n, max(1, n_samples(attack, sr)))
    r = min(n - a if n > a else 0, n_samples(release, sr))
    out = [1.0] * n
    for i in range(a):
        out[i] = ((i + 1.0) / (a + 1.0)) ** curve
    for i in range(r):
        out[n - r + i] = min(out[n - r + i], (1.0 - i / float(r + 1)) ** curve)
    return out


def perc(n, punch=0.004, tau=0.15, sr=DEFAULT_SR):
    """Percussive: near-instant attack (``punch`` seconds) followed by an exponential decay."""
    _check(n)
    a = min(n, max(1, n_samples(punch, sr)))
    k = -1.0 / (tau * sr)
    return [((i + 1.0) / (a + 1.0) if i < a else 1.0) * math.exp(k * i) for i in range(n)]


def flat(n, level=1.0):
    """Constant level."""
    _check(n)
    return [float(level)] * n


def tremolo(n, rate=6.0, depth=0.5, sr=DEFAULT_SR, shape="sine"):
    """Amplitude modulation: ``rate`` in Hz, ``depth`` 0..1 (0.5 = volume halves)."""
    _check(n)
    out = [0.0] * n
    two_pi = 2.0 * math.pi
    for i in range(n):
        ph = (rate * i / sr) % 1.0
        if shape == "sine":
            m = 0.5 + 0.5 * math.sin(two_pi * ph)
        elif shape == "square":
            m = 1.0 if ph < 0.5 else 0.0
        elif shape == "saw":
            m = ph if ph < 0.5 else 1.0 - ph
            m *= 2.0
        else:
            raise ValueError("tremolo shape must be sine, square or saw")
        out[i] = 1.0 - depth + depth * m
    return out


def gate(n, rate=8.0, duty=0.5, sr=DEFAULT_SR):
    """On/off gating (tremolo at depth 1) - turns sustained tones into rhythmic pulses."""
    return tremolo(n, rate, 1.0, sr, "square") if abs(duty - 0.5) < 1e-9 else [
        1.0 if ((rate * i / sr) % 1.0) < duty else 0.0 for i in range(n)]


def swell(n, attack=0.5, sr=DEFAULT_SR, curve=2.0):
    """Slow rise to full level with no release (pad it yourself, or use ``ar``)."""
    _check(n)
    a = min(n, max(1, n_samples(attack, sr)))
    return [((i + 1.0) / (a + 1.0)) ** curve if i < a else 1.0 for i in range(n)]


def segments(n, points, sr=DEFAULT_SR):
    """Piecewise-linear envelope from ``(time_seconds, level)`` points.

    Example: ``segments(n, [(0, 0), (0.01, 1), (0.3, 0.6), (0.5, 0)])``.
    """
    _check(n)
    pts = sorted((n_samples(t, sr), float(v)) for t, v in points)
    if not pts:
        return [1.0] * n
    out = [0.0] * n
    for i in range(n):
        t = i
        if t <= pts[0][0]:
            out[i] = pts[0][1]
            continue
        if t >= pts[-1][0]:
            out[i] = pts[-1][1]
            continue
        for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
            if t0 <= t <= t1:
                u = (t - t0) / float(t1 - t0) if t1 > t0 else 1.0
                out[i] = v0 + (v1 - v0) * u
                break
    return out


def apply(sound, envelope):
    """Apply an envelope list to a Sound (see :meth:`soundforge.core.Sound.env`)."""
    if not isinstance(sound, Sound):
        sound = Sound(sound)
    return sound.env(envelope)


# ---------------------------------------------------------------- chaining
def _bind(name, fn):
    def method(self, *args, **params):
        return self.env(fn(len(self), *args, sr=self.sr, **params))
    method.__name__ = name
    method.__doc__ = fn.__doc__
    setattr(Sound, name, method)


for _name in ("decay", "adsr", "ar", "perc", "tremolo", "gate", "swell"):
    _bind(_name, globals()[_name])


def _flat(self, level=1.0):
    """Constant level (chainable no-op envelope)."""
    return self.env(flat(len(self), level))


setattr(Sound, "flat", _flat)


def _segments(self, points):
    """Piecewise-linear envelope from ``(time, level)`` points."""
    return self.env(segments(len(self), points, self.sr))


setattr(Sound, "segments", _segments)
