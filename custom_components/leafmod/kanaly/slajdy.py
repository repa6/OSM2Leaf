"""Renderowanie slajdów kanałów danych OpenCARWINGS (450x270, styl G1000).

Czyste funkcje: dostają gotowe dane (dict), zwracają slajd w formacie OCW.
Nie importują niczego z AppDaemona, więc można je testować poza HA.
"""
import base64
import io
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 450, 270          # rozdzielczość slajdu podana przez autora OCW
HDR = 34                 # wysokość paska nagłówka
IMG_LIMIT = 15480        # limit img_base64 z dokumentacji OCW (bajty)

# Kolory funkcjonalne (semantyka G1000) – nie używać dekoracyjnie.
BLACK = (0, 0, 0)
HEADER = (26, 26, 26)
LINE = (60, 60, 60)
GREY = (138, 138, 138)
WHITE = (255, 255, 255)
GREEN = (0, 224, 0)       # stan OK / działa
CYAN = (0, 255, 255)      # nastawa / wydane polecenie
MAGENTA = (255, 0, 255)   # prognoza / plan
AMBER = (255, 176, 0)     # uwaga
RED = (255, 48, 48)       # awaria

_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
_font_cache = {}


def _font(size, bold=False):
    key = (size, bold)
    if key not in _font_cache:
        name = "JetBrainsMono-Bold.ttf" if bold else "JetBrainsMono-Regular.ttf"
        try:
            _font_cache[key] = ImageFont.truetype(os.path.join(_FONT_DIR, name), size)
        except OSError:
            _font_cache[key] = ImageFont.load_default(size=size)
    return _font_cache[key]


class Canvas:
    def __init__(self, title, right="", right_color=GREY):
        self.img = Image.new("RGB", (W, H), BLACK)
        self.d = ImageDraw.Draw(self.img)
        self.d.rectangle([0, 0, W, HDR], fill=HEADER)
        self.text(12, HDR // 2, title, WHITE, 20, bold=True, anchor="lm")
        if right:
            self.text(W - 12, HDR // 2, right, right_color, 18, anchor="rm")

    def text(self, x, y, s, color=WHITE, size=18, bold=False, anchor="ls"):
        self.d.text((x, y), s, fill=color, font=_font(size, bold), anchor=anchor)

    def hline(self, y, x0=8, x1=W - 8):
        self.d.line([x0, y, x1, y], fill=LINE, width=1)

    def vline(self, x, y0, y1):
        self.d.line([x, y0, x, y1], fill=LINE, width=1)

    def box(self, x0, y0, x1, y1, color):
        self.d.rectangle([x0, y0, x1, y1], outline=color, width=2)

    def b64(self, extra=None):
        return encode_png(self.img, extra)


FUNKCJONALNE = [WHITE, GREY, GREEN, CYAN, MAGENTA, AMBER, RED]


def _paleta(extra=None):
    """Stała paleta: tła, kolory funkcjonalne i ich półtony (wygładzanie tekstu)."""
    cols = [BLACK, HEADER, LINE, (90, 90, 90)]
    for c in FUNKCJONALNE:
        cols.append(c)
        for k in (0.25, 0.5, 0.75):
            cols.append(tuple(int(v * k) for v in c))
            cols.append(tuple(int(h + (v - h) * k) for v, h in zip(c, HEADER)))
    for c in extra or []:
        if c not in cols:
            cols.append(c)
    cols = cols[:256]
    flat = [v for c in cols for v in c]
    pal = Image.new("P", (1, 1))
    pal.putpalette(flat + [0] * (768 - len(flat)))
    return pal


def encode_png(img, extra=None):
    """PNG ze stałą paletą (kolory funkcjonalne nie dryfują); w razie potrzeby
    zmniejsza liczbę kolorów, aż obraz zmieści się w limicie OCW."""
    buf = io.BytesIO()
    img.quantize(palette=_paleta(extra), dither=Image.Dither.NONE).save(
        buf, format="PNG", optimize=True)
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    if len(data) <= IMG_LIMIT:
        return data
    for colors in (24, 16, 12, 8):
        buf = io.BytesIO()
        img.quantize(colors=colors, method=Image.Quantize.MEDIANCUT).save(
            buf, format="PNG", optimize=True)
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        if len(data) <= IMG_LIMIT:
            return data
    return None   # nie mieści się – slajd pójdzie bez obrazka


def slide(title1, title2, onscreen="", img=None, tts="", bell=False, save=True,
          map_point=None):
    s = {"title1": title1[:32], "title2": title2[:128], "bell": bell, "save": save}
    if onscreen:
        s["onscreen"] = onscreen[:1024]
    if tts:
        s["tts"] = tts
    if img:
        s["img_base64"] = img
    if map_point:
        s["map_point"] = map_point
    return s


# ---------------------------------------------------------------- formatery

def fmt_kw(w):
    if w is None:
        return "---"
    if abs(w) < 1000:
        return f"{w:.0f} W"
    return f"{w / 1000:.1f} kW"


def fmt_t(t):
    if t is None:
        return "--.-°"
    return f"{t:.1f}°"


def fmt_h(h):
    if h is None:
        return "---"
    return f"{h:.0f} h" if h >= 10 else f"{h:.1f} h"


# ---------------------------------------------------------------- kanał testowy

def slajd_test(now):
    c = Canvas("TEST · 450×270", now)
    d = c.d
    d.rectangle([0, 0, W - 1, H - 1], outline=WHITE)
    for x in range(50, W, 50):
        c.vline(x, HDR, H)
        c.text(x + 2, H - 4, str(x), GREY, 12)
    for y in range(50, H, 50):
        c.hline(y, 0, W)
        c.text(2, y - 2, str(y), GREY, 12)
    for x, y in ((0, 0), (W - 10, 0), (0, H - 10), (W - 10, H - 10)):
        d.rectangle([x, y, x + 9, y + 9], fill=RED)
    c.text(60, 76, "ĄĆĘŁŃÓŚŹŻ ąćęłńóśźż", WHITE, 20)
    c.text(60, 104, "rozmiar 14 · 16 · 18", WHITE, 14)
    c.text(60, 130, "rozmiar 18", WHITE, 18)
    c.text(60, 162, "rozmiar 24", WHITE, 24)
    for i, col in enumerate((GREEN, CYAN, MAGENTA, AMBER, RED, GREY)):
        d.rectangle([60 + i * 52, 190, 100 + i * 52, 225], fill=col)
    img = c.b64()
    return [slide("TEST ĄĆĘŁŃÓŚŹŻ", "Kalibracja: siatka co 50 px, narożniki czerwone",
                  "Sprawdź: czy widać 4 czerwone narożniki, czy polskie znaki "
                  "w tytule i tutaj wyglądają dobrze (ąćęłńóśźż).",
                  img=img, tts="Test channel", save=False)]


# ---------------------------------------------------------------- kanał 1: dom

def slajdy_dom(e, temps, now):
    """e: dane energii, temps: lista pomieszczeń. Zwraca 2 slajdy."""
    problems_tts, problems_txt = [], []
    if e["grid_ok"] is False:
        problems_tts.append("Grid fault")
        problems_txt.append("sieć: awaria")
    if e["lte_backup"] is True:
        problems_tts.append("Internet on backup")
        problems_txt.append("internet: łącze zapasowe")
    if e["missing"]:
        problems_tts.append("Data missing")
        problems_txt.append("brak danych: " + ", ".join(e["missing"]))

    # --- slajd 1: energia
    c = Canvas("DOM · ENERGIA", now)
    y, step, xv = 72, 34, 150
    rows = []
    if e["grid_ok"] is None:
        rows.append(("SIEĆ", "BRAK DANYCH", AMBER))
    elif e["grid_ok"]:
        rows.append(("SIEĆ", "DZIAŁA", GREEN))
    else:
        rows.append(("SIEĆ", "AWARIA", RED))
    if e["lte_backup"] is None:
        rows.append(("INTERNET", "BRAK DANYCH", AMBER))
    elif e["lte_backup"]:
        rows.append(("INTERNET", "BACKUP", AMBER))
    else:
        rows.append(("INTERNET", "DZIAŁA", GREEN))
    for label, val, col in rows:
        c.text(12, y, label, GREY, 18)
        c.text(xv, y, val, col, 20)
        y += step
    c.text(12, y, "MAGAZYN", GREY, 18)
    c.text(xv, y, "---" if e["soc"] is None else f"{e['soc']:.0f}%", WHITE, 20)
    c.text(262, y, "ENDUR", GREY, 18)
    c.text(338, y, fmt_h(e["endur_h"]), MAGENTA, 20)
    y += step
    c.text(12, y, "PV", GREY, 18)
    if e["pv_w"] is not None and e["pv_w"] < 50:
        c.text(xv, y, "BRAK PRODUKCJI", GREY, 20)
    else:
        c.text(xv, y, fmt_kw(e["pv_w"]), WHITE, 20)
    y += step
    c.text(12, y, "DOM", GREY, 18)
    c.text(xv, y, fmt_kw(e["dom_w"]), WHITE, 20)
    if e["dom_eps"]:
        c.text(262, y, "EPS", AMBER, 18)
    y += step
    c.text(12, y, "KLIMA", GREY, 18)
    c.text(xv, y, fmt_kw(e["klima_w"]), WHITE, 20)

    ok = not problems_tts
    summary = "Wszystko OK" if ok else "; ".join(problems_txt)
    soc_txt = "---" if e["soc"] is None else f"{e['soc']:.0f}%"
    onscreen = (f"Sieć: {rows[0][1]}. Internet: {rows[1][1]}. "
                f"Magazyn: {soc_txt}, autonomia {fmt_h(e['endur_h'])} (prognoza). "
                f"PV: {fmt_kw(e['pv_w'])}. Dom: {fmt_kw(e['dom_w'])}"
                f"{' (EPS)' if e['dom_eps'] else ''}. Klima: {fmt_kw(e['klima_w'])}.")
    s1 = slide("DOM · ENERGIA", summary, onscreen, img=c.b64(),
               tts="All parameters OK" if ok else ", ".join(problems_tts),
               bell=not ok)

    # --- slajd 2: temperatury
    zewn = next((r for r in temps if r["zewn"]), None)
    c = Canvas("DOM · TEMP", f"ZEWN {fmt_t(zewn['t']) if zewn else '--'}")
    rooms = [r for r in temps if not r["zewn"]]
    left, right = rooms[:5], rooms[5:]
    for col_x, items in ((10, left), (232, right)):
        y = 70
        for r in items:
            c.text(col_x, y, r["name"], GREY, 18)
            c.text(col_x + 104, y, fmt_t(r["t"]), WHITE, 18)
            st = r["status"] or "---"
            c.text(col_x + 172, y, st, GREY if st in ("OFF", "---") else WHITE, 18)
            y += 38
    c.vline(224, HDR + 10, 254)
    onscreen = "; ".join(f"{r['name']} {fmt_t(r['t'])} {r['status'] or ''}".strip()
                         for r in temps)
    s2 = slide("DOM · TEMP", f"Zewn. {fmt_t(zewn['t']) if zewn else '--'}",
               onscreen, img=c.b64())
    return [s1, s2]


# ---------------------------------------------------------------- kanał 2: brama

BRAMA_TEKSTY = {
    "open":         ("OTWIERANIE", CYAN, "Gate opening"),
    "close":        ("ZAMYKANIE", CYAN, "Gate closing"),
    "pulse":        ("IMPULS", CYAN, "Gate pulse sent"),
    "out_of_range": ("POZA STREFĄ", AMBER, "Gate out of range"),
    "no_location":  ("BRAK LOKALIZACJI", AMBER, "Gate no location"),
    "cooldown":     ("ODCZEKAJ", AMBER, "Gate wait"),
    "moving":       ("W RUCHU", AMBER, "Gate moving"),
    "error":        ("BŁĄD", RED, "Gate error"),
}


def slajd_brama(b, now):
    label, col, tts = BRAMA_TEKSTY[b["result"]]
    c = Canvas("BRAMA", now)
    c.text(12, 74, "STAN PRZED", GREY, 18)
    c.text(170, 74, b["prev"], AMBER if b["prev"] == "NIEZNANY" else WHITE, 20)
    c.text(W // 2, 140, label, col, 40, bold=True, anchor="mm")
    sent = b["result"] in ("open", "close", "pulse")
    c.text(12, 206, "IMPULS", GREY, 18)
    c.text(170, 206, "WYSŁANY" if sent else "NIE WYSŁANO", GREEN if sent else GREY, 20)
    c.text(12, 242, "ODLEGŁOŚĆ", GREY, 18)
    dist = "---" if b["dist_m"] is None else (
        f"{b['dist_m']:.0f} m" if b["dist_m"] < 1000 else f"{b['dist_m'] / 1000:.1f} km")
    c.text(170, 242, dist, WHITE, 20)
    if b.get("note"):
        c.text(W - 12, 242, b["note"], GREY, 16, anchor="rs")
    title2 = f"{label.capitalize()} · stan przed: {b['prev'].lower()}"
    return [slide("BRAMA", title2, f"{title2}. Impuls: "
                  f"{'wysłany' if sent else 'nie wysłano'}. Odległość: {dist}.",
                  img=c.b64(), tts=tts, bell=True, save=False)]


# ---------------------------------------------------------------- kanał 3: nagrzej

def slajd_nagrzej(n, now):
    if n["result"] == "started":
        status, scol = ("URUCHOMIONO", GREEN)
        tts = "Heating activated" if n["mode"] == "heat" else "Cooling activated"
    elif n["result"] == "running":
        status, scol = ("JUŻ DZIAŁA", AMBER)
        tts = "Heating already active" if n["mode"] == "heat" else "Cooling already active"
    else:
        status, scol, tts = ("BŁĄD", RED, "Heating error")
    c = Canvas("NAGRZEJ DOM", status, scol)
    mode_txt = "GRZANIE" if n["mode"] == "heat" else "CHŁODZENIE"
    c.text(12, 66, "TRYB", GREY, 18)
    c.text(150, 66, mode_txt, WHITE, 20)
    y = 108
    for r in n["rooms"]:
        c.text(12, y, r["name"], GREY, 18)
        c.text(170, y, fmt_t(r["t"]), WHITE, 20)
        c.text(262, y, "→", GREY, 20)
        c.text(300, y, f"{r['target']:.0f}°", CYAN, 20)
        y += 36
    c.text(12, 248, "AUTO-STOP", GREY, 18)
    c.text(170, 248, n["stop"] or "---", MAGENTA, 20)
    rooms = ", ".join(f"{r['name'].lower()} {fmt_t(r['t'])}" for r in n["rooms"])
    target = n["rooms"][0]["target"] if n["rooms"] else 23
    title2 = (f"{status.capitalize()} · {mode_txt.lower()} do {target:.0f}° · "
              f"stop {n['stop'] or '---'}")
    return [slide("NAGRZEJ DOM", title2, f"{title2}. Teraz: {rooms}.",
                  img=c.b64(), tts=tts, bell=True, save=False)]


# ---------------------------------------------------------------- kanały pogody

def slajd_pogoda(p, title, right, now):
    """p: wynik leaf_pogoda.analiza(). Slajd 1: warunki, trend, prognoza, ryzyko."""
    c = Canvas(title, right or now)
    n = p["now"]
    c.text(12, 82, fmt_t(n["t"]), WHITE, 32, bold=True)
    c.text(128, 60, "ODCZ", GREY, 16)
    c.text(178, 60, fmt_t(n["feels"]), WHITE, 16)
    c.text(128, 82, "ROSA", GREY, 16)
    c.text(178, 82, fmt_t(n["dew"]), WHITE, 16)
    c.text(262, 60, "hPa", GREY, 16)
    c.text(306, 60, "---" if n["p"] is None else f"{n['p']:.0f}", WHITE, 16)
    c.text(262, 82, "3h", GREY, 16)
    c.text(306, 82, p["trend_txt"], WHITE, 16)
    c.hline(96)
    hours = p["hours"][:6]
    colw = 72
    for i, h in enumerate(hours):
        x = 12 + i * colw
        c.text(x, 120, h["hh"], GREY, 16)
        c.text(x, 146, f"{h['t']:.0f}°", MAGENTA, 20)
    c.text(12, 172, p["opad_txt"], MAGENTA if p["opad"] else GREY, 16)

    risk = p["risk"]
    if risk:
        lvl_col = RED if risk["level"] == "red" else AMBER
        c.box(8, 186, W - 8, H - 8, lvl_col)
        c.text(20, 214, risk["head"], lvl_col, 20, bold=True)
        c.text(20, 242, risk["detail"], lvl_col, 16)
    else:
        c.text(12, 214, "BEZ OSTRZEŻEŃ", GREY, 18)
    title2 = (f"{fmt_t(n['t'])}, {p['trend_txt']}" +
              (f" · {risk['head'].lower()}" if risk else ""))
    p_txt = "---" if n["p"] is None else f"{n['p']:.0f}"
    on = (f"Teraz {fmt_t(n['t'])} (odczuwalna {fmt_t(n['feels'])}, rosa {fmt_t(n['dew'])}). "
          f"Ciśnienie {p_txt} hPa, {p['trend_txt']}. "
          f"{p['opad_txt']}. " +
          (f"{risk['head']} – {risk['detail']}." if risk else "Bez ostrzeżeń."))
    return slide(title.replace(" · ", " "), title2, on, img=c.b64(), save=True)