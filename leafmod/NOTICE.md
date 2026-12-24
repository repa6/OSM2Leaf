# Licencje / Licenses

**PL.** leafmod jest częścią tego forka OSM2Leaf i ma tę samą licencję: **GPL-3.0-or-later**
(plik `LICENSE` w katalogu głównym repozytorium). Wyjątki i elementy obce:

**EN.** leafmod is part of this OSM2Leaf fork and uses the same license: **GPL-3.0-or-later**
(`LICENSE` in the repository root). Exceptions and third-party parts:

| Element | Licencja / License | Źródło / Source |
| --- | --- | --- |
| `zrodla/doom/` (port), `zasoby/doom/doom.exe` | GPL-2.0-or-later (doomgeneric, Chocolate Doom) | <https://github.com/ozkl/doomgeneric> |
| `zasoby/doom/doom1.wad` | DOOM shareware 1.9, id Software: wolno rozpowszechniać w niezmienionej postaci / redistributable unmodified | id Software |
| `zasoby/animacje/czcionki/FiraSans-*.ttf`, `zrodla/fonts.h` | SIL Open Font License 1.1 | <https://github.com/mozilla/Fira> |
| `zasoby/animacje/czcionki/B612-*.ttf` | SIL Open Font License 1.1 | <https://github.com/polarsys/b612> |
| Mapy z OpenStreetMap / OSM maps (built locally) | ODbL-1.0, © OpenStreetMap contributors | <https://www.openstreetmap.org/copyright> |
| BearSSL 0.6 (w `zasoby/dll/wb_ladowarki.dll`; źródła pobiera `zrodla/bearssl.sh`) | MIT, © Thomas Pornin | <https://bearssl.org> |
| Certyfikaty główne w `zrodla/tls_ta.h` / root certificates | publiczne certyfikaty urzędów / public CA certificates (ca-certificates) | Certum, DigiCert, ISRG, GlobalSign, Sectigo, Google, Amazon |
| Głos `gosia` (pobierany przy budowie / downloaded at build time) | zobacz model / see model card | <https://huggingface.co/rhasspy/piper-voices> |

**Pliki producenta / Vendor files.** Repozytorium nie zawiera obrazów, plików, grafik, tekstów ani
nagrań Nissana, Clariona ani Hitachi. Skórki leafmod (`zasoby/skorki/*.skd`) to różnice XOR względem
fabrycznej skórki X210ECNI.181, którą kreator czyta z karty użytkownika; bez niej są bezużyteczne.
Wzorce kodu (`narzedzia/sygnatury.json`) to skróty SHA-256 z kotwicami do 16 bajtów. Łatki zawierają
pojedyncze oczekiwane bajty (2–10 B), tak jak narzędzia OSM2Leaf. /
The repository contains no Nissan, Clarion or Hitachi images, files, pictures, texts or recordings.
leafmod skins (`zasoby/skorki/*.skd`) are XOR differences against the X210ECNI.181 factory skin that
the wizard reads from the user's own card; without it they are useless. Code patterns
(`narzedzia/sygnatury.json`) are SHA-256 digests with anchors of at most 16 bytes. Patches contain
single expected bytes (2–10 B), as OSM2Leaf tools do.

**Nie publikuj** kopii swojej karty, zrzutów pamięci radia ani PIN-u. / **Do not publish** your card
image, head unit memory dumps or the PIN.
