@echo off
REM install.bat - Preparar Rubi para usar en cualquier PC
REM Copia esta carpeta a donde quieras y ejecuta Rubi.bat

setlocal

echo.
echo ===============================
echo   Rubi - Instalador Portable
echo ===============================
echo.

REM Verificar Ollama
where ollama >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Ollama no encontrado en PATH.
    echo Descarga e instala desde: https://ollama.com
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

REM Verificar modelo
set MODEL_EXISTS=0
for /f "tokens=*" %%i in ('curl -s http://127.0.0.1:11434/api/tags ^| findstr /i rubi_agente') do (
    set MODEL_EXISTS=1
)

if "%MODEL_EXISTS%"=="1" (
    echo Modelo rubi_agente detectado. No hace nada.
) else (
    echo Creando modelo rubi_agente...
    ollama create rubi_agente -f "%~dp0Modelfile.hermes"
    if %errorlevel% neq 0 (
        echo ERROR: No se pudo crear el modelo.
        pause
        exit /b 1
    )
    echo Modelo creado correctamente.
)

echo.
echo Listo. Ejecutando Rubi...
echo.
if not defined RUBI_DATA_DIR set "RUBI_DATA_DIR=%~dp0estado"
set "PYTHON_EXE="
if exist "%~dp0.venv\Scripts\python.exe" set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not defined PYTHON_EXE if exist "%~dp0venv\Scripts\python.exe" set "PYTHON_EXE=%~dp0venv\Scripts\python.exe"
if not defined PYTHON_EXE (
    for /f "delims=" %%P in ('where python 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
)
if not defined PYTHON_EXE (
    echo ERROR: No se encontro Python en PATH.
    pause
    exit /b 1
)
"%PYTHON_EXE%" "%~dp0rubi.py"
