"""Ventana de chat de Cosmo (PySide6)."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .brain import Brain, BrainError, Message
from .config import UiConfig, contrast_text

GREETING = "Hola, soy Cosmo. ¿En qué te ayudo?"


class _StreamWorker(QThread):
    """Pide la respuesta al cerebro en un hilo aparte para no congelar la ventana."""

    token = Signal(str)
    failed = Signal(str)

    def __init__(self, brain: Brain, messages: list[Message], parent=None):
        super().__init__(parent)
        self._brain = brain
        self._messages = list(messages)

    def run(self) -> None:
        try:
            for piece in self._brain.stream(self._messages):
                if piece:
                    self.token.emit(piece)
        except BrainError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # Red de seguridad: nunca dejar la ventana colgada
            self.failed.emit(f"Uy, algo salió mal con el cerebro: {exc}")


class ChatWindow(QMainWindow):
    """Ventana con el historial, el campo de texto y el botón Enviar."""

    def __init__(
        self,
        brain: Brain | None,
        notice: str | None = None,
        hotkey_label: str = "Ctrl+Espacio",
        ui: UiConfig | None = None,
        notices: list[str] | None = None,
    ):
        super().__init__()
        self._brain = brain
        self._notice = notice
        self._hotkey_label = hotkey_label
        self._ui = ui or UiConfig()
        self._history: list[Message] = []
        # Cada elemento es (rol, texto). Rol: "user", "assistant" o "aviso".
        self._rendered: list[tuple[str, str]] = []
        self._pending_text = ""
        self._pending_error: str | None = None
        self._worker: _StreamWorker | None = None
        self._force_quit = False
        # Si la bandeja no está disponible, cerrar la ventana cierra la app.
        self.close_to_tray = True

        self.setWindowTitle("Cosmo")
        self.resize(self._ui.window_width, self._ui.window_height)
        self._build_ui()
        self.setWindowOpacity(self._ui.opacity)

        if notice:
            self._rendered.append(("aviso", notice))
        elif brain is not None:
            self._rendered.append(("assistant", GREETING))
        for extra_notice in notices or ():
            self._rendered.append(("aviso", extra_notice))
        self._refresh_chat()
        if brain is None:
            self._status.setText("Sin cerebro conectado")
        self._input.setFocus()

    # ---------- Interfaz ----------

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("central")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        title = QLabel("Cosmo")
        title.setObjectName("title")
        subtitle = QLabel(f"Tu asistente personal · {self._hotkey_label} para mostrar u ocultar")
        subtitle.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self._chat = QTextBrowser()
        self._chat.setOpenExternalLinks(True)
        self._chat.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self._chat, stretch=1)

        self._status = QLabel("Listo")
        self._status.setObjectName("status")
        layout.addWidget(self._status)

        row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText("Escríbele a Cosmo…")
        self._input.returnPressed.connect(self._send_from_input)
        self._send_button = QPushButton("Enviar")
        self._send_button.clicked.connect(self._send_from_input)
        row.addWidget(self._input, stretch=1)
        row.addWidget(self._send_button)
        layout.addLayout(row)

        self.setCentralWidget(central)
        self.setStyleSheet(self._ui.to_qss())

    def _bubble_html(self, speaker: str, safe_text: str, bubble_color: str) -> str:
        text_color = contrast_text(bubble_color)
        return (
            '<p style="margin: 8px 0;">'
            f'<span style="background-color: {bubble_color}; color: {text_color};">'
            f"&nbsp;<b>{speaker}:</b> {safe_text}&nbsp;"
            "</span></p>"
        )

    def _render_html(self) -> str:
        parts = []
        ui = self._ui
        for role, text in self._rendered:
            safe = html.escape(text).replace("\n", "<br>")
            if role == "user":
                parts.append(self._bubble_html("Tú", safe, ui.user_bubble))
            elif role == "assistant":
                parts.append(self._bubble_html("Cosmo", safe, ui.cosmo_bubble))
            else:
                parts.append(
                    f'<p style="margin: 8px 0; color: {ui.notice_color};">'
                    f"<i>Aviso: {safe}</i></p>"
                )
        return "".join(parts)

    def _refresh_chat(self) -> None:
        self._chat.setHtml(self._render_html())
        bar = self._chat.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _set_busy(self, busy: bool) -> None:
        self._input.setEnabled(not busy)
        self._send_button.setEnabled(not busy)

    def chat_text(self) -> str:
        """Texto plano de lo que se ve en el chat (útil para pruebas)."""
        return self._chat.toPlainText()

    @property
    def history(self) -> list[Message]:
        """Mensajes recordados en esta sesión (lo que se le envía al cerebro)."""
        return list(self._history)

    @property
    def is_busy(self) -> bool:
        return self._worker is not None

    # ---------- Envío y respuesta ----------

    def _send_from_input(self) -> None:
        self.send_text(self._input.text())

    def send_text(self, text: str) -> None:
        """Envía un mensaje como si Gabriel lo hubiera escrito y pulsado Enter."""
        text = text.strip()
        if not text or self._worker is not None:
            return

        self._input.clear()
        self._rendered.append(("user", text))

        if self._brain is None:
            aviso = self._notice or "No tengo cerebro conectado. Revisa config.toml."
            self._rendered.append(("aviso", aviso))
            self._refresh_chat()
            return

        self._history.append(Message("user", text))
        self._pending_text = ""
        self._pending_error = None
        self._rendered.append(("assistant", ""))
        self._refresh_chat()

        self._worker = _StreamWorker(self._brain, list(self._history), self)
        self._worker.token.connect(self._on_token)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._on_finished)
        self._set_busy(True)
        self._status.setText("Cosmo está pensando…")
        self._worker.start()

    def _on_token(self, piece: str) -> None:
        self._pending_text += piece
        self._rendered[-1] = ("assistant", self._pending_text)
        self._refresh_chat()
        self._status.setText("Cosmo está escribiendo…")

    def _on_failed(self, message: str) -> None:
        self._pending_error = message

    def _on_finished(self) -> None:
        text = self._pending_text.strip()
        error = self._pending_error

        if text:
            self._rendered[-1] = ("assistant", text)
            self._history.append(Message("assistant", text))
        else:
            # Quita el globo vacío de "Cosmo:"
            if self._rendered and self._rendered[-1] == ("assistant", ""):
                self._rendered.pop()

        if error:
            self._rendered.append(("aviso", error))
        elif not text:
            self._rendered.append(("aviso", "Cosmo no respondió nada. Intenta otra vez."))

        self._refresh_chat()
        self._pending_text = ""
        self._pending_error = None
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        self._set_busy(False)
        self._status.setText("Listo")
        self._input.setFocus()

    # ---------- Utilidades para la app ----------

    def append_notice(self, text: str) -> None:
        self._rendered.append(("aviso", text))
        self._refresh_chat()

    def focus_input(self) -> None:
        self._input.setFocus()

    def force_close(self) -> None:
        """Cierra de verdad (al salir desde la bandeja)."""
        self._force_quit = True
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2000)
        self.close()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Escape esconde la ventana si queda en segundo plano (con bandeja).
        if event.key() == Qt.Key.Key_Escape and self.close_to_tray and not self._force_quit:
            self.hide()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        # La X de la ventana la esconde en la bandeja; la app sigue en segundo plano.
        if not self._force_quit and self.close_to_tray:
            event.ignore()
            self.hide()
            return
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2000)
        event.accept()
