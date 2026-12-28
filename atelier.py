"""Suite du serveur : modeles, rythme copie, suivi, cadrage auto, silences, micro, titres composes, looks."""
import copy, functools, hashlib, json, os, re, subprocess, sys, time, uuid
from pathlib import Path
import numpy as np
from moteur import rushs, rythme, studio

ICI = Path(__file__).resolve().parent
V, FPS = studio.V, 25
HABIT = ("entree", "sortie", "duree_entree", "effets", "style", "force", "couleur", "lumieres", "lut", "lut_force", "vitesse", "rampe", "miroir", "remplir", "genre", "dedans", "pousse", "pulses")
VOIX = dict(grave=("Grave", "asetrate=44100*0.8,aresample=44100,atempo=1.25"), aigu=("Aiguë", "asetrate=44100*1.35,aresample=44100,atempo=0.7407"),
            robot=("Robot", "afftfilt=real='hypot(re,im)*sin(0)':imag='hypot(re,im)*cos(0)':win_size=512:overlap=0.75,volume=1.6"), radio=("Radio", "highpass=f=420,lowpass=f=3100,acompressor=threshold=0.08:ratio=6:makeup=3"),
            megaphone=("Mégaphone", "highpass=f=650,lowpass=f=3900,volume=5,asoftclip=type=tanh,volume=0.6"), echo=("Écho", "aecho=0.85:0.75:190|380:0.42|0.22"),
            cathedrale=("Cathédrale", "aecho=0.8:0.7:47|83|131|197|281|409:0.42|0.36|0.3|0.24|0.18|0.12"), demon=("Démon", "asetrate=44100*0.64,aresample=44100,atempo=1.5625,bass=g=7,aecho=0.9:0.8:28:0.35"))


class Erreur(Exception): pass


def borne(x, a, b, d):
    try: x = float(x)
    except (TypeError, ValueError): return d
    return min(max(x, a), b) if x == x else d


@functools.lru_cache(1)
def looks():
    try: return json.loads((ICI / "moteur" / "looks.json").read_text(encoding="utf-8"))
    except Exception: return []


@functools.lru_cache(1)
def compositions():
    try: return json.loads((ICI / "moteur" / "compositions.json").read_text(encoding="utf-8"))
    except Exception: return []


def rvb(x, d): return [int(borne(y, 0, 255, 255)) for y in x] if isinstance(x, (list, tuple)) and len(x) == 3 else d


class Atelier:
    # ------------------------------------------------------------ modeles
    def _recettes(self):
        L = []
        for d, fixe in ((ICI / "moteur" / "recettes", True), (self.base / "Modeles", False)):
            for f in sorted(d.glob("*.json")) if d.is_dir() else []:
                try: r = json.loads(f.read_text(encoding="utf-8")); r["plans"][0]["n"]; L.append(dict(r, id=("p-" if fixe else "m-") + f.stem, fixe=fixe, famille="Prêts" if fixe else r.get("famille", "Mes modèles")))
                except Exception as e: print("modele illisible", f.name, e)
        return L

    def modeles(self):
        R = []
        for r in self._recettes():
            c = np.cumsum([p["n"] for p in r["plans"]]); R.append(dict(id=r["id"], nom=r["nom"], famille=r["famille"], description=r.get("description", ""), fixe=r["fixe"], duree=round(float(c[-1]) / FPS, 2), nb_plans=len(c), coupes=[round(float(x), 4) for x in c[:-1] / c[-1]], calques=len(r.get("calques") or []),
                                                                       vignette=None if r["famille"] == "Rythmes copiés" else "/api/modele_vignette?id=" + r["id"]))
        return sorted(R, key=lambda r: ("Mes modèles", "Rythmes copiés", "Prêts").index(r["famille"]) if r["famille"] in ("Mes modèles", "Rythmes copiés") else 9)

    def _ecrire_recette(self, r):
        d = self.base / "Modeles"; d.mkdir(exist_ok=True); i = uuid.uuid4().hex[:8]; (d / (i + ".json")).write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8"); return "m-" + i

    def modele_garder(self, d):
        with self.v:
            p = self.p
            if not p["plans"]: raise Erreur("Il n'y a encore rien à enregistrer.")
            P = [dict({k: q[k] for k in HABIT if k in q}, n=q["b"] - q["a"], z=q["cadre"]["z"]) for q in p["plans"]]
            C = [{k: v for k, v in c.items() if k not in ("id", "trajet", "attache", "boite")} for c in p["calques"] if not c.get("rush") and not c.get("auto")]
            S = [{k: v for k, v in s.items() if k != "id"} for s in p["sons"] if not s.get("rush")]
            self._ecrire_recette(dict(nom=str(d.get("nom") or p["nom"])[:60], famille="Mes modèles", format=p["format"], plans=copy.deepcopy(P), calques=copy.deepcopy(C), sons=copy.deepcopy(S)))
        return self.modeles()

    def modele_retirer(self, d):
        i = str(d.get("id") or "")
        if re.fullmatch(r"m-[0-9a-f]{8}", i): (self.base / "Modeles" / (i[2:] + ".json")).unlink(missing_ok=True)
        return self.modeles()

    def modele_vignette(self, i):
        r = next((r for r in self._recettes() if r["id"] == i), None)
        if not r: raise Erreur("Modèle inconnu.")
        f = self.cache / ("k-%s.jpg" % self.empreinte(studio.VERSION, r["plans"][:6], r.get("calques"))); V_ = [x for x in self.p["rushs"] if x["type"] == "video"]
        if not f.exists():
            C = [c for c in map(self.un_calque_libre, r.get("calques") or []) if c]; T = [c for c in C if c["genre"] in ("texte", "titre", "chrome", "neon")]
            f0 = (T[0]["a"] + min(18, (T[0]["b"] - T[0]["a"]) // 2)) if T else 5; a = 0
            for q in r["plans"]:
                if a + q["n"] > f0: break
                a += q["n"]
            q = dict(q, id="v", a=a, b=max(a + q["n"], f0 + 1), rush=V_[0]["id"] if V_ else None, t=V_[0]["duree"] * .3 if V_ else 0, entree="sec", sortie=None, vitesse=1, rampe=None, cadre=dict(cx=.5, cy=.4, z=1))
            self.vite.submit(studio.tache_apercu_modele, self.interne(self.un_plan(q)), [self.plein(c) for c in C if c["a"] <= f0 < c["b"]], *studio.dims(r.get("format") or "9:16", 240), self.reg(), f0, str(f)).result()
        return f

    def un_calque_libre(self, c):
        """calque d'un modele, sans le borner a la duree du montage actuel"""
        d = self.duree; self.duree = lambda: 10 ** 6
        try: return self.un_calque(dict(c, id=None))
        finally: self.duree = d

    def _attendre_analyse(self, W):
        while any(x["analyse"] < 1 for x in W):
            self.dire(.05 + .3 * sum(x["analyse"] for x in W) / len(W), "Je finis de regarder tes vidéos")
            if getattr(self, "_occupe", False): time.sleep(.3)
            else: self._analyser()

    def modele_appliquer(self, d):
        r = next((r for r in self._recettes() if r["id"] == d.get("id")), None); Q = d.get("quoi") or {}; quoi = {k: bool(Q.get(k, True)) for k in ("coupes", "habillage", "calques", "sons")}
        if not r: raise Erreur("Modèle inconnu.")
        W = [x for x in self.p["rushs"] if x["type"] == "video"]
        if not W: raise Erreur("Ajoute d'abord une vidéo.")
        if quoi["coupes"]:
            self._attendre_analyse(W)
        self.dire(.8, "J'applique le modèle"); P = r["plans"]; tot = sum(p["n"] for p in P)
        with self.v:
            m = self.p["musique"]; actuel = copy.deepcopy([q for q in self.p["plans"] if not q.get("queue")]); g_ = None
            if quoi["coupes"]:
                if not m: g_ = self.guide(W, tot if d.get("duree", "modele") == "modele" else 0)          # le son une seule fois, et jamais plus long que la video
                D = max(10, self.duree() if m else g_["duree"])
                C = [0]; i = 0
                while C[-1] < D: C.append(C[-1] + P[i % len(P)]["n"]); i += 1
                C[-1] = D
                if len(C) > 2 and D - C[-2] < 4: C.pop(-2)
                if m:                                      # les coupes tombent sur les demi-temps du morceau
                    g = m["temps"] * FPS / 2; o = m["debut"] * FPS; z = [0]
                    for c in C[1:-1]: z.append(int(round(round((c - o) / g) * g + o)))
                    C = [0] + sorted({c for c in z if 4 < c < D - 4}) + [D]
                L = self._choisir(W, [(C[i], C[i + 1], P[i % len(P)].get("vitesse", 1.) if quoi["habillage"] else 1.) for i in range(len(C) - 1)], bool(m), g_)
                if g_: self.poser_guide(g_)
            else: L = [q for q in actuel if q["genre"] != "fin"]
            for i, q in enumerate(L):
                if quoi["coupes"]: q.setdefault("volume", 0.)
                if quoi["habillage"]:
                    p = P[i % len(P)]; q.update({k: copy.deepcopy(p[k]) for k in HABIT if k in p}); q["cadre"]["z"] = p.get("z", 1.)
                    if not quoi["coupes"]:
                        q["vitesse"], q["rampe"] = actuel[i].get("vitesse", 1.), actuel[i].get("rampe")
                    elif q.get("cale"): q["vitesse"], q["rampe"] = 1., None
            if quoi["coupes"]: self.varier(L)
            self.p["plans"] = self.valider_plans(L); D = self.duree()
            if r.get("format") in ("9:16", "16:9", "1:1", "4:5") and d.get("format"): self.p["format"] = r["format"]
            def place(x, n): return x if x < tot * .75 or tot * .95 <= D <= tot * 1.05 else max(0, D - (tot - x)) if D < tot else D - (tot - x)                 # la fin du modele reste a la fin
            if quoi["calques"]:
                self.p["calques"] = [c for c in self.p["calques"] if not c.get("modele")]; K = {}
                for c in r.get("calques") or []:
                    a = int(place(c["a"], 0)); n = c["b"] - c["a"]
                    if a < D - 5:
                        c = dict(copy.deepcopy(c), id=None, a=a, b=min(D, a + n), modele=True)
                        if c.get("groupe"): c["groupe"] = K.setdefault(c["groupe"], uuid.uuid4().hex[:6])
                        c = self.un_calque(c)
                        if c: self.p["calques"].append(c)
            if quoi["sons"]:
                self.p["sons"] = [s for s in self.p["sons"] if not s.get("modele")]
                for s in r.get("sons") or []:
                    if place(s["a"], 0) < D - 2:
                        s = self.un_son(dict(s, id=None, a=int(place(s["a"], 0)), modele=True))
                        if s: self.p["sons"].append(s)
            self.garder()
        self.dire(1., "Modèle « %s » appliqué" % r["nom"])

    def _choisir(self, W, M, musique, guide=None):
        """pour chaque trou, le meilleur moment pas encore pris ; avec un guide, l'image suit le son et les autres videos passent par-dessus, chaque passage une seule fois"""
        R, pris, der, rng = [], {x["id"]: [] for x in W}, None, np.random.default_rng(self.p["reglages"].get("variante", 1)); C = []
        for x in W:
            S = np.array(x["S"], float); F = x["F"]; net = np.argsort(np.argsort(S[:, 0])) / max(1, len(S) - 1); mv = np.clip(S[:, 2] / 25, 0, 1); lum = np.clip((S[:, 1] - 12) / 40, 0, 1)
            for k in range(len(S)): C.append((x, k / F, .8 * net[k] + 1.1 * min(1., S[k, 5] * 4) + .5 * mv[k] + .6 * lum[k], S[k, 3], S[k, 4]))
        for i, (a, b, v) in enumerate(M):
            n = (b - a) / FPS * v; mieux = None
            if guide:
                X = next(x for x in W if x["id"] == guide["rush"])
                if i and i % 5 in (2, 4):
                    for x, t, s, cx, cy in C:
                        if x is X or t + n > x["duree"] - .08 or any(t < q[1] and t + n > q[0] for q in pris[x["id"]]): continue
                        s -= .5 * sum(t + .05 < c < t + n - .05 for c in x["coupes"]) + (.45 if der == x["id"] else 0) - rng.random() * .12
                        if mieux is None or s > mieux[0]: mieux = (s, x, t, cx, cy)
                cale = mieux is None
                if cale: t = guide["suit"](a); v = 1.; k = min(len(X["S"]) - 1, int(t * X["F"])); mieux = (0, X, t, X["S"][k][3], X["S"][k][4])
                _, x, t, cx, cy = mieux; pris[x["id"]].append((t, t + n)); der = x["id"]
                R.append(dict(id=uuid.uuid4().hex[:8], a=a, b=b, genre="plan", rush=x["id"], t=t, playback=cale, cale=cale, vitesse=v, volume=0., entree="sec", style="naturel", force=0., pousse=0, pulses=False, cadre=dict(cx=float(cx), cy=float(cy), z=1.)))
                continue
            for x, t, s, cx, cy in C:
                t = min(t, x["duree"] - n - .04)
                if t < 0: t = 0; s -= 2
                cou = [c for c in x["coupes"] if t + .05 < c < t + n - .05]; s -= .5 * len(cou)
                rec = sum(max(0, min(t + n, q[1]) - max(t, q[0])) for q in pris[x["id"]]) / n; s -= 9 * rec + (.45 if len(W) > 1 and der == x["id"] else 0); s += rng.random() * .12
                if mieux is None or s > mieux[0]: mieux = (s, x, t, cx, cy)
            _, x, t, cx, cy = mieux; sync = musique and x["calage"] is not None and 0 <= a / FPS - x["calage"] <= x["duree"] - (b - a) / FPS and (len(W) == 1 or i % 5 not in (2, 4)) and abs(v - 1) < .01
            if sync and len(W) > 1: u = a / FPS - x["calage"]; sync = not any(min(u + n, q[1]) - max(u, q[0]) > .3 * n for q in pris[x["id"]])
            if sync: t = a / FPS - x["calage"]; k = min(len(x["S"]) - 1, int(t * x["F"])); cx, cy = x["S"][k][3], x["S"][k][4]
            pris[x["id"]].append((t, t + n)); der = x["id"]
            R.append(dict(id=uuid.uuid4().hex[:8], a=a, b=b, genre="plan", rush=x["id"], t=t, playback=bool(sync), vitesse=v, entree="sec", style="naturel", force=0., pousse=0, pulses=False, cadre=dict(cx=float(cx), cy=float(cy), z=1.)))
        return self.recaler(R, guide) if guide else R

    def varier(self, L):
        """deux plans qui se suivent dans la meme prise : on serre le cadre un plan sur deux, sinon la coupe ne se voit pas"""
        for u, q in zip(L, L[1:]):
            if q["rush"] and u["rush"] == q["rush"] and abs(u["t"] + (u["b"] - u["a"]) / FPS * u.get("vitesse", 1.) - q["t"]) < .06 and abs(u["cadre"]["z"] - q["cadre"]["z"]) < .1: q["cadre"]["z"] = 1.24 if u["cadre"]["z"] < 1.12 else 1.
        for q in L:
            z = (q.get("cles") or {}).get("z")
            if z and q["cadre"]["z"] > 1.01: q["cles"]["z"] = [[k[0], k[1] * q["cadre"]["z"]] + list(k[2:]) for k in z]

    # ------------------------------------------------------------ le son a part de l'image
    def sons_video(self): return [s for s in self.p["sons"] if s.get("rush") and (self.rush(s["rush"]) or {}).get("type") == "video"]

    def onde_rush(self, r):
        """petite forme d'onde d'une video, 20 points par seconde au plus, pour dessiner son bloc de son"""
        k = getattr(self, "_ondes", None)
        if k is None: k = self._ondes = {}
        if r["id"] not in k: E = np.asarray(r["env"], float); p = max(5, len(E) // 2400 + 1); k[r["id"]] = [round(float(E[i:i + p].max()), 2) for i in range(0, len(E), p)]
        return k[r["id"]]

    def poser_fin(self, r):
        """la video se pose apres les images, son son se pose a part. Si un son depasse deja, le nouveau commence apres lui et reste cale sur son image"""
        P = [q for q in self.p["plans"] if not q.get("queue")]; a = P[-1]["b"] if P else 0; q = self.plan_brut(r, a); s0 = max([a] + [s["a"] + s["duree"] for s in self.sons_video()]); self.p["plans"] = P + [q]
        if r["audio"] and s0 < q["b"] - 2: self.p["sons"].append(self.un_son(dict(rush=r["id"], t=(s0 - a) / FPS, a=s0, duree=q["b"] - s0, volume=1.)))

    def separer(self):
        """le son de chaque plan passe sur la piste Sons ; les bouts qui se suivent n'en font qu'un"""
        N = []; k = 0
        for q in self.p["plans"]:
            r = self.rush(q["rush"]) if q["rush"] else None
            if not r or not r["audio"] or q.get("volume", 0) < .005 or q.get("rampe") or q.get("inverse") or q.get("fige"): continue
            v, u = q.get("vitesse", 1.), N[-1] if N else None; n = q["b"] - q["a"]; k += 1
            if u and u["rush"] == r["id"] and u["a"] + u["duree"] == q["a"] and abs(u["t"] + u["duree"] / FPS * u["vitesse"] - q["t"]) < .03 and u["vitesse"] == v and abs(u["volume"] - q["volume"]) < .01 and u["voix"] == q.get("voix"): u["duree"] += n
            else: N.append(dict(rush=r["id"], t=q["t"], a=q["a"], duree=n, vitesse=v, volume=q["volume"], voix=q.get("voix"), fondu_e=q.get("fondu_e", 0.), fondu_s=q.get("fondu_s", 0.)))
            q["volume"] = 0.
        self.p["sons"] += [s for s in map(self.un_son, N) if s]; return k

    def separer_tout(self):
        with self.v:
            if not self.separer(): raise Erreur("Il n'y a pas de son à séparer : il est déjà à part.")
            self.garder(); return self.etat()

    def tempo(self):
        """le rythme du morceau, ou celui trouve dans le son des videos tant que ce son n'a pas bouge"""
        if self.p["musique"]: return self.p["musique"]
        t = self.p.get("rythme"); S = self.sons_video()
        return t if t and S and t["pour"] == [S[0]["rush"], S[0]["a"], S[0]["t"]] else None

    def guide(self, W, court=0):
        """sans morceau : un seul son continu mene le montage, celui de la video la plus longue. Les coupes que l'utilisateur a faites dans ce son sont gardees"""
        x = max([r for r in W if r["audio"]] or W, key=lambda r: r["duree"]); S = sorted((s for s in self.sons_video() if s["volume"] > .005), key=lambda s: s["a"]); ok = bool(S) and all(s["rush"] == x["id"] and not s.get("court") and abs(s.get("vitesse", 1.) - 1) < .01 for s in S)
        if ok:
            I = sorted((s["t"], s["t"] + s["duree"] / FPS) for s in S); ok = all(I[i + 1][0] > I[i][1] - .05 for i in range(len(I) - 1)) and all(S[i + 1]["a"] >= S[i]["a"] + S[i]["duree"] for i in range(len(S) - 1))
        if not ok: S = [dict(rush=x["id"], t=0., a=0, duree=max(2, int(x["duree"] * FPS)), volume=1.)]
        D = max(s["a"] + s["duree"] for s in S)
        if court and court < D: S = [dict(s, duree=min(s["duree"], court - s["a"]), court=True, **(dict(fondu_s=.25) if s["a"] + s["duree"] >= court else {})) for s in S if s["a"] < court - 3]; D = court
        def suit(f):
            s = next((s for s in reversed(S) if s["a"] <= f + .01), S[0]); return min(max(0., s["t"] + (f - s["a"]) / FPS), max(0., x["duree"] - .08))
        return dict(rush=x["id"], sons=S if x["audio"] else [], bords=[s["a"] for s in S[1:]], duree=D, suit=suit)

    def poser_guide(self, g, m=None):
        """remplace le son des videos par le son du guide, une seule fois. Les voix et les effets sonores restent"""
        self.p["plans"] = []; V = {s["id"] for s in self.sons_video()}; self.p["plans"] = [dict(a=0, b=g["duree"])]; N = [s for s in map(self.un_son, g["sons"]) if s]
        self.p["sons"] = [s for s in self.p["sons"] if s["id"] not in V] + N
        self.p["rythme"] = dict(temps=m["temps"], debut=m["debut"], bpm=m["bpm"], pour=[N[0]["rush"], N[0]["a"], N[0]["t"]]) if m and N else None

    def rythme_de(self, g):
        """tempo du son qui mene ; regulier si la video est muette ou trop courte"""
        import wave
        D = g["duree"] / FPS; plat = dict(bpm=120., temps=.5, debut=0., duree=D, energie=[.5] * max(1, int(np.ceil(D / 4))))
        if not g["sons"]: return plat
        k = hashlib.sha1(json.dumps([[s["rush"], s["a"], s["t"], s["duree"]] for s in g["sons"]]).encode()).hexdigest()[:14]; f = self.cache / ("r-%s.json" % k)
        if not f.exists():
            y = np.zeros(int(D * 44100) + 1, "<i2"); x = self.pcm(self.rush(g["rush"])); w = self.cache / ("r-%s.wav" % k)
            for s in g["sons"]: a = int(s["a"] / FPS * 44100); j = int(s["t"] * 44100); z = np.asarray(x[j:j + int(s["duree"] / FPS * 44100)], np.int32).mean(1)[:len(y) - a]; y[a:a + len(z)] = z
            with wave.open(str(w), "wb") as h: h.setnchannels(1); h.setsampwidth(2); h.setframerate(44100); h.writeframes(y.tobytes())
            try: m = rythme.analyser(str(w)); m.pop("bandes")
            except (SystemExit, Exception) as e: print("rythme :", e); m = plat
            finally: w.unlink(missing_ok=True)
            f.write_text(json.dumps(m))
        return dict(json.loads(f.read_text()), duree=D)

    def recaler(self, L, g):
        """la ou l'utilisateur a coupe le son, l'image change au meme moment : les levres restent calees"""
        R = []
        for q in L:
            if q.get("rush") != g["rush"] or not q.get("playback"): R.append(q); continue
            B = [q["a"]] + [b for b in g["bords"] if q["a"] + 3 < b < q["b"] - 3] + [q["b"]]
            for i in range(len(B) - 1): R.append(dict(q, a=B[i], b=B[i + 1], t=g["suit"](B[i])) if not i else dict(copy.deepcopy(q), id=uuid.uuid4().hex[:8], a=B[i], b=B[i + 1], t=g["suit"](B[i]), entree="sec", cles=None))
        return R

    def copier_rythme(self, L):
        L = [c for c in L if c.suffix.lower() in rushs.VID]
        if not L: raise Erreur("Il me faut une vidéo.")
        c = L[0]; x = rushs.infos(str(c)); self.dire(.15, "Je repère les coupes")
        if not x: raise Erreur("Vidéo illisible.")
        C, F, n = self.pool.submit(studio.tache_coupes, str(c), x["duree"], x["hdr"]).result()
        if len(C) < 2: raise Erreur("Je n'ai trouvé aucune coupe dans ce clip.")
        B = C[1:] + [n]; P = [dict(n=b - a, entree="flash" if f else "sec") for a, b, f in zip(C, B, F) if b > a]
        self.tache["modele"] = self._ecrire_recette(dict(nom="Rythme de " + c.stem[:40], famille="Rythmes copiés", description="%d coupes, un plan toutes les %.1f s" % (len(P), n / FPS / len(P)), plans=P, calques=[], sons=[]))
        d = self.dossier / "medias"
        if c.parent == d: c.unlink(missing_ok=True)       # le clip de reference n'est pas garde
        self.dire(1., "%d coupes repérées" % (len(P) - 1))

    # ------------------------------------------------------------ suivi et cadrage
    def suivre(self, d):
        with self.v:
            c = next((c for c in self.p["calques"] if c["id"] == d.get("calque")), None)
            if not c: raise Erreur("Choisis d'abord un calque.")
            f = int(borne(d.get("f"), 0, 1e7, c["a"])); q = next((q for q in self.p["plans"] if q["a"] <= f < q["b"] and q["rush"]), None)
            if not q: raise Erreur("Place la tête de lecture sur une vidéo.")
            s = self.interne(q, False); W, H = studio.dims(self.p["format"], 360); reg = self.reg()
        self.dire(.2, "Je suis le point"); T, perdu = self.pool.submit(studio.tache_suivi, s, W, H, reg, f - q["a"], borne(d.get("x"), 0, 1, .5), borne(d.get("y"), 0, 1, .5), borne(d.get("rayon"), .03, .2, .08)).result()
        if len(T) < 4: raise Erreur("Je n'arrive pas à suivre ce point. Vise un détail net et contrasté, comme une montre, un logo ou un œil.")
        with self.v:
            c = next((x for x in self.p["calques"] if x["id"] == c["id"]), None)
            if not c: return
            c["trajet"] = [[k + q["a"] - c["a"]] + [round(float(v), 5) for v in r] for k, *r in T]; c["attache"] = True; self.garder()
        self.dire(1., "Point suivi pendant %.1f s%s" % (len(T) / FPS, ", puis perdu" if perdu else ""))

    def suivi_retirer(self, d):
        with self.v:
            for c in self.p["calques"]:
                if c["id"] == d.get("calque"): c.pop("trajet", None); c.pop("attache", None)
            self.garder(); return self.etat()

    def cadrage_auto(self, d):
        with self.v:
            q = next((q for q in self.p["plans"] if q["id"] == d.get("plan")), None); r = self.rush(q["rush"]) if q and q["rush"] else None
            if not r: raise Erreur("Choisis un plan.")
            if r["analyse"] < 1: raise Erreur("Attends que la vidéo soit analysée, puis recommence.")
            n = q["b"] - q["a"]; T = studio.temps_source(q["t"], n, q.get("vitesse", 1.), q.get("rampe"))[::-1 if q.get("inverse") else 1]; S = np.array(r["S"], float); t = np.arange(len(S)) / r["F"]; K = {}
            for p, j in (("cx", 3), ("cy", 4)):
                y = S[:, j]; y = np.array([np.median(y[max(0, i - 2):i + 3]) for i in range(len(y))]); k = max(3, int(r["F"] * 1.2)) | 1; y = np.convolve(np.pad(y, k // 2, "edge"), np.hanning(k + 2)[1:-1] / np.hanning(k + 2)[1:-1].sum(), "valid")
                I = sorted(set(list(range(0, n, 15)) + [n - 1])); K[p] = [[i, round(float(np.interp(T[i], t, y)), 4)] for i in I]
            q["cles"] = dict(q.get("cles") or {}, **K); self.garder(); return self.etat()

    # ------------------------------------------------------------ silences
    def silences(self, d):
        with self.v:
            if self.p["musique"]: raise Erreur("Retire d'abord le morceau : les silences s'enlèvent sur le son de tes vidéos.")
            seuil, garde = borne(d.get("seuil"), 0, 1, .25), borne(d.get("garde"), 0, 1, .15); L, enleve = [], 0.
            if self.sons_video() and not any(q.get("volume", 0) > .005 for q in self.p["plans"]): return self._silences_pistes(d, seuil, garde)
            for q in self.p["plans"]:
                r = self.rush(q["rush"]) if q["rush"] else None
                if not r or not r.get("env") or d.get("plan") and q["id"] != d["plan"] or q.get("rampe") or q.get("inverse") or q.get("fige"): L.append(q); continue
                v = q.get("vitesse", 1.); a, b = q["t"], q["t"] + (q["b"] - q["a"]) / FPS * v; E = np.asarray(r["env"], float); e = E[int(a * 100):int(b * 100)]
                if len(e) < 20: L.append(q); continue
                e = np.array([e[max(0, i - 4):i + 5].max() for i in range(len(e))]); lim = np.percentile(E, 95) * (.03 + .45 * seuil); fort = e > lim; g = int(garde * 100); I = np.flatnonzero(fort)
                if not len(I): L.append(q); continue
                Z = [[max(0, I[0] - g), I[0] + g]]
                for i in I[1:]:
                    if i - g <= Z[-1][1] + 12: Z[-1][1] = i + g
                    else: Z.append([i - g, i + g])
                base = q["a"]
                for k, (i, j) in enumerate(Z):
                    j = min(j, len(e)); m = int((j - i) / 100 * FPS / v)
                    if m >= 3: L.append(dict(copy.deepcopy(q), id=q["id"] if k == 0 else uuid.uuid4().hex[:8], a=base + k, b=base + k + m, t=a + i / 100., entree=q["entree"] if k == 0 else "sec", sortie=q["sortie"] if k == len(Z) - 1 else None)); enleve -= m / FPS
                enleve += (q["b"] - q["a"]) / FPS
            A = 0
            for q in L: n = q["b"] - q["a"]; q["a"], q["b"] = A, A + n; A += n
            self.p["plans"] = self.valider_plans(L); self.garder(); return dict(self.etat(), enleves=round(max(0., enleve), 1))

    def _silences_pistes(self, d, seuil, garde):
        """son a part : on ecoute la piste Sons, puis on retire le meme instant de l'image et du son, qui restent cales"""
        S = self.sons_video(); P = [q for q in self.p["plans"] if not q.get("queue")]; D = self.duree(); E = np.zeros(D * 4)
        if any(not self.rush(s["rush"]).get("env") for s in S): raise Erreur("Attends la fin de l'analyse de ta vidéo, puis recommence.")
        for s in S:
            e = np.asarray(self.rush(s["rush"])["env"], float); a, n = s["a"] * 4, min(s["duree"] * 4, len(E) - s["a"] * 4); i = ((s["t"] + np.arange(n) / 100 * s["vitesse"]) * 100).astype(int); E[a:a + n] = np.maximum(E[a:a + n], np.where(i < len(e), e[np.clip(i, 0, len(e) - 1)], 0) * s["volume"])
        q = next((q for q in P if q["id"] == d.get("plan")), None); A, B = (q["a"], q["b"]) if q else (0, D)
        if not E.max(): return dict(self.etat(), enleves=0)
        F = np.array([E[max(0, k * 4 - 4):k * 4 + 8].max() for k in range(D)]); g = int(round(garde * FPS)); fort = np.flatnonzero(F > np.percentile(E[E > 0], 95) * (.03 + .45 * seuil)); garder = np.zeros(D, bool); garder[:A] = garder[B:] = True
        for k in fort: garder[max(0, k - g):k + g + 1] = True
        def lisser(v, n):                                 # un trou trop court ne vaut pas une coupe
            k = 0
            while k < D:
                j = k
                while j < D and garder[j] == garder[k]: j += 1
                if garder[k] == v and j - k < n: garder[k:j] = not v
                k = j
        lisser(False, 6); garder[:A] = garder[B:] = True
        if not garder.any() or garder.all(): return dict(self.etat(), enleves=0)
        pos = np.concatenate([[0], np.cumsum(garder)]); bords = [0] + [k for k in range(1, D) if garder[k] != garder[k - 1]] + [D]; G = [(x, y) for x, y in zip(bords, bords[1:]) if garder[x]]; neuf = lambda: uuid.uuid4().hex[:8]; L, N = [], []
        for q in P:
            simple = not (q.get("rampe") or q.get("inverse") or q.get("fige")); vu = False
            for x, y in G:
                x, y = max(x, q["a"]), min(y, q["b"])
                if y - x < 2: continue
                L.append(dict(copy.deepcopy(q), id=neuf() if vu else q["id"], a=int(pos[x]), b=int(pos[x]) + y - x, t=q["t"] + (x - q["a"]) / FPS * q.get("vitesse", 1.) if simple else q["t"], entree="sec" if vu else q["entree"])); vu = True
        for s in self.p["sons"]:
            if s not in S: N.append(dict(s, a=int(pos[min(D, s["a"])]))); continue
            vu = False
            for x, y in G:
                x, y = max(x, s["a"]), min(y, s["a"] + s["duree"])
                if y - x < 2: continue
                N.append(dict(s, id=neuf() if vu else s["id"], a=int(pos[x]), duree=y - x, t=s["t"] + (x - s["a"]) / FPS * s["vitesse"], fondu_e=0. if vu else s["fondu_e"])); vu = True
        for c in self.p["calques"]:
            n = c["b"] - c["a"]; c["a"] = int(pos[min(D, c["a"])]); c["b"] = c["a"] + n
        self.p["plans"] = L; self.p["sons"] = [s for s in map(self.un_son, N) if s]; self.p["plans"] = self.valider_plans(L); T = self.duree()
        for c in self.p["calques"]: c["b"] = min(max(c["b"], c["a"] + 4), max(T, 5)); c["a"] = min(c["a"], c["b"] - 4)
        self.garder(); return dict(self.etat(), enleves=round((D - T) / FPS, 1))

    # ------------------------------------------------------------ micro
    def micro_possible(self): return sys.platform == "darwin" or bool(os.environ.get("GRYZZZ_MICRO_ESSAI"))

    def micro_debut(self):
        if not self.micro_possible(): raise Erreur("Le micro ne marche que sur Mac.")
        self.micro_annuler(); d = self.dossier / "medias"; d.mkdir(parents=True, exist_ok=True); n = 1 + sum(1 for r in self.p["rushs"] if r["nom"].startswith("Ma voix")); f = d / ("Ma voix %d.wav" % n)
        while f.exists(): n += 1; f = d / ("Ma voix %d.wav" % n)
        src = ["-f", "avfoundation", "-i", ":default"] if sys.platform == "darwin" else ["-re", "-f", "lavfi", "-i", "sine=f=300"]
        p = subprocess.Popen([rythme.FF, "-v", "error", "-y"] + src + ["-ac", "1", "-ar", "48000", "-flush_packets", "1", str(f)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE); self.micro = (p, f); t = time.time()
        while time.time() - t < 25:                       # la premiere fois, macOS demande l'autorisation
            if p.poll() is not None: break
            if f.exists() and f.stat().st_size > 2000: return {}
            time.sleep(.03)
        self.micro_annuler(); raise Erreur("Je n'entends pas le micro. Ouvre Réglages Système > Confidentialité et sécurité > Micro, puis autorise Gryzzz Production.")

    def micro_annuler(self):
        m, self.micro = getattr(self, "micro", None), None
        if m:
            try: m[0].kill(); m[0].wait(3)
            except Exception: pass
            m[1].unlink(missing_ok=True)
        return {}

    def micro_fin(self, a):
        m, self.micro = getattr(self, "micro", None), None
        if not m: raise Erreur("Le micro n'était pas lancé.")
        p, f = m
        try: p.stdin.write(b"q"); p.stdin.flush(); p.wait(6)
        except Exception: p.kill(); p.wait(3)
        self.dire(.4, "Je range ta voix"); x = subprocess.run([rythme.FF, "-v", "error", "-i", str(f), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], stdout=subprocess.PIPE).stdout; y = np.abs(np.frombuffer(x, np.float32)) if len(x) > 3 else np.zeros(1)
        if len(y) < 3200 or y.max() < .002: f.unlink(missing_ok=True); raise Erreur("Je n'ai rien entendu. Vérifie que le micro est autorisé dans Réglages Système > Confidentialité et sécurité > Micro.")
        t = f.with_name(f.stem + "-net.wav")
        if subprocess.run([rythme.FF, "-v", "error", "-y", "-i", str(f), "-af", "highpass=f=75,loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "44100", str(t)]).returncode == 0: os.replace(t, f)
        self.importer([str(f)], "son")
        with self.v:
            r = self.p["rushs"][-1]
            if r["type"] == "son": s = self.un_son(dict(rush=r["id"], a=a, volume=1.)); self.p["sons"].append(s); self.garder()
        self.dire(1., "%s est posée" % f.stem)

    # ------------------------------------------------------------ titres composes, spectre
    def composition(self, d):
        c = next((c for c in compositions() if c["id"] == d.get("id")), None)
        if not c: raise Erreur("Titre inconnu.")
        T = d.get("textes") if isinstance(d.get("textes"), list) else c.get("textes") or []; g = uuid.uuid4().hex[:6]; R = []
        try: from moteur.compositions import placer; C = placer(c, T, *studio.dims(self.p["format"], 360))
        except Exception as e: print("placement du titre :", e); C = [dict(q, texte=str(T[q["texte_index"]])) if q.get("texte_index") is not None and q["texte_index"] < len(T) else q for q in c["calques"]]
        with self.v:
            D = self.duree(); a = int(borne(d.get("a"), 0, max(0, D - 5), 0))
            for q in C:
                q = dict((studio.T2.PRESETS.get(q.get("preset")) or {}) if q["genre"] == "texte" else {}, **q); q.pop("nom", None) if q["genre"] == "texte" else None
                if a + q["a"] >= D - 4: continue
                q = self.un_calque(dict(q, id=None, a=a + q["a"], b=min(D, a + q["b"]), groupe=g))
                if q: R.append(dict(q, boite=self.boite(q)))
        return R

    def niveaux(self, n):
        """force de chaque bande de frequences du montage, a chaque image"""
        k = "niv-%s-%d" % (self.cle_son(), n); f = self.cache / (k + ".npy")
        if not f.exists():
            import wave
            with wave.open(str(self.mixer())) as w: y = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).mean(1).astype(np.float32) / 32768.
            N = 4096; D = max(1, self.duree()); y = np.pad(y, (N // 2, N)); h = np.hanning(N).astype(np.float32); fr = np.fft.rfftfreq(N, 1 / 44100.); b = np.geomspace(38, 13500, n + 1); I = [np.flatnonzero((fr >= b[i]) & (fr < b[i + 1])) for i in range(n)]; I = [i if len(i) else np.array([int(np.argmin(abs(fr - b[j])))]) for j, i in enumerate(I)]
            Z = np.zeros((D, n), np.float32)
            for t in range(D): s = np.abs(np.fft.rfft(y[t * 1764:t * 1764 + N] * h)); Z[t] = [s[i].max() for i in I]
            Z = np.log1p(Z * np.linspace(1, 7, n)); Z = np.clip((Z - np.percentile(Z, 12, 0)) / np.maximum(np.percentile(Z, 98.5, 0) - np.percentile(Z, 12, 0), .25), 0, 1) ** 1.25
            for t in range(1, D): Z[t] = np.maximum(Z[t], Z[t - 1] * .78)                      # retombe en douceur
            np.save(str(f) + ".tmp.npy", Z); os.replace(str(f) + ".tmp.npy", f)
        return np.load(f)
