import os
import numpy as np, soundfile as sf

SR = 44100

def resample(a, sr_in):
    if sr_in == SR: return a
    x = np.linspace(0, len(a) - 1, int(len(a) * SR / sr_in))
    return np.interp(x, np.arange(len(a)), a)

def beat(total):
    n = int(total * SR)
    out = np.zeros(n)
    bpm = 92
    step = 60 / bpm / 4  # 16th notes
    rng = np.random.default_rng(1)
    def kick():
        t = np.arange(int(0.35 * SR)) / SR
        f = 45 + 90 * np.exp(-t * 30)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)
    def snare():
        t = np.arange(int(0.22 * SR)) / SR
        return (rng.standard_normal(len(t)) * 0.7 + np.sin(2*np.pi*190*t) * 0.4) * np.exp(-t * 18)
    def hat():
        t = np.arange(int(0.05 * SR)) / SR
        h = rng.standard_normal(len(t))
        h = np.diff(h, prepend=0)  # crude high-pass
        return h * np.exp(-t * 80) * 0.25
    def bass(freq, dur):
        t = np.arange(int(dur * SR)) / SR
        env = np.minimum(1, t * 40) * np.exp(-t * 2.5)
        return (np.sin(2*np.pi*freq*t) + 0.3*np.sin(2*np.pi*freq*2*t)) * env * 0.5
    K, S, Hh = kick(), snare(), hat()
    kick_pat = [0, 7, 10]          # in 16ths of a bar
    snare_pat = [4, 12]
    roots = [55.0, 55.0, 65.41, 49.0]  # A, A, C, G
    i = 0; bar = 0
    while i * step < total:
        pos = i % 16
        s0 = int(i * step * SR)
        def add(x, g):
            e = min(n, s0 + len(x)); out[s0:e] += x[:e - s0] * g
        if pos in kick_pat: add(K, 0.9)
        if pos in snare_pat: add(S, 0.45)
        if pos % 2 == 0: add(Hh, 0.6 if pos % 4 == 2 else 0.35)
        if pos == 0: add(bass(roots[bar % 4], step * 16), 0.6)
        if pos == 15: bar += 1
        i += 1
    return out

def build(durs, path, voice_dir="tts"):
    total = sum(durs)
    n = int(total * SR)
    voice = np.zeros(n)
    start = 0.0
    for i, d in enumerate(durs):
        a, sr = sf.read(os.path.join(voice_dir, f"line_{i}.wav"))
        if a.ndim > 1: a = a.mean(1)
        a = resample(a, sr)
        s0 = int((start + 0.15) * SR)
        e = min(n, s0 + len(a)); voice[s0:e] += a[:e - s0]
        start += d
    voice /= max(1e-6, np.abs(voice).max()); voice *= 0.95
    b = beat(total)
    b /= max(1e-6, np.abs(b).max())
    # duck music under voice
    env = np.convolve(np.abs(voice), np.ones(4410) / 4410, mode="same")
    duck = 1 - 0.45 * np.clip(env / 0.05, 0, 1)
    fade = np.ones(n); fl = int(1.5 * SR); fade[-fl:] = np.linspace(1, 0, fl)
    mix = voice + b * 0.22 * duck * fade
    mix /= max(1.0, np.abs(mix).max() / 0.98)
    sf.write(path, np.stack([mix, mix], 1), SR)
