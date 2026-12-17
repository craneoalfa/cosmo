# Cosmo

Asistente de escritorio para **Gabriel Ramírez** (Bogotá, Colombia). Habla en español
de Colombia, informal, y vive en tu computador como una app más: queda en segundo
plano, se abre con un atajo de teclado, conversa contigo por texto y, desde la
etapa 2, también **te escucha y te responde con voz**.

> **Etapa actual: 2 de 4 — voz local (micrófono y voz de Cosmo).**
> Ya puedes hablarle por micrófono, ver lo que dijiste como texto, recibir la
> respuesta escrita y oírla en voz alta. Todo el audio se procesa en tu
> computador. La memoria y las acciones en el computador vienen en las etapas
> siguientes.

## Qué hace hoy (etapa 2)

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
- **Etapa 2 — voz:**
  - Botón **🎤 Hablar** en la ventana: un clic para empezar a grabar y otro para
    terminar.
  - Atajo **Ctrl+Alt+V**: mantenlo oprimido para hablar y suéltalo para terminar
    (funciona desde cualquier app; al oprimir se abre la ventana de Cosmo).
  - Lo que dices se pasa a texto con **faster-whisper** (local) y aparece en el
    chat como si lo hubieras escrito; enseguida Cosmo le responde con el cerebro.
  - Cosmo lee sus respuestas en voz alta con **Piper** (local), con una voz en
    español latinoamericano: por defecto `es_MX-claude-high` (español de México).
  - Botón **🔊 Voz: sí / 🔇 Voz: no** para activar o silenciar la voz de Cosmo
    en cualquier momento.
  - Si algo de la voz falta (micrófono, librerías, modelos, permisos), Cosmo
    **no se cae**: muestra un aviso claro en el chat y sigues conversando por
    texto.
  - Si no quieres usar la voz, pon `enabled = false` en `[voice]` (o no
    configures nada): el chat de texto sigue funcionando igual.

## Lo que viene

| Etapa | Qué agrega | Estado |
|---|---|---|
| 1 | App base: ventana, bandeja, atajo, cerebro por API y personalización `[ui]` | ✅ Hecha (falta probarla en tu Linux) |
| 2 | Voz: micrófono (faster-whisper) y voz de Cosmo (Piper), todo local | ✅ Hecha (falta probarla con tu micrófono y tus parlantes) |
| 3 | Memoria en un archivo local entre sesiones | ⏳ Pendiente |
| 4 | Manos: abrir programas, buscar archivos, música, correo | ⏳ Pendiente |

## Estructura del proyecto

```
cosmo/
  __main__.py      Permite arrancar con: python -m cosmo
  app.py           Arma todo: cerebro + ventana + bandeja + atajos + voz
  brain.py         Cerebro: Gemini (google-genai) u OpenAI compatible
  chat_window.py   Ventana de chat en español (PySide6), micrófono y botón de voz
  config.py        Lectura de config.toml ([app], [brain], [ui], [voice]) y avisos
  hotkey.py        Atajo global (Linux X11 con python-xlib; Windows con pynput)
  persona.py       Personalidad de Cosmo (español de Colombia, informal)
  tray.py          Ícono de la bandeja (pystray + Pillow)
  voice.py         Voz local: micrófono (sounddevice), faster-whisper y Piper
main.py            Arranca Cosmo: python main.py
descargar_voz.sh   Descarga los modelos de voz a la carpeta models/
instalar_cosmo.sh  Instala Cosmo en el menú de aplicaciones (y en el inicio)
config.example.toml  Plantilla de configuración. Cópiala como config.toml
packaging/         Plantilla cosmo.desktop y el ícono cosmo.svg
models/            Modelos de voz descargados (NO se sube a GitHub)
tests/             Pruebas automáticas
legacy/            Prototipo viejo (Flask + Hugging Face). NO se toca
```

## Instalación en Linux Mint (etapas 1 y 2)

Probado en la nube sobre Linux con paquetes de Ubuntu 24.04. Falta que Gabriel
lo pruebe en su escritorio. Si ya tenías la etapa 1 instalada, salta al paso 5
de "Actualizar" más abajo o sigue estos pasos desde el 2.

### Paso 1. Abre la terminal y entra a la carpeta de Cosmo

1. Abre la terminal (Menú de aplicaciones → busca **Terminal**).
2. Entra a la carpeta donde tienes Cosmo. Si la clonaste en tu carpeta personal:

   ```bash
   cd ~/cosmo
   ```

   Cambia `~/cosmo` por la carpeta real donde está `main.py`. Para saber dónde
   estás: `pwd`. Para ver los archivos: `ls`.

### Paso 2. Instala las librerías del sistema (ventana, bandeja y sonido)

Copia y pega este bloque completo en la terminal y presiona Enter. Te va a pedir
tu contraseña; mientras escribes no se ven los caracteres, es normal.

```bash
sudo apt update
sudo apt install -y python3-venv curl \
  libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-xinerama0 \
  libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 \
  libfontconfig1 libdbus-1-3 \
  python3-gi gir1.2-appindicator3-0.1 \
  libportaudio2 portaudio19-dev
```

¿Para qué sirve cada grupo?

- `libgl1`, `libegl1`, `libxcb-...`, `libfontconfig1`, `libdbus-1-3`: para que se
  vea la ventana de Cosmo.
- `python3-gi` y `gir1.2-appindicator3-0.1`: para el ícono de la bandeja. Si de
  todas formas la bandeja no aparece, Cosmo sigue funcionando y lo avisa en la
  ventana (en ese caso, cerrar la ventana sí cierra la app).
- **`libportaudio2` y `portaudio19-dev`**: para el micrófono y los parlantes
  (es lo que usa la voz de la etapa 2). Son las librerías de **PortAudio**.
- `curl`: para descargar la voz de Piper.

### Paso 3. Crea el entorno de Python e instala los paquetes

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
```

Esto instala el cerebro (`google-genai`, `openai`), la ventana (`PySide6`), la
bandeja (`pystray`, `Pillow`), el atajo (`python-xlib`) y la voz
(`sounddevice`, `faster-whisper`, `piper-tts`). Puede tardar varios minutos y
descargar unos cientos de MB. Es normal ver mucho texto pasando; espera a que
vuelva a aparecer tu símbolo `$`.

El `--system-site-packages` deja que el entorno use `python3-gi` del paso 2, y
así el ícono de la bandeja se ve en GNOME/Linux Mint con el backend
AppIndicator/GTK.

Para comprobar que quedó bien:

```bash
.venv/bin/python -c "import faster_whisper, piper_tts, sounddevice; print('Voz instalada bien')"
```

Debe imprimir `Voz instalada bien`. Si sale un error, mira "Problemas comunes".

### Paso 4. Tu llave de Gemini (gratis)

Si ya hiciste esto en la etapa 1, salta al paso 5 (tu `config.toml` sigue igual).

1. Copia la plantilla:

   ```bash
   cp config.example.toml config.toml
   ```

2. Entra a <https://aistudio.google.com/apikey>, crea una llave y cópiala.
3. Abre `config.toml` con un editor de texto (por ejemplo: `nano config.toml`;
   para guardar: `Ctrl+O`, Enter, y para salir: `Ctrl+X`) y reemplaza
   `PON_TU_LLAVE_AQUI` por tu llave:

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

### Paso 5. Descarga los modelos de voz (solo la primera vez)

Desde la carpeta de Cosmo ejecuta:

```bash
bash descargar_voz.sh
```

El script hace dos cosas y te va contando el progreso:

1. Descarga el modelo de **faster-whisper** `base` (unos 140 MB) para entender
   tu voz. Queda en `models/whisper/base/`.
2. Descarga la voz de **Piper** `es_MX-claude-high` (unos 60 MB) para que Cosmo
   te hable con español latinoamericano. Queda en
   `models/piper/es_MX-claude-high.onnx` (y su archivo `.onnx.json`).

Necesitas internet solo para esta descarga; después la voz funciona sin
internet. Al terminar verás un mensaje como:

```
¡Listo! Ya puedes usar la voz de Cosmo.
  Modelo de faster-whisper: /home/tu-usuario/cosmo/models/whisper/base
  Voz de Piper:             /home/tu-usuario/cosmo/models/piper/es_MX-claude-high.onnx
```

Opciones útiles del script:

```bash
bash descargar_voz.sh --ayuda                  # explica todo
bash descargar_voz.sh small                    # modelo small: entiende mejor, es más lento (~460 MB)
bash descargar_voz.sh base es_MX-ald-medium    # otra voz de Piper (español de México, voz de hombre)
bash descargar_voz.sh base es_AR-daniela-high  # voz de español de Argentina (mujer)
```

Si eliges otro modelo o voz, acuérdate de poner los mismos nombres en
`config.toml` (paso 6). La carpeta `models/` está en `.gitignore`: no se sube a
GitHub.

### Paso 6. Configura la sección `[voice]` en `config.toml`

Abre `config.toml` con tu editor (`nano config.toml`) y, si todavía no tienes
una sección `[voice]`, agrégala al final. Con estos valores (que son los mismos
que usa Cosmo por defecto) funciona con lo que descargaste en el paso 5:

```toml
[voice]
# Interruptor general. false = Cosmo queda solo de texto (apaga los avisos).
enabled = true

# true = puedes hablarle por micrófono (botón 🎤 o atajo).
input_enabled = true

# true = Cosmo lee sus respuestas en voz alta (botón "Voz" para silenciarlo).
output_enabled = true

# Atajo para hablar: mantenlo oprimido y suéltalo para terminar.
# Deja hotkey = "" si no quieres atajo.
hotkey = "ctrl+alt+v"

# Modelo de faster-whisper: "tiny", "base", "small", "medium" o "large-v3".
whisper_model = "base"
whisper_models_dir = "models/whisper"
whisper_language = "es"

# Voz de Piper: ruta al .onnx o solo el nombre (se busca en models/piper/).
piper_voice = "models/piper/es_MX-claude-high.onnx"
# Velocidad: 1.0 normal, 0.8 más lento, 1.2 más rápido (entre 0.5 y 2.0).
piper_speed = 1.0
```

Guarda el archivo (`Ctrl+O`, Enter, `Ctrl+X` en `nano`).

| Opción en `[voice]` | Qué hace | Valor por defecto |
|---|---|---|
| `enabled` | Prende o apaga toda la voz (`false` = solo texto) | `true` |
| `input_enabled` | Permite hablarle por micrófono | `true` |
| `output_enabled` | Permite que Cosmo lea sus respuestas | `true` |
| `hotkey` | Atajo para mantener oprimido y hablar (`""` lo desactiva) | `"ctrl+alt+v"` |
| `whisper_model` | Tamaño del modelo de faster-whisper | `"base"` |
| `whisper_models_dir` | Carpeta de los modelos de faster-whisper | `"models/whisper"` |
| `whisper_language` | Idioma del audio (`"es"` o `"auto"`) | `"es"` |
| `whisper_device` | Dónde corre Whisper: `"cpu"` o `"cuda"` | `"cpu"` |
| `whisper_compute_type` | Precisión: `"int8"` gasta menos memoria en CPU | `"int8"` |
| `piper_voice` | Ruta o nombre de la voz de Piper | `"models/piper/es_MX-claude-high.onnx"` |
| `piper_speed` | Velocidad de la voz (0.5 a 2.0) | `1.0` |

Si algo en `[voice]` está mal escrito, Cosmo no se cae: usa el valor por defecto
y muestra un aviso en la ventana que empieza con `Aviso:`.

¿No quieres voz? Escribe `enabled = false` debajo de `[voice]` y reinicia Cosmo.
El chat de texto funciona igual que en la etapa 1.

### Paso 7. Revisa que tu micrófono funcione en Linux Mint

Antes de probar a Cosmo, comprueba que el sistema escucha tu micrófono:

1. Abre el **Menú** y entra a **Sonido** (o **Configuración del sistema** →
   **Sonido**).
2. En la pestaña **Entrada**, elige tu micrófono en la lista de dispositivos.
3. Habla normal: la barra de nivel debe moverse. Si no se mueve, sube el
   volumen de entrada o elige otro micrófono en la lista.
4. Cierra la ventana de Sonido.

En Linux Mint normalmente no hay que dar permisos especiales para el micrófono.
Si usas `pavucontrol` (Mezclador de volumen), revisa que Cosmo no quede
silenciado cuando arranque.

### Paso 8. Arranca Cosmo

```bash
.venv/bin/python main.py
```

(o `.venv/bin/python -m cosmo`). Se abre la ventana de Cosmo. Ahí ya deben
aparecer el botón **🎤 Hablar** al lado de **Enviar** y el botón **🔊 Voz: sí**
abajo a la derecha.

Si ves avisos que empiezan con `Aviso:` sobre la voz, léelos: te dicen qué falta
(por ejemplo, descargar el modelo o instalar `libportaudio2`). El chat de texto
funciona igual.

### Paso 9. (Opcional) Abre Cosmo desde el menú de aplicaciones

Mira la sección "Abrir Cosmo desde el menú de aplicaciones" más abajo. Después de
actualizar a la etapa 2 conviene repetir `bash instalar_cosmo.sh` solo si
cambiaste la carpeta de Cosmo; si no, el acceso del menú sigue sirviendo.

## Cómo probar la etapa 2 (voz) en tu Linux

Marca cada punto:

- [ ] Al arrancar se ve el botón **🎤 Hablar** al lado de **Enviar** y el botón
      **🔊 Voz: sí** abajo a la derecha.
- [ ] Sin avisos de voz al abrir (si aparece un `Aviso:`, léelo y corrige lo que
      dice antes de seguir).
- [ ] Haz clic en **🎤 Hablar**. El botón cambia a **⏹ Detener** y abajo dice
      "Te escucho…". Di algo como "hola Cosmo, ¿qué más?" y haz clic en
      **⏹ Detener**.
- [ ] Mientras dice "Pasando tu voz a texto…" espera un momento (la primera vez
      puede tardar unos segundos más porque carga el modelo).
- [ ] Tu frase aparece en el chat como **Tú: …**, igual que si la hubieras
      escrito, y Cosmo contesta por escrito.
- [ ] Si **🔊 Voz: sí** está activado, Cosmo lee la respuesta en voz alta por
      los parlantes o audífonos.
- [ ] Mantén oprimido **Ctrl+Alt+V** desde otra app (el navegador, por ejemplo),
      di algo y suéltalo: la ventana de Cosmo aparece, graba mientras tienes
      oprimido el atajo y envía al soltarlo.
- [ ] Haz clic en **🔊 Voz: sí** para que quede **🔇 Voz: no**. Pregúntale algo:
      Cosmo contesta por escrito pero **no** lo lee. Vuelve a activarla y la
      siguiente respuesta sí se oye.
- [ ] Si empiezas a grabar mientras Cosmo está hablando, la voz se calla.
- [ ] Apaga y prende el micrófono (o desconéctalo) y pulsa **🎤 Hablar**: debe
      aparecer un `Aviso:` claro y la app no se cierra. El chat de texto sigue
      funcionando.
- [ ] (Opcional) Cambia `enabled = false` en `[voice]`, cierra Cosmo de verdad
      (bandeja → **Salir**) y ábrelo otra vez: ya no salen los botones de voz y
      todo funciona por texto. Vuelve a poner `enabled = true`.
- [ ] (Opcional) Borra o mueve `models/piper/es_MX-claude-high.onnx` y arranca:
      Cosmo avisa que no encontró la voz de Piper y dice cómo descargarla.
      Recupérala con `bash descargar_voz.sh`.

Lo que **no** se pudo probar en la nube y queda para tu PC: el micrófono real,
los parlantes reales y la voz con tu acento. En la nube se probó con las
librerías reales: se descargaron los modelos con `descargar_voz.sh`, Piper
generó audio en español y faster-whisper transcribió ese audio correctamente.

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

4. Cierra la terminal. Tu `config.toml`, tus modelos y tus conversaciones no se
   borran.

## Cómo actualizar tu copia local de Cosmo

Cuando haya cambios nuevos en GitHub (por ejemplo, la etapa 2 con la voz):

1. Abre la terminal.
2. Entra a la carpeta de Cosmo: `cd ~/cosmo` (o la tuya).
3. Descarga los cambios:

   ```bash
   git pull origin main
   ```

4. Instala las librerías nuevas del sistema (la de sonido, PortAudio):

   ```bash
   sudo apt install -y libportaudio2 portaudio19-dev
   ```

5. Instala los paquetes nuevos de Python (faster-whisper, piper-tts y
   sounddevice):

   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

   Puede tardar varios minutos.

6. Descarga los modelos de voz (solo la primera vez, unos 200 MB en total):

   ```bash
   bash descargar_voz.sh
   ```

7. Abre tu `config.toml` y agrega la sección `[voice]` del paso 6 de la
   instalación (si no la agregas, Cosmo usa esos mismos valores por defecto).
   Tu llave, tus colores de `[ui]` y tu atajo de `[app]` no se tocan con
   `git pull`.

8. Cierra Cosmo de verdad desde la bandeja (**Salir**) y vuelve a abrirlo, ya sea
   con `.venv/bin/python main.py` o desde el menú de aplicaciones.

9. Si no quieres la voz, pon `enabled = false` en `[voice]`. Si ya tenías el
   acceso en el menú, no hace falta repetirlo (salvo que hayas movido la
   carpeta).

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

Corren sin pantalla (Qt en modo `offscreen`), sin micrófono ni parlantes reales
y sin gastar la API:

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
- `tests/test_voice_config.py`: sección `[voice]`, valores por defecto, todas
  las opciones, booleanos fáciles (`"sí"`/`"no"`), atajo vacío y valores
  inválidos con aviso en español y valor por defecto.
- `tests/test_voice.py`: motor de voz con micrófono, transcripción y voz
  simulados: grabar → transcribir → hablar, errores claros cuando falta
  sounddevice / faster-whisper / Piper / el modelo / el micrófono, detección de
  modelos descargados y síntesis simulada de Piper.
- `tests/test_voice_ui.py`: ventana real de Qt sin pantalla con la voz simulada:
  botón 🎤, flujo completo (tu frase aparece como `Tú:` y se envía al cerebro),
  atajo de mantener oprimido, interruptor de voz para silenciar, "No entendí",
  errores de micrófono/transcripción/voz como aviso sin caerse, voz apagada sin
  botones, y cancelar la grabación al cerrar.
- `tests/test_brain.py`: los SDK reales de **google-genai** y **openai** hablando
  por HTTP con un servidor local falso (roles del historial, personalidad,
  encabezado de la llave, respuesta por pedazos, errores 401/429/red).
- `tests/test_hotkey.py`: conversión y validación del atajo, error claro cuando
  no hay pantalla, y atajo del micrófono con apretar/soltar.
- `tests/test_chat_window.py`: ventana real de Qt en modo sin pantalla: saludo,
  respuesta palabra por palabra, historial acumulado, error como aviso, aviso por
  llave faltante, esconderse en la bandeja, no interpretar el texto como HTML y
  que la ventana aplique los colores, la letra, la transparencia y el tamaño de
  `[ui]` y muestre sus avisos.
- `tests/test_app.py`: arranque completo aunque no haya bandeja, atajo ni voz.

Si te faltan las librerías gráficas del paso 2, las pruebas de interfaz se saltan
solas y el resto corre igual.

En la nube también se probó la app real sobre una pantalla X11 virtual (Xvfb):
arrancó, se vio la ventana "Cosmo" y el atajo **Ctrl+Espacio** real la escondió y
la volvió a mostrar. Para la voz se usaron las librerías reales: el script
`descargar_voz.sh` bajó los modelos, Piper generó audio en español y
faster-whisper transcribió ese audio. El atajo del micrófono con apretar/soltar
también se probó sobre Xvfb.

Lo que **no** se pudo probar en la nube y queda para tu PC: cómo se ve la ventana
en tu escritorio, el ícono de la bandeja en tu panel, el atajo con tu teclado
físico, una conversación con Gemini usando tu llave real, tu micrófono real y
tus parlantes reales.

## Problemas comunes (Linux)

### De la ventana, la bandeja y el cerebro

- **Ctrl+Espacio no hace nada.** Otra app o el cambiador de idioma del sistema ya
  usa ese atajo. Abre `config.toml` y cambia la línea en `[app]`, por ejemplo:
  `hotkey = "ctrl+alt+c"`. Reinicia Cosmo.
- **Estás en Wayland.** El atajo global puede no funcionar. En la pantalla de
  inicio de sesión elige "Ubuntu on Xorg" (o la sesión X11 que tengas; en Linux
  Mint lo normal es X11) o usa el ícono de la bandeja para abrir la ventana.
- **No aparece el ícono de la bandeja.** Instala las librerías del paso 2 y
  reinicia. La ventana te avisa con un "Aviso:" si no pudo mostrarlo.
- **"La API rechazó la llave".** Copia de nuevo la llave completa en `config.toml`
  y revisa que sea de Gemini (empieza por `AIza...`).
- **"Me pasé del límite gratuito por ahora".** Gemini gratis tiene límites por
  minuto y por día. Espera un momento, o cambia a otro proveedor en `config.toml`.
- **"No pude conectarme con el cerebro".** Revisa tu internet.

### De la voz (etapa 2)

- **No veo los botones 🎤 Hablar ni 🔊 Voz.** Revisa que en `config.toml` estén
  `enabled = true` e `input_enabled = true` (para el micrófono) u
  `output_enabled = true` (para la voz), debajo de `[voice]`. Después cierra
  Cosmo de verdad (bandeja → **Salir**) y ábrelo otra vez.
- **Aviso: "Falta la librería de audio (sounddevice / PortAudio)".** Falta
  PortAudio o los paquetes de Python. Ejecuta:

  ```bash
  sudo apt install -y libportaudio2 portaudio19-dev
  .venv/bin/pip install -r requirements.txt
  ```

  y vuelve a abrir Cosmo.
- **Aviso: "No encontré un micrófono disponible".** Revisa en **Sonido** →
  **Entrada** que tu micrófono aparezca y esté encendido. Si es USB, desconéctalo
  y conéctalo otra vez. En portátiles a veces hay una tecla o un interruptor que
  apaga el micrófono.
- **Aviso: "No pude abrir el micrófono".** Otra app lo puede estar usando
  (navegador con una videollamada, Zoom, Discord, OBS). Ciérrala o revisa el
  mezclador de volumen. Conecta el micrófono y prueba de nuevo.
- **Quiero probar mi micrófono por fuera de Cosmo.** Instala `alsa-utils` si no
  lo tienes (`sudo apt install alsa-utils`) y ejecuta:

  ```bash
  arecord -d 3 /tmp/prueba.wav && aplay /tmp/prueba.wav
  ```

  Habla 3 segundos; si te escuchas, el micrófono funciona.
- **Aviso: "Todavía no está descargado el modelo … de faster-whisper".** Ejecuta
  `bash descargar_voz.sh` en la carpeta de Cosmo (necesita internet). Si pusiste
  otro `whisper_model` en `config.toml`, descarga ese mismo nombre:
  `bash descargar_voz.sh small` y pon `whisper_model = "small"`.
- **Aviso: "No encontré la voz de Piper en …".** Ejecuta `bash descargar_voz.sh`
  o corrige `piper_voice` en `config.toml`. El script te imprime la ruta exacta
  que debes poner. Si escribes solo el nombre (por ejemplo
  `piper_voice = "es_MX-claude-high"`), Cosmo la busca en `models/piper/`.
- **"No pude cargar el modelo …"** o **"No pude cargar la voz de Piper …".** La
  descarga quedó incompleta o se dañó. Vuelve a descargarla: borra la carpeta
  `models/whisper/base` (o el archivo `.onnx` que falla) y ejecuta
  `bash descargar_voz.sh` otra vez.
- **Aviso: "No pude reproducir la voz de Cosmo".** Revisa que los parlantes o
  audífonos estén conectados, que el volumen no esté en cero y que la salida
  correcta esté elegida en **Sonido** → **Salida**. Prueba con otro audio
  cualquiera para confirmar que se oye.
- **No entiende lo que digo.** Habla más cerca del micrófono y con menos ruido.
  La primera vez tarda un poco más porque carga el modelo. Si sigue fallando,
  descarga el modelo más grande (`bash descargar_voz.sh small`) y pon
  `whisper_model = "small"` en `config.toml`.
- **Va lento o se congela al transcribir.** En computadores sin mucha memoria o
  con procesador sencillo, usa `whisper_model = "base"` o `"tiny"` (más rápido).
  El primer uso es el más lento porque carga el modelo en memoria.
- **Ctrl+Alt+V no hace nada.** Otra app puede estar usando ese atajo. En
  `config.toml` cambia `hotkey` debajo de `[voice]`, por ejemplo a
  `hotkey = "ctrl+alt+m"` o `hotkey = "f9"`, y reinicia Cosmo. Mientras tanto,
  usa el botón **🎤 Hablar** de la ventana. Ojo: el atajo de `[app]` (mostrar u
  ocultar) y el de `[voice]` (hablar) son dos cosas distintas.
- **El atajo del micrófono no funciona en Wayland.** Cambia a una sesión X11 o
  usa el botón **🎤 Hablar**.
- **No quiero voz.** En `config.toml`, debajo de `[voice]`, pon
  `enabled = false` y reinicia Cosmo.

## Windows (para después)

El código ya separa lo que cambia según el sistema, pero **en Windows no se ha
probado**. Los puntos marcados con `TODO_WINDOWS` en el código son:

- Atajo global: `cosmo/hotkey.py` usa `pynput` en Windows (`requirements.txt` lo
  instala solo fuera de Linux). Falta confirmar que Ctrl+Espacio llegue con la
  ventana escondida y con la app en segundo plano, y que el atajo del micrófono
  (mantener oprimido) funcione igual que en Linux.
- Voz: `sounddevice`, `faster-whisper` y `piper-tts` también existen para
  Windows, pero **no se han probado** ahí. En Windows puede que `sounddevice`
  necesite instalar el instalador de PortAudio aparte; queda pendiente de
  confirmar.
- Bandeja: `pystray` funciona en Windows sin librerías extra (no hay que instalar
  GTK).
- Instalación: `py -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`
  y `.venv\Scripts\python main.py`.
- Pendiente para esa etapa: que arranque solo al iniciar sesión (acceso directo en
  la carpeta de Inicio) y el ícono `.ico`.

## Privacidad

- Lo que escribes en el chat (y lo que dices por micrófono, ya pasado a texto) se
  envía al proveedor de IA que elijas (Gemini por defecto) para que te responda.
- **El audio nunca sale de tu computador**: la grabación del micrófono se pasa a
  texto con faster-whisper en tu propio equipo y la voz se genera con Piper
  también en tu equipo. Cosmo no guarda grabaciones en disco.
- Los modelos de voz se descargan una vez desde Hugging Face (faster-whisper y
  las voces oficiales de Piper) y después se usan sin internet.
- No se guarda nada más en disco todavía: la memoria llega en la etapa 3.
- `config.toml` con tu llave está en `.gitignore`. No lo subas nunca.

## Carpeta `legacy/`

Ahí está el prototipo viejo de Cosmo (Flask + Hugging Face) tal como estaba, sin
cambios: `legacy/cosmo.py` y `legacy/requirements.txt`. No se usa en la app nueva;
solo se conserva como referencia.
