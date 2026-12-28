// Panel „Leafmod” w pasku bocznym HA: przejazdy (raport z logów), logi z auta, wysyłki, alerty i 12 V.
// Bez zewnętrznych bibliotek. Dane: /api/leafmod/panel/{stan,plik,raport,analizuj} (z uwierzytelnieniem HA).

const fmtB = (b) => b == null ? "–" : b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1048576).toFixed(2)} MB`;
const fmtT = (t) => t ? new Date(t * 1000).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" }) : "–";
const fmtN = (x, n = 1) => x == null ? "–" : Number(x).toLocaleString("pl-PL", { minimumFractionDigits: n, maximumFractionDigits: n });
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const STRONA = /^(raport\.html|\d\d-(jazda|ladowanie)\.html)$/;

class LeafmodPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._zakladka = "przejazdy";
    this._strona = "raport.html";
    this._stan = null;
  }

  set hass(h) {
    const pierwszy = !this._hass;
    this._hass = h;
    if (pierwszy) { this._szkielet(); this._odswiez(); this._timer = setInterval(() => this._odswiez(true), 15000); }
  }
  set narrow(n) { this._narrow = n; }
  disconnectedCallback() { clearInterval(this._timer); }

  _szkielet() {
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; height:100%; background:var(--primary-background-color); color:var(--primary-text-color);
                font-family:var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
        header { display:flex; align-items:center; gap:12px; padding:0 16px; height:56px; background:var(--app-header-background-color, var(--primary-color));
                 color:var(--app-header-text-color, #fff); font-size:20px; }
        header .tyt { flex:1; }
        nav { display:flex; gap:4px; padding:8px 16px 0; border-bottom:1px solid var(--divider-color); }
        nav button { background:none; border:0; border-bottom:2px solid transparent; padding:8px 14px; color:var(--secondary-text-color);
                     font:inherit; cursor:pointer; }
        nav button.akt { color:var(--primary-color); border-bottom-color:var(--primary-color); }
        main { padding:16px; box-sizing:border-box; }
        .karty { display:grid; grid-template-columns:repeat(auto-fill,minmax(170px,1fr)); gap:12px; margin-bottom:16px; }
        .karta { background:var(--card-background-color); border-radius:var(--ha-card-border-radius,12px); padding:12px 14px;
                 box-shadow:var(--ha-card-box-shadow,none); border:1px solid var(--divider-color); }
        .karta .l { color:var(--secondary-text-color); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }
        .karta .w { font-size:22px; margin-top:4px; }
        table { width:100%; border-collapse:collapse; background:var(--card-background-color); border-radius:8px; overflow:hidden; }
        th, td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--divider-color); font-size:14px; }
        th { color:var(--secondary-text-color); font-weight:500; }
        td.n, th.n { text-align:right; font-variant-numeric:tabular-nums; }
        button.akcja { background:var(--primary-color); color:var(--text-primary-color,#fff); border:0; border-radius:6px; padding:6px 12px;
                       font:inherit; cursor:pointer; }
        button.link { background:none; border:0; color:var(--primary-color); cursor:pointer; font:inherit; padding:0 6px; }
        iframe { width:100%; height:calc(100vh - 200px); border:0; background:#fff; border-radius:8px; }
        pre { background:var(--card-background-color); border:1px solid var(--divider-color); padding:10px; overflow:auto; max-height:60vh;
              font-size:12px; white-space:pre-wrap; word-break:break-all; }
        .pusto { color:var(--secondary-text-color); padding:24px 0; }
        .pasek { height:8px; background:var(--divider-color); border-radius:4px; overflow:hidden; }
        .pasek > div { height:100%; background:var(--primary-color); }
        .uwaga { color:var(--warning-color, #c80); }
      </style>
      <header><span class="tyt">Leafmod</span><button class="akcja" id="przelicz">Przelicz przejazdy</button></header>
      <nav>
        <button data-z="przejazdy">Przejazdy</button><button data-z="logi">Logi z auta</button>
        <button data-z="wysylki">Wysyłki</button><button data-z="auto">Alerty i 12 V</button>
      </nav>
      <main id="tresc"></main>`;
    this.shadowRoot.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => { this._zakladka = b.dataset.z; this._rysuj(); }));
    this.shadowRoot.getElementById("przelicz").addEventListener("click", async (e) => {
      e.target.disabled = true;
      try { await this._hass.callApi("POST", "leafmod/panel/analizuj"); this._raportCache = null; await this._odswiez(); }
      finally { e.target.disabled = false; }
    });
  }

  async _odswiez(cicho) {
    try { this._stan = await this._hass.callApi("GET", "leafmod/panel/stan"); this._blad = null; }
    catch (e) { this._blad = "Integracja Leafmod nie jest skonfigurowana albo nie odpowiada."; }
    if (!cicho || this._zakladka !== "przejazdy") this._rysuj();
  }

  _rysuj() {
    this.shadowRoot.querySelectorAll("nav button").forEach((b) => b.classList.toggle("akt", b.dataset.z === this._zakladka));
    const t = this.shadowRoot.getElementById("tresc");
    if (this._blad) { t.innerHTML = `<div class="pusto">${esc(this._blad)}</div>`; return; }
    if (!this._stan) { t.innerHTML = `<div class="pusto">Wczytywanie…</div>`; return; }
    ({ przejazdy: () => this._przejazdy(t), logi: () => this._logi(t), wysylki: () => this._wysylki(t), auto: () => this._auto(t) })[this._zakladka]();
  }

  _przejazdy(t) {
    const s = this._stan, j = s.przejazdy.filter((r) => r.rodzaj === "jazda");
    const km = j.reduce((a, r) => a + (r.km || 0), 0), kwh = j.reduce((a, r) => a + (r.kwh > 0 ? r.kwh : 0), 0);
    t.innerHTML = `
      <div class="karty">
        <div class="karta"><div class="l">Raport z</div><div class="w">${fmtT(s.analiza_czas)}</div></div>
        <div class="karta"><div class="l">Jazdy</div><div class="w">${j.length}</div></div>
        <div class="karta"><div class="l">Dystans</div><div class="w">${fmtN(km)} km</div></div>
        <div class="karta"><div class="l">Z baterii</div><div class="w">${fmtN(kwh, 2)} kWh</div></div>
        <div class="karta"><div class="l">Średnio</div><div class="w">${km >= 1 ? fmtN(kwh * 100 / km) : "–"} kWh/100 km</div></div>
      </div>
      <div style="margin-bottom:8px"><button class="link" id="wstecz">← raport</button><span id="gdzie" style="color:var(--secondary-text-color)"></span></div>
      <iframe id="ramka" title="Raport przejazdów"></iframe>`;
    t.querySelector("#wstecz").addEventListener("click", () => this._pokazStrone("raport.html"));
    this._pokazStrone(this._strona);
  }

  async _pokazStrone(n) {
    if (!STRONA.test(n)) return;
    this._strona = n;
    const ramka = this.shadowRoot.getElementById("ramka");
    if (!ramka) return;
    const g = this.shadowRoot.getElementById("gdzie");
    if (g) g.textContent = n === "raport.html" ? "" : "  " + n;
    const r = await this._hass.fetchWithAuth(`/api/leafmod/panel/raport?strona=${encodeURIComponent(n)}`);
    const html = r.ok ? await r.text() : `<p style="font-family:sans-serif;padding:16px">${esc(await r.text())}</p>`;
    ramka.srcdoc = html;
    ramka.onload = () => {
      const d = ramka.contentDocument;
      if (!d) return;
      d.addEventListener("click", (e) => {
        const a = e.target.closest && e.target.closest("a[href]");
        if (!a) return;
        const h = a.getAttribute("href");
        if (STRONA.test(h)) { e.preventDefault(); this._pokazStrone(h); }
        else if (h === "przejazdy.csv") { e.preventDefault(); this._pobierz(`/api/leafmod/panel/raport?strona=przejazdy.csv`, "przejazdy.csv"); }
      });
    };
  }

  _logi(t) {
    const p = this._stan.pliki;
    const suma = p.reduce((a, x) => a + x.bajtow, 0);
    t.innerHTML = p.length ? `
      <div class="karty"><div class="karta"><div class="l">Plików</div><div class="w">${p.length}</div></div>
        <div class="karta"><div class="l">Razem</div><div class="w">${fmtB(suma)}</div></div></div>
      <table><tr><th>Plik</th><th class="n">Rozmiar</th><th class="n">Generacja</th><th>Ostatnio dopisany</th><th></th></tr>
      ${p.map((x) => `<tr><td>${esc(x.nazwa)}</td><td class="n">${fmtB(x.bajtow)}</td><td class="n">${x.generacja}</td><td>${fmtT(x.czas)}</td>
        <td><button class="link" data-ogon="${esc(x.nazwa)}">końcówka</button><button class="link" data-pobierz="${esc(x.nazwa)}">pobierz</button></td></tr>`).join("")}
      </table><div id="podglad"></div>`
      : `<div class="pusto">Jeszcze nic nie przyszło. W aucie: Informacje > LeafMod > Wyślij logi do HA.</div>`;
    t.querySelectorAll("[data-ogon]").forEach((b) => b.addEventListener("click", async () => {
      const r = await this._hass.fetchWithAuth(`/api/leafmod/panel/plik?nazwa=${encodeURIComponent(b.dataset.ogon)}&ogon=40000`);
      t.querySelector("#podglad").innerHTML = `<h3>${esc(b.dataset.ogon)} – ostatnie 40 KB</h3><pre>${esc(await r.text())}</pre>`;
    }));
    t.querySelectorAll("[data-pobierz]").forEach((b) => b.addEventListener("click", () =>
      this._pobierz(`/api/leafmod/panel/plik?nazwa=${encodeURIComponent(b.dataset.pobierz)}`, b.dataset.pobierz)));
  }

  async _pobierz(url, nazwa) {
    const r = await this._hass.fetchWithAuth(url);
    if (!r.ok) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob()); a.download = nazwa; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }

  _wysylki(t) {
    const s = this._stan, b = s.biezaca;
    const trwa = b ? `<div class="karta" style="margin-bottom:16px"><div class="l">Trwa wysyłka</div>
      <div class="w">${fmtB(b.bajtow)}</div><div>${Object.keys(b.pliki).map(esc).join(", ") || "łączenie…"}</div></div>` : "";
    t.innerHTML = trwa + (s.wysylki.length ? `<table><tr><th>Koniec</th><th class="n">Przesłane</th><th class="n">Czas</th><th>Pliki</th><th></th></tr>
      ${s.wysylki.map((w) => `<tr><td>${fmtT(w.koniec)}</td><td class="n">${fmtB(w.bajtow)}</td><td class="n">${Math.round(w.koniec - w.start)} s</td>
        <td>${Object.entries(w.pliki).map(([n, x]) => `${esc(n)} (${fmtB(x)})`).join(", ") || "nic nowego"}</td>
        <td>${w.przerwana ? '<span class="uwaga">przerwana</span>' : ""}</td></tr>`).join("")}</table>`
      : `<div class="pusto">Brak wysyłek.</div>`);
  }

  _auto(t) {
    const a = this._stan.alerty, k = a.aku || {}, kan = this._stan.kanaly || {};
    t.innerHTML = `
      <div class="karty">
        <div class="karta"><div class="l">Auto ostatnio pytało</div><div class="w">${fmtT(a.ostatnie_odpytanie)}</div></div>
        <div class="karta"><div class="l">12 V teraz</div><div class="w">${k.teraz ? fmtN(k.teraz, 2) + " V" : "–"}</div></div>
        <div class="karta"><div class="l">12 V przed READY</div><div class="w">${k.przed_ready ? fmtN(k.przed_ready, 2) + " V" : "–"}</div></div>
        <div class="karta"><div class="l">Stan 12 V</div><div class="w">${esc(k.stan || "–")}</div>
          ${(k.alarmy || []).length ? `<div class="uwaga">${k.alarmy.map(esc).join(", ")}</div>` : ""}</div>
      </div>
      <h3>Alerty czekające na auto</h3>
      ${a.aktywne.length ? `<table><tr><th>Id</th><th>Poziom</th><th>Tytuł</th><th>Wygasa</th></tr>${a.aktywne.map((x) =>
        `<tr><td>${esc(x.id)}</td><td>${esc(x.poziom)}</td><td>${esc(x.tytul)}</td><td>${fmtT(x.wygasa)}</td></tr>`).join("")}</table>`
        : `<div class="pusto">Brak.</div>`}
      <h3>Kanały OpenCARWINGS – ostatnie zapytanie</h3>
      ${Object.keys(kan).length ? `<table><tr><th>Kanał</th><th>Kiedy</th></tr>${Object.entries(kan).map(([n, x]) =>
        `<tr><td>${esc(n)}</td><td>${fmtT(x)}</td></tr>`).join("")}</table>` : `<div class="pusto">Od startu HA żaden kanał nie był pobierany.</div>`}`;
  }
}

customElements.define("leafmod-panel", LeafmodPanel);
