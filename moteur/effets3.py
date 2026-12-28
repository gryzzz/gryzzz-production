"""Transitions et effets, troisieme serie. Memes signatures que effets2 ; tout en uint8, cartes calculees une fois."""
import functools
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from . import effets as E
from .effets2 import VERT, _lisse, _sort, _x3, _mul, _teinte, _grille, _seuil, _carte, _remap, _bruit_1d, _alea, _neige, _lignes, _gros_grain, _duree

_TERM = Path(__file__).resolve().parent / "polices" / "VT323" / "VT323-Regular.ttf"


# ---------------------------------------------------------------- outils
def _mix(a, b, k): return b if k >= .995 else a if k <= .005 else cv2.addWeighted(a, 1 - k, b, k, 0)
def _gris(img): return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
def _up(x, w, h, i=cv2.INTER_LINEAR): return cv2.resize(x, (w, h), interpolation=i)


def _table(pts):
    """degrade BGR : [(position 0..255, (b, v, r))]"""
    p = [a for a, _ in pts]; return np.dstack([np.interp(np.arange(256), p, [c[i] for _, c in pts]).astype(np.uint8) for i in range(3)])


def _quad(img, P, r):
    """colle l'image dans un quadrilatere, sur place"""
    h, w = img.shape[:2]; H, W = r.shape[:2]; P = np.array(P, np.float32)
    x0, y0 = np.maximum(np.floor(P.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(P.max(0)).astype(int) + 1, (W, H))
    if x1 - x0 < 2 or y1 - y0 < 2 or abs(cv2.contourArea(P)) < 60: return r
    M = cv2.getPerspectiveTransform(np.array([(0, 0), (w, 0), (w, h), (0, h)], np.float32), P - np.array((x0, y0), np.float32))
    z = r[y0:y1, x0:x1].copy(); cv2.warpPerspective(img, M, (int(x1 - x0), int(y1 - y0)), dst=z, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT); r[y0:y1, x0:x1] = z; return r


def _lueur(m, w, h, q):
    """halo d'un masque, calcule en petit"""
    a, b = max(2, w // 8), max(2, h // 8); return _up(cv2.GaussianBlur(cv2.resize(m, (a, b), interpolation=cv2.INTER_AREA), (0, 0), max(.6, a * q)), w, h)


@functools.lru_cache(8)
def _degrade(w, h, sens, a, b):
    """ombre lineaire 0..255 : sens 0 horizontale, 1 verticale"""
    v = np.linspace(a, b, h if sens else w).astype(np.uint8); return _x3(np.repeat(v[:, None], w, 1) if sens else np.repeat(v[None], h, 0))


# ---------------------------------------------------------------- transitions : p = 0 (rien) .. 1 (image entiere)
def cube(img, p, g, sort):
    """l'image est une face d'un cube qui tourne"""
    e = 1 - p
    if e < .005: return img
    h, w = img.shape[:2]; s = 1 if g % 2 else -1; t = np.deg2rad(90 * e) * s; F = 1.9 * max(w, h); rec = .42 * w * np.sin(np.pi * p) ** .8; r = np.zeros_like(img); faces = []
    for d in (0, -s * np.pi / 2):
        a = t + d; P = []; q = []
        for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
            X, Z = x * np.cos(a) + w / 2 * np.sin(a), x * np.sin(a) - w / 2 * np.cos(a) + w / 2 + rec; k = F / (F + Z); q.append(Z); P.append((X * k + w / 2, y * k + h / 2))
        if P[1][0] - P[0][0] > 2: faces.append((np.mean(q), P, np.cos(a), d))
    for _, P, c, d in sorted(faces, key=lambda f: -f[0]):
        im = img if d == 0 else E.expo(_up(cv2.resize(img, (w // 16, h // 16), interpolation=cv2.INTER_AREA), w // 2, h // 2), .5)
        _quad(E.expo(im, .25 + .75 * max(0, c)), P, r); cv2.polylines(r, [np.round(np.array(P) * 16).astype(np.int32)], True, tuple(int(z * min(1, e * 4) * .8) for z in VERT), max(1, w // 300), cv2.LINE_AA, 4)
    return r


def livre(img, p, g, sort):
    """les deux pages s'ouvrent autour de la reliure"""
    e = 1 - p
    if e < .005: return img
    h, w = img.shape[:2]; F = 2.2 * max(w, h); t = np.deg2rad(89 * e); m = w // 2; r = np.zeros_like(img); q = min(1., e * 2.5)
    for s in (-1, 1):
        page = img[:, :m] if s < 0 else img[:, m:]; o = _degrade(page.shape[1], h, 0, *((255, 105) if s < 0 else (105, 255)))
        page = E.expo(_mix(page, _mul(page, o), q), 1 - .5 * np.sin(t)); P = []
        for x, y in ((0, -h / 2), (1, -h / 2), (1, h / 2), (0, h / 2)):
            u = (1 - x if s < 0 else x) * m; k = F / (F - u * np.sin(t) + .25 * F * np.sin(np.pi * p) * .8); P.append((w / 2 + s * u * np.cos(t) * k, h / 2 + y * k))
        _quad(page, P, r); a = np.array(P); b = a[[0, 3]] if s < 0 else a[[1, 2]]; cv2.line(r, tuple(np.int32(b[0])), tuple(np.int32(b[1])), (225, 235, 230), max(1, int(w / 90 * e)), cv2.LINE_AA)
    return r


@functools.lru_cache(4)
def _velours(w, h):
    x = np.linspace(0, 1, w, dtype=np.float32); f = .5 + .5 * np.sin(x * 2 * np.pi * 5.5 + 1.1 * np.sin(x * 9)); f = .16 + .84 * f ** 1.7; f = f * (1 + .12 * _bruit_1d(w, 3)); y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    v = f[None] * (.62 + .38 * np.sin(np.pi * np.clip(y * .8 + .12, 0, 1))); n = np.random.default_rng(1).normal(1, .05, (h, w)).astype(np.float32); v = np.clip(v * n, 0, 1.2)
    return np.dstack([np.clip(v * a + v ** 5 * b, 0, 255) for a, b in ((34, 30), (16, 26), (168, 70))]).astype(np.uint8)


def rideau(img, p, g, sort):
    """velours de theatre qui s'ouvre"""
    h, w = img.shape[:2]; q = _lisse((p - .04) / .96); m = w // 2 + 1; r = cv2.convertScaleAbs(img, alpha=.25 + .75 * _lisse(p * 1.3)); v = _velours(m, h); k = int(round(m * (1 - q)))
    if k < 2: return r
    c = cv2.resize(v, (k, h), interpolation=cv2.INTER_AREA); c = E.expo(c, min(1., p * 7 + .15))
    y = np.linspace(0, 1, 24); b = k * (1 - .42 * np.sin(np.pi * np.clip(y, 0, 1)) ** 2 * np.sin(np.pi * min(1, q * 1.15)))                # le bord se creuse en s'ouvrant
    M = np.zeros((h, k), np.uint8); P = np.array([(0, 0)] + [(b[i], y[i] * h) for i in range(24)] + [(0, h)]); cv2.fillPoly(M, [np.round(P * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    o = min(w - k, max(2, w // 14)); d = _degrade(o, h, 0, 90, 255); r[:, k:k + o] = _mul(r[:, k:k + o], d); r[:, w - k - o:w - k] = _mul(r[:, w - k - o:w - k], d[:, ::-1])
    for z, im, mm in ((r[:, :k], c, M), (r[:, w - k:], c[:, ::-1], M[:, ::-1])): z[:] = cv2.add(_mul(z, cv2.bitwise_not(_x3(mm))), _mul(im, _x3(mm)))
    return r


@functools.lru_cache(6)
def _c_feu(w, h, g):
    x, y = _grille(w, h, 3); B = E._bruit().astype(np.float32) / 255; o = np.random.default_rng(g + 21).integers(0, 400, 4); t = max(x.shape)
    n = lambda a, b, d: cv2.resize(B[a:a + d, b:b + d], (t, t), interpolation=cv2.INTER_CUBIC)[:x.shape[0], :x.shape[1]]
    return _carte((1 - y) * (h / w) * .45 + abs(x - .5) * .15 + n(o[0], o[1], 210) * .42 + n(o[2], o[3], 520) * .16, w, h)


def brulure(img, p, g, sort):
    """le feu vert monte et laisse l'image derriere lui"""
    h, w = img.shape[:2]; c = _c_feu(w, h, g % 4); m = _seuil(c, p, 700); cendre = _seuil(c, p - .05, 5000); fin = _seuil(c, p + .012, 900); bord = cv2.subtract(fin, _seuil(c, p - .012, 1800)); k = 1 - _lisse((p - .85) / .15)
    r = _mul(_mul(img, _x3(m)), _x3(cv2.addWeighted(cendre, .85, m, .15, 0)))
    l = cv2.add(_teinte(bord, [q * k for q in (150, 255, 210)]), _teinte(cv2.convertScaleAbs(_lueur(bord, w, h, .022), alpha=2.4), [q * k for q in VERT])); return cv2.add(cv2.add(r, l), _teinte(_lueur(bord, w, h, .10), [q * .9 * k for q in VERT]))


@functools.lru_cache(4)
def _c_oeil(w, h):
    x, y = _grille(w, h); return np.maximum(.16, 1 - ((x - .5) / .56) ** 2), np.abs(y - .47)


def oeil(img, p, g, sort):
    """deux paupieres : un battement, puis l'image se fait nette"""
    if p >= .995: return img
    h, w = img.shape[:2]; X, Y = _c_oeil(w, h); q = p / .34 * .22 if p < .34 else .22 - .13 * np.sin(np.pi * (p - .34) / .24) if p < .58 else .22 + 3.6 * _lisse((p - .58) / .42) ** 1.7
    m = np.clip((X * q - Y) / (.035 + .05 * p) + .5, 0, 1); m = _up((m * m * (3 - 2 * m) * 255).astype(np.uint8), w, h); r = E.flou(E.aff(img, 1 + .06 * (1 - p)), w * .035 * (1 - _lisse(p * 1.1)) ** 1.2)
    return _mul(r, _x3(m))


def dalles(img, p, g, sort):
    """carreaux qui se retournent en cascade"""
    h, w = img.shape[:2]; nx = 5 if w <= h else 9; ny = max(2, round(nx * h / w)); r = np.zeros_like(img); X, Y = np.linspace(0, w, nx + 1).astype(int), np.linspace(0, h, ny + 1).astype(int); L = nx + ny - 2; ep = max(1, w // 400)
    for j in range(ny):
        for i in range(nx):
            q = (p - .55 * ((i if g % 2 else nx - 1 - i) + j) / L) / .45
            if q <= 0: continue
            z = img[Y[j]:Y[j + 1], X[i]:X[i + 1]]
            if q >= 1: r[Y[j]:Y[j + 1], X[i]:X[i + 1]] = z; continue
            a = np.pi * _lisse(q); c = abs(np.cos(a)); L0 = X[i + 1] - X[i]; b = max(1, int(L0 * c)); x = X[i] + (L0 - b) // 2; zz = r[Y[j]:Y[j + 1], x:x + b]
            if a < np.pi / 2: zz[:] = [int(v * (.10 + .30 * c)) for v in VERT]
            else: zz[:] = cv2.convertScaleAbs(cv2.resize(z, (b, z.shape[0]), interpolation=cv2.INTER_AREA), alpha=.45 + .55 * c, beta=50 * (1 - c))
            cv2.rectangle(zz, (0, 0), (b - 1, zz.shape[0] - 1), [int(v * .8) for v in VERT], ep)
    return r


def glitch_dur(img, p, g, sort):
    """signal casse : blocs, tranches et couleurs qui sautent, puis tout se cale"""
    if p >= .97: return img
    h, w = img.shape[:2]; e = 1 - p; r = _alea(int(p * 7), g + 31); a = e ** .7; d = int(w * .09 * a); b, v, o = cv2.split(img); x = cv2.merge([np.roll(b, d, 1), v, np.roll(o, -d, 1)])
    if p < .35: n = 26; x = _up(cv2.resize(x, (n, max(4, n * h // w)), interpolation=cv2.INTER_AREA), w, h, cv2.INTER_NEAREST); x = cv2.LUT(x, (np.arange(256) // 52 * 60).clip(0, 255).astype(np.uint8))
    y = 0
    while y < h:
        k = int(h * r.choice((.008, .02, .05, .11))) + 2; u = r.random()
        if u < .55 * a + .1: x[y:y + k] = np.roll(x[y:y + k], int(w * .6 * a * r.uniform(-1, 1)), 1)
        elif u < .72 * a: x[y:y + k] = 0
        y += k
    for _ in range(int(16 * a)):
        yy, xx = int(r.integers(0, h)), int(r.integers(-w // 6, w)); z = x[yy:yy + int(h * r.choice((.006, .015, .04))) + 2, max(0, xx):max(1, xx + int(w * r.uniform(.08, .4)))]; t = r.integers(4)
        if z.size: z[:] = VERT if t == 0 else (0, 0, 0) if t == 1 else cv2.bitwise_not(z) if t == 2 else cv2.convertScaleAbs(z, alpha=1.7)
    return E.expo(x, min(1., p * 5 + .3))


@functools.lru_cache(4)
def _yy(w, h): return np.repeat(np.arange(h, dtype=np.int16)[:, None], w, 1)


def liquide(img, p, g, sort):
    """un liquide monte, l'image est vue a travers"""
    if p >= .995: return img
    h, w = img.shape[:2]; e = 1 - p; x = np.arange(w, dtype=np.float32) / w; am = h * .045 * np.sin(np.pi * min(1, p * 1.05)) ** .5; t = p * 9 + g
    niv = h * (1.06 - 1.14 * _lisse(p) ** .9) + am * (np.sin(x * 7 + t) + .55 * np.sin(x * 13 - t * 1.5) + .3 * np.sin(x * 23 + t * 2))
    d = cv2.subtract(_yy(w, h), np.repeat(np.round(niv).astype(np.int16)[None], h, 0)); m = cv2.convertScaleAbs(cv2.max(d, 0), alpha=140)
    gx, gy = _grille(w, h, 8); n8 = cv2.resize(niv[None], (gx.shape[1], 1)); z = np.clip(gy * h - n8, 0, None); f = np.exp(-z / (h * .16)) * e ** .5 + .25 * e
    r = _remap(img, np.sin(gy * 16 - t * 2 + gx * 4) * w * .05 * f, np.cos(gx * 11 + t * 1.6) * w * .06 * f); r = cv2.add(r, (22 * e, 34 * e, 8 * e, 0))
    lis = cv2.subtract(255, cv2.convertScaleAbs(d, alpha=255. / max(3, h * .009))); prof = cv2.subtract(150, cv2.convertScaleAbs(cv2.max(d, 0), alpha=150. / (h * .10)))
    r = cv2.add(r, _teinte(prof, (60 * e, 95 * e, 25 * e))); return cv2.add(_mul(r, _x3(m)), _teinte(lis, [q * min(1, e * 5) for q in (175, 255, 205)]))


def anneaux(img, p, g, sort):
    """cercles concentriques qui tournent et se remettent en place"""
    if p >= .995: return img
    h, w = img.shape[:2]; R = .5 * np.hypot(w, h); n = 6; r = np.zeros_like(img); c = (w / 2, h / 2); s = 1 if g % 2 else -1
    for i in range(n - 1, -1, -1):
        q = _sort((p - .07 * i) / (1 - .07 * (n - 1))); e = 1 - q
        if q <= 0: continue
        a = R * (i + 1) / n * (1.03 if i == n - 1 else 1); x0, y0, x1, y1 = max(0, int(c[0] - a) - 1), max(0, int(c[1] - a) - 1), min(w, int(c[0] + a) + 2), min(h, int(c[1] + a) + 2)
        M = cv2.getRotationMatrix2D(c, (120 + 25 * i) * e * s * (1 if i % 2 else -1), 1 + .5 * e); M[:, 2] -= (x0, y0); z = cv2.warpAffine(img, M, (x1 - x0, y1 - y0), borderMode=cv2.BORDER_REFLECT); z = E.expo(z, min(1., q * 1.6))
        m = np.zeros(z.shape[:2], np.uint8); cc = (int((c[0] - x0) * 16), int((c[1] - y0) * 16)); cv2.circle(m, cc, int(a * 16), 255, -1, cv2.LINE_AA, 4); cv2.copyTo(z, m, r[y0:y1, x0:x1])
        if e > .03: cv2.circle(r, (int(c[0] * 16), int(c[1] * 16)), int(a * 16), [int(v * min(1, e * 2) * .8) for v in VERT], max(1, w // 300), cv2.LINE_AA, 4)
    return r


def rouleau(img, p, g, sort):
    """affiche qui se deroule de haut en bas"""
    if p >= .995: return img
    h, w = img.shape[:2]; R = h * (.018 + .042 * np.sqrt(1 - p)); y = p * (h + 2 * R) - R; r = np.zeros_like(img); a = int(np.clip(y, 0, h)); r[:a] = img[:a]
    b0, b1 = int(max(0, y - R)), int(min(h, y + R)); o0 = max(0, int(y - R * 2.6))
    if b0 > o0: r[o0:b0] = _mul(r[o0:b0], _degrade(w, b0 - o0, 1, 255, 95))
    if b1 > b0:
        u = np.clip((np.arange(b0, b1) - y) / R, -1, 1); i = np.clip(y + R * (np.pi / 2 - np.arcsin(u)) * .9, 0, h - 1).astype(int); l = np.sqrt(1 - u * u) * .8 + .12 + .35 * np.exp(-((u + .35) / .16) ** 2)
        z = cv2.addWeighted(img[i], .32, np.full((b1 - b0, w, 3), 205, np.uint8), .68, 0); r[b0:b1] = _mul(z, _x3(np.repeat((np.clip(l, 0, 1) * 255).astype(np.uint8)[:, None], w, 1)))
    b2 = min(h, b1 + int(R * .7)); r[b1:b2] = 0; return r


def fumee_epaisse(img, p, g, sort):
    """un nuage dense se dechire"""
    if p >= .995: return img
    h, w = img.shape[:2]; B = E._bruit(); k = p * 90 + g * 57; a, b = int(k) % 512, int(k * .7 + g * 91) % 512; n = cv2.addWeighted(B[a:a + 300, b:b + 230], .62, B[(a * 2 + 60) % 512:(a * 2 + 60) % 512 + 300, 280 - b // 2:510 - b // 2], .45, 0)
    s = _lisse(p * 1.05); m = cv2.convertScaleAbs(cv2.max(cv2.addWeighted(n, 1.5, n, 0, 330 - 640 * s), 0)); m = cv2.GaussianBlur(m, (0, 0), 3); L = cv2.Sobel(cv2.blur(n, (9, 9)), cv2.CV_16S, 1, 1, ksize=3)
    lum = cv2.addWeighted(n, .34, cv2.convertScaleAbs(cv2.add(L, 40)), .55, 62); t = min(1., p * 5); f = _teinte(cv2.convertScaleAbs(lum, alpha=t), (212, 216, 200)); f = cv2.add(f, _up(cv2.resize(img, (12, 20), interpolation=cv2.INTER_AREA), 230, 300) // 5)
    m3 = _up(_x3(m), w, h); return cv2.add(_mul(E.expo(img, .5 + .5 * s), cv2.bitwise_not(m3)), _mul(_up(f, w, h), m3))


def flash_photo(img, p, g, sort):
    """declencheur : l'image devient un tirage qui se pose, lumiere adoucie"""
    if p >= .995: return img
    h, w = img.shape[:2]; e = (1 - p) ** 1.4; z = 1 - .20 * e; b = int(w * .035 * min(1, e * 1.6)); f = img.copy()
    if b: cv2.rectangle(f, (0, 0), (w - 1, h - 1), (238, 242, 240), 2 * b)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), (7 if g % 2 else -7) * e, z); r = cv2.warpAffine(f, M, (w, h)); a = .62 * np.clip(1 - p / .75, 0, 1) ** 2
    if p < .14: a *= p / .14
    return cv2.convertScaleAbs(r, alpha=1 - a * .35, beta=200 * a) if a > .01 else r


def diaphragme(img, p, g, sort):
    """lames d'objectif qui s'ouvrent"""
    h, w = img.shape[:2]; R = .5 * np.hypot(w, h); n = 7; r = R * 1.14 * _lisse(p) ** 1.1; t = 1.5 * (1 - p) + g; c = np.array((w / 2, h / 2))
    if p >= .995 or r > R * 1.12: return img
    x = E.expo(img, .5 + .5 * p) if p < .9 else img.copy(); V = [c + r * np.array((np.cos(t + 2 * np.pi * i / n), np.sin(t + 2 * np.pi * i / n))) for i in range(n)]
    S = []
    for i in range(n):
        a, b = V[i], V[(i + 1) % n]; d = (b - a) / (np.linalg.norm(b - a) + 1e-6) if r > 2 else np.array((-np.sin(t + 2 * np.pi * (i + .5) / n), np.cos(t + 2 * np.pi * (i + .5) / n))); o = np.array((d[1], -d[0])) * R * 2.4
        P = np.array([a, b, b + d * R * 2.6, a + d * R * 2.6 + o, a + o]); l = 26 + 34 * (.5 + .5 * np.cos(2 * np.pi * (i + .3) / n + t)); cv2.fillPoly(x, [np.round(P * 16).astype(np.int32)], (l * 1.02, l * 1.05, l), cv2.LINE_AA, 4)
        S.append((a, b, b + d * R * 2.6))
    for a, b, q in S:
        cv2.line(x, tuple(np.int32(b * 16)), tuple(np.int32(q * 16)), (16, 18, 16), max(2, w // 90), cv2.LINE_AA, 4); cv2.line(x, tuple(np.int32(a * 16)), tuple(np.int32(q * 16)), (108, 134, 114), max(1, w // 300), cv2.LINE_AA, 4)
    return x


@functools.lru_cache(6)
def _c_bulles(w, h, g):
    x, y = _grille(w, h, 3); a = h / w; r = np.random.default_rng(g + 77); f = np.full(x.shape, 9., np.float32); B = E._bruit().astype(np.float32) / 255; o = r.integers(0, 400, 2); t = max(x.shape)
    for i in range(6): cx, cy = r.uniform(.05, .95), r.uniform(.05, .95) * a; f = np.minimum(f, np.hypot(x - cx, y * a - cy) + .10 * i)
    return _carte(f + cv2.resize(B[o[0]:o[0] + 260, o[1]:o[1] + 260], (t, t), interpolation=cv2.INTER_CUBIC)[:x.shape[0], :x.shape[1]] * .22, w, h)


def pellicule_brulee(img, p, g, sort):
    """la lampe fait fondre la pellicule : trous clairs, bords bruns et violets"""
    if p >= .995: return img
    h, w = img.shape[:2]; c = _c_bulles(w, h, g % 4); q = 1 - p; t = min(1., p * 4); k = _lisse(q * 3)                    # le blanc se referme sur l'image
    trou = _seuil(cv2.bitwise_not(c), q - .02 * k, 700); brun = _seuil(cv2.bitwise_not(c), q + .05 * k, 3500); vio = _seuil(cv2.bitwise_not(c), q + .13 * k, 9000)
    r = _mul(img, cv2.bitwise_not(_teinte(vio, (.42, .85, .62)))); r = cv2.addWeighted(r, 1, _teinte(cv2.subtract(vio, brun), (70, 22, 62)), .7, 0); r = _mul(r, _x3(cv2.bitwise_not(cv2.convertScaleAbs(brun, alpha=.92))))
    lis = cv2.subtract(brun, trou); r = cv2.add(r, _teinte(lis, (22, 30, 46))); return cv2.add(_mul(r, _x3(cv2.bitwise_not(trou))), _teinte(trou, (168 * t, 198 * t, 204 * t)))


def tele_cassee(img, p, g, sort):
    """l'image saute, se tord, la neige se retire"""
    if p >= .97: return img
    h, w = img.shape[:2]; e = max(0., 1 - p / .92); r = _alea(int(p * 40), g + 51); d = int(h * 1.6 * e ** 1.5); b = int(h * .07); H = h + b; x = np.zeros((H, w, 3), np.uint8); x[:h] = img; x = np.roll(x, d, 0)[:h]
    y = np.arange(h // 6 + 1) * 6.; tord = (np.sin(y / h * 9 + p * 22) * .06 + np.sin(y / h * 37 - p * 60) * .02 + (np.random.default_rng(int(p * 40)).random(len(y)) - .5) * .03) * w * e ** 1.2
    for i, q in enumerate(tord.astype(int)):
        if q: x[i * 6:i * 6 + 6] = np.roll(x[i * 6:i * 6 + 6], int(q), 1)
    a, c = r.integers(0, 64, 2); n = _neige(w, h)[a:a + h // 2, c:c + w // 2]; n = _up(cv2.convertScaleAbs(n, alpha=2.3, beta=-30), w, h, cv2.INTER_NEAREST); x = cv2.addWeighted(x, 1 - .85 * e ** .8, _x3(n), .72 * e ** .8, 0)
    m = _up(x[:, :, 2], w, h); s = int(w * .03 * e); x[:, :, 2] = np.roll(m, s, 1); x = _mix(x, _mul(x, _lignes(w, h)), min(1, e * 2)); return E.expo(x, min(1., p * 6 + .25))


@functools.lru_cache(4)
def _c_horloge(w, h, s):
    x, y = _grille(w, h, 2); a = np.arctan2((x - .5) * w * s, -(y - .5) * h) % (2 * np.pi); return (np.clip(a / (2 * np.pi), 0, 1) * 60000).astype(np.uint16)


def horloge(img, p, g, sort):
    """l'aiguille balaie l'ecran"""
    if p >= .995: return img
    h, w = img.shape[:2]; s = 1 if g % 2 else -1; p = min(1., p * 1.05); m = _up(_seuil(_c_horloge(w, h, s), p, 260), w, h); a = 2 * np.pi * p * s; c = (w // 2, h // 2); L = np.hypot(w, h); q = (int(c[0] + L * np.sin(a)), int(c[1] - L * np.cos(a)))
    r = _mul(img, _x3(m)); l = np.zeros((h // 4, w // 4), np.uint8); cv2.line(l, (c[0] // 4, c[1] // 4), (q[0] // 4, q[1] // 4), 255, max(1, w // 270), cv2.LINE_AA); r = cv2.add(r, _teinte(_lueur(l, w, h, .02), [min(1, (1 - p) * 8) * v for v in VERT]))
    cv2.line(r, c, q, (190, 255, 215), max(2, w // 200), cv2.LINE_AA); cv2.line(r, c, (c[0], 0), [int(v * .7) for v in VERT], max(1, w // 400), cv2.LINE_AA); return r


def stores(img, p, g, sort):
    """lames horizontales qui pivotent"""
    h, w = img.shape[:2]; n = 11 if h >= w else 7; Y = np.linspace(0, h, n + 1).astype(int); r = np.zeros_like(img)
    for i in range(n):
        q = _lisse((p - .35 * (i if g % 2 else n - 1 - i) / n) / .65); a, b = Y[i], Y[i + 1]
        if q <= .02: continue
        if q >= .995: r[a:b] = img[a:b]; continue
        e = max(1, int((b - a) * np.sin(q * np.pi / 2))); t = int((b - a) * .10 * (1 - q)) + 1; y = a + (b - a - e) // 2; z = cv2.resize(img[a:b], (w, e), interpolation=cv2.INTER_AREA)
        r[y:y + e] = cv2.convertScaleAbs(z, alpha=.35 + .65 * q, beta=30 * np.sin(np.pi * q)); r[y:y + max(1, t // 2)] = (150, 185, 165)
    return r


def portes(img, p, g, sort):
    """deux battants blindes qui claquent, lumiere verte dans la fente"""
    if p >= .995: return img
    h, w = img.shape[:2]; m = w // 2; q = min(1., p / .55) ** 1.6; d = int(round(m * (1 - q))); r = np.zeros_like(img); j = (p - .55) * 24
    if d: r[:, :m - d] = img[:, d:m]; r[:, m + d:] = img[:, m:w - d]; e = max(2, w // 90); r[:, max(0, m - d - e):m - d] = (70, 84, 76); r[:, m + d:m + d + e] = (70, 84, 76)
    else: r = E.aff(img, 1.02, w * .018 * np.exp(-j / 2.5) * np.cos(j * 2.6), h * .006 * np.exp(-j / 2.5) * np.sin(j * 3)); r = E.aff(r, 1)
    k = np.exp(-j / 3.2) if p >= .55 else 0
    if k > .02: x = np.abs(np.arange(w) - m) / w; v = np.clip(np.exp(-x / .012) * 255 + np.exp(-x / .07) * 110, 0, 255).astype(np.uint8); r = cv2.add(r, _teinte(np.repeat(v[None], h, 0), [k * z for z in (110, 255, 170)]))
    return _mix(r, img, _lisse((p - .8) / .2)) if p > .8 else r


def briques(img, p, g, sort):
    """le mur se monte rangee par rangee"""
    if p >= .995: return img
    h, w = img.shape[:2]; ny, nx = (13, 4) if h >= w else (8, 8); Y = np.linspace(0, h, ny + 1).astype(int); L = w / nx; r = np.zeros_like(img); R = np.random.default_rng(g % 8 + 3).random((ny, nx + 1))
    for j in range(ny):
        for i in range(nx + 1):
            x0, x1 = int(max(0, (i - .5 * (j % 2)) * L)), int(min(w, (i + 1 - .5 * (j % 2)) * L))
            if x1 - x0 < 2: continue
            q = (p - .66 * ((ny - 1 - j) + R[j, i] * 1.6) / (ny + 1)) / .30
            if q <= 0: continue
            q = min(1., q); d = int(-(Y[j + 1]) * (1 - q * q)) if q < 1 else 0; a, b = Y[j] + d, Y[j + 1] + d
            if b <= 0: continue
            z = img[Y[j] + max(0, -a):Y[j + 1], x0:x1]; a = max(0, a); r[a:b, x0:x1] = z; k = 1 - _lisse((p - .75) / .25)
            if k > .03: t = max(1, w // 270); o = r[a:b, x0:x1]; o[:t] = cv2.addWeighted(o[:t], 1, np.full_like(o[:t], 90), k, 0); o[-t:] = cv2.convertScaleAbs(o[-t:], alpha=1 - .8 * k); o[:, -t:] = cv2.convertScaleAbs(o[:, -t:], alpha=1 - .8 * k)
    return r


@functools.lru_cache(4)
def _glyphes(w, h):
    """page de signes au hasard, et cellule"""
    c = max(6, w // 27); f = ImageFont.truetype(str(_TERM), int(c * 1.5)); im = Image.new("L", (w, h), 0); d = ImageDraw.Draw(im); r = np.random.default_rng(4); S = "0123456789ABCDEFGHKLMNPRSTUVXYZ<>/=+*#$%"; dy = int(c * 1.3)
    for y in range(h // dy + 1):
        for x in range(w // c + 1): d.text((x * c + c // 2, y * dy + dy // 2), S[int(r.integers(len(S)))], fill=255, font=f, anchor="mm")
    return np.asarray(im).copy(), c, dy


def code(img, p, g, sort):
    """pluie de signes verts, l'image reste derriere"""
    if p >= .995: return img
    h, w = img.shape[:2]; G, c, dy = _glyphes(w, h); nx, ny = w // c + 1, h // dy + 1; r = np.random.default_rng(g % 8 + 60); de, vi = r.uniform(0, .38, nx), r.uniform(1., 1.35, nx)
    t = (p - de) / (1 - .38) * vi * (ny + 9) * 1.02; y = np.arange(ny)[:, None]; d = t[None] - y; tr = np.where((d > 0) & (d < 9), 1 - d / 9, 0); tete = (d > 0) & (d <= 1.5); vu = np.clip((d - 3) / 6, 0, 1)
    X = lambda a: _up((a * 255).astype(np.uint8), nx * c, ny * dy, cv2.INTER_NEAREST)[:h, :w]; q = np.roll(G, int(p * 12) * dy, 0); m = _mul(q, X(tr)); r2 = _mul(img, _x3(X(vu)))
    return cv2.add(cv2.add(r2, _teinte(m, VERT)), _x3(cv2.convertScaleAbs(_mul(q, X(tete)), alpha=.75)))


@functools.lru_cache(4)
def _c_hexa(w, h, g):
    x, y = _grille(w, h, 1); y = y * h / w; s = (.17 if h >= w else .10); a = np.sqrt(3) * s; f = np.full(x.shape, 9., np.float32); o = np.zeros(x.shape, np.float32); r = np.random.default_rng(g)
    for q in (0, 1):                                                                       # deux trames decalees : on garde le centre le plus proche
        u, v = np.round((x - q * a / 2) / a), np.round((y - q * s * 1.5) / (3 * s)); dx, dy = np.abs(x - q * a / 2 - u * a), np.abs(y - q * s * 1.5 - v * 3 * s); d = np.maximum(dx, dx * .5 + dy * np.sqrt(3) / 2) / (a / 2)
        cx, cy = u * a + q * a / 2, v * 3 * s + q * s * 1.5; n = np.hypot(cx - .5, cy - h / w / 2) + .10 * (np.sin(cx * 91 + cy * 57 + g) * .5 + .5); o = np.where(d < f, n, o); f = np.minimum(f, d)
    return _carte(o / o.max() * .72 + np.clip(f, 0, 1.05) * .28, w, h)


def hexagones(img, p, g, sort):
    h, w = img.shape[:2]; c = _c_hexa(w, h, g % 3); m = _seuil(c, p, 500); b = cv2.subtract(_seuil(c, p + .02, 500), m); k = 1 - _lisse((p - .8) / .2)
    return cv2.add(cv2.add(_mul(E.aff(img, 1 + .08 * (1 - p)), _x3(m)), _teinte(b, [q * k for q in VERT])), _teinte(_lueur(b, w, h, .03), [q * .8 * k for q in VERT]))


def elastique(img, p, g, sort):
    """l'image est tiree comme un elastique et rebondit"""
    if p >= .985: return img
    h, w = img.shape[:2]; gx, gy = _grille(w, h, 8); t = np.clip(p * 1.35 - .35 * np.abs(gy - (.2 if g % 2 else .8)), 0, 1); s = np.maximum(.03, 1 - np.exp(-2.9 * t) * np.cos(t * 12) * (1 - t)); X = (gx - .5) * w; dx = X / s - X
    yy, xx = np.arange(h, dtype=np.float32)[:, None], np.arange(w, dtype=np.float32)[None]; mx = cv2.add(np.repeat(xx, h, 0), _up(dx.astype(np.float32), w, h)); r = cv2.remap(img, mx, np.repeat(yy, w, 1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return E.expo(r, min(1., .35 + p * 1.6))


_T = dict(cube=("Cube 3D", 15, cube), livre=("Livre ouvert", 15, livre), rideau=("Rideau de théâtre", 20, rideau), brulure=("Brûlure verte", 17, brulure), oeil=("Œil qui s'ouvre", 20, oeil), dalles=("Dalles", 16, dalles),
          glitch_dur=("Glitch dur", 12, glitch_dur), liquide=("Liquide", 17, liquide), anneaux=("Zoom circulaire", 16, anneaux), rouleau=("Rouleau", 16, rouleau), fumee_epaisse=("Nuage de fumée", 18, fumee_epaisse),
          flash_photo=("Flash de caméra", 13, flash_photo), diaphragme=("Diaphragme", 13, diaphragme), pellicule_brulee=("Pellicule brûlée", 17, pellicule_brulee), tele_cassee=("Télé cassée", 14, tele_cassee), horloge=("Horloge", 15, horloge),
          stores=("Stores", 14, stores), portes=("Portes blindées", 15, portes), briques=("Briques", 18, briques), code=("Pluie de code", 19, code), hexagones=("Hexagones", 15, hexagones), elastique=("Élastique", 15, elastique))
ENTREES = {i: v[:2] for i, v in _T.items()}
SORTIES = {i: v[:2] for i, v in _T.items()}
_DOUX = ("cube", "livre", "flash_photo")


def entree(id, img, k, n, graine):
    N = _duree(ENTREES[id][1], n)
    if k >= N: return img
    p = (k + 1) / (N + 1); return _T[id][2](img, _sort(p) if id in _DOUX else p, int(graine), False)


def sortie(id, img, reste, n, graine):
    N = _duree(SORTIES[id][1], n)
    if reste >= N: return img
    p = (reste + .4) / (N + .4); return _T[id][2](img, 1 - (1 - p) ** 2 if id in _DOUX else p, int(graine) + 1, True)


# ---------------------------------------------------------------- effets sur toute la duree du plan
def f_gros_plan(img, k, n, f, g, etat):
    """une fois sur deux, le cadre se resserre d'un coup sur le haut du corps"""
    j = k % 24; a = _sort(j / 4.) if 0 <= j < 12 and k >= 12 else 1 - _sort((j - 12) / 5.) if k >= 24 else 0
    if k < 24 and j >= 12: a = _sort((j - 12) / 4.)
    elif k >= 24: a = 1 - _sort(j / 4.) if j < 12 else _sort((j - 12) / 4.)
    else: a = 0.
    z = 1 + (.18 + .55 * f) * a + .02 * (j % 12) / 12; r = E.aff(img, z, cy=.36)
    return cv2.addWeighted(r, .6, E.aff(img, z * 1.05, cy=.36), .4, 0) if j % 12 < 3 and k >= 12 else r


@functools.lru_cache(4)
def _c_poisson(w, h, q):
    f = q / 20.; y, x = np.mgrid[0:h, 0:w].astype(np.float32); X, Y = x - w / 2, y - h / 2; R = .5 * np.hypot(w, h) * (.98 - .14 * f); d = np.hypot(X, Y) / R; t = np.tan(np.clip(d, 0, 1.4) * (.35 + .72 * f)) / np.tan(.35 + .72 * f); s = t / np.maximum(d, 1e-4)
    m = np.clip((1.0 - d) / .10 + (1 - f) * 2.2, 0, 1); return cv2.convertMaps((X * s + w / 2).astype(np.float32), (Y * s + h / 2).astype(np.float32), cv2.CV_16SC2) + (_x3((m * 255).astype(np.uint8)),)


def f_poisson(img, k, n, f, g, etat):
    a, b, m = _c_poisson(img.shape[1], img.shape[0], int(round(f * 20))); return _mul(cv2.remap(img, a, b, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT), m)


@functools.lru_cache(4)
def _c_kaleido(w, h, n):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); X, Y = x - w / 2, y - h / 2; d = np.hypot(X, Y) * .8; a = np.arctan2(Y, X); s = 2 * np.pi / n; a = np.abs((a + np.pi / 2) % s - s / 2); return (d * np.cos(a)).astype(np.float32), (d * np.sin(a)).astype(np.float32)


def f_kaleido(img, k, n, f, g, etat):
    h, w = img.shape[:2]; X, Y = _c_kaleido(w, h, 6 if f < .5 else 8); t = .5 + k * .014 + g; c, s = np.cos(t), np.sin(t); r = cv2.remap(img, cv2.addWeighted(X, c, Y, -s, w * .5), cv2.addWeighted(X, s, Y, c, h * .42), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return _mix(img, r, min(1., .4 + f * .9))


_POST = np.interp(np.arange(256), [0, 26, 40, 72, 88, 130, 146, 190, 206, 255], [0, 8, 52, 60, 108, 118, 172, 182, 250, 255]).astype(np.uint8)


@functools.lru_cache(6)
def _trame(w, h, pas, ang):
    """trame de points : seuil 0..255 par pixel"""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); c, s = np.cos(ang), np.sin(ang); u, v = (x * c + y * s) * 2 * np.pi / pas, (-x * s + y * c) * 2 * np.pi / pas; return ((np.cos(u) + np.cos(v)) * 63.5 + 127.5).astype(np.uint8)


def f_bd(img, k, n, f, g, etat):
    """aplats, trait noir, points dans les ombres"""
    h, w = img.shape[:2]; a, b = w // 2, h // 2; s = cv2.medianBlur(cv2.resize(img, (a, b), interpolation=cv2.INTER_AREA), 5); y = _gris(s); c = cv2.LUT(cv2.convertScaleAbs(s, alpha=1.25, beta=10), _POST); q = _x3(_gris(c)); c = cv2.addWeighted(c, 1.65, q, -.65, 0)
    t = cv2.adaptiveThreshold(cv2.blur(y, (3, 3)), 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, max(5, a // 45 | 1), 4); c, t = _up(c, w, h), _up(cv2.blur(t, (2, 2)), w, h); y = _up(y, w, h)
    p = cv2.convertScaleAbs(cv2.max(cv2.subtract(_trame(w, h, max(5, w / 75.), .5), cv2.convertScaleAbs(y, alpha=1.5, beta=70)), 0), alpha=5); r = cv2.subtract(c, _x3(cv2.convertScaleAbs(p, alpha=.55))); r = cv2.add(r, (18, 14, 10, 0))
    return _mix(img, _mul(r, _x3(t)), min(1., .3 + f))


@functools.lru_cache(2)
def _papier(w, h):
    g = np.random.default_rng(8).normal(0, 1, (h, w)).astype(np.float32); g = cv2.GaussianBlur(g, (0, 0), 1.) * 9 + cv2.resize(E._bruit()[:200, :200], (w, h)).astype(np.float32) / 255 * -14 + 236; return cv2.merge([np.clip(g * q, 0, 255).astype(np.uint8) for q in (.94, .985, 1.)])


def f_croquis(img, k, n, f, g, etat):
    """crayon sur papier, le trait tremble legerement"""
    h, w = img.shape[:2]; y = cv2.convertScaleAbs(_gris(img), alpha=1.35, beta=18); b = E.flou(y, w * .012); t = cv2.divide(y, cv2.add(b, 1), scale=250); t = cv2.LUT(t, np.clip((np.arange(256) - 120) * 1.95, 0, 255).astype(np.uint8))
    om = cv2.LUT(b, np.clip(118 + np.arange(256) * 1.25, 0, 255).astype(np.uint8)); a, c = _alea(k // 3, g).integers(0, 40, 2); H = _hachures(w + 40, h + 40)[a:a + h, c:c + w]; om = cv2.max(om, H); d = _mul(t, om); d = np.roll(d, (int(a) % 3 - 1, int(c) % 3 - 1), (0, 1)); return _mix(img, _mul(_papier(w, h), _x3(d)), min(1., .35 + f))


@functools.lru_cache(2)
def _hachures(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); p = max(4., w / 130.); a = np.sin((x + y * 1.35) * 2 * np.pi / p / 1.4 + 1.5 * np.sin(y / h * 40)); return np.clip(a * 130 + 165, 0, 255).astype(np.uint8)


def f_neon(img, k, n, f, g, etat):
    """contours en tubes roses et cyan qui glissent, fond de nuit"""
    h, w = img.shape[:2]; d = max(1, round(min(w, h) / 540)); s = _gris(cv2.resize(img, (w // d, h // d), interpolation=cv2.INTER_AREA) if d > 1 else img); s = cv2.blur(cv2.blur(s, (5, 5)), (3, 3)); t = cv2.max(cv2.convertScaleAbs(cv2.Sobel(s, cv2.CV_16S, 1, 0)), cv2.convertScaleAbs(cv2.Sobel(s, cv2.CV_16S, 0, 1)))
    q = max(8., float(np.percentile(t[::5, ::5], 84))); t = cv2.convertScaleAbs(cv2.subtract(t, (q, 0, 0, 0)), alpha=min(10., 190. / q)); t = _up(t, w, h) if d > 1 else t
    x, y = _grille(w, h, 16); a = (np.sin(x * 3 + y * 5 - k * .09 + g) * .5 + .5)[..., None]; c = _up((a * (255, 60, 235) + (1 - a) * (255, 235, 40)).astype(np.uint8), w, h); fond = cv2.multiply(E.expo(img, 1 - .8 * f), (1.25, .8, 1.0, 0))
    l = cv2.addWeighted(_lueur(t, w, h, .012), 1.1, _lueur(t, w, h, .06), 1.2, 0); r = cv2.add(fond, _mul(c, _x3(cv2.convertScaleAbs(l, alpha=f)))); r = cv2.add(r, _mul(c, _x3(cv2.convertScaleAbs(t, alpha=f)))); return cv2.add(r, _x3(cv2.convertScaleAbs(cv2.subtract(t, 120), alpha=.7 * f)))


_THERM = _table([(0, (38, 6, 4)), (45, (140, 20, 18)), (90, (185, 22, 110)), (135, (130, 30, 215)), (180, (110, 90, 255)), (220, (205, 205, 255)), (255, (225, 255, 255))])
_DUO = _table([(0, (30, 8, 18)), (70, (92, 22, 58)), (140, (70, 140, 60)), (195, (43, 245, 124)), (255, (225, 255, 238))])


def _etire(y):
    """gris etale : les rushs sombres restent lisibles"""
    a, b = np.percentile(y[::9, ::9], (3, 98)); b = max(b, a + 40); return cv2.convertScaleAbs(cv2.subtract(y, (float(a), 0, 0, 0)), alpha=255. / (b - a))


def f_thermique(img, k, n, f, g, etat):
    h, w = img.shape[:2]; y = _etire(cv2.blur(cv2.resize(_gris(img), (w // 3, h // 3), interpolation=cv2.INTER_AREA), (5, 5))); y = _up(y, w, h); return _mix(img, cv2.LUT(_x3(y), _THERM), min(1., .3 + f))


def f_duotone(img, k, n, f, g, etat): return _mix(img, cv2.LUT(_x3(_etire(_gris(img))), _DUO), min(1., .25 + f))


@functools.lru_cache(3)
def _jumelles(w, h):
    x, y = _grille(w, h); d = np.hypot((x - .5) * w, (y - .5) * h) / (.5 * max(min(w, h) * 1.25, .75 * np.hypot(w, h))); return _x3(_up((np.clip((1.06 - d) / .22, 0, 1) ** 1.2 * 255).astype(np.uint8), w, h))


_NUIT = _table([(0, (6, 14, 4)), (110, (40, 135, 48)), (200, (105, 235, 135)), (255, (215, 255, 225))])


def f_nocturne(img, k, n, f, g, etat):
    """amplificateur de lumiere : phosphore vert, bruit, tube rond"""
    h, w = img.shape[:2]; y = _gris(img); l = _lueur(cv2.subtract(y, 120), w, h, .03); y = cv2.add(cv2.LUT(y, (255 * (np.arange(256) / 255.) ** .52).astype(np.uint8)), l); a, b = _alea(k, g).integers(0, 128, 2); y = cv2.addWeighted(y, .92, _gros_grain(w, h)[a:a + h, b:b + w], .62, -32)
    r = _mul(cv2.LUT(_x3(y), _NUIT), _lignes(w, h)); return _mix(img, _mul(r, _jumelles(w, h)), min(1., .3 + f))


@functools.lru_cache(4)
def _bayer(a, b):
    m = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.uint8); return _x3(np.tile(m, (b // 4 + 1, a // 4 + 1))[:b, :a] * 3)


def f_pixel_art(img, k, n, f, g, etat):
    """console 8 bits : gros pixels, peu de couleurs, trame"""
    h, w = img.shape[:2]; m = int(round(min(w, h) / (4 + 6 * f) * 540 / min(w, h))); a, b = max(16, int(m * w / min(w, h))), max(16, int(m * h / min(w, h))); s = cv2.resize(img, (a, b), interpolation=cv2.INTER_AREA); q = _x3(_gris(s)); s = cv2.addWeighted(s, 1.75, q, -.55, -12)
    s = cv2.add(s, _bayer(a, b)); s = (s // 48) * 51; return _up(s, w, h, cv2.INTER_NEAREST)


def f_demi_teinte(img, k, n, f, g, etat):
    """journal : points d'encre sur papier"""
    h, w = img.shape[:2]; y = cv2.convertScaleAbs(_etire(cv2.blur(_gris(img), (5, 5))), alpha=.86, beta=16); t = _trame(w, h, max(5, w / (95. - 40 * f)), .78); d = cv2.convertScaleAbs(cv2.max(cv2.addWeighted(y, 6, t, -6, 128, dtype=cv2.CV_16S), 0)); r = cv2.max(_mul(_papier(w, h), _x3(d)), np.array((34, 26, 22, 0), np.float64)); return _mix(img, r, min(1., .35 + f))


@functools.lru_cache(16)
def _marche(g): return np.stack([_bruit_1d(1200, g * 13 + i, ((30, 1.), (90, .5), (260, .16))) for i in range(4)])


def f_tremblement(img, k, n, f, g, etat):
    """camera a l'epaule : derive lente, respiration, petits a-coups"""
    M = _marche(int(g) % 16); j = k % 1190; h, w = img.shape[:2]; q = lambda i, d=0: float(M[i, j + d]); z = 1 + .085 * f + .018 * f * q(3); a = E.aff(img, z, q(0) * w * .030 * f, q(1) * w * .034 * f, q(2) * 1.7 * f)
    v = abs(q(0, 1) - q(0)) + abs(q(1, 1) - q(1)); return a if v < .05 else cv2.addWeighted(a, .5, E.aff(img, z, q(0, 1) * w * .03 * f, q(1, 1) * w * .034 * f, q(2, 1) * 1.7 * f), .5, 0)


def f_lumiere_balayee(img, k, n, f, g, etat):
    """un faisceau glisse sur la scene toutes les deux secondes"""
    h, w = img.shape[:2]; x, y = _grille(w, h, 8); c = -.5 + 2.2 * ((k % 50) / 44.); d = x + y * .42 - c; m = np.exp(-(d / .13) ** 2) + .55 * np.exp(-((d + .26) / .05) ** 2); m = _up((np.clip(m, 0, 1) * 255).astype(np.uint8), w, h)
    r = E.expo(img, 1 - .14 * f); return cv2.add(cv2.add(r, _mul(E.expo(img, 2. * f), _x3(m))), _teinte(m, (82 * f, 98 * f, 78 * f)))


def f_double_expo(img, k, n, f, g, etat):
    """une deuxieme prise, plus grande et retournee, apparait dans les ombres"""
    h, w = img.shape[:2]; s = cv2.flip(cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA), 1); s = E.aff(s, 1.75 + .10 * np.sin(k * .03), (k % 400 - 100) * w * .0003, 0, 6, cy=.33); y = _etire(_gris(s)); c = _up(cv2.merge([y, cv2.convertScaleAbs(y, alpha=.86), cv2.convertScaleAbs(y, alpha=.60)]), w, h)
    om = cv2.bitwise_not(cv2.convertScaleAbs(E.flou(img, w * .01), alpha=1.25)); return cv2.add(img, cv2.convertScaleAbs(_mul(c, om), alpha=.25 + .60 * f))


def f_fantome(img, k, n, f, g, etat):
    """silhouettes vertes en retard qui se detachent et flottent"""
    h, w = img.shape[:2]; L = etat.setdefault("fant", []); s = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    if L and L[0].shape[:2] != s.shape[:2]: L.clear()
    L.append(_gris(s)); del L[:-13]; r = E.expo(img, 1 - .18 * f); t = np.zeros(s.shape[:2], np.uint8)
    for i, d in enumerate((4, 8, 12)):
        z = L[max(0, len(L) - 1 - d)]; z = E.aff(z, 1.04 + .05 * i, dx=w * .5 * (.05 + .045 * i) * np.sin(k * .07 + i * 2.1), dy=-h * .5 * .012 * (i + 1)); t = cv2.add(t, cv2.convertScaleAbs(cv2.subtract(z, 26), alpha=(.62 - .15 * i) * f))
    return cv2.add(r, _up(_teinte(cv2.blur(t, (3, 3)), (150, 255, 175)), w, h))


def f_clones(img, k, n, f, g, etat):
    """mur d'ecrans : chaque case a un peu de retard sur la precedente"""
    h, w = img.shape[:2]; m = 2 if f < .4 else 3; L = etat.setdefault("clo", []); X, Y = np.linspace(0, w, m + 1).astype(int), np.linspace(0, h, m + 1).astype(int); s = cv2.resize(img, (w // m + 1, h // m + 1), interpolation=cv2.INTER_AREA)
    if L and L[0].shape != s.shape: L.clear()
    L.append(s); del L[:-19]; r = np.empty_like(img); e = max(1, w // 270)
    for j in range(m):
        for i in range(m):
            z = L[max(0, len(L) - 1 - 2 * (j * m + i))][:Y[j + 1] - Y[j], :X[i + 1] - X[i]]; o = r[Y[j]:Y[j + 1], X[i]:X[i + 1]]; o[:] = cv2.flip(z, 1) if (i + j) % 2 else z
            if (i + j) % 2: o[:] = cv2.LUT(_x3(_gris(o)), _DUO) if (k // 25 + i) % 3 == 0 else o
            cv2.rectangle(o, (0, 0), (o.shape[1] - 1, o.shape[0] - 1), (0, 0, 0), e)
    return r


def f_strobo_ralenti(img, k, n, f, g, etat):
    """l'image se fige 2,5 fois par seconde, avec un voile de lumiere doux"""
    z = etat.get("str"); j = k % 10
    if z is None or z.shape != img.shape or j == 0: etat["strav"] = z if z is not None and z.shape == img.shape else img; etat["str"] = z = img
    r = _mix(etat["strav"], z, (.5, .8, 1.)[j]) if j < 2 else z; a = (.5, 1., .7, .45, .25, .1)[j] if j < 6 else 0; r = E.aff(r, 1 + .004 * j); return cv2.addWeighted(cv2.convertScaleAbs(r, alpha=1 + .30 * f * a, beta=10 * f * a), .55 + .45 * f, img, .45 - .45 * f, 0)


@functools.lru_cache(3)
def _cache8(w, h):
    m = np.zeros((h, w), np.uint8); b = int(min(w, h) * .035); r = int(min(w, h) * .085); a = np.zeros((h - 2 * b, w - 2 * b), np.uint8); H, W = a.shape
    cv2.rectangle(a, (r, 0), (W - r, H), 255, -1); cv2.rectangle(a, (0, r), (W, H - r), 255, -1); [cv2.circle(a, (x, y), r, 255, -1) for x in (r, W - r) for y in (r, H - r)]; m[b:h - b, b:w - b] = a; m = cv2.GaussianBlur(m, (0, 0), w / 180.)
    x, y = _grille(w, h, 8); v = 1 - .55 * np.clip(np.hypot((x - .5) * 1.25, (y - .5) * 1.15) - .30, 0, 1) / .5; return _x3(_mul(m, _up((np.clip(v, 0, 1) * 255).astype(np.uint8), w, h)))


_FADE = np.dstack([np.interp(np.arange(256), (0, 128, 255), v) for v in ((34, 112, 196), (26, 126, 236), (30, 136, 246))]).astype(np.uint8)


def f_film8(img, k, n, f, g, etat):
    """bobine de famille : couleurs passees, cadre arrondi, poussieres et rayures"""
    h, w = img.shape[:2]; r = _alea(k, g); s = cv2.addWeighted(img, .62, _x3(_gris(img)), .38, 0); s = cv2.LUT(E.expo(s, 1.2), _FADE); s = E.aff(s, 1.05, dx=w * .003 * np.sin(k * 1.3), dy=h * .0045 * np.sin(k * .9) * (1 + (k % 37 == 0) * 3)); a, b = r.integers(0, 128, 2)
    s = cv2.addWeighted(s, 1, _x3(_gros_grain(w, h)[a:a + h, b:b + w]), .55, -35 + 4 * np.sin(k * 2.2)); q = _alea(k // 9, g + 5)
    for _ in range(int(q.integers(0, 3))): x = int(q.random() * w + 2 * np.sin(k)); cv2.line(s, (x, 0), (x + int(q.integers(-3, 4)), h), (150, 172, 176), 1, cv2.LINE_AA)
    for _ in range(int(r.integers(1, 6))): c = (int(r.random() * w), int(r.random() * h)); cv2.ellipse(s, c, (max(1, int(w * r.uniform(.002, .008))), max(1, int(w * .0025))), float(r.uniform(0, 180)), 0, 360, (18, 20, 20) if r.random() < .6 else (215, 228, 228), -1, cv2.LINE_AA)
    return _mix(img, _mul(s, _cache8(w, h)), min(1., .3 + f))


@functools.lru_cache(64)
def _ecrit(t, c):
    f = ImageFont.truetype(str(_TERM), c); b = f.getbbox(t); im = Image.new("L", (b[2] + 4, int(c * 1.05)), 0); ImageDraw.Draw(im).text((2, 0), t, fill=255, font=f); return np.asarray(im).copy()


def _pose(r, m, x, y, coul):
    h, w = r.shape[:2]; m = m[:max(0, h - y), :max(0, w - x)]; z = r[y:y + m.shape[0], x:x + m.shape[1]]; z[:] = cv2.add(_mul(z, cv2.bitwise_not(_x3(m))), _teinte(m, coul))


def f_surveillance(img, k, n, f, g, etat):
    """camera de parking : 8 images par seconde, gris vert, compteur"""
    h, w = img.shape[:2]; z = etat.get("cam")
    if z is None or z.shape != img.shape or k % 3 == 0:
        m = min(w, h); s = cv2.resize(img, (w * 300 // m, h * 300 // m), interpolation=cv2.INTER_AREA); y = _gris(s); y = cv2.LUT(y, (255 * (np.arange(256) / 255.) ** .72).astype(np.uint8)); y = cv2.addWeighted(y, 1.9, cv2.blur(y, (5, 5)), -.9, 6); c = cv2.addWeighted(s, .18, _teinte(y, (205, 228, 208)), .88, 0)
        z = _up(c, w, h); a, b, v = _c_poisson(w, h, 6); z = cv2.remap(z, a, b, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT); q, d = _alea(k, g).integers(0, 128, 2); z = cv2.addWeighted(z, 1, _x3(_gros_grain(w, h)[q:q + h, d:d + w]), .42, -27); z = _mul(z, _lignes(w, h)); etat["cam"] = z
    r = _mix(img, z, min(1., .35 + f)) if f < .65 else z.copy(); m = int(min(w, h) * .055); c = int(min(w, h) * .062); s = k // 25; B = (225, 240, 230); e = max(1, w // 300); L = int(m * 1.1)
    for x, y, u, v in ((m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)): cv2.line(r, (x, y), (x + u * L, y), B, e); cv2.line(r, (x, y), (x, y + v * L), B, e)
    _pose(r, _ecrit("CAM %02d" % (1 + g % 8), c), int(m * 1.4), int(m * 1.3), B); _pose(r, _ecrit("%02d:%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60, k % 25), c), int(m * 1.4), h - int(m * 1.3) - c, B); t = _ecrit("REC", c); _pose(r, t, w - int(m * 1.4) - t.shape[1], int(m * 1.3), B)
    if k % 25 < 14: cv2.circle(r, (w - int(m * 1.75) - t.shape[1], int(m * 1.3) + int(c * .55)), int(c * .2), (50, 50, 235), -1, cv2.LINE_AA)
    return r


@functools.lru_cache(4)
def _diodes(w, h, c):
    y, x = np.mgrid[0:h, 0:w]; d = np.hypot((x % c) - (c - 1) / 2, (y % c) - (c - 1) / 2) / c; return _x3((np.clip((.50 - d) / .16, .10, 1) * 255).astype(np.uint8))


def f_led(img, k, n, f, g, etat):
    """ecran geant vu de tres pres"""
    h, w = img.shape[:2]; c = max(5, int(round(min(w, h) / (100 - 40 * f)))); a, b = w // c + 1, h // c + 1; s = cv2.resize(cv2.copyMakeBorder(img, 0, b * c - h, 0, a * c - w, cv2.BORDER_REPLICATE), (a, b), interpolation=cv2.INTER_AREA); q = _x3(_gris(s)); s = cv2.addWeighted(s, 2.1, q, -.5, 6)
    r = _mul(_up(s, a * c, b * c, cv2.INTER_NEAREST)[:h, :w], _diodes(w, h, c)); return cv2.add(r, cv2.convertScaleAbs(_up(cv2.GaussianBlur(s, (0, 0), 1.6), w, h), alpha=.30))


@functools.lru_cache(1)
def _caustiques():
    """reseau de lumiere au fond d'une piscine : ecart entre les deux points les plus proches, 32 images en boucle"""
    a, L = 96, []; r = np.random.default_rng(12); P, A, S = r.random((13, 2)), r.uniform(0, 2 * np.pi, (13, 2)), r.choice((-1, 1), (13, 2)); y, x = np.mgrid[0:a, 0:a].astype(np.float32) / a
    for i in range(32):
        q = P + .085 * np.sin(2 * np.pi * i / 32 * S + A); dx, dy = np.abs(x[None] - q[:, :1, None] % 1), np.abs(y[None] - q[:, 1:, None] % 1); d = np.sort(np.hypot(np.minimum(dx, 1 - dx), np.minimum(dy, 1 - dy)), 0); e = d[1] - d[0]
        L.append(np.tile((np.clip(np.exp(-e / .022) + .30 * np.exp(-e / .09), 0, 1) * 255).astype(np.uint8), (3, 3)))
    return L


def f_eau(img, k, n, f, g, etat):
    """sous l'eau : refraction, reflets qui dansent, teinte de piscine"""
    h, w = img.shape[:2]; x, y = _grille(w, h, 8); a = h / w; t = k * .11; d = np.hypot(x - .5, (y - .4) * a); o = np.sin(d * 34 - t * 3) * np.exp(-d * 2.2); r = _remap(img, (np.sin(y * a * 9 + t) + np.sin(x * 7 + y * 12 - t * 1.3) + 1.2 * o) * w * .013 * f, (np.cos(x * 10 + t * 1.1) + o) * w * .012 * f)
    c = _caustiques()[k // 2 % 32]; z = 130. / max(w, h) * max(1., min(a, 1.4)); m = _up(c[:int(min(288, h * z)), :int(min(288, w * z))], w, h, cv2.INTER_CUBIC); r = cv2.addWeighted(cv2.multiply(r, (1.08, 1.04, 1 - .32 * f, 0)), 1, np.zeros_like(r), 0, 0); r = cv2.add(r, (20 * f, 14 * f, 0, 0))
    return cv2.add(cv2.add(r, _mul(E.expo(r, .9 * f), _x3(m))), _teinte(m, (46 * f, 48 * f, 24 * f)))


@functools.lru_cache(4)
def _c_prisme(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); X, Y = (x - w / 2) / min(w, h), (y - h / 2) / min(w, h); d = np.hypot(X, Y); a = (np.arctan2(Y, X) + np.pi / 6) % (2 * np.pi); i = np.floor(a / (np.pi / 3)); m = d * np.cos(a % (np.pi / 3) - np.pi / 6)
    c = (i * np.pi / 3); dehors = m > .34; bord = np.clip(1 - np.abs(m - .34) * min(w, h) / 1.6, 0, 1) + dehors * np.clip(1 - np.minimum(a % (np.pi / 3), np.pi / 3 - a % (np.pi / 3)) * d * min(w, h) / 1.3, 0, 1); i = np.where(dehors, i + 1, 0).astype(np.uint8); return i, (np.clip(bord, 0, 1) * 255).astype(np.uint8)


def f_prisme(img, k, n, f, g, etat):
    """verre taille : six facettes deplacees autour du centre, franges de couleur"""
    h, w = img.shape[:2]; i, b = _c_prisme(w, h); q = min(w, h) * (.08 + .20 * f) * (1 + .12 * np.sin(k * .07)); r = img.copy(); x, y, o = cv2.split(img); e = int(w * .012 * f) + 1; fr = cv2.merge([np.roll(x, e, 1), y, np.roll(o, -e, 1)])
    M = _facettes(w, h); z = _tableau(q, k); mx, my = cv2.LUT(i, z[0]), cv2.LUT(i, z[1]); r = cv2.remap(fr, cv2.add(M[0], mx), cv2.add(M[1], my), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT); r = cv2.copyTo(img, cv2.compare(i, 0, cv2.CMP_EQ), r); return cv2.add(r, _teinte(b, (150 * f, 175 * f, 150 * f)))


@functools.lru_cache(3)
def _facettes(w, h): y, x = np.mgrid[0:h, 0:w].astype(np.float32); return x, y


def _tableau(q, k):
    a = np.arange(6) * np.pi / 3 + .25 * np.sin(k * .03); u, v = np.zeros(256, np.float32), np.zeros(256, np.float32); u[1:7], v[1:7] = -q * np.cos(a), -q * np.sin(a); return u, v


def f_maquette(img, k, n, f, g, etat):
    """seule une bande reste nette, couleurs vives : la scene parait minuscule"""
    h, w = img.shape[:2]; c = .46 + .03 * np.sin(k * .03); y = np.abs(np.arange(h) / h - c); m = np.clip((y - .13) / .22, 0, 1); m = _x3(np.repeat((m * m * (3 - 2 * m) * 255).astype(np.uint8)[:, None], w, 1)); b = E.flou(img, w * (.012 + .026 * f)); r = cv2.add(_mul(img, cv2.bitwise_not(m)), _mul(b, m)); return cv2.addWeighted(r, 1 + .5 * f, _x3(_gris(r)), -.42 * f, 0)


def f_triptyque(img, k, n, f, g, etat):
    """trois bandes, trois cadrages, trois retards"""
    h, w = img.shape[:2]; L = etat.setdefault("tri", []); L.append(img)
    if L[0].shape != img.shape: L[:] = [img]
    del L[:-9]; r = img.copy(); Y = np.linspace(0, h, 4).astype(int); e = max(2, w // 130); p = _sort(k / 9.)
    for i, (d, z, cy) in enumerate(((8, 1.7, .30), (0, 1.25, .42), (4, 1.7, .34))):
        s = L[max(0, len(L) - 1 - d)]; z = 1 + (z - 1) * (.4 + .6 * f) + .0012 * (k % 200); H = Y[i + 1] - Y[i]; M = np.array([[z, 0, w / 2 - z * w * (.5 + (.09, 0, -.09)[i] * f)], [0, z, H / 2 - z * h * cy]], np.float32); o = cv2.warpAffine(s, M, (w, H), borderMode=cv2.BORDER_REFLECT)
        if i != 1: o = E.expo(cv2.addWeighted(o, .35, _x3(_gris(o)), .65, 0), 1.05)
        r[Y[i]:Y[i + 1]] = np.roll(o, int(w * (1 - p) * (1 if i % 2 else -1)), 1) if p < 1 else o
    for q in Y[1:3]: r[q - e:q + e] = (0, 0, 0)
    return r


@functools.lru_cache(4)
def _alphabet(cw, ch):
    f = ImageFont.truetype(str(_TERM), int(ch * 1.12)); L = []
    for c in " .:-=+*cxoX#%&@": im = Image.new("L", (cw, ch), 0); ImageDraw.Draw(im).text((cw // 2, ch // 2), c, fill=255, font=f, anchor="mm"); L.append(cv2.convertScaleAbs(np.asarray(im), alpha=1.7))
    return np.stack(L)


def f_ascii(img, k, n, f, g, etat):
    """l'image ecrite en caracteres"""
    h, w = img.shape[:2]; cw = max(4, int(round(min(w, h) / (98 - 40 * f)))); ch = int(cw * 1.6); a, b = w // cw + 1, h // ch + 1; A = _alphabet(cw, ch); s = cv2.resize(img, (a, b), interpolation=cv2.INTER_AREA); y = _etire(_gris(s)); i = (y.astype(np.int32) * (len(A) - 1) // 255)
    m = np.ascontiguousarray(A[i].transpose(0, 2, 1, 3).reshape(b * ch, a * cw)[:h, :w]); c = cv2.addWeighted(cv2.add(s, (30, 45, 30, 0)), 2.0, _x3(y), .18, 0); r = _mul(_up(c, a * cw, b * ch, cv2.INTER_NEAREST)[:h, :w], _x3(m)); return cv2.add(r, E.expo(_up(s, w, h), .40 + .3 * (1 - f)))


_F = dict(gros_plan=("Gros plan pulsé", f_gros_plan), poisson=("Œil de poisson", f_poisson), kaleido=("Kaléidoscope", f_kaleido), bd=("Bande dessinée", f_bd), croquis=("Croquis", f_croquis), neon=("Néon rose et bleu", f_neon),
          thermique=("Caméra thermique", f_thermique), nocturne=("Vision nocturne", f_nocturne), pixel_art=("Jeu 8 bits", f_pixel_art), demi_teinte=("Journal à points", f_demi_teinte), tremblement=("Caméra à l'épaule", f_tremblement),
          lumiere_balayee=("Balayage de lumière", f_lumiere_balayee), double_expo=("Double exposition", f_double_expo), fantome=("Fantôme", f_fantome), clones=("Mur d'écrans", f_clones), strobo_ralenti=("Ralenti saccadé", f_strobo_ralenti),
          film8=("Film 8 mm", f_film8), surveillance=("Caméra de surveillance", f_surveillance), led=("Écran LED", f_led), eau=("Sous l'eau", f_eau), duotone=("Duo vert et violet", f_duotone), prisme=("Prisme", f_prisme),
          maquette=("Effet maquette", f_maquette), triptyque=("Triptyque", f_triptyque), ascii=("Texte vivant", f_ascii))
EFFETS = {i: v[0] for i, v in _F.items()}


def effet(id, img, k, n, force, graine, etat):
    f = min(1., max(0., float(force)))
    if f < .01: return img
    return _F[id][1](img, int(k), int(n), f, int(graine), etat if etat is not None else {})
