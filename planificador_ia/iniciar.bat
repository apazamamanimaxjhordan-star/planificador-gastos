@echo off
setlocal EnableExtensions
title Planificador Inteligente de Gastos
cd /d "%~dp0"

rem ==========================================================
rem  Lanzador del Planificador: doble clic y listo.
rem  1. Si la app ya esta abierta, solo abre el navegador.
rem  2. Busca Python 3.10+ (y ofrece instalarlo con winget).
rem  3. Crea un entorno propio en .venv la primera vez.
rem  4. Instala dependencias solo si requirements.txt cambio.
rem  5. Arranca la app y abre el navegador.
rem  Variables opcionales: PORT (8501 por defecto), NO_BROWSER=1
rem ==========================================================

if not defined PORT set "PORT=8501"
set "URL=http://localhost:%PORT%"
set "VPY=%~dp0.venv\Scripts\python.exe"

netstat -ano | findstr /r /c:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
    echo La app ya esta abierta en %URL%
    if not defined NO_BROWSER start "" "%URL%"
    exit /b 0
)

rem --- Entorno virtual (se recrea si la carpeta se movio) ---
if exist "%VPY%" (
    "%VPY%" -c "import sys" >nul 2>nul
    if errorlevel 1 (
        echo El entorno anterior no funciona; se creara de nuevo...
        rmdir /s /q .venv
    )
)
if exist "%VPY%" goto dependencias

call :buscar_python
if not defined PY (
    echo No se encontro Python 3.10 o superior en este equipo.
    where winget >nul 2>nul
    if errorlevel 1 goto sin_python
    choice /c SN /m "Quieres instalar Python 3.12 automaticamente"
    if errorlevel 2 goto sin_python
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    call :buscar_python
)
if not defined PY goto sin_python

echo Preparando la app por primera vez, espera un momento...
"%PY%" -m venv .venv
if errorlevel 1 goto error

:dependencias
fc /b requirements.txt .venv\requirements.instalado >nul 2>nul
if errorlevel 1 (
    echo Instalando dependencias, puede tardar unos minutos...
    "%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt
    if errorlevel 1 goto error
    copy /y requirements.txt .venv\requirements.instalado >nul
)

echo.
echo   Planificador listo en %URL%
echo   Deja esta ventana abierta mientras usas la app. Cierrala para salir.
echo.
if not defined NO_BROWSER start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 4; Start-Process '%URL%'"
"%VPY%" -m streamlit run app.py --server.port %PORT% --server.headless true --browser.gatherUsageStats false
exit /b 0

rem --- Subrutinas -------------------------------------------
:buscar_python
set "PY="
call :probar python
call :probar py
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do call :probar "%%~D\python.exe"
exit /b 0

:probar
if defined PY exit /b 0
"%~1" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%~1"
exit /b 0

:sin_python
echo.
echo Instala Python desde https://www.python.org/downloads/
echo marcando la casilla "Add Python to PATH", y vuelve a abrir este archivo.
pause
exit /b 1

:error
echo.
echo Ocurrio un error. Revisa los mensajes de arriba.
pause
exit /b 1
