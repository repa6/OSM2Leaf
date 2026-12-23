# DOOM

[English](../en/doom.md) · [← README](../../README.md)

Tak, DOOM działa na nawigacji Leafa. **Tylko na postoju.**

Wybierz funkcję **DOOM** dla jednego z przycisków. Kreator kładzie na kartę katalog `DOOM` z
`doom.exe` (port [doomgeneric](https://github.com/ozkl/doomgeneric), źródła w `zrodla/doom/`)
i `doom1.wad`. To wersja shareware 1.9, czyli pierwszy epizod; id Software pozwala ją
rozpowszechniać w niezmienionej postaci.

## Sterowanie (dotyk, jeden palec)

```
┌────────┬─────────────────────────────┬────────┐
│  ESC   │                             │ BROŃ   │
├────────┤      wyżej: przód           ├────────┤
│ obrót  │                             │ obrót  │
│ w lewo │   ŚRODEK: strzał + użyj     │w prawo │
│        │      niżej: tył             │        │
└────────┴─────────────────────────────┴────────┘
```

- **Środek**: strzał i „użyj” (drzwi, przełączniki); w menu: wybór (Enter) i potwierdzenie (y).
- **Wyżej / niżej** od środka: przód / tył.
- **Lewa / prawa** część ekranu: obrót; narożniki strefy środkowej łączą ruch z obrotem.
- **Lewy górny róg**: ESC (menu gry). **Prawy górny róg**: następna broń.
- Przeciągnięcie palca zmienia kierunek bez puszczania ekranu.
- Klawisz z panelu (np. MAP) działa w grze jak ESC.

**Wyjście:** ESC (lewy górny róg) → Quit Game → środek ekranu. Gra się zamyka i wraca mapa.

## Ograniczenia

- Bez dźwięku.
- Zapis gry idzie na kartę (`DOOM\.savegame\`).
- **Nie naciskaj przycisku DOOM w trakcie gry.** Program startowy zostanie wtedy załadowany dwa
  razy i do restartu radia kolejne naciśnięcie nie uruchomi gry.
- Nawigacja działa pod spodem i wraca po wyjściu z gry.
