"""Control del mouse y el teclado (etapa 5, parte 1): "manos que se ven".

El cerebro NO ejecuta nada por su cuenta. Solo pide una acción (herramienta) y
esta parte la valida antes de hacer algo en el computador:

- "mover_mouse": mueve el mouse suavemente a una posición visible de la pantalla.
- "hacer_clic": clic izquierdo, derecho o doble (en la posición actual o en x, y).
- "escribir_texto": escribe un texto donde esté el cursor.
- "presionar_teclas": presiona una tecla o un atajo (por ejemplo enter o ctrl+c).
- "capturar_pantalla": toma una captura y la guarda en un archivo temporal.
- "secuencia": hace varios pasos seguidos con una sola confirmación.

Reglas de seguridad:
- Lista blanca de acciones y de teclas. Nunca se corre un comando de shell
  inventado por el modelo.
- Antes de hacer clic, escribir o presionar teclas se pide confirmación
  ("¿Hago clic izquierdo en (640, 400)? (sí o no)") y solo se hace si Gabriel
  dice que sí. Mover el mouse y tomar una captura son inofensivos (el mouse se
  ve moverse y la captura es solo lectura), así que no preguntan.
- Límite de pasos por secuencia (max_steps) y de tiempo total (time_limit);
  pausa visible entre pasos (step_pause) y velocidad configurable del mouse
  (mouse_speed, en píxeles por segundo).
- Freno de emergencia: la tecla o atajo de stop_hotkey (Esc por defecto) detiene
  cualquier acción o secuencia en curso, incluso a mitad del recorrido del mouse.
- Si falta X11, pyautogui, mss, etc., se avisa claro en español y la app sigue
  funcionando sin caerse.

Freno de emergencia: se toma la tecla con el mismo atajo global de Cosmo
(cosmo/hotkey.py: Xlib en Linux X11, pynput fuera de Linux) solo mientras dura
la acción, así no estorba cuando Cosmo está quieto.

Camino para la parte 2 (que la IA vea la pantalla con un modelo de visión):
- `screen_image_for_vision()` devuelve un `ScreenImage` (archivo PNG temporal,
  bytes, base64 y data URL "data:image/png;base64,...") listo para mandarlo en
  un mensaje con {"type": "image_url", "image_url": {"url": img.to_data_url()}}.
- Un cerebro compatible con OpenAI puede apuntar a NVIDIA NIM
  (base_url = "https://integrate.api.nvidia.com/v1", llave gratis de
  https://build.nvidia.com/settings) con un modelo multimodal configurable
  (por ejemplo Mistral Large 4 o Inkling 2 Mini, o el que ofrezca NIM cuando se
  implemente); el modelo de texto actual de Gabriel no ve imágenes.
- Falta para la parte 2: elegir el modelo de visión en config.toml, mandarle la
  captura junto con el pedido, revisar la respuesta y convertirla en acciones
  que siguen pasando por la lista blanca, la confirmación y los límites de acá.
- Windows: ver TODO_WINDOWS en RealControlBackend y en missing_control_dependencies.
"""

from __future__ import annotations

import base64
import importlib.util
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .config import BASE_DIR, ControlConfig
from .hands import ActionRequest, parse_yes_no

MSG_CONTROL_DISABLED = (
    "Tengo apagado el control del mouse y el teclado. Si quieres que use el mouse, "
    "el teclado y las capturas de pantalla, pon enabled = true debajo de [control] "
    "en config.toml y vuelve a abrir Cosmo."
)

# ---------------------------------------------------------------------------
# Herramientas (lista blanca)
# ---------------------------------------------------------------------------

ALLOWED_TOOLS = (
    "mover_mouse",
    "hacer_clic",
    "escribir_texto",
    "presionar_teclas",
    "capturar_pantalla",
    "secuencia",
)

# Acciones que pueden cambiar algo: siempre piden confirmación (si confirm=true).
CONFIRM_KINDS = ("clic", "escribir", "teclas")

CONTROL_TOOL_ALIASES: dict[str, str] = {
    "mover_mouse": "mover_mouse",
    "mover mouse": "mover_mouse",
    "mover el mouse": "mover_mouse",
    "mover_raton": "mover_mouse",
    "mover el raton": "mover_mouse",
    "move_mouse": "mover_mouse",
    "mover_mouse_a": "mover_mouse",
    "hacer_clic": "hacer_clic",
    "hacer clic": "hacer_clic",
    "hacer click": "hacer_clic",
    "clic": "hacer_clic",
    "click": "hacer_clic",
    "click_mouse": "hacer_clic",
    "hacer_clic_mouse": "hacer_clic",
    "escribir_texto": "escribir_texto",
    "escribir texto": "escribir_texto",
    "escribir": "escribir_texto",
    "write_text": "escribir_texto",
    "type_text": "escribir_texto",
    "presionar_teclas": "presionar_teclas",
    "presionar teclas": "presionar_teclas",
    "presionar_tecla": "presionar_teclas",
    "presionar tecla": "presionar_teclas",
    "presionar": "presionar_teclas",
    "press_keys": "presionar_teclas",
    "press_key": "presionar_teclas",
    "tecla": "presionar_teclas",
    "capturar_pantalla": "capturar_pantalla",
    "capturar pantalla": "capturar_pantalla",
    "captura_pantalla": "capturar_pantalla",
    "captura de pantalla": "capturar_pantalla",
    "screenshot": "capturar_pantalla",
    "secuencia": "secuencia",
    "sequence": "secuencia",
    "pasos": "secuencia",
    "varios_pasos": "secuencia",
    "varios pasos": "secuencia",
}

_TOOL_CANONICAL = set(ALLOWED_TOOLS)


def _plain(text: str) -> str:
    """Minúsculas, sin acentos/ñ y con espacios simples, pero conserva signos como + , - ."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents.lower()).strip()


def normalize_control_tool(tool: str) -> str:
    """Convierte lo que escribe el cerebro ("mover mouse") al nombre canónico."""
    norm = _plain(str(tool or ""))
    norm = norm.replace("-", "_")
    norm = re.sub(r"_+", "_", norm).strip("_ ")
    if norm in CONTROL_TOOL_ALIASES:
        return CONTROL_TOOL_ALIASES[norm]
    spaced = norm.replace("_", " ")
    if spaced in CONTROL_TOOL_ALIASES:
        return CONTROL_TOOL_ALIASES[spaced]
    return norm.replace(" ", "_")


def is_control_tool(tool: str) -> bool:
    """True si la herramienta es de control (mouse, teclado, captura, secuencia)."""
    return normalize_control_tool(tool) in _TOOL_CANONICAL


# ---------------------------------------------------------------------------
# Teclas permitidas
# ---------------------------------------------------------------------------

MODIFIER_KEYS = ("ctrl", "alt", "shift", "win")
_MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "ctl": "ctrl",
    "alt": "alt",
    "option": "alt",
    "shift": "shift",
    "mayus": "shift",
    "mayusculas": "shift",
    "win": "win",
    "super": "win",
    "windows": "win",
    "cmd": "win",
    "meta": "win",
}
_SPECIAL_KEYS = {
    "enter": "enter",
    "intro": "enter",
    "return": "enter",
    "tab": "tab",
    "tabulador": "tab",
    "esc": "esc",
    "escape": "esc",
    "space": "space",
    "espacio": "space",
    "barra espaciadora": "space",
    "backspace": "backspace",
    "retroceso": "backspace",
    "suprimir": "delete",
    "delete": "delete",
    "del": "delete",
    "supr": "delete",
    "insert": "insert",
    "ins": "insert",
    "home": "home",
    "inicio": "home",
    "end": "end",
    "fin": "end",
    "pageup": "pageup",
    "pgup": "pageup",
    "repag": "pageup",
    "pagedown": "pagedown",
    "pgdn": "pagedown",
    "avpag": "pagedown",
    "up": "up",
    "arriba": "up",
    "down": "down",
    "abajo": "down",
    "left": "left",
    "izquierda": "left",
    "right": "right",
    "derecha": "right",
}
_PUNCT_KEYS = set("+-.,/;'[]\\`=")


def normalize_keys(raw: Any) -> tuple[list[str] | None, str | None]:
    """Valida una tecla o atajo ("enter", "ctrl+c", "Ctrl + Shift + T").

    Devuelve (teclas, None) si todo está bien, o (None, parte_inválida) si no.
    Reglas: entre 1 y 4 partes; los modificadores van primero; una sola tecla
    normal (letra, número, F1-F12, especial o signo); nada de teclas inventadas.
    """
    if isinstance(raw, (list, tuple)):
        parts = [str(p).strip() for p in raw]
    elif isinstance(raw, str):
        text = raw.strip()
        if "+" in text:
            parts = [p.strip() for p in text.split("+")]
        else:
            whole = _plain(text)
            # "barra espaciadora" o "enter" son una sola tecla; si no, se
            # acepta "control alt supr" (teclas separadas por espacios).
            if whole in _MODIFIER_ALIASES or whole in _SPECIAL_KEYS or " " not in whole:
                parts = [text]
            else:
                parts = [p for p in text.split() if p]
    else:
        return None, None
    if not parts or any(not p for p in parts):
        return None, "" if not parts else ""
    if len(parts) > 4:
        return None, parts[0]
    cleaned = [_plain(p) for p in parts]
    modifiers: list[str] = []
    key: str | None = None
    for part in cleaned:
        if part in _MODIFIER_ALIASES:
            mod = _MODIFIER_ALIASES[part]
            if mod not in modifiers:
                modifiers.append(mod)
            continue
        if key is not None:
            return None, part
        if part in _SPECIAL_KEYS:
            key = _SPECIAL_KEYS[part]
        elif len(part) == 1 and (part.isalpha() or part.isdigit()) and part.isascii():
            key = part
        elif len(part) == 1 and part in _PUNCT_KEYS:
            key = part
        elif re.fullmatch(r"f([1-9]|1[0-2])", part):
            key = part
        else:
            return None, part
    if key is None:
        return None, cleaned[-1] if cleaned else ""
    order = [m for m in MODIFIER_KEYS if m in modifiers]
    return order + [key], None


def pretty_keys(keys: list[str] | tuple[str, ...]) -> str:
    """Muestra ["ctrl", "c"] como "Ctrl+C" o ["enter"] como "Enter"."""
    shown = []
    for key in keys:
        if key == "ctrl":
            shown.append("Ctrl")
        elif key == "alt":
            shown.append("Alt")
        elif key == "shift":
            shown.append("Shift")
        elif key == "win":
            shown.append("Win")
        elif key == "enter":
            shown.append("Enter")
        elif key == "tab":
            shown.append("Tab")
        elif key == "esc":
            shown.append("Esc")
        elif key == "space":
            shown.append("Espacio")
        elif key == "backspace":
            shown.append("Backspace")
        elif key == "delete":
            shown.append("Supr")
        elif key == "insert":
            shown.append("Insert")
        elif key == "home":
            shown.append("Inicio")
        elif key == "end":
            shown.append("Fin")
        elif key == "pageup":
            shown.append("Re Pág")
        elif key == "pagedown":
            shown.append("Av Pág")
        elif key == "up":
            shown.append("Arriba")
        elif key == "down":
            shown.append("Abajo")
        elif key == "left":
            shown.append("Izquierda")
        elif key == "right":
            shown.append("Derecha")
        else:
            shown.append(key.upper() if len(key) == 1 else key.capitalize())
    return "+".join(shown)


# ---------------------------------------------------------------------------
# Atajo del freno de emergencia
# ---------------------------------------------------------------------------

_STOP_MODIFIERS = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "win": "win",
    "super": "win",
    "cmd": "win",
    "windows": "win",
}
_STOP_SPECIALS = {
    "esc": "esc",
    "escape": "esc",
    "enter": "enter",
    "return": "enter",
    "intro": "enter",
    "space": "space",
    "espacio": "space",
    "tab": "tab",
    "tabulador": "tab",
}


def normalize_stop_hotkey(text: Any) -> str | None:
    """Valida el atajo del freno de emergencia: "esc", "f12", "ctrl+alt+q".

    Devuelve el atajo en minúsculas (modificadores primero) o None si no sirve.
    Debe tener exactamente una tecla normal (no solo modificadores).
    """
    if not isinstance(text, str):
        return None
    raw_parts = text.split("+")
    if not raw_parts or any(not p.strip() for p in raw_parts):
        return None
    mods: list[str] = []
    key: str | None = None
    for raw in raw_parts:
        part = _plain(raw)
        if part in _STOP_MODIFIERS:
            mod = _STOP_MODIFIERS[part]
            if mod not in mods:
                mods.append(mod)
            continue
        if part in _STOP_SPECIALS:
            if key is not None:
                return None
            key = _STOP_SPECIALS[part]
        elif len(part) == 1 and part.isascii() and (part.isalpha() or part.isdigit()):
            if key is not None:
                return None
            key = part
        elif re.fullmatch(r"f([1-9]|1[0-2])", part):
            if key is not None:
                return None
            key = part
        else:
            return None
    if key is None:
        return None
    order = [m for m in MODIFIER_KEYS if m in mods]
    return "+".join(order + [key])


# ---------------------------------------------------------------------------
# Botones del mouse
# ---------------------------------------------------------------------------

def normalize_click(raw_button: Any, raw_clicks: Any = None) -> tuple[str, int, str] | None:
    """Devuelve (botón, cantidad, etiqueta) para un clic, o None si no es válido.

    botón: "left" o "right"; cantidad: 1 o 2; etiqueta: "clic izquierdo",
    "clic derecho", "doble clic" o "doble clic derecho".
    """
    button_text = _plain(str(raw_button)) if raw_button is not None else ""
    button_text = button_text.replace("_", " ").strip()
    clicks = 1
    if raw_clicks is not None and raw_clicks != "":
        parsed = _as_int(raw_clicks)
        if parsed is None or parsed not in (1, 2):
            return None
        clicks = parsed

    right = False
    double = False
    if button_text in ("", "izquierdo", "izquierda", "left", "primario", "normal", "clic izquierdo", "clic"):
        pass
    elif button_text in ("derecho", "derecha", "right", "secundario", "clic derecho"):
        right = True
    elif button_text in ("doble", "doble clic", "doble click", "double", "doble_izquierdo", "doble izquierdo"):
        double = True
    elif button_text in ("doble derecho", "doble derecha", "doble clic derecho", "doble_click_derecho", "doble derecho clic"):
        double = True
        right = True
    else:
        return None
    if clicks == 2:
        double = True
    if double and right:
        label = "doble clic derecho"
    elif double:
        label = "doble clic"
    elif right:
        label = "clic derecho"
    else:
        label = "clic izquierdo"
    return ("right" if right else "left", 2 if double else 1, label)


# ---------------------------------------------------------------------------
# Pedidos directos escritos o hablados (sin cerebro)
# ---------------------------------------------------------------------------

MOVE_RE = re.compile(
    r"^(?:mueve|mueveme|mover|mueveme|ll[eé]va(?:me)?|lleva(?:me)?|desliza(?:me)?)\s+"
    r"(?:el\s+|tu\s+)?(?:mouse|rat[oó]n|puntero|cursor)\s+"
    r"(?:a|hasta|al)\s+(?:la\s+posici[oó]n\s+)?"
    r"\(?\s*(-?\d+)\s*[,;\s]\s*(-?\d+)\s*\)?"
    r"(?:\s*,?\s*(?:por favor|porfa))?$"
)
CLICK_RE = re.compile(
    r"^(?:(?:haz|hazme|hacer|da|dame|pega|pegale|lanza)\s+)?(?:un\s+|una\s+)?"
    r"(?P<kind>doble\s+clic|doble\s+click|clic|click)"
    r"(?:\s+(?P<button>con\s+el\s+izquierdo|con\s+el\s+derecho|izquierdo|derecho|izquierda|derecha))?"
    r"(?:\s+en\s+\(?\s*(?P<x>-?\d+)\s*[,;\s]\s*(?P<y>-?\d+)\s*\)?)?"
    r"(?:\s*,?\s*(?:por favor|porfa))?$"
)
# Para escribir se usa el texto ORIGINAL (con mayúsculas, tildes y eñes).
# Solo se reconoce si Gabriel lo pide de forma explícita ("exactamente",
# "el texto", "esto" o entre comillas) para no confundir "escribe un chiste".
WRITE_RE = re.compile(
    r"^(?:escribe|escr[ií]beme|tipea|tipeame|digita|dig[ií]tame|teclea|tecleame)\s+"
    r"(?:(?:exactamente|el\s+texto|esto)\s*:?\s*(?P<a>.+)|[\"“«'](?P<b>.+)[\"”»'])\s*$",
    re.IGNORECASE,
)
KEYS_RE = re.compile(
    r"^(?:presiona|presioname|oprime|oprimeme|pulsa|pulsame|hunde|hundeme)\s+"
    r"(?:la\s+tecla\s+|las\s+teclas\s+|la\s+combinaci[oó]n\s+|el\s+atajo\s+)?"
    r"(?P<keys>[a-z0-9+ ,-]+?)"
    r"(?:\s*,?\s*(?:por favor|porfa))?$"
)
SCREENSHOT_RE = re.compile(
    r"^(?:(?:toma(?:me)?|haz(?:me)?|saca(?:me)?|tomar|hacer|sacar)\s+(?:un|una)?\s*"
    r"(?:captura|foto|pantallazo|screenshot)(?:\s+de\s+(?:la\s+)?pantalla)?|"
    r"captura(?:me)?\s+(?:la\s+)?pantalla|pantallazo)"
    r"(?:\s*,?\s*(?:por favor|porfa))?$"
)


def parse_control_command(text: str) -> ActionRequest | None:
    """Reconoce pedidos directos de control ("mueve el mouse a 500, 300").

    Devuelve la acción pedida o None si el texto no es un pedido de control
    (en ese caso sigue su camino normal). No ejecuta nada.
    """
    stripped = (text or "").strip()
    if not stripped:
        return None
    plain = _plain(stripped)

    if SCREENSHOT_RE.match(plain):
        return ActionRequest("capturar_pantalla", {})

    found = MOVE_RE.match(plain)
    if found:
        return ActionRequest("mover_mouse", {"x": int(found.group(1)), "y": int(found.group(2))})

    found = CLICK_RE.match(plain)
    if found:
        args: dict[str, Any] = {}
        kind = found.group("kind").replace("  ", " ")
        button = found.group("button") or ""
        if kind.startswith("doble"):
            if button:
                args["boton"] = "doble " + button.replace("con el ", "").replace("con la ", "")
            else:
                args["boton"] = "doble"
        elif button:
            args["boton"] = button.replace("con el ", "").replace("con la ", "")
        if found.group("x") is not None:
            args["x"] = int(found.group("x"))
            args["y"] = int(found.group("y"))
        return ActionRequest("hacer_clic", args)

    found = WRITE_RE.match(stripped)
    if found:
        typed = found.group("a") if found.group("a") is not None else found.group("b")
        typed = (typed or "").strip()
        if found.group("a") is not None:
            typed = typed.strip("\"“”«»'")
        return ActionRequest("escribir_texto", {"texto": typed})

    found = KEYS_RE.match(plain)
    if found:
        keys = re.sub(r"\s*\+\s*", "+", found.group("keys").strip())
        return ActionRequest("presionar_teclas", {"teclas": keys})

    return None


# ---------------------------------------------------------------------------
# Piezas internas
# ---------------------------------------------------------------------------

def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"-?\d+", text):
            return int(text)
    return None


def _first_text(args: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = args.get(key)
        if isinstance(value, str):
            return value
    return None


def short_text(text: str, limit: int = 40) -> str:
    """Texto corto y en una sola línea para mostrar en el chat."""
    clean = re.sub(r"\s+", " ", text or "").strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def _seconds_text(seconds: float) -> str:
    value = float(seconds)
    if value.is_integer():
        n = int(value)
        return f"{n} segundo" if n == 1 else f"{n} segundos"
    return f"{value:g} segundos"


@dataclass(frozen=True)
class _Step:
    """Un paso ya validado. Para un pedido simple hay un solo paso."""

    kind: str  # "mover", "clic", "escribir", "teclas", "captura"
    x: int | None = None
    y: int | None = None
    button: str = "left"
    clicks: int = 1
    label: str = ""
    text: str = ""
    keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class _PendingControl:
    steps: tuple[_Step, ...]
    is_sequence: bool
    prompt: str
    no_reply: str


class ControlUnavailable(Exception):
    """El control no se puede usar (falta una librería, no hay X11...).

    El mensaje está listo para mostrarle a Gabriel.
    """


@dataclass(frozen=True)
class ScreenImage:
    """Captura de pantalla lista para un modelo de visión (etapa 5, parte 2).

    Uso futuro (NVIDIA NIM u otro proveedor compatible con OpenAI):
        imagen = screen_image_for_vision()
        mensaje = [{"type": "text", "text": "¿Qué hay en la pantalla?"},
                   {"type": "image_url", "image_url": {"url": imagen.to_data_url()}}]
    """

    path: Path
    mime_type: str = "image/png"
    # Metadatos para la parte 2 (no se usan todavía): tamaño y origen.
    extra: dict[str, Any] = field(default_factory=dict)

    def to_bytes(self) -> bytes:
        return Path(self.path).read_bytes()

    def to_base64(self) -> str:
        return base64.b64encode(self.to_bytes()).decode("ascii")

    def to_data_url(self) -> str:
        return f"data:{self.mime_type};base64,{self.to_base64()}"


# ---------------------------------------------------------------------------
# Captura de pantalla (mss, con Pillow como alternativa)
# ---------------------------------------------------------------------------

def _new_capture_path(directory: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = directory / f"captura-{stamp}.png"
    counter = 2
    while candidate.exists():
        candidate = directory / f"captura-{stamp}-{counter}.png"
        counter += 1
    return candidate


def resolve_screenshot_dir(setting: Any) -> Path:
    """Carpeta de las capturas. Vacío = carpeta temporal del sistema (/tmp/cosmo)."""
    if isinstance(setting, str) and setting.strip():
        path = Path(os.path.expanduser(setting.strip()))
        if not path.is_absolute():
            path = BASE_DIR / path
        return path
    return Path(tempfile.gettempdir()) / "cosmo"


def _grab_mss(path: Path, region: Any) -> None:
    import mss
    import mss.tools

    with mss.mss() as sct:
        monitor = region if region is not None else sct.monitors[1]
        shot = sct.grab(monitor)
        mss.tools.to_png(shot.rgb, shot.size, output=str(path))


def _grab_pil(path: Path, region: Any) -> None:
    from PIL import ImageGrab

    image = ImageGrab.grab(bbox=region)
    image.save(path)


def _default_grabbers() -> list[Callable[[Path, Any], None]]:
    # mss es rápido y funciona bien en X11; ImageGrab queda como alternativa.
    return [_grab_mss, _grab_pil]


def capture_screen_to_png(
    path: Path | str,
    region: Any = None,
    grabbers: list[Callable[[Path, Any], None]] | None = None,
) -> Path:
    """Toma una captura de la pantalla y la guarda como PNG en `path`."""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ControlUnavailable(f"No pude crear la carpeta de capturas ({exc}).") from exc
    errors: list[str] = []
    for grabber in grabbers if grabbers is not None else _default_grabbers():
        try:
            grabber(target, region)
            return target
        except Exception as exc:  # Se intenta con el siguiente método
            errors.append(f"{type(exc).__name__}: {exc}")
    detail = "; ".join(errors) if errors else "no hay método de captura disponible"
    raise ControlUnavailable(
        "No pude tomar la captura de pantalla. Instala mss y Pillow con "
        ".venv/bin/pip install -r requirements.txt y revisa que estés en una sesión "
        f"gráfica X11. (Detalle: {detail})"
    )


def screen_image_for_vision(
    *,
    max_width: int = 1280,
    capture: Callable[[Path], Path | str | None] | None = None,
    dest_dir: Path | str | None = None,
) -> ScreenImage:
    """GANCHO para la etapa 5, parte 2: devuelve la pantalla como imagen para un
    modelo de visión (un `ScreenImage`, con archivo, bytes y data URL base64).

    - Toma la captura con mss/Pillow en la carpeta temporal (o en `dest_dir`).
    - Si la pantalla es más ancha que `max_width`, la achica con Pillow para
      gastar menos datos; si no, la deja igual.
    - `capture` permite inyectar otra forma de capturar (pruebas o Windows).
    No se usa todavía: hoy el cerebro de Cosmo es solo de texto.
    """
    directory = Path(dest_dir) if dest_dir is not None else resolve_screenshot_dir("")
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ControlUnavailable(f"No pude crear la carpeta de capturas ({exc}).") from exc
    path = _new_capture_path(directory)
    if capture is not None:
        result = capture(path)
        final = Path(result) if result else path
    else:
        final = capture_screen_to_png(path)
    if max_width and max_width > 0:
        try:
            from PIL import Image

            with Image.open(final) as image:
                if image.width > max_width:
                    height = max(1, round(image.height * max_width / image.width))
                    resized = image.resize((max_width, height))
                    resized.save(final, format="PNG")
        except Exception:
            pass  # Sin Pillow o si no se puede achicar: se manda tal cual
    return ScreenImage(path=Path(final), mime_type="image/png")


# ---------------------------------------------------------------------------
# Avisos de arranque
# ---------------------------------------------------------------------------

def missing_control_dependencies(
    *,
    platform: str | None = None,
    env: dict[str, str] | None = None,
    finder: Callable[[str], bool] | None = None,
    which: Callable[[str], str | None] | None = None,
) -> list[str]:
    """Avisos claros en español si falta algo para controlar mouse y teclado."""
    plat = sys.platform if platform is None else platform
    environ = os.environ if env is None else env
    if finder is None:
        def finder(name: str) -> bool:
            try:
                return importlib.util.find_spec(name) is not None
            except Exception:
                return False
    which_fn = shutil.which if which is None else which
    is_linux = plat.startswith("linux")
    notices: list[str] = []

    if is_linux and not environ.get("DISPLAY"):
        notices.append(
            "No encontré una pantalla X11 (falta la variable DISPLAY). El control del mouse "
            "y el teclado necesita Linux Mint con X11. Mientras tanto no podré controlar el "
            "mouse ni el teclado."
        )
    if not finder("pyautogui"):
        notices.append(
            "Falta instalar pyautogui para controlar el mouse y el teclado. En la carpeta de "
            "Cosmo corre: .venv/bin/pip install -r requirements.txt. Mientras tanto no podré "
            "mover el mouse, hacer clics, escribir ni presionar teclas."
        )
    if is_linux and not finder("tkinter"):
        notices.append(
            "Falta instalar python3-tk (pyautogui lo necesita en Linux). Corre: "
            "sudo apt install python3-tk y vuelve a abrir Cosmo."
        )
    if not finder("mss") and not finder("PIL"):
        notices.append(
            "Falta instalar mss (o Pillow) para tomar capturas de pantalla. Corre: "
            ".venv/bin/pip install -r requirements.txt."
        )
    if is_linux and not finder("Xlib"):
        notices.append(
            "Falta instalar python-xlib para el freno de emergencia del control. Corre: "
            ".venv/bin/pip install -r requirements.txt."
        )
    if is_linux and which_fn("xdotool") is None:
        notices.append(
            "No encontré xdotool: podré escribir texto sin tildes ni eñes, pero no con "
            "tildes, eñes ni símbolos. Para instalarlo: sudo apt install xdotool."
        )
    return notices


# ---------------------------------------------------------------------------
# Backend real (pyautogui + mss + atajo global como freno)
# ---------------------------------------------------------------------------

class RealControlBackend:
    """Control real con pyautogui, capturas con mss/Pillow y freno con atajo global.

    pyautogui se importa solo cuando se usa: si falta, la app arranca igual y
    muestra un aviso claro. Nunca se pasa por el shell (salvo xdotool, que se
    llama con una lista fija de argumentos y solo para tildes y eñes).
    """

    def __init__(
        self,
        stop_hotkey: str = "esc",
        *,
        which: Callable[[str], str | None] = shutil.which,
    ):
        self._stop_hotkey = stop_hotkey or "esc"
        self._which = which
        self._stop_event = threading.Event()
        self._watch = None

    def _pyautogui(self):
        try:
            import pyautogui
        except SystemExit as exc:
            # mouseinfo (de pyautogui) llama a sys.exit si falta tkinter.
            raise ControlUnavailable(
                "No pude cargar pyautogui: falta python3-tk (tkinter), que pyautogui "
                "necesita en Linux. Corre en la terminal: sudo apt install python3-tk "
                "y vuelve a abrir Cosmo."
            ) from exc
        except Exception as exc:
            raise ControlUnavailable(
                "No pude usar pyautogui para controlar el mouse y el teclado. Revisa que "
                "estés en una sesión gráfica X11 y que estén instalados pyautogui, "
                "python3-tk y las librerías del README (pasos 2 y 3). En la carpeta de "
                f"Cosmo corre: .venv/bin/pip install -r requirements.txt. (Detalle: {exc})"
            ) from exc
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.0
        return pyautogui

    # --- Mouse ---

    def screen_size(self) -> tuple[int, int]:
        width, height = self._pyautogui().size()
        return int(width), int(height)

    def position(self) -> tuple[int, int]:
        pos = self._pyautogui().position()
        return int(pos[0]), int(pos[1])

    def move_to(self, x: int, y: int) -> None:
        self._pyautogui().moveTo(x, y, duration=0)

    def click(self, button: str, clicks: int) -> None:
        self._pyautogui().click(button=button, clicks=clicks, interval=0.12)

    # --- Teclado ---

    def write(self, text: str) -> None:
        pyautogui = self._pyautogui()
        if text.isascii():
            pyautogui.write(text, interval=0.02)
            return
        # pyautogui no escribe tildes, eñes ni símbolos raros en Linux X11.
        # xdotool sí; se llama sin shell y con una lista fija de argumentos.
        xdotool = self._which("xdotool")
        if not xdotool:
            raise ControlUnavailable(
                "Para escribir texto con tildes, eñes o símbolos necesito xdotool. "
                "Instálalo con: sudo apt install xdotool. "
                "(El texto sin tildes ni eñes sí se puede escribir.)"
            )
        try:
            # TODO_WINDOWS: en Windows no hay xdotool; usar pyperclip/portapapeles
            # o pyautogui.write de otra forma para tildes y eñes.
            result = subprocess.run(
                [xdotool, "type", "--clearmodifiers", "--delay", "12", "--", text],
                shell=False,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise ControlUnavailable(f"No pude usar xdotool para escribir el texto: {exc}.") from exc
        if result.returncode != 0:
            raise ControlUnavailable(
                "No pude escribir el texto con tildes o símbolos (xdotool falló). "
                "Revisa que la ventana donde quieres escribir esté activa."
            )

    def press_keys(self, keys: list[str]) -> None:
        pyautogui = self._pyautogui()
        if len(keys) == 1:
            pyautogui.press(keys[0])
        else:
            pyautogui.hotkey(*keys)

    # --- Capturas ---

    def screenshot(self, dest_dir: Path) -> Path:
        directory = Path(dest_dir)
        directory.mkdir(parents=True, exist_ok=True)
        path = _new_capture_path(directory)
        return capture_screen_to_png(path)

    # --- Freno de emergencia ---

    def start_stop_watch(self) -> None:
        """Toma la tecla de freno (solo mientras dura la acción) y espera el golpe."""
        from .hotkey import GlobalHotkey

        self._stop_event.clear()
        watch = GlobalHotkey(self._stop_hotkey, on_activate=self._stop_event.set)
        # TODO_WINDOWS: en Windows GlobalHotkey usa pynput; falta probarlo ahí.
        watch.start()
        self._watch = watch

    def stop_stop_watch(self) -> None:
        watch = self._watch
        self._watch = None
        if watch is not None:
            try:
                watch.stop()
            except Exception:
                pass

    def stop_pressed(self) -> bool:
        return self._stop_event.is_set()


# ---------------------------------------------------------------------------
# Motor de control
# ---------------------------------------------------------------------------

class ControlEngine:
    """Valida, pide confirmación y ejecuta las herramientas de control."""

    def __init__(
        self,
        config: ControlConfig,
        *,
        backend: Any = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
        missing_check: Callable[[], list[str]] | None = None,
    ):
        self._config = config
        self._backend = backend if backend is not None else RealControlBackend(config.stop_hotkey)
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._missing_check = missing_check
        self._pending: _PendingControl | None = None

    @property
    def config(self) -> ControlConfig:
        return self._config

    @property
    def enabled(self) -> bool:
        return bool(self._config.enabled)

    @property
    def has_pending(self) -> bool:
        return self._pending is not None

    @property
    def pending_prompt(self) -> str | None:
        return self._pending.prompt if self._pending is not None else None

    # ---------- Avisos de arranque ----------

    def startup_notices(self) -> list[str]:
        """Avisos claros si falta X11, pyautogui, mss u otra cosa."""
        if not self._config.enabled:
            return []
        try:
            if self._missing_check is not None:
                return list(self._missing_check())
            return missing_control_dependencies()
        except Exception:
            return []

    # ---------- Lo que se le muestra al cerebro ----------

    def tool_description(self) -> str:
        """Texto corto para el cerebro con las herramientas de control permitidas."""
        if not self._config.enabled:
            return ""
        screen_text = ""
        try:
            width, height = self._backend.screen_size()
            screen_text = f"La pantalla mide {width} × {height} píxeles (x va de 0 a {width - 1}, y de 0 a {height - 1}).\n"
        except Exception:
            screen_text = ""
        return (
            "Herramientas para controlar el mouse y el teclado (etapa 5, parte 1):\n"
            "Puedes pedirle a la aplicación que mueva el mouse, haga clic, escriba texto, "
            "presione teclas o tome una captura de pantalla, pero tú no lo haces: propones "
            "la acción y la aplicación la revisa, le pide permiso a Gabriel (para clics, "
            "escritura y teclas) y la ejecuta (o no).\n"
            f"{screen_text}"
            "Cuando Gabriel te pida algo de eso, responde ÚNICAMENTE con una línea con este "
            "formato, sin texto extra y sin cercas de código:\n"
            'ACCION: {"tool": "mover_mouse", "args": {"x": 600, "y": 400}}\n'
            "Herramientas permitidas:\n"
            '- "mover_mouse": mueve el mouse suavemente a las coordenadas x, y. '
            '"args" lleva {"x": 600, "y": 400}.\n'
            '- "hacer_clic": hace clic izquierdo, derecho o doble. "args" lleva '
            '{"boton": "izquierdo"} o {"boton": "derecho"} o {"boton": "doble"}; '
            'puede llevar "x" e "y" para moverse antes (por ejemplo {"boton": "izquierdo", '
            '"x": 600, "y": 400}). Sin x ni y, hace clic donde esté el mouse.\n'
            '- "escribir_texto": escribe un texto donde esté el cursor. "args" lleva '
            '{"texto": "hola"}. No lleva saltos de línea.\n'
            '- "presionar_teclas": presiona una tecla o un atajo. "args" lleva '
            '{"teclas": "enter"} o {"teclas": "ctrl+c"} (también ctrl+v, ctrl+a, tab, esc, '
            "flechas, f1 a f12 y combinaciones con ctrl, alt, shift o win).\n"
            '- "capturar_pantalla": toma una captura de pantalla y la guarda en un archivo '
            'temporal. "args" lleva {}.\n'
            '- "secuencia": hace varios pasos seguidos con una sola confirmación (máximo '
            f"{self._config.max_steps} pasos). \"args\" lleva {{\"pasos\": [{{\"tool\": "
            '"mover_mouse", "args": {"x": 600, "y": 400}}, {"tool": "hacer_clic", '
            '"args": {"boton": "izquierdo"}}]}.\n'
            "Reglas:\n"
            "- No inventes herramientas, teclas ni coordenadas. Si no sabes dónde está algo "
            "en la pantalla, no adivines coordenadas: pide una captura de pantalla o "
            "pregúntale a Gabriel.\n"
            "- Nunca digas que ya moviste el mouse, hiciste clic o escribiste: la aplicación "
            "se encarga y te dirá qué responder.\n"
            "- Si Gabriel solo conversa o pregunta algo que no es una acción, responde "
            "normal (sin ACCION).\n"
        )

    # ---------- Entrada de Gabriel ----------

    def handle_user_text(self, text: str) -> str | None:
        """Atiende confirmaciones ("sí"/"no") y pedidos directos de control.

        Devuelve la respuesta de Cosmo, o None si el texto no es para el control
        (en ese caso sigue su camino normal).
        """
        if not self._config.enabled:
            return None
        stripped = (text or "").strip()
        if not stripped:
            return None

        if self._pending is not None:
            answer = parse_yes_no(stripped)
            if answer is not None:
                return self.answer_confirmation(answer)
            # Cambió de tema: se cancela la pregunta y se sigue normal.
            self._pending = None

        request = parse_control_command(stripped)
        if request is None:
            return None
        return self.request_action(request.tool, request.args)

    def answer_confirmation(self, affirmative: bool) -> str | None:
        """Responde al "sí" o "no" de Gabriel sobre la acción pendiente."""
        pending = self._pending
        self._pending = None
        if pending is None:
            return None
        if not affirmative:
            return pending.no_reply
        return self._execute(list(pending.steps), pending.is_sequence)

    def cancel_pending(self) -> None:
        self._pending = None

    # ---------- Pedidos del cerebro o directos ----------

    def request_action(self, tool: str, args: dict[str, Any] | None = None) -> str:
        """Valida una acción pedida por el cerebro o por un comando directo."""
        if not self._config.enabled:
            return MSG_CONTROL_DISABLED
        name = normalize_control_tool(str(tool or ""))
        if not name:
            return "No entendí qué acción quieres que haga."
        if name not in _TOOL_CANONICAL:
            return (
                f'No puedo hacer eso: "{tool}" no es una herramienta de control permitida. '
                "Solo puedo mover el mouse, hacer clic, escribir texto, presionar teclas, "
                "tomar una captura de pantalla o hacer una secuencia de pasos."
            )
        clean_args = dict(args or {})
        if name == "secuencia":
            return self._request_sequence(clean_args)
        step, error = self._build_step(name, clean_args)
        if step is None:
            return error or "No entendí qué acción quieres que haga."
        return self._submit([step], is_sequence=False)

    def _submit(self, steps: list[_Step], *, is_sequence: bool) -> str:
        needs_confirm = any(step.kind in CONFIRM_KINDS for step in steps)
        if needs_confirm and self._config.confirm:
            pending = _PendingControl(
                steps=tuple(steps),
                is_sequence=is_sequence,
                prompt=self._prompt(steps, is_sequence),
                no_reply=self._no_reply(steps, is_sequence),
            )
            self._pending = pending
            return pending.prompt
        return self._execute(steps, is_sequence)

    def _request_sequence(self, args: dict[str, Any]) -> str:
        raw_steps = args.get("pasos", args.get("steps", args.get("acciones")))
        if raw_steps is None:
            return (
                "¿Qué pasos quieres que haga? Mándame una lista en \"pasos\", por ejemplo: "
                'mover el mouse a 600, 400 y hacer clic izquierdo.'
            )
        if not isinstance(raw_steps, (list, tuple)) or not raw_steps:
            return (
                'La secuencia no tiene pasos. "pasos" debe ser una lista con al menos un '
                "paso; por ejemplo: "
                '[{"tool": "mover_mouse", "args": {"x": 600, "y": 400}}, '
                '{"tool": "hacer_clic", "args": {"boton": "izquierdo"}}].'
            )
        if len(raw_steps) > self._config.max_steps:
            return (
                f"La secuencia tiene {len(raw_steps)} pasos y el máximo es "
                f"{self._config.max_steps} (max_steps en [control] de config.toml). "
                "No la ejecuté; divídela en partes más cortas."
            )
        steps: list[_Step] = []
        for number, raw in enumerate(raw_steps, start=1):
            if not isinstance(raw, dict):
                return (
                    f"El paso {number} de la secuencia no es válido: cada paso debe ser un "
                    'bloque como {"tool": "hacer_clic", "args": {"boton": "izquierdo"}}. '
                    "No ejecuté nada."
                )
            raw_tool = raw.get("tool", raw.get("herramienta", raw.get("accion", raw.get("acción"))))
            raw_args = raw.get("args", raw.get("argumentos", raw.get("datos")))
            if not isinstance(raw_args, dict):
                raw_args = {
                    k: v
                    for k, v in raw.items()
                    if k not in ("tool", "herramienta", "accion", "acción", "args", "argumentos", "datos")
                }
            name = normalize_control_tool(str(raw_tool or ""))
            if name == "secuencia":
                return (
                    f"El paso {number} de la secuencia no es válido: no se pueden meter "
                    "secuencias dentro de otra secuencia. No ejecuté nada."
                )
            if not isinstance(raw_tool, str) or name not in _TOOL_CANONICAL:
                return (
                    f'El paso {number} de la secuencia no es válido: "{raw_tool}" no es una '
                    "herramienta de control permitida. No ejecuté nada."
                )
            step, error = self._build_step(name, dict(raw_args))
            if step is None:
                return f"El paso {number} de la secuencia no es válido: {error} No ejecuté nada."
            steps.append(step)
        return self._submit(steps, is_sequence=True)

    # ---------- Validación de cada herramienta ----------

    def _check_coords(self, x: int, y: int) -> str | None:
        try:
            width, height = self._backend.screen_size()
        except ControlUnavailable as exc:
            return str(exc)
        except Exception as exc:
            return f"No pude leer el tamaño de la pantalla: {exc}. Revisa que estés en una sesión gráfica X11."
        if not (0 <= x < width and 0 <= y < height):
            return (
                f"Las coordenadas ({x}, {y}) están fuera de la pantalla, que mide "
                f"{width} × {height} (x de 0 a {width - 1}, y de 0 a {height - 1}). "
                "No moví el mouse."
            )
        return None

    def _build_step(self, name: str, args: dict[str, Any]) -> tuple[_Step | None, str | None]:
        if name == "mover_mouse":
            raw_x = args.get("x", args.get("pos_x", args.get("coordenada_x")))
            raw_y = args.get("y", args.get("pos_y", args.get("coordenada_y")))
            x = _as_int(raw_x)
            y = _as_int(raw_y)
            if x is None or y is None:
                return None, (
                    "¿A qué posición quieres que mueva el mouse? Dime las coordenadas x e y, "
                    "por ejemplo: mueve el mouse a 600, 400."
                )
            error = self._check_coords(x, y)
            if error is not None:
                return None, error
            return _Step("mover", x=x, y=y, label=f"({x}, {y})"), None

        if name == "hacer_clic":
            parsed = normalize_click(
                args.get("boton", args.get("button", args.get("tipo"))),
                args.get("veces", args.get("clicks", args.get("cantidad"))),
            )
            if parsed is None:
                return None, (
                    "No entendí qué clic quieres. Usa boton = \"izquierdo\", \"derecho\" o "
                    '"doble" (y veces = 1 o 2).'
                )
            button, clicks, label = parsed
            raw_x = args.get("x", args.get("pos_x", args.get("coordenada_x")))
            raw_y = args.get("y", args.get("pos_y", args.get("coordenada_y")))
            if raw_x is None and raw_y is None:
                return _Step("clic", button=button, clicks=clicks, label=label), None
            x = _as_int(raw_x)
            y = _as_int(raw_y)
            if x is None or y is None:
                return None, (
                    "Para hacer clic en una posición dime las dos coordenadas x e y, "
                    "por ejemplo: haz clic en 600, 400."
                )
            error = self._check_coords(x, y)
            if error is not None:
                return None, error
            return _Step("clic", x=x, y=y, button=button, clicks=clicks, label=label), None

        if name == "escribir_texto":
            text = _first_text(args, ("texto", "text", "contenido", "mensaje", "cadena"))
            if text is None or not text.strip():
                return None, (
                    "¿Qué texto quieres que escriba? Dime el texto exacto, "
                    'por ejemplo: escribe exactamente hola.'
                )
            if any(ch in text for ch in "\n\r\t"):
                return None, (
                    "El texto no puede tener saltos de línea ni tabuladores. Si quieres pasar "
                    "de línea, pídeme aparte presionar Enter. No escribí nada."
                )
            max_chars = self._config.max_text_chars
            if len(text) > max_chars:
                return None, (
                    f"El texto tiene {len(text)} caracteres y el máximo es {max_chars} "
                    "(max_text_chars en [control] de config.toml). No escribí nada."
                )
            return _Step("escribir", text=text, label=short_text(text)), None

        if name == "presionar_teclas":
            raw = None
            for key in ("teclas", "tecla", "keys", "key", "atajo", "combinacion", "combinación"):
                if key in args and args[key] is not None:
                    raw = args[key]
                    break
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                return None, (
                    "¿Qué tecla quieres que presione? Por ejemplo: presiona enter o "
                    "presiona ctrl+c."
                )
            keys, bad = normalize_keys(raw)
            if keys is None:
                bad_text = f' "{bad}"' if bad else ""
                return None, (
                    f"No puedo presionar{bad_text}: no está en la lista de teclas permitidas. "
                    "Usa letras, números, Enter, Tab, Esc, Espacio, Backspace, Supr, Inicio, "
                    "Fin, flechas, F1 a F12 y combinaciones con Ctrl, Alt, Shift o Win "
                    '(por ejemplo "ctrl+c"). No presioné nada.'
                )
            return _Step("teclas", keys=tuple(keys), label=pretty_keys(keys)), None

        if name == "capturar_pantalla":
            return _Step("captura"), None

        return None, (
            f'No puedo hacer eso: "{name}" no es una herramienta de control permitida.'
        )

    # ---------- Confirmación ----------

    def _where(self, step: _Step) -> str:
        if step.x is not None and step.y is not None:
            return f" en ({step.x}, {step.y})"
        return " donde está el mouse"

    def _describe_step(self, step: _Step) -> str:
        if step.kind == "mover":
            return f"mover el mouse a ({step.x}, {step.y})"
        if step.kind == "clic":
            return f"hacer {step.label}{self._where(step)}"
        if step.kind == "escribir":
            return f"escribir «{short_text(step.text)}»"
        if step.kind == "teclas":
            return f"presionar {step.label}"
        if step.kind == "captura":
            return "tomar una captura de pantalla"
        return step.kind

    def _prompt(self, steps: list[_Step], is_sequence: bool) -> str:
        if is_sequence:
            n = len(steps)
            title = (
                f"¿Hago estos {n} pasos? (sí o no)"
                if n != 1
                else "¿Hago este paso? (sí o no)"
            )
            lines = [f"{i}. {self._describe_step(step)}" for i, step in enumerate(steps, start=1)]
            return title + "\n" + "\n".join(lines)
        step = steps[0]
        if step.kind == "clic":
            return f"¿Hago {step.label}{self._where(step)}? (sí o no)"
        if step.kind == "escribir":
            return f"¿Escribo «{short_text(step.text)}»? (sí o no)"
        if step.kind == "teclas":
            return f"¿Presiono {step.label}? (sí o no)"
        return f"¿Hago {self._describe_step(step)}? (sí o no)"

    def _no_reply(self, steps: list[_Step], is_sequence: bool) -> str:
        if is_sequence:
            return "Listo, no hice la secuencia."
        kind = steps[0].kind
        if kind == "clic":
            return "Listo, no hice clic."
        if kind == "escribir":
            return "Listo, no escribí nada."
        if kind == "teclas":
            return "Listo, no presioné teclas."
        return "Listo, no lo hice."

    # ---------- Ejecución ----------

    def _stopped_message(self, step_no: int, total: int, is_sequence: bool) -> str:
        if not is_sequence:
            return "Frené la acción antes de terminar."
        return (
            f"Frené la secuencia en el paso {step_no} de {total}. "
            "Lo que faltaba no se hizo."
        )

    def _timeout_message(self, step_no: int, total: int, is_sequence: bool) -> str:
        limit = _seconds_text(self._config.time_limit)
        if not is_sequence:
            return f"Me pasé del tiempo límite ({limit}) y frené la acción antes de terminar."
        return (
            f"Me pasé del tiempo límite ({limit}) y frené la secuencia en el paso "
            f"{step_no} de {total}. No hice los pasos que faltaban."
        )

    def _execute(self, steps: list[_Step], is_sequence: bool) -> str:
        backend = self._backend
        try:
            backend.start_stop_watch()
        except ControlUnavailable as exc:
            return str(exc)
        except Exception as exc:
            from .hotkey import pretty_hotkey

            brake = pretty_hotkey(self._config.stop_hotkey)
            return (
                f"No pude activar el freno de emergencia ({brake}): {exc}. No ejecuté nada. "
                "Revisa stop_hotkey en [control] de config.toml."
            )

        total = len(steps)
        limit = self._config.time_limit
        start = self._clock()
        outputs: list[tuple[str, str | None]] = []
        try:
            for index, step in enumerate(steps):
                if backend.stop_pressed():
                    return self._stopped_message(index + 1, total, is_sequence)
                if self._clock() - start > limit:
                    return self._timeout_message(index + 1, total, is_sequence)
                status, output, capture = self._run_step(step, start)
                if status == "stopped":
                    return self._stopped_message(index + 1, total, is_sequence)
                if status == "timeout":
                    return self._timeout_message(index + 1, total, is_sequence)
                outputs.append((output or "", capture))
                if index < total - 1:
                    remaining = float(self._config.step_pause)
                    while remaining > 1e-9:
                        if backend.stop_pressed():
                            return self._stopped_message(index + 2, total, is_sequence)
                        if self._clock() - start > limit:
                            return self._timeout_message(index + 2, total, is_sequence)
                        chunk = min(0.05, remaining)
                        self._sleep(chunk)
                        remaining -= chunk
        except ControlUnavailable as exc:
            return str(exc)
        except Exception as exc:  # Red de seguridad: la app nunca se cae
            return f"No pude terminar la acción: {exc}. No seguí con lo que faltaba."
        finally:
            try:
                backend.stop_stop_watch()
            except Exception:
                pass

        if is_sequence:
            if total == 1:
                lines = ["Listo, hice el paso."]
            else:
                lines = [f"Listo, hice los {total} pasos."]
            for _, capture in outputs:
                if capture:
                    lines.append(f"Captura guardada en: {capture}")
            return "\n".join(lines)
        output = outputs[0][0] if outputs else ""
        return f"Listo, {output}."

    def _run_step(self, step: _Step, start: float) -> tuple[str, str | None, str | None]:
        backend = self._backend
        if step.kind == "mover":
            status = self._move_mouse(int(step.x), int(step.y), start)
            if status != "ok":
                return status, None, None
            return "ok", f"moví el mouse a ({step.x}, {step.y})", None

        if step.kind == "clic":
            if step.x is not None and step.y is not None:
                status = self._move_mouse(int(step.x), int(step.y), start)
                if status != "ok":
                    return status, None, None
            backend.click(step.button, step.clicks)
            return "ok", f"hice {step.label}{self._where(step)}", None

        if step.kind == "escribir":
            backend.write(step.text)
            return "ok", f"escribí «{short_text(step.text)}»", None

        if step.kind == "teclas":
            backend.press_keys(list(step.keys))
            return "ok", f"presioné {step.label}", None

        if step.kind == "captura":
            dest = resolve_screenshot_dir(self._config.screenshot_dir)
            path = backend.screenshot(dest)
            return "ok", f"guardé la captura en {path}", str(path)

        return "ok", step.kind, None

    def _move_mouse(self, x: int, y: int, start: float) -> str:
        """Mueve el mouse suavemente (con curva) y deja ver el recorrido.

        Revisa el freno y el tiempo límite en cada tramo corto (~30 ms), así
        Gabriel puede parar el mouse a mitad de camino con la tecla de freno.
        """
        backend = self._backend
        sx, sy = backend.position()
        dx, dy = x - sx, y - sy
        distance = math.hypot(dx, dy)
        if distance < 1:
            if backend.stop_pressed():
                return "stopped"
            backend.move_to(x, y)
            return "ok"
        speed = max(1.0, float(self._config.mouse_speed))
        duration = max(0.15, min(3.0, distance / speed))
        chunks = max(2, int(round(duration / 0.03)))
        chunk_time = duration / chunks
        limit = self._config.time_limit
        for i in range(1, chunks + 1):
            if backend.stop_pressed():
                return "stopped"
            if self._clock() - start > limit:
                return "timeout"
            if i == chunks:
                px, py = x, y
            else:
                t = i / chunks
                eased = t * t * (3 - 2 * t)  # arranca suave y frena suave
                px = round(sx + dx * eased)
                py = round(sy + dy * eased)
            backend.move_to(int(px), int(py))
            self._sleep(chunk_time)
        return "ok"
