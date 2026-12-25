# Przyciski i programy

[English](../en/buttons.md) · [← README](../../README.md)

## Które przyciski

| Przycisk | Fabrycznie | Uwagi |
| --- | --- | --- |
| TALK krótko (na ekranie mapy) | rozpoznawanie mowy | na innych ekranach zostaje fabryczne |
| TALK przytrzymany (na ekranie mapy) | komunikat „niedostępne” | osobne miejsce, zawsze dostępne |
| niebieski przycisk zasięgu (kierownica) | pokazuje zasięg | |
| ZERO EMISSION (panel) | menu Zero Emission | |

**Ograniczenie:** TALK krótko, niebieski i ZE mogą mieć razem najwyżej **dwie różne** funkcje.
Dwa przyciski z tą samą funkcją zajmują jedno miejsce. TALK przytrzymany ma osobne miejsce.
Powód jest techniczny: kod wywołujący programy z karty mieści się w Navi.exe tylko w dwóch
nieużywanych fragmentach (po japońskim systemie ETC). Ekran baterii może być tylko pod jednym przyciskiem, ekran ładowarek też (i żaden z nich nie pod TALK przytrzymanym).

## Funkcje

| Funkcja | Co robi | Plik na karcie |
| --- | --- | --- |
| **Ekran baterii + rejestrator CAN** | mini-LeafSpy na ekranie nawigacji: SoC, GID, kWh, zapas do LBW/VLBW, temperatury; „Zamknij” w prawym górnym rogu (dotyk) i przyciski radia (MAPA, MENU, TEL...) chowają ekran; na dole trzy paski: moc napędu jako procent dostępnej mocy, odzysk jako procent dostępnego odzysku (oba limity z ramki `0x260`, jak na zegarach), klimatyzacja/ogrzewanie jako procent z 7 kW (`0x510`); z prawej energia od startu: napęd, odzysk i inne niż jazda (na razie tylko klimatyzacja/ogrzewanie). Skala mocy napędu (0,162 kW na jednostkę `0x260`) jest do sprawdzenia: ekran zapisuje do tego `WBFAST.TXT` (co 100 ms ramki `0x260` i `0x510` oraz GID, do 20 MB); ponowne naciśnięcie zamyka. Znika, gdy włącza się obraz z kamery cofania (wraca po cofaniu). Co sekundę zapisuje zmienione ramki CAN do `WB_CAN.TXT`. Druga karta „12 V”: akumulator 12 V, ładowanie z DC-DC i ostrzeżenia ([opis](akumulator-12v.md)) | `wb_leafspy.dll` |
| **Ładowarki w pobliżu** | 7 najbliższych stacji ładowania: odległość w linii prostej i kierunek, nazwa, operator, adres, złącza z mocą (CHAdeMO na zielono). Bez Home Assistanta i bez internetu: katalog stacji (EIPA + Elocity, ok. 6 tys. stacji, ok. 550 KB) kreator zapisuje na kartę jako `WBLAD.BIN`, pozycja z GPS nawigacji (bez sygnału: ostatnia zapamiętana). Odświeża się co 5 s. Przy otwartym ekranie dotyk należy do niego: na dole przełączniki złączy (zapamiętane na karcie), dotknięcie stacji otwiera szczegóły (złącza z mocą, punkty, terminal, ceny AC/DC z dnia pobrania katalogu), „Zamknij” chowa ekran. W kreatorze wybierasz złącza domyślne; dla Leafa ZE0: CHAdeMO, AC z gniazdem Type 2 (własny kabel) i AC z kablem Type 1. Kabel Type 2 przypięty do słupka do ZE0 nie pasuje. Przycisk ekranu baterii chowa ten ekran i odwrotnie. Przy otwartym ekranie program pyta przez modem TCU o stan na żywo (HTTPS przez własne TLS, BearSSL): EIPA (30 najbliższych baz z wolnym punktem) i Elocity (stan portów w promieniu ok. 17 km; klucz API portalu kreator zapisuje na kartę jako `WBLAD.KEY`), co 3 minuty; na liście „wolne”, „zajęte”, „brak wolnych”, „nieczynna”. Szczegóły stacji EIPA pobierają się po dotknięciu: liczba wolnych i zajętych punktów i ceny teraz. Ekran może też zastąpić fabryczne wyszukiwanie ładowarek (łatka „Ładowarki w pobliżu zamiast fabrycznego wyszukiwania”: Cel > Stacja ładowania i ZE > Stacje w pobliżu); wtedy program startuje z karty i przycisk nie jest potrzebny | `wb_ladowarki.dll` |
| **Kanał CARWINGS nr N** | otwiera ulubiony kanał N (Information > Favourite Channels), np. kanał z OpenCARWINGS | `wb_kanal.dll` |
| **Asystent głosowy telefonu** | wysyła do telefonu `AT+BVRA=1`, standardową komendę zestawu głośnomówiącego, która budzi asystenta (Siri, Gemini) | `wb_asystent.dll` + łatka BT_MGR |
| **Menu serwisowe** | System Diagnostic Menu jednym przyciskiem, zamiast MAP×3, POWER×2, MAP | `wb_zdarzenie.dll` |
| **Sonda modemu** | test modemu TCU: RAS, `AT+CSQ`, `AT+COPS?`…, połączenie, ping, DNS, pobranie strony; wynik w `WBn.LOG` i `WBNET.HTM` | `wb_modem.dll` |
| **Sonda BT/USB** | diagnostyka dla rozwoju leafmoda | `wb_sonda.dll` |
| **Sonda adaptera OBD (Bluetooth)** | test, czy radio połączy się z klasycznym adapterem OBD (ELM327, SPP) przy podłączonym telefonie: wyszukiwanie urządzeń, usługi adaptera, parowanie z kolejnymi PIN-ami (domyślnie 1234, 0000, 6789, 1111), połączenie szeregowe przez profil DUN (`COM8:`) i komendy ELM327 (`ATZ`, `ATI`, `ATRV`, `0100`). Adres adaptera i PIN-y kreator zapisuje do `WBOBD.TXT`; bez adresu sonda tylko wyszukuje. Na ekranie widać bieżący krok i ostatnie wiersze logu; „Zamknij” chowa ekran, sonda biegnie dalej, po końcu ekran zostaje 60 s. Jeden przebieg trwa do ok. 4 minut, pełny wynik w `WBOBD.LOG`. Nic nie zapisuje na stałe w radiu poza ewentualnym sparowaniem adaptera | `wb_obd.dll` |
| **DOOM** | zobacz [DOOM](doom.md) | `wb_doom.dll` + `DOOM\` |

### Asystent: ograniczenia telefonu

Radio działa jak słuchawka Bluetooth: telefon reaguje tak samo jak na przycisk słuchawki.
Od września 2026 Google zastąpił Asystenta Gemini, który na wielu telefonach (np. Samsung)
po wybudzeniu słucha przez mikrofon telefonu, a nie auta, i przy zablokowanym ekranie prosi
o odblokowanie. Rozmowa głosowa (Gemini Live) idzie już przez auto. Alternatywą jest inny
domyślny asystent, np. Perplexity. Wyłączenia asystenta z auta (`AT+BVRA=0`) nie ma.

### Sonda modemu: transfer

Sonda zużywa kilka kB z karty SIM w TCU. Modem w ZE0 to 2G (GPRS); sprawdź u operatora, jak
rozlicza transfer poza pakietem.

## Pliki na karcie

| Plik | Co to jest |
| --- | --- |
| `WB.DLL`, `WB2.DLL`, `WB3.DLL` | programy ładowane przez przyciski (`WB3` zawsze przez TALK przytrzymany) |
| `WB.TXT`, `WB2.TXT`, `WB3.TXT` | parametry programu: numer kanału, numery zdarzeń, adres w pamięci (zapisuje kreator) |
| `WB_CAN.TXT` | log ekranu baterii i rejestratora CAN |
| `WBLAD.BIN`, `WBLAD.CFG`, `WBLAD.KEY`, `WBLAD.POS`, `WBLAD.LOG`, `WBLAD.NET` | katalog stacji, wybrane złącza, klucz Elocity, ostatnia pozycja GPS, log ekranu ładowarek i log połączeń |
| `WB.LOG` itd. | logi kanału, asystenta, sondy |
| `WBSONDA.TXT` | wynik sondy BT/USB |
| `WBA.DLL`, `WBA.CFG`, `wba.log`, `wba.cnt` | alerty z HA (autostart), konfiguracja, log, licznik startów |
| `wblock.log` | log samoblokady (bez PIN-u) |
| `DOOM\` | DOOM: `doom.exe`, `doom1.wad`, `doom.log`, zapisy gry |

Logi zgrasz z karty w czytniku poleceniem `leafmod log /dev/sdX` albo z obrazu.
Karta w czytniku musi być odblokowana ([blokada karty](blokada-karty.md)).
