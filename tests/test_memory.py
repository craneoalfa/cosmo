"""Pruebas de la memoria local de Cosmo (etapa 3): guardar, recuperar, olvidar, límites y errores."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from cosmo.config import BASE_DIR, MemoryConfig
from cosmo.memory import (
    MSG_MEMORY_DISABLED,
    MSG_NOTHING_TO_FORGET,
    MSG_NOTHING_TO_REMEMBER,
    MemoryEngine,
    extract_facts,
    normalize_text,
    parse_memory_command,
    resolve_memory_path,
)


@pytest.fixture
def engine(tmp_path):
    cfg = MemoryConfig(path=str(tmp_path / "memory.json"))
    return MemoryEngine(cfg)


def make_engine(tmp_path, **kwargs):
    cfg = MemoryConfig(path=str(tmp_path / "memory.json"), **kwargs)
    return MemoryEngine(cfg)


# ---------------------------------------------------------------------------
# Extracción de datos importantes
# ---------------------------------------------------------------------------


def test_saca_varios_datos_de_un_mensaje():
    assert extract_facts("me llamo Gabriel y vivo en Bogotá") == [
        "Me llamo Gabriel",
        "Vivo en Bogotá",
    ]


def test_gustos_y_disgustos_sin_partir_la_lista():
    facts = extract_facts("Hola, me gusta el café y el té. No me gusta el cilantro")
    assert facts == ["Me gusta el café y el té", "No me gusta el cilantro"]


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("recuerda que mi color favorito es el azul", ["Mi color favorito es el azul"]),
        ("acuérdate de que trabajo en una oficina", ["Trabajo en una oficina"]),
        ("me llamo Gabriel", ["Me llamo Gabriel"]),
        ("mi nombre es Gabriel Ramírez", ["Mi nombre es Gabriel Ramírez"]),
        ("vivo en Bogotá, Colombia", ["Vivo en Bogotá"]),
        ("tengo 30 años", ["Tengo 30 años"]),
        ("mi cumpleaños es el 5 de mayo", ["Mi cumpleaños es el 5 de mayo"]),
        ("me encanta el rock", ["Me encanta el rock"]),
        ("odio el cilantro", ["Odio el cilantro"]),
        ("mi perro se llama Toby", ["Mi perro se llama Toby"]),
        ("estudio ingeniería", ["Estudio ingeniería"]),
        ("soy de Medellín", ["Soy de Medellín"]),
        ("mi correo es gabriel@ejemplo.com", ["Mi correo es gabriel@ejemplo.com"]),
    ],
)
def test_reconoce_datos_utiles(texto, esperado):
    assert extract_facts(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "hola cosmo, ¿qué más?",
        "¿me puedes ayudar con una tarea?",
        "cuéntame un chiste",
        "gracias, parcero",
        "",
        "   ",
    ],
)
def test_no_guarda_charla_normal(texto):
    assert extract_facts(texto) == []


def test_no_repite_el_mismo_dato_en_un_mensaje():
    assert extract_facts("me gusta el café, me gusta el café") == ["Me gusta el café"]


# ---------------------------------------------------------------------------
# Rutas y normalización
# ---------------------------------------------------------------------------


def test_ruta_por_defecto_en_la_carpeta_del_usuario(monkeypatch):
    monkeypatch.setenv("HOME", "/home/gabriel")
    assert resolve_memory_path("~/.local/share/cosmo/memory.json") == Path(
        "/home/gabriel/.local/share/cosmo/memory.json"
    )


def test_ruta_relativa_se_toma_desde_la_carpeta_de_cosmo():
    assert resolve_memory_path("datos/memoria.json") == BASE_DIR / "datos" / "memoria.json"


def test_ruta_vacia_usa_la_por_defecto():
    assert resolve_memory_path("") == resolve_memory_path(MemoryConfig.path)


def test_normalize_quita_acentos_y_puntuacion():
    assert normalize_text("¿Qué RECUERDAS de mí, Bogotá?") == "que recuerdas de mi bogota"


# ---------------------------------------------------------------------------
# Guardar y recuperar tras un reinicio simulado
# ---------------------------------------------------------------------------


def test_guarda_datos_y_recupera_tras_reinicio_simulado(tmp_path):
    engine = make_engine(tmp_path)
    assert engine.startup_notices() == []
    engine.remember_user_text("me llamo Gabriel, vivo en Bogotá")
    engine.remember_assistant_text("¡Hola, Gabriel! Mucho gusto.")

    archivo = tmp_path / "memory.json"
    assert archivo.exists()
    data = json.loads(archivo.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert [f["text"] for f in data["facts"]] == ["Me llamo Gabriel", "Vivo en Bogotá"]
    assert [m["role"] for m in data["conversation"]] == ["user", "assistant"]

    # Reinicio simulado: un motor nuevo lee el mismo archivo.
    reinicio = make_engine(tmp_path)
    assert reinicio.startup_notices() == []
    assert reinicio.facts == ["Me llamo Gabriel", "Vivo en Bogotá"]
    assert reinicio.load_conversation() == [
        ("user", "me llamo Gabriel, vivo en Bogotá"),
        ("assistant", "¡Hola, Gabriel! Mucho gusto."),
    ]


def test_el_archivo_queda_en_texto_legible_fuera_del_repo(tmp_path):
    engine = make_engine(tmp_path)
    engine.remember_user_text("me gusta el café")
    texto = (tmp_path / "memory.json").read_text(encoding="utf-8")
    assert "Me gusta el café" in texto  # sin escapar los acentos ni las tildes
    assert "gabriel@" not in texto


def test_no_duplica_un_dato_ya_guardado(tmp_path):
    engine = make_engine(tmp_path)
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_user_text("ME LLAMO GABRIEL")
    assert engine.facts == ["Me llamo Gabriel"]


def test_dato_nuevo_de_mismo_tema_no_se_duplica_si_cambia(tmp_path):
    engine = make_engine(tmp_path)
    engine.remember_user_text("vivo en Bogotá")
    engine.remember_user_text("me gusta el café")
    assert engine.facts == ["Vivo en Bogotá", "Me gusta el café"]


def test_la_conversacion_respeta_el_limite_de_mensajes(tmp_path):
    engine = make_engine(tmp_path, conversation_messages=4)
    for i in range(5):
        engine.remember_user_text(f"mensaje {i}")
    engine.remember_assistant_text("respuesta")
    guardados = engine.load_conversation()
    assert len(guardados) == 4
    assert guardados[-1] == ("assistant", "respuesta")
    assert guardados[0] == ("user", "mensaje 2")

    reinicio = make_engine(tmp_path, conversation_messages=4)
    assert reinicio.load_conversation() == guardados


def test_conversation_messages_cero_guarda_solo_datos(tmp_path):
    engine = make_engine(tmp_path, conversation_messages=0)
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_assistant_text("Hola")
    assert engine.facts == ["Me llamo Gabriel"]
    assert engine.load_conversation() == []
    # Si antes había conversación guardada, se deja limpia.
    data = json.loads((tmp_path / "memory.json").read_text(encoding="utf-8"))
    assert data["conversation"] == []


def test_conversation_messages_cero_limpia_conversacion_anterior(tmp_path):
    engine = make_engine(tmp_path)
    engine.remember_user_text("hola")
    engine.remember_assistant_text("hola, ¿qué más?")
    engine._config = MemoryConfig(path=str(tmp_path / "memory.json"), conversation_messages=0)
    engine.remember_user_text("me llamo Gabriel")
    assert engine.load_conversation() == []
    assert engine.facts == ["Me llamo Gabriel"]


def test_la_conversacion_sin_datos_tambien_se_recuerda(tmp_path):
    engine = make_engine(tmp_path)
    engine.remember_user_text("hola cosmo")
    engine.remember_assistant_text("¡Hola! ¿En qué te ayudo?")
    reinicio = make_engine(tmp_path)
    assert reinicio.load_conversation() == [
        ("user", "hola cosmo"),
        ("assistant", "¡Hola! ¿En qué te ayudo?"),
    ]
    assert reinicio.facts == []


# ---------------------------------------------------------------------------
# Límites
# ---------------------------------------------------------------------------


def test_max_facts_guarda_solo_los_ultimos(tmp_path):
    engine = make_engine(tmp_path, max_facts=3)
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_user_text("vivo en Bogotá")
    engine.remember_user_text("me gusta el café")
    engine.remember_user_text("tengo un gato")
    assert engine.facts == ["Vivo en Bogotá", "Me gusta el café", "Tengo un gato"]

    reinicio = make_engine(tmp_path, max_facts=3)
    assert reinicio.facts == ["Vivo en Bogotá", "Me gusta el café", "Tengo un gato"]


def test_contexto_vacio_si_no_hay_datos(tmp_path):
    engine = make_engine(tmp_path)
    assert engine.context() == ""
    engine.remember_user_text("hola, ¿qué más?")
    assert engine.context() == ""


def test_contexto_trae_los_datos_recientes_con_encabezado(tmp_path):
    engine = make_engine(tmp_path, max_facts=2)
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_user_text("vivo en Bogotá")
    engine.remember_user_text("me gusta el café")
    contexto = engine.context()
    assert contexto.startswith("Memoria de Cosmo")
    assert "Vivo en Bogotá" in contexto
    assert "Me gusta el café" in contexto
    assert "Me llamo Gabriel" not in contexto  # max_facts = 2


def test_contexto_respeta_el_limite_de_caracteres(tmp_path):
    engine = make_engine(tmp_path, max_facts=50, max_context_chars=160)
    for i in range(20):
        engine.remember_user_text(f"me gusta la comida número {i} con salsa")
    contexto = engine.context()
    assert len(contexto) <= 160
    assert contexto.startswith("Memoria de Cosmo")
    # Lo más reciente es lo que se conserva.
    assert "número 19" in contexto
    assert "número 0 " not in contexto


def test_contexto_con_limite_muy_chico_no_se_pasa(tmp_path):
    engine = make_engine(tmp_path, max_context_chars=100)
    engine.remember_user_text("me llamo Gabriel")
    contexto = engine.context(max_chars=20)
    assert len(contexto) <= 20


# ---------------------------------------------------------------------------
# Comandos: qué recuerdas de mí / olvida
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("qué recuerdas de mí", ("status", "")),
        ("¿Qué recuerdas de mí?", ("status", "")),
        ("QUE RECUERDAS DE MI", ("status", "")),
        ("dime qué sabes de mí", ("status", "")),
        ("qué memoria tienes", ("status", "")),
        ("muéstrame tu memoria", ("status", "")),
        ("olvida esto", ("forget_last", "")),
        ("olvídalo", ("forget_last", "")),
        ("olvida", ("forget_last", "")),
        ("olvida eso", ("forget_last", "")),
        ("olvida todo", ("forget_all", "")),
        ("olvídate de todo", ("forget_all", "")),
        ("borra toda mi memoria", ("forget_all", "")),
        ("olvida Bogotá", ("forget", "Bogotá")),
        ("olvida que vivo en Bogotá", ("forget", "que vivo en Bogotá")),
        ("olvídate de Colombia", ("forget", "Colombia")),
        ("olvida mi nombre", ("forget", "mi nombre")),
        ("borra lo que sabes de mi perro", ("forget", "mi perro")),
    ],
)
def test_reconoce_comandos_de_memoria(texto, esperado):
    assert parse_memory_command(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "hola",
        "me gusta el café",
        "cuéntame algo de Bogotá",
        "¿qué hora es?",
        "recuerda que vivo en Bogotá",  # es para guardar, no para consultar
        "",
    ],
)
def test_charla_normal_no_es_comando(texto):
    assert parse_memory_command(texto) is None


def test_que_recuerdas_sin_datos_lo_dice_claro(engine):
    assert engine.handle_command("qué recuerdas de mí") == MSG_NOTHING_TO_REMEMBER


def test_que_recuerdas_lista_los_datos_y_la_conversacion(engine):
    engine.remember_user_text("me llamo Gabriel, vivo en Bogotá")
    engine.remember_assistant_text("¡Hola, Gabriel!")
    respuesta = engine.handle_command("¿Qué recuerdas de mí?")
    assert "Esto es lo que recuerdo de ti" in respuesta
    assert "• Me llamo Gabriel" in respuesta
    assert "• Vivo en Bogotá" in respuesta
    assert "2 mensajes" in respuesta


def test_que_recuerdas_solo_con_conversacion(engine):
    engine.remember_user_text("hola cosmo")
    engine.remember_assistant_text("hola")
    respuesta = engine.handle_command("qué recuerdas de mí")
    assert "Todavía no tengo datos fijos de ti" in respuesta
    assert "2 mensajes" in respuesta


def test_olvida_esto_borra_el_ultimo_dato(engine):
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_user_text("vivo en Bogotá")
    respuesta = engine.handle_command("olvida esto")
    assert "Listo, olvidé esto" in respuesta
    assert "Vivo en Bogotá" in respuesta
    assert engine.facts == ["Me llamo Gabriel"]
    # Queda guardado en el archivo: tras reiniciar sigue olvidado.
    assert make_engine(engine.path.parent).facts == ["Me llamo Gabriel"]


def test_olvida_esto_sin_datos_no_borra_nada(engine):
    assert engine.handle_command("olvida esto") == MSG_NOTHING_TO_FORGET
    assert not engine.path.exists()


def test_olvida_algo_borra_solo_lo_que_coincide(engine):
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_user_text("vivo en Bogotá")
    engine.remember_user_text("me gusta el café")
    engine.remember_assistant_text("Qué bueno que vives en Bogotá, Gabriel.")

    respuesta = engine.handle_command("olvida Bogotá")
    assert "Listo, olvidé esto" in respuesta
    assert "Vivo en Bogotá" in respuesta
    # Se borran los 2 mensajes donde se mencionó Bogotá (el de Gabriel y la respuesta).
    assert "2 mensajes" in respuesta
    assert engine.facts == ["Me llamo Gabriel", "Me gusta el café"]
    # El mensaje donde se mencionó Bogotá también se borró.
    mensajes = [texto for _, texto in engine.load_conversation()]
    assert not any("Bogotá" in texto for texto in mensajes)
    assert mensajes == ["me llamo Gabriel", "me gusta el café"]
    # Y en el archivo queda igual.
    reinicio = make_engine(engine.path.parent)
    assert reinicio.facts == ["Me llamo Gabriel", "Me gusta el café"]


def test_olvida_que_vivo_en_bogota_con_frase_completa(engine):
    engine.remember_user_text("vivo en Bogotá")
    engine.remember_user_text("me gusta el café")
    respuesta = engine.handle_command("olvida que vivo en Bogotá")
    assert "Vivo en Bogotá" in respuesta
    assert engine.facts == ["Me gusta el café"]


def test_olvida_mi_nombre_encuentra_me_llamo(engine):
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_user_text("me gusta el café")
    respuesta = engine.handle_command("olvida mi nombre")
    assert "Me llamo Gabriel" in respuesta
    assert engine.facts == ["Me gusta el café"]


def test_olvida_algo_sin_coincidencias_no_borra_nada(engine):
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_assistant_text("Hola Gabriel")
    antes = engine.path.read_text(encoding="utf-8")
    respuesta = engine.handle_command("olvida mi cumpleaños")
    assert "No encontré nada sobre «mi cumpleaños»" in respuesta
    assert "No borré nada" in respuesta
    assert engine.facts == ["Me llamo Gabriel"]
    assert len(engine.load_conversation()) == 2
    assert engine.path.read_text(encoding="utf-8") == antes


def test_olvida_algo_puede_borrar_solo_mensajes_sin_datos(engine):
    engine.remember_user_text("hoy fui al parque")
    engine.remember_assistant_text("Qué rico, ¿y qué tal?")
    engine.remember_user_text("me gusta el café")
    respuesta = engine.handle_command("olvida parque")
    assert "No tenía un dato fijo sobre «parque»" in respuesta
    assert "1 mensaje" in respuesta
    assert engine.facts == ["Me gusta el café"]
    assert [texto for _, texto in engine.load_conversation()] == [
        "Qué rico, ¿y qué tal?",
        "me gusta el café",
    ]


def test_olvida_todo_borra_datos_y_conversacion(engine):
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_assistant_text("Hola Gabriel")
    engine.remember_user_text("me gusta el café")
    respuesta = engine.handle_command("olvida todo")
    assert "Listo" in respuesta
    assert "2 dato(s)" in respuesta
    assert "3 mensaje(s)" in respuesta
    assert engine.facts == []
    assert engine.load_conversation() == []
    assert engine.handle_command("qué recuerdas de mí") == MSG_NOTHING_TO_REMEMBER
    reinicio = make_engine(engine.path.parent)
    assert reinicio.facts == []
    assert reinicio.load_conversation() == []


def test_olvida_todo_sin_nada_guardado(engine):
    assert engine.handle_command("olvida todo") == MSG_NOTHING_TO_FORGET
    assert not engine.path.exists()


def test_handle_command_devuelve_none_para_charla_normal(engine):
    assert engine.handle_command("hola, ¿qué más?") is None
    assert not engine.path.exists()


def test_comandos_no_se_guardan_como_recuerdos(engine):
    engine.handle_command("qué recuerdas de mí")
    engine.handle_command("olvida esto")
    engine.handle_command("olvida todo")
    assert engine.facts == []
    assert engine.load_conversation() == []


# ---------------------------------------------------------------------------
# Memoria apagada
# ---------------------------------------------------------------------------


def test_memoria_apagada_no_escribe_ni_lee(tmp_path):
    cfg = MemoryConfig(enabled=False, path=str(tmp_path / "memory.json"))
    engine = MemoryEngine(cfg)
    assert engine.handle_command("qué recuerdas de mí") == MSG_MEMORY_DISABLED
    assert engine.handle_command("olvida todo") == MSG_MEMORY_DISABLED
    assert engine.remember_user_text("me llamo Gabriel") is None
    assert engine.remember_assistant_text("hola") is None
    assert engine.facts == []
    assert engine.load_conversation() == []
    assert engine.context() == ""
    assert engine.startup_notices() == []
    assert not (tmp_path / "memory.json").exists()


def test_memoria_apagada_no_toca_un_archivo_existente(tmp_path):
    cfg = MemoryConfig(path=str(tmp_path / "memory.json"))
    engine = MemoryEngine(cfg)
    engine.remember_user_text("me llamo Gabriel")
    antes = engine.path.read_text(encoding="utf-8")

    apagada = MemoryEngine(MemoryConfig(enabled=False, path=str(tmp_path / "memory.json")))
    assert apagada.handle_command("olvida todo") == MSG_MEMORY_DISABLED
    assert apagada.facts == []
    assert engine.path.read_text(encoding="utf-8") == antes


# ---------------------------------------------------------------------------
# Errores claros sin caerse
# ---------------------------------------------------------------------------


def test_archivo_danado_avisa_y_guarda_respaldo(tmp_path):
    path = tmp_path / "memory.json"
    path.write_text("{esto no es un json", encoding="utf-8")
    engine = make_engine(tmp_path)
    notices = engine.startup_notices()
    assert len(notices) == 1
    assert "dañado" in notices[0]
    assert str(path) in notices[0]
    assert engine.facts == []
    backup = tmp_path / "memory.json.bak"
    assert backup.exists()
    assert backup.read_text(encoding="utf-8") == "{esto no es un json"

    # Se puede seguir usando: lo nuevo queda guardado en un archivo válido.
    assert engine.remember_user_text("me llamo Gabriel") is None
    assert make_engine(tmp_path).facts == ["Me llamo Gabriel"]


def test_archivo_con_formato_raro_avisa_y_empieza_nuevo(tmp_path):
    path = tmp_path / "memory.json"
    path.write_text('["no", "es", "un", "objeto"]', encoding="utf-8")
    engine = make_engine(tmp_path)
    notices = engine.startup_notices()
    assert len(notices) == 1
    assert "formato esperado" in notices[0]
    assert engine.facts == []
    assert (tmp_path / "memory.json.bak").exists()


def test_archivo_vacio_se_toma_como_memoria_nueva(tmp_path):
    (tmp_path / "memory.json").write_text("", encoding="utf-8")
    engine = make_engine(tmp_path)
    assert engine.startup_notices() == []
    assert engine.facts == []


def test_entradas_dañadas_dentro_de_un_json_valido_se_ignoran(tmp_path):
    path = tmp_path / "memory.json"
    path.write_text(
        json.dumps(
            {
                "facts": [{"text": "Me llamo Gabriel"}, {"text": ""}, "Vivo en Bogotá", 123],
                "conversation": [
                    {"role": "user", "text": "hola"},
                    {"role": "otro", "text": "no"},
                    {"role": "assistant", "text": ""},
                ],
            }
        ),
        encoding="utf-8",
    )
    engine = make_engine(tmp_path)
    assert engine.startup_notices() == []
    assert engine.facts == ["Me llamo Gabriel", "Vivo en Bogotá"]
    assert engine.load_conversation() == [("user", "hola")]


def test_carpeta_imposible_avisa_y_no_se_cae(tmp_path):
    # El padre de la ruta es un archivo normal: no se puede crear la carpeta.
    archivo = tmp_path / "soy-un-archivo"
    archivo.write_text("hola", encoding="utf-8")
    cfg = MemoryConfig(path=str(archivo / "sub" / "memory.json"))
    engine = MemoryEngine(cfg)
    notices = engine.startup_notices()
    assert len(notices) == 1
    assert "No pude crear la carpeta de mi memoria" in notices[0]
    assert "path" in notices[0]

    # Al intentar guardar tampoco se cae: devuelve un aviso claro.
    warning = engine.remember_user_text("me llamo Gabriel")
    assert warning is not None
    assert "No pude guardar tu memoria" in warning
    assert engine.facts == ["Me llamo Gabriel"]  # en memoria sí queda, en disco no
    assert engine.handle_command("qué recuerdas de mí").count("Me llamo Gabriel") == 1


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignora los permisos de lectura")
def test_archivo_en_carpeta_sin_permiso_de_escritura_avisa(tmp_path):
    carpeta = tmp_path / "solo-lectura"
    carpeta.mkdir()
    path = carpeta / "memory.json"
    path.write_text('{"version": 1, "facts": [], "conversation": []}', encoding="utf-8")
    carpeta.chmod(0o555)
    try:
        engine = MemoryEngine(MemoryConfig(path=str(path)))
        warning = engine.remember_user_text("me llamo Gabriel")
        assert warning is not None
        assert "No pude guardar tu memoria" in warning
    finally:
        carpeta.chmod(0o755)


def test_el_aviso_de_no_poder_guardar_sale_una_sola_vez(engine, monkeypatch):
    def falla(*args, **kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr("cosmo.memory.os.replace", falla)
    primero = engine.remember_user_text("me llamo Gabriel")
    assert primero is not None
    assert "No pude guardar tu memoria" in primero
    assert "disco lleno" in primero
    assert engine.remember_assistant_text("Hola Gabriel") is None
    assert engine.remember_user_text("me gusta el café") is None


def test_forget_tambien_avisa_si_no_puede_guardar(engine, monkeypatch):
    engine.remember_user_text("me llamo Gabriel")
    engine.remember_user_text("me gusta el café")

    def falla(*args, **kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr("cosmo.memory.os.replace", falla)
    respuesta = engine.handle_command("olvida todo")
    assert "Listo. Borré toda mi memoria" in respuesta
    assert "Aviso:" in respuesta
    assert "No pude guardar tu memoria" in respuesta
