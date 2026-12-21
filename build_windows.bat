@echo off
setlocal
cd /d "%~dp0"
title Construyendo UCV_RockFluid.exe
echo ==================================================
echo   UCV RockFluid - Creacion del ejecutable (.exe)
echo ==================================================
echo.

set "PY="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto :python_listo
python --version >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :python_listo

echo Python no esta instalado. Se instalara automaticamente (Python 3.12, solo para tu usuario)...
where winget >nul 2>&1
if errorlevel 1 goto :descarga_directa
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" goto :python_instalado

:descarga_directa
echo Descargando el instalador de Python desde python.org ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile '%TEMP%\python_instalador.exe'"
if not exist "%TEMP%\python_instalador.exe" goto :sin_python
"%TEMP%\python_instalador.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=0 Include_test=0

:python_instalado
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set PY="%LocalAppData%\Programs\Python\Python312\python.exe"
if defined PY goto :python_listo

:sin_python
echo.
echo No se pudo instalar Python automaticamente.
echo Instalalo a mano desde https://www.python.org/downloads/  (marca "Add Python to PATH")
echo y vuelve a ejecutar este archivo.
pause
exit /b 1

:python_listo
echo Usando Python: %PY%
echo.
echo [1/2] Instalando librerias (puede tardar unos minutos)...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo.
echo [2/2] Construyendo el ejecutable...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --hidden-import PIL._tkinter_finder --name UCV_RockFluid app_ucv.py
if errorlevel 1 goto :error

copy /y "dist\UCV_RockFluid.exe" "UCV_RockFluid.exe" >nul
echo.
echo ==================================================
echo  LISTO.  Archivo generado:  UCV_RockFluid.exe
echo  Envia ese unico archivo: no requiere instalar Python.
echo ==================================================
explorer "%~dp0"
pause
exit /b 0

:error
echo.
echo ERROR durante la construccion. Copia los mensajes de arriba para revisarlos.
pause
exit /b 1
