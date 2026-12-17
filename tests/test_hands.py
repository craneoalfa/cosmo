"""Pruebas de las manos de Cosmo (etapa 4): herramientas, lista blanca, confirmación y búsqueda."""

from __future__ import annotations

import pytest

from cosmo.config import HandsConfig
from cosmo.hands import (
    MSG_HANDS_DISABLED,
    ActionRequest,
    HandsEngine,
    parse_brain_action,
    parse_hands_command,
    parse_yes_no,
    resolve_app,
    search_files,
    split_command,
)

DEFAULT_APPS = {
    "calculadora": "gnome-calculator",
    "navegador": "firefox",
    "musica": "rhythmbox",
    "editor": "xed",
}


def make_engine(tmp_path=None, apps=None, installed=None, clock=None, **kwargs):
    """Motor con lanzador y 'which' simulados: nunca abre programas de verdad."""
    apps = dict(DEFAULT_APPS if apps is None else apps)
    if "search_dirs" not in kwargs:
        kwargs["search_dirs"] = (str(tmp_path) if tmp_path is not None else "/carpeta-que-no-existe",)
    config = HandsConfig(apps=apps, **kwargs)
    launched: list[list[str]] = []

    def launcher(argv):
        launched.append(list(argv))

    if installed is None:
        installed = {split_command(cmd)[0] for cmd in apps.values() if split_command(cmd)}

    def which(cmd):
        return f"/usr/bin/{cmd}" if cmd in installed else None

    engine = HandsEngine(
        config,
        launcher=launcher,
        which=which,
        clock=clock or (lambda: 0.0),
    )
    return engine, launched


# ---------------------------------------------------------------------------
# Comandos directos escritos o hablados
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto, tool, args",
    [
        ("abre la calculadora", "abrir_app", {"app": "calculadora"}),
        ("Abre la calculadora, por favor", "abrir_app", {"app": "calculadora"}),
        ("¿abres la calcu?", None, None),
        ("abre la calcu", "abrir_app", {"app": "calculadora"}),
        ("abre el navegador", "abrir_app", {"app": "navegador"}),
        ("abre el editor de texto", "abrir_app", {"app": "editor"}),
        ("abre calculadora", "abrir_app", {"app": "calculadora"}),
        ("pon música", "abrir_app", {"app": "musica"}),
        ("ponme música", "abrir_app", {"app": "musica"}),
        ("pon algo de música", "abrir_app", {"app": "musica"}),
        ("reproduce música", "abrir_app", {"app": "musica"}),
        ("busca el archivo del arriendo", "buscar_archivos", {"texto": "arriendo"}),
        ("busca el archivo del arriendo por favor", "buscar_archivos", {"texto": "arriendo"}),
        ("busca archivos que se llamen contrato", "buscar_archivos", {"texto": "contrato"}),
        ("busca archivo llamado contrato 2026", "buscar_archivos", {"texto": "contrato 2026"}),
        ("encuentra el documento del arriendo", "buscar_archivos", {"texto": "arriendo"}),
        ("busca el archivo", "buscar_archivos", {"texto": ""}),
    ],
)
def test_reconoce_pedidos_directos(texto, tool, args):
    request = parse_hands_command(texto, DEFAULT_APPS.keys())
    if tool is None:
        assert request is None
    else:
        assert request == ActionRequest(tool, args)


@pytest.mark.parametrize(
    "texto",
    [
        "hola cosmo, ¿qué más?",
        "me gusta el café",
        "cuéntame un chiste",
        "busca trabajo",
        "abre el tema de conversación",
        "abre el archivo del arriendo",  # no es un programa de la lista
        "qué recuerdas de mí",
        "olvida Bogotá",
        "",
    ],
)
def test_charla_normal_no_es_pedido_de_manos(texto):
    assert parse_hands_command(texto, DEFAULT_APPS.keys()) is None


def test_abre_un_programa_agregado_a_la_lista():
    request = parse_hands_command("abre spotify", {"spotify": "spotify"})
    assert request == ActionRequest("abrir_app", {"app": "spotify"})


def test_resuelve_la_musica_a_otro_nombre_configurado():
    # Si en [hands.apps] el reproductor se llama "reproductor", "pon música" lo encuentra.
    assert resolve_app("musica", {"reproductor": "vlc"}) == "reproductor"


# ---------------------------------------------------------------------------
# Confirmación: sí / no
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("sí", True),
        ("si", True),
        ("Sí, por favor", True),
        ("sí, ábrela", True),
        ("claro", True),
        ("claro que sí", True),
        ("dale", True),
        ("hazlo", True),
        ("no", False),
        ("No, gracias", False),
        ("no, así está bien", False),
        ("nel", False),
        ("mejor no", False),
        ("cancela", False),
        ("¿cómo me llamo?", None),
        ("abre la calculadora", None),
        ("cuéntame un chiste", None),
        ("", None),
    ],
)
def test_parse_yes_no(texto, esperado):
    assert parse_yes_no(texto) is esperado


def test_abrir_pide_confirmacion_y_solo_abre_con_si(tmp_path):
    engine, launched = make_engine(tmp_path)

    reply = engine.handle_user_text("abre la calculadora")
    assert reply == "¿Abro la calculadora? (sí o no)"
    assert engine.has_pending
    assert launched == []  # todavía no abrió nada

    reply = engine.handle_user_text("sí")
    assert reply == "Listo, abrí la calculadora."
    assert launched == [["gnome-calculator"]]
    assert not engine.has_pending

    # Ya no hay pregunta pendiente: un "sí" suelto no vuelve a abrir nada.
    assert engine.handle_user_text("sí") is None
    assert launched == [["gnome-calculator"]]


def test_si_dice_no_no_abre_nada(tmp_path):
    engine, launched = make_engine(tmp_path)

    assert engine.handle_user_text("abre la calculadora") == "¿Abro la calculadora? (sí o no)"
    reply = engine.handle_user_text("no")
    assert reply == "Listo, no abrí la calculadora."
    assert launched == []
    assert not engine.has_pending
    # Después del "no", la siguiente charla va normal al cerebro.
    assert engine.handle_user_text("hola") is None


def test_pon_musica_pide_confirmacion_y_abre_el_reproductor(tmp_path):
    engine, launched = make_engine(tmp_path)
    assert engine.handle_user_text("pon música") == "¿Abro el reproductor de música? (sí o no)"
    assert launched == []
    assert engine.handle_user_text("dale") == "Listo, abrí el reproductor de música."
    assert launched == [["rhythmbox"]]


def test_abre_el_navegador_y_el_editor(tmp_path):
    engine, launched = make_engine(tmp_path)
    engine.handle_user_text("abre el navegador")
    engine.handle_user_text("sí")
    engine.handle_user_text("abre el editor de texto")
    engine.handle_user_text("sí, por favor")
    assert launched == [["firefox"], ["xed"]]


def test_si_cambia_de_tema_se_cancela_la_pregunta(tmp_path):
    engine, launched = make_engine(tmp_path)
    engine.handle_user_text("abre la calculadora")
    assert engine.has_pending
    # En vez de sí o no, Gabriel pregunta otra cosa: se cancela y va al cerebro.
    assert engine.handle_user_text("¿qué hora es?") is None
    assert not engine.has_pending
    assert engine.handle_user_text("sí") is None
    assert launched == []


def test_un_pedido_nuevo_reemplaza_la_pregunta_pendiente(tmp_path):
    engine, launched = make_engine(tmp_path)
    engine.handle_user_text("abre la calculadora")
    assert engine.handle_user_text("abre el navegador") == "¿Abro el navegador? (sí o no)"
    assert engine.handle_user_text("sí") == "Listo, abrí el navegador."
    assert launched == [["firefox"]]


def test_si_confirm_es_false_abre_sin_preguntar(tmp_path):
    engine, launched = make_engine(tmp_path, confirm=False)
    assert engine.handle_user_text("abre la calculadora") == "Listo, abrí la calculadora."
    assert launched == [["gnome-calculator"]]


# ---------------------------------------------------------------------------
# Lista permitida y validaciones (sin ejecutar nada)
# ---------------------------------------------------------------------------


def test_programa_fuera_de_la_lista_no_se_abre(tmp_path):
    engine, launched = make_engine(tmp_path)
    reply = engine.handle_user_text("abre spotify")
    assert reply is None  # no es un comando conocido: lo ve el cerebro

    reply = engine.request_action("abrir_app", {"app": "spotify"})
    assert "No puedo abrir" in reply
    assert "spotify" in reply
    assert "no está en la lista" in reply
    assert "calculadora" in reply
    assert not engine.has_pending
    assert launched == []


def test_falta_el_programa_en_la_accion_del_cerebro(tmp_path):
    engine, launched = make_engine(tmp_path)
    reply = engine.request_action("abrir_app", {})
    assert "¿Qué programa quieres que abra?" in reply
    assert "calculadora" in reply
    assert not engine.has_pending
    assert launched == []


def test_herramienta_desconocida_no_se_ejecuta(tmp_path):
    engine, launched = make_engine(tmp_path)
    for tool in ("borrar_todo", "ejecutar_comando", "correo"):
        reply = engine.request_action(tool, {"cmd": "rm -rf ~"})
        assert "no es una herramienta permitida" in reply
        assert "rm -rf" not in reply
    assert launched == []
    assert not engine.has_pending


def test_herramienta_vacia_no_hace_nada(tmp_path):
    engine, _ = make_engine(tmp_path)
    assert engine.request_action("", {}) == "No entendí qué acción quieres que haga."
    assert engine.request_action("   ", {}) == "No entendí qué acción quieres que haga."


def test_si_falta_el_programa_en_el_computador_avisa_sin_abrir(tmp_path):
    engine, launched = make_engine(tmp_path, installed=set())
    reply = engine.handle_user_text("abre la calculadora")
    assert "No encontré el programa" in reply
    assert "gnome-calculator" in reply
    assert "[hands.apps]" in reply
    assert not engine.has_pending
    assert launched == []


def test_comando_invalido_en_config_avisa_sin_abrir(tmp_path):
    engine, launched = make_engine(tmp_path, apps={"calculadora": "gnome-calculator; rm -rf ~"})
    reply = engine.request_action("abrir_app", {"app": "calculadora"})
    assert "no es válido" in reply
    assert "rm -rf" not in reply  # no se muestra como algo ejecutable
    assert launched == []


def test_avisa_al_arrancar_si_falta_un_programa(tmp_path):
    engine, _ = make_engine(tmp_path, installed={"firefox"})
    notices = engine.startup_notices()
    assert any("gnome-calculator" in n and "calculadora" in n for n in notices)
    assert any("rhythmbox" in n for n in notices)
    assert not any("firefox" in n for n in notices)


def test_avisa_al_arrancar_si_no_existe_ninguna_carpeta_de_busqueda(tmp_path):
    engine, _ = make_engine(tmp_path / "no-existe")
    notices = engine.startup_notices()
    assert any("carpetas de búsqueda" in n and "search_dirs" in n for n in notices)


def test_si_el_lanzador_falla_avisa_sin_caerse(tmp_path):
    config = HandsConfig(apps={"calculadora": "gnome-calculator"}, search_dirs=(str(tmp_path),))
    engine = HandsEngine(
        config,
        launcher=lambda argv: (_ for _ in ()).throw(OSError("permiso denegado")),
        which=lambda cmd: "/usr/bin/gnome-calculator",
    )
    engine.handle_user_text("abre la calculadora")
    reply = engine.handle_user_text("sí")
    assert "No pude abrir la calculadora" in reply
    assert "permiso denegado" in reply
    assert "[hands.apps]" in reply


def test_si_el_programa_desaparece_justo_al_abrir(tmp_path):
    config = HandsConfig(apps={"calculadora": "gnome-calculator"}, search_dirs=(str(tmp_path),))
    engine = HandsEngine(
        config,
        launcher=lambda argv: (_ for _ in ()).throw(FileNotFoundError("no existe")),
        which=lambda cmd: "/usr/bin/gnome-calculator",
    )
    engine.handle_user_text("abre la calculadora")
    reply = engine.handle_user_text("sí")
    assert "No encontré el programa" in reply


def test_comandos_de_la_config_se_lanzan_sin_shell(tmp_path):
    assert split_command('gedit --new-window "mi nota.txt"') == ["gedit", "--new-window", "mi nota.txt"]
    for malo in ("", "   ", "firefox; rm -rf ~", "firefox && ls", "firefox | cat", "firefox > x", "`id`", "$HOME/x", 'gedit "sin cerrar'):
        assert split_command(malo) is None


# ---------------------------------------------------------------------------
# Memoria apagada
# ---------------------------------------------------------------------------


def test_manos_apagadas_no_hacen_nada(tmp_path):
    engine, launched = make_engine(tmp_path, enabled=False)
    assert engine.handle_user_text("abre la calculadora") is None
    assert engine.handle_user_text("sí") is None
    assert engine.request_action("abrir_app", {"app": "calculadora"}) == MSG_HANDS_DISABLED
    assert engine.request_action("buscar_archivos", {"texto": "arriendo"}) == MSG_HANDS_DISABLED
    assert engine.startup_notices() == []
    assert engine.tool_description() == ""
    assert launched == []


# ---------------------------------------------------------------------------
# Buscar archivos (solo lectura)
# ---------------------------------------------------------------------------


def make_files(base, names):
    for name in names:
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("contenido de prueba", encoding="utf-8")
    return base


def test_busca_archivos_por_nombre_sin_importar_mayusculas_ni_tildes(tmp_path):
    make_files(
        tmp_path,
        [
            "Contrato de arriendo 2026.pdf",
            "arriendo_casa.docx",
            "fotos/cumpleaños.jpg",
            "Documentos/cancion de cumpleanos.mp3",
            "otra cosa.txt",
        ],
    )
    engine, launched = make_engine(tmp_path)
    reply = engine.handle_user_text("busca el archivo del arriendo")
    assert "Encontré 2 archivos" in reply
    assert "Contrato de arriendo 2026.pdf" in reply
    assert "arriendo_casa.docx" in reply
    assert "otra cosa.txt" not in reply
    assert not engine.has_pending  # buscar es solo lectura: no pide confirmación
    assert launched == []

    reply = engine.handle_user_text("busca el archivo de cumpleaños")
    assert "Encontré 2 archivos" in reply
    assert "cumpleaños.jpg" in reply
    assert "cumpleanos.mp3" in reply


def test_buscar_no_modifica_ni_borra_archivos(tmp_path):
    base = make_files(tmp_path, ["arriendo.pdf", "notas.txt"])
    antes = sorted(str(p) for p in base.rglob("*"))
    engine, _ = make_engine(tmp_path)
    reply = engine.handle_user_text("busca archivos arriendo")
    assert "arriendo.pdf" in reply
    assert sorted(str(p) for p in base.rglob("*")) == antes
    assert (base / "arriendo.pdf").read_text(encoding="utf-8") == "contenido de prueba"


def test_si_no_encuentra_nada_lo_dice(tmp_path):
    make_files(tmp_path, ["notas.txt"])
    engine, _ = make_engine(tmp_path)
    reply = engine.handle_user_text("busca el archivo del arriendo")
    assert "No encontré ningún archivo" in reply
    assert "arriendo" in reply


def test_buscar_sin_nombre_pregunta_cual(tmp_path):
    engine, _ = make_engine(tmp_path)
    reply = engine.handle_user_text("busca el archivo")
    assert "¿Qué archivo quieres que busque?" in reply
    reply = engine.request_action("buscar_archivos", {})
    assert "¿Qué archivo quieres que busque?" in reply


def test_buscar_en_varias_carpetas_y_respetar_el_limite(tmp_path):
    docs = tmp_path / "Documentos"
    desc = tmp_path / "Descargas"
    make_files(docs, ["arriendo-1.pdf", "arriendo-2.pdf"])
    make_files(desc, ["arriendo-3.pdf"])
    make_files(tmp_path / "otra", ["arriendo-fuera.pdf"])

    engine, _ = make_engine(tmp_path, search_dirs=(str(docs), str(desc)), max_results=2)
    reply = engine.handle_user_text("busca el archivo del arriendo")
    assert "Encontré 2 archivos" in reply
    assert "Mostré solo los primeros 2" in reply
    assert "arriendo-1.pdf" in reply
    assert "arriendo-2.pdf" in reply
    assert "arriendo-3.pdf" not in reply
    assert "arriendo-fuera.pdf" not in reply


def test_buscar_ignora_carpetas_y_archivos_ocultos(tmp_path):
    make_files(tmp_path, [".oculto/arriendo-secreto.pdf", ".arriendo.pdf", "visible/arriendo.pdf"])
    engine, _ = make_engine(tmp_path)
    reply = engine.handle_user_text("busca el archivo del arriendo")
    assert "Encontré 1 archivo" in reply
    assert "visible" in reply
    assert "secreto" not in reply


def test_buscar_respeta_el_tiempo_maximo(tmp_path):
    # Un reloj falso que avanza 1 segundo cada vez que se consulta.
    ticks = {"n": 0}

    def clock():
        ticks["n"] += 1
        return float(ticks["n"])

    for i in range(10):
        (tmp_path / f"archivo-{i}.txt").write_text("x", encoding="utf-8")

    results, timed_out = search_files("arriendo", [tmp_path], max_results=10, timeout=0.5, clock=clock)
    assert results == []
    assert timed_out is True

    # El mensaje de Cosmo avisa que se acabó el tiempo.
    engine, _ = make_engine(tmp_path, search_timeout=0.5, clock=clock)
    reply = engine.handle_user_text("busca el archivo del arriendo")
    assert "No encontré ningún archivo" in reply
    assert "Busqué hasta" in reply
    assert "0.5 segundos" in reply


def test_si_no_existen_las_carpetas_de_busqueda_avisa(tmp_path):
    engine, _ = make_engine(tmp_path / "no-existe")
    reply = engine.handle_user_text("busca el archivo del arriendo")
    assert "No encontré las carpetas de búsqueda" in reply
    assert "search_dirs" in reply


def test_buscar_con_search_dirs_vacio_avisa(tmp_path):
    engine, _ = make_engine(tmp_path, search_dirs=())
    reply = engine.request_action("buscar_archivos", {"texto": "arriendo"})
    assert "No tengo carpetas configuradas" in reply


# ---------------------------------------------------------------------------
# Acciones pedidas por el cerebro (ACCION: {...})
# ---------------------------------------------------------------------------


def test_lee_la_accion_del_cerebro():
    request, cleaned = parse_brain_action(
        'ACCION: {"tool": "abrir_app", "args": {"app": "calculadora"}}'
    )
    assert request == ActionRequest("abrir_app", {"app": "calculadora"})
    assert cleaned == ""


def test_lee_accion_con_cercas_de_codigo_y_texto_alrededor():
    texto = 'Claro.\n```json\n{"tool": "buscar_archivos", "args": {"texto": "arriendo"}}\n```'
    request, cleaned = parse_brain_action(texto)
    assert request == ActionRequest("buscar_archivos", {"texto": "arriendo"})
    assert "tool" not in cleaned


def test_lee_accion_con_nombres_alternativos_del_cerebro():
    request, _ = parse_brain_action('{"herramienta": "open_app", "programa": "navegador"}')
    assert request == ActionRequest("open_app", {"programa": "navegador"})

    request, _ = parse_brain_action('ACCION: {"tool": "search_files", "datos": {"query": "arriendo"}}')
    assert request == ActionRequest("search_files", {"query": "arriendo"})


def test_texto_normal_del_cerebro_no_es_accion():
    for texto in ("Hola, Gabriel. ¿En qué te ayudo?", "Abrí la calculadora.", "{esto no es json}", ""):
        request, cleaned = parse_brain_action(texto)
        assert request is None
        assert cleaned == texto


def test_json_sin_herramienta_no_es_accion():
    request, _ = parse_brain_action('{"tool": "", "args": {}}')
    assert request is None
    request, _ = parse_brain_action('{"tool": {"raro": 1}}')
    assert request is None


def test_accion_del_cerebro_pasa_por_la_misma_validacion(tmp_path):
    engine, launched = make_engine(tmp_path)

    reply = engine.request_action("abrir_app", {"app": "calculadora"})
    assert reply == "¿Abro la calculadora? (sí o no)"
    assert engine.handle_user_text("sí") == "Listo, abrí la calculadora."
    assert launched == [["gnome-calculator"]]

    reply = engine.request_action("abrir_app", {"app": "programa-inventado"})
    assert "no está en la lista" in reply
    assert len(launched) == 1


def test_descripcion_para_el_cerebro_lista_herramientas_y_programas():
    engine, _ = make_engine()
    texto = engine.tool_description()
    assert "ACCION:" in texto
    assert "abrir_app" in texto
    assert "buscar_archivos" in texto
    for app in ("calculadora", "navegador", "musica", "editor"):
        assert app in texto
    assert 'ACCION: {"tool": "abrir_app", "args": {"app": "calculadora"}}' in texto
    assert "No inventes herramientas" in texto
