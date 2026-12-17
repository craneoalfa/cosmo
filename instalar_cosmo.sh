#!/usr/bin/env bash
# Instala a Cosmo en el menú de aplicaciones de Linux (Linux Mint, Ubuntu, etc.)
# y, si se pide, también al iniciar sesión.
#
# Uso:
#   bash instalar_cosmo.sh           -> solo menú de aplicaciones
#   bash instalar_cosmo.sh --auto    -> menú + arranque automático al iniciar sesión
#   bash instalar_cosmo.sh --quitar  -> quita Cosmo del menú y del inicio automático
#
# No necesita sudo: todo se instala en tu carpeta personal.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$SCRIPT_DIR/.venv/bin/python"
TEMPLATE="$SCRIPT_DIR/packaging/cosmo.desktop"
ICON_SOURCE="$SCRIPT_DIR/packaging/cosmo.svg"

MENU_DIR="$HOME/.local/share/applications"
MENU_FILE="$MENU_DIR/cosmo.desktop"
AUTOSTART_DIR="$HOME/.config/autostart"
AUTOSTART_FILE="$AUTOSTART_DIR/cosmo.desktop"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
ICON_NAME="cosmo"
ICON_DEST="$ICON_DIR/$ICON_NAME.svg"

AUTO=0
REMOVE=0
for arg in "$@"; do
  case "$arg" in
    --auto|--inicio) AUTO=1 ;;
    --quitar|--remove) REMOVE=1 ;;
    -h|--ayuda)
      echo "Uso: bash instalar_cosmo.sh [--auto | --quitar]"
      exit 0
      ;;
    *)
      echo "No entendí la opción: $arg"
      echo "Uso: bash instalar_cosmo.sh [--auto | --quitar]"
      exit 1
      ;;
  esac
done

if [[ "$REMOVE" -eq 1 ]]; then
  rm -f "$MENU_FILE" "$AUTOSTART_FILE"
  command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database "$MENU_DIR" >/dev/null 2>&1 || true
  echo "Listo: quité Cosmo del menú de aplicaciones y del inicio automático."
  echo "Tu config.toml y tu carpeta de Cosmo no se tocaron."
  exit 0
fi

if [[ ! -x "$PYTHON" ]]; then
  echo "No encontré el entorno de Python de Cosmo en:"
  echo "  $PYTHON"
  echo ""
  echo "Primero crea el entorno. En la carpeta de Cosmo ejecuta:"
  echo "  python3 -m venv --system-site-packages .venv"
  echo "  .venv/bin/pip install -r requirements.txt"
  exit 1
fi

if [[ ! -f "$TEMPLATE" ]]; then
  echo "No encontré la plantilla: $TEMPLATE"
  echo "Descarga de nuevo el proyecto con: git pull"
  exit 1
fi

mkdir -p "$MENU_DIR" "$ICON_DIR"
cp "$ICON_SOURCE" "$ICON_DEST"

# Escapa caracteres especiales para el archivo .desktop.
desktop_escape() {
  local value="$1"
  value="${value//\\/\\\\}"
  value="${value//\"/\\\"}"
  printf '%s' "$value"
}

PYTHON_ESC="$(desktop_escape "$PYTHON")"
RUTA_ESC="$(desktop_escape "$SCRIPT_DIR")"
ICONO_ESC="$(desktop_escape "$ICON_NAME")"

make_desktop() {
  local template
  template="$(cat "$TEMPLATE")"
  template="${template//@PYTHON@/"$PYTHON_ESC"}"
  template="${template//@RUTA@/"$RUTA_ESC"}"
  template="${template//@ICONO@/"$ICONO_ESC"}"
  printf '%s\n' "$template"
}

make_desktop > "$MENU_FILE"
chmod 644 "$MENU_FILE"
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$MENU_DIR" >/dev/null 2>&1 || true
fi

echo "Listo: Cosmo ya está en tu menú de aplicaciones."
echo "Búscalo como \"Cosmo\" en el menú (o pulsa la tecla Super y escribe Cosmo)."

if [[ "$AUTO" -eq 1 ]]; then
  mkdir -p "$AUTOSTART_DIR"
  make_desktop > "$AUTOSTART_FILE"
  chmod 644 "$AUTOSTART_FILE"
  echo "También se abrirá solo al iniciar sesión."
else
  echo "Si quieres que se abra solo al iniciar sesión, ejecuta:"
  echo "  bash instalar_cosmo.sh --auto"
fi
