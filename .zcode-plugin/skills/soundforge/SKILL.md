---
name: soundforge
description: "SoundForge: make sound effects, instrumentals and beats with Python. AI-native audio synthesizer - presets, effects, filters, tracks, export to wav/mp3/ogg, MCP server and sandbox. Trigger when the user asks to create, generate or edit sound effects, SFX, audio, beats, music loops, instrumentals, soundtracks, game audio, WAV/MP3 files, or asks to 'make a sound', 'generate audio', 'sound design', 'add sound effects to my game', or mentions this project."
metadata:
  author: Nikoiscolikockop
  version: "1.0"
---

# SoundForge - AI-native sound synthesis

**You (the AI) write Python. SoundForge is the synthesizer.** Everything runs locally, no models, no API keys.

## Acquire the API

Before writing code, read the API contract (try in order):

1. Local install: run `python -c "import soundforge, os; print(os.path.dirname(soundforge.__file__))"` - if it imports, read `AI_SDK_SPEC.md` in the package repo or call the MCP tool `read_docs(section="spec")`.
2. Fetch: `https://raw.githubusercontent.com/Nikoiscolikockop/soundforge/main/AI_SDK_SPEC.md`
3. If unavailable: `soundforge.list_presets()` is self-documenting; the builder methods are chainable and named after what they do.

## Golden rules

1. **Start from presets or tracks, then customise.** `sf.preset('laser', pitch=1.3)` or `t = sf.new_track(bpm=140)` - 77 preset SFX + loop/instrumental presets exist. Only build fully custom sounds when no preset fits.
2. **Always self-check before delivering**: print `b.describe()` (or `t.describe()`) and fix everything in `b.validate()` until the list is empty. Validate catches silence, clipping, DC offset, missing fades.
3. **Write all output files to `out/`** (`os.makedirs('out', exist_ok=True)` first) so the host app can collect them. Export with `b.export('out/x.wav')` - extension picks the format (`.wav` always; `.mp3`/`.ogg`/`.flac` need ffmpeg).
4. **Fade before export** (`.fade(0.003, 0.02)`) and normalize (`.normalize(0.9)`); validation complains otherwise.
5. **Seed randomised presets** (`seed=42`) when the user wants reproducible sounds; change the seed for variations.
6. Copy the closest `examples/` script as a template: `quickstart.py` (presets), `custom_effect.py` (builder + validate), `game_loop.py` (instrumental track), `battle_theme.py` (chiptune).
7. For melodies/instrumentals, `import soundforge as sf; t = sf.new_track(bpm, key, scale)` then layer `t.drums(pattern)`, `t.bass(...)`, `t.chords(progression)`, `t.arp(...)`, `t.melody(...)` - every call chains and returns the builder.
8. Never add dependencies beyond the stdlib (numpy/Pillow/ffmpeg are optional accelerators).

## Speed cheat-sheet

```python
import soundforge as sf
b = sf.new_sound()                 # SoundBuilder - effects
b.preset('laser', pitch=1.2)       # start from a preset
b.sweep(200, 1800, 0.4, 'saw')     # or build from oscillators
b.lowpass(lambda t: 600 + 5000 * 2.718 ** (-9 * t))   # sweepable filters
b.reverb(0.6, 0.4, 0.3).normalize(0.9).fade(0.003, 0.02)
print(b.describe()); print(b.validate())
b.export('out/my_sound.wav')

t = sf.new_track(bpm=140, key='A', scale='minor')    # TrackBuilder - instrumentals/beats
t.drums('K.h.S.h.K.h.S.hh', bars=2)   # K kick S snare h hat H open C clap T tom c crash R rim, '.' rest
t.bass('A1:3 . A1:2 C2:3 . E2:2')
t.chords('i VI III VII')              # roman-numeral progression in the track's key/scale
t.arp('i VI III VII', rate=2, octave=4)
t.melody('A4 . C5 . E5 . D5 C5 A4:2 . . .')
t.loop(2).export('out/loop.wav')
```

## MCP server (host integration)

Run `soundforge serve` (stdio MCP). Tools: `list_presets`, `make_sound`, `run_python` (sandboxed), `inspect_sound`, `read_docs`, `list_examples`. Files land in `./out` (override with `SOUNDFORGE_OUT`).

## CLI

`soundforge presets [query]` - list presets; `soundforge render laser out.wav [--pitch 1.2 --seed 3]` / `render --all dir/`; `soundforge describe x.wav --spectrogram`; `soundforge run script.py`.
