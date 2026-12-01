# Architecture

## Data flow

```
AI writes Python
      |
      v
new_sound() / new_track()  ----->  builder.step list (chain log)
      |                                  |
      v                                  v
osc/env/fx/music  <--- Sound objects (immutable; every op returns a new one)
      |
      v
analyze  (stats -> validate -> spectrogram)   <-- the self-check loop
      |
      v
export  (WAV / JSON / float32 / MP3 / OGG / PNG / data URI)  --> out/
      |
      v
tools (CLI / MCP server / sandbox)  --> host app shows & plays the files
```

## Module responsibilities

- **core** - `Sound`: mono/stereo float buffer at a fixed sample rate. All mixing/resampling/slicing math. Defensive `_layers()` helper keeps stereo logic in one place.
- **osc** - waveform generators. Frequencies may be numbers or `callable(t) -> Hz`, which is what makes sweeps, filter wobbles and boings possible without a dedicated module. Seeded RNG so noise is reproducible.
- **env** - amplitude envelopes as plain sample lists (so they are inspectable and reusable), applied via `Sound.env`. Also bound onto `Sound` as chainable methods.
- **fx** - one-pole cascade (12 dB/oct), RBJ biquads, Schroeder reverb (4 combs + 2 all-passes per channel, stereo decorrelated), modulated-delay chorus/flanger, dual-tap delay-line pitch shifter (no grain cancellation), compressor, bitcrusher, tape-stop.
- **music** - note names -> Hz, chiptune melodies, chords, drum synthesis (kick sweep, snare noise+tone, hat = filtered squares+noise, clap = burst stack).
- **track** - the band: 16th-note step grid, pattern strings, diatonic theory (12 scales, roman-numeral progressions), arpeggiator, fills, bar-aligned lengths for seamless loops.
- **presets** - 77 recipes registered with descriptions+tags; each recipe is 3-10 lines of real SoundForge code, so a preset doubles as documentation. `preset()` adds fuzzy matching, seeding, pitch/speed takes, normalize+fade polish.
- **analyze** - the ears: stats, validation rules, Hann-windowed Goertzel spectrum with parabolic peak interpolation, text spectrogram/waveform.
- **export** - WAV writer (stdlib), float32, JSON manifests, ffmpeg subprocess for compressed formats, data URIs, `read_wav` round-trip.
- **builder** - the fluent layer over everything above, with `describe()`/`validate()`/`spectrogram()` as first-class methods so the self-check loop is always one call away.
- **tools** - CLI, stdio MCP server (JSON-RPC 2.0, newline-delimited, synchronous request handling), `SoundForgeSandbox` subprocess runner with output collection and audio data URIs, OS playback.

## Design principles

1. **Pure Python first.** The stdlib path always works; Pillow/ffmpeg are accelerators, never requirements.
2. **Immutability.** Sound operations return new Sounds - chains are safe to share and replay.
3. **Everything is a callable curve.** Pitch, cutoff, pan points: a number means constant, a function means sweep. One convention unlocks every animation.
4. **Validation over silence.** The engine tells the agent what is wrong (clipping, DC, abrupt edges) instead of shipping broken audio.
5. **Presets are programs.** A preset is a recipe the AI can read, copy and mutate - not a black box.
6. **Same shape everywhere.** Builders chain; Sounds are immutable; validators return lists of strings; exporters dispatch on file extension. Learn one, know all.
