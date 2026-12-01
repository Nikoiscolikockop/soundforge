"""Effects - filters, delay, reverb, distortion, modulation and dynamics.

Every function takes a :class:`~soundforge.core.Sound` (or builder) and returns a new Sound.
"""

from __future__ import annotations

import math
import random

from .core import Sound, as_sound, n_samples

TWO_PI = 2.0 * math.pi


def _cut_fn(cutoff):
    """Turn a Hz number or ``callable(t) -> Hz`` into a callable."""
    if callable(cutoff):
        return cutoff
    c = float(cutoff)
    return lambda t, _c=c: _c


def _map(sound, fn):
    """Apply a mono sample-list processor to every channel."""
    sound = as_sound(sound)
    left = fn(sound.samples, sound.sr)
    right = fn(sound.right, sound.sr) if sound.stereo else None
    return Sound(left, sound.sr, right, sound.name)


# ------------------------------------------------------------------- filters
def _one_pole(x, sr, cutoff, low=True):
    """Cascaded two-pole (12 dB/oct) filter; ``cutoff`` may sweep over time."""
    f = _cut_fn(cutoff)
    nyq = 0.49 * sr
    out = [0.0] * len(x)
    y1 = y2 = 0.0
    for i, v in enumerate(x):
        fc = f(i / sr)
        a = 1.0 - math.exp(-TWO_PI * min(max(fc, 1.0), nyq) / sr)
        y1 += a * (v - y1)
        y2 += a * (y1 - y2)
        out[i] = y2 if low else v - y2
    return out


def lowpass(sound, cutoff=2000.0):
    """12 dB/oct low-pass. ``cutoff`` is Hz or ``callable(t) -> Hz`` (filter sweeps)."""
    return _map(sound, lambda x, sr: _one_pole(x, sr, cutoff, True))


def highpass(sound, cutoff=200.0):
    """12 dB/oct high-pass. ``cutoff`` is Hz or ``callable(t) -> Hz``."""
    return _map(sound, lambda x, sr: _one_pole(x, sr, cutoff, False))


_BIQUAD_KINDS = ("lowpass", "highpass", "bandpass", "notch", "lowshelf", "highshelf")


def _biquad(x, sr, kind, cutoff, q, gain_db):
    f = _cut_fn(cutoff)
    nyq = 0.49 * sr
    fixed = not callable(cutoff)
    a = math.sqrt(10.0 ** (gain_db / 20.0))
    shelf = kind in ("lowshelf", "highshelf")

    def coef(fc):
        fc = min(max(fc, 1.0), nyq)
        k = math.tan(math.pi * fc / sr)
        if kind == "lowpass":
            norm = k * k + k / q + 1.0
            return (k * k / norm, 2.0 * k * k / norm, k * k / norm,
                    2.0 * (k * k - 1.0) / norm, (k * k - k / q + 1.0) / norm)
        if kind == "highpass":
            norm = k * k + k / q + 1.0
            return (1.0 / norm, -2.0 / norm, 1.0 / norm,
                    2.0 * (k * k - 1.0) / norm, (k * k - k / q + 1.0) / norm)
        if kind == "bandpass":
            norm = k * k + k / q + 1.0
            return (k / q / norm, 0.0, -k / q / norm,
                    2.0 * (k * k - 1.0) / norm, (k * k - k / q + 1.0) / norm)
        if kind == "notch":
            norm = k * k + k / q + 1.0
            return ((k * k + 1.0) / norm, 2.0 * (k * k - 1.0) / norm, (k * k + 1.0) / norm,
                    2.0 * (k * k - 1.0) / norm, (k * k - k / q + 1.0) / norm)
        if shelf:
            # RBJ shelving filters (trigonometric form)
            w0 = 2.0 * math.atan(k)
            cw, sw = math.cos(w0), math.sin(w0)
            sq = 2.0 * math.sqrt(a) * sw / (2.0 * q)
            if kind == "lowshelf":
                norm = (a + 1.0) + (a - 1.0) * cw + sq
                return (a * ((a + 1.0) - (a - 1.0) * cw + sq) / norm,
                        2.0 * a * ((a - 1.0) - (a + 1.0) * cw) / norm,
                        a * ((a + 1.0) - (a - 1.0) * cw - sq) / norm,
                        -2.0 * ((a - 1.0) + (a + 1.0) * cw) / norm,
                        ((a + 1.0) + (a - 1.0) * cw - sq) / norm)
            norm = (a + 1.0) - (a - 1.0) * cw + sq
            return (a * ((a + 1.0) + (a - 1.0) * cw + sq) / norm,
                    -2.0 * a * ((a - 1.0) + (a + 1.0) * cw) / norm,
                    a * ((a + 1.0) + (a - 1.0) * cw - sq) / norm,
                    2.0 * ((a - 1.0) - (a + 1.0) * cw) / norm,
                    ((a + 1.0) - (a - 1.0) * cw - sq) / norm)
        raise ValueError("unknown biquad kind %r" % kind)

    c0 = coef(f(0.0)) if fixed else None
    out = [0.0] * len(x)
    s1 = s2 = 0.0
    for i, v in enumerate(x):
        b0, b1, b2, a1, a2 = c0 if fixed else coef(f(i / sr))
        w = v - a1 * s1 - a2 * s2
        y = b0 * w + b1 * s1 + b2 * s2
        s2 = s1
        s1 = w
        out[i] = y
    return out


def _bq(sound, kind, cutoff, q, gain_db):
    return _map(sound, lambda x, sr: _biquad(x, sr, kind, cutoff, q, gain_db))


def bandpass(sound, cutoff=1000.0, q=1.0):
    """Resonant band-pass (12 dB/oct). ``cutoff`` is the centre frequency, Hz or callable."""
    return _bq(sound, "bandpass", cutoff, max(q, 0.05), 0.0)


def notch(sound, cutoff=1000.0, q=1.0):
    """Notch filter - remove a narrow frequency band."""
    return _bq(sound, "notch", cutoff, max(q, 0.05), 0.0)


def lowshelf(sound, cutoff=200.0, gain_db=3.0, q=0.7):
    """Low shelf EQ: boost/cut everything below ``cutoff`` by ``gain_db``."""
    return _bq(sound, "lowshelf", cutoff, q, gain_db)


def highshelf(sound, cutoff=3000.0, gain_db=3.0, q=0.7):
    """High shelf EQ: boost/cut everything above ``cutoff`` by ``gain_db``."""
    return _bq(sound, "highshelf", cutoff, q, gain_db)


def resonant_lowpass(sound, cutoff=2000.0, q=2.0):
    """Steep resonant low-pass (the "acid" filter) with sweepable ``cutoff``."""
    return _bq(sound, "lowpass", cutoff, max(q, 0.1), 0.0)


def resonant_highpass(sound, cutoff=200.0, q=1.0):
    """Steep resonant high-pass with sweepable ``cutoff``."""
    return _bq(sound, "highpass", cutoff, max(q, 0.1), 0.0)


def eq(sound, low_db=0.0, mid_db=0.0, high_db=0.0):
    """Three-band tone control in dB (low < 250 Hz, high > 3 kHz)."""
    s = as_sound(sound)
    if low_db:
        s = lowshelf(s, 250.0, low_db)
    if mid_db:
        s = s.mix(bandpass(s, 1200.0, 0.5).gain(10.0 ** (mid_db / 20.0) - 1.0))
    if high_db:
        s = highshelf(s, 3000.0, high_db)
    return s


# -------------------------------------------------------------- time based
def _delay_line(x, sr, time, feedback, mix, pingpong=False):
    d = max(1, n_samples(time, sr))
    # extend past the input so feedback repeats can decay audibly (below 1 % of the tap)
    if 0.0 < feedback < 1.0:
        reps = max(1, int(math.log(0.01) / math.log(feedback)) + 1)
    else:
        reps = 1
    n = len(x) + d * reps
    x = x + [0.0] * (d * reps)
    out_l = [0.0] * n
    out_r = [0.0] * n
    bl = [0.0] * d
    br = [0.0] * d
    for i, v in enumerate(x):
        k = i % d
        dl = bl[k]
        dr = br[k] if pingpong else dl
        out_l[i] = v + mix * dl
        out_r[i] = v + mix * dr
        if pingpong:
            bl[k] = v + dr * feedback
            br[k] = dl * feedback
        else:
            bl[k] = v + dl * feedback
    return out_l, out_r


def delay(sound, time=0.25, feedback=0.35, mix=0.3):
    """Echo. ``time`` seconds, ``feedback`` 0..1 (repeats), ``mix`` 0..1 wet level."""
    sound = as_sound(sound).mono()
    l, _ = _delay_line(sound.samples, sound.sr, time, feedback, mix)
    return Sound(l, sound.sr, None, sound.name)


def pingpong_delay(sound, time=0.1875, feedback=0.4, mix=0.5):
    """Stereo echo that bounces between left and right."""
    sound = as_sound(sound).mono()
    l, r = _delay_line(sound.samples, sound.sr, time, feedback, mix, True)
    return Sound(l, sound.sr, r, sound.name)


def _comb(x, d, feedback, damp):
    out = [0.0] * len(x)
    buf = [0.0] * d
    store = 0.0
    idx = 0
    for i, v in enumerate(x):
        y = buf[idx]
        store = y * (1.0 - damp) + store * damp
        buf[idx] = v + store * feedback
        idx += 1
        if idx == d:
            idx = 0
        out[i] = y
    return out


def _allpass(x, d, g=0.5):
    out = [0.0] * len(x)
    buf = [0.0] * d
    idx = 0
    for i, v in enumerate(x):
        b = buf[idx]
        y = -g * v + b
        buf[idx] = v + g * y
        idx += 1
        if idx == d:
            idx = 0
        out[i] = y
    return out


_COMBS = (1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617)
_ALLPASSES = (556, 441, 341, 225)


def reverb(sound, room=0.5, damping=0.5, mix=0.3, predelay=0.0):
    """Schroeder/Freeverb-style reverb. ``room`` 0..1 size, ``damping`` 0..1, ``mix`` wet level.

    Returns stereo: the two channels use slightly different delay lengths for width.
    """
    sound = as_sound(sound).mono()
    sr = sound.sr
    x = sound.samples
    if predelay > 0:
        x = [0.0] * n_samples(predelay, sr) + x
    tail = n_samples(1.2 + 2.0 * room, sr)  # let the comb network ring out past the dry end
    x = x + [0.0] * tail
    room = min(max(room, 0.0), 1.0)
    damp = 0.4 * min(max(damping, 0.0), 1.0)
    fb = 0.7 + 0.28 * room
    scale = sr / 44100.0
    dry_peak = sound.peak() or 1.0

    def wet_channel(offset):
        acc = [0.0] * len(x)
        for c in _COMBS:
            d = max(1, int((c + offset) * scale))
            for i, v in enumerate(_comb(x, d, fb, damp)):
                acc[i] += v
        for a in _ALLPASSES:
            d = max(1, int((a + offset) * scale))
            acc = _allpass(acc, d)
        peak = max((abs(v) for v in acc), default=0.0)
        if peak > 1e-9:
            acc = [v * dry_peak / peak for v in acc]
        return acc

    wl = wet_channel(0)
    wr = wet_channel(23)
    n = len(x)
    dry = [0.0] * n
    dry[:len(sound.samples)] = sound.samples
    out_l = [d * (1.0 - mix) + w * mix for d, w in zip(dry, wl)]
    out_r = [d * (1.0 - mix) + w * mix for d, w in zip(dry, wr)]
    return Sound(out_l, sr, out_r, sound.name)


def _modulated_delay(x, sr, base_s, depth_s, rate, feedback, mix):
    n = len(x)
    dmax = max(2, n_samples(base_s + depth_s, sr) + 2)
    buf = [0.0] * dmax
    out = [0.0] * n
    for i, v in enumerate(x):
        t = i / sr
        d = n_samples(base_s + depth_s * math.sin(TWO_PI * rate * t), sr)
        d = min(max(d, 1), dmax - 2)
        # read the sample written d samples ago (fractional part ignored)
        y = buf[(i - d) % dmax]
        buf[i % dmax] = v + y * feedback
        out[i] = v * (1.0 - mix) + y * mix
    return out


def chorus(sound, rate=0.8, depth=0.004, mix=0.5):
    """Chorus: pitch-wobbling doubled copies. ``depth`` is the maximum delay in seconds."""
    return _map(sound, lambda x, sr: _modulated_delay(x, sr, depth, depth, rate, 0.0, mix))


def flanger(sound, rate=0.3, depth=0.003, feedback=0.5, mix=0.5):
    """Flanger: sweeping comb filter with feedback."""
    return _map(sound, lambda x, sr: _modulated_delay(x, sr, depth, depth, rate, feedback, mix))


def ring_mod(sound, freq=60.0):
    """Ring modulation - multiply by a sine (metallic, robotic timbres)."""
    return _map(sound, lambda x, sr: [v * math.sin(TWO_PI * freq * i / sr) for i, v in enumerate(x)])


# ------------------------------------------------------------------ effects
def distort(sound, drive=3.0, mix=0.5):
    """Soft-clipping distortion. ``drive`` 1 = clean, 10 = crushed."""
    sound = as_sound(sound)
    drive = max(1.0, drive)
    norm = math.tanh(drive)

    def fn(x, sr):
        return [(1.0 - mix) * v + mix * math.tanh(v * drive) / norm for v in x]
    return _map(sound, fn)


def bitcrush(sound, bits=6, rate=2000):
    """Reduce bit depth and sample rate - the lo-fi / retro handheld sound."""
    step = 2.0 ** (max(1, int(bits)) - 1)
    hold = max(1, int(sound.sr / float(rate))) if rate else 1
    sound = as_sound(sound)

    def fn(x, sr):
        out = [0.0] * len(x)
        held = 0.0
        for i, v in enumerate(x):
            if i % hold == 0:
                held = max(-1.0, min(1.0, round(v * step) / step))
            out[i] = held
        return out
    return _map(sound, fn)


def compressor(sound, threshold=0.5, ratio=4.0, attack=0.005, release=0.1):
    """Simple peak compressor. ``threshold`` 0..1, ``ratio`` 1 = bypass."""
    sound = as_sound(sound)
    a_att = 1.0 - math.exp(-1.0 / (attack * sound.sr))
    a_rel = 1.0 - math.exp(-1.0 / (release * sound.sr))
    ratio = max(1.0, ratio)

    def fn(x, sr):
        out = [0.0] * len(x)
        env = 0.0
        for i, v in enumerate(x):
            level = abs(v)
            coef = a_att if level > env else a_rel
            env += coef * (level - env)
            g = 1.0 if env <= threshold else (env / threshold) ** (1.0 / ratio - 1.0)
            out[i] = v * g
        return out
    return _map(sound, fn)


def autowah(sound, rate=1.5, low=300.0, high=2400.0, q=3.0):
    """Sweeping band-pass - the "wah" of a talking filter."""
    cutoff = lambda t: low + (high - low) * (0.5 + 0.5 * math.sin(TWO_PI * rate * t))
    return _bq(sound, "bandpass", cutoff, q, 0.0)


def pitch_shift(sound, semitones=0.0):
    """Pitch shift in semitones (fractional OK) that keeps the duration.

    Dual-tap delay-line shifter: two read pointers drift through a short delay buffer at
    the pitch ratio and crossfade as they wrap, so there are no grain-phase cancellations.
    """
    sound = as_sound(sound)
    if abs(semitones) < 1e-9:
        return sound.copy()
    ratio = 2.0 ** (semitones / 12.0)
    length = max(64, n_samples(0.08, sound.sr))
    step = 1.0 - ratio  # delay change per sample (negative = pitch up)

    def fn(x, sr):
        n = len(x)
        out = [0.0] * n
        d = [length * 0.5, 0.0]  # two taps half a cycle apart
        for i in range(n):
            acc = 0.0
            for k in range(2):
                g = 1.0 - abs(2.0 * d[k] / length - 1.0)
                if g > 1e-4 and d[k] < i:
                    pos = i - d[k]
                    j = int(pos)
                    frac = pos - j
                    acc += (x[j] * (1.0 - frac) + x[j + 1] * frac) * g
                d[k] += step
                if d[k] >= length:
                    d[k] -= length
                elif d[k] < 0.0:
                    d[k] += length
            out[i] = acc
        return out
    return _map(sound, fn)


def vinyl(sound, amount=0.05, seed=1, crackles=40):
    """Lo-fi record character: quiet hiss plus ``crackles``-per-second pops."""
    from . import osc

    sound = as_sound(sound).mono()
    sr = sound.sr
    n = len(sound)
    rng = random.Random(seed)
    clicks = [0.0] * n
    for _ in range(int(crackles * sound.duration)):
        i = rng.randrange(n)
        clicks[i] = rng.uniform(0.3, 1.0) * (1.0 if rng.random() < 0.5 else -1.0)
    hiss = osc.noise(sound.duration, "white", sr, seed).highpass(4000).gain(amount)
    crackle = Sound(clicks, sr).lowpass(6000)
    return sound.mix(hiss).mix(crackle)


def formant(sound, freq=800.0, q=6.0):
    """Strong resonant peak (vowel-like); chain several for vocal timbres."""
    return bandpass(sound, freq, q)


def tape_stop(sound, end_rate=0.1):
    """Tape-motor effect: the sound slows down and drops in pitch until it dies out."""
    sound = as_sound(sound)
    end_rate = min(max(end_rate, 0.01), 0.99)
    ratio = math.log(1.0 / end_rate) / (1.0 - end_rate)

    def fn(x, sr):
        n = len(x)
        m = max(1, int(n * ratio))
        out = [0.0] * m
        pos = 0.0
        for i in range(m):
            if pos >= n - 1:
                break
            k = int(pos)
            frac = pos - k
            out[i] = x[k] * (1.0 - frac) + x[k + 1] * frac
            pos += end_rate ** (i / float(m))
        return out
    return _map(sound, fn)


# ---------------------------------------------------------------- chaining
def _bind(name):
    fn = globals()[name]

    def method(self, *args, **kwargs):
        return fn(self, *args, **kwargs)
    method.__name__ = name
    method.__doc__ = fn.__doc__
    setattr(Sound, name, method)


for _name in ("lowpass", "highpass", "bandpass", "notch", "resonant_lowpass", "resonant_highpass",
              "lowshelf", "highshelf", "eq", "delay", "pingpong_delay", "reverb", "chorus",
              "flanger", "ring_mod", "distort", "bitcrush", "compressor", "autowah",
              "pitch_shift", "vinyl", "formant", "tape_stop"):
    _bind(_name)

Sound.pitch = Sound.pitch_shift
