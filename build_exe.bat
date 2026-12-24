@echo off
setlocal EnableExtensions

cd /d "%~dp0"

set "SPEC_FILE=HATElove_optimizator.spec"
set "VER_FILE=version_info.txt"
set "EXE_NAME=HATElove_optimizator.exe"
set "DIST_DIR=E:\Tools"
set "EXE_OUT=%DIST_DIR%\%EXE_NAME%"
set "ZIP_DIR=%~dp0dist"
set "ZIP_OUT=%ZIP_DIR%\HATElove_optimizator.zip"

echo ========================================================
echo   Building %EXE_NAME% from %SPEC_FILE% (NO UPX + AutoVersion)
echo ========================================================
echo.

for %%F in ("%SPEC_FILE%" "%VER_FILE%" "pz_optimizer.py" "afterlight_launcher.py") do (
    if not exist %%F (
        echo [ERROR] Required file not found: %%~F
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

echo [1/5] Syncing %VER_FILE% with APP_VERSION from pz_optimizer.py...
%PY_CMD% -c "import re; s=open('pz_optimizer.py',encoding='utf-8').read(); m=re.search(r'APP_VERSION\s*=\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]',s); assert m, 'APP_VERSION not found'; p=(re.findall(r'\d+',m.group(1))+['0','0','0','0'])[:4]; vt=', '.join(p); vs='.'.join(p); vi=open('version_info.txt',encoding='utf-8').read(); vi=re.sub(r'(filevers|prodvers)=\([^)]*\)',r'\g<1>=('+vt+')',vi); vi=re.sub(r'(FileVersion|ProductVersion)(\x27,\s*\x27)[^\x27]*',r'\g<1>\g<2>'+vs,vi); open('version_info.txt','w',encoding='utf-8').write(vi); print('      Version set to:', vs)"
if errorlevel 1 (
    echo [ERROR] Failed to sync version_info.txt!
    pause
    exit /b 1
)

echo [2/5] Closing running %EXE_NAME%...
taskkill /F /IM "%EXE_NAME%" >nul 2>&1
timeout /t 1 /nobreak >nul

if exist "%~dp0build" rmdir /s /q "%~dp0build"
if not exist "%DIST_DIR%" mkdir "%DIST_DIR%"

echo [3/5] Running PyInstaller (no UPX)...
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
echo [4/5] Creating ZIP archive for browser downloads...
if not exist "%ZIP_DIR%" mkdir "%ZIP_DIR%"
if exist "%ZIP_OUT%" del /f /q "%ZIP_OUT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path $env:EXE_OUT -DestinationPath $env:ZIP_OUT -Force"
if errorlevel 1 (
    echo [WARNING] EXE built, but ZIP creation failed.
)

echo.
echo [5/5] SHA-256 checksums:
powershell -NoProfile -Command "Write-Host ('EXE: ' + (Get-FileHash -Algorithm SHA256 $env:EXE_OUT).Hash)"
if exist "%ZIP_OUT%" (
    powershell -NoProfile -Command "Write-Host ('ZIP: ' + (Get-FileHash -Algorithm SHA256 $env:ZIP_OUT).Hash)"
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
