"""Narrator voice with Kokoro (runs offline once the model is downloaded)."""
import os, re, urllib.request
import numpy as np, soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, "models")
FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


def ensure_models():
    os.makedirs(MODELS, exist_ok=True)
    for name, url in FILES.items():
        p = os.path.join(MODELS, name)
        if not os.path.exists(p):
            print(f"  downloading voice model {name} (one time, ~330 MB total)…")
            urllib.request.urlretrieve(url, p + ".part")
            os.replace(p + ".part", p)


def load_pronunciations():
    p = os.path.join(HERE, "pronunciations.txt")
    out = {}
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def speak_all(lines, outdir, voice="am_michael", speed=1.12):
    from kokoro_onnx import Kokoro
    ensure_models()
    k = Kokoro(os.path.join(MODELS, "kokoro-v1.0.onnx"), os.path.join(MODELS, "voices-v1.0.bin"))
    pron = load_pronunciations()
    lens = []
    for i, line in enumerate(lines):
        if not line.strip():
            sf.write(os.path.join(outdir, f"line_{i}.wav"), np.zeros(2400, np.float32), 24000)
            lens.append(0.0)
            continue
        for a, b in pron.items():
            line = re.sub(rf"\b{re.escape(a)}\b", b, line)
        audio, sr = k.create(line, voice=voice, speed=speed, lang="en-us")
        idx = np.where(np.abs(audio) > 0.01)[0]
        if len(idx):
            audio = audio[max(0, idx[0] - 800): idx[-1] + 2400]
        sf.write(os.path.join(outdir, f"line_{i}.wav"), audio, sr)
        lens.append(len(audio) / sr)
    return lens
