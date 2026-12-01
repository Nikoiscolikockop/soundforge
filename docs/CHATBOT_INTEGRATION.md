# Chatbot Integration

How any chatbot website adds SoundForge as a plugin so its AI can generate real audio: sound effects, SFX packs, instrumental loops and beats - all from Python the model writes, all synthesised locally (no models, no API keys).

The architecture in one sentence: the chatbot LLM writes Python that calls the SoundForge API, your backend runs that Python in a short-lived sandbox, and every file the code writes to `out/` is shown to the user (with a playable audio player).

## 1. Install SoundForge in your backend

```bash
pip install git+https://github.com/Nikoiscolikockop/soundforge.git
```

Optional: `pip install pillow` in the sandbox enables PNG spectrograms; `ffmpeg` on PATH enables MP3/OGG/FLAC export. Neither is required.

## 2. System-prompt snippet (paste into your chatbot)

```text
You can create sound effects and music with the Python library "soundforge"
(preinstalled in the sandbox).
Rules:
1. Start from presets or tracks:
   import soundforge as sf
   s = sf.preset('laser', pitch=1.2, seed=3)          # 77 preset SFX; sf.list_presets() lists them
   t = sf.new_track(bpm=140, key='A', scale='minor')  # instrumentals/beats
2. Customise by chaining: s.reverb(0.6, 0.4, 0.25).normalize(0.9).fade(0.003, 0.02)
   Layer tracks: t.drums('K.h.S.h.', bars=2), t.bass('A1:3 . A1:2'), t.chords('i VI III VII'),
   t.arp(...), t.melody(...), t.fill(), t.loop(2).
3. ALWAYS self-check before delivering: print(sf.analyze.describe(s)) and
   print(sf.analyze.validate(s)) - fix every problem until validate returns [].
   Validation catches silence, clipping, DC offset and abrupt edges.
4. Verify by reading text: print(b.spectrogram()) (low frequencies at the bottom)
   and print(b.waveform()) are your ears.
5. Write ALL output files to the relative folder out/ (create it with
   os.makedirs('out', exist_ok=True)). Export with b.export('out/sfx.wav') -
   the extension picks .wav/.json/.raw/.mp3/.ogg/.flac (mp3/ogg/flac need ffmpeg).
6. Seeds make randomised presets reproducible (seed=42); change the seed for
   variations, pitch/speed for takes.
7. Copy the closest example from examples/ (quickstart, custom_effect, game_loop,
   battle_theme) instead of inventing code.
8. The user hears every file you wrote to out/ - always export at least one WAV.
```

## 3. Execution sandbox pattern

Run each generated script in a **fresh subprocess** with a timeout, capture stdout and the traceback, and collect everything under `out/`. SoundForge ships the complete runner:

```python
from soundforge.tools.sandbox import SoundForgeSandbox

sandbox = SoundForgeSandbox(timeout=60, outdir="./user_files")  # outdir copies artifacts
result = sandbox.run('''
import soundforge as sf

b = sf.new_sound().preset("coin").normalize(0.9)
print(b.describe())
print("validate:", b.validate())
b.export("out/coin.wav")
''')
print(result["ok"], result["stdout"], result["files"])
print(result["audio"])   # data URIs you can drop straight into an <audio> tag
```

The sandbox normalises errors (so the model can read the traceback and self-repair), handles timeouts, and returns `audio` data URIs for every produced file so chat UIs can play them inline without a file server.

## 4. MCP server alternative

If your host speaks MCP, skip the sandbox plumbing:

```bash
pip install soundforge && soundforge serve
```

Tools: `list_presets`, `make_sound`, `run_python`, `inspect_sound`, `read_docs`, `list_examples`. See `mcp.json` for a ready-made client config.

## 5. Export cheat sheet

| Goal | Code |
|---|---|
| Sound effect | `sf.preset('explosion', seed=3).export('out/boom.wav')` |
| Pitched variation | `sf.preset('coin', pitch=1.5)` |
| Custom effect | `sf.new_sound().sweep(200, 1800, 0.4, 'saw').lowpass(f).perc(...)` |
| Drum loop | `sf.new_track(120).drums('K.h.S.h.'*4).loop(2)` |
| Full instrumental | `game_loop.py` example |
| Melody only | `sf.new_sound().melody('C4 E4 G4 C5:2', 0.25)` |
| Manifest for UIs | `b.export('out/sfx.json')` (stats + waveform) |
| Inline in chat | `b.to_data_uri()` -> `<audio src=...>` |
