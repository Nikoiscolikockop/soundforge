"""Tests for the builder, presets, tracks, analysis and export round-trips."""

import json
import math
import os

import pytest

import soundforge as sf
from soundforge import analyze
from soundforge.export import export, read_wav, to_data_uri, write_wav


# ------------------------------------------------------------------- builder
def test_builder_chain_and_history():
    b = sf.new_sound().sine(440, 0.2).lowpass(1200).perc(0.002, 0.08).normalize(0.8)
    assert len(b.history()) == 4
    assert b.validate() == []
    assert "lowpass" in b.describe()


def test_builder_sources_and_layering():
    b = sf.new_sound().drums("K.h.S.h.", 0.125)
    b.preset("laser", layer=True)
    b.sweep(200, 900, 0.3, "square", layer=True)
    assert b.duration >= 0.5
    assert b.normalize(0.9).peak() > 0.2


def test_builder_callable_filter_and_export(tmp_path):
    b = sf.new_sound().noise(0.4, "pink", seed=1).lowpass(lambda t: 200 + 6000 * t).fade()
    path = str(tmp_path / "out" / "sweep.wav")
    b.export(path)
    assert os.path.isfile(path)
    loaded = read_wav(path)
    assert abs(loaded.duration - b.duration) < 0.02


def test_builder_error_messages():
    b = sf.new_sound()
    with pytest.raises(ValueError, match="unknown preset"):
        b.preset("definitely_not_a_preset")


# ------------------------------------------------------------------- presets
def test_preset_list_and_lookup():
    rows = sf.list_presets()
    assert len(rows) >= 70
    assert all(len(r) == 3 for r in rows)
    assert sf.list_presets("explosion")
    assert "laser" in sf.preset_names()
    info = sf.preset_info("laser")
    assert info["name"] == "laser"


def test_every_preset_builds_and_validates():
    for name in sf.preset_names():
        s = sf.preset(name, seed=1)
        assert s.peak() > 0.05, name
        assert sf.analyze.validate(s) == [], (name, sf.analyze.validate(s))


def test_preset_pitch_and_speed():
    base = sf.preset("laser")
    hi = sf.preset("laser", pitch=2.0)
    assert analyze.spectral_centroid(hi) > analyze.spectral_centroid(base)
    assert sf.preset("laser", speed=2.0).duration < base.duration
    with pytest.raises(ValueError):
        sf.preset("laser", pitch=0.0)


def test_preset_seed_variations_differ():
    a = sf.preset("explosion", seed=1)
    b = sf.preset("explosion", seed=2)
    assert a.samples != b.samples


# --------------------------------------------------------------------- tracks
def test_track_full_session(tmp_path):
    t = sf.new_track(bpm=140, key="A", scale="minor")
    t.drums("K.h.S.h.K.h.S.hh", bars=2)
    t.bass("A1:3 . A1:2 C2:3 . E2:2")
    t.chords("i VI III VII", style="pad")
    t.arp("i VI III VII", rate=2, octave=4)
    t.melody("A4 . C5 . E5 . D5 C5 A4:2 . . .")
    assert t.duration > 1.0
    assert len(t.steps) > 5
    t.normalize(0.9).fade(0.004, 0.02)
    assert t.validate() == []
    path = str(tmp_path / "loop.wav")
    t.export(path)
    assert read_wav(path).duration == pytest.approx(t.duration, abs=0.05)


def test_track_pattern_repeat_and_swing():
    t = sf.new_track(bpm=120)
    t.drums("K.h.S.h.", bars=2)
    assert t.bars == pytest.approx(2.0, abs=0.05)
    t2 = sf.new_track(bpm=120)
    t2.drums("K.h.S.h." * 4, swing=0.2)
    assert t2.bars == pytest.approx(2.0, abs=0.2)  # last hit tail may bleed past the grid


def test_track_theory():
    assert sf.scale_notes("C", "major", 4, 8) == ["C4", "D4", "E4", "F4", "G4", "A4", "B4", "C5"]
    chords = sf.progression_chords("i VI III VII", "A", "minor")
    assert chords[0] == ["A3", "C4", "E4"]
    assert chords[1][0] == "F4"
    with pytest.raises(ValueError):
        sf.progression_chords("i ix")
    with pytest.raises(ValueError):
        sf.new_track(scale="aeolioo")


def test_track_loops_seamlessly(tmp_path):
    t = sf.new_track(bpm=120)
    t.drums("K.h.S.h." * 4)
    t.loop(3)
    assert t.bars == pytest.approx(6.0, abs=0.1)


def test_track_delegates_sound_methods():
    t = sf.new_track(bpm=120).drums("K.h.S.h." * 4)
    t.reverb(0.4, 0.4, 0.2).normalize(0.8).fade()
    assert t.stats()["peak"] == pytest.approx(0.8, abs=0.05)
    with pytest.raises(AttributeError):
        t.no_such_method()


def test_track_errors():
    with pytest.raises(ValueError):
        sf.new_track(bpm=10)
    t = sf.new_track()
    with pytest.raises(ValueError):
        t.drums("K.x.")


# ------------------------------------------------------------- loop presets
@pytest.mark.parametrize("name", ["drum_loop", "house_loop", "trap_beat", "chiptune_loop",
                                  "synthwave_loop", "boss_battle", "lofi_beat", "menu_theme",
                                  "cinematic_rise"])
def test_loop_presets(name):
    s = sf.preset(name)
    assert s.duration >= 2.0, name
    assert sf.analyze.validate(s) == [], (name, sf.analyze.validate(s))


# -------------------------------------------------------------------- export
def test_wav_roundtrip_mono_stereo(tmp_path):
    mono = sf.preset("coin")
    stereo = sf.preset("explosion")  # reverb returns stereo
    p1, p2 = str(tmp_path / "m.wav"), str(tmp_path / "s.wav")
    write_wav(mono, p1)
    write_wav(stereo, p2)
    m, s = read_wav(p1), read_wav(p2)
    assert not m.stereo and s.stereo
    assert abs(m.duration - mono.duration) < 0.01
    assert abs(s.duration - stereo.duration) < 0.01
    # round-trip preserves shape closely (16-bit quantisation)
    assert max(abs(a - b) for a, b in zip(m.samples, mono.samples)) < 0.01


def test_export_dispatch_by_extension(tmp_path):
    s = sf.preset("blip")
    j = str(tmp_path / "blip.json")
    export(s, j, include_samples=False)
    data = json.load(open(j, encoding="utf-8"))
    assert data["duration"] == pytest.approx(s.duration, abs=0.01)
    assert "validation" in data and "waveform" in data
    raw = str(tmp_path / "blip.f32")
    export(s, raw)
    assert os.path.getsize(raw) == len(s) * 4
    with pytest.raises(ValueError):
        export(s, str(tmp_path / "x.exe"))


def test_manifest_and_analysis(tmp_path):
    s = sf.preset("laser")
    assert analyze.stats(s)["sample_rate"] == s.sr
    assert 0 <= max(analyze.waveform(s)) <= 1.0
    assert len(analyze.ascii_spectrogram(s).splitlines()) == 14
    png = str(tmp_path / "spec.png")
    analyze.save_spectrogram_png(s, png)
    assert os.path.getsize(png) > 1000


def test_data_uri():
    uri = to_data_uri(sf.preset("blip"))
    assert uri.startswith("data:audio/wav;base64,")
