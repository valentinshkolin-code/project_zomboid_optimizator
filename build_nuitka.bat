@echo off
setlocal EnableExtensions

cd /d "%~dp0"

set "VER_FILE=version_info.txt"
set "EXE_NAME=HATElove_optimizator.exe"
set "DIST_DIR=E:\Tools"
set "EXE_OUT=%DIST_DIR%\%EXE_NAME%"
set "ZIP_DIR=%~dp0dist"
set "ZIP_OUT=%ZIP_DIR%\HATElove_optimizator.zip"

echo ========================================================
echo   Building %EXE_NAME% with Nuitka (Low-AV + AutoVersion)
echo ========================================================
echo.

for %%F in ("pz_optimizer.py" "afterlight_launcher.py") do (
    if not exist %%F (
        echo [ERROR] Required file not found: %%~F
        echo Folder: %~dp0
        echo.
        pause
        exit /b 1
    )
)

set "MISSING=0"
for %%F in ("valentin_shader.ini" "raccoon.png" "app.ico" "fm02qaupic3.webp" "viewpoint-live.properties" "PzoptProbe.class" "launcher_assets") do (
    if not exist %%F (
        echo [MISSING] Resource not found: %%~F
        set "MISSING=1"
    )
)
if "%MISSING%"=="1" (
    echo.
    echo [ERROR] Build stopped: missing resource files.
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

echo [1/6] Checking Nuitka...
%PY_CMD% -c "import nuitka" >nul 2>&1
if errorlevel 1 (
    echo       Installing nuitka, ordered-set...
    %PY_CMD% -m pip install --upgrade nuitka ordered-set
    if errorlevel 1 (
        echo [ERROR] Failed to install Nuitka!
        pause
        exit /b 1
    )
)

set "COMPILER_FLAG="
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if exist "%VSWHERE%" (
    for /f "usebackq delims=" %%I in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2^>nul`) do (
        if not "%%I"=="" set "COMPILER_FLAG=--msvc=latest"
    )
)
if defined COMPILER_FLAG (
    echo [COMPILER] Microsoft Visual C++ detected -- using --msvc=latest
) else (
    echo [COMPILER] MSVC not found -- using MinGW64 + --onefile-no-compression
)

echo [2/6] Reading APP_VERSION and syncing %VER_FILE%...
for /f "delims=" %%V in ('%PY_CMD% -c "import re; s=open('pz_optimizer.py',encoding='utf-8').read(); m=re.search(r'APP_VERSION\s*=\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]',s); assert m; p=(re.findall(r'\d+',m.group(1))+['0','0','0','0'])[:4]; print('.'.join(p))"') do set "VER_4=%%V"
if "%VER_4%"=="" (
    echo [ERROR] Failed to read APP_VERSION from pz_optimizer.py!
    pause
    exit /b 1
)
echo       Version: %VER_4%
if exist "%VER_FILE%" (
    %PY_CMD% -c "import re; vs='%VER_4%'; vt=', '.join(vs.split('.')); vi=open('version_info.txt',encoding='utf-8').read(); vi=re.sub(r'(filevers|prodvers)=\([^)]*\)',r'\g<1>=('+vt+')',vi); vi=re.sub(r'(FileVersion|ProductVersion)(\x27,\s*\x27)[^\x27]*',r'\g<1>\g<2>'+vs,vi); open('version_info.txt','w',encoding='utf-8').write(vi)"
)

echo [3/6] Closing running %EXE_NAME%...
taskkill /F /IM "%EXE_NAME%" >nul 2>&1
timeout /t 1 /nobreak >nul

if not exist "%DIST_DIR%" mkdir "%DIST_DIR%"

echo [4/6] Running Nuitka build...
echo.
%PY_CMD% -m nuitka ^
    --onefile ^
    --onefile-no-compression ^
    %COMPILER_FLAG% ^
    --assume-yes-for-downloads ^
    --remove-output ^
    --windows-console-mode=disable ^
    --enable-plugin=pyside6 ^
    --include-qt-plugins=imageformats ^
    --include-module=afterlight_launcher ^
    --include-package=certifi ^
    --include-package-data=certifi ^
    --include-data-file=valentin_shader.ini=valentin_shader.ini ^
    --include-data-file=raccoon.png=raccoon.png ^
    --include-data-file=app.ico=app.ico ^
    --include-data-file=fm02qaupic3.webp=fm02qaupic3.webp ^
    --include-data-file=viewpoint-live.properties=viewpoint-live.properties ^
    --include-data-file=PzoptProbe.class=PzoptProbe.class ^
    --include-data-dir=launcher_assets=launcher_assets ^
    --windows-icon-from-ico=app.ico ^
    --company-name="HATElove" ^
    --product-name="HATElove Optimizator" ^
    --file-version="%VER_4%" ^
    --product-version="%VER_4%" ^
    --file-description="HATElove Optimizator and AFTERLIGHT Launcher for Project Zomboid" ^
    --copyright="Copyright (C) 2026 HATElove" ^
    --onefile-tempdir-spec="{CACHE_DIR}\HATElove_optimizator\{VERSION}" ^
    --output-dir="%DIST_DIR%" ^
    --output-filename="%EXE_NAME%" ^
    pz_optimizer.py

if errorlevel 1 (
    echo.
    echo [ERROR] Nuitka build failed! See output above.
    echo.
    pause
    exit /b 1
)

echo.
echo [5/6] Creating ZIP archive for browser downloads...
if not exist "%ZIP_DIR%" mkdir "%ZIP_DIR%"
if exist "%ZIP_OUT%" del /f /q "%ZIP_OUT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path $env:EXE_OUT -DestinationPath $env:ZIP_OUT -Force"
if errorlevel 1 (
    echo [WARNING] EXE built, but ZIP creation failed.
)

echo.
echo [6/6] SHA-256 checksums:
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