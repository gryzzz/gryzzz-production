"""Ce qui se passe entre la video et les effets : a l'envers, image figee, stabilisation, fond flou, miroir, LUT, transitions a deux images, masques."""
import functools, re
import numpy as np, cv2
from . import effets as E, rendu
from .rushs import lecteur

DOUBLES = dict(fondu="Fondu enchaîné", fondu_noir="Fondu au noir", fondu_blanc="Fondu au blanc", volet="Volet", poussee="Poussée", cercle="Cercle")
MASQUES = ("cercle", "rond", "losange", "coeur", "etoile", "bandes", "griffure")


# ---------------------------------------------------------------- cadrage
def cle(s, p, k, d):
    """valeur d'une image cle du plan"""
    L = (s.get("cles") or {}).get(p)
    if not L: return d
    from .studio import valeur
    return valeur(dict(cles={p: L}), p, k)


def cadrage(s, W, H):
    """filtre, largeur lue, hauteur lue, finition"""
    mode = s.get("remplir") or "couper"
    if mode == "couper" and any((s.get("cles") or {}).get(p) for p in ("z", "cx", "cy")):       # cadre anime : on lit plus grand et on decoupe a chaque image
        w, h = s["w"], s["h"]; b = max(W / w, H / h); zm = max([s["cadre"]["z"]] + [e[1] for e in s["cles"].get("z") or []]); q = b * min(zm, 1.7); q = min(q, max(b, 1.)); fw, fh = int(np.ceil(w * q / 2)) * 2, int(np.ceil(h * q / 2)) * 2

        def bouger(im, k):
            z = cle(s, "z", k, s["cadre"]["z"]); r = b * z / q; cw, ch = W / r, H / r; x = min(max(cle(s, "cx", k, s["cadre"]["cx"]) * fw, cw / 2), fw - cw / 2); y = min(max(cle(s, "cy", k, s["cadre"]["cy"]) * fh, ch / 2), fh - ch / 2)
            return cv2.warpAffine(im, np.float32([[r, 0, W / 2 - x * r], [0, r, H / 2 - y * r]]), (W, H), flags=cv2.INTER_LINEAR if r > .8 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        return "scale=%d:%d:flags=bicubic,setsar=1" % (fw, fh), fw, fh, bouger
    if mode == "couper":
        f, ow, mir = rendu.recadrage(s, W, H)
        return f, ow, H, (lambda im, k: E.cotes_miroir(im, W, H)) if mir else (lambda im, k: im)
    w, h, c = s["w"], s["h"], s["cadre"]; k = min(W / w, H / h) * c["z"]
    fw, fh = max(2, int(min(W, w * k)) // 2 * 2), max(2, int(min(H, h * k)) // 2 * 2); cw, ch = min(1., fw / (w * k)), min(1., fh / (h * k))
    f = "crop=iw*%.5f:ih*%.5f:iw*%.5f:ih*%.5f:exact=1,scale=%d:%d:flags=bicubic,setsar=1" % (cw, ch, min(max(c["cx"] - cw / 2, 0), 1 - cw), min(max(c["cy"] - ch / 2, 0), 1 - ch), fw, fh)
    x, y = (W - fw) // 2, (H - fh) // 2

    def finir(im, k):
        if mode == "noir": t = np.zeros((H, W, 3), np.uint8)
        else:
            r = max(W / fw, H / fh); a, b = max(2, int(W / r)), max(2, int(H / r)); p = im[(fh - b) // 2:(fh - b) // 2 + b, (fw - a) // 2:(fw - a) // 2 + a]
            p = cv2.GaussianBlur(cv2.resize(p, (max(8, W // 8), max(8, H // 8)), interpolation=cv2.INTER_AREA), (0, 0), max(1., W / 130)); t = cv2.convertScaleAbs(cv2.resize(p, (W, H), interpolation=cv2.INTER_CUBIC), alpha=.62)
        t[y:y + fh, x:x + fw] = im; return t
    return f, fw, fh, finir


def tourner(im, d, miroir):
    if miroir: im = cv2.flip(im, 1)
    if abs(d) < .05: return im
    h, w = im.shape[:2]; r = np.radians(d); c, s = abs(np.cos(r)), abs(np.sin(r)); k = max(c + s * h / w, c + s * w / h)      # couvre toujours le cadre
    return cv2.warpAffine(im, cv2.getRotationMatrix2D((w / 2, h / 2), -d, k), (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------------------------------------------------------------- stabilisation
@functools.lru_cache(12)
def _chemin(ch, t, n, hdr, w, h, force):
    """decalage a appliquer a chaque image, en fraction de la taille"""
    q = 240 / max(w, h); a, b = max(16, int(w * q) // 2 * 2), max(16, int(h * q) // 2 * 2); av = None; D = []
    for im in lecteur(ch, t, n, a, b, "scale=%d:%d" % (a, b), 25, hdr):
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY); m = (0., 0., 0., 0.)
        if av is not None:
            p = cv2.goodFeaturesToTrack(av, 120, .01, 8)
            if p is not None and len(p) > 8:
                z, ok, _ = cv2.calcOpticalFlowPyrLK(av, g, p, None, winSize=(17, 17), maxLevel=3); i = ok.ravel() == 1
                if i.sum() > 8:
                    M, _ = cv2.estimateAffinePartial2D(p[i], z[i], method=cv2.RANSAC, ransacReprojThreshold=2.)
                    if M is not None and cv2.absdiff(av, g).mean() < 40:
                        cx, cy = a / 2, b / 2; x = M @ np.array([cx, cy, 1.]); m = ((x[0] - cx) / a, (x[1] - cy) / b, float(np.arctan2(M[1, 0], M[0, 0])), float(np.log(max(.5, np.hypot(M[0, 0], M[1, 0])))))
        D.append(m); av = g
    if not D: return None
    P = np.cumsum(np.array(D), 0); sig = 4 + 22 * force; r = int(sig * 2.5); k = np.exp(-.5 * (np.arange(-r, r + 1) / sig) ** 2); k /= k.sum()
    L = np.stack([np.convolve(np.pad(P[:, i], r, "edge"), k, "valid") for i in range(4)], 1)
    m = .03 + .09 * force; C = L - P; C[:, :2] = np.clip(C[:, :2], -m, m); C[:, 2] = np.clip(C[:, 2], -.07, .07); C[:, 3] = np.clip(C[:, 3], -.05, .05)
    return C, 1 + 2 * m


def part(s, W, H):
    """part de l'image d'origine visible dans le cadre"""
    if (s.get("remplir") or "couper") != "couper": return 1., 1.
    a = s["w"] / s["h"] / (W / H); z = s["cadre"]["z"]; return min(1., 1 / a) / z, min(1., a) / z


def stabiliser(im, C, k, pa=(1., 1.)):
    D, z = C; k = min(max(0, k), len(D) - 1); i = int(k); x, y, r, e = D[i] + (D[min(i + 1, len(D) - 1)] - D[i]) * (k - i); h, w = im.shape[:2]; z = 1 + (z - 1) / max(.4, min(pa))
    M = cv2.getRotationMatrix2D((w / 2, h / 2), -np.degrees(r), z * float(np.exp(e))); M[0, 2] += x * w / pa[0]; M[1, 2] += y * h / pa[1]
    return cv2.warpAffine(im, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------------------------------------------------------------- LUT .cube
@functools.lru_cache(8)
def _cube(f):
    from PIL import ImageFilter
    n = 0; V = []
    for l in open(f, encoding="utf-8", errors="ignore"):
        l = l.strip()
        if l.upper().startswith("LUT_3D_SIZE"): n = int(l.split()[1])
        elif re.match(r"^[-+.\d]", l): V.append([float(x) for x in l.split()[:3]])
    if not 2 <= n <= 65 or len(V) != n ** 3: raise ValueError("Ce fichier .cube n'est pas une LUT 3D lisible.")
    return ImageFilter.Color3DLUT(n, [min(1., max(0., c)) for v in V for c in v])


def lut(im, f, k):
    from PIL import Image
    y = np.asarray(Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)).filter(_cube(f))); y = cv2.cvtColor(y, cv2.COLOR_RGB2BGR)
    return y if k > .995 else cv2.addWeighted(y, k, im, 1 - k, 0)


# ---------------------------------------------------------------- transitions a deux images
def melanger(nom, A, B, p):
    """A : plan d'avant, B : nouveau plan, p de 0 a 1"""
    H, W = B.shape[:2]; e = p * p * (3 - 2 * p)
    if nom == "fondu": return cv2.addWeighted(A, 1 - e, B, e, 0)
    if nom in ("fondu_noir", "fondu_blanc"):
        x, k = (A, 1 - min(1., p * 2)) if p < .5 else (B, min(1., p * 2 - 1)); c = 0 if nom == "fondu_noir" else 255
        return cv2.convertScaleAbs(x, alpha=k, beta=c * (1 - k))
    if nom == "poussee":
        d = int(round(W * e)); r = np.empty_like(B); r[:, :W - d] = A[:, d:]; r[:, W - d:] = B[:, :d]; return r
    if nom == "volet":
        x = np.arange(W, dtype=np.float32); d = W * .08; m = np.clip(((W + d) * e - x) / d, 0, 1); m = np.repeat((m * 255).astype(np.uint8)[None], H, 0)
    else:
        q = 4; m = np.zeros((H // q, W // q), np.uint8); cv2.circle(m, (W // q // 2, H // q // 2), int(np.hypot(W, H) / 2 / q * e * 1.03), 255, -1, cv2.LINE_AA); m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
    m = cv2.merge([m] * 3); return cv2.add(cv2.multiply(B, m, scale=1 / 255.), cv2.multiply(A, cv2.bitwise_not(m), scale=1 / 255.))


# ---------------------------------------------------------------- masques des calques
@functools.lru_cache(24)
def masque(nom, w, h, doux, inverse):
    m = np.zeros((h, w), np.uint8); cx, cy, r = w / 2, h / 2, min(w, h) * (.49 - .16 * doux); P = lambda L: np.int32(np.array(L) * 16)
    t = np.linspace(0, 2 * np.pi, 120, endpoint=False)
    if nom == "cercle": cv2.circle(m, (int(cx), int(cy)), int(r), 255, -1, cv2.LINE_AA)
    elif nom == "rond": cv2.ellipse(m, (int(cx), int(cy)), (int(w * (.49 - .16 * doux)), int(h * (.49 - .16 * doux))), 0, 0, 360, 255, -1, cv2.LINE_AA)
    elif nom == "losange": k = .49 - .12 * doux; cv2.fillPoly(m, [P([(cx, cy - h * k), (cx + w * k, cy), (cx, cy + h * k), (cx - w * k, cy)])], 255, cv2.LINE_AA, 4)
    elif nom == "coeur": x = 16 * np.sin(t) ** 3; y = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)); cv2.fillPoly(m, [P(np.stack([cx + x * r / 17, cy + (y - 2.5) * r / 17], 1))], 255, cv2.LINE_AA, 4)
    elif nom == "etoile": a = np.arange(10) * np.pi / 5 - np.pi / 2; q = np.where(np.arange(10) % 2, .42, 1.) * r * 1.05; cv2.fillPoly(m, [P(np.stack([cx + q * np.cos(a), cy + q * np.sin(a) + r * .06], 1))], 255, cv2.LINE_AA, 4)
    elif nom == "bandes":
        for i in range(5): x = w * (i - .1) / 4.6; cv2.fillPoly(m, [P([(x + w * .12, 0), (x + w * .28, 0), (x + w * .16, h), (x, h)])], 255, cv2.LINE_AA, 4)
    else:
        g = np.random.default_rng(5); y = np.linspace(0, 1, 60)
        for i, (x0, l) in enumerate([(.2, .82), (.41, 1.), (.62, .97), (.83, .8)]):
            e = np.sin(np.pi * y ** .75) ** .8 * w * .085; c = w * (x0 + .1 * (.5 - y)); yy = h * (.5 + (y - .5) * l); a = c - e * (1 + g.normal(size=60) * .12); b = c + e * (1 + g.normal(size=60) * .12)
            cv2.fillPoly(m, [P(np.r_[np.stack([a, yy], 1), np.stack([b, yy], 1)[::-1]])], 255, cv2.LINE_AA, 4)
    if doux > .01: s = min(w, h) * .09 * doux; k = 4; m = cv2.resize(cv2.GaussianBlur(cv2.resize(m, (max(4, w // k), max(4, h // k)), interpolation=cv2.INTER_AREA), (0, 0), max(.3, s / k)), (w, h))
    return cv2.bitwise_not(m) if inverse else m
