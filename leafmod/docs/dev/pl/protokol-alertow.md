# Protokół alertów

[English](../en/alerts-protocol.md) · [← README](../../../README.md)

Auto (`zrodla/alerty.c`, `zrodla/aead.h`) ↔ Home Assistant (`ha/custom_components/leaf_alerty/protokol.py`).
Transport: zwykły HTTP/1.0 (w radiu nie ma TLS). Poufność i autentyczność: **ChaCha20-Poly1305**
(RFC 8439) ze wspólnym kluczem 32 B.

## Zapytanie

```
GET <sciezka>?v=1&n=<nonce 24 hex>&s=<pokazane id po przecinku>&m=<tag 32 hex> HTTP/1.0
Host: <host>
```

- `n`: 12 B nonce = licznik startów radia (`wba.cnt`) | tick | numer zapytania; nie powtarza się,
- `s`: identyfikatory alertów pokazanych od poprzedniego zapytania (potwierdzenie),
- `m`: tag ChaCha20-Poly1305 dla pustego tekstu z AAD `"LA1q|" + n_hex + "|" + s`.

HA odpowiada **404** na wszystko, co nie przejdzie sprawdzenia: zła wersja, format albo tag.

## Odpowiedź (200)

Treść binarna: `nonce_s (12 B) || szyfrogram || tag (16 B)`, AAD `"LA1r|" + n` (12 B nonce zapytania).
Odszyfrowany tekst, UTF-8:

```
T <czas unix HA>
A <id>\t<poziom 0|1|2>\t<sekundy>\t<tytuł>\t<tekst>
...
```

- poziom: 0 info, 1 uwaga, 2 alarm,
- tytuł do 40 znaków, tekst do 90; znaki spoza czcionek radia są zamieniane (myślniki, cudzysłowy, wielokropek),
- `id`: `[A-Za-z0-9_-]{1,16}`.

Po odebraniu zapytania z `s` HA usuwa potwierdzone alerty z kolejki i wysyła zdarzenie `leaf_alert_pokazany`.
Alerty przeterminowane (`waznosc_min`) znikają same.

## Ustawienia w radiu: `\SystemSD\WBA.CFG`

```
host=…  port=80  sciezka=/api/leaf_alerty/p  klucz=<64 hex>  co_ile=180  start=60
```

Opcjonalnie `test=1`: zamiast sieci program czyta `\SystemSD\wba_test.txt` (do testów w emulatorze).
Log `wba.log` (do 64 KB) nie zawiera klucza ani treści.

## Zgodność implementacji

`aead.h` sprawdzone wektorem testowym RFC 8439 §2.8.2 i 300 losowymi przypadkami porównanymi
z biblioteką Pythona `cryptography`. Wymiana C ↔ Python sprawdzona testem: poprawne zapytanie,
zmienione `s` odrzucone, zły klucz odrzucony, odpowiedź odszyfrowana w C.

## Logi z auta (LL1)

Ekran „Wyślij logi do HA” (`zrodla/logi.c`, `wb_logi.dll`) używa tego samego klucza i tej samej ścieżki
co alerty, ale metodą **POST** (HA: `custom_components/leafmod/logi_protokol.py`, `widoki.py`):

```
POST <ścieżka>?v=1&n=<nonce 24 hex>&f=<plik>&g=<generacja>&o=<offset>&r=<bajtów>&c=<0|1>
ciało = szyfrogram || tag(16), aad = "LL1q|" n "|" f "|" g "|" o "|" r "|" c
odpowiedź 200: nonce_serwera(12) || AEAD("OK <bajtów tej generacji, które HA ma>\n", aad = "LL1r|" + nonce_auta)
```

- `c=1`: kawałek w formacie blokowym LZ4 (do 48 KB przed kompresją; HA przyjmuje do 64 KB), `r` to
  długość przed kompresją. `r=0` z pustymi danymi to pytanie o stan.
- `g` rośnie, gdy plik na karcie zrobił się krótszy niż to, co już wysłano (program obciął swój log);
  HA dokleja nową generację na końcu swojej kopii.
- Odpowiedź mówi, ile HA ma; auto wysyła dalej od tego miejsca (także wstecz, gdy HA czegoś nie ma).
- Na koniec wysyłki plik `KONIEC` z `r=0`: HA zapisuje wysyłkę w historii i przelicza raport przejazdów.
- Nonce: bajty 0-3 = `0x4c000000 | licznik wysyłek` (`WBLOGI.CNT`), 4-7 = GetTickCount, 8-11 = numer
  zapytania. Najstarszy bajt 0x4c odróżnia je od nonce alertów (licznik rozruchów `wba.cnt`).
- HTTP/1.1 keep-alive: wszystkie kawałki jednym połączeniem TCP (przy zamknięciu przez serwer -
  nowe połączenie, przy zerwanym RAS - nowe połączenie modemu).

Test bez radia: `ha/testy/test_leafmod.py` (strona HA) i kompresor C względem dekompresora Pythona
(LZ4 z `logi.c` skompilowany na PC: WB_CAN.TXT 2,7×, WBFAST.TXT 2,4×).
