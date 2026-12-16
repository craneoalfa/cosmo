# Cosmo

Asistente de escritorio para **Gabriel Ramírez** (Bogotá, Colombia). Habla en español
de Colombia, informal, y vive en tu computador como una app más: queda en segundo
plano, se abre con un atajo de teclado y conversa contigo.

> **Etapa actual: 1 de 4 — app base con cerebro conectado.**
> Todavía Cosmo solo conversa. La voz, la memoria y las acciones en el computador
> vienen en las etapas siguientes.

## Qué hace hoy (etapa 1)

- Arranca y muestra una ventana de chat en español.
- Queda en segundo plano con un ícono en la bandeja del sistema.
- El atajo global **Ctrl+Espacio** muestra u oculta la ventana desde cualquier app.
- Las respuestas aparecen **palabra por palabra**.
- El cerebro usa **Google Gemini** (plan gratuito) con la llave que pongas en
  `config.toml`. Si falta la llave, la ventana te lo dice claro.
- El proveedor se puede cambiar en `config.toml` (por ejemplo, a Groq u Ollama).
- Cerrar la ventana con la X **no** cierra Cosmo: queda escondido en la bandeja.
  Para salir de verdad, usa **Salir** en el menú del ícono.

## Lo que viene

| Etapa | Qué agrega | Estado |
|---|---|---|
| 1 | App base: ventana, bandeja, atajo, cerebro por API | ✅ Hecha (falta probarla en tu Linux) |
| 2 | Voz: micrófono (faster-whisper) y voz de Cosmo (Piper) | ⏳ Pendiente |
| 3 | Memoria en un archivo local entre sesiones | ⏳ Pendiente |
| 4 | Manos: abrir programas, buscar archivos, música, correo | ⏳ Pendiente |

## Estructura del proyecto

```
cosmo/
  __main__.py      Permite arrancar con: python -m cosmo
  app.py           Arma todo: cerebro + ventana + bandeja + atajo
  brain.py         Cerebro: Gemini (google-genai) u OpenAI compatible
  chat_window.py   Ventana de chat en español (PySide6)
  config.py        Lectura de config.toml y avisos claros
  hotkey.py        Atajo global (Linux X11 con python-xlib; Windows con pynput)
  persona.py       Personalidad de Cosmo (español de Colombia, informal)
  tray.py          Ícono de la bandeja (pystray + Pillow)
main.py            Arranca Cosmo: python main.py
config.example.toml  Plantilla de configuración. Cópiala como config.toml
tests/             Pruebas automáticas
legacy/            Prototipo viejo (Flask + Hugging Face). NO se toca
```

## Instalación en Linux (Ubuntu/Debian)

Probado en la nube sobre Ubuntu 24.04. Falta que Gabriel lo pruebe en su escritorio.

### 1. Requisitos

- Python 3.11 o más nuevo (con Python 3.12 funciona).
- Una sesión gráfica **X11** (en Wayland el atajo global puede no funcionar; mira
  "Problemas comunes").

### 2. Dependencias del sistema (para la ventana y la bandeja)

```bash
sudo apt update
sudo apt install -y python3-venv \
  libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-xinerama0 \
  libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 \
  libfontconfig1 libdbus-1-3 \
  python3-gi gir1.2-appindicator3-0.1
```

`python3-gi` y `gir1.2-appindicator3-0.1` son para el ícono de la bandeja. Si de
todas formas la bandeja no aparece, Cosmo sigue funcionando y lo avisa en la
ventana (en ese caso, cerrar la ventana sí cierra la app).

### 3. Dependencias de Python

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
```

El `--system-site-packages` deja que el entorno use `python3-gi` del paso 2, y así
el ícono de la bandeja se ve en GNOME (Ubuntu) con el backend AppIndicator/GTK.
Si no lo usas, Cosmo igual arranca, pero en GNOME puede que el ícono no aparezca.

### 4. Tu llave de Gemini (gratis)

1. Copia la plantilla:

   ```bash
   cp config.example.toml config.toml
   ```

2. Entra a <https://aistudio.google.com/apikey>, crea una llave y cópiala.
3. Abre `config.toml` y reemplaza `PON_TU_LLAVE_AQUI` por tu llave:

   ```toml
   api_key = "tu-llave-real-aqui"
   ```

`config.toml` no se sube a GitHub (está en `.gitignore`). Tu llave no sale de tu
computador, solo se usa para hablar con la API de Gemini.

> ¿Quieres usar otro proveedor? En `config.toml` cambia `provider = "openai"`,
> pon la dirección en `base_url` y el modelo. Sirve para Groq, DeepSeek u Ollama
> local (en Ollama la llave puede ser cualquier texto). Ejemplo:
>
> ```toml
> provider = "openai"
> api_key = "gsk_tu_llave_de_groq"
> model = "llama-3.3-70b-versatile"
> base_url = "https://api.groq.com/openai/v1"
> ```

### 5. Arrancar

```bash
.venv/bin/python main.py
```

(o `.venv/bin/python -m cosmo`). Se abre la ventana de Cosmo. Escríbele algo como
"hola, ¿qué más?" y mira cómo contesta.

## Cómo probar la etapa 1 en tu Linux

Marca cada punto:

- [ ] Al arrancar se abre la ventana con "Hola, soy Cosmo. ¿En qué te ayudo?".
- [ ] Escribes "hola" y la respuesta aparece **palabra por palabra**.
- [ ] Le preguntas algo de Colombia ("¿qué me recomiendas hacer en Bogotá un
      domingo?") y responde en español informal, breve.
- [ ] Cierras la ventana con la X: desaparece, pero el ícono de Cosmo sigue en la
      bandeja del sistema.
- [ ] Abres otra app (el navegador, por ejemplo), oprimes **Ctrl+Espacio** y la
      ventana aparece encima. Oprimes **Ctrl+Espacio** otra vez y se esconde.
- [ ] Clic derecho en el ícono de la bandeja: "Abrir Cosmo" abre la ventana y
      "Salir" cierra la app de verdad.
- [ ] Prueba del aviso: cambia `api_key` por `PON_TU_LLAVE_AQUI`, arranca de nuevo
      y verás el aviso "Me falta la llave de la API…". Vuelve a poner tu llave.
- [ ] (Opcional) Borra o renombra `config.toml` y arranca: debe decir que no
      encontró `config.toml` y explicar qué hacer.

## Pruebas automáticas

Corren sin pantalla (Qt en modo `offscreen`) y sin gastar la API:

```bash
.venv/bin/pip install -r requirements-dev.txt   # instala también pytest
.venv/bin/python -m pytest -q
```

Qué cubren:

- `tests/test_config.py`: leer `config.toml`, valores por defecto, archivo
  faltante, llave de ejemplo, proveedor inválido, error de formato.
- `tests/test_brain.py`: los SDK reales de **google-genai** y **openai** hablando
  por HTTP con un servidor local falso (roles del historial, personalidad,
  encabezado de la llave, respuesta por pedazos, errores 401/429/red).
- `tests/test_hotkey.py`: conversión y validación del atajo, y error claro cuando
  no hay pantalla.
- `tests/test_chat_window.py`: ventana real de Qt en modo sin pantalla: saludo,
  respuesta palabra por palabra, historial acumulado, error como aviso, aviso por
  llave faltante, esconderse en la bandeja y no interpretar el texto como HTML.
- `tests/test_app.py`: arranque completo aunque no haya bandeja ni atajo.

Si te faltan las librerías gráficas del paso 2, las pruebas de interfaz se saltan
solas y el resto corre igual.

En la nube también se probó la app real sobre una pantalla X11 virtual (Xvfb):
arrancó, se vio la ventana "Cosmo" y el atajo **Ctrl+Espacio** real la escondió y
la volvió a mostrar.

Lo que **no** se pudo probar en la nube y queda para tu PC: cómo se ve la ventana
en tu escritorio, el ícono de la bandeja en tu panel, el atajo con tu teclado
físico y una conversación con Gemini usando tu llave real.

## Problemas comunes (Linux)

- **Ctrl+Espacio no hace nada.** Otra app o el cambiador de idioma del sistema ya
  usa ese atajo. Abre `config.toml` y cambia la línea, por ejemplo:
  `hotkey = "ctrl+alt+c"`. Reinicia Cosmo.
- **Estás en Wayland.** El atajo global puede no funcionar. En la pantalla de
  inicio de sesión elige "Ubuntu on Xorg" (o la sesión X11 que tengas) o usa el
  ícono de la bandeja para abrir la ventana.
- **No aparece el ícono de la bandeja.** Instala las librerías del paso 2 y
  reinicia. La ventana te avisa con un "Aviso:" si no pudo mostrarlo.
- **"La API rechazó la llave".** Copia de nuevo la llave completa en `config.toml`
  y revisa que sea de Gemini (empieza por `AIza...`).
- **"Me pasé del límite gratuito por ahora".** Gemini gratis tiene límites por
  minuto y por día. Espera un momento, o cambia a otro proveedor en `config.toml`.
- **"No pude conectarme con el cerebro".** Revisa tu internet.

## Windows (para después)

El código ya separa lo que cambia según el sistema, pero **en Windows no se ha
probado**. Los puntos marcados con `TODO_WINDOWS` en el código son:

- Atajo global: `cosmo/hotkey.py` usa `pynput` en Windows (`requirements.txt` lo
  instala solo fuera de Linux). Falta confirmar que Ctrl+Espacio llegue con la
  ventana escondida y con la app en segundo plano.
- Bandeja: `pystray` funciona en Windows sin librerías extra (no hay que instalar
  GTK).
- Instalación: `py -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`
  y `.venv\Scripts\python main.py`.
- Pendiente para esa etapa: que arranque solo al iniciar sesión (acceso directo en
  la carpeta de Inicio) y el ícono `.ico`.

## Privacidad

- En esta etapa, lo que escribes en el chat se envía al proveedor de IA que
  elijas (Gemini por defecto) para que te responda. No se guarda nada en disco
  todavía: la memoria llega en la etapa 3.
- `config.toml` con tu llave está en `.gitignore`. No lo subas nunca.

## Carpeta `legacy/`

Ahí está el prototipo viejo de Cosmo (Flask + Hugging Face) tal como estaba, sin
cambios: `legacy/cosmo.py` y `legacy/requirements.txt`. No se usa en la app nueva;
solo se conserva como referencia.
