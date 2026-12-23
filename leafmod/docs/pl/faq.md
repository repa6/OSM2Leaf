# Pytania i problemy

[English](../en/faq.md) · [← README](../../README.md)

**Radio pokazuje niebieski ekran „SD UNLOCK NG”.**
Karta nie jest zablokowana do tego auta, np. świeżo nagrana albo odblokowana z menu. Zablokuj ją:
[pierwsze włożenie nowej karty](blokada-karty.md#pierwsze-włożenie-nowej-karty).

**Radio pokazuje „NO SD CARD”.**
W gnieździe B nie ma karty albo radio jej nie widzi. Jeśli w ogóle nie masz działającej karty:
[gdy coś pójdzie źle](blokada-karty.md#gdy-coś-pójdzie-źle).

**Czytnik w PC nie widzi karty albo widzi pustą.**
Karta jest zablokowana. Odblokuj ją w aucie (Ustawienia > Inne > Odblokuj kartę SD z mapami).

**Kreator mówi „NIE DA SIĘ” przy przyciskach.**
Karta ma inne oprogramowanie niż .181 i wzorce nie trafiły. Zobacz [zgodność](zgodnosc.md).

**Przycisk nic nie robi.**
- TALK krótko działa tylko na ekranie mapy.
- Sprawdź logi programów: `leafmod log` na karcie w czytniku albo na obrazie.
- Funkcje ekranu baterii i DOOM zostają w pamięci. Po nieudanym starcie pomaga wyłączenie
  i włączenie auta.

**Asystent budzi się, ale słucha przez mikrofon telefonu.**
Tak działa Gemini na wielu telefonach; to nie radio. Zobacz [przyciski](przyciski.md#asystent-ograniczenia-telefonu).

**Alert nie przychodzi.**
1. W HA sensor „Leaf alerty ostatnie odpytanie” pokazuje, kiedy auto ostatnio pytało.
2. Jeśli nigdy: sprawdź `wba.log` na karcie. Kod 403 oznacza blokadę w Cloudflare (Bot Fight
   Mode, reguła), 301 przekierowanie na HTTPS, brak połączenia zasięg modemu albo kartę SIM.
3. Klucz w HA i w `alerty.json` musi być ten sam.

**Mapa budowała się z błędem w kroku `ev`.**
To znany błąd osm2clarion na kartach .181; leafmod kończy budowę bez stacji ładowania z tego kroku.

**Czy leafmod może uszkodzić radio?**
leafmod nie zapisuje pamięci wewnętrznej radia. Wszystko jest na karcie. Oryginalna karta
przywraca stan fabryczny.
