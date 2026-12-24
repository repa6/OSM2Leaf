# Lektor: paczki głosu

Nawigacja nie czyta tekstu. Gra gotowe klipy (688, z czego 559 tłumaczymy) i skleja je według
swojej tabeli w komunikaty, np. „Za” + „200 metrów” + „Fotoradar.”. Polski lektor to więc zestaw
559 nagrań, które kreator wkłada do archiwum głosu na karcie (`SPEECH/IT/GID/SIT00000.GID`).

**Paczka lektora** to folder `~/leaf/lektory/<nazwa>/`:

| plik | co to |
|---|---|
| `NNN.wav` | nagranie klipu NNN (numer z `voice-pl.tsv`), 22 050 Hz, mono, 16 bit |
| `lektor.json` | opis: nazwa, silnik, głos, ustawienia, źródło i licencja nagrań |
| `teksty.tsv` | co mówi każdy klip tej paczki |
| `raport.txt` | klipy, których długość odstaje od tekstu (do odsłuchania) |

Paczka nie musi być pełna: brakujące klipy kreator uzupełnia Piperem (gosia). Można więc podmienić
tylko kilka komunikatów, np. sam fotoradar.

## W kreatorze

Łatka **Polski lektor** → następne pytanie: **Lektor**. Do wyboru Piper (gosia, darmowy, nagrywa się
sam przy budowie) i każda paczka z `~/leaf/lektory`. Podsumowanie planu pokazuje wybraną paczkę.

## Narzędzie `narzedzia/lektor.py`

Uruchamiaj pythonem, który ma biblioteki danego silnika (np. `~/leaf/glos-venv/bin/python`).

```
lektor.py silniki                                    # silniki i głosy
lektor.py probka --silnik gemini --glos Callirrhoe   # 3 komunikaty do odsłuchu
lektor.py nagraj --silnik gemini --glos Callirrhoe --nazwa gemini-callirrhoe --opis "Gemini, Callirrhoe"
lektor.py lista
lektor.py sprawdz gemini-callirrhoe
lektor.py odsluch gemini-callirrhoe                  # wszystkie komunikaty sklejone jak w radiu
lektor.py importuj ~/nagrania.zip --nazwa moj-glos --zrodlo "nagrałem sam"
```

- `probka` dopisuje nagrania do strony `Downloads/navi leaf/glos/probki/index.html`, więc kolejne
  próby (inny głos, inne polecenie) są obok siebie. `--tekst "..."` (można kilka razy) zmienia teksty.
- `nagraj` pomija klipy, które już są w paczce - można przerwać (Ctrl+C) i wznowić. `--tylko 264,187`
  nagrywa wybrane klipy, `--nadpisz` nagrywa od nowa. Każde nagranie jest sprawdzane długością:
  gdy model coś dopowie albo ucina, nagrywa jeszcze raz (do 3 razy), a odstające wpisuje w `raport.txt`.
- `odsluch` robi stronę `Downloads/navi leaf/glos/<nazwa>/index.html`: każdy z 1118 komunikatów po
  polsku i po angielsku, po obróbce jak na karcie (kliknięcie słowa odtwarza sam klip).

## Silniki

### piper - lokalnie, darmowo

Polskie głosy Pipera (gosia, darkman, mc_speech, ...). `--tempo` to `length_scale` (domyślnie 0.95,
więcej = wolniej). Wymaga `piper-tts` (`uv pip install --python ~/leaf/glos-venv/bin/python piper-tts`).
Modele pobierają się raz z huggingface.co.

### gemini - Gemini TTS przez Google Cloud (płatne, najlepsza jakość)

Najbardziej naturalny głos, sterowany poleceniem stylu. Cały lektor (559 klipów, kilkanaście minut
mowy) kosztuje ok. pół dolara. Klucz: konto serwisowe z integracji Google Cloud w HA (skrypt czyta
`/mnt/z/.storage/core.config_entries`; dysk HA podmontuj `sudo mount -t drvfs Z: /mnt/z`) albo
`CLOUD_TTS_KEY` (klucz API z Google Cloud). Potrzebne `google-auth requests`.

W projekcie Google Cloud raz:
1. włącz **Agent Platform API** (`aiplatform.googleapis.com`) - komunikat błędu podaje link,
2. kontu serwisowemu nadaj rolę **Vertex AI User** (Uprawnienia → Przyznaj dostęp).

Model domyślny `gemini-3.1-flash-tts-preview` (`--model`).

### gemini-api - ten sam model przez Gemini API (darmowo, tylko próbki)

Plan darmowy Gemini API to ok. 10 zapytań na dobę (reset o 9:00 czasu polskiego) - na `probka`
wystarczy, na cały lektor nie. Klucz z integracji Google Generative AI w HA albo `GEMINI_API_KEY`.

### polly - Amazon Polly (Jacek, Jan, Ewa, Maja, Ola)

Głosy standardowe Jacek, Jan, Ewa i Maja to dawna IVONA - tak, ten Jacek z filmików z lat
dwutysięcznych. Ola to nowszy głos neuronowy. Wymaga `boto3` i konta AWS: użytkownik IAM z
uprawnieniem `polly:SynthesizeSpeech`, klucze przez `aws configure` albo `AWS_ACCESS_KEY_ID` /
`AWS_SECRET_ACCESS_KEY` (region `AWS_REGION`, domyślnie eu-central-1). Głosy standardowe mają
duży darmowy próg AWS, poza nim cały lektor to grosze. `--tempo 110` = 110% szybkości.

```
lektor.py nagraj --silnik polly --glos Jacek --nazwa jacek --opis "Jacek (IVONA), dla żartu"
```

Starych programów IVONA leafmod nie używa i nie rozprowadza - Polly to legalne, aktualne wydanie
tych głosów.

### Własny silnik

Plik `~/leaf/lektory/silniki/<nazwa>.py`, potem `--silnik <nazwa>`:

```python
OPIS = 'mój syntezator'          # opcjonalnie
GLOSY = ['jeden', 'drugi']       # opcjonalnie, do "lektor.py silniki"
ROWNOLEGLE = 1                   # ile nagrań naraz (domyślnie 1)

def synteza(tekst, glos, opcje):
    # opcje: {'styl': ..., 'tempo': ..., 'model': ...} z wiersza poleceń
    ...
    return probki_int16, czestotliwosc   # mono; przeliczenie na 22 050 Hz robi lektor.py
```

## Polecenie stylu (Gemini)

`--styl` przyjmuje nazwę gotowego stylu albo własny tekst polecenia:

| styl | polecenie |
|---|---|
| `nawigacja-pl` (domyślny) | głos nawigacji, niski, ciepły, przyjemny; spokojnie i pewnie, ale żwawo, normalne tempo, bez pauz i przeciągania; dokładnie podany tekst |
| `nawigacja-en` | to samo po angielsku |
| `kontroler` | głęboki, miły głos, spokojnie, ale stanowczo, jak kontroler lotów |
| `brak` | bez polecenia |

Wskazówki z prób: polecenie idzie osobnym polem, nigdy przed tekstem (inaczej model je przeczyta);
słowo „spokojnie” bez dopisku o tempie model zamienia na „wolno”, więc warto napisać wprost „normalne
tempo, bez przeciągania”. Najpierw `probka` z kilkoma wariantami, potem `nagraj`.

## Własne teksty

`--teksty plik.tsv` (klip<TAB>angielski<TAB>polski) zmienia, co mówią wybrane klipy - np. paczka
z absurdalnymi tekstami dla żartu. Teksty domyślne: `OSM2Leaf/skins/polish-ui/voice-pl.tsv` z
poprawkami z `zasoby/teksty/lektor-poprawki.tsv`. Numery klipów i ich angielskie znaczenie pokazuje
strona `odsluch` (kliknięcie słowa).

## Własne nagrania

`lektor.py importuj FOLDER|PLIK.zip --nazwa N` bierze pliki `NNN.wav` (także mp3/ogg/flac przez
ffmpeg, dowolna częstotliwość, stereo zamieni na mono), przelicza na 22 050 Hz i sprawdza paczkę.
`--zrodlo` zapisuje w `lektor.json`, skąd są nagrania i na jakiej licencji.

## Licencje, w skrócie

To nie porada prawna - sprawdź warunki usługi, zanim udostępnisz paczkę.
- **Google Cloud TTS**: nagrań można używać we własnych aplikacjach i materiałach; nie wolno nimi
  trenować innych modeli głosu.
- **Gemini API**: Google nie rości sobie praw do wygenerowanych treści, odpowiadasz za ich użycie.
- **Amazon Polly**: AWS nie ogranicza przechowywania i ponownego używania wygenerowanej mowy.
- **Piper**: zależy od karty modelu (głosy mają różne licencje).
- **Nagrania fabryczne** (angielskie klipy na stronie odsłuchu) - tylko do odsłuchu u siebie.
