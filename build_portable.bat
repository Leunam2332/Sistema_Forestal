@echo off
chcp 65001 > nul
setlocal EnableDelayedExpansion

echo ============================================================
echo   SISTEMA FORESTAL – Construir version portable (USB)
echo ============================================================
echo.

:: ── 1. Verificar que Python este disponible ─────────────────────────────────
python --version > nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python no encontrado. Instala Python 3.10+ y agrega al PATH.
    pause
    exit /b 1
)

:: ── 2. Instalar / actualizar dependencias ───────────────────────────────────
echo [1/5] Instalando dependencias de Python...
python -m pip install --upgrade pip --quiet
python -m pip install pyinstaller --quiet
python -m pip install -r requirements.txt --quiet
echo       Listo.
echo.

:: ── 3. Limpiar builds anteriores ────────────────────────────────────────────
echo [2/5] Limpiando builds anteriores...
if exist "dist\SistemaForestal" rmdir /s /q "dist\SistemaForestal"
if exist "build\SistemaForestal" rmdir /s /q "build\SistemaForestal"
echo       Listo.
echo.

:: ── 4. Compilar con PyInstaller ─────────────────────────────────────────────
echo [3/5] Compilando el ejecutable (esto puede tardar 3-8 minutos)...
python -m PyInstaller SistemaForestal.spec --noconfirm
if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller fallo. Revisa los mensajes de arriba.
    pause
    exit /b 1
)
echo       Compilacion exitosa.
echo.

:: ── 5. Copiar datos de usuario junto al exe ─────────────────────────────────
echo [4/5] Copiando archivos de datos al directorio portable...

:: datos/ (CSVs de especies, responsables.json, parajes.json)
if exist "datos" (
    xcopy /E /I /Y /Q "datos" "dist\SistemaForestal\datos" > nul
    echo       datos\  copiado.
)

:: Assets/ (imagenes, logos)
if exist "Assets" (
    xcopy /E /I /Y /Q "Assets" "dist\SistemaForestal\Assets" > nul
    echo       Assets\ copiado.
)

:: data\ vacia – la BD se crea nueva al primer arranque (sin estudios previos)
if not exist "dist\SistemaForestal\data" mkdir "dist\SistemaForestal\data"
echo       data\ creado vacio (BD nueva al primer arranque).

echo.

:: ── 6. Crear acceso directo / lanzador en la raiz ───────────────────────────
echo [5/5] Creando lanzador...
(
echo @echo off
echo cd /d "%%~dp0"
echo start "" "%%~dp0SistemaForestal.exe"
) > "dist\SistemaForestal\ABRIR_SISTEMA_FORESTAL.bat"

echo.
echo ============================================================
echo   BUILD COMPLETADO
echo ============================================================
echo.
echo   Carpeta portable: dist\SistemaForestal\
echo.
echo   Para copiar a la USB:
echo     - Copia TODA la carpeta  dist\SistemaForestal\  a la memoria.
echo     - En otro equipo ejecuta  SistemaForestal.exe  (o el .bat).
echo     - NO requiere Python instalado en el equipo destino.
echo.
echo   IMPORTANTE: No muevas el .exe fuera de su carpeta.
echo               Todos los archivos de la carpeta son necesarios.
echo.
pause
