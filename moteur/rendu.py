"""Fabrique les images, un paquet de plans par processus, puis colle le tout sur la musique."""
import os, subprocess, tempfile, time
import multiprocessing as mp
import numpy as np, cv2
from .rythme import FF
from .rushs import lecteur
from . import effets as E, titres, incruste


def recadrage(s, W, H):
    """filtre ffmpeg : cadre le sujet ; rend (filtre, largeur, miroir)"""
    w, h, c = s["w"], s["h"], s["cadre"]
    cible = W / H
    miroir = cible > 1.2 and w / h < cible * .62
    ar = 1.05 if miroir else cible
    cw, ch = (h * ar, h) if w / h > ar else (w, w / ar)
    cw, ch = cw / c["z"], ch / c["z"]
    ow = int(round(H * ar / 2)) * 2 if miroir else W
    haut = .40 if c["visage"] else .5
    x = min(max(c["cx"] * w - cw / 2, 0), w - cw)
    y = min(max(c["cy"] * h - ch * haut, 0), h - ch)
    f = "crop=w=iw*%.5f:h=ih*%.5f:x=iw*%.5f:y=ih*%.5f:exact=1,scale=%d:%d:flags=bicubic,setsar=1" % (cw / w, ch / h, x / w, y / h, ow, H)
    return f, ow, miroir


def lisse(x):
    return x * x * (3 - 2 * x)


def une(s, f, img, W, H, reg, fps):
    """applique les effets du plan s a l'image f (numero absolu)"""
    k, n = f - s["a"], s["b"] - s["a"]
    reste = s["b"] - 1 - f
    p = k / max(1, n - 1)
    doux = reg["flash_doux"]
    if s["genre"] == "rx":
        x = E.rayons_x(E.aff(img, 1.04 + .03 * min(k, 6)))
        if k == 0: x = cv2.add(E.flou(x, H / 60), (40, 40, 40, 0))
        elif k == 1: x = E.flou(x, H / 160)
        return sous_titres(x, f, W, H, reg)
    # mouvement lent de fond
    z = (1.02 if s["pousse"] else 1.) + (0 if not s["pousse"] else .05 * p if s["pousse"] > 0 else .05 * (1 - p)) * min(1, n / 25)
    dx = dy = r = 0.; fl = 0.; g = 1.
    ent = s["entree"]
    if ent in ("flash", "double") and k < 7:
        q = 1 - k / 7
        z *= 1 + .24 * q ** 2.2; fl = max(fl, H / 26 * q ** 1.6); g = 1 + .35 * q
        dx, dy = W * .010 * q * np.sin(k * 2.6 + s["graine"]), H * .012 * q * np.cos(k * 3.1)
    elif ent == "flou" and k < 5:
        q = 1 - k / 5
        z *= 1 + .12 * q ** 2; fl = H / 40 * q ** 1.4; g = 1 + .2 * q
    # coup de zoom flou sur les temps, dans les plans longs
    for t in s["pulses"]:
        if 0 <= f - t < 6:
            q = 1 - (f - t) / 6; z *= 1 + .07 * q ** 2; fl = max(fl, H / 95 * q)
        elif f > t: z *= 1.015
    if s["dedans"] == "torsion":
        q = np.exp(-max(0, k - 2) / 4.5) * np.cos(max(0, k - 2) * .75) if k >= 1 else 0
        img = E.torsion(img, float(q) * 1.5)
    z = min(z, 1.6)
    img = E.aff(img, z, dx, dy, r)
    sort = s["sortie"]
    if ent == "glisse" and k < 4:
        q = (.42, .16, .05, .015)[k]; img = E.file_v(img, -q, q * .75)
    if sort == "glisse" and reste < 3:
        q = (.75, .28, .06)[reste]; img = E.file_v(img, q, q * 1.0)
    elif sort == "aspire" and reste < 3:
        img = E.aspire(img, (.55, .22, .06)[reste], (.86, .95, .99)[reste])
    elif sort == "tourbillon" and reste < 5:
        q = (5 - reste) / 5; img = E.tourbillon(E.aff(img, rot=70 * q * q), 34 * q, 1 + .15 * q)
    img = E.flou(img, fl)
    img = E.expo(img, g)
    img = E.etalonner(img, s["noir"], s["blanc"], s["style"], f, s["force"])
    if s.get("couleur"): img = E.couleur_main(img, s["couleur"], f)
    L = s.get("lumieres") or (["bleue"] if s.get("fuite") else [])
    if "fumee" in L: img = E.fumee(img, f)
    if "traits" in L: img = E.traits(img)
    if "bleue" in L: img = E.fuite_bleue(img, .15 + .7 * p, .9)
    if "orange" in L: img = E.fuite_orange(img, .85 - .7 * p, .9)
    if ent in ("flash", "double"):
        if k == 0: img = E.flash(img, .45 if doux else 1.)
        elif ent == "double" and not doux and k in (2, 4): img = cv2.add(E.expo(img, 2.6 if k == 2 else 1.7), (46, 22, 14, 0) if k == 2 else (20, 9, 5, 0))
    if s.get("titre"):
        img = E.poser(img, titres.titre(W, H, reg["titre"], reg["artiste"], p))
    if not s.get("titre"): img = sous_titres(img, f, W, H, reg)
    for c in s["calques"]:
        if f >= c["a"] and f - c["a"] not in (2, 3): img = E.poser(img, titres.neon(W, H, c["mot"], c["cote"], f - c["a"]))
    return img


def sous_titres(img, f, W, H, reg):
    for q in reg["rap"]:
        if q["a"] <= f < q["b"]:
            from . import textes
            v = [w for w in q["mots"] if w["f"] <= f]
            if v:
                em = [(i, w["emoji"], f - w["f"]) for i, w in enumerate(v) if w.get("emoji")]
                img = E.poser(img, textes.rap(W, H, [w["mot"] for w in v], [w["couleur"] for w in v], [f - w["f"] for w in v], q["incline"], em, .76 if H > W else .74))
            break
    return img


def encodeur(chemin, W, H, fps, crf, vite):
    return subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", vite, "-crf", str(crf),
                             "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                             "-threads", "2", "-video_track_timescale", "12800", chemin], stdin=subprocess.PIPE)


def paquet(arg):
    segs, W, H, reg, fps, chemin, crf, vite = arg
    cv2.setNumThreads(1)
    enc = encodeur(chemin, W, H, fps, crf, vite)
    noir = np.zeros((H, W, 3), np.uint8)
    for s in segs:
        n = s["b"] - s["a"]
        if s["genre"] == "fin":
            t = reg["signature"] or reg["artiste"]
            for k in range(n):
                q = k / max(1, n - 1)
                im = E.poser(noir, titres.fin(W, H, t, q)) if t else noir
                enc.stdin.write(cv2.cvtColor(im, cv2.COLOR_BGR2RGB).data)
            continue
        filtre, ow, mir = recadrage(s, W, H)
        k = 0; scene = incruste.Scene(s, W, H) if s["inc"] else None
        for im in lecteur(s["chemin"], s["t"], n, ow, H, filtre, fps, s["hdr"]):
            if mir: im = E.cotes_miroir(im, W, H)
            if scene: im = scene(im, s["a"] + k)
            enc.stdin.write(cv2.cvtColor(une(s, s["a"] + k, im, W, H, reg, fps), cv2.COLOR_BGR2RGB).data); k += 1
        while k < n:
            enc.stdin.write(noir.data); k += 1
    enc.stdin.close()
    if enc.wait(): raise RuntimeError("encodage rate")
    return sum(s["b"] - s["a"] for s in segs)


def rendre(segs, fin, musique, sortie, W, H, reg, fps=25, crf=18, vite="veryfast", dire=print):
    paquets, cur = [], []
    for s in segs:
        cur.append(s)
        if cur[-1]["b"] - cur[0]["a"] >= 70: paquets.append(cur); cur = []
    if cur: paquets.append(cur)
    t0 = time.time(); fait = 0
    with tempfile.TemporaryDirectory() as d:
        A = [(q, W, H, reg, fps, os.path.join(d, "%04d.mp4" % i), crf, vite) for i, q in enumerate(paquets)]
        with mp.get_context("spawn").Pool(max(1, min(mp.cpu_count() - (mp.cpu_count() > 4), 5, len(A)))) as pool:
            for n in pool.imap_unordered(paquet, A):
                fait += n; e = time.time() - t0
                dire("   %3d %%   (encore environ %d min %02d s)" % ((100 * fait // fin,) + divmod(int(e / fait * (fin - fait)), 60)))
        with open(os.path.join(d, "l.txt"), "w") as f:
            f.write("".join("file '%04d.mp4'\n" % i for i in range(len(A))))
        r = subprocess.run([FF, "-v", "error", "-y", "-f", "concat", "-i", os.path.join(d, "l.txt"), "-i", str(musique), "-map", "0:v", "-map", "1:a:0",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", "%.3f" % (fin / fps), "-movflags", "+faststart", str(sortie)])
        if r.returncode: raise SystemExit("L'assemblage final a echoue.")
