@echo off
setlocal EnableExtensions

cd /d "%~dp0"

set "SPEC_FILE=HATElove_optimizator.spec"
set "EXE_NAME=HATElove_optimizator.exe"
set "DIST_DIR=E:\Tools"
set "EXE_OUT=%DIST_DIR%\%EXE_NAME%"
set "ZIP_DIR=%~dp0dist"
set "ZIP_OUT=%ZIP_DIR%\HATElove_optimizator.zip"

echo ========================================================
echo   Building %EXE_NAME% from %SPEC_FILE%
echo ========================================================
echo.

if not exist "%SPEC_FILE%" (
    echo [ERROR] Spec file not found: %SPEC_FILE%
    echo Folder: %~dp0
    echo.
    pause
    exit /b 1
)

for %%S in ("pz_optimizer.py" "afterlight_launcher.py") do (
    if not exist %%S (
        echo [ERROR] Script not found: %%~S
        echo Folder: %~dp0
        echo.
        pause
        exit /b 1
    )
)

set "MISSING=0"
for %%F in ("ReShade_Setup_6.8.0.exe" "valentin_shader.ini" "raccoon.png" "app.ico" "fm02qaupic3.webp" "viewpoint-live.properties" "launcher_assets") do (
    if not exist %%F (
        echo [MISSING] Resource not found: %%~F
        set "MISSING=1"
    )
)
if "%MISSING%"=="1" (
    echo.
    echo [ERROR] Build stopped: missing files from .spec datas.
    echo.
    pause
    exit /b 1
)

set "PY_CMD=python"
where python >nul 2>&1
if errorlevel 1 (
    where py >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python not found in PATH.
        echo.
        pause
        exit /b 1
    )
    set "PY_CMD=py"
)

echo [1/3] Closing running %EXE_NAME%...
taskkill /F /IM "%EXE_NAME%" >nul 2>&1
timeout /t 1 /nobreak >nul

if not exist "%DIST_DIR%" mkdir "%DIST_DIR%"
echo [2/3] Running PyInstaller...
echo.
%PY_CMD% -m PyInstaller --noconfirm --clean --distpath "%DIST_DIR%" "%SPEC_FILE%"
if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller failed! See output above.
    echo.
    pause
    exit /b 1
)

echo.
echo [3/3] Creating ZIP archive...
if not exist "%ZIP_DIR%" mkdir "%ZIP_DIR%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path $env:EXE_OUT -DestinationPath $env:ZIP_OUT -Force"
if errorlevel 1 (
    echo [WARNING] EXE built, but ZIP creation failed.
)

echo.
echo ========================================================
echo   DONE!
echo   EXE: %EXE_OUT%
echo   ZIP: %ZIP_OUT%
echo ========================================================
echo.
pause
endlocal