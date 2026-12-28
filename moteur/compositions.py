"""Titres composes : adapte une composition au format de l'image et a la longueur des textes.
placer(composition, textes, W, H) -> calques prets pour un_calque (a/b relatifs au debut de la composition)."""
import copy
from . import textes2 as T2

_A_NOUS = ("corps", "une_ligne", "l_max", "bord", "bx", "plein", "suit", "marge", "texte_index", "preset")


def placer(comp, textes, W, H):
    u = W if W <= H else H * .92; h0 = comp.get("haut", .3)                        # tout est dessine en 9:16, puis mis a l'echelle autour du centre
    u *= min(1., .90 / max(.01, h0 * (u / H) / .5625)); sx, sy = u / W, (u / H) / .5625; cx, cy = comp.get("centre") or (.5, .5); T = list(textes or []); R = []; larg = {}
    cy = min(max(cy, h0 * sy / 2 + .03), 1 - h0 * sy / 2 - .03) if h0 * sy < .94 else .5; cy0 = (comp.get("centre") or (.5, .5))[1]
    X, Y = lambda v: cx + (v - cx) * sx, lambda v: cy + (v - cy0) * sy
    ordre = sorted(range(len(comp["calques"])), key=lambda i: comp["calques"][i].get("suit") is not None)       # une forme qui suit un texte est calculee apres lui
    for no in ordre:
        q = comp["calques"][no]; q = copy.deepcopy(q); i = q.get("texte_index"); plein = q.get("plein") is True
        if q["genre"] == "texte":
            q = dict({k: v for k, v in T2.PRESETS.get(q.get("preset"), {}).items() if k != "nom"}, **q)
            if i is not None:
                t = str(T[i]) if i < len(T) and T[i] is not None else comp["textes"][i]
                if not t.strip(): continue                                           # texte vide : le calque disparait
                q["texte"] = t
            t = q["texte"]; q["texte"] = t = t.replace(" ", "\u00a0") if q.get("une_ligne") else t
        if not plein:
            q["x"], q["y"] = X(q.get("x", .5)), Y(q.get("y", .5))
            for n, f in (("x", X), ("y", Y)):
                if n in q.get("cles", {}): q["cles"][n] = [[k[0], f(k[1])] + k[2:] for k in q["cles"][n]]
            if q["genre"] == "forme": q["l"] = q["l"] * (1 if q.get("plein") else sx); q["h"] = q["h"] * (sx if q["forme"] in ("cercle", "triangle") else sy)
        if q["genre"] == "texte":
            P = T2._page(W, H, t, q["police"], q.get("alignement") or "centre", bool(q.get("fond_texte")))
            if not P: continue
            z = q.get("corps", .1) * u / P["q"]; w = P["bw"] * z; m = q.get("l_max", .88) * (W if plein else u)
            if w > m: z *= m / w; w = m
            q["taille"] = round(z, 4); larg[i] = w
            if q.get("bord"): b = X(q["bx"]) * W; q["x"] = (b + (w / 2 if q["bord"] == "gauche" else -w / 2)) / W
        if q.get("suit") is not None and q["suit"] in larg and q["genre"] == "forme":     # forme qui prend la largeur d'un texte deja pose
            q["l"] = min(1.5, (larg[q["suit"]] + 2 * q.get("marge", 0) * u) / W)
            if q.get("bord"): b = X(q["bx"]) * W; q["x"] = (b + (q["l"] * W / 2 - q.get("marge", 0) * u) * (1 if q["bord"] == "gauche" else -1)) / W
        for k in ("x", "y", "l", "h"):
            if k in q: q[k] = round(q[k], 4)
        R.append((no, {k: v for k, v in q.items() if k not in _A_NOUS}))
    return [q for _, q in sorted(R, key=lambda t: t[0])]
