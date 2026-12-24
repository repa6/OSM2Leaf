#!/bin/sh
# Kompilacja wszystkich programów na kartę do ../zasoby (gcc-sh4-linux-gnu, python3).
# Wynik jest powtarzalny: te same źródła dają bajt w bajt te same pliki co w repozytorium.
# Build all card programs into ../zasoby. Reproducible: same sources, byte-identical files.
set -e
TU=$(cd "$(dirname "$0")" && pwd); Z="$TU/../zasoby"
for x in alerty asystent kanal leafspy modem sonda veup zdarzenie; do
  python3 "$TU/mkpe.py" -o "$Z/dll/wb_$x.dll" "$TU/$x.c"
done
python3 "$TU/mkpe.py" --exe --base 0x10000 --entry WinMainCRTStartup -o "$Z/exe/wblock.exe" "$TU/wblock.c"
(cd "$Z/doom" && sh "$TU/doom/budowa.sh" && mv wb_doom.dll ../dll/)
echo "gotowe / done"
