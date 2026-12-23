# Alert protocol

[Polski](../pl/protokol-alertow.md) · [← README](../../../README.en.md)

Car (`zrodla/alerty.c`, `zrodla/aead.h`) ↔ Home Assistant (`ha/custom_components/leaf_alerty/protokol.py`).
Transport: plain HTTP/1.0 (there is no TLS in the head unit). Confidentiality and authenticity:
**ChaCha20-Poly1305** (RFC 8439) with a shared 32 B key.

## Request

```
GET <path>?v=1&n=<nonce, 24 hex>&s=<shown ids, comma-separated>&m=<tag, 32 hex> HTTP/1.0
Host: <host>
```

- `n`: 12 B nonce = head unit start counter (`wba.cnt`) | tick | request number; never repeats,
- `s`: ids of alerts shown since the previous request (acknowledgement),
- `m`: the ChaCha20-Poly1305 tag of an empty plaintext with AAD `"LA1q|" + n_hex + "|" + s`.

HA answers **404** to anything that fails the check: wrong version, format or tag.

## Response (200)

Binary body: `nonce_s (12 B) || ciphertext || tag (16 B)`, AAD `"LA1r|" + n` (the 12 B request nonce).
Decrypted text, UTF-8:

```
T <HA unix time>
A <id>\t<level 0|1|2>\t<seconds>\t<title>\t<text>
...
```

- level: 0 info, 1 warning, 2 alarm,
- title up to 40 characters, text up to 90; characters the unit's fonts lack are replaced (dashes, quotes, ellipsis),
- `id`: `[A-Za-z0-9_-]{1,16}`.

After a request with `s`, HA removes the acknowledged alerts from the queue and fires the event
`leaf_alert_pokazany`. Expired alerts (`waznosc_min`) disappear by themselves.

## Settings in the unit: `\SystemSD\WBA.CFG`

```
host=…  port=80  sciezka=/api/leaf_alerty/p  klucz=<64 hex>  co_ile=180  start=60
```

Optionally `test=1`: instead of the network the program reads `\SystemSD\wba_test.txt` (for emulator
tests). The log `wba.log` (up to 64 KB) contains neither the key nor the texts.

## Implementation agreement

`aead.h` was checked with the RFC 8439 §2.8.2 test vector and 300 random cases compared with the Python
`cryptography` library. The C ↔ Python exchange was checked by a test: valid request, altered `s`
rejected, wrong key rejected, response decrypted in C.
