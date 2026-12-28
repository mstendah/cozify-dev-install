// The cost view: shared building blocks for cost tabs in the dashboard strategy.
//
// Order of the tab (always the same):
//   1. heading  2. period selector  3. total card  4. current state (gauges, tiles)
//   5. charts that follow the selector  6. history tables last
//
// Texts: everything shown is English by default. `texts` (optional, to costView or to each
// function) replaces the shown texts, so the same tab works in every language:
//   { options: {today: "Today", ...},       the buttons' text (the option VALUES never change)
//     titles:  {today: "TODAY", ...},       the total card's title per period
//     suffix:  {today: "today", ...},       the end of the chart titles per period
//     collecting: "collecting history",     the line under the value while it is missing
//     history: "History",                   the heading above the history
//     comma: "." }                          the decimal separator
//
// Needs custom:button-card and custom:apexcharts-card. Without them the strategy falls back to
// built-in cards (tile + statistics-graph) in the same order.

// The options of the period select: the same keys the period sensors end with.
export const PERIODS = ["today", "24h", "7d", "month", "year"];

const PERIOD_TITLES = {
  today: "TODAY",
  "24h": "LAST 24 H",
  "7d": "LAST 7 DAYS",
  month: "THIS MONTH",
  year: "THIS YEAR",
};

const TITLE_SUFFIX = {
  today: "today", "24h": "24 h", "7d": "7 d", month: "month", year: "year",
};

// Time settings for apexcharts per period.
//   live  = power, price and the like at a fine resolution
//   daily = one bar per day (today, 24 h and 7 d all show 7 days)
//   event = one bar per event (a charging session, for example)
export const SPANS = {
  live: {
    today: { graph_span: "24h", span: { start: "day" }, group: { duration: "5min", func: "avg" } },
    "24h": { graph_span: "24h", group: { duration: "5min", func: "avg" } },
    "7d": { graph_span: "7d", group: { duration: "1h", func: "avg" } },
    month: { graph_span: "31d", span: { start: "month" }, statistics: { type: "mean", period: "hour", align: "middle" } },
    year: { graph_span: "60d", span: { end: "day", offset: "+1d" }, statistics: { type: "mean", period: "day", align: "middle" } },
  },
  daily: {
    today: { graph_span: "7d", span: { end: "day", offset: "+1d" }, suffix: "7d" },
    "24h": { graph_span: "7d", span: { end: "day", offset: "+1d" }, suffix: "7d" },
    "7d": { graph_span: "7d", span: { end: "day", offset: "+1d" } },
    month: { graph_span: "31d", span: { start: "month" } },
    year: { graph_span: "366d", span: { start: "year" } },
  },
  event: {
    today: { graph_span: "24h", span: { start: "day" } },
    "24h": { graph_span: "24h" },
    "7d": { graph_span: "7d", span: { end: "day", offset: "+1d" } },
    month: { graph_span: "31d", span: { start: "month" } },
    year: { graph_span: "366d", span: { start: "year" } },
  },
};

// 1. The period selector: small flat chips, left aligned (the same look as the period chips of the Energy dashboard).
// periodEntity is a select or input_select with the options in PERIODS. texts.chipsType is the card type of the chips
// (a custom element of the dashboard: it marks the current option and calls select_option).
export function periodSelector(periodEntity, texts = {}) {
  return {
    type: texts.chipsType,
    entity: periodEntity,
    items: PERIODS.map((option) => ({ label: (texts.options || {})[option] || option, option })),
    grid_options: { columns: "full", rows: "auto" },
  };
}

// 2. The total card: one big number for the chosen period.
//   title    e.g. "TOTAL COST"
//   values   { today: "sensor.x_today", "24h": ..., "7d": ..., month: ..., year: ... }
//   unit     e.g. "€"
//   subs     optional: the same keys, sensors whose state is the line under the value (e.g. kWh)
//   subUnit  the unit of that line
export function heroCard({ periodEntity, title, values, unit = "€", subs = null, subUnit = "kWh", texts = {} }) {
  const v = JSON.stringify(values);
  const s = JSON.stringify(subs || {});
  const t = JSON.stringify({ ...PERIOD_TITLES, ...(texts.titles || {}) });
  const comma = texts.comma || ",";
  // texts.fmtJs: a JavaScript expression (value, digits) => text in the user's number format; without it a plain format
  const N = texts.fmtJs || `((v, d) => Number(v).toFixed(d).replace('.', '${comma}'))`;
  const collecting = texts.collecting || "collecting history";
  const since = texts.since || "Counting from {0}";
  const missing = texts.missing || "Some hours are missing";
  return {
    type: "custom:button-card",
    entity: periodEntity,
    show_icon: false,
    show_label: true,
    show_state: false,
    tap_action: { action: "none" },
    triggers_update: [periodEntity, ...Object.values(values), ...Object.values(subs || {})],
    name: `[[[ const t=${t}; return '${title} · '+t[entity.state]; ]]]`,
    label: `[[[ const e=${v}[entity.state]; const x=parseFloat((states[e]||{}).state); return isNaN(x)?'–':${N}(x,2)+' ${unit}'; ]]]`,
    custom_fields: {
      // A sensor can have the attribute partial: true (its window is not full yet); the line under says so.
      // The sensors of a month or a year say when the adding up began (attribute since) and whether the period is whole
      // (partial): then the line says "Counting from 7 Dec"; a 24 hour or 7 day window that has no history for all of it says
      // "collecting history".
      sub: `[[[ const e=${s}[entity.state]; const c=${v}[entity.state]; const ca=((states[c]||{}).attributes||{}), ea=((states[e]||{}).attributes||{}); const part=ca.partial||ea.partial; const miss=ca.missing_hours||ea.missing_hours; const long=entity.state==='month'||entity.state==='year'; const d=ca.since?new Date(ca.since+'T12:00:00'):null; const sinceTxt=(part&&long&&d&&!isNaN(d))?'${since}'.replace('{0}', d.toLocaleDateString(((typeof hass!=='undefined'&&hass&&hass.locale)||{}).language||undefined,{day:'numeric',month:'short'})):''; const note=miss?'${missing}':(sinceTxt||(part?'${collecting}':'')); if(!e) return note; const x=parseFloat((states[e]||{}).state); return isNaN(x)?'${collecting}':${N}(x,1)+' ${subUnit}'+(note?' · '+note:''); ]]]`,
    },
    styles: {
      grid: [
        { "grid-template-areas": '"n" "l" "sub"' },
        { "grid-template-columns": "1fr" },
        { "grid-template-rows": "auto auto auto" },
        { "row-gap": "2px" },
      ],
      card: [
        { padding: "14px 12px" },
        { "border-radius": "18px" },
        { background: "var(--ha-card-background, var(--card-background-color))" },
        { border: "1px solid rgba(255,213,79,0.55)" },
      ],
      name: [{ "font-size": "12px" }, { "font-weight": "700" }, { "letter-spacing": "1.5px" }, { color: "var(--secondary-text-color)" }],
      label: [{ "font-size": "34px" }, { "font-weight": "700" }, { color: "#ffd54f" }],
      custom_fields: { sub: [{ "font-size": "12px" }, { color: "rgba(255,255,255,0.7)" }, { "text-align": "center" }] },
    },
  };
}

// 5. A chart that follows the selector: five conditional cards, one per period.
//   kind    "live" | "daily" | "event" (see SPANS)
//   title   the chart's title without the period
//   chart   apexcharts configuration without graph_span and span
//           (series, yaxis, apex_config). For kind "live", group_by or statistics is added to
//           each series.
//   chart.overrides  optional { month: [cards], year: [cards] } or a function(card) -> [cards] for a period: cards shown instead of the chart for that period (for a
//                    period the statistics of the sensors do not cover, but our own record does)
//   chart.title_extra optional { month: " · from 5 Nov", ... }: added to the title of the chart for that period
export function periodCharts({ periodEntity, kind, title, chart: whole, texts = {} }) {
  const suffix = { ...TITLE_SUFFIX, ...(texts.suffix || {}) };
  const { overrides = {}, title_extra: extra = {}, ...chart } = whole;
  return PERIODS.flatMap((period) => {
    if (overrides[period] === null) return [];            // no chart for this period (it is shown elsewhere)
    return [one(period)];
  });
  function one(period) {
    if (Array.isArray(overrides[period])) {
      return { type: "conditional", conditions: [{ condition: "state", entity: periodEntity, state: period }],
        card: { type: "vertical-stack", cards: overrides[period] } };
    }
    const p = SPANS[kind][period];
    const card = {
      type: "custom:apexcharts-card",
      ...chart,
      graph_span: p.graph_span,
      header: { show: true, show_states: false, title: `${title} · ${(p.suffix && suffix[p.suffix]) || p.suffix || suffix[period]}${extra[period] || ""}` },
    };
    if (p.span) card.span = p.span;
    if (kind === "live") {
      card.series = chart.series.map((one) => {
        const out = { ...one };
        if (p.statistics) out.statistics = p.statistics;
        else if (!out.curve || out.curve !== "stepline") out.group_by = p.group;
        return out;
      });
    }
    if (typeof overrides[period] === "function") {         // a card of our own that falls back to this chart
      return { type: "conditional", conditions: [{ condition: "state", entity: periodEntity, state: period }],
        card: { type: "vertical-stack", cards: overrides[period](card) } };
    }
    // The chart sits in a vertical-stack: an apexcharts card directly in a conditional card
    // sometimes stays "loading" when the condition turns true (the card is taken out of the page
    // and put back while it fetches data). Inside a stack it restarts properly.
    return {
      type: "conditional",
      conditions: [{ condition: "state", entity: periodEntity, state: period }],
      card: { type: "vertical-stack", cards: [card] },
    };
  }
}

// The whole tab in the standard order. Each part is a list of cards.
export function costView({ title = "Cost", path = "cost", icon = "mdi:cash-multiple",
  periodEntity, hero, now = [], charts = [], chartsHeading = "Consumption and price", shortHeading = null, history = [], historyGroups = null, texts = {} }) {
  const sections = [{
    type: "grid",
    cards: [
      { type: "heading", heading: title, heading_style: "title", icon },
      periodSelector(periodEntity, texts),
      heroCard({ periodEntity, texts, ...hero }),
      ...now,
    ],
  }];
  if (charts.length) {
    sections.push({
      type: "grid",
      cards: [
        // shortHeading: { text, periods }: that heading for those periods (no price chart there), chartsHeading for the others
        ...(shortHeading ? [
          { type: "conditional", conditions: [{ condition: "or", conditions: shortHeading.periods.map((p) => ({ condition: "state", entity: periodEntity, state: p })) }],
            card: { type: "heading", heading: shortHeading.text, heading_style: "title", icon: "mdi:chart-line" } },
          { type: "conditional", conditions: [{ condition: "and", conditions: shortHeading.periods.map((p) => ({ condition: "state", entity: periodEntity, state_not: p })) }],
            card: { type: "heading", heading: chartsHeading, heading_style: "title", icon: "mdi:chart-line" } }]
          : [{ type: "heading", heading: chartsHeading, heading_style: "title", icon: "mdi:chart-line" }]),
        ...charts.flatMap((c) => periodCharts({ periodEntity, texts, ...c })),
      ],
    });
  }
  if (historyGroups) {
    // two groups of history cards: each is a section of its own, so on a wide screen the first is under the total (left) and the
    // second under the charts (right), and on a phone they follow in this order
    const [first, second] = historyGroups;
    if (first.length) sections.push({ type: "grid", cards: [{ type: "heading", heading: texts.history || "History", heading_style: "title", icon: "mdi:history" }, ...first] });
    if (second.length) sections.push({ type: "grid", cards: second });
  } else if (history.length) {
    sections.push({
      type: "grid",
      cards: [{ type: "heading", heading: texts.history || "History", heading_style: "title", icon: "mdi:history" }, ...history],
    });
  }
  return { title, path, icon, type: "sections", max_columns: 2, sections };
}
