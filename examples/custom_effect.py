"""Build a custom sound effect from scratch with the self-check loop."""

import os

import soundforge as sf

os.makedirs('out', exist_ok=True)

# Whoosh-into-impact "power strike": noise swoosh layered on a falling saw
b = sf.new_sound()

# layer 1: the swing - white noise through a rising band-pass
b.noise(0.35, 'white', seed=3)
b.bandpass(lambda t: 400 * (12.0 ** min(1.0, t / 0.35)), 1.4)   # 400 Hz -> ~5 kHz sweep
b.ar(attack=0.15, release=0.12)

# layer 2: the hit - pitched-down square with a percussive decay
b.sweep(320, 70, 0.35, 'square', layer=True)
b.perc(punch=0.004, tau=0.11)

# polish
b.distort(2.0, mix=0.25)
b.reverb(room=0.6, damping=0.4, mix=0.25)

print(b.describe())
print(b.spectrogram())            # read the spectrum as text
problems = b.validate()
print('validate:', problems)
if problems:
    raise SystemExit('fix the problems above before exporting')

b.normalize(0.9).fade(0.003, 0.02)
b.export('out/power_strike.wav')
b.export('out/power_strike.json')          # manifest: stats + waveform for host apps
b.export_spectrogram('out/power_strike.png')   # needs Pillow
print('wrote out/power_strike.(wav|json|png)')
