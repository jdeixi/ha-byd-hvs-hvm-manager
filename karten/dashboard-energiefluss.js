/*
 * Eigene Reiter von 2.0 im Dashboard „BYD Akku“: Energiefluss, Verbraucher, Grundlast, Einstrahlung.
 *
 * Das Dashboard selbst kommt unverändert aus dem Karten-Paket 1.x. Diese Datei setzt sich davor: Sie lässt das Dashboard
 * bauen, stellt „Energiefluss“ an den Anfang und die anderen ans Ende. Geöffnet wird weiter mit „Akku“.
 * Einstellungen des Dashboards (zusätzlich zu denen von 1.x, auch im Formular „Dashboard bearbeiten“):
 *   energiefluss: true (Vorgabe) | false = ohne den Reiter | "start" = mit diesem Reiter öffnen (im Formular auch oben bei
 *     „Beim Öffnen“). Ein gewählter Start-Reiter (auch card.default) gilt auf jedem Gerät einmal neu, danach wieder der
 *     zuletzt angetippte (nicht bei selbst festgelegten Reitern, card.tabs).
 *   verbraucher, grundlast, einstrahlung: ohne Angabe = nur, wenn die Karte etwas zu zeigen hat | true = immer | false = nie
 *   same_as: /lovelace/solar   nimmt die Reiter samt Einstellungen von der Reiter-Karte dieser Seite, bei jedem Öffnen neu
 *     gelesen (Z-138, wie bei byd-akku-neo3). Dann gelten genau diese Reiter. Ist die Seite nicht lesbar oder ohne
 *     Reiter-Karte, gilt wieder das, was das Dashboard selbst findet.
 *   energiefluss_karte, verbraucher_karte, grundlast_karte, einstrahlung_karte: { … }   Einstellungen der Karte (siehe dort)
 * Wer seine Reiter selbst festgelegt hat (card.tabs), bekommt nichts dazu.
 */
const FBM_D = {
  de: { an: "anzeigen", start: "anzeigen und damit öffnen", aus: "nicht anzeigen", auto: "anzeigen, wenn es Daten dafür gibt", immer: "immer anzeigen", feld: "Reiter „{n}“", merken: "Danach merkt sich jedes Gerät den zuletzt angetippten Reiter.", wie: "Reiter übernehmen von", wie_nein: "nichts übernehmen", wie_h: "Nimmt die Reiter einer anderen Seite samt Einstellungen, bei jedem Öffnen neu. Dann gelten nur diese Reiter.", karte: "Einstellungen der Karte „{n}“",
    energiefluss: "Energiefluss", verbraucher: "Verbraucher", grundlast: "Grundlast", einstrahlung: "Einstrahlung", falsch: "energiefluss: true, false oder start", falsch2: "{k}: true oder false",
    verbraucher_h: "Braucht einzelne Geräte im Energie-Dashboard", grundlast_h: "Braucht einen Zähler für Netz oder Haus im Energie-Dashboard oder den Sensor vom Hausverbrauch", einstrahlung_h: "Braucht einen Sensor der Einstrahlung in W/m², zum Beispiel von einer Wetterstation" },
  en: { an: "show", start: "show and open with it", aus: "do not show", auto: "show if there is data for it", immer: "always show", feld: "“{n}” tab", merken: "After that, each device remembers the tab last tapped.", wie: "Copy the tabs from", wie_nein: "copy nothing", wie_h: "Takes the tabs of another page with their settings, read again each time you open this one. Then only those tabs apply.", karte: "Settings of the “{n}” card",
    energiefluss: "Energy flow", verbraucher: "Consumers", grundlast: "Base load", einstrahlung: "Irradiance", falsch: "energiefluss: true, false or start", falsch2: "{k}: true or false",
    verbraucher_h: "Needs individual devices in the energy dashboard", grundlast_h: "Needs a meter for grid or home in the energy dashboard or the sensor of the home consumption", einstrahlung_h: "Needs an irradiance sensor in W/m², for example from a weather station" },
};
// I18N-START (von werkzeuge/karten_sprachen.mjs erzeugt – Texte nur in dashboard-energiefluss.i18n.json ändern)
const FBM_I18N = {
  it: {"an":"mostra","start":"mostra e apri con questa","aus":"non mostrare","auto":"mostra se ci sono dati","immer":"mostra sempre","feld":"Linguetta «{n}»","merken":"Poi ogni dispositivo ricorda l’ultima linguetta toccata.","wie":"Copia le linguette da","wie_nein":"non copiare nulla","wie_h":"Prende le linguette di un’altra pagina con le loro impostazioni, rilette a ogni apertura. Valgono allora solo quelle.","karte":"Impostazioni della scheda «{n}»","energiefluss":"Flusso energia","verbraucher":"Dispositivi","grundlast":"Carico base","einstrahlung":"Irraggiamento","falsch":"energiefluss: true, false o start","falsch2":"{k}: true o false","verbraucher_h":"Richiede singoli dispositivi nella dashboard Energia","grundlast_h":"Richiede un contatore per la rete o la casa nella dashboard Energia oppure il sensore del consumo della casa","einstrahlung_h":"Richiede un sensore di irraggiamento in W/m², ad esempio di una stazione meteo"},
  fr: {"an":"afficher","start":"afficher et ouvrir avec cet onglet","aus":"ne pas afficher","auto":"afficher s’il y a des données","immer":"toujours afficher","feld":"Onglet « {n} »","merken":"Ensuite, chaque appareil retient le dernier onglet touché.","wie":"Reprendre les onglets de","wie_nein":"ne rien reprendre","wie_h":"Reprend les onglets d’une autre page avec leurs réglages, relus à chaque ouverture. Seuls ces onglets s’appliquent alors.","karte":"Réglages de la carte « {n} »","energiefluss":"Flux d’énergie","verbraucher":"Appareils","grundlast":"Talon","einstrahlung":"Rayonnement","falsch":"energiefluss: true, false ou start","falsch2":"{k}: true ou false","verbraucher_h":"Nécessite des appareils individuels dans le tableau de bord Énergie","grundlast_h":"Nécessite un compteur pour le réseau ou la maison dans le tableau de bord Énergie, ou le capteur de la consommation de la maison","einstrahlung_h":"Nécessite un capteur de rayonnement en W/m², par exemple celui d’une station météo"},
  es: {"an":"mostrar","start":"mostrar y empezar por ella","aus":"no mostrar","auto":"mostrar si hay datos para ella","immer":"mostrar siempre","feld":"Pestaña «{n}»","merken":"Después, cada dispositivo recuerda la última pestaña que se ha tocado.","wie":"Copiar las pestañas de","wie_nein":"no copiar nada","wie_h":"Toma las pestañas de otra página con sus ajustes y las vuelve a leer cada vez que se abre. Entonces solo valen esas.","karte":"Ajustes de la tarjeta «{n}»","energiefluss":"Flujo de energía","verbraucher":"Aparatos","grundlast":"Consumo base","einstrahlung":"Radiación solar","falsch":"energiefluss: true, false o start","falsch2":"{k}: true o false","verbraucher_h":"Necesita aparatos individuales en el panel de energía","grundlast_h":"Necesita un contador de la red o de la casa en el panel de energía, o el sensor del consumo de la casa","einstrahlung_h":"Necesita un sensor de radiación solar en W/m², por ejemplo de una estación meteorológica"},
  pt: {"an":"mostrar","start":"mostrar e abrir com este separador","aus":"não mostrar","auto":"mostrar se houver dados para isso","immer":"mostrar sempre","feld":"Separador «{n}»","merken":"Depois, cada dispositivo memoriza o último separador em que tocou.","wie":"Copiar os separadores de","wie_nein":"não copiar nada","wie_h":"Usa os separadores de outra página com as respetivas definições, lidos de novo a cada abertura. Só esses contam então.","karte":"Definições do cartão «{n}»","energiefluss":"Fluxo de energia","verbraucher":"Aparelhos","grundlast":"Consumo base","einstrahlung":"Radiação solar","falsch":"energiefluss: true, false ou start","falsch2":"{k}: true ou false","verbraucher_h":"Requer dispositivos individuais no painel Energia","grundlast_h":"Requer um contador da rede ou da casa no painel Energia, ou o sensor do consumo da casa","einstrahlung_h":"Requer um sensor de radiação solar em W/m², por exemplo de uma estação meteorológica"},
  cs: {"an":"zobrazit","start":"zobrazit a otevírat jako první","aus":"nezobrazovat","auto":"zobrazit, pokud pro ni jsou data","immer":"zobrazit vždy","feld":"Záložka „{n}“","merken":"Potom si každé zařízení pamatuje záložku, na kterou se naposledy klepnulo.","wie":"Převzít záložky z","wie_nein":"nic nepřebírat","wie_h":"Převezme záložky jiné stránky i s nastavením, při každém otevření znovu. Platí pak jen tyto záložky.","karte":"Nastavení karty „{n}“","energiefluss":"Tok energie","verbraucher":"Spotřebiče","grundlast":"Stálý odběr","einstrahlung":"Sluneční záření","falsch":"energiefluss: true, false nebo start","falsch2":"{k}: true nebo false","verbraucher_h":"Vyžaduje jednotlivé spotřebiče v ovládacím panelu Energie","grundlast_h":"Vyžaduje měřič sítě nebo domu v ovládacím panelu Energie, nebo senzor spotřeby domu","einstrahlung_h":"Vyžaduje senzor slunečního záření ve W/m², například z meteostanice"},
  pl: {"an":"pokazuj","start":"pokazuj i otwieraj jako pierwszą","aus":"nie pokazuj","auto":"pokazuj, gdy są do tego dane","immer":"zawsze pokazuj","feld":"Zakładka „{n}”","merken":"Potem każde urządzenie pamięta ostatnio wybraną zakładkę.","wie":"Przejmij zakładki z","wie_nein":"nic nie przejmuj","wie_h":"Przejmuje zakładki innej strony wraz z ustawieniami, przy każdym otwarciu od nowa. Wtedy obowiązują tylko te zakładki.","karte":"Ustawienia karty „{n}”","energiefluss":"Przepływ energii","verbraucher":"Odbiorniki","grundlast":"Stały pobór","einstrahlung":"Nasłonecznienie","falsch":"energiefluss: true, false lub start","falsch2":"{k}: true lub false","verbraucher_h":"Wymaga poszczególnych urządzeń w panelu Energia","grundlast_h":"Wymaga licznika sieci lub domu w panelu Energia albo czujnika zużycia domu","einstrahlung_h":"Wymaga czujnika nasłonecznienia w W/m², na przykład ze stacji pogodowej"},
  sl: {"an":"prikaži","start":"prikaži in začni s tem zavihkom","aus":"ne prikaži","auto":"prikaži, če so zanj podatki","immer":"vedno prikaži","feld":"Zavihek „{n}“","merken":"Potem si vsaka naprava zapomni zavihek, ki ste ga nazadnje tapnili.","wie":"Prevzemi zavihke s strani","wie_nein":"ne prevzemi ničesar","wie_h":"Prevzame zavihke druge strani skupaj z nastavitvami, ob vsakem odpiranju znova. Potem veljajo samo ti zavihki.","karte":"Nastavitve kartice „{n}“","energiefluss":"Pretok energije","verbraucher":"Porabniki","grundlast":"Osnovna poraba","einstrahlung":"Sončno sevanje","falsch":"energiefluss: true, false ali start","falsch2":"{k}: true ali false","verbraucher_h":"Potrebuje posamezne naprave na nadzorni plošči Energija","grundlast_h":"Potrebuje števec za omrežje ali hišo na nadzorni plošči Energija ali senzor porabe hiše","einstrahlung_h":"Potrebuje senzor sončnega sevanja v W/m², na primer z vremenske postaje"},
  hr: {"an":"prikaži","start":"prikaži i otvori na tom jezičku","aus":"ne prikazuj","auto":"prikaži ako za to postoje podaci","immer":"uvijek prikaži","feld":"Jezičak „{n}”","merken":"Nakon toga svaki uređaj pamti jezičak koji je zadnji dodirnut.","wie":"Preuzmi jezičke sa stranice","wie_nein":"ne preuzimaj ništa","wie_h":"Preuzima jezičke druge stranice s postavkama, ponovno pri svakom otvaranju. Tada vrijede samo ti jezičci.","karte":"Postavke kartice „{n}”","energiefluss":"Tok energije","verbraucher":"Potrošači","grundlast":"Bazna potrošnja","einstrahlung":"Sunčevo zračenje","falsch":"energiefluss: true, false ili start","falsch2":"{k}: true ili false","verbraucher_h":"Potrebni su pojedinačni uređaji na nadzornoj ploči Energija","grundlast_h":"Potrebno je brojilo za mrežu ili kuću na nadzornoj ploči Energija ili senzor potrošnje kuće","einstrahlung_h":"Potreban je senzor sunčevog zračenja u W/m², na primjer s meteorološke postaje"},
  sk: {"an":"zobraziť","start":"zobraziť a otvoriť ako prvú","aus":"nezobrazovať","auto":"zobraziť, ak sú na to údaje","immer":"vždy zobraziť","feld":"Záložka „{n}“","merken":"Potom si každé zariadenie pamätá záložku, na ktorú ste naposledy ťukli.","wie":"Prevziať záložky z","wie_nein":"nič nepreberať","wie_h":"Prevezme záložky inej stránky aj s nastaveniami, pri každom otvorení znova. Potom platia len tieto záložky.","karte":"Nastavenia karty „{n}“","energiefluss":"Tok energie","verbraucher":"Spotrebiče","grundlast":"Stály odber","einstrahlung":"Slnečné žiarenie","falsch":"energiefluss: true, false alebo start","falsch2":"{k}: true alebo false","verbraucher_h":"Vyžaduje jednotlivé zariadenia v energetickom paneli","grundlast_h":"Vyžaduje merač siete alebo domu v energetickom paneli alebo senzor spotreby domu","einstrahlung_h":"Vyžaduje senzor slnečného žiarenia vo W/m², napríklad z meteostanice"},
  nl: {"an":"tonen","start":"tonen en ermee openen","aus":"niet tonen","auto":"tonen als er gegevens voor zijn","immer":"altijd tonen","feld":"Tabblad “{n}”","merken":"Daarna onthoudt elk apparaat het laatst aangetikte tabblad.","wie":"Tabbladen overnemen van","wie_nein":"niets overnemen","wie_h":"Neemt de tabbladen van een andere pagina met hun instellingen over, bij elk openen opnieuw. Dan gelden alleen die tabbladen.","karte":"Instellingen van de kaart “{n}”","energiefluss":"Energiestroom","verbraucher":"Verbruikers","grundlast":"Basislast","einstrahlung":"Instraling","falsch":"energiefluss: true, false of start","falsch2":"{k}: true of false","verbraucher_h":"Vereist individuele apparaten in het energiedashboard","grundlast_h":"Vereist een meter voor net of huis in het energiedashboard, of de sensor van het huisverbruik","einstrahlung_h":"Vereist een instralingssensor in W/m², bijvoorbeeld van een weerstation"},
};
// I18N-END
Object.assign(FBM_D, FBM_I18N);
const FBM_STRATEGIE = "ll-strategy-dashboard-byd-akku", FBM_KARTE = "custom:pv-energiefluss-card";
// Einstellung → Karte; die Reihenfolge ist die der Reiter hinter denen von 1.x
const FBM_DAZU = { verbraucher: "haus-verbraucher-card", grundlast: "haus-grundlast-card", einstrahlung: "pv-ertrag-card" };
const FBM_ALLE = { energiefluss: "pv-energiefluss-card", ...FBM_DAZU };
// die vier Reiter, die reiter-neo-card ohne eigene Angabe zeigt
const FBM_REITER = ["custom:pv-statistik-neo-card", "custom:mppt-heatmap-neo-card", "custom:sonnen-vorschau-neo-card", "custom:akku-neo-card"];
// Texte in der Sprache von Home Assistant; eine Sprache, die es nicht gibt, und ein Text, der darin fehlt, auf Englisch
const fbmText = (hass, sprache) => {
  const l = sprache || (hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || "";
  const g = String(l).toLowerCase().split(/\W/)[0]; // „pt-BR“ → pt
  return Object.prototype.hasOwnProperty.call(FBM_D, g) ? { ...FBM_D.en, ...FBM_D[g] } : FBM_D.en;
};
const FBM_NICHTS = "-"; // Auswahl „nichts übernehmen“ (ein leerer Wert fiele aus der Liste)
const fbmObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
// wie Home Assistant: alte Form { type, options: {…} } → { type, … }
const fbmNorm = (c) => { const o = c || {}; return Object.keys(o).length === 2 && fbmObj(o.options) && "type" in o ? { type: o.type, ...o.options } : o; };
const fbmEigene = (c) => fbmObj(c.card) && Array.isArray(c.card.tabs) && c.card.tabs.length > 0;
const fbmKarte = (c, k) => (fbmObj(c[`${k}_karte`]) ? c[`${k}_karte`] : {});

/* Welche der drei Karten hat etwas zu zeigen? Fragt die Energie-Einstellungen höchstens drei Sekunden lang; kommt keine Antwort,
 * gilt die letzte. Eine Karte sagt selbst, ob sie damit etwas anfangen kann (hatDaten). */
let fbmPrefs = null;
async function fbmDaten(config, hass) {
  const c = fbmNorm(config), da = [];
  if (fbmEigene(c)) return da;
  const offen = Object.keys(FBM_DAZU).filter((k) => c[k] !== false);
  if (offen.some((k) => c[k] !== true) && hass && hass.callWS) {
    let uhr;
    const neu = await Promise.race([hass.callWS({ type: "energy/get_prefs" }).catch(() => null), new Promise((r) => { uhr = setTimeout(() => r(null), 3000); })]);
    clearTimeout(uhr); if (neu) fbmPrefs = neu;
  }
  for (const k of offen) {
    const K = customElements.get(FBM_DAZU[k]);
    try { if (K && (c[k] === true || (await K.hatDaten(hass, fbmPrefs, { type: `custom:${FBM_DAZU[k]}`, ...fbmKarte(c, k) })))) da.push(k); } catch (e) { console.warn("[dashboard]", k, e); }
  }
  return da;
}

/* Die Reiter-Karte öffnet mit dem zuletzt angetippten Reiter (je Gerät gemerkt); erst ohne ihn zählt der Start-Reiter. Hat
 * jemand den Start-Reiter neu gewählt, soll er aber auch dort zählen, wo schon einmal ein Reiter angetippt wurde: Dann vergisst
 * jedes Gerät einmal den angetippten. Gemerkt wird je Dashboard (erster Teil der Adresse), sonst vergäße ein zweites Dashboard
 * mit anderer Wahl jedes Mal den Reiter des ersten.
 * → true: Hier wurde schon einmal gewählt, der eigene Merker gilt. Das bleibt so, wenn die Wahl gelöscht wird, sonst käme der
 * Reiter wieder, der vor der ersten Wahl angetippt war. */
const fbmOrt = () => (globalThis.location && String(location.pathname || "").split("/")[1]) || "";
function fbmNeuerStart(ort, key, start) {
  try {
    const merker = `byd-akku-start:${ort}`, war = localStorage.getItem(merker);
    if (war === null && !start) return false;
    if (war !== start) { localStorage.setItem(merker, start); localStorage.removeItem(`reiter-card:${key}`); }
    return true;
  } catch (e) { return !!start; /* privates Fenster */ }
}

/* same_as: Reiter samt Einstellungen von der Reiter-Karte einer anderen Seite. Bei byd-akku-neo3 macht das die Datei
 * pv-auswertung-neo3-card.js selbst (n3Vorbild) – dieselben Regeln. */
const fbmWie = (c) => { const x = fbmNorm(c).same_as; return typeof x === "string" ? x.trim() : ""; };
const fbmFinde = (x) => {
  if (!x || typeof x !== "object") return null;
  if (/^custom:reiter-(neo3?-)?card$/.test(x.type) && Array.isArray(x.tabs) && x.tabs.length) return x;
  for (const v of Object.values(x)) { const f = fbmFinde(v); if (f) return f; }
  return null;
};
const fbmLesen = (hass, d) => { // Einstellungen eines Dashboards, nach 5 Sekunden ohne Antwort null
  let uhr; const zeit = new Promise((r) => { uhr = setTimeout(() => r(null), 5000); });
  return Promise.race([hass.callWS({ type: "lovelace/config", url_path: d === "lovelace" ? null : d }).catch(() => null), zeit]).finally(() => clearTimeout(uhr));
};
async function fbmVorbild(weg, hass) {
  const [, d, v] = /^\/?([^/]+)\/([^/?#]+)/.exec(weg || "") || [];
  if (!v || !hass || !hass.callWS) return null;
  const c = await fbmLesen(hass, d), views = (c && c.views) || [], k = fbmFinde(views.find((x) => x.path === v) || views[/^\d+$/.test(v) ? +v : -1]);
  if (!k) { console.warn(`[dashboard] same_as: keine Reiter-Karte unter ${weg}`); return null; }
  const { back, grid_options, view_layout, visibility, ...r } = k;
  return r;
}
// alle Seiten mit einer Reiter-Karte, für die Auswahl im Formular: [{ value: "/lovelace/solar", label: "Übersicht – Solar" }]
async function fbmSeiten(hass) {
  const alle = [{ url_path: "lovelace", title: "" }, ...((await hass.callWS({ type: "lovelace/dashboards/list" }).catch(() => [])) || [])];
  const je = await Promise.all(alle.map(async (d) => {
    const c = await fbmLesen(hass, d.url_path), views = (c && c.views) || [];
    return views.map((v, i) => (fbmFinde(v) ? { value: `/${d.url_path}/${v.path || i}`, label: [d.title || (c && c.title), v.title || v.path || String(i + 1)].filter(Boolean).join(" – ") } : null));
  }));
  return je.flat().filter((x, i, a) => x && a.findIndex((y) => y && y.value === x.value) === i);
}
function fbmMitVorbild(out, wie, config, ort = "") {
  const c = fbmNorm(config), v = out && out.views && out.views[0];
  if (!v || !v.cards || !v.cards[0] || v.cards[0].type !== "custom:reiter-neo-card") return out; // Karten fehlen: Hinweis stehen lassen
  const start = (c.card || {}).default, key = `byd-akku:${ort}`;
  fbmNeuerStart(ort, key, start ? String(start) : "");
  return { ...out, views: [{ ...v, cards: [{ ...wie, default: start || "akku", key }] }, ...out.views.slice(1)] };
}

function fbmMitReiter(out, config, hass, da = [], ort = "") {
  const c = fbmNorm(config), v = out && out.views && out.views[0], k = v && v.cards && v.cards[0];
  if (!k || k.type !== "custom:reiter-neo-card" || fbmEigene(c)) return out;
  const tabs = Array.isArray(k.tabs) && k.tabs.length ? k.tabs : FBM_REITER.map((type) => ({ card: { type } }));
  const spr = k.language, T = fbmText(hass, spr);
  const reiter = (id) => ({ id, name: T[id], card: { ...(spr ? { language: spr } : {}), ...fbmKarte(c, id), type: `custom:${FBM_ALLE[id]}` } });
  const neu = (id) => !tabs.some((t) => t && t.card && t.card.type === `custom:${FBM_ALLE[id]}`);
  const vorn = c.energiefluss !== false && neu("energiefluss") ? [reiter("energiefluss")] : [], hinten = Object.keys(FBM_DAZU).filter((id) => da.includes(id) && neu(id)).map(reiter);
  const start = vorn.length && c.energiefluss === "start" ? "energiefluss" : (c.card || {}).default;
  const key = k.key || `byd-akku:${ort}`, gewaehlt = fbmNeuerStart(ort, key, start ? String(start) : "");
  if (!vorn.length && !hinten.length && !start && !gewaehlt) return out;
  return { ...out, views: [{ ...v, cards: [{ ...k, ...(start ? { default: start } : {}), ...(gewaehlt ? { key } : {}), ...(vorn.length || hinten.length ? { tabs: [...vorn, ...tabs, ...hinten] } : {}) }, ...v.cards.slice(1)] }, ...out.views.slice(1)] };
}

/* Formular „Dashboard bearbeiten“: das von 1.x, darunter die Reiter von 2.0 und die Formulare ihrer Karten */
class FbmDashboardEditor extends HTMLElement {
  innen(el) {
    this._o = el; this.append(el);
    // „Energiefluss“ oben bei „Beim Öffnen“ (siehe _oben): in energiefluss: "start" übersetzen, bevor das Formular von 1.x es
    // sieht – card.default kennt dort nur die eigenen Reiter
    this.addEventListener("value-changed", (e) => {
      const f = this._o._f; if (!this._mitOben || !f || e.composedPath()[0] !== f) return;
      const { default: neu, ...v } = e.detail.value, war = this._c.energiefluss === "start", soll = neu === "energiefluss";
      if (soll !== war) { const { energiefluss, ...n } = this._c; this._c = soll ? { ...n, energiefluss: "start" } : n; this._o.setConfig(this._c); }
      e.detail.value = { ...v, default: soll ? (war ? (this._c.card || {}).default : undefined) : neu };
    }, true);
  }
  setConfig(c) {
    const n = fbmNorm(c), T = fbmText(this._h);
    if (n.energiefluss != null && ![true, false, "start"].includes(n.energiefluss)) throw new Error(T.falsch);
    for (const k of Object.keys(FBM_DAZU)) if (n[k] != null && ![true, false].includes(n[k])) throw new Error(T.falsch2.replace("{k}", k));
    for (const k of Object.keys(FBM_ALLE)) if (n[`${k}_karte`] != null && !fbmObj(n[`${k}_karte`])) throw new Error(`${k}_karte`);
    if (n.same_as != null && typeof n.same_as !== "string") throw new Error("same_as");
    this._o.setConfig(c); // wirft bei Einstellungen, die das Formular nicht zeigen kann (dann Code-Editor)
    this._c = c; this._draw();
  }
  set hass(h) {
    this._h = h; this._o.hass = h; this._draw();
    if (!this._seiten && h && h.callWS) { this._seiten = []; fbmSeiten(h).then((s) => { this._seiten = s; this._draw(); }).catch(() => {}); }
  }
  set lovelace(l) { this._o.lovelace = l; }
  // „Beim Öffnen“ im Formular von 1.x: „Energiefluss“ dazu, solange es den Reiter gibt. Findet sich das Feld nicht (andere
  // Fassung), bleibt es bei der Auswahl weiter unten.
  _oben() {
    const f = this._o._f, c = this._c, T = fbmText(this._h), feld = f && Array.isArray(f.schema) ? f.schema.find((x) => x.name === "default") : null, w = feld && feld.selector && feld.selector.select;
    this._mitOben = !!(w && Array.isArray(w.options)) && c.energiefluss !== false && !fbmEigene(c) && !fbmWie(c) && !!customElements.get(FBM_ALLE.energiefluss);
    if (!w || !Array.isArray(w.options)) return;
    // mit übernommenen Reitern wirken diese Felder nicht
    if (fbmWie(c) && f.schema.some((x) => ["steuerung", "soc_decimals"].includes(x.name))) f.schema = f.schema.filter((x) => !["steuerung", "soc_decimals"].includes(x.name));
    if (!f.fbmHilfe) { const alt = f.computeHelper; f.fbmHilfe = true; f.computeHelper = (x) => (x.name === "default" ? fbmText(this._h).merken : alt && alt(x)); }
    if (!this._mitOben) return;
    f.schema = f.schema.map((x) => (x === feld ? { ...x, selector: { select: { ...w, options: [{ value: "energiefluss", label: T.energiefluss }, ...w.options.filter((o) => o.value !== "energiefluss")] } } } : x));
    if (c.energiefluss === "start") f.data = { ...f.data, default: "energiefluss" };
  }
  _wahl(k) { const x = this._c[k]; return x === false ? "aus" : k === "energiefluss" ? (x === "start" ? "start" : "an") : x === true ? "immer" : "auto"; }
  _draw() {
    if (!this._c || !this._h || !customElements.get("ha-form")) return;
    this._oben();
    const T = fbmText(this._h), c = this._c, wie = fbmWie(c), eigene = fbmEigene(c), alle = Object.keys(FBM_ALLE).filter((k) => customElements.get(FBM_ALLE[k]));
    if (!this._f) {
      this._f = document.createElement("ha-form"); this._f.style.cssText = "display:block;margin-top:24px";
      this._f.computeLabel = (x) => { const t = fbmText(this._h); return x.name === "same_as" ? t.wie : t.feld.replace("{n}", t[x.name]); };
      this._f.computeHelper = (x) => fbmText(this._h)[x.name === "same_as" ? "wie_h" : `${x.name}_h`];
      this._f.addEventListener("value-changed", (e) => {
        e.stopPropagation();
        const n = { ...this._c }, v = e.detail.value;
        if (v.same_as !== undefined && v.same_as !== (fbmWie(n) || FBM_NICHTS)) { if (v.same_as === FBM_NICHTS || !v.same_as) delete n.same_as; else n.same_as = v.same_as; }
        for (const k of alle) { if (v[k] === this._wahl(k) || v[k] === undefined) continue; if (["an", "auto"].includes(v[k])) delete n[k]; else n[k] = { aus: false, immer: true, start: "start" }[v[k]]; }
        this._melden(n);
      });
      this.append(this._f); this._k = {};
      for (const k of alle) {
        const d = document.createElement("details"), s = document.createElement("summary"), ed = document.createElement(`${FBM_ALLE[k]}-editor`);
        d.style.cssText = "margin-top:16px"; s.style.cssText = "cursor:pointer;padding:8px 0;font-weight:500";
        ed.addEventListener("config-changed", (e) => { e.stopPropagation(); const { type, ...x } = e.detail.config, n = { ...this._c }; if (Object.keys(x).length) n[`${k}_karte`] = x; else delete n[`${k}_karte`]; this._melden(n); });
        d.append(s, ed); this.append(d); this._k[k] = { d, s, ed };
      }
    }
    this._f.hidden = eigene && !wie; this._f.hass = this._h;
    const werte = (name) => (name === "energiefluss" ? ["an", "start", "aus"] : ["auto", "immer", "aus"]);
    const wahl = (name) => ({ mode: "dropdown", options: werte(name).map((value) => ({ value, label: T[value] })) });
    // „Reiter übernehmen von“ nur, wenn es eine Seite mit einer Reiter-Karte gibt; dann gelten deren Reiter, die Auswahl entfällt
    const seiten = this._seiten || [], da = !wie || seiten.some((s) => s.value === wie) ? seiten : [{ value: wie, label: wie }, ...seiten];
    const schema = [...(da.length ? [{ name: "same_as", required: true, selector: { select: { mode: "dropdown", options: [{ value: FBM_NICHTS, label: T.wie_nein }, ...da] } } }] : []),
      ...(wie ? [] : alle.map((name) => ({ name, required: true, selector: { select: wahl(name) } })))];
    const sig = JSON.stringify(schema);
    if (sig !== this._sig) { this._sig = sig; this._f.schema = schema; } // auch nach einem Wechsel der Sprache
    this._f.data = { same_as: wie || FBM_NICHTS, ...Object.fromEntries(alle.map((k) => [k, this._wahl(k)])) };
    for (const k of alle) {
      const { d, s, ed } = this._k[k];
      d.hidden = eigene || !!wie || c[k] === false; s.textContent = T.karte.replace("{n}", T[k]);
      const kc = { type: `custom:${FBM_ALLE[k]}`, ...(c[`${k}_karte`] || {}) }, ks = JSON.stringify(kc);
      if (this._k[k].ks !== ks) { this._k[k].ks = ks; ed.setConfig(kc); } // hass kommt mit jedem Zustand, das Formular soll dabei stehen bleiben
      ed.hass = this._h;
    }
  }
  _melden(n) { this._c = n; this._o.setConfig(n); this._draw(); this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true })); }
}

function fbmEinhaengen() {
  const S = customElements.get(FBM_STRATEGIE);
  if (!S || S.fbmEnergiefluss) return;
  S.fbmEnergiefluss = true;
  const bauen = S.generate, formular = S.getConfigElement, neuBauen = S.shouldRegenerate;
  let uebernommen = false;
  S.generate = async function (config, hass) {
    const ort = fbmOrt(); // vor dem Warten: danach kann schon eine andere Seite offen sein
    const weg = fbmWie(config), [out, wie, frei] = await Promise.all([bauen.call(this, config, hass), weg ? fbmVorbild(weg, hass).catch(() => null) : null, weg ? [] : fbmDaten(config, hass).catch(() => [])]);
    uebernommen = !!wie;
    if (wie) return fbmMitVorbild(out, wie, config, ort);
    const da = weg ? await fbmDaten(config, hass).catch(() => []) : frei;
    try { return fbmMitReiter(out, config, hass, da, ort); } catch (e) { console.warn("[dashboard] Reiter", e); return out; }
  };
  // übernommene Reiter hängen nicht von neuen Entitäten ab: nie deshalb neu bauen (ein offenes Fenster bliebe sonst nicht stehen)
  if (neuBauen) S.shouldRegenerate = function (config, alt, neu) { return uebernommen && fbmWie(config) ? false : neuBauen.call(this, config, alt, neu); };
  if (formular) S.getConfigElement = async function () { const o = await formular.call(this), w = document.createElement("fbm-dashboard-editor"); w.innen(o); return w; };
}
if (!customElements.get("fbm-dashboard-editor")) customElements.define("fbm-dashboard-editor", FbmDashboardEditor);
if (customElements.get(FBM_STRATEGIE)) fbmEinhaengen(); else customElements.whenDefined(FBM_STRATEGIE).then(fbmEinhaengen);
if (globalThis.__EFN_TEST) Object.assign(globalThis.__EFN_TEST, { fbmMitReiter, fbmDaten, fbmVorbild, fbmMitVorbild, fbmSeiten, FBM_D });
