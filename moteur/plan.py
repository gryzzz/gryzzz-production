"""Decide du montage : quand couper, quel rush, quel effet.
Cadences en demi-temps (0..15) sur une phrase de 8 temps, relevees dans le clip :
la signature est 3 temps + 3 temps + 2 temps -> coupes sur 0, 6 et 12."""
import random
import numpy as np

CALME = [(0,), (0, 8), (0, 6), (0, 12)]
MOYEN = [(0, 6, 12), (0, 6, 10), (0, 8, 12), (0, 6, 8), (0, 6, 12, 14), (0, 10)]
FORT = [(0, 6, 8, 12), (0, 4, 6, 8, 12), (0, 6, 8, 10, 14), (0, 6, 12, 13, 14), (0, 4, 6, 8, 12, 14), (0, 6, 10, 12, 14),
        (0, 4, 8, 12), (0, 8, 10, 12, 14)]


def construire(m, R, reg, fps=25):
    rng = random.Random(reg["graine"])
    T, D = m["temps"], m["debut"]
    fin = int(m["duree"] * fps)
    im = lambda p, k: int(round((D - .02 + (p * 8 + k / 2.) * T) * fps))   # l image devance le son d un cheveu
    P = [p for p in range(len(m["energie"])) if im(p, 0) < fin - 4 and im(p, 16) > 4]
    playback = [r for r in R if r["calage"] is not None]
    libres = [r for r in R if r["calage"] is None]
    p_titre = P[min(2, len(P) - 1)] if reg["titre"] and len(P) > 3 else None
    # noir final seulement si le morceau retombe ou si on veut signer
    p_fin = P[-1] if len(P) > 4 and (m["energie"][P[-1]] < .5 or reg.get("signature") or reg.get("artiste")) else None
    if reg.get("plein"): p_fin = None           # le son mene : aucune seconde d'image en moins
    if p_fin is not None and fin - im(p_fin, 0) < 1.6 * fps and im(p_fin, 16) > fin: P.pop(); p_fin = None; coupe = im(P[-1], 8)
    else: coupe = None
    usage = {r["chemin"]: 0. for r in R}
    pris = {r["chemin"]: [] for r in R}
    hist, segs = [], []
    tab = {r["chemin"]: np.array(r["S"]) for r in R}
    p90 = {c: float(np.log1p(np.percentile(S[:, 0], 90) + 1)) for c, S in tab.items()}
    force = reg.get("intensite", .5)
    ry, fla, flo, zoo, cou = [reg.get(k, d) for k, d in (("rythme", force), ("flashs", force), ("flou", force), ("zoom", force), ("couleurs", 1.))]

    def fenetre(r, d, exact=None):
        """meilleur moment du rush pour d secondes ; exact = instant impose (playback)"""
        S, F, pc = tab[r["chemin"]], r["F"], p90[r["chemin"]]
        def note(t):
            a, b = int(t * F), max(int(t * F) + 1, int((t + d) * F) + 1)
            q = S[a:b]
            if not len(q): return -9
            if any(t < c < t + d for c in r["coupes"]): return -5
            net = np.log1p(q[:, 0]).mean() / pc
            n = net + .5 * min(1, q[:, 2].mean() / 8) + .35 * (q[:, 5].max() > 0) - 2 * (q[:, 1].mean() < 7)
            return n - .9 * sum(max(0, min(t + d, y) - max(t, x)) / d for x, y in pris[r["chemin"]])
        if exact is not None:
            return exact, note(exact)
        haut = max(0, r["duree"] - d - .12)
        c = [haut * k / 23 for k in range(24)] if haut > 0 else [0]
        neufs = [t for t in c if all(min(t + d, y) - max(t, x) <= .02 for x, y in pris[r["chemin"]])]     # un passage deja montre ne revient pas
        if neufs: c = neufs
        elif reg.get("plein"): return 0, -99
        n, t = max((note(t) + rng.random() * .25, t) for t in c)
        return t, n

    def choisir(a, b, veut_libre=False, exclus=()):
        d, t0 = (b - a) / fps, a / fps
        C = []
        for r in R:
            if r["calage"] is not None:
                x = r["suit"](t0, d) if r.get("suit") else t0 - r["calage"]
                if x < 0 or x + d > r["duree"] + .3:
                    if r["duree"] < d * .8: continue
                    t, n = fenetre(r, d); n -= .2         # hors de la prise calee : un moment pas encore montre
                else:
                    t, n = fenetre(r, d, x)
                    n += .55 if not veut_libre else -.9
            else:
                if r["duree"] < d * (1 if reg.get("plein") else .8) + .1: continue
                t, n = fenetre(r, d)
                if n < -50: continue
                n += .7 if veut_libre else (0 if playback else .3)
            mene = bool(r.get("suit"))
            if not mene: n -= usage[r["chemin"]] / max(2.2, r["duree"] * .8)
            if hist and hist[-1] == r["chemin"]: n -= .3 if mene else 1.6
            if len(hist) > 1 and hist[-2] == r["chemin"] and not mene: n -= .35
            if r["chemin"] in exclus: n -= 1.
            C.append((n + rng.random() * .2, r["chemin"], r, t))
        if not C:   # rien d'assez long : on prend le plus long, le rendu gelera la fin
            r = max(libres or R, key=lambda r: r["duree"])
            return r, 0.
        _, _, r, t = max(C, key=lambda c: c[:2])
        return r, t

    def cadrer(r, t, d, serre):
        S = tab[r["chemin"]]; q = S[int(t * r["F"]):int((t + d) * r["F"]) + 1]
        if not len(q): q = S[-1:]
        vis = q[q[:, 5] > 0]
        src = vis if len(vis) else q
        return dict(cx=float(np.median(src[:, 3])), cy=float(np.median(src[:, 4])), z=serre, visage=bool(len(vis)))

    def ajoute(a, b, genre="plan", **k):
        if b <= a: return
        veut = k.pop("veut_libre", rng.random() < (.32 if playback and libres else 0))
        r, t = choisir(a, b, veut, k.pop("exclus", ()))
        d = (b - a) / fps
        meme = bool(hist) and hist[-1] == r["chemin"]
        if zoo < .05: serre = 1.
        elif meme: serre = 1 + .5 * min(1, zoo * 1.4) if segs[-1]["cadre"]["z"] < 1.12 else 1.
        else: serre = rng.choice([1., 1., 1 + .12 * zoo, 1 + .3 * zoo])
        if genre == "rx": serre = rng.choice([1.3, 1.7, 2.1])
        s = dict(a=a, b=b, chemin=r["chemin"], t=t, w=r["w"], h=r["h"], hdr=r["hdr"], noir=r["noir"], blanc=r["blanc"],
                 force=round((reg.get("etalonnage") or (.6 if r["noir"] < 72 and r["blanc"] > 165 else 1.)) * cou, 3),
                 playback=r["calage"] is not None and abs(t - (r["suit"](a / fps, d) if r.get("suit") else a / fps - r["calage"])) < .02, cadre=cadrer(r, t, d, serre), genre=genre, entree="sec", sortie=None, dedans=None,
                 style="nuit", fuite=False, pousse=rng.choice([1, 1, -1]) if rng.random() < zoo * 1.5 else 0, graine=rng.randrange(999), calques=[], pulses=[], inc=[])
        s.update(k)
        usage[r["chemin"]] += d; pris[r["chemin"]].append((t, t + d)); hist.append(r["chemin"]); segs.append(s)

    dern_rx, dern_rouge, dern_fx = -9, -9, None
    for ip, p in enumerate(P):
        e = m["energie"][p]
        A, B = max(0, im(p, 0)), min(fin, im(p, 16))
        if coupe and p == P[-1]: B = coupe
        A = segs[-1]["b"] if segs else 0
        if B - A < 3: continue
        if p == p_fin:
            segs.append(dict(a=A, b=fin, genre="fin", chemin=None)); break
        if p == p_titre:
            ajoute(A, B, veut_libre=not playback, entree="flash", fuite=True, titre=True, pousse=1,
                   pulses=[im(p, k) for k in (6, 12)]); segs[-1]["cadre"]["z"] = 1.
            continue
        niveau = e * .5 + ry * .75 - .12
        if ry < .4 and ip % 2 and segs and segs[-1]["genre"] == "plan" and not (p_fin and p == p_fin):
            segs[-1]["b"] = B; continue                 # montage pose : un plan tient deux phrases
        L = CALME if niveau < .38 else MOYEN if niveau < .78 else FORT
        cad = list(rng.choice(L))
        rx = fla > .4 and ip > 2 and ip - dern_rx > 2 and niveau > .7 and rng.random() < .6
        ou = rng.choice([4, 6, 12]) if rx else None
        rouge = reg["fumigene"] and cou > .3 and ip > 3 and ip - dern_rouge > 3 and niveau > .7
        if rouge: dern_rouge = ip
        def propre(L):
            q = [A]
            for x in sorted(L):
                if x - q[-1] >= 3 and B - x >= 3: q.append(x)
            return q + [B]
        bornes = propre(im(p, k) for k in cad)
        if rx and not (A < im(p, ou) < B - 15): rx = False
        if rx:
            # rafale de plans de 3 images en rayons X, sur 1 a 1,5 temps
            dern_rx = ip
            deb = im(p, ou); n = rng.choice([3, 4, 5]); long_ = 3
            bout = min(deb + n * long_, B - 6)
            bornes = propre({x for x in bornes if x <= deb - 6 or x >= bout + 6} | {deb, bout})
            if deb not in bornes: rx = False
        for i in range(len(bornes) - 1):
            a, b = bornes[i], bornes[i + 1]
            if rx and a == deb:
                dej = []
                for q in range(a, b, long_):
                    ajoute(q, min(b, q + long_), "rx", veut_libre=rng.random() < .5, exclus=tuple(dej)); dej.append(hist[-1])
                continue
            d = b - a
            tete = i == 0
            fx = "flash" if tete and rng.random() < fla * (.7 + .3 * e) else None
            if fx is None:
                choix = [("sec", 2.2), ("flou", 2.6 * flo), ("flash", 1.8 * fla)]
                if d >= 9: choix += [("double", 1.6 * max(0, fla - .3) * e), ("glisse", 2.2 * flo)]
                choix = [(n, w * (.25 if n == dern_fx and n != "sec" else 1)) for n, w in choix]
                fx = rng.choices([c[0] for c in choix], [c[1] for c in choix])[0]
            if ip == 0 and tete: fx = "sec"
            if fx == "glisse" and segs and segs[-1]["genre"] == "plan" and segs[-1]["b"] - segs[-1]["a"] >= 8: segs[-1]["sortie"] = "glisse"
            elif fx in ("flash", "double") and segs and segs[-1]["genre"] == "plan" and segs[-1]["b"] - segs[-1]["a"] >= 9 and rng.random() < min(flo, zoo) * 1.1:
                segs[-1]["sortie"] = rng.choices(["aspire", "tourbillon"], [3, 1])[0]
            elif fx == "glisse": fx = "flou"
            dern_fx = fx
            ajoute(a, b, entree=fx, style="rouge" if rouge else "nuit", fuite=rng.random() < .16 * cou)
            if d > 24 and zoo > .3:
                pl = [im(p, k) for k in (4, 6, 8, 10, 12, 14) if a + 8 < im(p, k) < b - 8]
                segs[-1]["pulses"] = pl if len(pl) < 3 or e > .8 else pl[::2]
            if d >= 16 and ip > 3 and rng.random() < .22 * max(0, flo - .4): segs[-1]["dedans"] = "torsion"
    if coupe: segs.append(dict(a=segs[-1]["b"], b=fin, genre="fin", chemin=None))
    elif segs[-1]["b"] < fin: segs[-1]["b"] = fin
    # coupe invisible (meme rush, meme instant, sans effet) : un seul plan
    q = []
    for s in segs:
        u = q[-1] if q else None
        if not reg.get("plein") and u and u["genre"] == s["genre"] == "plan" and u["chemin"] == s["chemin"] and s["entree"] == "sec" and not u["sortie"] and u["cadre"]["z"] == s["cadre"]["z"] \
                and u["style"] == s["style"] and abs(u["t"] + (s["a"] - u["a"]) / fps - s["t"]) < .03 and not s.get("titre") and not u.get("titre"): u["b"] = s["b"]; u["pulses"] += s["pulses"]
        else: q.append(s)
    segs = q
    # mots en neon
    for mot in reg["mots"]:
        f = int(round(mot["temps"] * fps)); cote = None
        for s in segs:
            if s["genre"] == "plan" and not s.get("titre") and s["a"] < f + int(1.1 * fps) and f < s["b"]:
                cote = cote or ("gauche" if s["cadre"]["cx"] > .5 else "droite")
                s["calques"].append(dict(mot=mot["mot"], a=f, cote=cote))
    for e in reg.get("inc", []):
        for s in segs:
            if s["genre"] == "plan" and not s.get("titre") and s["a"] < e["b"] - 5 and e["a"] < s["b"] - 5:
                s["inc"].append(dict(e, b=min(e["b"], s["b"]), coupe=e["b"] > s["b"]))
    return segs, fin


def mots_visuels(lignes, reg, fps, couleur, emojis=True, trois_d=True):
    """paroles -> paquets facon clip de rap + objets 3D + mots chromes"""
    from . import textes, incruste
    rap, inc = [], []
    d_obj = d_chr = -99.
    for il, L in enumerate(lignes):
        T = [w["mot"] for w in L]
        em = dict(textes.emoji_du(T))
        chrome = None
        if trois_d:
            for i, w in enumerate(L):
                o = incruste.objet_de(em[i]) if i in em else None
                if o and w["a"] - d_obj > 1.6:
                    inc.append(dict(genre="objet", nom=o, a=int(round(w["a"] * fps)), b=int(round(w["a"] * fps)) + int(1.25 * fps), sens=1)); d_obj = w["a"]
            # un mot fort par ligne au plus : la rime, sinon le mot le plus long
            net = ["".join(c for c in t if c.isalnum()) for t in T]
            C = [(len(n) * .12 + (1.1 if i >= len(L) - 1 else 0) - .8 * (i in em), i) for i, n in enumerate(net) if 3 <= len(n) <= 11]
            if C:
                _, i = max(C)
                if L[i]["a"] - d_chr > 1.9 and abs(L[i]["a"] - d_obj) > .7:
                    chrome = i; d_chr = L[i]["a"]
                    inc.append(dict(genre="chrome", nom=net[i].upper(), a=int(round(L[i]["a"] * fps)), b=int(round(max(L[i]["b"], L[i]["a"] + .95) * fps)),
                                    sens=1 if il % 2 else -1, teinte=reg.get("teinte", "chrome")))
        P = textes.paquets(T)
        for ip, (x, y) in enumerate(P):
            q = [dict(mot=T[i], f=int(round(L[i]["a"] * fps)), couleur=(255, 255, 255) if i % 2 == 0 else couleur, emoji=em.get(i) if emojis else None)
                 for i in range(x, y) if i != chrome]
            if not q: continue
            suite = L[P[ip + 1][0]]["a"] if ip + 1 < len(P) else (lignes[il + 1][0]["a"] if il + 1 < len(lignes) else 1e9)
            fin_ = min(suite, L[y - 1]["b"] + .7)
            rap.append(dict(a=q[0]["f"], b=int(round(fin_ * fps)), mots=q, incline=-6 if (il + x) % 2 == 0 else 4))
    return rap, inc
