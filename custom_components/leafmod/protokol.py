"""Protokół alertów Leaf (wersja 1) – bez zależności od HA, testowalny osobno.

Auto (wb_alerty.dll w nawigacji) odpytuje HA po gołym HTTP przez modem TCU (w systemie radia
nie ma TLS), więc każde zapytanie i odpowiedź są chronione ChaCha20-Poly1305 (RFC 8439)
wspólnym kluczem 32 B:

  zapytanie:  GET <ścieżka>?v=1&n=<nonce 24 hex>&s=<pokazane id, po przecinku>[&a=<8 hex>]&m=<tag 32 hex>
              m = tag AEAD(klucz, nonce=n, tekst=b"", aad=b"LA1q|" + n_hex + b"|" + s [+ b"|a=" + a])
              a (opcjonalne) = akumulator 12 V z auta: bajty napięcie przed READY, szczyt w READY,
              teraz (każde w 1/16 V, 0 = brak), stan<<4 | alarmy (patrz akumulator()).
              Bajty 0-3 nonce to licznik uruchomień radia (little endian).
              (uwierzytelnia auto; obcy dostają 404, jakby adresu nie było)
  odpowiedź:  200 application/octet-stream: nonce_serwera(12) || szyfrogram || tag(16)
              AEAD(klucz, nonce_serwera, treść, aad=b"LA1r|" + nonce_auta) – wiąże z zapytaniem
  treść:      "T <unix>\\n" + po jednej linii na alert:
              "A <id>\\t<poziom 0|1|2>\\t<sekund na ekranie>\\t<tytuł>\\t<tekst>\\n"  (UTF-8)

Podsłuchujący widzi tylko, że auto pyta i ile bajtów wraca; treści alertów ani klucza nie.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

WERSJA = "1"
POZIOMY = {"info": 0, "uwaga": 1, "alarm": 2}
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,16}$")
MAKS_TYTUL = 40         # znaki; tyle mieści pasek na ekranie nawigacji
MAKS_TEKST = 90


@dataclass
class Zapytanie:
    nonce: bytes
    pokazane: list[str]
    aku: str | None = None

    @property
    def uruchomienie(self) -> int:
        return int.from_bytes(self.nonce[:4], "little")


STANY_12V = {0: "brak danych", 1: "bez ładowania", 2: "ładowanie", 3: "podtrzymanie", 4: "za niskie", 5: "przepięcie"}
ALARMY_12V = {1: "słaby na starcie", 2: "rozładowany na starcie", 4: "przetwornica nie ładuje", 8: "za niskie w READY"}


def akumulator(a: str) -> dict:
    """8 hex z auta -> napięcia w V (None = brak), stan i alarmy."""
    b = bytes.fromhex(a)
    v = lambda x: round(x / 16, 2) if x else None
    alarmy = [t for bit, t in ALARMY_12V.items() if b[3] & bit]
    stan = STANY_12V.get(b[3] >> 4, "brak danych")
    if stan == "przepięcie":
        alarmy.append("przepięcie")
    return {"przed_ready": v(b[0]), "szczyt": v(b[1]), "teraz": v(b[2]), "stan": stan, "alarmy": alarmy}


def klucz_z_hex(hx: str) -> bytes:
    k = bytes.fromhex(hx.strip())
    if len(k) != 32:
        raise ValueError("klucz musi mieć 32 bajty (64 znaki hex)")
    return k


def sprawdz_zapytanie(klucz: bytes, q: dict) -> Zapytanie | None:
    """None = nieprawidłowe (zła wersja, format albo tag)."""
    try:
        if q.get("v") != WERSJA:
            return None
        n_hex = q.get("n", "")
        s = q.get("s", "")
        m = bytes.fromhex(q.get("m", ""))
        n = bytes.fromhex(n_hex)
        a = q.get("a")
        if len(n) != 12 or len(m) != 16 or len(s) > 200 or (a is not None and not re.fullmatch(r"[0-9a-f]{8}", a)):
            return None
        aad = b"LA1q|" + n_hex.encode() + b"|" + s.encode() + (b"|a=" + a.encode() if a is not None else b"")
        ChaCha20Poly1305(klucz).decrypt(n, m, aad)        # pusty tekst: sprawdza sam tag
        ids = [x for x in s.split(",") if x and ID_RE.match(x)]
        return Zapytanie(n, ids, a)
    except Exception:          # zły hex, zły tag – wszystko to samo: nie wpuszczamy
        return None


_ZAMIANY = str.maketrans({"–": "-", "—": "-", "…": "...", "„": '"', "”": '"', "“": '"', "’": "'", "‘": "'", "\u00a0": " "})


def _czysc(t: str, maks: int) -> str:
    """Jedna linia, znaki, które mają czcionki radia (ASCII + polskie + °), przycięta do `maks`."""
    t = re.sub(r"[\t\r\n]+", " ", str(t)).translate(_ZAMIANY).strip()
    return t if len(t) <= maks else t[: maks - 3].rstrip() + "..."


def tresc(teraz: int, alerty: list[dict]) -> bytes:
    linie = [f"T {int(teraz)}"]
    for a in alerty:
        linie.append("A %s\t%d\t%d\t%s\t%s" % (
            a["id"], POZIOMY.get(a.get("poziom", "uwaga"), 1), int(a.get("sekundy", 15)),
            _czysc(a.get("tytul", ""), MAKS_TYTUL), _czysc(a.get("tekst", ""), MAKS_TEKST)))
    return ("\n".join(linie) + "\n").encode("utf-8")


def odpowiedz(klucz: bytes, z: Zapytanie, plain: bytes) -> bytes:
    ns = os.urandom(12)
    return ns + ChaCha20Poly1305(klucz).encrypt(ns, plain, b"LA1r|" + z.nonce)
