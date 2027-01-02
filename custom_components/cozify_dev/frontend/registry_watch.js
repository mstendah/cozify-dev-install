// When does a generated dashboard have to be made again?
//
// Home Assistant asks a strategy, on every update of `hass`, whether its dashboard must be generated again (the static method
// shouldRegenerate(config, oldHass, newHass) of the class that is registered for the strategy). A strategy without that
// method is generated again whenever the registry objects (hass.entities, devices, areas, floors) change, and one device of
// any integration that changes a field (a router's via_device_id, once a minute) then redraws the page: it jumps to the top
// and open dialogs close. This function answers "true" only when something the dashboard depends on has changed.
//
// rule (see usedBy): { platforms, entities, devices, areaIds, areaNames }. Shared by the Cozify HAN and HUB dashboards.

// the fields of a registry entry that the generated page depends on
const ENTITY_FIELDS = ["entity_id", "device_id", "area_id", "hidden", "entity_category", "name", "platform", "translation_key", "labels"];
const DEVICE_FIELDS = ["name", "name_by_user", "area_id", "manufacturer", "model", "disabled_by"];
const AREA_FIELDS = ["name", "icon", "floor_id"];
const FLOOR_FIELDS = ["name", "icon", "level"];

const same = (a, b) => (a === b) || (Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((x, i) => x === b[i]));
const differs = (o, n, fields) => fields.some((f) => !same(o[f], n[f]));
const language = (h) => (h && ((h.locale && h.locale.language) || h.language)) || "";
const has = (set, id) => !!set && (set instanceof Set ? set.has(id) : set.includes(id));

// What a generated page used, for the rule: entity ids and device ids as the websocket command of the integration gave them,
// the names of the rooms it showed, and the ids of the rooms that those entities and devices are in (from hass now).
export function usedBy(hass, { platforms = [], entities = [], devices = [], areaNames = [] } = {}) {
  const ents = new Set(entities.filter(Boolean)), devs = new Set(devices.filter(Boolean)), areaIds = new Set();
  const E = (hass && hass.entities) || {}, D = (hass && hass.devices) || {};
  for (const id of ents) {
    const e = E[id];
    if (!e) continue;
    if (e.device_id) devs.add(e.device_id);
    if (e.area_id) areaIds.add(e.area_id);
  }
  for (const id of devs) if (D[id] && D[id].area_id) areaIds.add(D[id].area_id);
  return { platforms: [...platforms], entities: ents, devices: devs, areaIds, areaNames: new Set(areaNames.filter(Boolean)) };
}

// true: generate again. Cheap first: equal references (nothing changed) answer at once, and only entries whose reference
// changed are compared. Missing parts of hass never throw: what cannot be compared is not a change.
export function registryChanged(oldHass, newHass, rule) {
  try {
    if (!oldHass || !newHass || oldHass === newHass) return false;
    const r = rule || {};
    if (language(oldHass) !== language(newHass)) return true;

    const oldE = oldHass.entities, newE = newHass.entities;
    if (oldE && newE && oldE !== newE) {
      const own = (id, entry) => has(r.entities, id) || (!!entry && (r.platforms || []).includes(entry.platform));
      for (const id in newE) {
        const n = newE[id], o = oldE[id];
        if (o === n || !own(id, n)) continue;
        if (!o || differs(o, n, ENTITY_FIELDS)) return true;       // added, or a field of it changed
      }
      for (const id in oldE) if (!(id in newE) && own(id, oldE[id])) return true;    // removed
    }

    const oldD = oldHass.devices, newD = newHass.devices;
    if (oldD && newD && oldD !== newD) {
      for (const id of r.devices || []) {
        const o = oldD[id], n = newD[id];
        if (o === n) continue;
        if (!o || !n || differs(o, n, DEVICE_FIELDS)) return true;
      }
    }

    const oldA = oldHass.areas, newA = newHass.areas;
    const usedFloors = new Set();
    if (oldA && newA) {
      const isUsed = (id, a) => has(r.areaIds, id) || (!!a && has(r.areaNames, a.name));
      for (const id in newA) {
        const n = newA[id], o = oldA[id];
        const used = isUsed(id, n) || (!!o && isUsed(id, o));
        if (!used) continue;
        if (n.floor_id) usedFloors.add(n.floor_id);
        if (o && o.floor_id) usedFloors.add(o.floor_id);
        if (o !== n && (!o || differs(o, n, AREA_FIELDS))) return true;   // a room renamed, its icon or floor changed, or it appeared
      }
      for (const id in oldA) if (!(id in newA) && isUsed(id, oldA[id])) return true;   // a used room removed
    }

    const oldF = oldHass.floors, newF = newHass.floors;
    if (oldF && newF && oldF !== newF) {
      for (const id of usedFloors) {
        const o = oldF[id], n = newF[id];
        if (o === n) continue;
        if (!o || !n || differs(o, n, FLOOR_FIELDS)) return true;     // a floor of a used room: name, icon or order
      }
    }
    return false;
  } catch (err) {
    return false;     // a check that fails never redraws the page
  }
}

// Switches whose state says how the page was built (view only / control allowed, the advanced pages, the live connection): when
// one really changes between "on" and "off" the page must be made again, because the answer of the integration (and with it the
// page) differs. A switch that is only unavailable for a moment (the integration reloads when it is switched) is not a change, and
// the value it has afterwards is compared with the last real one. `modes` (id -> "on" | "off") is kept by the caller and updated here.
//
// The switch gets its new state only when the integration has been loaded again (it writes no state before the reload), and
// at that moment the entry is still being set up: the answer of the integration to the page that is made then may still be
// incomplete. So after a change the page is made once more SETTLE_MS later, on the next update of hass, when the integration is
// loaded. `now` is the clock (a test passes its own).
export const SETTLE_MS = 5000;
export function modeChanged(newHass, modes, now = Date.now) {
  try {
    const states = newHass && newHass.states;
    if (!states || !modes) return false;
    let changed = false;
    for (const id of Object.keys(modes)) {
      const cur = states[id] && states[id].state;
      if ((cur === "on" || cur === "off") && cur !== modes[id]) { modes[id] = cur; changed = true; }
    }
    if (changed) { modes._settleAt = now() + SETTLE_MS; return true; }
    if (modes._settleAt && now() >= modes._settleAt) { modes._settleAt = 0; return true; }     // the second, settled page
    return false;
  } catch (err) {
    return false;
  }
}

// The modes of the switches in `ids` as they are now (an id that has no real value yet has none: its first real value counts).
// `previous` (the modes of the page made before): a wait for the settled page goes on over the page that is made meanwhile.
export function modesOf(hass, ids, previous) {
  const out = {};
  Object.defineProperty(out, "_settleAt", { value: (previous && previous._settleAt) || 0, writable: true, enumerable: false });
  for (const id of ids) {
    if (!id) continue;
    const s = hass && hass.states && hass.states[id];
    out[id] = s && (s.state === "on" || s.state === "off") ? s.state : "";
  }
  return out;
}

// What Home Assistant does for a strategy without its own rule: any change of a registry object. For the older page that
// answers for a type that an older integration defined first.
export const registryObjectsChanged = (oldHass, newHass) => !!oldHass && !!newHass && (oldHass.entities !== newHass.entities
  || oldHass.devices !== newHass.devices || oldHass.areas !== newHass.areas || oldHass.floors !== newHass.floors);
