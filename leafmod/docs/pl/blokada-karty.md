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
4. Po kolejnych 8 s radio samo „naciska” fabryczny przycisk „Yes” programu aktualizacji (pod
   przyciskiem RESTART): kasuje on żądanie aktualizacji i restartuje radio. Mapa startuje z nowej
   karty. Możesz też dotknąć **RESTART** od razu.

Od wersji 0.6.1 ekran blokady czeka, aż karta będzie gotowa, zanim sprawdzi hasło (wcześniej
zdarzało się, że zablokowaną już kartę uznawał za kartę bez hasła i pokazywał błąd), i sam wychodzi
z trybu aktualizacji. Samo `CApi_SetBootMode(0)` w aucie tego nie robiło.

Jeśli pojawi się „NIE ZABLOKOWANO”: włóż starą kartę i dotknij RESTART. W radiu nic się nie zmieniło.

## Odblokowanie (żeby odczytać kartę w PC)

**Ustawienia > Inne > Odblokuj kartę SD z mapami > OK** → „Karta z mapami odblokowana”. Mapy działają
do wyłączenia auta. Wyłącz auto, wyjmij kartę: czytnik w PC ją odczyta.

**Na X210ECNI.181 z samoblokadą** (od 0.6.1) odblokowanie od razu ustawia też żądanie aktualizacji
oprogramowania, tak samo jak fabryczne menu serwisowe (rekord VEUP w pamięci radia, słowo 0x5A; robi
to `wbveup.dll`, log w `wbveup.log`). Po włożeniu karty z powrotem radio przy następnym starcie wejdzie
w tryb aktualizacji, ekran blokady zablokuje kartę i sam zrestartuje radio. Nie potrzebujesz starej
karty ani LeafSDTools. Uwaga: dopóki karta nie wróci, radio przy każdym starcie wchodzi w tryb
aktualizacji. Wkładaj z powrotem **tę samą kartę leafmod** (z obrazem B z samoblokadą), nie oryginał.
Jeśli chcesz użyć oryginalnej karty, na pytanie „Do you wish to cancel the update?” odpowiedz „Yes”.

Na innych wersjach (albo bez samoblokady) po odblokowaniu, żeby karta wróciła do auta, powtórz
pierwsze włożenie, kroki 1-4.

## Gdy coś pójdzie źle

- **Oryginalna karta** zawsze przywraca radio do stanu fabrycznego: leafmod nie zmienia pamięci
  wewnętrznej radia poza żądaniem aktualizacji: zapisuje je odblokowanie z menu (rekord VEUP, tak jak
  fabryczne menu serwisowe), a kasuje fabryczny przycisk „Yes” aktualizacji.
- **Radio utknęło w trybie aktualizacji**: włóż oryginalną kartę; fabryczny program aktualizacji
  pozwala anulować aktualizację.
- **Brak działającej karty** (zgubiona, uszkodzona): bez niej nie wejdziesz w tryb aktualizacji.
  Zostaje odczyt PIN-u z radia przez port serwisowy (rozkręcenie radia, opis w dokumentacji OSM2Leaf
  `docs/hardware/no-map-card.md`) albo LeafSDTools z PIN-em jednostki.

`leafmod info OBRAZ` pokazuje, czy obraz ma samoblokadę.
