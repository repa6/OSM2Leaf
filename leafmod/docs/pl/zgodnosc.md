# Zgodność z innymi wersjami oprogramowania

[English](../en/compatibility.md) · [← README](../../README.md)

leafmod powstał na oprogramowaniu radia **X210ECNI.181** (część 470-2824-51). Wersję Twojej karty
pokazuje `leafmod info OBRAZ` i raport zgodności w kreatorze. Przed budową kreator sprawdza kartę
źródłową i każdą łatkę ocenia tak:

| Znak | Ocena | Co robi kreator |
| --- | --- | --- |
| ✓ | działa | wersja .181 i wszystko jak na karcie, na której łatki sprawdzono w aucie |
| ? | MOŻE działać | inna wersja, ale miejsca łatki znalazły się jednoznacznie; kreator pyta o zgodę |
| ✗ | NIE DA SIĘ | łatka nie trafia w kod tej wersji; kreator ją pomija i podaje powód |
| = | już jest | ta zmiana jest już na karcie źródłowej |

Zgoda na „MOŻE działać” zapisuje się w planie razem z wersją karty, więc przy innej karcie
źródłowej kreator zapyta ponownie. Oryginalna karta zawsze zostaje nietknięta.

## Znane wersje

| Wersja | Auto | Stan |
| --- | --- | --- |
| **X210ECNI.181** (EU) | ZE0 | wszystko ✓, sprawdzone w aucie |
| X210ECNI.158 (EU) | ZE0, pierwotna wersja 2011 | ekran zgody ✓ (narzędzie OSM2Leaf); reszta do sprawdzenia |
| X210NBNI.147 (US) | ZE0 z USA | ekran zgody ✓; reszta do sprawdzenia |
| X212ECNI.080 | AZE0 (po liftingu), inne radio | przyciski, autostart, odblokowanie ✗; łatka BT_MGR, stacje, samoblokada ? |

**Masz inną wersję?** Uruchom `leafmod info` na kopii swojej karty i wyślij wynik (raport zgodności,
bez kopii karty) w zgłoszeniu w tym repozytorium. Na tej podstawie da się sprawdzić łatki w emulatorze.
Nie wysyłaj kopii karty ani PIN-u.

## Jak to działa (w skrócie)

Łatki przycisków, autostartu, asystenta i odblokowania nie używają stałych adresów. Każde miejsce
łatki ma wzorzec z karty .181, a kreator szuka go w kodzie Twojej karty. Wzorzec musi trafić
dokładnie raz. Do tego każde odwołanie musi znaczyć to samo, co na .181: ta sama funkcja systemowa,
ten sam napis, to samo zdarzenie. Szczegóły dla programistów: [wyszukiwanie adresów](../dev/pl/adresy.md).
