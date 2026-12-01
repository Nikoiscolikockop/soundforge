"""One-liner: preset sound effects with variations."""

import os

import soundforge as sf

os.makedirs('out', exist_ok=True)

# Every preset is a finished sound effect - browse them with sf.list_presets()
laser = sf.preset('laser', pitch=1.3)          # higher pitch
coin = sf.preset('coin')
boom = sf.preset('explosion', seed=7)          # seeded variation
ui = sf.preset('confirm').pingpong_delay(0.09, 0.3, 0.25)

for s in (laser, coin, boom, ui):
    print(sf.analyze.describe(s))
    print('validate:', sf.analyze.validate(s))
    s.export('out/%s.wav' % s.name)

print('\n60+ more presets:')
for name, desc, _tags in sf.list_presets()[:8]:
    print('  %-14s %s' % (name, desc))
