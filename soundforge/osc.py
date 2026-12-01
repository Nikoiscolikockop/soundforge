"""Oscillators, sweeps, FM and noise - the raw material of every sound effect."""

from __future__ import annotations

import math
import random

from .core import DEFAULT_SR, Sound, n_samples

WAVES = ("sine", "square", "saw", "triangle", "pulse")


def _freq_fn(freq):
    if callable(freq):
        return freq
    f = float(freq)
    return lambda t, _f=f: _f


def wave(shape, freq, dur, sr=DEFAULT_SR, phase=0.0, duty=0.5, fm=None):
    """Generate ``shape`` (``'sine'``, ``'square'``, ``'saw'``, ``'triangle'``, ``'pulse'``).

    ``freq`` is a Hz number or a ``callable(t) -> Hz`` for arbitrary pitch curves.
    ``duty`` sets the pulse width for ``'pulse'`` (0.5 = square).
    ``fm=(ratio, depth)`` adds a sine modulator at ``freq * ratio`` with ``depth`` radians
    of phase deviation (sine carrier only) - the classic 2-operator DX-style timbre.
    """
    if shape not in WAVES:
        raise ValueError("unknown wave shape %r (use one of %s)" % (shape, ", ".join(WAVES)))
    ff = _freq_fn(freq)
    n = n_samples(dur, sr)
    out = [0.0] * n
    two_pi = 2.0 * math.pi
    inc = two_pi / sr
    ph = phase * two_pi
    use_fm = fm is not None and shape == "sine"
    if use_fm:
        ratio, depth = float(fm[0]), float(fm[1])
        mph = 0.0
    for i in range(n):
        f = ff(i / sr)
        ph += f * inc
        if use_fm:
            mph += f * ratio * inc
            p = ph + depth * math.sin(mph)
            out[i] = math.sin(p)
            continue
        p = ph % two_pi
        if shape == "sine":
            out[i] = math.sin(p)
        elif shape == "square":
            out[i] = 1.0 if (p / two_pi) < 0.5 else -1.0
        elif shape == "saw":
            out[i] = 2.0 * (p / two_pi) - 1.0
        elif shape == "triangle":
            x = p / two_pi
            out[i] = 4.0 * abs(x - 0.5) - 1.0
        else:  # pulse
            out[i] = 1.0 if (p / two_pi) < duty else -1.0
    return Sound(out, sr)


def sine(freq, dur, sr=DEFAULT_SR, phase=0.0, fm=None):
    """Sine wave; ``fm=(ratio, depth)`` turns it into a 2-op FM tone."""
    return wave("sine", freq, dur, sr, phase, fm=fm)


def square(freq, dur, sr=DEFAULT_SR, phase=0.0):
    """Square wave (50 % duty)."""
    return wave("square", freq, dur, sr, phase)


def saw(freq, dur, sr=DEFAULT_SR, phase=0.0):
    """Sawtooth wave."""
    return wave("saw", freq, dur, sr, phase)


def triangle(freq, dur, sr=DEFAULT_SR, phase=0.0):
    """Triangle wave."""
    return wave("triangle", freq, dur, sr, phase)


def pulse(freq, dur, sr=DEFAULT_SR, duty=0.25, phase=0.0):
    """Pulse wave with the given ``duty`` cycle (0..1)."""
    return wave("pulse", freq, dur, sr, phase, duty=duty)


def sweep(f0, f1, dur, shape="sine", sr=DEFAULT_SR, curve="exp"):
    """Pitch sweep from ``f0`` to ``f1`` Hz over ``dur`` seconds.

    ``curve`` is ``'exp'`` (exponential, natural for pitch), ``'lin'`` or a
    ``callable(u) -> 0..1`` describing the progress curve yourself.
    """
    f0, f1 = float(f0), float(f1)
    if curve == "exp":
        if f0 <= 0 or f1 <= 0:
            raise ValueError("exp sweeps need positive frequencies")
        ratio = f1 / f0
        freq = lambda t, _u=dur: f0 * ratio ** (min(1.0, t / _u) if _u > 0 else 0.0)
    elif curve == "lin":
        freq = lambda t, _u=dur: f0 + (f1 - f0) * (min(1.0, t / _u) if _u > 0 else 0.0)
    elif callable(curve):
        freq = lambda t, _u=dur: f0 + (f1 - f0) * curve(min(1.0, t / _u) if _u > 0 else 0.0)
    else:
        raise ValueError("curve must be 'exp', 'lin' or a callable")
    return wave(shape, freq, dur, sr)


def fm(carrier, ratio=2.0, index=3.0, dur=1.0, sr=DEFAULT_SR):
    """Two-operator FM tone: bell, electric piano and metallic timbres live here."""
    return wave("sine", carrier, dur, sr, fm=(ratio, index))


def silence(dur, sr=DEFAULT_SR):
    """Silence."""
    return Sound([0.0] * n_samples(dur, sr), sr)


def noise(dur, color="white", sr=DEFAULT_SR, seed=None):
    """Noise: ``'white'``, ``'pink'``, ``'brown'`` or ``'blue'``. Normalised to peak 1."""
    n = n_samples(dur, sr)
    rng = random.Random(seed)
    out = [0.0] * n
    if color == "white":
        for i in range(n):
            out[i] = rng.uniform(-1.0, 1.0)
    elif color == "pink":
        b0 = b1 = b2 = b3 = b4 = b5 = b6 = 0.0
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            b0 = 0.99886 * b0 + w * 0.0555179
            b1 = 0.99332 * b1 + w * 0.0750759
            b2 = 0.96900 * b2 + w * 0.1538520
            b3 = 0.86650 * b3 + w * 0.3104856
            b4 = 0.55000 * b4 + w * 0.5329522
            b5 = -0.7616 * b5 - w * 0.0168980
            out[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362) * 0.11
            b6 = w * 0.115926
    elif color == "brown":
        b = 0.0
        for i in range(n):
            b = (b + 0.02 * rng.uniform(-1.0, 1.0)) / 1.02
            out[i] = b * 3.5
    elif color == "blue":
        prev = 0.0
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            out[i] = (w - prev) * 0.5
            prev = w
    else:
        raise ValueError("unknown noise color %r (white, pink, brown, blue)" % color)
    return Sound(out, sr).normalize(1.0)


def click(dur=0.002, sr=DEFAULT_SR):
    """A single impulse - useful for testing filters and building impulses responses."""
    out = [0.0] * n_samples(dur, sr)
    if out:
        out[0] = 1.0
    return Sound(out, sr)
