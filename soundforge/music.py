"""Music helpers - note names, melodies, chords, drums and sequences."""

from __future__ import annotations

import math
import random

from . import env, fx, osc
from .core import DEFAULT_SR, Sound, n_samples

_NOTE_OFFSETS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note_freq(note, a4=440.0):
    """Convert a note name such as ``'A4'``, ``'C#5'`` or ``'Bb3'`` to Hz."""
    note = note.strip()
    if not note:
        raise ValueError("empty note name")
    letter = note[0].upper()
    if letter not in _NOTE_OFFSETS:
        raise ValueError("unknown note %r" % note)
    rest = note[1:]
    semi = _NOTE_OFFSETS[letter]
    while rest and rest[0] in "#b":
        semi += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    if not rest:
        raise ValueError("note %r has no octave (write e.g. %s4)" % (note, letter))
    try:
        octave = int(rest)
    except ValueError:
        raise ValueError("bad octave in note %r" % note)
    midi = 12 * (octave + 1) + semi
    return a4 * 2.0 ** ((midi - 69) / 12.0)


def midi_freq(midi, a4=440.0):
    """M note number to Hz (69 = A4)."""
    return a4 * 2.0 ** ((midi - 69) / 12.0)


def _parse_token(tok):
    """Return (semitones_from_a4 or None for rest, length multiplier)."""
    mult = 1.0
    if ":" in tok:
        tok, _, m = tok.partition(":")
        mult = float(m)
    if tok in ("r", "R", "-", "rest"):
        return None, mult
    f = note_freq(tok)
    return round(12.0 * math.log(f / 440.0, 2.0)) + 69, mult


def melody(notes, beat=0.25, shape="square", sr=DEFAULT_SR, attack=0.004, release=0.05,
           sustain=0.7, gain=0.7):
    """Turn a note string into a chiptune-style melody.

    ``notes`` is space separated: ``"C4 E4 G4 C5"``. ``"r"`` is a rest and a
    ``":2"`` suffix doubles a note/rest length: ``"C4:2 r E4:0.5"``.
    """
    out = Sound([], sr)
    for tok in notes.split():
        midi, mult = _parse_token(tok)
        dur = beat * mult
        if midi is None:
            out = out.concat(osc.silence(dur, sr))
            continue
        note = osc.wave(shape, midi_freq(midi), dur, sr).env(
            env.adsr(n_samples(dur, sr), attack, 0.05, sustain, release, sr)).gain(gain)
        out = out.concat(note)
    return out


def chord(notes, dur=1.0, shape="sine", sr=DEFAULT_SR, attack=0.01, release=0.2, detune=0.0):
    """Stack notes (e.g. ``"C4 E4 G4"``) into one sustained chord."""
    out = osc.silence(dur, sr)
    for tok in notes.split():
        f = note_freq(tok)
        for d in ((-detune, detune) if detune else (0.0,)):
            out = out.mix(osc.wave(shape, f * (1.0 + d), dur, sr).env(
                env.adsr(n_samples(dur, sr), attack, 0.1, 0.8, release, sr)))
    return out


def arpeggio(notes, beat=0.08, shape="triangle", sr=DEFAULT_SR, release=0.05, gain=0.7):
    """Play the notes of a chord one after another, fast."""
    return melody(notes, beat, shape, sr, attack=0.002, release=release, sustain=0.9, gain=gain)


# -------------------------------------------------------------------- drums
def drum_kick(sr=DEFAULT_SR, punch=1.0):
    """808-ish kick: sine dropping 150 -> 45 Hz."""
    body = osc.sweep(150.0, 45.0, 0.3, "sine", sr)
    return body.env(env.perc(len(body), 0.002, 0.12, sr)).gain(0.3 * punch)


def drum_snare(sr=DEFAULT_SR):
    """Snare: noisy tone burst."""
    n = n_samples(0.22, sr)
    tone = osc.sweep(220.0, 160.0, 0.22, "triangle", sr).env(env.perc(n, 0.001, 0.05, sr))
    noise = osc.noise(0.22, "white", sr).bandpass(1800.0, 0.7).env(env.perc(n, 0.001, 0.07, sr))
    return tone.mix(noise).highpass(400.0).gain(0.5)


def drum_hat(sr=DEFAULT_SR, open_=False):
    """Hi-hat (closed unless ``open_``)."""
    dur = 0.35 if open_ else 0.06
    n = n_samples(dur, sr)
    metal = osc.noise(dur, "white", sr).highpass(7000.0)
    for f in (263.0, 400.0, 421.0, 474.0, 587.0, 845.0):
        metal = metal.mix(osc.square(f, dur, sr).highpass(7000.0).gain(0.08))
    return metal.env(env.perc(n, 0.001, 0.12 if open_ else 0.025, sr)).gain(0.35)


def drum_clap(sr=DEFAULT_SR):
    """Hand clap: three noise bursts."""
    burst = osc.noise(0.03, "white", sr).bandpass(1200.0, 1.2).env(
        env.perc(n_samples(0.03, sr), 0.001, 0.02, sr))
    tail = osc.noise(0.2, "white", sr).bandpass(1100.0, 1.0).env(
        env.perc(n_samples(0.2, sr), 0.001, 0.06, sr))
    out = tail
    for off in (0.0, 0.012, 0.024):
        out = out.mix(burst, off)
    return out.gain(0.5)


def drum_tom(sr=DEFAULT_SR, freq=120.0):
    """Tom drum at ``freq`` Hz."""
    body = osc.sweep(freq * 1.6, freq, 0.35, "sine", sr)
    return body.env(env.perc(len(body), 0.002, 0.15, sr)).gain(0.6)


def drum_crash(sr=DEFAULT_SR):
    """Crash cymbal: long bright noise."""
    dur = 1.6
    return osc.noise(dur, "white", sr).highpass(4500.0).env(
        env.perc(n_samples(dur, sr), 0.002, 0.5, sr)).gain(0.4)


def drum_rim(sr=DEFAULT_SR):
    """Rim shot click."""
    dur = 0.05
    n = n_samples(dur, sr)
    click = osc.square(1700.0, dur, sr).bandpass(1700.0, 4.0)
    return click.mix(osc.noise(dur, "white", sr).bandpass(4000.0, 2.0).gain(0.5)).env(
        env.perc(n, 0.001, 0.012, sr)).gain(0.6)


_DRUMS = {
    "kick": drum_kick, "snare": drum_snare, "hat": drum_hat,
    "openhat": lambda sr: drum_hat(sr, True), "clap": drum_clap,
    "tom": drum_tom, "crash": drum_crash, "rim": drum_rim,
}


def drum(name, sr=DEFAULT_SR):
    """Synthesise one drum by name: kick, snare, hat, openhat, clap, tom, crash, rim."""
    if name not in _DRUMS:
        raise ValueError("unknown drum %r (use one of %s)" % (name, ", ".join(_DRUMS)))
    return _DRUMS[name](sr)


_DRUM_KEYS = {"K": "kick", "S": "snare", "h": "hat", "H": "openhat", "C": "clap",
              "T": "tom", "c": "crash", "R": "rim"}


def drums(pattern, beat=0.125, sr=DEFAULT_SR):
    """Drum pattern string, one character per ``beat``: ``"K.h.S.h.K.h.S.hh"``.

    ``K`` kick, ``S`` snare, ``h`` closed hat, ``H`` open hat, ``C`` clap, ``T`` tom,
    ``c`` crash, ``R`` rim, ``.`` or space = silence.
    """
    slots = max(1, len(pattern))
    out = osc.silence(beat * slots, sr)
    for i, ch in enumerate(pattern):
        if ch in (".", " ", "|", "\n"):
            continue
        if ch not in _DRUM_KEYS:
            raise ValueError("unknown drum step %r" % ch)
        out = out.mix(drum(_DRUM_KEYS[ch], sr), i * beat)
    return out
