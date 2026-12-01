"""Instrumentals and beats: the AI writes Python, SoundForge is the band.

    import soundforge as sf

    t = sf.new_track(bpm=140, key="A", scale="minor")
    t.drums("K.h.S.h.K.h.S.hh", bars=2)
    t.bass("A1:3 . A1:2 C2:3 . E2:2", style="saw")
    t.chords("i VI III VII", style="pad")
    t.arp("i VI III VII", rate=2, octave=4)
    t.melody("A4 . C5 . E5 . D5 C5 A4:2 . . .")
    print(t.describe()); print(t.validate())
    t.loop(2).export("out/loop.wav")

Patterns are step grids on 16th notes: ``.`` is a rest, ``|`` separates bars (visual only),
``:n`` holds a note for ``n`` steps. Drum patterns are one character per step.
"""

from __future__ import annotations

import math

from . import analyze, env, export as _export, fx, music, osc
from .core import DEFAULT_SR, Sound

SCALES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "melodic_minor": (0, 2, 3, 5, 7, 9, 11),
    "pentatonic": (0, 2, 4, 7, 9),
    "minor_pentatonic": (0, 3, 5, 7, 10),
    "blues": (0, 3, 5, 6, 7, 10),
    "chromatic": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
}

_SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}
_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

DRUM_CHARS = {"K": "kick", "S": "snare", "h": "hat", "H": "openhat", "C": "clap",
              "T": "tom", "c": "crash", "R": "rim"}


def _midi_name(midi):
    return _NOTE_NAMES[midi % 12] + str(midi // 12 - 1)


def _norm_scale(scale):
    s = str(scale).strip().lower().replace("-", "_").replace(" ", "_")
    if s == "min":
        s = "minor"
    if s == "maj":
        s = "major"
    if s not in SCALES:
        raise ValueError("unknown scale %r (use one of %s)" % (scale, ", ".join(SCALES)))
    return s


def scale_notes(root="A", scale="minor", octave=3, count=7):
    """Note names of ``scale`` starting at ``root``/``octave``: ``scale_notes('C', 'major', 4, 8)``."""
    semis = SCALES[_norm_scale(scale)]
    r = str(root).strip()
    base = 12 * (octave + 1) + _SEMI[r[0].upper()] + r.count("#") - r.count("b")
    return [_midi_name(base + semis[i % len(semis)] + 12 * (i // len(semis))) for i in range(count)]


def progression_chords(progression, root="A", scale="minor", octave=3):
    """Diatonic triads for a roman-numeral progression: ``progression_chords('i VI III VII', 'A', 'minor')``.

    Returns a list of chord note-name lists, e.g. ``[['A3','C4','E4'], ['F3','A3','C4'], ...]``.
    Case of the numerals is accepted either way; quality comes from the scale itself.
    """
    semis = SCALES[_norm_scale(scale)]
    r = str(root).strip()
    base = 12 * (octave + 1) + _SEMI[r[0].upper()] + r.count("#") - r.count("b")
    midis = [base + s for s in semis]
    chords = []
    for tok in progression.replace(",", " ").split():
        deg = _ROMAN.get(tok.strip().lower())
        if deg is None:
            raise ValueError("unknown progression degree %r (use i ii iii iv v vi vii)" % tok)
        idx = [deg - 1, deg + 1, deg + 3]
        chords.append([_midi_name(midis[k % len(midis)] + 12 * (k // len(midis))) for k in idx])
    if not chords:
        raise ValueError("empty progression")
    return chords


def _steps_tokens(pattern):
    """Space-separated step tokens; ``|`` are visual bar markers."""
    toks = []
    for bar in str(pattern).split("|"):
        toks.extend(bar.split())
    return toks


def _tok_note(tok, default_octave=4):
    """``C#4:2`` -> (freq, length-in-steps); ``.`` / ``-`` is a rest."""
    mult = 1.0
    name = tok
    if ":" in tok:
        name, _, m = tok.partition(":")
        mult = float(m)
        if mult <= 0:
            raise ValueError("note length must be positive in %r" % tok)
    return music.note_freq(name), mult


def _bass_note(freq, dur, style, sr):
    n = max(1, int(dur * sr))
    if style in ("sine", "sub"):
        s = osc.sine(freq, dur, sr).env(env.perc(n, 0.004, max(0.05, dur * 0.9), sr))
    elif style == "square":
        s = osc.square(freq, dur, sr).lowpass(min(600, freq * 6)).env(
            env.adsr(n, 0.006, 0.05, 0.8, 0.04, sr))
    elif style == "pluck":
        s = osc.triangle(freq, dur, sr).env(env.perc(n, 0.003, max(0.04, dur * 0.5), sr))
    else:  # saw
        s = osc.saw(freq, dur, sr).lowpass(min(900, freq * 8)).env(
            env.adsr(n, 0.005, 0.05, 0.85, 0.03, sr))
    return s.highpass(25)


def _chord_sound(notes, dur, style, sr):
    n = max(1, int(dur * sr))
    out = Sound([], sr)
    for tok in notes:
        f = music.note_freq(tok)
        if style == "pluck":
            layer = osc.triangle(f, dur, sr).env(env.perc(n, 0.004, max(0.1, dur * 0.4), sr))
        elif style == "stab":
            layer = osc.saw(f, dur, sr).lowpass(2200).env(env.perc(n, 0.003, max(0.05, dur * 0.25), sr))
        elif style == "strings":
            layer = osc.saw(f, dur, sr).lowpass(1500).env(env.adsr(n, min(0.3, dur * 0.4), 0.1, 0.9, min(0.3, dur * 0.3), sr))
        elif style == "organ":
            layer = osc.sine(f, dur, sr).mix(osc.sine(f * 2, dur, sr).gain(0.35)).mix(osc.square(f, dur, sr).lowpass(1500).gain(0.3))
            layer = layer.env(env.adsr(n, 0.02, 0.05, 0.95, min(0.1, dur * 0.2), sr))
        else:  # pad
            layer = osc.sine(f, dur, sr).mix(osc.triangle(f * 1.003, dur, sr).gain(0.5)).mix(
                osc.sine(f * 0.5, dur, sr).gain(0.25))
            layer = layer.env(env.adsr(n, min(0.25, dur * 0.35), 0.1, 0.9, min(0.35, dur * 0.35), sr))
        out = out.mix(layer)
    return out


def _arp_note(freq, dur, style, sr):
    n = max(1, int(dur * sr))
    s = osc.wave(style, freq, dur, sr).env(env.adsr(n, 0.004, 0.03, 0.6, min(0.05, dur * 0.5), sr))
    return s.lowpass(6000)


class TrackBuilder:
    """Fluent instrumental/beat builder - create with ``soundforge.new_track()``.

    Pattern timing is a grid of 16th-note steps (``step = 60/bpm/4`` seconds). Every method
    mixes into the same track and returns the builder, so calls chain.
    """

    def __init__(self, bpm=120, key="A", scale="minor", sr=DEFAULT_SR, name=None):
        if not 20 <= bpm <= 400:
            raise ValueError("bpm must be 20..400")
        self.bpm = float(bpm)
        self.sr = int(sr)
        self.key = str(key).strip().upper()[0] + str(key).strip()[1:]
        self.scale = _norm_scale(scale)
        self.step = 60.0 / self.bpm / 4.0
        self.sound = Sound([], sr, name=name)
        self.steps = []

    def __repr__(self):
        return "TrackBuilder(%.0f bpm, %s %s, %.2f s, %d layers)" % (
            self.bpm, self.key, self.scale, self.sound.duration, len(self.steps))

    @property
    def duration(self):
        """Track length in seconds."""
        return self.sound.duration

    @property
    def bars(self):
        """Track length in bars (4 beats each)."""
        return self.sound.duration / (16.0 * self.step)

    def _mix(self, sound, offset, label):
        self.sound = self.sound.mix(sound, offset)
        self.steps.append(label)
        return self

    def _swing(self, i, swing):
        return swing * self.step if (swing and i % 2 == 1) else 0.0

    def _grid_extend(self, steps):
        """Grow the track to the next whole bar at or after ``steps`` 16th steps."""
        target = math.ceil(steps / 16.0) * 16 * self.step
        if self.sound.duration < target:
            self.sound = self.sound.pad(0, target - self.sound.duration)

    def _toks(self, pattern, bars):
        toks = _steps_tokens(pattern)
        if bars:
            out = []
            for b in range(int(bars)):
                out.extend(toks)
            return out
        return toks

    # ------------------------------------------------------------------ drums
    def drums(self, pattern="K.h.S.h.", bars=None, swing=0.0, gain=1.0, layer=None):
        """Drum pattern, one char per 16th step: ``K`` kick ``S`` snare ``h`` hat ``H`` open hat
        ``C`` clap ``T`` tom ``c`` crash ``R`` rim ``.`` rest. ``bars`` repeats the pattern."""
        chars = [c for c in str(pattern) if not c.isspace() and c != "|"]
        if bars:
            reps = int(math.ceil(bars * 16 / len(chars)))
            chars = (chars * reps)[:int(bars * 16)]
        elif layer is not None:
            chars = (chars * int(math.ceil(layer * 16 / len(chars))))[:int(layer * 16)]
        for i, ch in enumerate(chars):
            if ch == ".":
                continue
            if ch not in DRUM_CHARS:
                raise ValueError("unknown drum char %r (use %s or '.')"
                                 % (ch, "".join(sorted(DRUM_CHARS))))
            self._mix(music.drum(DRUM_CHARS[ch], self.sr).gain(gain),
                      i * self.step + self._swing(i, swing), "drums(%s)" % ch)
        self._grid_extend(len(chars))
        return self

    def fill(self, style="tom", bar=None):
        """Add an ending fill (descending toms/snare) at the end of ``bar`` (default: last bar)."""
        bar = int(bar if bar is not None else self.bars - 1)
        t0 = bar * 16 * self.step + 12 * self.step
        for k, (name, step_off) in enumerate((("tom", 0), ("tom", 1), ("snare", 2), ("snare", 3))):
            d = music.drum(name, self.sr)
            if name == "tom":
                d = d.speed(1.0 - 0.15 * k)
            self._mix(d.gain(0.9), t0 + step_off * self.step, "fill(%s)" % name)
        return self

    # ---------------------------------------------------------------- pitched
    def bass(self, pattern, style="saw", gain=0.85, swing=0.0):
        """Bassline pattern: note tokens on the 16th grid, e.g. ``"A1:3 . A1:2 C2:3 . E2:2"``."""
        toks = self._toks(pattern, None)
        for i, tok in enumerate(toks):
            if tok in (".", "-", "r"):
                continue
            freq, mult = _tok_note(tok)
            dur = mult * self.step
            self._mix(_bass_note(freq, dur, style, self.sr).gain(gain),
                      i * self.step + self._swing(i, swing), "bass(%s)" % tok)
        self._grid_extend(len(toks))
        return self

    def bass_root(self, progression="i", style="saw", bars_per_chord=1, gain=0.85, octave=1):
        """Bassline that follows the roots of a chord progression."""
        chords = progression_chords(progression, self.key, self.scale, 3)
        bar = 16 * self.step
        for ci, chord in enumerate(chords):
            dur = bars_per_chord * bar
            self._mix(_bass_note(music.note_freq(chord[0]) * 2.0 ** (octave - 3),
                                 dur, style, self.sr).gain(gain), ci * dur, "bass_root(%s)" % chord[0])
        self._grid_extend(len(chords) * bars_per_chord * 16)
        return self

    def chords(self, progression="i VI III VII", style="pad", bars_per_chord=1, octave=3, gain=0.45):
        """Chord progression pads/stabs: ``style`` is pad, pluck, stab, strings or organ."""
        chords = progression_chords(progression, self.key, self.scale, octave)
        bar = 16 * self.step
        for ci, chord in enumerate(chords):
            dur = bars_per_chord * bar
            self._mix(_chord_sound(chord, dur, style, self.sr).gain(gain), ci * dur,
                      "chords(%s %s)" % (" ".join(chord), style))
        self._grid_extend(len(chords) * bars_per_chord * 16)
        return self

    def arp(self, progression="i VI III VII", rate=2, octave=4, style="triangle",
            gain=0.4, updown=False, bars_per_chord=1):
        """Arpeggiator over a progression; ``rate`` is steps per note (2 = 8ths, 1 = 16ths)."""
        if rate < 1 or 16 % rate:
            raise ValueError("rate must divide 16 (1, 2, 4, 8)")
        chords = progression_chords(progression, self.key, self.scale, octave)
        bar = 16 * self.step
        dur = rate * self.step
        for ci, chord in enumerate(chords):
            seq = list(chord)
            if updown:
                seq = seq + seq[-2:0:-1]
            for k in range(16 // rate):
                tok = seq[(k + ci) % len(seq)]
                f = music.note_freq(tok)
                self._mix(_arp_note(f, dur * 0.92, style, self.sr).gain(gain),
                          ci * bars_per_chord * bar + k * rate * self.step, "arp(%s)" % tok)
        self._grid_extend(len(chords) * bars_per_chord * 16)
        return self

    def melody(self, pattern, shape="square", gain=0.5, swing=0.0, octave_shift=0, vibrato=0.0):
        """Lead melody on the 16th grid: ``"A4 . C5 . E5:2 . D5 C5 A4:2 . . ."``."""
        toks = self._toks(pattern, None)
        for i, tok in enumerate(toks):
            if tok in (".", "-", "r"):
                continue
            freq, mult = _tok_note(tok)
            if octave_shift:
                freq *= 2.0 ** octave_shift
            dur = mult * self.step
            n = max(1, int(dur * self.sr))
            if vibrato:
                e = vibrato * min(1.0, dur / 0.25)
                f = (lambda t, _f=freq, _e=e, _r=5.5: _f * (1.0 + _e * 0.02 * math.sin(2 * math.pi * _r * t)))
                note = osc.wave(shape, f, dur, self.sr)
            else:
                note = osc.wave(shape, freq, dur, self.sr)
            note = note.env(env.adsr(n, 0.005, 0.04, 0.75, min(0.06, dur * 0.4), self.sr)).lowpass(7000)
            self._mix(note.gain(gain), i * self.step + self._swing(i, swing), "melody(%s)" % tok)
        self._grid_extend(len(toks))
        return self

    def stabs(self, pattern="....C.......C...", style="stab", octave=3, gain=0.4):
        """Rhythmic chord stabs: ``C`` marks a stab on that step (or note tokens with :len)."""
        chars = [c for c in str(pattern) if not c.isspace() and c != "|"]
        prog = " ".join(["i"] * chars.count("C"))
        chords = progression_chords(prog if prog else "i", self.key, self.scale, octave)
        ci = 0
        for i, ch in enumerate(chars):
            if ch == "C":
                self._mix(_chord_sound(chords[ci % len(chords)], 4 * self.step, "stab", self.sr).gain(gain),
                          i * self.step, "stab")
                ci += 1
        self._grid_extend(len(chars))
        return self

    # ------------------------------------------------------------- structure
    def repeat_layers(self, bars):
        """Extend every layer so far to ``bars`` bars by looping the track content."""
        target = bars * 16 * self.step
        if self.sound.duration <= 0:
            raise ValueError("nothing recorded yet - add drums/bass/chords first")
        reps = int(math.ceil(target / max(self.sound.duration, 1e-9)))
        if reps > 1:
            self.sound = self.sound.loop(reps).slice(0, target)
        return self

    def loop(self, times=2):
        """Repeat the whole track ``times`` times (for a seamless loop, end on a bar)."""
        whole = int(math.ceil(self.bars)) * 16 * self.step
        self.repeat_layers(int(math.ceil(self.bars)))
        if self.sound.duration < whole:
            self.sound = self.sound.pad(0, whole - self.sound.duration)
        elif self.sound.duration > whole:
            self.sound = self.sound.slice(0, whole)
        return self._apply(Sound.loop, times)

    # -------------------------------------------------------- Sound delegation
    def _apply(self, fn, *args, **kw):
        self.sound = fn(self.sound, *args, **kw)
        self.steps.append(fn.__name__)
        return self

    def __getattr__(self, name):
        # forward Sound methods: t.reverb(...), t.normalize(...), t.fade(...), t.speed(...) ...
        attr = getattr(Sound, name, None)
        if callable(attr) and not name.startswith("_"):
            def forward(*args, **kwargs):
                return self._apply(attr, *args, **kwargs)
            forward.__name__ = name
            forward.__doc__ = attr.__doc__
            return forward
        raise AttributeError("%r object has no attribute %r" % (type(self).__name__, name))

    # -------------------------------------------------------------- self-check
    def stats(self):
        """Measurements of the current mix."""
        return analyze.stats(self.sound)

    def describe(self):
        """Human-readable summary - always print this before exporting."""
        text = analyze.describe(self.sound)
        if self.steps:
            text += "\n  layers: " + ", ".join(self.steps[-16:])
        return text

    def validate(self):
        """List of problem strings; fix them until the list is empty."""
        return analyze.validate(self.sound)

    def spectrogram(self, frames=48, bands=14):
        """Text spectrogram of the mix."""
        return analyze.ascii_spectrogram(self.sound, frames, bands)

    def export(self, path, **kwargs):
        """Export by extension (``.wav`` always; ``.mp3``/``.ogg``/``.flac`` need ffmpeg)."""
        return _export.export(self.sound, path, **kwargs)

    def to_data_uri(self, fmt="wav"):
        """``data:audio/...`` string of the mix."""
        return _export.to_data_uri(self.sound, fmt)

    def play(self, block=True):
        """Play the mix through the speakers (best effort)."""
        from .tools.play import play

        return play(self.sound, block=block)


def new_track(bpm=120, key="A", scale="minor", sr=DEFAULT_SR, name=None):
    """Create an empty :class:`TrackBuilder` - the start of every instrumental."""
    return TrackBuilder(bpm=bpm, key=key, scale=scale, sr=sr, name=name)
