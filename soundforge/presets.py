"""Preset sound effects - 50+ ready-made recipes built from the primitives.

Each recipe is a few lines of real SoundForge code, so a preset doubles as a template:
``preset('laser')`` gives you the sound and the recipe source shows how it is made.
Every recipe accepts ``pitch`` (Hz multiplier) and most are deterministic given ``seed``.
"""

from __future__ import annotations

import difflib
import math
import random

from . import env, fx, music, osc
from .track import new_track as _track
from .core import DEFAULT_SR, Sound, n_samples

PRESETS = {}
TWO_PI = 2.0 * math.pi


def _reg(name, description, tags=""):
    """Register a recipe. ``description`` is what AIs read when choosing a preset."""
    def deco(fn):
        PRESETS[name] = {"name": name, "func": fn, "description": description, "tags": tags.split()}
        return fn
    return deco


def _seed(rng):
    return rng.randrange(1 << 30)


def _decay(s, tau, punch=0.002):
    """Percussive envelope on a Sound."""
    return s.env(env.perc(len(s), punch, tau, s.sr))


def _tone(shape, f, dur, sr, tau=None):
    """One short note: percussive when ``tau`` is given, otherwise a soft ADSR."""
    s = osc.wave(shape, f, dur, sr)
    if tau is not None:
        return _decay(s, tau, 0.001)
    return s.env(env.adsr(len(s), 0.004, 0.03, 0.7, min(0.05, dur * 0.4), sr))


def _fall(start, end, rate):
    """Cutoff curve: starts at ``start`` Hz and decays towards ``end`` Hz."""
    return lambda t: end + (start - end) * math.exp(-rate * t)


def _rise(start, end, dur):
    """Cutoff curve: exponential sweep from ``start`` to ``end`` Hz over ``dur`` seconds."""
    return lambda t: start * (end / start) ** min(1.0, t / dur)


def _tuned(mel, pitch):
    """Retune a melody-based sound (higher pitch also plays slightly faster)."""
    return mel.speed(pitch) if pitch != 1.0 else mel


# ------------------------------------------------------------------ weapons
@_reg("laser", "Sci-fi laser shot: fast falling saw sweep with a little crunch.", "weapon sci-fi shoot")
def _laser(sr, rng, pitch=1.0, **_):
    s = osc.sweep(1800 * pitch, 280 * pitch, 0.22, "saw", sr)
    return fx.distort(_decay(s, 0.07, 0.001), 2.5, 0.3)


@_reg("zap", "Electric zap: noisy square drop with ring modulation.", "weapon electric shock")
def _zap(sr, rng, pitch=1.0, **_):
    s = osc.sweep(900 * pitch, 180 * pitch, 0.16, "square", sr)
    s = s.mix(osc.noise(0.16, "white", sr, _seed(rng)).highpass(1500).gain(0.3))
    return fx.ring_mod(_decay(s, 0.05, 0.001), 90.0)


@_reg("explosion", "Big explosion: distorted brown noise, sub boom and tail reverb.", "explosion bomb boom blast")
def _explosion(sr, rng, pitch=1.0, **_):
    n = osc.noise(1.6, "brown", sr, _seed(rng))
    n = fx.distort(n, 4.0, 0.6).lowpass(_fall(2500, 120, 2.2)).highpass(25)
    n = _decay(n, 0.45, 0.005)
    n = n.mix(_decay(osc.sweep(120 * pitch, 35 * pitch, 1.2, "sine", sr), 0.35).gain(0.8))
    return fx.reverb(n, 0.8, 0.6, 0.25)


@_reg("boom", "Deep boom with a long tail.", "explosion impact bass")
def _boom(sr, rng, pitch=1.0, **_):
    tone = _decay(osc.sweep(140 * pitch, 38 * pitch, 0.9, "sine", sr), 0.25)
    body = _decay(osc.noise(0.5, "brown", sr, _seed(rng)).lowpass(200), 0.2).gain(0.6)
    return fx.reverb(tone.mix(body), 0.6, 0.5, 0.3)


@_reg("impact", "Heavy impact: thud plus metallic ring.", "impact hit metal crash")
def _impact(sr, rng, pitch=1.0, **_):
    a = _decay(osc.noise(0.18, "white", sr, _seed(rng)).lowpass(1500), 0.05)
    b = _decay(osc.sweep(220 * pitch, 55 * pitch, 0.25, "sine", sr), 0.1)
    ring = _decay(osc.fm(880 * pitch, 2.76, 4.0, 0.4, sr), 0.12).gain(0.25)
    return a.mix(b).mix(ring)


@_reg("hit", "Short arcade hit.", "hit punch fight damage")
def _hit(sr, rng, pitch=1.0, **_):
    tone = _decay(osc.sweep(320 * pitch, 110 * pitch, 0.09, "square", sr), 0.04, 0.001)
    noise = _decay(osc.noise(0.07, "white", sr, _seed(rng)).bandpass(2000, 1.0), 0.02, 0.001)
    return tone.mix(noise.gain(0.5))


@_reg("punch", "Body punch: low thump with a noise slap.", "hit punch fight")
def _punch(sr, rng, pitch=1.0, **_):
    a = _decay(osc.noise(0.14, "white", sr, _seed(rng)).lowpass(400 * pitch), 0.04, 0.001)
    b = _decay(osc.sweep(150 * pitch, 55 * pitch, 0.15, "sine", sr), 0.07)
    return a.mix(b.gain(0.7))


@_reg("hit_metal", "Metallic clang (FM).", "hit metal clang")
def _hit_metal(sr, rng, pitch=1.0, **_):
    ring = _decay(osc.fm(400 * pitch, 3.5, 6.0, 0.5, sr), 0.15)
    slap = _decay(osc.noise(0.05, "white", sr, _seed(rng)).highpass(2000), 0.015, 0.001)
    return ring.mix(slap.gain(0.5))


@_reg("gun", "Gunshot: crack, body and tail.", "weapon gun shoot")
def _gun(sr, rng, pitch=1.0, **_):
    crack = _decay(osc.noise(0.25, "white", sr, _seed(rng)).lowpass(_fall(9000 * pitch, 300, 25.0)), 0.07, 0.001)
    body = _decay(osc.sweep(150 * pitch, 50 * pitch, 0.3, "sine", sr), 0.08)
    return fx.distort(crack.mix(body), 3.0, 0.3)


@_reg("reload", "Weapon reload: two mechanical clicks.", "weapon reload click")
def _reload(sr, rng, pitch=1.0, **_):
    def click():
        a = _decay(osc.noise(0.03, "white", sr, _seed(rng)).bandpass(2500, 2.0), 0.01, 0.001)
        return a.mix(_decay(osc.square(1800 * pitch, 0.02, sr), 0.006, 0.001).gain(0.4))
    return click().mix(click(), 0.18)


@_reg("sword", "Sword slash: inharmonic ring plus a bright shing.", "weapon sword slash metal")
def _sword(sr, rng, pitch=1.0, **_):
    out = Sound([], sr)
    for f, tau in ((523, 0.3), (1244, 0.2), (2110, 0.15), (2793, 0.12), (3140, 0.1)):
        out = out.mix(_decay(osc.sine(f * pitch, 0.35, sr), tau).gain(0.22))
    shing = _decay(osc.noise(0.1, "white", sr, _seed(rng)).highpass(3000), 0.04, 0.001)
    return out.mix(shing.gain(0.5))


# ------------------------------------------------------------------- player
@_reg("jump", "Platformer jump: rising square blip.", "jump player platformer")
def _jump(sr, rng, pitch=1.0, **_):
    s = osc.sweep(240 * pitch, 720 * pitch, 0.17, "square", sr)
    return s.env(env.adsr(len(s), 0.005, 0.05, 0.7, 0.06, sr)).lowpass(4000)


@_reg("hurt", "Player hurt: buzzing drop.", "hurt damage player")
def _hurt(sr, rng, pitch=1.0, **_):
    s = osc.sweep(600 * pitch, 220 * pitch, 0.18, "square", sr)
    s = s.env(env.tremolo(len(s), 28.0, 0.6, sr, "square"))
    return s.env(env.adsr(len(s), 0.002, 0.05, 0.8, 0.05, sr))


@_reg("death", "Player death: long falling wobble.", "death player game-over")
def _death(sr, rng, pitch=1.0, **_):
    s = osc.sweep(900 * pitch, 90 * pitch, 0.7, "saw", sr)
    s = s.env(env.tremolo(len(s), 12.0, 0.5, sr))
    return s.env(env.adsr(len(s), 0.005, 0.1, 0.8, 0.15, sr)).lowpass(2500)


@_reg("coin", "Classic coin pickup: two bright square notes.", "coin pickup money")
def _coin(sr, rng, pitch=1.0, **_):
    return _tone("square", 987.77 * pitch, 0.085, sr).concat(
        _tone("square", 1318.51 * pitch, 0.32, sr, tau=0.12))


@_reg("pickup", "Item pickup: quick rising arpeggio.", "pickup item collect")
def _pickup(sr, rng, pitch=1.0, **_):
    return _tuned(music.arpeggio("C5 E5 G5", 0.055, "sine", sr, release=0.06), pitch)


@_reg("powerup", "Power-up: fast ascending steps.", "powerup upgrade collect")
def _powerup(sr, rng, pitch=1.0, **_):
    out = Sound([], sr)
    for k in range(10):
        out = out.concat(_tone("square", 220 * pitch * 2.0 ** (k / 6.0), 0.06, sr))
    return out.lowpass(3500)


@_reg("powerdown", "Power-down: descending steps then a drop.", "powerdown disable shutdown")
def _powerdown(sr, rng, pitch=1.0, **_):
    out = Sound([], sr)
    for k in range(10):
        out = out.concat(_tone("square", 1320 * pitch * 2.0 ** (-k / 6.0), 0.06, sr))
    return out.lowpass(3500).concat(_decay(osc.sweep(400 * pitch, 60 * pitch, 0.3, "saw", sr), 0.15))


@_reg("levelup", "Level-up jingle.", "levelup upgrade success")
def _levelup(sr, rng, pitch=1.0, **_):
    return _tuned(music.melody("C5 E5 G5 C6:1.5 E5 G5 C6:2.5", 0.07, "square", sr,
                               attack=0.003, release=0.05), pitch)


@_reg("level_complete", "Victory fanfare with reverb.", "win victory fanfare success")
def _level_complete(sr, rng, pitch=1.0, **_):
    fan = music.melody("G4 C5 E5 G5:1.5 E5 G5:2.5", 0.11, "square", sr, attack=0.004, release=0.08)
    harm = music.melody("C4 E4 G4 C5:1.5 G4 C5:2.5", 0.11, "triangle", sr, attack=0.004, release=0.08).gain(0.5)
    return fx.reverb(_tuned(fan.mix(harm), pitch), 0.7, 0.5, 0.2)


@_reg("success", "Positive confirmation chime (triangle arpeggio).", "success confirm correct win")
def _success(sr, rng, pitch=1.0, **_):
    return _tuned(music.melody("C5 E5 G5 C6:2", 0.09, "triangle", sr, attack=0.003, release=0.08), pitch)


@_reg("fail", "Failure: sad falling buzz.", "fail wrong lose error")
def _fail(sr, rng, pitch=1.0, **_):
    return _decay(osc.sweep(320 * pitch, 95 * pitch, 0.55, "saw", sr), 0.3).lowpass(1200)


@_reg("heal", "Healing sparkle with shimmer.", "heal magic spell health")
def _heal(sr, rng, pitch=1.0, **_):
    arp = music.arpeggio("C5 E5 G5 B5 D6:2", 0.08, "triangle", sr, release=0.12)
    shimmer = _decay(osc.sine(2093 * pitch, 0.5, sr), 0.25).gain(0.12)
    return fx.chorus(_tuned(arp, pitch).mix(shimmer), 1.2, 0.004, 0.4)


@_reg("teleport", "Teleport: rising and falling tones with reverb.", "teleport magic warp spell")
def _teleport(sr, rng, pitch=1.0, **_):
    n = n_samples(0.5, sr)
    shape = env.adsr(n, 0.05, 0.1, 0.8, 0.25, sr)
    up = osc.sweep(300 * pitch, 2400 * pitch, 0.5, "sine", sr).env(shape)
    down = osc.sweep(2400 * pitch, 300 * pitch, 0.5, "triangle", sr).env(shape).gain(0.4)
    return fx.reverb(fx.chorus(up.mix(down), 0.6, 0.005, 0.5), 0.8, 0.5, 0.35)


@_reg("cash", "Cash register: coin plus paper rustle.", "money coin buy cash")
def _cash(sr, rng, pitch=1.0, **_):
    paper = _decay(osc.noise(0.25, "white", sr, _seed(rng)).highpass(2000), 0.09, 0.01).gain(0.25)
    return _coin(sr, rng, pitch).mix(paper, 0.05)


# ------------------------------------------------------------------------ UI
@_reg("blip", "Tiny UI blip.", "ui blip tick")
def _blip(sr, rng, pitch=1.0, **_):
    return _tone("sine", 1100 * pitch, 0.045, sr)


@_reg("select", "Menu select tick.", "ui select menu")
def _select(sr, rng, pitch=1.0, **_):
    return _tone("square", 660 * pitch, 0.06, sr).lowpass(3000)


@_reg("confirm", "Menu confirm: two rising notes.", "ui confirm ok accept")
def _confirm(sr, rng, pitch=1.0, **_):
    return _tone("square", 660 * pitch, 0.07, sr).concat(_tone("square", 990 * pitch, 0.11, sr)).lowpass(3000)


@_reg("back", "Menu back/cancel: two falling notes.", "ui back cancel")
def _back(sr, rng, pitch=1.0, **_):
    return _tone("square", 440 * pitch, 0.07, sr).concat(_tone("square", 330 * pitch, 0.11, sr)).lowpass(3000)


@_reg("error", "Error buzz: two low pulses.", "error ui deny warning")
def _error(sr, rng, pitch=1.0, **_):
    pulse = _tone("square", 220 * pitch, 0.09, sr, tau=0.06).lowpass(1500)
    return pulse.mix(pulse, 0.15)


@_reg("click", "Mouse/UI click.", "ui click mouse")
def _click(sr, rng, pitch=1.0, **_):
    a = _decay(osc.noise(0.018, "white", sr, _seed(rng)).bandpass(2200 * pitch, 1.5), 0.008, 0.001)
    return a.mix(_decay(osc.sine(1200 * pitch, 0.015, sr), 0.006, 0.001).gain(0.6))


@_reg("notification", "Two-tone notification ding.", "notification message alert")
def _notification(sr, rng, pitch=1.0, **_):
    return _tone("sine", 880 * pitch, 0.09, sr).concat(_tone("sine", 1174.66 * pitch, 0.25, sr, tau=0.14))


@_reg("beep", "Simple beep.", "beep tone")
def _beep(sr, rng, pitch=1.0, **_):
    return _tone("sine", 880 * pitch, 0.15, sr)


@_reg("menu_open", "Menu opening: quick rising whoosh.", "ui menu open")
def _menu_open(sr, rng, pitch=1.0, **_):
    n = osc.noise(0.25, "white", sr, _seed(rng))
    n = fx.bandpass(n, lambda t: 500 * pitch * (4.0 ** min(1.0, t / 0.25)), 1.2)
    return n.env(env.ar(len(n), 0.12, 0.1, sr))


@_reg("menu_close", "Menu closing: quick falling whoosh.", "ui menu close")
def _menu_close(sr, rng, pitch=1.0, **_):
    return _menu_open(sr, rng, pitch).reverse()


# -------------------------------------------------------------------- alarms
@_reg("alarm", "Pulsing alarm (6 Hz square gate).", "alarm warning alert")
def _alarm(sr, rng, pitch=1.0, **_):
    s = osc.square(880 * pitch, 1.3, sr)
    return s.env(env.gate(len(s), 6.0, 0.5, sr)).env(env.adsr(len(s), 0.01, 0.05, 1.0, 0.05, sr)).lowpass(4000)


@_reg("siren", "Rising and falling siren.", "siren alarm police")
def _siren(sr, rng, pitch=1.0, **_):
    s = osc.wave("sine", lambda t: 900 * pitch + 500 * pitch * math.sin(TWO_PI * 0.5 * t), 2.2, sr)
    return s.env(env.adsr(len(s), 0.05, 0.1, 1.0, 0.2, sr))


@_reg("heartbeat", "Single heartbeat: two low thumps.", "heartbeat pulse health")
def _heartbeat(sr, rng, pitch=1.0, **_):
    def thump(g):
        return _decay(osc.sine(70 * pitch, 0.18, sr), 0.06).lowpass(120 * pitch).gain(g)
    return thump(1.0).mix(thump(0.7), 0.25)


# -------------------------------------------------------------------- motion
@_reg("whoosh", "Air whoosh: band-passed noise sweeping up.", "whoosh swipe wind fast")
def _whoosh(sr, rng, pitch=1.0, **_):
    n = osc.noise(0.5, "white", sr, _seed(rng))
    n = fx.bandpass(n, _rise(300 * pitch, 3200 * pitch, 0.5), 1.2)
    return n.env(env.ar(len(n), 0.2, 0.25, sr))


@_reg("swoosh", "Fast air swoosh (shorter, brighter).", "swoosh swipe dash")
def _swoosh(sr, rng, pitch=1.0, **_):
    n = osc.noise(0.28, "white", sr, _seed(rng))
    return fx.bandpass(n, _rise(600 * pitch, 6000 * pitch, 0.28), 1.5).env(env.ar(len(n), 0.1, 0.15, sr))


@_reg("pop", "Bubble pop.", "pop bubble")
def _pop(sr, rng, pitch=1.0, **_):
    return _decay(osc.sweep(700 * pitch, 160 * pitch, 0.07, "sine", sr), 0.03)


@_reg("bubble", "Blub: rising sine blip.", "bubble water")
def _bubble(sr, rng, pitch=1.0, **_):
    return _decay(osc.sweep(250 * pitch, 800 * pitch, 0.1, "sine", sr), 0.04)


@_reg("boing", "Spring boing with pitch wobble.", "boing spring bounce")
def _boing(sr, rng, pitch=1.0, **_):
    wobble = lambda t: 1.0 + 0.35 * math.sin(TWO_PI * 16.0 * t)
    low = _decay(osc.wave("sine", lambda t: 320 * pitch * wobble(t), 0.55, sr), 0.16)
    high = _decay(osc.wave("triangle", lambda t: 640 * pitch * wobble(t), 0.55, sr), 0.1).gain(0.3)
    return low.mix(high)


@_reg("spring", "Spring twang (higher, faster boing).", "spring twang bounce")
def _spring(sr, rng, pitch=1.0, **_):
    return _decay(osc.wave("sine", lambda t: 500 * pitch * (1.0 + 0.3 * math.sin(TWO_PI * 22.0 * t)), 0.45, sr), 0.12)


@_reg("glitch", "Random digital glitch bursts.", "glitch digital error retro")
def _glitch(sr, rng, pitch=1.0, **_):
    out = Sound([], sr)
    for _i in range(14):
        shape = rng.choice(("square", "saw", "sine", "triangle"))
        out = out.concat(_tone(shape, rng.uniform(120, 4000) * pitch, rng.uniform(0.015, 0.06), sr, tau=0.02))
        out = out.concat(osc.silence(rng.uniform(0.0, 0.03), sr))
    return fx.bitcrush(out, 4, 3000)


# --------------------------------------------------------------------- world
@_reg("door", "Door creak followed by a thud.", "door creak open close")
def _door(sr, rng, pitch=1.0, **_):
    creak = osc.sweep(110 * pitch, 85 * pitch, 0.55, "saw", sr).lowpass(500).env(
        env.tremolo(n_samples(0.55, sr), 9.0, 0.35, sr)).env(
        env.adsr(n_samples(0.55, sr), 0.1, 0.1, 0.8, 0.15, sr))
    thud = _decay(osc.sweep(90 * pitch, 45 * pitch, 0.2, "sine", sr), 0.08).mix(
        _decay(osc.noise(0.1, "white", sr, _seed(rng)).lowpass(300), 0.03).gain(0.5))
    return creak.mix(thud, 0.5)


@_reg("footstep", "Single footstep on gravel.", "footstep step walk")
def _footstep(sr, rng, pitch=1.0, **_):
    a = _decay(osc.noise(0.14, "white", sr, _seed(rng)).lowpass(600 * pitch), 0.035, 0.002)
    return a.mix(_decay(osc.sweep(110 * pitch, 60 * pitch, 0.08, "sine", sr), 0.03).gain(0.5))


@_reg("glass", "Glass shattering: bright noise plus random pings.", "glass break shatter")
def _glass(sr, rng, pitch=1.0, **_):
    out = _decay(osc.noise(0.35, "white", sr, _seed(rng)).highpass(3500), 0.08, 0.001)
    for _i in range(8):
        f = rng.uniform(2500, 7000) * pitch
        out = out.mix(_decay(osc.sine(f, 0.3, sr), 0.06).gain(0.15), rng.uniform(0.0, 0.15))
    return out


@_reg("splash", "Water splash with bubbles.", "splash water")
def _splash(sr, rng, pitch=1.0, **_):
    n = osc.noise(0.7, "white", sr, _seed(rng))
    cutoff = lambda t: 1500 * pitch * (500 * pitch / (1500 * pitch)) ** min(1.0, t / 0.6)
    out = fx.bandpass(n, cutoff, 0.8).env(env.ar(len(n), 0.01, 0.5, sr))
    for _i in range(8):
        out = out.mix(_bubble(sr, rng, pitch * rng.uniform(0.8, 1.5)).gain(0.3), rng.uniform(0.05, 0.5))
    return out


@_reg("drip", "Water drop.", "water drip drop")
def _drip(sr, rng, pitch=1.0, **_):
    return _decay(osc.sweep(1200 * pitch, 500 * pitch, 0.09, "sine", sr), 0.03).mix(
        _decay(osc.sweep(900 * pitch, 400 * pitch, 0.07, "sine", sr), 0.025).gain(0.6), 0.03)


@_reg("wind", "Looping wind bed (3 s).", "wind ambient nature loop")
def _wind(sr, rng, pitch=1.0, **_):
    n = osc.noise(3.0, "pink", sr, _seed(rng))
    gust = lambda t: (450 + 300 * math.sin(TWO_PI * 0.27 * t) + 150 * math.sin(TWO_PI * 0.71 * t)) * pitch
    n = fx.lowpass(n, gust).highpass(60).env(env.tremolo(len(n), 0.4, 0.4, sr))
    return n.env(env.adsr(len(n), 0.5, 0.3, 0.9, 0.8, sr))


@_reg("rain", "Looping rain bed (4 s) with droplets.", "rain ambient nature loop")
def _rain(sr, rng, pitch=1.0, **_):
    n = osc.noise(4.0, "white", sr, _seed(rng)).highpass(1800 * pitch).lowpass(9000).gain(0.45)
    n = n.env(env.adsr(len(n), 0.2, 0.2, 1.0, 0.8, sr))
    for _i in range(70):
        drop = _decay(osc.sine(rng.uniform(2500, 6500) * pitch, 0.015, sr), 0.004, 0.001).gain(0.15)
        n = n.mix(drop, rng.uniform(0.0, 3.9))
    return n


@_reg("thunder", "Crack followed by a long rumble.", "thunder storm rumble")
def _thunder(sr, rng, pitch=1.0, **_):
    crack = _decay(osc.noise(0.12, "white", sr, _seed(rng)).highpass(1000 * pitch), 0.04, 0.001).gain(0.6)
    rumble = osc.noise(3.2, "brown", sr, _seed(rng)).lowpass(180 * pitch)
    rumble = fx.distort(rumble, 2.0, 0.4).highpass(25).env(env.adsr(len(rumble), 0.05, 0.3, 0.8, 1.5, sr))
    return fx.reverb(crack.mix(rumble), 0.9, 0.7, 0.35)


@_reg("fire", "Crackling fire bed (2 s).", "fire ambient crackle loop")
def _fire(sr, rng, pitch=1.0, **_):
    base = osc.noise(2.0, "brown", sr, _seed(rng)).bandpass(400 * pitch, 0.5)
    crackle = Sound([0.0] * len(base), sr)
    for i in range(len(base)):
        if rng.random() < 0.0009:
            crackle.samples[i] = rng.uniform(0.4, 1.0)
    crackle = fx.lowpass(crackle, 5000)
    return base.mix(crackle).env(env.adsr(len(base), 0.3, 0.2, 1.0, 0.5, sr))


@_reg("wave", "Ocean wave swelling in and out (4 s).", "ocean wave water ambient")
def _wave(sr, rng, pitch=1.0, **_):
    n = osc.noise(4.0, "brown", sr, _seed(rng)).lowpass(600 * pitch)
    return n.env(env.ar(len(n), 1.6, 1.8, sr, curve=1.5))


# ------------------------------------------------------------------ machines
@_reg("engine", "Running engine bed (2.2 s).", "engine car motor vehicle loop")
def _engine(sr, rng, pitch=1.0, **_):
    rumble = lambda t: (55 + 4 * math.sin(TWO_PI * 7.0 * t)) * pitch
    tone = osc.wave("saw", rumble, 2.2, sr).lowpass(400).mix(osc.pulse(110 * pitch, 2.2, sr, 0.3).gain(0.3).lowpass(400))
    noise = osc.noise(2.2, "brown", sr, _seed(rng)).lowpass(150).gain(0.5)
    return tone.mix(noise).highpass(30).env(env.adsr(n_samples(2.2, sr), 0.3, 0.2, 1.0, 0.4, sr))


@_reg("motor", "Whirring electric motor (1.6 s).", "motor machine electric loop")
def _motor(sr, rng, pitch=1.0, **_):
    s = fx.chorus(osc.pulse(95 * pitch, 1.6, sr, 0.3).lowpass(900).highpass(40), 6.0, 0.002, 0.5)
    return s.env(env.adsr(len(s), 0.1, 0.1, 1.0, 0.3, sr))


@_reg("spaceship", "Deep spaceship pass-by (2 s).", "spaceship sci-fi engine")
def _spaceship(sr, rng, pitch=1.0, **_):
    air = fx.lowpass(osc.noise(2.0, "brown", sr, _seed(rng)), _rise(200 * pitch, 1400 * pitch, 2.0))
    hum = osc.sweep(48 * pitch, 62 * pitch, 2.0, "saw", sr).lowpass(300)
    out = air.mix(hum.gain(0.5)).highpass(30).env(env.adsr(n_samples(2.0, sr), 0.6, 0.2, 0.9, 0.6, sr))
    return fx.reverb(out, 0.8, 0.5, 0.35)


@_reg("ufo", "Wobbling UFO hum (2 s).", "ufo alien sci-fi")
def _ufo(sr, rng, pitch=1.0, **_):
    tone = lambda t: (500 + 250 * math.sin(TWO_PI * 0.9 * t)) * pitch
    s = osc.wave("sine", tone, 2.0, sr).env(env.tremolo(n_samples(2.0, sr), 14.0, 0.4, sr))
    return s.env(env.adsr(len(s), 0.2, 0.1, 1.0, 0.3, sr))


@_reg("horn", "Car horn.", "horn car honk")
def _horn(sr, rng, pitch=1.0, **_):
    s = osc.saw(370 * pitch, 0.7, sr).mix(osc.saw(466 * pitch, 0.7, sr)).lowpass(2500)
    return s.env(env.adsr(len(s), 0.02, 0.05, 0.9, 0.15, sr))


# --------------------------------------------------------------------- drums
def _drum_recipe(name):
    def recipe(sr, rng, **_):
        return music.drum(name, sr)
    return recipe


for _name, _desc in (("kick", "Kick drum."), ("snare", "Snare drum."), ("hat", "Closed hi-hat."),
                     ("openhat", "Open hi-hat."), ("clap", "Hand clap."), ("tom", "Tom drum."),
                     ("crash", "Crash cymbal."), ("rim", "Rim shot.")):
    _reg(_name, _desc, "drum percussion music")(_drum_recipe(_name))


# ------------------------------------------------------------------- lookup
def _normalize(name):
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def preset(name, sr=DEFAULT_SR, seed=None, pitch=1.0, speed=1.0, normalize=True, **params):
    """Build a preset sound effect.

    ``name`` is any key of ``list_presets()`` (case-insensitive; spaces/dashes become ``_``).
    ``pitch`` multiplies every frequency (1.2 = about +3 semitones), ``speed`` plays the
    result faster (1.5) or slower (0.5) - like changing the tape speed, it also shifts pitch.
    ``seed`` makes randomised presets (noise, glitches) reproducible; change it for variations.
    By default the result is normalised to peak 0.9 and faded at the edges so it ships cleanly.
    """
    key = _normalize(name)
    if key not in PRESETS:
        close = difflib.get_close_matches(key, PRESETS, n=3, cutoff=0.5)
        raise ValueError("unknown preset %r%s. Call soundforge.list_presets() for the full list."
                         % (name, " - did you mean %s?" % ", ".join(close) if close else ""))
    if pitch <= 0:
        raise ValueError("pitch must be positive")
    if speed <= 0:
        raise ValueError("speed must be positive")
    sound = PRESETS[key]["func"](sr, random.Random(seed), pitch=pitch, **params)
    if speed != 1.0:
        sound = sound.speed(speed)
    if normalize:
        sound = sound.normalize(0.9)
    return sound.fade(0.002, 0.02).rename(key)


def list_presets(query=None):
    """Return ``[name, description, tags]`` for every preset, optionally filtered by a search string."""
    rows = [[p["name"], p["description"], p["tags"]] for p in PRESETS.values()]
    if query:
        q = query.lower()
        rows = [r for r in rows if q in r[0] or q in r[1].lower() or any(q in t for t in r[2])]
    return rows


def preset_names():
    """Sorted list of preset names."""
    return sorted(PRESETS)


def preset_info(name):
    """Dict with ``name``, ``description`` and ``tags`` for one preset."""
    key = _normalize(name)
    if key not in PRESETS:
        raise ValueError("unknown preset %r" % name)
    p = PRESETS[key]
    return {"name": p["name"], "description": p["description"], "tags": list(p["tags"])}


# -------------------------------------------------------- instrumentals/loops
# Every loop recipe builds a TrackBuilder so it doubles as a template. ``pitch`` is applied
# as tape speed (it shifts tempo and pitch together, like an old sampler).

@_reg("drum_loop", "Two-bar drum loop: kick, hats, snare with a clap double.", "loop drums beat percussion")
def _drum_loop(sr, rng, pitch=1.0, **_):
    t = _track(bpm=120, key="A", scale="minor", sr=sr)
    t.drums("K.h.S.h.K.h.S.hh" * 2)
    t.drums("....C.......C..." * 2, gain=0.5)
    return _finish_loop(t, pitch)


@_reg("house_loop", "Four-on-the-floor house loop with offbeat bass and stabs.", "loop house dance beat")
def _house_loop(sr, rng, pitch=1.0, **_):
    t = _track(bpm=124, key="A", scale="minor", sr=sr)
    t.drums("K...K...K...K..." * 2)
    t.drums("..h...h...h...h." * 2)
    t.drums("....C.......C..." * 2, gain=0.6)
    t.bass("A1 . . A1 . . A1 . . A1 . . A1 . G1 . " * 2, style="saw")
    t.chords("i VI", style="stab", octave=4, gain=0.3)
    t.arp("i VI i VII", rate=2, octave=5, style="sine", gain=0.18)
    return fx.reverb(_finish_loop(t, pitch), 0.4, 0.4, 0.15)


@_reg("trap_beat", "Half-time trap beat: sparse 808 bass, snare on 3, hat rolls.", "loop trap hip-hop beat 808")
def _trap_beat(sr, rng, pitch=1.0, **_):
    t = _track(bpm=140, key="F", scale="minor", sr=sr)
    t.drums("K.....K..K......" * 2)
    t.drums("........S......." * 2)
    t.drums("h.h.h.h.h.h.hh.h" + "h.h.h.hhh.h.h.hh")
    t.bass("F1:6 . . . . . . . . Ab1:6 . . . . . . " * 2, style="sub", gain=1.0)
    t.arp("i VI iv VII", rate=2, octave=4, style="square", gain=0.12)
    return _finish_loop(t, pitch)


@_reg("chiptune_loop", "Upbeat 8-bit game loop: square lead, square bass, noise drums.", "loop chiptune 8-bit game retro")
def _chiptune_loop(sr, rng, pitch=1.0, **_):
    t = _track(bpm=150, key="C", scale="major", sr=sr)
    t.drums("K.h.S.h.K.h.S.hh" * 2)
    t.bass("C2 . . C2 . . C2 . G1 . . G1 . . C2 . " * 2, style="square", gain=0.7)
    t.melody("C5 . E5 . G5 . E5 . A5 . G5 . E5 . D5 . E5 . G5 . C6 . G5 . A5 . G5 . E5 . C5 . ",
             shape="square", gain=0.4)
    t.chords("I V vi IV", style="pluck", octave=3, gain=0.22)
    return _finish_loop(t, pitch)


@_reg("synthwave_loop", "80s synthwave: driving 16th bass, pads, updown arp.", "loop synthwave 80s retro synth")
def _synthwave_loop(sr, rng, pitch=1.0, **_):
    t = _track(bpm=100, key="A", scale="minor", sr=sr)
    t.drums("c...............")
    t.drums("K...h...S...h..." * 2)
    t.drums("K...h...S..h.h..")
    t.bass("A1 . A1 . A1 . A1 . A1 . A1 . A1 . A1 . " * 2, style="saw", gain=0.8)
    t.chords("i VI III VII", style="pad", bars_per_chord=0.5, octave=3, gain=0.35)
    t.arp("i VI III VII", rate=1, octave=5, style="saw", gain=0.15, updown=True)
    return fx.reverb(_finish_loop(t, pitch), 0.6, 0.5, 0.25)


@_reg("boss_battle", "Driving boss-fight loop: saw bass ostinato, string stabs, toms.", "loop boss battle game intense")
def _boss_battle(sr, rng, pitch=1.0, **_):
    t = _track(bpm=160, key="D", scale="minor", sr=sr)
    t.drums("K.h.K.h.S.h.K.hh" * 2)
    t.bass("D2 D2 . D2 D2 . D2 D2 D2 D2 . D2 D2 . C2 D2 " * 2, style="saw", gain=0.8)
    t.stabs("....C...C...C...", octave=3, gain=0.3)
    t.chords("i VII VI v", style="strings", bars_per_chord=0.5, gain=0.2)
    return _finish_loop(t, pitch)


@_reg("lofi_beat", "Swung lo-fi hip-hop beat with vinyl crackle and warm bass.", "loop lofi chill hip-hop beat")
def _lofi_beat(sr, rng, pitch=1.0, **_):
    t = _track(bpm=72, key="F", scale="minor", sr=sr)
    t.drums("K...h...S...h..." * 2, swing=0.25)
    t.bass("F1:4 . . . Ab1:4 . . . C2:4 . . . Db2:4 . . . " * 2, style="sub", gain=0.9)
    t.chords("i iv VI v", style="pluck", bars_per_chord=0.5, octave=4, gain=0.3)
    out = fx.vinyl(_finish_loop(t, pitch), 0.15, seed=int(rng.randrange(1 << 30)), crackles=30)
    return out.lowshelf(250.0, 3.0)


@_reg("menu_theme", "Gentle menu/theme loop: pads and a soft triangle arp, no drums.", "loop menu theme calm game")
def _menu_theme(sr, rng, pitch=1.0, **_):
    t = _track(bpm=90, key="C", scale="major", sr=sr)
    t.chords("I V vi IV", style="pad", bars_per_chord=0.5, octave=3, gain=0.4)
    t.arp("I V vi IV", rate=2, octave=5, style="triangle", gain=0.22)
    t.melody("E5 . . G5 . . C6:3 . . . . . B5 . A5 G5 . . . . . . . . E5 . G5 . D5 . C5 . ",
             shape="sine", gain=0.3)
    return fx.reverb(_finish_loop(t, pitch), 0.8, 0.5, 0.3)


@_reg("cinematic_rise", "Cinematic build: string swells, timpani hits, cymbal tail.", "loop cinematic tension rise orchestra")
def _cinematic_rise(sr, rng, pitch=1.0, **_):
    t = _track(bpm=90, key="A", scale="minor", sr=sr)
    t.chords("i VI III VII i VII VI v", style="strings", bars_per_chord=0.5, octave=3, gain=0.32)
    t.drums("K..............." * 4, gain=0.9)
    t.drums("............TTTT" + "...........TTTTT" + "..........TTTTTT" + ".........TTTTTTT", gain=0.5)
    t.drums("c...............")
    t.fill(bar=4)
    return fx.reverb(_finish_loop(t, pitch), 0.85, 0.6, 0.4)


def _finish_loop(t, pitch):
    """Snap to whole bars, apply tape-speed pitch, normalise and fade the loop edges."""
    t.repeat_layers(max(1, int(round(t.bars + 0.5))))
    s = t.sound.speed(pitch) if pitch != 1.0 else t.sound
    return s.normalize(0.85).fade(0.004, 0.03).rename("loop")
