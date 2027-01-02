/*
 * Cozify HAN: a ready-made dashboard.
 *
 * Served by the integration and loaded on every page. From Home Assistant 2026.5
 * it is offered under Community dashboards when adding a dashboard. On older
 * versions use:   strategy:
 *                   type: custom:cozify-dev-han
 *
 * Options (Edit dashboard -> the strategy editor, or YAML):
 *   advanced: false   true adds the Technology and Diagnostics tabs (also set by the switch on the Settings tab)
 *   luxury:   true    flat cards when button-card is installed (from the Marketplace);
 *                     built-in cards otherwise
 *   entry_id:         which meter, when there are several
 *
 * The entities are looked up with the websocket command cozify_dev/han_dashboard,
 * so renaming them does not break the dashboard.
 */
// Loaded with this file's own "?v=<version>", so that a browser never keeps an old copy of it.
const { costView, PERIODS: COST_PERIODS } = await import(`./cost_view.js${new URL(import.meta.url).search}`);
const { GAUGE_H, heroBox, HERO_INNER, makeLuxGauge, priceInfo, PRICE_JS, fuseKw } = await import(`./gauge_view.js${new URL(import.meta.url).search}`);
const { registryChanged, registryObjectsChanged, modeChanged, modesOf, usedBy } = await import(`./registry_watch.js${new URL(import.meta.url).search}`);

const TYPE = "cozify-dev-han";
const DOMAIN = "cozify_dev";
const WS = `${DOMAIN}/han_dashboard`;
// While Home Assistant is still starting (or this integration has not loaded yet) the answer is empty or an error. That is
// not "no integration": the page says it is starting and opens by itself a moment later. After about a minute of waiting
// the plain "nothing found" text is shown, so a missing integration is still told.
function startingUp(hass) {
  const state = hass && hass.config && hass.config.state;
  if (state && state !== "RUNNING") return true;
  let tries = 0;
  try { tries = Number(window.sessionStorage.getItem("cozify-han-starting") || 0); } catch (err) { tries = 0; }
  if (tries >= 12) return false;
  try { window.sessionStorage.setItem("cozify-han-starting", String(tries + 1)); } catch (err) { /* private mode: wait once */ }
  return true;
}
// Ask Home Assistant for the dashboard again: a page reload is the one way that always rebuilds a strategy dashboard.
function retrySoon() {
  if (typeof window.location === "object" && typeof window.location.reload === "function") setTimeout(() => window.location.reload(), 5000);
}


const STR = {
  en: {
    overview: "Overview", appliances: "Appliances", tech: "Technology", diagnostics: "Diagnostics",
    power_now: "Power", price_now: "Price", phase_max: "Phases", phase_high: "Highest: phase {0}", tariff_line: "{0} transfer",
    phases: "Phase currents", ph_n: "Phase", phase: "Phase", price_power: "Price and power, today",
    per_day: "Consumption per day", power_24h: "Power, 24 h",
    running: "Recognised appliances", none_named: "No appliances named yet. Name an event below and it gets its own card here.",
    name_events: "Name events", pick: "Event to name", name: "Name", category: "Category",
    do_name: "Name it", do_ignore: "Ignore", unknown: "Unknown events",
    unknown_help: "Pick an event, write what it was and press Name it. Give the same name to the same appliance, even if the power differs.",
    no_unknown: "No unknown events right now.",
    learning_off: "Appliance learning is off",
    learning_off_text: "Turn it on to see which appliances are running: **Settings → Devices & services → Cozify HAN → Configure → Appliance learning**. Everything stays in your Home Assistant.",
    integration: "Integration", webui: "The HAN's own page", learn_history: "Learn from history",
    learn_confirm: "Look through the last 7 days of history for appliances? It takes a few minutes and sends no notifications.",
    learning_running: "Learning…", days: "days",
    live: "Live connection", sse_off: "The live stream is off in the integration options.",
    source: "Data source", sse: "Live connection", polling: "Backup connection", stream_status: "Connection",
    messages: "Readings received since start", reconnects: "Reconnects", last_message: "Last reading", last_error: "Last error",
    st_connected: "Connected", st_unsupported: "not in firmware", st_error: "error, retrying", st_starting: "starting", st_stopped: "stopped",
    sse_or_polling: "Live or backup connection, 24 h",
    learning: "Learning", unknown_cycles: "Unknown cycles", auto: "Recognised automatically", labelled: "Named by you",
    masked: "Masked (EV etc.)", ignored: "Ignored", followed: "Followed devices", power_w: "power",
    temperature: "temperature", switches: "switches/climate", subtracted: "Subtracted power now",
    named: "Named appliances", model: "Trained model", loaded: "loaded", none: "none",
    history_running: "Learning from history", day_of: "day {0} of {1}", cycles_so_far: "cycles so far", started: "started",
    history_last: "Last learning from history", cycles: "cycles", unknown_l: "unknown", known_l: "already known",
    metered: "Metered devices", device: "Device", now: "Now", status: "Status", subtracting: "subtracted",
    learning_n: "learning", mirror: "the meter itself", no_metered: "No metered devices found.",
    hints: "Hints", phase_short: "phase",
    
    
    
    connection: "Connection", voltage: "Voltage", energy: "Energy",
    import_total: "Imported", export_total: "Exported", peak_import: "Highest power today", device_info: "Device",
    cloud_7d: "Cloud connection, 7 days", max: "Max", fuse_n: "Fuse", peak: "Peak", peak_today: "Peak today",
    no_meter: "No Cozify HAN found. Add the integration first.", starting: "Home Assistant is starting. This page opens by itself in a moment.",
    settings: "Settings", set_on: "On", set_off: "Off", set_features: "Features", set_more: "More",
    set_advanced: "Advanced view", set_advanced_d: "Shows Technology and Diagnostics under Settings.",
    set_sse: "Live connection", set_sse_d: "Readings arrive at once when the HAN supports it.",
    set_alarms: "Alarms", al_fuse: "Fuse warning", al_effect: "Peak power warning", al_warning: "warning", al_alarm: "alarm", al_of: "of",
    al_warns: "Warns at", al_fuse_d: "of the main fuse. Tap to change.", al_limit: "Limit", al_month: "highest of the month",
    al_own: "your own limit", al_proj: "now heading for",
    set_margin: "margin", set_tax: "tax", set_fees: "fees",
    set_configure: "Change settings", set_configure_d: "Price and tariffs, update interval, alarm limits, entity names",
    set_report: "Report a problem", set_report_d: "A finished mail to support",
    set_repairs: "Notices and repairs", set_repairs_d: "Things that need your attention",
    set_note: "Changing Advanced or Live connection reloads the integration for a moment. Refresh the page after changing Advanced.",
    opt_advanced: "Advanced: Technology and Diagnostics under Settings", opt_luxury: "Luxury cards (needs button-card from the Marketplace)",
    opt_entry_id: "Meter",
    when: "When", suggestion: "Suggestion", phases_tbl: "Phases",
    n_conf_online: "Cloud", n_conf_v: "Firmware", n_ip_address: "IP address", n_conf_wifi_ssid: "Wi-Fi network", set_adv_section: "Advanced", set_tech: "Technology", set_tech_d: "The live connection and the HAN's own page", set_diag: "Diagnostics", set_diag_d: "Problems, connection, phases and the device",
    n_serial_number: "Serial number", n_mac_address: "MAC", n_conf_fuse: "Main fuse", n_conf_channel: "Update channel",
    n_conf_timezone: "Time zone", n_ts: "Last reading",
    meter_down: "Meter not answering", stream_down: "Live connection down", 
    
    q_title: "What was it?", 
    u_title: "How it is used", u_runs: "Runs about {0} times a day", u_runs_rare: "Has run {0} times in two weeks", u_len: "for about {0} each time", u_every: "about every {0}", u_power: "draws about {0}", u_phase1: "on one phase", u_phaseN: "on {0} phases", u_instant: "starts at full power at once", u_ramps: "ramps up slowly", u_resistive: "pure heat (no motor)", u_motor: "has a motor or compressor", u_part_night: "mostly at night", u_part_morning: "mostly in the morning", u_part_day: "mostly in the daytime", u_part_evening: "mostly in the evening", u_last: "Latest starts", u_none: "Not enough runs yet to describe how it is used.", u_min: "min", u_h: "h", u_use: "Consumption",
    setup_hint: "Get started: three questions about your home", d_tap: "Tap an appliance for its consumption and cost.", d_now: "Now", d_today: "Today", d_week: "7 days", d_month: "This month", d_measured: "Measured by the device itself", d_derived: "Seen in its own temperature", d_named: "Named by you", d_guess: "A guess: confirm it if it is right", 
    flow_base: "Always on", period_title: "Last 7 days and this month", p_week: "7 days", p_month: "Month", p_none: "Collected from today on. Come back tomorrow.", per_total: "Total", fix_new: "New name", fix_rename: "Rename", fix_confirm: "It is right", fix_remove: "Remove", fix_wrong: "Wrong or unknown", fix_wrong_q: "Is the guess wrong, or do you not know what this is? These events are asked about again, and this guess is not made for this kind of consumption any more.", fix_remove_q: "Remove this appliance? Its events are asked about again.", misplaced: "The meter never reacts to {0} devices. Are they in the right rooms? (Configure → House and rooms)",
    q_started: "something started that drew", q_for: "for", q_times: "This has happened {0} times lately. Name it once and all of them are named.", q_tap: "Tap what it was:", q_other: "Something else? Write its name", q_save: "Save name", q_later: "Ask me later", q_never: "Never ask about this", q_done: "All caught up. New events show up here when something unknown starts.", q_phase1: "one phase", q_phaseN: "{0} phases",
    cost_tab: "Cost", cost_total: "TOTAL COST", cost_period: "Period", cost_charts: "Consumption and price", cost_charts_short: "Consumption", cost_history: "History", cost_energy: "Energy cost", cost_fees: "Fixed fees", no_answer: "not answering", cost_collecting: "collecting history", cost_since: "Counting from {0}", cost_missing: "Some hours are missing", from_date: "from {0}", avg_power_day: "Average power per day", avg_power_week: "Average power per week", avg_price_day: "Average price per day", avg_price_week: "Average price per week", cost_per_day: "Cost per day", cost_per_week: "Cost per week (the date is the first day of the week)", cost_per_month: "Cost per month", price_power_t: "Power and price", power_per_phase: "Power per phase", cp_today: "Today", cp_24h: "24 h", cp_7d: "7 days", cp_month: "Month", cp_year: "Year", cpt_today: "TODAY", cpt_24h: "LAST 24 H", cpt_7d: "LAST 7 DAYS", cpt_month: "THIS MONTH", cpt_year: "THIS YEAR", disclaimer: "Cozify supports this integration on a best-effort basis. It is a contribution to the ecosystem by Cozify and open to the community for further development.", today_flow: "Where the electricity went today", flow_title: "Where it went", flow_week: "7 days", flow_month: "Month", flow_unknown: "Not identified", flow_known: "identified", flow_none: "No consumption measured yet today", flow_total: "Today",
    
    q_waiting: "{0} more waiting", q_today: "Today", q_yesterday: "Yesterday", q_min: "min", 
    running_w: "Running", off_w: "Off", today_w: "today", needs_attention: "Needs attention", all_ok: "Everything works",
    cloud_offline: "Not connected to the Cozify cloud", voltage_out: "{0}: voltage {1} V", near_fuse: "{0}: {1} A of the {2} A fuse",
    stream_err: "Live stream: {0}", meter_err: "The meter does not answer", followed_more: "{0} more devices followed, not yet used",
    phases_w: "Phases", fuse_w: "fuse", kw_axis: "kW", price_axis: "c/kWh",
    
    cheap_chip: "Cheap electricity now", price_panel: "Price breakdown", p_energy: "Energy", p_spot: "Spot", p_margin: "Margin",
    p_transfer: "Transfer", p_tax: "Tax", p_total: "Total now", cost_today: "Cost today", cost_month: "Cost this month",
    fees_incl: "of which fixed fees", cheapest: "Cheapest {0} hours start at", 
    t_flat: "Flat", t_day: "Day", t_night: "Night", t_winter_day: "Winter day", t_other_time: "Other time",
    price_setup: "Add transfer, tax and margin under Settings → Devices & services → Cozify → Configure → Price and tariffs to see the real price and cost.",
    strategy_desc: "Power, price, cost and phases of a Cozify HAN, and the appliances it recognises. Switch on Advanced for technology and diagnostics.",
  },
  sv: {
    overview: "Översikt", appliances: "Apparater", tech: "Teknik", diagnostics: "Diagnostik",
    power_now: "Effekt", price_now: "Elpris", phase_max: "Fas max", phase_high: "Högst: fas {0}", tariff_line: "Överföring: {0}",
    phases: "Fasström", ph_n: "Fas", phase: "Fas", price_power: "Pris och effekt i dag",
    per_day: "Förbrukning per dygn", power_24h: "Effekt, 24 h",
    running: "Igenkända apparater", none_named: "Inga apparater döpta ännu. Döp en händelse nedan så får den ett eget kort här.",
    name_events: "Döp händelser", pick: "Händelse att döpa", name: "Namn", category: "Kategori",
    do_name: "Döp", do_ignore: "Ignorera", unknown: "Okända händelser",
    unknown_help: "Välj en händelse, skriv vad det var och tryck Döp. Ge samma namn till samma apparat, även om effekten skiljer sig.",
    no_unknown: "Inga okända händelser just nu.",
    learning_off: "Appinlärningen är avstängd",
    learning_off_text: "Slå på den för att se vilka apparater som är igång: **Inställningar → Enheter och tjänster → Cozify HAN → Konfigurera → Appinlärning**. Allt stannar i ditt Home Assistant.",
    integration: "Integration", webui: "HAN:ens egen sida", learn_history: "Lär från historik",
    learn_confirm: "Gå igenom de senaste 7 dygnens historik efter apparater? Det tar några minuter och skickar inga notiser.",
    learning_running: "Lär sig…", days: "dygn",
    live: "Liveanslutning", sse_off: "Livströmmen är avstängd i integrationens inställningar.",
    source: "Datakälla", sse: "Liveanslutning", polling: "Reservanslutning", stream_status: "Anslutning",
    messages: "Mottagna värden sedan start", reconnects: "Återanslutningar", last_message: "Senaste värde", last_error: "Senaste fel",
    st_connected: "Ansluten", st_unsupported: "saknas i firmware", st_error: "fel, försöker igen", st_starting: "startar", st_stopped: "stoppad",
    sse_or_polling: "Live- eller reservanslutning, 24 h",
    learning: "Inlärning", unknown_cycles: "Okända cykler", auto: "Igenkända automatiskt", labelled: "Döpta av dig",
    masked: "Maskade (elbil m.m.)", ignored: "Ignorerade", followed: "Följda enheter", power_w: "effekt",
    temperature: "temperatur", switches: "brytare/klimat", subtracted: "Avdragen effekt nu",
    named: "Namngivna apparater", model: "Tränad modell", loaded: "laddad", none: "ingen",
    history_running: "Historikinlärning pågår", day_of: "dygn {0} av {1}", cycles_so_far: "cykler hittills", started: "startade",
    history_last: "Senaste historikinlärning", cycles: "cykler", unknown_l: "okända", known_l: "redan kända",
    metered: "Mätande enheter", device: "Enhet", now: "Nu", status: "Status", subtracting: "dras av",
    learning_n: "lär sig", mirror: "mätaren själv", no_metered: "Inga effektmätta enheter hittade.",
    hints: "Ledtrådar", phase_short: "fas",
    
    
    
    connection: "Anslutning", voltage: "Spänning", energy: "Energi",
    import_total: "Import totalt", export_total: "Export totalt", peak_import: "Högsta effekt idag", device_info: "Enhet",
    cloud_7d: "Molnanslutning, 7 dygn", max: "Max", fuse_n: "Säkring", peak: "Topp", peak_today: "Topp i dag",
    no_meter: "Ingen Cozify HAN hittades. Lägg till integrationen först.", starting: "Home Assistant startar. Sidan öppnas av sig själv om en stund.",
    settings: "Inställningar", set_on: "På", set_off: "Av", set_features: "Funktioner", set_more: "Mer",
    set_advanced: "Avancerad vy", set_advanced_d: "Visar Teknik och Diagnostik under Inställningar.",
    set_sse: "Liveanslutning", set_sse_d: "Värdena kommer direkt när HAN stöder det.",
    set_alarms: "Larm", al_fuse: "Säkringsvarning", al_effect: "Effekttoppsvarning", al_warning: "varning", al_alarm: "larm", al_of: "av",
    al_warns: "Varnar vid", al_fuse_d: "av huvudsäkringen. Tryck för att ändra.", al_limit: "Gräns", al_month: "månadens högsta",
    al_own: "din egen gräns", al_proj: "nu på väg mot",
    set_margin: "marginal", set_tax: "skatt", set_fees: "avgifter",
    set_configure: "Ändra inställningar", set_configure_d: "Pris och tariffer, uppdateringsintervall, larmgränser, entitetsnamn",
    set_report: "Rapportera ett fel", set_report_d: "Ett färdigt mejl till supporten",
    set_repairs: "Meddelanden och reparationer", set_repairs_d: "Sådant som behöver din uppmärksamhet",
    set_note: "När du ändrar Avancerad vy eller Liveanslutning laddas integrationen om en kort stund. Uppdatera sidan efter att du ändrat Avancerad vy.",
    opt_advanced: "Avancerat: Teknik och Diagnostik under Inställningar", opt_luxury: "Lyxkort (kräver button-card från Marketplace)",
    opt_entry_id: "Mätare",
    when: "När", suggestion: "Förslag", phases_tbl: "Faser",
    n_conf_online: "Moln", n_conf_v: "Programversion", n_ip_address: "IP-adress", n_conf_wifi_ssid: "Wi-Fi-nätverk", set_adv_section: "Avancerat", set_tech: "Teknik", set_tech_d: "Liveanslutningen och HAN:ens egen sida", set_diag: "Diagnostik", set_diag_d: "Problem, anslutning, faser och enheten",
    n_serial_number: "Serienummer", n_mac_address: "MAC", n_conf_fuse: "Huvudsäkring", n_conf_channel: "Uppdateringskanal",
    n_conf_timezone: "Tidszon", n_ts: "Senaste mätning",
    meter_down: "Mätaren svarar inte", stream_down: "Liveanslutningen nere", 
    
    q_title: "Vad var det?", 
    u_title: "Så används den", u_runs: "Går ungefär {0} gånger per dygn", u_runs_rare: "Har gått {0} gånger på två veckor", u_len: "i ungefär {0} åt gången", u_every: "ungefär var {0}", u_power: "drar ungefär {0}", u_phase1: "på en fas", u_phaseN: "på {0} faser", u_instant: "startar på full effekt direkt", u_ramps: "ökar långsamt", u_resistive: "ren värme (ingen motor)", u_motor: "har motor eller kompressor", u_part_night: "mest på natten", u_part_morning: "mest på morgonen", u_part_day: "mest på dagen", u_part_evening: "mest på kvällen", u_last: "Senaste starter", u_none: "För få körningar ännu för att beskriva hur den används.", u_min: "min", u_h: "h", u_use: "Förbrukning",
    setup_hint: "Kom igång: tre frågor om ditt hem", d_tap: "Tryck på en apparat för att se förbrukning och kostnad.", d_now: "Nu", d_today: "I dag", d_week: "7 dagar", d_month: "Den här månaden", d_measured: "Mäts av enheten själv", d_derived: "Syns i sin egen temperatur", d_named: "Namngiven av dig", d_guess: "En gissning: bekräfta om den stämmer", 
    flow_base: "Alltid på", period_title: "Senaste 7 dagarna och den här månaden", p_week: "7 dagar", p_month: "Månad", p_none: "Samlas in från och med i dag. Titta igen i morgon.", per_total: "Totalt", fix_new: "Nytt namn", fix_rename: "Byt namn", fix_confirm: "Den stämmer", fix_remove: "Ta bort", fix_wrong: "Fel eller okänd", fix_wrong_q: "Är gissningen fel, eller vet du inte vad det här är? Händelserna frågas om igen, och den här gissningen görs inte längre för den här sortens förbrukning.", fix_remove_q: "Ta bort den här apparaten? Dess händelser frågas om igen.", misplaced: "Mätaren reagerar aldrig på {0} enheter. Ligger de i rätt rum? (Konfigurera → Hus och rum)",
    q_started: "startade något som drog", q_for: "i", q_times: "Det här har hänt {0} gånger på sistone. Döp det en gång, så får alla namnet.", q_tap: "Tryck på vad det var:", q_other: "Något annat? Skriv namnet", q_save: "Spara namn", q_later: "Fråga senare", q_never: "Fråga aldrig om detta", q_done: "Allt är besvarat. Nya händelser visas här när något okänt startar.", q_phase1: "en fas", q_phaseN: "{0} faser",
    cost_tab: "Kostnad", cost_total: "TOTAL KOSTNAD", cost_period: "Period", cost_charts: "Förbrukning och pris", cost_charts_short: "Förbrukning", cost_history: "Historik", cost_energy: "Energikostnad", cost_fees: "Fasta avgifter", no_answer: "svarar inte", cost_collecting: "samlar historik", cost_since: "Räknar från {0}", cost_missing: "Några timmar saknas", from_date: "från {0}", avg_power_day: "Medeleffekt per dygn", avg_power_week: "Medeleffekt per vecka", avg_price_day: "Medelpris per dygn", avg_price_week: "Medelpris per vecka", cost_per_day: "Kostnad per dygn", cost_per_week: "Kostnad per vecka (datumet är veckans första dag)", cost_per_month: "Kostnad per månad", price_power_t: "Effekt och elpris", power_per_phase: "Effekt per fas", cp_today: "Idag", cp_24h: "24 h", cp_7d: "7 dagar", cp_month: "Månad", cp_year: "År", cpt_today: "IDAG", cpt_24h: "SENASTE 24 H", cpt_7d: "SENASTE 7 DYGN", cpt_month: "DENNA MÅNAD", cpt_year: "DETTA ÅR", disclaimer: "Cozify stöder den här integrationen i mån av möjlighet. Den är ett bidrag till ekosystemet från Cozify och är öppen för gemenskapen att utveckla vidare.", today_flow: "Vart elen gick i dag", flow_title: "Vart elen gick", flow_week: "7 dagar", flow_month: "Månad", flow_unknown: "Inte identifierat", flow_known: "identifierat", flow_none: "Ingen förbrukning uppmätt ännu i dag", flow_total: "I dag",
    
    q_waiting: "{0} till väntar", q_today: "Idag", q_yesterday: "Igår", q_min: "min", 
    running_w: "Igång", off_w: "Av", today_w: "i dag", needs_attention: "Behöver åtgärd", all_ok: "Allt fungerar",
    cloud_offline: "Inte ansluten till Cozifys moln", voltage_out: "{0}: spänning {1} V", near_fuse: "{0}: {1} A av säkringens {2} A",
    stream_err: "Liveström: {0}", meter_err: "Mätaren svarar inte", followed_more: "{0} enheter till följs, används inte än",
    phases_w: "Faser", fuse_w: "säkring", kw_axis: "kW", price_axis: "c/kWh",
    
    cheap_chip: "Billig el nu", price_panel: "Prisets delar", p_energy: "Energi", p_spot: "Spot", p_margin: "Marginal",
    p_transfer: "Överföring", p_tax: "Skatt", p_total: "Totalt nu", cost_today: "Kostnad i dag", cost_month: "Kostnad denna månad",
    fees_incl: "varav fasta avgifter", cheapest: "Billigaste {0} timmarna börjar", 
    t_flat: "Allmän", t_day: "Dag", t_night: "Natt", t_winter_day: "Vinterdag", t_other_time: "Övrig tid",
    price_setup: "Lägg till överföring, skatt och marginal under Inställningar → Enheter och tjänster → Cozify → Konfigurera → Pris och tariffer för att se verkligt pris och kostnad.",
    strategy_desc: "Effekt, pris, kostnad och faser för en Cozify HAN samt apparaterna den känner igen. Slå på Avancerat för teknik och diagnostik.",
  },
  fi: {
    overview: "Yleiskatsaus", appliances: "Laitteet", tech: "Tekniikka", diagnostics: "Diagnostiikka",
    power_now: "Teho", price_now: "Hinta", phase_max: "Vaiheet", phase_high: "Korkein: vaihe {0}", tariff_line: "Siirto: {0}",
    phases: "Vaihevirrat", ph_n: "Vaihe", phase: "Vaihe", price_power: "Hinta ja teho tänään",
    per_day: "Kulutus päivittäin", power_24h: "Teho, 24 h",
    running: "Tunnistetut laitteet", none_named: "Laitteita ei ole vielä nimetty. Nimeä tapahtuma alla, niin se saa oman korttinsa tähän.",
    name_events: "Nimeä tapahtumia", pick: "Nimettävä tapahtuma", name: "Nimi", category: "Luokka",
    do_name: "Nimeä", do_ignore: "Ohita", unknown: "Tuntemattomat tapahtumat",
    unknown_help: "Valitse tapahtuma, kirjoita mikä se oli ja paina Nimeä. Anna samalle laitteelle sama nimi, vaikka teho vaihtelisi.",
    no_unknown: "Ei tuntemattomia tapahtumia juuri nyt.",
    learning_off: "Laitteiden tunnistus on pois päältä",
    learning_off_text: "Ota se käyttöön nähdäksesi mitkä laitteet ovat päällä: **Asetukset → Laitteet ja palvelut → Cozify HAN → Määritä → Laitteiden tunnistus**. Kaikki pysyy omassa Home Assistantissasi.",
    integration: "Integraatio", webui: "HANin oma sivu", learn_history: "Opi historiasta",
    learn_confirm: "Käydäänkö viimeisen 7 vuorokauden historia läpi laitteiden varalta? Se kestää muutaman minuutin eikä lähetä ilmoituksia.",
    learning_running: "Oppii…", days: "vrk",
    live: "Reaaliaikainen yhteys", sse_off: "Livevirta on pois päältä integraation asetuksissa.",
    source: "Tietolähde", sse: "Reaaliaikainen yhteys", polling: "Varayhteys", stream_status: "Yhteys",
    messages: "Vastaanotettuja lukemia käynnistyksestä", reconnects: "Uudelleenyhdistykset", last_message: "Viimeisin lukema", last_error: "Viimeisin virhe",
    st_connected: "Yhdistetty", st_unsupported: "ei laiteohjelmistossa", st_error: "virhe, yritetään uudelleen", st_starting: "käynnistyy", st_stopped: "pysäytetty",
    sse_or_polling: "Reaaliaikainen vai varayhteys, 24 h",
    learning: "Oppiminen", unknown_cycles: "Tuntemattomat jaksot", auto: "Tunnistettu automaattisesti", labelled: "Sinun nimeämäsi",
    masked: "Maskattu (sähköauto ym.)", ignored: "Ohitettu", followed: "Seuratut laitteet", power_w: "teho",
    temperature: "lämpötila", switches: "kytkimet/ilmasto", subtracted: "Vähennetty teho nyt",
    named: "Nimetyt laitteet", model: "Koulutettu malli", loaded: "ladattu", none: "ei",
    history_running: "Historiasta oppiminen käynnissä", day_of: "vrk {0}/{1}", cycles_so_far: "jaksoa tähän mennessä", started: "alkoi",
    history_last: "Viimeisin historiasta oppiminen", cycles: "jaksoa", unknown_l: "tuntematonta", known_l: "jo tunnettua",
    metered: "Mittaavat laitteet", device: "Laite", now: "Nyt", status: "Tila", subtracting: "vähennetään",
    learning_n: "oppii", mirror: "mittari itse", no_metered: "Tehoa mittaavia laitteita ei löytynyt.",
    hints: "Vihjeet", phase_short: "vaihe",
    
    
    
    connection: "Yhteys", voltage: "Jännite", energy: "Energia",
    import_total: "Ostettu yhteensä", export_total: "Myyty yhteensä", peak_import: "Suurin teho tänään", device_info: "Laite",
    cloud_7d: "Pilviyhteys, 7 vrk", max: "Maks.", fuse_n: "Sulake", peak: "Huippu", peak_today: "Huippu tänään",
    no_meter: "Cozify HAN -integraatiota ei löytynyt. Lisää integraatio ensin.", starting: "Home Assistant käynnistyy. Sivu avautuu itsestään hetken kuluttua.",
    settings: "Asetukset", set_on: "Päällä", set_off: "Pois", set_features: "Toiminnot", set_more: "Lisää",
    set_advanced: "Laaja näkymä", set_advanced_d: "Näyttää Tekniikan ja Diagnostiikan Asetuksissa.",
    set_sse: "Reaaliaikainen yhteys", set_sse_d: "Lukemat tulevat heti, kun HAN tukee sitä.",
    set_alarms: "Hälytykset", al_fuse: "Sulakevaroitus", al_effect: "Huipputehon varoitus", al_warning: "varoitus", al_alarm: "hälytys", al_of: "/",
    al_warns: "Varoittaa", al_fuse_d: "pääsulakkeesta. Napauta muuttaaksesi.", al_limit: "Raja", al_month: "kuukauden suurin",
    al_own: "oma rajasi", al_proj: "nyt matkalla kohti",
    set_margin: "marginaali", set_tax: "vero", set_fees: "maksut",
    set_configure: "Muuta asetuksia", set_configure_d: "Hinta ja tariffit, päivitysväli, hälytysrajat, entiteettien nimet",
    set_report: "Ilmoita viasta", set_report_d: "Valmis viesti tukeen",
    set_repairs: "Ilmoitukset ja korjaukset", set_repairs_d: "Asiat, jotka tarvitsevat huomiotasi",
    set_note: "Kun muutat Laaja näkymä- tai Reaaliaikainen yhteys -asetusta, integraatio latautuu hetkeksi uudelleen. Päivitä sivu, kun olet muuttanut Laaja näkymä -asetusta.",
    opt_advanced: "Edistynyt: Tekniikka ja Diagnostiikka Asetuksissa", opt_luxury: "Ylelliset kortit (vaatii button-cardin Marketplacesta)",
    opt_entry_id: "Mittari",
    when: "Milloin", suggestion: "Ehdotus", phases_tbl: "Vaiheet",
    n_conf_online: "Pilvi", n_conf_v: "Laiteohjelmisto", n_ip_address: "IP-osoite", n_conf_wifi_ssid: "Wi-Fi-verkko", set_adv_section: "Edistyneet", set_tech: "Tekniikka", set_tech_d: "Reaaliaikainen yhteys ja HANin oma sivu", set_diag: "Diagnostiikka", set_diag_d: "Ongelmat, yhteys, vaiheet ja laite",
    n_serial_number: "Sarjanumero", n_mac_address: "MAC", n_conf_fuse: "Pääsulake", n_conf_channel: "Päivityskanava",
    n_conf_timezone: "Aikavyöhyke", n_ts: "Viimeisin lukema",
    meter_down: "Mittari ei vastaa", stream_down: "Reaaliaikainen yhteys katkennut", 
    
    q_title: "Mikä se oli?", 
    u_title: "Näin sitä käytetään", u_runs: "Käy noin {0} kertaa vuorokaudessa", u_runs_rare: "On käynyt {0} kertaa kahdessa viikossa", u_len: "noin {0} kerrallaan", u_every: "noin {0} välein", u_power: "ottaa noin {0}", u_phase1: "yhdellä vaiheella", u_phaseN: "{0} vaiheella", u_instant: "käynnistyy heti täydellä teholla", u_ramps: "teho nousee hitaasti", u_resistive: "pelkkää lämpöä (ei moottoria)", u_motor: "siinä on moottori tai kompressori", u_part_night: "enimmäkseen yöllä", u_part_morning: "enimmäkseen aamulla", u_part_day: "enimmäkseen päivällä", u_part_evening: "enimmäkseen illalla", u_last: "Viimeisimmät käynnistykset", u_none: "Käyttökertoja on vielä liian vähän käytön kuvaamiseen.", u_min: "min", u_h: "h", u_use: "Kulutus",
    setup_hint: "Aloita: kolme kysymystä kodistasi", d_tap: "Napauta laitetta nähdäksesi kulutuksen ja kustannuksen.", d_now: "Nyt", d_today: "Tänään", d_week: "7 päivää", d_month: "Tämä kuukausi", d_measured: "Laite mittaa itse", d_derived: "Näkyy omassa lämpötilassaan", d_named: "Sinun nimeämäsi", d_guess: "Arvaus: vahvista, jos se on oikein", 
    flow_base: "Aina päällä", period_title: "Viimeiset 7 päivää ja tämä kuukausi", p_week: "7 päivää", p_month: "Kuukausi", p_none: "Kerätään tästä päivästä alkaen. Katso huomenna uudelleen.", per_total: "Yhteensä", fix_new: "Uusi nimi", fix_rename: "Nimeä uudelleen", fix_confirm: "Se on oikein", fix_remove: "Poista", fix_wrong: "Väärä tai tuntematon", fix_wrong_q: "Onko arvaus väärä, tai etkö tiedä mikä tämä on? Tapahtumista kysytään uudelleen, eikä tätä arvausta enää tehdä tällaiselle kulutukselle.", fix_remove_q: "Poistetaanko tämä laite? Sen tapahtumista kysytään uudelleen.", misplaced: "Mittari ei koskaan reagoi {0} laitteeseen. Ovatko ne oikeissa huoneissa? (Määritä → Talo ja huoneet)",
    q_started: "käynnistyi jotain, joka otti", q_for: "", q_times: "Tämä on tapahtunut {0} kertaa viime aikoina. Nimeä kerran, niin kaikki saavat nimen.", q_tap: "Napauta, mikä se oli:", q_other: "Jokin muu? Kirjoita nimi", q_save: "Tallenna nimi", q_later: "Kysy myöhemmin", q_never: "Älä kysy tästä enää", q_done: "Kaikkeen on vastattu. Uudet tapahtumat näkyvät tässä, kun jotain tuntematonta käynnistyy.", q_phase1: "yksi vaihe", q_phaseN: "{0} vaihetta",
    cost_tab: "Kustannus", cost_total: "KOKONAISKUSTANNUS", cost_period: "Jakso", cost_charts: "Kulutus ja hinta", cost_charts_short: "Kulutus", cost_history: "Historia", cost_energy: "Energiakustannus", cost_fees: "Kiinteät maksut", no_answer: "ei vastaa", cost_collecting: "kerätään historiaa", cost_since: "Laskettu {0} alkaen", cost_missing: "Joitakin tunteja puuttuu", from_date: "alkaen {0}", avg_power_day: "Keskiteho päivässä", avg_power_week: "Keskiteho viikossa", avg_price_day: "Keskihinta päivässä", avg_price_week: "Keskihinta viikossa", cost_per_day: "Kustannus päivässä", cost_per_week: "Kustannus viikossa (päivämäärä on viikon ensimmäinen päivä)", cost_per_month: "Kustannus kuukaudessa", price_power_t: "Teho ja sähkön hinta", power_per_phase: "Teho vaiheittain", cp_today: "Tänään", cp_24h: "24 h", cp_7d: "7 päivää", cp_month: "Kuukausi", cp_year: "Vuosi", cpt_today: "TÄNÄÄN", cpt_24h: "VIIMEISET 24 H", cpt_7d: "VIIMEISET 7 PÄIVÄÄ", cpt_month: "TÄMÄ KUUKAUSI", cpt_year: "TÄMÄ VUOSI", disclaimer: "Cozify tukee tätä integraatiota mahdollisuuksien mukaan. Se on Cozifyn panos ekosysteemiin ja avoin yhteisön jatkokehitykselle.", today_flow: "Mihin sähkö meni tänään", flow_title: "Mihin sähkö meni", flow_week: "7 päivää", flow_month: "Kuukausi", flow_unknown: "Tunnistamaton", flow_known: "tunnistettu", flow_none: "Kulutusta ei ole vielä mitattu tänään", flow_total: "Tänään",
    
    q_waiting: "{0} odottaa vielä", q_today: "Tänään", q_yesterday: "Eilen", q_min: "min", 
    running_w: "Päällä", off_w: "Pois", today_w: "tänään", needs_attention: "Vaatii huomiota", all_ok: "Kaikki toimii",
    cloud_offline: "Ei yhteyttä Cozifyn pilveen", voltage_out: "{0}: jännite {1} V", near_fuse: "{0}: {1} A / sulake {2} A",
    stream_err: "Livevirta: {0}", meter_err: "Mittari ei vastaa", followed_more: "{0} muuta laitetta seurataan, ei vielä käytössä",
    phases_w: "Vaiheet", fuse_w: "sulake", kw_axis: "kW", price_axis: "c/kWh",
    
    cheap_chip: "Halpaa sähköä nyt", price_panel: "Hinnan osat", p_energy: "Energia", p_spot: "Pörssi", p_margin: "Marginaali",
    p_transfer: "Siirto", p_tax: "Vero", p_total: "Yhteensä nyt", cost_today: "Kustannus tänään", cost_month: "Kustannus tässä kuussa",
    fees_incl: "josta kiinteät maksut", cheapest: "Halvimmat {0} tuntia alkavat", 
    t_flat: "Yleis", t_day: "Päivä", t_night: "Yö", t_winter_day: "Talvipäivä", t_other_time: "Muu aika",
    price_setup: "Lisää siirto, vero ja marginaali kohdassa Asetukset → Laitteet ja palvelut → Cozify → Määritä → Hinta ja tariffit, niin näet todellisen hinnan ja kustannuksen.",
    strategy_desc: "Cozify HANin teho, hinta, kustannus ja vaiheet sekä tunnistetut laitteet. Valitse Edistynyt nähdäksesi tekniikan ja diagnostiikan.",
  },
};

// Everything follows the language of Home Assistant (English when it is not offered); the dashboard has no
// language setting of its own, and one stored by an earlier version is ignored.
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

// --- luxury building blocks (custom:button-card, styles inline) ----------------
// zones: [[upper limit, "r,g,b"], ...]; the last one is used above every limit
const zoneJs = (zones, valueJs) =>
  `const z=${JSON.stringify(zones)}; const v=(${valueJs}); let c=z[z.length-1][1]; ` +
  `for (const [lim, rgb] of z) { if (v < lim) { c = rgb; break; } } `;

function luxStat({ entity, name, icon, valueJs, textJs, subJs, zones, update }) {
  const z = zoneJs(zones, valueJs);
  return {
    type: "custom:button-card", entity, name, icon, show_state: false,
    triggers_update: update || [entity],
    tap_action: { action: "more-info" },
    custom_fields: {
      val: `[[[ return ${textJs}; ]]]`,
      sub: subJs ? `[[[ return ${subJs}; ]]]` : "",
    },
    styles: {
      card: [
        { padding: "12px 14px" }, { "border-radius": RADIUS }, { height: "118px" },
        { background: OFF_BG }, { border: FLAT_EDGE },
      ],
      grid: [{ "grid-template-areas": "\"i n\" \"val val\" \"sub sub\"" }, { "grid-template-columns": "26px 1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "column-gap": "6px" }, { "justify-items": "start" }, { "align-items": "center" }, { "text-align": "left" }],
      img_cell: [{ "justify-self": "start" }, { width: "22px" }, { height: "22px" }, { margin: "0" }],
      icon: [{ width: "22px" }, { color: `[[[ ${z} return 'rgb(' + c + ')'; ]]]` }],
      name: [{ "justify-self": "start" }, { "font-size": "13px" }, { "font-weight": "600" },
        { "white-space": "nowrap" }, { overflow: "hidden" }, { "text-overflow": "ellipsis" }],
      custom_fields: {
        val: [{ "justify-self": "start" }, { "font-size": "24px" }, { "white-space": "nowrap" }, { "font-weight": "300" }, { "line-height": "1.1" },
          { color: `[[[ ${z} return 'rgb(' + c + ')'; ]]]` }],
        sub: [{ "justify-self": "start" }, { "font-size": "11px" }, { color: "var(--secondary-text-color)" },
          { "white-space": "nowrap" }],
      },
    },
  };
}

// A glass button; desc (a text, or a [[[ ]]] template) is a small description under the title (settings cards).
function luxButton({ name, icon, rgb, tap_action, entity, nameJs, busyJs, desc }) {
  const busy = busyJs ? `(${busyJs})` : "false";
  const card = {
    type: "custom:button-card", name: nameJs ? `[[[ return ${nameJs}; ]]]` : name,
    icon: busyJs ? `[[[ return ${busy} ? 'mdi:loading' : '${icon}'; ]]]` : icon,
    show_state: false, tap_action, hold_action: entity ? { action: "more-info" } : { action: "none" },
    styles: {
      card: [{ padding: "10px 14px" }, { "border-radius": RADIUS }, { height: "100%" },
        { background: OFF_BG }, { border: FLAT_EDGE },
        { animation: busyJs ? `[[[ return ${busy} ? 'chpuls 1.6s ease-in-out infinite' : 'none'; ]]]` : "none" }],
      grid: [{ "grid-template-areas": desc ? "\"i n\" \"i d\"" : "\"i n\"" }, { "grid-template-columns": "28px 1fr" }, { "column-gap": "8px" }],
      icon: [{ width: "22px" }, { color: `rgb(${rgb})` },
        { animation: busyJs ? `[[[ return ${busy} ? 'rotating 1.2s linear infinite' : 'none'; ]]]` : "none" }],
      name: [{ "justify-self": "start" }, { "font-size": "14px" }, { "font-weight": "600" },
        { "white-space": "normal" }, { "text-align": "left" }, { "line-height": "1.2" }],
    },
    extra_styles: `@keyframes chpuls { 0%,100% { opacity: 1; } 50% { opacity: 0.55; } }`,
  };
  if (desc) {
    card.custom_fields = { d: desc };
    card.styles.custom_fields = { d: [{ "justify-self": "start" }, { "font-size": "11px" }, { opacity: "0.65" }, { "text-align": "left" },
      { "white-space": "normal" }, { "line-height": "1.25" }, { "margin-top": "2px" }] };
  }
  if (entity) card.entity = entity;
  return card;
}

// --- shared with the Cozify Hub dashboard: chips, compact tiles and glass panels ----------
// Flat look tokens (docs/UI_STANDARD.md): a plain dark tile, a thin neutral edge, 18 px corners; the colour of a
// function is only an accent on the icon, the value and (for a state) the edge. No glow, no gradient fill.
const NEUTRAL = "176,190,197";
const OFF_BG = "var(--ha-card-background, var(--card-background-color))";
const FLAT_EDGE = "1px solid rgba(255,255,255,0.12)";
const RADIUS = "18px";
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sized = (card, columns) => ({ ...card, grid_options: { columns, rows: "auto" } });

// A compact flat tile: three per row on a phone (12-column section grid, 4 each).
function luxTile({ entity, name, rgbJs, onJs, stJs, tap, update }) {
  const on = `(entity && (${onJs}))`;
  return sized({
    type: "custom:button-card", entity, name, show_state: false, triggers_update: update || [entity],
    tap_action: tap || { action: "more-info" }, hold_action: { action: "more-info" },
    custom_fields: { st: `[[[ if (!entity) return '–'; return ${stJs}; ]]]` },
    styles: {
      card: [{ padding: "10px 10px 9px" }, { "border-radius": "18px" }, { height: "100%" }, { "min-height": "84px" },
        { transition: "all 0.35s ease" },
        { background: OFF_BG },
        { border: `[[[ if (!${on}) return '${FLAT_EDGE}'; return '1px solid rgba(' + (${rgbJs}) + ',0.7)'; ]]]` }],
      grid: [{ "grid-template-areas": "\"i\" \"n\" \"st\"" }, { "grid-template-columns": "1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "row-gap": "4px" }],
      img_cell: [{ "justify-self": "start" }, { width: "24px" }, { height: "24px" }],
      icon: [{ width: "22px" },
        { color: `[[[ return ${on} ? 'rgb(' + (${rgbJs}) + ')' : 'var(--secondary-text-color)'; ]]]` }],
      name: [{ "justify-self": "start" }, { "align-self": "start" }, { "text-align": "left" }, { "font-size": "12px" },
        { "font-weight": "600" }, { "line-height": "1.25" }, { "white-space": "normal" }, { overflow: "hidden" },
        { display: "-webkit-box" }, { "-webkit-line-clamp": "2" }, { "-webkit-box-orient": "vertical" }, { "max-width": "100%" }],
      custom_fields: {
        st: [{ "justify-self": "start" }, { "font-size": "15px" }, { "font-weight": "500" }, { "line-height": "1.2" },
          { "white-space": "nowrap" }, { overflow: "hidden" }, { "text-overflow": "ellipsis" }, { "max-width": "100%" }, { "text-align": "left" },
          { color: `[[[ return ${on} ? 'rgb(' + (${rgbJs}) + ')' : 'var(--primary-text-color)'; ]]]` }],
      },
    },
    extra_styles: "ha-card:active { transform: scale(0.97); }",
  }, 4);
}

const CHIP = (rgb) => `display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:12px;` +
  `font-size:12px;font-weight:600;white-space:nowrap;background:rgba(255,255,255,0.04);` +
  `border:1px solid rgba(255,255,255,0.10);color:var(--primary-text-color)`;
const chipHtml = (rgb, icon, textJs) => `'<span style="${CHIP(rgb)}"><ha-icon icon="${icon}" style="--mdc-icon-size:16px;color:rgb(${rgb})"></ha-icon>' + ${textJs} + '</span>'`;

// A row of chips that disappears when there is nothing to show.
function chipCard({ update, htmlJs, tap, visibility }) {
  return {
    ...(visibility ? { visibility } : {}),
    type: "custom:button-card", entity: update[0], triggers_update: update, show_name: false, show_icon: false,
    show_state: false, tap_action: tap || { action: "none" }, hold_action: { action: "none" },
    custom_fields: { chips: `[[[ ${htmlJs} ]]]` },
    styles: {
      card: [{ background: "none" }, { border: "none" }, { "box-shadow": "none" }, { padding: "0" }, { overflow: "visible" },
        { display: `[[[ const __f = () => { ${htmlJs} }; return __f() ? 'block' : 'none'; ]]]` }],
      grid: [{ "grid-template-areas": "\"chips\"" }],
      custom_fields: { chips: [{ "justify-self": "start" }] },
    },
    grid_options: { columns: "full", rows: "auto" },
  };
}

// A flat panel whose edge follows a colour; the body is HTML built in a template.
function luxPanel({ entity, update, htmlJs, rgbJs }) {
  return {
    type: "custom:button-card", entity, triggers_update: update, show_name: false, show_icon: false, show_state: false,
    tap_action: { action: "none" }, hold_action: { action: "none" },
    custom_fields: { body: `[[[ ${PANEL_JS} const __h = (() => { ${htmlJs} })(); return __h ? '<div class="cz">' + __h + '</div>' : __h; ]]]` },
    // the last row of a list has no divider under it (no empty line at the bottom of the card)
    extra_styles: ".cz > div:last-child { border-bottom: none !important; margin-bottom: 0 !important; }",
    styles: {
      card: [{ padding: "14px 16px" }, { "border-radius": RADIUS },
        { background: OFF_BG },
        // a coloured frame only means a state: amber (warning) or red (high); everything else is the neutral grey
        { border: `[[[ ${PANEL_JS} const c = (${rgbJs}); return (c === AMBER || c === RED) ? '1px solid rgba(' + c + ',0.6)' : '${FLAT_EDGE}'; ]]]` }],
      grid: [{ "grid-template-areas": "\"body\"" }],
      custom_fields: { body: [{ "justify-self": "stretch" }, { "text-align": "left" }, { "font-size": "14px" }, { "line-height": "1.45" },
        { "white-space": "normal" }, { "overflow-wrap": "break-word" }, { "min-width": "0" }] },
    },
    grid_options: { columns: "full", rows: "auto" },
  };
}
// Escapes text for the HTML that button-card renders from a template: names and errors come from
// users and other integrations and must never become markup.
const ESC_JS = `((s) => String(s ?? '').replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';'))`;
// Helpers available inside the panels' templates
const PANEL_JS = `const escH = ${ESC_JS};
  const loc = (n) => ((window.__cozifyDevHanDevNames || {})[n] || n);
  const dot = (rgb) => '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;flex:none;' +
    'background:rgb(' + rgb + ');margin-top:6px"></span>';
  const line = (rgb, label, value) => '<div style="display:flex;gap:10px;align-items:flex-start;padding:4px 0;' +
    'border-bottom:1px solid rgba(255,255,255,0.06)">' + dot(rgb) +
    '<div style="flex:1;min-width:0;overflow-wrap:anywhere;color:var(--secondary-text-color)">' + label + '</div>' +
    '<div style="text-align:right;flex:none;max-width:60%;overflow-wrap:anywhere">' + value + '</div></div>';
  const muted = (t) => '<span style="color:var(--secondary-text-color);font-size:12px">' + t + '</span>';
  const st = (id) => (id && states[id] ? states[id].state : null);
  const at = (id, a) => (id && states[id] ? states[id].attributes[a] : undefined);
  const num = (v, d) => { const n = parseFloat(v); return Number.isNaN(n) ? null : n; };
  const shortDate = ${shortDate.toString()};
  const when = (iso) => (iso ? (shortDate(iso, ((typeof hass !== 'undefined' && hass && hass.locale) || {}).language || 'en', true) || '–') : '–');
  const GREEN = '102,187,106', RED = '239,83,80', AMBER = '255,179,0', GREY = '144,164,174', BLUE = '100,181,246';`;

// --- the Power and Price gauges and the Phases tile of the Overview ---------------------------------------------------
// The gauge itself is gauge_view.js, shared with the Energy dashboard.
const luxGauge = makeLuxGauge({ luxPanel, sized });
const HAN_ARC_PX = 84;      // the Power gauge has a line more than the Price gauge: both arcs are the size that fits it
const gaugeMaxKw = (hass, e, phases, fallback) => fuseKw(hass, e.conf_fuse, phases, fallback);
// The main fuse in A when the meter really reports one (a fuse below 10 A is no real main fuse: a HAN whose fuse size was never set
// says 1 A), else null: then nothing is drawn against a fuse.
function knownFuse(hass, e) {
  const st = e.conf_fuse && hass.states && hass.states[e.conf_fuse];
  const a = st ? parseFloat(st.state) : NaN;
  return Number.isFinite(a) && a >= 10 && a <= 630 ? a : null;
}

// The hero row of the Overview, as on the Energy dashboard's Now page: Power and Price gauges and a third tile of the same
// size and frame (here the highest phase current against the fuse, with the cost of today under the Power gauge).
function heroRow(m, e, l, hass, fuse) {
  const out = [];
  const N = fmtJs(l);
  const pr = e.price_total || e.price_current;
  const P = m.pricing || { low: 10, high: 20 };
  const lo = Number(P.low) || 10, hi = Number(P.high) > lo ? Number(P.high) : lo * 2;
  const phases = [e.i_0, e.i_1, e.i_2].filter(Boolean);
  if (e.pi_0) {
    // an unavailable or unknown meter is not 0: the value is NaN, the gauge goes grey and says so
    const kwJs = `((entity && entity.state != null && !Number.isNaN(parseFloat(entity.state)) ? parseFloat(entity.state) : NaN) / (String(entity.attributes.unit_of_measurement || '').toLowerCase() === 'kw' ? 1 : 1000))`;
    const money = `((v, u) => ${N}(v, 2) + ' ' + (${JSON.stringify(CURRENCY)}[u] || u || ''))`;
    out.push(luxGauge({ entity: e.pi_0, update: [e.pi_0, e.cost_today].filter(Boolean), valueJs: kwJs,
      max: gaugeMaxKw(hass, e, Math.max(phases.length, 1), 11), label: T(l, "power_now"), arcPx: HAN_ARC_PX,
      zones: [[0.5, "102,187,106"], [0.8, "255,179,0"], [1, "239,83,80"]],
      textJs: `((kw) => (Number.isNaN(kw) ? '–' : ${wattsJs(l)}(kw * 1000)))(${kwJs})`,
      subJs: `(() => { if (Number.isNaN(${kwJs})) return ${JSON.stringify(T(l, "no_answer"))}; ` + (e.cost_today
        ? `const s = states['${e.cost_today}']; const v = s ? parseFloat(s.state) : NaN; return Number.isNaN(v) ? '' : ${money}(v, s.attributes.unit_of_measurement) + ' ${T(l, "today_w")}'; })()`
        : "return ''; })()") }));
  }
  if (pr) {
    // cents per kWh; green below the low limit, blue up to the high one, red above (set in the HAN's price settings)
    const info = PRICE_JS(`states['${pr}']`), zJs = `((p) => (p ? p.z : NaN))(${info})`, top = hi * 1.5;
    out.push(luxGauge({ entity: pr, update: [pr], valueJs: zJs, max: top, label: T(l, "price_now"), arcPx: HAN_ARC_PX,
      zones: [[lo / top, "102,187,106"], [hi / top, "79,195,247"], [1, "239,83,80"]],
      textJs: `((p) => (p ? ${N}(p.v, p.d) + ' ' + p.unit : '–'))(${info})` }));
  }
  if (phases.length) {
    // only the phases that answer count; none answering is "–", not 0 A
    const vals = `${JSON.stringify(phases)}.map((id) => parseFloat((states[id] || {}).state))`;
    const max = `((a) => (a.length ? Math.max(...a) : NaN))(${vals}.filter((x) => !Number.isNaN(x)))`;
    const A = knownFuse(hass, e);
    const which = `'${T(l, "phase_high")}'.replace('{0}', ${vals}.indexOf(mx) + 1)`;
    if (A) {
      // The highest phase against the main fuse, drawn like the two gauges beside it. Amber from the warning level the user set
      // for the fuse warning and red from the fuse itself (the scale goes a little past the fuse so that the red part shows);
      // without a setting, amber from 70 % and red from 90 %. The fuse size is said here, once on the page.
      const warn = Number((((hass.states || {})[e.alarm_fuse] || {}).attributes || {}).warning_at_percent);
      const own = warn >= 50 && warn <= 99, topF = own ? 1.1 : 1;
      const zones = own ? [[warn / 100 / topF, "102,187,106"], [1 / topF, "255,179,0"], [1, "239,83,80"]]
        : [[0.7, "102,187,106"], [0.9, "255,179,0"], [1, "239,83,80"]];
      out.push(luxGauge({ entity: phases[0], update: phases, valueJs: max, max: A * topF, zones, label: "", labelJs: `(() => { const mx = v; return Number.isNaN(mx) ? '' : ${which}; })()`, arcPx: HAN_ARC_PX,
        textJs: `((v) => (Number.isNaN(v) ? '–' : ${N}(v, 1) + ' A'))(${max})`,
        subJs: `(() => { const mx = ${max}; if (Number.isNaN(mx)) return ${JSON.stringify(T(l, "no_answer"))}; return '${T(l, "fuse_n")} ${A} A'; })()` }));
    } else {
      // no fuse known: no scale is invented, the highest phase is a text
      out.push(sized(heroBox(luxPanel({ entity: phases[0], update: phases, rgbJs: "GREY",
        htmlJs: `const mx = ${max};
          if (Number.isNaN(mx)) return '<div style="${HERO_INNER}"><div style="font-size:clamp(13px,4.2vw,19px);font-weight:300">–</div>' +
            '<div style="margin-top:4px;font-size:12px;color:var(--secondary-text-color)">${T(l, "no_answer")}</div></div>';
          return '<div style="${HERO_INNER}"><div style="font-size:clamp(13px,4.2vw,19px);font-weight:300;white-space:nowrap">' + ${N}(mx, 1) + ' A</div>' +
            '<div style="margin-top:4px">' + muted(${which}) + '</div></div>';` })), 4));
    }
  }
  return out;
}

// --- views -------------------------------------------------------------------
const heading = (text, icon) => ({ type: "heading", heading: text, icon });
const grid2 = (cards) => ({ type: "grid", columns: 2, square: false, cards });
const grid3 = (cards) => ({ type: "grid", columns: 3, square: false, cards });
const full = (card) => ({ ...card, grid_options: { columns: "full", rows: "auto" } });

// The very top: a flame and the name of every appliance that is running (no watts), and one red
// chip when the meter or the live stream has stopped. Both disappear when there is nothing to say.
// The price has one colour in every chart of this dashboard (blue; power is amber): on Overview and on Cost, as lines and as bars.
const PRICE_COLOR = "#42a5f5", PRICE_RGB = "66,165,245";
const comma_of = (l) => (l === "en" ? "." : ",");

// One number format for gauges and cards: fixed decimals and the decimal mark of the Home Assistant language.
// Pure and self-contained (it is also pasted into the button-card templates; tests/js/run-han-templates.mjs tests it).
function fmtNum(value, digits, language, nf) {
  const v = typeof value === "number" ? value : parseFloat(value);
  if (!Number.isFinite(v)) return "–";
  // the number format chosen in Home Assistant (hass.locale.number_format); "language" and nothing: the language's own
  let loc = language || "en", grouping = true;
  if (nf === "system") loc = undefined;
  else if (nf === "comma_decimal") loc = "en-US";
  else if (nf === "decimal_comma") loc = "de-DE";
  else if (nf === "space_comma") loc = "fr-FR";
  else if (nf === "none") { loc = "en-US"; grouping = false; }
  return new Intl.NumberFormat(loc, { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: grouping }).format(v);
}
// A JavaScript expression (v, digits) => text for the templates: the language and number format are those of Home
// Assistant when the template runs (hass.locale), the language l of the dashboard otherwise.
const fmtJs = (l) => `((v, d) => { const loc = (typeof hass !== 'undefined' && hass && hass.locale) || {}; return (${fmtNum.toString()})(v, d, loc.language || '${l}', loc.number_format); })`;
// Power in one rule everywhere: below 1000 W whole watts, from 1000 W kilowatts with one decimal.
const wattsJs = (l) => `((w) => (Math.abs(w) < 1000 ? ${fmtJs(l)}(Math.round(w), 0) + ' W' : ${fmtJs(l)}(w / 1000, 1) + ' kW'))`;
const tariffNames = (l) => Object.fromEntries(["flat", "day", "night", "winter_day", "other_time"].map((k) => [k, T(l, "t_" + k)]));

// advanced: the diagnostics view's path, or false
function statusChips(m, e, l, hass, advanced) {
  const cards = [];
  const lit = e.cheap_now ? [e.cheap_now] : [];
  if (lit.length) {
    cards.push(chipCard({ update: lit,
      visibility: [{ condition: "or", conditions: lit.map((id) => ({ condition: "state", entity: id, state: "on" })) }], htmlJs: `
      const cheap = ${JSON.stringify(e.cheap_now || null)};
      const chips = [];
      if (cheap && (states[cheap] || {}).state === 'on') chips.push(${chipHtml("102,187,106", "mdi:piggy-bank-outline", `'${T(l, "cheap_chip")}'`)});
      return chips.length ? '<div style="display:flex;flex-wrap:wrap;gap:8px">' + chips.join('') + '</div>' : '';` }));
  }
  const watch = [e.pi_0, e.data_source].filter(Boolean);
  if (watch.length) {
    cards.push(chipCard({ update: watch, visibility: [{ condition: "or", conditions: [
        ...(e.pi_0 ? [{ condition: "state", entity: e.pi_0, state: ["unavailable", "unknown"] }] : []),
        ...(e.data_source ? [{ condition: "state", entity: e.data_source, state: "polling" }] : [])] }],
      tap: advanced ? { action: "navigate", navigation_path: `[[[ return '/' + window.location.pathname.split('/')[1] + '/${advanced}'; ]]]` }
        : { action: "none" }, htmlJs: `
      const p = ${JSON.stringify(e.pi_0 || null)}, d = ${JSON.stringify(e.data_source || null)};
      const ps = p && states[p] ? states[p].state : 'unavailable';
      if (ps === 'unavailable' || ps === 'unknown') return ${chipHtml("239,83,80", "mdi:lan-disconnect", `'${T(l, "meter_down")}${advanced ? " ›" : ""}'`)};
      if (d && states[d] && states[d].attributes.stream_status === 'error')
        return ${chipHtml("255,179,0", "mdi:access-point-network-off", `'${T(l, "stream_down")}${advanced ? " ›" : ""}'`)};
      return '';` }));
  }
  return cards;
}

const CURRENCY = { EUR: "€", SEK: "kr", NOK: "kr", DKK: "kr", USD: "$", GBP: "£" };

// Power now and price now as flat tiles: on the overview and on the cost tab.
// The cost tab, built from cost_view.js: heading, period picker, the total for the period, now,
// charts that follow the picker, history last. The period options are the same keys in every
// language; what is shown is translated.
function costTab(m, e, l, lux, apex, hass) {
  if (!e.cost_period || !e.cost_today) return null;
  const sel = e.cost_period;
  // the period options are the keys the period sensors end with (cost_today, kwh_24h, ...)
  const by = (prefix) => Object.fromEntries(COST_PERIODS.map((p) => [p, e[`${prefix}_${p}`]]).filter(([, id]) => id));
  const values = by("cost"), subs = by("kwh");
  const unit = ((hass.states[e.cost_today] || {}).attributes || {}).unit_of_measurement;
  const texts = {
    options: Object.fromEntries(COST_PERIODS.map((p) => [p, T(l, `cp_${p}`)])),
    titles: Object.fromEntries(COST_PERIODS.map((p) => [p, T(l, `cpt_${p}`)])),
    suffix: Object.fromEntries(COST_PERIODS.map((p) => [p, T(l, `cp_${p}`).toLowerCase()])),
    collecting: T(l, "cost_collecting"), since: T(l, "cost_since"), missing: T(l, "cost_missing"), history: T(l, "cost_history"), comma: comma_of(l), chipsType: CHIPS_TYPE, fmtJs: fmtJs(l),
  };
  const pr = e.price_total || e.price_current;
  // The bars are read from the quarter-hour costs the integration keeps, the same figures as the totals above them
  // (the statistics of the cost sensors would not show a past that was filled in afterwards).
  const bars = (period, count, text) => e.cost_today && m.entry_id ? [{ type: "heading", heading: text, heading_style: "subtitle" },
    { type: BARS_TYPE, entry_id: m.entry_id, entity: e.cost_today, period, count, unit: CURRENCY[unit] || unit || "€",
      texts: { energy: T(l, "cost_energy"), fees: T(l, "cost_fees"), empty: T(l, "cost_collecting"), kw: T(l, "kw_axis"), cprice: T(l, "price_axis") },
      grid_options: { columns: "full", rows: "auto" } }] : [];
  // Month and Year: power and price from the quarter-hour record (it goes back as far as the total above does), per day for
  // the month and per week for the year. The statistics of the power sensors begin when the sensors did.
  const recordBars = (period, count, metric, accent, titleKey) => ({ type: BARS_TYPE, entry_id: m.entry_id, entity: e.cost_today, period,
    count, metric, accent, title: T(l, titleKey), unit: "", texts: { kw: T(l, "kw_axis"), cprice: T(l, "price_axis"), empty: T(l, "cost_collecting") },
    grid_options: { columns: "full", rows: "auto" } });
  const recordSeries = (hours, title, price, fallback) => ({ type: SERIES_TYPE, entry_id: m.entry_id, hours, title, price, fallback,
    texts: { kw: T(l, "kw_axis"), cprice: T(l, "price_axis") } });
  const fromDate = (period) => {
    const first = m.phase_since, now = new Date();
    const begin = period === "month" ? `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-01` : `${now.getFullYear()}-01-01`;
    if (!first || first <= begin) return "";
    return " · " + T(l, "from_date").replace("{0}", dayMonth(new Date(first + "T12:00:00"), hass.locale || {}, lang(hass)));
  };
  const history = [...bars("day", 14, T(l, "cost_per_day")), ...bars("week", 12, T(l, "cost_per_week")),
    ...bars("month", 12, T(l, "cost_per_month"))];
  const title = T(l, "cost_tab");
  if (!(lux && apex)) {
    // Built-in cards in the same order: heading, picker, the total, now, a graph that follows the picker, history.
    const when = (p, card) => ({ type: "conditional", conditions: [{ condition: "state", entity: sel, state: p }], card });
    const days = { today: 1, "24h": 1, "7d": 7, month: 31, year: 365 };
    return { title, path: "cost", type: "sections", max_columns: 2, sections: [
      { type: "grid", cards: [
        { type: "heading", heading: title, heading_style: "title", icon: "mdi:cash-multiple" },
        full({ type: "tile", entity: sel, name: T(l, "cost_period"), features: [{ type: "select-options" }], features_position: "bottom" }),
        ...COST_PERIODS.filter((p) => values[p]).map((p) => when(p, full({ type: "tile", entity: values[p], name: `${title} · ${texts.options[p]}` }))),
        ...COST_PERIODS.filter((p) => subs[p]).map((p) => when(p, full({ type: "tile", entity: subs[p], name: texts.options[p] }))),
        ] },
      ...(e.pi_0 ? [{ type: "grid", cards: [
        { type: "heading", heading: T(l, "cost_charts"), heading_style: "title", icon: "mdi:chart-line" },
        ...COST_PERIODS.map((p) => when(p, full({ type: "statistics-graph", entities: [e.pi_0, ...(pr ? [pr] : [])], stat_types: ["mean"],
          period: days[p] > 7 ? "day" : "hour", days_to_show: days[p], hide_legend: false })))] }] : []),
      ...(history.length ? [{ type: "grid", cards: [{ type: "heading", heading: texts.history, heading_style: "title", icon: "mdi:history" }, ...history] }] : [])] };
  }
  const phases = [e.pi_1, e.pi_2, e.pi_3].filter(Boolean);
  const PH = ["#42a5f5", "#ffa726", "#66bb6a"];
  const charts = [];
  const fromRecord = e.cost_today && m.entry_id;
  if (e.pi_0) charts.push({ kind: "live", title: pr ? T(l, "price_power_t") : T(l, "power_now"), chart: {
    overrides: fromRecord ? {
      today: null, "24h": null,                     // today and the last 24 hours are the chart of the Overview: not shown twice
      "7d": (apex) => [recordSeries(168, apex.header.title, !!pr, apex)],
      month: [recordBars("day", "month", "power", "255,167,38", "avg_power_day"), ...(pr ? [recordBars("day", "month", "price", PRICE_RGB, "avg_price_day")] : [])],
      year: [recordBars("week", "year", "power", "255,167,38", "avg_power_week"), ...(pr ? [recordBars("week", "year", "price", PRICE_RGB, "avg_price_week")] : [])] } : {},
    apex_config: { chart: { height: 240 }, legend: { show: true } },
    series: [
      { entity: e.pi_0, name: T(l, "power_now"), type: "area", color: "#ffa726", opacity: 0.25, stroke_width: 2, yaxis_id: "w", extend_to: false, transform: "return x / 1000;", show: { legend_value: false } },
      ...(pr ? [{ entity: pr, name: T(l, "price_now"), type: "line", curve: "stepline", color: PRICE_COLOR, stroke_width: 2, yaxis_id: "c", extend_to: false, show: { legend_value: false } }] : [])],
    yaxis: [{ id: "w", min: 0, decimals: 1, apex_config: { tickAmount: 4, title: { text: T(l, "kw_axis") } } },
      ...(pr ? [{ id: "c", min: 0, decimals: 1, opposite: true, apex_config: { tickAmount: 4, title: { text: T(l, "price_axis") } } }] : [])] } });
  if (phases.length === 3) charts.push({ kind: "live", title: T(l, "power_per_phase"), chart: {
    title_extra: { month: fromDate("month"), year: fromDate("year") },      // the phases have no record of their own: say where their statistics begin
    stacked: true, apex_config: { chart: { height: 220 }, legend: { show: true } },
    series: phases.map((id, i) => ({ entity: id, name: `${T(l, "ph_n")} ${i + 1}`, type: "area", color: PH[i], opacity: 0.35, stroke_width: 1.5, extend_to: false, transform: "return x / 1000;", show: { legend_value: false } })),
    yaxis: [{ min: 0, decimals: 1, apex_config: { tickAmount: 4, title: { text: T(l, "kw_axis") } } }] } });
  const view = costView({ title, path: "cost", periodEntity: sel, texts, chartsHeading: T(l, "cost_charts"), shortHeading: { text: T(l, "cost_charts_short"), periods: ["today", "24h"] },
    hero: { title: T(l, "cost_total"), values, subs, unit: CURRENCY[unit] || unit || "€" },
    now: pricePanelCards(m, e, l),
    charts, history, historyGroups: [history.slice(0, 2), history.slice(2)] });
  delete view.icon;                     // the other tabs of this dashboard show their names
  return view;
}

// The alarms of the meter: shown on the Overview only while one is on, and set on the Settings tab.
function alarmCards(e, l, lux) {
  const one = (id, key, icon, descJs) => id ? [{ type: "conditional", conditions: [{ condition: "state", entity: id, state: "on" }],
    card: lux ? luxButton({ entity: id, icon, rgb: "239,83,80",
      nameJs: `${JSON.stringify(T(l, key) + ": ")} + (entity.attributes.level === 'alarm' ? ${JSON.stringify(T(l, "al_alarm"))} : ${JSON.stringify(T(l, "al_warning"))})`,
      desc: `[[[ ${descJs} ]]]`, tap_action: { action: "more-info" } })
      : { type: "tile", entity: id, name: T(l, key), icon } }] : [];
  return [...one(e.alarm_fuse, "al_fuse", "mdi:fuse-alert", `const a = entity.attributes; return a.phase_a + ' A ' + ${JSON.stringify(T(l, "al_of"))} + ' ' + a.fuse_a + ' A (' + a.percent + ' %)';`),
    ...one(e.alarm_effect, "al_effect", "mdi:chart-bell-curve-cumulative", `const a = entity.attributes; return ${JSON.stringify(T(l, "al_proj") + " ")} + ${wattsJs(l)}(a.projected_w) + ', ' + ${JSON.stringify(T(l, "al_limit").toLowerCase() + " ")} + ${wattsJs(l)}(a.limit_w);`)];
}

function overview(m, e, l, lux, apex, fuse, hass, advanced) {
  const pr = e.price_total || e.price_current;     // the total price from 1.11.0
  const P = m.pricing || { low: 10, high: 20 };
  const lo = Number(P.low) || 10, hi = Number(P.high) > lo ? Number(P.high) : lo * 2;
  const money = `((v, u) => ${fmtJs(l)}(v, 2) + ' ' + (${JSON.stringify(CURRENCY)}[u] || u || ''))`;
  const phases = [e.i_0, e.i_1, e.i_2].filter(Boolean);
  const top = lux ? [...alarmCards(e, l, true), ...statusChips(m, e, l, hass, advanced)] : alarmCards(e, l, false);  // across the whole width
  const cards = [];
  if (lux) {
    const hero = heroRow(m, e, l, hass, fuse);
    top.push(full({ type: "grid", columns: hero.length, square: false, cards: hero }));
  } else {
    const hero = [];
    if (e.pi_0) hero.push({ type: "gauge", entity: e.pi_0, name: T(l, "power_now"), min: 0, max: 11000, needle: true,
      segments: [{ from: 0, color: "#66bb6a" }, { from: 1500, color: "#ffa726" }, { from: 5000, color: "#ef5350" }] });
    if (pr) hero.push({ type: "gauge", entity: pr, name: T(l, "price_now"), min: 0, max: hi * 2, needle: true,
      segments: [{ from: 0, color: "#66bb6a" }, { from: lo, color: "#ffa726" }, { from: hi, color: "#ef5350" }] });
    if (hero.length) top.push(full(grid2(hero)));
    const costs = [e.cost_today && { type: "tile", entity: e.cost_today, name: T(l, "cost_today") },
      e.cost_month && { type: "tile", entity: e.cost_month, name: T(l, "cost_month") }].filter(Boolean);
    if (costs.length) top.push(full(grid2(costs)));
  }
  if (phases.length) {
    cards.push(heading(T(l, "phases"), "mdi:sine-wave"));
    // luxury: glass tiles in the number format of the cards (the built-in gauge shows the sensor's own precision)
    cards.push(full(grid3(phases.map((id, i) => lux ? luxStat({
      entity: id, name: `${T(l, "ph_n")} ${i + 1}`, icon: "mdi:sine-wave",
      valueJs: `parseFloat(entity.state) / ${fuse}`,
      textJs: `(Number.isNaN(parseFloat(entity.state)) ? '–' : ${fmtJs(l)}(parseFloat(entity.state), 1) + ' A')`,
      subJs: `(Number.isNaN(parseFloat(entity.state)) ? '${T(l, "no_answer")}' : '')`,
      zones: [[0.64, "102,187,106"], [0.9, "255,179,0"], [1e12, "239,83,80"]] }) : ({
      type: "gauge", entity: id, name: `${T(l, "ph_n")} ${i + 1}`, min: 0, max: fuse, needle: true,
      segments: [{ from: 0, color: "#66bb6a" }, { from: Math.round(fuse * 0.64), color: "#ffa726" },
        { from: Math.round(fuse * 0.9), color: "#ef5350" }] })))));
  }
  const charts = [];
  if (apex && pr && e.pi_0) {
    charts.push(heading(T(l, "price_power"), "mdi:chart-line"));
    charts.push(full({
      type: "custom:apexcharts-card", graph_span: "24h", span: { start: "day" },
      experimental: { color_threshold: true },
      header: { show: false },
      now: { show: true, color: "#ffd54f", label: "" },
      apex_config: { legend: { show: true }, chart: { height: 230 } },
      yaxis: [{ id: "p", min: 0, decimals: 1, apex_config: { tickAmount: 4, title: { text: T(l, "kw_axis") } } },
        { id: "c", min: 0, opposite: true, decimals: 0, apex_config: { tickAmount: 4, title: { text: T(l, "price_axis") } } }],
      series: [
        { entity: e.pi_0, name: T(l, "power_now"), unit: "kW", yaxis_id: "p", show: { legend_value: false }, type: "area", curve: "smooth", color: "#ffb300",
          opacity: 0.25, stroke_width: 1.8, extend_to: false, transform: "return x / 1000;", group_by: { func: "avg", duration: "5min" } },
        { entity: pr, name: T(l, "price_now"), unit: "c/kWh", yaxis_id: "c", show: { legend_value: false }, type: "line", curve: "stepline", color: PRICE_COLOR,
          stroke_width: 2, extend_to: false,
          data_generator: "return (entity.attributes.prices || []).map(p => [p[0], Number(p[1])]);" },
      ] }));
  } else if (e.pi_0) {
    charts.push(heading(T(l, "power_24h"), "mdi:chart-line"));
    charts.push(full({ type: "history-graph", hours_to_show: 24,
      entities: [{ entity: e.pi_0, name: T(l, "power_now") }, ...(pr ? [{ entity: pr, name: T(l, "price_now") }] : [])] }));
  }
  // Consumption per day: the bars of the Cost tab (rounded amber), in kWh, from the quarter-hour record; without a record the statistics
  const days = lux && e.cost_today && m.entry_id
    ? [heading(T(l, "per_day"), "mdi:chart-bar"), { type: BARS_TYPE, entry_id: m.entry_id, entity: e.cost_today, period: "day", count: 14, metric: "kwh",
      unit: "kWh", texts: { empty: T(l, "cost_collecting") }, grid_options: { columns: "full", rows: "auto" } }]
    : e.ic ? [heading(T(l, "per_day"), "mdi:chart-bar"), full({ type: "statistics-graph", hide_legend: true,
      entities: [{ entity: e.ic, name: T(l, "per_day") }],
      stat_types: ["change"], period: "day", days_to_show: 7, chart_type: "bar" })] : [];
  // On a wide screen: the gauges and the three phases across the page, then the price chart and the daily bars side by side, so that
  // no column is left empty below the other.
  return { title: T(l, "overview"), path: "overview", type: "sections", max_columns: 2,
    sections: [
      ...(top.length || cards.length ? [{ type: "grid", column_span: 2, cards: [...top, ...cards] }] : []),
      ...(charts.length ? [{ type: "grid", cards: charts }] : []),
      ...(days.length ? [{ type: "grid", cards: days }] : [])] };
}

// --- Technology and Diagnostics as glass panels with status dots (as on the Cozify Hub dashboard) ---
function techButtons(m, e, l) {
  const buttons = [];
  if (m.host) buttons.push(luxButton({ name: T(l, "webui"), icon: "mdi:open-in-new", rgb: "100,181,246",
    tap_action: { action: "url", url_path: `http://${m.host}/ui` } }));
  return buttons;
}

// The price split (spot, margin, transfer, tax) and when the cheapest hours start: on the Cost tab, under the total.
function pricePanelCards(m, e, l) {
  if (!e.price_total) return [];
  const N = fmtJs(l);
  const ids = [e.price_total, e.cheapest_period_start].filter(Boolean);
  const P = m.pricing || {};
  return [luxPanel({ entity: e.price_total, update: ids, rgbJs: `(() => { const v = num(st('${e.price_total}')); return v === null ? GREY : v < ${Number(P.low) || 10} ? GREEN : v < ${Number(P.high) || 20} ? AMBER : RED; })()`, htmlJs: `
      const A = (states['${e.price_total}'] || {}).attributes || {};
      const TN = ${JSON.stringify(tariffNames(l))};
      const N = ${N}; const c = (v) => v === null || v === undefined ? '–' : N(v, 1) + ' c';
      let out = line(BLUE, '<b>${T(l, "p_total")}</b>', '<b>' + c(num(st('${e.price_total}'))) + '</b>');
      out += line(GREY, A.spot_pricing ? '${T(l, "p_spot")}' : '${T(l, "p_energy")}', c(A.energy));
      if (A.margin) out += line(GREY, '${T(l, "p_margin")}', c(A.margin));
      if (A.transfer) out += line(GREY, '${T(l, "p_transfer")}' + (A.tariff && A.tariff !== 'flat' ? ' · ' + (TN[A.tariff] || A.tariff) : ''), c(A.transfer));
      if (A.tax) out += line(GREY, '${T(l, "p_tax")}', c(A.tax));
      ${e.cheapest_period_start ? `{ const s = st('${e.cheapest_period_start}'); const h = at('${e.cheapest_period_start}', 'hours');
        if (s && s !== 'unknown' && s !== 'unavailable') out += line(GREEN, '${T(l, "cheapest")}'.replace('{0}', h), when(s) + '<br>' + muted(c(at('${e.cheapest_period_start}', 'average_price')))); }` : ""}
      if (!A.configured) out += '<div style="padding-top:6px">' + muted('${T(l, "price_setup")}') + '</div>';
      return out;` })];
}

function luxTechView(m, e, l) {
  const N = fmtJs(l);
  const left = [heading(T(l, "integration"), "mdi:puzzle")];
  const buttons = techButtons(m, e, l);
  if (buttons.length) left.push(grid2(buttons));
  const d = e.data_source;
  if (m.sse && d) {
    const ST = Object.fromEntries(["connected", "unsupported", "error", "starting", "stopped"].map((k) => [k, T(l, "st_" + k)]));
    left.push(heading(T(l, "live"), "mdi:access-point-network"));
    left.push(luxPanel({ entity: d, update: [d], rgbJs: `({connected: GREEN, error: RED}[at('${d}', 'stream_status')] || AMBER)`, htmlJs: `
      const ST = ${JSON.stringify(ST)};
      const ss = at('${d}', 'stream_status');
      const src = st('${d}');
      let out = line(src === 'sse' ? GREEN : AMBER, '${T(l, "source")}', src === 'sse' ? '${T(l, "sse")}' : '${T(l, "polling")}');
      out += line(ss === 'connected' ? GREEN : ss === 'error' ? RED : AMBER, '${T(l, "stream_status")}', ST[ss] || ss || '–');
      out += line(GREY, '${T(l, "messages")}', at('${d}', 'stream_messages') ?? '–');
      out += line((at('${d}', 'reconnects') || 0) > 5 ? AMBER : GREY, '${T(l, "reconnects")}', at('${d}', 'reconnects') ?? 0);
      out += line(GREY, '${T(l, "last_message")}', when(at('${d}', 'last_stream_message')));
      const err = at('${d}', 'last_error'); if (err) out += line(RED, '${T(l, "last_error")}', escH(err));
      return out;` }));
  }
  const sections = [{ type: "grid", cards: left }];
  return { title: T(l, "tech"), path: "technology", type: "sections", max_columns: 2, sections };
}

function luxDiagnosticsView(m, e, l, fuse) {
  const N = fmtJs(l);
  const ids = (keys) => keys.map((k) => e[k]).filter(Boolean);
  const E = Object.fromEntries(Object.entries(e));
  const watch = ids(["conf_online", "pi_0", "data_source", "u_0", "u_1", "u_2", "max_i_0", "max_i_1", "max_i_2"]);
  const issues = `
    const N = ${N}; const E = ${JSON.stringify(E)}; const out = [];
    const ps = st(E.pi_0); if (!ps || ps === 'unavailable' || ps === 'unknown') out.push('${T(l, "meter_err")}');
    const cloud = st(E.conf_online); if (cloud && !['online', 'on', 'true', 'connected'].includes(String(cloud).toLowerCase())) out.push('${T(l, "cloud_offline")}');
    if (E.data_source && at(E.data_source, 'stream_status') === 'error') out.push('${T(l, "stream_err")}'.replace('{0}', escH(at(E.data_source, 'last_error') || '${T(l, "st_error")}')));
    ['u_0', 'u_1', 'u_2'].forEach((k, i) => { const v = num(st(E[k])); if (v !== null && (v < 207 || v > 253)) out.push('${T(l, "voltage_out")}'.replace('{0}', '${T(l, "ph_n")} ' + (i + 1)).replace('{1}', v.toFixed(0))); });
    ['max_i_0', 'max_i_1', 'max_i_2'].forEach((k, i) => { const v = num(st(E[k])); if (v !== null && v >= ${fuse} * 0.9) out.push('${T(l, "near_fuse")}'.replace('{0}', '${T(l, "ph_n")} ' + (i + 1)).replace('{1}', N(v, 1)).replace('{2}', ${fuse})); });`;
  // Nothing to fix: one green line, no heading. Something to fix: the heading "Needs attention" and the list.
  const left = [
    luxPanel({ entity: watch[0], update: watch, rgbJs: `(() => { ${issues} return out.length ? RED : GREEN; })()`, htmlJs: `${issues}
      if (!out.length) return line(GREEN, '${T(l, "all_ok")}', '');
      return '<div style="font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:var(--secondary-text-color);margin-bottom:4px">${T(l, "needs_attention")}</div>' +
        out.map((t) => line(RED, t, '')).join('');` })];
  // Something wrong? The same button as in Settings: one tap to the integration page (Configure > Report a problem).
  if (m.report) left.push(luxButton({ name: T(l, "set_report"), desc: T(l, "set_report_d"), icon: "mdi:email-fast-outline", rgb: "129,199,132",
    tap_action: { action: "navigate", navigation_path: `/config/integrations/integration/${DOMAIN}` } }));
  const conn = ["conf_online", "conf_v", "ip_address", "conf_wifi_ssid"].filter((k) => e[k]);
  if (conn.length) {
    left.push(heading(T(l, "connection"), "mdi:lan-connect"));
    left.push(luxPanel({ entity: e[conn[0]], update: ids(conn), rgbJs: "BLUE", htmlJs: `
      const C = ${JSON.stringify(conn.map((k) => [k, e[k], T(l, "n_" + k)]))};
      return C.map(([k, id, label]) => { const v = st(id); const ok = k !== 'conf_online' || ['online', 'on', 'true', 'connected'].includes(String(v).toLowerCase());
        return line(ok ? (k === 'conf_online' ? GREEN : GREY) : RED, label, escH(v ?? '–')); }).join('');` }));
  }
  if (e.conf_online) left.push(heading(T(l, "cloud_7d"), "mdi:cloud-check-outline"), { type: "history-graph", hours_to_show: 168,
    entities: [{ entity: e.conf_online, name: T(l, "n_conf_online") }] });
  const ph = ids(["u_0", "u_1", "u_2", "i_0", "i_1", "i_2", "max_i_0", "max_i_1", "max_i_2"]);
  const right = [heading(T(l, "phases_w"), "mdi:sine-wave"),
    luxPanel({ entity: ph[0], update: ph, rgbJs: "BLUE", htmlJs: `
      const N = ${N}; const E = ${JSON.stringify(E)};
      const f = (k, d) => { const v = num(st(E[k])); return v === null ? '–' : N(v, d); };
      let out = '';
      for (const i of [0, 1, 2]) {
        const u = num(st(E['u_' + i])), mx = num(st(E['max_i_' + i]));
        const rgb = (u !== null && (u < 207 || u > 253)) || (mx !== null && mx >= ${fuse} * 0.9) ? RED : (mx !== null && mx >= ${fuse} * 0.64 ? AMBER : GREEN);
        out += line(rgb, '<b>${T(l, "ph_n")} ' + (i + 1) + '</b>', f('u_' + i, 1) + ' V · ' + f('i_' + i, 1) + ' A<br>' + muted('${T(l, "peak_today")} ' + f('max_i_' + i, 1) + ' A'));
      }
      return out;` })];       // the main fuse is listed under Device
  const en = ["ic", "ec", "peak_pi"].filter((k) => e[k]);
  if (en.length) {
    right.push(heading(T(l, "energy"), "mdi:lightning-bolt"));
    right.push(luxPanel({ entity: e[en[0]], update: ids(en), rgbJs: "GREY", htmlJs: `
      const N = ${JSON.stringify(en.map((k) => [e[k], T(l, { ic: "import_total", ec: "export_total", peak_pi: "peak_import" }[k])]))};
      const fmt = (s) => { if (!s) return '–'; const u = s.attributes.unit_of_measurement || ''; let v = parseFloat(s.state);
        if (Number.isNaN(v)) return s.state; let unit = u;
        if (u === 'W') return ${wattsJs(l)}(v);
        return ${fmtJs(l)}(v, unit === 'kWh' ? 0 : 2) + ' ' + unit; };
      return N.map(([id, label]) => line(GREY, label, fmt(states[id]))).join('');` }));
  }
  const devKeys = ["serial_number", "mac_address", "conf_fuse", "conf_channel", "conf_timezone", "ts"].filter((k) => e[k]);
  if (devKeys.length) {
    right.push(heading(T(l, "device_info"), "mdi:information-outline"));
    right.push(luxPanel({ entity: e[devKeys[0]], update: ids(devKeys), rgbJs: "GREY", htmlJs: `
      const D = ${JSON.stringify(devKeys.map((k) => [k, e[k], T(l, "n_" + k)]))};
      return D.map(([k, id, label]) => { const s = states[id]; let v = s ? s.state : '–';
        if (k === 'ts') v = when(v); else if (s && s.attributes.unit_of_measurement) v += ' ' + s.attributes.unit_of_measurement;
        return line(GREY, label, escH(v)); }).join('');` }));
  }
  // Last on the view, small: who stands behind the integration and what support to expect.
  right.push(full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "disclaimer")}</font>` }));
  return { title: T(l, "diagnostics"), path: "diagnostics", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards: left }, { type: "grid", cards: right }] };
}

// The Settings view (docs/UI_STANDARD.md): always the last tab, also without the advanced pages. The switches live
// here and nowhere else; More has the links.
function settingsView(m, e, l, lux, adv) {
  const open = (path) => ({ action: "navigate", navigation_path: path });
  const integration = `/config/integrations/integration/${DOMAIN}`;
  const on = T(l, "set_on"), off = T(l, "set_off");
  const switches = [["setting_dashboard_advanced", "set_advanced", "mdi:tune-variant", "100,181,246"],
    ["setting_prefer_sse", "set_sse", "mdi:broadcast", "77,208,225"]].filter(([k]) => e[k]).map(([k, label, icon, rgb]) => {
    const name = T(l, label), desc = T(l, label + "_d");
    return lux ? luxButton({ entity: e[k], icon, rgb, desc, nameJs: `${JSON.stringify(name + ": ")} + (entity.state === 'on' ? '${on}' : '${off}')`, tap_action: { action: "toggle" } })
      : { type: "button", entity: e[k], name, icon, show_state: true, tap_action: { action: "toggle" } };
  });
  const link = (key, icon, rgb, path, descJs, update) => {
    if (!lux) return { type: "button", name: T(l, key), icon, tap_action: open(path) };
    const card = luxButton({ name: T(l, key), desc: descJs ? `[[[ ${descJs} ]]]` : T(l, key + "_d"), icon, rgb, tap_action: open(path) });
    return update && update.length ? { ...card, triggers_update: update } : card;
  };
  // Price: one compact card with the current margin, tax and monthly fees; every price setting is changed in
  // Change settings, so the tab has no sliders. The number entities stay for automations.
  const fees = JSON.stringify(e.price_current || e.price_total || "");
  const price = ["setting_price_margin", "setting_electricity_tax", "setting_fee_energy_month", "setting_fee_transfer_month"].map((k) => e[k] || "");
  const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const priceJs = `const P = ${JSON.stringify(price)};
      const f = (id) => { const s = id && states[id]; const v = s ? parseFloat(s.state) : NaN;
        return Number.isNaN(v) ? '–' : ${fmtJs(l)}(v, 2); };
      const u = (id, d) => (id && states[id] && states[id].attributes.unit_of_measurement) || d;
      return ${JSON.stringify(cap(T(l, "set_margin")) + " ")} + f(P[0]) + ' ' + u(P[0], 'c/kWh') + ' · ' + ${JSON.stringify(T(l, "set_tax") + " ")} + f(P[1]) + ' ' + u(P[1], 'c/kWh') +
        // the fixed fees only when there are some
        (() => { const a = parseFloat((states[P[2]] || {}).state) || 0, b = parseFloat((states[P[3]] || {}).state) || 0;
          return (a > 0 || b > 0) ? ' · ' + ${JSON.stringify(T(l, "set_fees") + " ")} + f(P[2]) + ' + ' + f(P[3]) + ' ' + (((states[${fees}] || {}).attributes || {}).currency ? states[${fees}].attributes.currency + '/month' : u(P[2], '')) : ''; })();`;
  const iv = e.setting_update_interval;
  // One row for everything that opens the Cozify settings page (the price settings are changed there too): its text
  // says what can be changed and, when there are price settings, shows the current margin, tax and fees under it.
  const hasPrice = price.some(Boolean);
  const configureJs = hasPrice ? `const priceLine = (() => { ${priceJs} })();
      return ${JSON.stringify(T(l, "set_configure_d"))} + (priceLine ? '<br>' + priceLine : '');` : null;
  const alarms = e.setting_alarm_warn_pct && e.setting_alarm_effect_limit_w && e.alarm_fuse && e.alarm_effect ? [
    lux ? luxButton({ entity: e.alarm_fuse, icon: "mdi:fuse-alert", rgb: "239,83,80", name: T(l, "al_fuse"),
      desc: `[[[ const w = states['${e.setting_alarm_warn_pct}']; const f = entity.attributes.fuse_a; return ${JSON.stringify(T(l, "al_warns") + " ")} + (w ? Math.round(w.state) : '–') + ' % ' + ${JSON.stringify(T(l, "al_fuse_d"))} + (f ? ' (' + f + ' A)' : ''); ]]]`,
      tap_action: { action: "more-info", entity: e.setting_alarm_warn_pct } })
      : { type: "button", entity: e.alarm_fuse, name: T(l, "al_fuse"), icon: "mdi:fuse-alert", show_state: true, tap_action: { action: "more-info", entity: e.setting_alarm_warn_pct } },
    lux ? luxButton({ entity: e.alarm_effect, icon: "mdi:chart-bell-curve-cumulative", rgb: "255,138,101", name: T(l, "al_effect"),
      desc: `[[[ const own = states['${e.setting_alarm_effect_limit_w}']; const a = entity.attributes; const v = own ? parseFloat(own.state) : 0;
        return ${JSON.stringify(T(l, "al_limit") + ": ")} + (v > 0 ? ${fmtJs(l)}(v, 1) + ' kW (' + ${JSON.stringify(T(l, "al_own"))} + ')' : ${fmtJs(l)}(a.month_peak_w / 1000, 1) + ' kW (' + ${JSON.stringify(T(l, "al_month"))} + ')') + ' · ' + (a.periods || 4) + ' × 15 min'; ]]]`,
      tap_action: { action: "more-info", entity: e.setting_alarm_effect_limit_w } })
      : { type: "button", entity: e.alarm_effect, name: T(l, "al_effect"), icon: "mdi:chart-bell-curve-cumulative", show_state: true, tap_action: { action: "more-info", entity: e.setting_alarm_effect_limit_w } }] : [];
  const features = [...switches, ...alarms];
  const cards = [
    ...(features.length ? [heading(T(l, "set_features"), "mdi:toggle-switch-outline"), ...features] : []),
    ...(adv ? [heading(T(l, "set_adv_section"), "mdi:tune-variant"),
      link("set_tech", "mdi:router-wireless", NEUTRAL, adv.tech), link("set_diag", "mdi:stethoscope", NEUTRAL, adv.diag)] : []),
    heading(T(l, "set_more"), "mdi:cog-outline"),
    link("set_configure", "mdi:cog", "255,202,40", integration, configureJs, [iv, ...price].filter(Boolean)),
    ...(m.report ? [link("set_report", "mdi:email-fast-outline", "129,199,132", integration)] : []),
    link("set_repairs", "mdi:wrench-outline", "239,154,154", "/config/repairs"),
    full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "set_note")}</font>` }),
    full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "disclaimer")}</font>` })];
  return { title: T(l, "settings"), path: "settings", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards }] };
}

function techView(m, e, l, lux) {
  if (lux) return luxTechView(m, e, l);
  const left = [heading(T(l, "integration"), "mdi:puzzle")];
  const buttons = [];
  if (m.host) {
    const url = { action: "url", url_path: `http://${m.host}/ui` };
    buttons.push(lux ? luxButton({ name: T(l, "webui"), icon: "mdi:open-in-new", rgb: "100,181,246", tap_action: url })
      : { type: "button", name: T(l, "webui"), icon: "mdi:open-in-new", tap_action: url, show_state: false });
  }
  if (buttons.length) left.push(grid2(buttons));

  if (m.sse) {
    const d = e.data_source;
    const st = ["connected", "unsupported", "error", "starting", "stopped"]
      .map((k) => `'${k}': '${T(l, "st_" + k)}'`).join(", ");
    left.push(heading(T(l, "live"), "mdi:access-point-network"));
    left.push({ type: "markdown", content: !d ? T(l, "sse_off") :
      `{% set s = '${d}' %}{% set last = state_attr(s, 'last_stream_message') %}| | |\n|---|---|\n` +
      `| ${T(l, "source")} | **{{ '${T(l, "sse")}' if is_state(s, 'sse') else '${T(l, "polling")}' }}** |\n` +
      `| ${T(l, "stream_status")} | {{ {${st}}.get(state_attr(s, 'stream_status'), state_attr(s, 'stream_status')) }} |\n` +
      `| ${T(l, "messages")} | {{ state_attr(s, 'stream_messages') }} |\n` +
      `| ${T(l, "reconnects")} | {{ state_attr(s, 'reconnects') if state_attr(s, 'reconnects') is not none else '–' }} |\n` +
      `| ${T(l, "last_message")} | {{ (last | as_datetime | as_local).strftime('%H:%M:%S') if last else '–' }} |\n` +
      `| ${T(l, "last_error")} | {{ state_attr(s, 'last_error') or '–' }} |` });
    if (d) left.push(heading(T(l, "sse_or_polling"), "mdi:swap-horizontal"), { type: "history-graph", hours_to_show: 24, entities: [{ entity: d, name: T(l, "source") }] });
  }

  const sections = [{ type: "grid", cards: left }];
  return { title: T(l, "tech"), path: "technology", type: "sections", max_columns: 2, sections };
}

function diagnosticsView(m, e, l, hass, lux, fuse) {
  if (lux) return luxDiagnosticsView(m, e, l, fuse);
  const rows = (keys) => keys.filter((k) => e[k]).map((k) => ({ entity: e[k], name: T(l, `n_${k}`) }));
  const list = (keys) => ({ type: "entities", show_header_toggle: false, state_color: true, entities: rows(keys) });
  const left = [heading(T(l, "connection"), "mdi:lan-connect"),
    list(["conf_online", "conf_v", "ip_address", "conf_wifi_ssid"])];
  if (e.conf_online) left.push(heading(T(l, "cloud_7d"), "mdi:cloud-check-outline"), { type: "history-graph", hours_to_show: 168,
    entities: [{ entity: e.conf_online, name: T(l, "n_conf_online") }] });
  const dc = l === "en" ? "." : ",";
  const v = (k) => e[k] ? `{{ (states('${e[k]}') | float(0) | round(1) | string) | replace('.', '${dc}') }}` : "–";
  const right = [heading(T(l, "phases_tbl"), "mdi:sine-wave"), { type: "markdown", content:
    `| | V | A | ${T(l, "peak_today")} A |\n|---|---:|---:|---:|\n` +
    [0, 1, 2].map((i) => `| **${T(l, "ph_n")} ${i + 1}** | ${v(`u_${i}`)} | ${v(`i_${i}`)} | ${v(`max_i_${i}`)} |`).join("\n") },
  heading(T(l, "energy"), "mdi:lightning-bolt"),
  { type: "entities", show_header_toggle: false, entities: [
    e.ic && { entity: e.ic, name: T(l, "import_total") }, e.ec && { entity: e.ec, name: T(l, "export_total") },
    e.peak_pi && { entity: e.peak_pi, name: T(l, "peak_import") }].filter(Boolean) }];
  const sections = [{ type: "grid", cards: left }, { type: "grid", cards: right },
    { type: "grid", cards: [heading(T(l, "device_info"), "mdi:information-outline"),
      list(["serial_number", "mac_address", "conf_fuse", "conf_channel", "conf_timezone", "ts"])] }];
  return { title: T(l, "diagnostics"), path: "diagnostics", type: "sections", max_columns: 3, sections };
}

async function defined(tag, ms) {
  if (customElements.get(tag)) return true;
  return Promise.race([customElements.whenDefined(tag).then(() => true),
    new Promise((res) => setTimeout(() => res(false), ms))]);
}

// Tab labels (the Cozify rule, same as the Cozify HUB dashboard): the name of the tab as text; with six tabs or
// more they do not fit a phone, so then every tab gets an icon instead (the name stays as its label).
const TAB_ICONS = { overview: "mdi:home", cost: "mdi:cash-multiple", technology: "mdi:router-wireless",
  diagnostics: "mdi:stethoscope", settings: "mdi:cog-outline" };
function tabIcons(views) {
  const isSettings = (v) => /(^|-)settings$/.test(v.path || "");
  // six tabs or more do not fit a phone: every tab gets an icon; fewer: text tabs, with Settings as the cog
  if (views.filter((v) => !v.subview).length >= 6) views.forEach((v) => { v.icon = isSettings(v) ? TAB_ICONS.settings : TAB_ICONS[v.path] || "mdi:view-dashboard"; });
  else views.forEach((v) => { if (isSettings(v)) v.icon = TAB_ICONS.settings; });
}

// Short names for the HAN chips: the entry's name without a trailing "(...)" such as the address; when two would be
// the same the full names are used, and a number is added to names that are still the same.
function meterLabels(meters) {
  const full = meters.map((m) => String(m.title || "Cozify HAN"));
  let out = full.map((t) => t.replace(/\s*[(\[][^)\]]*[)\]]\s*$/, "").trim() || t);
  const dup = (a) => a.map((x, i) => a.indexOf(x) !== i || a.lastIndexOf(x) !== i);
  const d1 = dup(out); out = out.map((x, i) => (d1[i] ? full[i] : x));
  const d2 = dup(out); return out.map((x, i) => (d2[i] ? `${x} ${i + 1}` : x));
}

// A row of chips that open a page; the current one is marked. Without button-card (luxury off) built-in buttons.
function chipRow(items, lux) {
  if (lux) return { type: CHIPS_TYPE, items, grid_options: { columns: "full", rows: "auto" } };
  return { type: "grid", columns: Math.min(3, items.length), square: false, grid_options: { columns: "full", rows: "auto" },
    cards: items.map((x) => ({ type: "button", name: x.current ? `● ${x.label}` : x.label, show_state: false,
      tap_action: { action: "navigate", navigation_path: x.path } })) };
}

// The Cost page opens on Today, as the Energy page does. The period is kept by the server (one select entity), so a
// dashboard that is opened puts it back on Today; the choice then lives for the visit.
let costChosenAt = 0;       // when the user last tapped a period: a page that is generated again just after is not a page that is opened
function resetCostPeriod(hass, list) {
  if (Date.now() - costChosenAt < 180000) return;     // the first tap on a period was put back on Today by the page's own regeneration
  try {
    for (const m of list) {
      const id = (m.entities || {}).cost_period, st = id && hass.states[id];
      if (st && st.state !== "today" && st.state !== "unavailable" && st.state !== "unknown" && typeof hass.callService === "function") {
        hass.callService("select", "select_option", { entity_id: id, option: "today" });
      }
    }
  } catch (err) { /* the page still works on the period that was left */ }
}

// What the page generated last depends on (see registry_watch.js): the entities of the meters it shows and the devices and rooms
// they are in. Before the first page is made only this integration's own entities count.
let watched = { platforms: [DOMAIN], entities: new Set(), devices: new Set(), areaIds: new Set(), areaNames: new Set(), modes: {} };

class CozifyHanDashboardStrategy extends HTMLElement {
  // Home Assistant asks on every update of hass: a change of another integration's device (a router's via_device_id) must not
  // redraw the page. Only what this page uses does.
  static shouldRegenerate(config, oldHass, newHass) {
    return registryChanged(oldHass, newHass, watched) || modeChanged(newHass, watched.modes);
  }

  static async generate(config, hass) {
    const l = lang(hass);
    let meters = [];
    try {
      meters = (await hass.callWS({ type: WS })).meters || [];
    } catch (err) {
      meters = [];
    }
    if (!meters.length) {
      const wait = startingUp(hass);
      if (wait) retrySoon();
      return { title: "Cozify HAN", views: [{ title: T(l, "overview"), cards: [{ type: "markdown", content: T(l, wait ? "starting" : "no_meter") }] }] };
    }
    try { window.sessionStorage.removeItem("cozify-han-starting"); } catch (err) { /* nothing to clear */ }
    const previousModes = watched.modes;
    watched = usedBy(hass, { platforms: [DOMAIN], entities: meters.flatMap((m) => Object.values(m.entities || {})) });
    // the switches of the Settings tab change what the integration answers (the advanced pages, the live connection): a real change of one redraws
    watched.modes = modesOf(hass, meters.flatMap((m) => Object.entries(m.entities || {}).filter(([k, id]) => k.startsWith("setting_") && String(id).startsWith("switch.")).map(([, id]) => id)), previousModes);
    // wait for the custom cards at once (they load in parallel), at most 1.5 s
    const [hasButton, hasApex, hasSankey] = config.luxury === false ? [false, false, false]
      : await Promise.all([defined("button-card", 1500), defined("apexcharts-card", 1500), defined("sankey-chart", 1500)]);
    const lux = hasButton;
    const apex = lux && hasApex;
    const dash = `/${window.location.pathname.split("/")[1]}/`;
    // pre: the prefix of this HAN's view paths ("" with one HAN, "<name>-<n>-" with several)
    const build = (m, pre = "") => {
      const e = m.entities || {};
      const fuse = parseFloat((hass.states[e.conf_fuse] || {}).state) || 25;
      const cost = costTab(m, e, l, lux, apex, hass);
      const advanced = !!config.advanced || !!m.advanced;     // the dashboard option, or the switch on the Settings tab
      const views = [overview(m, e, l, lux, apex, fuse, hass, advanced ? `${pre}diagnostics` : false), ...(cost ? [cost] : [])];
      views.push(settingsView(m, e, l, lux, advanced ? { tech: dash + pre + "technology", diag: dash + pre + "diagnostics" } : null));   // the last tab
      tabIcons(views);
      // Technology and Diagnostics are opened from Settings (as the Learning details are from the Energy Settings): subviews
      if (advanced) for (const v of [techView(m, e, l, lux), diagnosticsView(m, e, l, hass, lux, fuse)]) {
        v.subview = true; v.back_path = dash + pre + "settings"; views.push(v);
      }
      return views;
    };
    // a dashboard that names an entry of the Cozify HAN integration shows the entry it moved to
    const picked = meters.find((x) => config.entry_id && (x.entry_id === config.entry_id || x.moved_from === config.entry_id));
    // A device marked as a test device is not one of the houses (it can still be picked by its entry).
    if (meters.some((x) => !x.test)) meters = meters.filter((x) => !x.test);
    // a meter switched off with "Show in dashboard" (Cozify Energy settings) has no pages and no chip here; the dashboard
    // never ends up empty, so when every meter is switched off they all stay
    if (meters.some((x) => x.shown !== false)) meters = meters.filter((x) => x.shown !== false);
    resetCostPeriod(hass, picked ? [picked] : meters);
    if (picked || meters.length === 1) {
      const m = picked || meters[0];
      return { title: meters.length > 1 ? m.title : "Cozify HAN", views: build(m) };
    }
    // Several HANs. Home Assistant shows every view that is not a subview as a top tab, so the top tabs can belong to
    // one HAN only: the first HAN's pages are the tabs (Overview, Cost, ... Settings as the cog, as with one HAN); the
    // other HANs' pages are subviews (a back arrow instead of tabs). Every page of every HAN starts with a row of
    // chips, one per HAN, that opens the same page of that HAN; a subview page also gets a row of chips for the pages
    // of its HAN, because it has no tabs. The paths are the same as before (prefix, prefix-cost, ...).
    const slug = (t, i) => (String(t).toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "han") + "-" + (i + 1);
    const labels = meterLabels(meters);
    const built = meters.map((m, i) => {
      const prefix = slug(m.title, i), own = build(m, `${prefix}-`);
      const ids = own.map((v) => v.path), titles = own.map((v) => v.title), tabs = own.map((v) => !v.subview);
      return { prefix, own, ids, titles, tabs, pathOf: (id) => { const k = ids.indexOf(id); return k <= 0 ? prefix : `${prefix}-${id}`; } };
    });
    // a row goes into the page's only column; a page of several columns gets a section of its own above them
    const addRows = (v, rows) => {
      if ((v.sections || []).length === 1) v.sections[0].cards = [...rows, ...v.sections[0].cards];
      else v.sections = [{ type: "grid", column_span: 2, cards: rows }, ...(v.sections || [])];
    };
    const views = [];
    built.forEach((h, i) => {
      h.own.forEach((v, k) => {
        const page = h.ids[k];
        v.path = k === 0 ? h.prefix : `${h.prefix}-${page}`;
        const rows = [chipRow(meters.map((m, j) => ({ label: labels[j], current: j === i, path: dash + built[j].pathOf(page) })), lux)];
        if (i > 0) {
          // the second HAN's pages have no tabs: a back arrow, and chips for its own tab pages
          if (!h.tabs[k]) { /* Technology and Diagnostics keep their back arrow to Settings */ } else v.back_path = dash + (k === 0 ? built[0].prefix : h.prefix);
          v.subview = true; v.icon = undefined;
          v.title = `${labels[i]}: ${h.titles[k]}`;
          rows.push(chipRow(h.ids.map((id, n) => ({ id, n })).filter((x) => h.tabs[x.n]).map((x) => ({ label: h.titles[x.n], current: x.n === k, path: dash + h.pathOf(x.id) })), lux));
        }
        addRows(v, rows);
      });
      views.push(...h.own);
    });
    return { title: "Cozify HAN", views };
  }

  static async getConfigElement() {
    return document.createElement(`${TYPE}-strategy-editor`);
  }
}

class CozifyHanStrategyEditor extends HTMLElement {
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

// Whether this integration shows the dashboard: it has a Cozify HAN, and the HAN the dashboard names (if it
// names one) is here, as itself or moved here. The last answer is kept for the editor.
let ownMeters = false;
async function showsHere(config, hass) {
  let meters = [];
  try {
    meters = (await hass.callWS({ type: WS })).meters || [];
  } catch (err) {
    meters = [];
  }
  const id = config && config.entry_id;
  ownMeters = meters.length > 0 && (!id || meters.some((m) => m.entry_id === id || m.moved_from === id));
  return ownMeters;
}

// A row of small flat chips, the style of the Energy dashboard's period buttons: sized by their text, left aligned. A
// chip opens a page (path) or picks an option of a select (entity + option); the chip that is current has an accent edge.
const CHIPS_TAG = `${TYPE}-chips-card`;
const CHIPS_TYPE = `custom:${CHIPS_TAG}`;       // a custom card is referred to as custom:<tag>
class CozifyChipsCard extends HTMLElement {
  setConfig(config) { this._c = config; this._paint(); }
  set hass(hass) { this._hass = hass; this._paint(); }
  getCardSize() { return 1; }
  _paint() {
    if (!this._c) return;
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
      this._root.innerHTML = `<style>:host { display: block; }
        .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
        .pill { font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; border-radius: 12px; padding: 6px 12px; min-height: 32px; color: var(--secondary-text-color);
          background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.10); white-space: nowrap; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
        .pill.on { color: rgb(var(--acc)); border-color: rgba(var(--acc), 0.8); }
        .pill:active { transform: scale(.97); }</style><div class="bar"></div>`;
    }
    const c = this._c, st = c.entity && this._hass && this._hass.states[c.entity];
    const items = (c.items || []).map((x) => ({ ...x, on: x.option !== undefined ? !!st && st.state === x.option : !!x.current }));
    this._root.host.style.setProperty("--acc", c.accent || "255,213,79");
    const html = items.map((x, i) => `<button class="pill${x.on ? " on" : ""}" type="button" data-i="${i}" aria-pressed="${x.on}">${esc(x.label)}</button>`).join("");
    const bar = this._root.querySelector(".bar");
    if (bar.dataset.h === html) return;
    bar.dataset.h = html; bar.innerHTML = html;
    bar.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => this._go(items[Number(b.dataset.i)])));
  }
  _go(x) {
    if (x.option !== undefined) costChosenAt = Date.now();
    if (x.option !== undefined) this._hass.callService(this._c.entity.split(".")[0], "select_option", { entity_id: this._c.entity, option: x.option });
    else if (x.path) { history.pushState(null, "", x.path); window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } })); }
  }
}
if (!customElements.get(CHIPS_TAG)) customElements.define(CHIPS_TAG, CozifyChipsCard);

// A date as day and month in the order of the user's settings (21.12. or 12/21 or 12-21); without a date setting, the number
// format tells the region (a comma as the decimal separator is day first), else the language decides.
// One date format on every Cozify dashboard: the day, then the short name of the month in the language of Home Assistant
// ("28 Dec", with a time "28 Dec 19:31"). Pure and self-contained (it is pasted into templates).
function shortDate(value, language, withTime, withYear) {
  const t = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(t.getTime())) return "";
  const month = new Intl.DateTimeFormat(language || "en", { month: "short" }).format(t).replace(/\.$/, "");
  let out = t.getDate() + " " + month;
  if (withYear) out += " " + t.getFullYear();
  if (withTime) out += " " + new Intl.DateTimeFormat(language || "en", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(t);
  return out;
}
function dayMonth(date, loc, lang) { return shortDate(date, lang); }

// The cost per day, week or month as flat bars from the quarter-hour costs the integration keeps (websocket
// cozify/han_cost_bars). The fixed fees are a lighter part of each bar, so the bars of a month add up to the month's
// total. The first bar is dashed while the figures begin in the middle of it.
const BARS_TAG = `${TYPE}-bars-card`;
const BARS_TYPE = `custom:${BARS_TAG}`;
const SERIES_TAG = `${TYPE}-series-card`;
const SERIES_TYPE = `custom:${SERIES_TAG}`;
class CozifyBarsCard extends HTMLElement {
  setConfig(config) { this._c = config; this._sel = null; this._load(true); this._paint(); }
  set hass(hass) { this._hass = hass; this._load(false); this._paint(); }
  getCardSize() { return 4; }
  connectedCallback() {
    this._away = (ev) => { if (this._sel !== null && !(ev.composedPath && ev.composedPath().includes(this))) { this._sel = null; this._paint(); } };
    document.addEventListener("pointerdown", this._away, true);
  }
  disconnectedCallback() { document.removeEventListener("pointerdown", this._away, true); }
  // count: a number, "month" (the days of this month so far) or "year" (the weeks of this year so far, the first one may begin in the old year)
  _count() {
    const c = this._c.count, now = new Date();
    if (c === "month") return now.getDate();
    if (c === "year") {
      const monday = (d) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
      return Math.round((monday(now) - monday(new Date(now.getFullYear(), 0, 1))) / 6048e5) + 1;
    }
    return c;
  }
  _load(force) {
    const h = this._hass, c = this._c;
    if (!h || !c) return;
    const st = c.entity && h.states[c.entity], sig = st ? st.last_updated : "", now = Date.now();
    if (this._busy) return;
    if (!force && this._at && (now - this._at < 15000 || (sig === this._sig && now - this._at < 60000))) return;
    this._busy = true; this._at = now; this._sig = sig;
    h.callWS({ type: `${DOMAIN}/han_cost_bars`, entry_id: c.entry_id, period: c.period, count: this._count() })
      .then((r) => { this._data = r; this._busy = false; this._paint(); }, () => { this._busy = false; });
  }
  _paint() {
    if (!this._c || !this._hass) return;
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
      this._root.innerHTML = `<style>:host { display: block; }
        .card { position: relative; border-radius: 16px; border: 1px solid rgba(255,255,255,0.10); padding: 10px 12px 8px; background: var(--ha-card-background, var(--card-background-color)); }
        .title { font-size: 12px; font-weight: 700; letter-spacing: .5px; color: var(--secondary-text-color); margin-bottom: 2px; }
        .tip { min-height: 18px; font-size: 12px; font-weight: 600; color: var(--primary-text-color); margin-bottom: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .plot { position: relative; display: flex; align-items: flex-end; gap: var(--gap, 6px); height: 132px; }
        .col { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; justify-content: flex-end; align-items: stretch; height: 100%; cursor: pointer; -webkit-tap-highlight-color: transparent; }
        .col.sel .bar { filter: brightness(1.35); }
                .vv { position: absolute; transform: translateX(-50%); font-size: 10px; line-height: 12px; color: var(--secondary-text-color); white-space: nowrap; pointer-events: none; }
        .vv.sel { color: var(--primary-text-color); }
        .bar { display: flex; flex-direction: column; justify-content: flex-end; }
        .bar i { display: block; width: 100%; }
        .fees { background: rgba(120,144,156,0.55); border-radius: 4px 4px 0 0; }
        .energy { background: rgb(var(--acc)); }
        .energy.top { border-radius: 4px 4px 0 0; }
        .part { outline: 1px dashed rgba(255,255,255,0.45); outline-offset: -1px; }
        .labels { position: relative; height: 14px; margin-top: 4px; }
        .labels span { position: absolute; transform: translateX(-50%); font-size: 10px; line-height: 14px; color: var(--secondary-text-color); white-space: nowrap; }
        .legend { display: flex; gap: 12px; margin-top: 8px; font-size: 11px; color: var(--secondary-text-color); }
        .legend b { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px; }
        .empty { padding: 24px 0; text-align: center; color: var(--secondary-text-color); font-size: 13px; }</style><div class="card"></div>`;
      const card = this._root.querySelector(".card");
      const colOf = (ev) => { const x = ev.target.closest && ev.target.closest(".col"); return x ? Number(x.dataset.i) : null; };
      // a mouse shows the bar under it; a tap (touch, pen or click) selects it and a second tap on it, or a tap elsewhere, lets go
      card.addEventListener("pointerover", (ev) => { if (ev.pointerType === "mouse") { const i = colOf(ev); if (i !== null && i !== this._sel) { this._sel = i; this._hover = true; this._paint(); } } });
      card.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "mouse" && this._hover && this._sel !== null) { this._sel = null; this._paint(); } });
      card.addEventListener("click", (ev) => { const i = colOf(ev); if (i === null) return; this._hover = false; this._sel = this._sel === i ? null : i; this._paint(); });
      card.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { const i = colOf(ev); if (i !== null) { ev.preventDefault(); this._hover = false; this._sel = this._sel === i ? null : i; this._paint(); } } });
    }
    const c = this._c, d = this._data, loc = this._hass.locale || {}, lang = loc.language || "en";
    const num = (v, dg) => fmtNum(v, dg, lang, loc.number_format);
    this._root.host.style.setProperty("--acc", c.accent || "255,167,38");
    const t = c.texts || {}, metric = c.metric || "cost";
    const unit = metric === "power" ? (t.kw || "kW") : metric === "price" ? (t.cprice || "c/kWh") : (c.unit || "");
    const val = (b) => (metric === "power" ? b.avg_kw : metric === "price" ? b.avg_price : metric === "kwh" ? b.kwh : b.cost);
    let bars = (d && d.bars) || [];
    while (bars.length > 1 && !bars[0].quarters) bars = bars.slice(1);
    let html;
    if (!bars.length || bars.every((b) => !b.quarters)) html = `<div class="empty">${esc(t.empty || "")}</div>`;
    else {
      const max = Math.max(...bars.map((b) => val(b) || 0), 1e-9), plot = 84;
      const when = (b) => {
        const day = new Date(b.start + "T12:00:00");
        if (c.period === "month") return day.toLocaleDateString(lang, { month: "long", year: "numeric" });
        if (c.period === "week") return `${dayMonth(day, loc, lang)}–${dayMonth(new Date(b.end + "T12:00:00"), loc, lang)}`;
        return day.toLocaleDateString(lang, { weekday: "short" }) + " " + dayMonth(day, loc, lang);
      };
      const label = (b) => {
        const day = new Date(b.start + "T12:00:00");
        if (c.period === "month") return day.toLocaleDateString(lang, { month: "short" });
        if (c.period === "week") return dayMonth(day, loc, lang);
        return day.toLocaleDateString(lang, { day: "numeric" });
      };
      const dg = metric === "cost" ? 2 : metric === "power" ? 2 : 1;
      const tip = (b) => (val(b) === null || val(b) === undefined ? `${when(b)}: –` : `${when(b)}: ${num(val(b), dg)} ${unit}${metric === "kwh" ? "" : ` · ${num(b.kwh, 1)} kWh`}`);
      const anyFees = metric === "cost" && bars.some((b) => b.fees > 0);
      // the card's inner width: labels and values are placed by pixel so none is cut; only as many labels as fit are shown
      const n = bars.length, inner = Math.max(200, (this.getBoundingClientRect().width || 340) - 26), gap = n > 24 ? 1 : n > 12 ? 3 : 6;
      const slot = (inner - gap * (n - 1)) / n, cx = (i) => i * (slot + gap) + slot / 2;
      const textW = (txt) => String(txt).length * 5.6 + 4;
      const place = (items, x0) => {                // [{i, txt}] left to right: those that do not collide with the one before
        const kept = []; let edge = -Infinity;
        for (const it of items) {
          const w = textW(it.txt), x = Math.min(inner - w / 2, Math.max(w / 2, cx(it.i)));
          if (x - w / 2 >= edge + (x0 || 4)) { kept.push({ ...it, x }); edge = x + w / 2; }
        }
        return kept;
      };
      let cand = bars.map((b, i) => ({ i, txt: label(b) }));
      if (c.period === "week" && slot < 34 && n > 16) {       // a year of weeks: the month names, where a month begins (a few weeks keep a date each, as many as fit)
        const thursday = (b) => new Date(new Date(b.start + "T12:00:00").getTime() + 3 * 864e5);       // a week belongs to the month most of its days are in
        cand = bars.map((b, i) => ({ i, txt: thursday(b).toLocaleDateString(lang, { month: "short" }), m: thursday(b).getFullYear() * 100 + thursday(b).getMonth() }))
          .filter((x, k, all) => k === 0 || x.m !== all[k - 1].m);
      }
      // One rule for the labels: every bar has one when they all fit; else every k-th bar, counted back from the newest (k the smallest
      // step at which no two collide). A year of weeks says the month names instead (see above).
      let labelsHtml;
      if (cand.length === n && !(c.period === "week" && slot < 34 && n > 16)) {
        let k = 1;
        const clash = (step) => { for (let i = n - 1; i - step >= 0; i -= step) { const a = textW(cand[i].txt), b = textW(cand[i - step].txt); if (cx(i) - cx(i - step) < (a + b) / 2 + 4) return true; } return false; };
        while (k < n && clash(k)) k++;
        const keep = []; for (let i = n - 1; i >= 0; i -= k) keep.unshift(i);
        labelsHtml = keep.map((i) => { const w = textW(cand[i].txt), x = Math.min(inner - w / 2, Math.max(w / 2, cx(i))); return `<span style="left:${x.toFixed(1)}px">${esc(cand[i].txt)}</span>`; }).join("");
      } else labelsHtml = place(cand).map((x) => `<span style="left:${x.x.toFixed(1)}px">${esc(x.txt)}</span>`).join("");
      // One rule for the values: all of them when they all fit above the bars, with as many decimals as still fit (one, or whole
      // numbers when that is what fits); none only when not even whole numbers fit (the bar you touch shows its value above).
      const textFor = (b, d) => num(val(b) || 0, (val(b) || 0) >= 100 ? 0 : d);
      let decimals = 1;
      while (decimals > 0 && slot < Math.max(...bars.map((b) => textW(textFor(b, decimals)))) + 2) decimals--;
      const valTxt = (b) => textFor(b, decimals);
      const hOf = (b) => Math.max((val(b) || 0) > 0 ? 2 : 0, ((val(b) || 0) / max) * plot);
      const fitAll = slot >= Math.max(...bars.map((b) => textW(valTxt(b)))) + 2;
      const shown = fitAll ? bars.map((b, i) => ((val(b) || 0) > 0 ? i : -1)).filter((i) => i >= 0) : [];
      const valsHtml = shown.map((i) => { const w = textW(valTxt(bars[i])), x = Math.min(inner - w / 2, Math.max(w / 2, cx(i)));
        return `<div class="vv${this._sel === i ? " sel" : ""}" style="left:${x.toFixed(1)}px; bottom:calc(${hOf(bars[i]).toFixed(1)}% + 2px)">${esc(valTxt(bars[i]))}</div>`; }).join("");
      const cols = bars.map((b, i) => {
        const v = val(b) || 0, h = Math.max(v > 0 ? 2 : 0, (v / max) * plot), fh = metric === "cost" && b.cost > 0 ? (b.fees / b.cost) * h : 0;
        return `<div class="col${this._sel === i ? " sel" : ""}" data-i="${i}" role="button" tabindex="0" aria-label="${esc(tip(b))}">
          <div class="bar${b.partial ? " part" : ""}" style="height:${h}%"><i class="fees" style="height:${fh}%"></i><i class="energy${fh ? "" : " top"}" style="height:${h - fh}%; flex: 1 1 auto"></i></div></div>`;
      }).join("");
      const sel = this._sel !== null && bars[this._sel] ? tip(bars[this._sel]) : "";
      html = `${c.title ? `<div class="title">${esc(c.title)}</div>` : ""}<div class="tip">${esc(sel)}</div><div class="plot" style="--gap:${gap}px">${cols}${valsHtml}</div><div class="labels">${labelsHtml}</div>
        <div class="legend">${anyFees ? `<span><b style="background:rgba(120,144,156,0.8)"></b>${esc(t.fees || "")}</span>` : ""}<span>${esc(unit)}</span></div>`;
    }
    const box = this._root.querySelector(".card");
    if (box.dataset.h === html) return;
    box.dataset.h = html; box.innerHTML = html;
  }
}
if (!customElements.get(BARS_TAG)) customElements.define(BARS_TAG, CozifyBarsCard);

// The power and the price of the last 24 hours or 7 days, one point per quarter hour, from the record the integration keeps.
// Where the record does not cover the window (or does not answer) the chart of the sensors' statistics is shown instead.
class CozifySeriesCard extends HTMLElement {
  setConfig(config) { this._c = config; this._data = null; this._fb = null; this._at = 0; this._load(true); this._paint(); }
  set hass(hass) {
    this._hass = hass; this._load(false); this._paint();
    if (this._fb) this._fb.hass = hass;
  }
  getCardSize() { return 5; }
  _load(force) {
    const h = this._hass, c = this._c, now = Date.now();
    if (!h || !c || this._busy) return;
    if (!force && this._at && now - this._at < 60000) return;
    this._busy = true; this._at = now;
    h.callWS({ type: `${DOMAIN}/han_cost_series`, entry_id: c.entry_id, hours: c.hours })
      .then((r) => { this._data = r; this._busy = false; this._paint(); }, () => { this._data = { rows: [], covers: false }; this._busy = false; this._paint(); });
  }
  async _fallback() {
    if (this._fb || this._fbBusy || this._fbFailed) return;
    this._fbBusy = true;
    try {
      const helpers = await window.loadCardHelpers();
      this._fb = helpers.createCardElement(this._c.fallback);
      this._fb.hass = this._hass;
    } catch (e) { this._fbFailed = true; }          // the chart stays empty
    this._fbBusy = false;
    this._paint();
  }
  _paint() {
    if (!this._c || !this._hass || !this._data) return;
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
      this._root.innerHTML = `<style>:host { display: block; }
        .card { border-radius: 16px; border: 1px solid rgba(255,255,255,0.10); padding: 10px 12px 8px; background: var(--ha-card-background, var(--card-background-color)); }
        .title { font-size: 12px; font-weight: 700; letter-spacing: .5px; color: var(--secondary-text-color); }
        .tip { min-height: 18px; font-size: 12px; font-weight: 600; color: var(--primary-text-color); margin: 2px 0 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        svg { display: block; touch-action: pan-y; max-width: 100%; }
        .legend { display: flex; gap: 12px; margin-top: 4px; font-size: 11px; color: var(--secondary-text-color); }
        .legend b { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px; }
        .fb { display: block; }</style><div class="card"></div><div class="fb"></div>`;
    }
    const card = this._root.querySelector(".card"), fb = this._root.querySelector(".fb");
    const rows = (this._data.rows || []).filter((r) => r[0] + 900 <= Date.now() / 1000);       // not the quarter that is still running: it holds a few minutes only
    if (!this._data.covers || rows.length < 4) {                          // the record does not reach back far enough: the statistics
      card.style.display = "none"; fb.style.display = "block";
      this._fallback();
      if (this._fb && !fb.contains(this._fb)) fb.replaceChildren(this._fb);
      return;
    }
    fb.style.display = "none"; card.style.display = "block";
    const c = this._c, t = c.texts || {}, loc = this._hass.locale || {}, lang = loc.language || "en";
    const num = (v, dg) => fmtNum(v, dg, lang, loc.number_format);
    const clock = loc.time_format === "12" ? { hour12: true } : loc.time_format === "24" ? { hour12: false } : {};       // as the Home Assistant frontend does
    const W = Math.max(240, Math.round(this.getBoundingClientRect().width || 340)), H = 190, L = 34, R = c.price ? 38 : 8, T = 8, B = 22, pw = W - L - R, ph = H - T - B;
    const t0 = rows[0][0], t1 = rows[rows.length - 1][0] + 900, span = Math.max(1, t1 - t0);
    const maxKw = Math.max(0.5, ...rows.map((r) => r[1])), prices = rows.map((r) => r[2]).filter((v) => v !== null);
    const maxP = Math.max(1, ...prices), minP = Math.min(0, ...prices);
    const X = (ts) => L + ((ts - t0) / span) * pw;
    const Yk = (v) => T + ph - (v / maxKw) * ph;
    const Yp = (v) => T + ph - ((v - minP) / (maxP - minP)) * ph;
    let kw = "", price = "", area = "";
    rows.forEach((r, i) => {
      kw += `${i ? "L" : "M"}${X(r[0]).toFixed(1)},${Yk(r[1]).toFixed(1)}`;
      if (r[2] !== null) price += `${price ? "L" : "M"}${X(r[0]).toFixed(1)},${Yp(r[2]).toFixed(1)}L${X(r[0] + 900).toFixed(1)},${Yp(r[2]).toFixed(1)}`;
    });
    area = `${kw}L${X(rows[rows.length - 1][0]).toFixed(1)},${T + ph}L${X(t0).toFixed(1)},${T + ph}Z`;
    const ticks = [];
    const stepH = c.hours > 24 ? 24 : 6;
    for (let ts = Math.ceil(t0 / (stepH * 3600)) * stepH * 3600; ts < t1; ts += stepH * 3600) {
      const d = new Date(ts * 1000);
      ticks.push(`<text x="${X(ts).toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="10" fill="var(--secondary-text-color)">${c.hours > 24 ? d.toLocaleDateString(lang, { weekday: "short" }) : d.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit", ...clock })}</text>`);
    }
    const grid = [0, 0.5, 1].map((f) => `<line x1="${L}" x2="${W - R}" y1="${(T + ph - f * ph).toFixed(1)}" y2="${(T + ph - f * ph).toFixed(1)}" stroke="rgba(255,255,255,0.08)"/>`
      + `<text x="${L - 4}" y="${(T + ph - f * ph + 3).toFixed(1)}" text-anchor="end" font-size="10" fill="var(--secondary-text-color)">${num(maxKw * f, maxKw < 10 ? 1 : 0)}</text>`
      + (c.price ? `<text x="${W - R + 4}" y="${(T + ph - f * ph + 3).toFixed(1)}" font-size="10" fill="var(--secondary-text-color)">${num(minP + (maxP - minP) * f, maxP - minP < 10 ? 1 : 0)}</text>` : "")).join("");
    const sel = this._sel !== undefined && rows[this._sel] ? rows[this._sel] : null;
    const mark = sel ? `<line x1="${X(sel[0]).toFixed(1)}" x2="${X(sel[0]).toFixed(1)}" y1="${T}" y2="${T + ph}" stroke="rgba(255,255,255,0.55)" stroke-dasharray="3 3"/>` : "";
    const tip = sel ? `${new Date(sel[0] * 1000).toLocaleString(lang, { weekday: "short", hour: "2-digit", minute: "2-digit", ...clock })}: ${num(sel[1], 2)} ${t.kw || "kW"}${sel[2] !== null && c.price ? ` · ${num(sel[2], 1)} ${t.cprice || "c/kWh"}` : ""}` : "";
    const html = `<div class="title">${esc(c.title || "")}</div><div class="tip">${esc(tip)}</div>
      <svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">
        <defs><linearGradient id="g" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="rgb(255,167,38)" stop-opacity="0.35"/><stop offset="1" stop-color="rgb(255,167,38)" stop-opacity="0"/></linearGradient></defs>
        ${grid}<path d="${area}" fill="url(#g)"/><path d="${kw}" fill="none" stroke="rgb(255,167,38)" stroke-width="1.8" stroke-linejoin="round" style="filter: drop-shadow(0 0 3px rgba(255,167,38,0.6))"/>
        ${c.price ? `<path d="${price}" fill="none" stroke="rgb(${PRICE_RGB})" stroke-width="1.6" stroke-linejoin="round"/>` : ""}${mark}${ticks.join("")}</svg>
      <div class="legend"><span><b style="background:rgb(255,167,38)"></b>${esc(t.kw || "kW")}</span>${c.price ? `<span><b style="background:rgb(${PRICE_RGB})"></b>${esc(t.cprice || "c/kWh")}</span>` : ""}</div>`;
    if (card.dataset.h !== html) {
      card.dataset.h = html; card.innerHTML = html;
      const svg = card.querySelector("svg");
      const pick = (ev) => {
        const box = svg.getBoundingClientRect(), x = ((ev.clientX - box.left) / box.width) * W;
        const ts = t0 + ((x - L) / pw) * span;
        let best = 0;
        rows.forEach((r, i) => { if (Math.abs(r[0] + 450 - ts) < Math.abs(rows[best][0] + 450 - ts)) best = i; });
        if (this._sel !== best) { this._sel = best; this._paint(); }
      };
      svg.addEventListener("pointermove", pick);
      svg.addEventListener("pointerdown", pick);
      svg.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "mouse" && this._sel !== undefined) { this._sel = undefined; this._paint(); } });
    }
  }
}
if (!customElements.get(SERIES_TAG)) customElements.define(SERIES_TAG, CozifySeriesCard);


const earlier = customElements.get(`ll-strategy-dashboard-${TYPE}`);
if (earlier && earlier !== CozifyHanDashboardStrategy) {
  // The Cozify HAN integration (cozify_han), installed beside this one while its HAN moves here, defined the
  // same dashboard type first; a type is defined once. This one answers for it once it has a HAN of its own,
  // and the earlier one keeps answering for a HAN that has not moved yet.
  const theirs = { generate: earlier.generate.bind(earlier), getConfigElement: earlier.getConfigElement.bind(earlier) };
  const editorTag = customElements.get(`${TYPE}-strategy-editor`) ? `${TYPE}-strategy-editor-cozify` : `${TYPE}-strategy-editor`;
  if (!customElements.get(editorTag)) customElements.define(editorTag, CozifyHanStrategyEditor);
  earlier.generate = async (config, hass) => ((await showsHere(config, hass))
    ? CozifyHanDashboardStrategy.generate(config, hass) : theirs.generate(config, hass));
  earlier.getConfigElement = async () => (ownMeters ? document.createElement(editorTag) : theirs.getConfigElement());
  // the same for the question "generate again?": this page's rule for a HAN that is here, the earlier integration's (or Home
  // Assistant's own rule for a strategy without one) otherwise
  const theirRule = earlier.shouldRegenerate ? earlier.shouldRegenerate.bind(earlier) : registryObjectsChanged;
  earlier.shouldRegenerate = (config, oldHass, newHass) => (ownMeters
    ? CozifyHanDashboardStrategy.shouldRegenerate(config, oldHass, newHass) : theirRule(config, oldHass, newHass));
} else if (!earlier) {
  customElements.define(`ll-strategy-dashboard-${TYPE}`, CozifyHanDashboardStrategy);
  customElements.define(`${TYPE}-strategy-editor`, CozifyHanStrategyEditor);
  window.customStrategies = window.customStrategies || [];
  window.customStrategies.push({
    type: TYPE,
    strategyType: "dashboard",
    name: "Cozify HAN" + " (dev)",
    description: T(lang(document.querySelector("home-assistant")?.hass), "strategy_desc"),
    documentationURL: "https://github.com/cozify/han-home-assistant",
  });
}
