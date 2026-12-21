#!/usr/bin/env bash
# Construye el ejecutable para el sistema operativo en el que lo corras (macOS o Linux).
set -e
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
python3 -m PyInstaller --noconfirm --clean --onefile --windowed --hidden-import PIL._tkinter_finder --name UCV_RockFluid app_ucv.py
echo "LISTO: ejecutable en dist/"
