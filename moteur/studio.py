"""Rendu pour Impact Studio : un plan + les calques qui le croisent -> des images."""
import functools, itertools, os, struct, subprocess
import numpy as np, cv2
from . import avance as V, effets as E, incruste as I, rendu, sources as X, titres
from .rushs import lecteur

VERSION = 51
OBJ = ("objet", "chrome", "vfx", "intro", "video", "image")
try: from . import effets2 as E2
except Exception: E2 = None
try: from . import effets3 as E3
except Exception: E3 = None


class _Tous:
    """effets2 et effets3 vus comme un seul lot"""
    def __init__(self, *L):
        self.L = [m for m in L if m]; self.ENTREES, self.SORTIES, self.EFFETS = ({k: v for m in self.L for k, v in getattr(m, n).items()} for n in ("ENTREES", "SORTIES", "EFFETS"))
    def _de(self, n, i): return next(m for m in self.L if i in getattr(m, n))
    def entree(self, i, *a): return self._de("ENTREES", i).entree(i, *a)
    def sortie(self, i, *a): return self._de("SORTIES", i).sortie(i, *a)
    def effet(self, i, *a): return self._de("EFFETS", i).effet(i, *a)


if E2 and E3: E2 = _Tous(E2, E3)
try: from . import textes2 as T2
except Exception: T2 = None


# ---------------------------------------------------------------- vitesse
def profil(rampe, n):
    """vitesse relative a chaque image, moyenne 1"""
    u = (np.arange(n) + .5) / max(1, n); d = lambda a, b, x: a + (b - a) * (x * x * (3 - 2 * x))
    if rampe == "coup": s = np.where(u < .3, d(2.6, .35, np.clip(u / .3, 0, 1)), np.where(u > .72, d(.35, 2.6, np.clip((u - .72) / .28, 0, 1)), .35))
    elif rampe == "arrivee": s = d(2.8, .35, np.clip(u / .55, 0, 1))
    elif rampe == "depart": s = d(.35, 2.8, np.clip((u - .45) / .55, 0, 1))
    else: return np.ones(n)
    return s / s.mean()


def temps_source(t, n, vitesse=1., rampe=None, fps=25):
    """instant de la source, en s, pour chaque image"""
    return t + np.r_[0, np.cumsum(profil(rampe, n) * vitesse / fps)[:-1]]


def _entre(a, b, t):
    """image intermediaire par flux optique, pour les vrais ralentis"""
    h, w = a.shape[:2]; k = min(1., 360. / min(h, w)); g = [cv2.cvtColor(cv2.resize(x, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for x in (a, b)]
    if cv2.absdiff(g[0], g[1]).mean() > 28: return a if t < .5 else b          # coupe dans le rush
    d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST); f = cv2.resize(cv2.GaussianBlur(d.calc(g[0], g[1], None), (0, 0), 2), (w, h)) / k
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    p = cv2.remap(a, x - f[..., 0] * t, y - f[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    q = cv2.remap(b, x + f[..., 0] * (1 - t), y + f[..., 1] * (1 - t), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return cv2.addWeighted(p, 1 - t, q, t, 0)


def lire_vitesse(ch, t, n, w, h, filtre, vitesse, rampe, hdr, fps=25):
    if abs(vitesse - 1) < .01 and not rampe: yield from lecteur(ch, t, n, w, h, filtre, fps, hdr); return
    T = temps_source(t, n, vitesse, rampe, fps) - t
    lent = (profil(rampe, n) * vitesse).min() < .8; F = max(50, fps) if lent else fps if vitesse < 1.6 and not rampe else max(30, fps)
    L = lecteur(ch, t, int(T[-1] * F) + 3, w, h, filtre, F, hdr); i = -1; a = b = None
    for x in T * F:
        while i < int(x) + 1:
            z = next(L, None); a = b
            b = z if z is not None else b; i += 1
            if a is None: a = b
        if b is None: return
        u = x - int(x); v = (x - int(x)) if lent else 0
        yield a if u < .08 else b if u > .92 else _entre(a, b, float(v)) if lent else (a if u < .5 else b)
    L.close()


# ---------------------------------------------------------------- pistes video et images
@functools.lru_cache(1)
def _u2():
    import onnxruntime as ort
    o = ort.SessionOptions(); o.intra_op_num_threads = 1; o.log_severity_level = 3; o.enable_cpu_mem_arena = False
    return ort.InferenceSession(str(I.ICI / "modeles" / "u2netp.onnx"), o, providers=["CPUExecutionProvider"])


def sujet(img):
    """detoure l'objet principal (voiture, produit...)"""
    x = cv2.cvtColor(cv2.resize(img, (320, 320), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32); x /= max(1., x.max())
    x = ((x - np.array([.485, .456, .406], np.float32)) / np.array([.229, .224, .225], np.float32)).transpose(2, 0, 1)[None]
    s = _u2(); m = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]; m = (m - m.min()) / (m.max() - m.min() + 1e-6)
    m = cv2.resize(m, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_CUBIC)
    return (np.clip((m - .28) / .5, 0, 1) * 255).astype(np.uint8)


def cle_couleur(img, rvb, tol):
    """fond uni enleve, avec suppression du reflet colore"""
    x = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb).astype(np.float32); c = cv2.cvtColor(np.uint8([[list(rvb)[::-1]]]), cv2.COLOR_BGR2YCrCb)[0, 0].astype(np.float32)
    d = np.hypot(x[..., 1] - c[1], x[..., 2] - c[2]); lo = 6 + tol * .62
    a = (np.clip((d - lo) / (10 + tol * .16), 0, 1) * 255).astype(np.uint8); i = int(np.argmax(list(rvb)[::-1])); y = img.copy(); o = [k for k in range(3) if k != i]
    y[..., i] = np.minimum(y[..., i], cv2.max(y[..., o[0]], y[..., o[1]]))
    return y, a


def dims_video(c, W, H):
    w, h = c["w"], c["h"]; g, u, d, b = c.get("rogner") or (0, 0, 0, 0); w *= max(.05, 1 - g - d); h *= max(.05, 1 - u - b)
    k = min(W / w, H / h); return w * k, h * k


class Piste:
    """lit une video ou une image posee en calque, image par image"""
    def __init__(self, c, W, H, f, ips=25):
        self.c = c; w, h = dims_video(c, W, H); m = max(.2, max([c["taille"]] + [v[1] for v in c.get("cles", {}).get("taille") or []]))
        k = min(1.5, m); self.w, self.h = max(2, int(w * k) // 2 * 2), max(2, int(h * k) // 2 * 2); self.f = f; self.d = None; self.der = None; self.masque = None
        g, u, d, b = c.get("rogner") or (0, 0, 0, 0)
        F = "crop=iw*%.4f:ih*%.4f:iw*%.4f:ih*%.4f,scale=%d:%d:flags=bicubic,setsar=1" % (max(.05, 1 - g - d), max(.05, 1 - u - b), g, u, self.w, self.h)
        if c["genre"] == "image": self.L = None; self.der = self._image(F); return
        n = c["b"] - c["a"]; k0 = f - c["a"]; v = c.get("vitesse", 1.)
        self.L = lire_vitesse(c["chemin"], c["t"] + k0 * v / 25., int(np.ceil((n - k0) * ips / 25.)) + 1, self.w, self.h, F, v, None, c.get("hdr", False), ips)

    def _image(self, F):
        x = cv2.imread(c["chemin"], cv2.IMREAD_UNCHANGED) if (c := self.c) else None
        if x is None: return None
        if x.ndim == 2: x = cv2.cvtColor(x, cv2.COLOR_GRAY2BGR)
        g, u, d, b = c.get("rogner") or (0, 0, 0, 0); h, w = x.shape[:2]; x = x[int(u * h):max(int(u * h) + 2, int((1 - b) * h)), int(g * w):max(int(g * w) + 2, int((1 - d) * w))]
        if x.dtype != np.uint8: x = (x / 257).astype(np.uint8)
        x = cv2.resize(x, (self.w, self.h), interpolation=cv2.INTER_AREA if x.shape[1] > self.w else cv2.INTER_CUBIC)
        if x.shape[2] == 4: self.masque = x[..., 3]; x = x[..., :3]
        return x.copy()

    def __call__(self):
        c = self.c
        if self.L is not None:
            x = next(self.L, None)
            if x is not None: self.der = x
        x = self.der
        if x is None: return None
        a = self.masque; fo = c.get("fond")
        if a is None:
            if fo == "personne": self.d = self.d or I.Detoureur(); a = self.d(x)
            elif fo == "sujet": a = sujet(x)
            elif fo == "couleur": x, a = cle_couleur(x, c.get("cle_couleur") or (0, 0, 255), c.get("tolerance", 40))
            else: a = np.full(x.shape[:2], 255, np.uint8)
            if c["genre"] == "image": self.masque = a; self.der = x
        r = c.get("coins", 0)
        if r > .01:
            h, w = a.shape; q = int(min(h, w) * .5 * r); m = np.zeros_like(a); cv2.rectangle(m, (q, 0), (w - q, h), 255, -1); cv2.rectangle(m, (0, q), (w, h - q), 255, -1)
            for p in ((q, q), (w - q - 1, q), (q, h - q - 1), (w - q - 1, h - q - 1)): cv2.circle(m, p, q, 255, -1, cv2.LINE_AA)
            a = cv2.multiply(a, m, scale=1 / 255.)
        if c.get("masque") in X.MASQUES: a = cv2.multiply(a, X.masque(c["masque"], a.shape[1], a.shape[0], round(c.get("masque_doux", 0), 2), bool(c.get("masque_inverse"))), scale=1 / 255.)
        if x.shape[0] > 8 and a.min() == 255: a = a.copy(); a[[0, -1]] = 0; a[:, [0, -1]] = 0
        return cv2.multiply(x, cv2.merge([a] * 3), scale=1 / 255.), a


VFX = I.ICI / "vfx"


@functools.lru_cache(1)
def infos_vfx():
    import json
    try: return json.loads((VFX / "vfx.json").read_text(encoding="utf-8"))
    except Exception: return {}


@functools.lru_cache(3)
def _vfx(nom, cote):
    """images du VFX, gardees compressees : 20 fois moins de memoire"""
    i = infos_vfx()[nom]
    return [cv2.imencode(".jpg", x, [cv2.IMWRITE_JPEG_QUALITY, 93])[1] for x in lecteur(str(VFX / (nom + ".mp4")), 0, i["images"], cote, cote, "scale=%d:%d" % (cote, cote), 25)]


@functools.lru_cache(8)
def nb_intro(nom): return len(list((I.ICI / "intros" / nom).glob("[0-9][0-9][0-9].webp")))


@functools.lru_cache(12)
def _intro(nom, k):
    x = cv2.imread(str(I.ICI / "intros" / nom / ("%03d.webp" % k)), cv2.IMREAD_UNCHANGED); a = x[..., 3]
    return cv2.multiply(x[..., :3], cv2.merge([a] * 3), scale=1 / 255.), a


TAILLES = dict(voiture=(1.5, .45), avion=(1.4, .55), diamant=(1.05, .65))


def dims(fmt, l):
    l = int(l) // 2 * 2; g = int(round(l * 16 / 9 / 2)) * 2
    if fmt == "1:1": return l, l
    if fmt == "4:5": return l, int(round(l * 5 / 8)) * 2
    return (l, g) if fmt == "9:16" else (g, l)


def valeur(c, prop, k):
    """valeur d'une propriete a l'image k du calque ; chaque cle dit si on la quitte et si on l'atteint en douceur"""
    L = sorted(c.get("cles", {}).get(prop) or [], key=lambda e: e[0])
    if not L: return float(c[prop])
    if k <= L[0][0]: return float(L[0][1])
    for u, v in zip(L, L[1:]):
        if k <= v[0]:
            t = (k - u[0]) / max(1, v[0] - u[0]); d = (u[2] if len(u) > 2 else "lisse") in ("lisse", "sort"); a = (v[2] if len(v) > 2 else "lisse") in ("lisse", "entre")
            t = t * t * (3 - 2 * t) if d and a else t * t if d else 1 - (1 - t) ** 2 if a else t
            return u[1] + (v[1] - u[1]) * t
    return float(L[-1][1])


@functools.lru_cache(16)
def _texte(genre, W, H, texte, sous, q):
    """titre / neon : calque plein cadre ramene a un tampon centre"""
    ref = titres.titre(W, H, texte, sous, 1.) if genre == "titre" else titres.neon(W, H, texte, "gauche", 40)
    ys, xs = np.flatnonzero(ref[1].max(1)), np.flatnonzero(ref[1].max(0))
    if not len(ys): return None
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    c, a = titres.titre(W, H, texte, sous, q) if genre == "titre" else titres.neon(W, H, texte, "gauche", q)
    return c[y0:y1, x0:x1].copy(), a[y0:y1, x0:x1].copy()


@functools.lru_cache(8)
def _nul(n): return np.zeros((n, n), np.uint8)


def tampon(c, k, W, H):
    """image du calque, largeur et hauteur a la taille 1"""
    g = c["genre"]
    if g == "vfx":
        i = infos_vfx()[c["nom"]]; d = max(W, H) * (1.0 if i["plein"] else .8)
        cote = min(960, int(np.ceil(d / 120.)) * 120); L = _vfx(c["nom"], cote); n = len(L)
        k = k % n if i["boucle"] else min(k, n - 1)
        # le noir est transparent, la lumiere s'ajoute
        return (cv2.imdecode(L[k], 1), _nul(cote)), d, d
    if g == "intro":
        d = min(W, H) * .95
        return _intro(c["nom"], min(max(0, int(k)), nb_intro(c["nom"]) - 1)), d, d
    if g == "forme": q = V.forme(c, W, H); return q, float(q[0].shape[1]), float(q[0].shape[0])
    if g == "spectre": q = V.spectre(c, k, W, H); return q, float(q[0].shape[1]), float(q[0].shape[0])
    if g in ("video", "image"): w, h = dims_video(c, W, H); return None, w, h
    if g == "objet":
        base = min(W, H * .95) * (.60 if W < H else .50)
        u, v = TAILLES.get(c["nom"], (1., 1.))
        i = int(k * .9 + 16 * (1 - np.exp(-k / 6.))) % 32
        return I._objet(c["nom"], i), base * u, base * u * v
    if g == "chrome":
        from . import textes
        mot = c["texte"].strip() or " "
        larg = (.94 if W < H else .62) * W * min(1., .42 + len(mot) * .115)
        ay = 26 * np.exp(-k / 5.) - 9 + 16 * np.sin(k / 24.)
        s = textes.chrome(mot, int(larg), float(ay), float(6 * np.sin(k / 9.)), (k / 26. + .1) % 1., c.get("teinte", "chrome"))
        h = 1.5 if W < H else 1.2
        q = (s[0].shape[1], max(2, int(s[0].shape[0] * h)))
        s = (cv2.convertScaleAbs(cv2.resize(s[0], q, interpolation=cv2.INTER_CUBIC), alpha=1.5), cv2.resize(s[1], q, interpolation=cv2.INTER_LINEAR))
        return s, float(q[0]), float(q[1])
    q = min(1., k / 75.) if g == "titre" else min(k, 40 + k % 25)
    s = _texte(g, W, H, c["texte"], c.get("sous", "") if g == "titre" else "", round(q, 3) if g == "titre" else int(q))
    if s is None: return None, .3 * W, .1 * H
    if g == "neon": s = (s[0][..., [0, 2, 1]].copy(), s[1])          # le neon d'origine est orange : ici il est vert
    return s, float(s[0].shape[1]), float(s[0].shape[0])


def boite(c, W, H):
    if c["genre"] == "reglage": return [1., 1.]
    if c["genre"] == "texte":
        w, h = T2.boite(W, H, c); return [round(w / W, 4), round(h / H, 4)]
    _, w, h = tampon(c, 40, W, H)
    if c["genre"] == "chrome": w *= .96; h *= .8
    return [round(w / W, 4), round(h / H, 4)]


def _coller(img_hw, spr, x, y, larg, rot, op, M):
    c, a = spr; H, W = img_hw; k = max(.01, larg / c.shape[1])
    if k < .7:
        c = cv2.resize(c, (max(1, int(c.shape[1] * k)), max(1, int(c.shape[0] * k))), interpolation=cv2.INTER_AREA)
        a = cv2.resize(a, (c.shape[1], c.shape[0]), interpolation=cv2.INTER_AREA); k = 1.
    t = np.deg2rad(rot); co, si = np.cos(t) * k, np.sin(t) * k
    A = np.array([[co, -si, x], [si, co, y], [0, 0, 1.]]) @ np.array([[1, 0, -c.shape[1] / 2.], [0, 1, -c.shape[0] / 2.], [0, 0, 1.]])
    if M is not None: A = M @ A
    c, a = cv2.warpAffine(c, A[:2], (W, H)), cv2.warpAffine(a, A[:2], (W, H))
    return (cv2.convertScaleAbs(c, alpha=op), cv2.convertScaleAbs(a, alpha=op)) if op < 1 else (c, a)


class Scene:
    def __init__(self, calques, W, H, ips=25):
        self.ips = ips
        libre = lambda c: c["genre"] in ("video", "image") and not c["derriere"] and not c["suivi"]      # pas touches par les effets du plan
        self.libres = [c for c in calques if libre(c)]
        self.fond = [c for c in calques if c["genre"] in OBJ and not libre(c)]
        self.dessus = [c for c in calques if c["genre"] not in OBJ]
        self.W, self.H, self.t, self.d, self.inv, self.pistes, self.etats = W, H, None, None, {}, {}, {}

    def avant_effets(self, img, f):
        L = [c for c in self.fond if c["a"] <= f < c["b"]]
        if not L: self.t = self.d = None; return img
        return self._poser(img, f, L)

    def _poser(self, img, f, L):
        W, H = self.W, self.H
        m = M = None
        if any(c["derriere"] or c["suivi"] for c in L):
            self.d = self.d or I.Detoureur(); m = self.d(img)
        if any(c["suivi"] for c in L):
            if self.t is None: self.t = I.Suivi(); self.inv = {}
            M = self.t(img, m)
        r = img
        for c in L:
            kf = f - c["a"]; k = int(kf); reste = int(c["b"] - 1 - f + .999); an = V.animer(c, kf, c["b"] - c["a"], W, H); tr = V.trajet(c, kf)
            spr, w, h = tampon(c, k, W, H); vid = c["genre"] in ("video", "image")
            if vid:
                if c["id"] not in self.pistes: self.pistes[c["id"]] = Piste(c, W, H, f, self.ips)
                spr = self.pistes[c["id"]]()
                if spr is None: continue
            z = 1. if vid or c.get("anim_e") else 1. if c["genre"] in ("vfx", "intro") else max(.02, I.ressort(k)); z = .55 + .45 * z if c["genre"] == "chrome" else z
            op = valeur(c, "opacite", kf) * an[4]
            if c["genre"] == "vfx": op *= min(1., (reste + 1) / 5.)
            elif reste < 3 and c["genre"] != "intro" and not vid and not c.get("anim_s"): z *= (.35, .75, .95)[reste]
            z *= max(.02, valeur(c, "taille", kf)) * an[2] * tr[2]
            N = None
            if c["suivi"]:
                if c["id"] not in self.inv: self.inv[c["id"]] = np.linalg.inv(M)
                N = M @ self.inv[c["id"]]
            y = (valeur(c, "y", kf) + tr[1]) * H + an[1] + (np.sin(kf / 8.) * H * .006 if c["genre"] == "objet" and not tr[1] else 0)
            cc, a = _coller((H, W), spr, (valeur(c, "x", kf) + tr[0]) * W + an[0], y, w * z, valeur(c, "rot", kf) + an[3] + tr[3], op, N)
            p = (max(1, W // 8), max(1, H // 8))
            lueur = cv2.resize(cv2.GaussianBlur(cv2.resize(cc, p, interpolation=cv2.INTER_AREA), (0, 0), W / 8 * .07), (W, H))
            if c.get("melange") in V.MELANGES or vid and not c.get("fond"):
                fond = V.fondre(r, cc, a, c.get("melange"))
                if c["derriere"]: mm = cv2.merge([m] * 3); fond = cv2.add(cv2.multiply(fond, cv2.bitwise_not(mm), scale=1 / 255.), cv2.multiply(img, mm, scale=1 / 255.))
                r = fond; continue
            if c["genre"] == "vfx":
                fond = cv2.addWeighted(cv2.add(r, cc), 1, lueur, .35, 0)
                if c["derriere"]:
                    mm = cv2.merge([m] * 3)
                    fond = cv2.add(cv2.multiply(fond, cv2.bitwise_not(mm), scale=1 / 255.), cv2.multiply(cv2.addWeighted(img, 1, lueur, .22, 0), mm, scale=1 / 255.))
                r = fond; continue
            omb = cv2.resize(cv2.GaussianBlur(cv2.resize(a, p, interpolation=cv2.INTER_AREA), (0, 0), W / 8 * .025), (W, H))
            fond = cv2.multiply(r, cv2.merge([cv2.bitwise_not(cv2.convertScaleAbs(np.roll(omb, int(H * .012), 0), alpha=.55))] * 3), scale=1 / 255.)
            fond = cv2.addWeighted(fond, 1, lueur, .1 if vid else .55, 0)
            fond = cv2.add(cv2.multiply(fond, cv2.merge([cv2.bitwise_not(a)] * 3), scale=1 / 255.), cc)
            if c["derriere"]:
                mm = cv2.merge([m] * 3)
                fond = cv2.add(cv2.multiply(fond, cv2.bitwise_not(mm), scale=1 / 255.),
                               cv2.multiply(cv2.addWeighted(img, 1, lueur, .16, 0), mm, scale=1 / 255.))
            r = fond
        return r

    def apres_effets(self, img, f):
        W, H = self.W, self.H; L = [c for c in self.libres if c["a"] <= f < c["b"]]
        if L: img = self._poser(img, f, L)
        for c in self.dessus:
            if not c["a"] <= f < c["b"]: continue
            kf = f - c["a"]; k = int(kf)
            if c["genre"] == "reglage":                      # agit sur tout ce qui est dessous
                x = E.etalonner(img, 60., 200., c["style"], f, c["force"]) if c.get("force", 0) > .01 and c.get("style", "naturel") != "naturel" else img
                if c.get("couleur"): x = E.couleur_main(x, c["couleur"], k)
                for i, q in enumerate(c.get("effets") or []):
                    if E2 and q["nom"] in E2.EFFETS: x = E2.effet(q["nom"], np.ascontiguousarray(x), k, c["b"] - c["a"], q["force"], 7, self.etats.setdefault((c["id"], i), {}))
                o = valeur(c, "opacite", k); img = x if o > .995 else cv2.addWeighted(x, o, img, 1 - o, 0); continue
            if c["genre"] == "neon" and k in (2, 3): continue
            if c["genre"] == "texte":
                q = T2.rendre(W, H, c, k, c["b"] - c["a"])
                if q is None: continue
                spr = q; w, h = q[0].shape[1], q[0].shape[0]
            else: spr, w, h = tampon(c, k, W, H)
            if spr is None: continue
            an = V.animer(c, kf, c["b"] - c["a"], W, H); tr = V.trajet(c, kf)
            op = valeur(c, "opacite", kf) * an[4] * (1. if c.get("anim_s") or c["genre"] in ("forme", "spectre") else min(1., (c["b"] - f) / 3.))
            q = _coller((H, W), spr, (valeur(c, "x", kf) + tr[0]) * W + an[0], (valeur(c, "y", kf) + tr[1]) * H + an[1], w * max(.02, valeur(c, "taille", kf)) * an[2] * tr[2], valeur(c, "rot", kf) + an[3] + tr[3], op, None)
            img = V.fondre(img, *q, c["melange"]) if c.get("melange") in V.MELANGES else E.poser(img, q)
        return img


def lire_plan(s, n, de, fin, w, h, filtre, v, ra, fps):
    """les images de..fin du plan, dans le bon sens"""
    ch, hdr = s["chemin"], s["hdr"]
    if s.get("fige"):
        im = next(lecteur(ch, s["t"], 1, w, h, filtre, fps, hdr), None)
        if im is None: return
        for _ in range(de, fin): yield im.copy()
        return
    if s.get("inverse"):                                  # par petits blocs, pour ne jamais tout garder en memoire
        T = temps_source(s["t"], n, v, None, fps)[::-1]; k = de
        while k < fin:
            q = min(24, fin - k); L = [x.copy() for x in lire_vitesse(ch, float(T[k + q - 1]), q, w, h, filtre, v, None, hdr, fps)]
            if not L: return
            L += [L[-1]] * (q - len(L)); yield from L[::-1]; k += q
        return
    if fin - de == 1: yield from lecteur(ch, float(temps_source(s["t"], n, v, ra, fps)[min(de, n - 1)]), 1, w, h, filtre, fps, hdr)
    elif (de or fin < n) and not ra: yield from lire_vitesse(ch, s["t"] + de * v / fps, fin - de, w, h, filtre, v, None, hdr, fps)
    else: yield from itertools.islice(lire_vitesse(ch, s["t"], n, w, h, filtre, v, ra, hdr, fps), de, fin)


MEMOIRE = ("trainees", "echos", "fantome", "clones", "strobo_ralenti", "surveillance", "triptyque")


def nu(s, calques, ips=25):
    """plan sans rien a calculer : ffmpeg peut le lire tout seul"""
    return bool(s.get("chemin")) and s["genre"] == "plan" and not calques and s["entree"] == "sec" and not s["sortie"] and not s.get("dedans") and not s.get("effets") and not s.get("couleur") and s["force"] <= .01 and not s.get("lumieres") and not s.get("fuite") \
        and not s["pulses"] and not s["pousse"] and not s.get("lut") and not s.get("miroir") and not s.get("tourner") and not s.get("stable") and not s.get("cles") and not s.get("fige") and not s.get("inverse") and not s.get("rampe") and abs(s.get("vitesse", 1.) - 1) < .001 and (s.get("remplir") or "couper") == "couper"


def images(s, calques, W, H, reg, fps=25, seule=None, de=0, nb=None, amorce=True, ips=25):
    """toutes les images du plan, ou une seule (numero absolu). ips : images par seconde rendues (les effets restent cales sur 25)"""
    if de and amorce and any(q["nom"] in MEMOIRE for q in s.get("effets") or []):       # ces effets se souviennent des images d'avant
        m = min(de, 18); yield from itertools.islice(images(s, calques, W, H, reg, fps, None, de - m, None if nb is None else nb + m, False), m, None); return
    sc = Scene(calques, W, H, ips); r = ips / 25.
    n = s["b"] - s["a"]
    if ips == 25: J = [k for k in ((seule - s["a"],) if seule is not None else range(de, n if nb is None else min(n, de + nb)))]
    else: J = [j / r - s["a"] for j in range(int(np.ceil(s["a"] * r - 1e-6)), int(np.ceil(s["b"] * r - 1e-6)))]
    if s["genre"] == "fin" or not s.get("chemin"):
        noir = np.zeros((H, W, 3), np.uint8)
        for k in J: yield sc.apres_effets(sc.avant_effets(noir, s["a"] + k), s["a"] + k)
        return
    if not J: return
    filtre, ow, oh, finir = X.cadrage(s, W, H)
    v, ra = s.get("vitesse", 1.), s.get("rampe"); etats = [{} for _ in s.get("effets") or []]
    if ips == 25: src = lire_plan(s, n, J[0], J[-1] + 1, ow, oh, filtre, v, ra, 25)
    else: src = lire_plan(dict(s, t=s["t"] + J[0] / 25. * v), len(J), 0, len(J), ow, oh, filtre, v, ra, ips)
    stab = X._chemin(s["chemin"], round(s["t"], 4), int(np.ceil(n * v)) + 1, s["hdr"], s["w"], s["h"], round(s["stable"], 2)) if s.get("stable", 0) > .01 and not s.get("fige") else None
    TS = (temps_source(0, n, v, ra, 25) * 25)[::-1 if s.get("inverse") else 1] if stab else None
    m = min(int(s.get("duree_entree", .5) * 25), n) if s["entree"] in X.DOUBLES and s.get("avant") else 0
    A = None
    if m and J[0] < m:
        z = s["avant"]; A = images(z, [], W, H, reg, fps, None if seule is None else z["a"] + J[0], min(J[0], m - 1) if seule is None and ips == 25 else 0, None, False, ips)
    f = None
    for kf, im in zip(J, src):
        k = int(kf + 1e-6); f = s["a"] + kf; fi = s["a"] + k
        im = finir(im, kf)
        if stab: im = X.stabiliser(im, stab, float(np.interp(kf, np.arange(n), TS)), X.part(s, W, H))
        d = X.cle(s, "tourner", kf, s.get("tourner", 0))
        if s.get("miroir") or d: im = X.tourner(im, d, s.get("miroir"))
        if s.get("lut"): im = X.lut(im, s["lut"], s.get("lut_force", 1.))
        im = np.ascontiguousarray(im)
        im = rendu.une(s, fi, sc.avant_effets(im, f if ips != 25 else fi), W, H, reg, fps)
        if E2:
            for q, et in zip(s.get("effets") or [], etats):
                if q["nom"] in E2.EFFETS: im = E2.effet(q["nom"], np.ascontiguousarray(im), k, n, q["force"], s["graine"], et)
            if s["entree"] in E2.ENTREES and not (reg["flash_doux"] and s["entree"] in ("glitch_dur", "flash_photo")) and k < E2.ENTREES[s["entree"]][1]: im = E2.entree(s["entree"], np.ascontiguousarray(im), k, n, s["graine"])
            if s["sortie"] in E2.SORTIES and n - 1 - k < E2.SORTIES[s["sortie"]][1]: im = E2.sortie(s["sortie"], np.ascontiguousarray(im), n - 1 - k, n, s["graine"])
        if A is not None and kf < m:
            q = next(A, None)
            if q is not None: im = X.melanger(s["entree"], q, np.ascontiguousarray(im), (kf + 1) / (m + 1))
        der = sc.apres_effets(im, f if ips != 25 else fi); yield der; f = kf
    if f is None or f < J[-1]:
        for kf in J if f is None else [k for k in J if k > f]: yield np.zeros((H, W, 3), np.uint8) if f is None else der.copy()       # jamais d'eclair noir en fin de video


# ------------------------------------------------------------ taches (processus separes)
def _jpeg(im, q=82): return cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()


def tache_plan(s, calques, W, H, reg, sortie, de=0, nb=None):
    cv2.setNumThreads(1); L = None
    if nu(s, calques):                                    # lecture directe, plusieurs fois plus rapide
        n = s["b"] - s["a"]; fin = n if nb is None else min(n, de + nb); filtre, ow, mir = rendu.recadrage(s, W, H)
        if not mir and fin > de:
            q = subprocess.run(V.direct(s["chemin"], s["t"] + de / 25., fin - de, filtre, 25, s["hdr"], (",format=yuvj420p", ["-c:v", "mjpeg", "-q:v", "4", "-f", "mjpeg", "-"])), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
            L = [b"\xff\xd8" + x for x in q.split(b"\xff\xd8\xff")[1:]]; L = [x[:2] + b"\xff" + x[2:] for x in L]
            if len(L) != fin - de: L = None
    if L is None: L = [_jpeg(im) for im in images(s, calques, W, H, reg, de=de, nb=nb)]
    t = sortie + ".%d.tmp" % os.getpid()
    with open(t, "wb") as g:
        g.write(struct.pack("<I", len(L)))
        for j in L: g.write(struct.pack("<I", len(j))); g.write(j)
    os.replace(t, sortie)
    return True


def tache_image(s, calques, W, H, reg, f):
    cv2.setNumThreads(1)
    return _jpeg(next(images(s, calques, W, H, reg, seule=f)), 80)


def tache_export(s, calques, W, H, reg, sortie, rapide=False, ips=25):
    cv2.setNumThreads(1); r = ips / 25.; n = int(np.ceil(s["b"] * r - 1e-6)) - int(np.ceil(s["a"] * r - 1e-6))
    if n < 1: return 0
    if nu(s, calques):
        filtre, ow, mir = rendu.recadrage(s, W, H)
        if not mir and subprocess.run(V.direct(s["chemin"], s["t"], n, filtre, ips, s["hdr"], (",scale=out_color_matrix=bt709:out_range=tv", ["-r", str(ips)] + V.codec(min(W, H), rapide, ips) + [sortie])), stderr=subprocess.DEVNULL).returncode == 0: return n
    e = V.encodeur(sortie, W, H, ips, rapide); k = 0
    for im in images(s, calques, W, H, reg, ips=ips):
        e.stdin.write(cv2.cvtColor(np.ascontiguousarray(im), cv2.COLOR_BGR2RGB).data); k += 1
    e.stdin.close()
    if e.wait() or not k: raise RuntimeError("encodage rate")
    return k


def tache_suivi(s, W, H, reg, k0, x, y, rayon):
    """suit un point de l'image nue du plan, vers l'avant puis vers l'arriere"""
    cv2.setNumThreads(1); s = dict(s, entree="sec", sortie=None, dedans=None, effets=[], force=0., couleur=None, lumieres=[], pulses=[], lut=None)
    A, pa = V.suivre(images(s, [], W, H, reg, de=k0), x, y, rayon); B = []
    if k0 > 1: B, _ = V.suivre(iter([im.copy() for im in images(s, [], W, H, reg, de=max(0, k0 - 200), nb=k0 - max(0, k0 - 200) + 1)][::-1]), x, y, rayon)
    return [[k0 - b[0]] + b[1:] for b in B[:0:-1]] + [[k0 + a[0]] + a[1:] for a in A], pa


def tache_coupes(ch, duree, hdr):
    """coupes et flashs d'un clip, a l'image pres. Aucune image n'est gardee."""
    cv2.setNumThreads(1); av = ah = None; D, L = [], []
    for im in lecteur(ch, 0, int(min(duree, 420) * 25), 128, 128, "scale=128:128", 25, hdr):
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY); h = cv2.calcHist([im], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3).ravel(); h /= h.sum()
        D.append(0. if av is None else float(cv2.absdiff(g, av).mean()) / 60 + float(np.sqrt(max(0, 1 - np.sqrt(h * ah).sum())))); L.append(float(g.mean())); av, ah = g, h
    D, L = np.array(D), np.array(L); C = [0]; fl = []
    for i in range(1, len(D)):
        v = np.r_[D[max(0, i - 8):i], D[i + 1:i + 9]]; m = np.median(v) if len(v) else 0
        if D[i] > .42 and D[i] > m * 2.4 + .16 and D[i] >= D[max(0, i - 2):i + 3].max() and i - C[-1] >= 4: C.append(i); fl.append(bool(L[i] > 170 and L[i] > L[max(0, i - 6):i].mean() + 60 or L[i:i + 2].max() > 215))
    return C, [False] + fl, len(D)


def tache_visuel(ch):
    from .rushs import analyser
    cv2.setNumThreads(1)
    return analyser(ch, None)


def tache_calage(B, ch):
    from .rythme import caler
    return caler(B, ch)


def tache_place(s, c, W, H, f):
    """position automatique : l'objet depasse derriere l'artiste sans etre cache"""
    cv2.setNumThreads(1)
    if not s.get("chemin"): return .5, .35
    filtre, ow, mir = rendu.recadrage(s, W, H)
    im = next(lecteur(s["chemin"], s["t"] + (f - s["a"]) / 25., 1, ow, H, filtre, 25, s["hdr"]), None)
    if im is None: return .5, .35
    if mir: im = E.cotes_miroir(im, W, H)
    m = I.Detoureur()(im)
    _, w, h = tampon(c, 40, W, H)
    if c["genre"] == "chrome":
        x, y, _ = I._place(m, w * .92, h * .8, .30, np.linspace(max(.13, h * .5 / H + .02), .56, 15), (.5,))
    else:
        x, y, _ = I._place(m, w * .8, h * .8, .16, np.linspace(.16, .62, 12), (.26, .32, .68, .74) if W < H else (.2, .28, .72, .8))
    return float(x), float(y)


# ------------------------------------------------------------ vignettes du menu
def _decor(T, graine):
    """image de secours : rue de nuit floue + voiture, quand il n'y a pas encore de rush"""
    r = np.random.default_rng(graine); im = np.zeros((T, T, 3), np.uint8); im[:] = (26, 14, 9)
    for _ in range(26):
        c = [(40, 140, 255), (60, 90, 255), (210, 190, 60), (150, 200, 255)][r.integers(4)]
        q = np.zeros_like(im); cv2.circle(q, (int(r.random() * T), int(T * (.12 + .5 * r.random()))), int(T * (.02 + .05 * r.random())), c, -1, cv2.LINE_AA)
        im = cv2.add(im, cv2.convertScaleAbs(q, alpha=.55))
    im = cv2.GaussianBlur(im, (0, 0), T / 90.)
    o = "voiture" if graine % 2 else "couronne"
    if I.objet_de({"voiture": "🚗", "couronne": "👑"}[o]):
        c, a = _coller((T, T), I._objet(o, 5 + graine), T * .5, T * .6, T * .95 if o == "voiture" else T * .62, 0, 1, None)
        im = E.poser(im, (c, a))
    return im


def lire_source(ch, s0, nb, l, w, h, hdr, pret):
    """secondes s0.. de la video, nues et entieres, d'un seul ffmpeg. pret(i, octets) des que la seconde i est la"""
    k = l / min(w, h); a, b = max(2, int(round(w * k / 2)) * 2), max(2, int(round(h * k / 2)) * 2); D = b"\xff\xd8\xff"; L, buf, i = [], b"", 0
    p = subprocess.Popen(V.direct(ch, s0, 25 * nb, "scale=%d:%d:flags=bilinear,setsar=1" % (a, b), 25, hdr, (",format=yuvj420p", ["-c:v", "mjpeg", "-q:v", "4", "-f", "mjpeg", "-"])), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    def donner():
        nonlocal i, L
        pret(s0 + i, struct.pack("<I", len(L)) + b"".join(struct.pack("<I", len(x)) + x for x in L)); i += 1; L = []
    try:
        while True:
            q = p.stdout.read1(1 << 18); buf += q
            while (j := buf.find(D, 3)) > 0:
                L.append(buf[:j]); buf = buf[j:]
                if len(L) == 25: donner()
            if not q: break
        if buf: L.append(buf)
        if L and i < nb: donner()
    finally: p.stdout.close(); p.kill(); p.wait()


def lut3d(c, noir, blanc):
    """toute la couleur d'un plan en 33 x 33 x 33, rouge le plus rapide"""
    v = np.round(np.linspace(0, 255, 33)).astype(np.uint8); b, g, r = np.meshgrid(v, v, v, indexing="ij"); im = np.dstack([b.reshape(33, -1), g.reshape(33, -1), r.reshape(33, -1)])
    if c.get("lut"): im = X.lut(im, c["lut"], c.get("lut_force", 1.))
    im = E.etalonner(im, noir, blanc, c.get("style", "naturel"), 0, c.get("force", 0.), True)
    if c.get("couleur"): im = E.couleur_main(im, dict(c["couleur"], nettete=0, vignette=0, grain=0))
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB).tobytes()


def tache_sprite(c, W, H, sortie):
    """images d'un calque sans sa position, avec transparence"""
    cv2.setNumThreads(1); g = c["genre"]; n = c["b"] - c["a"]; F = []; boucle = 0; w, h = W * .5, H * .1
    if g == "image": p = Piste(c, W, H, c["a"]); F = [p()]; w, h = dims_video(c, W, H)
    elif g == "objet": F = [I._objet(c["nom"], i) for i in range(32)]; boucle = 1; _, w, h = tampon(c, 0, W, H)
    elif g == "texte":
        for k in range(0, min(n, 130), 2): F.append(T2.rendre(W, H, c, k, n))
        q = next((f for f in F if f is not None), None); w, h = (q[0].shape[1], q[0].shape[0]) if q else (w, h)
    else:
        for k in ([40] if g == "forme" else range(0, min(n, 260), 2)): f, w, h = tampon(c, k, W, H); F.append(f)
    L = []
    for f in F:
        if f is None: f = (np.zeros((4, 4, 3), np.uint8), np.zeros((4, 4), np.uint8))
        x, a = f; m = 640 / max(x.shape[:2])
        if g == "vfx": a = x.max(2)                       # le noir est transparent
        if m < 1: q = (max(1, int(x.shape[1] * m)), max(1, int(x.shape[0] * m))); x, a = cv2.resize(x, q, interpolation=cv2.INTER_AREA), cv2.resize(a, q, interpolation=cv2.INTER_AREA)
        y = np.clip(x.astype(np.float32) * 255 / np.maximum(a, 1)[..., None], 0, 255).astype(np.uint8); L.append(cv2.imencode(".webp", np.dstack([y, a]), [cv2.IMWRITE_WEBP_QUALITY, 88])[1].tobytes())
    t = sortie + ".%d.tmp" % os.getpid()
    with open(t, "wb") as z:
        z.write(struct.pack("<IffI", len(L), w / W, h / H, boucle))
        for j in L: z.write(struct.pack("<I", len(j))); z.write(j)
    os.replace(t, sortie)


def tache_mesurer(ch, infos):
    from . import style
    return style.mesurer(ch, infos)


def tache_regler(sources, cible, force):
    from . import style
    cv2.setNumThreads(1); L = [x for ch, t, hdr in sources for x in lecteur(ch, t, 1, 64, 64, "scale=64:64", 25, hdr)]
    return style.regler(L, cible, force) if L else None


def tache_look(x, sources, sortie, T=150):
    cv2.setNumThreads(1); im = None
    if sources:
        ch, t, hdr, cx, cy, w, h = sources[0]; q = min(w, h); im = next(lecteur(ch, t, 1, T, T, "crop=%d:%d:%d:%d,scale=%d:%d" % (q, q, min(max(cx * w - q / 2, 0), w - q), min(max(cy * h - q * .42, 0), h - q), T, T), 25, hdr), None)
    im = im if im is not None else _decor(T, 1); im = E.etalonner(im, float(np.median(im)), float(np.percentile(im, 98)), x.get("style", "naturel"), 3, x.get("force", 0.))
    if x.get("couleur"): im = E.couleur_main(im, x["couleur"])
    t = sortie + ".%d.jpg" % os.getpid(); cv2.imwrite(t, im, [cv2.IMWRITE_JPEG_QUALITY, 88]); os.replace(t, sortie); return True


def tache_apercu_modele(s, calques, W, H, reg, f, sortie):
    cv2.setNumThreads(1); im = None
    if s.get("chemin"): im = next(images(s, calques, W, H, reg, seule=f), None)
    if im is None:
        d = cv2.resize(_decor(max(W, H), 2), (max(W, H),) * 2)[:H, :W].copy(); sc = Scene(calques, W, H); im = E.etalonner(sc.avant_effets(d, f), 40., 210., s["style"], 3, s["force"])
        if s.get("couleur"): im = E.couleur_main(im, s["couleur"])
        im = sc.apres_effets(im, f)
    t = sortie + ".%d.jpg" % os.getpid(); cv2.imwrite(t, np.ascontiguousarray(im), [cv2.IMWRITE_JPEG_QUALITY, 86]); os.replace(t, sortie); return True


def tache_vignette(art, sources, sortie, T=200):
    """webp anime 160 px d'un article du menu, joue sur les images de l'utilisateur"""
    from PIL import Image
    cv2.setNumThreads(1)
    ims = []
    for i in range(2):
        im = None
        if i < len(sources):
            ch, t, hdr, cx, cy, w, h = sources[i]
            q = min(w, h); x = min(max(cx * w - q / 2, 0), w - q); y = min(max(cy * h - q * .42, 0), h - q)
            im = next(lecteur(ch, t, 1, T, T, "crop=%d:%d:%d:%d,scale=%d:%d" % (q, q, x, y, T, T), 25, hdr), None)
        ims.append(im if im is not None else _decor(T, i + 1))
    A, B = ims; ty, v = art["type"], art["valeur"]
    P = dict(noir=float(np.median(B)), blanc=float(np.percentile(B, 98)), style="nuit", force=.75, fuite=False, lumieres=[], pousse=1, graine=3, pulses=[], calques=[],
             genre="plan", entree="sec", sortie=None, dedans=None)
    if P["noir"] < 72 and P["blanc"] > 165: P["force"] = .38
    reg = dict(flash_doux=False, rap=[]); L = []; N = 24; etat = {}
    calq = dict(id="v", a=0, b=99, x=.5, y=.5, taille=1., rot=0, opacite=1., derriere=False, suivi=False, cles={}, texte="IMPACT", sous="", nom=v, teinte="chrome")
    for k in range(N):
        if ty in ("entree", "sortie", "genre"):
            c = 8 if ty != "sortie" else 13
            a = dict(P, a=0, b=c, sortie=v if ty == "sortie" else ("glisse" if v == "glisse" else None))
            b = dict(P, a=c, b=N, entree=v if ty == "entree" else ("flash" if ty == "sortie" and v != "glisse" else "glisse" if ty == "sortie" else "sec"))
            if ty == "entree" and v in X.DOUBLES:
                p = min(1., max(0., (k - 5) / 13)); a, b = (cv2.resize(np.ascontiguousarray(q), (T, T)) for q in (A, B)); L.append(Image.fromarray(cv2.cvtColor(cv2.resize(X.melanger(v, a, b, p), (160, 160), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))); continue
            nv = E2 and v in (E2.ENTREES if ty == "entree" else E2.SORTIES if ty == "sortie" else ())
            if nv:
                if ty == "entree":
                    x = rendu.une(dict(P, a=0, b=c, sortie=None), k, A, T, T, reg, 25) if k < c else E2.entree(v, rendu.une(dict(P, a=c, b=N, entree="sec"), k, B, T, T, reg, 25), k - c, N - c, 3) if k - c < E2.ENTREES[v][1] else rendu.une(dict(P, a=c, b=N), k, B, T, T, reg, 25)
                else:
                    x = rendu.une(dict(P, a=0, b=c), k, A, T, T, reg, 25) if k < c else rendu.une(dict(P, a=c, b=N), k, B, T, T, reg, 25)
                    if k < c and c - 1 - k < E2.SORTIES[v][1]: x = E2.sortie(v, x, c - 1 - k, c, 3)
                L.append(Image.fromarray(cv2.cvtColor(cv2.resize(np.ascontiguousarray(x), (160, 160), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))); continue
            if ty == "genre" and k >= c: b.update(genre="rx", a=c + (k - c) // 3 * 3, b=N)
            x = rendu.une(a, k, A, T, T, reg, 25) if k < c else rendu.une(b, k, B if ty != "genre" or (k - c) // 3 % 2 == 0 else A, T, T, reg, 25)
        else:
            s = dict(P, a=0, b=N, pousse=0)
            if ty == "dedans" and v: s.update(dedans=v)
            if ty == "style": s.update(style=v, force=0. if v == "naturel" else max(P["force"], .8 if v != "nuit" else P["force"]))
            if ty == "lumiere": s.update(lumieres=[v])
            if ty in ("vfx", "intro"):
                x = E.expo(rendu.une(dict(s, style="nuit"), k, B, T, T, reg, 25), .6)
                if ty == "vfx": i = infos_vfx()[v]; q = cv2.imdecode(_vfx(v, 240)[int(k * i["images"] / N)], 1); x = cv2.add(x, cv2.resize(q, (T, T)))
                else: x = E.poser(E.flou(x, T / 26.), _coller((T, T), _intro(v, int(k * (nb_intro(v) - 1) / (N - 1))), T / 2, T / 2, T * .95, 0, 1, None))
            elif ty == "effet":
                M = np.float32([[1.06, 0, -T * .03 + 5 * np.sin(k / 24 * 6.283)], [0, 1.06, -T * .03]])          # petit mouvement, sinon les trainees ne se voient pas
                x = E2.effet(v, cv2.warpAffine(rendu.une(s, k, B, T, T, reg, 25), M, (T, T)), k, N, .85, 3, etat)
            elif ty == "texte":
                x = E.expo(E.flou(rendu.une(dict(s, style="nuit"), k, B, T, T, reg, 25), T / 26.), .5)
                c = dict(calq, contour=0., ombre=0., fond_texte=None, couleur2=None, animation="aucune", alignement="centre"); c.update(T2.PRESETS[v]); c.update(genre="texte", texte="Ton texte", x=.5, y=.5, taille=1., b=34)
                q = T2.rendre(T, T, c, k, 34); w, h = T2.boite(T, T, c)
                if q is not None: x = E.poser(x, _coller((T, T), q, T / 2, T / 2, q[0].shape[1] * min(1.6, T * .84 / max(w, h, 1)), 0, 1, None))
            elif ty in ("composition", "forme", "spectre"):
                x = E.expo(E.flou(rendu.une(dict(s, style="nuit"), k, B, T, T, reg, 25), T / 26.), .5); t = np.arange(32) / 32.
                if ty == "composition": f = k * art["fin"] / N; x = Scene(art["calques"], T, T).apres_effets(x, f)
                else:
                    c = dict(calq, genre=ty, forme=v, couleur=[118, 224, 46], couleur2=[240, 255, 230] if ty == "spectre" else None, bandes=32, l=.66, h=dict(ligne=.03, cercle=.6, triangle=.6, cadre=.6).get(v, .3), coins=.12, epaisseur=0, taille=1., anim_e=dict(nom="zoom", duree=8) if ty == "forme" else None,
                             niveaux=[(np.abs(np.sin(t * 9 + j * .5) * np.cos(t * 4 - j * .3)) * (.35 + .65 * np.exp(-(j % 8) / 4.)) + .06).clip(0, 1).tolist() for j in range(N)]); x = Scene([c], T, T).apres_effets(x, k)
            elif ty in ("objet", "chrome", "titre", "neon"):
                x = E.expo(E.flou(rendu.une(dict(s, style="nuit"), k, B, T, T, reg, 25), T / 26.), .5)
                c = dict(calq, genre=ty)
                if ty == "chrome": c.update(teinte=v)
                spr, w, h = tampon(c, 40, T, T)
                g = T * .9 / max(w, h)
                if ty == "objet": spr = I._objet(v, int(k * 32 / N))
                elif ty == "chrome": spr = tampon(c, 40 + 24 * np.pi * 2 * k / N, T, T)[0]
                elif ty == "neon" and k in (2, 3, 7): spr = None
                if spr is not None: x = E.poser(x, _coller((T, T), spr, T / 2, T / 2, w * g, 0, 1, None))
            else: x = rendu.une(s, k, B, T, T, reg, 25)
        L.append(Image.fromarray(cv2.cvtColor(cv2.resize(x, (160, 160), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)))
    t = sortie + ".%d.webp" % os.getpid()
    L[0].save(t, save_all=True, append_images=L[1:], duration=70, loop=0, quality=72, method=2)
    os.replace(t, sortie)
    return True
