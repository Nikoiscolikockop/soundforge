"""Tests for the core Sound buffer and sample-accurate operations."""

import math

import pytest

from soundforge import analyze, env, fx, new_sound, osc
from soundforge.core import DEFAULT_SR, Sound, as_sound, n_samples


def test_duration_and_length():
    s = osc.sine(440, 0.5)
    assert len(s) == n_samples(0.5)
    assert abs(s.duration - 0.5) < 1e-9
    assert s.sr == DEFAULT_SR


def test_operations_return_new_sounds():
    a = osc.sine(440, 0.1)
    b = a.gain(0.5).normalize(0.5).reverse().fade()
    assert b is not a
    assert len(b) == len(a)
    assert max(abs(v) for v in b.samples) == pytest.approx(0.5, abs=0.01)


def test_mix_grows_and_sums():
    a = osc.sine(440, 0.5)
    b = osc.sine(880, 0.5)
    c = a.mix(b, 0.25)
    assert abs(c.duration - 0.75) < 1e-6
    assert c.peak() <= a.peak() + b.peak() + 1e-6


def test_concat_and_slice():
    s = osc.sine(440, 0.2).concat(osc.silence(0.2)).concat(osc.sine(440, 0.2))
    assert abs(s.duration - 0.6) < 1e-6
    half = s.slice(0.3, 0.4)
    assert abs(half.duration - 0.1) < 1e-6
    assert half.peak() < 0.01  # silence part


def test_speed_changes_duration():
    s = osc.sine(440, 1.0)
    assert abs(s.speed(2.0).duration - 0.5) < 1e-6


def test_pan_creates_stereo():
    s = osc.sine(440, 0.1).pan(-1.0)
    assert s.stereo
    assert max(s.samples) > max(s.right)  # more energy on the left


def test_env_length_matches():
    s = osc.sine(440, 0.3).perc(0.003, 0.05)
    assert len(s) == len(osc.sine(440, 0.3))


def test_validate_catches_silence_and_clipping():
    silent = osc.silence(0.1)
    assert any("silent" in p for p in analyze.validate(silent))
    loud = osc.sine(440, 0.1).gain(3.0)
    assert any("clip" in p for p in analyze.validate(loud))
    ok = osc.sine(440, 0.2).normalize(0.9).fade(0.005, 0.01)
    assert analyze.validate(ok) == []


def test_as_sound_accepts_lists_and_builders():
    s = as_sound([0.1, -0.1, 0.1])
    assert isinstance(s, Sound)
    assert as_sound(new_sound().sine(440, 0.1)).duration == pytest.approx(0.1)
    with pytest.raises(TypeError):
        as_sound(42)


def test_chained_fx_methods_exist_on_sound():
    s = osc.noise(0.3, "brown", seed=1)
    for name in ("lowpass", "highpass", "bandpass", "reverb", "delay", "distort", "normalize"):
        assert hasattr(s, name)
    out = s.lowpass(800).highpass(50).reverb(0.4, 0.4, 0.2)
    assert out.duration >= s.duration
