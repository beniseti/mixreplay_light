@echo off
rem Genera los tres instaladores en packaging\Output: Completo (MixReplay + Mixlight), Solo MixReplay y Solo Mixlight.
rem Necesita: Python 3.11+ (https://www.python.org) e Inno Setup 7 o 6 (https://jrsoftware.org/isinfo.php).
setlocal
cd /d "%~dp0\.."

if not exist .venv-build (
  py -3 -m venv .venv-build || python -m venv .venv-build || goto :error
)
call .venv-build\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip || goto :error
python -m pip install -e ".[audio,midi]" pyinstaller || goto :error

rem Un empaquetado por edicion (cada uno con lo suyo: ver rkbx_practice.spec)
for %%E in (full mixreplay mixlight) do (
  echo.
  echo === Empaquetando la edicion %%E ===
  python packaging\write_iss_defines.py %%E || goto :error
  set "RKBX_EDITION=%%E"
  pyinstaller --noconfirm --clean packaging\rkbx_practice.spec --distpath packaging\dist --workpath packaging\build\pyi-%%E || goto :error
)
set "RKBX_EDITION="

rem Inno Setup 7 o 6, en Archivos de programa (64 o 32 bits) o en el PATH
set "ISCC="
for %%D in ("%ProgramFiles%\Inno Setup 7" "%ProgramFiles(x86)%\Inno Setup 7" "%ProgramFiles%\Inno Setup 6" "%ProgramFiles(x86)%\Inno Setup 6") do (
  if not defined ISCC if exist "%%~D\ISCC.exe" set "ISCC=%%~D\ISCC.exe"
)
if not defined ISCC for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
if not defined ISCC (
  echo No encuentro Inno Setup ^(7 o 6^). Instalalo desde https://jrsoftware.org/isinfo.php
  goto :error
)
echo Usando "%ISCC%"
for %%E in (full mixreplay mixlight) do (
  "%ISCC%" /DEdition=%%E packaging\installer.iss || goto :error
)
python packaging\write_checksums.py || goto :error

echo.
echo Listo: instaladores y sus .sha256.txt en packaging\Output
exit /b 0

:error
echo.
echo Algo fallo; mira los mensajes de arriba.
exit /b 1
