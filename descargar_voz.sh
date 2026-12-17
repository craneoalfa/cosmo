#!/usr/bin/env bash
# Descarga los modelos locales de voz de Cosmo (etapa 2):
#   1. El modelo de faster-whisper para entender tu voz (por defecto: base).
#   2. La voz de Piper para que Cosmo te hable (por defecto: es_MX-claude-high).
#
# Uso:
#   bash descargar_voz.sh
#   bash descargar_voz.sh small                 -> otro modelo de faster-whisper
#   bash descargar_voz.sh base es_MX-ald-medium -> modelo base y otra voz de Piper
#   bash descargar_voz.sh --ayuda
#
# Los archivos se guardan en la carpeta "models/" dentro de Cosmo.
# Necesitas internet solo para descargar; después la voz funciona sin internet.
# No necesita sudo.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODELS_DIR="${COSMO_MODELS_DIR:-$SCRIPT_DIR/models}"
WHISPER_DIR="$MODELS_DIR/whisper"
PIPER_DIR="$MODELS_DIR/piper"

# El Python del entorno de Cosmo. Se puede cambiar con COSMO_PYTHON para pruebas.
PYTHON="${COSMO_PYTHON:-$SCRIPT_DIR/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
  else
    echo "No encontré Python. Instálalo con: sudo apt install python3 python3-venv"
    exit 1
  fi
fi

mostrar_ayuda() {
  cat <<'EOF'
Uso: bash descargar_voz.sh [modelo_whisper] [voz_piper]

  modelo_whisper  Modelo de faster-whisper: tiny, base, small, medium o large-v3.
                  Por defecto: base (buen equilibrio entre velocidad y precisión).
                  Más grande = entiende mejor, pero es más lento y pesa más.
  voz_piper       Nombre de la voz de Piper. Por defecto: es_MX-claude-high
                  (español de México, la más cercana al español de Colombia).
                  Otras opciones en español:
                    es_MX-ald-medium   (español de México, voz de hombre)
                    es_AR-daniela-high (español de Argentina)

Los modelos se guardan en la carpeta "models/" de Cosmo.
EOF
}

WHISPER_MODEL="base"
PIPER_VOICE="es_MX-claude-high"
POSICIONALES=()
for arg in "$@"; do
  case "$arg" in
    -h|--ayuda|--help)
      mostrar_ayuda
      exit 0
      ;;
    -*)
      echo "No entendí la opción: $arg"
      mostrar_ayuda
      exit 1
      ;;
    *)
      POSICIONALES+=("$arg")
      ;;
  esac
done

if [[ "${#POSICIONALES[@]}" -ge 1 ]]; then
  WHISPER_MODEL="${POSICIONALES[0]}"
fi
if [[ "${#POSICIONALES[@]}" -ge 2 ]]; then
  PIPER_VOICE="${POSICIONALES[1]}"
fi
if [[ "${#POSICIONALES[@]}" -gt 2 ]]; then
  echo "Me sobraron opciones. Revisa la ayuda: bash descargar_voz.sh --ayuda"
  exit 1
fi

WHISPER_DEST="$WHISPER_DIR/$WHISPER_MODEL"
if [[ -f "$WHISPER_DEST/model.bin" ]]; then
  echo "1/2 El modelo de faster-whisper \"$WHISPER_MODEL\" ya está descargado ($WHISPER_DEST)."
else
  echo "1/2 Descargando el modelo de faster-whisper \"$WHISPER_MODEL\" (puede tardar unos minutos)…"
  mkdir -p "$WHISPER_DEST"
  "$PYTHON" - "$WHISPER_MODEL" "$WHISPER_DEST" <<'PY'
import sys

modelo, destino = sys.argv[1], sys.argv[2]
try:
    from faster_whisper.utils import download_model
except Exception:
    print("Falta instalar faster-whisper. Ejecuta primero:")
    print("  .venv/bin/pip install -r requirements.txt")
    sys.exit(1)
try:
    ruta = download_model(modelo, output_dir=destino)
except Exception as exc:
    print("No pude descargar el modelo de Whisper.")
    print("Revisa tu conexión a internet y que el nombre sea válido (tiny, base, small, medium, large-v3).")
    print(f"Detalle: {exc}")
    sys.exit(1)
print(f"Modelo listo en: {ruta}")
PY
fi

# La voz de Piper se descarga del repositorio oficial rhasspy/piper-voices en Hugging Face.
# Formato del nombre: xx_YY-nombre-calidad  ->  xx/xx_YY/nombre/calidad/xx_YY-nombre-calidad.onnx
if [[ ! "$PIPER_VOICE" =~ ^([a-z]{2})_([A-Z]{2})-([a-z0-9_]+)-(x_low|low|medium|high)$ ]]; then
  echo "No reconozco el nombre de la voz de Piper: \"$PIPER_VOICE\"."
  echo "Debe tener la forma: es_MX-claude-high  (idioma_región-nombre-calidad)."
  echo "Ejemplos: es_MX-claude-high, es_MX-ald-medium, es_AR-daniela-high"
  exit 1
fi
IDIOMA="${BASH_REMATCH[1]}"
REGION="${BASH_REMATCH[2]}"
NOMBRE="${BASH_REMATCH[3]}"
CALIDAD="${BASH_REMATCH[4]}"
VOZ_BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/$IDIOMA/${IDIOMA}_${REGION}/$NOMBRE/$CALIDAD/$PIPER_VOICE.onnx"

mkdir -p "$PIPER_DIR"
VOZ_ONNX="$PIPER_DIR/$PIPER_VOICE.onnx"
VOZ_JSON="$PIPER_DIR/$PIPER_VOICE.onnx.json"

if [[ -f "$VOZ_ONNX" && -f "$VOZ_JSON" ]]; then
  echo "2/2 La voz de Piper \"$PIPER_VOICE\" ya está descargada ($VOZ_ONNX)."
else
  if ! command -v curl >/dev/null 2>&1; then
    echo "Falta el programa curl para descargar la voz. Instálalo con: sudo apt install curl"
    exit 1
  fi
  echo "2/2 Descargando la voz de Piper \"$PIPER_VOICE\" (unos 60-120 MB)…"
  for archivo in "$VOZ_ONNX" "$VOZ_JSON"; do
    url="$VOZ_BASE"
    if [[ "$archivo" == "$VOZ_JSON" ]]; then
      url="$url.json"
    fi
    if ! curl -fL --retry 3 --retry-delay 2 -C - -o "$archivo" "$url"; then
      echo "No pude descargar: $url"
      echo "Revisa tu conexión a internet y que la voz exista (bash descargar_voz.sh --ayuda)."
      rm -f "$archivo"
      exit 1
    fi
  done
fi

echo ""
echo "¡Listo! Ya puedes usar la voz de Cosmo."
echo "  Modelo de faster-whisper: $WHISPER_DEST"
echo "  Voz de Piper:             $VOZ_ONNX"
echo ""
echo "En config.toml (debajo de [voice]) deja estos valores (o parecidos):"
echo "  whisper_model = \"$WHISPER_MODEL\""
echo "  piper_voice = \"$VOZ_ONNX\""
echo "Después cierra Cosmo de verdad (bandeja -> Salir) y ábrelo otra vez."
