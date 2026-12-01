"""Core audio buffer (:class:`Sound`) and the operations every other module builds on.

A :class:`Sound` is a mono or stereo buffer of float samples (nominal range -1..1) at a
fixed sample rate. Every operation returns a *new* Sound; nothing mutates in place.
"""

from __future__ import annotations

import math

DEFAULT_SR = 44100


def n_samples(dur, sr=DEFAULT_SR):
    """Convert a duration in seconds to an integer sample count."""
    return max(0, int(round(float(dur) * sr)))


def as_sound(obj, sr=DEFAULT_SR):
    """Coerce a Sound, a :class:`~soundforge.builder.SoundBuilder` or a sample list to a Sound."""
    if isinstance(obj, Sound):
        return obj
    if hasattr(obj, "sound") and hasattr(obj, "validate"):  # SoundBuilder
        return obj.sound
    if isinstance(obj, (list, tuple)):
        return Sound(obj, sr=sr)
    raise TypeError("expected a Sound, builder or sample list, got %r" % type(obj).__name__)


def _resampled_list(samples, ratio):
    """Linear-interpolation resample; ``ratio`` > 1 makes the buffer shorter."""
    n = len(samples)
    if n == 0 or ratio <= 0:
        return []
    out_n = max(1, int(round(n / ratio)))
    out = [0.0] * out_n
    last = n - 1
    for i in range(out_n):
        pos = i * ratio
        j = int(pos)
        if j >= last:
            out[i] = samples[last]
            continue
        frac = pos - j
        out[i] = samples[j] * (1.0 - frac) + samples[j + 1] * frac
    return out


class Sound:
    """Mono (``samples``) or stereo (``samples`` = left, ``right`` = right) audio buffer."""

    __slots__ = ("sr", "samples", "right", "name")

    def __init__(self, samples, sr=DEFAULT_SR, right=None, name=None):
        self.sr = int(sr)
        self.samples = [float(s) for s in samples]
        self.right = [float(s) for s in right] if right is not None else None
        self.name = name
        if self.right is not None and len(self.right) != len(self.samples):
            raise ValueError("left and right channels must have the same length")

    # ------------------------------------------------------------------ basics
    def __len__(self):
        return len(self.samples)

    def __repr__(self):
        return "Sound(%d samples, %.3fs, %s, sr=%d)" % (
            len(self), self.duration, "stereo" if self.stereo else "mono", self.sr)

    @property
    def stereo(self):
        """True when the Sound has a separate right channel."""
        return self.right is not None

    @property
    def duration(self):
        """Length in seconds."""
        return len(self.samples) / float(self.sr)

    @property
    def channels(self):
        """Channel count (1 or 2)."""
        return 2 if self.stereo else 1

    def _make(self, left, right=None):
        return Sound(left, self.sr, right, self.name)

    def _layers(self):
        """(left, right) sample lists; right mirrors left for mono sounds."""
        return self.samples, self.right if self.stereo else self.samples

    # --------------------------------------------------------------- utilities
    def copy(self):
        """Deep copy."""
        return Sound(list(self.samples), self.sr, list(self.right) if self.stereo else None, self.name)

    def rename(self, name):
        """Return a copy named ``name`` (used by export manifests)."""
        return Sound(self.samples, self.sr, self.right, name)

    def mono(self):
        """Fold stereo to mono by averaging; mono sounds are copied unchanged."""
        if not self.stereo:
            return self.copy()
        return self._make([(l + r) * 0.5 for l, r in zip(self.samples, self.right)])

    def to_stereo(self, width=0.0):
        """Return a stereo copy of a mono sound. ``width`` 0 = identical channels."""
        if self.stereo:
            return self.copy()
        if width <= 0:
            return self._make(self.samples, list(self.samples))
        # simple Haas-style widening: a tiny delayed, attenuated right channel
        d = n_samples(0.0015 * width, self.sr)
        right = [0.0] * d + self.samples[:-d] if d else list(self.samples)
        return self._make(self.samples, right)

    def resample_to(self, sr):
        """Return the Sound at a different sample rate (duration is preserved)."""
        sr = int(sr)
        if sr == self.sr:
            return self.copy()
        left, right = self._layers()
        out_l = _resampled_list(left, self.sr / float(sr))
        out_r = _resampled_list(right, self.sr / float(sr)) if self.stereo else None
        return Sound(out_l, sr, out_r, self.name)

    def _coerce(self, other):
        other = as_sound(other, self.sr)
        return other if other.sr == self.sr else other.resample_to(self.sr)

    # -------------------------------------------------------------- operations
    def gain(self, amount):
        """Multiply by ``amount`` (linear). 0.5 = -6 dB, 2.0 = +6 dB."""
        left, right = self._layers()
        return self._make([s * amount for s in left],
                          [s * amount for s in right] if self.stereo else None)

    def gain_db(self, db):
        """Apply gain in decibels (0 dB = unchanged)."""
        return self.gain(10.0 ** (db / 20.0))

    def normalize(self, peak=0.95):
        """Scale so the loudest sample is ``peak``. Silent sounds are returned unchanged."""
        p = self.peak()
        return self.copy() if p < 1e-9 else self.gain(peak / p)

    def peak(self):
        """Loudest absolute sample value."""
        p = 0.0
        for ch in self._layers():
            for s in ch:
                a = -s if s < 0 else s
                if a > p:
                    p = a
        return p

    def mix(self, other, offset=0.0):
        """Overlay ``other`` starting ``offset`` seconds in; returns a new Sound.

        Mixing a stereo sound with a mono sound yields stereo.
        """
        other = self._coerce(other)
        a_l, a_r = self._layers()
        b_l, b_r = other._layers()
        off = n_samples(offset, self.sr)
        total = max(len(a_l), off + len(b_l))
        out_l = [0.0] * total
        out_r = [0.0] * total
        stereo = self.stereo or other.stereo
        for i, v in enumerate(a_l):
            out_l[i] += v
        if stereo:
            for i, v in enumerate(a_r):
                out_r[i] += v
        for i, v in enumerate(b_l):
            out_l[off + i] += v
        if stereo:
            for i, v in enumerate(b_r):
                out_r[off + i] += v
        return self._make(out_l, out_r if stereo else None)

    def concat(self, other):
        """Append ``other`` after this sound."""
        other = self._coerce(other)
        stereo = self.stereo or other.stereo
        a_l, a_r = self._layers()
        b_l, b_r = other._layers()
        if stereo:
            return self._make(a_l + b_l, a_r + b_r)
        return self._make(a_l + b_l)

    def slice(self, start=0.0, end=None):
        """Return the section between ``start`` and ``end`` seconds (``end`` may be negative)."""
        n = len(self.samples)
        i0 = n_samples(start, self.sr)
        i1 = n if end is None else (n + n_samples(end, self.sr) if end < 0 else n_samples(end, self.sr))
        i0, i1 = max(0, min(i0, n)), max(0, min(i1, n))
        if i1 < i0:
            i0, i1 = i1, i0
        left, right = self._layers()
        return self._make(left[i0:i1], right[i0:i1] if self.stereo else None)

    def pad(self, start=0.0, end=0.0):
        """Add silence before and/or after."""
        return self._make([0.0] * n_samples(start, self.sr) + self.samples
                          + [0.0] * n_samples(end, self.sr))

    def trim(self, threshold=0.001, pad=0.005):
        """Remove leading/trailing samples quieter than ``threshold``, keeping ``pad`` seconds."""
        mono = self.mono().samples
        n = len(mono)
        i0, i1 = 0, n
        while i0 < n and abs(mono[i0]) < threshold:
            i0 += 1
        while i1 > i0 and abs(mono[i1 - 1]) < threshold:
            i1 -= 1
        p = n_samples(pad, self.sr)
        return self.slice(max(0.0, (i0 - p) / self.sr), min(n, i1 + p) / self.sr)

    def reverse(self):
        """Play backwards."""
        return self._make(self.samples[::-1], self.right[::-1] if self.stereo else None)

    def speed(self, rate):
        """Change playback rate: ``rate`` 2.0 is twice as fast and one octave higher."""
        left, right = self._layers()
        out_l = _resampled_list(left, rate)
        out_r = _resampled_list(right, rate) if self.stereo else None
        return self._make(out_l, out_r)

    def loop(self, times=2):
        """Repeat the sound ``times`` times in total."""
        out = self.copy()
        for _ in range(max(0, int(times)) - 1):
            out = out.concat(self)
        return out

    def fade(self, fin=0.005, fout=0.01):
        """Linear fade-in/out in seconds - always apply before export to avoid clicks."""
        n = len(self.samples)
        a = min(n, n_samples(fin, self.sr))
        b = min(n, n_samples(fout, self.sr))
        left, right = self._layers()
        left, right = list(left), list(right)

        def _scale(ch):
            for i in range(a):
                ch[i] *= (i + 1.0) / (a + 1.0)
            for i in range(b):
                ch[n - 1 - i] *= (i + 1.0) / (b + 1.0)
            return ch
        _scale(left)
        if self.stereo:
            _scale(right)
        return self._make(left, right if self.stereo else None)

    def env(self, envelope):
        """Multiply by an envelope: a sample list, a ``callable(t_seconds)`` or a Sound."""
        if callable(envelope):
            sr = self.sr
            e = [float(envelope(i / sr)) for i in range(len(self.samples))]
        elif isinstance(envelope, Sound):
            e = self._coerce(envelope).mono().samples
        else:
            e = [float(v) for v in envelope]
        if len(e) < len(self.samples):
            e = e + [0.0] * (len(self.samples) - len(e))
        left, right = self._layers()
        return self._make([s * w for s, w in zip(left, e)],
                          [s * w for s, w in zip(right, e)] if self.stereo else None)

    def pan(self, p=0.0):
        """Equal-power pan of a mono sound; ``p`` -1 = left, 0 = centre, 1 = right. Returns stereo."""
        if not -1.0 <= p <= 1.0:
            raise ValueError("pan must be in -1..1")
        angle = (p + 1.0) * math.pi / 4.0
        l, r = math.cos(angle), math.sin(angle)
        return self._make([s * l for s in self.samples], [s * r for s in self.samples])

    def apply(self, fn):
        """Map every sample through ``fn(sample, t_seconds) -> sample``."""
        sr = self.sr
        left, right = self._layers()
        out_l = [fn(s, i / sr) for i, s in enumerate(left)]
        out_r = [fn(s, i / sr) for i, s in enumerate(right)] if self.stereo else None
        return self._make(out_l, out_r)

    def export(self, path, **kwargs):
        """Export by file extension: ``.wav``, ``.json``, ``.raw``/``.f32``,
        and ``.mp3``/``.ogg``/``.flac``/``.m4a`` when ffmpeg is installed."""
        from .export import export as _export_fn

        return _export_fn(self, path, **kwargs)

    def to_data_uri(self, fmt="wav"):
        """``data:audio/...;base64,...`` string for embedding in HTML or a chat message."""
        from .export import to_data_uri as _to_data_uri_fn

        return _to_data_uri_fn(self, fmt)

    def __add__(self, other):
        return self.mix(other)

    def __mul__(self, amount):
        if not isinstance(amount, (int, float)):
            return NotImplemented
        return self.gain(amount)

    __rmul__ = __mul__
