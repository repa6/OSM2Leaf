"""Kanały OpenCARWINGS dla nawigacji ZE0: OCW pyta HA (POST z lokalizacją auta), HA odsyła slajdy.

Dawniej: integracja leaf_kanaly (most HTTP) + aplikacja AppDaemona leaf_kanaly. Teraz całość tutaj.
Kanały: test, dom, brama, nagrzej, pogoda_dom, pogoda_tu, ladowarki. Ustawienia: słownik `kanaly`
w opcjach integracji (ten sam układ co dawny leaf_kanaly.yaml AppDaemona; brak sekcji = kanał
pokazuje, czego brakuje). Logika działa w wątku wykonawcy HA: sieć (Open-Meteo, RainViewer,
Elocity, EIPA) i rysowanie PNG nie blokują pętli zdarzeń.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import ladowarki as LAD
from . import pogoda as P
from . import slajdy as S

_LOGGER = logging.getLogger(__name__)
NIEDOSTEPNE = (None, "unavailable", "unknown", "")
KANALY = ("test", "dom", "brama", "nagrzej", "pogoda_dom", "pogoda_tu", "ladowarki")


def _log(msg, level="INFO"):
    _LOGGER.log(getattr(logging, str(level).upper(), logging.INFO), msg)


class Kanaly:
    def __init__(self, hass: HomeAssistant, cfg: dict) -> None:
        self.hass = hass
        self.args = cfg or {}
        self._ostatni_impuls = 0.0
        self._nagrzej_stop = None          # (czas końca, poprzednie stany) przy nagrzewaniu bez skryptu
        self._lad = LAD.Ladowarki(hass.config.path(".storage", "leafmod.ladowarki_cache.json"), _log)
        self.ostatnie: dict[str, float] = {}

    # ------------------------------------------------------------ wejście (wątek wykonawcy)

    def obsluz(self, kanal: str, payload: dict) -> list[dict]:
        t0 = time.monotonic()
        try:
            slides = self._kanal(kanal, payload or {})
        except Exception as e:   # noqa: BLE001 – auto zawsze dostaje odpowiedź
            _LOGGER.exception("Błąd kanału %s", kanal)
            slides = [S.slide("BŁĄD", f"Kanał {kanal}: błąd po stronie HA", str(e)[:300], save=False)]
        self.ostatnie[kanal] = time.time()
        _LOGGER.debug("%s: %d slajd(y), %.1f s", kanal, len(slides), time.monotonic() - t0)
        return slides

    def nauka_ladowarek(self) -> None:
        lat, lon = self._dom_lat_lon()
        if lat is not None:
            self._lad.ucz_w_tle(lat, lon, float(self.args.get("ladowarki", {}).get("promien_km", 15)))

    def _kanal(self, kanal, payload):
        now = dt_util.now().strftime("%H:%M")
        if kanal == "test":
            return S.slajd_test(now)
        brak = self._brak_sekcji(kanal)
        if brak:
            return [S.slide("KONFIGURACJA", f"Kanał {kanal}: brak ustawień",
                            f"Uzupełnij sekcję „{brak}” w opcjach integracji Leafmod.", save=False)]
        if kanal == "dom":
            return S.slajdy_dom(self._energia(), self._temperatury(), now)
        if kanal == "brama":
            return S.slajd_brama(self._brama(payload), now)
        if kanal == "nagrzej":
            return S.slajd_nagrzej(self._nagrzej(), now)
        if kanal == "pogoda_dom":
            return self._pogoda_dom(now)
        if kanal == "pogoda_tu":
            return self._pogoda_tu(payload, now)
        if kanal == "ladowarki":
            return self._ladowarki(payload)
        return [S.slide("NIEZNANY KANAŁ", kanal or "?", save=False)]

    def _brak_sekcji(self, kanal):
        potrzebne = {"dom": ("dom", "temperatury"), "brama": ("brama",), "nagrzej": ("nagrzej",)}.get(kanal, ())
        for k in potrzebne:
            if not self.args.get(k):
                return k
        return None

    # ------------------------------------------------------------ stan HA

    def _st(self, entity):
        return self.hass.states.get(entity) if entity else None

    def get_state(self, entity, attribute=None):
        st = self._st(entity)
        if st is None:
            return None
        if attribute is None:
            return st.state
        if attribute == "last_changed":
            return st.last_changed
        if attribute == "last_triggered":
            return st.attributes.get("last_triggered")
        return st.attributes.get(attribute)

    def _f(self, entity):
        v = self.get_state(entity)
        if v in NIEDOSTEPNE:
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    def _temp(self, entity):
        """Temperatura z czujnika albo – dla encji climate – z current_temperature."""
        if entity and entity.startswith("climate."):
            try:
                return float(self.get_state(entity, "current_temperature"))
            except (TypeError, ValueError):
                return None
        return self._f(entity)

    def _w(self, entity):
        """Moc w W niezależnie od jednostki encji (W / kW)."""
        v = self._f(entity)
        if v is None:
            return None
        unit = self.get_state(entity, "unit_of_measurement") or "W"
        return v * 1000 if unit.lower() == "kw" else v

    def _dom_lat_lon(self):
        return self.hass.config.latitude, self.hass.config.longitude

    @staticmethod
    def _lat_lon(payload):
        try:
            lat, lon = float(payload.get("lat")), float(payload.get("lon"))
        except (TypeError, ValueError):
            return None, None
        if lat == 0 and lon == 0:
            return None, None
        return lat, lon

    def _usluga(self, domena, usluga, dane):
        self.hass.services.call(domena, usluga, dane, blocking=False)

    def _uruchom(self, entity, zmienne=None):
        """Skrypt / przycisk / przełącznik / automatyzacja – co kto ma do „impulsu”."""
        d = entity.split(".", 1)[0]
        if d == "script":
            dane = {"entity_id": entity}
            if zmienne:
                dane["variables"] = zmienne
            self._usluga("script", "turn_on", dane)
        elif d in ("button", "input_button"):
            self._usluga(d, "press", {"entity_id": entity})
        elif d == "automation":
            self._usluga("automation", "trigger", {"entity_id": entity})
        else:
            self._usluga("homeassistant", "turn_on", {"entity_id": entity})

    # ------------------------------------------------------------ kanał dom

    def _energia(self):
        c = self.args["dom"]
        missing = []
        grid = self.get_state(c.get("grid_status"))
        grid_ok = None if grid in NIEDOSTEPNE else (grid == c.get("grid_ok", "OnGrid"))
        if grid_ok is None:
            missing.append("sieć")
        lte = self.get_state(c.get("lte_backup"))
        lte_backup = None if lte in NIEDOSTEPNE else (lte == "on")
        if lte_backup is None:
            missing.append("internet")
        soc, endur = self._f(c.get("soc")), self._f(c.get("endur"))
        pv, klima = self._w(c.get("pv")), self._w(c.get("klima"))
        dom_eps = grid_ok is False
        dom = self._w(c.get("house_eps") if dom_eps and c.get("house_eps") else c.get("house"))
        for name, val in (("SoC", soc), ("PV", pv), ("dom", dom), ("klima", klima)):
            if val is None:
                missing.append(name)
        return {"grid_ok": grid_ok, "lte_backup": lte_backup, "soc": soc,
                "endur_h": endur, "pv_w": pv, "dom_w": dom, "dom_eps": dom_eps,
                "klima_w": klima, "missing": missing}

    def _status(self, climate):
        """GRZ/CHŁ tylko gdy naprawdę grzeje/chłodzi (hvac_action), nie sam tryb."""
        if not climate:
            return None
        state = self.get_state(climate)
        if state in NIEDOSTEPNE:
            return "---"
        action = self.get_state(climate, "hvac_action")
        if action not in NIEDOSTEPNE:
            return {"heating": "GRZ", "cooling": "CHŁ"}.get(action, "OFF")
        return {"heat": "GRZ", "cool": "CHŁ", "off": "OFF", "fan_only": "WENT",
                "dry": "OSU", "auto": "AUTO", "heat_cool": "AUTO"}.get(state, state.upper())

    def _temperatury(self):
        return [{"name": r["name"], "t": self._temp(r.get("temp")),
                 "status": None if r.get("zewn") else self._status(r.get("climate")),
                 "zewn": bool(r.get("zewn"))} for r in self.args["temperatury"]]

    # ------------------------------------------------------------ kanał brama

    def _brama(self, payload):
        c = self.args["brama"]
        lat, lon = self._lat_lon(payload)
        hlat, hlon = self._dom_lat_lon()
        dist = None if lat is None or hlat is None else P.dystans_m(lat, lon, hlat, hlon)
        czujnik = c.get("czujnik")
        st = self.get_state(czujnik)
        prev = {"on": "OTWARTA", "open": "OTWARTA", "off": "ZAMKNIĘTA", "closed": "ZAMKNIĘTA"}.get(st, "NIEZNANY")
        out = {"prev": prev, "dist_m": dist, "note": ""}
        if dist is None:
            return dict(out, result="no_location")
        if dist > float(c.get("promien_m", 500)):
            return dict(out, result="out_of_range")
        left = float(c.get("odstep_s", 45)) - (time.time() - self._ostatni_impuls)
        if left > 0:
            return dict(out, result="cooldown", note=f"{left:.0f} s")
        if prev != "NIEZNANY":
            lc = self.get_state(czujnik, "last_changed")
            if lc and (dt_util.utcnow() - lc).total_seconds() < float(c.get("ruch_s", 30)):
                return dict(out, result="moving")
        akcja = c.get("encja") or c.get("script")
        if not akcja:
            return dict(out, result="pulse", note="brak encji impulsu")
        self._uruchom(akcja)
        self._ostatni_impuls = time.time()
        result = {"ZAMKNIĘTA": "open", "OTWARTA": "close"}.get(prev, "pulse")
        _LOGGER.info("Brama: impuls (%s), odległość %.0f m", result, dist)
        return dict(out, result=result)

    # ------------------------------------------------------------ kanał nagrzej

    def _nagrzej(self):
        c = self.args["nagrzej"]
        tryb = c.get("tryb")
        mode = "heat" if not tryb or self.get_state(tryb) == c.get("tryb_grzanie", "grzanie") else "cool"
        if c.get("hvac_mode") in ("heat", "cool"):
            mode = c["hvac_mode"]
        target, minutes = float(c.get("nastawa", 23)), int(c.get("minuty", 120))
        rooms = [{"name": r["name"], "t": self._temp(r.get("temp") or r.get("climate")), "target": target}
                 for r in c.get("pokoje", [])]
        klimy = [r["climate"] for r in c.get("pokoje", []) if r.get("climate")]
        skrypt = c.get("script")
        tz = dt_util.get_default_time_zone()

        if skrypt:                                         # własny skrypt użytkownika (jak dawniej)
            if self.get_state(skrypt) == "on":
                lt = self.get_state(skrypt, "last_triggered")
                stop = None
                if lt:
                    stop = (dt_util.as_utc(lt) + timedelta(minutes=minutes)).astimezone(tz).strftime("%H:%M")
                return {"result": "running", "mode": mode, "rooms": rooms, "stop": stop}
            self._uruchom(skrypt, {"tryb": mode, "nastawa": target, "minuty": minutes, "klimy": klimy})
        else:                                              # wbudowane: nastawa teraz, powrót po czasie
            if self._nagrzej_stop and self._nagrzej_stop[0] > time.time():
                stop = dt_util.utc_from_timestamp(self._nagrzej_stop[0]).astimezone(tz).strftime("%H:%M")
                return {"result": "running", "mode": mode, "rooms": rooms, "stop": stop}
            przed = {e: (self.get_state(e), self.get_state(e, "temperature")) for e in klimy}
            self._usluga("climate", "set_temperature", {"entity_id": klimy, "hvac_mode": mode, "temperature": target})
            self._nagrzej_stop = (time.time() + minutes * 60, przed, mode, target)
            self.hass.loop.call_soon_threadsafe(self._zaplanuj_powrot, minutes * 60)
        stop = (dt_util.now() + timedelta(minutes=minutes)).strftime("%H:%M")
        _LOGGER.info("Nagrzej dom: %s %s° na %d min", mode, target, minutes)
        return {"result": "started", "mode": mode, "rooms": rooms, "stop": stop}

    def _zaplanuj_powrot(self, sekundy):
        from homeassistant.helpers.event import async_call_later
        async_call_later(self.hass, sekundy, self._powrot)

    async def _powrot(self, _now) -> None:
        """Przywróć poprzednie ustawienia tam, gdzie nikt w międzyczasie nic nie zmienił."""
        if not self._nagrzej_stop:
            return
        _, przed, mode, target = self._nagrzej_stop
        self._nagrzej_stop = None
        for e, (stan, temp) in przed.items():
            st = self.hass.states.get(e)
            if st is None or st.state != mode or float(st.attributes.get("temperature") or 0) != target:
                continue
            if stan in ("off", "unavailable", "unknown", None):
                await self.hass.services.async_call("climate", "set_hvac_mode", {"entity_id": e, "hvac_mode": "off"})
            else:
                await self.hass.services.async_call("climate", "set_temperature",
                                                    {"entity_id": e, "hvac_mode": stan, "temperature": temp})

    # ------------------------------------------------------------ pogoda

    def _trend_stacji(self, entity):
        """Zmiana ciśnienia ze stacji za ostatnie 3 h (hPa) albo None (historia z recordera)."""
        try:
            from homeassistant.components.recorder import history
            start = dt_util.utcnow() - timedelta(hours=3)
            hist = history.state_changes_during_period(self.hass, start, None, entity, include_start_time_state=True)
            first = None
            for st in hist.get(entity, []):
                try:
                    first = float(st.state)
                    break
                except (TypeError, ValueError):
                    continue
            cur = self._f(entity)
            if first is None or cur is None or abs(cur - first) > 15:   # nierealne – błąd odczytu
                return None
            return cur - first
        except Exception as e:   # noqa: BLE001 – bez recordera po prostu bez trendu ze stacji
            _LOGGER.debug("historia ciśnienia: %r", e)
            return None

    def _pogoda_dom(self, now):
        c = (self.args.get("pogoda") or {}).get("stacja") or {}
        lat, lon = self._dom_lat_lon()
        om_now, past, future = P.open_meteo(lat, lon)
        st = {"t": self._f(c.get("t")), "feels": self._f(c.get("odczuwalna")),
              "dew": self._f(c.get("rosa")), "rh": self._f(c.get("wilgotnosc")),
              "p": self._f(c.get("cisnienie")), "wind": om_now["wind"], "pr": 0.0}
        for k, v in st.items():
            if v is None:
                st[k] = om_now.get(k)
        rain = self._f(c.get("opad_h"))
        mokro = None if rain is None else rain > 0
        dp = self._trend_stacji(c["cisnienie"]) if c.get("cisnienie") else None
        p = P.analiza(st, past, future, dp3h=dp, mokro_wstecz=mokro)
        tz = dt_util.get_default_time_zone()
        return [S.slajd_pogoda(p, "POGODA · DOM", now, now), P.radar_slide(lat, lon, "RADAR · DOM", tz)]

    def _pogoda_tu(self, payload, now):
        lat, lon = self._lat_lon(payload)
        if lat is None:
            cnv = S.Canvas("POGODA · TU", now)
            cnv.text(S.W // 2, 130, "BRAK LOKALIZACJI", S.AMBER, 28, bold=True, anchor="mm")
            cnv.text(S.W // 2, 176, "włącz udostępnianie lokalizacji", S.GREY, 16, anchor="mm")
            cnv.text(S.W // 2, 200, "dla tego kanału w OpenCARWINGS", S.GREY, 16, anchor="mm")
            return [S.slide("POGODA TU", "Brak lokalizacji auta", img=cnv.b64(), save=False)]
        hlat, hlon = self._dom_lat_lon()
        right = now
        if hlat is not None:
            d = P.dystans_m(hlat, hlon, lat, lon)
            right = "DOM" if d < 1000 else f"{d / 1000:.0f} km {P.kierunek(hlat, hlon, lat, lon)}"
        om_now, past, future = P.open_meteo(lat, lon)
        p = P.analiza(om_now, past, future)
        return [S.slajd_pogoda(p, "POGODA · TU", right, now),
                P.radar_slide(lat, lon, "RADAR · TU", dt_util.get_default_time_zone())]

    # ------------------------------------------------------------ ładowarki

    def _ladowarki(self, payload):
        c = self.args.get("ladowarki", {})
        lat, lon = self._lat_lon(payload)
        kategorie = LAD.kategorie_z_ha(c, self.get_state)
        return self._lad.kanal(lat, lon, c, kategorie, dt_util.now().replace(tzinfo=None))
