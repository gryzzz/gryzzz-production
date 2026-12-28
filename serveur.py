"""Serveur local de Gryzzz Production : projet, rendu en cache, export. Voir CONTRAT.md."""
import copy, errno, hashlib, json, os, re, subprocess, sys, tempfile, threading, time, uuid
import multiprocessing as mp
from bassin import Bassin
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
import numpy as np

ICI = Path(__file__).resolve().parent
if str(ICI) not in sys.path: sys.path.insert(0, str(ICI))
from moteur import incruste, plan as plan_auto, rushs, rythme, studio

FPS = 25
SONS = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".aif", ".aiff", ".ogg")
IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif", ".tif", ".tiff", ".bmp")
from atelier import Atelier, Erreur, VOIX, compositions, looks, rvb
from suite import Suite, ZONES
E2, T2 = studio.E2, studio.T2
FORMATS = ("9:16", "16:9", "1:1", "4:5")
X, V = studio.X, studio.V
ENTREES = ("sec", "flash", "double", "flou", "glisse") + tuple(X.DOUBLES) + tuple(E2.ENTREES if E2 else ())
SORTIES = (None, "glisse", "aspire", "tourbillon") + tuple(E2.SORTIES if E2 else ())
AUTO = dict(propre=(45, 0, 0, 0, 0), nerveux=(80, 55, 35, 35, 35), cinema=(25, 0, 15, 20, 45), sombre=(50, 15, 10, 10, 80))
CURS = ("rythme", "flashs", "flou", "zoom", "couleurs")
PLUS = dict(cles=None, inverse=False, fige=False, miroir=False, tourner=0., remplir="couper", stable=0., fondu_e=0., fondu_s=0., lut=None, lut_force=1., duree_entree=.5, reduire_bruit=False)
REG0 = dict(style="propre", rythme=45, flashs=0, flou=0, zoom=0, couleurs=0, fumigene=False, sons_auto=False, variante=1, flashs_doux=False)
STYLES = ("nuit", "rouge", "turquoise", "violet", "or", "noirblanc", "naturel")
LUMIERES = ("bleue", "orange", "fumee", "traits")
COUL = dict({k: (-100, 100) for k in ("lumiere", "contraste", "saturation", "temperature", "teinte", "ombres", "hautes")}, nettete=(0, 100), vignette=(0, 100), grain=(0, 100))
PROPS = dict(x=(-.5, 1.5), y=(-.5, 1.5), taille=(.1, 4), rot=(-720, 720), opacite=(0, 1))
NOMS = dict(gryzzz="Grizzly Gryzzz", loup="Loup", crane="Crâne en feu", bolide="Bolide", panthere="Panthère", serpent="Cobra", pitbull="Pitbull", quatre_quatre="4x4", moto="Moto", chaines="Chaînes", lion="Lion", aigle="Aigle", micro="Micro", enceinte="Caisson de basse", casque="Casque audio", trophee="Trophée", diamant="Diamant", couronne="Couronne", voiture="Voiture", billets="Billets", pieces="Pièces", flamme="Flamme", coeur="Cœur", etoile="Étoile", avion="Avion",
            chaine="Chaîne en or", montre="Montre", telephone="Téléphone", globe="Globe", cle="Clé", rose="Rose", eclair="Éclair", lune="Lune", musique="Musique")
CATEGORIES = [
    ("transitions", "Transitions", [("Flash", "entree", "flash"), ("Double flash", "entree", "double"), ("Glissade", "entree", "glisse"), ("Mise au point", "entree", "flou"),
                                    ("Coupe sèche", "entree", "sec"), ("Zoom aspiré", "sortie", "aspire"), ("Tourbillon", "sortie", "tourbillon")]),
    ("effets", "Effets", [("Rayons X", "genre", "rx"), ("Torsion", "dedans", "torsion")]),
    ("couleurs", "Couleurs", [("Nuit bleutée", "style", "nuit"), ("Rouge fumigène", "style", "rouge"), ("Turquoise", "style", "turquoise"), ("Violet", "style", "violet"),
                              ("Or", "style", "or"), ("Noir et blanc", "style", "noirblanc"), ("Naturel", "style", "naturel")]),
    ("lumieres", "Lumières", [("Reflet bleu", "lumiere", "bleue"), ("Reflet orange", "lumiere", "orange"), ("Fumée", "lumiere", "fumee"), ("Grands traits", "lumiere", "traits")]),
    ("titres", "Titres", []),
    ("formes", "Formes", []),
    ("spectre", "Spectre", []),
    ("objets", "Objets 3D", []),
    ("vfx", "VFX", []),
    ("sons", "Sons", []),
    ("textes", "Textes", [("Titre", "titre", "titre"), ("Néon", "neon", "neon"), ("Chrome 3D", "chrome", "chrome"), ("Or 3D", "chrome", "or"), ("Turquoise 3D", "chrome", "turquoise")]),
]




def objets():
    d = ICI / "moteur" / "objets"
    return [n for n in NOMS if (d / n / "31.webp").exists()]


def intros(): return [d.name for d in (ICI / "moteur" / "intros").glob("*") if studio.nb_intro(d.name) > 20]


def sons_kit():
    try: return json.loads((ICI / "moteur" / "sons" / "sons.json").read_text(encoding="utf-8"))
    except Exception: return {}


def menu():
    r = []
    for i, nom, L in CATEGORIES:
        if i == "objets": L = [("Intro " + n.capitalize(), "intro", n) for n in intros()] + [(NOMS.get(n, n.capitalize()), "objet", n) for n in sorted(objets(), key=lambda n: list(NOMS).index(n) if n in NOMS else 99)]
        if i == "vfx": L = [(v["titre"], "vfx", n) for n, v in studio.infos_vfx().items() if (studio.VFX / (n + ".mp4")).exists()]
        if i == "sons":
            r.append(dict(id=i, nom=nom, articles=[dict(id="son-" + n, nom=v["titre"], type="son", valeur=n, duree=v["duree"], appui=v["appui"], ecoute="/api/effet_son?nom=" + n) for n, v in sons_kit().items()])); continue
        if i == "transitions": L = [(v, "entree", n) for n, v in X.DOUBLES.items()] + L
        if i == "transitions" and E2: L = L + [(v[0], "entree", n) for n, v in E2.ENTREES.items()] + [(v[0] + " (sortie)", "sortie", n) for n, v in E2.SORTIES.items() if n not in E2.ENTREES]
        if i == "effets" and E2: L = L + [(v, "effet", n) for n, v in E2.EFFETS.items()]
        if i == "titres": L = [(c["nom"], "composition", c["id"]) for c in compositions()]
        if i == "spectre": L = [(n, "spectre", v) for n, v in (("Barres", "barres"), ("Miroir", "miroir"), ("Cercle", "cercle"), ("Onde", "ligne"))]
        if i == "formes": L = [(n, "forme", v) for n, v in (("Rectangle", "rect"), ("Cercle", "cercle"), ("Ligne", "ligne"), ("Flèche", "fleche"), ("Triangle", "triangle"), ("Cadre", "cadre"), ("Coup de pinceau", "trait"))]
        if i == "textes" and T2: L = [(v["nom"], "texte", n) for n, v in T2.PRESETS.items()] + L
        if not L: continue
        r.append(dict(id=i, nom=nom, articles=[dict(id="%s-%s" % (t, v), nom=n, type=t, valeur=v, vignette="/api/menu/vignette?id=%s-%s" % (t, v)) for n, t, v in L]))
    return r


def borne(x, a, b, d):
    try: x = float(x)
    except (TypeError, ValueError): return d
    return min(max(x, a), b) if x == x else d


def empreinte(*x): return hashlib.sha1(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16]


class Studio(Suite, Atelier):
    empreinte = staticmethod(lambda *x: empreinte(*x))

    def __init__(self, donnees):
        self.base = Path(donnees); (self.base / "Projets").mkdir(parents=True, exist_ok=True)
        self.cache = self.base / "Cache"; self.cache.mkdir(exist_ok=True)
        self.v = threading.RLock()
        try: ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
        except (ValueError, OSError, AttributeError): ram = 8
        self.pool = Bassin(max(2, min(6, (os.cpu_count() or 4) - 2, int(ram / 2.6))))
        self.vite = Bassin(2 if ram > 12 or (os.cpu_count() or 4) > 5 else 1)      # images et vignettes : jamais derriere un gros calcul
        self.vifs = {}                       # cle -> Future, pour ne jamais calculer deux fois
        self.tache = dict(genre=None, progres=0, texte="", erreur=None, fichier=None)
        self.bandes = None
        L = self.projets()
        if L: self.ouvrir(L[0]["id"])
        else: self.nouveau()
        threading.Thread(target=self._menage, daemon=True).start()

    # ------------------------------------------------------------ projet
    def nouveau(self):
        with self.v:
            self.id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
            self.p = dict(nom="Sans titre", format="9:16", musique=None, onde=[], rushs=[], plans=[], calques=[], sons=[], reglages=dict(REG0))
            self.bandes = None
            return self.etat()

    @property
    def dossier(self): return self.base / "Projets" / self.id

    def garder(self):
        self.dossier.mkdir(parents=True, exist_ok=True)
        t = self.dossier / "projet.tmp"
        t.write_text(json.dumps(self.p, ensure_ascii=False), encoding="utf-8"); os.replace(t, self.dossier / "projet.json")

    def projets(self):
        r = []
        for d in (self.base / "Projets").iterdir():
            f = d / "projet.json"
            try: r.append(dict(id=d.name, nom=json.loads(f.read_text(encoding="utf-8"))["nom"], modifie=f.stat().st_mtime))
            except Exception: pass
        return sorted(r, key=lambda x: -x["modifie"])

    def ouvrir(self, i):
        f = self.base / "Projets" / os.path.basename(str(i)) / "projet.json"
        if not f.exists(): raise Erreur("Ce projet n'existe plus.")
        with self.v:
            self.p = json.loads(f.read_text(encoding="utf-8")); self.p.setdefault("sons", []); self._migrer(); self.id = f.parent.name; self.bandes = None
            return self.etat()

    def _migrer(self):
        g = self.p["reglages"]
        if "style" not in g: self.p["reglages"] = dict(REG0, variante=g.get("variante", 1), sons_auto=g.get("sons_auto", False), flashs_doux=g.get("flashs") == "doux")
        for r in self.p["rushs"]: r.setdefault("type", "video"); r.setdefault("analyse", 1); r.setdefault("env", None)

    def duree(self):
        m = self.p["musique"]; return int(m["duree"] * FPS) if m else (self.p["plans"][-1]["b"] if self.p["plans"] else 0)

    def rush(self, i): return next((r for r in self.p["rushs"] if r["id"] == i), None)

    def interne(self, p, avec=True):
        """plan de l'interface -> plan du moteur"""
        r = self.rush(p["rush"]) if p["rush"] else None
        s = {k: p[k] for k in ("a", "b", "t", "genre", "entree", "sortie", "dedans", "style", "force", "lumieres", "pousse", "cadre")}
        s.update(vitesse=p.get("vitesse", 1.), rampe=p.get("rampe"), couleur=p.get("couleur"), effets=p.get("effets") or [], graine=int(empreinte(p["id"])[:4], 16) % 999, calques=[], fuite=False, chemin=None, hdr=False, noir=0, blanc=255, pulses=[])
        s.update({k: p.get(k, d) for k, d in PLUS.items() if k not in ("fondu_e", "fondu_s", "lut")}); s["lut"] = str(self.base / "Luts" / p["lut"]) if p.get("lut") else None
        if avec and p["entree"] in X.DOUBLES:              # la fin du plan d'avant continue sous la transition
            i = next((i for i, q in enumerate(self.p["plans"]) if q["id"] == p["id"]), 0); v = self.p["plans"][i - 1] if i else None; z = self.rush(v["rush"]) if v and v["rush"] else None
            if z:
                n = v["b"] - v["a"]; m = max(2, int(p.get("duree_entree", .5) * FPS) + 1); t = v["t"] + (0 if v.get("fige") or v.get("inverse") else float(studio.temps_source(0, n, v.get("vitesse", 1.), v.get("rampe"))[-1]) + 1 / FPS)
                fin = v.get("fige") or v.get("inverse") or t > z["duree"] - .1
                s["avant"] = self.interne(dict(v, id=v["id"] + "+", a=p["a"], b=p["a"] + m, t=min(t, max(0, z["duree"] - .1)), entree="sec", sortie=None, dedans=None, pulses=False, pousse=0, rampe=None, inverse=False, fige=bool(fin), stable=0), False)
        if r: s.update(chemin=r["chemin"], w=r["w"], h=r["h"], hdr=r["hdr"], noir=r["noir"], blanc=r["blanc"])
        s["cadre"] = dict(s["cadre"], visage=p["cadre"]["z"] > 1.01)
        if s["style"] == "naturel": s["force"] = 0.
        if s["force"] <= .01: s["noir"], s["blanc"] = 60., 200.        # sans etalonnage, la fin de l'analyse ne change pas l'image
        if p["pulses"] and self.tempo():
            m = self.tempo(); T = m["temps"] * FPS; d = m["debut"] * FPS
            L = [int(round(d + k * T)) for k in range(int((p["a"] - d) / T), int((p["b"] - d) / T) + 1)]
            L = [x for i, x in enumerate(L) if p["a"] + 8 < x < p["b"] - 8]
            while len(L) > 4: L = L[1::2]
            s["pulses"] = L
        return s

    def reg(self): return dict(flash_doux=self.p["reglages"]["flashs_doux"], rap=[])

    def plein(self, c, leger=False):
        """calque + ce que le moteur doit savoir de son fichier"""
        if c["genre"] == "spectre": return dict(c, niveaux=self.cle_son()) if leger else dict(c, niveaux=self.niveaux(c["bandes"])[c["a"]:c["b"]].round(3).tolist())
        if c["genre"] not in ("video", "image"): return c
        r = self.rush(c["rush"]) or {}; return dict(c, chemin=r.get("chemin"), w=r.get("w", 16), h=r.get("h", 9), hdr=r.get("hdr", False), poids=r.get("taille"))

    def dedans(self, p, leger=False): return [self.plein(c, leger) for c in self.p["calques"] if c["a"] < p["b"] and c["b"] > p["a"] and not c.get("cache")]

    def cle(self, p):
        r = self.rush(p["rush"]) if p["rush"] else None
        return empreinte(studio.VERSION, self.interne(p), self.dedans(p, True), self.reg(), self.p["format"], r and r["taille"])

    def etat(self):
        with self.v:
            p, m, D = self.p, self.p["musique"], self.duree()
            bat, phr = [], []
            z = self.tempo()
            if z:
                T = z["temps"] * FPS; d = z["debut"] * FPS
                bat = [round(d + k * T, 2) for k in range(int(D / T) + 2) if 0 <= d + k * T < D]
                phr = [round(d + k * 8 * T, 2) for k in range(int(D / T / 8) + 2) if 0 <= d + k * 8 * T < D]
            return dict(acceleration=bool(getattr(self, "_puce", False)), id=self.id, mode="musique" if m else "video", nom=p["nom"], format=p["format"], fps=FPS, duree=D, musique=m and dict({k: m[k] for k in ("nom", "bpm", "temps", "debut")}, volume=m.get("volume", 1.), fondu_e=m.get("fondu_e", 0.), fondu_s=m.get("fondu_s", 0.), baisser=m.get("baisser", 0.)), reperes=p.get("reperes") or [], battements=bat, phrases=phr,
                        onde=p["onde"] if m else self.onde_plans(), rushs=[dict({k: r[k] for k in ("id", "nom", "duree", "w", "h", "type", "analyse")}, **(dict(onde=r["onde"], ecoute="/api/son_rush?rush=" + r["id"]) if r["type"] == "son" else dict(onde=self.onde_rush(r)) if r.get("env") else {}), audio=r["audio"], playback=r["calage"] is not None, vignette="/api/vignette?rush=" + r["id"]) for r in p["rushs"]],
                        plans=[dict(q, cle=self.cle(q), fin_rush=(self.rush(q["rush"]) or {}).get("duree")) for q in p["plans"]], calques=[dict(c, boite=self.boite(c)) for c in p["calques"]], sons=p["sons"], cle_son=self.cle_son(), reglages=p["reglages"])

    def pistes_son(self):
        """morceaux de son : rush, debut dans la source, image de debut, nb d'images, volume, vitesse, rampe, a l'envers, fondus en s, bruit reduit, voix"""
        L = []
        def ajoute(r, t, a, n, q, ram=None, inv=False, voix=True):
            if r and r["audio"] and n > 0 and q.get("volume", 0) > .005: L.append([r["id"], t, a, n, q["volume"], q.get("vitesse", 1.), ram, inv, q.get("fondu_e", 0.), q.get("fondu_s", 0.), bool(q.get("reduire_bruit")), voix, q.get("voix")])
        for q in self.p["plans"]:
            if q["rush"] and not q.get("fige"): ajoute(self.rush(q["rush"]), q["t"], q["a"], q["b"] - q["a"], q, q.get("rampe"), bool(q.get("inverse")))
        for c in self.p["calques"]:
            if c["genre"] == "video": ajoute(self.rush(c.get("rush")), c["t"], c["a"], c["b"] - c["a"], c)
        for x in self.p["sons"]:
            if x.get("rush"): ajoute(self.rush(x["rush"]), x["t"], x["a"], x["duree"], x, voix=False)
        return L

    def cle_son(self):
        m = self.p["musique"]
        return empreinte(4, m and [m["chemin"], m["duree"]] + [m.get(k, 0) for k in ("volume", "fondu_e", "fondu_s", "baisser")], self.duree(), self.pistes_son(), [[s["nom"], s["a"], s["volume"]] for s in self.p["sons"] if not s.get("rush")])

    def ecoute(self, r):
        f = self.cache / ("e-%s.wav" % empreinte(r["chemin"], r["taille"]))
        if not f.exists():
            import wave
            t = f.with_suffix(".%s.tmp" % uuid.uuid4().hex[:4])
            with wave.open(str(t), "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(np.asarray(self.pcm(r)).tobytes())
            os.replace(t, f)
        return f

    def onde_plans(self):
        """forme d'onde du montage en mode video, prise dans l'enveloppe de chaque rush (100 points par seconde)"""
        D = self.duree(); n = min(2000, max(1, D)); o = np.zeros(n)
        if not D: return []
        for q in self.p["plans"]:
            r = self.rush(q["rush"]) if q["rush"] else None
            if not r or not r.get("env") or q.get("fige"): continue
            a, b = int(q["a"] * n / D), max(int(q["a"] * n / D) + 1, int(q["b"] * n / D)); T = studio.temps_source(q["t"], max(1, q["b"] - q["a"]), q.get("vitesse", 1.), q.get("rampe"))[::-1 if q.get("inverse") else 1]
            E = np.asarray(r["env"]); i = np.interp(np.linspace(0, len(T) - 1, b - a), np.arange(len(T)), T) * 100; o[a:b] = E[np.clip(i.astype(int), 0, len(E) - 1)] * q.get("volume", 1)
        for s in self.sons_video():                       # les sons separes de leur video
            E = np.asarray(self.rush(s["rush"]).get("env") or [0.]); a, b = int(s["a"] * n / D), max(int(s["a"] * n / D) + 1, int(min(D, s["a"] + s["duree"]) * n / D)); i = (s["t"] + np.linspace(0, s["duree"] * s["vitesse"] / FPS, b - a, endpoint=False)) * 100
            z = E[np.clip(i.astype(int), 0, len(E) - 1)] * s["volume"]; o[a:b] = np.maximum(o[a:b], z[:len(o[a:b])])
        return [round(float(v), 3) for v in np.clip(o, 0, 1)]

    def pcm(self, r, propre=False, voix=None):
        """son d'un rush, decode une seule fois"""
        f = self.cache / ("a-%s%s.pcm" % (empreinte(r["chemin"], r["taille"]), ("p" if propre else "") + (voix or "")))
        F = ["highpass=f=80,afftdn=nr=20:nf=-32:tn=1"] * bool(propre) + (["aresample=44100," + VOIX[voix][1]] if voix else [])
        if not f.exists():
            t = f.with_suffix(".%s.tmp" % uuid.uuid4().hex[:4]); subprocess.run([rythme.FF, "-v", "error", "-y", "-i", r["chemin"], "-map", "0:a:0", *(("-af", ",".join(F)) if F else ()), "-ac", "2", "-ar", "44100", "-f", "s16le", str(t)]); os.replace(t, f)
        return np.memmap(f, "<i2", "r").reshape(-1, 2) if f.stat().st_size > 3 else np.zeros((1, 2), "<i2")

    def un_son(self, s):
        K = sons_kit(); r = self.rush(s.get("rush")) if s.get("rush") else None
        o = dict(id=str(s.get("id") or uuid.uuid4().hex[:8]), a=int(borne(s.get("a"), 0, max(0, self.duree() - 1), 0)), volume=borne(s.get("volume"), 0, 1.5, .8), fondu_e=borne(s.get("fondu_e"), 0, 10, 0.), fondu_s=borne(s.get("fondu_s"), 0, 10, 0.))
        if r and r["audio"]:
            v = borne(s.get("vitesse"), .1, 4, 1.); t = borne(s.get("t"), 0, max(0, r["duree"] - .08), 0.); m = max(1, int((r["duree"] - t) * FPS / v + .5))
            o["voix"] = s.get("voix") if s.get("voix") in VOIX else None
            if s.get("court"): o["court"] = True
            if s.get("groupe"): o["groupe"] = str(s["groupe"])[:12]
            return dict(o, nom=r["nom"], titre=r["nom"], rush=r["id"], t=round(t, 4), vitesse=v, duree=int(borne(s.get("duree"), 1, m, m)))
        if s.get("nom") not in K: return None
        if s.get("modele"): o["modele"] = True
        k = K[s["nom"]]; return dict(o, nom=s["nom"], titre=k["titre"], duree=max(1, int(round(k["duree"] * FPS))))

    def mixer(self):
        """musique + effets -> wav, avec un limiteur doux pour ne jamais saturer"""
        with self.v: m = self.p["musique"]; S = copy.deepcopy(self.p["sons"]); P = self.pistes_son(); R = {r["id"]: r for r in self.p["rushs"]}; D = self.duree(); f = self.cache / ("s-%s.wav" % self.cle_son())
        if not D: raise Erreur("Ajoute d'abord une vidéo.")
        if f.exists(): return f
        def lire(c):
            p = subprocess.run([rythme.FF, "-v", "error", "-i", str(c), "-map", "0:a:0", "-ac", "2", "-ar", "44100", "-f", "f32le", "-"], stdout=subprocess.PIPE)
            return np.frombuffer(p.stdout, np.float32).reshape(-1, 2)
        y = np.zeros((int(D / FPS * 44100) + 1, 2), np.float32)
        voix = np.zeros(D + 1, np.float32)
        for i, t, a, n, vol, vit, ram, inv, fe, fs, net, parle, effet in P:
            x = self.pcm(R[i], net, effet); a0 = int(a / FPS * 44100); q = min(int(n / FPS * 44100), len(y) - a0)
            if q < 8: continue
            if abs(vit - 1) < .01 and not ram: j = int(t * 44100); z = np.asarray(x[j:j + q], np.float32); z = np.pad(z, ((0, q - len(z)), (0, 0)))
            else:
                T = studio.temps_source(t, n, vit, ram); u = np.interp(np.arange(q) / 44100 * FPS, np.arange(n), T) * 44100; j = np.clip(u.astype(np.int64), 0, len(x) - 2); w = (u - j)[:, None]
                z = x[j] * (1 - w) + x[j + 1] * w; z[u >= len(x) - 1] = 0
            if inv: z = z[::-1]
            z = z / 32768. * vol
            for d, bord in ((fe, 0), (fs, 1)):
                k = min(max(180, int(d * 44100)), q // 2 if d < .01 else q); g = np.linspace(0, 1, k) ** (1.6 if d > .01 else 1)
                if bord: z[-k:] *= g[::-1][:, None]
                else: z[:k] *= g[:, None]
            y[a0:a0 + q] += z.astype(np.float32)
            if parle:
                e = np.sqrt((z[:q // 1764 * 1764].reshape(-1, 1764 * 2) ** 2).mean(1)) if q >= 1764 else np.zeros(0); e = e[:max(0, len(voix) - a)]; voix[a:a + len(e)] = np.maximum(voix[a:a + len(e)], e)
        if m:
            x = lire(m["chemin"])[:len(y)] * m.get("volume", 1.); n = len(x); g = np.ones(n, np.float32)
            for d, bord in ((m.get("fondu_e", 0), 0), (m.get("fondu_s", 0), 1)):
                k = min(n, int(d * 44100))
                if k > 8: c = np.linspace(0, 1, k, dtype=np.float32) ** 1.6; g[:k] *= c if not bord else 1; g[n - k:] *= c[::-1] if bord else 1
            if m.get("baisser", 0) > .01 and voix.max() > 0:
                p = (voix > max(.02, .18 * voix.max())).astype(np.float32); p = np.maximum.reduce([np.roll(p, k) for k in range(-6, 14)]); p = np.convolve(np.pad(p, 6, "edge"), np.ones(13) / 13, "valid")
                g *= 1 - .85 * m["baisser"] * np.interp(np.arange(n) / 44100 * FPS, np.arange(len(p)), p).astype(np.float32)
            y[:n] += x * g[:, None]
        for s in S:
            if s.get("rush"): continue
            e = lire(ICI / "moteur" / "sons" / (s["nom"] + ".wav")); a = int(s["a"] / FPS * 44100); n = min(len(e), len(y) - a)
            if n > 0: y[a:a + n] += e[:n] * s["volume"]
        if S or P or m and m.get("volume", 1.) > 1:
            g = np.abs(y).max(1); b = 441; q = g[:len(g) // b * b].reshape(-1, b).max(1) if len(g) >= b else np.array([g.max()])
            q = np.maximum.reduce([np.roll(q, k) for k in range(-3, 4)]); r = np.minimum(1, .985 / np.maximum(q, 1e-6)); r = np.convolve(np.pad(r, 3, "edge"), np.ones(7) / 7, "valid")
            y *= np.interp(np.arange(len(y)), np.arange(len(r)) * b + b / 2, r)[:, None].astype(np.float32); y = np.clip(y, -.999, .999)
        import wave
        t = f.with_suffix(".%s.tmp" % uuid.uuid4().hex[:4])
        with wave.open(str(t), "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        os.replace(t, f); return f

    def sons_auto(self):
        """un son par grand effet, cale sur son point fort, jamais plus d'un toutes les 0,6 s"""
        K = sons_kit(); r = [s for s in self.p["sons"] if s.get("rush")]; der = -99; T = dict(glisse="souffle_court", flash="impact_grave", double="flash")
        m = self.tempo() or dict(debut=0., temps=.5); ph = [m["debut"] * FPS + k * 8 * m["temps"] * FPS for k in range(999)]
        for q in self.p["plans"]:
            n = T.get(q["entree"]) if q["genre"] == "plan" else "glitch" if q["genre"] == "rx" else None
            if n == "impact_grave" and min(abs(q["a"] - x) for x in ph) > 2: n = "souffle_court"
            if n in K and q["a"] - der > 15 and q["a"] > 5:
                r.append(self.un_son(dict(nom=n, a=q["a"] - round(K[n]["appui"] * FPS), volume=.45))); der = q["a"]
        return r

    def boite(self, c):
        k = ("boite", self.p["format"], json.dumps({q: v for q, v in c.items() if q not in ("id", "trajet", "attache", "groupe", "cache", "verrou", "anim_e", "anim_s", "anim_b", "melange", "a", "b", "x", "y", "t", "cles", "boite", "opacite", "rot")}, sort_keys=True))
        if k not in self.vifs: self.vifs[k] = studio.boite(self.plein(c, True), *studio.dims(self.p["format"], 360))
        return self.vifs[k]

    # ------------------------------------------------------------ validation
    def un_plan(self, q):
        r = self.rush(q.get("rush")); c = q.get("cadre") or {}
        g = q.get("genre") if q.get("genre") in ("plan", "rx", "fin") else "plan"
        o = dict(id=str(q.get("id") or uuid.uuid4().hex[:8]), a=int(borne(q.get("a"), 0, 1e7, 0)), b=int(borne(q.get("b"), 0, 1e7, 0)), genre=g if r or g == "fin" else "fin",
                 rush=r["id"] if r else None, t=borne(q.get("t"), 0, 1e6, 0.), playback=bool(q.get("playback")) and bool(r) and r["calage"] is not None,
                 entree=q.get("entree") if q.get("entree") in ENTREES else "sec", sortie=q.get("sortie") if q.get("sortie") in SORTIES else None,
                 dedans="torsion" if q.get("dedans") == "torsion" else None, style=q.get("style") if q.get("style") in STYLES else "nuit", force=borne(q.get("force"), 0, 1, 1.),
                 lumieres=[l for l in LUMIERES if l in (q.get("lumieres") or [])], pulses=bool(q.get("pulses")), pousse=int(borne(q.get("pousse"), -1, 1, 1)),
                 cadre=dict(cx=borne(c.get("cx"), 0, 1, .5), cy=borne(c.get("cy"), 0, 1, .5), z=borne(c.get("z"), 1, 2.5, 1.)),
                 volume=borne(q.get("volume"), 0, 1.5, 0. if self.p["musique"] else 1.), vitesse=borne(q.get("vitesse"), .1, 4, 1.), rampe=q.get("rampe") if q.get("rampe") in ("coup", "arrivee", "depart") else None,
                 couleur=self.une_couleur(q.get("couleur")), effets=[dict(nom=e["nom"], force=borne(e.get("force"), 0, 1, .7)) for e in (q.get("effets") or [])[:6] if E2 and e.get("nom") in E2.EFFETS])
        o.update(inverse=bool(q.get("inverse")), fige=bool(q.get("fige")), miroir=bool(q.get("miroir")), tourner=borne(q.get("tourner"), -180, 180, 0.), remplir=q.get("remplir") if q.get("remplir") in ("flou", "noir") else "couper", stable=borne(q.get("stable"), 0, 1, 0.),
                 fondu_e=borne(q.get("fondu_e"), 0, 3, 0.), fondu_s=borne(q.get("fondu_s"), 0, 3, 0.), lut=q.get("lut") if q.get("lut") in self.luts() else None, lut_force=borne(q.get("lut_force"), 0, 1, 1.), voix=q.get("voix") if q.get("voix") in VOIX else None, cles=self.cles_plan(q.get("cles")), duree_entree=borne(q.get("duree_entree"), .1, 2, .5), reduire_bruit=bool(q.get("reduire_bruit")))
        if o["playback"]: o.update(vitesse=1., rampe=None, inverse=False, fige=False)
        if o["fige"]: o.update(vitesse=1., rampe=None, inverse=False)
        return o

    def luts(self):
        d = self.base / "Luts"; return sorted(f.name for f in d.glob("*.cube")) if d.is_dir() else []

    def ajouter_luts(self, L):
        rates = []
        for f in L:
            try: X._cube(str(f))
            except Exception: rates.append(Path(f).name); os.remove(f)
        if rates: raise Erreur("Fichier LUT illisible : " + ", ".join(rates))
        return self.luts()

    def figer(self, d):
        with self.v:
            L = copy.deepcopy(self.p["plans"]); a = int(borne(d.get("a"), 0, 1e7, 0)); i = next((i for i, q in enumerate(L) if q["a"] <= a < q["b"] and q["rush"]), None)
            if i is None: raise Erreur("Place la tête de lecture sur une vidéo.")
            q = L[i]; r = self.rush(q["rush"]); n = q["b"] - q["a"]; k = a - q["a"]; v, inv = q.get("vitesse", 1.), q.get("inverse")
            if q.get("fige"): raise Erreur("Cette image est déjà figée : étire son bord pour la tenir plus longtemps.")
            T = studio.temps_source(q["t"], n, v, q.get("rampe"))[::-1 if inv else 1]; t = float(T[k]); f = dict(q, id=uuid.uuid4().hex[:8], a=a, b=a + 25, t=min(t, r["duree"] - .1), fige=True, playback=False, inverse=False, volume=0., entree="sec", sortie=None, rampe=None, vitesse=1., pulses=False, pousse=0)
            s = dict(q, id=uuid.uuid4().hex[:8], a=a + 25, b=q["b"] + 25, t=q["t"] if inv else t, entree="sec", rampe=None); g = dict(q, b=a, sortie=None, rampe=None)
            if inv: g["t"] = float(T[k - 1]) if k else q["t"]
            for x in L[i + 1:]: x["a"] += 25; x["b"] += 25
            if not self.p["musique"]:
                for x in self.p["calques"]:
                    if x["a"] >= a: x["a"] += 25; x["b"] += 25
                for x in list(self.p["sons"]):
                    if x["a"] >= a: x["a"] += 25
                    elif x.get("rush") and x["a"] + x["duree"] > a + 1 and x["rush"] == q["rush"] and not q.get("volume"):   # le son s'arrete pendant l'image figee, il reste cale
                        n0 = a - x["a"]; self.p["sons"].append(dict(x, id=uuid.uuid4().hex[:8], a=a + 25, t=x["t"] + n0 / FPS * x.get("vitesse", 1.), duree=x["duree"] - n0, fondu_e=0.)); x.update(duree=n0, fondu_s=0.)
            self.p["plans"] = self.valider_plans(L[:i] + ([g] if k else []) + [f, s] + L[i + 1:]); self.garder(); return self.etat()

    def extraire_son(self, d):
        with self.v:
            q = next((q for q in self.p["plans"] if q["id"] == d.get("plan")), None); r = self.rush(q["rush"]) if q and q["rush"] else None
            if not r or not r["audio"]: raise Erreur("Ce plan n'a pas de son.")
            if q.get("rampe") or q.get("inverse") or q.get("fige"): raise Erreur("Remets d'abord ce plan à une vitesse régulière et à l'endroit.")
            self.p["sons"].append(self.un_son(dict(rush=r["id"], t=q["t"], a=q["a"], duree=q["b"] - q["a"], vitesse=q.get("vitesse", 1.), volume=q.get("volume") or 1.))); q["volume"] = 0.
            self.garder(); return self.etat()

    def regler_musique(self, d):
        with self.v:
            m = self.p["musique"]
            if not m: raise Erreur("Il n'y a pas de morceau.")
            for k, h in (("volume", 1.5), ("fondu_e", 5), ("fondu_s", 5), ("baisser", 1)):
                if k in d: m[k] = borne(d[k], 0, h, m.get(k, 1. if k == "volume" else 0.))
            self.garder(); return self.etat()

    # ------------------------------------------------------------ sous-titres automatiques
    def modele_voix(self):
        d = self.base / "Voix"; M = d / "sherpa-onnx-whisper-turbo"
        if (M / ".complet").exists(): return M
        import tarfile, urllib.request
        d.mkdir(exist_ok=True); f = d / "modele.partiel"; u = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-turbo.tar.bz2"
        try:
            with urllib.request.urlopen(u, timeout=60) as r, open(f, "wb") as g:
                n = int(r.headers.get("Content-Length") or 563790207); k = 0
                while b := r.read(1 << 20): g.write(b); k += len(b); self.dire(.45 * k / n, "Je télécharge l'écoute des paroles, une seule fois : %d Mo sur %d" % (k >> 20, n >> 20))
            if k < n: raise OSError("telechargement coupe")
            self.dire(.46, "Je prépare l'écoute des paroles")
            with tarfile.open(f, "r:bz2") as t: t.extractall(d, filter="data")
        except Exception as e:
            print("modele voix :", e); raise Erreur("Le téléchargement de l'écoute des paroles a échoué. Vérifie ta connexion et recommence.")
        finally:
            if f.exists(): f.unlink()
        (M / ".complet").write_text("ok"); return M

    def transcrire(self, d):
        if not self.p["plans"]: raise Erreur("Ajoute d'abord une vidéo.")
        M = self.modele_voix(); self.dire(.5, "J'écoute les paroles"); f = self.cache / ("t-%s.wav" % uuid.uuid4().hex[:6]); L = []; langue = d.get("langue") if d.get("langue") in ("fr", "nl", "en", "ar", "es") else "auto"
        subprocess.run([rythme.FF, "-v", "error", "-y", "-i", str(self.mixer()), "-ac", "1", "-ar", "16000", str(f)], check=True)
        try:
            p = subprocess.Popen([sys.executable, "-m", "moteur.paroles", str(f), str(M), langue], cwd=str(ICI), stdout=subprocess.PIPE, text=True, encoding="utf-8")
            for l in p.stdout:
                if l.startswith("{"): x = json.loads(l); L += x["mots"]; self.dire(.5 + .48 * x["fait"], "J'écoute les paroles")
            if p.wait(): raise Erreur("L'écoute des paroles s'est arrêtée. Relance Installer.command, puis recommence.")
        finally: f.unlink(missing_ok=True)
        if not L: raise Erreur("Je n'ai entendu aucune parole.")
        G = [[]]                                          # des lignes courtes, coupees aux pauses et aux virgules
        for m in L:
            g = G[-1]
            if g and (m[1] - g[-1][2] > .5 or len(" ".join(x[0] for x in g)) + len(m[0]) > 26 or len(g) >= 6 or g[-1][0][-1] in ".,?!;:" and len(g) >= 3): G.append([]); g = G[-1]
            g.append(m)
        with self.v:
            D = self.duree(); self.p["calques"] = [c for c in self.p["calques"] if not c.get("auto")]; T = [(int(g[0][1] * FPS), int(g[-1][2] * FPS), " ".join(x[0] for x in g)) for g in G if g]
            for i, (a, b, t) in enumerate(T):
                if a >= D - 4: continue
                n = T[i + 1][0] if i + 1 < len(T) else D; b = min(max(b + 4, a + 10), n)
                c = self.nouveau_calque(dict(genre="texte", preset=d.get("preset") or "soustitre", texte=t, a=a, auto=True)); self.p["calques"].append(dict(self.un_calque(dict(c, b=max(b, a + 4)))))
            self.garder()
        self.dire(1., "%d lignes posées. Relis-les : il y a toujours quelques erreurs." % len(T))

    def une_couleur(self, c):
        d = c or {}; c = {k: int(borne(d.get(k), a, b, 0)) for k, (a, b) in COUL.items()}; R, C = {}, {}
        for z in ("ombres", "moyens", "hautes"):
            v = (d.get("roues") or {}).get(z)
            if isinstance(v, list) and len(v) == 3 and any(v): R[z] = [round(borne(x, -100, 100, 0), 1) for x in v]
        for z in "mrgb":
            v = (d.get("courbes") or {}).get(z)
            try: v = sorted([round(borne(x, 0, 1, 0), 4), round(borne(y, 0, 1, 0), 4)] for x, y in v or [])[:8]
            except (TypeError, ValueError): v = []
            if len(v) >= 2 and v != [[0, 0], [1, 1]]: C[z] = v
        if R: c["roues"] = R
        if C: c["courbes"] = C
        return c if any(c.values()) else None

    def cles_plan(self, d):
        R = {}
        for p, (u, v) in dict(z=(1, 2.5), cx=(0, 1), cy=(0, 1), tourner=(-180, 180)).items():
            q = {}
            for e in ((d or {}).get(p) or [])[:400]:
                try: q[int(e[0])] = [borne(e[1], u, v, u)] + ([e[2]] if len(e) > 2 and e[2] in ("direct", "entre", "sort") else [])
                except (TypeError, ValueError, IndexError): pass
            if q: R[p] = [[i] + q[i] for i in sorted(q)]
        return R or None

    def regler_temps(self, o):
        r = self.rush(o["rush"])
        if not r: return o
        if o["playback"]:
            t = o["a"] / FPS - r["calage"]
            if t < -.02 or t > r["duree"] - .08: o["playback"] = False
            else: o["t"] = round(max(0, t), 4)
        if not o["playback"]: o["t"] = round(min(max(0, o["t"]), max(0, r["duree"] - .12)), 4)
        return o

    def valider_plans(self, L, queue=True):
        if not self.p["musique"]: return self.valider_libre(L, queue)
        L = [q for q in L if not q.get("queue")]
        D = self.duree(); r = []
        L = sorted((self.un_plan(q) for q in L), key=lambda q: q["a"])
        for q in L:
            q["a"] = r[-1]["b"] if r else 0
            q["b"] = min(max(q["b"], q["a"]), D)
            if q["b"] - q["a"] >= 1: r.append(q)
        if r and r[-1]["b"] < D: r[-1]["b"] = D
        vus = set()
        for q in r:
            if q["id"] in vus: q["id"] = uuid.uuid4().hex[:8]
            vus.add(q["id"]); self.regler_temps(q)
        return r

    def valider_libre(self, L, queue=True):
        """mode video : les plans gardent leur duree et se collent les uns aux autres"""
        r, vus = [], set()
        for q in sorted((dict(self.un_plan(q), playback=False) for q in L if not q.get("queue")), key=lambda q: q["a"]):
            n = q["b"] - q["a"]; u = self.rush(q["rush"])
            if u:
                q["t"] = round(min(max(0, q["t"]), max(0, u["duree"] - .08)), 4); n = min(n, max(2, int((u["duree"] - q["t"]) * FPS / q["vitesse"] + .5))) if not q["fige"] else n
            if n < 1: continue
            q["a"] = r[-1]["b"] if r else 0; q["b"] = q["a"] + n
            if q["id"] in vus: q["id"] = uuid.uuid4().hex[:8]
            vus.add(q["id"]); r.append(q)
        S = max((s["a"] + s["duree"] for s in self.sons_video()), default=0) if queue and r else 0
        if S - (r[-1]["b"] if r else 0) >= 3: r.append(dict(self.un_plan(dict(id="queue", genre="fin", volume=0., a=r[-1]["b"], b=S)), queue=True))     # le son dure plus longtemps que l'image : du noir, jamais de son coupe
        return r

    def plan_brut(self, r, a, n=None):
        return dict(volume=0. if r["audio"] or self.p["musique"] else 1., id=uuid.uuid4().hex[:8], a=a, b=a + (n or max(2, int(r["duree"] * FPS))), genre="plan", rush=r["id"], t=0., entree="sec", style="naturel", force=0., pousse=0, pulses=False, cadre=dict(cx=r.get("cx", .5), cy=r.get("cy", .5), z=1.))

    def remplir(self):
        """musique plus longue que les plans : on continue avec les videos, a la suite"""
        V = [r for r in self.p["rushs"] if r["type"] == "video"]; D = self.duree(); L = self.p["plans"]; i = 0
        if not V: return
        for q in L:                                        # un plan ne depasse pas la fin de sa video
            u = self.rush(q["rush"])
            if u and not q.get("fige"): q["b"] = min(q["b"], q["a"] + max(2, int((u["duree"] - q["t"]) * FPS / q.get("vitesse", 1.) + .5)))
        while (L[-1]["b"] if L else 0) < D and i < 4000: L.append(self.plan_brut(V[i % len(V)], L[-1]["b"] if L else 0)); i += 1
        self.p["plans"] = self.valider_plans(L)

    def ajouter_plan(self, d):
        with self.v:
            r = self.rush(d.get("rush"))
            if not r or r["type"] != "video": raise Erreur("Choisis une vidéo.")
            a = int(borne(d.get("a"), 0, 1e7, 0)); L = copy.deepcopy(self.p["plans"]); n = self.plan_brut(r, a)
            if self.p["musique"]:
                n["b"] = min(n["b"], self.duree()); R = []
                for q in L:
                    if q["b"] <= a or q["a"] >= n["b"]: R.append(q); continue
                    if q["a"] < a: R.append(dict(q, b=a))
                    if q["b"] > n["b"]: R.append(dict(q, id=uuid.uuid4().hex[:8], a=n["b"], t=q["t"] + (n["b"] - q["a"]) / FPS * q.get("vitesse", 1.)))
                L = R + [n]
            else:
                L = [q for q in L if not q.get("queue")]; q = next((q for q in L if q["a"] <= a < q["b"]), None); a = q["a"] if q and a - q["a"] < q["b"] - a else q["b"] if q else L[-1]["b"] if L else 0; k = n["b"] - n["a"]
                if q is None or a >= (L[-1]["b"] if L else 0): self.p["plans"] = L; self.poser_fin(r); self.p["plans"] = self.valider_plans(self.p["plans"]); self.garder(); return self.etat()
                for q in L:
                    if q["a"] >= a: q["a"] += k; q["b"] += k
                L.append(dict(n, a=a, b=a + k)); S = self.sons_video()
                if r["audio"] and not any(s["a"] < a < s["a"] + s["duree"] for s in S):      # entre deux sons : le nouveau vient avec le sien ; au milieu d'un son, l'image seule
                    for s in self.p["sons"]:
                        if s["a"] >= a: s["a"] += k
                    self.p["plans"] = self.valider_plans(L); self.p["sons"].append(self.un_son(dict(rush=r["id"], t=0., a=a, duree=k, volume=1.)))
            self.p["plans"] = self.valider_plans(L); self.garder(); return self.etat()

    def nettoyer(self, quoi):
        with self.v:
            for q in self.p["plans"]:
                if "flashs" in quoi:
                    if q["entree"] in ("flash", "double"): q["entree"] = "sec"
                    if q["genre"] == "rx": q["genre"] = "plan"
                if "flou" in quoi:
                    if q["entree"] in ("flou", "glisse"): q["entree"] = "sec"
                    q["sortie"] = None; q["dedans"] = None
                if "zoom" in quoi:
                    q["pousse"] = 0; q["pulses"] = False; q["cadre"]["z"] = 1.
                    if q["sortie"] == "aspire": q["sortie"] = None
                if "couleurs" in quoi: q.update(style="naturel", force=0., lumieres=[], couleur=None)
            self.garder(); return self.etat()

    def musique_retirer(self):
        with self.v:
            self.p["musique"] = None; self.p["onde"] = []; self.bandes = None
            for r in self.p["rushs"]: r["calage"] = None
            S = self.sons_video()
            for q in self.p["plans"]: q["volume"] = 0. if S else 1.; q["playback"] = False
            for s in S: s["volume"] = s["volume"] or 1.
            self.p["plans"] = self.valider_plans([q for q in self.p["plans"] if q["rush"]])
            if not S: self.separer()
            self.garder(); return self.etat()

    def un_calque(self, c):
        g = c.get("genre")
        if g not in studio.OBJ + ("titre", "neon", "texte", "reglage", "forme", "spectre") or g == "texte" and not T2: return None
        u = self.rush(c.get("rush")) if g in ("video", "image") else None
        if g in ("video", "image") and (not u or u["type"] != g): return None
        if g == "vfx" and c.get("nom") not in studio.infos_vfx() or g == "intro" and c.get("nom") not in intros(): return None
        if g == "objet" and c.get("nom") not in objets(): return None
        D = max(1, self.duree()); a = int(borne(c.get("a"), 0, D - 1, 0))
        o = dict(id=str(c.get("id") or uuid.uuid4().hex[:8]), genre=g, a=a, b=int(borne(c.get("b"), a + 4, max(D, a + 4), a + 50)), derriere=bool(c.get("derriere")) and g in studio.OBJ,
                 suivi=bool(c.get("suivi")) and g in studio.OBJ, teinte=c.get("teinte") if c.get("teinte") in ("chrome", "or", "turquoise") else "chrome", cles={})
        for k in ("auto", "modele", "cache", "verrou"):
            if c.get(k): o[k] = True
        if c.get("groupe"): o["groupe"] = str(c["groupe"])[:12]
        if g != "reglage":
            if c.get("melange") in V.MELANGES: o["melange"] = c["melange"]
            for k, N in (("anim_e", V.ANIM), ("anim_s", V.ANIM)):
                x = c.get(k) or {}
                if x.get("nom") in dict(N): o[k] = dict(nom=x["nom"], duree=int(borne(x.get("duree"), 2, 100, 12)))
            x = c.get("anim_b") or {}
            if x.get("nom") in dict(V.BOUCLES): o["anim_b"] = dict(nom=x["nom"], force=borne(x.get("force"), 0, 1, .5))
            if c.get("attache") and isinstance(c.get("trajet"), list) and c["trajet"]:
                try: o["trajet"] = [[int(t[0])] + [float(borne(t[i], -9999, 9999, 0)) for i in range(1, 5)] for t in c["trajet"][:6000]]; o["attache"] = True
                except (TypeError, IndexError, ValueError): pass
        if g == "forme": o.update(forme=c.get("forme") if c.get("forme") in V.FORMES else "rect", couleur=rvb(c.get("couleur"), [118, 224, 46]), couleur2=rvb(c.get("couleur2"), None), l=borne(c.get("l"), .01, 1.5, .5), h=borne(c.get("h"), .003, 1.5, .5 if c.get("forme") in ("cercle", "triangle") else .012 if c.get("forme") == "ligne" else .12), coins=borne(c.get("coins"), 0, 1, 0.), epaisseur=borne(c.get("epaisseur"), 0, 1, 0.))
        if g == "spectre": o.update(forme=c.get("forme") if c.get("forme") in V.SPECTRES else "barres", couleur=rvb(c.get("couleur"), [118, 224, 46]), couleur2=rvb(c.get("couleur2"), None), bandes=int(borne(c.get("bandes"), 12, 64, 32)))
        if g == "reglage": o.update(couleur=self.une_couleur(c.get("couleur")), effets=[dict(nom=e["nom"], force=borne(e.get("force"), 0, 1, .7)) for e in (c.get("effets") or [])[:6] if E2 and e.get("nom") in E2.EFFETS], style=c.get("style") if c.get("style") in STYLES else "naturel", force=borne(c.get("force"), 0, 1, 0.))
        if u:
            o.update(masque=c.get("masque") if c.get("masque") in X.MASQUES else None, masque_doux=borne(c.get("masque_doux"), 0, 1, 0.), masque_inverse=bool(c.get("masque_inverse")))
            v = borne(c.get("vitesse"), .1, 4, 1.); q = list(c.get("rogner") or [])[:4]; q = [borne(x, 0, .9, 0.) for x in q] + [0.] * (4 - len(q)); k = c.get("cle_couleur")
            o.update(rush=u["id"], fond=c.get("fond") if c.get("fond") in ("personne", "sujet", "couleur") else None, cle_couleur=[int(borne(x, 0, 255, 0)) for x in k][:3] if isinstance(k, list) and len(k) == 3 else [0, 0, 255], tolerance=borne(c.get("tolerance"), 0, 100, 40),
                     melange=c.get("melange") if c.get("melange") in V.MELANGES else "normal", rogner=q, coins=borne(c.get("coins"), 0, 1, 0.))
            if g == "video": t = borne(c.get("t"), 0, max(0, u["duree"] - .1), 0.); o.update(t=round(t, 4), vitesse=v, volume=borne(c.get("volume"), 0, 1.5, 0.)); o["b"] = min(o["b"], a + max(4, int((u["duree"] - t) * FPS / v + .5)))
        elif g == "texte":
            z = T2.PRESETS[next(iter(T2.PRESETS))]
            o.update(texte=str(c.get("texte") or "")[:400], police=c.get("police") if c.get("police") in T2.POLICES else z["police"], couleur=rvb(c.get("couleur"), [255, 255, 255]), couleur2=rvb(c.get("couleur2"), None), fond_texte=rvb(c.get("fond_texte"), None),
                     contour=borne(c.get("contour"), 0, 1, 0.), ombre=borne(c.get("ombre"), 0, 1, 0.), animation=c.get("animation") if c.get("animation") in ("aucune", "mot", "machine", "rebond", "glisse", "impact", "vague", "karaoke") else "aucune",
                     alignement=c.get("alignement") if c.get("alignement") in ("gauche", "droite") else "centre")
        elif g in ("objet", "vfx", "intro"): o["nom"] = c["nom"]
        elif g not in ("reglage", "forme", "spectre"): o["texte"] = str(c.get("texte") or "")[:60]; o["sous"] = str(c.get("sous") or "")[:80]
        for k, (u, v) in PROPS.items():
            o[k] = borne(c.get(k), u, v, dict(x=.5, y=.4, taille=1., rot=0., opacite=1.)[k])
            q = {}
            for e in (c.get("cles") or {}).get(k) or []:
                try: q[int(e[0])] = [borne(e[1], u, v, o[k])] + ([e[2]] if len(e) > 2 and e[2] in ("direct", "entre", "sort") else [])
                except (TypeError, ValueError, IndexError): pass
            if q: o["cles"][k] = [[i] + q[i] for i in sorted(q)]
        return o

    def modifier(self, d):
        with self.v:
            if "nom" in d: self.p["nom"] = str(d["nom"]).strip()[:80] or "Sans titre"
            if d.get("format") in FORMATS: self.p["format"] = d["format"]
            if isinstance(d.get("reglages"), dict): self._reglages(d["reglages"])
            if isinstance(d.get("plans"), list): self.p["plans"] = self.valider_plans(d["plans"])
            if isinstance(d.get("calques"), list): self.p["calques"] = [c for c in map(self.un_calque, d["calques"]) if c]
            if isinstance(d.get("reperes"), list): self.p["reperes"] = sorted({int(borne(x, 0, 1e7, 0)) for x in d["reperes"][:500]})
            if isinstance(d.get("sons"), list): self.p["sons"] = [s for s in map(self.un_son, d["sons"]) if s]
            if "sons" in d and not self.p["musique"]: self.p["plans"] = self.valider_plans(self.p["plans"])
            self.garder(); return self.etat()

    def _reglages(self, r):
        g = self.p["reglages"]
        if r.get("style") in AUTO:
            if r["style"] != g["style"] and not any(k in r for k in CURS): g.update(zip(CURS, AUTO[r["style"]]))
            g["style"] = r["style"]
        for k in CURS:
            if k in r: g[k] = int(borne(r[k], 0, 100, g[k]))
        for k in ("fumigene", "sons_auto", "flashs_doux"):
            if k in r: g[k] = bool(r[k])
        if "variante" in r: g["variante"] = int(borne(r["variante"], 1, 9999, 1))

    # ------------------------------------------------------------ taches longues
    def lancer(self, genre, f):
        with self.v:
            if self.tache["genre"]: raise Erreur("Une autre tâche est déjà en cours.")
            self.tache = dict(genre=genre, progres=0., texte="", erreur=None, fichier=None)
        def go():
            try: f()
            except Erreur as e: self.tache["erreur"] = str(e)
            except SystemExit: self.tache["erreur"] = "Ce morceau est trop court ou trop calme pour trouver son rythme. Pour un petit son, choisis « Son à poser »."
            except Exception as e:
                import traceback; traceback.print_exc(); self.tache["erreur"] = "Ça n'a pas marché : %s" % e
            finally: self.tache["genre"] = None
        threading.Thread(target=go, daemon=True).start()

    def dire(self, p, t): self.tache.update(progres=round(p, 3), texte=t)

    def importer(self, chemins, role=None):
        L = [Path(c) for c in chemins]
        son = [c for c in L if c.suffix.lower() in SONS]; vid = [c for c in L if c.suffix.lower() in rushs.VID]; img = [c for c in L if c.suffix.lower() in IMAGES]
        if role == "reference": return self.copier_rythme(L)
        if role == "ia": return self.ia_apprendre(L)
        if role == "bibliotheque": return self.biblio_importer(L)
        if not son and not vid and not img: raise Erreur("Je ne reconnais pas ces fichiers. Il me faut des vidéos (mp4, mov), des photos ou un morceau (mp3, wav, m4a).")
        rates, N = [], []; self.dire(.1, "J'ouvre tes fichiers")
        for c in vid:
            x = rushs.infos(str(c))
            if not x or x["duree"] < .2: rates.append(c.name); continue
            n = max(2, int(x["duree"]))
            N.append(dict(x, id=uuid.uuid4().hex[:8], type="video", nom=c.name, chemin=str(c), taille=c.stat().st_size, calage=None, confiance=0., analyse=0, env=None, F=1, S=[[100., 60., 3., .5, .5, 0., 200.]] * n, coupes=[], noir=60., blanc=200.))
        for c in img:
            f = c
            if c.suffix.lower() in (".heic", ".heif"):
                f = self.dossier / "medias" / (c.stem + ".png"); f.parent.mkdir(parents=True, exist_ok=True)
                if sys.platform != "darwin" or subprocess.call(["sips", "-s", "format", "png", str(c), "--out", str(f)], stdout=subprocess.DEVNULL): rates.append(c.name); continue
            import cv2
            z = cv2.imread(str(f), cv2.IMREAD_UNCHANGED)
            if z is None: rates.append(c.name); continue
            N.append(dict(id=uuid.uuid4().hex[:8], type="image", nom=c.name, chemin=str(f), taille=f.stat().st_size, w=z.shape[1], h=z.shape[0], duree=5., audio=False, hdr=False, calage=None, confiance=0., analyse=1, env=None, F=1, S=[[100., 60., 3., .5, .5, 0., 200.]] * 5, coupes=[], noir=60., blanc=200.))
        if role == "son":
            for c in son:
                r = dict(id=uuid.uuid4().hex[:8], type="son", nom=c.name, chemin=str(c), taille=c.stat().st_size, w=0, h=0, duree=0., audio=True, hdr=False, calage=None, confiance=0., analyse=1, F=1, S=[], coupes=[], noir=60., blanc=200.)
                x = np.abs(np.asarray(self.pcm(r)[:, 0], np.float32)) / 32768.; r["duree"] = len(x) / 44100.
                if r["duree"] < .05: rates.append(c.name); continue
                k = max(1, len(x) // 200); r["onde"] = [round(float(v), 3) for v in x[:len(x) // k * k].reshape(-1, k).max(1)[:200]]; N.append(r)
            son = []
        with self.v:
            premier = not self.p["rushs"] and not self.p["plans"]
            self.p["rushs"] += N; V = [r for r in N if r["type"] == "video"]
            if premier and V: self.p["format"] = "16:9" if V[0]["w"] > V[0]["h"] else "9:16"
            if not self.p["musique"] and not son and role != "seul":
                for r in V: self.poser_fin(r)
                self.p["plans"] = self.valider_plans(self.p["plans"])
            self.garder()
        if son:
            self.dire(.4, "J'écoute %s" % son[0].name); vide = not self.p["musique"]; self._musique(son[0])
            with self.v:
                if vide:
                    for q in self.p["plans"] + self.sons_video(): q["volume"] = 0.
                self.remplir(); self.garder()
        for x in [x for x in N if x["type"] == "video"][:6]: self._lire_bloc(x, 0, 4, 360)          # les premieres secondes tout de suite
        self.dire(1., "Import terminé")
        if rates: self.tache["erreur"] = "Fichier illisible : " + ", ".join(rates)
        threading.Thread(target=self._analyser, daemon=True).start()

    def _analyser(self):
        """derriere, sans bloquer : enveloppe du son, puis visages, nettete et synchro des levres"""
        with self.v:
            if getattr(self, "_occupe", False): self._encore = True; return
            self._occupe = True
        try:
            while True:
                self._encore = False; ici = self.id
                with self.v: L = [r for r in self.p["rushs"] if r["type"] == "video" and r["analyse"] < 1]
                for r in L:
                    if r["audio"] and not r.get("env"):
                        x = np.abs(np.asarray(self.pcm(r)[:, 0], np.float32)); k = max(1, len(x) // 441); e = x[:k * 441].reshape(-1, 441).max(1) if len(x) >= 441 else x[:1]; r["env"] = [round(float(v), 3) for v in e / 32768.]
                    r["analyse"] = .2
                F = []
                for r in L:
                    f = self.cache / ("n-%s.json" % empreinte(3, r["chemin"], r["taille"])); F.append((r, f, None if f.exists() else self.pool.submit(studio.tache_visuel, r["chemin"], rang=2)))
                for r, f, j in F:
                    try: x = json.loads(f.read_text()) if j is None else j.result()
                    except Exception: x = None
                    if x:
                        if j is not None: f.write_text(json.dumps(x))
                        with self.v: r.update({k: x[k] for k in ("F", "S", "coupes", "noir", "blanc")})
                    r["analyse"] = .8
                if ici == self.id: self._caler(L if self.p["musique"] else [])
                with self.v:
                    for r in L: r["analyse"] = 1
                    if ici == self.id: self.garder()
                if not self._encore: return
        except Exception:
            import traceback; traceback.print_exc()
            with self.v:
                for r in self.p["rushs"]: r["analyse"] = 1
        finally: self._occupe = False

    def _musique(self, c):
        m = rythme.analyser(str(c)); B = m.pop("bandes")
        y = np.abs(rythme.lire_audio(str(c), 8000)); n = min(2000, max(1, len(y) // 40)); k = len(y) // n
        o = y[:k * n].reshape(n, k).max(1); o = o / (o.max() + 1e-9)
        with self.v:
            self.bandes = B
            self.p.update(musique=dict(m, nom=c.name, chemin=str(c)), onde=[round(float(v), 3) for v in o])

    def _caler(self, L=None):
        m = self.p["musique"]
        if not m: return
        if self.bandes is None: self.bandes = rythme.bandes(rythme.lire_audio(m["chemin"]))
        F = [(r, self.pool.submit(studio.tache_calage, self.bandes, r["chemin"])) for r in (self.p["rushs"] if L is None else L) if r["audio"]]
        for r, f in F:
            t, c = f.result(); r["confiance"] = c; r["calage"] = t if c >= rushs.CONFIANCE else None

    def auto(self, d):
        with self.v:
            if d.get("format") in FORMATS: self.p["format"] = d["format"]
            if isinstance(d.get("reglages"), dict): self._reglages(d["reglages"])
        V = [r for r in self.p["rushs"] if r["type"] == "video"]
        if not V: raise Erreur("Ajoute d'abord une vidéo.")
        threading.Thread(target=self._analyser, daemon=True).start()
        while any(r["analyse"] < 1 for r in V): self.dire(.05 + .5 * sum(r["analyse"] for r in V) / len(V), "Je finis de regarder tes vidéos"); time.sleep(.3)
        self.dire(.6, "J'écoute le rythme"); m = self.p["musique"]; guide = None
        if not m:
            guide = self.guide(V); m = self.rythme_de(guide)
        elif self.bandes is None or any(r["calage"] is None and r["audio"] for r in V): self._caler(V)
        if self.p["musique"] and any(r["calage"] is None and r["audio"] for r in V): self._caler(V)
        self.dire(.85, "Je monte sur le rythme"); g = self.p["reglages"]; c = {k: g[k] / 100. for k in CURS}
        reg = dict(titre="", artiste="", signature="", mots=[], graine=g["variante"], intensite=.5, fumigene=g["fumigene"], inc=[], rap=[], **c)
        if guide: V = [dict(r, calage=0. if r["id"] == guide["rush"] else None, suit=(lambda t, d: guide["suit"](t * FPS)) if r["id"] == guide["rush"] else None) for r in V]; reg["plein"] = True
        S, _ = plan_auto.construire(m, V, reg); ident = {r["chemin"]: r["id"] for r in V}; vol = 0.
        L = [dict(id=uuid.uuid4().hex[:8], a=s["a"], b=s["b"], genre=s["genre"], rush=ident.get(s["chemin"]), t=s.get("t", 0), playback=s.get("playback", False), entree=s.get("entree"), sortie=s.get("sortie"), dedans=s.get("dedans"),
                  style=s.get("style", "nuit") if s.get("force", 0) > .02 else "naturel", force=s.get("force", 0.), lumieres=["bleue"] if s.get("fuite") else [], pulses=bool(s.get("pulses")), pousse=s.get("pousse", 0), cadre=s.get("cadre"), volume=vol) for s in S if s["chemin"] or self.p["musique"]]
        if guide: L = self.recaler(L, guide); self.varier(L)
        with self.v:
            if d.get("garder") == "habillage" and self.p["plans"]:
                H = [q for q in L if q["genre"] != "fin"]
                for q in self.p["plans"]:                  # l'habillage du plan auto qui tombe au meme endroit
                    if q["genre"] == "fin" or not H: continue
                    h = min(H, key=lambda h: abs(h["a"] - q["a"])); q.update({k: h[k] for k in ("entree", "sortie", "dedans", "style", "force", "lumieres", "pulses", "pousse")}); q["genre"] = "plan"; q["cadre"]["z"] = h["cadre"]["z"]
                self.p["plans"] = self.valider_plans(self.p["plans"])
            else:
                if guide: self.poser_guide(guide, m)
                self.p["plans"] = self.valider_plans(L)
            if g["sons_auto"]: self.p["sons"] = self.sons_auto()
            self.garder()
        self.dire(1., "%d plans montés" % len(self.p["plans"]))

    def exporter(self, d):
        with self.v:
            if not self.p["plans"]: raise Erreur("Il n'y a encore rien à exporter.")
            p = copy.deepcopy(self.p)
        P = [x for x in d.get("poster") or [] if x in ZONES]; d["poster"] = P; F = ["9:16"] if P else ["9:16", "16:9"] if d.get("format") == "les deux" else [p["format"]]; l = {"720": 720, "4k": 2160}.get(str(d.get("qualite")).lower(), 1080); ips = int(d.get("ips")) if str(d.get("ips")) in ("25", "50", "60") else 25; rapide = V.puce() and d.get("vitesse", "rapide") != "qualite"
        if self._3d(): incruste.preparer(lambda t: self.dire(0, "Je télécharge le détourage (une seule fois)"))
        sortie = Path.home() / ("Movies" if sys.platform == "darwin" else "Videos") / "Gryzzz Production"; sortie.mkdir(parents=True, exist_ok=True)
        nom = re.sub(r"[^\w -]", "", p["nom"]).strip() or "Clip"
        if P:
            k = 1; b = sortie / nom
            while b.exists(): k += 1; b = sortie / ("%s (%d)" % (nom, k))
            sortie = b; sortie.mkdir()
        son = self.mixer(); D = self.duree(); tot = D * ips / FPS * len(F); fait = 0; t0 = time.time()
        if d.get("audio"):
            f = sortie / (nom + ".m4a"); n = 2
            while f.exists(): f = sortie / ("%s (%d).m4a" % (nom, n)); n += 1
            if subprocess.run([rythme.FF, "-v", "error", "-y", "-i", str(son), "-c:a", "aac", "-b:a", "256k", str(f)]).returncode: raise Erreur("L'export du son a échoué.")
            self.tache["fichier"] = str(f); self.dire(1., "Export terminé"); return
        for fm in F:
            W, H = studio.dims(fm, l)
            with tempfile.TemporaryDirectory(dir=str(self.cache)) as T:
                deja = fait
                for puce in ((True, False) if rapide else (False,)):
                    J = [self.pool.submit(studio.tache_export, self.interne(q), self.dedans(q), W, H, self.reg(), os.path.join(T, "%05d.mp4" % i), puce, ips) for i, q in enumerate(p["plans"])]
                    try:
                        for i, j in enumerate(J):
                            fait += j.result(); e = time.time() - t0
                            self.dire(min(.97, .97 * fait / tot), "Export %s : encore %d min %02d s" % ((fm,) + divmod(int(max(0, e / max(1, fait) * (tot - fait))), 60)))
                        break
                    except Exception:
                        if not puce: raise
                        print("la puce video a refuse, je recommence sans elle"); fait = deja; rapide = False
                    finally:
                        for j in J: j.cancel()
                with open(os.path.join(T, "l.txt"), "w") as f: f.write("".join("file '%05d.mp4'\n" % i for i in range(len(J)) if os.path.exists(os.path.join(T, "%05d.mp4" % i))))
                f = sortie / ("%s %s.mp4" % (nom, fm.replace(":", "x"))); n = 2
                while f.exists(): f = sortie / ("%s %s (%d).mp4" % (nom, fm.replace(":", "x"), n)); n += 1
                if P and d.get("loudness", True):         # meme volume que les autres videos des applis
                    z = os.path.join(T, "son.wav")
                    if subprocess.run([rythme.FF, "-v", "error", "-y", "-i", str(son), "-af", "loudnorm=I=-14:TP=-1:LRA=11", "-ar", "48000", z]).returncode == 0: son = z
                r = subprocess.run([rythme.FF, "-v", "error", "-y", "-f", "concat", "-i", os.path.join(T, "l.txt"), "-i", str(son), "-map", "0:v", "-map", "1:a:0", "-c:v", "copy",
                                    "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", "%.3f" % (D / FPS), "-movflags", "+faststart", str(f)])
                if r.returncode: raise Erreur("L'assemblage final a échoué.")
                self.tache["fichier"] = str(f)
                if P: self.dire(.98, "Je prépare la miniature"); self.poster(d, f, son, sortie, nom)
        self.dire(1., "Export terminé")

    def _3d(self): return any(c["derriere"] or c["suivi"] or c.get("fond") == "personne" for c in self.p["calques"])

    # ------------------------------------------------------------ images
    def _une_fois(self, k, f, *a, pool=None, rang=1):
        with self.v:
            j = self.vifs.get(k)
            if j is None or (j.done() and j.exception()): j = self.vifs[k] = (pool or self.pool).submit(f, *a, rang=rang)
        try: return j.result()
        finally:
            with self.v: self.vifs.pop(k, None)

    def plan_rendu(self, i, cle, l, de=0, nb=None):
        with self.v:
            q = next((q for q in self.p["plans"] if q["id"] == i), None)
            if not q or self.cle(q) != cle: return None
            W, H = studio.dims(self.p["format"], l); a = (self.interne(q), copy.deepcopy(self.dedans(q)), W, H, self.reg())
        f = self.cache / ("%s-%d%s.plan" % (cle, l, "" if nb is None else "-%d-%d" % (de, nb)))
        if not f.exists():
            if any(c["derriere"] or c["suivi"] or c.get("fond") == "personne" for c in a[1]): incruste.preparer(lambda t: None)
            self._une_fois(str(f), studio.tache_plan, *a, str(f), de, nb, rang=0)
        os.utime(f); return f

    def image(self, n, l):
        with self.v:
            q = next((q for q in self.p["plans"] if q["a"] <= n < q["b"]), None)
            if not q: raise Erreur("Pas d'image ici.")
            W, H = studio.dims(self.p["format"], l); a = (self.interne(q), copy.deepcopy(self.dedans(q)), W, H, self.reg(), n)
        return self.vite.submit(studio.tache_image, *a, rang=0).result()

    def vignette_rush(self, i):
        r = self.rush(i)
        if not r: raise Erreur("Vidéo inconnue.")
        f = self.cache / ("r-%s.jpg" % empreinte(r["chemin"], r["taille"]))
        if not f.exists():
            t = f.with_suffix(".%s.jpg" % uuid.uuid4().hex[:4])
            subprocess.run([rythme.FF, "-v", "quiet", "-y", *(() if r["type"] == "image" else ("-ss", "%.2f" % (r["duree"] * .4))), "-i", r["chemin"], "-frames:v", "1", "-vf", (rushs.HDR if r["hdr"] and rushs._zscale() else "") + "scale=320:-2", str(t)])
            if not t.exists(): raise Erreur("Image illisible.")
            os.replace(t, f)
        return f

    def look_vignette(self, i):
        x = next((x for x in looks() if x["id"] == i), None)
        if not x: raise Erreur("Look inconnu.")
        W = [r for r in self.p["rushs"] if r["type"] == "video" and r["analyse"] >= 1][:1]; z = [(r["chemin"], r["duree"] * .35, r["hdr"], r["S"][int(len(r["S"]) * .35)][3], r["S"][int(len(r["S"]) * .35)][4], r["w"], r["h"]) for r in W]
        f = self.cache / ("w-%s.jpg" % empreinte(studio.VERSION, x, z))
        if not f.exists(): self._une_fois(str(f), studio.tache_look, dict(x, couleur=self.une_couleur(x.get("couleur"))), z, str(f), pool=self.vite, rang=2)
        return f

    def vignette_menu(self, i):
        art = next((a for c in menu() for a in c["articles"] if a["id"] == i), None)
        if not art: raise Erreur("Article inconnu.")
        if art["type"] == "composition":
            C = next(c for c in compositions() if c["id"] == art["valeur"]); L = []
            try: from moteur.compositions import placer; Z = placer(C, C.get("textes"), 200, 200)
            except Exception: Z = C["calques"]
            for z in Z:
                z = dict((T2.PRESETS.get(z.get("preset")) or {}) if z["genre"] == "texte" else {}, **z); j = z.get("texte_index")
                if j is not None and j < len(C.get("textes") or []): z.setdefault("texte", C["textes"][j])
                L.append(self.un_calque_libre(z))
            art = dict(art, calques=[z for z in L if z], fin=max(z["b"] for z in C["calques"]) * .92)
        pret = ICI / "moteur" / "vignettes" / (i + ".webp")            # objets, VFX et textes : vignettes livrees avec l'app
        if pret.exists(): return pret
        S = []
        for r in sorted((r for r in self.p["rushs"] if r["type"] == "video" and r["analyse"] >= 1), key=lambda r: -max(x[5] for x in r["S"]))[:2]:
            k = max(range(len(r["S"])), key=lambda k: r["S"][k][5] * 3 + r["S"][k][1] / 400.); x = r["S"][k]
            S.append((r["chemin"], min(k / r["F"], r["duree"] - .2), r["hdr"], x[3], x[4], r["w"], r["h"]))
        if len(S) == 1: S.append((S[0][0], (S[0][1] + r["duree"] * .45) % max(.3, r["duree"] - .3)) + S[0][2:])
        f = self.cache / ("m-%s.webp" % empreinte(studio.VERSION, i, S))
        if not f.exists(): self._une_fois(str(f), studio.tache_vignette, art, S, str(f), pool=self.vite, rang=2)
        return f

    def nouveau_calque(self, d):
        with self.v:
            g = d.get("genre")
            if g == "texte" and T2: d = dict({k: v for k, v in T2.PRESETS.get(d.get("preset"), {}).items() if k != "nom"}, **{k: v for k, v in d.items() if v is not None}); d["texte"] = d.get("texte") or "TON TEXTE"
            if d.get("b") and d.get("genre"):              # calque colle : on garde tous ses reglages
                a = int(borne(d.get("a"), 0, max(0, self.duree() - 5), 0)); c = self.un_calque(dict(d, id=None, a=a, b=a + max(4, int(borne(d["b"], 0, 1e7, 0)) - int(borne(d.get("a"), 0, 1e7, 0)))))
                if not c: raise Erreur("Calque inconnu.")
                return dict(c, boite=self.boite(c))
            t = d.get("texte") or dict(chrome="IMPACT", titre="Mon titre", neon="LA NUIT").get(g, "")
            a = int(borne(d.get("a"), 0, max(0, self.duree() - 5), 0))
            c = self.un_calque(dict(d, id=None, a=a, b=a + (min(75, studio.infos_vfx()[d["nom"]]["images"]) if g == "vfx" and d.get("nom") in studio.infos_vfx() else 125 if g in ("video", "image", "reglage", "forme", "spectre") else 50 if g == "texte" else dict(objet=40, chrome=40, titre=75, neon=30, intro=studio.nb_intro(d["nom"]) if g == "intro" and d.get("nom") in intros() else 75).get(g, 40)), texte=t, derriere=g in ("objet", "chrome"), suivi=g in ("objet", "chrome"), taille=d.get("taille", 1) if g == "texte" else 1 if g not in ("video", "image") else .6,
                                    x=.5, y=dict(titre=.5, forme=.5, spectre=.8 if d.get("forme") != "cercle" else .45, neon=.42, vfx=.5, intro=.45).get(g, d.get("y", .75) if g == "texte" else .5 if g in ("video", "image") else .35), cles={}))
            if not c: raise Erreur("Calque inconnu.")
            q = next((q for q in self.p["plans"] if q["a"] <= a < q["b"]), None)
            s = self.interne(q) if q else None; W, H = studio.dims(self.p["format"], 360)
        if s and g in ("objet", "chrome"):
            incruste.preparer(lambda t: None)
            c["x"], c["y"] = [round(v, 4) for v in self.vite.submit(studio.tache_place, s, c, W, H, a, rang=0).result()]
        return dict(c, boite=self.boite(c))

    def sous_titres(self, d):
        """une ligne = un calque, places sur les temps du morceau"""
        with self.v:
            T = [str(x).strip() for x in d.get("lignes") or [] if str(x).strip()][:400]; D = self.duree(); a = borne(d.get("a"), 0, D, 0); b = borne(d.get("b"), a + 5, max(D, a + 5), D)
            if not T: raise Erreur("Écris au moins une ligne.")
            m = self.p["musique"]; p = np.array([max(6, len(x)) for x in T], float); c = a + np.r_[0, np.cumsum(p / p.sum())] * (b - a)
            if m:
                P = m["temps"] * FPS; z = np.round((c - m["debut"] * FPS) / P) * P + m["debut"] * FPS
                if (np.diff(z) > 4).all(): c = np.clip(z, a, b)
            return [dict(q, a=int(c[i]), b=max(int(c[i]) + 4, int(c[i + 1]))) for i, x in enumerate(T) for q in [self.nouveau_calque(dict(genre="texte", preset=d.get("preset"), texte=x, a=int(c[i])))]]

    def preregles(self):
        try: M = json.loads((self.base / "preregles.json").read_text(encoding="utf-8"))
        except Exception: M = []
        k = lambda **c: c
        return [dict(id="d%d" % i, nom=n, style=s, force=f, couleur=c, fixe=True) for i, (n, s, f, c) in enumerate((
            ("Naturel", "naturel", 0., None), ("Punchy", "naturel", 0., k(contraste=28, saturation=22, nettete=25)), ("Nuit douce", "nuit", .45, None), ("Nuit forte", "nuit", .9, None), ("Froid ciné", "naturel", 0., k(temperature=-32, contraste=22, saturation=-14, ombres=-10, vignette=30)),
            ("Chaud", "naturel", 0., k(temperature=30, contraste=14, hautes=-12, saturation=8)), ("Délavé", "naturel", 0., k(contraste=-24, ombres=38, saturation=-26, grain=30)), ("Noir et blanc dur", "naturel", 0., k(saturation=-100, contraste=48, grain=35, vignette=35)), ("Rouge", "rouge", .8, None)))] + M

    def preregle(self, d, retirer=False):
        M = [q for q in self.preregles() if not q.get("fixe")]
        if retirer: M = [q for q in M if q["id"] != d.get("id")]
        else: M.append(dict(id=uuid.uuid4().hex[:8], nom=str(d.get("nom") or "Sans nom")[:40], style=d.get("style") if d.get("style") in STYLES else "naturel", force=borne(d.get("force"), 0, 1, 0.), couleur=self.une_couleur(d.get("couleur"))))
        (self.base / "preregles.json").write_text(json.dumps(M, ensure_ascii=False), encoding="utf-8"); return self.preregles()

    def _menage(self):
        """cache d'apercu limite a 4 Go"""
        while True:
            try:
                L = sorted((f for f in self.cache.iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime); T = sum(f.stat().st_size for f in L)
                for f in L:
                    if T < 4e9: break
                    T -= f.stat().st_size; f.unlink()
            except OSError: pass
            time.sleep(600)

    def fermer(self):
        E = [e for p in (self.pool, self.vite) for e in list((getattr(p, "_processes", None) or {}).values())]
        self.pool.shutdown(wait=False, cancel_futures=True); self.vite.shutdown(wait=False, cancel_futures=True)
        for e in E:
            try: e.terminate()
            except Exception: pass


TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp",
         ".jpg": "image/jpeg", ".ttf": "font/ttf", ".woff2": "font/woff2", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".json": "application/json"}


def multipart(flux, taille, limite, dossier):
    """lit un envoi de gros fichiers sans tout garder en memoire"""
    marque = b"\r\n--" + limite; buf = b"\r\n"; reste = taille; noms = []
    def lire():
        nonlocal buf, reste
        if reste <= 0: return False
        b = flux.read(min(1 << 20, reste)); reste -= len(b); buf += b
        return bool(b)
    while marque not in buf:
        if not lire(): return noms
    buf = buf.split(marque, 1)[1]
    while True:
        while b"\r\n\r\n" not in buf and not buf.startswith(b"--"):
            if not lire(): return noms
        if buf.startswith(b"--"):
            while lire(): buf = b""
            return noms
        tete, buf = buf.split(b"\r\n\r\n", 1)
        m = re.search(rb"filename\*=UTF-8''([^;\r\n]+)", tete)
        n = unquote(m.group(1).decode()) if m else (re.search(rb'filename="([^"]*)"', tete) or [b"", b""])[1].decode("utf8", "replace")
        n = os.path.basename(n.replace("\\", "/")).strip(". ")
        f = None
        if n:
            c = dossier / n; k = 2
            while c.exists(): c = dossier / ("%s %d%s" % (Path(n).stem, k, Path(n).suffix)); k += 1
            f = open(c, "wb")
        while marque not in buf:
            if len(buf) > len(marque):
                if f: f.write(buf[:-len(marque)])
                buf = buf[-len(marque):]
            if not lire(): break
        q = buf.split(marque, 1)
        if f: f.write(q[0]); f.close(); noms.append(str(c))
        buf = q[1] if len(q) > 1 else b"--"


class Requete(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    st = None
    def log_message(self, *a): pass

    def corps(self, b, t="application/json", code=200, garder=False):
        if not isinstance(b, bytes): b = json.dumps(b, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", t); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "private, max-age=86400" if garder else "no-store"); self.end_headers(); self.wfile.write(b)

    def fichier(self, f, garder=False):
        """avec requetes partielles : Safari en a besoin pour le son"""
        n = os.path.getsize(f); a, b = 0, n - 1; m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if m and (m[1] or m[2]):
            a = int(m[1]) if m[1] else max(0, n - int(m[2])); b = min(int(m[2]), n - 1) if m[1] and m[2] else n - 1
            if a >= n: self.send_response(416); self.send_header("Content-Range", "bytes */%d" % n); self.send_header("Content-Length", "0"); self.end_headers(); return
        self.send_response(206 if m else 200); self.send_header("Content-Type", TYPES.get(Path(f).suffix.lower(), "application/octet-stream")); self.send_header("Accept-Ranges", "bytes")
        if m: self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, n))
        self.send_header("Content-Length", str(b - a + 1)); self.send_header("Cache-Control", "private, max-age=86400" if garder else "no-cache"); self.end_headers()
        with open(f, "rb") as g:
            g.seek(a); r = b - a + 1
            while r > 0:
                d = memoryview(g.read(min(1 << 16, r)))
                if not d: break
                r -= len(d); essais = 0
                while d:                                   # macOS refuse parfois un envoi quand le reseau interne est plein : on attend un peu
                    try: d = d[self.connection.send(d):]; essais = 0
                    except OSError as e:
                        if e.errno not in (errno.ENOBUFS, errno.EAGAIN, errno.ENOMEM) or essais > 200: raise
                        essais += 1; time.sleep(.01)

    def permis(self):
        # seulement cette app : ni un site web, ni une autre machine
        h = (self.headers.get("Host") or "").rsplit(":", 1)[0]; o = self.headers.get("Origin")
        return h in ("127.0.0.1", "localhost") and (not o or urlparse(o).hostname in ("127.0.0.1", "localhost") and urlparse(o).port == self.server.server_port)

    def traiter(self, f):
        try:
            if not self.permis(): self.close_connection = True; return self.corps(dict(erreur="Refusé."), code=403)
            f()
        except (BrokenPipeError, ConnectionResetError): self.close_connection = True
        except Erreur as e: self.close_connection = True; self.corps(dict(erreur=str(e)), code=400)
        except Exception as e:
            import traceback; traceback.print_exc(); self.close_connection = True
            try: self.corps(dict(erreur="Ça n'a pas marché : %s" % e), code=500)
            except OSError: pass

    def do_GET(self): self.traiter(self.lire)
    def do_POST(self): self.traiter(self.ecrire)

    def lire(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}; s, c = self.st, u.path
        l = int(borne(q.get("l"), 180, 1080, 360))
        if c == "/api/etat": s.demarrage_reussi(); return self.corps(s.etat())
        if c == "/api/menu": return self.corps(dict(categories=menu()))
        if c == "/api/menu/vignette": return self.fichier(s.vignette_menu(q.get("id")), "v" in q)
        if c == "/api/vignette": return self.fichier(s.vignette_rush(q.get("rush")), True)
        if c == "/api/image": return self.corps(s.image(int(borne(q.get("f"), 0, 1e7, 0)), l), "image/jpeg")
        if c == "/api/plan":
            f = s.plan_rendu(q.get("id"), q.get("cle"), l, int(borne(q.get("de"), 0, 1e7, 0)), int(borne(q["n"], 1, 500, 75)) if "n" in q else None)
            return self.fichier(f, True) if f else self.corps(dict(erreur="Ce plan a changé."), code=409)
        if c == "/api/son":
            return self.fichier(s.mixer())
        if c == "/api/effet_son":
            if q.get("nom") not in sons_kit(): raise Erreur("Son inconnu.")
            return self.fichier(ICI / "moteur" / "sons" / (q["nom"] + ".wav"), True)
        if c == "/api/source": return self.fichier(s.source(q.get("rush"), q.get("s"), l), True)
        if c == "/api/sprite": return self.fichier(s.sprite(dict(id=q.get("id"), l=l)))
        if c == "/api/ia": return self.corps(s.ia())
        if c == "/api/ia_vignette": return self.fichier(s.ia_vignette(q.get("id"), q.get("n")), True)
        if c == "/api/bibliotheque": return self.corps(s.bibliotheque())
        if c == "/api/biblio_vignette": return self.fichier(s.biblio_vignette(q.get("id")), True)
        if c == "/api/biblio_son": return self.fichier(s.biblio_son(q.get("id")), True)
        if c == "/api/version": return self.corps(s.version())
        if c == "/api/zones": return self.corps(ZONES)
        if c == "/api/modeles": return self.corps(s.modeles())
        if c == "/api/modele_vignette": return self.fichier(s.modele_vignette(q.get("id")), True)
        if c == "/api/animations": return self.corps(dict(entree=V.ANIM, boucle=V.BOUCLES))
        if c == "/api/looks": return self.corps([dict(x, vignette="/api/look_vignette?id=" + x["id"]) for x in looks()])
        if c == "/api/look_vignette": return self.fichier(s.look_vignette(q.get("id")), True)
        if c == "/api/micro": return self.corps(dict(possible=s.micro_possible(), effets=[[k, v[0]] for k, v in VOIX.items()]))
        if c == "/api/luts": return self.corps(s.luts())
        if c == "/api/son_rush":
            r = s.rush(q.get("rush"))
            if not r or not r["audio"]: raise Erreur("Son inconnu.")
            return self.fichier(s.ecoute(r), True)
        if c == "/api/preregles": return self.corps(s.preregles())
        if c == "/api/polices": return self.corps([dict(id=i, nom=v[0], css="/api/police?id=" + i) for i, v in (T2.POLICES if T2 else {}).items()])
        if c == "/api/police":
            if not T2 or q.get("id") not in T2.POLICES: raise Erreur("Police inconnue.")
            return self.fichier(T2.POLICES[q["id"]][1], True)
        if c == "/api/tache": return self.corps(s.tache)
        if c == "/api/projets": return self.corps(s.projets())
        if c.startswith("/api/"): return self.corps(dict(erreur="Adresse inconnue."), code=404)
        R = (ICI / "interface").resolve(); f = (R / unquote(c).lstrip("/")).resolve()
        if f == R: f = R / "index.html"
        if R not in f.parents or not f.is_file(): return self.corps(b"Introuvable", "text/plain", 404)
        self.fichier(f)

    def ecrire(self):
        s, c = self.st, urlparse(self.path).path; n = int(self.headers.get("Content-Length") or 0)
        role = (parse_qs(urlparse(self.path).query).get("role") or [None])[0]
        if c == "/api/lut" and "json" in (self.headers.get("Content-Type") or ""):
            import shutil
            L = [Path(x) for x in json.loads(self.rfile.read(n) or b"{}").get("chemins", []) if str(x).lower().endswith(".cube") and os.path.isfile(x)]; d = s.base / "Luts"; d.mkdir(exist_ok=True)
            return self.corps(s.ajouter_luts([shutil.copyfile(x, d / x.name) for x in L if x.parent != d]))
        if c == "/api/lut":
            m = re.search(r'boundary="?([^";]+)', self.headers.get("Content-Type") or "")
            if not m: raise Erreur("Envoi illisible.")
            d = s.base / "Luts"; d.mkdir(exist_ok=True); return self.corps(s.ajouter_luts([f for f in multipart(self.rfile, n, m[1].encode(), d)]))
        if c == "/api/importer":
            m = re.search(r'boundary="?([^";]+)', self.headers.get("Content-Type") or "")
            if not m: raise Erreur("Envoi illisible.")
            if s.tache["genre"]: raise Erreur("Une autre tâche est déjà en cours.")
            d = s.dossier / "medias"; d.mkdir(parents=True, exist_ok=True)
            L = multipart(self.rfile, n, m[1].encode(), d)
            s.lancer("import", lambda: s.importer(L, role)); return self.corps({}, code=202)
        d = json.loads(self.rfile.read(n) or b"{}")
        if c == "/api/importer_chemins": L = [x for x in d.get("chemins", []) if os.path.isfile(x)]; s.lancer("import", lambda: s.importer(L, d.get("role"))); return self.corps({}, code=202)
        if c == "/api/transcrire": s.lancer("transcrire", lambda: s.transcrire(d)); return self.corps({}, code=202)
        if c == "/api/lut3d": return self.corps(s.lut3d(d), "application/octet-stream")
        if c == "/api/sprite": return self.fichier(s.sprite(d))
        if c == "/api/ia_retirer": return self.corps(s.ia_retirer(d))
        if c == "/api/ia_monter": s.lancer("ia_monter", lambda: s.ia_monter(d)); return self.corps({}, code=202)
        if c == "/api/ia_choisir": return self.corps(s.ia_choisir(d))
        if c == "/api/biblio_garder": return self.corps(s.biblio_garder(d))
        if c == "/api/biblio_poser": return self.corps(s.biblio_poser(d))
        if c == "/api/biblio_modifier": return self.corps(s.biblio_modifier(d))
        if c == "/api/biblio_retirer": return self.corps(s.biblio_retirer(d))
        if c == "/api/maj_verifier": return self.corps(s.maj_verifier())
        if c == "/api/mise_a_jour": s.lancer("maj", s.mise_a_jour); return self.corps({}, code=202)
        if c == "/api/modele": return self.corps(s.modele_garder(d))
        if c == "/api/modele_retirer": return self.corps(s.modele_retirer(d))
        if c == "/api/modele_appliquer": s.lancer("modele", lambda: s.modele_appliquer(d)); return self.corps({}, code=202)
        if c == "/api/suivre":
            if d.get("retirer"): return self.corps(s.suivi_retirer(d))
            s.lancer("suivi", lambda: s.suivre(d)); return self.corps({}, code=202)
        if c == "/api/cadrage_auto": return self.corps(s.cadrage_auto(d))
        if c == "/api/silences": return self.corps(s.silences(d))
        if c == "/api/composition": return self.corps(s.composition(d))
        if c == "/api/micro":
            if d.get("debut"): return self.corps(s.micro_debut())
            if d.get("fin"): s.lancer("voix", lambda: s.micro_fin(int(borne(d.get("a"), 0, 1e7, 0)))); return self.corps({}, code=202)
            return self.corps(s.micro_annuler())
        if c == "/api/figer": return self.corps(s.figer(d))
        if c == "/api/separer_sons": return self.corps(s.separer_tout())
        if c == "/api/extraire_son": return self.corps(s.extraire_son(d))
        if c == "/api/auto": s.lancer("montage", lambda: s.auto(d)); return self.corps({}, code=202)
        if c == "/api/exporter": s.lancer("export", lambda: s.exporter(d)); return self.corps({}, code=202)
        if c == "/api/projet": return self.corps(s.modifier(d))
        if c == "/api/musique": return self.corps(s.musique_retirer() if d.get("retirer") else s.regler_musique(d))
        if c == "/api/journal": print("Page : %s" % str(d.get("texte"))[:900].replace("\n", " | "), flush=True); return self.corps(dict(ok=True))
        if c == "/api/plan_ajouter": return self.corps(s.ajouter_plan(d))
        if c == "/api/nettoyer": return self.corps(s.nettoyer(d.get("quoi") or []))
        if c == "/api/sous_titres": return self.corps(s.sous_titres(d))
        if c == "/api/preregle": return self.corps(s.preregle(d))
        if c == "/api/preregle_retirer": return self.corps(s.preregle(d, True))
        if c == "/api/calque": return self.corps(s.nouveau_calque(d))
        if c == "/api/retirer":
            with s.v:
                s.p["rushs"] = [r for r in s.p["rushs"] if r["id"] != d.get("rush")]; s.p["plans"] = s.valider_plans([q for q in s.p["plans"] if s.p["musique"] or q["rush"] != d.get("rush")]); s.p["calques"] = [c for c in map(s.un_calque, s.p["calques"]) if c]; s.p["sons"] = [x for x in map(s.un_son, s.p["sons"]) if x]; s.p["plans"] = s.valider_plans(s.p["plans"]); s.garder()
            return self.corps(s.etat())
        if c in ("/api/nouveau", "/api/ouvrir"):
            if s.tache["genre"]: raise Erreur("Attends la fin de la tâche en cours.")
            return self.corps(s.nouveau() if c == "/api/nouveau" else s.ouvrir(d.get("id")))
        if c == "/api/montrer":
            f = s.tache.get("fichier")
            if f and os.path.exists(f) and sys.platform == "darwin": subprocess.Popen(["open", "-R", f])
            return self.corps({})
        self.corps(dict(erreur="Adresse inconnue."), code=404)


def demarrer(port=0, donnees=None):
    st = Studio(donnees or Path.home() / "Library" / "Application Support" / "Impact Studio")
    threading.Thread(target=lambda: setattr(st, "_puce", V.puce()), daemon=True).start()          # sans bloquer l'ouverture
    R = type("R", (Requete,), dict(st=st))
    try: s = ThreadingHTTPServer(("127.0.0.1", port), R)
    except OSError: s = ThreadingHTTPServer(("127.0.0.1", 0), R)          # port deja pris
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    def arreter(): s.shutdown(); s.server_close(); st.fermer()
    return s.server_port, arreter


if __name__ == "__main__":
    p, fin = demarrer(int(sys.argv[1]) if len(sys.argv) > 1 else 8765, sys.argv[2] if len(sys.argv) > 2 else None)
    print("http://127.0.0.1:%d" % p, flush=True)
    import signal
    def stop(*_): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    try:
        while True: time.sleep(3600)
    except KeyboardInterrupt: fin()
