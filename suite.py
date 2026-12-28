"""Version 4 : apercu direct, mon IA, bibliotheque, mise a jour, export pret a poster."""
import copy, hashlib, json, os, re, shutil, subprocess, sys, threading, uuid
from pathlib import Path
import numpy as np
from atelier import Erreur, borne
from moteur import rushs, rythme, studio, style

ICI = Path(__file__).resolve().parent
FPS = 25
VERSION = json.loads((ICI / "mac" / "version.json").read_text(encoding="utf-8"))
# zones cachees par les boutons et les textes des applis, en fraction du cadre 9:16 (x, y, largeur, hauteur). Valeurs approchees.
ZONES = dict(tiktok=[[0, 0, 1, .07], [.85, .42, .15, .36], [0, .79, 1, .21]], reels=[[0, 0, 1, .08], [.86, .52, .14, .3], [0, .82, 1, .18]], shorts=[[0, 0, 1, .07], [.85, .44, .15, .38], [0, .82, 1, .18]])
_lecture = threading.Semaphore(3)


HORS = ("maj.json", "README.md", ".gitignore", "images", "Installer.command", "LISEZ-MOI.txt", "CONTRAT.md")          # utiles sur GitHub, pas dans l'app


def empreinte_dossier(d):
    """empreinte du contenu : noms et octets de tous les fichiers, sauf le manifeste lui-meme"""
    d = Path(d); h = hashlib.sha256()
    for f in sorted((f for f in d.rglob("*") if f.is_file() and "__pycache__" not in f.parts and ".git" not in f.relative_to(d).parts), key=lambda f: f.relative_to(d).as_posix()):
        n = f.relative_to(d).as_posix()
        if n != "maj.json": h.update(n.encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def neuf(): return uuid.uuid4().hex[:8]


class Suite:
    # ------------------------------------------------------------ apercu direct
    def source(self, i, s, l):
        r = self.rush(i)
        if not r or r["type"] != "video": raise Erreur("Vidéo inconnue.")
        s = int(borne(s, 0, max(0, int(np.ceil(r["duree"])) - 1), 0)); f = self._fsource(r, s, l)
        if f.exists(): os.utime(f); return f
        e = self._lire_bloc(r, s, 8, l); e.wait(60)
        if not f.exists(): raise Erreur("Vidéo illisible à cet endroit.")
        return f

    def _fsource(self, r, s, l): return self.cache / ("x-%s-%d-%d.src" % (self.empreinte(r["chemin"], r["taille"]), s, l))

    def _lire_bloc(self, r, s, n, l):
        """lance un seul ffmpeg pour plusieurs secondes ; deux demandes du meme bloc attendent le meme"""
        with self.v:
            V = self.__dict__.setdefault("_blocs", {}); k = lambda x: (r["chemin"], x, l)
            if k(s) in V: return V[k(s)]
            fin = max(1, int(np.ceil(r["duree"]))); N = []
            for x in range(s, min(fin, s + n)):
                if x > s and (k(x) in V or self._fsource(r, x, l).exists()): break
                N.append(x)
            E = {x: threading.Event() for x in N}
            for x in N: V[k(x)] = E[x]
        def pret(x, b):
            f = self._fsource(r, x, l); t = f.with_suffix(".%s.tmp" % uuid.uuid4().hex[:4]); t.write_bytes(b); os.replace(t, f)
            if x in E: E[x].set()
        def go():
            try:
                with _lecture: studio.lire_source(r["chemin"], N[0], len(N), l, r["w"], r["h"], r["hdr"], pret)
            except Exception as x: print("apercu direct :", x)
            finally:
                with self.v:
                    for x in N: V.pop(k(x), None)
                for x in N: E[x].set()
        threading.Thread(target=go, daemon=True).start(); return E[s]

    def lut3d(self, d):
        c = d.get("plan") or d.get("calque") or {}; r = self.rush(c.get("rush")) if c.get("rush") else None; l = c.get("lut")
        from serveur import STYLES
        q = dict(style=c.get("style") if c.get("style") in STYLES else "naturel", force=borne(c.get("force"), 0, 1, 0.), couleur=self.une_couleur(c.get("couleur")), lut=str(self.base / "Luts" / l) if l in self.luts() else None, lut_force=borne(c.get("lut_force"), 0, 1, 1.))
        return studio.lut3d(q, r["noir"] if r else 60., r["blanc"] if r else 200.)

    def sprite(self, d):
        with self.v:
            c = d.get("calque") if isinstance(d.get("calque"), dict) else next((c for c in self.p["calques"] if c["id"] == d.get("id")), None); c = self.un_calque(dict(c, id="s", b=max(int(borne(c.get("b"), 0, 1e7, 0)), int(borne(c.get("a"), 0, 1e7, 0)) + 4))) if c else None
            if not c or c["genre"] in ("video", "reglage"): raise Erreur("Ce calque n'a pas d'image à part.")
            W, H = studio.dims(self.p["format"], int(borne(d.get("l"), 180, 1080, 360))); q = self.plein(c); cle = {k: v for k, v in q.items() if k not in ("id", "x", "y", "rot", "taille", "opacite", "cles", "anim_e", "anim_s", "anim_b", "trajet", "attache", "groupe", "cache", "verrou", "melange", "auto", "modele")}
            if c["genre"] != "spectre": cle["b"] -= cle["a"]; cle["a"] = 0
        f = self.cache / ("y-%s.spr" % self.empreinte(studio.VERSION, cle, W, H))
        if not f.exists(): self._une_fois(str(f), studio.tache_sprite, dict(q, a=0, b=c["b"] - c["a"]), W, H, str(f), pool=self.vite, rang=0)
        return f

    # ------------------------------------------------------------ mon IA
    def _ia(self): return self.base / "Mon IA"

    def ia_clips(self):
        L = []
        for f in sorted(self._ia().glob("*.json")) if self._ia().is_dir() else []:
            try: L.append(dict(json.loads(f.read_text(encoding="utf-8")), id=f.stem))
            except Exception as e: print("clip appris illisible", f.name, e)
        return L

    def ia(self):
        C = self.ia_clips(); return dict(clips=[dict(id=c["id"], nom=c["nom"], coupes=len(c["plans"]) - 1, plan_moyen=round(sum(p["n"] for p in c["plans"]) / 25 / len(c["plans"]), 2), duree=c["duree"], couleurs=c["palette"]) for c in C], style=style.resumer(C))

    def ia_apprendre(self, L):
        L = [c for c in L if c.suffix.lower() in rushs.VID]; d = self._ia(); d.mkdir(exist_ok=True); rates = []; ok = 0
        if not L: raise Erreur("Il me faut des vidéos.")
        for k, c in enumerate(L):
            self.dire(.03 + .94 * k / len(L), "Je regarde comment « %s » est monté" % c.stem[:40]); x = rushs.infos(str(c)); m = None
            if x and x["duree"] >= 2:
                try: m = self.pool.submit(studio.tache_mesurer, str(c), {q: x[q] for q in ("w", "h", "duree", "hdr", "audio")}).result()
                except Exception as e: print("mesure", c.name, e)
            if not m or len(m["plans"]) < 2: rates.append(c.name)
            else:
                i = hashlib.sha1(json.dumps(m["plans"]).encode()).hexdigest()[:10]; (d / (i + ".json")).write_text(json.dumps(dict(m, nom=c.stem[:60]), ensure_ascii=False), encoding="utf-8"); ok += 1
            if c.parent == self.dossier / "medias": c.unlink(missing_ok=True)       # le clip n'est pas garde, seulement ses mesures
        if rates: self.tache["erreur"] = "Pas de coupe trouvée dans : " + ", ".join(rates)
        self.dire(1., "%d clip%s appris" % (ok, "s" if ok > 1 else ""))

    def ia_retirer(self, d):
        if re.fullmatch(r"[0-9a-f]{10}", str(d.get("id"))): (self._ia() / (d["id"] + ".json")).unlink(missing_ok=True)
        return self.ia()

    def ia_monter(self, d):
        C = self.ia_clips(); W = [r for r in self.p["rushs"] if r["type"] == "video"]
        if not C: raise Erreur("Donne d'abord au moins un clip à l'IA.")
        if not W: raise Erreur("Ajoute d'abord tes vidéos.")
        self._attendre_analyse(W); F = borne(d.get("force"), 0, 1, .8); N = int(borne(d.get("propositions"), 1, 4, 3)); m = self.p["musique"]; S = style.resumer(C)
        P = [p for c in C for p in c["plans"]]; cible = np.median([p["couleur"] for p in P if not p["nb"]] or [p["couleur"] for p in P], axis=0).tolist(); reglages = {}
        for k, r in enumerate(W):                         # une fois par video : les couleurs qui la rapprochent du style
            self.dire(.35 + .3 * k / len(W), "Je cherche les couleurs"); reglages[r["id"]] = self.pool.submit(studio.tache_regler, [(r["chemin"], r["duree"] * t, r["hdr"]) for t in (.1, .3, .5, .7, .9)], cible, F).result()
        G = None if m else self.guide(W); b_ = m or self.rythme_de(G); T = b_["temps"]; demi = T * FPS / 2; o = b_["debut"] * FPS; total = self.duree() if m else G["duree"]; L = []
        for k, (nom, v) in enumerate([("La plus proche", 1.), ("Plus nerveuse", 1.35), ("Plus posée", .72), ("Surprise", 1.)][:N]):
            self.dire(.68 + .3 * k / N, "Je prépare « %s »" % nom); graine = int(np.random.default_rng().integers(1, 1e6)); X = style.suite(C, total, demi, graine, v); f = o if o > 4 else 0.; B = [0]; M = []
            if f: B.append(int(round(f))); M.append(X[0][1])
            for n, q in X:
                f += n * demi; b = int(round(f))
                if b >= total - 6: break
                if b - B[-1] >= 4: B.append(b); M.append(q)
            B.append(total); M.append(X[min(len(M), len(X) - 1)][1]); Q = self._choisir(W, [(B[i], B[i + 1], 1.) for i in range(len(M))], bool(m), G); r = np.random.default_rng(graine); der = -99
            M = [M[max(0, sum(b <= q["a"] for b in B) - 1)] for q in Q]
            for q, x in zip(Q, M):
                n = q["b"] - q["a"]; e = x["entree"] if r.random() < .35 + .65 * F else "sec"; q["volume"] = 0.
                if e == "flash":
                    if q["a"] - der < 11: e = "sec"          # jamais plus de deux flashs par seconde
                    else: der = q["a"]
                q["entree"] = dict(fondu="fondu", noir="fondu_noir").get(e, e); q["duree_entree"] = min(.6, n / FPS * .6); q["couleur"] = copy.deepcopy(reglages[q["rush"]])
                if x["nb"]: q["couleur"] = dict(q["couleur"] or {}, saturation=-100)
                if abs(x["secousse"]) > .55 and n > 8: q["effets"] = [dict(nom="secousse", force=float(np.clip(x["secousse"] * .3 * F, .1, .7)))]
                z = {}; g = float(np.clip(np.exp(abs(x["coup"]) * 1.2) - 1, 0, .35)) * F; p = float(np.clip(x["pousse"], -.12, .12)) * F
                if g > .03: z = [[0, 1 + g if x["coup"] < 0 else 1.], [min(7, n - 1), 1. if x["coup"] < 0 else 1 + g]]
                elif abs(p) > .012 and n > 10: a = min(.25, abs(p) * n / FPS + .02); z = [[0, 1. if p > 0 else 1 + a, "direct"], [n - 1, 1 + a if p > 0 else 1., "direct"]]
                if z: q["cles"] = dict(z=z)
                if q["playback"] and q["entree"] in ("glisse", "flou"): pass
            self.varier(Q)
            with self.v: Q = self.valider_plans(Q, False)
            D = Q[-1]["b"]; L.append(dict(id=neuf(), nom=nom, guide=G, rythme=b_, plans=Q, duree=round(D / FPS, 1), nb_plans=len(Q), coupes=[round(q["a"] / D, 4) for q in Q[1:]]))
        self.propositions = {x["id"]: x for x in L}; self.tache["propositions"] = [dict({k: x[k] for k in ("id", "nom", "duree", "nb_plans", "coupes")}, vignettes=["/api/ia_vignette?id=%s&n=%d" % (x["id"], i) for i in range(3)]) for x in L]; self.dire(1., "%d propositions" % len(L))

    def ia_vignette(self, i, n):
        x = getattr(self, "propositions", {}).get(i)
        if not x: raise Erreur("Proposition inconnue.")
        P = x["plans"]; q = P[int(len(P) * (.15 + .33 * int(borne(n, 0, 2, 0))))]; f = self.cache / ("v-%s-%s.jpg" % (i, int(borne(n, 0, 2, 0))))
        if not f.exists():
            W, H = studio.dims(self.p["format"], 240); f.write_bytes(self.vite.submit(studio.tache_image, self.interne(q, False), [], W, H, self.reg(), q["a"] + min(9, (q["b"] - q["a"]) // 2), rang=2).result())
        return f

    def ia_choisir(self, d):
        x = getattr(self, "propositions", {}).get(d.get("id"))
        if not x: raise Erreur("Cette proposition n'existe plus : relance l'IA.")
        with self.v:
            if x["guide"] and not self.p["musique"]: self.poser_guide(x["guide"], x["rythme"])
            self.p["sons"] = [s for s in self.p["sons"] if not s.get("modele")]       # les bruitages d'un ancien modele ne tombent plus sur les coupes
            self.p["plans"] = self.valider_plans(copy.deepcopy(x["plans"])); self.garder(); return self.etat()

    # ------------------------------------------------------------ bibliotheque
    def _biblio(self): d = self.base / "Bibliotheque"; d.mkdir(exist_ok=True); return d

    def _index(self):
        try: return json.loads((self._biblio() / "index.json").read_text(encoding="utf-8"))
        except Exception: return []

    def _index_ecrire(self, L):
        f = self._biblio() / "index.json"; t = f.with_suffix(".tmp"); t.write_text(json.dumps(L, ensure_ascii=False), encoding="utf-8"); os.replace(t, f); return self.bibliotheque()

    def bibliotheque(self): return [dict({k: x.get(k) for k in ("id", "nom", "type", "duree", "dossier")}, vignette="/api/biblio_vignette?id=" + x["id"] if x["type"] != "son" else None, ecoute="/api/biblio_son?id=" + x["id"] if x["type"] == "son" else None, onde=x.get("onde")) for x in self._index()]

    def _ranger(self, c, nom=None):
        """copie un fichier dans la bibliotheque"""
        from serveur import IMAGES, SONS
        e = c.suffix.lower(); t = "son" if e in SONS else "image" if e in IMAGES else "video" if e in rushs.VID else None
        if not t: return None
        i = neuf(); f = self._biblio() / (i + e); shutil.copyfile(c, f); x = dict(id=i, nom=nom or c.stem, type=t, fichier=f.name, dossier=None)
        if t == "video": z = rushs.infos(str(f)); x["duree"] = z["duree"] if z else 0
        if t == "son":
            y = np.abs(np.asarray(self.pcm(dict(chemin=str(f), taille=f.stat().st_size))[:, 0], np.float32)) / 32768.; k = max(1, len(y) // 120); x["duree"] = round(len(y) / 44100, 2); x["onde"] = [round(float(v), 2) for v in y[:len(y) // k * k].reshape(-1, k).max(1)[:120]]
        return x

    def biblio_importer(self, L):
        N = [x for x in (self._ranger(c) for c in L) if x]
        for c in L:
            if c.parent == self.dossier / "medias": c.unlink(missing_ok=True)
        if not N: raise Erreur("Je ne reconnais pas ces fichiers.")
        with self.v: self._index_ecrire(self._index() + N)
        self.dire(1., "%d élément%s dans ta bibliothèque" % (len(N), "s" if len(N) > 1 else ""))

    def biblio_garder(self, d):
        with self.v:
            nom = str(d.get("nom") or "").strip()[:60]; x = None
            if d.get("rush"):
                r = self.rush(d["rush"]); x = self._ranger(Path(r["chemin"]), nom or Path(r["nom"]).stem) if r else None
            elif d.get("calques"):
                C = [c for c in self.p["calques"] if c["id"] in d["calques"]]
                if any(c.get("rush") for c in C): raise Erreur("Un titre avec une vidéo ou une image dedans ne peut pas être gardé. Garde plutôt l'image seule.")
                if C: a = min(c["a"] for c in C); x = dict(id=neuf(), nom=nom or "Mon titre", type="titre", dossier=None, duree=round((max(c["b"] for c in C) - a) / FPS, 2), calques=[{k: v for k, v in dict(c, a=c["a"] - a, b=c["b"] - a).items() if k not in ("id", "trajet", "attache", "groupe")} for c in copy.deepcopy(C)])
            elif d.get("plan"):
                q = next((q for q in self.p["plans"] if q["id"] == d["plan"]), None)
                if q: x = dict(id=neuf(), nom=nom or "Mon look", type="look", dossier=None, couleur=copy.deepcopy(q.get("couleur")), style=q["style"], force=q["force"])
            if not x: raise Erreur("Rien à garder ici.")
            return self._index_ecrire(self._index() + [x])

    def _element(self, i):
        x = next((x for x in self._index() if x["id"] == i), None)
        if not x: raise Erreur("Cet élément n'est plus dans ta bibliothèque.")
        return x

    def biblio_poser(self, d):
        x = self._element(d.get("id")); a = int(borne(d.get("a"), 0, 1e7, 0))
        if x["type"] == "look":
            with self.v:
                q = next((q for q in self.p["plans"] if q["id"] == d.get("plan")), None)
                if q: q.update(couleur=copy.deepcopy(x["couleur"]), style=x["style"], force=x["force"]); self.garder()
            return dict(couleur=x["couleur"], style=x["style"], force=x["force"])
        if x["type"] == "titre":
            with self.v:
                D = self.duree(); g = uuid.uuid4().hex[:6]
                if not D: raise Erreur("Pose d'abord une vidéo.")
                C = [c for c in (self.un_calque(dict(copy.deepcopy(c), id=None, a=min(a, D - 5) + c["a"], b=min(D, a + c["b"]), **(dict(groupe=g) if len(x["calques"]) > 1 else {}))) for c in x["calques"] if min(a, D - 5) + c["a"] < D - 3) if c]; self.p["calques"] += C; self.garder(); return dict(calques=[dict(c, boite=self.boite(c)) for c in C])
        f = self._biblio() / x["fichier"]; r = next((r for r in self.p["rushs"] if r["chemin"] == str(f)), None)
        if not r:
            if self.tache["genre"]: raise Erreur("Attends la fin de la tâche en cours.")
            self.importer([str(f)], "son" if x["type"] == "son" else "seul"); r = next((r for r in self.p["rushs"] if r["chemin"] == str(f)), None)
            if not r: raise Erreur("Fichier illisible.")
            r["nom"] = x["nom"]
        with self.v:
            if x["type"] == "son":
                s = self.un_son(dict(rush=r["id"], a=a, volume=1.)) if self.duree() else None
                if s: self.p["sons"].append(s)
            self.garder()
        return dict(rush=r["id"], type=r["type"])

    def biblio_modifier(self, d):
        with self.v:
            L = self._index()
            for x in L:
                if x["id"] == d.get("id"):
                    if "nom" in d: x["nom"] = str(d["nom"]).strip()[:60] or x["nom"]
                    if "dossier" in d: x["dossier"] = str(d["dossier"]).strip()[:40] or None if d["dossier"] else None
            return self._index_ecrire(L)

    def biblio_retirer(self, d):
        with self.v:
            L = self._index(); x = next((x for x in L if x["id"] == d.get("id")), None)
            if x and x.get("fichier") and not self._utilise(self._biblio() / x["fichier"]): (self._biblio() / x["fichier"]).unlink(missing_ok=True)
            return self._index_ecrire([y for y in L if y is not x])

    def _utilise(self, f):
        """un projet s'en sert encore ? alors on garde le fichier"""
        n = f.name.encode()
        return any(n in g.read_bytes() for g in (self.base / "Projets").glob("*/*.json")) or any(r["chemin"] == str(f) for r in self.p["rushs"])

    def biblio_vignette(self, i):
        x = self._element(i); f = self.cache / ("b-%s-%s.jpg" % (i, self.empreinte(x)))
        if f.exists(): return f
        if x["type"] in ("image", "video"): subprocess.run([rythme.FF, "-v", "quiet", "-y"] + (["-ss", "%.2f" % (x.get("duree", 0) * .3)] if x["type"] == "video" else []) + ["-i", str(self._biblio() / x["fichier"]), "-frames:v", "1", "-vf", "scale=240:-2", str(f)])
        elif x["type"] == "look":
            W = [r for r in self.p["rushs"] if r["type"] == "video"][:1]; self._une_fois(str(f), studio.tache_look, dict(x), [(r["chemin"], r["duree"] * .35, r["hdr"], .5, .4, r["w"], r["h"]) for r in W], str(f), pool=self.vite)
        else:
            C = [c for c in map(self.un_calque_libre, x["calques"]) if c]; k = int(max(c["b"] for c in C) * .55); q = dict(id="v", a=0, b=k + 2, rush=None, t=0, genre="fin"); self.vite.submit(studio.tache_apercu_modele, self.interne(self.un_plan(q), False), [self.plein(c) for c in C if c["a"] <= k < c["b"]], 240, 240, self.reg(), k, str(f)).result()
        if not f.exists(): raise Erreur("Image illisible.")
        return f

    def biblio_son(self, i): f = self._biblio() / self._element(i)["fichier"]; return self.ecoute(dict(chemin=str(f), taille=f.stat().st_size))

    # ------------------------------------------------------------ mise a jour
    def maj_possible(self): return bool(VERSION.get("manifeste")) and ICI.name == "application" and sys.platform == "darwin" or bool(os.environ.get("GRYZZZ_MAJ_ESSAI"))

    def version(self): return dict(version=VERSION["version"], nouvelle=getattr(self, "_nouvelle", None), possible=self.maj_possible())

    def maj_verifier(self):
        if self.maj_possible():
            try:
                m = json.loads(self._telecharger(os.environ.get("GRYZZZ_MAJ_ESSAI") or VERSION["manifeste"], 200000)); n = lambda v: tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])
                self._manifeste = m; self._nouvelle = dict(version=m["version"], notes=[str(x)[:200] for x in m.get("notes", [])][:12], taille=m.get("taille")) if n(m["version"]) > n(VERSION["version"]) else None
            except Exception as e: print("verification de mise a jour :", e)
        return self.version()

    def _telecharger(self, u, maxi, f=None):
        import urllib.request
        if not u.startswith("https://") and not os.environ.get("GRYZZZ_MAJ_ESSAI"): raise Erreur("Adresse de mise à jour refusée.")
        with urllib.request.urlopen(u, timeout=40) as r:
            if not f: return r.read(maxi)
            n = int(r.headers.get("Content-Length") or 0) or int((getattr(self, "_manifeste", None) or {}).get("taille") or 0); k = 0; h = hashlib.sha256()
            with open(f, "wb") as g:
                while b := r.read(1 << 20):
                    g.write(b); h.update(b); k += len(b)
                    if k > maxi: raise Erreur("Fichier de mise à jour trop gros.")
                    self.dire(.8 * k / max(n, k), "Je télécharge la mise à jour : %d Mo" % (k >> 20))
            return h.hexdigest()

    def mise_a_jour(self):
        import tempfile, zipfile
        self.maj_verifier(); m = getattr(self, "_manifeste", None)
        if not self.maj_possible() or not getattr(self, "_nouvelle", None): raise Erreur("Tu as déjà la dernière version.")
        A = ICI; T = Path(tempfile.mkdtemp(prefix="maj-", dir=str(A.parent)))
        try:
            z = T / "maj.zip"
            self._telecharger(m["zip"], 800 << 20, z)
            self.dire(.85, "Je vérifie la mise à jour")
            with zipfile.ZipFile(z) as x:
                for n in x.namelist():
                    if n.startswith("/") or ".." in Path(n).parts: raise Erreur("Fichier de mise à jour refusé.")
                x.extractall(T / "z")
            s = next((p.parent for p in (T / "z").rglob("fenetre.py")), None)
            if not s or empreinte_dossier(s) != str(m["contenu"]).lower(): raise Erreur("Le fichier reçu ne correspond pas à l'original. Je n'ai rien changé.")
            if not all((s / n).exists() for n in ("serveur.py", "atelier.py", "suite.py", "bassin.py", "interface/index.html", "moteur/studio.py", "mac/exigences.txt", "Installer.command")): raise Erreur("La mise à jour est incomplète. Je n'ai rien changé.")
            if (s / "mac" / "exigences.txt").read_bytes() != (A / "mac" / "exigences.txt").read_bytes():       # nouveaux modules : c'est l'installateur qui sait faire
                g = Path.home() / "Downloads" / ("Gryzzz Production " + str(m["version"])); g.exists() or shutil.copytree(s, g); (g / "Installer.command").chmod(0o755)
                if sys.platform == "darwin": subprocess.Popen(["/usr/bin/open", "-a", "Terminal", str(g / "Installer.command")])
                self.dire(1., "Cette version a besoin de nouveaux modules : l'installation s'ouvre dans le Terminal. Ferme l'app quand il le demande."); return
            if subprocess.run([sys.executable, "-m", "compileall", "-q", str(s)], stdout=subprocess.DEVNULL).returncode: raise Erreur("La mise à jour est abîmée. Je n'ai rien changé.")
            n = T / "neuf"; n.mkdir()
            for f in s.iterdir():
                if f.name not in HORS: shutil.move(str(f), str(n / f.name))
            v = A.parent / "application-avant"; shutil.rmtree(v, ignore_errors=True); os.rename(A, v)
            try: os.rename(n, A)
            except OSError: os.rename(v, A); raise
            (A.parent / "maj-essai").write_text("0")          # le lanceur revient en arriere si la nouvelle version ne demarre pas deux fois
            self.tache["relancer"] = True; self.dire(1., "Version %s prête : redémarre l'app" % m["version"])
        finally: shutil.rmtree(T, ignore_errors=True)

    def demarrage_reussi(self): (ICI.parent / "maj-essai").unlink(missing_ok=True) if ICI.name == "application" else None

    # ------------------------------------------------------------ pret a poster
    def poster(self, d, video, son, dossier, nom):
        """range la video, la miniature et un texte a remplir"""
        f = int(borne(d.get("miniature"), 0, max(0, self.duree() - 1), 0)); W, H = studio.dims("9:16", 1080); q = next((q for q in self.p["plans"] if q["a"] <= f < q["b"]), self.p["plans"][0]); C = self.dedans(q); t = str(d.get("titre_miniature") or "").strip()[:60]
        if t and studio.T2:
            z = self.un_calque_libre(dict(studio.T2.PRESETS["punchline"], genre="texte", texte=t, a=max(0, f - 30), b=f + 20, x=.5, y=.42, taille=1.25, animation="aucune"))
            if z: C = [c for c in C if c["genre"] not in ("texte", "titre", "neon", "chrome")] + [z]       # un seul titre sur la miniature
        (dossier / "Miniature.jpg").write_bytes(self.pool.submit(studio.tache_image, self.interne(q), C, W, H, self.reg(), f).result())
        s = self.duree() / FPS; lim = dict(tiktok=("TikTok", 600), reels=("Reels", 180), shorts=("Shorts", 180)); L = ["Description :", "", "", "Hashtags :", "", ""]
        for k in d["poster"]:
            if k in lim: L.append("[ ] %s%s" % (lim[k][0], "  ATTENTION : la vidéo dure plus de %d minutes" % (lim[k][1] // 60) if s > lim[k][1] else ""))
        (dossier / "A poster.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
