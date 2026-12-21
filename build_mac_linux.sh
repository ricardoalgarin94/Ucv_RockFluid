#!/usr/bin/env bash
# Construye el ejecutable para el sistema operativo en el que lo corras (macOS o Linux).
# Requiere Python 3.12 (con tkinter).
set -e
python3.12 -m venv .venv_build
./.venv_build/bin/python -m pip install --upgrade pip
./.venv_build/bin/python -m pip install -r requirements.txt
./.venv_build/bin/python -m PyInstaller --noconfirm --clean --onefile --windowed \
  --hidden-import PIL._tkinter_finder \
  --hidden-import scipy._external.array_api_compat.numpy.fft \
  --name UCV_RockFluid app_ucv.py
echo "LISTO: ejecutable en dist/"
