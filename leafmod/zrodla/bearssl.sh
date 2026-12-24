#!/bin/sh
# BearSSL 0.6 (MIT, Thomas Pornin) dla programów na kartę: biblioteka statyczna SH-4 bez systemu
# (kompilacja jak w mkpe.py). Źródła z archiwum Ubuntu (ta sama wersja co bearssl.org), sprawdzane sha256.
# Wynik: zewn/libbearssl-ce.a i zewn/bearssl-0.6/inc (nagłówki). Pliki zewn/ nie są w repozytorium.
set -e
TU=$(cd "$(dirname "$0")" && pwd); Z="$TU/zewn"; mkdir -p "$Z"
TAR=bearssl_0.6+dfsg.1.orig.tar.xz
SHA=102a625bd8f6155260867a50c508df8d8c3f796985dd744df1a68e5cd1a79004
if [ ! -d "$Z/bearssl-0.6" ]; then
  [ -f "$Z/$TAR" ] || curl -fsSL -o "$Z/$TAR" "http://archive.ubuntu.com/ubuntu/pool/universe/b/bearssl/$TAR"
  echo "$SHA  $Z/$TAR" | sha256sum -c - >/dev/null
  tar xf "$Z/$TAR" -C "$Z"
fi
B="$Z/bearssl-0.6"; O="$Z/obj-ce"; rm -rf "$O"; mkdir -p "$O"
CF="-O2 -m4 -ml -ffreestanding -fno-pic -fno-pie -nostdlib -fno-builtin -fno-stack-protector
 -fno-asynchronous-unwind-tables -fshort-wchar -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -DBR_USE_URANDOM=0 -DBR_USE_UNIX_TIME=0 -DBR_USE_GETENTROPY=0
 -DBR_RDRAND=0 -DBR_USE_WIN32_RAND=0 -DBR_USE_WIN32_TIME=0 -I$B/inc -I$B/src"
for f in "$B"/src/*/*.c; do
  sh4-linux-gnu-gcc $CF -c "$f" -o "$O/$(basename "$f" .c).o"
done
rm -f "$Z/libbearssl-ce.a"; sh4-linux-gnu-ar rcs "$Z/libbearssl-ce.a" "$O"/*.o
echo "zewn/libbearssl-ce.a: $(ls "$O" | wc -l) obiektów"
