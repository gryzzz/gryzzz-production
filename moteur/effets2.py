"""Transitions et effets, deuxieme serie. Tout reste en uint8 ; les cartes sont calculees une fois, en petit."""
import functools
import numpy as np, cv2
from . import effets as E

VERT = (43, 255, 124)                                       # vert acide de l'app, en BGR


# ---------------------------------------------------------------- outils
def _lisse(t): t = min(1., max(0., t)); return t * t * (3 - 2 * t)
def _sort(t): return 1 - (1 - min(1., max(0., t))) ** 3    # part vite, finit doux
def _x3(m): return cv2.merge([m, m, m])
def _mul(a, b): return cv2.multiply(a, b, scale=1 / 255.)
def _teinte(m, c): return cv2.merge([cv2.convertScaleAbs(m, alpha=q / 255.) for q in c])


def _grille(w, h, d=4):
    """coordonnees 0..1 en petit : v garde les proportions (unite = largeur)"""
    a, b = max(8, w // d), max(8, h // d); y, x = np.mgrid[0:b, 0:a].astype(np.float32)
    return (x + .5) / a, (y + .5) / b


def _seuil(carte, p, doux):
    """masque : 255 la ou carte < p ; carte uint16 0..60000, bord adouci"""
    return cv2.convertScaleAbs(cv2.subtract(np.full_like(carte, int(np.clip(p * (60000 + doux), 0, 65535))), carte), alpha=255. / doux)


def _carte(f, w, h):
    f = f - f.min(); f = f / f.max()
    return (np.clip(cv2.resize(f.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR), 0, 1) * 60000).astype(np.uint16)


def _remap(img, dx, dy):
    """deplacement donne en petit, en pixels de l'image"""
    h, w = img.shape[:2]; b, a = dx.shape
    dx = cv2.resize(dx.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR); dy = cv2.resize(dy.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    x, y = _xy(w, h); return cv2.remap(img, cv2.add(x, dx), cv2.add(y, dy), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


@functools.lru_cache(4)
def _xy(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); return x, y


def _bruit_1d(n, graine, octaves=((6, 1.), (17, .45), (60, .22), (190, .12))):
    r = np.random.default_rng(graine); s = np.zeros(n, np.float32)
    for o, p in octaves: s += p * cv2.resize(r.uniform(-1, 1, (1, o)).astype(np.float32), (n, 1), interpolation=cv2.INTER_LINEAR)[0]
    return s


# ---------------------------------------------------------------- transitions : p = 0 (rien) .. 1 (image entiere)
@functools.lru_cache(6)
def _c_griffure(w, h, g, fin=1.):
    """quatre coups de griffe en diagonale : courts et fins d'abord, puis tout s'ouvre"""
    x, y = _grille(w, h, max(1, round(min(w, h) / 400))); r = np.random.default_rng(g); a = h / w; y = y * a
    sens = 1 if g % 2 else -1; t = np.deg2rad(62); X, Y = (x - .5) * sens, y - a / 2
    u = X * np.cos(t) + Y * np.sin(t); v = -X * np.sin(t) + Y * np.cos(t)      # u le long de la griffe
    L = .5 * np.hypot(1, a) * 1.02; s = np.clip((u + L) / (2 * L), 0, 1); f = np.full(x.shape, 9., np.float32)
    pas = np.hypot(1, a) / 6.2
    for i in range(4):
        cv = (i - 1.5) * pas + .05 * pas * r.uniform(-1, 1); de = .05 * abs(i - 1.3) + .02 * r.random()
        b = _bruit_1d(x.shape[0] + x.shape[1], g * 7 + i); ondule = b[np.clip((s * (len(b) - 1)).astype(int), 0, len(b) - 1)]
        d = np.abs(v - cv - .10 * pas * np.sin(s * 2.6 + .4) + ondule * pas * .035)
        gros = (np.sin(np.pi * np.clip(s * .94 + .05, 0, 1)) ** 1.1) * pas * .22 * fin + 1e-4     # effile aux deux bouts
        f = np.minimum(f, np.where(d < gros, .06 + .30 * s + de + .06 * d / gros, .46 + .5 * (d - gros) / pas + .06 * s + de * .4))
    return _carte(f, w, h)


def griffure(img, p, g, sort):
    h, w = img.shape[:2]; c = _c_griffure(w, h, g % 4)
    m = _seuil(c, p, 900); lis = cv2.subtract(m, _seuil(c, p - .022, 900)); vif = cv2.subtract(m, _seuil(c, p - .008, 900))
    ombre = cv2.addWeighted(m, .45, _seuil(c, p - .09, 5000), .55, 0)            # relief : le bord de la dechirure est dans l'ombre
    k = 1 - _lisse((p - .8) / .2)
    d = max(1, w // 300); lis = cv2.max(lis, cv2.subtract(cv2.dilate(m, np.ones((2 * d + 1, 2 * d + 1), np.uint8)), m))      # lisere toujours present
    return cv2.add(cv2.add(_mul(E.aff(img, 1 + .10 * (1 - p)), _x3(ombre)), _teinte(lis, [q * .8 * k for q in VERT])), _x3(cv2.convertScaleAbs(vif, alpha=.6 * k)))


@functools.lru_cache(6)
def _papier(w, h, g):
    """masque du haut, et bord blanc fibreux de chaque moitie"""
    b = _bruit_1d(w, g + 40) * w * .035; b2 = b + np.abs(_bruit_1d(w, g + 41, ((40, 1.), (150, .7)))) * w * .024 + w * .011
    b3 = b - np.abs(_bruit_1d(w, g + 42, ((40, 1.), (150, .7)))) * w * .024 - w * .011
    base = h * .5 + (np.arange(w) - w / 2) * (.34 if g % 2 else -.34); y = np.arange(h, dtype=np.float32)[:, None]
    q = lambda l: np.clip((base + l - y) * 255 + 128, 0, 255).astype(np.uint8)
    return q(b), q(b2), q(b3)


@functools.lru_cache(2)
def _fibres(w, h):
    f = np.random.default_rng(2).integers(205, 246, (h // 2 + 1, w // 2 + 1)).astype(np.uint8); return _x3(cv2.resize(cv2.blur(f, (3, 2)), (w, h), interpolation=cv2.INTER_LINEAR))


def papier(img, p, g, sort):
    h, w = img.shape[:2]; m, haut, bas = _papier(w, h, g % 4); e = (1 - p); s = 1 if g % 2 else -1
    if p >= .995: return img
    fib = _fibres(w, h)
    r = np.zeros_like(img)
    for cote, plein, im in ((-1, cv2.bitwise_not(bas), cv2.bitwise_not(m)), (1, haut, m)):
        # une moitie : image dedans, papier blanc sur la tranche ; elle glisse et pivote
        moitie = cv2.copyTo(img, im, cv2.copyTo(fib, plein, np.zeros_like(img)))
        d = h * .62 * e ** 1.15 * -cote; M = cv2.getRotationMatrix2D((w * (.5 + .4 * s * cote), h * .5), 13 * e * cote * s, 1)
        M[:, 2] += (w * .12 * e * cote, d)
        a = cv2.warpAffine(plein, M, (w, h)); c = cv2.warpAffine(moitie, M, (w, h))
        if cote < 0: r = c; continue
        o = cv2.resize(cv2.blur(cv2.resize(a, (w // 8, h // 8), interpolation=cv2.INTER_AREA), (9, 9)), (w, h))
        r = cv2.add(_mul(r, _x3(_mul(cv2.bitwise_not(cv2.convertScaleAbs(o, alpha=.6)), cv2.bitwise_not(a)))), c)
    return r


@functools.lru_cache(4)
def _c_spirale(w, h):
    x, y = _grille(w, h, 8); X, Y = (x - .5) * w, (y - .5) * h; d = np.hypot(X, Y) / (.5 * np.hypot(w, h))
    return X, Y, np.clip(1 - d, 0, 1) ** 2


def spirale(img, p, g, sort):
    h, w = img.shape[:2]; X, Y, f = _c_spirale(w, h); e = 1 - p; s = 1 if g % 2 else -1
    a = s * (f * 7.5 * e ** 1.4 + 1.2 * e * e); z = 1 + .9 * e; c, i = np.cos(a), np.sin(a)
    r = _remap(img, (X * c - Y * i) * z - X, (X * i + Y * c) * z - Y)
    return E.expo(r, min(1., p * 2.2))


@functools.lru_cache(6)
def _eclats(w, h, g):
    """morceaux de verre : rayons brises et anneaux autour de l'impact"""
    r = np.random.default_rng(g + 11); cx, cy = w * r.uniform(.4, .6), h * r.uniform(.36, .56); R = np.hypot(w, h)
    nb = 11; an = np.sort((np.arange(nb) + r.uniform(-.32, .32, nb)) * 2 * np.pi / nb); ray = [0, .13, .30, .56, 1.15]
    P = [[(cx + np.cos(a + (r.uniform(-.12, .12) if 0 < j < 4 else 0)) * R * q * (r.uniform(.82, 1.18) if 0 < j < 4 else 1),
           cy + np.sin(a) * R * q * (r.uniform(.82, 1.18) if 0 < j < 4 else 1)) for a in an] for j, q in enumerate(ray)]
    L = []
    for j in range(4):
        for i in range(nb):
            q = np.array([P[j][i], P[j][(i + 1) % nb], P[j + 1][(i + 1) % nb], P[j + 1][i]] if j else [P[0][i], P[1][(i + 1) % nb], P[1][i]], np.float32)
            x0, y0 = np.maximum(np.floor(q.min(0)).astype(int) - 2, 0); x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 2, (w, h))
            if x1 - x0 < 3 or y1 - y0 < 3: continue
            m = np.zeros((y1 - y0, x1 - x0), np.uint8); pts = np.round((q - (x0, y0)) * 16).astype(np.int32)
            cv2.fillPoly(m, [pts], 255, cv2.LINE_AA, 4)
            if m.max() == 0: continue
            bord = np.zeros_like(m); cv2.polylines(bord, [pts], True, 255, max(1, w // 300), cv2.LINE_AA, 4)
            c = q.mean(0); v = (c - (cx, cy)) / R
            L.append((x0, y0, x1, y1, m, bord, c, v * r.uniform(1.6, 3.) + r.uniform(-.12, .12, 2), r.uniform(-150, 150), r.uniform(.7, 1.5), int(r.integers(4))))
    return sorted(L, key=lambda t: t[9])


def eclats(img, p, g, sort):
    h, w = img.shape[:2]; e = 1 - p
    if p >= .995: return img
    r = np.zeros_like(img); q = e ** 1.5
    for x0, y0, x1, y1, m, bord, c, v, rot, pr, eclat in _eclats(w, h, g % 4):
        M = cv2.getRotationMatrix2D((float(c[0] - x0), float(c[1] - y0)), rot * q, (1 + (pr - .8) * q) * (1 - .35 * q))
        M[:, 2] += (v[0] * q * w * 1.1 + x0, v[1] * q * h * .8 + y0 + h * .28 * q * q * pr)
        co = cv2.transform(np.array([[(0, 0), (x1 - x0, 0), (x1 - x0, y1 - y0), (0, y1 - y0)]], np.float32), M)[0]
        a0, b0 = np.maximum(np.floor(co.min(0)).astype(int), 0); a1, b1 = np.minimum(np.ceil(co.max(0)).astype(int), (w, h))
        if a1 - a0 < 2 or b1 - b0 < 2: continue
        M[:, 2] -= (a0, b0); t = (int(a1 - a0), int(b1 - b0))
        l = cv2.convertScaleAbs(img[y0:y1, x0:x1], alpha=1 - .12 * eclat * min(1, q * 3), beta=26 * (eclat == 0) * min(1, q * 3))
        l = cv2.add(l, _teinte(bord, [min(1., q * 5) * z for z in ((235, 255, 240) if eclat % 2 else (120, 235, 160))]))
        l = cv2.warpAffine(l, M, t, borderMode=cv2.BORDER_REPLICATE); k = _x3(cv2.warpAffine(m, M, t))
        z = r[b0:b1, a0:a1]; r[b0:b1, a0:a1] = cv2.add(_mul(z, cv2.bitwise_not(k)), _mul(l, k))
    return r


@functools.lru_cache(4)
def _c_balai(w, h, s):
    x, y = _grille(w, h, 8); return _carte((x if s else 1 - x) + y * .45, w, h)


def balayage(img, p, g, sort):
    h, w = img.shape[:2]; c = _c_balai(w, h, g % 2); q = p * 1.5 - .25
    m = _seuil(c, q, 2500); pt = (w // 4, h // 4)
    cc = cv2.resize(c, pt, interpolation=cv2.INTER_NEAREST); d = cv2.absdiff(cc, np.full_like(cc, int(np.clip(q * 60000, 0, 65535))))
    fin = cv2.subtract(255, cv2.convertScaleAbs(d, alpha=.085)); large = cv2.subtract(255, cv2.convertScaleAbs(d, alpha=.016)); large = _mul(large, large)
    if not -.02 < q < 1.02: k = max(0., 1 - 5 * max(-.02 - q, q - 1.02)); fin, large = (cv2.convertScaleAbs(z, alpha=k) for z in (fin, large))
    l = cv2.add(_x3(fin), _teinte(large, (30, 190, 90)))
    return cv2.add(_mul(img, _x3(m)), cv2.resize(l, (w, h), interpolation=cv2.INTER_LINEAR))


def traverse(img, p, g, sort):
    """on fonce a travers l'image"""
    e = 1 - p
    if e < .01: return img
    z = 1 + 2.6 * e ** 1.6 if not sort else 1 + 3.4 * e ** 1.6
    h, w = img.shape[:2]; s = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA) if e > .12 else img
    r = E.moyenne([E.aff(s, z * (1 + .42 * e * i / 7), rot=(5 if g % 2 else -5) * e) for i in range(8)])
    r = E.expo(r, 1 + .5 * np.sin(np.pi * p)); r = r if e <= .12 else cv2.resize(r, (w, h), interpolation=cv2.INTER_LINEAR)
    return E.expo(r, min(1., p * 4 + .1))


@functools.lru_cache(6)
def _ordre(a, b, g): return np.random.default_rng(g).permutation(a * b).reshape(b, a).astype(np.float32) / (a * b)


def pixels(img, p, g, sort):
    h, w = img.shape[:2]; n = (6, 9, 14, 22, 36, 60)[min(5, int(p * 6))]; n2 = max(4, int(round(n * h / w)))
    if p >= .97: return img
    s = cv2.resize(img, (n, n2), interpolation=cv2.INTER_AREA); o = _ordre(n, n2, g % 8); u = p * 1.25
    s = cv2.convertScaleAbs(s, alpha=1.12); s[o > u * 1.6] = 0; s[(o > u * 1.6 - .09) & (o <= u * 1.6)] = VERT if p < .6 else (255, 255, 255)
    r = cv2.resize(s, (w, h), interpolation=cv2.INTER_NEAREST)
    if p > .55: k = _lisse((p - .55) / .42); r = cv2.addWeighted(img, k, r, 1 - k, 0)
    return r


@functools.lru_cache(4)
def _perfos(w, h):
    """bande noire, trous arrondis ; une periode = h + ecart"""
    H = h + int(h * .045); b = int(w * .10); m = np.zeros((H, w), np.uint8); n = max(6, round(H / (w * .135))); pas = H / n
    for i in range(n):
        for x in (b // 2, w - 1 - b // 2):
            a, c = int(b * .27), int(pas * .27); y = int((i + .5) * pas); r = max(1, a // 2)
            cv2.rectangle(m, (x - a + r, y - c), (x + a - r, y + c), 255, -1); cv2.rectangle(m, (x - a, y - c + r), (x + a, y + c - r), 255, -1)
            for u in (-1, 1):
                for v in (-1, 1): cv2.circle(m, (x + u * (a - r), y + v * (c - r)), r, 255, -1, cv2.LINE_AA)
    return _x3(m), b


def pellicule(img, p, g, sort):
    """la bande defile et s'arrete sur l'image"""
    h, w = img.shape[:2]; e = 1 - p
    if p >= .995: return img
    trous, b = _perfos(w, h); H = trous.shape[0]; k = _lisse(e * 2.4)                # k : place prise par la bande
    larg = int(w - 2 * b * 1.0); hh = H - int(h * .045); f = trous.copy(); y0 = (H - hh) // 2
    f[y0:y0 + hh, b:b + larg] = cv2.resize(img, (larg, hh), interpolation=cv2.INTER_LINEAR)
    d = 3 * H * e ** 1.8 * (1 if g % 2 else -1); r = np.roll(f, int(d) % H, 0)
    v = int(abs(3 * H * 1.8 * e ** .8) / 14 * .30)                                  # flou de vitesse
    if v > 2: r = cv2.blur(r, (1, v | 1))
    r = r[y0:y0 + h]
    if r.shape[0] < h: r = cv2.copyMakeBorder(r, 0, h - r.shape[0], 0, 0, cv2.BORDER_REFLECT)
    z = 1 + (w / larg - 1) * (1 - k); r = E.aff(r, z) if k < 1 else r
    return E.expo(r, min(1., p * 5)) if p < .2 else r


@functools.lru_cache(6)
def _c_encre(w, h, g):
    """taches d'encre qui boivent le papier"""
    x, y = _grille(w, h); a = h / w; r = np.random.default_rng(g + 5); f = np.full(x.shape, 9., np.float32)
    B = E._bruit().astype(np.float32) / 255; o = r.integers(0, 256, 2); t = max(x.shape)
    n1 = cv2.resize(B[o[0]:o[0] + 300, o[1]:o[1] + 300], (t, t))[:x.shape[0], :x.shape[1]]
    n2 = cv2.resize(B[o[1]:o[1] + 480, o[0]:o[0] + 480], (t, t))[::-1][:x.shape[0], :x.shape[1]]
    for i in range(7):
        cx, cy = (.5, .5 * a) if i == 0 else (r.random(), r.random() * a)
        f = np.minimum(f, np.hypot(x - cx, y * a - cy) + (0 if i == 0 else r.uniform(.05, .3)))
    return _carte(f + n1 * .34 + n2 * .26, w, h)


def encre(img, p, g, sort):
    h, w = img.shape[:2]; c = _c_encre(w, h, g % 4)
    m = _seuil(c, p, 1500); lavis = _seuil(c, p - .02, 7000)
    return _mul(img, _x3(cv2.addWeighted(m, .5, lavis, .5, 0)))


def lamelles(img, p, g, sort):
    """bandes verticales qui arrivent une sur deux par le haut et par le bas"""
    h, w = img.shape[:2]; n = 7; r = np.zeros_like(img); X = np.linspace(0, w, n + 1).astype(int)
    for i in range(n):
        j = i if g % 2 else n - 1 - i; q = _sort((p - j * .4 / n) / .6); d = int(round(h * (1 - q))); a, b = X[i], X[i + 1]
        if d >= h: continue
        v = int(h * .05 * (1 - q)); s = img[:, a:b] if v < 2 else cv2.blur(img[:, a:b], (1, v | 1))
        if i % 2: r[d:, a:b] = s[:h - d]
        else: r[:h - d, a:b] = s[d:]
        if d: y = min(h - 1, d) if i % 2 else h - d - 1; r[max(0, y - max(1, h // 320)):y + max(1, h // 320), a:b] = VERT
    return r


def bascule(img, p, g, sort):
    """panneau en 3D qui pivote et se remet a plat"""
    h, w = img.shape[:2]; e = 1 - p; s = 1 if g % 2 else -1
    if p >= .995: return img
    t = np.deg2rad(96 * e) * s; F = 1.5 * max(w, h); co, si = np.cos(t), np.sin(t); ch = .5 * w * s
    P = []
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        X = (x - ch) * co + ch; Z = abs((x - ch) * si) + .30 * F * np.sin(np.pi * p) * .6; k = F / (F + Z); P.append((X * k + w / 2, y * k + h / 2))
    if abs(P[1][0] - P[0][0]) < 3: return np.zeros_like(img)
    M = cv2.getPerspectiveTransform(np.array([(0, 0), (w, 0), (w, h), (0, h)], np.float32), np.array(P, np.float32))
    r = cv2.warpPerspective(E.expo(img, .35 + .65 * co if co > 0 else .3), M, (w, h))
    q = np.round(np.array(P) * 16).astype(np.int32); cv2.polylines(r, [q.reshape(-1, 1, 2)], True, tuple(int(z * min(1, e * 3)) for z in VERT), max(1, w // 270), cv2.LINE_AA, 4)
    return r


def cathode(img, p, g, sort):
    """vieil ecran qui s'allume : un trait, puis l'image"""
    h, w = img.shape[:2]; r = np.zeros_like(img)
    if p >= .995: return img
    a = _sort(p / .4); b = _lisse((p - .28) / .72) ** 1.5; lw, lh = max(4, int(w * a)), max(max(3, h // 200), int(h * b)); x, y = (w - lw) // 2, (h - lh) // 2
    bl = 1 - _lisse((p - .25) / .6)
    s = cv2.convertScaleAbs(cv2.resize(img, (lw, lh), interpolation=cv2.INTER_AREA), alpha=1 + .6 * bl, beta=215 * bl); r[y:y + lh, x:x + lw] = s
    pt = cv2.resize(r, (max(1, w // 8), max(1, h // 8)), interpolation=cv2.INTER_AREA); l = cv2.GaussianBlur(pt, (0, 0), w / 8 * .05)
    l = cv2.multiply(l, (.55, 1., .7, 0)); return cv2.add(r, cv2.convertScaleAbs(cv2.resize(l, (w, h)), alpha=1.3 * bl))


_T = dict(griffure=("Coup de griffes", 14, griffure), papier=("Papier déchiré", 14, papier), spirale=("Spirale", 13, spirale), eclats=("Éclats de verre", 15, eclats),
          balayage=("Balayage lumineux", 14, balayage), traverse=("Zoom traversant", 10, traverse), pixels=("Pixels", 12, pixels), pellicule=("Bande de film", 14, pellicule),
          encre=("Encre", 16, encre), lamelles=("Lamelles", 14, lamelles), bascule=("Bascule 3D", 14, bascule), cathode=("Vieil écran", 12, cathode))
ENTREES = {i: v[:2] for i, v in _T.items()}
SORTIES = {i: v[:2] for i, v in _T.items()}
_DOUX = ("spirale", "traverse", "papier", "eclats", "bascule", "pellicule")      # celles qui freinent en arrivant


def _duree(N, n): return min(N, max(3, n // 2)) if n < 2 * N else N              # plan tres court : transition raccourcie


def entree(id, img, k, n, graine):
    N = _duree(ENTREES[id][1], n)
    if k >= N: return img
    p = (k + 1) / (N + 1); return _T[id][2](img, _sort(p) if id in _DOUX else p, int(graine), False)


def sortie(id, img, reste, n, graine):
    N = _duree(SORTIES[id][1], n)
    if reste >= N: return img
    p = (reste + .4) / (N + .4); return _T[id][2](img, 1 - (1 - p) ** 2 if id in _DOUX else p, int(graine) + 1, True)


# ---------------------------------------------------------------- effets sur toute la duree du plan
def _alea(k, g): return np.random.default_rng((int(g) * 7919 + int(k) * 104729) & 0x7fffffff)


def f_glitch(img, k, n, f, g, etat):
    """rafales courtes : bandes decalees, couleurs separees, blocs"""
    c = _alea(k // 14, g); debut, long = c.integers(0, 7), 3 + int(4 * f); j = k % 14 - debut; fort = 0 <= j < long
    r = _alea(k // 2, g + 1); h, w = img.shape[:2]; a = f * (1. if fort else .16); d = int(w * .03 * a * r.uniform(.6, 1.4)) + 1
    b, v, o = cv2.split(img); im = cv2.merge([np.roll(b, d, 1), v, np.roll(o, -d, 1)])
    if not fort: return im
    for _ in range(4 + int(8 * f)):
        y = int(r.integers(0, h)); e = int(h * r.choice((.006, .015, .04, .08))) + 2; q = int(w * .22 * f * r.uniform(-1, 1)); im[y:y + e] = np.roll(im[y:y + e], q, 1)
    for _ in range(int(5 * f)):
        y, x = int(r.integers(0, h)), int(r.integers(0, w)); z = im[y:y + int(h * .02) + 2, x:x + int(w * .28)]; z[:] = cv2.bitwise_and(z, (40, 255, 120, 0)) if r.random() < .6 else cv2.bitwise_not(z)
    return im


@functools.lru_cache(4)
def _lignes(w, h):
    l = np.full((h, 1), 255, np.uint8); pas = max(2, round(h / 320)); l[(np.arange(h) // pas) % 2 == 0] = 205; return cv2.merge([cv2.repeat(l, 1, w)] * 3)


@functools.lru_cache(4)
def _neige(w, h):
    a, b = w // 2, h // 2; g = np.random.default_rng(5).normal(0, 1, (b + 64, a + 64)).astype(np.float32); g = cv2.blur(g, (5, 1)) * 2.2
    return np.clip(g * 26 + 60, 0, 120).astype(np.uint8)


def f_vhs(img, k, n, f, g, etat):
    h, w = img.shape[:2]; r = _alea(k, g); s = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    y, cr, cb = cv2.split(cv2.cvtColor(s, cv2.COLOR_BGR2YCrCb)); q = int(w * .05 * f) | 1; d = int(w * .007 * f) + 1
    cr, cb = (np.roll(cv2.convertScaleAbs(cv2.blur(z, (q, 3)), alpha=1 - .18 * f, beta=128 * .18 * f), d * u, 1) for z, u in ((cr, 1), (cb, 2)))
    a, b = r.integers(0, 64, 2); y = cv2.addWeighted(cv2.blur(y, (3, 1)), 1, _neige(w, h)[a:a + h // 2, b:b + w // 2], .55 * f, -60 * .55 * f + 7 * f)
    H = h // 2; t = int((k * .011 % 1.25) * H); e = int(H * .045)                                    # bande de tracking qui descend
    for i in range(0, e, 3):
        if 0 <= t + i < H: y[t + i:t + i + 3] = np.roll(cv2.convertScaleAbs(y[t + i:t + i + 3], alpha=1.1, beta=26 * f), int(w * .06 * f * np.sin(i * .5 + k)), 1)
    b0 = int(H * .016); y[-b0:] = np.roll(y[-b0:], int(w * .12 * f + r.integers(0, 9)), 1)
    x = cv2.resize(cv2.cvtColor(cv2.merge([y, cr, cb]), cv2.COLOR_YCrCb2BGR), (w, h), interpolation=cv2.INTER_LINEAR)
    x = E.aff(x, 1, dx=np.sin(k * 1.9) * w * .0018 * f); return cv2.addWeighted(x, 1 - .8 * f, _mul(x, _lignes(w, h)), .8 * f, 0)


def f_secousse(img, k, n, f, g, etat):
    q = lambda a, b: np.sin(k * a + g) * .6 + np.sin(k * b + g * 2.1) * .4
    a = f * (.55 + .45 * np.sin(k * .31 + g)); h, w = img.shape[:2]
    return E.aff(img, 1 + .055 * f, q(1.9, 3.1) * w * .024 * a, q(2.3, 1.3) * w * .024 * a, q(1.5, 2.7) * 1.3 * a)


def f_aberration(img, k, n, f, g, etat):
    e = .006 + .026 * f * (.8 + .2 * np.sin(k * .25)); b, v, r = cv2.split(img); return cv2.merge([E.aff(b, 1 + e), v, E.aff(r, 1 + e * .5, dx=-e * .35 * img.shape[1])])


def _garde(etat, nom, img):
    z = etat.get(nom); return z if z is not None and z.shape == img.shape else None


def f_trainees(img, k, n, f, g, etat):
    z = _garde(etat, "t", img); r = img if z is None else cv2.max(img, cv2.convertScaleAbs(z, alpha=.62 + .32 * f, beta=-2)); etat["t"] = r
    return cv2.addWeighted(img, .35, r, .65, 0)


def f_echos(img, k, n, f, g, etat):
    L = etat.setdefault("e", []); L.append(img)
    if L[0].shape != img.shape: L[:] = [img]
    del L[:-10]; r = img; p = .28 + .30 * f
    for i, d in enumerate((9, 6, 3)):
        if len(L) > d: r = cv2.addWeighted(r, 1 - p * (.45 + .2 * i), E.aff(L[-1 - d], 1 + .035 * (3 - i) * f), p * (.45 + .2 * i), 0)
    return r


def f_dedoublement(img, k, n, f, g, etat):
    h, w = img.shape[:2]; d = w * (.03 + .09 * f) * (.75 + .25 * np.sin(k * .22)); a, b = E.aff(img, 1.03, dx=d), E.aff(img, 1.03, dx=-d)
    p = .30 + .25 * f; q = cv2.addWeighted(a, .5, b, .5, 0); return cv2.addWeighted(cv2.max(img, cv2.convertScaleAbs(q, alpha=.8)), p, img, 1 - p, 0)


def f_halo(img, k, n, f, g, etat):
    h, w = img.shape[:2]; p = cv2.resize(img, (w // 8, h // 8), interpolation=cv2.INTER_AREA); s = max(90., float(np.percentile(p.max(2)[::2, ::2], 80)))
    l = cv2.convertScaleAbs(cv2.subtract(p, (s * .85,) * 3 + (0,)), alpha=1.7); l = cv2.addWeighted(cv2.GaussianBlur(l, (0, 0), w / 8 * .035), .5, cv2.GaussianBlur(l, (0, 0), w / 8 * .12), .8, 0)
    return cv2.addWeighted(img, 1 - .12 * f, cv2.resize(l, (w, h), interpolation=cv2.INTER_LINEAR), .9 * f, 0)


@functools.lru_cache(2)
def _gros_grain(w, h):
    g = np.random.default_rng(9).normal(0, 1, (h + 128, w + 128)).astype(np.float32); s = max(.7, h / 1100.); g = cv2.GaussianBlur(g, (0, 0), s); g /= g.std()
    return np.clip(g * 22 + 64, 0, 128).astype(np.uint8)


def f_grain(img, k, n, f, g, etat):
    h, w = img.shape[:2]; a, b = _alea(k, g).integers(0, 128, 2); z = _gros_grain(w, h)[a:a + h, b:b + w]; q = .15 + .75 * f; return cv2.addWeighted(img, 1, _x3(z), q, -64 * q)


def f_loupe(img, k, n, f, g, etat):
    """bulle de verre qui se promene"""
    h, w = img.shape[:2]; x, y = _grille(w, h, 8); cx, cy = .5 + .17 * np.sin(k * .06 + g), .45 + .12 * np.sin(k * .083 + g * 2); R = .27 + .10 * f
    X, Y = (x - cx) * w, (y - cy) * h; d = np.hypot(X, Y) / (R * w); m = np.clip(1 - d * d, 0, 1); a = -(.30 + .32 * f) * m ** .6
    r = _remap(img, X * a, Y * a); c = (int(cx * w * 16), int(cy * h * 16)); l = np.zeros((h // 2, w // 2), np.uint8)
    cv2.circle(l, (c[0] // 2, c[1] // 2), int(R * w * 8), 200, max(1, w // 270), cv2.LINE_AA, 4); cv2.ellipse(l, (c[0] // 32, c[1] // 32), (int(R * w * .41), int(R * w * .41)), 0, 205, 250, 255, max(2, w // 130), cv2.LINE_AA)
    return cv2.addWeighted(r, 1, cv2.resize(_x3(cv2.blur(l, (3, 3))), (w, h)), .55, 0)


def f_miroir(img, k, n, f, g, etat):
    """moitie gauche refletee a droite ; force = part du reflet"""
    h, w = img.shape[:2]; m = w // 2; r = img.copy(); r[:, w - m:] = cv2.flip(img[:, :m], 1)
    return r if f > .97 else cv2.addWeighted(r, .35 + .65 * f, img, .65 - .65 * f, 0)


def f_contours(img, k, n, f, g, etat):
    """contours en neon vert sur l'image assombrie"""
    h, w = img.shape[:2]; d = max(1, round(w / 540)) if w > h else max(1, round(h / 960)); s = cv2.cvtColor(img if d == 1 else cv2.resize(img, (w // d, h // d), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    s = cv2.blur(cv2.blur(s, (3, 3)), (3, 3)); t = cv2.max(cv2.convertScaleAbs(cv2.Sobel(s, cv2.CV_16S, 1, 0)), cv2.convertScaleAbs(cv2.Sobel(s, cv2.CV_16S, 0, 1)))
    seuil = max(10., float(np.percentile(t[::5, ::5], 86))); t = cv2.convertScaleAbs(cv2.subtract(t, (seuil, 0, 0, 0)), alpha=min(9., 150. / seuil))
    if d > 1: t = cv2.resize(t, (w, h), interpolation=cv2.INTER_LINEAR)
    p = cv2.resize(t, (w // 8, h // 8), interpolation=cv2.INTER_AREA); l = cv2.addWeighted(cv2.GaussianBlur(p, (0, 0), w / 8 * .012), 1.2, cv2.GaussianBlur(p, (0, 0), w / 8 * .05), 1., 0); l = cv2.resize(l, (w, h), interpolation=cv2.INTER_LINEAR)
    r = cv2.add(E.expo(img, 1 - .82 * f), _teinte(l, [q * .8 * f for q in VERT])); coeur = cv2.convertScaleAbs(t, alpha=f)
    return cv2.add(r, cv2.merge([cv2.convertScaleAbs(coeur, alpha=.45), coeur, cv2.convertScaleAbs(coeur, alpha=.65)]))


def f_strobe(img, k, n, f, g, etat):
    """2,5 battements par seconde a 25 i/s, montee et descente adoucies : jamais plus de 3 flashs par seconde"""
    a = .5 - .5 * np.cos(2 * np.pi * (k % 10) / 10); return cv2.convertScaleAbs(img, alpha=1 - .45 * f + f * (.75 * a ** 2), beta=14 * f * a ** 2)


def f_ondulation(img, k, n, f, g, etat):
    h, w = img.shape[:2]; x, y = _grille(w, h, 8); t = k * .16; return _remap(img, np.sin(y * 11 + t) * w * .028 * f + np.sin(y * 23 - t * 1.4) * w * .009 * f, np.sin(x * 8 + t * 1.2) * w * .016 * f)


def f_pulsation(img, k, n, f, g, etat):
    """coup de zoom regulier, deux fois par seconde"""
    a = np.exp(-(k % 12) / 3.); r = E.aff(img, 1 + .11 * f * a)
    return r if a < .3 else cv2.addWeighted(r, .6, E.aff(img, 1 + .17 * f * a), .4, 0)


def f_griffes(img, k, n, f, g, etat):
    """un coup de griffes lumineux toutes les deux secondes"""
    j = k % 50 - 4
    if not 0 <= j < 16: return img
    h, w = img.shape[:2]; c = _c_griffure(w, h, (int(g) + k // 50) % 4, .55); m = _seuil(c, min(.02 + .42 * _sort(j / 5.), .44), 900); q = f * (1 - _lisse((j - 7) / 9.))
    d = max(1, w // 270); gros = cv2.dilate(m, np.ones((2 * d + 1, 2 * d + 1), np.uint8)); bord = cv2.subtract(gros, m)
    l = cv2.GaussianBlur(cv2.resize(gros, (w // 8, h // 8), interpolation=cv2.INTER_AREA), (0, 0), w / 8 * .022); l = cv2.subtract(cv2.resize(l, (w, h), interpolation=cv2.INTER_LINEAR), m)
    r = _mul(img, _x3(cv2.bitwise_not(cv2.convertScaleAbs(gros, alpha=q))))                    # entaille noire, bord vif, lueur verte autour
    return cv2.add(cv2.add(r, _teinte(bord, [z * q for z in (150, 255, 200)])), _teinte(l, [z * .75 * q for z in VERT]))


_F = dict(glitch=("Glitch", f_glitch), vhs=("Cassette VHS", f_vhs), secousse=("Secousse", f_secousse), aberration=("Aberration", f_aberration), trainees=("Traînées de lumière", f_trainees),
          echos=("Échos", f_echos), dedoublement=("Dédoublement", f_dedoublement), halo=("Halo", f_halo), grain=("Grain de pellicule", f_grain), loupe=("Loupe", f_loupe), miroir=("Miroir", f_miroir),
          contours=("Contours néon", f_contours), strobe=("Strobe doux", f_strobe), ondulation=("Ondulation", f_ondulation), pulsation=("Pulsation", f_pulsation), griffes=("Griffes", f_griffes))
EFFETS = {i: v[0] for i, v in _F.items()}


def effet(id, img, k, n, force, graine, etat):
    f = min(1., max(0., float(force)))
    if f < .01: return img
    return _F[id][1](img, k, n, f, int(graine), etat if etat is not None else {})
