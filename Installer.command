#!/bin/bash
# Gryzzz Production : installation sur Mac (puce Apple, macOS 13 ou plus).
# Dans le Terminal : écrire « bash » puis un espace, glisser ce fichier, touche Entrée.
# Compatible bash 3.2. Ne demande jamais de mot de passe et ne touche jamais aux projets.
set -u
umask 022
unset PYTHONPATH PYTHONHOME PIP_REQUIRE_VIRTUALENV PIP_TARGET PIP_PREFIX PIP_USER
export PYTHONUTF8=1 PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1

NOM="Gryzzz Production"
VIEUX="Impact Studio"          # ancien nom : son dossier garde les projets
IDENT="local.impactstudio.app"
VERSION="4.0.1"
SUPPORT="$HOME/Library/Application Support/$VIEUX"
APPS="$HOME/Applications"
APP="$APPS/$NOM.app"
CODE="$SUPPORT/application"

# Python autonome officiel (astral-sh/python-build-standalone), le même pour tout le monde.
PY_VERSION="3.12.16"
PY_DATE="20261215"
PY_SHA="608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255"
PY_ARCHIVE="cpython-$PY_VERSION%2B$PY_DATE-aarch64-apple-darwin-install_only_stripped.tar.gz"
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PY_DATE/$PY_ARCHIVE"
PY_DOSSIER="$SUPPORT/python-$PY_VERSION-$PY_DATE"

if [ -t 1 ]; then C=$'\033[36m'; V=$'\033[32m'; R=$'\033[31m'; Z=$'\033[0m'; else C=""; V=""; R=""; Z=""; fi
etape() { printf '\n%s[%s/5]%s %s\n' "$C" "$1" "$Z" "$2"; }
ok()    { printf '      %s✓%s %s\n' "$V" "$Z" "$1"; }
info()  { printf '      %s\n' "$1"; }
echec() { printf '\n%s✗ %s%s\n  Tes projets sont intacts. Tu peux relancer ce fichier.\n' "$R" "$1" "$Z" >&2; exit 1; }

TMP=""
ENV_EN_COURS=""
nettoyer() {
  [ -n "$TMP" ] && rm -rf "$TMP"
  [ -n "$ENV_EN_COURS" ] && rm -rf "$ENV_EN_COURS"
  return 0
}
trap nettoyer EXIT
trap 'printf "\nInstallation arrêtée.\n" >&2; exit 130' INT TERM HUP

printf '%sGryzzz Production%s : installation\n' "$C" "$Z"

# ---------------------------------------------------------------- 1. le Mac
etape 1 "Je vérifie ton Mac"
[ "$(uname -s)" = "Darwin" ] || echec "Cette installation est faite pour un Mac."
[ "$(id -u)" != "0" ] || echec "Relance sans sudo."
# Un Terminal ouvert avec Rosetta se dit « x86_64 » : sysctl donne la vraie puce.
[ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] ||
  echec "Gryzzz Production demande un Mac avec puce Apple (M1 ou plus récent). Les Mac Intel ne sont pas pris en charge."
MACOS="$(/usr/bin/sw_vers -productVersion)"
MAJEUR="${MACOS%%.*}"
case "$MAJEUR" in ''|*[!0-9]*) echec "Version de macOS illisible : $MACOS";; esac
[ "$MAJEUR" -ge 13 ] || echec "Il faut macOS 13 ou plus (ici : $MACOS). Mets ton Mac à jour, puis relance."

ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)" || echec "Je ne trouve pas le dossier de l'app."
for f in serveur.py atelier.py suite.py bassin.py fenetre.py moteur interface mac/exigences.txt mac/Icone.icns; do
  [ -e "$ICI/$f" ] || echec "Il manque « $f » à côté de ce fichier. Laisse Installer.command dans son dossier d'origine, décompressé."
done
case "$ICI/" in "$SUPPORT/"*|"$APP/"*) echec "Lance plutôt le fichier du dossier que tu as téléchargé.";; esac

mkdir -p "$SUPPORT" "$APPS" || echec "Impossible d'écrire dans ton dossier personnel."
TMP="$(mktemp -d "$SUPPORT/.installation.XXXXXX")" || echec "Impossible de créer un dossier temporaire."
LIBRE="$(df -Pk "$SUPPORT" | awk 'NR==2 {print $4}')"
case "$LIBRE" in ''|*[!0-9]*) LIBRE=99999999;; esac
[ "$LIBRE" -ge 2000000 ] || echec "Il faut 2 Go libres sur le disque."
ok "macOS $MACOS, puce Apple"

# ---------------------------------------------------------------- 2. Python
bon_python() { # $1 = programme ; versions pour lesquelles tous les modules existent
  "$1" -c 'import sys, platform, venv, ensurepip, ssl
sys.exit(0 if sys.version_info[:2] in ((3, 12), (3, 13)) and platform.machine() == "arm64" else 1)' >/dev/null 2>&1
}

python_autonome() {
  PY="$PY_DOSSIER/bin/python3.12"
  if [ -x "$PY" ] && bon_python "$PY"; then ok "Python $PY_VERSION déjà là"; return 0; fi
  info "Téléchargement de Python $PY_VERSION"
  /usr/bin/curl --fail --location --proto '=https' --retry 3 --connect-timeout 20 --progress-bar \
    -o "$TMP/python.tar.gz" "$PY_URL" || { info "Téléchargement impossible."; return 1; }
  local somme
  somme="$(/usr/bin/shasum -a 256 "$TMP/python.tar.gz" | awk '{print $1}')"
  [ "$somme" = "$PY_SHA" ] || echec "Le fichier Python reçu est abîmé ou modifié (somme SHA-256 différente). Je ne l'utilise pas."
  mkdir "$TMP/py" && /usr/bin/tar -xzf "$TMP/python.tar.gz" -C "$TMP/py" || { info "Archive illisible."; return 1; }
  bon_python "$TMP/py/python/bin/python3.12" || { info "Ce Python ne démarre pas sur ce Mac."; return 1; }
  rm -rf "$PY_DOSSIER"
  mv "$TMP/py/python" "$PY_DOSSIER" || return 1
  ok "Python $PY_VERSION installé (réservé à Gryzzz Production)"
}

python_du_mac() { # secours. /usr/bin/python3 est évité : il ouvre une fenêtre d'installation d'Xcode.
  local v p
  for v in 3.12 3.13; do
    for p in "/opt/homebrew/bin/python$v" "/opt/homebrew/opt/python@$v/bin/python$v" \
             "/Library/Frameworks/Python.framework/Versions/$v/bin/python$v" \
             "$HOME/.pyenv/shims/python$v" "$HOME/.local/bin/python$v"; do
      if [ -x "$p" ] && bon_python "$p"; then
        PY="$("$p" -c 'import sys; print(sys.executable)')"
        ok "J'utilise le Python $v de ton Mac"
        return 0
      fi
    done
  done
  return 1
}

etape 2 "Python"
PY=""
python_autonome || python_du_mac || echec "Python n'a pas pu être téléchargé. Vérifie ta connexion Internet."

# ---------------------------------------------------------------- 3. modules
etape 3 "Les modules (image, vidéo, fenêtre)"
cp "$ICI/mac/exigences.txt" "$TMP/exigences.txt" || echec "Liste des modules illisible."
if [ "$MAJEUR" -lt 14 ]; then
  sed 's/^onnxruntime==.*/onnxruntime==1.23.2/' "$TMP/exigences.txt" > "$TMP/e2" && mv "$TMP/e2" "$TMP/exigences.txt"
fi
# Le nom de l'environnement dépend de Python et de la liste : rien à refaire si rien n'a changé.
EMPREINTE="$( { printf '%s\n' "$PY"; cat "$TMP/exigences.txt"; } | /usr/bin/shasum -a 256 | cut -c1-12)"
ENV_NOM="modules-$EMPREINTE"
ENV="$SUPPORT/$ENV_NOM"
IMPORTS='import numpy, PIL.Image, cv2, onnxruntime, imageio_ffmpeg, webview, bottle, proxy_tools, objc, AppKit, WebKit, Quartz, Security, UniformTypeIdentifiers; imageio_ffmpeg.get_ffmpeg_exe()'
if [ -f "$ENV/.complet" ] && "$ENV/bin/python" -c "$IMPORTS" >/dev/null 2>&1; then
  ok "Déjà installés"
else
  info "Environ 170 Mo à télécharger la première fois."
  rm -rf "$ENV"
  ENV_EN_COURS="$ENV"
  "$PY" -m venv "$ENV" > "$TMP/venv.log" 2>&1 || { tail -n 5 "$TMP/venv.log" >&2; echec "Impossible de préparer Python."; }
  # Seulement des modules déjà compilés, sauf proxy_tools (un petit fichier Python publié sans wheel).
  "$ENV/bin/python" -m pip install --no-deps --only-binary :all: --no-binary proxy_tools --retries 5 \
    -r "$TMP/exigences.txt" 2>"$TMP/pip.log" | awk '/^Collecting/ {printf "      · %s\n", $2; fflush()}'
  [ "${PIPESTATUS[0]}" = "0" ] || { tail -n 8 "$TMP/pip.log" >&2; echec "Un module n'a pas pu être installé. Vérifie ta connexion Internet."; }
  info "Vérification (peut prendre une minute)"
  "$ENV/bin/python" -c "$IMPORTS" > "$TMP/imports.log" 2>&1 || { tail -n 5 "$TMP/imports.log" >&2; echec "Un module ne démarre pas sur ce Mac."; }
  : > "$ENV/.complet"
  ENV_EN_COURS=""
  ok "Modules installés"
fi

# ---------------------------------------------------------------- 4. l'app
etape 4 "Je fabrique l'app"
NCODE="$TMP/application"
mkdir "$NCODE" || echec "Impossible de préparer l'app."
for f in "$ICI"/*; do
  case "${f##*/}" in
    Installer.command|CONTRAT.md|__pycache__|projets|donnees|tests|*.log) continue;;
  esac
  cp -R "$f" "$NCODE/" || echec "Copie impossible : ${f##*/}"
done
find "$NCODE" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$NCODE" -name .DS_Store -type f -exec rm -f {} +
"$ENV/bin/python" -m compileall -q "$NCODE" >/dev/null 2>&1

NAPP="$TMP/$NOM.app"
mkdir -p "$NAPP/Contents/MacOS" "$NAPP/Contents/Resources" || echec "Impossible de préparer l'app."
cat "$ICI/mac/Icone.icns" > "$NAPP/Contents/Resources/Icone.icns" || echec "Icône illisible."
printf 'APPL????' > "$NAPP/Contents/PkgInfo"
cat > "$NAPP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>$NOM</string>
  <key>CFBundleDisplayName</key><string>$NOM</string>
  <key>CFBundleIdentifier</key><string>$IDENT</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>ImpactStudio</string>
  <key>CFBundleIconFile</key><string>Icone</string>
  <key>CFBundleDevelopmentRegion</key><string>fr</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.video</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>LSRequiresNativeExecution</key><true/>
  <key>LSMultipleInstancesProhibited</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>NSDesktopFolderUsageDescription</key><string>Pour ouvrir tes vidéos et ta musique.</string>
  <key>NSDocumentsFolderUsageDescription</key><string>Pour ouvrir tes vidéos et ta musique.</string>
  <key>NSDownloadsFolderUsageDescription</key><string>Pour ouvrir tes vidéos et ta musique.</string>
  <key>NSMicrophoneUsageDescription</key><string>Pour enregistrer ta voix sur ton montage.</string>
  <key>NSRemovableVolumesUsageDescription</key><string>Pour ouvrir tes vidéos et ta musique.</string>
</dict>
</plist>
PLIST
# Le lanceur : seul $ENV_NOM est écrit en dur, le reste est retrouvé à partir du dossier personnel.
{
  printf '#!/bin/bash\nMODULES="%s"\n' "$ENV_NOM"
  cat <<'LANCEUR'
SUPPORT="$HOME/Library/Application Support/Impact Studio"
PY="$SUPPORT/$MODULES/bin/python"
APP="$SUPPORT/application/fenetre.py"
# Une mise à jour qui ne démarre pas deux fois de suite : on remet la version d'avant.
ESSAI="$SUPPORT/maj-essai"
if [ -f "$ESSAI" ]; then
  N="$(cat "$ESSAI" 2>/dev/null)"
  case "$N" in ''|*[!0-9]*) N=0;; esac
  if [ "$N" -ge 2 ] && [ -d "$SUPPORT/application-avant" ]; then
    rm -rf "$SUPPORT/application-rate"; mv "$SUPPORT/application" "$SUPPORT/application-rate" && mv "$SUPPORT/application-avant" "$SUPPORT/application"
    rm -rf "$SUPPORT/application-rate" "$ESSAI"
  else echo $((N + 1)) > "$ESSAI"; fi
fi
unset PYTHONPATH PYTHONHOME
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
[ -n "${LANG:-}" ] || export LANG=fr_FR.UTF-8
[ -f /etc/ssl/cert.pem ] && export SSL_CERT_FILE=/etc/ssl/cert.pem
if [ ! -x "$PY" ] || [ ! -f "$APP" ]; then
  /usr/bin/osascript -e 'display dialog "Il manque des fichiers à Gryzzz Production. Relance Installer.command pour réparer. Tes projets ne risquent rien." with title "Gryzzz Production" buttons {"OK"} default button "OK" with icon stop'
  exit 1
fi
cd "$HOME" || exit 1
exec /usr/bin/arch -arm64 "$PY" "$APP"
LANCEUR
} > "$NAPP/Contents/MacOS/ImpactStudio" || echec "Lanceur impossible à écrire."
chmod 755 "$NAPP/Contents/MacOS/ImpactStudio"
/usr/bin/plutil -lint -s "$NAPP/Contents/Info.plist" || echec "Fiche de l'app invalide."
if [ -x /usr/bin/codesign ]; then
  /usr/bin/codesign --force --sign - "$NAPP" >/dev/null 2>&1 || info "Signature locale impossible (sans gravité)."
fi
ok "App prête"

# ---------------------------------------------------------------- 5. mise en place
etape 5 "Mise en place"
if [ -e "$APP" ] || [ -L "$APP" ]; then
  ANCIEN_ID="$(/usr/bin/plutil -extract CFBundleIdentifier raw -o - "$APP/Contents/Info.plist" 2>/dev/null)"
  [ "$ANCIEN_ID" = "$IDENT" ] || echec "Une autre app s'appelle déjà « $NOM » dans ton dossier Applications. Renomme-la, puis relance."
fi
ouverte() { # le verrou est tenu par fenetre.py tant que l'app tourne
  [ -f "$SUPPORT/instance.verrou" ] || return 1
  "$ENV/bin/python" -c 'import fcntl, sys
f = open(sys.argv[1], "r+")
try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError: sys.exit(0)
sys.exit(1)' "$SUPPORT/instance.verrou"
}
if ouverte; then
  info "Gryzzz Production est ouvert. Ferme-le (Cmd+Q) : je continue tout seul ensuite."
  ATTENTE=0
  while ouverte; do
    sleep 1
    ATTENTE=$((ATTENTE + 1))
    [ "$ATTENTE" -lt 600 ] || echec "Gryzzz Production est toujours ouvert."
  done
fi

# Échange avec retour en arrière : à tout moment il reste une version complète.
VCODE="$TMP/ancien-code"; VAPP="$TMP/ancienne-app"
remettre() {
  if [ -e "$VCODE" ]; then rm -rf "$CODE"; mv "$VCODE" "$CODE"; fi
  if [ -e "$VAPP" ]; then rm -rf "$APP"; mv "$VAPP" "$APP"; fi
}
trap '' INT TERM HUP
if [ -e "$CODE" ]; then mv "$CODE" "$VCODE" || echec "Impossible de remplacer l'ancienne version."; fi
if [ -e "$APP" ]; then mv "$APP" "$VAPP" || { remettre; echec "Impossible de remplacer l'ancienne app."; }; fi
if ! mv "$NCODE" "$CODE" || ! mv "$NAPP" "$APP"; then
  remettre
  echec "La mise en place a échoué. L'ancienne version est remise."
fi
trap 'exit 130' INT TERM HUP

# Vieux modules et vieux Python de Gryzzz Production, et rien d'autre.
for d in "$SUPPORT"/modules-* "$SUPPORT"/python-3.*; do
  [ -d "$d" ] || continue
  case "$d" in "$ENV"|"$PY_DOSSIER") continue;; esac
  rm -rf "$d"
done

LSREG="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
[ -x "$LSREG" ] && "$LSREG" -f "$APP" >/dev/null 2>&1
touch "$APP"
# L'ancienne app « Impact Studio » laisse sa place (seulement si c'est bien la nôtre).
VIEILLE="$APPS/$VIEUX.app"
if [ -d "$VIEILLE" ] && [ "$(/usr/bin/plutil -extract CFBundleIdentifier raw -o - "$VIEILLE/Contents/Info.plist" 2>/dev/null)" = "$IDENT" ]; then
  [ -x "$LSREG" ] && "$LSREG" -u "$VIEILLE" >/dev/null 2>&1
  rm -rf "$VIEILLE" && ok "L'ancienne app « $VIEUX » est remplacée"
fi
ok "Installé dans ton dossier Applications personnel"
/usr/bin/open "$APP" || info "Ouvre-le depuis : $APP"
printf '\n%s✓ C'\''est prêt. Gryzzz Production s'\''ouvre.%s\n  Pour le garder dans le Dock : clic droit sur son icône > Options > Garder dans le Dock.\n' "$V" "$Z"
exit 0
