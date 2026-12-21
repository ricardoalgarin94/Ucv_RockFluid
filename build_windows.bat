@echo off
setlocal
cd /d "%~dp0"
title Construyendo UCV RockFluid
echo ==================================================
echo   UCV RockFluid - Creacion del ejecutable e instalador
echo ==================================================
echo.

rem ---- 1. Python 3.12 (version probada; las mas nuevas pueden romper el .exe) ----
set "PY="
py -3.12 --version >nul 2>&1
if not errorlevel 1 set "PY=py -3.12"
if defined PY goto :python_listo
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set PY="%LocalAppData%\Programs\Python\Python312\python.exe"
if defined PY goto :python_listo

echo Python 3.12 no esta instalado. Se instalara automaticamente (solo para tu usuario)...
where winget >nul 2>&1
if errorlevel 1 goto :descarga_directa
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" goto :python_instalado

:descarga_directa
echo Descargando el instalador de Python desde python.org ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile '%TEMP%\python_instalador.exe'"
if not exist "%TEMP%\python_instalador.exe" goto :sin_python
"%TEMP%\python_instalador.exe" /quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_test=0

:python_instalado
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set PY="%LocalAppData%\Programs\Python\Python312\python.exe"
if defined PY goto :python_listo

:sin_python
echo.
echo No se pudo instalar Python 3.12 automaticamente.
echo Instalalo a mano desde https://www.python.org/downloads/release/python-3128/
echo y vuelve a ejecutar este archivo.
pause
exit /b 1

:python_listo
echo Usando Python: %PY%
echo.

rem ---- 2. Entorno limpio (evita mezclar con librerias o PyInstaller antiguos) ----
echo [1/3] Creando entorno limpio e instalando librerias (puede tardar unos minutos)...
if exist ".venv_build" rmdir /s /q ".venv_build"
%PY% -m venv .venv_build
if errorlevel 1 goto :error
".venv_build\Scripts\python.exe" -m pip install --upgrade pip
".venv_build\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error

rem ---- 3. Ejecutable ----
echo.
echo [2/3] Construyendo el ejecutable...
".venv_build\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --hidden-import PIL._tkinter_finder ^
  --hidden-import scipy._external.array_api_compat.numpy.fft ^
  --name UCV_RockFluid app_ucv.py
if errorlevel 1 goto :error

copy /y "dist\UCV_RockFluid.exe" "UCV_RockFluid.exe" >nul

rem ---- 4. Instalador (opcional: solo si Inno Setup 6 esta instalado) ----
echo.
echo [3/3] Instalador con asistente (Inno Setup)...
set "ISCC="
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC goto :sin_inno
"%ISCC%" UCV_RockFluid.iss
if errorlevel 1 goto :error
echo.
echo ==================================================
echo  LISTO.
echo    Instalador (recomendado para enviar): installer\UCV_RockFluid_Setup.exe
echo    Ejecutable suelto (portatil):         UCV_RockFluid.exe
echo ==================================================
explorer "%~dp0installer"
pause
exit /b 0

:sin_inno
echo Inno Setup 6 no esta instalado: se omite el instalador.
echo Para crearlo, instala Inno Setup 6 desde https://jrsoftware.org/isdl.php
echo y vuelve a ejecutar este archivo (o abre UCV_RockFluid.iss y pulsa Compilar).
echo.
echo ==================================================
echo  LISTO.  Ejecutable suelto (portatil): UCV_RockFluid.exe
echo ==================================================
explorer "%~dp0"
pause
exit /b 0

:error
echo.
echo ERROR durante la construccion. Copia los mensajes de arriba para revisarlos.
pause
exit /b 1
