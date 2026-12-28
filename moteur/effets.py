"""Les effets releves dans le clip, image par image. Tout reste en uint8 pour aller vite."""
import functools
import numpy as np, cv2


def aff(img, z=1., dx=0., dy=0., rot=0., cx=.5, cy=.5, interp=cv2.INTER_LINEAR):
    """zoom / deplacement / rotation, bords en miroir comme dans le clip"""
    if abs(z - 1) < 1e-4 and abs(dx) < .01 and abs(dy) < .01 and abs(rot) < 1e-3:
        return img
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w * cx, h * cy), rot, z)
    M[:, 2] += (dx, dy)
    return cv2.warpAffine(img, M, (w, h), flags=interp, borderMode=cv2.BORDER_REFLECT)


def flou(img, r):
    """gros flou d'objectif, calcule en petit"""
    if r < .6:
        return img
    h, w = img.shape[:2]
    d = 1 if r < 3 else 2 if r < 8 else 4
    s = cv2.resize(img, (w // d, h // d), interpolation=cv2.INTER_AREA) if d > 1 else img
    k = max(1, int(round(r / d))) * 2 + 1
    s = cv2.blur(cv2.blur(s, (k, k)), (k, k))
    return cv2.resize(s, (w, h), interpolation=cv2.INTER_LINEAR) if d > 1 else s


def moyenne(imgs):
    a = np.zeros(imgs[0].shape, np.float32)
    for i in imgs:
        cv2.accumulate(i, a)
    return cv2.convertScaleAbs(a, alpha=1 / len(imgs))


def _petit(img, f):
    h, w = img.shape[:2]
    s = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    return cv2.resize(f(s), (w, h), interpolation=cv2.INTER_LINEAR)


def aspire(img, force, z=1.):
    """flou radial : l'image est aspiree vers le centre"""
    return _petit(img, lambda s: moyenne([aff(s, z * (1 + force * k / 11)) for k in range(12)]))


def tourbillon(img, angle, z=1.):
    return _petit(img, lambda s: moyenne([aff(s, z * (1 + .015 * k), rot=angle * k / 15) for k in range(16)]))


def file_v(img, dy, etire):
    """glissade verticale : decalage + trainee"""
    h = img.shape[0]
    img = aff(img, dy=dy * h)
    k = int(etire * h) | 1
    return cv2.blur(cv2.blur(img, (1, k)), (1, max(1, k // 2) | 1)) if k > 2 else img


_x = np.arange(256, dtype=np.float32)
_FLASH = np.dstack([np.clip(v, 0, 255).astype(np.uint8) for v in (205 + _x * 3, 78 + _x * 5.2, 38 + _x * 5.6)])


def flash(img, force=1.):
    """une image surexposee, ombres bleues"""
    f = cv2.LUT(flou(img, img.shape[0] / 110.), _FLASH)
    return f if force >= 1 else cv2.addWeighted(f, force, img, 1 - force, 0)


def expo(img, g):
    return img if abs(g - 1) < .01 else cv2.convertScaleAbs(img, alpha=g)


def rayons_x(img):
    """noir et blanc brutal, lisere cyan"""
    h, w = img.shape[:2]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(g, (0, 0), max(1., h / 540))
    s = max(12., float(np.percentile(g[::6, ::6], 72)))
    lut = lambda a, b: np.clip((_x - a) / (b - a + 1e-3) * 255, 0, 255).astype(np.uint8)
    return cv2.merge([cv2.LUT(g, lut(s * .88, s * 1.10)), cv2.LUT(g, lut(s * .95, s * 1.15)), cv2.LUT(g, lut(s * 1.06, s * 1.28))])


@functools.lru_cache(4)
def _torsion(w, h, q):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    a = q / 10.
    v = y / h
    dx = np.sin(v * np.pi * 2.2 + .6) * a * w * .055 * (1 - v * .55)
    dy = -np.exp(-((x / w - .5) / .55) ** 2) * a * h * .05
    return cv2.convertMaps(x + dx, y + dy, cv2.CV_16SC2)


def torsion(img, a):
    q = int(round(a * 10))
    if q == 0:
        return img
    h, w = img.shape[:2]
    m = _torsion(w, h, q)
    return cv2.remap(img, m[0], m[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------------------------------------------------------------- couleurs
def _courbe(pts):
    x, y = zip(*pts)
    # interpolation douce monotone
    x, y = np.array(x, float), np.array(y, float)
    d = np.diff(y) / np.diff(x)
    m = np.r_[d[0], [0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(d[:-1], d[1:])], d[-1]]
    k = np.clip(np.searchsorted(x, _x, side="right") - 1, 0, len(x) - 2)
    hh = x[k + 1] - x[k]; t = (_x - x[k]) / hh
    r = (2 * t**3 - 3 * t**2 + 1) * y[k] + (t**3 - 2 * t**2 + t) * hh * m[k] + (-2 * t**3 + 3 * t**2) * y[k + 1] + (t**3 - t**2) * hh * m[k + 1]
    return np.clip(r, 0, 255)


def _table(d):
    p = sorted(d.items())
    return np.interp(np.arange(256), [a for a, _ in p], [b for _, b in p])


# teinte OpenCV 0..179 : jaune->orange, vert->turquoise, bleu->bleu petrole, peau preservee
_TEINTE = _table({0: 0, 14: 13, 20: 15, 28: 18, 36: 24, 46: 60, 60: 82, 90: 91, 105: 100, 125: 107, 140: 128, 160: 165, 179: 179}).astype(np.uint8)
_SAT = _table({0: 1.12, 8: 1.05, 16: 1.12, 24: 1.3, 40: .7, 60: .75, 80: 1.05, 95: 1.35, 110: 1.15, 130: .85, 160: 1.1, 179: 1.12})
_SAT = np.clip(_SAT * 128, 0, 255).astype(np.uint8)


@functools.lru_cache(64)
def _tons(noir, blanc, style):
    """noir = luminosite mediane du rush, blanc = hautes lumieres ; ramene tout vers la nuit"""
    jour = np.clip((noir - 45) / 70., 0, 1)                 # 0 = deja de nuit, 1 = plein jour
    g = np.clip(235. / max(blanc, 60), 1, 1.7)              # rush trop sombre : on rouvre
    e = np.clip(_x * g, 0, 255)
    c = _courbe([(0, 0), (24, 13 - 6 * jour), (64, 50 - 24 * jour), (128, 124 - 46 * jour), (192, 204 - 44 * jour), (255, 250 - 34 * jour)])
    y = np.interp(e, _x, c)
    omb = np.exp(-(y / 60.) ** 2)
    b = y * (1.05 if style == "nuit" else 1.0) + omb * 13
    v = y * (.97 - .02 * jour) + omb * 4
    r = y * (1.0 - .10 * np.clip(1 - y / 130, 0, 1)) + omb * 1
    if style == "rouge":
        c = np.clip((y - 150) / 105, 0, 1) ** 1.6              # le coeur du fumigene reste clair
        b, v, r = y * (.56 + .34 * c) + omb * 12, y * (.24 + .60 * c) + omb * 1, y * 1.16 + omb * 9
    c = np.clip((y - 170) / 85, 0, 1)                          # les tres hautes lumieres restent presque blanches
    m = dict(turquoise=(1.16, 1.10, .62), violet=(1.22, .66, 1.02), **{"or": (.52, .90, 1.18)}).get(style)
    if m: b, v, r = [q * (k + (1 - k) * .7 * c) for q, k in zip((b, v, r), m)]
    return np.dstack([np.clip(q, 0, 255).astype(np.uint8) for q in (b, v, r)])


@functools.lru_cache(8)
def _vignette(w, h):
    y, x = np.mgrid[0:h // 8, 0:w // 8].astype(np.float32)
    d = np.hypot((x / (w // 8) - .5) * 1.25, (y / (h // 8) - .5) * 1.15)
    v = 1 - .62 * np.clip((d - .30) / .5, 0, 1) ** 1.5
    return cv2.merge([cv2.resize((v * 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_CUBIC)] * 3)


@functools.lru_cache(4)
def _lueur(w, h):
    y, x = np.mgrid[0:h // 8, 0:w // 8].astype(np.float32)
    d = np.hypot((x / (w // 8) - .62) * .95, (y / (h // 8) - .18) * .95)
    m = np.clip(1.22 - d * 1.15, .30, 1)
    return cv2.merge([cv2.resize((m * 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_CUBIC)] * 3)


@functools.lru_cache(4)
def _grain(w, h):
    g = np.random.default_rng(7).normal(0, 5, (h + 64, w + 64)).astype(np.float32)
    g = cv2.GaussianBlur(g, (0, 0), .8) * 1.7
    return cv2.merge([np.clip(g + 8, 0, 16).astype(np.uint8)] * 3)


def etalonner(img, noir, blanc, style="nuit", graine=0, force=1., seule=False):
    """seule : uniquement la couleur, sans vignette, nettete, halo ni grain"""
    if force <= .01 or style == "naturel": return img
    h, w = img.shape[:2]
    brut = img
    x = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    t, s, v = cv2.split(x)
    s = cv2.multiply(s, cv2.LUT(t, _SAT), scale=1 / 128.)
    x = cv2.cvtColor(cv2.merge([cv2.LUT(t, _TEINTE), s, v]), cv2.COLOR_HSV2BGR)
    N = (int(noir / 6) * 6, int(blanc / 10) * 10)
    if style == "rouge":
        m = np.full((h, w, 3), 118, np.uint8) if seule else _lueur(w, h)     # lumiere rouge venue du fond, premier plan plus froid
        x = cv2.add(cv2.multiply(cv2.LUT(x, _tons(*N, "rouge")), m, scale=1 / 255.),
                    cv2.multiply(cv2.LUT(x, _tons(*N, "nuit")), cv2.bitwise_not(m), scale=1 / 255.))
    else:
        x = cv2.LUT(x, _tons(*N, "nuit" if style in ("naturel", "noirblanc") else style))
        if style == "noirblanc":
            q = cv2.cvtColor(x, cv2.COLOR_BGR2GRAY); x = cv2.merge([cv2.convertScaleAbs(q, alpha=1.12, beta=3), cv2.convertScaleAbs(q, alpha=1.10), cv2.convertScaleAbs(q, alpha=1.08)])
    if seule: return cv2.addWeighted(x, force, brut, 1 - force, 0)
    x = cv2.multiply(x, _vignette(w, h), scale=1 / 255.)
    # nettete
    x = cv2.addWeighted(x, 1.45, cv2.GaussianBlur(x, (0, 0), max(1., h / 900.)), -.45, 0)
    # lumieres : halo + trait anamorphique bleu
    p = cv2.resize(x, (w // 8, h // 8), interpolation=cv2.INTER_AREA)
    lum = cv2.max(cv2.max(p[..., 0], p[..., 1]), p[..., 2])
    pts = cv2.subtract(lum, cv2.blur(lum, (w // 8 // 6 | 1, h // 8 // 6 | 1)))
    pts = cv2.convertScaleAbs(cv2.subtract(pts, 92), alpha=2.2)
    trait = cv2.blur(cv2.blur(pts, ((w // 8 // 4) | 1, 1)), ((w // 8 // 7) | 1, 1))
    trait = cv2.convertScaleAbs(trait, alpha=4.0)
    halo = cv2.GaussianBlur(cv2.subtract(p, (125, 125, 125, 0)), (0, 0), h / 8 / 38)
    halo = cv2.add(halo, cv2.merge([cv2.convertScaleAbs(trait, alpha=q) for q in (.62, .34, .12)]))
    x = cv2.add(x, cv2.resize(halo, (w, h), interpolation=cv2.INTER_LINEAR))
    g = _grain(w, h)
    a, b = (graine * 37) % 64, (graine * 23) % 64
    x = cv2.subtract(cv2.add(x, g[a:a + h, b:b + w]), (8, 8, 8, 0))
    return x if force >= 1 else cv2.addWeighted(x, force, brut, 1 - force, 0)


@functools.lru_cache(2)
def _fuite(w, h):
    a, b = w // 8, h // 8
    y, x = np.mgrid[0:b, 0:a * 2].astype(np.float32)
    im = np.zeros((b, a * 2, 3), np.float32)
    for cx, cy, r, c in ((.55, .15, .20, (255, 95, 30)), (.75, .62, .30, (150, 48, 40)), (1.25, .30, .24, (235, 110, 25))):
        d = np.hypot(x / a - cx, (y - cy * b) / a) / r
        im += np.exp(-np.abs(d - .8) ** 2 * 14)[..., None] * np.array(c) * .55 * np.clip(1.6 - np.abs(x / a - cx) * 4, 0, 1)[..., None]
        im += np.exp(-d ** 2 * 2.2)[..., None] * np.array(c) * .30
    return cv2.GaussianBlur(np.clip(im, 0, 255).astype(np.uint8), (0, 0), a / 60)


def fuite_bleue(img, p, force=1.):
    """reflet d'objectif bleu qui traverse l'image"""
    h, w = img.shape[:2]
    f = _fuite(w, h)
    k = int((w // 8) * np.clip(p, 0, 1) * .98)
    c = cv2.convertScaleAbs(f[:, k:k + w // 8], alpha=force)
    return cv2.add(img, cv2.resize(c, (w, h), interpolation=cv2.INTER_LINEAR))


def fuite_orange(img, p, force=1.):
    h, w = img.shape[:2]
    f = _fuite(w, h)[:, ::-1, ::-1]                             # meme reflet, couleurs et sens inverses
    k = int((w // 8) * np.clip(p, 0, 1) * .98)
    return cv2.add(img, cv2.resize(cv2.convertScaleAbs(f[:, k:k + w // 8], alpha=force), (w, h), interpolation=cv2.INTER_LINEAR))


@functools.lru_cache(1)
def _bruit():
    r = np.random.default_rng(3); n = np.zeros((512, 512), np.float32)
    for o, p in ((4, 1.), (8, .6), (16, .36), (32, .2), (64, .1)):
        g = r.random((o, o)).astype(np.float32); g = cv2.copyMakeBorder(g, 2, 2, 2, 2, cv2.BORDER_WRAP); e = 512 // o
        n += p * cv2.resize(g, None, fx=e, fy=e, interpolation=cv2.INTER_CUBIC)[2 * e:-2 * e, 2 * e:-2 * e]
    n = (n - n.min()) / (n.max() - n.min())
    return np.tile((np.clip((n - .38) / .5, 0, 1) * 255).astype(np.uint8), (2, 2))


def fumee(img, k, force=1.):
    """nappes de fumee qui montent, eclairees par l'image elle-meme"""
    h, w = img.shape[:2]; n = _bruit()
    a, b = int(k * 2.1) % 512, int(k * 1.3) % 512
    m = cv2.addWeighted(n[a:a + 288, b:b + 288], .6, n[(a * 2 + 90) % 512:(a * 2 + 90) % 512 + 288, 511 - b:511 - b + 288], .6, 0)
    y = np.linspace(.12, 1, 288, dtype=np.float32)[:, None] ** 1.3
    m = cv2.resize((m * y * force * .95).astype(np.uint8), (w, h), interpolation=cv2.INTER_LINEAR)
    lum = flou(img, h / 9.)
    lum = cv2.addWeighted(lum, 1.6, np.full_like(lum, 1), 70, 0)
    m3 = cv2.merge([m] * 3)
    return cv2.add(cv2.multiply(img, cv2.bitwise_not(cv2.convertScaleAbs(m3, alpha=.7)), scale=1 / 255.), cv2.multiply(lum, m3, scale=1 / 255.))


def traits(img):
    """grands traits horizontaux bleus sur les lumieres"""
    h, w = img.shape[:2]
    p = cv2.resize(img, (w // 8, h // 8), interpolation=cv2.INTER_AREA).max(2)
    p = cv2.convertScaleAbs(cv2.subtract(p, 170), alpha=2.6)
    t = cv2.convertScaleAbs(cv2.blur(cv2.blur(p, (w // 8 // 2 | 1, 1)), (w // 8 // 4 | 1, 1)), alpha=3.4)
    return cv2.add(img, cv2.resize(cv2.merge([t, cv2.convertScaleAbs(t, alpha=.55), cv2.convertScaleAbs(t, alpha=.2)]), (w, h), interpolation=cv2.INTER_LINEAR))


def poser(img, calque):
    c, a = calque
    if a.max() == 0:
        return img
    y = np.flatnonzero(a.max(1)); y0, y1 = y[0], y[-1] + 1
    inv = cv2.merge([cv2.bitwise_not(a[y0:y1])] * 3)
    r = img.copy()
    r[y0:y1] = cv2.add(cv2.multiply(img[y0:y1], inv, scale=1 / 255.), c[y0:y1])
    return r


def cotes_miroir(img, w, h):
    """rush vertical dans une image horizontale : bords en miroir, floutes et assombris"""
    b = img.shape[1]
    g = (w - b) // 2
    e = cv2.copyMakeBorder(img, 0, 0, g, w - b - g, cv2.BORDER_REFLECT)
    s = expo(flou(e, h / 60), .62)
    m = np.zeros((1, w), np.float32); m[:, g:g + b] = 1
    m = cv2.blur(m, (max(3, b // 10) | 1, 1)) * (m > 0)
    m = cv2.merge([np.repeat((m * 255).astype(np.uint8), h, 0)] * 3)
    return cv2.add(cv2.multiply(e, m, scale=1 / 255.), cv2.multiply(s, cv2.bitwise_not(m), scale=1 / 255.))


# ---------------------------------------------------------------- couleurs a la main
COUL0 = dict(lumiere=0, contraste=0, saturation=0, temperature=0, teinte=0, ombres=0, hautes=0, nettete=0, vignette=0, grain=0)


@functools.lru_cache(64)
def _main(lum, con, tem, tei, omb, hau):
    y = np.arange(256, dtype=np.float32) / 255
    y = y * 2 ** (lum / 100 * 1.4)
    y = y + omb / 100 * .28 * np.exp(-(y / .28) ** 2) * (y ** .35)
    y = y + hau / 100 * .30 * np.clip((y - .45) / .55, 0, 1.2) ** 1.4
    y = np.clip(y, 0, 1.4)
    c = 1 + con / 100 * (1.1 if con > 0 else .75)
    y = .42 + (y - .42) * c
    y = np.where(y > .86, .86 + (1 - np.exp(-(y - .86) / .14)) * .14, y)          # hautes lumieres douces
    t, g = tem / 100 * .22, tei / 100 * .14
    return np.dstack([np.clip(y * k * 255, 0, 255).astype(np.uint8) for k in (1 - t, 1 - g, 1 + t)])


def couleur_main(img, c, k=0):
    q = [int(c.get(n, 0)) for n in ("lumiere", "contraste", "temperature", "teinte", "ombres", "hautes")]
    if any(q): img = cv2.LUT(img, _main(*q))
    if c.get("roues") or c.get("courbes"):
        from .avance import couleur_pro
        img = couleur_pro(img, c)
    s = c.get("saturation", 0)
    if s:
        g = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR); v = 1 + s / 100 * (1. if s < 0 else .9)
        img = cv2.addWeighted(img, v, g, 1 - v, 0)
    h, w = img.shape[:2]
    if c.get("nettete", 0): v = c["nettete"] / 100 * 1.3; img = cv2.addWeighted(img, 1 + v, cv2.GaussianBlur(img, (0, 0), max(1., h / 800.)), -v, 0)
    if c.get("vignette", 0):
        v = c["vignette"] / 100; img = cv2.multiply(img, cv2.convertScaleAbs(_vignette(w, h), alpha=v, beta=255 * (1 - v)), scale=1 / 255.)
    if c.get("grain", 0):
        v = c["grain"] / 100 * 2.6; g = _grain(w, h); a, b = (k * 37) % 64, (k * 23) % 64; g = g[a:a + h, b:b + w]
        img = cv2.addWeighted(img, 1, g, v, -8 * v)
    return img
