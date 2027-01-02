"""A soft, warm piano-and-pad loop for memory videos, made from scratch (no samples): I-vi-IV-V in C,
72 bpm, three times round, about 80 seconds. Written to music.wav."""
import numpy as np
from scipy.signal import lfilter
from scipy.io import wavfile

SR = 44100
BPM = 72
BEAT = 60 / BPM
BAR = 4 * BEAT
rng = np.random.default_rng(7)

def freq(n):  # MIDI note -> Hz
    return 440.0 * 2 ** ((n - 69) / 12)

def piano(n, dur, vel=0.5):
    t = np.arange(int(SR * dur)) / SR
    f = freq(n)
    tone = np.zeros_like(t)
    for k, (amp, decay) in enumerate([(1.0, 2.2), (0.45, 3.0), (0.22, 4.0), (0.12, 5.5), (0.06, 7.0)], start=1):
        tone += amp * np.sin(2 * np.pi * f * k * t * (1 + 0.0004 * k)) * np.exp(-decay * t * (0.6 + 0.4 * k / 5))
    attack = np.minimum(1, t / 0.008)
    release = np.minimum(1, (dur - t) / 0.25).clip(0, 1)
    return vel * tone * attack * release

def pad(notes, dur, vel=0.08):
    t = np.arange(int(SR * dur)) / SR
    out = np.zeros_like(t)
    for n in notes:
        for det in (-0.12, 0.0, 0.12):
            f = freq(n) * 2 ** (det / 12)
            out += np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) + 0.3 * np.sin(4 * np.pi * f * t)
    env = np.minimum(1, t / 1.2) * np.minimum(1, (dur - t) / 1.2).clip(0, 1)
    return vel * out * env / len(notes)

chords = [  # (bass, chord tones) C, Am, F, G
    (36, [60, 64, 67]), (33, [57, 60, 64]), (29, [53, 57, 60]), (31, [55, 59, 62]),
]
arp = [0, 1, 2, 1, 2, 0, 1, 2]  # eighth-note pattern over the chord, up an octave
cycles = 3
total = cycles * len(chords) * 2 * BAR + 3.0
song = np.zeros(int(SR * total))

def put(sig, at):
    i = int(at * SR)
    j = min(len(song), i + len(sig))
    song[i:j] += sig[: j - i]

time = 0.0
for c in range(cycles):
    for bass, tones in chords:
        dur = 2 * BAR
        put(pad(tones, dur + 1.0), time)
        put(piano(bass + 12, dur, 0.28), time)
        put(piano(bass + 12, BAR, 0.18), time + BAR)
        for bar in range(2):
            for i, step in enumerate(arp):
                at = time + bar * BAR + i * BEAT / 2
                note = tones[step] + 12
                vel = 0.22 if i % 2 == 0 else 0.15
                if c == 0 and bar == 0 and i < 4:
                    vel *= 0.6
                put(piano(note, BEAT * 2.2, vel * rng.uniform(0.9, 1.05)), at + rng.uniform(0, 0.012))
        # a little melody on the second and third time round
        if c > 0:
            mel = [tones[2] + 12, tones[1] + 12, tones[0] + 12, tones[1] + 12]
            for i, n in enumerate(mel):
                put(piano(n + 12, BEAT * 3, 0.13), time + i * BEAT * 2 + BEAT)
        time += dur

# A room: a few feedback combs and allpasses (Schroeder), mixed in softly.
def comb(x, delay, g):
    d = int(SR * delay)
    a = np.zeros(d + 1); a[0] = 1; a[d] = -g
    return lfilter([1.0], a, x)

def allpass(x, delay, g):
    d = int(SR * delay)
    b = np.zeros(d + 1); b[0] = -g; b[d] = 1
    a = np.zeros(d + 1); a[0] = 1; a[d] = -g
    return lfilter(b, a, x)

wet = sum(comb(song, dl, 0.78) for dl in (0.0297, 0.0371, 0.0411, 0.0437)) / 4
wet = allpass(allpass(wet, 0.005, 0.7), 0.0017, 0.7)
# soften the highs of the room
wet = lfilter([0.25], [1, -0.75], wet)
left = song * 0.8 + wet * 0.55
right = np.roll(song, int(0.0006 * SR)) * 0.8 + np.roll(wet, int(0.011 * SR)) * 0.55
stereo = np.stack([left, right], axis=1)
fade = np.ones(len(stereo)); n = int(3.0 * SR); fade[-n:] = np.linspace(1, 0, n)
stereo *= fade[:, None]
stereo /= np.abs(stereo).max() * 1.12
wavfile.write("music.wav", SR, (stereo * 32767).astype(np.int16))
print(round(total, 1), "seconds")
