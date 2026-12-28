"""Regarde les rushs : nettete, mouvement, visages, coupes internes, prises playback."""
import functools, re, subprocess, sys
import numpy as np, cv2
from .rythme import FF, caler

VID = (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mts")
CONFIANCE = 7.0
MAC = sys.platform == "darwin"


def infos(ch):
    s = subprocess.run([FF, "-hide_banner", "-i", str(ch)], stderr=subprocess.PIPE, stdout=subprocess.PIPE).stderr.decode("utf8", "replace")
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", s)
    v = next((l for l in s.splitlines() if "Video:" in l and "attached pic" not in l), None)
    if not d or not v:
        return None
    w, h = map(int, re.search(r"[ ,](\d{2,5})x(\d{2,5})", v).groups())
    r = re.search(r"rotation of (-?[\d.]+)", s) or re.search(r"rotate\s*:\s*(-?\d+)", s)
    if r and int(abs(float(r.group(1)))) % 180 == 90:
        w, h = h, w
    return dict(duree=int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)), w=w, h=h,
                audio="Audio:" in s, hdr="arib-std-b67" in v or "smpte2084" in v)


HDR = "zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,"


@functools.lru_cache(1)
def _zscale():
    return b" zscale " in subprocess.run([FF, "-hide_banner", "-filters"], stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def lecteur(ch, t, n, w, h, filtre, fps, hdr=False, fin=True):
    """Generateur d'images BGR w x h."""
    pre = (HDR if _zscale() else "format=yuv420p,eq=contrast=1.25:saturation=1.3,") if hdr else ""
    p = subprocess.Popen([FF, "-v", "quiet"] + (["-hwaccel", "videotoolbox"] if MAC else []) + ["-ss", "%.4f" % max(0, t), "-i", str(ch), "-an", "-sn", "-vf",
                          pre + "fps=%g," % fps + filtre, "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         stdout=subprocess.PIPE, bufsize=w * h * 3)
    der = None
    try:
        for _ in range(n):
            b = p.stdout.read(w * h * 3)
            if len(b) == w * h * 3:
                der = np.frombuffer(b, np.uint8).reshape(h, w, 3)
            elif der is None:
                if not fin or t <= 0: return
                for der in lecteur(ch, max(0, t - .6), int(.6 * fps) + 1, w, h, filtre, fps, hdr, False): pass       # au bord de la fin : on tient la derniere image
                if der is None: return
            yield der
    finally:
        p.stdout.close(); p.kill(); p.wait()


def analyser(ch, Bm):
    i = infos(ch)
    if not i or i["duree"] < .6:
        return None
    F = 5 if i["duree"] < 40 else 3 if i["duree"] < 150 else 2
    w = 320 if i["w"] >= i["h"] else 180
    h = int(round(w * i["h"] / i["w"] / 2)) * 2
    face = None
    try:
        face = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml")
    except Exception:
        pass
    S, coupes, avant, hist0 = [], [], None, None
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    centre = np.exp(-(((xx / w - .5) / .5) ** 2 + ((yy / h - .5) / .6) ** 2))
    vis = None
    for k, f in enumerate(lecteur(ch, 0, int(i["duree"] * F), w, h, "scale=%d:%d" % (w, h), F, i["hdr"])):
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        hi = cv2.calcHist([f], [0, 1, 2], None, [6, 6, 6], [0, 256] * 3); hi /= hi.sum()
        mouv = 0.
        carte = np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (3, 3), 0), cv2.CV_32F))
        if avant is not None:
            df = cv2.absdiff(g, avant); mouv = float(df.mean())
            if cv2.compareHist(hi, hist0, cv2.HISTCMP_BHATTACHARYYA) > .42 and mouv > 14:
                coupes.append(k / F)
            carte = carte + 2.5 * df.astype(np.float32)
        carte = cv2.blur(carte, (w // 8, h // 8)) * centre
        carte = np.maximum(carte - np.percentile(carte, 75), 0)
        s = carte.sum() + 1e-6
        cx, cy = float((carte * xx).sum() / s / w), float((carte * yy).sum() / s / h)
        if face is not None and k % 2 == 0:
            r = face.detectMultiScale(cv2.equalizeHist(g), 1.15, 5, minSize=(w // 14, w // 14))
            vis = None
            if len(r):
                x, y, a, b = max(r, key=lambda q: q[2] * q[3])
                vis = ((x + a / 2) / w, (y + b / 2) / h, a / w)
        S.append((float(carte.max() and cv2.Laplacian(g, cv2.CV_32F).var()), float(g.mean()), mouv, vis[0] if vis else cx,
                  vis[1] if vis else cy, vis[2] if vis else 0., float(np.percentile(g, 98))))
        avant, hist0 = g, hi
    if len(S) < 2:
        return None
    S = np.array(S, np.float32)
    cal, conf = (None, 0.)
    if i["audio"] and Bm is not None:
        cal, conf = caler(Bm, ch)
    i.update(chemin=str(ch), F=F, S=S.tolist(), coupes=coupes, calage=cal if conf >= CONFIANCE else None, confiance=conf,
             noir=float(np.median(S[:, 1])), blanc=float(np.median(S[:, 6])))
    return i
