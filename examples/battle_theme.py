"""Design a chiptune battle theme with the track builder and bitcrush for extra grit."""

import os

import soundforge as sf

os.makedirs('out', exist_ok=True)

t = sf.new_track(bpm=160, key='D', scale='harmonic_minor')

# driving drums: kick-hat-kick-hat-snare with a crash intro
t.drums('c...............K.h.K.h.S.h.K.hhK.h.K.h.S.hhhhhhhhhhhhhhhh', )
t.drums('........S.......', gain=0.7)
t.fill(style='snare')

# galloping saw bass in octaves
t.bass('D2 D2 D3 D2 D2 D3 D2 D3 D2 D2 D3 D2 C2 C2 C3 C2 '
       'A#1 A#1 A#2 A#1 C2 C2 C3 C2 D2 D2 D3 D2 D2 D3 A1 A1', gain=0.8)

# stabs + melody
t.stabs('....C...C...C...C.......C...C...', octave=3, gain=0.35)
t.melody('D5 . F5 . A5:2 . . . G#5 A5 . D5 . . . . '
         'F5 . E5 . D5:2 . . . C5 D5 . A4 . . . .', shape='square', gain=0.4, vibrato=0.4)

print(t.describe())
print('validate:', t.validate())

t.bitcrush(bits=8, rate=22050)      # console grit
t.normalize(0.85).fade(0.003, 0.02)
t.loop(2).export('out/battle_theme.wav')
print('wrote out/battle_theme.wav (%.1f s, %.0f bpm)' % (t.duration, t.bpm))
