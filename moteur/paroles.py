"""Ecoute un son et ecrit ce qui est dit. Lance dans son propre processus : python -m moteur.paroles <wav 16 kHz mono> <dossier du modele> <langue>"""
import json, re, sys, wave
import numpy as np


def couper(y, sr=16000, vise=7., maxi=10.):
    """coupe aux endroits calmes, pour garder un bon calage"""
    k = sr // 50; e = np.sqrt((y[:len(y) // k * k].reshape(-1, k) ** 2).mean(1)) if len(y) >= k else np.zeros(1); e = np.convolve(e, np.ones(5) / 5, "same"); r = []; a = 0; n = len(e)
    while a < n:
        if n - a <= maxi * 50: r.append((a, n)); break
        i, j = a + int((vise - 2.5) * 50), a + int(maxi * 50); c = i + int(np.argmin(e[i:j])); r.append((a, c)); a = c
    return [(a / 50., b / 50.) for a, b in r], e


BIDON = re.compile(r"(sous-?titr|amara\.org|radio-canada|merci d'avoir regard|abonnez|thanks for watching|ondertitel|ترجمة)", re.I)


def principal():
    import sherpa_onnx as S
    from pathlib import Path
    f, d, langue = sys.argv[1:4]
    with wave.open(f) as w: y = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768.
    d = Path(d); g = lambda m: str(next(d.rglob(m)))
    r = S.OfflineRecognizer.from_whisper(g("*encoder*.onnx"), g("*decoder*.onnx"), g("*tokens.txt"), language="" if langue == "auto" else langue, num_threads=4)
    M, e = couper(y); pic = e.max() + 1e-9
    for i, (a, b) in enumerate(M):
        x = y[int(a * 16000):int(b * 16000)]; mots = []
        if len(x) > 4000 and np.sqrt((x ** 2).mean()) > .004:
            t = ""; h = np.abs(x).max()
            for g_ in (.95, .6, .8):                       # le modele rate parfois un passage : on retente autrement et on garde le plus complet
                s = r.create_stream()
                try: s.set_option("max_tokens_per_second", "14")          # le rap va vite
                except Exception: pass
                s.accept_waveform(16000, x * (g_ / h)); r.decode_stream(s); u = re.sub(r"[*(\[♪][^*)\]♪]*[*)\]♪]", " ", s.result.text).strip(); v = u.split()
                if BIDON.search(u) or len(v) > 8 and len(set(v)) < len(v) * .25: continue
                if len(v) > len(t.split()): t = u
                if len(t.split()) > 1.3 * (b - a): break
            m = t.split()
            if m:
                q = e[int(a * 50):int(b * 50)]; v = np.flatnonzero(q > max(.12 * q.max(), .02 * pic)); i0, i1 = (a + v[0] / 50., a + v[-1] / 50.) if len(v) else (a, b)
                p = np.array([len(z) + 1.5 for z in m]); c = i0 + np.r_[0, np.cumsum(p) / p.sum()] * (i1 - i0); mots = [[z, round(float(c[k]), 3), round(float(c[k + 1]), 3)] for k, z in enumerate(m)]
        print(json.dumps(dict(fait=(i + 1) / len(M), mots=mots), ensure_ascii=False), flush=True)


if __name__ == "__main__": principal()
