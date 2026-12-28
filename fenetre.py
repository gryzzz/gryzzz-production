"""Gryzzz Production : la fenêtre Mac. Lance le serveur local puis l'affiche (pywebview 6)."""
import multiprocessing
import os
import sys

# Rien de lourd ici : les processus de calcul (mode spawn) relisent ce fichier au démarrage.
NOM = "Gryzzz Production"
MAISON = os.path.expanduser("~")
SUPPORT = os.environ.get("IMPACT_STUDIO_SUPPORT") or os.path.join(MAISON, "Library", "Application Support", "Impact Studio")  # ancien nom : garde les projets
JOURNAL = os.environ.get("IMPACT_STUDIO_JOURNAL") or os.path.join(MAISON, "Library", "Logs", NOM + ".log")
DONNEES = os.path.join(SUPPORT, "projets")
VERROU = os.path.join(SUPPORT, "instance.verrou")
ICI = os.path.dirname(os.path.abspath(__file__))
FOND = "#050705"
TYPES = {
    "videos": "Vidéos (*.mp4;*.mov;*.m4v;*.avi;*.mkv;*.webm;*.mts;*.m2ts;*.3gp;*.png;*.jpg;*.jpeg;*.webp;*.heic)",
    "lut": "Couleurs LUT (*.cube)",
    "tout": "Vidéos, images et sons (*.mp4;*.mov;*.m4v;*.webm;*.mkv;*.png;*.jpg;*.jpeg;*.webp;*.heic;*.mp3;*.wav;*.m4a;*.aac;*.aif;*.aiff;*.flac)",
    "son": "Musique (*.mp3;*.wav;*.m4a;*.aac;*.flac;*.aif;*.aiff;*.ogg;*.opus)",
}
ATTENTE = """<!doctype html><meta charset=utf-8><style>
html,body{height:100%;margin:0;background:#050705;color:#a9b8a4;font:500 15px -apple-system,sans-serif}
body{display:grid;place-content:center;justify-items:center;gap:22px}
i{width:180px;height:3px;border-radius:2px;background:linear-gradient(90deg,#3c8d14,#9bf55a);animation:p 1.1s ease-in-out infinite alternate}
@keyframes p{from{transform:scaleX(.15)}to{transform:scaleX(1)}}</style><i></i><div>Le studio s'allume…</div>"""


class Pont:
    """Ce que l'interface peut appeler : window.pywebview.api.choisir("videos"|"son")."""

    def __init__(self):
        self._fenetre = None  # le _ empêche pywebview de l'exposer

    def choisir(self, genre="videos"):
        import webview
        choix = self._fenetre.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True, file_types=(TYPES.get(genre, TYPES["videos"]),))
        return [str(c) for c in choix or ()]

    def relancer(self):
        """apres une mise a jour : on ferme, puis on rouvre"""
        import subprocess
        app = os.path.join(MAISON, "Applications", NOM + ".app")
        if sys.platform == "darwin" and os.path.isdir(app):
            subprocess.Popen(["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.3; done; /usr/bin/open "$2"', "relance", str(os.getpid()), app], start_new_session=True)
            self._fenetre.destroy()

    def rugir(self):
        """Si la fenêtre refuse de jouer un son sans clic, macOS le joue."""
        import subprocess
        son = os.path.join(ICI, "interface", "img", "rugissement.mp3")
        if sys.platform == "darwin" and os.path.exists(son):
            subprocess.Popen(["/usr/bin/afplay", "-v", "0.7", son])


def ouvrir_journal():
    """Tout ce qui s'affiche (y compris ffmpeg et les processus de calcul) va dans le journal."""
    os.makedirs(os.path.dirname(JOURNAL), exist_ok=True)
    if os.path.exists(JOURNAL) and os.path.getsize(JOURNAL) > 2_000_000:
        os.replace(JOURNAL, JOURNAL + ".ancien")
    fd = os.open(JOURNAL, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.dup2(fd, 1)
    os.dup2(fd, 2)
    os.close(fd)
    sys.stdout = os.fdopen(1, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)
    sys.stderr = os.fdopen(2, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)
    import faulthandler
    import logging
    import platform
    import time
    faulthandler.enable(sys.stderr)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    print("\n=== %s %s | Python %s | macOS %s %s" % (NOM, time.strftime("%Y-%m-%d %H:%M:%S"),
          platform.python_version(), platform.mac_ver()[0], platform.machine()))


def alerte(texte):
    """Message natif. Le texte passe en argument, jamais dans le code du script."""
    import subprocess
    script = ('on run argv', 'activate',
              'set r to display dialog (item 1 of argv) with title (item 2 of argv) '
              'buttons {"Voir le journal", "OK"} default button "OK" with icon stop',
              'if button returned of r is "Voir le journal" then do shell script "/usr/bin/open -t " & quoted form of (item 3 of argv)',
              'end run')
    commande = ["/usr/bin/osascript"]
    for ligne in script:
        commande += ["-e", ligne]
    try:
        subprocess.run(commande + [texte, NOM, JOURNAL], timeout=600)
    except Exception as e:
        print("Alerte impossible :", e, "|", texte)


# ---------- une seule instance ----------
def prendre_verrou():
    """Renvoie le fichier verrouillé, ou None si l'app tourne déjà. Le système libère le verrou même après un plantage."""
    import fcntl
    os.makedirs(SUPPORT, exist_ok=True)
    f = open(os.open(VERROU, os.O_RDWR | os.O_CREAT, 0o600), "r+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except BlockingIOError:
        f.close()
        return None


def ecouter(verrou, montrer):
    """Une 2e ouverture envoie le jeton ici, et la première fenêtre revient devant."""
    import secrets
    import socket
    import threading
    jeton = secrets.token_hex(16)
    prise = socket.create_server(("127.0.0.1", 0))
    verrou.seek(0)
    verrou.truncate()
    verrou.write("%d %s" % (prise.getsockname()[1], jeton))
    verrou.flush()

    def boucle():
        while True:
            try:
                c, _ = prise.accept()
            except OSError:
                return
            with c:
                try:
                    c.settimeout(2)
                    if secrets.compare_digest(c.recv(64), jeton.encode()):
                        montrer()
                        c.sendall(b"ok")
                except Exception as e:
                    print("Rappel de la fenêtre :", e)
    threading.Thread(target=boucle, daemon=True).start()


def rappeler_premiere():
    import socket
    import time
    for _ in range(20):  # la première est peut-être en train de démarrer
        try:
            with open(VERROU) as f:
                port, jeton = f.read().split()
            with socket.create_connection(("127.0.0.1", int(port)), 1) as c:
                c.sendall(jeton.encode())
                c.settimeout(5)
                if c.recv(2) == b"ok":
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(0.25)
    return False


# ---------- arrêt ----------
def descendants():
    """Processus lancés par l'app (calcul, ffmpeg), enfants des enfants compris."""
    import subprocess
    p = subprocess.Popen(["ps", "-axo", "pid=,ppid="], stdout=subprocess.PIPE, text=True)
    sortie = p.communicate(timeout=5)[0]
    enfants = {}
    for ligne in sortie.splitlines():
        pid, parent = map(int, ligne.split())
        if pid != p.pid:
            enfants.setdefault(parent, []).append(pid)
    trouves, file = [], [os.getpid()]
    while file:
        for pid in enfants.get(file.pop(), []):
            trouves.append(pid)
            file.append(pid)
    return trouves


class Arret:
    """Arrête le serveur puis tous les processus enfants, une seule fois, en 5 s au plus."""

    def __init__(self):
        import threading
        self.serveur = None
        self.demande = threading.Event()
        self._cle = threading.Lock()
        self._fait = False

    def __call__(self):
        import signal
        import threading
        import time
        self.demande.set()
        with self._cle:
            if self._fait:
                return
            self._fait = True
            try:
                avant = descendants()  # avant l'arrêt : un petit-enfant orphelin n'est plus retrouvable après
            except Exception:
                avant = []
            if self.serveur:
                t = threading.Thread(target=self._arreter_serveur, daemon=True)
                t.start()
                t.join(3)
            try:
                encore = set(descendants())
            except Exception:
                encore = set()
            cibles = [p for p in dict.fromkeys(avant + list(encore)) if p in encore or self._a_nous(p)]
            for sig, delai in ((signal.SIGTERM, 1.0), (signal.SIGKILL, 0)):
                for pid in cibles:
                    try:
                        os.kill(pid, sig)
                    except OSError:
                        pass
                fin = time.time() + delai
                while cibles and time.time() < fin:
                    cibles = [p for p in cibles if self._vivant(p)]
                    time.sleep(0.05)
            print("Arrêt propre.")

    def _arreter_serveur(self):
        try:
            self.serveur()
        except Exception as e:
            print("Arrêt du serveur :", e)

    @staticmethod
    def _a_nous(pid):
        """Orphelin relevé juste avant : on vérifie que c'est bien encore un processus de l'app."""
        import subprocess
        try:
            c = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout
        except Exception:
            return False
        return "ffmpeg" in c or "multiprocessing" in c

    @staticmethod
    def _vivant(pid):
        try:
            if os.waitpid(pid, os.WNOHANG)[0] == pid:
                return False
        except OSError:
            pass
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


# ---------- macOS ----------
def habiller_mac():
    """Nom dans la barre des menus (le programme réel est Python). À faire avant webview.start."""
    if sys.platform != "darwin":
        return
    try:
        from Foundation import NSBundle, NSProcessInfo
        b = NSBundle.mainBundle()
        for infos in (b.localizedInfoDictionary(), b.infoDictionary()):
            if infos is not None:
                infos["CFBundleName"] = NOM
        NSProcessInfo.processInfo().setProcessName_(NOM)
    except Exception as e:
        print("Nom de l'app :", e)


def sur_fil_principal(action):
    from PyObjCTools import AppHelper
    AppHelper.callAfter(action)


def barre_sombre():
    if sys.platform != "darwin":
        return

    def action():
        import AppKit
        AppKit.NSApp.setAppearance_(AppKit.NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua"))
    sur_fil_principal(action)


def taille(webview):
    """1440x900, ou moins si l'écran est plus petit (MacBook 13 pouces)."""
    try:
        e = webview.screens[0]
        return max(1100, min(1440, int(e.width))), max(700, min(900, int(e.height) - 90))
    except Exception:
        return 1440, 900


def principal():
    ouvrir_journal()
    verrou = prendre_verrou()
    if verrou is None:
        if not rappeler_premiere():
            alerte("Gryzzz Production est déjà ouvert, mais il ne répond pas.\n\n"
                   "Force-le à quitter (menu Pomme > Forcer à quitter), puis rouvre-le.")
        return 0

    import signal
    import threading
    import traceback
    import webview

    habiller_mac()
    pont, arret = Pont(), Arret()
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    larg, haut = taille(webview)
    fenetre = webview.create_window(NOM, html=ATTENTE, js_api=pont, width=larg, height=haut,
                                    min_size=(1100, 700), background_color=FOND, text_select=False)
    pont._fenetre = fenetre
    # Cmd+Q termine l'app sans revenir de webview.start() : tout l'arrêt se fait donc dans « closing ».
    fenetre.events.closing += lambda: arret()

    def montrer():
        fenetre.restore()
        fenetre.show()
        if sys.platform == "darwin":
            def action():
                import AppKit
                AppKit.NSApp.unhide_(None)
                AppKit.NSApp.activateIgnoringOtherApps_(True)
            sur_fil_principal(action)

    ecouter(verrou, montrer)
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=fenetre.destroy).start())
    echec = []

    def allumer():
        try:
            barre_sombre()
            if ICI not in sys.path:
                sys.path.insert(0, ICI)
            os.makedirs(DONNEES, exist_ok=True)
            from serveur import demarrer
            port, arreter = demarrer(port=47823, donnees=DONNEES)
            arret.serveur = arreter
            if arret.demande.is_set():  # fenêtre fermée pendant le démarrage
                arreter()
                return
            print("Serveur : http://127.0.0.1:%d" % port)
            fenetre.load_url("http://127.0.0.1:%d/" % port)
        except BaseException as e:
            traceback.print_exc()
            if arret.demande.is_set():
                return
            echec.append(e)
            alerte("Gryzzz Production n'a pas pu démarrer.\n\n%s : %s\n\n"
                   "Relance Installer.command pour réparer. Tes projets ne risquent rien." % (type(e).__name__, str(e)[:300]))
            fenetre.destroy()

    webview.start(allumer, private_mode=False, storage_path=os.path.join(SUPPORT, "fenetre"),
                  icon=os.path.join(ICI, "mac", "icone.png"),
                  localization={"global.quitConfirmation": "Quitter Gryzzz Production ?", "global.quit": "Quitter",
                                "global.cancel": "Annuler", "global.ok": "OK"})
    arret()
    return 1 if echec else 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    multiprocessing.set_start_method("spawn", force=True)
    code = 1
    try:
        code = principal()
    except BaseException as erreur:
        import traceback
        traceback.print_exc()
        alerte("Gryzzz Production n'a pas pu démarrer.\n\n%s : %s\n\n"
               "Relance Installer.command pour réparer. Tes projets ne risquent rien."
               % (type(erreur).__name__, str(erreur)[:300]))
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)  # ne pas attendre un fil de calcul oublié
