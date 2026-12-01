"""Compose an instrumental loop: drums, bassline, chords, arps and a lead."""

import os

import soundforge as sf

os.makedirs('out', exist_ok=True)

# 140 BPM, A minor - the TrackBuilder is the band
t = sf.new_track(bpm=140, key='A', scale='minor')

t.drums('K.h.S.h.K.h.S.hh', bars=2)                    # backbeat
t.drums('....C.......C...', bars=2, gain=0.5)          # clap double
t.fill()                                               # tom fill at the end of the last bar

t.bass('A1:3 . A1:2 C2:3 . E2:2 A1:3 . A1:2 G1:3 . A1:2', style='saw')
t.chords('i VI III VII', style='pad', bars_per_chord=0.5, octave=3, gain=0.4)
t.arp('i VI III VII', rate=2, octave=4, style='triangle', gain=0.3, updown=True)
t.melody('A4 . C5 . E5:2 . D5 C5 . A4 . G4 A4 C5:2 . . .', vibrato=0.6, gain=0.45)

print(t.describe())
print(t.spectrogram(32, 12))
problems = t.validate()
print('validate:', problems)

t.normalize(0.85).fade(0.004, 0.02)
assert t.validate() == []

t.loop(2).export('out/track_loop.wav')       # snapped to whole bars, x2 for DJ-style looping
t.export('out/track.wav')
print('wrote out/track_loop.wav (%.1f s)' % t.duration)

# Music-theory helpers you can use anywhere:
print(sf.scale_notes('A', 'minor', 3, 7))
print(sf.progression_chords('i VI III VII', 'A', 'minor'))
