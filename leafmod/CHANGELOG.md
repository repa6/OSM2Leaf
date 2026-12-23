# Historia zmian / Changelog

## 0.6.0 (2026-12-23)

**PL**
- Łatki szukają swoich miejsc w kodzie karty same (`narzedzia/adresy.py`, wzorce z karty .181),
  zamiast używać stałych adresów X210ECNI.181.
- Kreator sprawdza kartę źródłową i ocenia każdą łatkę i przycisk: ✓ działa, ? może działać
  (pyta o zgodę i zapisuje ją w planie razem z wersją karty), ✗ nie da się (pomija z podaniem
  powodu), = już jest.
- Numery zdarzeń dla programów pod przyciskami czytane z tablicy nazw zdarzeń ScreenStateCC.
- Repozytorium bez plików Nissana i Clariona: skórki jako różnice względem fabrycznej skórki
  z karty, wzorce kodu jako skróty SHA-256 z krótkimi kotwicami.
- leafmod w forku OSM2Leaf, dokumentacja po polsku i angielsku, opis internetu z modemu TCU, zrzuty ekranu.
- Paczka do pobrania z `uruchom.cmd` (start z Windows przez WSL) i `zrodla/budowa.sh` (powtarzalna kompilacja programów).
- Na .181 obraz bajt w bajt taki jak z 0.5.3 (poza godziną w katalogu FAT i plikami parametrów).

**EN**
- Patches find their own locations in the card's code (`narzedzia/adresy.py`, patterns taken from a
  .181 card) instead of fixed X210ECNI.181 addresses.
- The wizard checks the source card and rates every patch and button: ✓ works, ? may work (asks for
  consent and stores it in the plan together with the card version), ✗ impossible (skipped, with the
  reason), = already there.
- Event numbers for button programs are read from ScreenStateCC's event name table.
- Download package with `uruchom.cmd` (start from Windows through WSL) and `zrodla/budowa.sh` (reproducible build of the card programs).
- No Nissan or Clarion files in the repository: skins as differences against the factory skin read from
  the user's card, code patterns as SHA-256 digests with short anchors.
- leafmod lives in a fork of OSM2Leaf; documentation in Polish and English, notes on internet from the TCU modem, screenshots.
- On .181 the image is byte-identical to 0.5.3 (apart from FAT timestamps and parameter files).

## 0.5.3 (2026-12-23)

- **DOOM** pod przyciskiem / DOOM on a button (doomgeneric, touch control, exit back to the map).
- Animacja startowa „Leaf z boku” / “Leaf side view” boot animation.

## 0.5.2 (2026-12-22)

- **Alerty z Home Assistanta** / **Home Assistant alerts**: autostart, modem TCU, ChaCha20-Poly1305,
  HA integration `leaf_alerty`.

## 0.5.1 (2026-12-22)

- **Samoblokada karty** w obrazie B (tryb aktualizacji) / card **self-lock** in image B (update mode).
- **Odblokowanie karty z menu** z polskimi i angielskimi tekstami / **unlock from the settings menu**
  with Polish and English texts.
- Plany z 0.5.0 (samoblokada pod przyciskiem, która nie mogła działać) poprawiane same /
  0.5.0 plans (self-lock on a button, which could not work) are migrated automatically.

## 0.4.0 (2026-12-21)

- Asystent głosowy telefonu (AT+BVRA), menu serwisowe jednym przyciskiem, sonda modemu TCU /
  phone voice assistant (AT+BVRA), one-button service menu, TCU modem probe.
- Skórki oliwkowa i grafitowa / olive and graphite skins.

## 0.1–0.3 (2026-12)

- Kreator: zestawy map OSM (osm2clarion), przyciski (ekran baterii, kanał CARWINGS), łatki OSM2Leaf
  (ekran zgody, lektor, ikony, stacje, znacznik, polskie menu), animacje, nagrywanie karty z WSL /
  Wizard: OSM map sets (osm2clarion), buttons (battery screen, CARWINGS channel), OSM2Leaf patches
  (consent screen, voice, icons, stations, marker, Polish menus), animations, writing the card from WSL.
