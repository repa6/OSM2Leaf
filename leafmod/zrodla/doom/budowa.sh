#!/bin/sh
# Budowa doom.exe i wb_doom.dll (QY7, X210ECNI.181). Wymaga sh4-linux-gnu-gcc i mkpe.py (zrodla/).
# doomgeneric: https://github.com/ozkl/doomgeneric, commit e257a09527062bfb986b6e5e0780839b6cbd5b71 (GPL-2.0)
set -e
TU=$(cd "$(dirname "$0")" && pwd)
if [ -z "$DG" ]; then
  [ -d "$TU/doomgeneric" ] || git clone -q https://github.com/ozkl/doomgeneric "$TU/doomgeneric"
  (cd "$TU/doomgeneric" && git checkout -q e257a09527062bfb986b6e5e0780839b6cbd5b71)
  DG=$TU/doomgeneric/doomgeneric
fi
SRC=$(cd "$DG" && ls *.c | grep -v '^doomgeneric_\|i_sdl\|allegro' | sed "s#^#$DG/#")
python3 "$TU/../mkpe.py" --exe --base 0x10000 --entry WinMainCRTStartup -o doom.exe \
  --cflag=-w --cflag=-U_FORTIFY_SOURCE --cflag=-D_FORTIFY_SOURCE=0 --cflag=-DNORMALUNIX --cflag=-D__NO_CTYPE \
  --cflag=-I"$DG" --cflag=-DDOOMGENERIC_RESX=640 --cflag=-DDOOMGENERIC_RESY=400 \
  $SRC "$TU/doomgeneric_qy7.c" "$TU/qy7libc.c" "$TU/qy7_input.c"
python3 "$TU/../mkpe.py" -o wb_doom.dll "$TU/doomstart.c"
