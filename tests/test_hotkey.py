"""Pruebas del atajo global (sin pantalla: solo validación y errores claros)."""

import sys

import pytest

from cosmo.hotkey import (
    GlobalHotkey,
    HotkeyError,
    _split_hotkey,
    _X11Hotkey,
    pretty_hotkey,
    to_pynput_hotkey,
)


def test_convierte_atajo_para_pynput():
    assert to_pynput_hotkey("ctrl+space") == "<ctrl>+<space>"
    assert to_pynput_hotkey("Ctrl + Alt + C") == "<ctrl>+<alt>+c"
    assert to_pynput_hotkey("f9") == "<f9>"
    assert to_pynput_hotkey("super+enter") == "<cmd>+<enter>"


def test_atajo_bonito_para_la_ventana():
    assert pretty_hotkey("ctrl+space") == "Ctrl+Espacio"
    assert pretty_hotkey("ctrl+alt+c") == "Ctrl+Alt+C"
    assert pretty_hotkey("f9") == "F9"


def test_atajo_invalido():
    with pytest.raises(HotkeyError) as excinfo:
        _split_hotkey("ctrl+ñandú")
    assert "ñandú" in str(excinfo.value)
    with pytest.raises(HotkeyError):
        _split_hotkey("   ")


def test_backend_por_sistema_operativo():
    """Linux usa X11 (python-xlib); Windows/macOS usan pynput."""
    import inspect

    import cosmo.hotkey as hotkey_mod

    source = inspect.getsource(hotkey_mod.GlobalHotkey.start)
    assert 'sys.platform.startswith("linux")' in source
    assert "_X11Hotkey" in source
    assert "_PynputHotkey" in source


def test_sin_pantalla_da_error_claro(monkeypatch):
    """En la nube no hay DISPLAY: el atajo falla con un aviso entendible, no con un crash."""
    if sys.platform.startswith("linux") is False:
        pytest.skip("solo Linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    hotkey = GlobalHotkey("ctrl+space", on_activate=lambda: None)
    with pytest.raises(HotkeyError) as excinfo:
        hotkey.start()
    texto = str(excinfo.value)
    assert "ctrl+space" in texto
    assert "X11" in texto or "pantalla" in texto


def test_atajo_debe_tener_una_tecla_normal():
    impl = _X11Hotkey("ctrl+alt", ["ctrl", "alt"], on_activate=lambda: None)
    with pytest.raises(HotkeyError) as excinfo:
        impl.start()
    assert "una sola tecla normal" in str(excinfo.value)


def test_atajo_del_microfono_es_valido_y_soporta_soltar():
    import inspect

    from cosmo.config import DEFAULT_VOICE_HOTKEY

    assert _split_hotkey(DEFAULT_VOICE_HOTKEY) == ["ctrl", "alt", "v"]
    assert pretty_hotkey(DEFAULT_VOICE_HOTKEY) == "Ctrl+Alt+V"
    firma = inspect.signature(GlobalHotkey.__init__)
    assert "on_release" in firma.parameters
    assert "on_release" in inspect.signature(_X11Hotkey.__init__).parameters


def test_llamar_y_soltar_el_atajo_del_microfono(monkeypatch):
    """Con on_release, el atajo llama a las dos funciones (X11 se simula aquí)."""
    if not sys.platform.startswith("linux"):
        pytest.skip("solo Linux")
    import cosmo.hotkey as hotkey_mod

    eventos = []

    class X11Falso:
        def __init__(self, hotkey, parts, on_activate, on_release=None):
            self._on_activate = on_activate
            self._on_release = on_release

        def start(self):
            eventos.append("start")
            self._on_activate()
            self._on_release()

        def stop(self):
            eventos.append("stop")

    monkeypatch.setattr(hotkey_mod, "_X11Hotkey", X11Falso)
    hotkey = GlobalHotkey(
        "ctrl+alt+v",
        on_activate=lambda: eventos.append("apretado"),
        on_release=lambda: eventos.append("soltado"),
    )
    hotkey.start()
    hotkey.stop()
    assert eventos == ["start", "apretado", "soltado", "stop"]
