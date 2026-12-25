/* BYD Akku – Dashboard zum Auswählen (HA BYD HVS/HVM Logger, ab Paket 1.31.0)
 *
 * Keine Karte, sondern eine „Dashboard-Strategie“: Home Assistant fragt sie beim Öffnen des Dashboards, was zu zeigen
 * ist. Sie schreibt nichts und speichert nichts – das Dashboard entsteht jedes Mal neu aus dem, was es gerade gibt.
 *
 * Einrichten:  Einstellungen → Dashboards → Dashboard hinzufügen → „BYD Akku“ (unter „Community-Dashboards“).
 * Oder von Hand: neues leeres Dashboard → ⋮ → Raw-Konfigurationseditor:
 *     strategy:
 *       type: custom:byd-akku
 *
 * Inhalt: eine Ansicht mit „Alles in einer Ansicht“ (reiter-neo-card) – genau mit dem, was „Karte hinzufügen“ dort
 * einträgt: Akku-Steuerung und Reiter „Steuerung“, wenn es die Helfer gibt; der Trend, wenn es den Kennzahl-Sensor gibt.
 * Ab 0.3.0 gibt es den Reiter „Steuerung“ auch ohne die Helfer, sobald es den Speicher-Steuermodus des Wechselrichters
 * gibt: Er zeigt dann, welche Helfer fehlen, und Admins legen sie dort an.
 *
 * Optionen (alle freiwillig):
 *     title: Mein Akku            # Titel des Dashboards
 *     akku:                       # (ab 0.2.0) eigene Einstellungen nur für die Akku-Karte – kommen zu den automatisch
 *       soc_decimals: 0           #   gefundenen dazu, das Dashboard richtet sich weiter selbst ein. Alles, was
 *       soc_entity: sensor.…      #   akku-neo-card kennt; `control:` wird Schlüssel für Schlüssel ergänzt, z. B.
 *       control:                  #   wenn ein Helfer der Akku-Steuerung bei dir anders heißt:
 *         power_entity: input_number.meine_ladeleistung
 *     card:                       # eigene Einstellungen für die Karte – ersetzen die automatisch gefundenen
 *       default: statistik        #   z. B. auf „Statistik“ öffnen statt auf „Akku“
 *       tabs: […]                 #   oder die Reiter selbst festlegen (wie bei reiter-neo-card)
 *     steuerung: false            # (ab 0.3.0) ohne Reiter „Steuerung“ und ohne Bedienung in der Akku-Karte
 *
 * Ab 0.3.1 (ab HA 2026.7): neu gebaut wird nur, wenn sich wirklich etwas ändert, und nie, solange in der
 * Akku-Steuerung „Helfer anlegen“ oder „Einrichtung“ offen ist oder „Blueprints aktualisieren“ läuft.
 *
 * Ab 0.4.0 (ab HA 2024.11): Der Stift oben rechts zeigt ein Formular für title, card.default, steuerung und
 * akku.soc_decimals. Alles andere (akku.control, card.tabs, …) bleibt YAML: im selben Fenster „Code-Editor anzeigen“
 * (2024.11) bzw. ⋮ → „In YAML bearbeiten“ (2025.8, 2026.12).
 */
const BYD_DASHBOARD_VERSION = "0.4.5";
const BYD_DASHBOARD_TYPE = "byd-akku";
const BYD_DASHBOARD_CARD = "reiter-neo-card";

// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in byd-akku-dashboard.i18n.json ändern)
const BYD_DASHBOARD_I18N = {
  "de":{"name":"BYD Akku","description":"Akku, PV-Auswertung und Steuerung in einer Ansicht – ohne YAML.","view":"Akku","missing_title":"Karten des Pakets fehlen","missing_text":"Die Karten des Pakets „HA BYD HVS/HVM Logger“ sind nicht geladen. Trage unter Einstellungen → Dashboards → ⋮ → Ressourcen die Datei `ha-byd-hvs-hvm-logger.js` ein (HACS macht das von selbst) und lade die Seite neu.","ed.yaml":"„{key}“ lässt sich nur im Code-Editor einstellen","ed.title":"Titel","ed.title_h":"leer = BYD Akku","ed.default":"Beim Öffnen","ed.default_h":"Danach merkt sich jedes Gerät den zuletzt angetippten Reiter.","ed.tab_statistik":"Statistik","ed.tab_heatmap":"Heatmap","ed.tab_vorschau":"Sonnen-Vorschau","ed.tab_akku":"Akku","ed.tab_steuerung":"Steuerung","ed.steuerung":"Mit Akku-Steuerung","ed.steuerung_h":"aus = ohne Reiter „Steuerung“ und ohne Bedienung im Akku","ed.soc_decimals":"Nachkommastellen des Ladestands","ed.soc_decimals_h":"leer = von selbst: eine Stelle, wenn es Zehntel gibt; 0 = immer ganze Prozent"},
  "en":{"name":"BYD battery","description":"Battery, PV analysis and control in one view – no YAML.","view":"Battery","missing_title":"The package's cards are missing","missing_text":"The cards of the package “HA BYD HVS/HVM Logger” are not loaded. Add the file `ha-byd-hvs-hvm-logger.js` under Settings → Dashboards → ⋮ → Resources (HACS does this for you) and reload the page.","ed.yaml":"“{key}” can only be set in the code editor","ed.title":"Title","ed.title_h":"empty = BYD battery","ed.default":"On opening","ed.default_h":"After that, each device remembers the tab last tapped.","ed.tab_statistik":"Statistics","ed.tab_heatmap":"Heatmap","ed.tab_vorschau":"Solar forecast","ed.tab_akku":"Battery","ed.tab_steuerung":"Control","ed.steuerung":"With battery control","ed.steuerung_h":"off = no “Control” tab and no controls in the battery tab","ed.soc_decimals":"Decimals of the state of charge","ed.soc_decimals_h":"empty = automatic: one decimal if tenths are available; 0 = always whole percent"},
  "it":{"name":"Batteria BYD","description":"Batteria, analisi FV e controllo in un'unica vista – senza YAML.","view":"Batteria","missing_title":"Mancano le schede del pacchetto","missing_text":"Le schede del pacchetto «HA BYD HVS/HVM Logger» non sono caricate. Aggiungi il file `ha-byd-hvs-hvm-logger.js` in Impostazioni → Plance → ⋮ → Risorse (HACS lo fa da solo) e ricarica la pagina.","ed.yaml":"«{key}» si può impostare solo nell'editor di codice","ed.title":"Titolo","ed.title_h":"vuoto = Batteria BYD","ed.default":"All'apertura","ed.default_h":"Dopo, ogni dispositivo ricorda l'ultima scheda toccata.","ed.tab_statistik":"Statistica","ed.tab_heatmap":"Heatmap","ed.tab_vorschau":"Previsione solare","ed.tab_akku":"Batteria","ed.tab_steuerung":"Controllo","ed.steuerung":"Con controllo batteria","ed.steuerung_h":"spento = senza scheda «Controllo» e senza comandi nella batteria","ed.soc_decimals":"Decimali dello stato di carica","ed.soc_decimals_h":"vuoto = automatico: un decimale se ci sono i decimi; 0 = sempre percentuali intere"},
  "fr":{"name":"Batterie BYD","description":"Batterie, analyse PV et pilotage dans une seule vue – sans YAML.","view":"Batterie","missing_title":"Les cartes du paquet manquent","missing_text":"Les cartes du paquet « HA BYD HVS/HVM Logger » ne sont pas chargées. Ajoutez le fichier `ha-byd-hvs-hvm-logger.js` sous Paramètres → Tableaux de bord → ⋮ → Ressources (HACS le fait tout seul) et rechargez la page.","ed.yaml":"« {key} » ne se règle que dans l'éditeur de code","ed.title":"Titre","ed.title_h":"vide = Batterie BYD","ed.default":"À l'ouverture","ed.default_h":"Ensuite, chaque appareil se souvient du dernier onglet touché.","ed.tab_statistik":"Statistiques","ed.tab_heatmap":"Heatmap","ed.tab_vorschau":"Prévision solaire","ed.tab_akku":"Batterie","ed.tab_steuerung":"Pilotage","ed.steuerung":"Avec pilotage de la batterie","ed.steuerung_h":"désactivé = sans onglet « Pilotage » ni commandes dans la batterie","ed.soc_decimals":"Décimales de l'état de charge","ed.soc_decimals_h":"vide = automatique : une décimale si les dixièmes existent ; 0 = toujours en pourcentages entiers"},
  "es":{"name":"Batería BYD","description":"Batería, análisis FV y control en una sola vista, sin YAML.","view":"Batería","missing_title":"Faltan las tarjetas del paquete","missing_text":"Las tarjetas del paquete «HA BYD HVS/HVM Logger» no están cargadas. Añade el archivo `ha-byd-hvs-hvm-logger.js` en Configuración → Paneles de control → ⋮ → Recursos (HACS lo hace por ti) y recarga la página.","ed.yaml":"«{key}» solo se puede ajustar en el editor de código","ed.title":"Título","ed.title_h":"vacío = Batería BYD","ed.default":"Al abrir","ed.default_h":"Después, cada dispositivo recuerda la última pestaña tocada.","ed.tab_statistik":"Estadística","ed.tab_heatmap":"Heatmap","ed.tab_vorschau":"Previsión solar","ed.tab_akku":"Batería","ed.tab_steuerung":"Control","ed.steuerung":"Con control de batería","ed.steuerung_h":"apagado = sin pestaña «Control» ni mandos en la batería","ed.soc_decimals":"Decimales del estado de carga","ed.soc_decimals_h":"vacío = automático: un decimal si hay décimas; 0 = siempre porcentajes enteros"},
  "pt":{"name":"Bateria BYD","description":"Bateria, análise FV e gestão numa só vista – sem YAML.","view":"Bateria","missing_title":"Faltam os cartões do pacote","missing_text":"Os cartões do pacote «HA BYD HVS/HVM Logger» não estão carregados. Adicione o ficheiro `ha-byd-hvs-hvm-logger.js` em Configuração → Painéis → ⋮ → Recursos externos (o HACS faz isto por si) e recarregue a página.","ed.yaml":"«{key}» só se define no editor de código","ed.title":"Título","ed.title_h":"vazio = Bateria BYD","ed.default":"Ao abrir","ed.default_h":"Depois, cada dispositivo lembra-se do último separador tocado.","ed.tab_statistik":"Estatística","ed.tab_heatmap":"Heatmap","ed.tab_vorschau":"Previsão solar","ed.tab_akku":"Bateria","ed.tab_steuerung":"Gestão","ed.steuerung":"Com gestão da bateria","ed.steuerung_h":"desligado = sem separador «Gestão» nem comandos na bateria","ed.soc_decimals":"Casas decimais do estado de carga","ed.soc_decimals_h":"vazio = automático: uma casa decimal se houver décimas; 0 = sempre percentagens inteiras"},
  "cs":{"name":"Baterie BYD","description":"Baterie, vyhodnocení FV a řízení v jednom zobrazení – bez YAML.","view":"Baterie","missing_title":"Chybí karty balíčku","missing_text":"Karty balíčku „HA BYD HVS/HVM Logger“ nejsou načtené. Přidejte soubor `ha-byd-hvs-hvm-logger.js` v Nastavení → Ovládací panely → ⋮ → Zdroje (HACS to udělá sám) a načtěte stránku znovu.","ed.yaml":"„{key}“ lze nastavit jen v editoru kódu","ed.title":"Název","ed.title_h":"prázdné = Baterie BYD","ed.default":"Při otevření","ed.default_h":"Potom si každé zařízení pamatuje naposledy otevřenou kartu.","ed.tab_statistik":"Statistika","ed.tab_heatmap":"Heatmapa","ed.tab_vorschau":"Solární předpověď","ed.tab_akku":"Baterie","ed.tab_steuerung":"Řízení","ed.steuerung":"S řízením baterie","ed.steuerung_h":"vypnuto = bez karty „Řízení“ a bez ovládání v baterii","ed.soc_decimals":"Desetinná místa stavu nabití","ed.soc_decimals_h":"prázdné = automaticky: jedno místo, pokud jsou desetiny k dispozici; 0 = vždy celá procenta"},
  "pl":{"name":"Bateria BYD","description":"Bateria, analiza PV i sterowanie w jednym widoku – bez YAML.","view":"Bateria","missing_title":"Brakuje kart pakietu","missing_text":"Karty pakietu „HA BYD HVS/HVM Logger” nie są załadowane. Dodaj plik `ha-byd-hvs-hvm-logger.js` w Ustawienia → Panele → ⋮ → Zasoby (HACS robi to sam) i odśwież stronę.","ed.yaml":"„{key}” można ustawić tylko w edytorze kodu","ed.title":"Tytuł","ed.title_h":"puste = Bateria BYD","ed.default":"Przy otwarciu","ed.default_h":"Potem każde urządzenie zapamiętuje ostatnio wybraną kartę.","ed.tab_statistik":"Statystyka","ed.tab_heatmap":"Mapa cieplna","ed.tab_vorschau":"Prognoza słoneczna","ed.tab_akku":"Bateria","ed.tab_steuerung":"Sterowanie","ed.steuerung":"Ze sterowaniem baterią","ed.steuerung_h":"wył. = bez zakładki „Sterowanie” i bez obsługi w baterii","ed.soc_decimals":"Miejsca po przecinku stanu naładowania","ed.soc_decimals_h":"puste = automatycznie: jedno miejsce, jeśli są dziesiąte części; 0 = zawsze pełne procenty"},
  "sl":{"name":"Baterija BYD","description":"Baterija, analiza FV in upravljanje v enem pogledu – brez YAML.","view":"Baterija","missing_title":"Manjkajo kartice paketa","missing_text":"Kartice paketa »HA BYD HVS/HVM Logger« niso naložene. Dodajte datoteko `ha-byd-hvs-hvm-logger.js` pod Nastavitve → Nadzorne plošče → ⋮ → Viri (HACS to naredi sam) in znova naložite stran.","ed.yaml":"»{key}« je mogoče nastaviti le v urejevalniku kode","ed.title":"Naslov","ed.title_h":"prazno = Baterija BYD","ed.default":"Ob odprtju","ed.default_h":"Nato si vsaka naprava zapomni nazadnje izbrani zavihek.","ed.tab_statistik":"Statistika","ed.tab_heatmap":"Toplotni zemljevid","ed.tab_vorschau":"Sončna napoved","ed.tab_akku":"Baterija","ed.tab_steuerung":"Upravljanje","ed.steuerung":"Z upravljanjem baterije","ed.steuerung_h":"izklopljeno = brez zavihka »Upravljanje« in brez gumbov za upravljanje pri bateriji","ed.soc_decimals":"Decimalna mesta stanja napolnjenosti","ed.soc_decimals_h":"prazno = samodejno: eno mesto, če so na voljo desetinke; 0 = vedno celi odstotki"},
  "hr":{"name":"Baterija BYD","description":"Baterija, analiza FN i upravljanje u jednom prikazu – bez YAML-a.","view":"Baterija","missing_title":"Nedostaju kartice paketa","missing_text":"Kartice paketa „HA BYD HVS/HVM Logger” nisu učitane. Dodajte datoteku `ha-byd-hvs-hvm-logger.js` pod Postavke → Nadzorne ploče → ⋮ → Resursi (HACS to radi sam) i ponovno učitajte stranicu.","ed.yaml":"„{key}” se može postaviti samo u uređivaču koda","ed.title":"Naslov","ed.title_h":"prazno = Baterija BYD","ed.default":"Pri otvaranju","ed.default_h":"Nakon toga svaki uređaj pamti zadnju odabranu karticu.","ed.tab_statistik":"Statistika","ed.tab_heatmap":"Toplinska karta","ed.tab_vorschau":"Solarna prognoza","ed.tab_akku":"Baterija","ed.tab_steuerung":"Upravljanje","ed.steuerung":"S upravljanjem baterijom","ed.steuerung_h":"isključeno = bez kartice „Upravljanje” i bez upravljanja u bateriji","ed.soc_decimals":"Decimale stanja napunjenosti","ed.soc_decimals_h":"prazno = automatski: jedna decimala ako postoje desetinke; 0 = uvijek cijeli postoci"},
  "sk":{"name":"Batéria BYD","description":"Batéria, vyhodnotenie FV a riadenie v jednom zobrazení – bez YAML.","view":"Batéria","missing_title":"Chýbajú karty balíka","missing_text":"Karty balíka „HA BYD HVS/HVM Logger“ nie sú načítané. Pridajte súbor `ha-byd-hvs-hvm-logger.js` v časti Nastavenia → Panely → ⋮ → Prostriedky (HACS to urobí sám) a načítajte stránku znova.","ed.yaml":"„{key}“ sa dá nastaviť len v editore kódu","ed.title":"Názov","ed.title_h":"prázdne = Batéria BYD","ed.default":"Pri otvorení","ed.default_h":"Potom si každé zariadenie pamätá naposledy otvorenú kartu.","ed.tab_statistik":"Štatistika","ed.tab_heatmap":"Heatmapa","ed.tab_vorschau":"Solárna predpoveď","ed.tab_akku":"Batéria","ed.tab_steuerung":"Riadenie","ed.steuerung":"S riadením batérie","ed.steuerung_h":"vypnuté = bez karty „Riadenie“ a bez ovládania v batérii","ed.soc_decimals":"Desatinné miesta stavu nabitia","ed.soc_decimals_h":"prázdne = automaticky: jedno miesto, ak sú k dispozícii desatiny; 0 = vždy celé percentá"},
  "nl":{"name":"BYD-batterij","description":"Batterij, PV-analyse en besturing in één weergave – zonder YAML.","view":"Batterij","missing_title":"De kaarten van het pakket ontbreken","missing_text":"De kaarten van het pakket “HA BYD HVS/HVM Logger” zijn niet geladen. Voeg het bestand `ha-byd-hvs-hvm-logger.js` toe onder Instellingen → Dashboards → ⋮ → Bronnen (HACS doet dit vanzelf) en laad de pagina opnieuw.","ed.yaml":"„{key}” kan alleen in de code-editor worden ingesteld","ed.title":"Titel","ed.title_h":"leeg = BYD-batterij","ed.default":"Bij openen","ed.default_h":"Daarna onthoudt elk apparaat het laatst aangetikte tabblad.","ed.tab_statistik":"Statistiek","ed.tab_heatmap":"Heatmap","ed.tab_vorschau":"Zonneverwachting","ed.tab_akku":"Batterij","ed.tab_steuerung":"Besturing","ed.steuerung":"Met batterijbesturing","ed.steuerung_h":"uit = zonder tabblad „Besturing” en zonder bediening in de batterij","ed.soc_decimals":"Decimalen van de laadtoestand","ed.soc_decimals_h":"leeg = automatisch: één decimaal als er tienden zijn; 0 = altijd hele procenten"}
};
// I18N-END

const bydDashLang = (hass) => {
  let l = (hass && (hass.locale && hass.locale.language || hass.language)) || "";
  if (!l) { try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; } }
  l = String(l || navigator.language || "en").toLowerCase().split("-")[0];
  return BYD_DASHBOARD_I18N[l] ? l : "en";
};
const bydDashText = (hass, key) => (BYD_DASHBOARD_I18N[bydDashLang(hass)] || {})[key] || BYD_DASHBOARD_I18N.de[key] || key;
// Auf die Karten warten: Die Lade-Datei des Pakets holt sie vor dieser Datei; einzeln eingetragene Ressourcen können später
// kommen – und die Neo-Karten entstehen erst, wenn es ihre Vorgänger gibt. Ohne das Warten fehlten beim ersten Öffnen
// Steuerung und Trend. Höchstens einmal 3 s (fehlt eine Karte ganz, wartet das Dashboard beim nächsten Mal nicht wieder).
const BYD_DASHBOARD_WARTEN = [BYD_DASHBOARD_CARD, "akku-neo-card", "akku-steuerung-card", "akku-steuerung-neo-card"];
let bydDashGewartet = false;
const bydDashCard = async (ms = 3000) => {
  if (!bydDashGewartet && BYD_DASHBOARD_WARTEN.some((n) => !customElements.get(n))) {
    await Promise.race([Promise.all(BYD_DASHBOARD_WARTEN.map((n) => customElements.whenDefined(n))), new Promise((ok) => setTimeout(ok, ms))]);
    bydDashGewartet = true;
  }
  return customElements.get(BYD_DASHBOARD_CARD) || null;
};

const BYD_DASHBOARD_AKKU = "custom:akku-neo-card", BYD_DASHBOARD_STEUERUNG = "custom:akku-steuerung-neo-card";
// ohne eigene Reiter zeigt reiter-neo-card diese vier – für `akku:` müssen sie ausgeschrieben werden
const BYD_DASHBOARD_REITER = ["custom:pv-statistik-neo-card", "custom:mppt-heatmap-neo-card", "custom:sonnen-vorschau-neo-card", BYD_DASHBOARD_AKKU];
const bydDashObj = (o) => (o && typeof o === "object" && !Array.isArray(o) ? o : null);
/* `akku:` (0.2.0): eigene Einstellungen nur für die Akku-Karte, zusätzlich zu den automatisch gefundenen. `control`
 * wird Schlüssel für Schlüssel ergänzt (ein anders benannter Helfer genügt). Bringt erst `akku.control` die Steuerung
 * mit (das Paket hat keine Helfer gefunden), kommt auch der Reiter „Steuerung“ dazu – aber nur, solange die Reiter
 * nicht selbst festgelegt sind (`card.tabs`): wer sie festlegt, bestimmt sie allein. */
const bydDashAkku = (card, akku, eigeneReiter, vorgabe = {}) => {
  if (!akku || !Object.keys(akku).length) return card;
  let tabs = Array.isArray(card.tabs) && card.tabs.length ? card.tabs : BYD_DASHBOARD_REITER.map((type) => ({ card: { type } }));
  // (0.3.0) Ohne Helfer bringt das Paket den Reiter „Steuerung“ mit eigenen Einträgen, wenn es den Speicher-Steuermodus
  // gibt. Kommt die Steuerung über `akku.control`, sind diese Einträge die Grundlage, `akku.control` geht vor – und der
  // Reiter nimmt sie dann vom Akku (wie mit Helfern). Sonst stünden im Reiter weiter die Namen des Pakets. Ohne diesen
  // Reiter ist die Grundlage „Karte hinzufügen“ der Akku-Steuerung (`vorgabe`) – ein einzelner Helfer in `akku.control`
  // ergab vorher einen Konfigurationsfehler („mode_entity fehlt“).
  const st = !eigeneReiter && tabs.find((t) => t && t.card && t.card.type === BYD_DASHBOARD_STEUERUNG && t.card.mode_entity);
  const { type: _t, layout: _l, ...basis } = (st && st.card) || vorgabe;
  let neueSteuerung = false;
  tabs = tabs.map((t) => {
    const k = t && t.card; if (!k || k.type !== BYD_DASHBOARD_AKKU) return t;
    const neu = { ...k, ...akku, type: BYD_DASHBOARD_AKKU };
    if (bydDashObj(akku.control) && bydDashObj(k.control)) neu.control = { ...k.control, ...akku.control };
    else if (bydDashObj(akku.control)) neu.control = { ...basis, ...akku.control };
    neueSteuerung = neueSteuerung || (!bydDashObj(k.control) && !!bydDashObj(neu.control));
    return { ...t, card: neu };
  });
  if (neueSteuerung && !eigeneReiter) {
    tabs = st ? tabs.map((t) => (t === st ? { ...t, card: { type: BYD_DASHBOARD_STEUERUNG } } : t))
      : tabs.some((t) => t && t.card && t.card.type === BYD_DASHBOARD_STEUERUNG) ? tabs : [...tabs, { card: { type: BYD_DASHBOARD_STEUERUNG } }];
  }
  return { ...card, tabs };
};
/* `steuerung: false` (0.3.0): ohne Akku-Steuerung – kein Reiter „Steuerung“, der Akku ohne `control` und ohne Hinweis
 * darauf. Gilt nicht, wenn die Reiter selbst festgelegt sind (`card.tabs`). */
const bydDashOhneSteuerung = (card) => {
  const tabs = Array.isArray(card.tabs) && card.tabs.length ? card.tabs : BYD_DASHBOARD_REITER.map((type) => ({ card: { type } }));
  return { ...card, tabs: tabs.filter((t) => !(t && t.card && t.card.type === BYD_DASHBOARD_STEUERUNG)).map((t) => {
    const k = t && t.card; return k && k.type === BYD_DASHBOARD_AKKU ? { ...t, card: { ...k, control: false } } : t;
  }) };
};

/* Das Dashboard aus den Einstellungen und dem, was es gerade gibt – ohne Warten, damit es auch shouldRegenerate (B-062)
 * rechnen kann. K = reiter-neo-card oder null (Karten des Pakets fehlen). */
const bydDashBauen = (config, hass, K) => {
  const c = config || {}, title = c.title || bydDashText(hass, "name");
  const view = { title: bydDashText(hass, "view"), path: "akku", icon: "mdi:home-battery", type: "panel" };
  if (!K) return { title, views: [{ ...view, cards: [{ type: "markdown", title: bydDashText(hass, "missing_title"), content: bydDashText(hass, "missing_text") }] }] };
  let stub = {};
  try { stub = (K.getStubConfig && K.getStubConfig(hass)) || {}; } catch (e) { stub = {}; }
  const eigen = c.card && typeof c.card === "object" && !Array.isArray(c.card) ? c.card : {}, eigeneReiter = Array.isArray(eigen.tabs) && eigen.tabs.length > 0;
  // Das Dashboard heißt „BYD Akku“ – es öffnet auf dem Reiter „Akku“ (mit card: { default: statistik } änderbar)
  let vorgabe = {}; // was „Karte hinzufügen“ der Akku-Steuerung einträgt, ohne compact (setzt der Akku selbst)
  try { const S = customElements.get("akku-steuerung-card"), { compact, type, ...v } = (S && S.getStubConfig && S.getStubConfig(hass)) || {}; vorgabe = v; } catch (e) { vorgabe = {}; }
  let karte = bydDashAkku({ default: "akku", ...stub, ...eigen }, bydDashObj(c.akku), eigeneReiter, vorgabe);
  if (c.steuerung === false && !eigeneReiter) karte = bydDashOhneSteuerung(karte);
  return { title, views: [{ ...view, cards: [{ ...karte, type: "custom:" + BYD_DASHBOARD_CARD }] }] };
};

/* B-062 (0.3.1): Ab HA 2026.7 baut Home Assistant ein Strategie-Dashboard bei jeder Änderung der Register neu (jeder
 * angelegte Helfer ist eine) – und ersetzt dabei alle Karten. Lief gerade „Helfer anlegen“ oder „Einrichtung“,
 * verschwand das Fenster. Seit derselben Version fragt HA vorher hier nach: neu bauen nur, wenn das Dashboard danach
 * anders aussähe, und nie, solange ein Fenster „Helfer anlegen“ oder „Einrichtung“ offen ist oder „Blueprints
 * aktualisieren“ läuft (dann gleich danach). HA 2026.4 bis 2026.6 baut ohne Nachfrage neu, sobald sich das Dashboard
 * ändert (davor nur ein Hinweis „neu laden?“). Wird
 * die Karte doch ersetzt, übernimmt die neue Akku-Steuerung das offene Fenster der alten (akku-steuerung-card ab 0.33.0). */
const bydDashLetzt = new Map(); // Einstellungen (JSON) → zuletzt gebautes Dashboard (JSON)
let bydDashPruefenBis = 0, bydDashNachholen = false;
// wie Home Assistant: alte Form { type, options: {…} } → { type, … }
const bydDashNorm = (c) => {
  const o = c || {}, k = Object.keys(o);
  return k.length === 2 && bydDashObj(o.options) && "type" in o ? { type: o.type, ...o.options } : o;
};
const bydDashKey = (c) => { try { return JSON.stringify(bydDashNorm(c)); } catch (e) { return ""; } };
const bydDashHalt = () => { try { return !!(window.__haBydAkkuHalt && window.__haBydAkkuHalt()); } catch (e) { return false; } };

/* (0.4.0) Formular unter „Dashboard bearbeiten“ (Stift oben rechts, nur Admins; HA ab 2024.11 fragt die Strategie nach
   getConfigElement): Titel, Reiter beim Öffnen (nur die, die es gibt), „mit Akku-Steuerung“ und Nachkommastellen des Ladestands. Geschrieben wird nur,
   was geändert wurde; alles andere (akku.control, card.tabs, …) bleibt. Alte Form { type, options } und Werte, die das
   Formular nicht zeigen kann: Code-Editor (setConfig wirft). */
const BYD_ED_TABS = ["statistik", "heatmap", "vorschau", "akku", "steuerung"];
function bydEdCheck(c, l) {
  const T = (k) => (BYD_DASHBOARD_I18N[l] || {})[k] || BYD_DASHBOARD_I18N.de[k] || k, bad = (k) => { throw new Error(T("ed.yaml").replace("{key}", k)); };
  if ("options" in c) bad("options");
  if (c.title != null && typeof c.title !== "string") bad("title");
  for (const k of ["card", "akku"]) if (c[k] != null && !bydDashObj(c[k])) bad(k);
  if (c.steuerung != null && typeof c.steuerung !== "boolean") bad("steuerung");
  if (c.card && c.card.default != null && !BYD_ED_TABS.includes(c.card.default)) bad("card.default");
  if (c.akku && c.akku.soc_decimals != null && ![0, 1, 2].includes(c.akku.soc_decimals)) bad("akku.soc_decimals");
}
const bydEdForm = (c) => ({ title: c.title, default: (c.card || {}).default, steuerung: c.steuerung !== false, soc_decimals: (c.akku || {}).soc_decimals });
// „Beim Öffnen“ bietet nur Reiter an, die das Dashboard mit diesen Einstellungen gerade hätte (ohne Helfer und ohne
// Steuermodus kein „Steuerung“, mit `steuerung: false` auch nicht, bei eigenen Reiter nur diese)
const BYD_ED_KIND = { "custom:pv-statistik-neo-card": "statistik", "custom:mppt-heatmap-neo-card": "heatmap", "custom:sonnen-vorschau-neo-card": "vorschau", [BYD_DASHBOARD_AKKU]: "akku", [BYD_DASHBOARD_STEUERUNG]: "steuerung" };
const bydEdReiter = (c, h) => {
  try {
    const k = bydDashBauen(c, h, customElements.get(BYD_DASHBOARD_CARD) || null).views[0].cards[0];
    const t = Array.isArray(k.tabs) && k.tabs.length ? k.tabs : BYD_DASHBOARD_REITER.map((type) => ({ card: { type } }));
    const ids = t.map((x) => x && (x.id || BYD_ED_KIND[x.card && x.card.type])).filter((x) => BYD_ED_TABS.includes(x));
    return ids.length ? ids : BYD_ED_TABS.slice(0, 4);
  } catch (e) { return BYD_ED_TABS.slice(0, 4); }
};
class BydAkkuDashboardEditor extends HTMLElement {
  constructor() { super(); this._l = bydDashLang(null); }
  setConfig(c) { bydEdCheck(c, this._l); this._c = c; this._draw(); }
  set hass(h) { this._h = h; this._l = bydDashLang(h); this._draw(); }
  _draw() {
    if (!this._c || !this._h || !customElements.get("ha-form")) return;
    const T = (k) => bydDashText(this._h, k);
    if (!this._f) {
      this._f = document.createElement("ha-form");
      this._f.computeLabel = (x) => T(`ed.${x.name}`);
      this._f.computeHelper = (x) => ({ title: T("ed.title_h"), steuerung: T("ed.steuerung_h"), soc_decimals: T("ed.soc_decimals_h"), default: T("ed.default_h") })[x.name];
      this._f.addEventListener("value-changed", (ev) => this._changed(ev.detail.value));
      this.append(this._f);
    }
    const eigeneReiter = !!(this._c.card && Array.isArray(this._c.card.tabs) && this._c.card.tabs.length);
    // nur neu rechnen, wenn sich Einstellungen oder das Register der Entitäten ändern (hass kommt bei jedem Zustand)
    if (this._rc !== this._c || this._re !== this._h.entities) { this._rc = this._c; this._re = this._h.entities; this._reiter = bydEdReiter(this._c, this._h); }
    const akt = (this._c.card || {}).default, reiter = akt && !this._reiter.includes(akt) ? [...this._reiter, akt] : this._reiter;
    this._f.hass = this._h;
    this._f.schema = [
      { name: "title", selector: { text: {} } },
      { name: "default", default: "akku", selector: { select: { mode: "dropdown", options: reiter.map((k) => ({ value: k, label: T(`ed.tab_${k}`) })) } } },
      ...(eigeneReiter ? [] : [{ name: "steuerung", selector: { boolean: {} } }]),
      { name: "soc_decimals", selector: { number: { min: 0, max: 2, step: 1, mode: "box" } } },
    ];
    this._f.data = bydEdForm(this._c);
  }
  _changed(v) {
    const c = this._c, o = bydEdForm(c), n = { ...c }, ch = (k) => v[k] !== o[k];
    const teil = (k, key, val) => { const x = { ...(bydDashObj(n[k]) || {}) }; if (val === undefined || val === "") delete x[key]; else x[key] = val; if (Object.keys(x).length) n[k] = x; else delete n[k]; };
    if (ch("title")) { if (v.title) n.title = v.title; else delete n.title; }
    if (ch("default")) teil("card", "default", v.default || undefined);
    if (ch("steuerung")) { if (v.steuerung) delete n.steuerung; else n.steuerung = false; }
    if (n.steuerung === false && (n.card || {}).default === "steuerung") teil("card", "default", undefined); // gäbe es dann nicht
    if (ch("soc_decimals")) teil("akku", "soc_decimals", typeof v.soc_decimals === "number" ? v.soc_decimals : undefined);
    this._c = n;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true }));
  }
}

class BydAkkuDashboardStrategy extends HTMLElement {
  // (0.4.0) Formular unter „Dashboard bearbeiten“ (siehe BydAkkuDashboardEditor); ohne ha-form binnen 10 s: Code-Editor
  static async getConfigElement() {
    if (!customElements.get("ha-form")) await Promise.race([customElements.whenDefined("ha-form"), new Promise((r, f) => setTimeout(() => f(new Error("ha-form")), 10000))]);
    return document.createElement("byd-akku-dashboard-editor");
  }
  static async generate(config, hass) {
    const K = await bydDashCard(), out = bydDashBauen(config, hass, K);
    try { bydDashLetzt.set(bydDashKey(config), JSON.stringify(out)); } catch (e) { /* egal */ }
    return out;
  }
  // HA ruft das bei jeder Änderung von hass auf (auch jedem Zustand) – deshalb erst rechnen, wenn sich das Register der
  // Entitäten geändert hat (dann 5 s lang: der Zustand eines neuen Helfers kommt oft erst kurz danach) oder etwas
  // nachzuholen ist.
  static shouldRegenerate(config, oldHass, newHass) {
    if (!oldHass || !newHass) return false;
    if (oldHass.entities !== newHass.entities) bydDashPruefenBis = Date.now() + 5000;
    if (!bydDashNachholen && Date.now() > bydDashPruefenBis) return false;
    if (bydDashHalt()) { bydDashNachholen = true; return false; }
    bydDashNachholen = false;
    const key = bydDashKey(config);
    let neu;
    try { neu = JSON.stringify(bydDashBauen(config, newHass, customElements.get(BYD_DASHBOARD_CARD) || null)); } catch (e) { return false; }
    if (neu === bydDashLetzt.get(key)) return false;
    bydDashLetzt.set(key, neu); // schon jetzt merken: Scheitert das Bauen bei HA, nicht bei jeder Änderung wieder
    return true;
  }
}
// B-110: laufende Fassung melden (Fenster „Paket“ in Akku-Zellen). Die zuerst geladene Fassung definiert die Karte und
// trägt sich als v ein; jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["byd-akku-dashboard"] = K["byd-akku-dashboard"] || { alle: [] }); e.alle.push(BYD_DASHBOARD_VERSION); if (!customElements.get("ll-strategy-dashboard-" + BYD_DASHBOARD_TYPE)) { e.v = BYD_DASHBOARD_VERSION; } } catch (e) { /* ohne globalThis/customElements */ }
if (!customElements.get("ll-strategy-dashboard-" + BYD_DASHBOARD_TYPE)) {
  customElements.define("ll-strategy-dashboard-" + BYD_DASHBOARD_TYPE, BydAkkuDashboardStrategy);
  if (!customElements.get("byd-akku-dashboard-editor")) customElements.define("byd-akku-dashboard-editor", BydAkkuDashboardEditor);
  // Auswahl „Dashboard hinzufügen“ (neuere HA-Versionen; ältere überlesen den Eintrag)
  window.customStrategies = window.customStrategies || [];
  window.customStrategies.push({ type: BYD_DASHBOARD_TYPE, strategyType: "dashboard", name: bydDashText(null, "name"), description: bydDashText(null, "description"),
    // B-149: unter 2.0 (BYD HVS/HVM Manager) dessen Repository. Erst beim Lesen entschieden (Fenster „Dashboard hinzufügen“) –
    // beim Laden der Datei gibt es noch kein hass
    get documentationURL() {
      let c = null;
      try { const ha = document.querySelector("home-assistant"); c = ha && ha.hass && ha.hass.config && ha.hass.config.components; } catch (e) { /* ohne */ }
      return Array.isArray(c) && ["byd_hvs_manager", "fronius_battery_manager"].some((d) => c.includes(d))
        ? "https://github.com/jdeixi/ha-byd-hvs-hvm-manager#readme" : "https://github.com/jdeixi/ha-byd-hvs-hvm-logger#readme";
    } });
  console.info(`%c BYD-AKKU-DASHBOARD %c ${BYD_DASHBOARD_VERSION} `, "background:#1b5e20;color:#fff;border-radius:3px 0 0 3px", "background:#333;color:#fff;border-radius:0 3px 3px 0");
}
