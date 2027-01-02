/*
 * Cozify HUB: a ready-made dashboard.
 *
 * Served by the integration and loaded on every page. From Home Assistant 2026.5
 * it is offered under Community dashboards when adding a dashboard. On older
 * versions use:   strategy:
 *                   type: custom:cozify-dev-hub
 *
 * Options (Edit dashboard -> the strategy editor, or YAML):
 *   advanced: false   true adds the Rules, Technology and Diagnostics tabs
 *   luxury:   true    flat cards when button-card is installed (Marketplace);
 *                     built-in tile cards otherwise
 *   entry_id:         which hub, when there are several
 *
 * Devices are grouped by their Home Assistant area. The entities are looked up
 * with the websocket command cozify_dev/hub_dashboard, so renaming entities,
 * devices or areas does not break the dashboard.
 */
const { registryChanged, modeChanged, modesOf, usedBy } = await import(`./registry_watch.js${new URL(import.meta.url).search}`);

const TYPE = "cozify-dev-hub";
const DOMAIN = "cozify_dev";
const WS = `${DOMAIN}/hub_dashboard`;
// While Home Assistant is still starting (or this integration has not loaded yet) the answer is empty or an error. That is
// not "no integration": the page says it is starting and opens by itself a moment later. After about a minute of waiting
// the plain "nothing found" text is shown, so a missing integration is still told.
function startingUp(hass) {
  const state = hass && hass.config && hass.config.state;
  if (state && state !== "RUNNING") return true;
  let tries = 0;
  try { tries = Number(window.sessionStorage.getItem("cozify-hub-starting") || 0); } catch (err) { tries = 0; }
  if (tries >= 12) return false;
  try { window.sessionStorage.setItem("cozify-hub-starting", String(tries + 1)); } catch (err) { /* private mode: wait once */ }
  return true;
}
// Ask Home Assistant for the dashboard again: a page reload is the one way that always rebuilds a strategy dashboard.
function retrySoon() {
  if (typeof window.location === "object" && typeof window.location.reload === "function") setTimeout(() => window.location.reload(), 5000);
}

const NAME = "Cozify HUB";

const STR = {
  en: {
    not_answering: "{0} not answering", no_answer: "not answering", unnamed: "Unnamed device", today: "today", active_now: "Active now", cloud_login: "Cloud login", from_meter: "from the electricity meter", now: "now", seen: "last seen", local: "local", cloud: "cloud relay", full: "full control", ro_mode: "read-only", lights_on_sub: "{0} of {1} on",
    all_off: "All off", lamps_one: "1 lamp not reachable, often switched off at the wall", lamps_many: "{0} lamps not reachable, often switched off at the wall",
    lamps_title: "Lamps not reachable", lamps_note: "The hub cannot tell why a lamp does not answer. It is often switched off at the wall.", all_devices: "All devices",
    control_allowed: "Control allowed", view_only: "View only", confirm_unlock: "Allow control of this hub from Home Assistant?", confirm_lock: "Make this hub view only?",
    g_temperature: "Temperature", g_humidity: "Humidity", g_air: "Air quality", g_motion: "Motion", g_doors: "Doors and windows", g_leak: "Leak and smoke",
    g_power: "Plugs and power", g_pressure: "Air pressure", g_other: "Other", st_clear: "Clear", st_motion: "Motion", st_wet: "Leak", st_dry: "Dry", st_smoke: "Smoke", st_ok: "OK",
    home: "Overview", sensors: "Sensors", rules: "Rules", tech: "Technology", diagnostics: "Diagnostics",
    other: "Other", scenes: "Scenes", lights_on: "Lights", power_now: "Power", offline: "Offline",
    all_ok: "all reachable", all_else_ok: "Everything else works", of_devices: "of {0} devices", of_lights: "of {0} lights", sockets: "metering devices",
    on: "On", off: "Off", open: "Open", closed: "Closed", opening: "Opening", closing: "Closing",
    heating: "Heating", cooling: "Cooling", idle: "Idle", unavailable: "Unavailable",
    no_controls: "Nothing to control here. The measurements are on the Sensors tab.",
    no_sensors: "No sensors found.", no_rules: "No rules on this hub.",
    rules_help: "Rules run in the hub itself, also when Home Assistant is down. Switching one off here switches it off in the hub.",
    read_only: "View only", read_only_note: "This hub is view only: the dashboard shows states but cannot control anything. Allow control under Settings.",
    settings: "Settings", set_features: "Features", set_more: "More", read_only_d: "Devices can be seen but not controlled from here. Tap to allow control.", control_allowed_d: "You can control devices from here. Tap for view only.",
    set_configure: "Change settings", set_configure_d: "Address, entity names, curtain direction", report_problem_d: "A finished mail to support", set_repairs: "Notices and repairs",
    set_repairs_d: "Things that need your attention", set_note: "Changing between control allowed and view only reloads the integration for a moment.",
    hub: "Hub", host: "Address", connection: "Connection", access_mode: "Access", version: "Firmware", spec_revision: "API revision",
    hubkey: "HubKey valid until", hubkey_label: "HubKey", token: "Cloud login valid until", days_left: "{0} days left", renewed: "renewed automatically",
    invert: "Curtains reversed", yes: "yes", no: "no", connection_7d: "Connection, 7 days",
    devices: "Devices", device: "Device", area: "Room", status: "Status", battery: "Battery", last_seen: "Last seen",
    reachable: "reachable", unreachable: "unreachable", battery_low: "low", battery_ok: "OK",
    problems: "Needs attention", no_problems: "Everything is reachable and no battery is low.", report_problem: "Report a problem",
    no_hub: "No Cozify HUB found. Add the integration first.", starting: "Home Assistant is starting. This page opens by itself in a moment.",
    opt_advanced: "Advanced: Rules, Technology and Diagnostics tabs", opt_luxury: "Luxury cards (needs button-card from the Marketplace)",
    opt_entry_id: "Hub",
    disclaimer: "Cozify supports this integration on a best-effort basis. It is a contribution to the ecosystem by Cozify and open to the community for further development.",
    strategy_desc: "Rooms with lights, switches, climate, curtains and sensors. Switch on Advanced for rules, technology and diagnostics.",
  },
  sv: {
    not_answering: "{0} svarar inte", no_answer: "svarar inte", unnamed: "Namnlös enhet", today: "idag", active_now: "Aktiva nu", cloud_login: "Molninloggning", from_meter: "från elmätaren", now: "nu", seen: "senast", local: "lokal", cloud: "via molnet", full: "full kontroll", ro_mode: "skrivskyddad", lights_on_sub: "{0} av {1} tända",
    all_off: "Alla av", lamps_one: "1 lampa ej nåbar, ofta avstängd vid strömbrytaren", lamps_many: "{0} lampor ej nåbara, ofta avstängda vid strömbrytaren",
    lamps_title: "Lampor som inte nås", lamps_note: "Hubben kan inte säga varför en lampa inte svarar. Ofta är den avstängd vid strömbrytaren.", all_devices: "Alla enheter",
    control_allowed: "Styrning tillåten", view_only: "Endast visning", confirm_unlock: "Tillåta styrning av hubben från Home Assistant?", confirm_lock: "Göra hubben endast visande?",
    g_temperature: "Temperatur", g_humidity: "Luftfuktighet", g_air: "Luftkvalitet", g_motion: "Rörelse", g_doors: "Dörrar och fönster", g_leak: "Läckage och rök",
    g_power: "Eluttag och effekt", g_pressure: "Lufttryck", g_other: "Övrigt", st_clear: "Lugnt", st_motion: "Rörelse", st_wet: "Läckage", st_dry: "Torrt", st_smoke: "Rök", st_ok: "OK",
    home: "Översikt", sensors: "Sensorer", rules: "Regler", tech: "Teknik", diagnostics: "Diagnostik",
    other: "Övrigt", scenes: "Scener", lights_on: "Lampor", power_now: "Effekt", offline: "Offline",
    all_ok: "alla nåbara", all_else_ok: "Allt annat fungerar", of_devices: "av {0} enheter", of_lights: "av {0} lampor", sockets: "mätande enheter",
    on: "På", off: "Av", open: "Öppen", closed: "Stängd", opening: "Öppnas", closing: "Stängs",
    heating: "Värmer", cooling: "Kyler", idle: "Vilar", unavailable: "Ej tillgänglig",
    no_controls: "Inget att styra här. Mätvärdena finns under fliken Sensorer.",
    no_sensors: "Inga sensorer hittades.", no_rules: "Inga regler på den här hubben.",
    rules_help: "Reglerna körs i själva hubben, även när Home Assistant är nere. Stänger du av en här stängs den av i hubben.",
    read_only: "Endast visning", read_only_note: "Hubben är endast visande: panelen visar lägen men kan inte styra något. Tillåt styrning under Inställningar.",
    settings: "Inställningar", set_features: "Funktioner", set_more: "Mer", read_only_d: "Enheter kan ses men inte styras härifrån. Tryck för att tillåta styrning.", control_allowed_d: "Du kan styra enheter härifrån. Tryck för endast visning.",
    set_configure: "Ändra inställningar", set_configure_d: "Adress, entitetsnamn, gardinriktning", report_problem_d: "Ett färdigt mejl till supporten", set_repairs: "Meddelanden och reparationer",
    set_repairs_d: "Sådant som behöver din uppmärksamhet", set_note: "När du växlar mellan styrning tillåten och endast visning laddas integrationen om en kort stund.",
    hub: "Hubb", host: "Adress", connection: "Anslutning", access_mode: "Åtkomst", version: "Programversion", spec_revision: "API-revision",
    hubkey: "HubKey giltig till", hubkey_label: "HubKey", token: "Molninloggning giltig till", days_left: "{0} dygn kvar", renewed: "förnyas automatiskt",
    invert: "Gardiner omvända", yes: "ja", no: "nej", connection_7d: "Anslutning, 7 dygn",
    devices: "Enheter", device: "Enhet", area: "Rum", status: "Status", battery: "Batteri", last_seen: "Senast sedd",
    reachable: "nåbar", unreachable: "ej nåbar", battery_low: "lågt", battery_ok: "OK",
    problems: "Behöver åtgärd", no_problems: "Allt är nåbart och inget batteri är lågt.", report_problem: "Rapportera ett problem",
    no_hub: "Ingen Cozify HUB hittades. Lägg till integrationen först.", starting: "Home Assistant startar. Sidan öppnas av sig själv om en stund.",
    opt_advanced: "Avancerat: flikarna Regler, Teknik och Diagnostik", opt_luxury: "Lyxkort (kräver button-card från Marketplace)",
    opt_entry_id: "Hubb",
    disclaimer: "Cozify stöder den här integrationen i mån av möjlighet. Den är ett bidrag till ekosystemet från Cozify och är öppen för gemenskapen att utveckla vidare.",
    strategy_desc: "Rum med lampor, brytare, klimat, gardiner och sensorer. Slå på Avancerat för regler, teknik och diagnostik.",
  },
  fi: {
    not_answering: "{0} ei vastaa", no_answer: "ei vastaa", unnamed: "Nimetön laite", today: "tänään", active_now: "Päällä nyt", cloud_login: "Pilvikirjautuminen", from_meter: "sähkömittarista", now: "nyt", seen: "viimeksi", local: "paikallinen", cloud: "pilven kautta", full: "täysi ohjaus", ro_mode: "vain luku", lights_on_sub: "{0} / {1} päällä",
    all_off: "Kaikki pois", lamps_one: "1 valo ei tavoitettavissa, usein sammutettu seinäkatkaisijasta", lamps_many: "{0} valoa ei tavoitettavissa, usein sammutettu seinäkatkaisijasta",
    lamps_title: "Valot, joita ei tavoiteta", lamps_note: "Keskitin ei tiedä, miksi valo ei vastaa. Usein se on sammutettu seinäkatkaisijasta.", all_devices: "Kaikki laitteet",
    control_allowed: "Ohjaus sallittu", view_only: "Vain katselu", confirm_unlock: "Sallitaanko keskittimen ohjaus Home Assistantista?", confirm_lock: "Muutetaanko keskitin vain katseltavaksi?",
    g_temperature: "Lämpötila", g_humidity: "Kosteus", g_air: "Ilmanlaatu", g_motion: "Liike", g_doors: "Ovet ja ikkunat", g_leak: "Vuoto ja savu",
    g_power: "Pistorasiat ja teho", g_pressure: "Ilmanpaine", g_other: "Muut", st_clear: "Rauhallinen", st_motion: "Liikettä", st_wet: "Vuoto", st_dry: "Kuiva", st_smoke: "Savu", st_ok: "OK",
    home: "Yleiskatsaus", sensors: "Anturit", rules: "Säännöt", tech: "Tekniikka", diagnostics: "Diagnostiikka",
    other: "Muut", scenes: "Tilanteet", lights_on: "Valot", power_now: "Teho", offline: "Ei yhteyttä",
    all_ok: "kaikki tavoitettavissa", all_else_ok: "Kaikki muu toimii", of_devices: "/ {0} laitetta", of_lights: "/ {0} valoa", sockets: "mittaavaa laitetta",
    on: "Päällä", off: "Pois", open: "Auki", closed: "Kiinni", opening: "Avautuu", closing: "Sulkeutuu",
    heating: "Lämmittää", cooling: "Jäähdyttää", idle: "Lepää", unavailable: "Ei saatavilla",
    no_controls: "Täällä ei ole ohjattavaa. Mittaukset ovat Anturit-välilehdellä.",
    no_sensors: "Antureita ei löytynyt.", no_rules: "Tässä keskittimessä ei ole sääntöjä.",
    rules_help: "Säännöt toimivat keskittimessä, myös kun Home Assistant ei ole käynnissä. Kun kytket säännön pois tästä, se kytkeytyy pois keskittimessä.",
    read_only: "Vain katselu", read_only_note: "Keskitin on vain katselutilassa: näkymä näyttää tilat mutta ei voi ohjata mitään. Salli ohjaus Asetukset-välilehdellä.",
    settings: "Asetukset", set_features: "Toiminnot", set_more: "Lisää", read_only_d: "Laitteita voi katsoa mutta ei ohjata täältä. Napauta salliaksesi ohjauksen.", control_allowed_d: "Voit ohjata laitteita täältä. Napauta vain katselua varten.",
    set_configure: "Muuta asetuksia", set_configure_d: "Osoite, entiteettien nimet, verhojen suunta", report_problem_d: "Valmis viesti tukeen", set_repairs: "Ilmoitukset ja korjaukset",
    set_repairs_d: "Asiat, jotka tarvitsevat huomiotasi", set_note: "Kun vaihdetaan ohjaus sallittu- ja vain katselu -tilan välillä, integraatio latautuu hetkeksi uudelleen.",
    hub: "Keskitin", host: "Osoite", connection: "Yhteys", access_mode: "Käyttö", version: "Laiteohjelmisto", spec_revision: "API-versio",
    hubkey: "HubKey voimassa", hubkey_label: "HubKey", token: "Pilvikirjautuminen voimassa", days_left: "{0} vrk jäljellä", renewed: "uusitaan automaattisesti",
    invert: "Verhot käänteisesti", yes: "kyllä", no: "ei", connection_7d: "Yhteys, 7 vrk",
    devices: "Laitteet", device: "Laite", area: "Huone", status: "Tila", battery: "Paristo", last_seen: "Viimeksi nähty",
    reachable: "tavoitettavissa", unreachable: "ei tavoitettavissa", battery_low: "heikko", battery_ok: "OK",
    problems: "Vaatii huomiota", no_problems: "Kaikki laitteet ovat tavoitettavissa eikä yksikään paristo ole heikko.", report_problem: "Ilmoita ongelmasta",
    no_hub: "Cozify HUB -keskitintä ei löytynyt. Lisää integraatio ensin.", starting: "Home Assistant käynnistyy. Sivu avautuu itsestään hetken kuluttua.",
    opt_advanced: "Edistynyt: Säännöt-, Tekniikka- ja Diagnostiikka-välilehdet", opt_luxury: "Ylelliset kortit (vaatii button-cardin Marketplacesta)",
    opt_entry_id: "Keskitin",
    disclaimer: "Cozify tukee tätä integraatiota mahdollisuuksien mukaan. Se on Cozifyn panos ekosysteemiin ja avoin yhteisön jatkokehitykselle.",
    strategy_desc: "Huoneet valoineen, kytkimineen, ilmastoineen, verhoineen ja antureineen. Valitse Edistynyt nähdäksesi säännöt, tekniikan ja diagnostiikan.",
  },
};

// Always the language of Home Assistant (English when it is not offered): there is no setting of our own.
const lang = (hass) => {
  const l = ((hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || "en")
    .slice(0, 2).toLowerCase();
  return STR[l] ? l : "en";
};
const T = (l, key, ...args) => {
  let s = (STR[l] && STR[l][key]) || STR.en[key] || key;
  args.forEach((a, i) => { s = s.replace(`{${i}}`, a); });
  return s;
};
const dc = (l) => (l === "en" ? "." : ",");

// One number format: fixed decimals in the number format chosen in Home Assistant (hass.locale.number_format and the
// language). Pure and self-contained, as it is pasted into the button-card templates.
function fmtNum(value, digits, language, nf) {
  const v = typeof value === "number" ? value : parseFloat(value);
  if (!Number.isFinite(v)) return "–";
  let loc = language || "en", grouping = true;
  if (nf === "system") loc = undefined;
  else if (nf === "comma_decimal") loc = "en-US";
  else if (nf === "decimal_comma") loc = "de-DE";
  else if (nf === "space_comma") loc = "fr-FR";
  else if (nf === "none") { loc = "en-US"; grouping = false; }
  return new Intl.NumberFormat(loc, { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: grouping }).format(v);
}
// (v, digits) => text, at the time the template runs; the dashboard's language when the template has no hass
const fmtJs = (l) => `((v, d) => { const loc = (typeof hass !== 'undefined' && hass && hass.locale) || {}; return (${fmtNum.toString()})(v, d, loc.language || '${l}', loc.number_format); })`;

// What an entity role means. The websocket command sends each entity under its role: the key of its unique
// id (hub_<device id>_<key>), or the platform for the entity that has none (hub_<device id>).
const CONTROL_KEYS = ["light", "switch", "climate", "cover", "fan", "valve"];
const STATUS_KEYS = ["power", "target_temperature", "cover_position", "valve_opening", "ventilation_mode", "fan_speed", "aircon_mode"];
const BADGE_KEYS = ["temperature"];       // the room heading shows the temperature only (a longer row is cut on a phone)
const MEASURE_KEYS = ["temperature", "humidity", "co2", "pressure", "lux", "active_power", "active_current", "energy_today",
  "heating_demand", "analog_value"];
const BINARY_KEYS = ["motion", "contact", "moisture", "smoke", "siren", "twilight"];
const ICONS = { temperature: "mdi:thermometer", humidity: "mdi:water-percent", co2: "mdi:molecule-co2",
  pressure: "mdi:gauge", lux: "mdi:brightness-5", active_power: "mdi:flash", energy_today: "mdi:lightning-bolt" };

// --- luxury building blocks (custom:button-card, styles inline) ----------------
// Flat look tokens (docs/UI_STANDARD.md): a plain dark tile, a thin neutral edge, 18 px corners; the colour of a
// function is only an accent on the icon, the value and (for a state) the edge. No glow, no gradient fill.
const OFF_BG = "var(--ha-card-background, var(--card-background-color))";
const FLAT_EDGE = "1px solid rgba(255,255,255,0.12)";
const RADIUS = "18px";

// zones: [[upper limit, "r,g,b"], ...]; the last one is used above every limit
const zoneJs = (zones, valueJs) =>
  `const z=${JSON.stringify(zones)}; const v=(${valueJs}); let c=z[z.length-1][1]; ` +
  `if (v === null || Number.isNaN(v)) { c = '144,164,174'; } else { for (const [lim, rgb] of z) { if (v < lim) { c = rgb; break; } } } `;

function luxStat({ entity, name, icon, valueJs, textJs, subJs, zones, update }) {
  const z = zoneJs(zones, valueJs);
  return {
    type: "custom:button-card", entity, name, icon, show_state: false,
    triggers_update: update || [entity],
    tap_action: { action: "none" },
    custom_fields: { val: `[[[ return ${textJs}; ]]]`, sub: subJs ? `[[[ return ${subJs}; ]]]` : "" },
    styles: {
      card: [
        { padding: "12px 14px" }, { "border-radius": RADIUS }, { height: "100%" }, { "min-height": "112px" },
        { background: OFF_BG }, { border: FLAT_EDGE },
      ],
      grid: [{ "grid-template-areas": "\"i n\" \"val val\" \"sub sub\"" }, { "grid-template-columns": "26px 1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "column-gap": "6px" }, { "justify-items": "start" }, { "align-items": "center" }, { "text-align": "left" }],
      img_cell: [{ "justify-self": "start" }, { width: "22px" }, { height: "22px" }, { margin: "0" }],
      icon: [{ width: "22px" }, { color: `[[[ ${z} return 'rgb(' + c + ')'; ]]]` }],
      name: [{ "justify-self": "start" }, { "text-align": "left" }, { "font-size": "13px" }, { "font-weight": "600" },
        { "line-height": "1.25" }, { "white-space": "normal" }, { overflow: "hidden" }, { display: "-webkit-box" },
        { "-webkit-line-clamp": "2" }, { "-webkit-box-orient": "vertical" }],
      custom_fields: {
        val: [{ "justify-self": "start" }, { "font-size": "24px" }, { "white-space": "nowrap" }, { "font-weight": "300" }, { "line-height": "1.1" },
          { color: `[[[ ${z} return 'rgb(' + c + ')'; ]]]` }],
        sub: [{ "justify-self": "start" }, { "font-size": "11px" }, { color: "var(--secondary-text-color)" }, { "white-space": "nowrap" }],
      },
    },
  };
}

// The settings look shared with Cozify HAN: a full-width flat card, an icon in the colour of the
// function, a bold title and a small description. nameJs: a JavaScript expression for a title that follows a state.
function luxButton({ name, icon, rgb, tap_action, entity, nameJs, desc }) {
  const card = {
    type: "custom:button-card", name: nameJs ? `[[[ return ${nameJs}; ]]]` : name, icon, show_state: false, tap_action,
    hold_action: entity ? { action: "more-info" } : { action: "none" },
    styles: {
      card: [{ padding: "10px 14px" }, { "border-radius": RADIUS }, { height: "100%" },
        { background: OFF_BG }, { border: FLAT_EDGE }],
      grid: [{ "grid-template-areas": desc ? "\"i n\" \"i d\"" : "\"i n\"" }, { "grid-template-columns": "28px 1fr" }, { "column-gap": "8px" }],
      icon: [{ width: "22px" }, { color: `rgb(${rgb})` }],
      name: [{ "justify-self": "start" }, { "font-size": "14px" }, { "font-weight": "600" },
        { "white-space": "normal" }, { "text-align": "left" }, { "line-height": "1.2" }],
    },
  };
  if (desc) {
    card.custom_fields = { d: desc };
    card.styles.custom_fields = { d: [{ "justify-self": "start" }, { "font-size": "11px" }, { opacity: "0.65" }, { "text-align": "left" },
      { "white-space": "normal" }, { "line-height": "1.25" }, { "margin-top": "2px" }] };
  }
  if (entity) card.entity = entity;
  return card;
}

// The Diagnostics view's one way to report a problem: the integration page, where Configure > Report a problem
// prepares a finished mail to support. Only offered while the integration has the feature switched on.
const REPORT_PATH = `/config/integrations/integration/${DOMAIN}`;
const reportAction = { action: "navigate", navigation_path: REPORT_PATH };

// A device tile whose edge and icon take the colour while active. rgbJs / onJs / stJs / infoJs are JavaScript
// expressions evaluated by button-card with `entity` in scope.
// fillJs: a JavaScript expression for a level 0-100 (or null): the tile is filled from below up to it, so that a dim lamp and a bright one differ
function luxTile({ entity, name, rgbJs, onJs, stJs, infoJs, infoText, tap, compact, row, icon, fillJs }) {
  const on = `(entity && (${onJs}))`;
  const z = compact
    ? { pad: "10px 10px 9px", minH: "84px", icon: "22px", col: "24px", name: "12px", st: "15px", st_w: "500" }
    : row ? { pad: "10px 14px", minH: "56px", icon: "24px", col: "30px", name: "14px", st: "15px", st_w: "600" }
    : { pad: "12px 14px", minH: "96px", icon: "26px", col: "30px", name: "13px", st: "22px", st_w: "300" };
  return {
    type: "custom:button-card", entity, name, show_state: false, triggers_update: [entity], ...(icon ? { icon } : {}),
    tap_action: tap || { action: "more-info" }, hold_action: { action: "more-info" },
    custom_fields: {
      st: `[[[ if (!entity) return '–'; return ${stJs}; ]]]`,
      info: infoText && !compact ? `[[[ return ${JSON.stringify(infoText)}; ]]]`
        : infoJs && !compact ? `[[[ if (!entity) return ''; return ${infoJs}; ]]]` : "",
    },
    styles: {
      card: [{ padding: z.pad }, { "border-radius": "18px" }, { height: "100%" }, { "min-height": z.minH },
        { transition: "all 0.35s ease" },
        { background: fillJs
          ? `[[[ const f = ${on} ? (${fillJs}) : null; return f == null ? '${OFF_BG}' : 'linear-gradient(to top, rgba(' + (${rgbJs}) + ',0.30) ' + f + '%, transparent ' + f + '%), ${OFF_BG}'; ]]]`
          : OFF_BG },
        { border: `[[[ if (!${on}) return '${FLAT_EDGE}'; return '1px solid rgba(' + (${rgbJs}) + ',0.7)'; ]]]` }],
      grid: compact
        ? [{ "grid-template-areas": "\"i\" \"n\" \"st\"" }, { "grid-template-columns": "1fr" },
          { "grid-template-rows": "auto 1fr auto" }, { "row-gap": "4px" }]
        : row ? [{ "grid-template-areas": "\"i n st\" \"i info st\"" }, { "grid-template-columns": "30px 1fr auto" },
          { "grid-template-rows": "auto auto" }, { "column-gap": "10px" }, { "align-items": "center" }]
        : [{ "grid-template-areas": "\"i n\" \"st st\" \"info info\"" }, { "grid-template-columns": "30px 1fr" },
          { "grid-template-rows": "auto 1fr auto" }, { "column-gap": "8px" }],
      img_cell: compact ? [{ "justify-self": "start" }, { width: z.col }, { height: z.col }] : [],
      icon: [{ width: z.icon },
        { color: `[[[ return ${on} ? 'rgb(' + (${rgbJs}) + ')' : 'var(--secondary-text-color)'; ]]]` }],
      name: [{ "justify-self": "start" }, { "align-self": "start" }, { "text-align": "left" }, { "font-size": z.name },
        { "font-weight": "600" }, { "line-height": "1.25" }, { "white-space": "normal" }, { overflow: "hidden" },
        { display: "-webkit-box" }, { "-webkit-line-clamp": "2" }, { "-webkit-box-orient": "vertical" }, { "max-width": "100%" }],
      custom_fields: {
        st: [{ "justify-self": row ? "end" : "start" }, { "font-size": z.st }, { "font-weight": z.st_w }, { "line-height": "1.2" },
          { "margin-top": compact || row ? "0" : "4px" }, { "white-space": "nowrap" }, { overflow: "hidden" }, { "text-overflow": "ellipsis" },
          { "max-width": "100%" },
          { color: `[[[ return ${on} ? 'rgb(' + (${rgbJs}) + ')' : 'var(--primary-text-color)'; ]]]` }],
        info: [{ "justify-self": "start" }, { "font-size": "12px" }, { color: "var(--secondary-text-color)" }, { "white-space": "nowrap" },
          { overflow: "hidden" }, { "text-overflow": "ellipsis" }, { "max-width": "100%" }],
      },
    },
    extra_styles: "ha-card:active { transform: scale(0.97); }",
  };
}

const words = (l) => JSON.stringify(Object.fromEntries(
  ["on", "off", "open", "closed", "opening", "closing", "heating", "cooling", "idle", "unavailable"].map((k) => [k, T(l, k)])));

function controlTile(key, entity, name, l, readOnly, plug) {
  const w = `(${words(l)})`;
  const toggle = readOnly ? { action: "more-info" } : { action: "toggle" };
  const num = (expr, digits) => `${fmtJs(l)}(${expr}, ${digits})`;
  const unavailable = `entity.state === 'unavailable' ? ${w}.unavailable : `;
  switch (key) {
    case "light":
      return luxTile({ compact: true, entity, name, tap: toggle, rgbJs: "'255,179,0'", onJs: "entity.state === 'on'",
        fillJs: "(entity.attributes.brightness != null ? Math.max(4, Math.min(100, Math.round(entity.attributes.brightness / 2.55))) : null)",
        stJs: `${unavailable}(entity.state !== 'on' ? ${w}.off : (entity.attributes.brightness != null ? Math.max(1, Math.round(entity.attributes.brightness / 2.55)) + ' %' : ${w}.on))` });
    case "switch":
    case "power":
      return luxTile({ compact: true, entity, name, tap: key === "power" ? { action: "more-info" } : toggle, rgbJs: "'77,182,172'",
        ...(plug ? { icon: "mdi:power-plug" } : {}),
        onJs: "entity.state === 'on'", stJs: `${unavailable}(entity.state === 'on' ? ${w}.on : ${w}.off)` });
    case "climate":
      return luxTile({ compact: true, entity, name,
        rgbJs: "(entity.attributes.hvac_action === 'cooling' || entity.state === 'cool') ? '79,195,247' : '255,112,67'",
        onJs: "['heating', 'cooling'].includes(entity.attributes.hvac_action) || (entity.attributes.hvac_action == null && entity.state !== 'off')",
        stJs: `${unavailable}(entity.state === 'off' ? ${w}.off : ` +
          `(entity.attributes.current_temperature != null ? ${num("entity.attributes.current_temperature", 1)} + '°' : '') + ` +
          `(entity.attributes.temperature != null ? ' → ' + ${num("entity.attributes.temperature", 1)} + '°' : ''))` });
    case "cover":
      return luxTile({ compact: true, entity, name, tap: toggle, rgbJs: "'100,181,246'", onJs: "entity.state !== 'closed'",
        stJs: `${unavailable}(entity.attributes.current_position != null ? entity.attributes.current_position + ' %' : (${w}[entity.state] || entity.state))`,
        infoJs: `entity.state === 'opening' || entity.state === 'closing' ? ${w}[entity.state] : ''` });
    case "fan": {
      // the preset (home, away, boost ...) as Home Assistant translates it
      const presetJs = "(entity.attributes.preset_mode ? (hass.formatEntityAttributeValue ? " +
        "hass.formatEntityAttributeValue(entity, 'preset_mode') : entity.attributes.preset_mode) : '')";
      return luxTile({ compact: true, entity, name, tap: toggle, rgbJs: "'0,188,212'", onJs: "entity.state === 'on'",
        stJs: `${unavailable}(entity.state !== 'on' ? ${w}.off : (${presetJs} || (entity.attributes.percentage != null ? entity.attributes.percentage + ' %' : ${w}.on)))`,
        infoJs: "entity.state === 'on' && entity.attributes.preset_mode && entity.attributes.percentage != null ? entity.attributes.percentage + ' %' : ''" });
    }
    case "valve":
      return luxTile({ compact: true, entity, name, rgbJs: "'41,182,246'", onJs: "entity.state !== 'closed'",
        stJs: `${unavailable}(entity.attributes.current_position != null ? entity.attributes.current_position + ' %' : (${w}[entity.state] || entity.state))` });
    default: // read-only mirrors: show the value
      // numbers keep their unit; words (the enum sensors: ventilation mode, fan mode, mode) are shown
      // the way Home Assistant translates them, not as the raw state value
      return luxTile({ compact: true, entity, name, rgbJs: "'144,164,174'", onJs: "!['off', 'closed', '0', 'stopped', 'unavailable', 'unknown'].includes(entity.state)",
        stJs: "(isNaN(parseFloat(entity.state)) && hass.formatEntityState ? hass.formatEntityState(entity) : " +
          "(entity.state + (entity.attributes.unit_of_measurement ? ' ' + entity.attributes.unit_of_measurement : '')))" });
  }
}

function plainControl(key, entity, name) {
  const features = { light: [{ type: "light-brightness" }], cover: [{ type: "cover-open-close" }],
    climate: [{ type: "target-temperature" }], fan: [{ type: "fan-speed" }], valve: [{ type: "valve-open-close" }] }[key];
  return { type: "tile", entity, name, ...(features ? { features, features_position: "bottom" } : {}) };
}

const SENSOR_ZONES = {
  temperature: [[18, "79,195,247"], [24, "102,187,106"], [1e12, "255,112,67"]],
  humidity: [[30, "255,179,0"], [60, "102,187,106"], [1e12, "79,195,247"]],
  co2: [[800, "102,187,106"], [1200, "255,179,0"], [1e12, "239,83,80"]],
  active_power: [[100, "144,164,174"], [1500, "102,187,106"], [1e12, "255,179,0"]],
};
const BINARY_RGB = { motion: "255,179,0", contact: "100,181,246", moisture: "239,83,80", smoke: "239,83,80", siren: "239,83,80", twilight: "126,87,194" };

function sensorTile(key, entity, name, l) {
  if (BINARY_KEYS.includes(key)) {
    return luxTile({ entity, name, rgbJs: `'${BINARY_RGB[key] || "77,182,172"}'`, onJs: "entity.state === 'on'",
      stJs: "(hass.formatEntityState ? hass.formatEntityState(entity) : entity.state)",
      infoJs: "(entity.last_changed ? new Date(entity.last_changed).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}) : '')" });
  }
  const zones = SENSOR_ZONES[key] || [[1e12, "77,182,172"]];
  // kWh: one decimal below 10 (a plug that used 0,5 kWh is not "0 kWh"), none from there
  const digits = ["temperature", "pressure"].includes(key) ? "1" : key === "energy_today" ? "(Math.abs(parseFloat(entity.state)) < 9.95 ? 1 : 0)" : "0";
  return luxStat({ entity, name, icon: ICONS[key],
    valueJs: "parseFloat(entity.state)",
    textJs: `(isNaN(parseFloat(entity.state)) ? '–' : ${fmtJs(l)}(parseFloat(entity.state), ${digits})) + ' ' + (entity.attributes.unit_of_measurement || '')`,
    zones });
}

// Hub scenes and rules are named "<hub title> <name>" / "<hub title> <Rule>: <name>" (the word before the colon
// is the translated "Rule").
// "Rule: Damage prevention" and "(dev) Rule: Damage prevention" read "Damage prevention" and "(dev) Damage prevention".
function stripRuleWord(n) {
  return n.replace(/^((?:\([^)]*\)\s*)?)\p{L}+:\s+/u, "$1");
}
function shortName(hass, id, h, isRule) {
  let n = ((hass.states[id] || {}).attributes || {}).friendly_name || id;
  const stripped = !!(h && h.title && n.startsWith(h.title));
  if (stripped) n = n.slice(h.title.length);
  n = n.replace(/^[\s,:-]+/, "");
  if (isRule) {
    // The entry can have been renamed since the entities were named: then the hub's old name is still in front.
    // Cut everything before the "Rule:" word (keeping a "(dev)" in front of it).
    if (!stripped) n = n.replace(/^.*?((?:\([^)]*\)\s*)?)\p{L}+:\s+/u, "$1");
    else n = stripRuleWord(n);
  }
  return n || id;
}

// When a device was last seen, short and relative: "today 03:00", "yesterday 22:10", else "28 Dec 19:31", in the language of
// Home Assistant. Pure and self-contained (it is also pasted into a button-card template; tests/js/run-hub-templates.mjs
// tests it). `now` is a Date or a timestamp; an unreadable time gives "".
function relTime(iso, now, language) {
  const t = new Date(iso), n = new Date(now);
  if (!iso || Number.isNaN(t.getTime()) || Number.isNaN(n.getTime())) return "";
  const day = (d) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  const days = Math.round((day(n) - day(t)) / 86400000);
  const hm = new Intl.DateTimeFormat(language || "en", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(t);
  // today and yesterday in words, anything older as a date ("28 Dec 19:31"): the one date format of the dashboards
  if (days > 1) return shortDate(t, language, true);
  return new Intl.RelativeTimeFormat(language || "en", { numeric: "auto" }).format(-days, "day") + " " + hm;
}


// Short month names for the templates that Home Assistant renders on the server (Jinja has no localised month names).
const MONTHS = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  sv: ["jan", "feb", "mars", "apr", "maj", "juni", "juli", "aug", "sep", "okt", "nov", "dec"],
  fi: ["tammi", "helmi", "maalis", "huhti", "touko", "kesä", "heinä", "elo", "syys", "loka", "marras", "joulu"],
};
// One date format on every Cozify dashboard: the day, then the short name of the month in the language of Home Assistant
// ("28 Dec", with a time "28 Dec 19:31", with the year "28 Dec 2027"). Pure and self-contained (it is pasted into templates).
function shortDate(value, language, withTime, withYear) {
  const t = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(t.getTime())) return "";
  const month = new Intl.DateTimeFormat(language || "en", { month: "short" }).format(t).replace(/\.$/, "");
  let out = t.getDate() + " " + month;
  if (withYear) out += " " + t.getFullYear();
  if (withTime) out += " " + new Intl.DateTimeFormat(language || "en", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(t);
  return out;
}

// The icon of a room: the icon of the Home Assistant area when it has one, else from the room type the hub reports, else from
// a word in the name (English, Swedish, Finnish), else a neutral door.
const ROOM_WORDS = [
  ["mdi:silverware-fork-knife", /kitchen|k[öo]k|keitti[öo]/i], ["mdi:bed", /bed ?room|sovrum|makuuhuone|\bmh\b/i],
  ["mdi:shower", /bath|toilet|wc|\bbad|badrum|dusch|kylpyhuone|suihku|\bpesu/i], ["mdi:garage", /garage|garaasi|autotalli|\btalli\b/i],
  ["mdi:balcony", /balcon|balkong|parveke/i], ["mdi:desk", /office|study|arbets|kontor|työhuone|toimisto/i],
  ["mdi:door", /hall\b|entr|hallway|f[öo]rstuga|\bhall\b|eteinen|kuisti/i], ["mdi:sofa", /living|lounge|vardagsrum|olohuone|\btv/i],
  ["mdi:hot-tub", /sauna|bastu/i], ["mdi:tree", /outdoor|outside|garden|yard|terrace|patio|ute|utomhus|tr[äa]dg[åa]rd|pihalla|piha|ulko|terassi/i],
];
function roomIcon(areaIcon, roomType, name) {
  if (areaIcon) return areaIcon;
  for (const text of [roomType, name]) {
    if (!text) continue;
    for (const [icon, re] of ROOM_WORDS) if (re.test(String(text))) return icon;
  }
  return "mdi:door";
}

// A device name that is a product name (a brand or a model number) tells nothing a person asks for: the room is the name then.
// A name is a product name only when EVERY word in it is a measurement, a brand, a generic device word, a model or a serial. Any
// other word (Fridge, Living Room, Garage ...) makes it a name a person gave, and it stays the name.
const MEASURE_WORD = /^(?:t|h|rh|co2?|pm\d*(?:\.\d)?|tvoc|voc|lux|temp|temperature|hum|humidity|pressure)$/i;
const GENERIC_WORD = /^(?:sn|serial|sensor|thermometer|motion|meter|han|hub|plug|tag|dev|mobile|ui|v\d+)$/i;
const BRAND_WORD = /^(?:shelly|aqara|philips|hue|ikea|tradfri|xiaomi|sonoff|tuya|fibaro|zigbee|z|wave|eurotronic|heatit|zemismart|netatmo|ruuvi|ruuvitag|nous|moes|lidl|innr|osram|ledvance|cozify)$/i;
const SERIAL_WORD = /^(?:\d+|(?=[a-f]*\d)[0-9a-f]{6,}|(?=[a-z0-9]*\d)[a-z0-9]{4,}|[a-z]{1,6}\d{2,}[a-z0-9]*|\d+[a-z]+\d*)$/i;
function isProductName(name) {
  // the test build's " (dev)" suffix and an HTML-escaped "&" are not part of the name
  const n = String(name || "").replace(/\s*\(dev\)\s*$/i, "").replace(/&amp;/gi, "&").trim();
  if (!n) return true;
  const words = n.split(/[^A-Za-z0-9.]+/).filter(Boolean);
  return words.every((w) => MEASURE_WORD.test(w) || GENERIC_WORD.test(w) || BRAND_WORD.test(w) || SERIAL_WORD.test(w));
}

// The scene buttons: the home scene first (its name or id has "home", or the word in Swedish and Finnish), the others
// alphabetically. items: [{ id, name }]; returns the ids.
const HOME_WORD = /home|\bkoti|\bhem(ma)?\b/i;
function orderScenes(items, language) {
  const by = (a, b) => a.name.localeCompare(b.name, language || "en", { sensitivity: "base" });
  const home = (x) => HOME_WORD.test(x.name) || HOME_WORD.test(x.id);
  return [...items.filter(home).sort(by), ...items.filter((x) => !home(x)).sort(by)].map((x) => x.id);
}

const html = (x) => String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// --- views -------------------------------------------------------------------
const heading = (text, icon, badges) => ({ type: "heading", heading: text, icon, ...(badges && badges.length ? { badges } : {}) });
const full = (card) => ({ ...card, grid_options: { columns: "full", rows: "auto" } });
const AREA_ICON = "mdi:sofa-outline";

function byArea(devices, l) {
  const out = new Map();
  for (const d of devices) {
    const a = d.area || T(l, "other");
    if (!out.has(a)) out.set(a, []);
    out.get(a).push(d);
  }
  return out;
}
const areaIcon = (devices) => (devices.find((d) => d.area_icon) || {}).area_icon || AREA_ICON;

function controlsOf(d, readOnly) {
  const keys = readOnly ? STATUS_KEYS : CONTROL_KEYS;
  return keys.filter((k) => d.entities[k]).map((k) => [k, d.entities[k]]);
}

// Names that a fridge or freezer has in the languages of the users (data, like the dictionaries above).
const COLD_STORAGE = /kylsk|\bkyl\b|frys|jääkaap|pakasti|fridge|freezer/i;
const BIG_CONSUMER_W = 100; // a device drawing more than this is shown as "active now"
const CHIP = (rgb) => `display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:12px;` +
  `font-size:12px;font-weight:600;white-space:nowrap;background:rgba(255,255,255,0.04);` +
  `border:1px solid rgba(255,255,255,0.10);color:var(--primary-text-color)`;
const hasControl = (d) => ["switch", "light", "power", "climate"].some((k) => d.entities[k]);

// The very top of Home: a flame and the name of every large consumer that is on (no watts) and, when
// devices stop answering, one small red chip that opens Diagnostics. Each card disappears when empty.
const chipHtml = (rgb, icon, textJs) => `'<span style="${CHIP(rgb)}"><ha-icon icon="${icon}" style="--mdc-icon-size:16px;color:rgb(${rgb})"></ha-icon>' + ${textJs} + '</span>'`;
function chipCard({ update, htmlJs, tap, align, columns }) {
  return {
    type: "custom:button-card", entity: update[0], triggers_update: update, show_name: false, show_icon: false,
    show_state: false, tap_action: tap || { action: "none" }, hold_action: { action: "none" },
    custom_fields: { chips: `[[[ ${htmlJs} ]]]` },
    styles: {
      card: [{ background: "none" }, { border: "none" }, { "box-shadow": "none" }, { padding: "0" }, { overflow: "visible" },
        { display: `[[[ ${htmlJs.replace(/return /g, "const __r = ")}; return __r ? 'block' : 'none'; ]]]` }],
      grid: [{ "grid-template-areas": "\"chips\"" }],
      custom_fields: { chips: [{ "justify-self": align || "start" }] },
    },
    grid_options: { columns: columns || "full", rows: "auto" },
  };
}

// diagnosticsPath: where the red chip leads: the Diagnostics page (a tab with Advanced, else a page of its own with a back arrow)
function statusCards(h, l, diagnosticsPath) {
  const esc = html;
  const consumers = h.devices.filter((d) => d.entities.active_power && hasControl(d))
    .map((d) => ({ n: esc(d.name), p: d.entities.active_power }));
  const heaters = h.devices.filter((d) => d.entities.climate).map((d) => ({ n: esc(d.name), c: d.entities.climate }));
  // Lamps are often switched off at the wall: a lamp that does not answer is no fault. They are counted apart, calmly in grey,
  // and with wording that claims no more than the hub knows. Other devices that do not answer stay a red warning.
  const reachOf = (pred) => h.devices.filter((d) => !isPhoneApp(d)).filter(pred).map((d) => d.entities.reachable).filter(Boolean);
  const reachLamps = reachOf((d) => d.entities.light), reach = reachOf((d) => !d.entities.light);
  const cards = [];
  const active = [...consumers.map((x) => x.p), ...heaters.map((x) => x.c)];
  if (active.length) {
    cards.push(chipCard({ update: active, htmlJs: `
      const C = ${JSON.stringify(consumers)}, H = ${JSON.stringify(heaters)};
      const on = [];
      for (const x of C) { if (parseFloat((states[x.p] || {}).state) > ${BIG_CONSUMER_W}) on.push(x.n); }
      for (const x of H) { if (((states[x.c] || {}).attributes || {}).hvac_action === 'heating' && !on.includes(x.n)) on.push(x.n); }
      return on.length ? '<div style="display:flex;flex-wrap:wrap;gap:8px">' + on.map((n) => ${chipHtml("255,112,67", "mdi:fire", "n")}).join('') + '</div>' : '';` }));
  }
  const tapTo = diagnosticsPath ? { action: "navigate", navigation_path: diagnosticsPath } : null;
  if (reach.length) {
    cards.push(chipCard({ update: reach, tap: tapTo, htmlJs: `
      const n = ${JSON.stringify(reach)}.filter((id) => (states[id] || {}).state === 'off').length;
      return n ? ${chipHtml("239,83,80", "mdi:lan-disconnect", `'${T(l, "not_answering")}'.replace('{0}', n) + ' ›'`)} : '';` }));
  }
  if (reachLamps.length) {
    cards.push(chipCard({ update: reachLamps, tap: tapTo, htmlJs: `
      const n = ${JSON.stringify(reachLamps)}.filter((id) => (states[id] || {}).state === 'off').length;
      return n ? ${chipHtml("144,164,174", "mdi:lightbulb-off-outline", `(n === 1 ? '${T(l, "lamps_one")}' : '${T(l, "lamps_many")}'.replace('{0}', n)) + ' ›'`)} : '';` }));
  }
  return cards;
}

// "All off" of a room: switches off the lamps of that room and nothing else (no plugs, no other room): light.turn_off on exactly
// the room's lamp entities. Shown only while one of them is on and the hub allows control.
const allOffAction = (lamps) => ({ action: "perform-action", perform_action: "light.turn_off", target: { entity_id: lamps } });
function allOffCard(lamps, l) {
  return chipCard({ update: lamps, tap: allOffAction(lamps), align: "end", columns: 4, htmlJs: `
    const on = ${JSON.stringify(lamps)}.some((id) => (states[id] || {}).state === 'on');
    return on ? ${chipHtml("255,179,0", "mdi:lightbulb-off-outline", `'${T(l, "all_off")}'`)} : '';` });
}
// every on/off device that is not a lamp is shown with the plug icon (a socket, or a switch without an outlet class)
// The hub's phone-app entries ("Mobile UI") are devices that have only a connectivity entity and give no manufacturer and no
// model. They come and go with the phone, so they are no fault: left out of the faults and the not-answering count, kept in the full list.
// A device with any other entity, or with a manufacturer or a model, is never left out.
const isPhoneApp = (d) => { const keys = Object.keys(d.entities || {}); return keys.length === 1 && keys[0] === "reachable" && !d.manufacturer && !d.model; };
const isPlug = (d) => d.type === "POWER_SOCKET" || (!!d.entities.switch && !d.entities.light);

// Section cards placed on the 12-column section grid: 4 = three per row on a phone.
const sized = (card, columns) => ({ ...card, grid_options: { columns, rows: "auto" } });
// hidden while the entity does not answer (unavailable) or has no value yet (unknown)
const whenAnswers = (card, entity) => ({ ...card, visibility: [{ condition: "and", conditions: [
  { condition: "state", entity, state_not: "unavailable" }, { condition: "state", entity, state_not: "unknown" }] }] });
const whenAvailable = (card, entity) => ({ ...card, visibility: [{ condition: "state", entity, state_not: "unavailable" }] });

function homeView(h, l, lux, hass, advanced) {
  const sections = [];
  const top = [];
  if (h.read_only) top.push(full({ type: "markdown", content: `**${T(l, "read_only")}.** ${T(l, "read_only_note")}` }));
  if (lux) {
    top.push(...statusCards(h, l, `/${window.location.pathname.split("/")[1]}/diagnostics`));
    const hero = [];
    const lights = h.devices.map((d) => d.entities.light).filter(Boolean);
    // the electricity meter (a device that measures power but controls nothing) is the whole home;
    // without one, the metering sockets are summed
    const meterDevices = h.devices.filter((d) => d.entities.active_power && !hasControl(d));
    // A HAN the hub reads that is also a Cozify HAN entry (matched by the integration by uuid or serial): its own reading is used,
    // the hub's only where it does not answer. [the HAN's, the hub's], one pair per meter.
    const direct = h.direct_power || {};
    const pairs = [...meterDevices.map((d) => [direct[d.id] || null, d.entities.active_power]),
      ...Object.keys(direct).filter((id) => !meterDevices.some((d) => d.id === id)).map((id) => [direct[id], null])];
    const meters = pairs.flat().filter(Boolean);
    const power = meters.length ? meters : h.devices.map((d) => d.entities.active_power).filter(Boolean);
    if (lights.length) {
      const n = `${JSON.stringify(lights)}.filter(id => (states[id] || {}).state === 'on').length`;
      // lights that do not answer are not "off": with none answering it says "–"
      const up = `${JSON.stringify(lights)}.filter(id => !['unavailable', 'unknown', undefined].includes((states[id] || {}).state)).length`;
      hero.push(luxStat({ entity: lights[0], name: T(l, "lights_on"), icon: "mdi:lightbulb-group", update: lights,
        valueJs: `(${up} ? ${n} : NaN)`, textJs: `(${up} ? ${n} : '–')`,
        subJs: `(${up} ? '${T(l, "of_lights", lights.length)}' : '${T(l, "no_answer")}')`,
        zones: [[1, "144,164,174"], [1e12, "255,179,0"]] }));
    }
    if (power.length) {
      // only the sources that answer are added; an unavailable meter is not 0 W: with none answering it says "–"
      const got = pairs.length ? `${JSON.stringify(pairs)}.map(([d, b]) => { const x = parseFloat(((states[d]) || {}).state); return Number.isNaN(x) ? parseFloat(((states[b]) || {}).state) : x; }).filter((x) => !Number.isNaN(x))`
        : `${JSON.stringify(power)}.map((id) => parseFloat((states[id] || {}).state)).filter((x) => !Number.isNaN(x))`;
      const w = `((a) => (a.length ? a.reduce((s, x) => s + x, 0) : NaN))(${got})`;
      hero.push(luxStat({ entity: power[0], name: T(l, "power_now"), icon: "mdi:flash", update: power,
        valueJs: w, textJs: `((w) => (Number.isNaN(w) ? '–' : w >= 1000 ? ${fmtJs(l)}(w / 1000, 1) + ' kW' : Math.round(w) + ' W'))(${w})`,
        subJs: `((n) => (n === 0 ? '${T(l, "no_answer")}' : ${meters.length ? `'${T(l, "from_meter")}'` : `(n < ${power.length} ? n + ' / ' : '') + '${power.length} ${T(l, "sockets")}'`}))(${got}.length)`,
        zones: [[1500, "102,187,106"], [5000, "255,179,0"], [1e12, "239,83,80"]] }));
    }
    hero.forEach((c) => top.push(sized(c, 6)));
  }
  if (h.scenes.length) {
    top.push(heading(T(l, "scenes"), "mdi:palette"));
    const run = (id) => ({ action: "perform-action", perform_action: "scene.turn_on", target: { entity_id: id } });
    orderScenes(h.scenes.map((id) => ({ id, name: shortName(hass, id, h) })), l).forEach((id) => top.push(sized(lux
      ? luxButton({ name: shortName(hass, id, h), icon: "mdi:palette", rgb: "171,71,188", tap_action: run(id), entity: id })
      : { type: "tile", entity: id, name: shortName(hass, id, h), tap_action: run(id), hide_state: true }, 6)));
  }
  if (top.length) sections.push({ type: "grid", cards: top, column_span: 3 });

  // Rooms. Every section is three tiles wide (a tile is 4 of the 12 columns). A room with more than three tiles has a section of its
  // own (full rows of three); a room of up to three tiles shares a section with others while their tiles fit in one row of three
  // (2 + 1, 1 + 1 + 1, a room of three alone), first fit in the order of the rooms. A room with no visible tile is left out.
  const answers = (id) => { const st = hass && hass.states && hass.states[id]; return !st || st.state !== "unavailable"; };
  const rooms = [];
  for (const [area, devices] of byArea(h.devices, l)) {
    const controls = devices.flatMap((d) => controlsOf(d, h.read_only).map(([k, id]) => [k, id, d.name, isPlug(d)]));
    if (controls.length) rooms.push({ area, devices, controls, shown: controls.filter(([, id]) => answers(id)).length });
  }
  // only lamps that answer when the page is built count (the others may be switched off at the wall)
  const lampsOf = (r) => r.devices.filter((d) => d.entities.light && answers(d.entities.light)).length;
  const bundles = [], later = [];
  for (const r of rooms) {
    if (!r.shown) { later.push(r); continue; }       // nothing visible now: a section of its own at the end, shown when a tile appears
    // a room with two or more lamps has its own section, so that "All off" has room for its words
    if (!lux || r.shown > 3 || lampsOf(r) >= 2) { bundles.push({ rooms: [r], size: 99 }); continue; }
    const fit = bundles.find((b) => b.size + r.shown <= 3);
    if (fit) { fit.rooms.push(r); fit.size += r.shown; } else bundles.push({ rooms: [r], size: r.shown });
  }
  const roomHead = (r, alone) => {
    const { area, devices, controls } = r;
    // a fridge or freezer must not stand in for the room's temperature
    const badges = BADGE_KEYS.flatMap((k) => {
      const id = devices.filter((d) => !COLD_STORAGE.test(d.name)).map((d) => d.entities[k]).find(Boolean);
      return id ? [{ type: "entity", entity: id, show_state: true, show_icon: true,
        visibility: [{ condition: "state", entity: id, state_not: "unavailable" }] }] : [];
    });
    const lamps = devices.map((d) => d.entities.light).filter(Boolean);
    // "All off" only for two or more lamps, and always as a button with its words (never a lone icon)
    const withAllOff = lux && !h.read_only && alone && r.devices.filter((d) => d.entities.light && answers(d.entities.light)).length >= 2;
    const icon = roomIcon((devices.find((d) => d.area_icon) || {}).area_icon, (devices.find((d) => d.room_type) || {}).room_type, area);
    const head = heading(area, icon, badges);
    const columns = alone ? (withAllOff ? 8 : 12) : 4 * r.shown;
    return [{ ...head, grid_options: { columns, rows: "auto" } }, ...(withAllOff ? [allOffCard(lamps, l)] : [])];
  };
  const tiles = (r) => r.controls.map(([k, id, name, plug]) => whenAvailable(
    lux ? sized(controlTile(k, id, name, l, h.read_only, plug), 4) : sized(plainControl(k, id, name), 6), id));
  for (const b of bundles) {
    const alone = b.rooms.length === 1;
    sections.push({ type: "grid", cards: [...b.rooms.flatMap((r) => roomHead(r, alone)), ...b.rooms.flatMap(tiles)] });
  }
  // rooms where no tile answers now: heading and tiles together in a section that shows as soon as one tile answers (no empty heading, no gap)
  for (const r of later) {
    sections.push({ type: "grid",
      visibility: [{ condition: "or", conditions: r.controls.map(([, id]) => ({ condition: "state", entity: id, state_not: "unavailable" })) }],
      cards: [...roomHead(r, true), ...tiles(r)] });
  }
  return { title: T(l, "home"), path: "home", type: "sections", max_columns: 3, sections };
}

const PRIMARY = ["temperature", "active_power", "co2", "humidity", "lux", "pressure", "analog_value", "heating_demand",
  "active_current", "energy_today"];

// The sensors as compact lists, grouped by what people ask. A device can be in several groups (a sensor with temperature and
// humidity); a plug or meter is one row in "Plugs and power" with its energy of the day on the same row.
const SENSOR_GROUPS = [
  ["temperature", ["temperature"]], ["humidity", ["humidity"]], ["air", ["co2"]], ["motion", ["motion"]],
  ["doors", ["contact"]], ["leak", ["moisture", "smoke", "siren"]], ["power", ["active_power", "energy_today"]],
  ["pressure", ["pressure"]],
  ["other", ["lux", "analog_value", "heating_demand", "active_current", "twilight"]],
];
const ROW_ICONS = { temperature: "mdi:thermometer", humidity: "mdi:water-percent", co2: "mdi:molecule-co2", motion: "mdi:motion-sensor",
  contact: "mdi:door", moisture: "mdi:water-alert", smoke: "mdi:smoke-detector-variant", siren: "mdi:alarm-light", active_power: "mdi:flash",
  energy_today: "mdi:lightning-bolt", lux: "mdi:brightness-5", pressure: "mdi:gauge", analog_value: "mdi:numeric", heating_demand: "mdi:radiator",
  active_current: "mdi:current-ac", twilight: "mdi:weather-sunset" };

// [{ group, rows: [{ key, entity, name, small, icon, extra }] }], only groups that exist. The room is the name when the device's
// own name is a product name; otherwise the device name with the room as small text.
function sensorGroups(h, l) {
  const out = [];
  for (const [group, keys] of SENSOR_GROUPS) {
    const rows = [];
    for (const d of h.devices) {
      const room = d.area || "";
      const main = !isProductName(d.name) || !room ? d.name : room;
      // the room as small text, unless the device name already says it (case and accents ignored)
      const fold = (t) => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
      const small = main === d.name && !(room && fold(d.name).includes(fold(room))) ? room : "";
      const usable = keys.filter((k) => d.entities[k]);
      const first = usable[0];
      if (!first) continue;
      if (group === "power" && usable.length > 1) { rows.push({ key: "active_power", entity: d.entities.active_power, name: main, small, dev: d.name, extra: d.entities.energy_today }); continue; }
      for (const k of usable) rows.push({ key: k, entity: d.entities[k], name: main, small, dev: d.name });
    }
    // two rows of a group with the same name (two sensors in one room): the device name tells them apart
    for (const r of rows) if (rows.filter((o) => o.name === r.name).length > 1 && !r.small) r.small = r.dev || "";
    if (rows.length) out.push({ group, rows });
  }
  return out;
}

function sensorPanel(g, l) {
  const BIN = { motion: [T(l, "st_clear"), T(l, "st_motion")], contact: [T(l, "closed"), T(l, "open")], moisture: [T(l, "st_dry"), T(l, "st_wet")],
    smoke: [T(l, "st_ok"), T(l, "st_smoke")], siren: [T(l, "off"), T(l, "on")] };
  const update = g.rows.flatMap((r) => [r.entity, r.extra]).filter(Boolean);
  const data = g.rows.map((r) => ({ k: r.key, e: r.entity, x: r.extra || null, n: html(r.name), s: html(r.small), i: ROW_ICONS[r.key] || "mdi:eye" }));
  const body = `${PANEL_JS}
    const R = ${JSON.stringify(data)}, BIN = ${JSON.stringify(BIN)}, TODAY = '${T(l, "today")}', ALARM = ['moisture', 'smoke', 'siren'];
    const fmtN = ${fmtJs(l)};
    const answers = (id) => id && states[id] && !['unavailable', 'unknown'].includes(states[id].state);
    const num = (s, key) => { let v = parseFloat(s.state), u = (s.attributes || {}).unit_of_measurement || '';
      let d = ['°C', '°F'].includes(u) ? 1 : 0;
      if (u === 'W' && Math.abs(v) >= 1000) { v = v / 1000; u = 'kW'; d = 1; }
      if (u === 'Pa') { v = v / 100; u = 'hPa'; }
      if (u === 'kWh') d = Math.abs(v) < 9.95 ? 1 : 0;
      return Number.isNaN(v) ? '–' : fmtN(v, d) + (u ? ' ' + u : ''); };
    const value = (r) => { const s = states[r.e];
      if (BIN[r.k]) { const on = s.state === 'on'; const rgb = on ? (ALARM.includes(r.k) ? RED : r.k === 'contact' ? AMBER : null) : null;
        return [BIN[r.k][on ? 1 : 0], rgb, on]; }
      let t = num(s, r.k); if (r.x && answers(r.x)) t += ' <span style="color:var(--secondary-text-color);font-weight:400">· ' + num(states[r.x], 'energy_today') + ' ' + TODAY + '</span>';
      return [t, null, false]; };
    const rows = R.filter((r) => answers(r.e)).map((r) => { const [t, rgb, on] = value(r);
      const icon = r.k === 'contact' && on ? 'mdi:door-open' : r.i;
      // a tap (or Enter / Space) on a row opens the more-info dialog of its entity
      const open = "this.dispatchEvent(new CustomEvent('hass-more-info',{bubbles:true,composed:true,detail:{entityId:'" + r.e + "'}}))";
      return '<div role="button" tabindex="0" onclick="' + open + '" onkeydown="if(event.key===\\'Enter\\'||event.key===\\' \\'){event.preventDefault();' + open + '}" style="cursor:pointer;display:flex;align-items:center;gap:10px;padding:5px 0;border-top:1px solid rgba(255,255,255,0.06)">' +
        '<ha-icon icon="' + icon + '" style="--mdc-icon-size:20px;flex:none;color:' + (rgb ? 'rgb(' + rgb + ')' : 'var(--secondary-text-color)') + '"></ha-icon>' +
        '<div style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + r.n + (r.s ? ' <span style="color:var(--secondary-text-color);font-size:11px">' + r.s + '</span>' : '') + '</div>' +
        '<div style="font-weight:600;white-space:nowrap' + (rgb ? ';color:rgb(' + rgb + ')' : '') + '">' + t + '</div></div>'; });
    if (!rows.length) return '';
    // the card eats pointer events (its own tap handling): the rows take them back, and nothing goes on to the card after the row's own handler ran
    const stop = ['touchstart', 'touchend', 'touchcancel', 'mousedown', 'mouseup', 'pointerdown', 'pointerup', 'click'].map((ev) => 'on' + ev + '="event.stopPropagation()"').join(' ');
    return '<div ' + stop + ' style="pointer-events:auto">' +
      '<div style="font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:var(--secondary-text-color);margin-bottom:2px">${T(l, "g_" + g.group)}</div>' + rows.join('') + '</div>';`;
  // the frame is only coloured by a state: red for a leak, smoke or siren that is on, amber for an open door or window
  const alarmJs = `${JSON.stringify(g.rows.filter((r) => ["moisture", "smoke", "siren"].includes(r.key)).map((r) => r.entity))}.some((id) => (states[id] || {}).state === 'on') ? '239,83,80' : ` +
    `${JSON.stringify(g.rows.filter((r) => r.key === "contact").map((r) => r.entity))}.some((id) => (states[id] || {}).state === 'on') ? '255,179,0' : '144,164,174'`;
  const card = luxPanel({ entity: update[0], update, htmlJs: body, rgbJs: alarmJs });
  card.styles.card.push({ padding: "10px 14px" });
  card.styles.custom_fields.body.push({ "pointer-events": "auto" });
  // the body is empty when no row answers, but the frame (padding, background, border) belongs to the card: so the card itself is hidden
  // by a visibility rule that is true as soon as one row's entity answers, and it comes back by itself when a sensor answers again
  const answering = (id) => ({ condition: "and", conditions: [{ condition: "state", entity: id, state_not: "unavailable" }, { condition: "state", entity: id, state_not: "unknown" }] });
  card.visibility = [{ condition: "or", conditions: g.rows.map((r) => r.entity).filter(Boolean).map(answering) }];
  return card;
}

function sensorsView(h, l, lux) {
  const groups = sensorGroups(h, l);
  const cards = [];
  if (lux) groups.forEach((g) => cards.push(full(sensorPanel(g, l))));
  else groups.forEach((g) => {
    cards.push(heading(T(l, "g_" + g.group), "mdi:eye-outline"));
    cards.push({ type: "entities", show_header_toggle: false, state_color: true,
      entities: g.rows.map((r) => ({ entity: r.entity, name: r.small ? `${r.name} (${r.small})` : r.name })) });
  });
  if (!cards.length) cards.push({ type: "markdown", content: T(l, "no_sensors") });
  // more than three groups: two columns on a wide screen (the first half left), one list in this order on a phone
  const sections = cards.length > 3 && lux ? [{ type: "grid", cards: cards.slice(0, Math.ceil(cards.length / 2)) }, { type: "grid", cards: cards.slice(Math.ceil(cards.length / 2)) }]
    : [{ type: "grid", cards }];
  return { title: T(l, "sensors"), path: "sensors", type: "sections", max_columns: 2, sections };
}

function rulesView(h, l, lux, hass) {
  const cards = [heading(T(l, "rules"), "mdi:robot"), { type: "markdown", content: T(l, "rules_help") }];
  if (!h.rules.length) {
    cards.push({ type: "markdown", content: T(l, "no_rules") });
  } else if (lux) {
    const w = `(${words(l)})`;
    // the devices a rule reads from and acts on, so that rules with the same name can be told apart
    const names = new Map(h.devices.filter((d) => d.id).map((d) => [d.id, d.name]));
    const devicesOf = (id) => {
      const a = ((hass.states[id] || {}).attributes) || {};
      const found = [];
      for (const part of [a.inputs, a.outputs]) {
        for (const list of Object.values(part && typeof part === "object" ? part : {})) {
          for (const dev of Array.isArray(list) ? list : []) {
            const n = names.get(dev);
            if (n && !found.includes(n)) found.push(n);
          }
        }
      }
      return found.length ? html(found.slice(0, 2).join(", ") + (found.length > 2 ? ` +${found.length - 2}` : "")) : "";
    };
    const tiles = h.rules.map((id) => luxTile({ row: true, entity: id, name: shortName(hass, id, h, true), infoText: devicesOf(id),
      tap: id.startsWith("switch.") ? { action: "toggle" } : { action: "more-info" },
      rgbJs: "'171,71,188'", onJs: "entity.state === 'on'",
      stJs: `entity.state === 'unavailable' ? ${w}.unavailable : (entity.state === 'on' ? ${w}.on : ${w}.off)` }));
    cards.push(...tiles.map(full));   // one rule per line: the whole name stays readable
  } else {
    cards.push({ type: "entities", show_header_toggle: false, state_color: true,
      entities: h.rules.map((id) => ({ entity: id, name: shortName(hass, id, h, true) })) });
  }
  return { title: T(l, "rules"), path: "rules", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards }] };
}

// --- glass panels for the technical tabs ---------------------------------------------
// A button-card that renders an HTML list computed from the live states. rgbJs decides the
// colour of the edge (red while something needs attention, green when all is well).
function luxPanel({ entity, update, htmlJs, rgbJs }) {
  return {
    type: "custom:button-card", entity, triggers_update: update, show_name: false, show_icon: false, show_state: false,
    tap_action: { action: "none" }, hold_action: { action: "none" },
    custom_fields: { body: `[[[ const __h = (() => { ${htmlJs} })(); return __h ? '<div class="cz">' + __h + '</div>' : __h; ]]]` },
    // the last row of a list has no divider under it (no empty line at the bottom of the card)
    extra_styles: ".cz > div:last-child { border-bottom: none !important; margin-bottom: 0 !important; }",
    styles: {
      card: [{ padding: "14px 16px" }, { "border-radius": RADIUS },
        { background: OFF_BG },
        // a coloured frame only means a state: amber (warning) or red (high); everything else is the neutral grey
        { border: `[[[ const c = ${rgbJs}; return (c === '255,179,0' || c === '239,83,80') ? '1px solid rgba(' + c + ',0.6)' : '${FLAT_EDGE}'; ]]]` }],
      grid: [{ "grid-template-areas": "\"body\"" }],
      custom_fields: { body: [{ "justify-self": "stretch" }, { "text-align": "left" }, { "font-size": "14px" }, { "line-height": "1.45" },
        { "white-space": "normal" }, { "overflow-wrap": "break-word" }, { "min-width": "0" }] },
    },
  };
}
// JS helpers available inside the panels' templates
const PANEL_JS = `const dot = (rgb) => '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;flex:none;' +
    'background:rgb(' + rgb + ');margin-top:6px"></span>';
  const row = (rgb, html) => '<div style="display:flex;gap:10px;align-items:flex-start;padding:3px 0">' + dot(rgb) + '<div>' + html + '</div></div>';
  const muted = (t) => '<span style="color:var(--secondary-text-color)">' + t + '</span>';
  const GREEN = '102,187,106', RED = '239,83,80', AMBER = '255,179,0', GREY = '144,164,174';`;

function techView(h, l, lux) {
  if (lux) return luxTechView(h, l);
  const date = (ts) => `{{ (${ts} | timestamp_custom('%-d ') ~ ${JSON.stringify(MONTHS[l] || MONTHS.en)}[(${ts} | timestamp_custom('%-m') | int) - 1] ~ ${ts} | timestamp_custom(' %Y')) }} · ${T(l, "days_left", `{{ ((${ts} - as_timestamp(now())) / 86400) | round(0) | int }}`)}`;
  const tr = (id, map) => `{% set m = ${JSON.stringify(map)} %}{% set v = states('${id}') %}{{ m[v] if v in m else v }}`;
  const rows = [[T(l, "host"), h.host || "–"]];
  if (h.hub.connection) rows.push([T(l, "connection"), tr(h.hub.connection, { local: T(l, "local"), cloud: T(l, "cloud") })]);
  if (h.hub.access_mode) rows.push([T(l, "access_mode"), tr(h.hub.access_mode, { full: T(l, "full"), read_only: T(l, "ro_mode") })]);
  const version = h.version || (h.hub.version ? `{{ states('${h.hub.version}') }}` : null);
  if (version) rows.push([T(l, "version"), version]);
  if (h.hub.spec_revision) rows.push([T(l, "spec_revision"), `{{ states('${h.hub.spec_revision}') }}`]);
  if (h.hub_key_expires) rows.push([T(l, "hubkey"), `${date(h.hub_key_expires)}<br><sub>${T(l, "renewed")}</sub>`]);
  if (h.cloud_token_expires) rows.push([T(l, "token"), `${date(h.cloud_token_expires)}<br><sub>${T(l, "renewed")}</sub>`]);
  rows.push([T(l, "devices"), String(h.devices.length)]);
  if (h.invert_covers || h.devices.some((d) => d.entities.cover)) rows.push([T(l, "invert"), T(l, h.invert_covers ? "yes" : "no")]);
  const left = [heading(h.title, "mdi:router-wireless"),
    { type: "markdown", content: `| ${T(l, "hub")} | |\n|---|---|\n` + rows.map(([a, b]) => `| ${a} | ${b} |`).join("\n") }];
  const sections = [{ type: "grid", cards: left }];
  // no title on the graph itself: it renders twice the size of the other headings
  if (h.hub.connection) sections.push({ type: "grid", cards: [heading(T(l, "connection_7d"), "mdi:lan-connect"),
    { type: "history-graph", hours_to_show: 168, entities: [{ entity: h.hub.connection, name: T(l, "connection") }] }] });
  return { title: T(l, "tech"), path: "technology", type: "sections", max_columns: 2, sections };
}

// A compact list rather than a table: the lines wrap on a phone and need no horizontal scrolling.
function diagnosticsView(h, l, lux, problemReport) {
  if (lux) return luxDiagnosticsView(h, l, problemReport);
  const devs = h.devices.filter((d) => d.entities.reachable || d.entities.battery_low);
  // A name is put into a template: braces would start Jinja, and markdown or HTML characters change the layout.
  const esc = (s) => String(s).replace(/[|*_`{}<>\\]/g, " ").replace(/'/g, "’");
  // when the hub last heard from a device that stopped answering
  const seen = (d) => (d.entities.reachable
    ? `{% set t = state_attr('${d.entities.reachable}', 'last_seen') %}{{ ' · ${T(l, "seen")}\u00a0' ~ (t | as_datetime | as_local).strftime('%-d') ~ ' ' ~ ${JSON.stringify(MONTHS[l] || MONTHS.en)}[(t | as_datetime | as_local).month - 1] ~ (t | as_datetime | as_local).strftime(' %H:%M') if t else '' }}`
    : "");
  const offline = (d) => (d.entities.reachable ? `is_state('${d.entities.reachable}', 'off')` : "false");
  const low = (d) => (d.entities.battery_low ? `is_state('${d.entities.battery_low}', 'on')` : "false");
  const area = (d) => esc(d.area || T(l, "other"));

  const problems = devs.map((d) =>
    `{% if ${offline(d)} %}❌ **${esc(d.name)}** · ${area(d)}${seen(d)}  \n{% endif %}` +
    `{% if ${low(d)} %}🪫 **${esc(d.name)}** · ${area(d)} · ${T(l, "battery")} ${T(l, "battery_low")}  \n{% endif %}`).join("");
  const attention = { type: "markdown", content:
    `{% set p %}${problems}{% endset %}{{ p if p | trim else '✅ ${T(l, "no_problems")}' }}` };

  const groups = [...byArea(devs, l)].map(([a, list]) => `**${esc(a)}**  \n` + list.map((d) =>
    `{{ '❌' if ${offline(d)} else '✅' }} ${esc(d.name)}{{ ' 🪫' if ${low(d)} else '' }}`).join("  \n"));
  const list = { type: "markdown", content: groups.join("\n\n") };
  return { title: T(l, "diagnostics"), path: "diagnostics", type: "sections", max_columns: 2,
    sections: [
      { type: "grid", cards: [heading(T(l, "problems"), "mdi:alert-circle-outline"), attention,
        ...(problemReport ? [{ type: "button", name: T(l, "report_problem"), icon: "mdi:email-fast-outline",
          show_state: false, tap_action: reportAction }] : [])] },
      { type: "grid", cards: [heading(T(l, "devices"), "mdi:format-list-bulleted"), list] }] };
}

// The Settings view: the look of the settings of Cozify HAN (see docs/UI_STANDARD.md). Always shown, also without
// the advanced tabs. The read-only switch lives here and nowhere else.
function settingsView(h, l, lux, problemReport) {
  const open = (path) => ({ action: "navigate", navigation_path: path });
  const integration = `/config/integrations/integration/${DOMAIN}`;
  const on = T(l, "on"), off = T(l, "off");
  const switches = h.hub.read_only ? [lux
    ? luxButton({ entity: h.hub.read_only, icon: "mdi:lock-outline", rgb: "100,181,246",
      desc: `[[[ return entity.state === 'on' ? ${JSON.stringify(T(l, "read_only_d"))} : ${JSON.stringify(T(l, "control_allowed_d"))}; ]]]`,
      // the switch is "read-only": on = view only, off = control allowed. Changing it asks first, in both directions.
      nameJs: `(entity.state === 'on' ? ${JSON.stringify(T(l, "view_only"))} : ${JSON.stringify(T(l, "control_allowed"))})`,
      tap_action: { action: "toggle", confirmation: { text: `[[[ return entity.state === 'on' ? ${JSON.stringify(T(l, "confirm_unlock"))} : ${JSON.stringify(T(l, "confirm_lock"))}; ]]]` } } })
    : { type: "button", entity: h.hub.read_only, name: T(l, "view_only"), icon: "mdi:lock-outline", show_state: true,
      tap_action: { action: "toggle", confirmation: { text: T(l, "confirm_unlock") } } }] : [];
  const link = (name, desc, icon, rgb, path) => (lux ? luxButton({ name, desc, icon, rgb, tap_action: open(path) })
    : { type: "button", name, icon, tap_action: open(path) });
  const cards = [
    ...(switches.length ? [heading(T(l, "set_features"), "mdi:toggle-switch-outline"), ...switches] : []),
    heading(T(l, "set_more"), "mdi:cog-outline"),
    link(T(l, "set_configure"), T(l, "set_configure_d"), "mdi:cog", "255,202,40", integration),
    ...(problemReport ? [link(T(l, "report_problem"), T(l, "report_problem_d"), "mdi:email-fast-outline", "129,199,132", integration)] : []),
    link(T(l, "set_repairs"), T(l, "set_repairs_d"), "mdi:wrench-outline", "239,154,154", "/config/repairs"),
    full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "set_note")}</font>` }),
    full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "disclaimer")}</font>` })];
  return { title: T(l, "settings"), path: "settings", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards }] };
}

function luxTechView(h, l) {
  const H = {
    host: h.host || "–", version: h.version, hubkey: h.hub_key_expires, token: h.cloud_token_expires,
    devices: h.devices.length, invert: h.invert_covers,
    covers: h.devices.some((d) => d.entities.cover), conn: h.hub.connection, access: h.hub.access_mode,
    ver: h.hub.version, spec: h.hub.spec_revision,
  };
  const L = Object.fromEntries(["host", "connection", "access_mode", "version", "spec_revision", "hubkey", "token", "devices",
    "invert", "local", "cloud", "full", "ro_mode", "days_left", "renewed", "yes", "no", "cloud_login", "hubkey_label"].map((k) => [k, T(l, k)]));
  const update = [H.conn, H.access, H.ver, H.spec].filter(Boolean);
  const html = `${PANEL_JS}
    const H = ${JSON.stringify(H)}, L = ${JSON.stringify(L)};
    const st = (id) => (id && states[id] ? states[id].state : null);
    const line = (rgb, label, value) => '<div style="display:flex;gap:10px;align-items:flex-start;padding:4px 0;' +
      'border-bottom:1px solid rgba(255,255,255,0.06)">' + dot(rgb) +
      '<div style="flex:1;color:var(--secondary-text-color)">' + label + '</div><div style="text-align:right">' + value + '</div></div>';
    const shortDate = ${shortDate.toString()};
    const exp = (ts) => { const days = Math.round((ts * 1000 - Date.now()) / 86400000); const d = new Date(ts * 1000);
      return [days > 7 ? GREEN : days > 2 ? AMBER : RED,
        shortDate(d, '${l}', false, true) + '<br>' + muted(L.days_left.replace('{0}', days)) + '<br>' + muted(L.renewed)]; };
    let out = line(GREY, L.host, H.host);
    const c = st(H.conn); if (c) out += line(c === 'local' ? GREEN : AMBER, L.connection, c === 'local' ? L.local : c === 'cloud' ? L.cloud : c);
    const a = st(H.access); if (a) out += line(a === 'full' ? GREEN : AMBER, L.access_mode, a === 'full' ? L.full : L.ro_mode);
    const v = H.version || st(H.ver); if (v) out += line(GREY, L.version, v);
    const sp = st(H.spec); if (sp && sp !== 'unknown') out += line(GREY, L.spec_revision, sp);
    if (H.hubkey) { const [rgb, t] = exp(H.hubkey); out += line(rgb, L.hubkey_label, t); }
    if (H.token) { const [rgb, t] = exp(H.token); out += line(rgb, L.cloud_login, t); }
    out += line(GREY, L.devices, H.devices);
    if (H.covers || H.invert) out += line(GREY, L.invert, H.invert ? L.yes : L.no);
    return out;`;
  const ok = `(states['${H.conn}'] || {}).state === 'cloud' ? '255,179,0' : '102,187,106'`;
  const cards = [heading(h.title, "mdi:router-wireless"),
    luxPanel({ entity: update[0], update, htmlJs: html, rgbJs: H.conn ? ok : "'144,164,174'" })];
  const sections = [{ type: "grid", cards }];
  // no title on the graph itself: it renders twice the size of the other headings
  if (h.hub.connection) sections.push({ type: "grid", cards: [heading(T(l, "connection_7d"), "mdi:lan-connect"),
    { type: "history-graph", hours_to_show: 168, entities: [{ entity: h.hub.connection, name: T(l, "connection") }] }] });
  return { title: T(l, "tech"), path: "technology", type: "sections", max_columns: 2, sections };
}

function luxDiagnosticsView(h, l, problemReport) {
  // Lamps are often switched off at the wall, so a lamp that does not answer is no fault: it is listed apart, in grey, and
  // does not turn the frame red. Other devices that do not answer, and low batteries, come first.
  const devs = h.devices.filter((d) => d.entities.reachable || d.entities.battery_low)
    .map((d) => ({ n: html(d.name), a: html(d.area || T(l, "other")), r: d.entities.reachable || null, b: d.entities.battery_low || null, lamp: !!d.entities.light, app: isPhoneApp(d) }));
  const update = devs.flatMap((d) => [d.r, d.b]).filter(Boolean);
  const L = { battery: `${T(l, "battery")} ${T(l, "battery_low")}`, none: T(l, "no_problems"), problems: T(l, "problems"), rest: T(l, "all_else_ok"), lamps: T(l, "lamps_title"), note: T(l, "lamps_note"),
    all: T(l, "all_devices") };
  const common = `${PANEL_JS}
    const D = ${JSON.stringify(devs)}, L = ${JSON.stringify(L)};
    const shortDate = ${shortDate.toString()};
    const relTime = ${relTime.toString()};
    const off = (d) => d.r && (states[d.r] || {}).state === 'off';
    const low = (d) => d.b && (states[d.b] || {}).state === 'on';
    const fault = (d) => (off(d) && !d.lamp && !d.app) || low(d);`;
  const problems = `(() => { ${common} return D.some(fault); })()`;
  // the real faults only: the heading "Needs attention" and the red or amber frame belong to them alone
  const attention = `${common}
    const seenAt = (d) => { const t = ((states[d.r] || {}).attributes || {}).last_seen; return t ? ' · ' + relTime(t, Date.now(), '${l}') : ''; };
    let out = '';
    for (const d of D) {
      if (off(d) && !d.lamp && !d.app) out += row(RED, '<b>' + d.n + '</b> ' + muted('· ' + d.a + seenAt(d)));
      if (low(d)) out += row(AMBER, '<b>' + d.n + '</b> ' + muted('· ' + d.a + ' · ' + L.battery));
    }
    if (!out) return row(GREEN, D.some((d) => d.lamp && off(d)) ? L.rest : L.none);
    return '<div style="font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:var(--secondary-text-color);margin-bottom:4px">' + L.problems + '</div>' + out;`;
  // lamps that do not answer: a grey card of their own below, with its heading and the hint; gone when there are none
  const lampsCard = `${common}
    const seenAt = (d) => { const t = ((states[d.r] || {}).attributes || {}).last_seen; return t ? ' · ' + relTime(t, Date.now(), '${l}') : ''; };
    const lamps = D.filter((d) => d.lamp && off(d));
    if (!lamps.length) return '';
    return '<div style="font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:var(--secondary-text-color);margin-bottom:4px">' + L.lamps + ' (' + lamps.length + ')</div>' +
      lamps.map((d) => row(GREY, d.n + ' ' + muted('· ' + d.a + seenAt(d)))).join('') +
      '<div style="margin-top:4px">' + muted(L.note) + '</div>';`;
  const lampR = devs.filter((d) => d.lamp && d.r).map((d) => d.r);
  const list = `${common}
    const areas = [];
    for (const d of D) { let g = areas.find((x) => x.a === d.a); if (!g) { g = { a: d.a, d: [] }; areas.push(g); } g.d.push(d); }
    const colour = (d) => (off(d) ? (d.lamp || d.app ? GREY : RED) : low(d) ? AMBER : GREEN);
    return '<details><summary style="cursor:pointer;color:var(--secondary-text-color)">' + L.all + ' (' + D.length + ')</summary>' +
      areas.map((g) => '<div style="font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:var(--secondary-text-color);margin:10px 0 4px">' + g.a + '</div>' +
      '<div style="display:flex;flex-wrap:wrap;gap:4px 14px">' + g.d.map((d) =>
        '<span style="display:inline-flex;gap:7px;align-items:flex-start">' + dot(colour(d)) + '<span>' + d.n + '</span></span>').join('') +
      '</div>').join('') + '</details>';`;
  return { title: T(l, "diagnostics"), path: "diagnostics", type: "sections", max_columns: 2,
    sections: [
      { type: "grid", cards: [
        luxPanel({ entity: update[0], update, htmlJs: attention, rgbJs: `${problems} ? '239,83,80' : '102,187,106'` }),
        ...(lampR.length ? [{ ...luxPanel({ entity: lampR[0], update: lampR, htmlJs: lampsCard, rgbJs: "'144,164,174'" }),
          visibility: [{ condition: "or", conditions: lampR.map((id) => ({ condition: "state", entity: id, state: "off" })) }] }] : []),
        ...(problemReport ? [luxButton({ name: T(l, "report_problem"), desc: T(l, "report_problem_d"), icon: "mdi:email-fast-outline", rgb: "129,199,132",
          tap_action: reportAction })] : [])] },
      { type: "grid", cards: [heading(T(l, "devices"), "mdi:format-list-bulleted"),
        luxPanel({ entity: update[0], update, htmlJs: list, rgbJs: "'144,164,174'" })] }] };
}

async function defined(tag, ms) {
  if (customElements.get(tag)) return true;
  return Promise.race([customElements.whenDefined(tag).then(() => true),
    new Promise((res) => setTimeout(() => res(false), ms))]);
}

// Cleans the hub as the websocket command sent it: entities that no longer have a state (orphaned registry
// entries) are dropped together with devices left empty, and unnamed devices get a readable name.
// Pruning only applies when Home Assistant has states at all.
function normalise(h, hass, l) {
  const states = (hass && hass.states) || {};
  const pruning = Object.keys(states).length > 0;
  const alive = (id) => !pruning || Object.prototype.hasOwnProperty.call(states, id);
  h.rules = (h.rules || []).filter(alive);
  h.scenes = (h.scenes || []).filter(alive);
  h.devices = (h.devices || []).map((d) => ({
    ...d,
    name: !d.name || /^[\s?]*$/.test(String(d.name)) ? T(l, "unnamed") : d.name,
    entities: Object.fromEntries(Object.entries(d.entities || {}).filter(([, id]) => alive(id))),
  })).filter((d) => !pruning || Object.keys(d.entities).length);
  return h;
}

// Tab labels (the Cozify rule, same in HAN and HUB): the name of the tab as text; when there are six tabs or
// more they do not fit a phone, so then every tab gets an icon instead (the name stays as its label).
const TAB_ICONS = { home: "mdi:home", sensors: "mdi:thermometer", rules: "mdi:robot", technology: "mdi:router-wireless",
  diagnostics: "mdi:stethoscope", settings: "mdi:cog-outline" };
function tabIcons(views) {
  const isSettings = (v) => /(^|-)settings$/.test(v.path || "");
  // six tabs or more do not fit a phone: every tab gets an icon; fewer: text tabs, with Settings as the cog
  if (views.filter((v) => !v.subview).length >= 6) views.forEach((v) => { v.icon = isSettings(v) ? TAB_ICONS.settings : TAB_ICONS[v.path] || "mdi:view-dashboard"; });
  else views.forEach((v) => { if (isSettings(v)) v.icon = TAB_ICONS.settings; });
}

// What the page generated last depends on (see registry_watch.js): its entities, the devices and the rooms they are in.
// Before the first page is made only this integration's own entities count.
let watched = { platforms: [DOMAIN], entities: new Set(), devices: new Set(), areaIds: new Set(), areaNames: new Set(), modes: {} };

class CozifyHubDashboardStrategy extends HTMLElement {
  // Home Assistant asks on every update of hass: a change of another integration's device (a router's via_device_id) must not
  // redraw the page, and neither must a software version. Only what this page uses does.
  static shouldRegenerate(config, oldHass, newHass) {
    return registryChanged(oldHass, newHass, watched) || modeChanged(newHass, watched.modes);
  }

  static async generate(config, hass) {
    const l = lang(hass);
    let hubs = [];
    let problemReport = false;
    try {
      const res = await hass.callWS({ type: WS });
      hubs = res.hubs || [];
      problemReport = res.problem_report === true;
    } catch (err) {
      hubs = [];
    }
    if (!hubs.length) {
      const wait = startingUp(hass);
      if (wait) retrySoon();
      return { title: NAME, views: [{ title: T(l, "home"), cards: [{ type: "markdown", content: T(l, wait ? "starting" : "no_hub") }] }] };
    }
    try { window.sessionStorage.removeItem("cozify-hub-starting"); } catch (err) { /* nothing to clear */ }
    const h = normalise(hubs.find((x) => x.entry_id === config.entry_id) || hubs[0], hass, l);
    const previousModes = watched.modes;
    watched = usedBy(hass, {
      platforms: [DOMAIN],
      entities: [...Object.values(h.hub || {}), ...(h.rules || []), ...(h.scenes || []), ...Object.values(h.direct_power || {}),
        ...h.devices.flatMap((d) => Object.values(d.entities || {}))],
      devices: h.devices.map((d) => d.device_id),
      areaNames: h.devices.map((d) => d.area),
    });
    // view only / control allowed changes the page (the switch reloads the integration): a real change of the switch redraws
    watched.modes = modesOf(hass, [(h.hub || {}).read_only], previousModes);
    const lux = config.luxury !== false && await defined("button-card", 1500);
    const views = [homeView(h, l, lux, hass, config.advanced), sensorsView(h, l, lux)];
    if (config.advanced) views.push(rulesView(h, l, lux, hass), techView(h, l, lux), diagnosticsView(h, l, lux, problemReport));
    if (!config.advanced) {
      // the red "not answering" chip on Home opens the list of the devices that do not answer: without Advanced the page has
      // no tab, it opens from the chip and its back arrow leads home
      const diagnostics = diagnosticsView(h, l, lux, problemReport);
      diagnostics.subview = true;
      diagnostics.back_path = `/${window.location.pathname.split("/")[1]}/home`;
      views.push(diagnostics);
    }
    views.push(settingsView(h, l, lux, problemReport));
    tabIcons(views);
    return { title: hubs.length > 1 ? h.title : NAME, views };
  }

  static async getConfigElement() {
    return document.createElement(`${TYPE}-strategy-editor`);
  }
}

class CozifyHubStrategyEditor extends HTMLElement {
  set hass(hass) { this._hass = hass; this._render(); }

  setConfig(config) { this._config = config; this._render(); }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => {
        this._config = { ...this._config, ...ev.detail.value };
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    const l = lang(this._hass);
    this._form.hass = this._hass;
    this._form.data = { advanced: false, luxury: true, ...this._config };
    this._form.schema = [
      { name: "advanced", selector: { boolean: {} } },
      { name: "luxury", selector: { boolean: {} } },
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
    ];
    this._form.computeLabel = (s) => T(l, `opt_${s.name}`);
  }
}

if (!customElements.get(`ll-strategy-dashboard-${TYPE}`)) {
  customElements.define(`ll-strategy-dashboard-${TYPE}`, CozifyHubDashboardStrategy);
  customElements.define(`${TYPE}-strategy-editor`, CozifyHubStrategyEditor);
  window.customStrategies = window.customStrategies || [];
  window.customStrategies.push({
    type: TYPE,
    strategyType: "dashboard",
    name: NAME + " (dev)",
    description: T(lang(document.querySelector("home-assistant")?.hass), "strategy_desc"),
    documentationURL: "https://github.com/cozify/cozify-home-assistant",
  });
}
