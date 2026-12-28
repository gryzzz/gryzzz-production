"""Apprend une facon de monter a partir de clips : seulement des mesures (durees, tempo, transitions, mouvements, couleurs). Aucune image, aucun son n'est garde."""
import numpy as np, cv2
from . import effets as E, rythme
from .rushs import lecteur

CLES = ("lumiere", "contraste", "saturation", "temperature", "teinte", "ombres", "hautes")


def stats(ims):
    """resume de couleur d'un groupe de petites images BGR"""
    x = np.concatenate([cv2.cvtColor(i, cv2.COLOR_BGR2LAB).reshape(-1, 3) for i in ims]).astype(np.float32); L = x[:, 0]; q = np.percentile(L, [5, 25, 50, 75, 95]); c = np.hypot(x[:, 1] - 128, x[:, 2] - 128)
    m = [(L <= q[1]), (L > q[1]) & (L < q[3]), (L >= q[3])]
    return [float(v) for v in q] + [float(c.mean())] + [float(x[i, j].mean() - 128) if i.any() else 0. for i in m for j in (1, 2)]


def mesurer(ch, infos):
    """un clip -> ses plans mesures"""
    cv2.setNumThreads(1); w, h = infos["w"], infos["h"]; k = 128 / min(w, h); a, b = int(w * k / 2) * 2, int(h * k / 2) * 2; N = int(min(infos["duree"], 480) * 25)
    G, D, Lu, Sa, Ne, Mv, Pe = [], [], [], [], [], [], []; av = ah = None
    for i, im in enumerate(lecteur(str(ch), 0, N, a, b, "scale=%d:%d" % (a, b), 25, infos["hdr"])):
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY); hi = cv2.calcHist([im], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3).ravel(); hi /= hi.sum(); m = (0., 0., 0.)
        if av is not None:
            p = cv2.goodFeaturesToTrack(av, 70, .01, 6)
            if p is not None and len(p) > 9:
                z, ok, _ = cv2.calcOpticalFlowPyrLK(av, g, p, None, winSize=(13, 13), maxLevel=3); j = ok.ravel() == 1
                if j.sum() > 8:
                    M, inl = cv2.estimateAffinePartial2D(p[j], z[j], method=cv2.RANSAC, ransacReprojThreshold=1.5)
                    if M is not None and inl.mean() > .45: c = M @ np.array([a / 2, b / 2, 1.]); m = (float(np.log(max(.6, np.hypot(M[0, 0], M[1, 0])))), float((c[0] - a / 2) / a), float((c[1] - b / 2) / b))
        D.append(0. if av is None else float(cv2.absdiff(g, av).mean()) / 60 + float(np.sqrt(max(0, 1 - np.sqrt(hi * ah).sum())))); G.append(cv2.resize(g, (40, 40), interpolation=cv2.INTER_AREA)); Lu.append(float(g.mean())); Sa.append(float(cv2.cvtColor(im, cv2.COLOR_BGR2HSV)[..., 1][g > 24].mean()) if (g > 24).any() else 0.)
        Ne.append(float(cv2.Laplacian(g, cv2.CV_32F).var()) / (g.std() ** 2 + 20)); Mv.append(m); av, ah = g, hi
        if i % 6 == 3: Pe.append((i, cv2.resize(im, (24, 24), interpolation=cv2.INTER_AREA)))
    n = len(D)
    if n < 25: return None
    D, Lu, Sa, Ne, Mv = map(np.array, (D, Lu, Sa, Ne, Mv)); G = np.array(G, np.int16); C, T = [0], {}
    for i in range(1, n):
        v = np.r_[D[max(0, i - 8):i], D[i + 1:i + 9]]; m = np.median(v)
        if D[i] > .42 and D[i] > m * 2.4 + .16 and D[i] >= D[max(0, i - 2):i + 3].max() and i - C[-1] >= 4: C.append(i); T[i] = "sec"
    for i in range(9, n - 9):                             # fondus : l'image du milieu est la moyenne des deux bords
        if min(abs(i - c) for c in C) < 9: continue
        d = np.abs(G[i - 8] - G[i + 8]).mean()
        if d > 22 and np.abs(G[i] - (G[i - 8] + G[i + 8]) / 2).mean() < .2 * d and np.abs(G[i - 4] - (G[i - 8] * .75 + G[i + 8] * .25)).mean() < .22 * d: C.append(i); C.sort(); T[i] = "fondu"
    for i in list(T):
        z = Lu[max(0, i - 3):i + 4]; base = np.median(Lu[max(0, i - 25):i + 26])
        if z.max() > base + 55 and z.max() > 135: T[i] = "flash"
        elif Lu[max(0, i - 4):i + 5].min() < 7 and base > 22: T[i] = "noir"
        elif T[i] == "sec":
            u = max(0, i - 25); q = np.median(Ne[u:i + 26])
            if Ne[max(0, i - 2):i + 3].min() < .3 * q: T[i] = "glisse" if np.abs(Mv[max(0, i - 3):i + 4, 1:]).max() > .05 else "flou"
    try: m = rythme.analyser(str(ch)) if infos["audio"] else None
    except (SystemExit, Exception): m = None
    t2 = m["temps"] * 12.5 if m else 12.5; P = []; B = C[1:] + [n]
    for a0, b0 in zip(C, B):
        if b0 - a0 < 3: continue
        s = Mv[a0 + 1:b0]; z = np.cumsum(s[:, 0]) if len(s) else np.zeros(1); d = np.cumsum(s[:, 1:], 0) if len(s) else np.zeros((1, 2)); lis = np.stack([np.convolve(np.pad(d[:, j], 4, "edge"), np.ones(9) / 9, "valid") for j in (0, 1)], 1) if len(d) > 3 else d
        deb = float(z[min(6, len(z) - 1)]); ims = [x for i, x in Pe if a0 + 6 <= i < b0 - 2] or [x for i, x in Pe if a0 <= i < b0] or [min(Pe, key=lambda p: abs(p[0] - a0))[1]]
        P.append(dict(n=int(b0 - a0), demi=round(float((b0 - a0) / t2), 3), entree=T.get(a0, "sec"), coup=round(deb, 4) if abs(deb) > .05 else 0., pousse=round(float((z[-1] - deb) / max(1, len(z)) * 25), 4), secousse=round(float((d - lis).std() * 100), 3), nb=bool(np.median(Sa[a0:b0]) < 14), couleur=[round(v, 2) for v in stats(ims)],
                      temps=round(float(((a0 / 25 - m["debut"]) / (m["temps"] / 2) + .5) % 1 - .5), 3) if m else None, energie=float(m["energie"][min(len(m["energie"]) - 1, int(a0 / n * len(m["energie"])))]) if m and len(m.get("energie", [])) else .5))
    pal = np.concatenate([x.reshape(-1, 3) for _, x in Pe[::max(1, len(Pe) // 90)]]).astype(np.float32); _, lab, cen = cv2.kmeans(pal, 5, None, (3, 20, 1.), 2, cv2.KMEANS_PP_CENTERS); o = np.argsort(-np.bincount(lab.ravel(), minlength=5))
    return dict(duree=round(n / 25, 2), bpm=m["bpm"] if m else None, plans=P, palette=[[int(v) for v in cen[j][::-1]] for j in o])


# ---------------------------------------------------------------- resume lisible
def resumer(C):
    P = [p for c in C for p in c["plans"]]
    if not P: return None
    n = len(P); pm = float(np.mean([p["n"] for p in P])) / 25; pc = lambda f: round(100 * sum(map(f, P)) / n); S = dict(plan_moyen=round(pm, 2), flashs=pc(lambda p: p["entree"] == "flash"), fondus=pc(lambda p: p["entree"] in ("fondu", "noir")), flous=pc(lambda p: p["entree"] in ("glisse", "flou")), zooms=pc(lambda p: p["coup"] or abs(p["pousse"]) > .02), secousses=pc(lambda p: p["secousse"] > .55), noir_blanc=pc(lambda p: p["nb"]))
    b = [c["bpm"] for c in C if c["bpm"]]; t = [abs(p["temps"]) for p in P if p["temps"] is not None]; S["bpm_moyen"] = round(float(np.mean(b))) if b else None; cale = float(np.mean(np.array(t) < .2)) if t else 0
    S["rythme"] = "Très nerveux" if pm < .7 else "Nerveux" if pm < 1.2 else "Équilibré" if pm < 2.2 else "Posé"
    F = ["Un plan dure %s s en moyenne." % ("%.1f" % pm).replace(".", ",")]; d = np.array([p["n"] for p in P]) / 25
    if d.std() > .65 * d.mean() and n > 6: F.append("Il alterne des rafales de plans courts et des plans longs.")
    if cale > .55: F.append("Il coupe presque toujours sur le tempo.")
    for k, t_ in (("flashs", "Il aime les flashs : %d %% des coupes."), ("fondus", "Il fait des fondus : %d %% des coupes."), ("flous", "Il passe d'un plan à l'autre avec du flou : %d %% des coupes."), ("zooms", "La caméra zoome sur %d %% des plans."), ("secousses", "L'image tremble sur %d %% des plans."), ("noir_blanc", "Il passe en noir et blanc sur %d %% des plans.")):
        if S[k] >= 8: F.append(t_ % S[k])
    if S["flashs"] + S["fondus"] + S["flous"] < 8: F.append("Il coupe net, sans transition.")
    m = np.mean([p["couleur"] for p in P if not p["nb"]] or [P[0]["couleur"]], 0); F.append("Les images sont %s et %s." % ("sombres" if m[2] < 75 else "claires" if m[2] > 135 else "de lumière moyenne", "très colorées" if m[5] > 26 else "peu colorées" if m[5] < 11 else "naturelles"))
    if abs(m[7]) > 5 or abs(m[11]) > 6: F.append("Les couleurs tirent vers le %s." % ("bleu" if m[7] + m[11] < 0 else "chaud"))
    S["phrases"] = F; S["couleurs"] = max(C, key=lambda c: len(c["plans"]))["palette"]; S["precision"] = round(float(1 - np.exp(-n / 55.)), 2); return S


# ---------------------------------------------------------------- imiter
def suite(C, total, demi, graine, vitesse=1.):
    """enchaine des morceaux de 2 a 5 plans pris dans les clips, en choisissant les raccords naturels. rend [(duree en demi-temps, plan modele)]"""
    r = np.random.default_rng(graine); R = []; f = 0.; L = [c["plans"] for c in C if c["plans"]]; p = np.array([len(x) for x in L], float) ** .5; p /= p.sum(); der = None
    while f < total and len(R) < 900:
        c = L[r.choice(len(L), p=p)]; av = f / total
        E_ = range(len(c)); s = np.array([-3. * abs(i / max(1, len(c)) - av) - (1.2 * abs(np.log((c[i - 1]["n"] if i else c[0]["n"]) / der)) if der else 0) for i in E_]) + r.gumbel(size=len(c)) * .55; i = int(np.argmax(s))
        for q in c[i:i + int(r.integers(2, 6))]:
            d = q["demi"] / vitesse; d = max(1, round(d)) if d > .8 else .5; R.append((d, q)); f += d * demi; der = q["n"]
            if f >= total: break
    return R


def regler(source, cible, force):
    """cherche les reglages de couleur qui rapprochent les images de l'utilisateur du style"""
    im = cv2.vconcat([cv2.resize(x, (48, 48), interpolation=cv2.INTER_AREA) for x in source]); c = np.array(cible); P = np.array([.7, .7, .8, .7, .5, .9] + [1.1, 1.1, .9, .9, .8, .8]); x = np.zeros(13)
    def coul(x):
        x = np.clip(x, -1, 1); return dict({k: int(round(x[i] * m)) for i, (k, m) in enumerate(zip(CLES, (38, 45, 45, 45, 35, 34, 34)))}, roues=dict(ombres=[round(float(v) * 38, 1) for v in x[7:10]], hautes=[round(float(v) * 26, 1) for v in x[10:13]]))
    cout = lambda x: float((((np.array(stats([E.couleur_main(im, coul(x))])) - c) * P) ** 2).sum() + 45 * (np.abs(x) ** 2).sum())
    b = cout(x); pas = .4
    while pas > .04:
        mieux = False
        for i in range(13):
            for s in (pas, -pas):
                y = x.copy(); y[i] = np.clip(y[i] + s, -1, 1); q = cout(y)
                if q < b - .5: x, b, mieux = y, q, True; break
        if not mieux: pas *= .5
    d = coul(x * force); return d
