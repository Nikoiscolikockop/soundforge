"""The fluent builder - the primary API an AI programs against.

    import soundforge as sf

    b = sf.new_sound()
    b.noise(0.4, "brown").lowpass(lambda t: 200 + 4000 * pow(2.718, -14 * t)).decay(0.12)
    print(b.describe())
    print(b.validate())          # [] = ready
    b.export("out/whoosh.wav")

Every method returns the builder, so calls chain.
"""

from __future__ import annotations

from . import analyze, env, export as _export, fx, music, osc, presets
from .core import DEFAULT_SR, Sound, as_sound


def _fmt(**kw):
    parts = []
    for k, v in kw.items():
        if v is None:
            continue
        parts.append("%s=%s" % (k, _short(v)))
    return ", ".join(parts)


def _short(v):
    if callable(v):
        return "<curve>"
    if isinstance(v, float):
        return ("%.4g" % v)
    return repr(v)


class SoundBuilder:
    """Fluent interface over a :class:`~soundforge.core.Sound`. Create with ``soundforge.new_sound()``."""

    def __init__(self, sr=DEFAULT_SR, sound=None, name=None):
        self.sr = int(sr)
        self._sound = sound if sound is not None else Sound([], self.sr, name=name)
        if self._sound.sr != self.sr:
            self._sound = self._sound.resample_to(self.sr)
        self.steps = []

    def __repr__(self):
        return "SoundBuilder(%.3f s, %s, sr=%d, %d steps)" % (
            self.duration, "stereo" if self._sound.stereo else "mono", self.sr, len(self.steps))

    def __len__(self):
        return len(self._sound)

    @property
    def duration(self):
        """Current length in seconds."""
        return self._sound.duration

    @property
    def sound(self):
        """The underlying :class:`Sound` (copy it with ``.sound.copy()`` if you need to keep it)."""
        return self._sound

    def _log(self, text):
        self.steps.append(text)
        return self

    def _source(self, sound, text, layer=False):
        if layer and len(self._sound):
            self._sound = self._sound.mix(sound)
        else:
            self._sound = sound
        return self._log(text)

    def _fx(self, fn, label, *args, **kw):
        self._sound = fn(self._sound, *args, **kw)
        parts = [_short(a) for a in args] + ([_fmt(**kw)] if kw else [])
        return self._log("%s(%s)" % (label, ", ".join(parts)))

    # ------------------------------------------------------------- sources
    def silence(self, duration=0.1, layer=False):
        """Silence for ``duration`` seconds."""
        return self._source(osc.silence(duration, self.sr), "silence(%s)" % _short(duration), layer)

    def sine(self, freq, duration, fm=None, layer=False):
        """Sine tone. ``freq`` is Hz or a ``callable(t) -> Hz`` curve; ``fm=(ratio, depth)``."""
        return self._source(osc.sine(freq, duration, self.sr, fm=fm),
                            "sine(%s, %s%s)" % (_short(freq), _short(duration),
                                                ", fm=%r" % (fm,) if fm else ""), layer)

    def square(self, freq, duration, layer=False):
        """Square wave tone."""
        return self._source(osc.square(freq, duration, self.sr),
                            "square(%s, %s)" % (_short(freq), _short(duration)), layer)

    def saw(self, freq, duration, layer=False):
        """Sawtooth tone."""
        return self._source(osc.saw(freq, duration, self.sr),
                            "saw(%s, %s)" % (_short(freq), _short(duration)), layer)

    def triangle(self, freq, duration, layer=False):
        """Triangle tone."""
        return self._source(osc.triangle(freq, duration, self.sr),
                            "triangle(%s, %s)" % (_short(freq), _short(duration)), layer)

    def pulse(self, freq, duration, duty=0.25, layer=False):
        """Pulse wave with ``duty`` cycle 0..1."""
        return self._source(osc.pulse(freq, duration, self.sr, duty),
                            "pulse(%s, %s, duty=%s)" % (_short(freq), _short(duration), _short(duty)), layer)

    def noise(self, duration=1.0, color="white", seed=None, layer=False):
        """Noise: ``'white'``, ``'pink'``, ``'brown'`` or ``'blue'``."""
        return self._source(osc.noise(duration, color, self.sr, seed),
                            "noise(%s, %r%s)" % (_short(duration), color,
                                                 ", seed=%r" % seed if seed is not None else ""), layer)

    def sweep(self, f0, f1, duration, shape="sine", curve="exp", layer=False):
        """Pitch sweep from ``f0`` to ``f1`` Hz; ``curve`` is ``'exp'``, ``'lin'`` or a callable."""
        label = "sweep(%s, %s, %s, %r%s)" % (_short(f0), _short(f1), _short(duration), shape,
                                             "" if curve == "exp" else ", curve=%r" % curve)
        return self._source(osc.sweep(f0, f1, duration, shape, self.sr, curve), label, layer)

    def tone(self, shape, freq, duration, duty=0.5, layer=False):
        """Any waveform by name: ``'sine'``, ``'square'``, ``'saw'``, ``'triangle'``, ``'pulse'``."""
        return self._source(osc.wave(shape, freq, duration, self.sr, duty=duty),
                            "tone(%r, %s, %s)" % (shape, _short(freq), _short(duration)), layer)

    def fm(self, carrier, ratio=2.0, index=3.0, duration=1.0, layer=False):
        """Two-operator FM tone (bells, metal, electric piano)."""
        return self._source(osc.fm(carrier, ratio, index, duration, self.sr),
                            "fm(%s, ratio=%s, index=%s, %s)" % (_short(carrier), _short(ratio),
                                                                 _short(index), _short(duration)), layer)

    def preset(self, name, seed=None, pitch=1.0, speed=1.0, layer=False, **params):
        """Start from (or layer, with ``layer=True``) a preset; see ``soundforge.list_presets()``."""
        s = presets.preset(name, self.sr, seed=seed, pitch=pitch, speed=speed,
                           normalize=False, **params)
        return self._source(s, "preset(%r%s%s%s)" % (name, ", seed=%r" % seed if seed is not None else "",
                                                     ", pitch=%s" % _short(pitch) if pitch != 1.0 else "",
                                                     ", speed=%s" % _short(speed) if speed != 1.0 else ""), layer)

    def melody(self, notes, beat=0.25, shape="square", layer=False, **params):
        """Chiptune melody from a note string such as ``"C4 E4 G4 C5:2"``."""
        s = music.melody(notes, beat, shape, self.sr, **params)
        return self._source(s, "melody(%r, beat=%s, %r)" % (notes, _short(beat), shape), layer)

    def chord(self, notes, duration=1.0, shape="sine", layer=False, **params):
        """Stacked chord, e.g. ``"C4 E4 G4"``."""
        s = music.chord(notes, duration, shape, self.sr, **params)
        return self._source(s, "chord(%r, %s, %r)" % (notes, _short(duration), shape), layer)

    def arpeggio(self, notes, beat=0.08, shape="triangle", layer=False, **params):
        """Fast arpeggio through a chord."""
        s = music.arpeggio(notes, beat, shape, self.sr, **params)
        return self._source(s, "arpeggio(%r, beat=%s)" % (notes, _short(beat)), layer)

    def drum(self, name="kick", layer=False):
        """One drum: kick, snare, hat, openhat, clap, tom, crash, rim."""
        return self._source(music.drum(name, self.sr), "drum(%r)" % name, layer)

    def drums(self, pattern="K.h.S.h.", beat=0.125, layer=False):
        """Drum pattern string, one character per step: ``"K.h.S.h.K.h.S.hh"``."""
        return self._source(music.drums(pattern, beat, self.sr), "drums(%r, beat=%s)" % (pattern, _short(beat)), layer)

    def from_samples(self, samples, right=None, layer=False):
        """Use raw float samples (-1..1)."""
        s = Sound(samples, self.sr, right)
        return self._source(s, "from_samples(%d samples)" % len(s), layer)

    def from_wav(self, path, layer=False):
        """Load a WAV file (process it with the effects, or layer it under new sounds)."""
        s = _export.read_wav(path)
        return self._source(s, "from_wav(%r)" % path, layer)

    def mix(self, other, offset=0.0):
        """Overlay any Sound/builder/preset on top of the current sound at ``offset`` seconds."""
        self._sound = self._sound.mix(as_sound(other, self.sr), offset)
        return self._log("mix(<%r>, %s)" % (other, _short(offset)))

    def concat(self, other):
        """Append a Sound/builder after the current sound."""
        self._sound = self._sound.concat(as_sound(other, self.sr))
        return self._log("concat(<%r>)" % other)

    # ---------------------------------------------------------- envelopes
    def env(self, shape="decay", **params):
        """Apply an envelope by name: decay, adsr, ar, perc, tremolo, gate, swell, segments."""
        if shape == "segments":
            e = env.segments(len(self._sound), params.get("points", [(0, 0), (0.01, 1), (0.1, 0)]), self.sr)
        elif shape == "flat":
            e = env.flat(len(self._sound), params.get("level", 1.0))
        else:
            fn = getattr(env, shape)
            e = fn(len(self._sound), sr=self.sr, **params)
        self._sound = self._sound.env(e)
        return self._log("env(%r%s%s)" % (shape, ", " if params else "", _fmt(**params)))

    def decay(self, tau=0.2):
        """Exponential decay with time constant ``tau`` seconds."""
        return self.env("decay", tau=tau)

    def perc(self, punch=0.003, tau=0.15):
        """Percussive: instant attack then exponential decay."""
        return self.env("perc", punch=punch, tau=tau)

    def adsr(self, attack=0.01, decay=0.1, sustain=0.7, release=0.1):
        """Classic ADSR; times in seconds, ``sustain`` is a 0..1 level."""
        return self.env("adsr", attack=attack, decay_=decay, sustain=sustain, release=release)

    def ar(self, attack=0.05, release=0.2, curve=1.0):
        """Attack/release swell."""
        return self.env("ar", attack=attack, release=release, curve=curve)

    def swell(self, attack=0.5, curve=2.0):
        """Slow rise to full level."""
        return self.env("swell", attack=attack, curve=curve)

    def tremolo(self, rate=6.0, depth=0.5, shape="sine"):
        """Volume modulation at ``rate`` Hz."""
        return self.env("tremolo", rate=rate, depth=depth, shape=shape)

    def gate(self, rate=8.0, duty=0.5):
        """On/off gating at ``rate`` Hz (turns tones into rhythmic pulses)."""
        return self.env("gate", rate=rate, duty=duty)

    def segments(self, points):
        """Piecewise-linear envelope from ``(time, level)`` points."""
        self._sound = self._sound.env(env.segments(len(self._sound), points, self.sr))
        return self._log("segments(%r)" % (points,))

    # -------------------------------------------------------------- levels
    def gain(self, amount):
        """Linear gain (0.5 = -6 dB)."""
        return self._fx(Sound.gain, "gain", amount)

    def gain_db(self, db):
        """Gain in decibels."""
        return self._fx(Sound.gain_db, "gain_db", db)

    def normalize(self, peak=0.95):
        """Scale so the loudest sample is ``peak``."""
        return self._fx(Sound.normalize, "normalize", peak)

    def pan(self, p=0.0):
        """Pan a mono sound: -1 left, 0 centre, 1 right (result is stereo)."""
        return self._fx(Sound.pan, "pan", p)

    def to_stereo(self, width=0.0):
        """Make mono stereo (``width`` > 0 adds a tiny channel delay for width)."""
        return self._fx(Sound.to_stereo, "to_stereo", width)

    def fade(self, fin=0.005, fout=0.01):
        """Fade in/out - apply before export to remove clicks."""
        return self._fx(Sound.fade, "fade", fin, fout)

    def reverse(self):
        """Play backwards."""
        return self._fx(Sound.reverse, "reverse")

    def speed(self, rate):
        """Playback rate (2.0 = twice as fast, one octave up)."""
        return self._fx(Sound.speed, "speed", rate)

    def loop(self, times=2):
        """Repeat the sound ``times`` times."""
        return self._fx(Sound.loop, "loop", times)

    def trim(self, threshold=0.001, pad=0.005):
        """Cut leading/trailing silence."""
        return self._fx(Sound.trim, "trim", threshold, pad)

    def pad(self, start=0.0, end=0.0):
        """Add silence before/after."""
        return self._fx(Sound.pad, "pad", start, end)

    def slice(self, start=0.0, end=None):
        """Keep only ``start``..``end`` seconds."""
        return self._fx(Sound.slice, "slice", start, end)

    def resample(self, sr):
        """Change the sample rate (duration preserved)."""
        self._sound = self._sound.resample_to(sr)
        self.sr = int(sr)
        return self._log("resample(%d)" % self.sr)

    # ------------------------------------------------------------- filters
    def lowpass(self, cutoff=2000.0):
        """Gentle low-pass. ``cutoff`` is Hz or ``callable(t) -> Hz`` for filter sweeps."""
        return self._fx(fx.lowpass, "lowpass", cutoff)

    def highpass(self, cutoff=200.0):
        """Gentle high-pass (removes rumble/DC). ``cutoff`` Hz or callable."""
        return self._fx(fx.highpass, "highpass", cutoff)

    def bandpass(self, cutoff=1000.0, q=1.0):
        """Band-pass around ``cutoff`` Hz; higher ``q`` = narrower. ``cutoff`` may be callable."""
        return self._fx(fx.bandpass, "bandpass", cutoff, q)

    def notch(self, cutoff=1000.0, q=1.0):
        """Remove a narrow band around ``cutoff`` Hz."""
        return self._fx(fx.notch, "notch", cutoff, q)

    def resonant_lowpass(self, cutoff=2000.0, q=2.0):
        """Steep resonant low-pass ("acid" filter)."""
        return self._fx(fx.resonant_lowpass, "resonant_lowpass", cutoff, q)

    def resonant_highpass(self, cutoff=200.0, q=1.0):
        """Steep resonant high-pass."""
        return self._fx(fx.resonant_highpass, "resonant_highpass", cutoff, q)

    def lowshelf(self, cutoff=200.0, gain_db=3.0):
        """Boost/cut bass below ``cutoff`` by ``gain_db``."""
        return self._fx(fx.lowshelf, "lowshelf", cutoff, gain_db)

    def highshelf(self, cutoff=3000.0, gain_db=3.0):
        """Boost/cut treble above ``cutoff`` by ``gain_db``."""
        return self._fx(fx.highshelf, "highshelf", cutoff, gain_db)

    def eq(self, low_db=0.0, mid_db=0.0, high_db=0.0):
        """Three-band tone control in dB."""
        return self._fx(fx.eq, "eq", low_db, mid_db, high_db)

    def formant(self, freq=800.0, q=6.0):
        """Strong resonant peak (vowel-like). Chain several for vocal timbres."""
        return self._fx(fx.formant, "formant", freq, q)

    def autowah(self, rate=1.5, low=300.0, high=2400.0, q=3.0):
        """Sweeping band-pass ("wah")."""
        return self._fx(fx.autowah, "autowah", rate, low, high, q)

    # ----------------------------------------------------------- time based
    def delay(self, time=0.25, feedback=0.35, mix=0.3):
        """Echo. ``time`` seconds, ``feedback`` 0..1, ``mix`` wet amount."""
        return self._fx(fx.delay, "delay", time, feedback, mix)

    def pingpong_delay(self, time=0.1875, feedback=0.4, mix=0.5):
        """Stereo echo bouncing between left and right."""
        return self._fx(fx.pingpong_delay, "pingpong_delay", time, feedback, mix)

    def reverb(self, room=0.5, damping=0.5, mix=0.3, predelay=0.0):
        """Room reverb. ``room`` 0..1 size, ``damping`` 0..1, ``mix`` wet amount. Result is stereo."""
        return self._fx(fx.reverb, "reverb", room, damping, mix, predelay)

    def chorus(self, rate=0.8, depth=0.004, mix=0.5):
        """Chorus (pitch-wobbling doubles)."""
        return self._fx(fx.chorus, "chorus", rate, depth, mix)

    def flanger(self, rate=0.3, depth=0.003, feedback=0.5, mix=0.5):
        """Flanger (sweeping comb filter)."""
        return self._fx(fx.flanger, "flanger", rate, depth, feedback, mix)

    def ring_mod(self, freq=60.0):
        """Ring modulation (metallic/robotic)."""
        return self._fx(fx.ring_mod, "ring_mod", freq)

    # ------------------------------------------------------------- effects
    def distort(self, drive=3.0, mix=0.5):
        """Soft-clipping distortion. ``drive`` 1 = clean, 10 = crushed."""
        return self._fx(fx.distort, "distort", drive, mix)

    def bitcrush(self, bits=6, rate=2000):
        """Lo-fi: reduce bit depth and sample rate."""
        return self._fx(fx.bitcrush, "bitcrush", bits, rate)

    def compressor(self, threshold=0.5, ratio=4.0, attack=0.005, release=0.1):
        """Peak compressor. ``threshold`` 0..1, ``ratio`` 1 = bypass."""
        return self._fx(fx.compressor, "compressor", threshold, ratio, attack, release)

    def pitch(self, semitones=0.0):
        """Pitch shift in semitones while keeping the duration."""
        return self._fx(fx.pitch_shift, "pitch", semitones)

    def vinyl(self, amount=0.05, seed=1, crackles=40):
        """Record hiss and crackle."""
        return self._fx(fx.vinyl, "vinyl", amount, seed, crackles)

    def tape_stop(self, end_rate=0.1):
        """Slow down and drop in pitch like a tape motor switching off."""
        return self._fx(fx.tape_stop, "tape_stop", end_rate)

    # ---------------------------------------------------------- self-check
    def peak(self):
        """Loudest absolute sample value."""
        return self._sound.peak()

    def stats(self):
        """Dict of measurements (duration, peak, RMS, DC, centroid ...)."""
        return analyze.stats(self._sound)

    def describe(self):
        """Human-readable summary - always print this before exporting."""
        text = analyze.describe(self._sound)
        if self.steps:
            text += "\n  chain: " + " -> ".join(self.steps[-12:])
            if len(self.steps) > 12:
                text = text.replace("  chain: ", "  chain: ... ")
        return text

    def validate(self):
        """List of problem strings; fix them until the list is empty."""
        return analyze.validate(self._sound)

    def spectrogram(self, frames=48, bands=14):
        """Text spectrogram (low frequencies at the bottom) - an AI can read this to verify a sound."""
        return analyze.ascii_spectrogram(self._sound, frames, bands)

    def waveform(self, points=48):
        """Text waveform strip such as ``▁▃█▆▃▁▁``."""
        return analyze.ascii_waveform(self._sound, points)

    def export_spectrogram(self, path, width=640, height=240):
        """Write a waveform + spectrogram PNG (needs Pillow)."""
        analyze.save_spectrogram_png(self._sound, path, width, height)
        return self._log("export_spectrogram(%r)" % path)

    def history(self):
        """List of every step applied so far."""
        return list(self.steps)

    # ---------------------------------------------------------------- output
    def export(self, path, **kwargs):
        """Export by extension: ``.wav``, ``.json``, ``.raw``/``.f32``, and ``.mp3``/``.ogg``/
        ``.flac``/``.m4a``/``.aac``/``.opus`` when ffmpeg is installed. Returns ``path``."""
        return _export.export(self._sound, path, **kwargs)

    def to_data_uri(self, fmt="wav"):
        """``data:audio/...;base64,...`` string for embedding in HTML or a chat message."""
        return _export.to_data_uri(self._sound, fmt)

    def play(self, block=True):
        """Play through the speakers (best effort; returns True on success)."""
        from .tools.play import play

        return play(self._sound, block=block)
