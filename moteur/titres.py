"""Titres du kit : carton titre, mots néon, logo de fin.

Chaque fonction rend (bgr uint8 HxWx3 PRÉMULTIPLIÉ, alpha uint8 HxW).
Composition : image = bgr + fond * (255 - alpha) / 255.
Les tableaux rendus viennent d'un cache : ils sont en lecture seule
(faire .copy() avant de les modifier).
"""
import itertools
import os
import unicodedata
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_ICI = os.path.dirname(os.path.abspath(__file__))
_GOTHIQUE = os.path.join(_ICI, "polices", "PirataOne", "PirataOne-Regular.ttf")
_GRASSE = os.path.join(_ICI, "polices", "Anton", "Anton-Regular.ttf")

# Couleurs en BGR
_CLAIR = (242, 246, 207)        # #CFF6F2
_TURQUOISE = (205, 200, 40)
_CREME = (205, 238, 255)
_ORANGE = (30, 120, 255)

_ZOOM = 1.04
_P_APPARITION = 0.05            # environ 3-4 images sur un plan de 3 s


# --- outils ---------------------------------------------------------------

@lru_cache(maxsize=64)
def _police(chemin, taille):
    return ImageFont.truetype(chemin, taille)


def _propre(texte):
    # NFC : macOS donne parfois les accents décomposés (E + ´)
    return " ".join(unicodedata.normalize("NFC", str(texte or "")).split())


def _boite(texte, chemin, taille, espace=0.0):
    """Boîte d'encre (x0, y0, x1, y1) depuis la ligne de base."""
    f = _police(chemin, taille)
    if not espace:
        return f.getbbox(texte, anchor="ls")
    x = 0.0
    haut = bas = 0
    for c in texte:
        b = f.getbbox(c, anchor="ls")
        haut, bas = min(haut, b[1]), max(bas, b[3])
        x += f.getlength(c) + espace * taille
    return 0, haut, int(np.ceil(x - espace * taille)), bas


def _decoupes(mots, maxi):
    """Toutes les répartitions des mots en 1 à maxi lignes."""
    n = len(mots)
    if n > 9:                   # texte très long : on limite la combinatoire
        for k in range(1, maxi + 1):
            pas = -(-n // k)
            yield [" ".join(mots[i:i + pas]) for i in range(0, n, pas)]
        return
    for k in range(1, min(n, maxi) + 1):
        for c in itertools.combinations(range(1, n), k - 1):
            b = (0,) + c + (n,)
            yield [" ".join(mots[i:j]) for i, j in zip(b, b[1:])]


def _bloc(lignes, chemin, taille, jeu):
    """Lignes de base et dimensions d'un bloc centré, sans collision d'accents."""
    boites = [_boite(t, chemin, taille) for t in lignes]
    y, bases = 0.0, []
    for b in boites:
        bases.append(y - b[1])
        y += b[3] - b[1] + jeu * taille
    return boites, bases, max(b[2] - b[0] for b in boites), y - jeu * taille


def _ajuste(lignes, chemin, larg, haut, plafond, jeu):
    """Plus grande taille de police qui tient dans larg x haut."""
    _, _, bw, bh = _bloc(lignes, chemin, 200, jeu)
    t = max(6, int(min(plafond, 200.0 * larg / max(bw, 1), 200.0 * haut / max(bh, 1))))
    while t > 6:
        _, _, bw, bh = _bloc(lignes, chemin, t, jeu)
        if bw <= larg and bh <= haut:
            break
        t -= 1
    return t


def _repartit(texte, maxi, gain, larg, haut, plafond, jeu):
    """Meilleure coupe en lignes : (lignes, taille).

    Une ligne de plus n'est acceptée que si le texte grossit d'un facteur
    `gain` ; à taille voisine, on garde la coupe la plus équilibrée.
    """
    par_nombre = {}
    for l in _decoupes(texte.split(" "), maxi):
        t = _ajuste(l, _GOTHIQUE, larg, haut, plafond, jeu)
        large = _bloc(l, _GOTHIQUE, 200, jeu)[2]
        par_nombre.setdefault(len(l), []).append((t, large, l))
    lignes, taille = [texte], 0
    for n in sorted(par_nombre):
        mieux = max(c[0] for c in par_nombre[n])
        t, _, l = min((c for c in par_nombre[n] if c[0] >= 0.93 * mieux), key=lambda c: c[1])
        if t > taille * gain:
            lignes, taille = l, t
    return lignes, taille


def _dessine_bloc(d, lignes, chemin, taille, jeu, cx, y0):
    boites, bases, _, bh = _bloc(lignes, chemin, taille, jeu)
    f = _police(chemin, taille)
    for t, b, yb in zip(lignes, boites, bases):
        d.text((cx - (b[0] + b[2]) / 2.0, y0 + yb), t, font=f, fill=255, anchor="ls")
    return bh


def _flou(m, sigma):
    """Flou large calculé au quart de la taille. m : float32 0..1."""
    h, w = m.shape
    if sigma < 5:
        return cv2.GaussianBlur(m, (0, 0), max(sigma, 0.3))
    p = cv2.resize(m, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    p = cv2.GaussianBlur(p, (0, 0), sigma / 4.0, borderType=cv2.BORDER_CONSTANT)
    return cv2.resize(p, (w, h), interpolation=cv2.INTER_LINEAR)


def _pose(dst, couleur, a):
    """Pose une couche (couleur BGR 0-255, masque a 0..1) sur dst prémultiplié."""
    a = np.clip(a, 0, 1)[..., None]
    dst *= 1 - a
    dst[..., :3] += np.asarray(couleur, np.float32) * a
    dst[..., 3:] += 255 * a


def _recadre(f):
    """(sprite uint8 BGRA, x0, y0) réduit à la zone visible, bord vide de 2 px."""
    s = np.clip(f + 0.5, 0, 255).astype(np.uint8)
    s[..., :3] = np.minimum(s[..., :3], s[..., 3:])
    a = s[..., 3]
    ys, xs = np.flatnonzero(a.max(1)), np.flatnonzero(a.max(0))
    if not len(ys):
        return None
    y0, x0 = max(0, ys[0] - 2), max(0, xs[0] - 2)
    return s[y0:ys[-1] + 3, x0:xs[-1] + 3].copy(), int(x0), int(y0)


def _gele(bgr, a):
    bgr.setflags(write=False)
    a.setflags(write=False)
    return bgr, a


@lru_cache(maxsize=4)
def _vide(w, h):
    return _gele(np.zeros((h, w, 3), np.uint8), np.zeros((h, w), np.uint8))


def _place(w, h, sprite, x0, y0, echelle, opacite):
    """Pose le sprite dans un cadre w x h ; x0, y0 et échelle au sous-pixel."""
    bgr, al = np.zeros((h, w, 3), np.uint8), np.zeros((h, w), np.uint8)
    sh, sw = sprite.shape[:2]
    X0, Y0 = max(0, int(np.floor(x0))), max(0, int(np.floor(y0)))
    X1 = min(w, int(np.ceil(x0 + sw * echelle)) + 1)
    Y1 = min(h, int(np.ceil(y0 + sh * echelle)) + 1)
    if X1 <= X0 or Y1 <= Y0:
        return _gele(bgr, al)
    if echelle == 1 and x0 == X0 and y0 == Y0:
        s = sprite[:Y1 - Y0, :X1 - X0]
        X1, Y1 = X0 + s.shape[1], Y0 + s.shape[0]
    else:
        m = np.float32([[echelle, 0, x0 - X0], [0, echelle, y0 - Y0]])
        s = cv2.warpAffine(sprite, m, (X1 - X0, Y1 - Y0), flags=cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_CONSTANT)
    if opacite < 1:
        s = cv2.multiply(s, (opacite,) * 4)
    zone = bgr[Y0:Y1, X0:X1]
    zone[:] = cv2.cvtColor(s, cv2.COLOR_BGRA2BGR)
    al[Y0:Y1, X0:X1] = s[..., 3]
    return _gele(bgr, al)


# --- carton titre ---------------------------------------------------------

@lru_cache(maxsize=8)
def _sprite_titre(w, h, texte, sous):
    """Carton dessiné à l'échelle 1.04 : le zoom ne fait que réduire (net)."""
    W, H = int(round(w * _ZOOM)), int(round(h * _ZOOM))
    m, jeu = min(W, H), 0.10
    titre_m = Image.new("L", (W, H), 0)
    sous_m = Image.new("L", (W, H), 0)
    dt, ds = ImageDraw.Draw(titre_m), ImageDraw.Draw(sous_m)

    lignes, taille = [], 0
    if texte:
        lignes, taille = _repartit(texte, 3 if h > w else 2, 1.12, 0.84 * W, 0.44 * H,
                                   0.31 * m, jeu)
    bh = _bloc(lignes, _GOTHIQUE, taille, jeu)[3] if lignes else 0

    ts, esp, bs = 0, 0.22, None
    if sous:
        ts = max(8, int(0.036 * m))
        while ts > 6 and _boite(sous, _GRASSE, ts, esp)[2] > 0.66 * W:
            ts -= 1
        while esp > 0 and _boite(sous, _GRASSE, ts, esp)[2] > 0.66 * W:
            esp = max(0.0, esp - 0.04)
        bs = _boite(sous, _GRASSE, ts, esp)
    ecart = 0.055 * m if (sous and lignes) else 0
    hs = bs[3] - bs[1] if bs else 0
    y = (H - (bh + ecart + hs)) / 2.0
    if lignes:
        _dessine_bloc(dt, lignes, _GOTHIQUE, taille, jeu, W / 2.0, y)
    if bs:
        base = y + bh + ecart - bs[1]
        x = (W - bs[2]) / 2.0
        f = _police(_GRASSE, ts)
        if esp:
            for c in sous:
                ds.text((x, base), c, font=f, fill=255, anchor="ls")
                x += f.getlength(c) + esp * ts
        else:
            ds.text((x, base), sous, font=f, fill=255, anchor="ls")
        # filets fins de chaque côté, à mi-hauteur des capitales
        cap = -_boite("H", _GRASSE, ts)[1]
        yf, ep = int(round(base - cap / 2.0)), max(2, int(round(m / 540.0)))
        g, d = (W - bs[2]) / 2.0 - 0.9 * ts, (W + bs[2]) / 2.0 + 0.9 * ts
        lf = min(0.13 * m, g - 0.05 * W)
        if lf > 4:
            ds.rectangle([int(g - lf), yf, int(g), yf + ep - 1], fill=215)
            ds.rectangle([int(d), yf, int(d + lf), yf + ep - 1], fill=215)

    a = np.asarray(titre_m, np.float32) / 255
    b = np.asarray(sous_m, np.float32) / 255
    tout = np.maximum(a, b)
    out = np.zeros((H, W, 4), np.float32)
    # ombre douce : un voile large + une ombre décalée plus serrée
    dec = 0.009 * m
    om = np.float32([[1, 0, dec * 0.6], [0, 1, dec]])
    _pose(out, (8, 4, 0), 0.55 * np.clip(1.5 * _flou(tout, 0.030 * m), 0, 1))
    _pose(out, _TURQUOISE, 0.42 * _flou(a, 0.017 * m))
    _pose(out, (8, 4, 0), 0.80 * _flou(cv2.warpAffine(tout, om, (W, H)), 0.0055 * m))
    # lettres : dégradé vertical presque blanc -> turquoise clair
    if lignes:
        t = np.clip((np.arange(H, dtype=np.float32) - y) / max(bh, 1), 0, 1)[:, None, None]
        coul = np.float32([253, 255, 238]) * (1 - t) + np.float32([228, 233, 172]) * t
        _pose(out, coul, a)
    _pose(out, _CLAIR, b)
    return _recadre(out)


@lru_cache(maxsize=4)
def _titre(w, h, texte, sous, p):
    r = _sprite_titre(w, h, texte, sous)
    if r is None:
        return _vide(w, h)
    s, x0, y0 = r
    W, H = int(round(w * _ZOOM)), int(round(h * _ZOOM))
    e = (1.0 + (_ZOOM - 1.0) * p) / _ZOOM
    op = min(1.0, 0.25 + 0.75 * p / _P_APPARITION)
    return _place(w, h, s, w / 2.0 + (x0 - W / 2.0) * e, h / 2.0 + (y0 - H / 2.0) * e, e, op)


def titre(w, h, texte, sous_texte, p):
    """Carton titre centré. p = progression 0..1 du plan."""
    p = round(min(1.0, max(0.0, float(p))), 5)
    return _titre(int(w), int(h), _propre(texte), _propre(sous_texte).upper(), p)


# --- mot néon -------------------------------------------------------------

@lru_cache(maxsize=16)
def _sprite_neon(w, h, mot, cote, allume):
    lignes, m, jeu = mot.split(" "), min(w, h), 0.16
    portrait = h > w
    t = _ajuste(lignes, _GRASSE, (0.54 if portrait else 0.30) * w,
                (0.40 if portrait else 0.52) * h, 0.24 * m, jeu)
    im = Image.new("L", (w, h), 0)
    bh = _bloc(lignes, _GRASSE, t, jeu)[3]
    cx = w / 3.0 if cote == "gauche" else 2 * w / 3.0
    _dessine_bloc(ImageDraw.Draw(im), lignes, _GRASSE, t, jeu, cx, 0.55 * h - bh / 2.0)
    a = np.asarray(im, np.float32) / 255
    out = np.zeros((h, w, 4), np.float32)
    # profil du tube : bord orange, coeur crème
    dist = cv2.distanceTransform((a > 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    prof = cv2.GaussianBlur(np.clip(dist / max(1.0, 0.062 * t), 0, 1), (0, 0), max(0.6, 0.008 * t))
    prof = (prof * prof * (3 - 2 * prof))[..., None]
    if not allume:              # tube éteint : verre sombre, à peine visible
        _pose(out, (38, 48, 70), 0.55 * a)
        return _recadre(out)
    _pose(out, (10, 60, 235), 0.42 * np.clip(1.3 * _flou(a, 0.30 * t), 0, 1))
    _pose(out, _ORANGE, 0.62 * np.clip(1.2 * _flou(a, 0.085 * t), 0, 1))
    _pose(out, (70, 160, 255), 0.55 * _flou(a, 0.022 * t))
    coul = np.float32([50, 145, 255]) * (1 - prof) + np.float32(_CREME) * prof
    _pose(out, coul, a)
    return _recadre(out)


# intensité par image : allumé / éteint / allumé, puis micro-scintillement
_DEPART = (1.0, 0.85, 0.0, 0.0, 1.0, 0.9)
_SCINTILLE = (1.0, 0.98, 1.0, 0.96, 0.99, 1.0, 0.97, 1.0, 0.98, 0.99, 1.0, 1.0,
              0.93, 0.99, 1.0, 0.98, 1.0, 0.97, 1.0, 0.99, 0.96, 1.0, 0.98)


@lru_cache(maxsize=10)
def _neon(w, h, mot, cote, force):
    r = _sprite_neon(w, h, mot, cote, force > 0)
    if r is None:
        return _vide(w, h)
    return _place(w, h, r[0], r[1], r[2], 1, force or 1.0)


def neon(w, h, mot, cote, img):
    """Mot néon empilé. cote = 'gauche'|'droite', img = image depuis l'apparition."""
    if cote not in ("gauche", "droite"):
        raise ValueError("cote doit valoir 'gauche' ou 'droite'")
    w, h, img, mot = int(w), int(h), int(img), _propre(mot).upper()
    if img < 0 or not mot:
        return _vide(w, h)
    n = len(_DEPART)
    f = _DEPART[img] if img < n else _SCINTILLE[(img - n) % len(_SCINTILLE)]
    return _neon(w, h, mot, cote, f)


# --- logo de fin ----------------------------------------------------------

@lru_cache(maxsize=8)
def _sprite_fin(w, h, texte):
    m = min(w, h)
    lignes, taille = _repartit(texte, 2, 1.25, 0.46 * m, 0.22 * m, 0.13 * m, 0.08)
    im = Image.new("L", (w, h), 0)
    bh = _bloc(lignes, _GOTHIQUE, taille, 0.08)[3]
    _dessine_bloc(ImageDraw.Draw(im), lignes, _GOTHIQUE, taille, 0.08, w / 2.0, (h - bh) / 2.0)
    rot = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 9, 1)
    a = cv2.warpAffine(np.asarray(im), rot, (w, h), flags=cv2.INTER_CUBIC).astype(np.float32) / 255
    out = np.zeros((h, w, 4), np.float32)
    _pose(out, (255, 255, 255), a)
    return _recadre(out)


@lru_cache(maxsize=4)
def _fin(w, h, texte, op):
    r = _sprite_fin(w, h, texte)
    if r is None:
        return _vide(w, h)
    return _place(w, h, r[0], r[1], r[2], 1, op)


def fin(w, h, texte, p):
    """Petit logo blanc incliné. Fondu d'entrée p<0.15, de sortie p>0.8."""
    p, texte = min(1.0, max(0.0, float(p))), _propre(texte)
    o = max(0.0, min(1.0, p / 0.15, (1.0 - p) / 0.2))
    o = round(o * o * (3 - 2 * o), 4)
    if o <= 0 or not texte:
        return _vide(int(w), int(h))
    return _fin(int(w), int(h), texte, o)
