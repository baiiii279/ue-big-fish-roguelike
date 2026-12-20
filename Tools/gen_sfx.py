import math
import os
import wave

import numpy as np

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "设计", "美术", "音频源")

rng = np.random.default_rng(20261217)


def tline(dur):
    return np.arange(int(SR * dur), dtype=np.float64) / SR


def sine(freq, t, phase=0.0):
    return np.sin(2.0 * np.pi * freq * t + phase)


def square(freq, t, duty=0.5):
    return np.where((freq * t) % 1.0 < duty, 1.0, -1.0)


def tri(freq, t):
    p = (freq * t) % 1.0
    return 4.0 * np.abs(p - 0.5) - 1.0


def sweep(f0, f1, dur, curve=1.0):
    t = tline(dur)
    k = np.linspace(0.0, 1.0, t.size) ** curve
    freq = f0 + (f1 - f0) * k
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    return np.sin(phase), t


def noise(t):
    return rng.uniform(-1.0, 1.0, t.size)


def adsr(t, a=0.005, d=0.05, s=0.4, r=0.1):
    n = t.size
    env = np.full(n, s, dtype=np.float64)
    na = max(1, int(SR * a))
    nd = max(1, int(SR * d))
    nr = max(1, int(SR * r))
    env[:na] = np.linspace(0.0, 1.0, na)
    if na + nd < n:
        env[na:na + nd] = np.linspace(1.0, s, nd)
    tail = min(nr, n)
    env[n - tail:] *= np.linspace(1.0, 0.0, tail)
    return env


def decay(t, rate):
    return np.exp(-rate * t)


def lowpass(x, cutoff):
    a = math.exp(-2.0 * math.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(x.size):
        acc = (1.0 - a) * x[i] + a * acc
        y[i] = acc
    return y


def highpass(x, cutoff):
    return x - lowpass(x, cutoff)


def mix(*parts):
    n = max(p.size for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:p.size] += p
    return out


def pad(x, dur):
    n = int(SR * dur)
    if x.size >= n:
        return x[:n]
    return np.concatenate([x, np.zeros(n - x.size)])


def norm(x, peak=0.86):
    m = float(np.max(np.abs(x)))
    if m < 1e-9:
        return x
    return x * (peak / m)


def save(name, x):
    data = np.clip(norm(x), -1.0, 1.0)
    pcm = (data * 32767.0).astype("<i2")
    path = os.path.join(OUT, name + ".wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path, os.path.getsize(path)


def blip(freq, dur, wave_fn=sine, amp=1.0):
    t = tline(dur)
    return amp * wave_fn(freq, t) * decay(t, 4.0 / dur)


def note(freq, dur, wave_fn=tri, amp=0.7):
    t = tline(dur)
    return amp * wave_fn(freq, t) * adsr(t, 0.008, dur * 0.25, 0.55, dur * 0.4)


def sfx_shot():
    s, t = sweep(1200.0, 180.0, 0.20, 2.2)
    s *= decay(t, 18.0)
    body = 0.5 * sine(140.0, t) * decay(t, 22.0)
    nz = 0.25 * highpass(noise(t), 1500.0) * decay(t, 40.0)
    return pad(mix(s, body, nz), 0.20)


def sfx_hit():
    t = tline(0.12)
    nz = lowpass(noise(t), 2400.0) * decay(t, 45.0)
    thump = 0.7 * sine(180.0, t) * decay(t, 30.0)
    click = 0.4 * square(900.0, t, 0.3) * decay(t, 120.0)
    return pad(mix(0.8 * nz, thump, click), 0.12)


def sfx_hit_b():
    t = tline(0.11)
    tick = 0.55 * sine(520.0, t) * decay(t, 62.0)
    snap = 0.75 * highpass(noise(t), 2800.0) * decay(t, 70.0)
    metal = 0.35 * sine(1760.0, t) * decay(t, 46.0)
    return pad(mix(tick, snap, metal), 0.11)


def sfx_hit_c():
    t = tline(0.13)
    body = 0.9 * sine(118.0, t) * decay(t, 28.0)
    grit = 0.42 * lowpass(noise(t), 1400.0) * decay(t, 42.0)
    clack = 0.32 * square(360.0, t, 0.25) * decay(t, 90.0)
    return pad(mix(body, grit, clack), 0.13)


def sfx_blade_hit():
    s, t = sweep(2400.0, 900.0, 0.18, 0.8)
    ring = 0.65 * s * decay(t, 22.0)
    swish = 0.55 * highpass(noise(t), 3400.0) * np.linspace(1.0, 0.0, t.size) ** 1.6
    slice_tone = 0.30 * sine(1240.0, t) * decay(t, 34.0)
    return pad(mix(ring, swish, slice_tone), 0.18)


def sfx_boss_hit():
    t = tline(0.24)
    boom = 0.9 * sine(74.0, t) * decay(t, 17.0)
    knock = 0.55 * sine(152.0, t) * decay(t, 26.0)
    crunch = 0.4 * lowpass(noise(t), 1800.0) * decay(t, 30.0)
    ring = 0.22 * sine(660.0, t) * decay(t, 40.0)
    return pad(mix(boom, knock, crunch, ring), 0.24)


def sfx_shockwave():
    dur = 0.55
    s, t = sweep(150.0, 38.0, dur, 1.4)
    boom = 1.0 * s * decay(t, 6.5)
    t2 = tline(dur)
    swell = 0.42 * lowpass(noise(t2), 1100.0) * np.minimum(1.0, t2 * 14.0) * decay(t2, 5.5)
    crack = 0.30 * highpass(noise(t2), 2200.0) * decay(t2, 36.0)
    return pad(mix(boom, swell, crack), dur)


def sfx_kill():
    s, t = sweep(520.0, 90.0, 0.34, 1.6)
    s *= decay(t, 9.0)
    crunch = 0.3 * lowpass(noise(t), 3000.0) * decay(t, 25.0)
    pop = 0.6 * sine(660.0, t) * decay(t, 55.0)
    return pad(mix(s, crunch, pop), 0.34)


def sfx_hurt():
    t = tline(0.30)
    saw = 2.0 * ((160.0 * t) % 1.0) - 1.0
    saw = np.tanh(2.4 * saw) * decay(t, 11.0)
    nz = 0.35 * lowpass(noise(t), 900.0) * decay(t, 20.0)
    return pad(mix(0.8 * saw, nz), 0.30)


def sfx_levelup():
    seq = [523.25, 659.25, 783.99, 1046.50, 1318.51]
    parts = []
    for i, f in enumerate(seq):
        seg = note(f, 0.16, tri, 0.6)
        parts.append(np.concatenate([np.zeros(int(SR * 0.075 * i)), seg]))
    top = blip(2093.0, 0.35, sine, 0.25)
    parts.append(top)
    return pad(mix(*parts), 0.95)


def sfx_card_confirm():
    a = blip(1046.5, 0.09, square, 0.5)
    b = np.concatenate([np.zeros(int(SR * 0.06)), blip(1568.0, 0.16, square, 0.5)])
    return pad(mix(a, b), 0.28)


def sfx_xp_pickup():
    s, t = sweep(1318.5, 1975.5, 0.09, 0.7)
    s *= decay(t, 26.0)
    return pad(0.6 * s, 0.09)


def sfx_button():
    t = tline(0.07)
    tone = 0.7 * sine(720.0, t) * decay(t, 45.0)
    tick = 0.25 * highpass(noise(t), 4000.0) * decay(t, 120.0)
    return pad(mix(tone, tick), 0.07)


def sfx_gpt_spawn():
    dur = 2.2
    t = tline(dur)
    rumble = 0.55 * np.tanh(1.8 * sine(58.0, t)) * np.minimum(1.0, t * 2.2)
    riser, rt = sweep(180.0, 3200.0, dur, 2.0)
    riser *= np.linspace(0.05, 0.5, rt.size)
    chord_t = tline(dur)
    stab = np.zeros(t.size)
    for f in (116.54, 174.61, 233.08):
        stab += tri(f, chord_t) * np.clip((chord_t - 1.1) * 3.0, 0.0, 1.0)
    stab *= 0.22 * np.exp(-3.0 * np.clip(t - 1.1, 0.0, None))
    nz = 0.18 * lowpass(noise(t), 5000.0) * np.linspace(0.0, 1.0, t.size) ** 2
    return pad(mix(rumble, riser, stab, nz), dur)


def sfx_result_win():
    chords = [
        ([523.25, 659.25, 783.99], 0.34),
        ([587.33, 739.99, 880.0], 0.34),
        ([659.25, 830.61, 987.77], 0.34),
        ([1046.50, 1318.51, 1567.98], 0.72),
    ]
    parts = []
    pos = 0.0
    for freqs, dur in chords:
        seg = np.zeros(int(SR * (dur + pos)))
        for f in freqs:
            n = int(SR * dur)
            tv = np.arange(n) / SR
            tone = 0.30 * (tri(f, tv) + 0.4 * sine(f * 2.0, tv)) * adsr(tv, 0.01, dur * 0.2, 0.6, dur * 0.5)
            seg[-n:] += tone
        parts.append(seg)
        pos += dur
    bass = note(130.81, 0.7, sine, 0.5)
    parts.append(np.concatenate([np.zeros(int(SR * 0.68)), bass]))
    sparkle = blip(2637.0, 0.5, sine, 0.18)
    parts.append(np.concatenate([np.zeros(int(SR * 1.4)), sparkle]))
    return pad(mix(*parts), 1.85)


def sfx_result_lose():
    seq = [(440.0, 0.28), (392.0, 0.28), (349.23, 0.28), (261.63, 0.72)]
    parts = []
    pos = 0.0
    for f, dur in seq:
        n = int(SR * (dur + pos))
        seg = np.zeros(n)
        tv = np.arange(int(SR * dur)) / SR
        seg[-tv.size:] += 0.45 * tri(f, tv) * adsr(tv, 0.012, dur * 0.2, 0.6, dur * 0.45)
        seg[-tv.size:] += 0.18 * sine(f * 0.5, tv) * adsr(tv, 0.02, dur * 0.3, 0.5, dur * 0.5)
        parts.append(seg)
        pos += dur
    return pad(mix(*parts), 1.6)


def main():
    os.makedirs(OUT, exist_ok=True)
    items = [
        ("S_SFX_Shot", sfx_shot()),
        ("S_SFX_Hit", sfx_hit()),
        ("S_SFX_Kill", sfx_kill()),
        ("S_SFX_Hurt", sfx_hurt()),
        ("S_SFX_LevelUp", sfx_levelup()),
        ("S_SFX_CardConfirm", sfx_card_confirm()),
        ("S_SFX_XPPickup", sfx_xp_pickup()),
        ("S_SFX_Button", sfx_button()),
        ("S_SFX_GptSpawn", sfx_gpt_spawn()),
        ("S_SFX_ResultWin", sfx_result_win()),
        ("S_SFX_ResultLose", sfx_result_lose()),
        ("S_SFX_HitB", sfx_hit_b()),
        ("S_SFX_HitC", sfx_hit_c()),
        ("S_SFX_BladeHit", sfx_blade_hit()),
        ("S_SFX_BossHit", sfx_boss_hit()),
        ("S_SFX_Shockwave", sfx_shockwave()),
    ]
    for name, sig in items:
        path, size = save(name, sig)
        print("%-18s %7.2fs %6.1fKB %s" % (name, sig.size / SR, size / 1024.0, path))


if __name__ == "__main__":
    main()
