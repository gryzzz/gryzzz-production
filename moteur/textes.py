"""Paroles du kit : style « Clip de rap » porté de Mixtape, et mots en 3D chromé.

    paquets(mots)      -> [(debut, fin)]           découpage RapChunk
    emoji_du(mots)     -> [(indice_mot, emoji)]    logique EmojiWords.picks
    rap(...)           -> (bgr, alpha)             calque plein cadre
    chrome(...)        -> (bgr, alpha)             objet 3D, pivot au centre de l'image

Images : (bgr uint8 HxWx3 PRÉMULTIPLIÉ, alpha uint8 HxW), en lecture seule si
elles viennent du cache. Composition : bgr + fond * (255 - alpha) / 255.
"""
import json
import math
import os
import unicodedata
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_ICI = os.path.dirname(os.path.abspath(__file__))
_EMOJIS = os.path.join(_ICI, "emojis")
_GRASSE = os.path.join(_ICI, "polices", "Anton", "Anton-Regular.ttf")
_ROCK = os.path.join(_ICI, "polices", "NewRocker", "NewRocker-Regular.ttf")
_IPS = 25.0


@lru_cache(maxsize=64)
def _police(chemin, taille):
    return ImageFont.truetype(chemin, taille)


def _propre(texte):
    # NFC : macOS donne parfois les accents décomposés (E + ´)
    return " ".join(unicodedata.normalize("NFC", str(texte or "")).split())


def _capitales(texte):
    return _propre(texte).replace("’", "'").upper()


# --- découpage et emojis ----------------------------------------------------

def paquets(mots):
    """3 mots au plus et 14 caractères environ par paquet, comme RapChunk."""
    sortie, debut, nombre, longueur = [], 0, 0, 0
    for i, m in enumerate(mots):
        n = len(unicodedata.normalize("NFC", m))
        if nombre and (longueur + n > 14 or nombre >= 3):
            sortie.append((debut, i))
            debut, nombre, longueur = i, 0, 0
        nombre += 1
        longueur += n + 1
    if mots:
        sortie.append((debut, len(mots)))
    return sortie


@lru_cache(maxsize=1)
def _dico():
    with open(os.path.join(_EMOJIS, "mots.json"), encoding="utf-8") as f:
        d = json.load(f)

    def table(t):
        return {m: e for e, ms in t.items() for m in ms.split(" ")}
    return {"mouvements": d["mouvements"],
            "marqueurs": {l: frozenset(m) for l, m in d["marqueurs"].items()},
            "langues": {l: table(t) for l, t in d["langues"].items()},
            "commun": table(d["commun"]), "faibles": table(d["faibles"])}


def _normalise(mot):
    m = unicodedata.normalize("NFD", str(mot).lower())
    m = "".join(c for c in m if not unicodedata.combining(c))
    m = m[max(m.rfind("'"), m.rfind("’")) + 1:]
    return "".join(c for c in m if c.isalpha() or c in "0123456789")


def _langue(mots):
    """« fr », « en » ou « nl » ; None si la ligne ne permet pas de trancher."""
    s = sorted(((sum(m in q for m in mots), l) for l, q in _dico()["marqueurs"].items()), reverse=True)
    return s[0][1] if s[0][0] > s[1][0] else None


def emoji_du(mots):
    """Au plus trois emojis par ligne, tous différents, dans l'ordre des mots."""
    d = _dico()
    mots = [_normalise(m) for m in mots]
    pris = {}

    def cherche(table):
        for i, m in enumerate(mots):
            if len(pris) >= 3:
                return
            if len(m) < 2 or i in pris:
                continue
            e = table.get(m)
            if e is None and len(m) > 3 and m.endswith("s"):
                e = table.get(m[:-1])
            if e and e not in pris.values():
                pris[i] = e

    langue = _langue(mots)
    if langue:
        cherche(d["langues"][langue])
    cherche(d["commun"])
    cherche(d["faibles"])
    return [(i, e) for i, e in sorted(pris.items()) if os.path.exists(_fichier_emoji(e))]


def _fichier_emoji(e):
    codes = ["%x" % ord(c) for c in e]
    if "200d" not in codes:
        codes = [c for c in codes if c != "fe0f"]
    return os.path.join(_EMOJIS, "-".join(codes) + ".webp")


@lru_cache(maxsize=64)
def _image_emoji(e):
    """BGRA prémultiplié, ou None si l'image manque."""
    try:
        im = np.asarray(Image.open(_fichier_emoji(e)).convert("RGBA")).astype(np.float32)
    except OSError:
        return None
    im[..., :3] *= im[..., 3:] / 255.0
    im = np.clip(im[..., [2, 1, 0, 3]] + 0.5, 0, 255).astype(np.uint8)
    return cv2.copyMakeBorder(im, 2, 2, 2, 2, cv2.BORDER_CONSTANT)


# --- mouvement des emojis (EmojiChoreography) --------------------------------

_DUREE = {"shake": 1.6, "pop": 2.0, "beat": 2.0, "drive": 2.0, "flicker": 2.2, "sway": 2.2, "fall": 2.4, "rain": 2.4}
_COPIES = {"fall": 3, "rain": 6}
# ces emojis regardent à gauche : retournés pour rouler vers l'avant
_A_GAUCHE = {"🚗", "🏎️", "🚙", "🏍️", "🚲", "🛵", "🚕", "🚓", "🚌", "🚚", "🏇", "🐎", "🚴"}


def _lisse(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _pose_emoji(genre, copie, s):
    """(x, y, échelle, angle, opacité) à `s` secondes ; x, y en tailles d'emoji."""
    retard = {"fall": 0.18, "rain": 0.09}.get(genre, 0.0)
    u = s - copie * retard
    vie = _DUREE[genre] - (_COPIES.get(genre, 1) - 1) * retard
    if u <= 0 or u >= vie:
        return None
    sort = _lisse((u - (vie - 0.6)) / 0.6)
    op = min(1.0, u / 0.12) * (1 - sort)
    ech = max(0.05, 1 - math.exp(-9 * u) * math.cos(14 * u))
    k, x, y, a = u / vie, 0.0, 0.0, 0.0
    if genre == "pop":
        a = -30 * math.exp(-5 * u) * math.cos(12 * u) + 6 * math.sin(4.5 * u)
        y = -sort
        ech *= 1 - 0.25 * sort
    elif genre == "beat":
        ech += sum(0.3 * math.exp(-((u - c) / 0.075) ** 2) for c in (0.55, 0.78, 1.18, 1.41))
        y = -0.5 * sort
    elif genre == "flicker":
        a = 6 * math.sin(15 * u) + 3 * math.sin(27 * u)
        ech *= 1 + 0.07 * math.sin(21 * u)
        y = -0.9 * k
    elif genre == "fall":
        x = (copie - 1) * 0.65 + 0.2 * math.sin(3.4 * u + copie * 2) + 0.75
        y = -1.3 + 1.2 * k
        a = 24 * math.sin(3.4 * u + copie * 2)
        ech *= 0.7
    elif genre == "drive":
        x = -0.3 + 1.9 * _lisse(k)
        y = 0.035 * math.sin(24 * u)
        a = -7 * (1 - k)
    elif genre == "rain":
        c = copie - 2.5
        x = c * (0.3 + 0.2 * k) + 1.15
        y = -1.3 + 1.2 * k * k
        a = c * 7
        ech *= 0.55
    elif genre == "sway":
        a = 17 * math.sin(4.4 * u)
        x = 0.1 * math.sin(4.4 * u)
        y = -0.4 * sort
    elif genre == "shake":
        f = 1 - _lisse(u / 1.1)
        x = 0.09 * math.sin(46 * u) * f
        a = 8 * math.sin(39 * u) * f
    return x, y * 0.4, ech, a, op         # à côté d'un mot : peu de hauteur


# --- paroles « Clip de rap » --------------------------------------------------

@lru_cache(maxsize=128)
def _mot_rap(texte, taille):
    """(masque, x du centre, y de la ligne de base, largeur d'encre, haut d'encre)."""
    f = _police(_GRASSE, taille)
    x0, y0, x1, y1 = f.getbbox(texte, anchor="ls")
    im = Image.new("L", (max(1, x1 - x0) + 8, max(1, y1 - y0) + 8))
    ImageDraw.Draw(im).text((4 - x0, 4 - y0), texte, font=f, fill=255, anchor="ls")
    return np.asarray(im), im.width / 2.0, 4 - y0, x1 - x0, -y0, max(0, y1)


def rap(w, h, mots_affiches, couleurs, ages, incline=0.0, emojis=(), haut=0.5):
    """Paquet courant. L'emoji d'un mot décale ce mot : garder l'emoji dans la
    liste (avec son âge qui monte) tant que le paquet est affiché."""
    mots = tuple(_capitales(m) for m in mots_affiches)
    em = tuple((int(i), e, float(a)) for i, e, a in (emojis or ())
               if 0 <= int(i) < len(mots))
    return _rap(int(w), int(h), mots, tuple(tuple(int(v) for v in c) for c in couleurs),
                tuple(min(8.0, max(0.0, float(a))) for a in ages), float(incline),
                tuple((i, e, min(a, 61.0)) for i, e, a in em), float(haut))


def _place(w, h, mots, garnis):
    """Taille et position de chaque mot, bloc centré sur (0, 0)."""
    base = min(0.27 * w, 0.21 * h)
    lignes, y = [], 0.0
    for i, m in enumerate(mots):
        bord = garnis.get(i, 0.0)                 # place de l'emoji, en tailles
        larg = _police(_GRASSE, 200).getlength(m or " ") / 200.0
        t = max(8, int(min(base, 0.84 * w / max(larg + bord, 0.01))))
        cap = -_police(_GRASSE, t).getbbox("H", anchor="ls")[1]
        _, _, _, encre, monte, descend = _mot_rap(m or " ", t)
        if i:
            y += 0.13 * base + max(0, monte - cap) * 0.92
        else:
            y += monte
        y += cap if i else 0
        lignes.append([t, cap, encre, y, -bord * t / 2.0])
        y += descend if descend > 0.12 * t else 0
    for l in lignes:
        l[3] -= y / 2.0
    return lignes, y


@lru_cache(maxsize=6)
def _rap(w, h, mots, couleurs, ages, incline, emojis, haut):
    bgr, alpha = np.zeros((h, w, 3), np.uint8), np.zeros((h, w), np.uint8)
    if not mots:
        return bgr, alpha
    garnis = {i: 1.15 if _dico()["mouvements"].get(e) in _COPIES else 0.80
              for i, e, _ in emojis if _image_emoji(e) is not None}
    lignes, htot = _place(w, h, mots, garnis)
    # le bloc se recentre en douceur quand un mot s'ajoute
    if len(mots) > 1 and ages[-1] < 4:
        avant, _ = _place(w, h, mots[:-1], garnis)
        reste = (1 - ages[-1] / 4.0) ** 2
        for l, a in zip(lignes, avant):
            l[3] += (a[3] - l[3]) * reste
    ref = min(0.27 * w, 0.21 * h)
    ca, sa = math.cos(math.radians(incline)), math.sin(math.radians(incline))
    demi = max(1.0, max(l[2] / 2.0 + abs(l[4]) for l in lignes))
    htot = max(1.0, htot)
    marge = 0.02 * min(w, h) + 0.06 * ref
    # tout le bloc rentre dans le cadre, même incliné
    k = min(1.0, (w / 2.0 - marge) / (demi * ca + htot / 2 * abs(sa)),
            (h / 2.0 - marge) / (htot / 2 * ca + demi * abs(sa)))
    ey = (htot / 2 * ca + demi * abs(sa)) * k + marge
    cx, cy = w / 2.0, min(max(haut * h, ey), h - ey)

    def pose(px, py, ech, angle, ox, oy):
        """Sprite (point ox, oy) posé en (px, py) du bloc, avec échelle et angle."""
        a = math.radians(angle + incline)
        c, s = math.cos(a) * ech * k, math.sin(a) * ech * k
        X, Y = cx + (px * ca - py * sa) * k, cy + (px * sa + py * ca) * k
        return np.float32([[c, -s, X - c * ox + s * oy], [s, c, Y - s * ox - c * oy]])

    def rogne(M, sw, sh):
        """Zone du cadre couverte par un sprite, ou None."""
        p = M @ np.float32([[0, sw, sw, 0], [0, 0, sh, sh], [1, 1, 1, 1]])
        x0, y0 = np.floor(p.min(1)).astype(int) - 1
        x1, y1 = np.ceil(p.max(1)).astype(int) + 2
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if x1 <= x0 or y1 <= y0:
            return None
        M = M.copy()
        M[:, 2] -= (x0, y0)
        return x0, y0, x1, y1, M

    zones = []
    for n, (m, l) in enumerate(zip(mots, lignes)):
        t, cap, encre, y, dx = l
        if not m:
            continue
        p = min(1.0, ages[n] / (0.3 * _IPS))
        p = 1 - (1 - p) ** 2                      # sortie amortie (easeOut)
        repos = 1 - p
        ech = 1 + 0.45 * repos
        libre = (w / 2.0 - marge * 0.5 - abs(dx) * k) / max(1.0, (encre / 2.0 * ca + cap * abs(sa)) * k)
        ech = min(ech, max(1.0, libre))
        secousse = math.sin(p * math.pi * 6) * 0.05 * t * repos
        masque, ox, oy = _mot_rap(m, t)[:3]
        M = pose(dx + secousse, y - cap / 2.0, ech, 0, ox, oy - cap / 2.0)
        z = rogne(M, masque.shape[1], masque.shape[0])
        if z is None:
            continue
        x0, y0, x1, y1, M = z
        a = cv2.warpAffine(masque, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
        _dessus(bgr, alpha, x0, y0, cv2.merge([cv2.multiply(a, float(v), scale=1 / 255.0) for v in couleurs[n]]), a)
        zones.append((x0, y0, x1, y1))
    for i, e, age in emojis:
        im = _image_emoji(e)
        s = age / _IPS
        if im is None:
            continue
        mv = _dico()["mouvements"].get(e, "pop")
        if s >= _DUREE[mv]:
            continue
        t, cap, encre, y, dx = lignes[i]
        cote = 0.6 * t
        ex, ey = dx + encre / 2.0 + 0.16 * t + cote / 2.0, y - cap / 2.0
        for c in range(_COPIES.get(mv, 1)):
            q = _pose_emoji(mv, c, max(s, 0.5 / _IPS))
            if q is None:
                continue
            x, yy, ech, ang, op = q
            r = cote * ech * 0.5
            bord = (w / 2.0 - marge * 0.4) / k / max(ca, 0.5) - r * 1.1 - abs(y) * abs(sa)
            if mv in _COPIES:                     # pluie, chute : resserrées si la place manque
                f = min(1.0, max(0.0, bord - ex + .3 * cote) / (2.3 * cote))
                if f < .7:
                    if c % 2:
                        continue
                    x, yy = max(0.0, x) * f - .3, yy * 1.9 + .25
            M = pose(min(ex + x * cote, max(bord, 0)), ey + yy * cote, ech * cote / 160.0, ang, 82, 82)
            if mv == "drive" and e in _A_GAUCHE:
                M = (np.vstack([M, [0, 0, 1]]) @ np.float32([[-1, 0, 164], [0, 1, 0], [0, 0, 1]]))[:2]
            z = rogne(M, 164, 164)
            if z is None:
                continue
            x0, y0, x1, y1, M = z
            sp = cv2.warpAffine(im, M, (x1 - x0, y1 - y0), flags=cv2.INTER_AREA if ech * cote < 100 else cv2.INTER_LINEAR)
            if op < 1:
                sp = cv2.convertScaleAbs(sp, alpha=op)
            _dessus(bgr, alpha, x0, y0, sp[..., :3], sp[..., 3])
            zones.append((x0, y0, x1, y1))
    if zones:
        _ombres(bgr, alpha, zones, ref * k)
    bgr.flags.writeable = alpha.flags.writeable = False
    return bgr, alpha


def _dessus(bgr, alpha, x0, y0, c, a):
    """Pose un sprite prémultiplié par-dessus, sur place."""
    b, A = bgr[y0:y0 + a.shape[0], x0:x0 + a.shape[1]], alpha[y0:y0 + a.shape[0], x0:x0 + a.shape[1]]
    inv = 255 - a
    b[:] = cv2.add(c, cv2.multiply(b, cv2.merge([inv] * 3), scale=1 / 255.0))
    A[:] = cv2.add(a, cv2.multiply(A, inv, scale=1 / 255.0))


def _ombres(bgr, alpha, zones, ref):
    """Ombre dure décalée + ombre douce, glissées sous le bloc."""
    h, w = alpha.shape
    dx, dy = max(1, int(round(ref * 0.036))), max(1, int(round(ref * 0.054)))
    sig = ref * 0.10
    m = int(3 * sig) + dy + 2
    x0, y0 = max(0, min(z[0] for z in zones) - m), max(0, min(z[1] for z in zones) - m)
    x1, y1 = min(w, max(z[2] for z in zones) + m), min(h, max(z[3] for z in zones) + m)
    A = alpha[y0:y1, x0:x1]
    hh, ww = A.shape
    dure = np.zeros_like(A)
    dure[dy:, dx:] = A[:hh - dy, :ww - dx]
    petit = cv2.resize(A, (max(1, ww // 4), max(1, hh // 4)), interpolation=cv2.INTER_AREA)
    petit = cv2.GaussianBlur(petit, (0, 0), max(0.5, sig / 4), borderType=cv2.BORDER_CONSTANT)
    douce = cv2.convertScaleAbs(cv2.resize(petit, (ww, hh), interpolation=cv2.INTER_LINEAR), alpha=0.5)
    dure = cv2.convertScaleAbs(dure, alpha=0.8)
    ombre = cv2.add(dure, cv2.multiply(douce, 255 - dure, scale=1 / 255.0))
    A[:] = cv2.add(A, cv2.multiply(ombre, 255 - A, scale=1 / 255.0))


# --- mot en 3D chromé -----------------------------------------------------------
#
# Repère de l'objet : x à droite, y en bas, z vers la caméra ; face avant à z = 0
# (le bombé monte jusqu'à _hmax), dos à z = -epaisseur, pivot au milieu.

_CARTE = 384                    # côté de la « boule de chrome » (reflet selon la normale)


def _poisson(m, echelle):
    """Membrane gonflée sous le masque (laplacien = -1), en multi-échelle."""
    h, w = m.shape
    if min(h, w) > 48:
        p = cv2.resize(m, ((w + 1) // 2, (h + 1) // 2), interpolation=cv2.INTER_AREA)
        u = cv2.resize(_poisson(p, echelle), (w, h), interpolation=cv2.INTER_LINEAR) * 4
        tours = 24
    else:
        u, tours = np.zeros_like(m), 120
    n = np.float32([[0, .25, 0], [.25, 0, .25], [0, .25, 0]])
    dedans = (m > 0.5).astype(np.float32)
    for _ in range(tours):
        u = (cv2.filter2D(u, -1, n, borderType=cv2.BORDER_CONSTANT) + 0.25) * dedans
    return u


@lru_cache(maxsize=24)
def _relief(mot, largeur):
    """Relief du mot en mémoire : tout ce qui ne dépend ni de l'angle ni de la lumière."""
    f = _police(_ROCK, 400)
    x0, y0, x1, y1 = f.getbbox(mot, anchor="ls")
    SS = 3                                       # calcul au triple, puis réduction
    taille = 400.0 * largeur * SS / max(1, x1 - x0)
    taille = max(12, int(min(taille, 0.62 * largeur * SS / max(0.2, (y1 - y0) / 400.0))))
    f = _police(_ROCK, taille)
    x0, y0, x1, y1 = f.getbbox(mot, anchor="ls")
    pad = 6 * SS
    W, H = -(-(x1 - x0 + 2 * pad) // SS) * SS, -(-(y1 - y0 + 2 * pad) // SS) * SS
    im = Image.new("L", (W, H))
    ImageDraw.Draw(im).text((pad - x0, pad - y0), mot, font=f, fill=255, anchor="ls")
    gros = np.asarray(im)
    w, h = W // SS, H // SS
    red = lambda a: cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)
    masque = red(gros)
    bin_ = (gros > 127).astype(np.uint8)
    d = cv2.distanceTransform(bin_, cv2.DIST_L2, 5)
    dehors = cv2.distanceTransform(1 - bin_, cv2.DIST_L2, 5)
    corps = taille / SS                          # corps de la police, en pixels finaux
    # membrane : dôme lisse qui suit la forme (métal liquide)
    p2 = _poisson((red(gros) / 255.0).astype(np.float32), 1)
    trait = float(np.percentile(red(d)[masque > 200], 97)) / SS if (masque > 200).any() else 3.0
    dome = p2 / max(1.0, trait) * 0.95
    # biseau franc au bord, puis une arête et le bombé
    biseau = 0.20 * trait * SS + 0.6 * SS
    b = biseau * (1 - np.exp(-(d / biseau) ** 1.0))
    r = cv2.GaussianBlur(red(b) / SS, (0, 0), 0.6 + corps * 0.0012)
    haut = r * 1.05 + cv2.GaussianBlur(dome, (0, 0), 0.8 + corps * 0.003)
    # très légères vagues : une plaque de métal n'est jamais parfaitement plane
    rng = np.random.RandomState(7)
    v = cv2.resize(rng.randn(max(3, int(h / corps * 7)), max(3, int(w / corps * 7))).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    haut += v * corps * 0.0035
    gx, gy = cv2.Sobel(haut, cv2.CV_32F, 1, 0, scale=1 / 8.0), cv2.Sobel(haut, cv2.CV_32F, 0, 1, scale=1 / 8.0)
    n = np.sqrt(gx * gx + gy * gy + 1)
    # normale du flanc : contour prolongé des deux côtés
    s = cv2.GaussianBlur(red(d - dehors), (0, 0), max(1.0, corps * 0.008))
    fx, fy = -cv2.Sobel(s, cv2.CV_32F, 1, 0), -cv2.Sobel(s, cv2.CV_32F, 0, 1)
    fn = np.sqrt(fx * fx + fy * fy) + 1e-3
    flanc = cv2.merge([fx / fn, fy / fn])
    # hors du masque, la normale prolonge celle du biseau : pas de pixels parasites au contour
    k = cv2.GaussianBlur(_marche(red(d - dehors) / SS, -.1, 2.0), (0, 0), .5).astype(np.float32)
    nx, ny, nz = -gx / n * k + fx / fn * .70 * (1 - k), -gy / n * k + fy / fn * .70 * (1 - k), k / n + .714 * (1 - k)
    n = np.sqrt(nx * nx + ny * ny + nz * nz)
    normale = cv2.GaussianBlur(cv2.merge([nx / n, ny / n, nz / n]), (0, 0), .6)
    haut = cv2.dilate(haut, np.ones((3, 3), np.uint8)) * (masque < 128) + haut * (masque >= 128)
    # creux entre les lettres et pied du biseau : un peu d'ombre
    ao = np.clip(0.68 + 0.32 * red(np.minimum(d, 3.0 * biseau)) / (1.6 * biseau), 0, 1)
    # points d'éclat possibles : arêtes et pointes, bien espacés
    courbe = cv2.GaussianBlur(np.abs(cv2.Laplacian(haut, cv2.CV_32F, ksize=5)), (0, 0), 2) * (masque > 250)
    points = []
    for _ in range(18):
        _, vmax, _, (px, py) = cv2.minMaxLoc(courbe)
        if vmax <= 0:
            break
        points.append((px, py))
        cv2.circle(courbe, (px, py), int(corps * 0.16), 0, -1)
    distance = cv2.GaussianBlur(red(dehors - d) / SS, (0, 0), .5)
    epaissi = cv2.dilate(masque, np.ones((13, 13), np.uint8))
    return {"distance": distance.astype(np.float32), "epaissi": epaissi, "masque": masque, "haut": haut, "normale": normale, "flanc": flanc,
            "ao": (ao * 255).astype(np.uint8), "corps": corps, "points": np.array(points, int).reshape(-1, 2),
            "epais": corps * 0.17}


@lru_cache(maxsize=1)
def _decor():
    """Carte d'environnement (élévation x azimut), float32 BGR linéaire, doublée en azimut."""
    H, W = 512, 1024
    el = np.linspace(90, -90, H, dtype=np.float32)[:, None]
    az = np.linspace(0, 360, W, endpoint=False, dtype=np.float32)[None]
    im = np.zeros((H, W, 3), np.float32)
    nuit, bleu, pale = (np.float32(c) for c in ((.075, .028, .016), (.62, .26, .10), (1.15, .86, .62)))
    t = np.clip(el / 90, 0, 1)[..., None]
    im += nuit + (bleu - nuit) * np.exp(-t * 4.2) + pale * np.exp(-t * 17)
    # sol : bitume mouillé qui renvoie un peu de lumière, noir sous l'horizon
    s = np.clip(-el / 90, 0, 1)[..., None]
    sol = np.float32((.30, .20, .16)) * _marche(s, .14, .40) * (1 - .85 * _marche(s, .42, .80)) + np.float32((.02, .012, .01))
    im = np.where(el[..., None] < 0, sol, im)
    # ville noire à l'horizon
    rng = np.random.RandomState(5)
    x = 0
    while x < W:
        l = rng.randint(18, 60)
        ht = rng.uniform(1.5, 9)
        z = ((el < ht) & (el > -9))[:, 0]
        im[z, x:x + l] = (.012, .007, .005)
        x += l

    def ecart(a):
        return np.abs((az - a + 180) % 360 - 180)

    def boite(a, e, la, he, c, doux):
        m = _marche(la - ecart(a), -doux, doux) * _marche(he - np.abs(el - e), -doux, doux)
        im[:] = im * (1 - m[..., None]) + np.float32(c) * m[..., None]
    # softboxes de tournage : grandes au plafond, bandeaux verticaux sur les côtés
    boite(18, 52, 30, 13, (3.0, 2.9, 2.8), 2)
    boite(196, 48, 34, 11, (2.7, 2.6, 2.6), 2)
    for a, e, la, he, f in ((62, 22, 5, 30, 3.2), (76, 22, 1.6, 30, 2.4), (128, 18, 9, 22, 2.2),
                            (236, 24, 4, 32, 3.0), (300, 20, 8, 27, 2.8), (314, 20, 1.8, 27, 2.2)):
        boite(a, e, la, he, (f, f * .97, f * .93), 1.0)
    # tubes posés au sol : des lignes claires dans le bas des lettres
    for a, e, la, f in ((20, -23, 34, 1.9), (110, -27, 30, 1.5), (190, -21, 30, 1.9), (250, -26, 26, 1.7), (325, -24, 22, 1.5)):
        boite(a, e, la, 1.7, (f, f * .93, f * .86), .9)
    boite(100, -40, 26, 5, (.95, .72, .55), 3)
    boite(280, -44, 30, 5, (.95, .72, .55), 3)
    # lampadaires orange et leur traînée sur le sol
    for a, e in ((-14, 13), (38, 9), (98, 14), (112, 10), (160, 12), (215, 9), (262, 14), (330, 10)):
        d2 = (ecart(a % 360) * np.cos(np.radians(el))) ** 2 + (el - e) ** 2
        im += (np.exp(-d2 / 5)[..., None] * 5 + np.exp(-d2 / 90)[..., None] * .65) * np.float32((.10, .42, 1.0))
        tr = np.exp(-ecart(a % 360) ** 2 / 14) * _marche(-el, 8, 14) * np.exp(np.minimum(0, el + 8) / 16)
        im += tr[..., None] * np.float32((.09, .40, 1.0)) * 1.1
    return np.concatenate([im, im[:, :W // 2 + 8]], 1)


def _marche(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


@lru_cache(maxsize=1)
def _boule():
    """Azimut et élévation du reflet pour chaque normale (nx, ny) de la boule."""
    c = (np.arange(_CARTE, dtype=np.float32) + .5) / _CARTE * 2 - 1
    nx, ny = np.meshgrid(c, c)
    r = np.sqrt(nx * nx + ny * ny)
    k = np.minimum(1, .995 / np.maximum(r, 1e-6))
    nx, ny = nx * k, ny * k
    nz = np.sqrt(1 - nx * nx - ny * ny)
    rx, ry, rz = 2 * nz * nx, 2 * nz * ny, 2 * nz * nz - 1
    return (np.degrees(np.arctan2(rx, rz)) % 360).astype(np.float32), \
        np.degrees(np.arcsin(np.clip(-ry, -1, 1))).astype(np.float32)


_TEINTES = {"chrome": (1.0, 1.0, 1.0), "or": (.13, .60, 1.22), "turquoise": (1.05, .98, .10)}


def _reflets(lumiere, teinte):
    """Ce que voit une boule de métal : (couleurs uint8, luminance float)."""
    az, el = _boule()
    env = _decor()
    X = (az + lumiere * 360.0) % 360 * (1024 / 360.0)
    Y = (90 - el) * (511 / 180.0)
    c = cv2.remap(env, X, Y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    lum = c @ np.float32((.12, .58, .30))
    if teinte != "chrome":
        t = np.float32(_TEINTES[teinte])
        gris = (lum[..., None] * .75 + c * .25) * 1.15
        blanc = _marche(lum, 1.3, 2.9)[..., None] * .82
        c = gris * (t * (1 - blanc) + blanc) + t * .03
    c = 1 - np.exp(-c * 1.55)                    # pellicule : les blancs saturent en douceur
    c = np.power(c, 1 / 1.6) * 255
    return np.clip(c, 0, 255).astype(np.uint8), lum


@lru_cache(maxsize=16)
def _etoile(r):
    """Éclat à quatre branches fines + deux courtes en biais, float32 0..1."""
    c = np.arange(-r, r + 1, dtype=np.float32) / r
    x, y = np.meshgrid(c, c)
    d = np.sqrt(x * x + y * y)
    fin = 1.3 / r

    def branche(u, v, l):
        q = np.clip(1 - np.abs(u) / l, 0, 1)
        return q ** 2.2 * np.exp(-(v / (fin * (.35 + .9 * q))) ** 2)
    e = branche(x, y, 1.0) + branche(y, x, .92)
    p, q = (x + y) * .7071, (x - y) * .7071
    e += .55 * (branche(p, q, .38) + branche(q, p, .38))
    e += .9 * np.exp(-(d / .045) ** 2) + .30 * np.exp(-(d / .16) ** 2) + .10 * np.exp(-(d / .38) ** 2)
    return np.clip(e * np.clip((1 - d) * 5, 0, 1), 0, 1.4)


def chrome(mot, largeur, angle_y=0.0, angle_x=0.0, lumiere=0.0, teinte="chrome"):
    """Le mot en volume de métal. angle_y > 0 : le côté droit s'éloigne ;
    angle_x > 0 : le haut s'éloigne. Le pivot du mot est toujours au centre exact
    de l'image rendue : la centrer sur un point suffit pour un mouvement stable."""
    mot = _capitales(mot)
    if not mot:
        return np.zeros((2, 2, 3), np.uint8), np.zeros((2, 2), np.uint8)
    R_ = _relief(mot, max(24, int(largeur)))
    teinte = teinte if teinte in _TEINTES else "chrome"
    masque, corps, ep = R_["masque"], R_["corps"], R_["epais"]
    h, w = masque.shape
    ay, ax = (math.radians(max(-35.0, min(35.0, float(a)))) for a in (angle_y, angle_x))
    cy_, sy_, cx_, sx_ = math.cos(ay), math.sin(ay), math.cos(ax), math.sin(ax)
    Ry = np.array([[cy_, 0, sy_], [0, 1, 0], [-sy_, 0, cy_]])
    Rx = np.array([[1, 0, 0], [0, cx_, -sx_], [0, sx_, cx_]])
    R = Rx @ Ry
    D = 2.1 * max(w, h)                          # distance de la caméra
    pivot = np.array([w / 2.0, h / 2.0, -ep / 2.0])
    # cadre de l'image : boîte projetée, symétrique autour du pivot
    coins = np.array([[x, y, z] for x in (4, w - 4) for y in (4, h - 4) for z in (-ep, ep * .3)]) - pivot
    q = coins @ R.T
    q = q[:, :2] * (D / (D - q[:, 2:]))
    rayon = max(6, int(corps * .30))             # longueur des éclats
    marge = 2 + int(rayon * .55)
    gw, gh = (2 * int(math.ceil(np.abs(q[:, i]).max() + marge)) for i in (0, 1))

    # rayon de chaque pixel : u = u0 + z * ku, v = v0 + z * kv
    o = R.T @ np.array([0, 0, D])
    a = R.T @ np.array([[1 / D, 0, 0], [0, 1 / D, 0], [0, 0, -1.0]])
    a = a @ np.array([[1, 0, .5 - gw / 2.0], [0, 1, .5 - gh / 2.0], [0, 0, 1]])

    def plan(z):
        """Homographie écran -> texture pour le plan z."""
        dz = z - pivot[2] - o[2]
        M = np.array([o[0] * a[2] + dz * a[0], o[1] * a[2] + dz * a[1], a[2]])
        return np.array([[1, 0, pivot[0] - .5], [0, 1, pivot[1] - .5], [0, 0, 1]]) @ M

    fl = cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    avant = cv2.warpPerspective(masque, plan(0), (gw, gh), flags=fl)
    # zone que le volume peut couvrir : quelques tranches en petit, élargies
    pw, ph = gw // 4 + 1, gh // 4 + 1
    petit = np.zeros((ph, pw), np.uint8)
    incl = math.hypot(R[2, 0], R[2, 1]) / max(.2, R[2, 2]) + .5 * w / D
    nt = max(2, int(math.ceil(ep * incl / 8.0)) + 1)
    Z4 = np.array([[4, 0, 1.5], [0, 4, 1.5], [0, 0, 1]])
    for i in range(nt):
        cv2.max(petit, cv2.warpPerspective(R_["epaissi"], plan(-ep * i / (nt - 1)) @ Z4, (pw, ph),
                                           flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP), petit)
    zone = cv2.resize(petit, (pw * 4, ph * 4), interpolation=cv2.INTER_NEAREST)[:gh, :gw]
    alpha = avant.copy()

    couleurs, lum = _reflets(float(lumiere) % 1.0, teinte)
    Rf = R.astype(np.float32)
    demi = _CARTE / 2.0
    z0 = np.float32(-pivot[2] - o[2])

    def rayons(m):
        """Pixels du masque m, rangés en tableau : on ne calcule que ce qui se voit."""
        ou = np.flatnonzero(m)
        n = max(1, -(-len(ou) // 1024)) * 1024
        i = np.zeros(n, ou.dtype)
        i[:len(ou)] = ou
        i = i.reshape(-1, 1024)
        Y = i // gw
        X = (i - Y * gw).astype(np.float32)
        Y = Y.astype(np.float32)
        lin = lambda v: X * np.float32(v[0]) + Y * np.float32(v[1]) + np.float32(v[2])
        inv = 1.0 / lin(a[2])
        ku, kv = lin(a[0]) * inv, lin(a[1]) * inv
        return ou, i, X, Y, ku, kv, ku * z0 + np.float32(o[0] + pivot[0] - .5), kv * z0 + np.float32(o[1] + pivot[1] - .5)

    def mire(n, X, Y):
        """Couleur vue dans la boule, selon la normale et la direction de vue."""
        bx = (n[..., 0] + (X - np.float32(gw / 2.0)) * np.float32(.55 / w)) * demi + demi
        by = (n[..., 1] + (Y - np.float32(gh / 2.0)) * np.float32(.30 / corps) - np.float32(.02)) * demi + demi
        return cv2.remap(couleurs, bx, by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def teins(c, m):
        return cv2.multiply(c, cv2.merge([m] * 3), scale=1 / 255.0)

    def teins1(c, m):
        return cv2.multiply(c, m, scale=1 / 255.0)

    bgr = np.zeros((gh, gw, 3), np.uint8)
    plat = bgr.reshape(-1, 3)
    # flanc : métal sombre, plus noir vers le dos
    ou, i, X, Y, ku, kv, u0, v0 = rayons(cv2.compare(avant, 255, cv2.CMP_LT) & zone)
    # le rayon s'enfonce par bonds : la distance au contour dit de combien avancer sans risque
    pas = 1.0 / np.maximum(cv2.magnitude(ku, kv), np.float32(1e-4))
    z = np.zeros_like(u0)
    mini = cv2.remap(R_["distance"], u0, v0, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    e = mini
    for _ in range(9):
        z = cv2.max(z - cv2.max(e, .12) * pas * (mini > 0), -ep)
        e = cv2.remap(R_["distance"], u0 + z * ku, v0 + z * kv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        mini = cv2.min(mini, e)
    # un pixel plus loin : plein si le rayon perce le flanc, partiel s'il ne fait que le frôler
    zz = z - 1.2 * pas
    e = cv2.remap(R_["distance"], u0 + zz * ku, v0 + zz * kv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    mini = cv2.min(mini, cv2.max(e, (-ep - zz) * (1 / pas) - .5))
    couvre = cv2.convertScaleAbs(cv2.max(.5 - mini, 0.0), alpha=255)
    pr = cv2.convertScaleAbs(z + np.float32(ep), alpha=255.0 / ep)
    n = cv2.transform(cv2.remap(R_["flanc"], u0 + z * ku, v0 + z * kv, cv2.INTER_LINEAR), Rf[:2, :2] * np.float32(.93))
    c = teins(teins(mire(n, X, Y), cv2.LUT(pr, _FONDU)), couvre)
    if teinte != "chrome":                       # dans l'ombre, même les blancs prennent la teinte
        c = cv2.transform(c, np.diag(np.minimum(1.0, np.float32(_TEINTES[teinte]) + .12)))
    plat[ou] = c.reshape(-1, 3)[:len(ou)]
    al = alpha.reshape(-1)
    al[ou] = cv2.add(couvre, teins1(avant.reshape(-1)[i], 255 - couvre)).reshape(-1)[:len(ou)]
    # face avant : intersection du rayon avec le relief (la pente reste assez douce)
    ou, i, X, Y, ku, kv, u0, v0 = rayons(avant)
    z = cv2.remap(R_["haut"], u0, v0, cv2.INTER_LINEAR)
    for _ in range(2):
        z = cv2.remap(R_["haut"], u0 + z * ku, v0 + z * kv, cv2.INTER_LINEAR)
    u, v = u0 + z * ku, v0 + z * kv
    # quatre échantillons par pixel : les reflets fins restent lisses
    tourne = cv2.transform(R_["normale"], Rf[:2] * demi)
    vue = cv2.merge([(X - np.float32(gw / 2.0)) * np.float32(.55 / w * demi) + np.float32(demi),
                     (Y - np.float32(gh / 2.0)) * np.float32(.30 / corps * demi) + np.float32(.98 * demi)])
    c = None
    for du, dv in ((-.12, -.38), (.38, -.12), (.12, .38), (-.38, .12)):
        n = cv2.remap(tourne, u + np.float32(du), v + np.float32(dv), cv2.INTER_LINEAR)
        e = cv2.remap(couleurs, cv2.add(n, vue), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        c = cv2.convertScaleAbs(e, alpha=.25) if c is None else cv2.scaleAdd(e, .25, c)
    c = teins(c, cv2.remap(R_["ao"], u, v, cv2.INTER_LINEAR))
    m = avant.reshape(-1)[i]
    c = cv2.add(teins(c, m), teins(plat[i], 255 - m))
    plat[ou] = c.reshape(-1, 3)[:len(ou)]
    _eclats(bgr, alpha, R_, R, pivot, D, lum, rayon, teinte)
    return bgr, alpha


_FONDU = np.clip(28 + 95 * (np.arange(256) / 255.0) ** 1.3, 0, 255).astype(np.uint8)


def _eclats(bgr, alpha, R_, R, pivot, D, lum, rayon, teinte):
    """Étoiles sur les arêtes qui renvoient une lampe ; l'intensité suit la lumière en continu."""
    gh, gw = alpha.shape
    pts = R_["points"]
    if not len(pts):
        return
    doux = cv2.GaussianBlur(lum, (0, 0), 7)
    liste = []
    for px, py in pts:
        p = R @ (np.array([px + .5, py + .5, float(R_["haut"][py, px])]) - pivot)
        k = D / (D - p[2])
        sx, sy = p[0] * k + gw / 2.0, p[1] * k + gh / 2.0
        n = R @ R_["normale"][py, px]
        bx = (n[0] + (sx - gw / 2.0) * .55 / R_["masque"].shape[1]) * _CARTE / 2 + _CARTE / 2
        by = (n[1] + (sy - gh / 2.0) * .30 / R_["corps"] - .02) * _CARTE / 2 + _CARTE / 2
        f = float(doux[int(min(max(by, 0), _CARTE - 1)), int(min(max(bx, 0), _CARTE - 1))])
        liste.append((f, sx, sy))
    liste.sort(reverse=True)
    seuil = max(1.0, liste[5][0] if len(liste) > 5 else 0)
    for f, sx, sy in liste[:5]:
        force = _lisse((f - seuil) / 1.1)
        if force < .04:
            continue
        r = max(4, int(rayon * (.45 + .55 * force)))
        e = _etoile(r) * force
        M = np.float32([[1, 0, sx - .5 - r - (int(sx) - r)], [0, 1, sy - .5 - r - (int(sy) - r)]])
        e = cv2.warpAffine(e, M, (2 * r + 2, 2 * r + 2))
        x0, y0 = int(sx) - r, int(sy) - r
        a0, b0, a1, b1 = max(0, x0), max(0, y0), min(gw, x0 + 2 * r + 2), min(gh, y0 + 2 * r + 2)
        if a1 <= a0 or b1 <= b0:
            continue
        e = np.clip(e[b0 - y0:b1 - y0, a0 - x0:a1 - x0], 0, 1)
        t = np.float32(_TEINTES[teinte]) * .35 + .65
        s = np.clip(e[..., None] * np.minimum(t, 1) * 255, 0, 255).astype(np.uint8)
        zb, za = bgr[b0:b1, a0:a1], alpha[b0:b1, a0:a1]
        zb[:] = cv2.add(s, cv2.multiply(zb, 255 - s, scale=1 / 255.0))
        ea = (e * 255).astype(np.uint8)
        za[:] = cv2.add(ea, cv2.multiply(za, 255 - ea, scale=1 / 255.0))
