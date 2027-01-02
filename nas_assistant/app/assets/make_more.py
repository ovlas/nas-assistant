"""Three more loops for memory films, made from scratch (no samples, free to use):
allegra (upbeat pop, 112 bpm), emozione (cinematic, 88 bpm), estate (summer pluck, 100 bpm).
Each written as <name>.wav; the beat grid starts at 0."""
import numpy as np
from scipy.signal import lfilter
from scipy.io import wavfile

SR = 44100
rng = np.random.default_rng(11)

def freq(n): return 440.0 * 2 ** ((n - 69) / 12)

def env(t, a, d):
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)

def tone(n, dur, parts, decay, vel, attack=0.005):
    t = np.arange(int(SR * dur)) / SR
    f = freq(n)
    out = sum(amp * np.sin(2 * np.pi * f * k * t) * np.exp(-t * decay * (0.7 + 0.3 * k)) for k, amp in parts)
    rel = np.clip((dur - t) / 0.08, 0, 1)
    return vel * out * np.minimum(1, t / attack) * rel

def pluck(n, dur, vel):  # bright guitar/marimba-like
    return tone(n, dur, [(1, 1.0), (2, 0.5), (3, 0.28), (4, 0.15), (6, 0.06)], 5.0, vel, 0.002)

def keys(n, dur, vel):  # soft electric piano
    return tone(n, dur, [(1, 1.0), (2, 0.3), (3, 0.12)], 1.6, vel, 0.004)

def pad(notes, dur, vel):
    t = np.arange(int(SR * dur)) / SR
    out = np.zeros_like(t)
    for n in notes:
        for det in (-0.1, 0, 0.1):
            f = freq(n) * 2 ** (det / 12)
            out += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) + 0.25 * np.sin(4 * np.pi * f * t)
    e = np.minimum(1, t / 0.8) * np.clip((dur - t) / 0.8, 0, 1)
    return vel * out * e / len(notes)

def bass(n, dur, vel):
    t = np.arange(int(SR * dur)) / SR
    f = freq(n)
    out = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)
    return vel * out * np.minimum(1, t / 0.01) * np.clip((dur - t) / 0.05, 0, 1)

def kick(vel=0.9):
    t = np.arange(int(SR * 0.35)) / SR
    f = 50 + 90 * np.exp(-t * 30)
    return vel * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)

def snare(vel=0.5):
    t = np.arange(int(SR * 0.22)) / SR
    noise = rng.normal(0, 1, len(t))
    noise = lfilter([1, -0.9], [1], noise)
    return vel * (0.6 * noise * np.exp(-t * 18) + 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25))

def clap(vel=0.45):
    t = np.arange(int(SR * 0.2)) / SR
    noise = lfilter([1, -0.95], [1], rng.normal(0, 1, len(t)))
    e = sum(np.exp(-np.clip(t - d, 0, None) * 60) * (t >= d) for d in (0, 0.01, 0.02)) * np.exp(-t * 14)
    return vel * noise * e / 3

def hat(vel=0.18, open_=False):
    t = np.arange(int(SR * (0.25 if open_ else 0.06))) / SR
    noise = lfilter([1, -1], [1], rng.normal(0, 1, len(t)))
    return vel * noise * np.exp(-t * (12 if open_ else 60))

def shaker(vel=0.1):
    t = np.arange(int(SR * 0.09)) / SR
    noise = lfilter([1, -1], [1], rng.normal(0, 1, len(t)))
    return vel * noise * np.sin(np.pi * t / t[-1])

def reverb(x, mix=0.35):
    def comb(x, d, g):
        d = int(SR * d); a = np.zeros(d + 1); a[0] = 1; a[d] = -g
        return lfilter([1.0], a, x)
    wet = sum(comb(x, d, 0.75) for d in (0.0297, 0.0371, 0.0411, 0.0437)) / 4
    wet = lfilter([0.3], [1, -0.7], wet)
    return x + mix * wet

def render(name, bpm, bars, build):
    beat = 60 / bpm
    total = bars * 4 * beat + 2.5
    song = np.zeros(int(SR * total))
    def put(sig, at):
        i = int(at * SR); j = min(len(song), i + len(sig))
        if i < len(song):
            song[i:j] += sig[: j - i]
    build(put, beat)
    left, right = reverb(song), reverb(np.roll(song, int(0.0004 * SR)), 0.38)
    st = np.stack([left, right], 1)
    n = int(2.5 * SR); st[-n:] *= np.linspace(1, 0, n)[:, None]
    st /= np.abs(st).max() * 1.12
    wavfile.write(f"{name}.wav", SR, (st * 32767).astype(np.int16))
    print(name, round(total, 1), "s")

# allegra: G D Em C, 112 bpm, 24 bars
def allegra(put, beat):
    prog = [(43, [67, 71, 74]), (38, [66, 69, 74]), (40, [67, 71, 76]), (36, [67, 72, 76])]
    for bar in range(24):
        root, ch = prog[bar % 4]
        t0 = bar * 4 * beat
        for b in range(4):
            if bar >= 1:
                put(kick(0.8 if b in (0, 2) else 0.55), t0 + b * beat)  # four on the floor
            if bar >= 2 and b in (1, 3):
                put(snare(), t0 + b * beat)
            for h in range(2):
                if bar >= 1:
                    put(hat(0.14 if h else 0.1), t0 + b * beat + h * beat / 2)
            put(bass(root, beat * 0.9, 0.35), t0 + b * beat)
        for s in range(8):  # off-beat stabs
            if s % 2 == 1:
                for n in ch:
                    put(keys(n, beat * 0.6, 0.09), t0 + s * beat / 2)
        if bar >= 4:  # a little pluck melody
            mel = [ch[2] + 12, ch[1] + 12, ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[2] + 14, ch[2] + 12, ch[1] + 12]
            for s, n in enumerate(mel):
                if (bar + s) % 3:
                    put(pluck(n, beat * 0.5, 0.11), t0 + s * beat / 2)

# emozione: Am F C G, 88 bpm, 16 bars, building
def emozione(put, beat):
    prog = [(33, [57, 60, 64]), (29, [53, 57, 60]), (36, [55, 60, 64]), (31, [55, 59, 62])]
    for bar in range(16):
        root, ch = prog[bar % 4]
        t0 = bar * 4 * beat
        put(pad(ch + [ch[0] + 12], 4 * beat + 0.6, 0.12 + 0.01 * min(bar, 8)), t0)
        put(bass(root, 4 * beat * 0.95, 0.22), t0)
        for s in range(8):
            n = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 12][s % 4]
            put(keys(n, beat, 0.1 if bar < 8 else 0.13), t0 + s * beat / 2)
        if bar >= 8:
            put(kick(0.7), t0); put(kick(0.5), t0 + 2.5 * beat)
            put(snare(0.35), t0 + beat); put(snare(0.35), t0 + 3 * beat)
        if bar in (7, 15):
            for k in range(4):
                put(snare(0.15 + 0.08 * k), t0 + 3 * beat + k * beat / 4)

# estate: C Am F G, 100 bpm, 24 bars, tropical pluck
def estate(put, beat):
    prog = [(36, [60, 64, 67]), (33, [57, 60, 64]), (29, [57, 60, 65]), (31, [59, 62, 67])]
    pattern = [0, 2, 1, 2, 0, 2, 1, 0]
    for bar in range(24):
        root, ch = prog[bar % 4]
        t0 = bar * 4 * beat
        for b in range(4):
            if bar >= 1:
                put(kick(0.75), t0 + b * beat)
            if bar >= 2 and b in (1, 3):
                put(clap(), t0 + b * beat)
            for q in range(4):
                put(shaker(0.08 if q % 2 else 0.05), t0 + b * beat + q * beat / 4)
        put(bass(root, beat * 1.8, 0.3), t0); put(bass(root + 12, beat * 0.4, 0.2), t0 + 2.5 * beat)
        put(bass(root, beat * 0.9, 0.28), t0 + 3 * beat)
        for s, step in enumerate(pattern):
            put(pluck(ch[step] + 12, beat * 0.45, 0.13), t0 + s * beat / 2)
        if bar >= 8 and bar % 2 == 0:
            for s, n in enumerate([ch[2] + 24, ch[1] + 24, ch[2] + 24, ch[0] + 24]):
                put(pluck(n, beat * 0.9, 0.07), t0 + s * beat)

render("allegra", 112, 24, allegra)
render("emozione", 88, 16, emozione)
render("estate", 100, 24, estate)
