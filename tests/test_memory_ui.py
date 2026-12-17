"""Pruebas de la memoria en la ventana (Qt sin pantalla): recordar, preguntar y olvidar."""

from __future__ import annotations

import time

import pytest

try:
    from PySide6.QtWidgets import QApplication
    from cosmo.brain import Message
    from cosmo.chat_window import ChatWindow
    from cosmo.config import MemoryConfig, VoiceConfig
    from cosmo.memory import MSG_MEMORY_DISABLED, MemoryEngine
    from cosmo.voice import Recording
except ImportError as exc:  # Falta PySide6 o librerías del sistema (libGL, etc.)
    pytest.skip(f"La interfaz gráfica no está disponible aquí: {exc}", allow_module_level=True)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def pump_until(condition, timeout=5.0):
    app = QApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    app.processEvents()
    return condition()


class MemoryBrain:
    """Cerebro falso que acepta la memoria como lo hacen los cerebros reales."""

    def __init__(self, reply="Hola, parcero."):
        self.reply = reply
        self.seen_messages = []
        self.memories = []

    def set_memory(self, memory):
        self.memories.append(memory)

    @property
    def last_memory(self):
        return self.memories[-1] if self.memories else ""

    def stream(self, messages):
        self.seen_messages.append(list(messages))
        yield self.reply


class BrainWithoutMemory:
    """Cerebro viejo de prueba que solo tiene stream(messages): debe seguir funcionando."""

    def __init__(self):
        self.seen_messages = []

    def stream(self, messages):
        self.seen_messages.append(list(messages))
        yield "Listo."


class FakeVoice:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)

    def stop_speaking(self):
        pass


class FakeVoiceWithInput(FakeVoice):
    """Motor de voz simulado para probar que lo dictado también se recuerda."""

    def __init__(self, transcript):
        super().__init__()
        self.transcript = transcript

    def start_recording(self):
        pass

    def stop_recording(self):
        return Recording([0.0] * 1600, 16000)

    def transcribe(self, recording):
        return self.transcript


def make_memory(tmp_path, **kwargs):
    config = MemoryConfig(path=str(tmp_path / "memory.json"), **kwargs)
    return MemoryEngine(config), config


def make_window(memory, memory_config, brain=None, voice=None):
    return ChatWindow(
        brain=brain if brain is not None else MemoryBrain(),
        memory=memory,
        memory_config=memory_config,
        voice=voice,
        voice_config=None,
    )


def send_and_wait(window, text):
    window.send_text(text)
    assert pump_until(lambda: not window.is_busy)


# ---------------------------------------------------------------------------
# Recordar entre sesiones
# ---------------------------------------------------------------------------


def test_al_volver_a_abrir_recuerda_la_conversacion_anterior(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    brain = MemoryBrain("¡Hola, Gabriel! Mucho gusto.")
    first = make_window(memory, config, brain)
    try:
        send_and_wait(first, "me llamo Gabriel y vivo en Bogotá")
        assert "Tú: me llamo Gabriel y vivo en Bogotá" in first.chat_text()
        assert "Cosmo: ¡Hola, Gabriel! Mucho gusto." in first.chat_text()
    finally:
        first.force_close()

    # "Reinicio": motor nuevo leyendo el mismo archivo.
    memory2, config2 = make_memory(tmp_path)
    brain2 = MemoryBrain("Claro, Gabriel.")
    second = make_window(memory2, config2, brain2)
    try:
        texto = second.chat_text()
        assert "Tú: me llamo Gabriel y vivo en Bogotá" in texto
        assert "Cosmo: ¡Hola, Gabriel! Mucho gusto." in texto
        assert second.history == [
            Message("user", "me llamo Gabriel y vivo en Bogotá"),
            Message("assistant", "¡Hola, Gabriel! Mucho gusto."),
        ]

        # Al seguir conversando, el cerebro recibe el historial y los recuerdos.
        send_and_wait(second, "¿cómo me llamo?")
        assert "Me llamo Gabriel" in brain2.last_memory
        assert "Vivo en Bogotá" in brain2.last_memory
        assert brain2.seen_messages[0][0] == Message("user", "me llamo Gabriel y vivo en Bogotá")
        assert brain2.seen_messages[0][-1] == Message("user", "¿cómo me llamo?")
    finally:
        second.force_close()


def test_los_datos_importantes_llegan_al_cerebro_desde_el_primer_mensaje(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    memory.remember_user_text("me gusta el café")
    brain = MemoryBrain()
    window = make_window(memory, config, brain)
    try:
        send_and_wait(window, "hola")
        assert "Me gusta el café" in brain.last_memory
        assert brain.last_memory.startswith("Memoria de Cosmo")
        assert "Memoria de Cosmo" in brain.last_memory
    finally:
        window.force_close()


def test_cerebro_sin_set_memory_sigue_funcionando(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    memory.remember_user_text("me llamo Gabriel")
    brain = BrainWithoutMemory()
    window = make_window(memory, config, brain)
    try:
        send_and_wait(window, "hola")
        assert "Cosmo: Listo." in window.chat_text()
        # Recibe el historial retomado ("me llamo Gabriel") y el mensaje nuevo.
        assert brain.seen_messages[0][-1] == Message("user", "hola")
        assert brain.seen_messages[0][0] == Message("user", "me llamo Gabriel")
    finally:
        window.force_close()


def test_nueva_conversacion_se_guarda_para_la_proxima_vez(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    window = make_window(memory, config, MemoryBrain("Buenísimo."))
    try:
        send_and_wait(window, "me gusta el café")
        send_and_wait(window, "¿y el té?")
        assert memory.facts == ["Me gusta el café"]
        assert len(memory.load_conversation()) == 4
    finally:
        window.force_close()
    memory2, _ = make_memory(tmp_path)
    assert memory2.facts == ["Me gusta el café"]
    assert len(memory2.load_conversation()) == 4


# ---------------------------------------------------------------------------
# Comandos escritos y hablados
# ---------------------------------------------------------------------------


def test_que_recuerdas_de_mi_responde_sin_llamar_al_cerebro(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    memory.remember_user_text("me llamo Gabriel")
    brain = MemoryBrain()
    window = make_window(memory, config, brain)
    try:
        send_and_wait(window, "¿Qué recuerdas de mí?")
        texto = window.chat_text()
        assert "Tú: ¿Qué recuerdas de mí?" in texto
        assert "Esto es lo que recuerdo de ti" in texto
        assert "• Me llamo Gabriel" in texto
        assert brain.seen_messages == []  # no gastó una llamada a la API
        assert window.history[-1].role == "assistant"
        assert "Me llamo Gabriel" in window.history[-1].text
        assert window._status.text() == "Listo"
        assert window._input.isEnabled()
    finally:
        window.force_close()


def test_que_recuerdas_sin_nada_guardado(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    window = make_window(memory, config)
    try:
        send_and_wait(window, "qué recuerdas de mí")
        assert "Todavía no tengo datos guardados de ti" in window.chat_text()
    finally:
        window.force_close()


def test_comando_hablado_se_responde_y_se_dice_en_voz_alta(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    memory.remember_user_text("me llamo Gabriel")
    voice = FakeVoiceWithInput("qué recuerdas de mí")
    window = ChatWindow(
        brain=MemoryBrain(),
        memory=memory,
        memory_config=config,
        voice=voice,
        voice_config=VoiceConfig(output_enabled=True),
    )
    try:
        assert window.start_recording()
        window.stop_recording()
        assert pump_until(lambda: not window.is_transcribing)
        assert pump_until(lambda: "Esto es lo que recuerdo de ti" in window.chat_text())
        assert pump_until(lambda: len(voice.spoken) == 1)
        assert "Me llamo Gabriel" in voice.spoken[0]
    finally:
        window.force_close()


def test_lo_que_se_dicta_por_microfono_tambien_se_recuerda(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    voice = FakeVoiceWithInput("me llamo Gabriel")
    brain = MemoryBrain("Mucho gusto.")
    window = ChatWindow(
        brain=brain,
        memory=memory,
        memory_config=config,
        voice=voice,
        voice_config=VoiceConfig(),
    )
    try:
        assert window.start_recording()
        window.stop_recording()
        assert pump_until(lambda: not window.is_transcribing and not window.is_busy)
        assert "Tú: me llamo Gabriel" in window.chat_text()
        assert memory.facts == ["Me llamo Gabriel"]
        assert "Me llamo Gabriel" in brain.last_memory
    finally:
        window.force_close()


def test_olvidar_con_comandos_desde_la_ventana(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    brain = MemoryBrain("Ok.")
    window = make_window(memory, config, brain)
    try:
        send_and_wait(window, "me llamo Gabriel")
        send_and_wait(window, "vivo en Bogotá")
        send_and_wait(window, "me gusta el café")

        send_and_wait(window, "olvida Bogotá")
        texto = window.chat_text()
        assert "Listo, olvidé esto" in texto
        assert "Vivo en Bogotá" in texto
        assert memory.facts == ["Me llamo Gabriel", "Me gusta el café"]

        send_and_wait(window, "olvida esto")
        assert memory.facts == ["Me llamo Gabriel"]

        send_and_wait(window, "qué recuerdas de mí")
        assert "Me llamo Gabriel" in window.history[-1].text
        assert "Vivo en Bogotá" not in window.history[-1].text
        assert "Me gusta el café" not in window.history[-1].text

        send_and_wait(window, "olvida todo")
        assert "Listo. Borré toda mi memoria de ti" in window.history[-1].text
        assert memory.facts == []
        assert memory.load_conversation() == []

        send_and_wait(window, "qué recuerdas de mí")
        assert "Todavía no tengo datos guardados de ti" in window.history[-1].text
        # Los comandos de memoria nunca llaman al cerebro: solo los 3 datos.
        assert len(brain.seen_messages) == 3
    finally:
        window.force_close()


def test_olvida_algo_que_no_existe_lo_dice_sin_borrar(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    memory.remember_user_text("me llamo Gabriel")
    window = make_window(memory, config)
    try:
        send_and_wait(window, "olvida mi cumpleaños")
        assert "No encontré nada sobre «mi cumpleaños»" in window.chat_text()
        assert "No borré nada" in window.chat_text()
        assert memory.facts == ["Me llamo Gabriel"]
    finally:
        window.force_close()


def test_comandos_funcionan_aunque_no_haya_cerebro(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    memory.remember_user_text("me llamo Gabriel")
    window = ChatWindow(
        brain=None,
        notice="Me falta la llave de la API.",
        memory=memory,
        memory_config=config,
    )
    try:
        send_and_wait(window, "qué recuerdas de mí")
        texto = window.chat_text()
        assert "Esto es lo que recuerdo de ti" in texto
        assert "• Me llamo Gabriel" in texto
        # No aparece el aviso de "no tengo cerebro" para los comandos de memoria.
        assert texto.count("Me falta la llave de la API.") == 1
        assert window._input.isEnabled()
    finally:
        window.force_close()


# ---------------------------------------------------------------------------
# Memoria apagada
# ---------------------------------------------------------------------------


def test_memoria_apagada_no_retoma_ni_guarda_ni_responde_comandos(qapp, tmp_path):
    cfg = MemoryConfig(enabled=False, path=str(tmp_path / "memory.json"))
    memory = MemoryEngine(cfg)
    window = make_window(memory, cfg, MemoryBrain())
    try:
        send_and_wait(window, "me llamo Gabriel")
        assert "Tú: me llamo Gabriel" in window.chat_text()
        assert not (tmp_path / "memory.json").exists()
        assert memory.facts == []

        send_and_wait(window, "qué recuerdas de mí")
        assert MSG_MEMORY_DISABLED in window.chat_text()
    finally:
        window.force_close()


def test_sin_memoria_configurada_la_ventana_funciona_igual(qapp):
    window = ChatWindow(brain=MemoryBrain())
    try:
        assert not window._memory_active
        send_and_wait(window, "hola")
        assert "Cosmo: Hola, parcero." in window.chat_text()
    finally:
        window.force_close()


def test_memoria_apagada_no_muestra_la_conversacion_vieja(qapp, tmp_path):
    memory, config = make_memory(tmp_path)
    memory.remember_user_text("me llamo Gabriel")
    memory.remember_assistant_text("Hola Gabriel")

    apagada = MemoryConfig(enabled=False, path=str(tmp_path / "memory.json"))
    engine = MemoryEngine(apagada)
    window = make_window(engine, apagada, MemoryBrain())
    try:
        assert "me llamo Gabriel" not in window.chat_text()
        assert window.history == []
    finally:
        window.force_close()


# ---------------------------------------------------------------------------
# Avisos claros si la memoria falla
# ---------------------------------------------------------------------------


def test_si_no_puede_guardar_avisa_una_vez_y_sigue_conversando(qapp, tmp_path):
    archivo = tmp_path / "soy-un-archivo"
    archivo.write_text("hola", encoding="utf-8")
    config = MemoryConfig(path=str(archivo / "sub" / "memory.json"))
    memory = MemoryEngine(config)
    window = make_window(memory, config, MemoryBrain("Respuesta normal."))
    try:
        send_and_wait(window, "me llamo Gabriel")
        send_and_wait(window, "me gusta el café")
        texto = window.chat_text()
        assert texto.count("No pude guardar tu memoria") == 1
        assert "Aviso: No pude guardar tu memoria" in texto
        # La conversación normal sigue funcionando.
        assert "Cosmo: Respuesta normal." in texto
    finally:
        window.force_close()


def test_aviso_de_memoria_dañada_se_muestra_al_abrir(qapp, tmp_path):
    (tmp_path / "memory.json").write_text("{dañado", encoding="utf-8")
    memory, config = make_memory(tmp_path)
    notices = memory.startup_notices()
    window = make_window(memory, config, MemoryBrain())
    try:
        # El arranque real pasa estos avisos a la ventana (ver tests/test_app.py).
        window.append_notice(notices[0])
        assert "Aviso:" in window.chat_text()
        assert "dañado" in window.chat_text()
        send_and_wait(window, "me llamo Gabriel")
        assert "Cosmo: Hola, parcero." in window.chat_text()
        assert memory.facts == ["Me llamo Gabriel"]
    finally:
        window.force_close()
