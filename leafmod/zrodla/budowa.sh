#!/bin/sh
# Kompilacja wszystkich programów na kartę do ../zasoby (gcc-sh4-linux-gnu, python3).
# Wynik jest powtarzalny: te same źródła dają bajt w bajt te same pliki co w repozytorium.
# Build all card programs into ../zasoby. Reproducible: same sources, byte-identical files.
set -e
TU=$(cd "$(dirname "$0")" && pwd); Z="$TU/../zasoby"
for x in alerty asystent kanal leafspy modem obd sonda start veup zdarzenie; do
  python3 "$TU/mkpe.py" -o "$Z/dll/wb_$x.dll" "$TU/$x.c"
done
python3 "$TU/mkpe.py" -o "$Z/dll/wb_logi.dll" "$TU/logi.c" "$TU/mini_libc.c"
# ekran ładowarek z TLS: BearSSL (bearssl.sh pobiera źródła i robi zewn/libbearssl-ce.a)
sh "$TU/bearssl.sh"
python3 "$TU/mkpe.py" -o "$Z/dll/wb_ladowarki.dll" --cflag=-I"$TU/zewn/bearssl-0.6/inc" \
  "$TU/ladowarki.c" "$TU/tls.c" "$TU/mini_libc.c" "$TU/zewn/libbearssl-ce.a"
# certyfikaty główne (tls_ta.h) odtwarza: brssl ta z plików /etc/ssl/certs/<nazwa>.pem:
#   Certum_Trusted_Network_CA Certum_Trusted_Network_CA_2 Certum_Trusted_Root_CA Certum_EC-384_CA
#   DigiCert_Global_Root_G2 DigiCert_Global_Root_G3 ISRG_Root_X1 ISRG_Root_X2 GlobalSign_Root_CA_-_R3
#   GlobalSign_Root_R46 USERTrust_RSA_Certification_Authority USERTrust_ECC_Certification_Authority
#   GTS_Root_R1 GTS_Root_R4 Amazon_Root_CA_1 Sectigo_Public_Server_Authentication_Root_R46
python3 "$TU/mkpe.py" --dllname wbczas.dll $(for f in Init Deinit Open Close Read Write Seek IOControl PowerUp PowerDown; do printf -- "--export WBC_%s " $f; done) -o "$Z/dll/wb_czas.dll" "$TU/czas.c"
python3 "$TU/mkpe.py" --exe --base 0x10000 --entry WinMainCRTStartup -o "$Z/exe/wblock.exe" "$TU/wblock.c"
(cd "$Z/doom" && sh "$TU/doom/budowa.sh" && mv wb_doom.dll ../dll/)
echo "gotowe / done"
