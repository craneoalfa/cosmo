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
- La interfaz se puede personalizar desde `config.toml`: temas de color,
  colores sueltos, letra, transparencia y tamaño de la ventana.
- Se puede abrir desde el **menú de aplicaciones** de Linux Mint, sin abrir la
  terminal, y también arrancar solo al iniciar sesión.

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
instalar_cosmo.sh  Instala Cosmo en el menú de aplicaciones (y en el inicio)
config.example.toml  Plantilla de configuración. Cópiala como config.toml
packaging/         Plantilla cosmo.desktop y el ícono cosmo.svg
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

## Personalizar la apariencia de Cosmo (`config.toml`)

Todo es **opcional**: si no escribes la sección `[ui]`, Cosmo se ve igual que
siempre (tema `"claro"`). Para cambiar algo, abre `config.toml` con tu editor de
texto favorito y agrega o cambia las líneas de abajo. Guarda el archivo y cierra
Cosmo de verdad (clic derecho en el ícono de la bandeja → **Salir**) y vuelve a
abrirlo.

### La forma más fácil: un tema en una línea

Debajo de `[ui]` escribe una sola línea para elegir el tema:

```toml
[ui]
theme = "oscuro"
```

| Tema | Cómo se ve |
|---|---|
| `"claro"` | Fondo claro con azul y verde (es el que viene por defecto) |
| `"oscuro"` | Fondo gris oscuro con azul y verde suave, ideal de noche |
| `"neon"` | Fondo morado oscuro con rosa neón, cian y morado |

### Cambiar colores, letra, transparencia y tamaño

Las opciones sueltas van debajo de `[ui]` y **sobrescriben al tema**: si pones
`theme = "oscuro"` y además `accent = "morado"`, todo queda oscuro menos el
título y el botón Enviar, que quedan morados.

| Opción | Qué cambia | Valor por defecto | Valores válidos |
|---|---|---|---|
| `theme` | Tema de color | `"claro"` | `"claro"`, `"oscuro"`, `"neon"` |
| `window_bg` | Fondo de la ventana | `#f7f8fa` | color |
| `user_bubble` | Color de tus mensajes | `#0b6bcb` | color |
| `cosmo_bubble` | Color de los mensajes de Cosmo | `#0f766e` | color |
| `text_color` | Color del texto | `#111827` | color |
| `accent` | Color de acento (título y botón Enviar) | `#0b6bcb` | color |
| `font_family` | Nombre de la letra | `""` (letra del sistema) | texto, por ejemplo `"DejaVu Sans"` |
| `font_size` | Tamaño de la letra | `14` | número entero de 8 a 40 |
| `opacity` | Transparencia de la ventana | `1.0` | número de 0.3 (muy transparente) a 1.0 (sin transparencia) |
| `window_width` | Ancho inicial de la ventana | `560` | número entero de 300 a 4000 (píxeles) |
| `window_height` | Alto inicial de la ventana | `640` | número entero de 300 a 4000 (píxeles) |

**Colores:** escribe un código como `"#1f2937"` (el signo `#` y seis letras o
números) o un nombre fácil: `"blanco"`, `"negro"`, `"gris"`, `"rojo"`, `"azul"`,
`"celeste"`, `"verde"`, `"amarillo"`, `"naranja"`, `"morado"`, `"rosa"`.

Ejemplo completo (copia solo lo que quieras cambiar):

```toml
[ui]
theme = "oscuro"
user_bubble = "#7c3aed"     # tus mensajes en morado
accent = "rosa"              # título y botón Enviar en rosa
font_family = "Ubuntu"
font_size = 16
opacity = 0.95
window_width = 700
window_height = 760
```

Otro ejemplo: sin tema, solo un fondo claro distinto y letra más grande:

```toml
[ui]
window_bg = "#fff7ed"
font_size = 18
```

**Si un valor está mal escrito**, Cosmo **no se cae**: usa el valor del tema o el
valor por defecto y muestra un aviso en la ventana que empieza con `Aviso:`,
explicando qué opción falló y cómo corregirla. Por ejemplo, si escribes
`accent = "azulito"`, verás un aviso como:

> Aviso: El color de "accent" no es válido: "azulito". Usa un código como
> "#1f2937" (formato #RRGGBB) o un nombre como "azul", "verde" o "morado".
> Se usará #0b6bcb.

Revisa también la lista completa de opciones comentadas en `config.example.toml`.

## Abrir Cosmo desde el menú de aplicaciones (sin terminal)

Estos pasos dejan a Cosmo como una app más: aparece en el menú y se abre con un
clic, sin escribir comandos cada vez.

### Instalar el acceso en el menú

1. Abre la terminal **una sola vez**.
2. Entra a la carpeta donde está Cosmo. Por ejemplo, si la clonaste en tu
   carpeta personal:

   ```bash
   cd ~/cosmo
   ```

   (Cambia `~/cosmo` por la carpeta real donde tienes `main.py`.)
3. Ejecuta el instalador:

   ```bash
   bash instalar_cosmo.sh
   ```
4. Si todo salió bien, verás el mensaje `Listo: Cosmo ya está en tu menú de
   aplicaciones.`
5. Cierra la terminal.
6. Abre el **menú de aplicaciones** de Linux Mint (el botón de abajo a la
   izquierda o la tecla `Super`, la que tiene el logo de Windows).
7. Escribe `Cosmo` en el buscador. Debe aparecer el ícono de Cosmo.
8. Haz clic en **Cosmo**. La ventana se abre directo, sin terminal.

> El instalador no pide contraseña ni toca el sistema: solo crea un archivo en
> tu carpeta personal (`~/.local/share/applications/cosmo.desktop`). Usa el
> Python del entorno `.venv` que ya creaste en la instalación. Si mueves la
> carpeta de Cosmo a otro lugar, ejecuta `bash instalar_cosmo.sh` otra vez.

### Que Cosmo arranque solo al iniciar sesión (opcional)

1. Abre la terminal.
2. Entra a la carpeta de Cosmo: `cd ~/cosmo` (o la tuya).
3. Ejecuta:

   ```bash
   bash instalar_cosmo.sh --auto
   ```

4. Cierra la terminal. La próxima vez que enciendas el computador e inicies
   sesión, Cosmo se abrirá solo y quedará listo en la bandeja del sistema.

### Quitar a Cosmo del menú y del inicio automático (si quieres)

1. Abre la terminal.
2. Entra a la carpeta de Cosmo: `cd ~/cosmo`.
3. Ejecuta:

   ```bash
   bash instalar_cosmo.sh --quitar
   ```

4. Cierra la terminal. Tu `config.toml` y tus conversaciones no se borran.

## Cómo actualizar tu copia local de Cosmo

Cuando haya cambios nuevos en GitHub (por ejemplo, estos de personalización y
menú de aplicaciones):

1. Abre la terminal.
2. Entra a la carpeta de Cosmo: `cd ~/cosmo` (o la tuya).
3. Descarga los cambios:

   ```bash
   git pull origin main
   ```

4. Si no había cambios en las dependencias, no hace falta nada más. Si el README
   o el `git pull` dicen que instalaste una librería nueva, actualiza:

   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

5. Si ya tenías el acceso en el menú, no hace falta repetirlo (salvo que hayas
   movido la carpeta). Si quieres instalarlo por primera vez, ejecuta
   `bash instalar_cosmo.sh`.
6. Cierra Cosmo de verdad desde la bandeja (**Salir**) y vuelve a abrirlo.
7. Tu `config.toml` no se toca con `git pull`: tus colores, tu llave y tu atajo
   siguen igual. Si quieres probar los temas, agrega la sección `[ui]` a tu
   `config.toml` como se explicó arriba.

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
- `tests/test_ui.py`: sección `[ui]`, temas `claro`/`oscuro`/`neon`, opciones
  que sobrescriben el tema, colores y valores inválidos con aviso en español,
  letra, transparencia, tamaño de ventana y estilos generados.
- `tests/test_brain.py`: los SDK reales de **google-genai** y **openai** hablando
  por HTTP con un servidor local falso (roles del historial, personalidad,
  encabezado de la llave, respuesta por pedazos, errores 401/429/red).
- `tests/test_hotkey.py`: conversión y validación del atajo, y error claro cuando
  no hay pantalla.
- `tests/test_chat_window.py`: ventana real de Qt en modo sin pantalla: saludo,
  respuesta palabra por palabra, historial acumulado, error como aviso, aviso por
  llave faltante, esconderse en la bandeja, no interpretar el texto como HTML y
  que la ventana aplique los colores, la letra, la transparencia y el tamaño de
  `[ui]` y muestre sus avisos.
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
