@echo off
setlocal

REM ============================================================
REM  Rubi - Agente local
REM  Lanzador portatil
REM  Abre RUBI.PY directamente con el Python de la venv
REM  Evita problemas de versiones/librerias
REM ============================================================

REM Ruta de la carpeta donde esta este .bat
set "RUBI_DIR=%~dp0"
cd /d "%RUBI_DIR%"
if not defined RUBI_DATA_DIR set "RUBI_DATA_DIR=%RUBI_DIR%estado"

echo.
echo ===============================
echo   Rubi - Agente Local
echo ===============================
echo.

REM ---- Python: entorno virtual local o Python en PATH ----
set "PYTHON_EXE="
if exist "%RUBI_DIR%.venv\Scripts\python.exe" set "PYTHON_EXE=%RUBI_DIR%.venv\Scripts\python.exe"
if not defined PYTHON_EXE if exist "%RUBI_DIR%venv\Scripts\python.exe" set "PYTHON_EXE=%RUBI_DIR%venv\Scripts\python.exe"
if not defined PYTHON_EXE (
    for /f "delims=" %%P in ('where python 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
)

if not exist "%PYTHON_EXE%" (
    echo ERROR: No se encontro el Python de la venv.
    echo Buscado en: %PYTHON_EXE%
    echo.
    echo Asegurate de que el entorno virtual este creado.
    pause
    exit /b 1
)

echo Python: %PYTHON_EXE%
echo.

REM ---- Verificar Ollama ----
where ollama >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Ollama no encontrado en PATH.
    echo Instala Ollama: https://ollama.com
    pause
    exit /b 1
)

curl -s http://127.0.0.1:11434/api/tags >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Ollama no responde en 127.0.0.1:11434
    echo Asegurate de que Ollama este corriendo.
    pause
    exit /b 1
)

echo Ollama detectado y respondiendo.
echo.

REM ---- Verificar modelo ----
set MODEL_EXISTS=0
for /f "tokens=*" %%i in ('curl -s http://127.0.0.1:11434/api/tags ^| findstr /i rubi_agente') do (
    set MODEL_EXISTS=1
)

if "%MODEL_EXISTS%"=="0" (
    echo Creando modelo rubi_agente...
    ollama create rubi_agente -f "%RUBI_DIR%Modelfile.hermes"
    if %errorlevel% neq 0 (
        echo ERROR: No se pudo crear el modelo.
        pause
        exit /b 1
    )
    echo Modelo creado.
) else (
    echo Modelo rubi_agente detectado.
)

echo.
echo Iniciando Rubi...
echo.

"%PYTHON_EXE%" "%RUBI_DIR%rubi.py" %*
