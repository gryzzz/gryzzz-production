"""Incrustations 3D : objets et mots chromes places DERRIERE ou devant l'artiste, colles au decor."""
import functools, os, urllib.request
from pathlib import Path
import numpy as np, cv2

ICI = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("KIT_IMPACT_CACHE", Path.home() / ".cache" / "kit-impact"))
RVM = ("rvm_mobilenetv3_fp32.onnx", "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx", 14975696)

# emoji de Mixtape -> objet 3D
OBJETS = {}
for nom, em in dict(diamant="💎💍", couronne="👑🤴👸", voiture="🏎🚗🚘🚙🏁", billets="💸💵💰💶💷🤑🏦", pieces="🪙", flamme="🔥🌋🥵", coeur="❤♥💔💖💘💕🖤",
                    etoile="⭐🌟✨🌠", eclair="⚡🌩⛈", lune="🌙🌃🌕🌚", avion="✈🛫🛩", trophee="🏆🥇🏅", chaine="⛓🔗", montre="⌚⏰⏱🕒", telephone="📱📞☎",
                    globe="🌍🌎🌏🌐", cle="🔑🗝", rose="🌹🥀", musique="🎵🎶🎤🎧").items():
    for c in em: OBJETS[c] = nom


def objet_de(emoji):
    n = next((OBJETS[c] for c in emoji if c in OBJETS), None)
    return n if n and (ICI / "objets" / n / "00.webp").exists() else None


def preparer(dire=print):
    """telecharge une fois le modele de detourage (15 Mo) ; sans lui, tout passe devant"""
    f = CACHE / RVM[0]
    if f.exists() and f.stat().st_size == RVM[2]: return True
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        dire("     Premiere fois : je telecharge le detourage de l'artiste (15 Mo)")
        t = f.with_suffix(".part")
        import shutil
        with urllib.request.urlopen(RVM[1], timeout=60) as r, open(t, "wb") as g: shutil.copyfileobj(r, g)
        if t.stat().st_size != RVM[2]: raise OSError("fichier incomplet")
        t.replace(f); return True
    except Exception as e:
        # le Python de macOS n'a pas toujours ses certificats : curl prend le relais
        import subprocess
        if subprocess.call(["curl", "-sfL", "-m", "300", "-o", str(f), RVM[1]]) == 0 and f.stat().st_size == RVM[2]: return True
        dire("     (detourage indisponible : %s ; les objets passeront devant l'artiste)" % e)
        if f.exists() and f.stat().st_size != RVM[2]: f.unlink()
        return False


@functools.lru_cache(1)
def _session():
    f = CACHE / RVM[0]
    if not f.exists() or f.stat().st_size != RVM[2]: return None
    try:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 1; o.inter_op_num_threads = 1; o.log_severity_level = 3; o.enable_cpu_mem_arena = False; o.enable_mem_pattern = False
        return ort.InferenceSession(str(f), o, providers=["CPUExecutionProvider"])
    except Exception:
        return None


class Detoureur:
    def __init__(self): self.r = None
    def __call__(self, img):
        s = _session()
        h, w = img.shape[:2]
        if s is None: return np.zeros((h, w), np.uint8)
        k = 768. / max(h, w)
        p = cv2.resize(img, (int(w * k) // 4 * 4, int(h * k) // 4 * 4), interpolation=cv2.INTER_AREA)
        # rush de nuit : on ouvre les ombres, seulement pour le detourage
        x = cv2.cvtColor(p, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.
        x = np.power(x, .62).transpose(2, 0, 1)[None]
        for _ in range(3 if self.r is None else 1):
            r = self.r or [np.zeros((1, 1, 1, 1), np.float32)] * 4
            o = s.run(["pha", "r1o", "r2o", "r3o", "r4o"], dict(src=x, r1i=r[0], r2i=r[1], r3i=r[2], r4i=r[3], downsample_ratio=np.array([.5], np.float32)))
            self.r = o[1:]
        a = np.clip((o[0][0, 0] - .08) / .84, 0, 1)
        return cv2.resize((a * 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_LINEAR)


class Suivi:
    """mouvement de camera mesure sur le decor : l'objet reste accroche a la scene"""
    def __init__(self): self.g = None; self.M = np.eye(3)
    def __call__(self, img, matte):
        h, w = img.shape[:2]; k = 400. / max(h, w)
        g = cv2.equalizeHist(cv2.cvtColor(cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
        if self.g is not None:
            p = cv2.goodFeaturesToTrack(self.g, 160, .01, 7, mask=self.m)
            if p is not None and len(p) >= 12:
                q, ok, _ = cv2.calcOpticalFlowPyrLK(self.g, g, p, None, winSize=(21, 21), maxLevel=3)
                ok = ok.ravel() == 1
                if ok.sum() >= 10:
                    A, inl = cv2.estimateAffinePartial2D(p[ok], q[ok], ransacReprojThreshold=2.)
                    if A is not None and inl.sum() >= 8:
                        z = np.hypot(A[0, 0], A[1, 0])
                        if .9 < z < 1.1 and abs(A[0, 2]) < 40 and abs(A[1, 2]) < 40:
                            A = A.copy(); A[:, 2] /= k
                            self.M = np.vstack([A, [0, 0, 1]]) @ self.M
        self.g = g
        m = cv2.resize(matte, (g.shape[1], g.shape[0]), interpolation=cv2.INTER_AREA)
        self.m = cv2.erode(cv2.threshold(m, 40, 255, cv2.THRESH_BINARY_INV)[1], np.ones((9, 9), np.uint8))
        return self.M


@functools.lru_cache(40)
def _objet(nom, i):
    x = cv2.imread(str(ICI / "objets" / nom / ("%02d.webp" % i)), cv2.IMREAD_UNCHANGED)
    a = x[..., 3]
    return cv2.multiply(x[..., :3], cv2.merge([a] * 3), scale=1 / 255.), a


def ressort(k, n=9.):
    """0 -> 1 avec un leger depassement"""
    t = k / n
    return 1. if t > 2.6 else 1 - np.exp(-3.4 * t) * np.cos(4.6 * t)


def _place(matte, bw, bh, cible, ys, xs):
    """cherche l'endroit ou la part cachee par l'artiste est proche de `cible`"""
    h, w = matte.shape
    I = cv2.integral(matte) / 255.
    m = None
    for y in ys:
        for x in xs:
            x0, x1 = int(np.clip((x * w - bw / 2), 0, w)), int(np.clip(x * w + bw / 2, 0, w))
            y0, y1 = int(np.clip(y * h - bh / 2, 0, h)), int(np.clip(y * h + bh / 2, 0, h))
            c = (I[y1, x1] - I[y0, x1] - I[y1, x0] + I[y0, x0]) / max(1, (x1 - x0) * (y1 - y0))
            n = abs(c - cible) * (2.2 if c > cible else 1) + .10 * abs(y - .30)
            if m is None or n < m[0]: m = (n, x, y, c)
    return m[1], m[2], m[3]


def coller(img, spr, cx, cy, taille, M=None):
    """pose un calque premultiplie centre en (cx, cy), largeur = taille"""
    c, a = spr; h, w = img.shape[:2]; k = taille / c.shape[1]
    A = np.array([[k, 0, cx - c.shape[1] * k / 2], [0, k, cy - c.shape[0] * k / 2], [0, 0, 1.]])
    if M is not None: A = M @ A
    f = cv2.INTER_LINEAR
    if k < .7:
        c = cv2.resize(c, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); a = cv2.resize(a, (c.shape[1], c.shape[0]), interpolation=cv2.INTER_AREA)
        A = A @ np.diag([1 / k, 1 / k, 1.])
    return cv2.warpAffine(c, A[:2], (w, h), flags=f), cv2.warpAffine(a, A[:2], (w, h), flags=f)


class Scene:
    """incrustations d'un plan ; appelee sur l'image brute, avant les effets et l'etalonnage"""
    def __init__(self, s, W, H):
        self.s, self.W, self.H, self.d, self.t, self.pos = s, W, H, Detoureur(), Suivi(), {}

    def __call__(self, img, f):
        L = [e for e in self.s["inc"] if e["a"] <= f < e["b"]]
        if not L: self.t = Suivi(); return img
        from . import textes
        W, H = self.W, self.H; base = min(W, H * .95)
        m = self.d(img); M = self.t(img, m)
        avant = img
        for e in L:
            k = f - e["a"]; reste = e["b"] - 1 - f
            cle = (e["a"], e["nom"])
            z = max(.02, ressort(k)) * (1 + .004 * k)
            if e["genre"] == "chrome":
                long_ = len(e["nom"]); larg = (.94 if W < H else .62) * W * min(1., .42 + long_ * .115)
                ay = (e["sens"]) * (26 * np.exp(-k / 5.) - 9 + .55 * k)
                spr = textes.chrome(e["nom"], int(larg), float(ay), float(6 * np.sin(k / 9.)), (k / 26. + .1) % 1., e.get("teinte", "chrome"))
                # lettres hautes et bien eclairees : elles doivent se lire d'un coup d'oeil
                haut = 1.5 if W < H else 1.2
                q = (spr[0].shape[1], int(spr[0].shape[0] * haut))
                spr = (cv2.convertScaleAbs(cv2.resize(spr[0], q, interpolation=cv2.INTER_CUBIC), alpha=1.7 if self.s["force"] == 1 else 1.38), cv2.resize(spr[1], q, interpolation=cv2.INTER_LINEAR))
                th = larg * q[1] / q[0]
                if cle not in self.pos:
                    x, y, c = _place(m, larg * .92, th * .8, .30, np.linspace(max(.13, th * .5 / H + .02), .56, 15), (.5,))
                    self.pos[cle] = (x * W, y * H, np.linalg.inv(M), c < .75)
                z = .55 + .45 * z
            else:
                i = int(k * .9 + 16 * (1 - np.exp(-k / 6.))) % 32
                spr = _objet(e["nom"], i); larg = base * (.60 if W < H else .50) * dict(voiture=1.5, avion=1.4, diamant=1.05).get(e["nom"], 1.); th = larg * dict(voiture=.45, avion=.55, diamant=.65).get(e["nom"], 1.)
                if cle not in self.pos:
                    xs = (.24, .3, .7, .76) if W < H else (.2, .28, .72, .8)
                    x, y, c = _place(m, larg * .8, th * .8, .16, np.linspace(.16, .62, 12), xs)
                    self.pos[cle] = (x * W, y * H, np.linalg.inv(M), c < .7)
            px, py, inv, derriere = self.pos[cle]
            py += np.sin(k / 8.) * H * .006
            if reste < 3 and not e.get("coupe"): z *= (.35, .75, .95)[reste]
            c, a = coller(img, spr, px, py, larg * z, M @ inv)
            # halo de l'objet sur le decor + ombre portee : c'est ce qui le fait tenir dans l'image
            p = cv2.resize(c, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
            lueur = cv2.resize(cv2.GaussianBlur(p, (0, 0), W / 8 * .07), (W, H), interpolation=cv2.INTER_LINEAR)
            omb = cv2.resize(cv2.GaussianBlur(cv2.resize(a, (W // 8, H // 8), interpolation=cv2.INTER_AREA), (0, 0), W / 8 * .025), (W, H), interpolation=cv2.INTER_LINEAR)
            omb = np.roll(omb, int(H * .012), 0)
            fond = cv2.multiply(avant, cv2.merge([cv2.bitwise_not(cv2.convertScaleAbs(omb, alpha=.55))] * 3), scale=1 / 255.)
            fond = cv2.addWeighted(fond, 1, lueur, .55, 0)
            fond = cv2.add(cv2.multiply(fond, cv2.merge([cv2.bitwise_not(a)] * 3), scale=1 / 255.), c)
            if derriere:
                mm = cv2.merge([m] * 3)
                # leger reflet colore de l'objet sur les bords de l'artiste
                sujet = cv2.addWeighted(img, 1, lueur, .16, 0)
                fond = cv2.add(cv2.multiply(fond, cv2.bitwise_not(mm), scale=1 / 255.), cv2.multiply(sujet, mm, scale=1 / 255.))
            avant = fond
        return avant
