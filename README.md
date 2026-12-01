# SoundForge

**The AI writes Python. SoundForge is the synthesizer.**

SoundForge is an AI-native sound synthesis engine as a pure-Python package. Any AI (or human) does `import soundforge` and creates finished sound effects, SFX packs, instrumental loops and beats purely with Python code - no pretrained models, no API keys, no heavyweight dependencies. You get oscillators and noise generators, envelopes, sweepable filters, reverb/delay/distortion and more, 77 preset sound effects, a fluent builder with a describe/validate self-check loop, a track builder for instrumentals (drums, basslines, chord progressions, arps, melodies), WAV/MP3/OGG export and a family of "ship it anywhere" integrations: an MCP server, a CLI, a chatbot sandbox and an agent skill.

Every sound is synthesised from math - the same way classic game consoles and synthesizers did it.

## Feature highlights

1. **Synthesis core** - sine/square/saw/triangle/pulse oscillators with arbitrary `callable(t) -> Hz` pitch curves, FM (2-op), exponential/linear sweeps, white/pink/brown/blue noise, seeded randomness for reproducible variations.
2. **Dynamics & envelopes** - decay, perc, ADSR, AR, tremolo, gate, swell, piecewise segments; everything chainable on the `Sound` object itself.
3. **Filters & effects** - 12 dB/oct low/high-pass with time-sweepable cutoffs, resonant biquad band/notch/shelf EQ, Schroeder reverb (stereo), delay, ping-pong delay, chorus, flanger, ring mod, autowah, distortion, bitcrush, compressor, formant, granular pitch shift, tape-stop, vinyl crackle.
4. **77 preset sound effects** - weapons (laser, explosion, gun, sword), player (jump, hurt, death, coin, powerup), UI (blip, confirm, error, notification), world (door, footstep, glass, splash, wind, rain, thunder, fire, wave), machines (engine, motor, spaceship, ufo, horn) - each recipe doubles as teaching code.
5. **Instrumentals & beats** - `new_track(bpm, key, scale)`: 16th-step drum patterns (`K.h.S.h.`), basslines, diatonic chord progressions (`i VI III VII` in any of 12 scales), arpeggiators, melodies with vibrato, fills, seamless looping. Loop presets included: house, trap, chiptune, synthwave, lo-fi, boss battle, cinematic rise, menu theme.
6. **Export anywhere** - WAV (stdlib), raw float32, JSON manifests with waveform/stats, PNG waveform+spectrogram (Pillow), MP3/OGG/FLAC/M4A (ffmpeg), data URIs for chat UIs, playback on every OS.
7. **AI integration** - MCP server (`soundforge serve`) with 6 tools, a sandboxed runner for generated code with output collection, a CLI, and a packaged agent skill (`llms.txt` + `AI_SDK_SPEC.md` for ingestion).

Everything renders headlessly: run the code, get files in `out/`.

## Install

```bash
pip install git+https://github.com/Nikoiscolikockop/soundforge.git
```

Optional extras:

```bash
pip install "soundforge[render] @ git+https://github.com/Nikoiscolikockop/soundforge.git"  # PNG spectrograms (Pillow)
pip install "soundforge[dev] @ git+https://github.com/Nikoiscolikockop/soundforge.git"     # pytest
```

The core engine is standard-library only. `ffmpeg` on PATH unlocks MP3/OGG/FLAC export; Pillow unlocks PNG spectrograms; neither is required.

## Quickstart - a sound effect

```python
import os
import soundforge as sf

os.makedirs('out', exist_ok=True)

b = sf.new_sound()
b.preset('laser', pitch=1.2)              # start from a preset, then customise
b.reverb(0.6, 0.4, 0.25)
print(b.describe())                        # duration, peak, RMS, spectrum, waveform strip
print(b.validate())                        # [] means the sound is safe to ship
b.export('out/laser_reverb.wav')
```

## Quickstart - an instrumental loop

```python
import os
import soundforge as sf

os.makedirs('out', exist_ok=True)

t = sf.new_track(bpm=140, key='A', scale='minor')
t.drums('K.h.S.h.K.h.S.hh', bars=2)        # K kick S snare h hat '.' rest, 16th-note grid
t.fill()                                   # tom fill at the end
t.bass('A1:3 . A1:2 C2:3 . E2:2', style='saw')
t.chords('i VI III VII', style='pad')      # roman numerals resolved in the track's key
t.arp('i VI III VII', rate=2, octave=4, updown=True)
t.melody('A4 . C5 . E5 . D5 C5 A4:2 . . .', vibrato=0.6)

print(t.describe())
print(t.validate())                        # fix everything until this is []
t.normalize(0.85).fade(0.004, 0.02)
t.loop(2).export('out/loop.wav')
```

Or one line: `sf.preset('synthwave_loop').export('out/loop.wav')`.

## The self-check loop (how AIs should use SoundForge)

1. Build: `b = sf.new_sound()` / `t = sf.new_track(bpm=140)`; layer sources and effects - every call chains.
2. Check: `print(b.describe())` and `problems = b.validate()` - fix everything until the list is empty. Validate catches silence, clipping, DC offset, abrupt edges and absurd lengths.
3. Look: `b.spectrogram()` prints a text spectrogram and `b.waveform()` a text envelope - AIs can "hear" through them.
4. Deliver: `b.export('out/sfx.wav')` (extension picks the format) and optionally `b.export_spectrogram('out/sfx.png')` for humans.

## For AI agents

If you are an LLM integrating with SoundForge, ingest these in order:

- [`llms.txt`](llms.txt) - LLM ingestion index: module map, golden rules.
- [`AI_SDK_SPEC.md`](AI_SDK_SPEC.md) - complete token-efficient API reference.
- [`docs/CHATBOT_INTEGRATION.md`](docs/CHATBOT_INTEGRATION.md) - add SoundForge to any chatbot: system prompt + sandboxed execution + self-repair loop.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) - data flow and module responsibilities.
- `examples/` - four runnable end-to-end scripts.

Golden rules in one line: `import soundforge`, start from `preset()`/`new_track()`, always call `describe()` and `validate()` before export, write files to `out/`, copy the closest example as your template.

## MCP server

```bash
soundforge serve     # stdio MCP: list_presets, make_sound, run_python, inspect_sound, read_docs, list_examples
```

Wire it into any MCP client - see `mcp.json` for a ready-made config. Generated files land in `./out` (override with `SOUNDFORGE_OUT`).

## CLI

```bash
soundforge presets laser                 # search presets
soundforge render laser out/laser.wav --pitch 1.3 --seed 5
soundforge render --all out/presets/     # render the whole preset library
soundforge describe out/laser.wav --spectrogram
soundforge run my_script.py
```

## Examples

| Script | What it produces |
|---|---|
| `examples/quickstart.py` | Four polished preset SFX with validation. |
| `examples/custom_effect.py` | Custom "power strike" built from oscillators + text spectrogram. |
| `examples/game_loop.py` | Full instrumental loop: drums, bass, pads, arp, lead. |
| `examples/battle_theme.py` | 160 BPM chiptune battle theme with bitcrush grit. |

## Tests

```bash
python -m pytest tests/ -q
```

## License

MIT - see [LICENSE](LICENSE).
