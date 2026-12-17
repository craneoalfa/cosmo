"""Pruebas de las manos en la ventana (Qt sin pantalla): confirmar, abrir, buscar y voz."""

from __future__ import annotations

import time

import pytest

try:
    from PySide6.QtWidgets import QApplication
    from cosmo.brain import Message
    from cosmo.chat_window import ChatWindow
    from cosmo.config import HandsConfig, MemoryConfig, VoiceConfig
    from cosmo.hands import HandsEngine
    from cosmo.memory import MemoryEngine
    from cosmo.voice import Recording
except ImportError as exc:  # Falta PySide6 o librerías del sistema (libGL, etc.)
    pytest.skip(f"La interfaz gráfica no está disponible aquí: {exc}", allow_module_level=True)

DEFAULT_APPS = {
    "calculadora": "gnome-calculator",
    "navegador": "firefox",
    "musica": "rhythmbox",
    "editor": "xed",
}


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


class FakeBrain:
    """Cerebro falso que acepta memoria y manos como los cerebros reales."""

    def __init__(self, reply="Hola, parcero.", pieces=None):
        self.reply = reply
        self.pieces = pieces
        self.seen_messages = []
        self.memories = []
        self.hands = []

    def set_memory(self, memory):
        self.memories.append(memory)

    def set_hands(self, hands):
        self.hands.append(hands)

    @property
    def last_memory(self):
        return self.memories[-1] if self.memories else ""

    @property
    def last_hands(self):
        return self.hands[-1] if self.hands else ""

    def stream(self, messages):
        self.seen_messages.append(list(messages))
        if self.pieces is not None:
            yield from self.pieces
        else:
            yield self.reply


class BrainWithoutHands:
    """Cerebro viejo que solo tiene stream(messages): debe seguir funcionando."""

    def __init__(self, reply="Listo."):
        self.reply = reply
        self.seen_messages = []

    def stream(self, messages):
        self.seen_messages.append(list(messages))
        yield self.reply


class FakeVoice:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)

    def stop_speaking(self):
        pass


class FakeVoiceWithInput(FakeVoice):
    def __init__(self, transcript):
        super().__init__()
        self.transcript = transcript

    def start_recording(self):
        pass

    def stop_recording(self):
        return Recording([0.0] * 1600, 16000)

    def transcribe(self, recording):
        return self.transcript


def make_hands(tmp_path, apps=None, installed=None, fail=False, **kwargs):
    apps = dict(DEFAULT_APPS if apps is None else apps)
    search_dir = tmp_path / "buscar"
    search_dir.mkdir(exist_ok=True)
    kwargs.setdefault("search_dirs", (str(search_dir),))
    config = HandsConfig(apps=apps, **kwargs)
    launched: list[list[str]] = []

    def launcher(argv):
        if fail:
            raise OSError("sin permiso")
        launched.append(list(argv))

    if installed is None:
        installed = {cmd.split()[0] for cmd in apps.values()}

    engine = HandsEngine(
        config,
        launcher=launcher,
        which=lambda cmd: f"/usr/bin/{cmd}" if cmd in installed else None,
    )
    return engine, config, launched


def make_window(brain=None, hands=None, hands_config=None, voice=None, voice_config=None, memory=None, memory_config=None):
    return ChatWindow(
        brain=brain if brain is not None else FakeBrain(),
        voice=voice,
        voice_config=voice_config,
        memory=memory,
        memory_config=memory_config,
        hands=hands,
        hands_config=hands_config,
    )


def send_and_wait(window, text):
    window.send_text(text)
    assert pump_until(lambda: not window.is_busy)


# ---------------------------------------------------------------------------
# Pedidos directos y confirmación sí/no
# ---------------------------------------------------------------------------


def test_abre_la_calculadora_solo_despues_de_confirmar(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain()
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "abre la calculadora")
        texto = window.chat_text()
        assert "Tú: abre la calculadora" in texto
        assert "Cosmo: ¿Abro la calculadora? (sí o no)" in texto
        assert launched == []  # no abrió nada todavía
        assert brain.seen_messages == []  # no gastó una llamada al cerebro
        assert window._status.text() == "Listo"
        assert window._input.isEnabled()

        send_and_wait(window, "sí")
        texto = window.chat_text()
        assert "Tú: sí" in texto
        assert "Cosmo: Listo, abrí la calculadora." in texto
        assert launched == [["gnome-calculator"]]
        assert brain.seen_messages == []
    finally:
        window.force_close()


def test_si_dice_no_no_abre_nada(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain()
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "abre la calculadora")
        send_and_wait(window, "no")
        texto = window.chat_text()
        assert "Cosmo: Listo, no abrí la calculadora." in texto
        assert launched == []
        assert brain.seen_messages == []

        # Después del "no", la charla sigue normal.
        send_and_wait(window, "hola")
        assert "Cosmo: Hola, parcero." in window.chat_text()
        assert len(brain.seen_messages) == 1
    finally:
        window.force_close()


def test_pon_musica_pregunta_y_abre_el_reproductor(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    window = make_window(FakeBrain(), engine, config)
    try:
        send_and_wait(window, "pon música")
        assert "Cosmo: ¿Abro el reproductor de música? (sí o no)" in window.chat_text()
        assert launched == []
        send_and_wait(window, "sí")
        assert "Cosmo: Listo, abrí el reproductor de música." in window.chat_text()
        assert launched == [["rhythmbox"]]
    finally:
        window.force_close()


def test_abre_el_navegador_y_el_editor(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    window = make_window(FakeBrain(), engine, config)
    try:
        send_and_wait(window, "abre el navegador")
        send_and_wait(window, "claro que sí")
        send_and_wait(window, "abre el editor de texto")
        send_and_wait(window, "hazlo")
        assert "Cosmo: Listo, abrí el navegador." in window.chat_text()
        assert "Cosmo: Listo, abrí el editor de texto." in window.chat_text()
        assert launched == [["firefox"], ["xed"]]
    finally:
        window.force_close()


def test_programa_no_permitido_lo_dice_claro_sin_abrir(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain()
    window = make_window(brain, engine, config)
    try:
        # El cerebro pide abrir algo que no está en la lista permitida.
        brain.pieces = ['ACCION: {"tool": "abrir_app", "args": {"app": "spotify"}}']
        send_and_wait(window, "abre spotify")
        texto = window.chat_text()
        assert "No puedo abrir" in texto
        assert "no está en la lista de programas permitidos" in texto
        assert "Cosmo: No puedo abrir" in texto
        assert launched == []
        assert "ACCION" not in texto and "tool" not in texto
    finally:
        window.force_close()


def test_falta_el_programa_en_la_accion_del_cerebro(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain(pieces=['ACCION: {"tool": "abrir_app", "args": {}}'])
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "abre algo")
        texto = window.chat_text()
        assert "¿Qué programa quieres que abra?" in texto
        assert "calculadora" in texto
        assert launched == []
    finally:
        window.force_close()


def test_cambia_de_tema_y_se_cancela_la_pregunta(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain()
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "abre la calculadora")
        send_and_wait(window, "cuéntame un chiste")
        assert "Cosmo: Hola, parcero." in window.chat_text()
        assert len(brain.seen_messages) == 1
        # Ese "sí" ya va al cerebro, no abre nada.
        send_and_wait(window, "sí")
        assert len(brain.seen_messages) == 2
        assert launched == []
    finally:
        window.force_close()


def test_si_el_programa_no_esta_instalado_lo_avisa(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path, installed={"firefox"})
    window = make_window(FakeBrain(), engine, config)
    try:
        send_and_wait(window, "abre la calculadora")
        texto = window.chat_text()
        assert "No encontré el programa" in texto
        assert "gnome-calculator" in texto
        assert launched == []
    finally:
        window.force_close()


def test_si_no_puede_abrir_avisa_y_sigue_funcionando(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path, fail=True)
    brain = FakeBrain()
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "abre la calculadora")
        send_and_wait(window, "sí")
        texto = window.chat_text()
        assert "No pude abrir la calculadora" in texto
        assert "sin permiso" in texto
        send_and_wait(window, "hola")
        assert "Cosmo: Hola, parcero." in window.chat_text()
    finally:
        window.force_close()


# ---------------------------------------------------------------------------
# Buscar archivos desde la ventana
# ---------------------------------------------------------------------------


def test_busca_el_archivo_del_arriendo_y_muestra_la_ruta(qapp, tmp_path):
    search_dir = tmp_path / "buscar"
    search_dir.mkdir()
    archivo = search_dir / "Contrato de arriendo 2026.pdf"
    archivo.write_text("datos", encoding="utf-8")
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain()
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "busca el archivo del arriendo")
        texto = window.chat_text()
        assert "Encontré 1 archivo" in texto
        assert str(archivo) in texto
        assert brain.seen_messages == []  # se respondió sin cerebro
        assert launched == []
        assert archivo.read_text(encoding="utf-8") == "datos"  # solo lectura
    finally:
        window.force_close()


# ---------------------------------------------------------------------------
# Voz: lo dictado funciona y la respuesta se lee en voz alta
# ---------------------------------------------------------------------------


def test_el_resultado_se_lee_en_voz_alta(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    voice = FakeVoice()
    window = make_window(
        FakeBrain(),
        engine,
        config,
        voice=voice,
        voice_config=VoiceConfig(enabled=True, output_enabled=True),
    )
    try:
        send_and_wait(window, "abre la calculadora")
        assert pump_until(lambda: len(voice.spoken) == 1)
        assert voice.spoken[0] == "¿Abro la calculadora? (sí o no)"

        send_and_wait(window, "sí")
        assert pump_until(lambda: len(voice.spoken) == 2)
        assert voice.spoken[1] == "Listo, abrí la calculadora."
        assert launched == [["gnome-calculator"]]
    finally:
        window.force_close()


def test_pedido_hablado_por_microfono_pide_confirmacion_y_abre(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    voice = FakeVoiceWithInput("abre la calculadora")
    window = ChatWindow(
        brain=FakeBrain(),
        voice=voice,
        voice_config=VoiceConfig(enabled=True, output_enabled=True),
        hands=engine,
        hands_config=config,
    )
    try:
        assert window.start_recording()
        window.stop_recording()
        assert pump_until(lambda: not window.is_transcribing)
        assert pump_until(lambda: "¿Abro la calculadora? (sí o no)" in window.chat_text())
        assert pump_until(lambda: len(voice.spoken) == 1)
        assert launched == []

        send_and_wait(window, "sí")
        assert "Cosmo: Listo, abrí la calculadora." in window.chat_text()
        assert launched == [["gnome-calculator"]]
    finally:
        window.force_close()


# ---------------------------------------------------------------------------
# El cerebro pide la acción (ACCION: {...}) y la ventana decide
# ---------------------------------------------------------------------------


def test_cerebro_pide_accion_y_ventana_pregunta_antes_de_abrir(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain(
        pieces=[
            "ACCION: ",
            '{"tool": "abrir_app", ',
            '"args": {"app": "calculadora"}}',
        ]
    )
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "¿me abres la calculadora?")
        texto = window.chat_text()
        assert "Cosmo: ¿Abro la calculadora? (sí o no)" in texto
        assert "ACCION" not in texto
        assert '"tool"' not in texto
        assert '"args"' not in texto
        assert launched == []
        # El cerebro recibió la lista de herramientas permitidas.
        assert "abrir_app" in brain.last_hands
        assert "buscar_archivos" in brain.last_hands
        assert "calculadora" in brain.last_hands
        # En el historial quedó la pregunta, no el JSON.
        assert window.history[-1].text == "¿Abro la calculadora? (sí o no)"

        send_and_wait(window, "sí")
        assert "Cosmo: Listo, abrí la calculadora." in window.chat_text()
        assert launched == [["gnome-calculator"]]
        assert brain.seen_messages[-1][-1] == Message("user", "¿me abres la calculadora?")
    finally:
        window.force_close()


def test_cerebro_pide_buscar_archivos(qapp, tmp_path):
    archivo = tmp_path / "buscar" / "recibo-arriendo.pdf"
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text("x", encoding="utf-8")
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain(pieces=['```json\n{"tool": "buscar_archivos", "args": {"texto": "arriendo"}}\n```'])
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "necesito el recibo del arriendo")
        texto = window.chat_text()
        assert "Encontré 1 archivo" in texto
        assert str(archivo) in texto
        assert "tool" not in texto and "```" not in texto
        assert launched == []
    finally:
        window.force_close()


def test_cerebro_normal_no_se_toca(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain("Hola, Gabriel. ¿En qué te ayudo?")
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "hola")
        texto = window.chat_text()
        assert "Cosmo: Hola, Gabriel. ¿En qué te ayudo?" in texto
        assert "bienvenido" not in texto
        assert "ACCION" not in texto
        assert launched == []
    finally:
        window.force_close()


def test_cerebro_viejo_sin_set_hands_sigue_funcionando(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = BrainWithoutHands()
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "hola")
        assert "Cosmo: Listo." in window.chat_text()
        send_and_wait(window, "abre la calculadora")
        assert "¿Abro la calculadora? (sí o no)" in window.chat_text()
    finally:
        window.force_close()


def test_herramienta_inventada_por_el_cerebro_no_se_ejecuta(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    brain = FakeBrain(pieces=['ACCION: {"tool": "ejecutar_comando", "args": {"cmd": "rm -rf ~"}}'])
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "haz algo raro")
        texto = window.chat_text()
        assert "no es una herramienta permitida" in texto
        assert "ejecutar_comando" in texto
        assert launched == []
    finally:
        window.force_close()


def test_el_aviso_de_la_accion_del_cerebro_no_se_muestra_mientras_llega(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)

    class BrainPausado(FakeBrain):
        def stream(self, messages):
            self.seen_messages.append(list(messages))
            yield "ACCION: "
            time.sleep(0.15)
            yield '{"tool": "abrir_app", "args": {"app": "calculadora"}}'

    brain = BrainPausado()
    brain.set_hands = lambda h: brain.hands.append(h)
    window = make_window(brain, engine, config)
    try:
        window.send_text("abre la calculadora")
        # Mientras el cerebro escribe la acción, todavía no se ve el JSON.
        deadline = time.monotonic() + 0.08
        while time.monotonic() < deadline:
            QApplication.instance().processEvents()
            time.sleep(0.01)
        assert "ACCION" not in window.chat_text()
        assert pump_until(lambda: not window.is_busy)
        texto = window.chat_text()
        assert "¿Abro la calculadora? (sí o no)" in texto
        assert "ACCION" not in texto and "tool" not in texto
    finally:
        window.force_close()


# ---------------------------------------------------------------------------
# Manos apagadas y convivencia con memoria y voz
# ---------------------------------------------------------------------------


def test_manos_apagadas_todo_sigue_igual(qapp, tmp_path):
    config = HandsConfig(enabled=False, apps=dict(DEFAULT_APPS), search_dirs=(str(tmp_path),))
    launched: list[list[str]] = []
    engine = HandsEngine(
        config,
        launcher=lambda argv: launched.append(list(argv)),
        which=lambda cmd: f"/usr/bin/{cmd}",
    )
    brain = FakeBrain("Hola, parcero.")
    window = make_window(brain, engine, config)
    try:
        send_and_wait(window, "abre la calculadora")
        texto = window.chat_text()
        assert "Cosmo: Hola, parcero." in texto
        assert "¿Abro" not in texto
        assert brain.hands == []  # no se le ofreció la herramienta al cerebro
        assert len(brain.seen_messages) == 1
        send_and_wait(window, "sí")
        assert launched == []
        assert len(brain.seen_messages) == 2
    finally:
        window.force_close()


def test_sin_manos_configuradas_la_ventana_funciona_igual(qapp):
    brain = FakeBrain()
    window = ChatWindow(brain=brain)
    try:
        assert not window._hands_active
        send_and_wait(window, "abre la calculadora")
        assert "Cosmo: Hola, parcero." in window.chat_text()
        assert brain.hands == []
    finally:
        window.force_close()


def test_manos_memoria_y_voz_conviven(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    memory_cfg = MemoryConfig(path=str(tmp_path / "memory.json"))
    memory = MemoryEngine(memory_cfg)
    voice = FakeVoice()
    brain = FakeBrain("¡Hola, Gabriel!")
    window = make_window(
        brain,
        engine,
        config,
        voice=voice,
        voice_config=VoiceConfig(enabled=True, output_enabled=True),
        memory=memory,
        memory_config=memory_cfg,
    )
    try:
        send_and_wait(window, "me llamo Gabriel y vivo en Bogotá")
        assert "Me llamo Gabriel" in memory.facts
        assert "Me llamo Gabriel" in brain.last_memory

        send_and_wait(window, "abre la calculadora")
        assert "Cosmo: ¿Abro la calculadora? (sí o no)" in window.chat_text()
        send_and_wait(window, "sí")
        assert "Cosmo: Listo, abrí la calculadora." in window.chat_text()
        assert launched == [["gnome-calculator"]]

        # La memoria sigue intacta y funcionando.
        send_and_wait(window, "¿qué recuerdas de mí?")
        texto = window.chat_text()
        assert "• Me llamo Gabriel" in texto
        assert "• Vivo en Bogotá" in texto
        # La voz leyó la pregunta y el resultado (y también lo demás).
        assert "¿Abro la calculadora? (sí o no)" in voice.spoken
        assert "Listo, abrí la calculadora." in voice.spoken
    finally:
        window.force_close()


def test_la_conversacion_de_manos_queda_en_la_memoria(qapp, tmp_path):
    engine, config, launched = make_hands(tmp_path)
    memory_cfg = MemoryConfig(path=str(tmp_path / "memory.json"))
    memory = MemoryEngine(memory_cfg)
    window = make_window(FakeBrain(), engine, config, memory=memory, memory_config=memory_cfg)
    try:
        send_and_wait(window, "abre la calculadora")
        send_and_wait(window, "sí")
    finally:
        window.force_close()
    guardados = [texto for _, texto in make_memory(memory_cfg).load_conversation()]
    assert "abre la calculadora" in guardados
    assert "¿Abro la calculadora? (sí o no)" in guardados
    assert "Listo, abrí la calculadora." in guardados


def make_memory(config):
    return MemoryEngine(config)
