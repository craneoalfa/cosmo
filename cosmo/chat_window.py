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
from .config import HandsConfig, MemoryConfig, UiConfig, VoiceConfig, contrast_text
from .hands import looks_like_brain_action, parse_brain_action
from .memory import MSG_MEMORY_DISABLED, parse_memory_command
from .voice import Recording, VoiceError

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


class _TranscribeWorker(QThread):
    """Pasa el audio grabado a texto en un hilo aparte."""

    done = Signal(str)
    failed = Signal(str)

    def __init__(self, voice, recording: Recording, parent=None):
        super().__init__(parent)
        self._voice = voice
        self._recording = recording

    def run(self) -> None:
        try:
            text = self._voice.transcribe(self._recording)
            self.done.emit(text or "")
        except VoiceError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Uy, algo salió mal al pasar tu voz a texto: {exc}")


class _SpeakWorker(QThread):
    """Lee en voz alta la respuesta de Cosmo en un hilo aparte."""

    failed = Signal(str)

    def __init__(self, voice, text: str, parent=None):
        super().__init__(parent)
        self._voice = voice
        self._text = text

    def run(self) -> None:
        try:
            self._voice.speak(self._text)
        except VoiceError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Uy, algo salió mal con la voz de Cosmo: {exc}")


class ChatWindow(QMainWindow):
    """Ventana con el historial, el campo de texto, el micrófono y el botón Enviar."""

    def __init__(
        self,
        brain: Brain | None,
        notice: str | None = None,
        hotkey_label: str = "Ctrl+Espacio",
        ui: UiConfig | None = None,
        notices: list[str] | None = None,
        voice=None,
        voice_config: VoiceConfig | None = None,
        mic_hotkey_label: str = "",
        memory=None,
        memory_config: MemoryConfig | None = None,
        hands=None,
        hands_config: HandsConfig | None = None,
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

        # --- Voz (etapa 2) ---
        self._voice = voice
        self._voice_config = voice_config or VoiceConfig(enabled=False)
        self._voice_active = bool(self._voice_config.enabled and self._voice is not None)
        self._mic_hotkey_label = mic_hotkey_label
        self._recording = False
        self._transcribe_worker: _TranscribeWorker | None = None
        self._speak_worker: _SpeakWorker | None = None
        self._speak_enabled = bool(self._voice_config.output_enabled)
        self._speech_warned = False

        # --- Memoria (etapa 3) ---
        self._memory = memory
        self._memory_config = memory_config or MemoryConfig(enabled=False)
        self._memory_active = bool(self._memory_config.enabled and self._memory is not None)
        self._memory_warned = False

        # --- Manos (etapa 4) ---
        self._hands = hands
        self._hands_config = hands_config or HandsConfig(enabled=False)
        self._hands_active = bool(self._hands_config.enabled and self._hands is not None)

        self.setWindowTitle("Cosmo")
        self.resize(self._ui.window_width, self._ui.window_height)
        self._build_ui()
        self.setWindowOpacity(self._ui.opacity)

        # Retoma la conversación reciente guardada en la memoria (etapa 3).
        restored: list[tuple[str, str]] = []
        if self._memory_active:
            try:
                restored = self._memory.load_conversation()
            except Exception:
                restored = []
            for role, text in restored:
                if role in ("user", "assistant") and text:
                    self._history.append(Message(role, text))

        if notice:
            self._rendered.append(("aviso", notice))
        elif brain is not None and not restored:
            self._rendered.append(("assistant", GREETING))
        if restored:
            self._rendered.extend(restored)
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

        row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText("Escríbele a Cosmo…")
        self._input.returnPressed.connect(self._send_from_input)
        self._mic_button = QPushButton("🎤 Hablar")
        self._mic_button.setObjectName("micButton")
        self._mic_button.clicked.connect(self._toggle_recording)
        self._send_button = QPushButton("Enviar")
        self._send_button.clicked.connect(self._send_from_input)
        row.addWidget(self._input, stretch=1)
        row.addWidget(self._mic_button)
        row.addWidget(self._send_button)
        layout.addLayout(row)

        bottom = QHBoxLayout()
        self._status = QLabel("Listo")
        self._status.setObjectName("status")
        self._voice_button = QPushButton("🔊 Voz: sí")
        self._voice_button.setObjectName("voiceButton")
        self._voice_button.setCheckable(True)
        self._voice_button.setChecked(self._speak_enabled)
        self._voice_button.setToolTip("Activa o silencia la voz de Cosmo.")
        self._voice_button.toggled.connect(self._on_voice_toggled)
        bottom.addWidget(self._status, stretch=1)
        bottom.addWidget(self._voice_button)
        layout.addLayout(bottom)

        self.setCentralWidget(central)
        self.setStyleSheet(self._ui.to_qss())

        # Los botones de voz solo se ven si la voz está activada en config.toml.
        show_mic = self._voice_active and self._voice_config.input_enabled
        show_voice = self._voice_active and self._voice_config.output_enabled
        self._mic_button.setVisible(show_mic)
        self._voice_button.setVisible(show_voice)
        if show_mic:
            tip = "Habla con Cosmo: haz clic para empezar y otra vez para terminar."
            if self._mic_hotkey_label:
                tip += f" También puedes mantener oprimido {self._mic_hotkey_label} desde cualquier app."
            self._mic_button.setToolTip(tip)
        if show_voice:
            self._voice_button.setText("🔊 Voz: sí" if self._speak_enabled else "🔇 Voz: no")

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
        self._refresh_mic_button()

    def _refresh_mic_button(self) -> None:
        self._mic_button.setText("⏹ Detener" if self._recording else "🎤 Hablar")
        self._mic_button.setProperty("recording", "true" if self._recording else "false")
        style = self._mic_button.style()
        style.unpolish(self._mic_button)
        style.polish(self._mic_button)
        busy = self._worker is not None or self._transcribe_worker is not None
        self._mic_button.setEnabled(not busy)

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

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def is_transcribing(self) -> bool:
        return self._transcribe_worker is not None

    @property
    def voice_output_enabled(self) -> bool:
        return self._speak_enabled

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

        # Manos (etapa 4): confirmaciones ("sí"/"no") y pedidos directos como
        # "abre la calculadora" o "busca el archivo del arriendo". Se atienden
        # aquí mismo, sin gastar una llamada al cerebro y sin ejecutar nada sin
        # validar la lista permitida.
        if self._hands_active:
            hands_reply = self._run_hands_text(text)
            if hands_reply is not None:
                self._finish_direct_reply(text, hands_reply)
                return

        # Comandos de memoria ("qué recuerdas de mí", "olvida..."): se responden
        # aquí mismo, sin gastar una llamada al cerebro.
        if parse_memory_command(text) is not None:
            reply = self._run_memory_command(text)
            self._history.append(Message("user", text))
            self._history.append(Message("assistant", reply))
            self._rendered.append(("assistant", reply))
            self._refresh_chat()
            self._status.setText("Listo")
            self._input.setFocus()
            self._maybe_speak(reply)
            return

        if self._brain is None:
            aviso = self._notice or "No tengo cerebro conectado. Revisa config.toml."
            self._rendered.append(("aviso", aviso))
            self._refresh_chat()
            return

        self._history.append(Message("user", text))
        self._remember_user_text(text)
        self._apply_memory_to_brain()
        self._apply_hands_to_brain()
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
        # Si lo que llega parece una acción (ACCION: {...}), no se muestra en el
        # chat mientras se completa: la ventana la valida y responde ella misma.
        if self._hands_active and looks_like_brain_action(self._pending_text):
            return
        self._rendered[-1] = ("assistant", self._pending_text)
        self._refresh_chat()
        self._status.setText("Cosmo está escribiendo…")

    def _on_failed(self, message: str) -> None:
        self._pending_error = message

    def _on_finished(self) -> None:
        text = self._pending_text.strip()
        error = self._pending_error

        # El cerebro puede pedir una acción ("ACCION: {...}"). La ventana la
        # valida y responde; el marcador nunca se muestra en el chat.
        if text and not error and self._hands_active:
            request, cleaned = parse_brain_action(text)
            if request is not None:
                text = self._run_hands_action(request)
            elif cleaned != text:
                text = cleaned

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
        if text and not error:
            self._remember_assistant_text(text)
            self._maybe_speak(text)

    # ---------- Manos (etapa 4) ----------

    def _run_hands_text(self, text: str) -> str | None:
        """Atiende confirmaciones y pedidos directos. None = sigue su curso normal."""
        if self._hands is None:
            return None
        try:
            return self._hands.handle_user_text(text)
        except Exception as exc:
            return f"No pude hacer eso: {exc}"

    def _run_hands_action(self, request) -> str:
        """Valida y atiende una acción pedida por el cerebro."""
        try:
            return self._hands.request_action(request.tool, request.args)
        except Exception as exc:
            return f"No pude hacer eso: {exc}"

    def _finish_direct_reply(self, user_text: str, reply: str) -> None:
        """Muestra una respuesta de las manos (o de un comando) sin pasar por el cerebro."""
        self._history.append(Message("user", user_text))
        self._history.append(Message("assistant", reply))
        self._rendered.append(("assistant", reply))
        self._refresh_chat()
        self._status.setText("Listo")
        self._input.setFocus()
        self._remember_user_text(user_text)
        self._remember_assistant_text(reply)
        self._maybe_speak(reply)

    def _apply_hands_to_brain(self) -> None:
        """Pasa al cerebro la lista de herramientas permitidas (si el cerebro la acepta)."""
        if not self._hands_active or self._hands is None or self._brain is None:
            return
        setter = getattr(self._brain, "set_hands", None)
        if not callable(setter):
            return
        try:
            setter(self._hands.tool_description())
        except Exception:
            pass

    # ---------- Memoria (etapa 3) ----------

    def _run_memory_command(self, text: str) -> str:
        if not self._memory_active or self._memory is None:
            return MSG_MEMORY_DISABLED
        try:
            reply = self._memory.handle_command(text)
        except Exception as exc:
            return f"No pude revisar mi memoria: {exc}"
        return reply or MSG_MEMORY_DISABLED

    def _remember_user_text(self, text: str) -> None:
        if not self._memory_active or self._memory is None:
            return
        try:
            warning = self._memory.remember_user_text(text)
        except Exception as exc:
            warning = f"No pude guardar tu memoria: {exc}"
        self._notify_memory_warning(warning)

    def _remember_assistant_text(self, text: str) -> None:
        if not self._memory_active or self._memory is None:
            return
        try:
            warning = self._memory.remember_assistant_text(text)
        except Exception as exc:
            warning = f"No pude guardar tu memoria: {exc}"
        self._notify_memory_warning(warning)

    def _apply_memory_to_brain(self) -> None:
        """Pasa al cerebro el bloque corto de recuerdos (si el cerebro lo acepta)."""
        if not self._memory_active or self._memory is None or self._brain is None:
            return
        setter = getattr(self._brain, "set_memory", None)
        if not callable(setter):
            return
        try:
            setter(self._memory.context())
        except Exception:
            pass

    def _notify_memory_warning(self, warning: str | None) -> None:
        if not warning or self._memory_warned:
            return
        self._memory_warned = True
        self.append_notice(warning)

    # ---------- Voz: micrófono ----------

    def _toggle_recording(self) -> None:
        if self._recording:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self) -> bool:
        """Empieza a grabar del micrófono. Devuelve True si quedó grabando."""
        if not self._voice_active or self._voice is None or not self._voice_config.input_enabled:
            return False
        if self._recording:
            return True
        if self._worker is not None or self._transcribe_worker is not None:
            self._status.setText("Espera a que Cosmo termine…")
            return False

        self._stop_speaking()
        try:
            self._voice.start_recording()
        except VoiceError as exc:
            self.append_notice(str(exc))
            self._status.setText("Listo")
            return False
        except Exception as exc:
            self.append_notice(f"No pude empezar a grabar: {exc}")
            self._status.setText("Listo")
            return False

        self._recording = True
        self._refresh_mic_button()
        self._status.setText("Te escucho… pulsa Detener o suelta el atajo para terminar")
        return True

    def stop_recording(self) -> None:
        """Deja de grabar y pasa el audio a texto; luego lo envía al cerebro."""
        if not self._recording or self._voice is None:
            return
        self._recording = False
        self._refresh_mic_button()
        try:
            recording = self._voice.stop_recording()
        except VoiceError as exc:
            self.append_notice(str(exc))
            self._status.setText("Listo")
            self._refresh_mic_button()
            return
        except Exception as exc:
            self.append_notice(f"No pude terminar de grabar: {exc}")
            self._status.setText("Listo")
            self._refresh_mic_button()
            return

        self._transcribe_worker = _TranscribeWorker(self._voice, recording, self)
        self._transcribe_worker.done.connect(self._on_transcribe_done)
        self._transcribe_worker.failed.connect(self._on_transcribe_failed)
        self._transcribe_worker.finished.connect(self._on_transcribe_finished)
        self._status.setText("Pasando tu voz a texto…")
        self._refresh_mic_button()
        self._transcribe_worker.start()

    def _on_transcribe_done(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            self.append_notice(
                "No entendí lo que dijiste. Intenta otra vez, hablando más cerca del micrófono."
            )
            return
        # Se muestra y se envía igual que si Gabriel lo hubiera escrito.
        self.send_text(text)

    def _on_transcribe_failed(self, message: str) -> None:
        self.append_notice(message)

    def _on_transcribe_finished(self) -> None:
        worker = self.sender()
        if worker is self._transcribe_worker:
            self._transcribe_worker = None
        if worker is not None:
            worker.deleteLater()
        if self._worker is None and self._status.text().startswith("Pasando tu voz"):
            self._status.setText("Listo")
        self._refresh_mic_button()

    # ---------- Voz: salida ----------

    def _on_voice_toggled(self, checked: bool) -> None:
        self._speak_enabled = bool(checked)
        self._voice_button.setText("🔊 Voz: sí" if checked else "🔇 Voz: no")
        if not checked:
            self._stop_speaking()

    def _maybe_speak(self, text: str) -> None:
        if not text or not self._voice_active or self._voice is None:
            return
        if not self._voice_config.output_enabled or not self._speak_enabled:
            return
        self._stop_speaking()
        worker = _SpeakWorker(self._voice, text, self)
        worker.failed.connect(self._on_speak_failed)
        worker.finished.connect(self._on_speak_finished)
        self._speak_worker = worker
        worker.start()

    def _on_speak_failed(self, message: str) -> None:
        if not self._speech_warned:
            self._speech_warned = True
            self.append_notice(message)

    def _on_speak_finished(self) -> None:
        worker = self.sender()
        if worker is self._speak_worker:
            self._speak_worker = None
        if worker is not None:
            worker.deleteLater()

    def _stop_speaking(self) -> None:
        if self._voice is not None:
            try:
                self._voice.stop_speaking()
            except Exception:
                pass
        worker = self._speak_worker
        if worker is not None:
            if worker.isRunning():
                worker.wait(1000)
            try:
                worker.failed.disconnect()
                worker.finished.disconnect()
            except Exception:
                pass
            if worker.isRunning():
                worker.terminate()
                worker.wait(200)
            worker.deleteLater()
            self._speak_worker = None

    # ---------- Utilidades para la app ----------

    def append_notice(self, text: str) -> None:
        self._rendered.append(("aviso", text))
        self._refresh_chat()

    def focus_input(self) -> None:
        self._input.setFocus()

    def force_close(self) -> None:
        """Cierra de verdad (al salir desde la bandeja)."""
        self._force_quit = True
        if self._recording:
            self._recording = False
            if self._voice is not None:
                try:
                    self._voice.cancel_recording()
                except Exception:
                    pass
        self._stop_speaking()
        if self._transcribe_worker is not None and self._transcribe_worker.isRunning():
            self._transcribe_worker.wait(2000)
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
