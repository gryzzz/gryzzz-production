"""Calques "texte" : mise en page, animations, polices libres (licence OFL, texte joint a chaque police)."""
import functools, re
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

ICI = Path(__file__).resolve().parent
_P = ICI / "polices"
# id: nom, fichier, corps relatif, interligne, graisse (polices variables)
_POL = dict(
    anton=("Anton", "Anton/Anton-Regular.ttf", 1.12, 1.16, None),
    archivo=("Archivo Black", "ArchivoBlack/ArchivoBlack-Regular.ttf", .86, 1.10, None),
    montserrat=("Montserrat", "Montserrat/Montserrat-var.ttf", .88, 1.16, 850),
    poppins=("Poppins", "Poppins/Poppins-SemiBold.ttf", .84, 1.24, None),
    oswald=("Oswald", "Oswald/Oswald-var.ttf", 1.0, 1.26, 650),
    bebas=("Bebas Neue", "BebasNeue/BebasNeue-Regular.ttf", 1.28, 1.02, None),
    bangers=("Bangers", "Bangers/Bangers-Regular.ttf", 1.18, 1.08, None),
    bungee=("Bungee", "Bungee/Bungee-Regular.ttf", .84, 1.14, None),
    righteous=("Righteous", "Righteous/Righteous-Regular.ttf", .98, 1.14, None),
    pirata=("Pirata One", "PirataOne/PirataOne-Regular.ttf", 1.34, 1.02, None),
    newrocker=("New Rocker", "NewRocker/NewRocker-Regular.ttf", 1.14, 1.10, None),
    cinzel=("Cinzel", "Cinzel/Cinzel-var.ttf", .92, 1.22, 700),
    playfair=("Playfair italique", "Playfair/Playfair-Italic-var.ttf", 1.0, 1.20, 700),
    peinture=("Peinture fraîche", "Rubik/RubikWetPaint-Regular.ttf", .98, 1.24, None),
    marqueur=("Tag au marqueur", "SedgwickAve/SedgwickAveDisplay-Regular.ttf", 1.14, 1.12, None),
    courier=("Machine à écrire", "CourierPrime/CourierPrime-Bold.ttf", .88, 1.20, None),
    vt323=("Terminal", "VT323/VT323-Regular.ttf", 1.26, .98, None),
    monoton=("Néon rétro", "Monoton/Monoton-Regular.ttf", .90, 1.24, None))
_POL = {i: v for i, v in _POL.items() if (_P / v[1]).exists()}
POLICES = {i: (v[0], str(_P / v[1])) for i, v in _POL.items()}
_DEFAUT = "anton" if "anton" in _POL else next(iter(_POL))

BLANC, NOIR, VERT = [255, 255, 255], [8, 8, 8], [124, 255, 43]


def _pr(nom, police, couleur=BLANC, couleur2=None, contour=0., ombre=.5, fond=None, animation="aucune", alignement="centre", taille=1., y=.72):
    return dict(nom=nom, police=police if police in _POL else _DEFAUT, couleur=list(couleur), couleur2=list(couleur2) if couleur2 else None, contour=contour, ombre=ombre,
                fond_texte=list(fond) if fond else None, animation=animation, alignement=alignement, taille=taille, x=.5, y=y)


PRESETS = dict(
    soustitre=_pr("Sous-titre net", "montserrat", contour=.45, ombre=.4, y=.78),
    motamot=_pr("Mot à mot", "archivo", couleur2=VERT, contour=.6, ombre=.5, animation="mot"),
    karaoke=_pr("Karaoké", "poppins", couleur2=VERT, contour=.4, ombre=.5, animation="karaoke"),
    punchline=_pr("Punchline", "anton", contour=.25, ombre=.8, animation="impact", y=.5),
    acide=_pr("Vert acide", "bebas", couleur=VERT, ombre=.8, animation="impact", y=.5),
    etiquette=_pr("Étiquette", "archivo", couleur=NOIR, fond=VERT, ombre=0., animation="glisse"),
    bandeau=_pr("Bandeau noir", "oswald", fond=NOIR, ombre=0., couleur2=VERT, animation="karaoke", y=.8),
    grizzly=_pr("Grizzly", "newrocker", ombre=.9, contour=.3, animation="rebond", y=.45),
    gothique=_pr("Gothique", "pirata", ombre=.9, animation="glisse", y=.45),
    bd=_pr("Bulle", "bangers", couleur=VERT, contour=.8, ombre=.6, animation="rebond", y=.6),
    tag=_pr("Tag", "marqueur", ombre=.7, animation="machine", y=.5),
    peinture=_pr("Peinture", "peinture", couleur=VERT, ombre=.7, animation="vague", y=.5),
    machine=_pr("Machine à écrire", "courier", ombre=.5, animation="machine", alignement="gauche", y=.7),
    terminal=_pr("Terminal", "vt323", couleur=VERT, fond=NOIR, ombre=0., animation="machine", alignement="gauche", y=.7),
    cinema=_pr("Cinéma", "cinzel", ombre=.6, animation="glisse", y=.5),
    elegant=_pr("Élégant", "playfair", ombre=.5, y=.5),
    retro=_pr("Rétro", "monoton", couleur=VERT, ombre=.6, animation="vague", y=.4))


# ---------------------------------------------------------------- lettres
@functools.lru_cache(96)
def _police(i, corps):
    f = ImageFont.truetype(POLICES[i][1], corps)
    if _POL[i][4]:
        try: f.set_variation_by_axes([_POL[i][4]])
        except Exception: pass                                 # FreeType sans polices variables : graisse d'origine
    return f


@functools.lru_cache(4096)
def _a_glyphe(i, c):
    f = _police(i, 40); m, r = f.getmask(c), f.getmask("\U0010fffd"); return c.isspace() or (m.size, bytes(m)) != (r.size, bytes(r))


_EMO = re.compile("[\U0001F1E6-\U0001F1FF]{2}|[\U0001F000-\U0001FAFF\u2190-\u2bff\u3030\u303d\u3297\u3299][\ufe0f\U0001F3FB-\U0001F3FF]*(?:\u200d[\U0001F000-\U0001FAFF\u2190-\u2bff][\ufe0f\U0001F3FB-\U0001F3FF]*)*")


@functools.lru_cache(256)
def _emoji(s):
    c = ["%04x" % ord(x) for x in s]; sans = [x for x in c if x != "fe0f"]
    return next((str(f) for f in (ICI / "emojis" / ("-".join(q) + ".webp") for q in (c, sans, sans[:1], sans[:1] + ["fe0f"])) if f.exists()), None)


@functools.lru_cache(512)
def _morceaux(police, mot):
    """decoupe un mot : (police, texte) ou (None, fichier emoji) ; un signe absent de la police passe dans une autre"""
    L = []; i = 0
    while i < len(mot):
        m = _EMO.match(mot, i)
        if m and _emoji(m[0]): L.append((None, _emoji(m[0]), m[0])); i = m.end(); continue
        c = mot[i]; i += 1
        if c in "\ufe0f\u200d": continue
        p = next((q for q in (police, "montserrat", "poppins", "oswald") if q in _POL and _a_glyphe(q, c)), None)
        if p is None: continue
        if L and L[-1][0] == p: L[-1] = (p, L[-1][1] + c, None)
        else: L.append((p, c, None))
    return tuple(L)


def _long(police, mot, corps):
    return sum(corps * 1.12 if p is None else _police(p, corps if p == police else max(6, int(corps * _POL[p][2] / _POL[police][2]))).getlength(t) for p, t, _ in _morceaux(police, mot))


def _style(c):
    n = lambda v: tuple(int(x) for x in v) if v else None
    p = c.get("police"); p = p if p in _POL else _DEFAUT
    return (str(c.get("texte") or ""), p, n(c.get("couleur")) or (255, 255, 255), n(c.get("couleur2")), round(float(c.get("contour") or 0), 2), round(float(c.get("ombre") or 0), 2), n(c.get("fond_texte")), c.get("alignement") or "centre")


@functools.lru_cache(64)
def _page(W, H, texte, police, alignement, fond):
    """corps, lignes, place de chaque mot. Le corps baisse si un mot ou le bloc ne tient pas"""
    texte = texte.replace("\t", " ").replace("\u2019", "\u2019").strip("\n ")
    if not texte.strip(): return None
    _, _, k, il, _ = _POL[police]; large = W * (.86 if W <= H else .74); haut = H * .80
    corps = (W * .128 if W <= H else H * .118) * k
    for _ in range(40):
        q = max(8, int(round(corps))); esp = max(q * .20, _long(police, "a a", q) - 2 * _long(police, "a", q)); L = []
        for para in texte.split("\n"):
            # la ponctuation double reste collee au mot d'avant
            mots = re.sub(r" +([!?:;»%€])", "\u00a0\\1", re.sub(r"« +", "«\u00a0", para)).split(" "); mots = [m for m in mots if m]; l = []; x = 0
            for m in mots:
                z = _long(police, m, q)
                if l and x + esp + z > large: L.append(l); l = []; x = 0
                x += (esp if l else 0) + z; l.append((m, z))
            L.append(l)
        pas = q * il; larg = max([sum(z for _, z in l) + esp * max(0, len(l) - 1) for l in L] + [1]); ht = pas * len(L)
        if larg <= large + 1 and ht <= haut or q <= 8: break
        corps *= max(.6, min(.95, large / larg if larg > large + 1 else .93))
    # equilibre : pas de mot seul sur la derniere ligne quand deux lignes suffisent
    if "\n" not in texte and len(L) == 2 and len(L[0]) > 1:
        t = L[0] + L[1]; lg = lambda l: sum(z for _, z in l) + esp * (len(l) - 1)
        i = min(range(1, len(t)), key=lambda i: max(lg(t[:i]), lg(t[i:]))); L = [t[:i], t[i:]]; larg = max(lg(l) for l in L)
    hors = q * (.26 if fond else .0); M = int(q * .55) + 4                                             # marge du tampon
    tw, th = int(np.ceil(larg + 2 * hors)) + 2 * M, int(np.ceil(ht + 2 * hors * .5)) + 2 * M
    f = _police(police, q); b = f.getbbox("H", anchor="ls"); cap = -b[1]; mots = []; lignes = []
    for i, l in enumerate(L):
        lw = sum(z for _, z in l) + esp * max(0, len(l) - 1); x = M + hors + dict(gauche=0, droite=larg - lw).get(alignement, (larg - lw) / 2)
        y = M + hors * .5 + pas * i; base = y + pas / 2 + cap / 2; lignes.append((x, y, lw, base))
        for m, z in l: mots.append((m, x, base, z, i)); x += z + esp
    return dict(q=q, w=tw, h=th, M=M, mots=mots, lignes=lignes, pas=pas, cap=cap, bw=larg + 2 * hors, bh=ht + hors)


# ---------------------------------------------------------------- tampons
def _sur(C, A, c, a, x, y):
    """pose (couleur premultipliee, alpha) dans le tampon, sur place"""
    x, y = int(round(x)), int(round(y)); h, w = a.shape; x0, y0, x1, y1 = max(0, x), max(0, y), min(A.shape[1], x + w), min(A.shape[0], y + h)
    if x1 <= x0 or y1 <= y0: return
    c, a = c[y0 - y:y1 - y, x0 - x:x1 - x], a[y0 - y:y1 - y, x0 - x:x1 - x]; i = cv2.bitwise_not(a); z = np.s_[y0:y1, x0:x1]
    C[z] = cv2.add(cv2.multiply(C[z], cv2.merge([i, i, i]), scale=1 / 255.), c); A[z] = cv2.add(cv2.multiply(A[z], i, scale=1 / 255.), a)


def _aplat(m, rvb): return cv2.merge([cv2.convertScaleAbs(m, alpha=q / 255.) for q in rvb[::-1]])


@functools.lru_cache(256)
def _mot(police, mot, q, rvb, contour):
    """un mot : couleur, alpha, decalage par rapport a (x, ligne de base)"""
    e = int(round(q * .085 * contour)); m = e + int(q * .45) + 2; w = int(_long(police, mot, q)) + 2 * m; h = int(q * 1.9) + 2 * m; base = m + int(q * 1.25)
    lettres = Image.new("L", (w, h), 0); bord = Image.new("L", (w, h), 0); d, b = ImageDraw.Draw(lettres), ImageDraw.Draw(bord); x = float(m); E = []
    for p, t, _ in _morceaux(police, mot):
        if p is None: c = int(q * 1.02); E.append((t, int(x + q * .05), base - int(q * .86), c)); x += q * 1.12; continue
        f = _police(p, q if p == police else max(6, int(q * _POL[p][2] / _POL[police][2]))); d.text((x, base), t, fill=255, font=f, anchor="ls")
        if e: b.text((x, base), t, fill=255, font=f, anchor="ls", stroke_width=e)
        x += f.getlength(t)
    l = np.asarray(lettres); a = np.maximum(l, np.asarray(bord)) if e else l.copy()
    tr = (0, 0, 0) if sum(rvb) > 200 else (255, 255, 255)                  # contour noir, ou blanc autour d'un texte sombre
    c = _aplat(l, rvb)
    if e and tr[0]: c = cv2.add(c, _aplat(cv2.subtract(a, l), tr))
    for f, x0, y0, n in E:
        z = np.asarray(Image.open(f).convert("RGBA").resize((n, n), Image.LANCZOS)); aa = z[..., 3].copy(); c = np.ascontiguousarray(c); a = np.ascontiguousarray(a)
        _sur(c, a, cv2.multiply(z[..., 2::-1].copy(), cv2.merge([aa] * 3), scale=1 / 255.), aa, x0, y0)
    return c, a, m, base


@functools.lru_cache(256)
def _ombre(police, mot, q, contour, ombre):
    a = _mot(police, mot, q, (255, 255, 255), contour)[1]; s = max(.6, q * (.03 + .05 * ombre)); p = 1 if s < 2 else 4
    z = cv2.resize(a, (max(1, a.shape[1] // p), max(1, a.shape[0] // p)), interpolation=cv2.INTER_AREA)
    return cv2.convertScaleAbs(cv2.resize(cv2.GaussianBlur(z, (0, 0), s / p), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR), alpha=min(1.6, 1.5 * ombre))


def _vide(P): return np.zeros((P["h"], P["w"], 3), np.uint8), np.zeros((P["h"], P["w"]), np.uint8)


def _fond(P, rvb, C, A, jusqua=None):
    q = P["q"]; e = q * .26; a = np.zeros_like(A)
    for i, (x, y, lw, _) in enumerate(P["lignes"]):
        if lw <= 0 or jusqua is not None and i > jusqua: continue
        x0, y0, x1, y1 = int(x - e), int(y - e * .5), int(np.ceil(x + lw + e)), int(np.ceil(y + P["pas"] + e * .5)); r = max(1, int(q * .14))
        cv2.rectangle(a, (x0 + r, y0), (x1 - r, y1), 255, -1); cv2.rectangle(a, (x0, y0 + r), (x1, y1 - r), 255, -1)
        for u in (x0 + r, x1 - r):
            for v in (y0 + r, y1 - r): cv2.circle(a, (u, v), r, 255, -1, cv2.LINE_AA)
    a = cv2.convertScaleAbs(a, alpha=.94); _sur(C, A, _aplat(a, rvb), a, 0, 0)


def _composer(P, S, etats):
    """etats : pour chaque mot None ou (couleur, echelle, dx, dy, opacite)"""
    _, police, _, _, contour, ombre, fond, _ = S; q = P["q"]; C, A = _vide(P)
    if fond: vus = [m[4] for m, e in zip(P["mots"], etats) if e]; vus and _fond(P, fond, C, A, max(vus))
    for passe in (0, 1):
        if passe == 0 and ombre <= .01: continue
        for (mot, x, base, z, _), e in zip(P["mots"], etats):
            if not e: continue
            rvb, ech, dx, dy, op = e; c, a, m, b = _mot(police, mot, q, rvb, contour)
            if passe == 0: a = _ombre(police, mot, q, contour, ombre); c = np.zeros_like(c); dy += q * (.03 + .05 * ombre); dx += q * .02 * ombre
            X, Y = x - m + dx, base - b + dy
            if abs(ech - 1) > .01:
                t = (max(1, int(a.shape[1] * ech)), max(1, int(a.shape[0] * ech))); X += (m + z / 2) * (1 - ech); Y += (b - P["cap"] / 2) * (1 - ech)
                c, a = cv2.resize(c, t, interpolation=cv2.INTER_LINEAR), cv2.resize(a, t, interpolation=cv2.INTER_LINEAR)
            if op < 1: c, a = cv2.convertScaleAbs(c, alpha=op), cv2.convertScaleAbs(a, alpha=op)
            _sur(C, A, c, a, X, Y)
    return C, A


@functools.lru_cache(12)
def _entier(W, H, S, deux=False):
    """tout le texte, pose ; deux = dans la couleur du mot actif"""
    P = _page(W, H, S[0], S[1], S[7], bool(S[6])); return _composer(P, S, [((S[3] or (124, 255, 43)) if deux else S[2], 1, 0, 0, 1)] * len(P["mots"]))


@functools.lru_cache(20)
def _etat(W, H, S, etats): return _composer(_page(W, H, S[0], S[1], S[7], bool(S[6])), S, etats)


def _poids(mots): return np.array([2.2 + len(m[0]) + (3 if m[0][-1:] in ".!?…" else 1.5 if m[0][-1:] in ",;:" else 0) for m in mots], float)


def _moments(P, n, plafond):
    """debut de chaque mot, en images : proportionnel a sa longueur, fini un peu avant la fin du calque"""
    p = _poids(P["mots"]); u = max(1., n * .90); t = min(u, plafond * len(p)) if plafond else u; f = np.cumsum(p) / p.sum() * t; return np.r_[0, f[:-1]], f


def boite(W, H, c):
    S = _style(c); P = _page(W, H, S[0], S[1], S[7], bool(S[6]))
    return (float(P["bw"]), float(P["bh"])) if P else (.3 * W, .1 * H)


def rendre(W, H, c, k, n):
    """tampon a l'image k d'un calque de n images, centre sur le bloc ; None = rien a poser"""
    S = _style(c); P = _page(W, H, S[0], S[1], S[7], bool(S[6])); k = max(0, int(k)); n = max(1, int(n))
    if not P or not P["mots"]: return None
    an = c.get("animation") or "aucune"; N = len(P["mots"]); q = P["q"]; vif = S[3] or (124, 255, 43); mots = P["mots"]
    if an == "mot":
        d, _ = _moments(P, n, 11); i = int(np.searchsorted(d, k + .001, side="right")) - 1; j = k - d[i]; ech = 1 + .22 * max(0., 1 - j / 4.) if j < 4 else 1.
        fini = i == N - 1 and j > 10
        return _etat(W, H, S, tuple(None if m > i else (vif if m == i and not fini else S[2], round(ech, 2) if m == i else 1, 0, 0, 1) for m in range(N)))
    if an == "karaoke":
        base = _entier(W, H, S); d, f = _moments(P, n, 0); i = int(np.searchsorted(d, k + .001, side="right")) - 1; p = min(1., (k - d[i] + 1) / max(1., (f[i] - d[i]) * .85))
        haut = _entier(W, H, S, True); C, A = base[0].copy(), base[1]; m = mots[i]; e = int(q * .06); x = int(m[1] + m[3] * p) + (e if p >= 1 else 0)
        for l, (lx, ly, lw, _) in enumerate(P["lignes"]):
            y0, y1 = (0 if l == 0 else int(ly)), (P["h"] if l == len(P["lignes"]) - 1 else int(ly + P["pas"]))
            if l < m[4]: C[y0:y1] = haut[0][y0:y1]
            elif l == m[4]: C[y0:y1, :x] = haut[0][y0:y1, :x]
        return C, A
    if an == "machine":
        total = sum(len(m[0]) + 1 for m in mots); nb = min(total, int((k + 1) * max(.9, total / max(1., n * .7)))); C, A = _entier(W, H, S); reste = nb; fin = None
        for m in mots:
            if reste <= len(m[0]): fin = (m[4], m[1] + _long(S[1], m[0][:reste], q)); break
            reste -= len(m[0]) + 1
        if fin is None: fin = (mots[-1][4], mots[-1][1] + mots[-1][3])
        l, x = fin; ly = P["lignes"][l][1]; entier = nb >= total
        if not entier:
            C2, A2 = _vide(P)
            if S[6]: _fond(P, S[6], C2, A2, l)
            y0, y1, X = (int(ly) if l else 0), min(P["h"], int(ly + P["pas"])), int(x + q * .03)
            C2[:y0], A2[:y0] = C[:y0], A[:y0]; C2[y0:y1, :X], A2[y0:y1, :X] = C[y0:y1, :X], A[y0:y1, :X]; C, A = C2, A2
        if not entier or k % 14 < 7:                                                   # curseur ; il clignote a la fin
            if entier: C, A = C.copy(), A.copy()
            b = P["lignes"][l][3]; r = (int(x + q * .09), int(b - P["cap"] * 1.08)); s = (int(x + q * .09 + max(2, q * .07)), int(b + P["cap"] * .08)); cv2.rectangle(C, r, s, S[2][::-1], -1); cv2.rectangle(A, r, s, 255, -1)
        return C, A
    if an == "rebond":
        def b(j):
            if j < 0: return None
            if j > 18: return (S[2], 1, 0, 0, 1)
            v = 1 - np.exp(-j / 3.6) * np.cos(j * .62) if j else .25; return (S[2], round(float(max(.2, v)), 2), 0, 0, min(1., .4 + j * .3))
        pas = min(4., n * .4 / N); e = tuple(b(int(k - pas * i)) for i in range(N)); return _etat(W, H, S, e) if any(e) else None
    if an == "glisse":
        C, A = _entier(W, H, S); nl = len(P["lignes"]); pas = min(4, n * .3 / nl)
        if k >= pas * (nl - 1) + 10: return C, A
        C2, A2 = _vide(P); H0 = P["h"]
        for l, (lx, ly, lw, _) in enumerate(P["lignes"]):
            y0, y1 = (0 if l == 0 else int(ly)), (H0 if l == nl - 1 else int(ly + P["pas"])); p = (k + 1 - pas * l) / 10.
            if p <= 0: continue
            d = int((y1 - y0) * (1 - min(1., p)) ** 3)                                 # la ligne sort de sous un cache
            if d < y1 - y0: C2[y0 + d:y1], A2[y0 + d:y1] = C[y0:y1 - d], A[y0:y1 - d]
        return C2, A2
    if an == "impact":
        C, A = _entier(W, H, S)
        if k >= 14: return C, A
        z = 1 + 1.5 * (1 - min(1., k / 4.)) ** 1.6; j = max(0, k - 4); t = q * .10 * np.exp(-j / 2.6) if k >= 4 else 0; z = z * (1 - .06 * np.exp(-j / 1.6)) if k >= 4 else z
        h, w = A.shape; e = int(q * .12) + 1; w2, h2 = int(w * z) + 2 * e, int(h * z) + 2 * e
        M = np.array([[z, 0, w2 / 2 - w * z / 2 + t * np.sin(j * 2.7)], [0, z, h2 / 2 - h * z / 2 + t * np.cos(j * 3.3)]], np.float32); r = cv2.warpAffine(C, M, (w2, h2)), cv2.warpAffine(A, M, (w2, h2)); op = min(1., .3 + k * .25)
        return r if op >= 1 else tuple(cv2.convertScaleAbs(i, alpha=op) for i in r)
    if an == "vague":
        C, A = _entier(W, H, S); f = min(1., (k + 1) / 8.); x = np.arange(P["w"], dtype=np.float32); d = np.sin(x / (q * 1.15) - k * .24) * q * .10 + (1 - f) ** 2 * q * .5
        y = np.arange(P["h"], dtype=np.float32)[:, None]; mx = np.repeat(x[None], P["h"], 0); my = y + d[None].astype(np.float32); C, A = cv2.remap(C, mx, my, cv2.INTER_LINEAR), cv2.remap(A, mx, my, cv2.INTER_LINEAR)
        return (C, A) if f >= 1 else (cv2.convertScaleAbs(C, alpha=f), cv2.convertScaleAbs(A, alpha=f))
    return _entier(W, H, S)
