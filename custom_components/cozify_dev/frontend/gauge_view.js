// The Power and Price gauges, shared by the Cozify Energy and Cozify HAN dashboards (like cost_view.js, loaded with the
// strategy's own "?v=" so that a browser never keeps an old copy): one semicircle as a flat panel, all zones dimmed, the lit
// part in the zone colour, no glow; the price in the user's currency; the top of the power scale from the main fuse.
// The panel and the sizing helper belong to the dashboard that draws it, so they are handed in.
export const GAUGE_H = 124;
// Every hero card has the same fixed height on every width.
export const heroBox = (card) => { card.styles.card.push({ height: GAUGE_H + "px" }, { "min-height": GAUGE_H + "px" }, { "box-sizing": "border-box" }, { padding: "10px 8px" }, { overflow: "hidden" }); return card; };
export const HERO_INNER = `display:flex;flex-direction:column;align-items:center;justify-content:center;height:${GAUGE_H - 20}px;text-align:center;`;
// subJs (HAN only): a small line under the label; the arc is then a little smaller so that all lines fit the fixed height.
// arcPx (HAN only): the arc's width in px, the same for gauges with and without that line, so that gauges side by side show
// arcs of one size at one height (the content then starts at the top instead of being centred). Without it nothing changes.
export const makeLuxGauge = ({ luxPanel, sized }) => function luxGauge({ entity, update, valueJs, max, zones, textJs, label, labelJs, subJs, arcPx }) {
  const zoneJs = `((v) => { if (Number.isNaN(v)) return '144,164,174'; const f = Math.max(0, Math.min(1, v / ${max})); return (${JSON.stringify(zones)}.find((z) => f <= z[0]) || ${JSON.stringify(zones)}.slice(-1)[0])[1]; })`;
  return sized(heroBox(luxPanel({ entity, update, rgbJs: `${zoneJs}(${valueJs})`, htmlJs: `
    const v = ${valueJs}; const zone = ${zoneJs};
    const known = !Number.isNaN(v); const f = known ? Math.max(0, Math.min(1, v / ${max})) : 0; const Z = ${JSON.stringify(zones)};
    const pt = (g) => { const a = Math.PI * (1 - g); return [60 + 50 * Math.cos(a), 58 - 50 * Math.sin(a)]; };
    const arc = (g0, g1) => { const A = pt(g0), B = pt(g1); return 'M' + A[0].toFixed(1) + ' ' + A[1].toFixed(1) + 'A50 50 0 0 1 ' + B[0].toFixed(1) + ' ' + B[1].toFixed(1); };
    let prev = 0, dim = '';
    Z.forEach((z) => { dim += '<path d="' + arc(prev, z[0]) + '" fill="none" stroke="rgb(' + z[1] + ')" stroke-opacity="0.45" stroke-width="9"/>'; prev = z[0]; });
    const c = zone(v), K = pt(f);
    const lit = known && f > 0.005 ? '<path d="' + arc(0, f) + '" fill="none" stroke="rgb(' + c + ')" stroke-width="9" stroke-linecap="round"/>' : '';
    const sub = ${subJs ? `(${subJs})` : "''"};
    const arcW = ${arcPx ? Number(arcPx) : "0"}, inner = '${HERO_INNER}' + (arcW ? 'justify-content:flex-start;' : '');
    return '<div style="' + inner + '"><svg viewBox="0 0 120 66" style="width:100%;max-width:' + (arcW || (sub ? 84 : 104)) + 'px;height:auto;flex:none">' + dim + lit +
      (known ? '<circle cx="' + K[0].toFixed(1) + '" cy="' + K[1].toFixed(1) + '" r="5.5" fill="rgb(' + c + ')" stroke="#fff" stroke-width="1.5"/>' : '') + '</svg>' +
      '<div style="font-size:clamp(13px,4.2vw,19px);font-weight:300;line-height:1.2;margin-top:2px;white-space:nowrap">' + ${textJs} + '</div>' + (arcW ? '<div style="line-height:15px">' + muted(${labelJs || `'${label}'`}) + '</div>' : muted(${labelJs || `'${label}'`})) +
      (sub ? '<div style="margin-top:1px;' + (arcW ? 'line-height:15px' : '') + '">' + muted(sub) + '</div>' : '') + '</div>';` })), 4);
};

// A price as the user's own currency shows it: cents per kWh for euro, öre for Swedish kronor, øre for Danish and
// Norwegian kroner; a price already in a small unit stays as it is; any other currency is the plain amount with its code.
// v, unit, d: what is shown; z: the value for the gauge zones and needle (always "amount x 100", so every currency colours alike).
// Self-contained: its source is also put into the button-card templates.
export function priceInfo(unit, n) {
  const code = String(unit || "").split("/")[0].trim();
  const minor = { c: "c", ct: "c", cent: "c", cents: "c", snt: "c", "öre": "öre", ore: "öre", "øre": "øre" }[code.toLowerCase()];
  if (minor) return { v: n, z: n, unit: minor, d: 1 };
  if (/^(€|eur)$/i.test(code)) return { v: n * 100, z: n * 100, unit: "c", d: 1 };
  if (/^sek$/i.test(code)) return { v: n * 100, z: n * 100, unit: "öre", d: 1 };
  if (/^(dkk|nok)$/i.test(code)) return { v: n * 100, z: n * 100, unit: "øre", d: 1 };
  return { v: n, z: n * 100, unit: code, d: Math.abs(n) < 1 ? 3 : 2 };
}
export const PRICE_JS = (stateJs) => `((s) => { if (!s) return null; const n = parseFloat(s.state); if (Number.isNaN(n)) return null; ` +
  `return (${priceInfo.toString()})(String(s.attributes.unit_of_measurement || ''), n); })(${stateJs})`;

// The top of the power gauge: the main fuse (three phases: 3 x 230 V x fuse A, one phase: 230 V x fuse A), read from the
// state of the fuse entity; a fuse below 10 A is no real main fuse (a Cozify HAN whose fuse size was never set reports 1 A),
// so then the fallback is used.
export function fuseKw(hass, fuseId, phases, fallback) {
  const st = fuseId && hass.states[fuseId];
  const amps = st ? parseFloat(st.state) : NaN;
  return Number.isFinite(amps) && amps >= 10 && amps <= 630 ? Math.round((amps * 230 * (phases >= 3 ? 3 : 1)) / 100) / 10 : fallback;
}
