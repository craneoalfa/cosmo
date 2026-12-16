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
