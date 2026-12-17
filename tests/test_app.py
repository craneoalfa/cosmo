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


def test_prepare_memory_sin_config_queda_apagada():
    from cosmo.config import MemoryConfig

    memory, cfg, notices = app_module._prepare_memory(None)
    assert memory is None
    assert cfg == MemoryConfig(enabled=False)
    assert notices == []


def test_prepare_memory_desactivada_no_crea_motor(monkeypatch):
    from cosmo.config import MemoryConfig

    cfg = AppConfig(memory=MemoryConfig(enabled=False))

    def no_llamar(c):
        raise AssertionError("no debía crear el motor de memoria")

    monkeypatch.setattr(app_module, "MemoryEngine", no_llamar)
    memory, memory_cfg, notices = app_module._prepare_memory(cfg)
    assert memory is None
    assert memory_cfg.enabled is False
    assert notices == []


def test_prepare_memory_activa_crea_motor_y_devuelve_avisos(tmp_path):
    from cosmo.config import MemoryConfig
    from cosmo.memory import MemoryEngine

    ruta = tmp_path / "memory.json"
    ruta.write_text("{dañado", encoding="utf-8")
    cfg = AppConfig(memory=MemoryConfig(path=str(ruta)))
    memory, memory_cfg, notices = app_module._prepare_memory(cfg)
    assert isinstance(memory, MemoryEngine)
    assert memory_cfg.enabled is True
    assert len(notices) == 1
    assert "dañado" in notices[0]


def test_prepare_memory_activa_sin_archivo_crea_la_carpeta(tmp_path):
    from cosmo.config import MemoryConfig

    ruta = tmp_path / "cosmo" / "memory.json"
    cfg = AppConfig(memory=MemoryConfig(path=str(ruta)))
    memory, memory_cfg, notices = app_module._prepare_memory(cfg)
    assert memory is not None
    assert memory_cfg.enabled is True
    assert notices == []
    assert ruta.parent.is_dir()
    assert not ruta.exists()  # no crea archivo hasta que haya algo que recordar


def test_prepare_memory_si_el_motor_falla_sigue_sin_recordar(monkeypatch):
    from cosmo.config import MemoryConfig

    def revienta(config):
        raise RuntimeError("disco sin espacio")

    monkeypatch.setattr(app_module, "MemoryEngine", revienta)
    cfg = AppConfig(memory=MemoryConfig())
    memory, memory_cfg, notices = app_module._prepare_memory(cfg)
    assert memory is None
    assert memory_cfg.enabled is False
    assert len(notices) == 1
    assert "disco sin espacio" in notices[0]
    assert "sin recordar" in notices[0]


def test_main_con_memoria_activa_arranca_y_cierra(qapp, monkeypatch, capsys, tmp_path):
    """La app real arranca con [memory] activa y avisa si el archivo estaba dañado."""
    from cosmo.config import AppConfig, BrainConfig, MemoryConfig, VoiceConfig

    ruta = tmp_path / "memory.json"
    ruta.write_text("{dañado", encoding="utf-8")
    cfg = AppConfig(
        brain=BrainConfig(provider="gemini", api_key="x", model="gemini-2.5-flash"),
        voice=VoiceConfig(enabled=False),
        memory=MemoryConfig(path=str(ruta)),
    )

    class Cerebro:
        def stream(self, messages):
            yield "ok"

    def sin_bandeja(self):
        raise TrayError("No pude mostrar el ícono en la bandeja del sistema.")

    def sin_atajo(self):
        raise HotkeyError('No pude activar el atajo "ctrl+space".')

    monkeypatch.setattr(app_module, "load_config", lambda: cfg)
    monkeypatch.setattr(app_module, "create_brain", lambda b: Cerebro())
    monkeypatch.setattr(app_module.TrayIcon, "start", sin_bandeja)
    monkeypatch.setattr(app_module.GlobalHotkey, "start", sin_atajo)

    QTimer.singleShot(300, qapp.quit)
    codigo = app_module.main([])
    assert codigo == 0
    assert "dañado" in capsys.readouterr().err
    assert (tmp_path / "memory.json.bak").exists()


def test_prepare_hands_sin_config_queda_apagada():
    from cosmo.config import HandsConfig

    hands, cfg, notices = app_module._prepare_hands(None)
    assert hands is None
    assert cfg == HandsConfig(enabled=False)
    assert notices == []


def test_prepare_hands_desactivada_no_crea_motor(monkeypatch):
    from cosmo.config import HandsConfig

    cfg = AppConfig(hands=HandsConfig(enabled=False))

    def no_llamar(c):
        raise AssertionError("no debía crear el motor de manos")

    monkeypatch.setattr(app_module, "HandsEngine", no_llamar)
    hands, hands_cfg, notices = app_module._prepare_hands(cfg)
    assert hands is None
    assert hands_cfg.enabled is False
    assert notices == []


def test_prepare_hands_activa_crea_motor_y_avisa_si_falta_un_programa(tmp_path):
    from cosmo.config import HandsConfig

    cfg = AppConfig(
        hands=HandsConfig(apps={"fantasma": "programa-que-no-existe-xyz"}, search_dirs=(str(tmp_path),))
    )
    hands, hands_cfg, notices = app_module._prepare_hands(cfg)
    assert hands is not None
    assert hands_cfg.enabled is True
    assert len(notices) == 1
    assert "programa-que-no-existe-xyz" in notices[0]
    assert "fantasma" in notices[0]


def test_prepare_hands_si_el_motor_falla_sigue_solo_conversando(monkeypatch):
    from cosmo.config import HandsConfig

    def revienta(config):
        raise RuntimeError("sin escritorio")

    monkeypatch.setattr(app_module, "HandsEngine", revienta)
    cfg = AppConfig(hands=HandsConfig())
    hands, hands_cfg, notices = app_module._prepare_hands(cfg)
    assert hands is None
    assert hands_cfg.enabled is False
    assert len(notices) == 1
    assert "sin escritorio" in notices[0]
    assert "conversando normal" in notices[0]


def test_main_con_manos_activas_avisa_del_programa_que_falta(qapp, monkeypatch, capsys, tmp_path):
    """La app real arranca con [hands] activa y avisa (sin caerse) si falta un programa."""
    from cosmo.config import AppConfig, BrainConfig, HandsConfig, MemoryConfig, VoiceConfig

    cfg = AppConfig(
        brain=BrainConfig(provider="gemini", api_key="x", model="gemini-2.5-flash"),
        voice=VoiceConfig(enabled=False),
        memory=MemoryConfig(enabled=False),
        hands=HandsConfig(
            apps={"fantasma": "programa-que-no-existe-xyz"}, search_dirs=(str(tmp_path),)
        ),
    )

    class Cerebro:
        def stream(self, messages):
            yield "ok"

    def sin_bandeja(self):
        raise TrayError("No pude mostrar el ícono en la bandeja del sistema.")

    def sin_atajo(self):
        raise HotkeyError('No pude activar el atajo "ctrl+space".')

    monkeypatch.setattr(app_module, "load_config", lambda: cfg)
    monkeypatch.setattr(app_module, "create_brain", lambda b: Cerebro())
    monkeypatch.setattr(app_module.TrayIcon, "start", sin_bandeja)
    monkeypatch.setattr(app_module.GlobalHotkey, "start", sin_atajo)

    QTimer.singleShot(300, qapp.quit)
    codigo = app_module.main([])
    assert codigo == 0
    errores = capsys.readouterr().err
    assert "programa-que-no-existe-xyz" in errores
    assert "fantasma" in errores
