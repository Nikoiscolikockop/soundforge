# SoundForge AI SDK Specification

Version 0.1.0. This is the complete, token-efficient API reference for AI agents. Every entry matches the engine contract exactly. Start with section 1 (`new_sound`) or section 2 (`new_track`); drop to the low-level modules only when you need raw sample surgery.

Conventions used throughout:

- All durations are **seconds**; all angles/vibrato rates in Hz; pitches in **Hz** or note names (`'A4'`, `'C#5'`).
- Samples are floats, nominal range -1..1 (validate() complains above 1 or far below ~0.9 peak).
- Filter cutoffs, noise colors, envelope shapes and pitches can be **numbers or `callable(t) -> value`** for sweeps (t is seconds since the effect started).
- Write all generated files into a relative `out/` folder (`os.makedirs('out', exist_ok=True)` first) so the host application can show them to the user.
- Every builder method returns the builder (chains work); every `Sound` operation returns a **new** `Sound`.

## 1. SoundBuilder - the primary AI-facing API for sound effects

```python
import soundforge as sf

b = sf.new_sound()                       # empty, 44100 Hz
b.preset('laser', pitch=1.2, seed=3)     # start from a preset (see section 5)
b.sweep(200, 1800, 0.4, 'saw')           # or build from oscillators
b.lowpass(lambda t: 600 + 5000 * 2.718 ** (-9 * t))
b.reverb(0.6, 0.4, 0.3)
print(b.describe())
print(b.validate())                      # [] = ready
b.normalize(0.9).fade(0.003, 0.02)
b.export('out/laser.wav')
```

### Sources (each replaces the sound; pass `layer=True` to mix on top instead)

| Call | Description |
|---|---|
| `b.preset(name, seed=None, pitch=1.0, speed=1.0, layer=False, **params)` | Any preset by name (see section 5). |
| `b.sine(freq, dur, fm=None, layer=False)` | Sine; `fm=(ratio, depth)` for 2-op FM. |
| `b.square/saw/triangle(freq, dur, layer=False)` | Classic waves. |
| `b.pulse(freq, dur, duty=0.25, layer=False)` | Pulse wave (duty 0..1). |
| `b.tone(shape, freq, dur, duty=0.5, layer=False)` | Any wave by name. |
| `b.sweep(f0, f1, dur, shape='sine', curve='exp', layer=False)` | Pitch sweep; `curve` is `'exp'`, `'lin'` or callable. |
| `b.fm(carrier, ratio=2.0, index=3.0, dur=1.0, layer=False)` | FM tone (bells, metal). |
| `b.noise(dur=1.0, color='white', seed=None, layer=False)` | `'white'`, `'pink'`, `'brown'`, `'blue'`. |
| `b.silence(dur=0.1, layer=False)` | Silence. |
| `b.melody(notes, beat=0.25, shape='square', layer=False, **params)` | `"C4 E4 G4 C5:2"`; `r` = rest. |
| `b.chord(notes, dur=1.0, shape='sine', layer=False)` | Stacked chord, e.g. `"C4 E4 G4"`. |
| `b.arpeggio(notes, beat=0.08, shape='triangle', layer=False)` | Fast arpeggio. |
| `b.drum(name='kick', layer=False)` | One drum: kick snare hat openhat clap tom crash rim. |
| `b.drums(pattern='K.h.S.h.', beat=0.125, layer=False)` | Drum pattern string. |
| `b.from_samples(samples, right=None, layer=False)` | Raw float samples. |
| `b.from_wav(path, layer=False)` | Load a WAV to process/layer. |
| `b.mix(other, offset=0.0)` / `b.concat(other)` | Overlay/append any Sound or builder. |

### Envelopes (applied to the whole current sound)

| Call | Description |
|---|---|
| `b.env(shape, **params)` | By name: decay, adsr, ar, perc, tremolo, gate, swell, flat, segments. |
| `b.decay(tau=0.2)` | Exponential decay; `tau` = time constant in seconds. |
| `b.perc(punch=0.003, tau=0.15)` | Instant attack + decay (sound effects). |
| `b.adsr(attack, decay, sustain, release)` | Classic ADSR; times in seconds, sustain 0..1. |
| `b.ar(attack, release, curve=1.0)` | Attack/release swell. |
| `b.swell(attack=0.5, curve=2.0)` | Slow rise. |
| `b.tremolo(rate=6.0, depth=0.5, shape='sine')` | Volume modulation. |
| `b.gate(rate=8.0, duty=0.5)` | Rhythmic on/off gating. |
| `b.segments([(t, level), ...])` | Piecewise-linear envelope points. |

### Levels and timing

| Call | Description |
|---|---|
| `b.gain(amount)` / `b.gain_db(db)` | Linear / decibel gain. |
| `b.normalize(peak=0.95)` | Scale so the loudest sample is `peak`. **Always normalize before export.** |
| `b.fade(fin=0.005, fout=0.01)` | Fade in/out. **Always fade before export** (validation enforces both). |
| `b.pan(p)` | -1 left .. 1 right (returns stereo). |
| `b.to_stereo(width=0.0)` | Mono -> stereo (width > 0 = Haas widening). |
| `b.speed(rate)` | Playback rate (2.0 = twice as fast, +1 octave). |
| `b.reverse()` / `b.loop(times)` / `b.trim(...)` / `b.pad(start, end)` / `b.slice(start, end)` / `b.resample(sr)` | Timeline utilities. |

### Filters and effects

| Call | Description |
|---|---|
| `b.lowpass(cutoff)` / `b.highpass(cutoff)` | 12 dB/oct; `cutoff` Hz or `callable(t) -> Hz`. |
| `b.bandpass(cutoff, q=1.0)` / `b.notch(cutoff, q=1.0)` | Resonant biquads. |
| `b.resonant_lowpass(cutoff, q=2.0)` / `b.resonant_highpass(cutoff, q=1.0)` | "Acid" filters. |
| `b.lowshelf(cutoff, gain_db)` / `b.highshelf(cutoff, gain_db)` / `b.eq(low_db, mid_db, high_db)` | Tone control. |
| `b.formant(freq, q=6.0)` | Vowel-like resonance; chain for vocal timbres. |
| `b.autowah(rate=1.5, low=300, high=2400, q=3.0)` | Sweeping band-pass. |
| `b.delay(time, feedback, mix)` / `b.pingpong_delay(...)` | Echoes; output extends past the input. |
| `b.reverb(room=0.5, damping=0.5, mix=0.3, predelay=0.0)` | Schroeder reverb; returns stereo with a tail. |
| `b.chorus(rate, depth, mix)` / `b.flanger(rate, depth, feedback, mix)` | Modulated delays. |
| `b.ring_mod(freq)` | Metallic/robotic. |
| `b.distort(drive=3.0, mix=0.5)` / `b.bitcrush(bits=6, rate=2000)` / `b.compressor(threshold, ratio, ...)` | Saturation/lo-fi/dynamics. |
| `b.pitch(semitones)` | Pitch shift keeping duration. |
| `b.tape_stop(end_rate=0.1)` / `b.vinyl(amount, seed, crackles)` | Tape motor / record crackle. |

### Self-check and export

| Call | Description |
|---|---|
| `b.describe()` | Human-readable summary - always print before exporting. |
| `b.validate()` | List of problems; empty list = safe to ship. |
| `b.stats()` | Dict: duration, peak, rms, dc_offset, spectral_centroid_hz, clipped_samples... |
| `b.spectrogram(frames=48, bands=14)` | Text spectrogram (low frequencies at the bottom). |
| `b.waveform(points=48)` | Text waveform strip such as `▁▃█▆▃▁▁`. |
| `b.history()` / `b.duration` / `b.sound` / `b.peak()` | Chain log / length / underlying Sound. |
| `b.export(path, **kw)` | By extension: `.wav` `.json` `.raw`/`.f32` and (with ffmpeg) `.mp3` `.ogg` `.flac` `.m4a` `.aac` `.opus`. |
| `b.export_spectrogram(path, width=640, height=240)` | PNG (needs Pillow). |
| `b.to_data_uri(fmt='wav')` | `data:audio/...;base64,...` for HTML/chat embedding. |
| `b.play(block=True)` | Best-effort speaker playback. |

## 2. TrackBuilder - instrumentals and beats

```python
import soundforge as sf

t = sf.new_track(bpm=140, key='A', scale='minor')
t.drums('K.h.S.h.K.h.S.hh', bars=2)      # 16th-step grid; bars=N repeats the pattern
t.fill()                                  # tom/snare fill at the end of the last bar
t.bass('A1:3 . A1:2 C2:3 . E2:2', style='saw')
t.chords('i VI III VII', style='pad', bars_per_chord=0.5, octave=3)
t.arp('i VI III VII', rate=2, octave=4, updown=True)
t.melody('A4 . C5 . E5 . D5 C5 A4:2 . . .', vibrato=0.6)
t.normalize(0.85).fade(0.004, 0.02)
t.loop(2).export('out/loop.wav')
```

Patterns are step grids on **16th notes** (`step = 60/bpm/4`). `.` = rest, `|` = bar separator (visual), `:n` suffix holds a note for n steps. Every method mixes into the track and returns the builder. The track length snaps to whole bars.

| Call | Description |
|---|---|
| `new_track(bpm=120, key='A', scale='minor', sr=44100)` | bpm 20..400; `scale` any of major, minor, dorian, phrygian, lydian, mixolydian, locrian, harmonic_minor, melodic_minor, pentatonic, minor_pentatonic, blues, chromatic. |
| `t.drums(pattern, bars=None, swing=0.0, gain=1.0)` | One char per 16th: `K` kick `S` snare `h` hat `H` open hat `C` clap `T` tom `c` crash `R` rim `.` rest. `swing` 0..0.5 delays odd steps. |
| `t.fill(style='tom', bar=None)` | Ending fill in the last (or given) bar. |
| `t.bass(pattern, style='saw', gain=0.85, swing=0.0)` | Note tokens on the grid; styles: saw, square, sine/sub, pluck. |
| `t.bass_root(progression='i', style='saw', bars_per_chord=1, octave=1)` | Bassline following chord roots. |
| `t.chords(progression, style='pad', bars_per_chord=1, octave=3, gain=0.45)` | Diatonic triads from roman numerals; styles: pad, pluck, stab, strings, organ. |
| `t.arp(progression, rate=2, octave=4, style='triangle', gain=0.4, updown=False, bars_per_chord=1)` | Arpeggiator; `rate` = steps per note (1/2/4/8). |
| `t.melody(pattern, shape='square', gain=0.5, swing=0.0, octave_shift=0, vibrato=0.0)` | Lead line on the grid; vibrato 0..1. |
| `t.stabs(pattern='....C.......C...', style='stab', octave=3)` | Chord stabs where `C` marks a hit. |
| `t.repeat_layers(bars)` / `t.loop(times)` | Extend by looping content / repeat the whole track (bar-aligned). |
| `t.bars` / `t.duration` / `t.bpm` / `t.steps` | Length in bars/seconds; layer log. |
| All SoundBuilder level/fx/self-check methods | `t.reverb(...)`, `t.bitcrush(...)`, `t.describe()`, `t.validate()`, `t.export(...)`, `t.spectrogram()` etc. delegate to the mixed track. |

Music theory helpers (module-level):

| Call | Description |
|---|---|
| `sf.scale_notes(root='A', scale='minor', octave=3, count=7)` | Note names of the scale. |
| `sf.progression_chords('i VI III VII', root, scale, octave=3)` | List of triad note-name lists. Quality comes from the scale; numeral case is accepted either way. |

## 3. Presets (section 5 of `sf.list_presets()` is the live list)

| Call | Description |
|---|---|
| `sf.preset(name, sr=44100, seed=None, pitch=1.0, speed=1.0, normalize=True, **params)` | Build any preset; unknown names raise with close-match suggestions. `pitch` multiplies frequencies, `speed` changes playback rate, `seed` makes randomised recipes reproducible. |
| `sf.list_presets(query=None)` | `[[name, description, tags], ...]`, optionally filtered. |
| `sf.preset_names()` / `sf.preset_info(name)` | Sorted names / one preset's description+tags. |

Preset families: weapons (`laser zap explosion boom impact hit punch hit_metal gun reload sword`), player (`jump hurt death coin pickup powerup powerdown levelup level_complete success fail heal teleport cash`), UI (`blip select confirm back error click notification beep menu_open menu_close`), alarms (`alarm siren heartbeat`), motion (`whoosh swoosh pop bubble boing spring glitch`), world (`door footstep glass splash drip wind rain thunder fire wave`), machines (`engine motor spaceship ufo horn`), drums (`kick snare hat openhat clap tom crash rim`), loops (`drum_loop house_loop trap_beat chiptune_loop synthwave_loop boss_battle lofi_beat menu_theme cinematic_rise`).

## 4. Sound methods (everything is also chainable on Sound objects)

`s.gain/gain_db/normalize/peak/mono/to_stereo/resample_to/mix/concat/slice/pad/trim/reverse/speed/loop/fade/env/pan/apply` plus every fx/env function: `s.lowpass(800)`, `s.reverb(...)`, `s.perc(0.003, 0.12)`, `s.pitch_shift(5)`, ... All return new Sounds.

## 5. Analysis - the agent's ears

| Call | Description |
|---|---|
| `sf.analyze.describe(sound)` | Summary text with stats + waveform strip. |
| `sf.analyze.validate(sound)` | Problems: NaN/Inf, empty, too short/long, silent, clipping, DC offset, abrupt edges. Fix until `[]`. |
| `sf.analyze.stats(sound)` | duration, peak(+dBFS), rms, dc_offset, zero_crossings_per_sec, spectral_centroid_hz, clipped_samples... |
| `sf.analyze.ascii_spectrogram(sound, frames, bands)` | Low frequencies at the bottom; `@` = loud. |
| `sf.analyze.dominant_freq(sound)` / `spectral_centroid(sound)` | Hz estimates (Hann-windowed). |
| `sf.analyze.waveform(sound, points)` / `ascii_waveform` | 0..1 peak envelope. |
| `sf.analyze.save_spectrogram_png(sound, path)` | Waveform + spectrogram PNG (Pillow). |

## 6. Export and playback

| Call | Description |
|---|---|
| `sf.export(sound, path)` | By extension: `.wav` (16-bit PCM), `.json` (manifest), `.raw`/`.f32` (float32), `.mp3` `.ogg` `.flac` `.m4a` `.aac` `.opus` (ffmpeg). |
| `sf.write_wav(sound, path, sr=None, bits=16)` / `sf.read_wav(path)` | WAV round-trip (8/16/32-bit PCM + float). |
| `sf.to_data_uri(sound, fmt='wav')` | `data:audio/...;base64,...`. |
| `soundforge.export.ffmpeg_available()` | Whether compressed formats work. |
| `b.play()` | Speaker playback (winsound/afplay/aplay/paplay/ffplay). |

## 7. Tools - integrating SoundForge into hosts

| Call | Description |
|---|---|
| `soundforge serve` / `python -m soundforge.tools.mcp_server` | stdio MCP server. Tools: `list_presets`, `make_sound`, `run_python` (sandboxed subprocess), `inspect_sound`, `read_docs` (`llms.txt`/`spec`/`presets`/`example:<name>`), `list_examples`. Output files land in `./out` (`SOUNDFORGE_OUT` overrides). |
| `from soundforge.tools.sandbox import SoundForgeSandbox` | `run(code)` -> `{ok, stdout, error, files, audio, workdir}`; pass `outdir="..."` to copy `out/` artifacts into your project. |
| CLI | `soundforge presets [query] [--json]`, `render [preset] [out] [--pitch --speed --seed --all --json]`, `run script.py`, `describe x.wav [--spectrogram]`, `serve`, `--version`. |
