"""Arma y arranca Cosmo: cerebro, ventana, bandeja y atajo global."""

from __future__ import annotations

import sys

from .brain import Brain, create_brain
from .config import AppConfig, ConfigError, UiConfig, load_config
from .hotkey import GlobalHotkey, HotkeyError, pretty_hotkey
from .tray import TrayError, TrayIcon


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


def main(argv: list[str] | None = None) -> int:
    # Primero la configuración: así la ventana puede avisar si falta la llave.
    config, brain, notice = _prepare()
    hotkey_text = config.hotkey if config is not None else "ctrl+space"

    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtWidgets import QApplication

    from .chat_window import ChatWindow

    class CosmoController(QObject):
        # Las señales se pueden emitir desde otros hilos (bandeja, teclado)
        # y Qt las entrega en el hilo de la interfaz.
        toggle_requested = Signal()
        show_requested = Signal()
        quit_requested = Signal()

    qt_app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    qt_app.setApplicationName("Cosmo")
    # La app sigue viva aunque la ventana esté escondida en la bandeja.
    qt_app.setQuitOnLastWindowClosed(False)

    ui_warnings = list(config.warnings) if config is not None else []
    ui = config.ui if config is not None else UiConfig()
    window = ChatWindow(
        brain=brain,
        notice=notice,
        hotkey_label=pretty_hotkey(hotkey_text),
        ui=ui,
        notices=ui_warnings,
    )
    for warning in ui_warnings:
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

    # --- Atajo global ---
    hotkey = GlobalHotkey(hotkey_text, on_activate=controller.toggle_requested.emit)
    try:
        hotkey.start()
    except HotkeyError as exc:
        print(f"[Cosmo] {exc}", file=sys.stderr)
        window.append_notice(str(exc))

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

    def quit_app() -> None:
        hotkey.stop()
        if tray is not None:
            tray.stop()
        window.force_close()
        qt_app.quit()

    controller.show_requested.connect(show_window)
    controller.toggle_requested.connect(toggle_window)
    controller.quit_requested.connect(quit_app)

    # Al arrancar se muestra la ventana para que Gabriel vea que Cosmo está listo.
    # Al cerrarla con la X, queda escondida en la bandeja.
    window.show()

    try:
        return qt_app.exec()
    finally:
        hotkey.stop()
        if tray is not None:
            tray.stop()
