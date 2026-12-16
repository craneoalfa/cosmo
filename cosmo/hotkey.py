"""Atajo de teclado global: funciona aunque Cosmo no tenga el foco.

- Linux (X11): usa python-xlib directamente (no necesita permisos de administrador
  ni compilar nada). En Wayland puede no funcionar.
- Windows / macOS: usa pynput (GlobalHotKeys). PENDIENTE de probar en Windows.
"""

from __future__ import annotations

import re
import select
import threading
import time
from typing import Callable

_MODIFIERS = {
    "ctrl": "<ctrl>",
    "control": "<ctrl>",
    "alt": "<alt>",
    "shift": "<shift>",
    "cmd": "<cmd>",
    "super": "<cmd>",
    "win": "<cmd>",
}

_SPECIAL = {
    "space": "<space>",
    "enter": "<enter>",
    "return": "<enter>",
    "tab": "<tab>",
    "esc": "<esc>",
    "escape": "<esc>",
}

_PRETTY = {
    "ctrl": "Ctrl",
    "control": "Ctrl",
    "alt": "Alt",
    "shift": "Shift",
    "cmd": "Super",
    "super": "Super",
    "win": "Windows",
    "space": "Espacio",
    "enter": "Enter",
    "return": "Enter",
    "tab": "Tab",
    "esc": "Esc",
    "escape": "Esc",
}


class HotkeyError(Exception):
    """No se pudo activar el atajo. El mensaje está listo para mostrar."""


def pretty_hotkey(text: str) -> str:
    """Muestra "ctrl+space" como "Ctrl+Espacio" para la interfaz."""
    parts = [part.strip().lower() for part in text.split("+") if part.strip()]
    shown = []
    for part in parts:
        if part in _PRETTY:
            shown.append(_PRETTY[part])
        elif len(part) == 1 or re.fullmatch(r"f([1-9]|1[0-2])", part):
            shown.append(part.upper())
        else:
            shown.append(part)
    return "+".join(shown) or text


def _split_hotkey(text: str) -> list[str]:
    """Valida el atajo y lo devuelve en partes: ["ctrl", "space"]."""
    parts = [part.strip().lower() for part in text.split("+") if part.strip()]
    if not parts:
        raise HotkeyError(f'El atajo "{text}" está vacío. Usa, por ejemplo, "ctrl+space".')
    for part in parts:
        valid = (
            part in _MODIFIERS
            or part in _SPECIAL
            or len(part) == 1
            or re.fullmatch(r"f([1-9]|1[0-2])", part)
        )
        if not valid:
            raise HotkeyError(
                f'No reconozco la tecla "{part}" del atajo "{text}". '
                'Ejemplos válidos: "ctrl+space", "ctrl+alt+c", "f9".'
            )
    return parts


def to_pynput_hotkey(text: str) -> str:
    """Convierte "ctrl+space" al formato de pynput: "<ctrl>+<space>"."""
    result = []
    for part in _split_hotkey(text):
        if part in _MODIFIERS:
            result.append(_MODIFIERS[part])
        elif part in _SPECIAL:
            result.append(_SPECIAL[part])
        elif len(part) == 1:
            result.append(part)
        else:
            result.append(f"<{part}>")
    return "+".join(result)


class _X11Hotkey:
    """Linux (X11): toma el atajo con XGrabKey usando python-xlib."""

    _X11_MODIFIERS = {
        "ctrl": "ControlMask",
        "control": "ControlMask",
        "alt": "Mod1Mask",
        "shift": "ShiftMask",
        "cmd": "Mod4Mask",
        "super": "Mod4Mask",
        "win": "Mod4Mask",
    }
    _X11_KEYSYMS = {
        "space": "space",
        "enter": "Return",
        "return": "Return",
        "tab": "Tab",
        "esc": "Escape",
        "escape": "Escape",
    }

    def __init__(self, hotkey: str, parts: list[str], on_activate: Callable[[], None]):
        self._hotkey = hotkey
        self._parts = parts
        self._on_activate = on_activate
        self._display = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last_fire = 0.0

    def start(self) -> None:
        try:
            from Xlib import X, XK, display
        except Exception as exc:
            raise HotkeyError(
                f"Falta la librería python-xlib para el atajo ({exc}). "
                "Instala las dependencias con: pip install -r requirements.txt"
            ) from exc

        keys = [p for p in self._parts if p not in self._X11_MODIFIERS]
        if len(keys) != 1:
            raise HotkeyError(
                f'El atajo "{self._hotkey}" debe tener una sola tecla normal '
                '(por ejemplo "ctrl+space" o "ctrl+alt+c").'
            )

        try:
            self._display = display.Display()
        except Exception as exc:
            raise HotkeyError(
                f'No pude conectarme a la pantalla para el atajo "{self._hotkey}" ({exc}). '
                "En Linux necesita una sesión gráfica X11; en Wayland puede no funcionar. "
                "Mientras tanto, abre la ventana desde el ícono de la bandeja."
            ) from exc

        try:
            mod_mask = 0
            for part in self._parts:
                if part in self._X11_MODIFIERS:
                    mod_mask |= getattr(X, self._X11_MODIFIERS[part])

            key = keys[0]
            if key in self._X11_KEYSYMS:
                sym_name = self._X11_KEYSYMS[key]
            elif re.fullmatch(r"f([1-9]|1[0-2])", key):
                sym_name = key.upper()
            else:
                sym_name = key
            keysym = XK.string_to_keysym(sym_name)
            keycode = self._display.keysym_to_keycode(keysym) if keysym else 0
            if not keycode:
                raise HotkeyError(f'No pude encontrar la tecla "{key}" en este teclado.')

            root = self._display.screen().root
            # Se toma también con BloqueoMayúsculas y BloqNum activos.
            for extra in (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask):
                root.grab_key(
                    keycode,
                    mod_mask | extra,
                    True,
                    X.GrabModeAsync,
                    X.GrabModeAsync,
                )
            self._display.sync()
            self._keycode = keycode
            self._mod_mask = mod_mask
        except HotkeyError:
            self._close_display()
            raise
        except Exception as exc:
            self._close_display()
            raise HotkeyError(
                f'No pude activar el atajo "{self._hotkey}" ({exc}). '
                'Puede que otra app ya lo esté usando (por ejemplo, el cambiador de '
                'idioma del sistema). Cambia hotkey en config.toml, por ejemplo a '
                '"ctrl+alt+c".'
            ) from exc

        self._thread = threading.Thread(target=self._loop, name="cosmo-hotkey", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        from Xlib import X

        fd = self._display.fileno()
        while not self._stop.is_set():
            try:
                ready, _, _ = select.select([fd], [], [], 0.2)
            except Exception:
                break
            if not ready:
                continue
            while self._display.pending_events():
                event = self._display.next_event()
                if event.type != X.KeyPress or event.detail != self._keycode:
                    continue
                if (event.state & self._mod_mask) != self._mod_mask:
                    continue
                now = time.monotonic()
                if now - self._last_fire < 0.4:  # evita el rebote si dejan la tecla oprimida
                    continue
                self._last_fire = now
                try:
                    self._on_activate()
                except Exception:
                    pass
            self._display.flush()

    def _close_display(self) -> None:
        if self._display is not None:
            try:
                self._display.close()
            except Exception:
                pass
            self._display = None

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        self._close_display()


class _PynputHotkey:
    """Windows / macOS: usa pynput. PENDIENTE de probar en Windows."""

    def __init__(self, hotkey: str, on_activate: Callable[[], None]):
        self._hotkey = hotkey
        self._on_activate = on_activate
        self._listener = None

    def start(self) -> None:
        combo = to_pynput_hotkey(self._hotkey)
        try:
            # TODO_WINDOWS: confirmar que Ctrl+Espacio llega aquí con la ventana escondida.
            from pynput import keyboard

            self._listener = keyboard.GlobalHotKeys({combo: self._handle})
            self._listener.start()
        except Exception as exc:
            raise HotkeyError(
                f'No pude activar el atajo "{self._hotkey}" ({exc}). '
                "Mientras tanto, abre la ventana desde el ícono de la bandeja."
            ) from exc

    def _handle(self) -> None:
        # Corre en el hilo del teclado; la app lo conecta a una señal de Qt.
        try:
            self._on_activate()
        except Exception:
            pass

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None


class GlobalHotkey:
    """Escucha un atajo de teclado en todo el sistema y llama a on_activate."""

    def __init__(self, hotkey: str, on_activate: Callable[[], None]):
        self._hotkey = hotkey
        self._on_activate = on_activate
        self._impl = None

    def start(self) -> None:
        import sys

        parts = _split_hotkey(self._hotkey)
        if sys.platform.startswith("linux"):
            self._impl = _X11Hotkey(self._hotkey, parts, self._on_activate)
        else:
            self._impl = _PynputHotkey(self._hotkey, self._on_activate)
        self._impl.start()

    def stop(self) -> None:
        if self._impl is not None:
            self._impl.stop()
            self._impl = None
