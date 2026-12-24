# Voice packs

The navigation does not read text. It plays recorded clips (688, of which we translate 559) and
joins them by its own table into prompts, e.g. “In” + “200 metres” + “Speed camera”. A Polish voice
is therefore a set of 559 recordings that the wizard puts into the voice archive on the card
(`SPEECH/IT/GID/SIT00000.GID`).

A **voice pack** is the folder `~/leaf/lektory/<name>/`:

| file | what |
|---|---|
| `NNN.wav` | recording of clip NNN (number from `voice-pl.tsv`), 22,050 Hz, mono, 16 bit |
| `lektor.json` | description: name, engine, voice, settings, source and licence of the recordings |
| `teksty.tsv` | what each clip of this pack says |
| `raport.txt` | clips whose length does not match their text (to listen to) |

A pack need not be complete: the wizard fills missing clips with Piper (gosia), so a pack can replace
just a few prompts, e.g. only the speed camera.

## In the wizard

Patch **Polish voice** → next question: **Voice**. Choices: Piper (gosia, free, recorded during the
build) and every pack in `~/leaf/lektory`. The plan summary shows the chosen pack.

## The tool `narzedzia/lektor.py`

Run it with a Python that has the engine's libraries (e.g. `~/leaf/glos-venv/bin/python`).

```
lektor.py silniki                                    # engines and voices
lektor.py probka --silnik gemini --glos Callirrhoe   # 3 prompts to listen to
lektor.py nagraj --silnik gemini --glos Callirrhoe --nazwa gemini-callirrhoe --opis "Gemini, Callirrhoe"
lektor.py lista
lektor.py sprawdz gemini-callirrhoe
lektor.py odsluch gemini-callirrhoe                  # every prompt joined as on the radio
lektor.py importuj ~/recordings.zip --nazwa my-voice --zrodlo "recorded myself"
```

- `probka` adds recordings to `Downloads/navi leaf/glos/probki/index.html`, so successive tries
  (another voice, another prompt) sit side by side. `--tekst "..."` (repeatable) changes the texts.
- `nagraj` skips clips already in the pack - you can stop (Ctrl+C) and resume. `--tylko 264,187`
  records chosen clips, `--nadpisz` records again. Every recording is checked by length: when the model
  adds or cuts something, it records again (up to 3 times) and lists the outliers in `raport.txt`.
- `odsluch` makes `Downloads/navi leaf/glos/<name>/index.html`: all 1118 prompts in Polish and English,
  processed as on the card (clicking a word plays that clip).

## Engines

### piper - local, free

Polish Piper voices (gosia, darkman, mc_speech, ...). `--tempo` is `length_scale` (default 0.95,
higher = slower). Needs `piper-tts`. Models download once from huggingface.co.

### gemini - Gemini TTS via Google Cloud (paid, best quality)

The most natural voice, steered by a style prompt. The whole voice (559 clips, about a quarter of an
hour of speech) costs about half a dollar. Credentials: the service account of the Google Cloud
integration in HA (read from `/mnt/z/.storage/core.config_entries`; mount the HA share with
`sudo mount -t drvfs Z: /mnt/z`) or `CLOUD_TTS_KEY`. Needs `google-auth requests`.

Once in the Google Cloud project:
1. enable **Agent Platform API** (`aiplatform.googleapis.com`) - the error message gives the link,
2. give the service account the **Vertex AI User** role (IAM → Grant access).

Default model `gemini-3.1-flash-tts-preview` (`--model`).

### gemini-api - the same model via the Gemini API (free, samples only)

The Gemini API free tier is about 10 requests a day - enough for `probka`, not for a whole voice.
Key from the Google Generative AI integration in HA or `GEMINI_API_KEY`.

### polly - Amazon Polly (Jacek, Jan, Ewa, Maja, Ola)

The standard voices Jacek, Jan, Ewa and Maja are the former IVONA voices - yes, the Jacek of Polish
2000s internet videos. Ola is a newer neural voice. Needs `boto3` and an AWS account: an IAM user
allowed `polly:SynthesizeSpeech`, keys via `aws configure` or `AWS_ACCESS_KEY_ID` /
`AWS_SECRET_ACCESS_KEY` (region `AWS_REGION`, default eu-central-1). `--tempo 110` = 110% speed.

leafmod neither uses nor distributes old IVONA software - Polly is the legal, current release of
these voices.

### Your own engine

A file `~/leaf/lektory/silniki/<name>.py`, then `--silnik <name>`:

```python
OPIS = 'my synthesiser'          # optional
GLOSY = ['one', 'two']           # optional, for "lektor.py silniki"
ROWNOLEGLE = 1                   # recordings at once (default 1)

def synteza(tekst, glos, opcje):
    # opcje: {'styl': ..., 'tempo': ..., 'model': ...} from the command line
    ...
    return samples_int16, sample_rate   # mono; lektor.py resamples to 22,050 Hz
```

## Style prompt (Gemini)

`--styl` takes a preset name or your own prompt text: `nawigacja-pl` (default), `nawigacja-en`,
`kontroler`, `brak`. Lessons from the trials: the prompt goes in a separate field, never before the
text (the model would read it aloud); “calm” without a word about pace becomes “slow”, so say
“normal pace, no drawn-out words”. Try variants with `probka` first, then `nagraj`.

## Own texts and recordings

`--teksty file.tsv` (clip<TAB>english<TAB>polish) changes what chosen clips say. `lektor.py importuj
FOLDER|FILE.zip --nazwa N` takes `NNN.wav` files (also mp3/ogg/flac via ffmpeg, any rate, stereo is
mixed to mono), resamples to 22,050 Hz and checks the pack. `--zrodlo` records the source and licence.

## Licences, briefly

Not legal advice - check the service terms before sharing a pack. Google Cloud TTS: usable in your
applications and media, not for training other voice models. Gemini API: Google claims no ownership,
you are responsible for use. Amazon Polly: AWS places no restrictions on storing and reusing generated
speech. Piper: per model card. Factory recordings (the English clips on the listening page): for
listening on your own computer only.
