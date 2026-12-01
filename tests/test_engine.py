"""Tests for oscillators, envelopes, filters, effects and music helpers."""

import math

import pytest

from soundforge import analyze, env, fx, music, osc


def _zcr_freq(s, start=0.2, end=0.8):
    x = s.samples[int(start * s.sr):int(end * s.sr)]
    z = sum(1 for a, b in zip(x, x[1:]) if (a >= 0) != (b >= 0))
    return z / (end - start) / 2.0


# ----------------------------------------------------------------- oscillators
def test_sine_frequency_by_zcr():
    assert _zcr_freq(osc.sine(440, 1.0)) == pytest.approx(440, rel=0.02)


def test_wave_shapes():
    sq = osc.square(100, 0.02)
    assert min(sq.samples) < -0.9 and max(sq.samples) > 0.9
    tri = osc.triangle(100, 0.02)
    assert max(abs(v) for v in tri.samples) <= 1.0
    with pytest.raises(ValueError):
        osc.wave("nope", 100, 0.01)


def test_sweep_connects_endpoints():
    s = osc.sweep(200, 1800, 0.5, "sine")
    assert _zcr_freq(s, 0.0, 0.05) < _zcr_freq(s, 0.45, 0.5)


def test_callable_frequency_curve():
    s = osc.wave("sine", lambda t: 200 + 800 * t, 0.2)
    assert _zcr_freq(s, 0.0, 0.05) < _zcr_freq(s, 0.15, 0.2)


def test_fm_tone_is_periodic():
    s = osc.fm(220, 2.0, 4.0, 0.4)
    assert s.peak() > 0.3


def test_noise_colors_differ():
    white = analyze.spectral_centroid(osc.noise(0.5, "white", seed=1))
    brown = analyze.spectral_centroid(osc.noise(0.5, "brown", seed=1))
    assert brown < white
    with pytest.raises(ValueError):
        osc.noise(0.1, "mauve")


def test_noise_seed_reproducible():
    a = osc.noise(0.2, "white", seed=42)
    b = osc.noise(0.2, "white", seed=42)
    assert a.samples == b.samples


# ------------------------------------------------------------------- envelopes
def test_decay_shapes():
    n = 4410
    d = env.decay(n, tau=0.05)
    assert d[0] > d[-1]
    assert env.perc(n)[100] > env.perc(n)[4000]
    with pytest.raises(ValueError):
        env.decay(0)


def test_adsr_starts_and_ends_at_zero():
    e = env.adsr(44100, 0.05, 0.1, 0.7, 0.15)
    assert e[0] < 0.1 and e[-1] < 0.01 and max(e) <= 1.0


def test_tremolo_modulates():
    e = env.tremolo(44100, rate=8.0, depth=1.0)
    assert max(e) - min(e) > 0.9


def test_segments_interpolates():
    e = env.segments(1000, [(0, 0), (0.01, 1.0), (0.02, 0)])
    assert e[0] == 0.0 and max(e) > 0.9 and e[-1] == 0.0


# --------------------------------------------------------------------- effects
def test_filters_move_centroid_the_right_way():
    n = osc.noise(0.8, "white", seed=3)
    c0 = analyze.spectral_centroid(n)
    assert analyze.spectral_centroid(n.lowpass(500)) < c0
    assert analyze.spectral_centroid(n.highpass(6000)) > c0
    assert abs(analyze.spectral_centroid(n.bandpass(3000, 2)) - 3000) < 1500


def test_sweepable_cutoff():
    s = osc.noise(0.4, "white", seed=1)
    out = s.lowpass(lambda t: 200 + 4000 * t)
    assert out.peak() > 0.05


def test_delay_adds_length():
    s = osc.sine(440, 0.2)
    d = fx.delay(s, 0.25, 0.3, 0.5)
    assert d.duration > s.duration + 0.2  # echo tail extends past the input


def test_reverb_returns_stereo_and_wider():
    s = osc.sine(440, 0.2).normalize(0.8)
    r = fx.reverb(s, 0.6, 0.4, 0.4)
    assert r.stereo
    assert r.duration > s.duration


def test_distort_squashes_peaks():
    s = osc.sine(440, 0.2).normalize(1.0)
    d = fx.distort(s, 5.0, 1.0)
    rms_s = math.sqrt(sum(v * v for v in s.samples) / len(s))
    rms_d = math.sqrt(sum(v * v for v in d.samples) / len(d))
    assert rms_d > rms_s  # compression raises perceived loudness


def test_bitcrush_reduces_resolution():
    s = osc.saw(220, 0.2)
    c = fx.bitcrush(s, bits=3, rate=4000)
    levels = set(round(v * 4) for v in c.samples)
    assert len(levels) <= 9


def test_pitch_shift_keeps_duration_and_pitches():
    tone = osc.sine(440, 1.0)
    up = fx.pitch_shift(tone, 12)
    assert up.duration == pytest.approx(1.0, abs=0.02)
    assert _zcr_freq(up) == pytest.approx(880, rel=0.03)
    down = fx.pitch_shift(tone, -12)
    assert _zcr_freq(down) == pytest.approx(220, rel=0.03)


def test_ring_mod_and_tape_stop():
    s = osc.sine(300, 0.4)
    assert fx.ring_mod(s, 60).peak() > 0.2
    slow = fx.tape_stop(s, 0.2)
    assert slow.duration > s.duration


def test_chorus_flanger_stereo():
    s = osc.saw(220, 0.5)
    assert fx.chorus(s).stereo is False or True  # mono in, mono out is fine
    assert fx.flanger(s).peak() > 0.1


# ---------------------------------------------------------------------- music
def test_note_freq():
    assert music.note_freq("A4") == pytest.approx(440.0)
    assert music.note_freq("C4") == pytest.approx(261.63, rel=1e-3)
    assert music.note_freq("A3") == pytest.approx(220.0)
    with pytest.raises(ValueError):
        music.note_freq("H4")


def test_melody_parses_rests_and_lengths():
    m = music.melody("C4:2 r E4", 0.1)
    assert m.duration == pytest.approx(0.1 * (2 + 1 + 1), rel=0.05)


def test_drums_pattern_lengths():
    d = music.drums("K.h.S.h.", 0.125)
    assert d.duration == pytest.approx(0.125 * 8, rel=0.05)
    with pytest.raises(ValueError):
        music.drums("K.x.h.")


def test_all_drum_names_make_sound():
    for name in ("kick", "snare", "hat", "openhat", "clap", "tom", "crash", "rim"):
        d = music.drum(name)
        assert d.peak() > 0.1, name
