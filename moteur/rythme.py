"""Ecoute la musique : tempo, temps forts, energie. Aucune dependance lourde."""
import re, subprocess
import numpy as np

SR, HOP, N = 22050, 256, 1024


def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


FF = ffmpeg()


def lire_audio(chemin, sr=SR):
    p = subprocess.run([FF, "-v", "error", "-i", str(chemin), "-map", "0:a:0", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return np.frombuffer(p.stdout, np.float32)


def bandes(y, nb=24):
    """Attaques (flux positif) par bande de frequence, une ligne toutes les 11,6 ms."""
    if len(y) < N * 4:
        return np.zeros((0, nb), np.float32)
    f = np.fft.rfftfreq(N, 1 / SR)
    b = np.geomspace(60, 9000, nb + 1)
    idx = np.clip(np.searchsorted(f, b), 1, len(f) - 1)
    for i in range(1, len(idx)):
        idx[i] = max(idx[i], idx[i - 1] + 1)
    w = np.hanning(N).astype(np.float32)
    n = 1 + (len(y) - N) // HOP
    sortie = np.empty((n, nb), np.float32)
    for a in range(0, n, 2000):
        k = np.arange(a, min(a + 2000, n))
        S = np.abs(np.fft.rfft(y[k[:, None] * HOP + np.arange(N)[None]] * w, axis=1))
        c = np.cumsum(np.pad(S, ((0, 0), (1, 0))), axis=1)
        sortie[k] = (c[:, idx[1:]] - c[:, idx[:-1]]) / (idx[1:] - idx[:-1])
    L = np.log1p(30 * sortie / (sortie.max() + 1e-9) * 10)
    d = np.zeros_like(L)
    d[2:] = np.maximum(L[2:] - L[:-2], 0)
    return d


def analyser(chemin, bpm=None, premier_temps=None):
    y = lire_audio(chemin)
    if len(y) < SR * 5:
        raise SystemExit("La musique est illisible ou dure moins de 5 secondes : %s" % chemin)
    duree = len(y) / SR
    B = bandes(y)
    t = (np.arange(len(B)) * HOP + N / 2) / SR
    env = B.sum(1)
    env = env - np.convolve(env, np.ones(43) / 43, "same")
    env = np.maximum(env, 0)
    force = lambda f: np.abs(np.dot(np.exp(-2j * np.pi * np.outer(np.atleast_1d(f), t)), env))
    if not bpm:
        # tempo ramene entre 100 et 200 : les clips se montent sur le temps rapide
        g = np.arange(100, 200, 0.25)
        s = force(g / 60) + .6 * force(g / 30) + .5 * force(g / 120) + .3 * force(g / 240)
        s = s * np.exp(-.5 * (np.log2(g / 148) / .55) ** 2)
        c = g[int(np.argmax(s))]
        g = np.arange(c - .5, c + .5, .01)
        c = g[int(np.argmax(force(g / 60) + force(g / 30)))]
        bpm = round(c) if abs(c - round(c)) < max(.06, 3 / duree) else round(c, 2)
    T = 60 / bpm
    ech = lambda x, serie: np.interp(x, t, serie)
    if premier_temps is None:
        ph = np.arange(0, T, .003)
        temps = np.arange(0, duree - T, T)
        phase = ph[int(np.argmax([ech(temps + p, env).sum() for p in ph]))]
        # place dans la mesure : grosse caisse sur 1, caisse claire sur 3
        grave, claire = B[:, :5].sum(1), B[:, 10:].sum(1)
        n = int((duree - phase) / T) - 1
        x = phase + np.arange(n) * T
        lis = lambda s: np.max([ech(x + d, s) for d in (-.012, 0, .012, .024)], axis=0)
        G, C = lis(grave), lis(claire)
        G, C = G / (G.mean() + 1e-9), C / (C.mean() + 1e-9)
        m = [G[k::4].mean() - .8 * C[k::4].mean() + .8 * C[(k + 2) % 4::4].mean() for k in range(4)]
        k4 = int(np.argmax(m))
        # phrase de 8 temps : la ou le morceau change
        r = np.array([np.sqrt(np.mean(y[int(a * SR):int((a + T) * SR)] ** 2) + 1e-12) for a in x])
        r = np.log(r + 1e-4)
        nov = np.zeros(n)
        for i in range(4, n - 4):
            nov[i] = abs(r[i:i + 4].mean() - r[i - 4:i].mean())
        nov[0] = nov.max() * .5
        k8 = max((k4, k4 + 4), key=lambda k: np.sort(nov[k::8])[-4:].sum())
        premier_temps = phase + k8 * T
    while premier_temps - T * 8 > -T * .5:
        premier_temps -= T * 8
    n = int(np.ceil((duree - premier_temps) / (T * 8)))
    E = []
    for i in range(n):
        a, b = max(0, premier_temps + i * 8 * T), min(duree, premier_temps + (i + 1) * 8 * T)
        s = y[int(a * SR):int(b * SR)]
        fl = env[(t >= a) & (t < b)]
        E.append((np.sqrt(np.mean(s ** 2)) if len(s) else 0, fl.mean() if len(fl) else 0))
    E = np.array(E)
    E = E / (np.percentile(E, 90, axis=0) + 1e-9)
    e = np.clip(.65 * E[:, 0] + .35 * E[:, 1], 0, 1.2)
    lo, hi = min(np.percentile(e, 5), .6), np.percentile(e, 90)
    energie = np.clip((e - lo) / (hi - lo + 1e-6), 0, 1)
    return dict(bpm=float(bpm), temps=T, debut=float(premier_temps), duree=duree, energie=energie.tolist(), bandes=B)


def caler(Bm, chemin_rush):
    """Retrouve ou commence le rush dans la musique (prises playback).
    Rend (instant de la musique au debut du rush, confiance)."""
    y = lire_audio(chemin_rush)
    if len(y) < SR * 3:
        return None, 0.
    Br = bandes(y)
    n = len(Br) + len(Bm)
    nf = 1 << int(np.ceil(np.log2(n)))

    def prep(X):
        X = np.sqrt(X)
        X = X - X.mean(0)
        return X / (X.std(0) + .15)
    A, R = prep(Bm), prep(Br)
    cc = np.fft.irfft((np.fft.rfft(A, nf, axis=0) * np.conj(np.fft.rfft(R, nf, axis=0))).sum(1), nf)
    lag = np.arange(nf)
    lag[lag > nf // 2] -= nf
    rec = np.minimum(len(Bm), lag + len(Br)) - np.maximum(0, lag)     # recouvrement
    mini = min(len(Br), int(4 * SR / HOP)) * .8
    ok = rec > mini
    s = np.where(ok, cc / np.sqrt(np.maximum(rec, 1) * X_NB), 0)
    i = int(np.argmax(s))
    z = (s[i] - s[ok].mean()) / (s[ok].std() + 1e-9)
    a, b, c = s[i - 1], s[i], s[(i + 1) % nf]
    d = .5 * (a - c) / (a - 2 * b + c + 1e-9) if abs(a - 2 * b + c) > 1e-9 else 0
    return float((lag[i] + np.clip(d, -.5, .5)) * HOP / SR), float(z)


X_NB = 24
