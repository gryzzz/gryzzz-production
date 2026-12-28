"""Outils avances : animations de calque, melanges, formes, spectre, couleur pro, encodage par la puce du Mac, suivi d'un point, lecture directe."""
import functools, subprocess, sys
import numpy as np, cv2
from .rythme import FF

# ---------------------------------------------------------------- animations de calque
ANIM = [("fondu", "Fondu"), ("zoom", "Zoom avant"), ("dezoom", "Zoom arrière"), ("gauche", "Depuis la gauche"), ("droite", "Depuis la droite"), ("haut", "Depuis le haut"), ("bas", "Depuis le bas"),
        ("rebond", "Rebond"), ("tombe", "Tombe et s'écrase"), ("tourne", "Toupie"), ("bascule", "Balancier"), ("impact", "Impact"), ("tremble", "Tremblement"), ("elastique", "Élastique")]
BOUCLES = [("pulse", "Pulsation"), ("flotte", "Flotte"), ("tremble", "Tremble"), ("balance", "Balance"), ("respire", "Respire"), ("tourne", "Tourne"), ("derive", "Dérive"), ("sursaut", "Sursaut")]


def _apparait(nom, p, W, H):
    """p : 0 absent, 1 en place -> dx, dy (px), taille, rot, opacite"""
    q = 1 - p; s = q ** 3; dos = 1 - (1 + 2.2) * q ** 3 + 2.2 * q ** 2; o = min(1., p * 2.5)          # dos : depasse puis revient
    if nom == "fondu": return 0, 0, 1, 0, p * p * (3 - 2 * p)
    if nom == "zoom": return 0, 0, max(.01, 1 - .85 * s), 0, o
    if nom == "dezoom": return 0, 0, 1 + 1.6 * s, 0, o
    if nom in ("gauche", "droite"): return (-1 if nom == "gauche" else 1) * W * 1.1 * s, 0, 1, 0, 1
    if nom in ("haut", "bas"): return 0, (-1 if nom == "haut" else 1) * H * 1.1 * s, 1, 0, 1
    if nom == "rebond": return 0, 0, max(.01, dos), 0, o
    if nom == "tombe":
        t = p / .55
        return (0, -H * .9 * (1 - t * t), 1, 0, 1) if t < 1 else (0, -H * .035 * abs(np.sin((p - .55) / .45 * np.pi * 2)) * (1 - p) * 2.2, 1, 0, 1)
    if nom == "tourne": return 0, 0, max(.01, 1 - s), -400 * s, o
    if nom == "bascule": return 0, 0, 1, 38 * q ** 1.5 * np.cos(p * 11), o
    if nom == "impact": return 0, 0, 1 + 3.2 * q ** 5, 0, min(1., p * 5)
    if nom == "tremble": return W * .03 * q * np.sin(p * 61), H * .014 * q * np.cos(p * 47), 1, 5 * q * np.sin(p * 53), o
    if nom == "elastique": return 0, 0, max(.01, 1 - 2 ** (-9 * p) * np.cos(p * 19) * (p < 1)), 0, o
    return 0, 0, 1, 0, 1


def animer(c, k, n, W, H):
    """decalage total de l'entree, de la sortie et de la boucle"""
    R = [0., 0., 1., 0., 1.]
    def plus(r): R[0] += r[0]; R[1] += r[1]; R[2] *= r[2]; R[3] += r[3]; R[4] *= r[4]
    e, s, b = c.get("anim_e"), c.get("anim_s"), c.get("anim_b")
    if e and k < e["duree"]: plus(_apparait(e["nom"], min(1., (k + 1) / e["duree"]), W, H))
    if s and n - k <= s["duree"]: plus(_apparait(s["nom"], max(0., (n - k) / (s["duree"] + 1)), W, H))
    if b:
        f = b.get("force", .5); t = k / 25.; w = 2 * np.pi; x = b["nom"]
        if x == "pulse": q = t * 2 % 1; plus((0, 0, 1 + .22 * f * np.exp(-q * 5), 0, 1))
        elif x == "flotte": plus((0, H * .025 * f * np.sin(w * t / 2.4), 1, 1.5 * f * np.sin(w * t / 3.1), 1))
        elif x == "tremble": plus((W * .012 * f * np.sin(t * 71), H * .008 * f * np.cos(t * 59), 1, 2.4 * f * np.sin(t * 47), 1))
        elif x == "balance": plus((0, 0, 1, 16 * f * np.sin(w * t / 1.8), 1))
        elif x == "respire": plus((0, 0, 1 + .1 * f * np.sin(w * t / 2.6), 0, 1))
        elif x == "tourne": plus((0, 0, 1, t * 180 * f, 1))
        elif x == "derive": plus((W * .05 * f * np.sin(w * t / 6), H * .02 * f * np.cos(w * t / 4.4), 1 + .04 * f * np.sin(w * t / 5), 0, 1))
        elif x == "sursaut": q = t % 1; plus((0, -H * .05 * f * abs(np.sin(q * np.pi)) * (q < .5) * 2, 1, 0, 1))
    return R


def trajet(c, k):
    """dx, dy, taille, rot du suivi a l'image k"""
    T = c.get("trajet")
    if not T: return 0., 0., 1., 0.
    i = int(np.clip(np.searchsorted([t[0] for t in T], k, "right") - 1, 0, len(T) - 1)); a = T[i]
    if i + 1 < len(T) and k > a[0]: b = T[i + 1]; u = (k - a[0]) / max(1e-6, b[0] - a[0]); return tuple(float(p + (q - p) * u) for p, q in zip(a[1:5], b[1:5]))
    return tuple(float(x) for x in a[1:5])


# ---------------------------------------------------------------- melanges
MELANGES = ("ecran", "ajouter", "multiplier", "incrustation", "difference")


def fondre(r, cc, a, me):
    """r : dessous ; cc : calque premultiplie ; a : opacite"""
    if me == "ajouter": return cv2.add(r, cc)
    if me == "ecran": return cv2.subtract(cv2.add(r, cc), cv2.multiply(r, cc, scale=1 / 255.))
    n = cv2.bitwise_not(a)
    if me == "multiplier": return cv2.multiply(r, cv2.add(cc, cv2.merge([n] * 3)), scale=1 / 255.)
    if me == "difference": return cv2.absdiff(r, cc)
    if me == "incrustation":
        s = cv2.add(cc, cv2.merge([cv2.convertScaleAbs(n, alpha=.5)] * 3)); b = cv2.multiply(r, s, scale=2 / 255.); h = cv2.bitwise_not(cv2.multiply(cv2.bitwise_not(r), cv2.bitwise_not(s), scale=2 / 255.))
        return np.where(r < 128, b, h)
    return cv2.add(cv2.multiply(r, cv2.merge([n] * 3), scale=1 / 255.), cc)


# ---------------------------------------------------------------- formes et spectre
FORMES = ("rect", "cercle", "ligne", "fleche", "triangle", "cadre", "trait")
SPECTRES = ("barres", "miroir", "cercle", "ligne")


def _teinter(m, c1, c2, axe=1):
    h, w = m.shape; a, b = np.array(c1[::-1], np.float32), np.array((c2 or c1)[::-1], np.float32)
    if c2: t = np.linspace(0, 1, w if axe else h, dtype=np.float32)[:, None]; g = (a + (b - a) * t).astype(np.uint8); g = np.repeat(g[None], h, 0) if axe else np.repeat(g[:, None], w, 1)
    else: g = np.empty((h, w, 3), np.uint8); g[:] = a
    return cv2.multiply(g, cv2.merge([m] * 3), scale=1 / 255.), m


@functools.lru_cache(48)
def _forme(f, w, h, coins, ep, c1, c2):
    m = np.zeros((h, w), np.uint8); e = max(2, int(ep * min(w, h) * .5)) if ep > 0 else -1; b = 2 + max(0, e) // 2; P = lambda L: np.int32(np.array(L) * 16); AA = cv2.LINE_AA
    if f in ("rect", "cadre"):
        r = int(coins * (min(w, h) / 2 - b)); e = e if e > 0 else -1 if f == "rect" else max(2, min(w, h) // 40); b = 2 + max(0, e) // 2
        q = np.zeros_like(m); r = max(0, r); cv2.rectangle(q, (b + r, b), (w - 1 - b - r, h - 1 - b), 255, -1); cv2.rectangle(q, (b, b + r), (w - 1 - b, h - 1 - b - r), 255, -1)
        if r: [cv2.circle(q, p, r, 255, -1, AA) for p in ((b + r, b + r), (w - 1 - b - r, b + r), (b + r, h - 1 - b - r), (w - 1 - b - r, h - 1 - b - r))]
        m = q if e < 0 else cv2.subtract(q, cv2.erode(q, cv2.getStructuringElement(cv2.MORPH_ELLIPSE if r else cv2.MORPH_RECT, (2 * e + 1, 2 * e + 1)), borderType=cv2.BORDER_CONSTANT, borderValue=0))
    elif f == "cercle": cv2.ellipse(m, (w // 2, h // 2), (max(1, w // 2 - b), max(1, h // 2 - b)), 0, 0, 360, 255, e, AA)
    elif f == "triangle": L = [P([(w / 2, b), (w - b, h - b), (b, h - b)])]; cv2.fillPoly(m, L, 255, AA, 4) if e < 0 else cv2.polylines(m, L, True, 255, e, AA, 4)
    elif f == "fleche": t = min(w * .45, h); cv2.fillPoly(m, [P([(1, h * .36), (w - t, h * .36), (w - t, 1), (w - 1, h / 2), (w - t, h - 1), (w - t, h * .64), (1, h * .64)])], 255, AA, 4)
    elif f == "trait":                                   # coup de pinceau
        g = np.random.default_rng(4); x = np.linspace(0, w, 60); u = np.clip(np.minimum(x, w - x) / (w * .08), 0, 1) ** .5; a = h * (.5 - .4 * u + g.normal(size=60) * .03); z = h * (.5 + .4 * u + g.normal(size=60) * .03)
        cv2.fillPoly(m, [P(np.r_[np.stack([x, a], 1), np.stack([x, z], 1)[::-1]])], 255, AA, 4); y = cv2.resize(g.uniform(0, 1, (h // 2 + 1, 7)).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        m = np.where(y < np.linspace(.02, .34, w)[None], 0, m).astype(np.uint8)
    else: cv2.rectangle(m, (0, max(0, h // 2 - h // 2)), (w - 1, h - 1), 255, -1)
    return _teinter(m, c1, c2)


def forme(c, W, H):
    return _forme(c["forme"], max(4, int(c["l"] * W)), max(3, int(c["h"] * (W if c["forme"] in ("cercle", "triangle") else H))), round(c.get("coins", 0), 3), round(c.get("epaisseur", 0), 3), tuple(c["couleur"]), tuple(c["couleur2"]) if c.get("couleur2") else None)


def spectre_dims(c, W, H): m = min(W, H); return (int(m * .7), int(m * .7)) if c["forme"] == "cercle" else (int(W * .84), int(m * .3))


def spectre(c, k, W, H):
    w, h = spectre_dims(c, W, H); N = c.get("niveaux"); N = N if isinstance(N, list) and N else [[0.] * c["bandes"]]; v = np.array(N[min(max(0, int(k)), len(N) - 1)], np.float32); n = len(v); m = np.zeros((h, w), np.uint8); P = lambda L: np.int32(np.array(L) * 16); AA = cv2.LINE_AA
    if c["forme"] in ("barres", "miroir"):
        p = w / n; e = p * .62
        for i, x in enumerate(v):
            d = max(e * .5, x * (h - 4)); x0 = i * p + (p - e) / 2; y0, y1 = (h - 2 - d, h - 2) if c["forme"] == "barres" else (h / 2 - d / 2, h / 2 + d / 2)
            cv2.rectangle(m, (int(x0 * 16), int(y0 * 16)), (int((x0 + e) * 16), int(y1 * 16)), 255, -1, AA, 4)
    elif c["forme"] == "cercle":
        r = w * .27; u = np.r_[v, v[::-1]]; a = np.arange(len(u)) / len(u) * 2 * np.pi + np.pi / 2; e = max(2, int(2 * np.pi * r / len(u) * .55)); L = r + 3 + u * w * .21
        for i in range(len(u)): d = np.array([np.cos(a[i]), np.sin(a[i])]); q = P([w / 2 + d * r, w / 2 + d * L[i]]); cv2.line(m, tuple(int(z) for z in q[0]), tuple(int(z) for z in q[1]), 255, e, AA, 4)
        cv2.circle(m, (w // 2, w // 2), int(r - e), 255, max(2, w // 160), AA)
    else:
        x = np.linspace(0, w - 1, n * 6); y = np.interp(x, np.linspace(0, w - 1, n), v * np.where(np.arange(n) % 2, 1, -1)); y = np.convolve(np.pad(y, 4, "edge"), np.hanning(9) / np.hanning(9).sum(), "valid"); cv2.polylines(m, [P(np.stack([x, h / 2 + y * h * .46], 1))], False, 255, max(2, h // 45), AA, 4)
    return _teinter(m, c["couleur"], c.get("couleur2"))


# ---------------------------------------------------------------- couleur pro
def _courbe(P):
    """courbe monotone qui passe par les points"""
    P = sorted((float(a), float(b)) for a, b in P); x = np.array([p[0] for p in P]); y = np.array([p[1] for p in P]); t = np.linspace(0, 1, 256)
    if len(x) < 2: return t
    d = np.diff(y) / np.maximum(np.diff(x), 1e-4); m = np.r_[d[0], [0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(d, d[1:])], d[-1]]
    i = np.clip(np.searchsorted(x, t, "right") - 1, 0, len(x) - 2); h = np.maximum(x[i + 1] - x[i], 1e-4); s = np.clip((t - x[i]) / h, 0, 1)
    return np.clip((2 * s ** 3 - 3 * s ** 2 + 1) * y[i] + (s ** 3 - 2 * s ** 2 + s) * h * m[i] + (3 * s ** 2 - 2 * s ** 3) * y[i + 1] + (s ** 3 - s ** 2) * h * m[i + 1], 0, 1)


@functools.lru_cache(64)
def _pro(cle):
    import json
    R, C = json.loads(cle); t = np.linspace(0, 1, 256); L = []
    poids = dict(ombres=(1 - t) ** 2, moyens=4 * t * (1 - t), hautes=t ** 2)
    for i, n in enumerate("rgb"):
        y = t + sum(poids[z] * R[z][i] / 100 * .25 for z in poids if z in R); y = np.clip(y, 0, 1)
        for q in (n, "m"):
            if C.get(q): y = np.interp(y, t, _courbe(C[q]))
        L.append(np.clip(y * 255 + .5, 0, 255).astype(np.uint8))
    return np.dstack(L[::-1])


def couleur_pro(img, c):
    if not c.get("roues") and not c.get("courbes"): return img
    import json
    return cv2.LUT(img, _pro(json.dumps([c.get("roues") or {}, c.get("courbes") or {}], sort_keys=True)))


# ---------------------------------------------------------------- encodage : la puce du Mac si elle repond
DEBIT = {720: "9M", 1080: "18M", 2160: "60M"}


@functools.lru_cache(1)
def puce():
    """vrai si l'encodeur materiel marche ici"""
    if sys.platform != "darwin": return False
    try:
        r = subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=640x360:r=25:d=0.4", "-c:v", "h264_videotoolbox", "-b:v", "4M", "-pix_fmt", "yuv420p", "-f", "null", "-"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        return r.returncode == 0
    except Exception: return False


def codec(l, rapide, ips):
    c = ["-c:v", "h264_videotoolbox", "-b:v", DEBIT.get(l, "18M") if ips <= 30 else "%dM" % (int(DEBIT.get(l, "18M")[:-1]) * 1.5), "-profile:v", "high", "-bf", "0", "-g", "50"] if rapide else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-threads", "2"]
    return c + ["-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-video_track_timescale", "12800" if ips != 60 else "15360"]


def encodeur(chemin, W, H, ips, rapide):
    return subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(ips), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv"] + codec(min(W, H), rapide, ips) + [chemin], stdin=subprocess.PIPE)


def direct(ch, t, n, filtre, ips, hdr, sortie):
    """plan sans aucun effet : ffmpeg fait tout, sans passer par Python. sortie = arguments ffmpeg"""
    from .rushs import HDR, MAC, _zscale
    pre = (HDR if _zscale() else "format=yuv420p,eq=contrast=1.25:saturation=1.3,") if hdr else ""
    return [FF, "-v", "error", "-y"] + (["-hwaccel", "videotoolbox"] if MAC else []) + ["-ss", "%.4f" % max(0, t), "-i", str(ch), "-an", "-sn", "-vf", pre + "fps=%g,%s,tpad=stop_mode=clone:stop=%d,format=bgr24" % (ips, filtre, n) + sortie[0], "-frames:v", str(n)] + sortie[1]


# ---------------------------------------------------------------- suivi d'un point
def coupe(a, b):
    """vrai si on change de plan entre deux images grises"""
    if cv2.absdiff(a, b).mean() < 9: return False
    h = [cv2.calcHist([cv2.resize(x, (96, 96), interpolation=cv2.INTER_AREA)], [0], None, [24], [0, 256]) for x in (a, b)]
    return cv2.compareHist(h[0], h[1], cv2.HISTCMP_BHATTACHARYYA) > .45


def suivre(ims, x, y, rayon):
    """ims : images du plan, la premiere etant celle du clic. rend [[k, dx, dy, s, rot]], perdu"""
    R = []; av = None; P = None; perdu = False; cl = cv2.createCLAHE(3., (6, 6))
    for k, im in enumerate(ims):
        brut = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY); g = cl.apply(brut); h, w = g.shape          # contraste local : suit aussi dans la nuit
        if av is None:
            r = max(8., rayon * w); cx0 = cx = x * w; cy0 = cy = y * h; s = 1.; an = 0.; modele = None
        else:
            if coupe(brut, avb): perdu = True; break                      # coupe dans la video
            if P is None or len(P) < 14 or k % 6 == 0:
                m = np.zeros_like(av); q = r * s; cv2.circle(m, (int(cx), int(cy)), max(6, int(q)), 255, -1); N = cv2.goodFeaturesToTrack(av, 60, .008, max(2, q / 9), mask=m); P = N if N is not None else P
            if P is None or len(P) < 4: perdu = True; break
            z, ok, _ = cv2.calcOpticalFlowPyrLK(av, g, P, None, winSize=(19, 19), maxLevel=4); b, ok2, _ = cv2.calcOpticalFlowPyrLK(g, av, z, None, winSize=(19, 19), maxLevel=4)
            i = (ok.ravel() == 1) & (ok2.ravel() == 1) & (np.linalg.norm((P - b).reshape(-1, 2), axis=1) < 1.6)
            if i.sum() < 4: perdu = True; break
            A, B = P[i].reshape(-1, 2), z[i].reshape(-1, 2); M, inl = cv2.estimateAffinePartial2D(A, B, method=cv2.RANSAC, ransacReprojThreshold=2.5)
            if M is None: d = np.median(B - A, 0); cx, cy = cx + d[0], cy + d[1]; P = B.reshape(-1, 1, 2)
            else:
                cx, cy = M @ np.array([cx, cy, 1.]); q = float(np.hypot(M[0, 0], M[1, 0])); s = float(np.clip(s * np.clip(q, .94, 1.06), .25, 4)); an += float(np.degrees(np.arctan2(M[1, 0], M[0, 0]))); P = B[inl.ravel() == 1].reshape(-1, 1, 2)
            if modele is not None and k % 3 == 0:                                       # recale sur le motif de depart
                t = cv2.resize(modele, None, fx=s, fy=s) if abs(s - 1) > .03 else modele; a, b2 = t.shape; v = int(r * .7); X0, Y0 = int(cx - b2 / 2 - v), int(cy - a / 2 - v); Z = g[max(0, Y0):Y0 + a + 2 * v, max(0, X0):X0 + b2 + 2 * v]
                if Z.shape[0] > a and Z.shape[1] > b2 and min(a, b2) > 7:
                    _, c, _, l = cv2.minMaxLoc(cv2.matchTemplate(Z, t, cv2.TM_CCOEFF_NORMED))
                    if c > .72: cx, cy = cx + .5 * (max(0, X0) + l[0] + b2 / 2 - cx), cy + .5 * (max(0, Y0) + l[1] + a / 2 - cy)
            if not (-.15 * w < cx < 1.15 * w and -.15 * h < cy < 1.15 * h): perdu = True; break
        if av is None: a = g[max(0, int(cy - r)):int(cy + r), max(0, int(cx - r)):int(cx + r)]; modele = a.copy() if min(a.shape) > 8 else None
        R.append([k, float(cx - cx0) / w, float(cy - cy0) / h, s, an]); av = g; avb = brut
    if len(R) > 4:                                          # leger lissage, sans retard
        D = np.array(R); q = np.array([1, 2, 3, 2, 1]) / 9.
        for j in range(1, 5): D[:, j] = np.convolve(np.pad(D[:, j], 2, "edge"), q, "valid")
        D[:, 1:3] -= D[0, 1:3]; R = [[int(a[0])] + [round(float(v), 5) for v in a[1:]] for a in D]
    return R, perdu
