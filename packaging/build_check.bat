@echo off
rem Genera packaging\Output\Mixlight-Comprobar-mi-equipo.exe: un solo archivo que comprueba el equipo sin instalar nada.
rem Necesita Python 3.11+ (https://www.python.org). Al acabar comprueba que el .exe lleva todo lo que necesita.
setlocal
cd /d "%~dp0\.."

if not exist .venv-build (
  py -3 -m venv .venv-build || python -m venv .venv-build || goto :error
  .venv-build\Scripts\python -m pip install -e ".[audio,midi]" pyinstaller || goto :error
)
.venv-build\Scripts\python -m PyInstaller --noconfirm --clean packaging\check.spec --distpath packaging\Output --workpath packaging\build\pyi-check || goto :error

set "RESULT=%TEMP%\mixlight-autotest.json"
if exist "%RESULT%" del "%RESULT%"
start "" /wait packaging\Output\Mixlight-Comprobar-mi-equipo.exe --autotest "%RESULT%"
set "CODE=%ERRORLEVEL%"
if exist "%RESULT%" type "%RESULT%"
echo.
if not "%CODE%"=="0" goto :error
.venv-build\Scripts\python packaging\write_checksums.py || goto :error
echo Listo: packaging\Output\Mixlight-Comprobar-mi-equipo.exe
exit /b 0

:error
echo.
echo Algo fallo; mira los mensajes de arriba.
exit /b 1
