# Blokada karty

[English](../en/card-lock.md) · [← README](../../README.md)

## Dlaczego

Radio czyta tylko kartę **zablokowaną hasłem CMD42**, którym jest PIN tego egzemplarza radia
(zapisany w jego pamięci, nie na karcie). Karta bez hasła albo z hasłem innego auta daje niebieski
ekran **SD UNLOCK NG** i nic z niej się nie uruchamia: ani mapa, ani programy pod przyciskami.
Z kolei czytnik w PC czyta tylko kartę **odblokowaną**.

Bez leafmoda do zmiany stanu potrzebne jest LeafSDTools. leafmod ma dwie łatki, które je zastępują:

- **Samoblokada**: nowa karta sama blokuje się do auta przy pierwszym włożeniu w trybie
  aktualizacji oprogramowania,
- **Odblokowanie z menu**: Ustawienia > Inne > **Odblokuj kartę SD z mapami**.

PIN nigdy nie trafia na ekran, do logu ani na kartę.

## Pierwsze włożenie nowej karty

Tryb aktualizacji uruchamia się tylko z karty, która już działa w tym aucie (stara karta albo
oryginał).

1. **Stara, działająca karta** w gnieździe B. Na mapie: **MAP ×3, POWER ×2, MAP**, całość w około 5 s
   (albo przycisk z funkcją „Menu serwisowe”) → **Confirmation/Adjustment → Software Update** → start.
   Radio się restartuje.
2. Pojawi się pytanie „Do you wish to cancel the update?”. **Nie odpowiadaj.** Wyjmij starą kartę
   i włóż nową do gniazda B.
3. Wyłącz i włącz auto. Pojawi się ekran **BLOKADA KARTY MAPY**: po 10 s komunikat „ZABLOKOWANA”.
4. Dotknij **RESTART** albo wyłącz i włącz auto. Mapa startuje z nowej karty.

Jeśli po restarcie znów jest ekran blokady z komunikatem „Karta jest już zablokowana…”, radio zostało
w trybie aktualizacji: dotknij RESTART. Pod spodem jest fabryczny przycisk „Yes” programu aktualizacji,
który kasuje żądanie aktualizacji i restartuje radio.

Jeśli pojawi się „NIE ZABLOKOWANO”: włóż starą kartę i dotknij RESTART. W radiu nic się nie zmieniło.

## Odblokowanie (żeby odczytać kartę w PC)

**Ustawienia > Inne > Odblokuj kartę SD z mapami > OK** → „Karta z mapami odblokowana”. Mapy działają
do wyłączenia auta. Po wyjęciu karty czytnik w PC ją odczyta. Żeby wróciła do auta, powtórz
pierwsze włożenie, kroki 1-4.

## Gdy coś pójdzie źle

- **Oryginalna karta** zawsze przywraca radio do stanu fabrycznego: leafmod nie zmienia pamięci
  wewnętrznej radia. Jedyne zapisy to fabryczne wywołania (tryb rozruchu, przycisk „Yes” aktualizacji).
- **Radio utknęło w trybie aktualizacji**: włóż oryginalną kartę; fabryczny program aktualizacji
  pozwala anulować aktualizację.
- **Brak działającej karty** (zgubiona, uszkodzona): bez niej nie wejdziesz w tryb aktualizacji.
  Zostaje odczyt PIN-u z radia przez port serwisowy (rozkręcenie radia, opis w dokumentacji OSM2Leaf
  `docs/hardware/no-map-card.md`) albo LeafSDTools z PIN-em jednostki.

`leafmod info OBRAZ` pokazuje, czy obraz ma samoblokadę.
