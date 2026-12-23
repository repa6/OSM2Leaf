# Testy w emulatorze

[English](../en/emulator.md) · [← README](../../../README.md)

Każda łatka i każdy program są najpierw sprawdzane w
[leaf-hu-emulator](https://github.com/neutrinus/leaf-hu-emulator) (QEMU z modelem radia Clarion QY7,
autor neutrinus). Opis maszyny jest w dokumentacji emulatora (`docs/clarion/clarion-qy7.md`).

## Co jest potrzebne

- zbudowany `qemu-system-sh4` z maszyną `clarion-qy7`,
- **obraz pamięci NOR własnego radia**: nie jest rozpowszechniany i nie należy go publikować,
- obraz karty zbudowany kreatorem (w teście warto użyć nakładki qcow2, żeby nie zmieniać obrazu).

## Uruchomienie

```
qemu-img create -f qcow2 -b karta.img -F raw karta.qcow2
qemu-system-sh4 -M clarion-qy7,wdt=off,paired-card=on,gps=on,gps-lat=50.0617,gps-lon=19.9373 \
  -drive if=pflash,format=qcow2,file=nor.qcow2 \
  -drive if=sd,index=0,format=qcow2,file=karta.qcow2 \
  -nographic -icount shift=2,sleep=off -rtc base=2026-12-22T12:00:00,clock=vm \
  -qmp unix:q.sock,server=on,wait=off -serial file:serial.log -monitor none \
  -plugin .../contrib/plugins/libclarion-dbgprint.so,image=nor.bin,image=karta.img,out=dbg.log
```

`paired-card=on` udaje kartę zablokowaną do tego radia. Radio dochodzi do mapy po mniej więcej minucie.

Przez QMP (`q.sock`) robi się zrzuty ekranu (`screendump`), klawisze (`send-key`) i dotyk.
Klawisze hosta: `M` MAP, `N` MENU, `T` STATUS, `Z` ZERO EMISSION, `O` POWER. Menu serwisowe
na mapie: `M M M O O M`. Przycisków na kierownicy (TALK, niebieski) emulator nie ma; programy spod nich
sprawdza się przez autostart: program kopiuje się na kartę z łatką `auto` jako `WBA.DLL`, a parametry
jako `WBA.TXT`.

## Log `OutputDebugString`

Wtyczka emulatora zapisuje wyjście `OutputDebugString` do pliku. **Uwaga:** fabryczny sterownik SD
wypisuje tam bajty hasła karty. Po teście usuń log i nigdy go nie publikuj; szukając w logu, odfiltruj
linie z hasłem.

## Co sprawdzono w emulatorze (0.6.0)

- normalny rozruch z każdą łatką przycisków i autostartu (.181),
- ekran baterii: podsłuch zdarzeń, wyświetlanie, rejestrator CAN,
- kanał CARWINGS: przejście na listę ulubionych i kliknięcie,
- alerty: autostart, pasek z polskimi znakami,
- DOOM: start z ZE, menu, gra, dotyk, wyjście do mapy, ponowny start,
- samoblokada i odblokowanie z menu (po polsku i angielsku), RESTART kasuje żądanie aktualizacji.

Emulator nie przechowuje SRAM między uruchomieniami, więc samego `CApi_SetBootMode(0)` nie da się w nim
sprawdzić; stąd przycisk RESTART na ekranie samoblokady.
