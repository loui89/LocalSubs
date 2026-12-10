#!/bin/bash
# LocalSubs installer for macOS on Apple silicon. Running it again updates the app.
set -euo pipefail

REPO="loui89/LocalSubs"
REF="${LOCALSUBS_REF:-main}"
SOURCE="${LOCALSUBS_SOURCE:-https://codeload.github.com/$REPO/tar.gz/$REF}"

LOCALSUBS_DIR="$HOME/.localsubs"
APP_DIR="$LOCALSUBS_DIR/app"
BIN_DIR="$LOCALSUBS_DIR/bin"
CMD_DIR="$HOME/.local/bin"
OUTPUT_DIR="$HOME/Desktop/LocalSubs"

# FFmpeg 9.1 static build with libass; checksums as published next to each file.
FFMPEG_URL="https://ffmpeg.martin-riedl.de/download/macos/arm64/1795207104_9.1"
FFMPEG_SHA256="1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1"
FFPROBE_SHA256="6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd"

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nNo se pudo instalar LocalSubs: %s\n' "$1" >&2; exit 1; }

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

step "Revisando tu Mac"
[ "$(uname -s)" = "Darwin" ] || fail "LocalSubs por ahora solo funciona en macOS."
# uname -m says x86_64 under Rosetta, so ask the hardware instead.
[ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = "1" ] \
  || fail "LocalSubs necesita una Mac con chip Apple (M1, M2, M3 o más nuevo)."
echo "macOS con chip Apple: listo."

step "Instalando uv (maneja Python sin tocar el del sistema)"
if command -v uv >/dev/null 2>&1; then
  UV="$(command -v uv)"
elif [ -x "$CMD_DIR/uv" ]; then
  UV="$CMD_DIR/uv"
else
  curl -LsSf --retry 3 --retry-delay 2 https://astral.sh/uv/install.sh | sh >/dev/null \
    || fail "no se pudo descargar uv. Revisa tu conexión a internet."
  UV="$CMD_DIR/uv"
fi
[ -x "$UV" ] || fail "no encontré uv después de instalarlo."
echo "uv: $("$UV" --version)"

step "Descargando LocalSubs"
mkdir -p "$LOCALSUBS_DIR"
if [ -f "$SOURCE" ]; then
  cp "$SOURCE" "$TMP_DIR/app.tar.gz"
else
  curl -fsSL --retry 3 --retry-delay 2 "$SOURCE" -o "$TMP_DIR/app.tar.gz" \
    || fail "no se pudo descargar el código de LocalSubs."
fi
mkdir "$TMP_DIR/app"
tar -xzf "$TMP_DIR/app.tar.gz" -C "$TMP_DIR/app" --strip-components 1
[ -f "$TMP_DIR/app/pyproject.toml" ] || fail "la descarga no trae el código de LocalSubs."
rm -rf "${APP_DIR:?}"
mv "$TMP_DIR/app" "$APP_DIR"
echo "Código en $APP_DIR"

step "Instalando Python y las librerías (la primera vez tarda unos minutos)"
(cd "$APP_DIR" && "$UV" sync --frozen --no-dev --quiet) \
  || fail "no se pudieron instalar las librerías de Python."
"$APP_DIR/.venv/bin/python" -c "import localsubs.server.app" \
  || fail "LocalSubs se instaló pero no arranca."
echo "Python y librerías: listo."

step "Revisando FFmpeg con soporte de subtítulos"
# grep -q would close the pipe early and pipefail would report ffmpeg's SIGPIPE.
has_libass() { "$1" -hide_banner -filters 2>/dev/null | grep ' ass ' >/dev/null; }

download_tool() {
  local name="$1" sha="$2"
  curl -fsSL --retry 3 --retry-delay 2 "$FFMPEG_URL/$name.zip" -o "$TMP_DIR/$name.zip" \
    || fail "no se pudo descargar $name."
  echo "$sha  $TMP_DIR/$name.zip" | shasum -a 256 -c --status \
    || fail "la descarga de $name no coincide con su huella; no la instalo."
  unzip -oq "$TMP_DIR/$name.zip" -d "$BIN_DIR"
  chmod +x "$BIN_DIR/$name"
}

mkdir -p "$BIN_DIR"
if [ -x "$BIN_DIR/ffmpeg" ] && [ -x "$BIN_DIR/ffprobe" ] && has_libass "$BIN_DIR/ffmpeg"; then
  echo "FFmpeg de LocalSubs: listo."
elif command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1 \
  && has_libass "$(command -v ffmpeg)"; then
  echo "Uso el FFmpeg que ya tienes: $(command -v ffmpeg)"
else
  echo "Descargando FFmpeg (unos 60 MB)..."
  download_tool ffmpeg "$FFMPEG_SHA256"
  download_tool ffprobe "$FFPROBE_SHA256"
  has_libass "$BIN_DIR/ffmpeg" || fail "el FFmpeg descargado no trae soporte de subtítulos."
  echo "FFmpeg: listo."
fi

step "Creando el comando localsubs"
mkdir -p "$CMD_DIR"
cat > "$CMD_DIR/localsubs" <<EOF
#!/bin/bash
export LOCALSUBS_OUTPUT="\${LOCALSUBS_OUTPUT:-$OUTPUT_DIR}"
export PATH="$BIN_DIR:\$PATH"
exec "$APP_DIR/.venv/bin/localsubs" "\$@"
EOF
chmod +x "$CMD_DIR/localsubs"

case ":$PATH:" in
  *":$CMD_DIR:"*) NEW_TERMINAL=0 ;;
  *)
    NEW_TERMINAL=1
    PROFILE="$HOME/.zshrc"
    if ! grep -qs 'localsubs: PATH' "$PROFILE"; then
      printf '\nexport PATH="$HOME/.local/bin:$PATH"  # localsubs: PATH\n' >> "$PROFILE"
    fi
    ;;
esac

echo
echo "LocalSubs quedó instalado."
echo
if [ "$NEW_TERMINAL" = "1" ]; then
  echo "Para abrirlo, cierra esta ventana de Terminal, abre una nueva y escribe:"
else
  echo "Para abrirlo, escribe:"
fi
echo
echo "    localsubs"
echo
echo "Tus videos con subtítulos se guardan en Escritorio/LocalSubs."
echo "La primera vez que transcribas se descarga el modelo de Whisper: de 145 MB a 1.6 GB"
echo "según la calidad que elijas. LocalSubs te dice el peso antes de bajarlo."
echo "Para actualizar, vuelve a correr la misma línea con la que instalaste."
