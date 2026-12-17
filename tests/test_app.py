"""Pruebas de arranque de la app (sin pantalla, sin bandeja y sin atajo reales)."""

from __future__ import annotations

import pytest

try:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from cosmo import app as app_module
    from cosmo.brain import Message
    from cosmo.config import MSG_NO_CONFIG, AppConfig, BrainConfig, ConfigError
    from cosmo.hotkey import HotkeyError
    from cosmo.tray import TrayError
except ImportError as exc:  # Falta PySide6 o librerías del sistema (libGL, etc.)
    pytest.skip(f"La interfaz gráfica no está disponible aquí: {exc}", allow_module_level=True)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_prepare_sin_config_avisa(monkeypatch):
    def falla():
        raise ConfigError(MSG_NO_CONFIG)

    monkeypatch.setattr(app_module, "load_config", falla)
    config, brain, notice = app_module._prepare()
    assert config is None and brain is None
    assert notice == MSG_NO_CONFIG


def test_prepare_sin_llave_avisa(monkeypatch):
    cfg = AppConfig(brain=BrainConfig(provider="gemini", api_key="PON_TU_LLAVE_AQUI"))
    monkeypatch.setattr(app_module, "load_config", lambda: cfg)
    config, brain, notice = app_module._prepare()
    assert config is cfg and brain is None
    assert "Me falta la llave" in notice


def test_prepare_con_cerebro_falso(monkeypatch):
    cfg = AppConfig(brain=BrainConfig(provider="gemini", api_key="x", model="gemini-2.5-flash"))

    class Cerebro:
        def stream(self, messages):
            yield "ok"

    monkeypatch.setattr(app_module, "load_config", lambda: cfg)
    monkeypatch.setattr(app_module, "create_brain", lambda b: Cerebro())
    config, brain, notice = app_module._prepare()
    assert config is cfg
    assert notice is None
    assert list(brain.stream([Message("user", "hola")])) == ["ok"]


def test_main_arranca_y_cierra_sin_bandeja_ni_atajo(qapp, monkeypatch, capsys):
    """Simula la nube: no hay bandeja ni pantalla para el atajo. La app debe arrancar igual."""

    def sin_bandeja(self):
        raise TrayError("No pude mostrar el ícono en la bandeja del sistema.")

    def sin_atajo(self):
        raise HotkeyError('No pude activar el atajo "ctrl+space".')

    monkeypatch.setattr(app_module.TrayIcon, "start", sin_bandeja)
    monkeypatch.setattr(app_module.GlobalHotkey, "start", sin_atajo)

    # Cierra el bucle de Qt apenas arranque.
    QTimer.singleShot(300, qapp.quit)
    codigo = app_module.main([])
    assert codigo == 0

    errores = capsys.readouterr().err
    assert "bandeja" in errores
    assert "ctrl+space" in errores


def test_prepare_voice_sin_config_queda_apagada():
    from cosmo.config import VoiceConfig

    voice, cfg, notices = app_module._prepare_voice(None)
    assert voice is None
    assert cfg == VoiceConfig(enabled=False)
    assert notices == []


def test_prepare_voice_desactivada_no_crea_motor(monkeypatch):
    from cosmo.config import VoiceConfig

    cfg = AppConfig(voice=VoiceConfig(enabled=False))

    def no_llamar(c):
        raise AssertionError("no debía crear el motor de voz")

    monkeypatch.setattr(app_module, "VoiceEngine", no_llamar)
    voice, voice_cfg, notices = app_module._prepare_voice(cfg)
    assert voice is None
    assert voice_cfg.enabled is False
    assert notices == []


def test_prepare_voice_devuelve_avisos_sin_tumbar_la_app(monkeypatch):
    from cosmo.config import VoiceConfig

    class MotorFalso:
        def __init__(self, config):
            self.config = config

        def startup_notices(self):
            return ["Falta instalar Piper para que Cosmo te hable."]

    monkeypatch.setattr(app_module, "VoiceEngine", MotorFalso)
    cfg = AppConfig(voice=VoiceConfig())
    voice, voice_cfg, notices = app_module._prepare_voice(cfg)
    assert isinstance(voice, MotorFalso)
    assert voice_cfg.enabled is True
    assert notices == ["Falta instalar Piper para que Cosmo te hable."]


def test_prepare_voice_si_el_motor_falla_sigue_solo_texto(monkeypatch):
    from cosmo.config import VoiceConfig

    def revienta(config):
        raise RuntimeError("sin audio")

    monkeypatch.setattr(app_module, "VoiceEngine", revienta)
    cfg = AppConfig(voice=VoiceConfig())
    voice, voice_cfg, notices = app_module._prepare_voice(cfg)
    assert voice is None
    assert voice_cfg.enabled is False
    assert len(notices) == 1
    assert "sin audio" in notices[0]
    assert "texto" in notices[0]
