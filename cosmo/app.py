"""Arma y arranca Cosmo: cerebro, ventana, bandeja, atajos y voz."""

from __future__ import annotations

import sys

from .brain import Brain, create_brain
from .config import (
    AppConfig,
    ConfigError,
    HandsConfig,
    MemoryConfig,
    UiConfig,
    VoiceConfig,
    load_config,
)
from .hands import HandsEngine
from .hotkey import GlobalHotkey, HotkeyError, pretty_hotkey
from .memory import MemoryEngine
from .tray import TrayError, TrayIcon
from .voice import VoiceEngine


def _prepare() -> tuple[AppConfig | None, Brain | None, str | None]:
    """Lee config.toml y crea el cerebro. Nunca revienta: devuelve el aviso si algo falta."""
    try:
        config = load_config()
    except ConfigError as exc:
        return None, None, str(exc)

    try:
        brain = create_brain(config.brain)
    except ConfigError as exc:
        return config, None, str(exc)
    except Exception as exc:  # Ej.: error raro al crear el cliente
        return config, None, f"No pude crear el cerebro: {exc}"

    return config, brain, None


def _prepare_voice(config: AppConfig | None) -> tuple[VoiceEngine | None, VoiceConfig, list[str]]:
    """Prepara la voz sin tumbar la app: si algo falta, devuelve avisos claros."""
    voice_config = config.voice if config is not None else VoiceConfig(enabled=False)
    if config is None or not voice_config.enabled:
        return None, voice_config, []

    try:
        engine = VoiceEngine(voice_config)
        notices = engine.startup_notices()
    except Exception as exc:  # Red de seguridad: la app sigue solo con texto
        disabled = VoiceConfig(enabled=False)
        return None, disabled, [f"No pude preparar la voz: {exc}. Seguiré funcionando por texto."]
    return engine, voice_config, notices


def _prepare_memory(config: AppConfig | None) -> tuple[MemoryEngine | None, MemoryConfig, list[str]]:
    """Prepara la memoria sin tumbar la app: si algo falla, devuelve avisos claros."""
    memory_config = config.memory if config is not None else MemoryConfig(enabled=False)
    if config is None or not memory_config.enabled:
        return None, memory_config, []

    try:
        engine = MemoryEngine(memory_config)
        notices = engine.startup_notices()
    except Exception as exc:  # Red de seguridad: la app sigue sin memoria
        disabled = MemoryConfig(enabled=False)
        return None, disabled, [
            f"No pude preparar la memoria: {exc}. Seguiré conversando sin recordar lo de antes."
        ]
    return engine, memory_config, notices


def _prepare_hands(config: AppConfig | None) -> tuple[HandsEngine | None, HandsConfig, list[str]]:
    """Prepara las manos (etapa 4) sin tumbar la app: si algo falla, devuelve avisos claros."""
    hands_config = config.hands if config is not None else HandsConfig(enabled=False)
    if config is None or not hands_config.enabled:
        return None, hands_config, []

    try:
        engine = HandsEngine(hands_config)
        notices = engine.startup_notices()
    except Exception as exc:  # Red de seguridad: la app sigue solo conversando
        disabled = HandsConfig(enabled=False)
        return None, disabled, [
            f"No pude preparar las acciones en el computador: {exc}. Seguiré conversando normal."
        ]
    return engine, hands_config, notices


def main(argv: list[str] | None = None) -> int:
    # Primero la configuración: así la ventana puede avisar si falta la llave.
    config, brain, notice = _prepare()
    hotkey_text = config.hotkey if config is not None else "ctrl+space"
    voice, voice_config, voice_notices = _prepare_voice(config)
    memory, memory_config, memory_notices = _prepare_memory(config)
    hands, hands_config, hands_notices = _prepare_hands(config)

    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtWidgets import QApplication

    from .chat_window import ChatWindow

    class CosmoController(QObject):
        # Las señales se pueden emitir desde otros hilos (bandeja, teclado)
        # y Qt las entrega en el hilo de la interfaz.
        toggle_requested = Signal()
        show_requested = Signal()
        quit_requested = Signal()
        mic_pressed = Signal()
        mic_released = Signal()

    qt_app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    qt_app.setApplicationName("Cosmo")
    # La app sigue viva aunque la ventana esté escondida en la bandeja.
    qt_app.setQuitOnLastWindowClosed(False)

    ui_warnings = list(config.warnings) if config is not None else []
    ui = config.ui if config is not None else UiConfig()
    mic_hotkey_label = pretty_hotkey(voice_config.hotkey) if voice_config.hotkey else ""
    startup_notices = ui_warnings + voice_notices + memory_notices + hands_notices
    window = ChatWindow(
        brain=brain,
        notice=notice,
        hotkey_label=pretty_hotkey(hotkey_text),
        ui=ui,
        notices=startup_notices,
        voice=voice,
        voice_config=voice_config,
        mic_hotkey_label=mic_hotkey_label,
        memory=memory,
        memory_config=memory_config,
        hands=hands,
        hands_config=hands_config,
    )
    for warning in startup_notices:
        print(f"[Cosmo] {warning}", file=sys.stderr)
    controller = CosmoController()

    # --- Bandeja del sistema ---
    tray: TrayIcon | None = None
    try:
        tray = TrayIcon(
            on_open=controller.show_requested.emit,
            on_quit=controller.quit_requested.emit,
        )
        tray.start()
    except TrayError as exc:
        tray = None
        print(f"[Cosmo] {exc}", file=sys.stderr)
        window.append_notice(str(exc))

    # Sin bandeja, cerrar la ventana cierra la app (para no quedar sin forma de salir).
    window.close_to_tray = tray is not None

    # --- Atajo global para mostrar u ocultar ---
    hotkey = GlobalHotkey(hotkey_text, on_activate=controller.toggle_requested.emit)
    try:
        hotkey.start()
    except HotkeyError as exc:
        print(f"[Cosmo] {exc}", file=sys.stderr)
        window.append_notice(str(exc))

    # --- Atajo del micrófono (mantener oprimido para hablar) ---
    mic_hotkey: GlobalHotkey | None = None
    if voice is not None and voice_config.input_enabled and voice_config.hotkey.strip():
        mic_hotkey = GlobalHotkey(
            voice_config.hotkey,
            on_activate=controller.mic_pressed.emit,
            on_release=controller.mic_released.emit,
        )
        try:
            mic_hotkey.start()
        except HotkeyError as exc:
            mic_hotkey = None
            print(f"[Cosmo] {exc}", file=sys.stderr)
            window.append_notice(f"Micrófono: {exc}")

    def show_window() -> None:
        window.show()
        window.setWindowState(
            (window.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive
        )
        window.raise_()
        window.activateWindow()
        window.focus_input()

    def toggle_window() -> None:
        if window.isVisible():
            window.hide()
        else:
            show_window()

    def on_mic_pressed() -> None:
        show_window()
        window.start_recording()

    def on_mic_released() -> None:
        window.stop_recording()

    def quit_app() -> None:
        hotkey.stop()
        if mic_hotkey is not None:
            mic_hotkey.stop()
        if tray is not None:
            tray.stop()
        window.force_close()
        qt_app.quit()

    controller.show_requested.connect(show_window)
    controller.toggle_requested.connect(toggle_window)
    controller.quit_requested.connect(quit_app)
    controller.mic_pressed.connect(on_mic_pressed)
    controller.mic_released.connect(on_mic_released)

    # Al arrancar se muestra la ventana para que Gabriel vea que Cosmo está listo.
    # Al cerrarla con la X, queda escondida en la bandeja.
    window.show()

    try:
        return qt_app.exec()
    finally:
        hotkey.stop()
        if mic_hotkey is not None:
            mic_hotkey.stop()
        if tray is not None:
            tray.stop()
