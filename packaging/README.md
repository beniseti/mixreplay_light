# Instaladores para Windows

Genera **tres** instaladores en `packaging\Output` (decisión del usuario, 15 diciembre 2026; antes
eran la app y un complemento de luces aparte):

| Archivo | Qué instala |
|---|---|
| `MixReplay-Completo-Setup-<versión>.exe` | **MixReplay + Mixlight** en `Archivos de programa\MixReplay`: práctica, grabación, nube y luces (con el navegador integrado de Qt). |
| `MixReplay-Setup-<versión>.exe` | **Solo MixReplay**: sin `rkbx_lights` ni QtWebEngine (~150 MB menos). |
| `Mixlight-Setup-<versión>.exe` | **Solo Mixlight** en `Archivos de programa\Mixlight`: lectura en vivo del programa de DJ, motor de luces, servidor local y páginas web, calibración. Al arrancar es Mixlight (nombre, icono con los dos haces naranjas, animación y ventana); sin práctica ni grabación ni la nube de MixReplay. Pide la **misma cuenta** (pantalla de inicio sin nombrar MixReplay). |

**Convivencia** (decisión del usuario): Completo y Solo MixReplay son el mismo programa para Windows
(mismo `AppId`): instalar uno sustituye al otro. Mixlight tiene su propio `AppId`, carpeta y ajustes
(`%APPDATA%\Mixlight`), y puede estar instalado a la vez (pide entrar otra vez en la cuenta).

La **edición** la elige la variable `RKBX_EDITION` (`full`, `mixreplay`, `mixlight`):
`src/rkbx_practice/branding.py` cambia con ella nombre, icono y carpetas. Para probar Mixlight desde
el código: `$env:RKBX_EDITION="mixlight"; python -m rkbx_practice ui`.

## Cómo generarlo (en Windows)

1. Instala **Python 3.11 o más nuevo** (marca «Add python.exe to PATH») e
   **Inno Setup 7** (o 6) (<https://jrsoftware.org/isinfo.php>, gratis).
2. Doble clic en `packaging\build.bat` (o ejecútalo desde una consola en la carpeta del proyecto).
   Crea un entorno `.venv-build`, instala las dependencias y PyInstaller, empaqueta las tres
   ediciones (`packaging\\dist\\<nombre>-<edición>`) y compila los tres instaladores.
3. Prueba el instalador en un PC (o una máquina virtual) sin Python.

## Comprobador del equipo, sin instalar

`packaging\build_check.bat` genera **`Mixlight-Comprobar-mi-equipo.exe`** (un solo archivo de unos 50 MB, en
`packaging\Output`): se abre con doble clic y enseña la ventana «Comprobar mi equipo» de Mixlight, sin cuenta, sin
instalar y sin dejar nada en el PC (`src/rkbx_practice/ui/check_tool.py`). Reconoce el programa de DJ que esté
abierto, también si se abre después. Al acabar, el `.bat` ejecuta `--autotest`, que comprueba que el `.exe` lleva
todo lo que necesita. Sale en español o en inglés según Windows (`--lang es|en` lo fuerza).

Usa las tablas de offsets del servidor y, sin internet, las que lleva dentro: conviene regenerarlo al publicar
versiones nuevas. Es un único `.exe` a pesar de la LGPL de Qt porque quien quiera cambiar Qt puede volver a
generarlo con `check.spec`. Sin firma, SmartScreen avisa igual que con los instaladores.

## Publicar una versión nueva (la app se actualiza sola)

1. Sube `APP_VERSION` en `src/rkbx_practice/branding.py`. Sin un número mayor, nadie recibe la actualización.
2. `packaging\build.bat`.
3. Copia a `cloud/downloads/` del servidor los `.exe` **y sus `.sha256.txt`**. No hay que tocar `.env` ni reiniciar: la web
   ofrece el último de cada edición. Uno sin su suma, o a medio copiar, no se ofrece.

La app instalada pregunta al abrirse (`GET /api/v1/app/latest`), enseña «Actualizar a X» en la cabecera y, al pulsarlo,
descarga el instalador, comprueba su SHA-256 y lo lanza en silencio (`src/rkbx_practice/updates.py`; `[Code]` de `installer.iss`).
Windows pide permiso si se instaló para todos los usuarios; si se dice que no, la app sigue abierta como estaba. El registro de
la última actualización queda en `%APPDATA%\<APP_ID>\updates\update.log`. **La 0.1.0 no sabe actualizarse**: hay que instalar
la 0.2.0 encima a mano, una vez.

## Qué hace cada pieza

- `launcher.py`: arranque del programa. Sin argumentos abre la ventana; sin consola, los
  mensajes van a `%APPDATA%\<APP_ID>\logs\app.log` y un error de arranque sale en una ventana.
- `rkbx_practice.spec` (PyInstaller): el programa en una **carpeta** (no un único .exe: la licencia
  LGPL de Qt/PySide6 exige poder sustituir sus bibliotecas). Se ejecuta una vez por edición
  (`RKBX_EDITION`) y graba la edición con un *runtime hook*. Cada una lleva solo lo suyo: Solo
  MixReplay sin `rkbx_lights` ni QtWebEngine; Solo Mixlight sin la página de revisión, la biblioteca
  de ejemplo, `soundcard` ni el icono de MixReplay; todas sin módulos de Qt que no se usan.
- `installer.iss` (Inno Setup): un solo archivo; `ISCC /DEdition=<edición>` da cada instalador.
  Los `Guid` **no deben cambiar** entre versiones. Al instalar se borra `addons\lights` (el antiguo
  complemento de luces, que taparía al Mixlight incluido).
- `make_icon.py`: iconos (`app.ico` de MixReplay, `app_mixlight.ico` con los dos haces de Mixlight) y los PNG de sus páginas web.

## Dónde guarda las cosas la app instalada

| Qué | Dónde |
|---|---|
| Ajustes propios (`config.local.json`), token de la nube, efectos de luces | `%APPDATA%\<APP_ID>` (`MixReplay` o `Mixlight`) |
| Grabaciones de sesiones (audio y datos) | `Música\<APP_NAME>` (si no hay carpeta Música: `Documentos\<APP_NAME>`) |
| Registro de errores | `%APPDATA%\<APP_ID>\logs\app.log` |

Al desinstalar no se borran ni los ajustes ni las grabaciones.

## Firma del instalador (recomendado)

Sin firma, Windows SmartScreen avisa «Windows protegió su PC». Con un certificado de firma de
código (o Azure Trusted Signing) se firma así antes de publicarlo:

```
signtool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 /a packaging\Output\*.exe
```

## Pendiente de comprobar en real

El .spec de la edición Mixlight se ha empaquetado con PyInstaller en Windows (sin Inno Setup aquí).
Falta compilar los tres instaladores con Inno Setup y probarlos en un PC sin Python.
