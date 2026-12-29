# leafmod

**[English version](README.en.md)**

Kreator kart nawigacji do **Nissana Leaf ZE0 (2011–2013)**, radio Clarion QY7 z Windows CE.
Z kopii Twojej własnej karty mapy buduje nową kartę:

- **mapy z OpenStreetMap** (Polska albo inny kraj Europy), z polskimi literami, adresami, POI i ładowarkami,
- **polskie menu**, płaskie skórki (oliwka, grafit) i **polski lektor**,
- **nowe funkcje przycisków**: ekran baterii z rejestratorem CAN, ulubiony kanał CARWINGS,
  asystent głosowy telefonu, menu serwisowe jednym przyciskiem, sonda modemu… i DOOM,
- **alerty z Home Assistanta** na ekranie nawigacji, pobierane przez modem auta,
- **karta, która sama blokuje się do auta**, i odblokowanie karty z menu radia, bez LeafSDTools.

**Pamięci wewnętrznej radia leafmod nie zmienia.** Wszystko jest na karcie, więc powrót do stanu
fabrycznego to włożenie oryginalnej karty. Kreator pracuje na kopii, a kopia oryginału jest tylko czytana.

**Leaf ZE1 (od 2018, radio Clarion QY8):** nowe mapy i adresy buduje `leafmod-ze1`; przyciski, ekrany i skórki
są tylko dla ZE0. Zobacz [Leaf ZE1](docs/pl/leaf-ze1.md).

## Jak to wygląda

![Menu w trzech skórkach: polska (kolory fabryczne), oliwka, grafit](docs/img/skorki.png)

| | |
| --- | --- |
| ![Ekran baterii z danymi z CAN](docs/img/bateria.png) | ![Odblokowanie karty z menu radia](docs/img/odblokowanie-pl.png) |
| Ekran baterii (niebieski przycisk na kierownicy): SoC, GID, SOH, temperatury, moc, rejestrator CAN | Odblokowanie karty z menu: Ustawienia → Inne |
| ![DOOM na nawigacji](docs/img/doom.png) | ![Animacja startowa: Leaf z boku](docs/img/anim-leaf-auto.gif) |
| DOOM, sterowanie dotykiem (tylko na postoju) | Animacja startowa „Leaf z boku”; są też [liście](docs/img/anim-liscie.gif), [wiedźma](docs/img/anim-wiedzma.gif) i [„How dare you…”](docs/img/anim-howdare.gif) |

![Alert z Home Assistanta na górze ekranu](docs/img/alert.png)

*Alert z Home Assistanta, pobrany przez modem auta. Zrzuty pochodzą z emulatora
[leaf-hu-emulator](https://github.com/neutrinus/leaf-hu-emulator) (emulator nie rysuje mapy, stąd
czarne tło pod alertem); ekran baterii pokazuje kilka ramek CAN podanych emulatorowi testowo.*

## Co dalej

- **Bluetooth OBD**: eksperymenty z adapterem OBD przez Bluetooth, żeby mieć na ekranie więcej danych o baterii na
  żywo, niż daje magistrala radia.
- **DOOM sterowany z kierownicy**, jak w Tesli. Latania nie planujemy.
- **Tanie oświetlenie ambient na Bluetooth** sterowane z radia.
- **Ruch na żywo przez „fałszywy TMC”**: aktualne dane o ruchu podane fabrycznej warstwie TMC nawigacji.
- **Kilka krótkofalarskich niespodzianek.**

## Chcesz pomóc?

Masz ZE0 (albo AZE0), inną wersję oprogramowania, inny kraj albo pomysł? Sprawdź leafmod u siebie, przetłumacz
ekrany, dopisz źródło ładowarek dla swojego kraju, przenieś łatki na inną wersję. Każde zgłoszenie z auta
(działa / nie działa, z wersją oprogramowania) jest cenne. Zgłoszenia (issues) i pull requesty w
[wbielak-stack/OSM2Leaf](https://github.com/wbielak-stack/OSM2Leaf) - tam też najprościej o kontakt.

## Podziękowania

leafmod nie powstałby bez pracy **Marka Hoblera ([neutrinus](https://github.com/neutrinus))**: projekt
**[OSM2Leaf](https://github.com/neutrinus/OSM2Leaf)** (rozpracowanie karty, obrazów CE, skórek, blokady
karty i dziesiątki narzędzi, z których leafmod korzysta na każdym kroku), fork
**[osm2clarion](https://github.com/neutrinus/osm2clarion)**, który buduje mapy, i emulator radia
**[leaf-hu-emulator](https://github.com/neutrinus/leaf-hu-emulator)**, na którym sprawdzana jest każda łatka, zanim trafi do auta. To repozytorium jest
forkiem OSM2Leaf za zgodą i namową autora. Dziękuję!

leafmod nie jest konkurencją dla **[OpenCARWINGS](https://github.com/developerfromjokela/opencarwings)**
(developerfromjokela), tylko jego uzupełnieniem. OCW przywrócił usługi połączone auta (zdalna klimatyzacja,
ładowanie, dane z TCU), a leafmod z niego korzysta: kanały w Home Assistancie to kanały własne OCW, a modem TCU,
który leafmod pożycza, na co dzień rozmawia właśnie z OCW. Najlepiej działają razem.

Dalej, w kolejności, w jakiej leafmod z nich korzysta:
- [albertbm/osm2clarion](https://github.com/albertbm/osm2clarion): oryginalny generator map Clarion,
- [developerfromjokela/LeafSDTools](https://github.com/developerfromjokela/leafsdtools): pierwsze narzędzia
  do kart i wiedza o blokadzie CMD42,
- współtwórcy [OpenStreetMap](https://www.openstreetmap.org/copyright) i [Geofabrik](https://download.geofabrik.de/) (dane map),
- [Piper](https://github.com/rhasspy/piper) i głos `gosia` (polski lektor),
- [ozkl/doomgeneric](https://github.com/ozkl/doomgeneric), id Software (DOOM i wersja shareware),
- czcionki [Fira Sans](https://github.com/mozilla/Fira) i [B612](https://github.com/polarsys/b612) (licencja OFL).

## Co działa i gdzie było sprawdzane

Wszystko powstało i jest sprawdzane na oprogramowaniu **X210ECNI.181** (część 470-2824-51).
Na innych wersjach kreator sam sprawdza, co się da (zobacz [zgodność](docs/pl/zgodnosc.md)).

| Funkcja | Emulator | W aucie |
| --- | :---: | :---: |
| Mapy OSM Polski, polskie menu, skórki, lektor, ikony | ✓ | ✓ |
| Ekran baterii + rejestrator CAN (niebieski przycisk) | ✓ | ✓ |
| Sonda modemu TCU (połączenie, ping, HTTP) | — | ✓ |
| Asystent głosowy telefonu (AT+BVRA) | — | ✓ (ograniczenia po stronie Gemini) |
| Alerty z Home Assistanta | ✓ | ✓ |
| DOOM | ✓ | ✓ |
| Samoblokada i odblokowanie karty z menu | ✓ | do potwierdzenia |
| Karty z innym oprogramowaniem niż .181 | ✓ (.181, X212ECNI.080) | — |

## Szybki start

Najprościej: pobierz paczkę z **[Releases](https://github.com/wbielak-stack/OSM2Leaf/releases/latest)**,
rozpakuj ją w Windows i uruchom `uruchom.cmd`. Potrzebny jest WSL z Ubuntu (`wsl --install -d Ubuntu`
w PowerShell jako administrator). Pierwsze uruchomienie instaluje leafmod i pyta o hasło `sudo`.

Albo ręcznie, w Ubuntu w WSL (Windows 10/11):

```
git clone https://github.com/wbielak-stack/OSM2Leaf ~/leaf/OSM2Leaf
bash ~/leaf/OSM2Leaf/leafmod/instaluj.sh
leafmod
```

Pełna instrukcja: **[instalacja](docs/pl/instalacja.md)**, potem **[kreator krok po kroku](docs/pl/kreator.md)**.

## Dokumentacja

Dla użytkownika:
- [Instalacja](docs/pl/instalacja.md): WSL, kopia oryginalnej karty, pierwsze uruchomienie
- [Kreator krok po kroku](docs/pl/kreator.md): mapy, przyciski, łatki, nagrywanie karty
- [Przyciski i programy](docs/pl/przyciski.md): co można podpiąć pod który przycisk
- [Blokada karty](docs/pl/blokada-karty.md): pierwsze włożenie, odblokowanie, odzyskiwanie
- [Lektor](docs/pl/lektor.md): paczki głosu (Piper, Gemini, Amazon Polly, własne nagrania), polecenie stylu
- [Home Assistant: integracja Leafmod](docs/pl/home-assistant.md): alerty, 12 V, kanały OCW, logi z auta, panel przejazdów
- [Alerty z Home Assistanta](docs/pl/alerty-ha.md): pasek w nawigacji, Cloudflare, test
- [DOOM](docs/pl/doom.md): sterowanie, wyjście, ograniczenia
- [Zgodność z innymi wersjami oprogramowania](docs/pl/zgodnosc.md)
- [Nie mieszkam w Polsce](docs/pl/inny-kraj.md): mapy, POI i ładowarki w innym kraju
- [Pytania i problemy](docs/pl/faq.md)

Dla chcących rozwijać leafmod albo badać radio:
- [Architektura](docs/dev/pl/architektura.md): karta, obrazy A i B, przebieg budowy
- [Katalog łatek](docs/dev/pl/latki.md): co i gdzie zmienia każda łatka
- [Wyszukiwanie adresów](docs/dev/pl/adresy.md): wzorce, ocena zgodności, nowa wersja oprogramowania
- [Programy na kartę](docs/dev/pl/programy.md): kompilacja dla WinCE/SH-4, ABI, ekran, dotyk
- [Internet z modemu TCU](docs/dev/pl/internet-tcu.md): RAS, Winsock, czasy z auta, ograniczenia, pomysły
- [Protokół alertów](docs/dev/pl/protokol-alertow.md)
- [Testy w emulatorze](docs/dev/pl/emulator.md)
- [Skórki](docs/dev/pl/skorki.md): różnice względem fabrycznej skórki, poprawki

Historia zmian: [CHANGELOG.md](CHANGELOG.md). Licencje: [NOTICE.md](NOTICE.md).

## Bezpieczeństwo i prawo

- Repozytorium **nie zawiera** plików Nissana, Clariona ani Hitachi. Skórki leafmod są zapisane jako
  różnice względem fabrycznej skórki, którą kreator czyta z Twojej karty; bez niej są bezużyteczne.
  Wzorce kodu to skróty SHA-256 z krótkimi kotwicami.
- Nie publikuj kopii swojej karty, zrzutów pamięci radia ani PIN-u karty.
- Rozpracowanie oprogramowania służy zgodności (własne mapy, własne funkcje w swoim aucie).
- Grę uruchamiaj tylko na postoju. Funkcje pod przyciskami nie zastępują uwagi na drodze.
