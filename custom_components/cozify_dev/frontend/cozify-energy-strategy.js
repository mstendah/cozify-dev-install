/*
 * Cozify: a ready-made dashboard for appliance learning.
 *
 * Served by the integration and loaded on every page. From Home Assistant 2026.5
 * it is offered under Community dashboards when adding a dashboard. On older
 * versions use:   strategy:
 *                   type: custom:cozify-dev-energy
 *
 * The first tab shows the appliances recognised from the house meter (whichever
 * meter the entry follows: a Cozify HAN, a Cozify Hub or plain entities), where the
 * electricity went, and the questions about unknown events.
 *
 * Options (Edit dashboard -> the strategy editor, or YAML):
 *   advanced: false   true adds the Learning tab (statistics, metered devices, hints,
 *                     learning from history)
 *   luxury:   true    flat cards when button-card is installed (from the Marketplace);
 *                     built-in cards otherwise
 *   entry_id:         which entry (meter), when there are several
 *
 * The entities are looked up with the websocket command cozify_dev/energy_dashboard,
 * so renaming them does not break the dashboard.
 */
// Loaded with this file's own "?v=<version>", so that a browser never keeps an old copy of it.
const { GAUGE_H, heroBox, HERO_INNER, makeLuxGauge, priceInfo, PRICE_JS, fuseKw } = await import(`./gauge_view.js${new URL(import.meta.url).search}`);
const { registryChanged, modeChanged, modesOf, usedBy, SETTLE_MS } = await import(`./registry_watch.js${new URL(import.meta.url).search}`);

const TYPE = "cozify-dev-energy";
const DOMAIN = "cozify_dev";
const WS = `${DOMAIN}/energy_dashboard`;
const TITLE = "Cozify Energy";

const STR = {
  en: {
    now: "Now", overview: "Overview", teach: "Teach", appliances: "Appliances", banner_n: "{0} things need a name", banner_n1: "1 thing needs a name", banner_d: "About a minute. Tap to answer.", teach_done: "Nothing to answer right now.", known_pct: "{0} % known", today_kwh: "Today so far", cost_today: "Cost today", cost_usual: "A usual day {0}", cost_usual_s: "Usual {0}", price_c: "Price per kWh", power_kw: "Power now", last24: "Last 24 hours", plug: "Plug", power_now: "Power", price_now: "Price", running: "Recognised appliances",
    none_named: "No appliances named yet. Name an event below and it gets its own card here.", name_events: "Name events",
    pick: "Event to name", name: "Name", category: "Category", do_name: "Name it", do_ignore: "Ignore", unknown: "Unknown events",
    unknown_help: "Pick an event, write what it was and press Name it. Give the same name to the same appliance, even if the power differs.",
    no_unknown: "No unknown events right now.", learning_off: "Appliance learning is off",
    learning_off_text: "Appliance learning is not running for this meter. See **Settings → Devices & services → Cozify**.",
    integration: "Integration", learn_history: "Learn from history",
    learn_confirm: "Look through the last 7 days of history for appliances? It takes a few minutes and sends no notifications.",
    learning_running: "Learning…", days: "days", learning: "Learning", unknown_cycles: "Unknown cycles",
    auto: "Recognised automatically", labelled: "Named by you", masked: "Masked (EV etc.)", ignored: "Ignored",
    followed: "Followed devices", power_w: "power", temperature: "temperature", switches: "switches/climate",
    subtracted: "Subtracted power now", model: "Trained model", loaded: "loaded", none: "none",
    history_running: "Learning from history", day_of: "day {0} of {1}", cycles_so_far: "cycles so far", started: "started",
    history_last: "Last learning from history", cycles: "cycles", unknown_l: "unknown", known_l: "already known",
    metered: "Metered devices", device: "Device", status: "Status", subtracting: "subtracted", learning_n: "learning",
    mirror: "the meter itself", no_metered: "No metered devices found.", hints: "Hints", phase_short: "phase",
    starting: "Home Assistant is starting. This page opens by itself in a moment.",
    no_meter: "Add appliance learning under Settings → Devices & services → Cozify first.", opt_advanced: "Advanced: the Learning tab",
    opt_luxury: "Luxury cards (needs button-card from the Marketplace)", opt_entry_id: "Meter",
    when: "When", suggestion: "Suggestion", q_title: "What was it?",
    u_title: "How it is used", u_runs: "Runs about {0} times a day", u_runs_rare: "Has run {0} times in two weeks",
    u_len: "for about {0} each time", u_daily: "about once a day", u_dayn: "about every {0} days", u_everyh: "about every {0} hours", u_every: "about every {0}", u_power: "draws about {0}", u_on: "on {0}", u_phase1: "on one phase",
    u_phaseN: "on {0} phases", u_instant: "starts at full power at once", u_ramps: "ramps up slowly",
    u_resistive: "pure heat (no motor)", u_heat_part: "this is the heating part of its programme", u_motor: "has a motor or compressor", u_part_night: "mostly at night",
    u_part_morning: "mostly in the morning", u_part_day: "mostly in the daytime", u_part_evening: "mostly in the evening",
    u_last: "Latest starts", u_none: "Not enough runs yet to describe how it is used.", u_min: "min", u_h: "h",
    u_use: "Consumption", setup_hint: "Get started: three questions about your home",
ai_home: "Home context", ai_home_d: "Only after you answer Yes to the question in the chat, it is also given the name of your home, its areas, your meters with their serial numbers, whether someone was home at each event (only someone or nobody, never who) and which other devices changed at the same time, when that repeats. It is sent to the AI service above, and never includes coordinates, addresses, tokens or names of people. With a cloud service this leaves your home.", ai_home_unanswered: "not answered yet (asked in the chat)", ai_home_change: "Change", consent_q: "May I also look at when someone was home and what else ran at the same time? This is sent to {0}.", consent_yes: "Yes", consent_no: "No",
ai_advanced: "Advanced", ai_chat: "AI service for the chat", ai_quick: "AI service for quick jobs", ai_same: "Same as the main one", ai_model: "model", ai_model_unknown: "model not known", ai_suggested: "Suggested", ai_cost: "may cost more per question",
ai_why_chat: "A larger model reasons better in the chat; it", ai_why_quick: "A small, fast model is enough for quick jobs and costs less.", ai_chat_d: "Chat and reasoning: the questions you write.", ai_quick_d: "Quick jobs: reading a description, quick suggestions, explanations and clear decisions.",
ai_more: "Add another AI Task in Home Assistant to choose a different model for the chat and for quick jobs.", ai_more_link: "Open integrations",
rep_title: "Something looks wrong?", rep_sub: "It looks like a fault in the app. You can report it to Cozify. Nothing is sent by itself.", rep_btn: "Report this to Cozify", rep_own: "In your own words", rep_draft: "Draft written by the AI (you can change it)", rep_prepare: "Prepare the mail", rep_open: "Open my mail app", rep_file: "Report file (attach it if you can)", rep_nosend: "Nothing is sent until you send the mail from your own mail app.", rep_fail: "Could not prepare the report.", rep_cancel: "Close", rep_happened: "What happened", rep_expected: "What was expected", rep_suggest: "Suggested fix (only a suggestion)",
tell_changing: "changing power",
tell_btn: "Tell about an appliance", tell_sub: "Something is running that was not recognised, or you want to add an appliance.", tell_name: "Name", tell_known: "Or pick one you have", tell_all: "Show all {0} names", tell_fewer: "Show fewer", tell_brand: "Brand (optional)", tell_model: "Model (optional)", tell_text: "What it is and how you use it (optional)", tell_when: "When?", tell_now: "It is on now", tell_used: "I just used it", tell_earlier: "Earlier", tell_add: "Just add it", tell_time: "When was it?", tell_which_on: "Which one is it?", tell_which_ev: "Which one was it?", tell_kw_since: "{0} since {1}", tell_ev_line: "{0} {1} · {2} · {3} min", tell_guessed: "guessed as {0}", tell_dont_see: "I don't see it", tell_none_on: "Nothing unrecognised is on right now. Say \"I don't see it\" to keep what you said.", tell_none_ev: "No event near that time. Say \"I don't see it\" to keep what you said.", tell_unclear_load: "This may be more than one appliance", tell_save: "Save", tell_cancel: "Cancel", tell_need_name: "Write a name first.", tell_fail: "Could not save it.", tell_r_pending: "Saved. When it switches off, it gets the name {0}.", tell_r_unseen: "Saved. The meter did not show it clearly, so nothing was named. I only link it later by asking you.", tell_r_added: "Added {0}.", tell_r_labelled: "Named {0} events as {1}.", tell_r_labelled1: "Named 1 event as {1}.", tell_r_changes: "Its power changes, so I can't recognise it by itself yet.", tell_r_unclear: "Several loads are on together, so I cannot tell them apart. Saved without naming anything.", tell_r_gone: "That one has just ended. Try again.", tell_r_undone: "Taken back.", tell_undo: "Undo", tell_said: "What you told me", tell_s_pending: "waiting for it to end", tell_s_applied: "named", tell_s_unseen: "kept, not linked", tell_s_added: "added", tell_s_undone: "taken back",
mem_title: "What your home knows", mem_sub: "Facts you told the chat. It uses them in every later chat.", mem_empty: "Nothing yet. When you tell the chat something about your home, it is noted here.", mem_edit: "Edit", mem_delete: "Delete", mem_save: "Save", mem_cancel: "Cancel", mem_always: "always", mem_failed: "Could not change it.", mem_load_failed: "Could not load what your home knows.",
noted: "Noted", p_always: "always", p_now: "now", p_from: "from", p_until: "until", p_unclear: "time not clear", checking: "Checking", ai_fallback_failed: "The AI service you chose for the chat did not answer, so the main one did.", ai_fallback_gone: "The AI service you chose for the chat is gone, so the main one answers.",
ai_title: "AI Assistant (Beta)", ai_sub: "Helps to name unknown events and to understand the appliances you describe.", ai_switch: "AI Assistant", ai_service: "AI service", ai_none: "No AI Task found in Home Assistant. Add one under Settings > Devices & services.", ai_pick: "Pick an AI service first.", ai_decide: "Tell clearly different appliances apart without asking you", ai_ask: "Suggest names and answer questions in the chat", ai_sent: "What is sent?", ai_privacy: "Only what one request needs is sent to the AI service you pick: the numbers of the event, of the learning around it, the names of your appliances, and what you have told the chat. With a cloud service it leaves your home. Off keeps everything local.", ai_save: "Save", ai_saved: "Saved. The integration reloads for a moment.", ai_error: "Could not save. Only an administrator can change settings.", ai_failed: "Could not save. Check the AI service and try again.",
    hh_title: "Your household", hh_sub: "A few answers help the learning. Leave out what does not apply.", hh_heating: "How the home is heated", hh_have: "What the home has", hh_model: "Brand and model (optional)", hh_save: "Save", hh_saved: "Saved. Reload the page to see it applied.", hh_error: "Could not save. Only an administrator can change settings.", hh_failed: "Could not save. Reload the page and try again.", heat_district: "District heating", heat_electric: "Direct electric heating", heat_heat_pump: "Heat pump", heat_other: "Other (wood, oil, gas)", kind_ev: "Electric car", kind_sauna: "Electric sauna", kind_air_heat_pump: "Air heat pump", kind_water_heater: "Electric water heater", kind_floor_heating: "Electric floor heating", kind_car_heater: "Car heater", kind_dishwasher: "Dishwasher", kind_washer: "Washing machine", kind_dryer: "Tumble dryer",
    d_tap: "Tap an appliance for its consumption and cost.", d_now: "Now", d_when: "When on", d_today: "Today", d_week: "7 days",
    d_month: "This month", d_measured: "Measured by the device itself", d_derived: "Seen in its own temperature",
    d_named: "Named by you", d_named_on: "Named by you on {0}", d_named_auto: "Named automatically from its own meter on {0}", d_renamed_on: "Renamed by you on {0}", d_guess: "A guess: confirm it if it is right", flow_base: "Always on",
    period_title: "Last 7 days and this month", p_week: "7 days", p_month: "Month",
    p_none: "Collected from today on. Come back tomorrow.", per_total: "Total", fix_new: "New name", fix_make: "Make", optional: "optional", fix_model: "Model", fix_type: "Type", fix_type_custom: "Other type", fix_hint: "Make and model help Cozify recognise it. Example: Miele, WMH 121 WPS.", fix_rename: "Rename",
    fix_confirm: "Yes, it is right", fix_edit: "Edit name, make, model and type", fix_remove: "Remove", fix_wrong: "No, wrong or unknown",
    fix_wrong_q: "Is the guess wrong, or do you not know what this is? These events are asked about again, and this guess is not made for this kind of consumption any more.",
    fix_remove_q: "Remove this appliance? Its events are asked about again.",
    misplaced: "The meter never reacts to {0} devices. Are they in the right rooms?",
    q_started: "something started that drew", q_for: "for",
    q_times: "{0} similar events lately. Naming one usually names the similar ones too; short ones may need a name of their own.", q_tap: "Tap what it was:",
    q_other: "Something else? Write its name", q_save: "Save name", q_never: "Never ask about this",
    q_watch: "I don't know, keep watching", q_watch_d: "Stays in the learning. You are asked again when there is more to go on.", q_never_d: "Left out of the learning", watching: "watching", watch_only: "Watching {0} events you did not know",
    news_more: "You did not know this one. {0} more like it have been seen since then.", news_guess: "You did not know this one. There is a new guess: {0}.", watch_card: "You did not know this one. You are asked again when there is more to go on.",
    r_watch: "Watching {0} events", r_watch1: "Watching 1 event",
    q_done: "All caught up. New events show up here when something unknown starts.", q_phase1: "one phase", q_phaseN: "{0} phases", ph_even: "{0} in total, about {1} on each of {2}", ph_uneven: "{0} in total: {1}", ph_part: "{1} on {0}", ph_and: "and", ph_total: "in total",
    set_features: "Features", set_just: "Tell me what just turned on", set_just_d: "Ask on your phone what a new, clearly running load is. Never at night.", set_phone: "Phone for questions", set_phone_d: "Where the questions are sent.", set_on: "On", set_off: "Off", set_learn: "Use for learning", set_learn_d: "Learn the appliances from this meter.", set_learn_s: "Learning", set_show_s: "Dashboard",
    set_show: "Show in dashboard", set_show_d: "Gives this meter its own tab in the Cozify Energy dashboard.", set_hidden: "Meters not in use", set_unnamed: "Unnamed meter",
    set_rooms: "Rooms", set_rooms_d: "Which devices are in which room", choose_rooms: "Choose rooms",
    ask_title: "AI Assistant (Beta)", ask_off: "AI Assistant (Beta): off", ask_off_d: "Switch on: Settings > AI Assistant", ask_hint: "Ask, tell or correct", similar: "{0} similar", f_all: "All", f_running: "Running", f_guess: "Guesses", t_none: "No appliances yet", t_wait: "Loading appliances…", t_none_on: "Nothing is running now", t_none_guess: "No guesses to check", ask_new: "New chat", k_app: "Appliance", k_guess: "Guess: confirm it or rename it", k_event: "Unrecognised event", k_close: "Close", k_open: "Tap to answer it", ask_about_app: "About this appliance", ask_scope_app: "Your question is about this appliance only.", ask_regarding: "About {0}:", ask_about: "About this event", ask_scope: "The AI Assistant sees this one event, the other groups of unnamed events and your appliances.", ask_send: "Send", ask_failed: "I did not get a usable answer from {0}. Try again, or word it differently.", ask_uses: "Answers come from the AI service of the AI Assistant: {0}", ask_done: "Done.", ch_add: "Add {0} as an appliance?", ch_stop: "Stop using the sensor of {0}?", ch_link: "{0} always charges {1}: name and link them?", ch_remember: "Remember: {1}", ch_undo: "Undo", ch_undone: "Taken back.", ch_skipped: "Not understood:", ask_name: "Name this event {1}?", ask_do: "Do it", fix_reading: "Reading what you wrote…", fx_rename: "Rename {0} to {1}?", fix_merge: "Merge {0} into {1}?", fx_remove: "Remove {0} and what was learned about it?", fix_change_type: "Change the type of {0} to {1}?", fix_failed: "I could not tell which appliance and what to change. Try again.", fix_done: "Done.", tell_confirm: "Name these steps", tell_reading: "Reading what you wrote…", tell_waiting: "Waiting for the time window to end, then I will look at it.", tell_proposal: "I found {0} short events between {2} and {3} that could be {1}. Name them as {1}?", tell_proposal1: "I found 1 short event between {2} and {3} that could be {1}. Name it as {1}?", tell_yes: "Yes, name them {1}", tell_yes1: "Yes, name it {1}", tell_no: "No", tell_general: "This is about your home in general, not about the {0} events you picked.", tell_blocked: "That cannot be learned from one window.", tell_none: "I found no steps in that window.", tell_failed: "I could not read that. Try again.", tell_done: "Done. Learning has stored it.", q_explain: "Why this suggestion?", q_ai_explains: "Explanation:", q_ask: "What could this be?", q_asking: "Asking…", q_ask_failed: "No answer. Try again", q_ai_note: "AI suggestion:", q_else: "Something else…", q_many: "More than one thing…", q_many_on: "Tap two or more above, then save", q_many_save: "Save as running together", q_big: "That is more than most single appliances draw. It may be several at once.", hints_n: "Hints ({0})",
    settings: "Settings", set_more: "More",
    set_configure: "Change settings", set_configure_d: "House and rooms, household, learning, entity names",
    set_report: "Report a problem", set_report_d: "A finished mail to support",
    set_learning: "Learning details", set_learning_d: "Hints, rooms and what the learning has found", set_repairs: "Notices and repairs", set_repairs_d: "Things that need your attention",
    set_note: "The settings of appliance learning are in Change settings. Changing them reloads the integration for a moment.",
    disclaimer: "Cozify supports this integration on a best-effort basis. It is a contribution to the ecosystem by Cozify and open to the community for further development.",
    today_flow: "Where the electricity went today", flow_title: "Where it went", flow_week: "7 days", flow_month: "Month",
    flow_unknown: "Unidentified", flow_other: "Other", flow_small: "Other", flow_known: "identified", flow_none: "No consumption measured yet today", flow_total: "Today",
    q_waiting: "{0} more to name", t_all: "Show all", unused_today: "{0} not used today", unused_week: "{0} not used in 7 days", unused_month: "{0} not used this month",
    g_title: "{0} similar events", g_same: "{0} times on {1} between {2} and {3}: something drew about {4} for {5}", g_span: "{0} times between {1} {2} and {3} {4}: something drew about {5} for {6}",
    g_about: "about {0}", g_gap: "Usually about {0} apart.", g_gap_often: "Often about {0} apart.", g_s: "{0} s", g_r_runs: "{0} runs on {1} days. ", g_r_block1: "One steady block of about {0}.", g_r_blocks: "A steady block of about {0} each time.", g_r_heat: "A block of about {0}, then short pulses about every {1}.", g_r_pulses: "About {0} at a time, every {1}.", g_r_bursts: "Irregular bursts of about {0}.", g_min: "{0} min", g_h1: "1 hour", g_h: "{0} hours", g_d1: "1 day", g_d: "{0} days", q_all: "Show all {0} names", q_hide: "Show fewer", q_none: "Nothing to tap yet: write what it was.", g_all: "Your answer covers all {0} of them, also the short ones.", g_fold: "Show or hide the single events",
    ask_scope_group: "The AI Assistant sees these {0} events, the other groups of unnamed events and your appliances.", ask_name_all: "Name all {0} events {1}?", ask_do_all: "Do it for all {0}", ask_name_btn: "Name all {0}: {1}",
    r_name: "Named {0} events", r_name1: "Named 1 event", r_ignore: "Ignored {0} events", r_ignore1: "Ignored 1 event", r_changed: " ({0} had changed meanwhile)", q_today: "Today", q_yesterday: "Yesterday", q_min: "min", q_min1: "minute", running_w: "Running", off_w: "Off", standby_w: "Standby",
    today_w: "today", 
    followed_more: "{0} more devices followed, not yet used",
    strategy_desc: "The appliances recognised from your electricity meter and where the electricity went. Switch on Advanced to see how the learning is doing.",
    meter_h: "House meter", no_hints: "No hints yet.",
    fq_saved: "Saved {0} events as {1}, {2}, because {3}.", fq_saved1: "Saved 1 event as {1}, {2}, because {3}.", fq_undo: "Undo", fq_why_announced: "you told it beforehand", d_announced_on: "Tested on {0}: it ran when you said it would.", fq_why_tap: "you tapped a name", fq_why_chat: "you answered in the chat", fq_why_statement: "you told it what was on", fq_why_notification: "you answered a notification", fq_why_service: "you ran an action", fq_why_rename: "you renamed it", fq_why_delete: "you deleted it",
    ed_save: "Save", ed_saved: "Saved.", ed_delete: "Delete {0}", ed_same_q: "“{0}” is already an appliance. Is it the same appliance?", ed_same_yes: "Yes, the same appliance", ed_no: "No",
    ed_del_q: "Delete {0}? {1}. You can undo it.", ed_ev0: "No events are named so", ed_ev1: "1 event becomes unknown", ed_evn: "{0} events become unknown",
    ed_pat0: "nothing learned goes", ed_pat1: "1 learned pattern goes", ed_patn: "{0} learned patterns go", ed_del_yes: "Delete", ed_cancel: "Cancel",
    ed_renamed: "Renamed {0} to {1}.", ed_deleted: "Deleted {0}.", ed_undo: "Undo", ed_undone: "Put back.",
    cq_maybe: "Possibly:", w_head: "Why {0}?", w_power: "this is about {0} W and {1} usually draws about {2} W", w_len: "it ran {0}; {1} usually runs {2} to {3}", w_ph1: "a single-phase load, as {0} usually is", w_ph3: "a three-phase load, as {0} usually is", w_night: "it started at night, when {0} is often used", w_day: "it started in the daytime, when {0} is often used", cq_est: "Counted as an estimate of about {0} W on average.", cq_test: "Test it", cq_test_again: "Test again", cq_leave: "Leave it and I keep watching.", cq_count_link: "or count it as an estimate without testing", cq_more: "More", cq_less: "Less", cq_other: "Test another way", cq_one_seen: "Seen {0}: about {1} W{2}, for {3}.", cq_other_after: "You can also test it another way, for example by pulling its plug for 15 minutes.", cq_retry_unsteady: "Try again when that big load is off.", cq_t_wait_run: "Waiting for {1} to start running. Then I tell you when to {2}. Up to {0} minutes.", cq_busy: "Another test is running: {0}.", cq_other_ex: "Test it by pulling its plug for 15 minutes", cq_t_wait: "Waiting for {1} to pause. Then I tell you when to {2}. Up to {0} minutes.", cq_t_wait2: "Wait, it is running now. I tell you when it pauses.", cq_t_ready: "Now: {0}, then tap “I did it”.", cq_didit: "I did it", cq_t_watch: "Watching … {0} s", cq_t_hold: "Leave it on for {0} minutes. I remind you at {1}.", cq_t_left: "{0} left", cq_t_stop: "Stop the test", cq_t_off: "Now {0}.", cq_on_phase: " on phase {0}", cq_v_proven: "Proven: it started {0} s after your tap, +{1} W{2}, and ran without its usual pause for {3} minutes.", cq_v_none: "No change seen in 2 minutes. This load is probably not {0}.", cq_v_unclear: "Unclear: the readings did not give a clear answer this time. Try again later.", cq_v_other_phase: "Unclear: the change appeared on phase {0}, not where this load sits. Try again later.", cq_v_noisy: "Unclear: this phase is too unsteady right now to see a change this small. Try again later.", cq_v_size: "Unclear: the change was much bigger than this load, so something else probably changed too. Try again later.", cq_v_stopped: "Unclear: the load fell back before the time was up, so the boost may not have caused it. Try again later.", cq_v_stopped_early: "Unclear: the test was stopped too early to tell. Try again later.", cq_v_maybe_own_start: "Unclear: this load could have started by itself at that moment. Try again later.", cq_v_no_pause: "Unclear: I did not see a pause in time. Try again later.", cq_t_unsteady: "Something big is switching on and off on this phase right now, so I cannot see {0}. I keep waiting; it works best when that is off.", cq_v_unsteady: "Unclear: something big kept switching on and off on this phase, so I could not see {1}. Try again when that is off.", cq_v_no_start: "Unclear: I did not see {1} start in time. Try again later.", cq_v_no_return: "Unclear: I did not see it come back after the plug was put in again, so I cannot tell. Try again later.", cq_v_too_short: "Unclear: it was unplugged for too short a time to tell. Try again later.", cq_v_timeout: "Unclear: the test took too long, so the readings can no longer be trusted. Try again later.", cq_v_no_data: "Unclear: the meter stopped sending readings, so I could not see the change. Try again later.", cq_ev_tested: "Tested on {0}: {1}", cq_tv_proven: "proven, +{0} W{1}, {2} s after the tap.", cq_tv_none: "no change seen in 2 minutes.", cq_tv_unclear: "unclear, try again later.", cq_sensor_hint: "A sensor in or next to it helps me find it.", cq_sensor_choose: "Choose a sensor", cq_sensor_change: "Change sensor", cq_sensor_close: "Close", cq_sensor_in: "{0} is in or next to it.", cq_sensor_out: "Take it out", cq_sensor_none: "I found no temperature sensor or measuring plug in your home.", cq_sensor_plug: "plug", cq_sensor_other: "Its sensor follows another load: about {0} W{1}.", cq_sensor_phase: "on phase {0}", cq_v_no_step: "Unclear: I saw no change of about {2} W on any phase within a minute of the time you said. Try again later.", cq_v_other_step: "Unclear: I saw about {2} W on phase {0} at {3}, not on phase {4} where I looked for {1}. It may sit on phase {0}.", cq_tr_no_step: "unclear, I saw no change on any phase around the time you said.", cq_tr_no_pause: "unclear, I did not see a pause in time.", cq_tr_no_start: "unclear, I did not see {0} start in time.", cq_tr_unsteady: "unclear, something big kept switching on and off on this phase.", cq_tr_noisy: "unclear, this phase was too unsteady to see a change this small.", cq_tr_size: "unclear, the change was much bigger than this load.", cq_tr_stopped: "unclear, the load fell back before the time was up.", cq_tr_stopped_early: "unclear, the test was stopped too early.", cq_tr_other_phase: "unclear, the change appeared on phase {1}, not where this load sits.", cq_tr_maybe_own_start: "unclear, this load could have started by itself at that moment.", cq_tr_no_return: "unclear, I did not see it come back after the plug was put in.", cq_tr_too_short: "unclear, it was unplugged for too short a time.", cq_tr_timeout: "unclear, the test took too long.", cq_tr_no_data: "unclear, the meter stopped sending readings.", cq_v_proven_before: "Proven: it started {0} s before you tapped, +{1} W{2}, and ran without its usual pause for {3} minutes.", cq_tv_proven_before: "proven, +{0} W{1}, {2} s before the tap.", cq_t0: "Probably {0}", cq_t0_maybe: "Possibly {0}", cq_kt_fridge: "fridge", cq_kt_freezer: "freezer", cq_kt_wine_cooler: "wine cooler", cq_one_maker_close: "It uses about as much as the maker says: {0} kWh a year against {1}.", cq_one_maker_far: "It uses {0} kWh a year; the maker says {1}.", cq_one_range_in: "It uses what a {0} typically does: about {1} kWh a year, typical {2} to {3}.", cq_one_range_out: "It uses {1} kWh a year; a {0} typically uses {2} to {3}.", cq_one_meter: "The meter shows about {0} kWh a year.", cq_ev_model: "Model: {0}.", cq_point: "A quick test settles it: you {0}, for about {1} minutes.", cq_sug: "Suggested", cq_close: "✕ Close", cq_ev_make: "Make: {0}.", cq_title: "A small load in your meter", cq_t: "Probably {0}, your {1}", cq_t_maybe: "Possibly {0}, your {1}", cq_k_fridge: "fridge", cq_k_freezer: "freezer", cq_k_wine_cooler: "wine cooler", cq_why: "Why I think so", cq_ev_meter: "The meter shows a load of about {0} W while it runs, on {1} of every {2} minutes. That is {3} W on average, about {4} kWh a year.", cq_ev_maker: "The maker says for this model: {0} kWh a year, which is {1} W on average. The meter is {2} % from that.", cq_ev_maker_src: "The maker says for this model: {0} kWh a year, which is {1} W on average (source: {2}). The meter is {3} % from that.", cq_ev_range: "No model is known, so I compare with the usual range for a {0}: {1} to {2} W on average (a typical range, not a measurement of your appliance). The meter's {3} W is {4}.", cq_in: "inside it", cq_out: "outside it", cq_ev_signs: "Also: {0}.", cq_s_phase: "it is on phase {0}", cq_s_day: "it runs day and night", cq_s_regular: "its rhythm is regular", cq_ev_similar: "Could also be: {0}, which is about the same size.", cq_sure_fits: "Fits well, not proven.", cq_sure_possible: "Possible, not proven.", cq_count: "Count it as {0}", cq_not: "Not this", cq_watch: "Keep watching", cq_counted: "Counted as {0}, as an estimate of about {1} W on average. You can undo this.", cq_not_done: "Understood, it is not counted as {0}.", cq_undo: "Undo", ao_fits: "Probably this one, not proven.", ao_poss: "Possibly this one, not proven.",
    ed_ph_make: "e.g. Miele", ed_ph_model: "e.g. WMH 121 WPS", ed_f_name: "Name", ed_f_type: "Type", ed_f_type_custom: "Other type", ed_f_make: "Make (optional)", ed_f_model: "Model (optional)", ed_title: "Edit", ed_desc: "Name, type, make and model", fq_why_auto: "it was recognised automatically from the device's own figures", fq_recent: "Recent teachings", fq_recent_d: "What was saved, for which times and why. Undo takes back exactly those events.", fq_recent_none: "Nothing taught yet.", fq_undone: "Undone", fq_events: "{0} events", fq_events1: "1 event", fq_title: "What was this?", ah_title: "Ask the AI (Beta)", d_because: "Because {0}.", d_because_old: "Named before reasons were kept.", fix_q: "Is this right?", fix_unsure: "Not sure", fix_unsure_d: "Keep it as a guess for now", pn_close: "Close", pn_power: "Power", pn_length: "Usual length", pn_times: "Times", pn_started: "Started", pn_name_it: "Name it", pn_hint: "Tap a name to fill it in, or write your own. Nothing is saved until you tap Save.", pn_save_all: "Save for all {0} times", pn_save: "Save", pn_times_show: "Show all times", pn_times_hide: "Hide the times", pn_ai: "Ask the AI about this (Beta)", sh_left: "Saved, but not in the list", sh_why_no_type: "no type saved", sh_why_no_brand: "no make saved", sh_why_no_model: "no model saved", sh_why_unusable_model: "the model text cannot be shared", sh_why_unusable_brand: "the make text cannot be shared", sh_why_same: "same model as another one", ao_found: "Found in your meter: a small load of about {0} W that runs about {1} minutes of every {2}", ao_found_maker: "the maker's figure for this model is about {0} W", ah_title_q: "Or ask the AI about this (Beta)", ah_help: "Describe what it was, or ask a question. Nothing is changed until you tap Yes.", ah_help_home: "Ask a question or tell it something. Nothing is changed until you tap Yes.", ah_scope_home: "The AI sees your appliances, your home and the groups of unnamed events.", ah_off: "Turn on AI help (Beta)", ah_off_d: "Suggests names for unknown events and answers your questions. Off by default.", ah_none: "No AI service is set up in Home Assistant yet. Add an AI Task there, then it can be turned on here.", ah_pick: "Choose the AI service to turn on:", ah_busy: "Turning on…", ah_err: "Could not turn it on. An administrator can turn it on under Settings.", fq_ph1: "phase {0}", fq_phN: "phases {0}", fq_ph3: "all three phases", fq_small: "Something small", fq_medium: "Something medium-sized", fq_large: "Something large", fq_sec: "about {0} seconds", fq_min: "about {0} minutes", fq_min1: "about a minute", fq_times: "{0} times since {1}", fq_once: "on {0}", fq_dont: "I don't know", fq_dont_d: "Keep watching it", fq_calm: "Nothing to answer right now. New things show up here when something unknown starts.", fq_more: "More ways to teach", fq_more_d: "Switch it on, tell about an appliance, write a name", fq_names: "My best guesses", fq_more_q: "{0} more things to look at", fq_more_q1: "1 more thing to look at", fq_open: "Open the list", d1_title: "What we already know about your home", d1_sub: "From the hours Home Assistant has already recorded.", d1_learning: "Learning your home. Check back tomorrow.",
    d1_always: "Always on", d1_always_w: "{0} W", d1_always_year: "about {0} kWh a year", d1_always_cost: "about {0} kWh and {1} a year",
    d1_car: "Car charging", d1_car_pct: "{0} % of your energy", d1_car_atleast: "at least {0} % of your energy", d1_car_none: "none seen",
    d1_heavy: "Days with heavy heating", d1_heavy_val: "{0} of {1} days", d1_ident: "Identified so far", d1_ident_val: "{0} %", d1_est: "estimated",
    d1_next: "Next best step", d1_step_always_on: "Confirm what is always on", d1_step_check_new: "Check a suggestion: {0}, seen in your meter", d1_step_check: "Check a suggestion: {0}, probably your {1}", d1_step_check_more: "and {0} more", d1_step_test: "Test running: {0}", d1_step_teach: "Name what the learning asks about",
    d1_step_plug: "Add a smart plug to your biggest appliance", d1_step_wait: "Keep going: it gets better every day", d1_step_done: "Nothing needed. You are all set.", d1_step_turnon: "Teach an appliance by turning it on", pg_title: "{0} % of your energy identified", pg_measured: "Measured", pg_recognised: "Recognised", pg_always: "Always on, confirmed", pg_learning: "Still learning", pg_learning_sub: "A figure shows here once there is enough to be sure.", pg_gain: "about {0} kWh a day", pg_go: "Go",
    ao_title: "Always on", ao_sub: "Things that use electricity all the time. Confirm, correct or remove each one.", ao_sub_short: "Things that use electricity all the time. Confirm all, or open the details to correct or remove one.", ao_confirm: "Confirm", ao_remove: "Remove",
    ao_add: "Add something that is always on", ao_name: "What is it?", ao_watts: "Watts (optional)", ao_save: "Add", ao_cancel: "Cancel",
    ao_explained: "{0} W of {1} W explained", ao_left: "{0} W not yet explained", ao_over: "Your list is above what we measure, so it is scaled down.",
    ao_more: "Show {0} more", ao_fewer: "Show fewer", ao_typical: "typical {0} W", ao_none: "Nothing proposed yet.", ao_show: "Show the list", ao_hide: "Hide the list", ao_all: "Confirm all", ao_details: "Show details", ao_nodetails: "Hide details", ao_preview: "Confirming all explains about {0} W of {1} W", ao_confirmed: "confirmed",
    sh_raw: "Show the raw file", sh_see: "See exactly what is shared", sh_hide: "Hide what is shared", sh_title: "What would be shared", sh_off: "Sharing is off. Nothing leaves your home. This is the file that would be offered if you switched it on.",
    sh_on: "Sharing is on.", sh_none: "Nothing yet. Only appliances you named while they were running, with a type, qualify.", sh_count: "{0} appliance(s) in the file",
    sh_note: "Only type, brand, model, rounded power, duration and counts. No names, rooms, places, times or device ids.",
    to_title: "Teach by switching it on", to_sub: "Name an appliance, switch it on, and watch it being learned.", to_name: "What are you switching on?", to_start: "Start",
    to_waiting: "Switch it on now. Watching for the change…", to_running: "Seen it: about {0} W. Keep it going and tap the button when it is off.",
    to_running_more: "Some appliances switch on and off by themselves, like a hob or an oven. Keep watching until it is really finished.",
    to_off: "It is off now", to_cancel: "Cancel", to_done: "Seen: about {0} W{1}, for {2}.", to_pulsing: ", switching on and off", to_save: "Save it", to_again: "Try again",
    to_saved: "Learned: {0}. Run it once more to make it surer.", to_more: "Once more", to_finish: "Finished", to_undo: "Undo",
    to_not_seen: "Nothing changed that I could see. Check that it is really on, then try again.",
    to_too_small: "That is too small to see reliably. Try again when the rest of the home is quiet.",
    to_noisy: "The home is too busy right now to see a small change. Try again in a quiet moment.", to_timeout: "I lost the live readings. Try again.",
    to_quiet: "Quiet level {0} W, a change must be at least {1} W", to_min: "{0} min", to_sec: "{0} s", to_own: "Not yet recognised:",
    eu_title: "Your week in money", eu_sub: "The last seven whole days, from the hours and prices already recorded.", eu_week: "Last 7 full days", eu_vs: "{0} % on the week before",
    eu_top: "Cost most", eu_est: "estimated", eu_tips: "Cheaper time of day", eu_tip: "{0} usually starts at {1}:00. Starting at {2}:00 would cost {3} % less, about {4} a year.",
    eu_kwh: "{0} kWh", eu_up: "{0} % more energy than the week before", eu_down: "{0} % less energy than the week before",
    pf_title: "Devices found in your home", pf_sub: "This is what the learning found and what it uses each for.", pf_summary: "{0} found, {1} in use, {2} learning",
    pf_using: "In use", pf_estimated: "In use (estimated)", pf_learning: "Still learning how this one is wired in. Switching it on and off once helps.",
    pf_mirror: "Shows your house meter, so it is not used", pf_fast: "Switches faster than it reports, so it is counted by its own energy",
    pf_show: "Show the devices", pf_hide: "Hide the devices", pf_w: "{0} W", pf_none: "No device that measures its own power was found yet.",
  },
  sv: {
    now: "Nu", overview: "Översikt", teach: "Lär", appliances: "Apparater", banner_n: "{0} saker behöver ett namn", banner_n1: "1 sak behöver ett namn", banner_d: "Ungefär en minut. Tryck för att svara.", teach_done: "Inget att svara på just nu.", known_pct: "{0} % kända", today_kwh: "Hittills i dag", cost_today: "Kostnad i dag", cost_usual: "En vanlig dag {0}", cost_usual_s: "Vanlig {0}", price_c: "Pris per kWh", power_kw: "Effekt nu", last24: "Senaste 24 timmarna", plug: "Plugg", power_now: "Effekt", price_now: "Elpris", running: "Igenkända apparater",
    none_named: "Inga apparater döpta ännu. Döp en händelse nedan så får den ett eget kort här.", name_events: "Döp händelser",
    pick: "Händelse att döpa", name: "Namn", category: "Kategori", do_name: "Döp", do_ignore: "Ignorera",
    unknown: "Okända händelser",
    unknown_help: "Välj en händelse, skriv vad det var och tryck Döp. Ge samma namn till samma apparat, även om effekten skiljer sig.",
    no_unknown: "Inga okända händelser just nu.", learning_off: "Appinlärningen är avstängd",
    learning_off_text: "Appinlärningen är inte igång för den här mätaren. Se **Inställningar → Enheter och tjänster → Cozify**.",
    integration: "Integration", learn_history: "Lär från historik",
    learn_confirm: "Gå igenom de senaste 7 dygnens historik efter apparater? Det tar några minuter och skickar inga notiser.",
    learning_running: "Lär sig…", days: "dygn", learning: "Inlärning", unknown_cycles: "Okända cykler",
    auto: "Igenkända automatiskt", labelled: "Döpta av dig", masked: "Maskade (elbil m.m.)", ignored: "Ignorerade",
    followed: "Följda enheter", power_w: "effekt", temperature: "temperatur", switches: "brytare/klimat",
    subtracted: "Avdragen effekt nu", model: "Tränad modell", loaded: "laddad", none: "ingen",
    history_running: "Historikinlärning pågår", day_of: "dygn {0} av {1}", cycles_so_far: "cykler hittills", started: "startade",
    history_last: "Senaste historikinlärning", cycles: "cykler", unknown_l: "okända", known_l: "redan kända",
    metered: "Mätande enheter", device: "Enhet", status: "Status", subtracting: "dras av", learning_n: "lär sig",
    mirror: "mätaren själv", no_metered: "Inga effektmätta enheter hittade.", hints: "Ledtrådar", phase_short: "fas",
    starting: "Home Assistant startar. Sidan öppnas av sig själv om en stund.",
    no_meter: "Lägg först till appinlärningen under Inställningar → Enheter och tjänster → Cozify.",
    opt_advanced: "Avancerat: fliken Inlärning", opt_luxury: "Lyxkort (kräver button-card från Marketplace)",
    opt_entry_id: "Mätare", when: "När", suggestion: "Förslag",
    q_title: "Vad var det?", u_title: "Så används den", u_runs: "Går ungefär {0} gånger per dygn",
    u_runs_rare: "Har gått {0} gånger på två veckor", u_len: "i ungefär {0} åt gången", u_daily: "ungefär en gång om dygnet", u_dayn: "ungefär var {0}:e dag", u_everyh: "ungefär var {0}:e timme", u_every: "ungefär var {0}",
    u_power: "drar ungefär {0}", u_on: "på {0}", u_phase1: "på en fas", u_phaseN: "på {0} faser", u_instant: "startar på full effekt direkt",
    u_ramps: "ökar långsamt", u_resistive: "ren värme (ingen motor)", u_heat_part: "den delen av programmet som värmer", u_motor: "har motor eller kompressor",
    u_part_night: "mest på natten", u_part_morning: "mest på morgonen", u_part_day: "mest på dagen",
    u_part_evening: "mest på kvällen", u_last: "Senaste starter",
    u_none: "För få körningar ännu för att beskriva hur den används.", u_min: "min", u_h: "h", u_use: "Förbrukning",
    setup_hint: "Kom igång: tre frågor om ditt hem",
ai_home: "Hemkontext", ai_home_d: "Först när du svarar Ja på frågan i chatten får den även hemmets namn, dess områden, dina mätare med serienummer, om någon var hemma vid varje händelse (bara någon eller ingen, aldrig vem) och vilka andra enheter som ändrades samtidigt, när det upprepas. Det skickas till AI-tjänsten ovan och innehåller aldrig koordinater, adresser, tokens eller namn på personer. Med en molntjänst lämnar det ditt hem.", ai_home_unanswered: "inte besvarad än (frågas i chatten)", ai_home_change: "Ändra", consent_q: "Får jag också titta på när någon var hemma och vad annat som gick samtidigt? Detta skickas till {0}.", consent_yes: "Ja", consent_no: "Nej",
ai_advanced: "Avancerat", ai_chat: "AI-tjänst för chatten", ai_quick: "AI-tjänst för snabba uppgifter", ai_same: "Samma som huvudtjänsten", ai_model: "modell", ai_model_unknown: "modell okänd", ai_suggested: "Föreslagen", ai_cost: "kan kosta mer per fråga",
ai_why_chat: "En större modell resonerar bättre i chatten; den", ai_why_quick: "En liten, snabb modell räcker för snabba uppgifter och kostar mindre.", ai_chat_d: "Chatt och resonemang: frågorna du skriver.", ai_quick_d: "Snabba uppgifter: läsa en beskrivning, snabba förslag, förklaringar och tydliga beslut.",
ai_more: "Lägg till ytterligare en AI Task i Home Assistant för att välja en annan modell för chatten och för snabba uppgifter.", ai_more_link: "Öppna integrationer",
rep_title: "Ser något fel ut?", rep_sub: "Det ser ut som ett fel i appen. Du kan rapportera det till Cozify. Inget skickas av sig självt.", rep_btn: "Rapportera detta till Cozify", rep_own: "Med dina egna ord", rep_draft: "Utkast skrivet av AI (du kan ändra det)", rep_prepare: "Förbered mejlet", rep_open: "Öppna min mejlapp", rep_file: "Rapportfil (bifoga den om du kan)", rep_nosend: "Inget skickas förrän du skickar mejlet från din egen mejlapp.", rep_fail: "Rapporten kunde inte förberedas.", rep_cancel: "Stäng", rep_happened: "Vad hände", rep_expected: "Vad som väntades", rep_suggest: "Förslag på lösning (bara ett förslag)",
tell_changing: "varierande effekt",
tell_btn: "Berätta om en apparat", tell_sub: "Något går som inte känts igen, eller så vill du lägga till en apparat.", tell_name: "Namn", tell_known: "Eller välj en du har", tell_all: "Visa alla {0} namn", tell_fewer: "Visa färre", tell_brand: "Märke (valfritt)", tell_model: "Modell (valfritt)", tell_text: "Vad den är och hur du använder den (valfritt)", tell_when: "När?", tell_now: "Den är på nu", tell_used: "Jag använde den nyss", tell_earlier: "Tidigare", tell_add: "Lägg bara till", tell_time: "När var det?", tell_which_on: "Vilken är det?", tell_which_ev: "Vilken var det?", tell_kw_since: "{0} sedan {1}", tell_ev_line: "{0} {1} · {2} · {3} min", tell_guessed: "gissad som {0}", tell_dont_see: "Jag ser den inte", tell_none_on: "Inget okänt är på just nu. Välj \"Jag ser den inte\" för att spara det du sagt.", tell_none_ev: "Ingen händelse nära den tiden. Välj \"Jag ser den inte\" för att spara det du sagt.", tell_unclear_load: "Detta kan vara fler än en apparat", tell_save: "Spara", tell_cancel: "Avbryt", tell_need_name: "Skriv ett namn först.", tell_fail: "Kunde inte sparas.", tell_r_pending: "Sparat. När den stängs av får den namnet {0}.", tell_r_unseen: "Sparat. Mätaren visade den inte tydligt, så inget namngavs. Jag kopplar den senare bara genom att fråga dig.", tell_r_added: "{0} har lagts till.", tell_r_labelled: "Namngav {0} händelser som {1}.", tell_r_labelled1: "Namngav 1 händelse som {1}.", tell_r_changes: "Dess effekt ändras, så jag kan inte känna igen den själv ännu.", tell_r_unclear: "Flera laster är på samtidigt, så jag kan inte skilja dem åt. Sparat utan att namnge något.", tell_r_gone: "Den har just slutat. Försök igen.", tell_r_undone: "Återtaget.", tell_undo: "Ångra", tell_said: "Vad du sagt", tell_s_pending: "väntar på att den ska sluta", tell_s_applied: "namngiven", tell_s_unseen: "sparad, inte kopplad", tell_s_added: "tillagd", tell_s_undone: "återtagen",
mem_title: "Vad ditt hem vet", mem_sub: "Fakta du berättat för chatten. Den använder dem i varje senare chatt.", mem_empty: "Inget ännu. När du berättar något om ditt hem för chatten noteras det här.", mem_edit: "Ändra", mem_delete: "Ta bort", mem_save: "Spara", mem_cancel: "Avbryt", mem_always: "alltid", mem_failed: "Kunde inte ändras.", mem_load_failed: "Kunde inte läsa vad ditt hem vet.",
noted: "Noterat", p_always: "alltid", p_now: "nu", p_from: "från", p_until: "till", p_unclear: "tiden är oklar", checking: "Kontrollerar", ai_fallback_failed: "AI-tjänsten du valde för chatten svarade inte, så huvudtjänsten gjorde det.", ai_fallback_gone: "AI-tjänsten du valde för chatten finns inte kvar, så huvudtjänsten svarar.",
ai_title: "AI-assistent (beta)", ai_sub: "Hjälper till att namnge okända händelser och förstå apparaterna du beskriver.", ai_switch: "AI-assistent", ai_service: "AI-tjänst", ai_none: "Ingen AI Task hittades i Home Assistant. Lägg till en under Inställningar > Enheter och tjänster.", ai_pick: "Välj en AI-tjänst först.", ai_decide: "Skilj tydligt olika apparater åt utan att fråga dig", ai_ask: "Föreslå namn och svara på frågor i chatten", ai_sent: "Vad skickas?", ai_privacy: "Bara det som en förfrågan behöver skickas till AI-tjänsten du väljer: siffrorna för händelsen och för inlärningen runt den, namnen på dina apparater och det du berättat för chatten. Med en molntjänst lämnar det ditt hem. Av håller allt lokalt.", ai_save: "Spara", ai_saved: "Sparat. Integrationen laddas om en stund.", ai_error: "Det gick inte att spara. Bara en administratör kan ändra inställningar.", ai_failed: "Det gick inte att spara. Kontrollera AI-tjänsten och försök igen.",
    hh_title: "Ditt hushåll", hh_sub: "Några svar hjälper inlärningen. Hoppa över det som inte gäller.", hh_heating: "Hur hemmet värms upp", hh_have: "Vad hemmet har", hh_model: "Märke och modell (valfritt)", hh_save: "Spara", hh_saved: "Sparat. Ladda om sidan för att se det.", hh_error: "Det gick inte att spara. Bara en administratör kan ändra inställningar.", hh_failed: "Det gick inte att spara. Ladda om sidan och försök igen.", heat_district: "Fjärrvärme", heat_electric: "Direkt eluppvärmning", heat_heat_pump: "Värmepump", heat_other: "Annat (ved, olja, gas)", kind_ev: "Elbil", kind_sauna: "Elbastu", kind_air_heat_pump: "Luftvärmepump", kind_water_heater: "Elvattenberedare", kind_floor_heating: "Elgolvvärme", kind_car_heater: "Motorvärmare", kind_dishwasher: "Diskmaskin", kind_washer: "Tvättmaskin", kind_dryer: "Torktumlare", d_tap: "Tryck på en apparat för att se förbrukning och kostnad.", d_now: "Nu", d_when: "När den är på",
    d_today: "I dag", d_week: "7 dagar", d_month: "Den här månaden", d_measured: "Mäts av enheten själv",
    d_derived: "Syns i sin egen temperatur", d_named: "Namngiven av dig", d_named_on: "Namngiven av dig den {0}", d_named_auto: "Namngiven automatiskt från sin egen mätare den {0}", d_renamed_on: "Namnet ändrat av dig den {0}", d_guess: "En gissning: bekräfta om den stämmer",
    flow_base: "Alltid på", period_title: "Senaste 7 dagarna och den här månaden", p_week: "7 dagar", p_month: "Månad",
    p_none: "Samlas in från och med i dag. Titta igen i morgon.", per_total: "Totalt", fix_new: "Nytt namn", fix_make: "Märke", optional: "valfritt", fix_model: "Modell", fix_type: "Typ", fix_type_custom: "Annan typ", fix_hint: "Märke och modell hjälper Cozify att känna igen den. Exempel: Miele, WMH 121 WPS.",
    fix_rename: "Byt namn", fix_edit: "Redigera namn, märke, modell och typ", fix_confirm: "Den stämmer", fix_remove: "Ta bort", fix_wrong: "Fel eller okänd",
    fix_wrong_q: "Är gissningen fel, eller vet du inte vad det här är? Händelserna frågas om igen, och den här gissningen görs inte längre för den här sortens förbrukning.",
    fix_remove_q: "Ta bort den här apparaten? Dess händelser frågas om igen.",
    misplaced: "Mätaren reagerar aldrig på {0} enheter. Ligger de i rätt rum?",
    q_started: "startade något som drog", q_for: "i",
    q_times: "{0} liknande händelser på sistone. Att namnge en namnger oftast de liknande också; korta kan behöva ett eget namn.", q_tap: "Tryck på vad det var:",
    q_other: "Något annat? Skriv namnet", q_save: "Spara namn", q_never: "Fråga aldrig om detta",
    q_watch: "Vet inte, fortsätt bevaka", q_watch_d: "Stannar kvar i inlärningen. Du får frågan igen när det finns mer att gå på.", q_never_d: "Lämnas utanför inlärningen", watching: "bevakas", watch_only: "Bevakar {0} händelser du inte kände igen",
    news_more: "Du kände inte igen den här. {0} liknande har setts sedan dess.", news_guess: "Du kände inte igen den här. Det finns en ny gissning: {0}.", watch_card: "Du kände inte igen den här. Du får frågan igen när det finns mer att gå på.",
    r_watch: "Bevakar {0} händelser", r_watch1: "Bevakar 1 händelse",
    q_done: "Allt är besvarat. Nya händelser visas här när något okänt startar.", q_phase1: "en fas", q_phaseN: "{0} faser", ph_even: "{0} totalt, cirka {1} på vardera av {2}", ph_uneven: "{0} totalt: {1}", ph_part: "{1} på {0}", ph_and: "och", ph_total: "totalt",
    set_features: "Funktioner", set_just: "Berätta vad som just slagits på", set_just_d: "Fråga på telefonen vad en ny, tydligt igång last är. Aldrig på natten.", set_phone: "Telefon för frågor", set_phone_d: "Dit frågorna skickas.", set_on: "På", set_off: "Av", set_learn: "Använd för inlärning", set_learn_d: "Lär sig apparaterna från den här mätaren.", set_learn_s: "Inlärning", set_show_s: "Dashboard",
    set_show: "Visa på dashboarden", set_show_d: "Ger mätaren en egen flik i dashboarden Cozify Energy.", set_hidden: "Mätare som inte används", set_unnamed: "Namnlös mätare",
    set_rooms: "Rum", set_rooms_d: "Vilka enheter som finns i vilket rum", choose_rooms: "Välj rum",
    ask_title: "AI-assistent (beta)", ask_off: "AI-assistent (beta): av", ask_off_d: "Slå på: Inställningar > AI-assistent", ask_hint: "Fråga, berätta eller rätta", similar: "{0} liknande", f_all: "Alla", f_running: "Pågår", f_guess: "Gissningar", t_none: "Inga apparater än", t_wait: "Laddar apparater…", t_none_on: "Inget är igång nu", t_none_guess: "Inga gissningar att kontrollera", ask_new: "Ny chatt", k_app: "Apparat", k_guess: "Gissning: bekräfta eller byt namn", k_event: "Okänd händelse", k_close: "Stäng", k_open: "Tryck för att svara", ask_about_app: "Om den här apparaten", ask_scope_app: "Din fråga gäller bara den här apparaten.", ask_regarding: "Om {0}:", ask_about: "Om den här händelsen", ask_scope: "AI-assistenten ser just den här händelsen, de andra grupperna av namnlösa händelser och dina apparater.", ask_send: "Skicka", ask_failed: "Jag fick inget användbart svar från {0}. Försök igen, eller formulera om.", ask_uses: "Svaren kommer från AI-assistentens AI-tjänst: {0}", ask_done: "Klart.", ch_add: "Lägga till {0} som apparat?", ch_stop: "Sluta använda sensorn för {0}?", ch_link: "{0} laddar alltid {1}: namnge och koppla ihop?", ch_remember: "Kom ihåg: {1}", ch_undo: "Ångra", ch_undone: "Ångrat.", ch_skipped: "Förstod inte:", ask_name: "Namnge den här händelsen {1}?", ask_do: "Gör det", fix_reading: "Läser det du skrev…", fx_rename: "Byta namn på {0} till {1}?", fix_merge: "Slå ihop {0} med {1}?", fx_remove: "Ta bort {0} och det som lärts om den?", fix_change_type: "Ändra typ för {0} till {1}?", fix_failed: "Kunde inte avgöra vilken apparat och vad som ska ändras. Försök igen.", fix_done: "Klart.", tell_confirm: "Namnge dessa steg", tell_reading: "Läser det du skrev…", tell_waiting: "Väntar tills tidsfönstret är slut och tittar sedan.", tell_proposal: "Jag hittade {0} korta händelser mellan {2} och {3} som kan vara {1}. Namnge dem som {1}?", tell_proposal1: "Jag hittade 1 kort händelse mellan {2} och {3} som kan vara {1}. Namnge den som {1}?", tell_yes: "Ja, namnge dem {1}", tell_yes1: "Ja, namnge den {1}", tell_no: "Nej", tell_general: "Det här gäller ditt hem i allmänhet, inte de {0} händelser du valde.", tell_blocked: "Det går inte att lära sig av ett enda fönster.", tell_none: "Hittade inga steg i det fönstret.", tell_failed: "Kunde inte läsa det. Försök igen.", tell_done: "Klart. Inlärningen har sparat det.", q_explain: "Varför detta förslag?", q_ai_explains: "Förklaring:", q_ask: "Vad kan det här vara?", q_asking: "Frågar…", q_ask_failed: "Inget svar. Försök igen", q_ai_note: "AI-förslag:", q_else: "Något annat…", q_many: "Mer än en sak…", q_many_on: "Tryck på två eller fler ovan och spara", q_many_save: "Spara som igång samtidigt", q_big: "Det är mer än de flesta enskilda apparater drar. Det kan vara flera samtidigt.", hints_n: "Ledtrådar ({0})",
    settings: "Inställningar", set_more: "Mer",
    set_configure: "Ändra inställningar", set_configure_d: "Hus och rum, hushåll, inlärning, entitetsnamn",
    set_report: "Rapportera ett fel", set_report_d: "Ett färdigt mejl till supporten",
    set_learning: "Inlärningsdetaljer", set_learning_d: "Ledtrådar, rum och vad inlärningen har hittat", set_repairs: "Meddelanden och reparationer", set_repairs_d: "Sådant som behöver din uppmärksamhet",
    set_note: "Apparatinlärningens inställningar finns under Ändra inställningar. När du ändrar dem laddas integrationen om en kort stund.",
    disclaimer: "Cozify stöder den här integrationen i mån av möjlighet. Den är ett bidrag till ekosystemet från Cozify och är öppen för gemenskapen att utveckla vidare.",
    today_flow: "Vart elen gick i dag", flow_title: "Vart elen gick", flow_week: "7 dagar", flow_month: "Månad",
    flow_unknown: "Oidentifierat", flow_other: "Övrigt", flow_small: "Övrigt", flow_known: "identifierat", flow_none: "Ingen förbrukning uppmätt ännu i dag",
    flow_total: "I dag", q_waiting: "{0} till att namnge", t_all: "Visa alla", unused_today: "{0} oanvända i dag", unused_week: "{0} oanvända på 7 dagar", unused_month: "{0} oanvända den här månaden",
    g_title: "{0} liknande händelser", g_same: "{0} gånger {1} mellan {2} och {3}: något drog ungefär {4} i {5}", g_span: "{0} gånger mellan {1} {2} och {3} {4}: något drog ungefär {5} i {6}",
    g_about: "cirka {0}", g_gap: "Oftast cirka {0} mellan.", g_gap_often: "Ofta cirka {0} mellan.", g_s: "{0} s", g_r_runs: "{0} körningar på {1} dagar. ", g_r_block1: "Ett jämnt block på cirka {0}.", g_r_blocks: "Ett jämnt block på cirka {0} varje gång.", g_r_heat: "Ett block på cirka {0}, sedan korta pulser ungefär var {1}.", g_r_pulses: "Cirka {0} åt gången, var {1}.", g_r_bursts: "Oregelbundna skurar på cirka {0}.", g_min: "{0} min", g_h1: "1 timme", g_h: "{0} timmar", g_d1: "1 dygn", g_d: "{0} dygn", q_all: "Visa alla {0} namn", q_hide: "Visa färre", q_none: "Inget att trycka på än: skriv vad det var.", g_all: "Ditt svar gäller alla {0}, även de korta.", g_fold: "Visa eller dölj de enskilda händelserna",
    ask_scope_group: "AI-assistenten ser de här {0} händelserna, de andra grupperna av namnlösa händelser och dina apparater.", ask_name_all: "Namnge alla {0} händelser {1}?", ask_do_all: "Gör det för alla {0}", ask_name_btn: "Namnge alla {0}: {1}",
    r_name: "Namngav {0} händelser", r_name1: "Namngav 1 händelse", r_ignore: "Ignorerade {0} händelser", r_ignore1: "Ignorerade 1 händelse", r_changed: " ({0} hade ändrats under tiden)", q_today: "Idag", q_yesterday: "Igår", q_min: "min", q_min1: "minut", running_w: "Igång",
    off_w: "Av", standby_w: "Standby", today_w: "i dag", 
    followed_more: "{0} enheter till följs, används inte än",
    strategy_desc: "Apparaterna som känns igen i din elmätare och vart elen gick. Slå på Avancerat för att se hur inlärningen går.",
    meter_h: "Husets mätare", no_hints: "Inga ledtrådar ännu.",
    fq_saved: "Sparade {0} händelser som {1}, {2}, eftersom {3}.", fq_saved1: "Sparade 1 händelse som {1}, {2}, eftersom {3}.", fq_undo: "Ångra", fq_why_announced: "du sa det i förväg", d_announced_on: "Testad {0}: den gick när du sa att den skulle göra det.", fq_why_tap: "du tryckte på ett namn", fq_why_chat: "du svarade i chatten", fq_why_statement: "du berättade vad som var på", fq_why_notification: "du svarade på en avisering", fq_why_service: "du körde en åtgärd", fq_why_rename: "du bytte namn", fq_why_delete: "du tog bort den",
    ed_save: "Spara", ed_saved: "Sparat.", ed_delete: "Ta bort {0}", ed_same_q: "”{0}” är redan en apparat. Är det samma apparat?", ed_same_yes: "Ja, samma apparat", ed_no: "Nej",
    ed_del_q: "Ta bort {0}? {1}. Du kan ångra det.", ed_ev0: "Inga händelser har det namnet", ed_ev1: "1 händelse blir okänd", ed_evn: "{0} händelser blir okända",
    ed_pat0: "inget inlärt försvinner", ed_pat1: "1 inlärt mönster försvinner", ed_patn: "{0} inlärda mönster försvinner", ed_del_yes: "Ta bort", ed_cancel: "Avbryt",
    ed_renamed: "Bytte namn från {0} till {1}.", ed_deleted: "Tog bort {0}.", ed_undo: "Ångra", ed_undone: "Återställt.",
    cq_maybe: "Kanske:", w_head: "Varför {0}?", w_power: "den här lasten är cirka {0} W och {1} drar vanligtvis cirka {2} W", w_len: "den gick {0}; {1} går vanligtvis {2} till {3}", w_ph1: "en enfaslast, som {0} vanligtvis är", w_ph3: "en trefaslast, som {0} vanligtvis är", w_night: "den startade på natten, då {0} ofta används", w_day: "den startade på dagen, då {0} ofta används", cq_est: "Räknas som en uppskattning på cirka {0} W i genomsnitt.", cq_test: "Testa", cq_test_again: "Testa igen", cq_leave: "Låt det vara så fortsätter jag att följa den.", cq_count_link: "eller räkna den som en uppskattning utan test", cq_more: "Mer", cq_less: "Mindre", cq_other: "Testa på ett annat sätt", cq_one_seen: "Sågs {0}: cirka {1} W{2}, i {3}.", cq_other_after: "Du kan också testa på ett annat sätt, till exempel genom att dra ur kontakten i 15 minuter.", cq_retry_unsteady: "Försök igen när den stora lasten är av.", cq_t_wait_run: "Väntar på att {1} ska börja gå. Sedan säger jag när du ska {2}. Upp till {0} minuter.", cq_busy: "Ett annat test pågår: {0}.", cq_other_ex: "Testa den genom att dra ur kontakten i 15 minuter", cq_t_wait: "Väntar på att {1} ska ta paus. Sedan säger jag när du ska {2}. Upp till {0} minuter.", cq_t_wait2: "Vänta, den går just nu. Jag säger till när den tar paus.", cq_t_ready: "Nu: {0}, tryck sedan på ”Jag gjorde det”.", cq_didit: "Jag gjorde det", cq_t_watch: "Följer … {0} s", cq_t_hold: "Låt den vara på i {0} minuter. Jag påminner dig kl. {1}.", cq_t_left: "{0} kvar", cq_t_stop: "Avbryt testet", cq_t_off: "Nu: {0}.", cq_on_phase: " på fas {0}", cq_v_proven: "Bevisat: den startade {0} s efter ditt tryck, +{1} W{2}, och gick utan sin vanliga paus i {3} minuter.", cq_v_none: "Ingen förändring syntes på 2 minuter. Den här lasten är troligen inte {0}.", cq_v_unclear: "Oklart: mätvärdena gav inget tydligt svar den här gången. Försök igen senare.", cq_v_other_phase: "Oklart: förändringen syntes på fas {0}, inte där den här lasten finns. Försök igen senare.", cq_v_noisy: "Oklart: den här fasen är för ojämn just nu för att se en så liten förändring. Försök igen senare.", cq_v_size: "Oklart: förändringen var mycket större än den här lasten, så något annat ändrades troligen också. Försök igen senare.", cq_v_stopped: "Oklart: lasten föll tillbaka innan tiden var slut, så det är inte säkert att förstärkningen orsakade det. Försök igen senare.", cq_v_stopped_early: "Oklart: testet avbröts för tidigt för att kunna avgöra. Försök igen senare.", cq_v_maybe_own_start: "Oklart: den här lasten kan ha startat av sig själv just då. Försök igen senare.", cq_v_no_pause: "Oklart: jag såg ingen paus i tid. Försök igen senare.", cq_t_unsteady: "Något stort slår på och av på den här fasen just nu, så jag kan inte se {0}. Jag väntar vidare; det går bäst när det är av.", cq_v_unsteady: "Oklart: något stort slog på och av på den här fasen, så jag kunde inte se {1}. Försök igen när det är av.", cq_v_no_start: "Oklart: jag såg inte att {1} startade i tid. Försök igen senare.", cq_v_no_return: "Oklart: jag såg inte att den kom tillbaka när kontakten sattes i igen, så jag kan inte avgöra det. Försök igen senare.", cq_v_too_short: "Oklart: den var urdragen för kort tid för att kunna avgöra. Försök igen senare.", cq_v_timeout: "Oklart: testet tog för lång tid, så mätvärdena går inte längre att lita på. Försök igen senare.", cq_v_no_data: "Oklart: mätaren slutade skicka värden, så jag kunde inte se förändringen. Försök igen senare.", cq_ev_tested: "Testat {0}: {1}", cq_tv_proven: "bevisat, +{0} W{1}, {2} s efter trycket.", cq_tv_none: "ingen förändring på 2 minuter.", cq_tv_unclear: "oklart, försök igen senare.", cq_sensor_hint: "En sensor i eller bredvid den hjälper mig att hitta den.", cq_sensor_choose: "Välj sensor", cq_sensor_change: "Byt sensor", cq_sensor_close: "Stäng", cq_sensor_in: "{0} sitter i eller bredvid den.", cq_sensor_out: "Ta bort den", cq_sensor_none: "Jag hittade ingen temperatursensor eller mätande kontakt i ditt hem.", cq_sensor_plug: "kontakt", cq_sensor_other: "Dess sensor följer en annan last: cirka {0} W{1}.", cq_sensor_phase: "på fas {0}", cq_v_no_step: "Oklart: jag såg ingen förändring på cirka {2} W på någon fas inom en minut från den tid du sa. Försök igen senare.", cq_v_other_step: "Oklart: jag såg cirka {2} W på fas {0} kl. {3}, inte på fas {4} där jag letade efter {1}. Den kan sitta på fas {0}.", cq_tr_no_step: "oklart, jag såg ingen förändring på någon fas runt den tid du sa.", cq_tr_no_pause: "oklart, jag såg ingen paus i tid.", cq_tr_no_start: "oklart, jag såg inte att {0} startade i tid.", cq_tr_unsteady: "oklart, något stort slog på och av på den här fasen.", cq_tr_noisy: "oklart, den här fasen var för ojämn för att se en så liten förändring.", cq_tr_size: "oklart, förändringen var mycket större än den här lasten.", cq_tr_stopped: "oklart, lasten föll tillbaka innan tiden var slut.", cq_tr_stopped_early: "oklart, testet avbröts för tidigt.", cq_tr_other_phase: "oklart, förändringen syntes på fas {1}, inte där den här lasten finns.", cq_tr_maybe_own_start: "oklart, den här lasten kan ha startat av sig själv just då.", cq_tr_no_return: "oklart, jag såg inte att den kom tillbaka när kontakten sattes i.", cq_tr_too_short: "oklart, den var urdragen för kort tid.", cq_tr_timeout: "oklart, testet tog för lång tid.", cq_tr_no_data: "oklart, mätaren slutade skicka värden.", cq_v_proven_before: "Bevisat: den startade {0} s innan du tryckte, +{1} W{2}, och gick utan sin vanliga paus i {3} minuter.", cq_tv_proven_before: "bevisat, +{0} W{1}, {2} s före trycket.", cq_t0: "Troligen {0}", cq_t0_maybe: "Möjligen {0}", cq_kt_fridge: "kyl", cq_kt_freezer: "frys", cq_kt_wine_cooler: "vinkylare", cq_one_maker_close: "Den drar ungefär lika mycket som tillverkaren anger: {0} kWh per år mot {1}.", cq_one_maker_far: "Den drar {0} kWh per år; tillverkaren anger {1}.", cq_one_range_in: "Den drar vad en {0} vanligtvis drar: cirka {1} kWh per år, typiskt {2} till {3}.", cq_one_range_out: "Den drar {1} kWh per år; en {0} drar vanligtvis {2} till {3}.", cq_one_meter: "Mätaren visar cirka {0} kWh per år.", cq_ev_model: "Modell: {0}.", cq_point: "Ett snabbtest avgör saken: du ska {0}, i cirka {1} minuter.", cq_sug: "Förslag", cq_close: "✕ Stäng", cq_ev_make: "Märke: {0}.", cq_title: "En liten last i din mätare", cq_t: "Troligen {0}, din {1}", cq_t_maybe: "Möjligen {0}, din {1}", cq_k_fridge: "kyl", cq_k_freezer: "frys", cq_k_wine_cooler: "vinkylare", cq_why: "Därför tror jag det", cq_ev_meter: "Mätaren visar en last på cirka {0} W när den går, {1} av var {2}:e minut. Det är {3} W i genomsnitt, cirka {4} kWh per år.", cq_ev_maker: "Tillverkaren anger för den här modellen {0} kWh per år, alltså {1} W i genomsnitt. Mätaren ligger {2} % ifrån.", cq_ev_maker_src: "Tillverkaren anger för den här modellen {0} kWh per år, alltså {1} W i genomsnitt (källa: {2}). Mätaren ligger {3} % ifrån.", cq_ev_range: "Ingen modell är känd, så jag jämför med det vanliga intervallet för {0}: {1} till {2} W i genomsnitt (ett typiskt intervall, inte en mätning av din apparat). Mätarens {3} W är {4}.", cq_in: "inom det", cq_out: "utanför det", cq_ev_signs: "Dessutom: {0}.", cq_s_phase: "den sitter på fas {0}", cq_s_day: "den går dag och natt", cq_s_regular: "rytmen är regelbunden", cq_ev_similar: "Kan också vara: {0}, som är ungefär lika stor.", cq_sure_fits: "Passar bra, inte bevisat.", cq_sure_possible: "Möjligt, inte bevisat.", cq_count: "Räkna som {0}", cq_not: "Inte den här", cq_watch: "Fortsätt bevaka", cq_counted: "Räknas som {0}, som en uppskattning på cirka {1} W i genomsnitt. Du kan ångra det.", cq_not_done: "Uppfattat, den räknas inte som {0}.", cq_undo: "Ångra", ao_fits: "Troligen den här, inte bevisat.", ao_poss: "Möjligen den här, inte bevisat.",
    ed_ph_make: "t.ex. Miele", ed_ph_model: "t.ex. WMH 121 WPS", ed_f_name: "Namn", ed_f_type: "Typ", ed_f_type_custom: "Annan typ", ed_f_make: "Märke (valfritt)", ed_f_model: "Modell (valfritt)", ed_title: "Redigera", ed_desc: "Namn, typ, märke och modell", fq_why_auto: "den kändes igen automatiskt från enhetens egna värden", fq_recent: "Senaste inlärning", fq_recent_d: "Vad som sparades, för vilka tider och varför. Ångra tar tillbaka precis de händelserna.", fq_recent_none: "Inget har lärts ännu.", fq_undone: "Ångrad", fq_events: "{0} händelser", fq_events1: "1 händelse", fq_title: "Vad var det här?", ah_title: "Fråga AI:n (beta)", d_because: "Eftersom {0}.", d_because_old: "Namngiven innan skälen sparades.", fix_q: "Stämmer det?", fix_unsure: "Osäker", fix_unsure_d: "Behåll den som gissning tills vidare", pn_close: "Stäng", pn_power: "Effekt", pn_length: "Vanlig längd", pn_times: "Gånger", pn_started: "Startade", pn_name_it: "Namnge", pn_hint: "Tryck på ett namn för att fylla i det, eller skriv ett eget. Inget sparas förrän du trycker Spara.", pn_save_all: "Spara för alla {0} gånger", pn_save: "Spara", pn_times_show: "Visa alla gånger", pn_times_hide: "Dölj gångerna", pn_ai: "Fråga AI:n om det här (beta)", sh_left: "Sparade, men inte i listan", sh_why_no_type: "ingen typ sparad", sh_why_no_brand: "inget märke sparat", sh_why_no_model: "ingen modell sparad", sh_why_unusable_model: "modelltexten kan inte delas", sh_why_unusable_brand: "märkestexten kan inte delas", sh_why_same: "samma modell som en annan", ao_found: "Hittad i din mätare: en liten last på cirka {0} W som går cirka {1} minuter av var {2}", ao_found_maker: "tillverkarens uppgift för modellen är cirka {0} W", ah_title_q: "Eller fråga AI:n om det här (beta)", ah_help: "Beskriv vad det var, eller ställ en fråga. Inget ändras förrän du trycker Ja.", ah_help_home: "Ställ en fråga eller berätta något. Inget ändras förrän du trycker Ja.", ah_scope_home: "AI:n ser dina apparater, ditt hem och grupperna av namnlösa händelser.", ah_off: "Slå på AI-hjälp (beta)", ah_off_d: "Föreslår namn på okända händelser och svarar på dina frågor. Av som standard.", ah_none: "Ingen AI-tjänst är inställd i Home Assistant ännu. Lägg till en AI Task där, sedan kan den slås på här.", ah_pick: "Välj AI-tjänst att slå på:", ah_busy: "Slår på…", ah_err: "Det gick inte att slå på. En administratör kan slå på den under Inställningar.", fq_ph1: "fas {0}", fq_phN: "fas {0}", fq_ph3: "alla tre faser", fq_small: "Något litet", fq_medium: "Något medelstort", fq_large: "Något stort", fq_sec: "ungefär {0} sekunder", fq_min: "ungefär {0} minuter", fq_min1: "ungefär en minut", fq_times: "{0} gånger sedan {1}", fq_once: "den {0}", fq_dont: "Jag vet inte", fq_dont_d: "Fortsätt att titta på det", fq_calm: "Inget att svara på just nu. Nya saker visas här när något okänt startar.", fq_more: "Fler sätt att lära", fq_more_d: "Slå på den, berätta om en apparat, skriv ett namn", fq_names: "Mina bästa gissningar", fq_more_q: "{0} saker till att titta på", fq_more_q1: "1 sak till att titta på", fq_open: "Öppna listan", d1_title: "Det här vet vi redan om ditt hem", d1_sub: "Från de timmar Home Assistant redan har sparat.", d1_learning: "Lär känna ditt hem. Kom tillbaka i morgon.",
    d1_always: "Alltid på", d1_always_w: "{0} W", d1_always_year: "ca {0} kWh per år", d1_always_cost: "ca {0} kWh och {1} per år",
    d1_car: "Billaddning", d1_car_pct: "{0} % av din energi", d1_car_atleast: "minst {0} % av din energi", d1_car_none: "ingen sedd",
    d1_heavy: "Dagar med kraftig uppvärmning", d1_heavy_val: "{0} av {1} dagar", d1_ident: "Identifierat hittills", d1_ident_val: "{0} %", d1_est: "uppskattat",
    d1_next: "Nästa bästa steg", d1_step_always_on: "Bekräfta vad som alltid är på", d1_step_check_new: "Kontrollera ett förslag: {0}, sett i din mätare", d1_step_check: "Kontrollera ett förslag: {0}, troligen din {1}", d1_step_check_more: "och {0} till", d1_step_test: "Test pågår: {0}", d1_step_teach: "Namnge det inlärningen frågar om",
    d1_step_plug: "Lägg till ett smart uttag på din största apparat", d1_step_wait: "Fortsätt: det blir bättre varje dag", d1_step_done: "Inget behövs. Allt är klart.", d1_step_turnon: "Lär en apparat genom att slå på den", pg_title: "{0} % av din energi identifierad", pg_measured: "Mätt", pg_recognised: "Igenkänd", pg_always: "Alltid på, bekräftad", pg_learning: "Lär sig fortfarande", pg_learning_sub: "Siffran visas här när det finns nog för att vara säker.", pg_gain: "ungefär {0} kWh per dag", pg_go: "Gå dit",
    ao_title: "Alltid på", ao_sub: "Saker som använder el hela tiden. Bekräfta, ändra eller ta bort var och en.", ao_sub_short: "Saker som använder el hela tiden. Bekräfta alla, eller öppna detaljerna för att ändra eller ta bort en.", ao_confirm: "Bekräfta", ao_remove: "Ta bort",
    ao_add: "Lägg till något som alltid är på", ao_name: "Vad är det?", ao_watts: "Watt (valfritt)", ao_save: "Lägg till", ao_cancel: "Avbryt",
    ao_explained: "{0} W av {1} W förklarat", ao_left: "{0} W ännu inte förklarat", ao_over: "Din lista är över det vi mäter, så den skalas ner.",
    ao_more: "Visa {0} till", ao_fewer: "Visa färre", ao_typical: "typiskt {0} W", ao_none: "Inget föreslaget ännu.", ao_show: "Visa listan", ao_hide: "Dölj listan", ao_all: "Bekräfta alla", ao_details: "Visa detaljer", ao_nodetails: "Dölj detaljer", ao_preview: "Att bekräfta alla förklarar ungefär {0} W av {1} W", ao_confirmed: "bekräftad",
    sh_raw: "Visa råfilen", sh_see: "Se exakt vad som delas", sh_hide: "Dölj vad som delas", sh_title: "Vad som skulle delas", sh_off: "Delning är av. Inget lämnar ditt hem. Det här är filen som skulle erbjudas om du slog på den.",
    sh_on: "Delning är på.", sh_none: "Inget ännu. Bara apparater du namngav medan de gick, med en typ, räknas.", sh_count: "{0} apparat(er) i filen",
    sh_note: "Bara typ, märke, modell, avrundad effekt, varaktighet och antal. Inga namn, rum, platser, tider eller enhets-id.",
    to_title: "Lär genom att slå på", to_sub: "Namnge en apparat, slå på den och se hur den lärs in.", to_name: "Vad slår du på?", to_start: "Starta",
    to_waiting: "Slå på den nu. Jag väntar på ändringen…", to_running: "Såg den: ca {0} W. Låt den gå och tryck på knappen när den är av.",
    to_running_more: "Vissa apparater slår av och på av sig själva, som en spis eller ugn. Fortsätt titta tills den verkligen är klar.",
    to_off: "Den är av nu", to_cancel: "Avbryt", to_done: "Sett: ca {0} W{1}, i {2}.", to_pulsing: ", slår av och på", to_save: "Spara", to_again: "Försök igen",
    to_saved: "Inlärt: {0}. Kör den en gång till för att bli säkrare.", to_more: "En gång till", to_finish: "Klart", to_undo: "Ångra",
    to_not_seen: "Inget ändrades som jag kunde se. Kontrollera att den verkligen är på och försök igen.",
    to_too_small: "Det är för litet för att ses säkert. Försök igen när resten av hemmet är lugnt.",
    to_noisy: "Hemmet är för livligt just nu för att se en liten ändring. Försök igen i ett lugnt ögonblick.", to_timeout: "Jag tappade de levande mätvärdena. Försök igen.",
    to_quiet: "Lugn nivå {0} W, en ändring måste vara minst {1} W", to_min: "{0} min", to_sec: "{0} s", to_own: "Inte igenkända ännu:",
    eu_title: "Din vecka i pengar", eu_sub: "De sju senaste hela dagarna, från timmar och priser som redan är sparade.", eu_week: "Senaste 7 hela dagarna", eu_vs: "{0} % mot veckan före",
    eu_top: "Kostar mest", eu_est: "uppskattat", eu_tips: "Billigare tid på dygnet", eu_tip: "{0} startar oftast kl. {1}:00. Start kl. {2}:00 skulle kosta {3} % mindre, ca {4} per år.",
    eu_kwh: "{0} kWh", eu_up: "{0} % mer energi än veckan före", eu_down: "{0} % mindre energi än veckan före",
    pf_title: "Enheter som hittats i ditt hem", pf_sub: "Det här är vad inlärningen hittat och vad den använder var och en till.", pf_summary: "{0} hittade, {1} används, {2} lär sig",
    pf_using: "Används", pf_estimated: "Används (uppskattad)", pf_learning: "Lär sig fortfarande hur den är kopplad. Det hjälper att slå på och av den en gång.",
    pf_mirror: "Visar husets mätare, så den används inte", pf_fast: "Slår om snabbare än den rapporterar, så den räknas med sin egen energi",
    pf_show: "Visa enheterna", pf_hide: "Dölj enheterna", pf_w: "{0} W", pf_none: "Ingen enhet som mäter sin egen effekt har hittats ännu.",
  },
  fi: {
    now: "Nyt", overview: "Yleiskatsaus", teach: "Opeta", appliances: "Laitteet", banner_n: "{0} asiaa tarvitsee nimen", banner_n1: "1 asia tarvitsee nimen", banner_d: "Noin minuutti. Napauta vastataksesi.", teach_done: "Ei vastattavaa nyt.", known_pct: "{0} % tunnettu", today_kwh: "Tänään tähän mennessä", cost_today: "Kustannus tänään", cost_usual: "Tavallinen päivä {0}", cost_usual_s: "Normaali {0}", price_c: "Hinta per kWh", power_kw: "Teho nyt", last24: "Viimeiset 24 tuntia", plug: "Pistorasia", power_now: "Teho", price_now: "Hinta", running: "Tunnistetut laitteet",
    none_named: "Laitteita ei ole vielä nimetty. Nimeä tapahtuma alla, niin se saa oman korttinsa tähän.",
    name_events: "Nimeä tapahtumia", pick: "Nimettävä tapahtuma", name: "Nimi", category: "Luokka", do_name: "Nimeä",
    do_ignore: "Ohita", unknown: "Tuntemattomat tapahtumat",
    unknown_help: "Valitse tapahtuma, kirjoita mikä se oli ja paina Nimeä. Anna samalle laitteelle sama nimi, vaikka teho vaihtelisi.",
    no_unknown: "Ei tuntemattomia tapahtumia juuri nyt.", learning_off: "Laitteiden tunnistus on pois päältä",
    learning_off_text: "Laitteiden tunnistus ei ole käynnissä tällä mittarilla. Katso **Asetukset → Laitteet ja palvelut → Cozify**.",
    integration: "Integraatio", learn_history: "Opi historiasta",
    learn_confirm: "Käydäänkö viimeisen 7 vuorokauden historia läpi laitteiden varalta? Se kestää muutaman minuutin eikä lähetä ilmoituksia.",
    learning_running: "Oppii…", days: "vrk", learning: "Oppiminen", unknown_cycles: "Tuntemattomat jaksot",
    auto: "Tunnistettu automaattisesti", labelled: "Sinun nimeämäsi", masked: "Maskattu (sähköauto ym.)", ignored: "Ohitettu",
    followed: "Seuratut laitteet", power_w: "teho", temperature: "lämpötila", switches: "kytkimet/ilmasto",
    subtracted: "Vähennetty teho nyt", model: "Koulutettu malli", loaded: "ladattu", none: "ei",
    history_running: "Historiasta oppiminen käynnissä", day_of: "vrk {0}/{1}", cycles_so_far: "jaksoa tähän mennessä",
    started: "alkoi", history_last: "Viimeisin historiasta oppiminen", cycles: "jaksoa", unknown_l: "tuntematonta",
    known_l: "jo tunnettua", metered: "Mittaavat laitteet", device: "Laite", status: "Tila",
    subtracting: "vähennetään", learning_n: "oppii", mirror: "mittari itse", no_metered: "Tehoa mittaavia laitteita ei löytynyt.",
    hints: "Vihjeet", phase_short: "vaihe", starting: "Home Assistant käynnistyy. Sivu avautuu itsestään hetken kuluttua.",
    no_meter: "Lisää ensin laitteiden tunnistus kohdassa Asetukset → Laitteet ja palvelut → Cozify.",
    opt_advanced: "Edistynyt: Oppiminen-välilehti", opt_luxury: "Ylelliset kortit (vaatii button-cardin Marketplacesta)",
    opt_entry_id: "Mittari", when: "Milloin", suggestion: "Ehdotus",
    q_title: "Mikä se oli?", u_title: "Näin sitä käytetään", u_runs: "Käy noin {0} kertaa vuorokaudessa",
    u_runs_rare: "On käynyt {0} kertaa kahdessa viikossa", u_len: "noin {0} kerrallaan", u_daily: "noin kerran vuorokaudessa", u_dayn: "noin {0} päivän välein", u_everyh: "noin {0} tunnin välein", u_every: "noin {0} välein",
    u_power: "ottaa noin {0}", u_on: "vaiheella {0}", u_phase1: "yhdellä vaiheella", u_phaseN: "{0} vaiheella",
    u_instant: "käynnistyy heti täydellä teholla", u_ramps: "teho nousee hitaasti", u_resistive: "pelkkää lämpöä (ei moottoria)", u_heat_part: "ohjelman lämmitysvaihe",
    u_motor: "siinä on moottori tai kompressori", u_part_night: "enimmäkseen yöllä", u_part_morning: "enimmäkseen aamulla",
    u_part_day: "enimmäkseen päivällä", u_part_evening: "enimmäkseen illalla", u_last: "Viimeisimmät käynnistykset",
    u_none: "Käyttökertoja on vielä liian vähän käytön kuvaamiseen.", u_min: "min", u_h: "h", u_use: "Kulutus",
    setup_hint: "Aloita: kolme kysymystä kodistasi",
ai_home: "Kodin tiedot", ai_home_d: "Vasta kun vastaat Kyllä keskustelun kysymykseen, se saa myös kotisi nimen, alueet, mittarisi sarjanumeroineen, oliko joku kotona kunkin tapahtuman aikana (vain joku tai ei kukaan, ei koskaan kuka) ja mitkä muut laitteet muuttuivat samaan aikaan, kun se toistuu. Tiedot lähetetään yllä olevalle tekoälypalvelulle, eikä niihin koskaan kuulu koordinaatteja, osoitteita, tunnisteita eikä ihmisten nimiä. Pilvipalvelun kanssa tiedot poistuvat kodistasi.", ai_home_unanswered: "ei vielä vastattu (kysytään keskustelussa)", ai_home_change: "Muuta", consent_q: "Saanko katsoa myös, milloin joku oli kotona ja mikä muu kävi samaan aikaan? Tämä lähetetään palvelulle {0}.", consent_yes: "Kyllä", consent_no: "Ei",
ai_advanced: "Lisäasetukset", ai_chat: "Tekoälypalvelu keskustelulle", ai_quick: "Tekoälypalvelu nopeille tehtäville", ai_same: "Sama kuin pääpalvelu", ai_model: "malli", ai_model_unknown: "malli ei tiedossa", ai_suggested: "Ehdotus", ai_cost: "voi maksaa enemmän kysymystä kohden",
ai_why_chat: "Suurempi malli päättelee keskustelussa paremmin; se", ai_why_quick: "Pieni, nopea malli riittää nopeisiin tehtäviin ja maksaa vähemmän.", ai_chat_d: "Keskustelu ja päättely: kirjoittamasi kysymykset.", ai_quick_d: "Nopeat tehtävät: kuvauksen lukeminen, nopeat ehdotukset, selitykset ja selvät päätökset.",
ai_more: "Lisää toinen AI Task Home Assistantiin, niin voit valita eri mallin keskustelulle ja nopeille tehtäville.", ai_more_link: "Avaa integraatiot",
rep_title: "Näyttääkö jokin vialta?", rep_sub: "Tämä näyttää sovelluksen viasta. Voit ilmoittaa siitä Cozifylle. Mitään ei lähetetä itsestään.", rep_btn: "Ilmoita tämä Cozifylle", rep_own: "Omin sanoin", rep_draft: "Tekoälyn kirjoittama luonnos (voit muokata sitä)", rep_prepare: "Valmistele viesti", rep_open: "Avaa sähköpostisovellukseni", rep_file: "Raporttitiedosto (liitä se, jos voit)", rep_nosend: "Mitään ei lähetetä, ennen kuin lähetät viestin omasta sähköpostisovelluksestasi.", rep_fail: "Raportin valmistelu ei onnistunut.", rep_cancel: "Sulje", rep_happened: "Mitä tapahtui", rep_expected: "Mitä odotettiin", rep_suggest: "Korjausehdotus (vain ehdotus)",
tell_changing: "vaihteleva teho",
tell_btn: "Kerro laitteesta", tell_sub: "Jokin on päällä, mitä ei tunnistettu, tai haluat lisätä laitteen.", tell_name: "Nimi", tell_known: "Tai valitse oma laitteesi", tell_all: "Näytä kaikki {0} nimeä", tell_fewer: "Näytä vähemmän", tell_brand: "Merkki (valinnainen)", tell_model: "Malli (valinnainen)", tell_text: "Mikä se on ja miten käytät sitä (valinnainen)", tell_when: "Milloin?", tell_now: "Se on päällä nyt", tell_used: "Käytin sitä juuri", tell_earlier: "Aiemmin", tell_add: "Lisää vain", tell_time: "Milloin se oli?", tell_which_on: "Mikä niistä se on?", tell_which_ev: "Mikä niistä se oli?", tell_kw_since: "{0} alkaen {1}", tell_ev_line: "{0} {1} · {2} · {3} min", tell_guessed: "arvattu: {0}", tell_dont_see: "En näe sitä", tell_none_on: "Mitään tunnistamatonta ei ole nyt päällä. Valitse \"En näe sitä\", jos haluat tallentaa sanomasi.", tell_none_ev: "Ei tapahtumaa lähellä sitä aikaa. Valitse \"En näe sitä\", jos haluat tallentaa sanomasi.", tell_unclear_load: "Tämä voi olla useampi kuin yksi laite", tell_save: "Tallenna", tell_cancel: "Peruuta", tell_need_name: "Kirjoita ensin nimi.", tell_fail: "Tallennus ei onnistunut.", tell_r_pending: "Tallennettu. Kun se sammuu, se saa nimen {0}.", tell_r_unseen: "Tallennettu. Mittari ei näyttänyt sitä selvästi, joten mitään ei nimetty. Yhdistän sen myöhemmin vain kysymällä sinulta.", tell_r_added: "{0} lisätty.", tell_r_labelled: "Nimesin {0} tapahtumaa: {1}.", tell_r_labelled1: "Nimesin 1 tapahtuman: {1}.", tell_r_changes: "Sen teho muuttuu, joten en tunnista sitä vielä itse.", tell_r_unclear: "Useita kuormia on päällä yhtä aikaa, enkä pysty erottamaan niitä. Tallennettu nimeämättä mitään.", tell_r_gone: "Se on juuri loppunut. Yritä uudelleen.", tell_r_undone: "Peruttu.", tell_undo: "Kumoa", tell_said: "Mitä kerroit", tell_s_pending: "odottaa, että se loppuu", tell_s_applied: "nimetty", tell_s_unseen: "tallennettu, ei yhdistetty", tell_s_added: "lisätty", tell_s_undone: "peruttu",
mem_title: "Mitä kotisi tietää", mem_sub: "Keskustelulle kertomasi tiedot. Se käyttää niitä kaikissa myöhemmissä keskusteluissa.", mem_empty: "Ei vielä mitään. Kun kerrot keskustelulle jotain kodistasi, se kirjataan tänne.", mem_edit: "Muokkaa", mem_delete: "Poista", mem_save: "Tallenna", mem_cancel: "Peruuta", mem_always: "aina", mem_failed: "Muutos ei onnistunut.", mem_load_failed: "Kotisi tietojen lataus ei onnistunut.",
noted: "Kirjattu", p_always: "aina", p_now: "nyt", p_from: "alkaen", p_until: "asti", p_unclear: "aika ei ole selvä", checking: "Tarkistetaan", ai_fallback_failed: "Keskustelulle valitsemasi tekoälypalvelu ei vastannut, joten pääpalvelu vastasi.", ai_fallback_gone: "Keskustelulle valitsemaasi tekoälypalvelua ei enää ole, joten pääpalvelu vastaa.",
ai_title: "Tekoälyavustaja (beta)", ai_sub: "Auttaa nimeämään tuntemattomia tapahtumia ja ymmärtämään kuvaamasi laitteet.", ai_switch: "Tekoälyavustaja", ai_service: "Tekoälypalvelu", ai_none: "Home Assistantista ei löytynyt AI Taskia. Lisää sellainen kohdassa Asetukset > Laitteet ja palvelut.", ai_pick: "Valitse ensin tekoälypalvelu.", ai_decide: "Erota selvästi eri laitteet toisistaan kysymättä sinulta", ai_ask: "Ehdota nimiä ja vastaa kysymyksiin keskustelussa", ai_sent: "Mitä lähetetään?", ai_privacy: "Valitsemallesi tekoälypalvelulle lähetetään vain se, mitä yksi pyyntö tarvitsee: tapahtuman ja sen ympärillä tapahtuneen oppimisen luvut, laitteidesi nimet ja se, mitä olet kertonut keskustelulle. Pilvipalvelun kanssa se poistuu kodistasi. Pois päältä kaikki pysyy paikallisena.", ai_save: "Tallenna", ai_saved: "Tallennettu. Integraatio latautuu hetken kuluttua uudelleen.", ai_error: "Tallennus ei onnistunut. Vain ylläpitäjä voi muuttaa asetuksia.", ai_failed: "Tallennus ei onnistunut. Tarkista tekoälypalvelu ja yritä uudelleen.",
    hh_title: "Kotitaloutesi", hh_sub: "Muutama vastaus auttaa oppimista. Jätä pois se, mikä ei koske sinua.", hh_heating: "Miten koti lämmitetään", hh_have: "Mitä kodissa on", hh_model: "Merkki ja malli (valinnainen)", hh_save: "Tallenna", hh_saved: "Tallennettu. Lataa sivu uudelleen nähdäksesi muutoksen.", hh_error: "Tallennus ei onnistunut. Vain ylläpitäjä voi muuttaa asetuksia.", hh_failed: "Tallennus ei onnistunut. Lataa sivu uudelleen ja yritä uudelleen.", heat_district: "Kaukolämpö", heat_electric: "Suora sähkölämmitys", heat_heat_pump: "Lämpöpumppu", heat_other: "Muu (puu, öljy, kaasu)", kind_ev: "Sähköauto", kind_sauna: "Sähkösauna", kind_air_heat_pump: "Ilmalämpöpumppu", kind_water_heater: "Sähkövaraaja", kind_floor_heating: "Sähkölattialämmitys", kind_car_heater: "Auton lämmitin", kind_dishwasher: "Astianpesukone", kind_washer: "Pyykinpesukone", kind_dryer: "Kuivausrumpu", d_tap: "Napauta laitetta nähdäksesi kulutuksen ja kustannuksen.",
    d_now: "Nyt", d_when: "Kun päällä", d_today: "Tänään", d_week: "7 päivää", d_month: "Tämä kuukausi", d_measured: "Laite mittaa itse",
    d_derived: "Näkyy omassa lämpötilassaan", d_named: "Sinun nimeämäsi", d_named_on: "Nimennyt sinä {0}", d_named_auto: "Nimetty automaattisesti oman mittarin perusteella {0}", d_renamed_on: "Nimen vaihdoit {0}", d_guess: "Arvaus: vahvista, jos se on oikein",
    flow_base: "Aina päällä", period_title: "Viimeiset 7 päivää ja tämä kuukausi", p_week: "7 päivää", p_month: "Kuukausi",
    p_none: "Kerätään tästä päivästä alkaen. Katso huomenna uudelleen.", per_total: "Yhteensä", fix_new: "Uusi nimi", fix_make: "Merkki", optional: "valinnainen", fix_model: "Malli", fix_type: "Tyyppi", fix_type_custom: "Muu tyyppi", fix_hint: "Merkki ja malli auttavat Cozifyta tunnistamaan sen. Esimerkki: Miele, WMH 121 WPS.",
    fix_rename: "Nimeä uudelleen", fix_edit: "Muokkaa nimeä, merkkiä, mallia ja tyyppiä", fix_confirm: "Se on oikein", fix_remove: "Poista", fix_wrong: "Väärä tai tuntematon",
    fix_wrong_q: "Onko arvaus väärä, tai etkö tiedä mikä tämä on? Tapahtumista kysytään uudelleen, eikä tätä arvausta enää tehdä tällaiselle kulutukselle.",
    fix_remove_q: "Poistetaanko tämä laite? Sen tapahtumista kysytään uudelleen.",
    misplaced: "Mittari ei koskaan reagoi {0} laitteeseen. Ovatko ne oikeissa huoneissa?",
    q_started: "käynnistyi jotain, joka otti", q_for: "",
    q_times: "{0} vastaavaa tapahtumaa viime aikoina. Yhden nimeäminen nimeää yleensä myös vastaavat; lyhyet voivat tarvita oman nimen.",
    q_tap: "Napauta, mikä se oli:", q_other: "Jokin muu? Kirjoita nimi", q_save: "Tallenna nimi", 
    q_never: "Älä kysy tästä enää",
    q_watch: "En tiedä, jatka seuraamista", q_watch_d: "Pysyy mukana oppimisessa. Kysytään uudelleen, kun tietoa on enemmän.", q_never_d: "Jätetään pois oppimisesta", watching: "seurannassa", watch_only: "Seurataan {0} tapahtumaa, joita et tunnistanut",
    news_more: "Et tunnistanut tätä. Sen jälkeen on nähty {0} samanlaista lisää.", news_guess: "Et tunnistanut tätä. Uusi arvaus: {0}.", watch_card: "Et tunnistanut tätä. Kysytään uudelleen, kun tietoa on enemmän.",
    r_watch: "Seurataan {0} tapahtumaa", r_watch1: "Seurataan 1 tapahtumaa",
    q_done: "Kaikkeen on vastattu. Uudet tapahtumat näkyvät tässä, kun jotain tuntematonta käynnistyy.", q_phase1: "yksi vaihe", ph_even: "{0} yhteensä, noin {1} jokaisessa vaiheessa ({2})", ph_uneven: "{0} yhteensä: {1}", ph_part: "{1} vaiheessa {0}", ph_and: "ja", ph_total: "yht.",
    q_phaseN: "{0} vaihetta",
    set_features: "Toiminnot", set_just: "Kerro mikä juuri kytkeytyi päälle", set_just_d: "Kysy puhelimella, mikä uusi, selvästi käynnissä oleva kuorma on. Ei koskaan yöllä.", set_phone: "Puhelin kysymyksille", set_phone_d: "Minne kysymykset lähetetään.", set_on: "Päällä", set_off: "Pois", set_learn: "Käytä oppimiseen", set_learn_d: "Opettele laitteet tästä mittarista.", set_learn_s: "Oppiminen", set_show_s: "Kojelauta",
    set_show: "Näytä kojelaudalla", set_show_d: "Antaa mittarille oman välilehden Cozify Energy -kojelaudalla.", set_hidden: "Käyttämättömät mittarit", set_unnamed: "Nimetön mittari",
    set_rooms: "Huoneet", set_rooms_d: "Mitkä laitteet ovat missäkin huoneessa", choose_rooms: "Valitse huoneet",
    ask_title: "Tekoälyavustaja (beta)", ask_off: "Tekoälyavustaja (beta): pois", ask_off_d: "Ota käyttöön: Asetukset > Tekoälyavustaja", ask_hint: "Kysy, kerro tai korjaa", similar: "{0} vastaavaa", f_all: "Kaikki", f_running: "Käynnissä", f_guess: "Arvaukset", t_none: "Ei vielä laitteita", t_wait: "Ladataan laitteita…", t_none_on: "Mikään ei ole nyt käynnissä", t_none_guess: "Ei tarkistettavia arvauksia", ask_new: "Uusi keskustelu", k_app: "Laite", k_guess: "Arvaus: vahvista tai nimeä uudelleen", k_event: "Tunnistamaton tapahtuma", k_close: "Sulje", k_open: "Napauta vastataksesi", ask_about_app: "Tästä laitteesta", ask_scope_app: "Kysymyksesi koskee vain tätä laitetta.", ask_regarding: "Laitteesta {0}:", ask_about: "Tästä tapahtumasta", ask_scope: "Tekoälyavustaja näkee tämän tapahtuman, muut nimeämättömien tapahtumien ryhmät ja laitteesi.", ask_send: "Lähetä", ask_failed: "En saanut käyttökelpoista vastausta palvelulta {0}. Yritä uudelleen tai muotoile toisin.", ask_uses: "Vastaukset tulevat tekoälyavustajan tekoälypalvelusta: {0}", ask_done: "Valmis.", ch_add: "Lisätäänkö {0} laitteeksi?", ch_stop: "Lopetetaanko laitteen {0} anturin käyttö?", ch_link: "{0} lataa aina laitetta {1}: nimetäänkö ja yhdistetäänkö?", ch_remember: "Muista: {1}", ch_undo: "Kumoa", ch_undone: "Kumottu.", ch_skipped: "En ymmärtänyt:", ask_name: "Nimetäänkö tämä tapahtuma {1}?", ask_do: "Tee se", fix_reading: "Luetaan kirjoittamaasi…", fx_rename: "Nimetäänkö {0} uudelleen: {1}?", fix_merge: "Yhdistetäänkö {0} kohteeseen {1}?", fx_remove: "Poistetaanko {0} ja siitä opittu?", fix_change_type: "Vaihdetaanko laitteen {0} tyypiksi {1}?", fix_failed: "En saanut selvää, mikä laite ja mitä muutetaan. Yritä uudelleen.", fix_done: "Valmis.", tell_confirm: "Nimeä nämä vaiheet", tell_reading: "Luetaan kirjoittamaasi…", tell_waiting: "Odotetaan aikaikkunan päättymistä, sitten katsotaan.", tell_proposal: "Löysin {0} lyhyttä tapahtumaa välillä {2}–{3}, jotka voisivat olla {1}. Nimetäänkö ne {1}?", tell_proposal1: "Löysin 1 lyhyen tapahtuman välillä {2}–{3}, joka voisi olla {1}. Nimetäänkö se {1}?", tell_yes: "Kyllä, nimeä ne {1}", tell_yes1: "Kyllä, nimeä se {1}", tell_no: "Ei", tell_general: "Tämä koskee kotiasi yleisesti, ei valitsemiasi {0} tapahtumaa.", tell_blocked: "Tätä ei voi oppia yhdestä ikkunasta.", tell_none: "Ikkunasta ei löytynyt vaiheita.", tell_failed: "En saanut selvää. Yritä uudelleen.", tell_done: "Valmis. Oppiminen on tallentanut sen.", q_explain: "Miksi tämä ehdotus?", q_ai_explains: "Selitys:", q_ask: "Mikä tämä voisi olla?", q_asking: "Kysytään…", q_ask_failed: "Ei vastausta. Yritä uudelleen", q_ai_note: "Tekoälyn ehdotus:", q_else: "Jokin muu…", q_many: "Useampi laite…", q_many_on: "Napauta kaksi tai useampi yllä ja tallenna", q_many_save: "Tallenna yhtä aikaa käyviksi", q_big: "Se on enemmän kuin useimmat yksittäiset laitteet kuluttavat. Laitteita voi olla useita yhtä aikaa.", hints_n: "Vihjeet ({0})",
    settings: "Asetukset", set_more: "Lisää",
    set_configure: "Muuta asetuksia", set_configure_d: "Talo ja huoneet, kotitalous, oppiminen, entiteettien nimet",
    set_report: "Ilmoita viasta", set_report_d: "Valmis viesti tukeen",
    set_learning: "Oppimisen tiedot", set_learning_d: "Vihjeet, huoneet ja mitä oppiminen on löytänyt", set_repairs: "Ilmoitukset ja korjaukset", set_repairs_d: "Asiat, jotka tarvitsevat huomiotasi",
    set_note: "Laitteiden oppimisen asetukset ovat kohdassa Muuta asetuksia. Kun muutat niitä, integraatio latautuu hetkeksi uudelleen.",
    disclaimer: "Cozify tukee tätä integraatiota mahdollisuuksien mukaan. Se on Cozifyn panos ekosysteemiin ja avoin yhteisön jatkokehitykselle.",
    today_flow: "Mihin sähkö meni tänään", flow_title: "Mihin sähkö meni", flow_week: "7 päivää", flow_month: "Kuukausi",
    flow_unknown: "Tunnistamaton", flow_other: "Muu", flow_small: "Muu", flow_known: "tunnistettu", flow_none: "Kulutusta ei ole vielä mitattu tänään",
    flow_total: "Tänään", q_waiting: "{0} nimettävää vielä", t_all: "Näytä kaikki", unused_today: "{0} käyttämätöntä tänään", unused_week: "{0} käyttämätöntä 7 päivässä", unused_month: "{0} käyttämätöntä tässä kuussa",
    g_title: "{0} vastaavaa tapahtumaa", g_same: "{0} kertaa {1} välillä {2}–{3}: jokin veti noin {4} {5} ajan", g_span: "{0} kertaa välillä {1} {2} ja {3} {4}: jokin veti noin {5} {6} ajan",
    g_about: "noin {0}", g_gap: "Yleensä noin {0} välein.", g_gap_often: "Usein noin {0} välein.", g_s: "{0} s", g_r_runs: "{0} jaksoa {1} päivänä. ", g_r_block1: "Yksi tasainen jakso, noin {0}.", g_r_blocks: "Tasainen jakso, noin {0} kerrallaan.", g_r_heat: "Noin {0} jakso, sitten lyhyitä pulsseja noin {1} välein.", g_r_pulses: "Noin {0} kerrallaan, {1} välein.", g_r_bursts: "Epäsäännöllisiä purskeita, noin {0}.", g_min: "{0} min", g_h1: "1 tunti", g_h: "{0} tuntia", g_d1: "1 vrk", g_d: "{0} vrk", q_all: "Näytä kaikki {0} nimeä", q_hide: "Näytä vähemmän", q_none: "Ei vielä mitään napautettavaa: kirjoita, mikä se oli.", g_all: "Vastauksesi koskee kaikkia {0} tapahtumaa, myös lyhyitä.", g_fold: "Näytä tai piilota yksittäiset tapahtumat",
    ask_scope_group: "Tekoälyavustaja näkee nämä {0} tapahtumaa, muut nimeämättömien tapahtumien ryhmät ja laitteesi.", ask_name_all: "Nimetäänkö kaikki {0} tapahtumaa {1}?", ask_do_all: "Tee se kaikille {0}", ask_name_btn: "Nimeä kaikki {0}: {1}",
    r_name: "Nimettiin {0} tapahtumaa", r_name1: "Nimettiin 1 tapahtuma", r_ignore: "Ohitettiin {0} tapahtumaa", r_ignore1: "Ohitettiin 1 tapahtuma", r_changed: " ({0} oli ehtinyt muuttua)", q_today: "Tänään", q_yesterday: "Eilen", q_min: "min", q_min1: "minuutti",
    running_w: "Päällä", off_w: "Pois", standby_w: "Valmiustila", today_w: "tänään", 
    followed_more: "{0} muuta laitetta seurataan, ei vielä käytössä",
    strategy_desc: "Sähkömittarista tunnistetut laitteet ja mihin sähkö meni. Valitse Edistynyt nähdäksesi, miten oppiminen etenee.",
    meter_h: "Talon mittari", no_hints: "Ei vielä vihjeitä.",
    fq_saved: "Tallennettu {0} tapahtumaa nimellä {1}, {2}, koska {3}.", fq_saved1: "Tallennettu 1 tapahtuma nimellä {1}, {2}, koska {3}.", fq_undo: "Kumoa", fq_why_announced: "kerroit sen etukäteen", d_announced_on: "Testattu {0}: se kävi silloin kuin sanoit.", fq_why_tap: "napautit nimeä", fq_why_chat: "vastasit chatissa", fq_why_statement: "kerroit mikä oli päällä", fq_why_notification: "vastasit ilmoitukseen", fq_why_service: "ajoit toiminnon", fq_why_rename: "nimesit sen uudelleen", fq_why_delete: "poistit sen",
    ed_save: "Tallenna", ed_saved: "Tallennettu.", ed_delete: "Poista {0}", ed_same_q: "”{0}” on jo laite. Onko se sama laite?", ed_same_yes: "Kyllä, sama laite", ed_no: "Ei",
    ed_del_q: "Poistetaanko {0}? {1}. Voit perua sen.", ed_ev0: "Mitään tapahtumaa ei ole nimetty niin", ed_ev1: "1 tapahtuma muuttuu tuntemattomaksi", ed_evn: "{0} tapahtumaa muuttuu tuntemattomaksi",
    ed_pat0: "mitään opittua ei poistu", ed_pat1: "1 opittu malli poistuu", ed_patn: "{0} opittua mallia poistuu", ed_del_yes: "Poista", ed_cancel: "Peruuta",
    ed_renamed: "Nimi {0} vaihdettu: {1}.", ed_deleted: "Poistettu: {0}.", ed_undo: "Kumoa", ed_undone: "Palautettu.",
    cq_maybe: "Mahdollisesti:", w_head: "Miksi {0}?", w_power: "tämä kuorma on noin {0} W ja {1} vie yleensä noin {2} W", w_len: "se kesti {0}; {1} käy yleensä {2}–{3}", w_ph1: "yksivaiheinen kuorma, kuten {0} yleensä on", w_ph3: "kolmivaiheinen kuorma, kuten {0} yleensä on", w_night: "se alkoi yöllä, jolloin {0} on usein käytössä", w_day: "se alkoi päivällä, jolloin {0} on usein käytössä", cq_est: "Lasketaan arviona, noin {0} W keskimäärin.", cq_test: "Testaa", cq_test_again: "Testaa uudelleen", cq_leave: "Jätä se, niin seuraan sitä edelleen.", cq_count_link: "tai laske se arviona ilman testiä", cq_more: "Lisää", cq_less: "Vähemmän", cq_other: "Testaa toisella tavalla", cq_one_seen: "Nähty {0}: noin {1} W{2}, {3}.", cq_other_after: "Voit myös testata toisella tavalla, esimerkiksi vetämällä pistokkeen irti 15 minuutiksi.", cq_retry_unsteady: "Yritä uudelleen, kun se iso kuorma on pois.", cq_t_wait_run: "Odotan, että {1} käynnistyy. Sitten kerron, milloin sinun pitää {2}. Enintään {0} minuuttia.", cq_busy: "Toinen testi on käynnissä: {0}.", cq_other_ex: "Testaa vetämällä pistoke irti 15 minuutiksi", cq_t_wait: "Odotan, että {1} pysähtyy. Sitten kerron, milloin sinun pitää {2}. Enintään {0} minuuttia.", cq_t_wait2: "Odota, se käy juuri nyt. Kerron, kun se pysähtyy.", cq_t_ready: "Nyt: {0}, napauta sitten ”Tein sen”.", cq_didit: "Tein sen", cq_t_watch: "Seuraan … {0} s", cq_t_hold: "Pidä se päällä {0} minuuttia. Muistutan sinua klo {1}.", cq_t_left: "{0} jäljellä", cq_t_stop: "Lopeta testi", cq_t_off: "Nyt: {0}.", cq_on_phase: " vaiheessa {0}", cq_v_proven: "Todistettu: se käynnistyi {0} s napautuksesi jälkeen, +{1} W{2}, ja kävi ilman tavallista taukoaan {3} minuuttia.", cq_v_none: "Muutosta ei näkynyt 2 minuutissa. Tämä kuorma ei todennäköisesti ole {0}.", cq_v_unclear: "Epäselvä: mittaukset eivät antaneet selvää vastausta tällä kertaa. Yritä myöhemmin uudelleen.", cq_v_other_phase: "Epäselvä: muutos näkyi vaiheessa {0}, ei siellä missä tämä kuorma on. Yritä myöhemmin uudelleen.", cq_v_noisy: "Epäselvä: tämä vaihe on nyt liian epätasainen näin pienen muutoksen näkemiseen. Yritä myöhemmin uudelleen.", cq_v_size: "Epäselvä: muutos oli paljon suurempi kuin tämä kuorma, joten jokin muu muuttui todennäköisesti myös. Yritä myöhemmin uudelleen.", cq_v_stopped: "Epäselvä: kuorma laski takaisin ennen ajan loppua, joten tehostus ei välttämättä aiheuttanut sitä. Yritä myöhemmin uudelleen.", cq_v_stopped_early: "Epäselvä: testi lopetettiin liian aikaisin ratkaisun tekemiseksi. Yritä myöhemmin uudelleen.", cq_v_maybe_own_start: "Epäselvä: tämä kuorma on voinut käynnistyä itsestään juuri silloin. Yritä myöhemmin uudelleen.", cq_v_no_pause: "Epäselvä: en nähnyt taukoa ajoissa. Yritä myöhemmin uudelleen.", cq_t_unsteady: "Jokin iso kytkeytyy tällä vaiheella päälle ja pois juuri nyt, joten en näe kohdetta {0}. Odotan edelleen; se toimii parhaiten, kun se on pois.", cq_v_unsteady: "Epäselvä: jokin iso kytkeytyi tällä vaiheella päälle ja pois, joten en nähnyt kohdetta {1}. Yritä uudelleen, kun se on pois.", cq_v_no_start: "Epäselvä: en nähnyt kohteen {1} käynnistyvän ajoissa. Yritä myöhemmin uudelleen.", cq_v_no_return: "Epäselvä: en nähnyt sen palaavan, kun pistoke laitettiin takaisin, joten en osaa sanoa. Yritä myöhemmin uudelleen.", cq_v_too_short: "Epäselvä: se oli irti liian lyhyen aikaa ratkaisun tekemiseksi. Yritä myöhemmin uudelleen.", cq_v_timeout: "Epäselvä: testi kesti liian kauan, joten mittauksiin ei enää voi luottaa. Yritä myöhemmin uudelleen.", cq_v_no_data: "Epäselvä: mittari lopetti lukemien lähettämisen, joten en nähnyt muutosta. Yritä myöhemmin uudelleen.", cq_ev_tested: "Testattu {0}: {1}", cq_tv_proven: "todistettu, +{0} W{1}, {2} s napautuksen jälkeen.", cq_tv_none: "muutosta ei näkynyt 2 minuutissa.", cq_tv_unclear: "epäselvä, yritä myöhemmin uudelleen.", cq_sensor_hint: "Anturi sen sisällä tai vieressä auttaa minua löytämään sen.", cq_sensor_choose: "Valitse anturi", cq_sensor_change: "Vaihda anturi", cq_sensor_close: "Sulje", cq_sensor_in: "{0} on sen sisällä tai vieressä.", cq_sensor_out: "Ota pois", cq_sensor_none: "En löytänyt kodistasi lämpötila-anturia tai mittaavaa pistorasiaa.", cq_sensor_plug: "pistorasia", cq_sensor_other: "Sen anturi seuraa toista kuormaa: noin {0} W{1}.", cq_sensor_phase: "vaiheessa {0}", cq_v_no_step: "Epäselvä: en nähnyt noin {2} W muutosta missään vaiheessa minuutin sisällä sanomastasi ajasta. Yritä myöhemmin uudelleen.", cq_v_other_step: "Epäselvä: näin noin {2} W vaiheessa {0} klo {3}, ei vaiheessa {4}, josta etsin kohdetta {1}. Se voi olla vaiheessa {0}.", cq_tr_no_step: "epäselvä, en nähnyt muutosta missään vaiheessa sanomasi ajan tienoilla.", cq_tr_no_pause: "epäselvä, en nähnyt taukoa ajoissa.", cq_tr_no_start: "epäselvä, en nähnyt kohteen {0} käynnistyvän ajoissa.", cq_tr_unsteady: "epäselvä, jokin iso kytkeytyi tällä vaiheella päälle ja pois.", cq_tr_noisy: "epäselvä, tämä vaihe oli liian epätasainen näin pienen muutoksen näkemiseen.", cq_tr_size: "epäselvä, muutos oli paljon suurempi kuin tämä kuorma.", cq_tr_stopped: "epäselvä, kuorma laski takaisin ennen ajan loppua.", cq_tr_stopped_early: "epäselvä, testi lopetettiin liian aikaisin.", cq_tr_other_phase: "epäselvä, muutos näkyi vaiheessa {1}, ei siellä missä tämä kuorma on.", cq_tr_maybe_own_start: "epäselvä, tämä kuorma on voinut käynnistyä itsestään juuri silloin.", cq_tr_no_return: "epäselvä, en nähnyt sen palaavan, kun pistoke laitettiin takaisin.", cq_tr_too_short: "epäselvä, se oli irti liian lyhyen aikaa.", cq_tr_timeout: "epäselvä, testi kesti liian kauan.", cq_tr_no_data: "epäselvä, mittari lopetti lukemien lähettämisen.", cq_v_proven_before: "Todistettu: se käynnistyi {0} s ennen napautustasi, +{1} W{2}, ja kävi ilman tavallista taukoaan {3} minuuttia.", cq_tv_proven_before: "todistettu, +{0} W{1}, {2} s ennen napautusta.", cq_t0: "Todennäköisesti {0}", cq_t0_maybe: "Mahdollisesti {0}", cq_kt_fridge: "jääkaappi", cq_kt_freezer: "pakastin", cq_kt_wine_cooler: "viinikaappi", cq_one_maker_close: "Se kuluttaa suunnilleen saman kuin valmistaja ilmoittaa: {0} kWh vuodessa, valmistajan arvo {1}.", cq_one_maker_far: "Se kuluttaa {0} kWh vuodessa; valmistaja ilmoittaa {1}.", cq_one_range_in: "Se kuluttaa sen, mitä {0} tyypillisesti kuluttaa: noin {1} kWh vuodessa, tyypillisesti {2}–{3}.", cq_one_range_out: "Se kuluttaa {1} kWh vuodessa; {0} kuluttaa tyypillisesti {2}–{3}.", cq_one_meter: "Mittari näyttää noin {0} kWh vuodessa.", cq_ev_model: "Malli: {0}.", cq_point: "Nopea testi ratkaisee asian: {0}, noin {1} minuuttia.", cq_sug: "Ehdotus", cq_close: "✕ Sulje", cq_ev_make: "Merkki: {0}.", cq_title: "Pieni kuorma mittarissasi", cq_t: "Todennäköisesti {0}, {1}", cq_t_maybe: "Mahdollisesti {0}, {1}", cq_k_fridge: "jääkaappisi", cq_k_freezer: "pakastimesi", cq_k_wine_cooler: "viinikaappisi", cq_why: "Miksi uskon niin", cq_ev_meter: "Mittari näyttää noin {0} W kuorman, kun laite käy, {1} minuuttia {2} minuutista. Keskimäärin se on {3} W, noin {4} kWh vuodessa.", cq_ev_maker: "Valmistaja ilmoittaa tälle mallille {0} kWh vuodessa eli keskimäärin {1} W. Mittari on {2} % päässä siitä.", cq_ev_maker_src: "Valmistaja ilmoittaa tälle mallille {0} kWh vuodessa eli keskimäärin {1} W (lähde: {2}). Mittari on {3} % päässä siitä.", cq_ev_range: "Mallia ei tunneta, joten vertaan tämän tyyppisen laitteen ({0}) tavalliseen vaihteluväliin: {1}–{2} W keskimäärin (tyypillinen väli, ei sinun laitteesi mittaus). Mittarin {3} W on {4}.", cq_in: "sen sisällä", cq_out: "sen ulkopuolella", cq_ev_signs: "Lisäksi: {0}.", cq_s_phase: "se on vaiheessa {0}", cq_s_day: "se käy yötä päivää", cq_s_regular: "sen rytmi on tasainen", cq_ev_similar: "Voisi olla myös: {0}, suunnilleen yhtä suuri.", cq_sure_fits: "Sopii hyvin, ei todistettu.", cq_sure_possible: "Mahdollinen, ei todistettu.", cq_count: "Laske nimellä {0}", cq_not: "Ei tämä", cq_watch: "Seuraa edelleen", cq_counted: "Lasketaan nimellä {0}, arviona noin {1} W keskimäärin. Voit kumota tämän.", cq_not_done: "Selvä, sitä ei lasketa nimellä {0}.", cq_undo: "Kumoa", ao_fits: "Todennäköisesti tämä, ei todistettu.", ao_poss: "Mahdollisesti tämä, ei todistettu.",
    ed_ph_make: "esim. Miele", ed_ph_model: "esim. WMH 121 WPS", ed_f_name: "Nimi", ed_f_type: "Tyyppi", ed_f_type_custom: "Muu tyyppi", ed_f_make: "Merkki (valinnainen)", ed_f_model: "Malli (valinnainen)", ed_title: "Muokkaa", ed_desc: "Nimi, tyyppi, merkki ja malli", fq_why_auto: "se tunnistettiin automaattisesti laitteen omista lukemista", fq_recent: "Viimeisimmät opetukset", fq_recent_d: "Mitä tallennettiin, mille ajoille ja miksi. Kumoa poistaa täsmälleen nuo tapahtumat.", fq_recent_none: "Mitään ei ole vielä opetettu.", fq_undone: "Kumottu", fq_events: "{0} tapahtumaa", fq_events1: "1 tapahtuma", fq_title: "Mikä tämä oli?", ah_title: "Kysy tekoälyltä (beta)", d_because: "Koska {0}.", d_because_old: "Nimetty ennen kuin syyt tallennettiin.", fix_q: "Pitääkö tämä paikkansa?", fix_unsure: "En ole varma", fix_unsure_d: "Pidä arvauksena toistaiseksi", pn_close: "Sulje", pn_power: "Teho", pn_length: "Tavallinen kesto", pn_times: "Kertaa", pn_started: "Alkoi", pn_name_it: "Anna nimi", pn_hint: "Napauta nimeä täyttääksesi sen, tai kirjoita oma. Mitään ei tallenneta ennen kuin painat Tallenna.", pn_save_all: "Tallenna kaikille {0} kerralle", pn_save: "Tallenna", pn_times_show: "Näytä kaikki kerrat", pn_times_hide: "Piilota kerrat", pn_ai: "Kysy tekoälyltä tästä (beta)", sh_left: "Tallennettu, mutta ei listassa", sh_why_no_type: "tyyppiä ei ole tallennettu", sh_why_no_brand: "merkkiä ei ole tallennettu", sh_why_no_model: "mallia ei ole tallennettu", sh_why_unusable_model: "mallin tekstiä ei voi jakaa", sh_why_unusable_brand: "merkin tekstiä ei voi jakaa", sh_why_same: "sama malli kuin toisella", ao_found: "Löytyi mittarista: pieni kuorma, noin {0} W, joka käy noin {1} minuuttia {2} minuutista", ao_found_maker: "valmistajan ilmoittama arvo tälle mallille on noin {0} W", ah_title_q: "Tai kysy tekoälyltä tästä (beta)", ah_help: "Kerro, mikä se oli, tai kysy. Mitään ei muuteta ennen kuin painat Kyllä.", ah_help_home: "Kysy jotain tai kerro jotain. Mitään ei muuteta ennen kuin painat Kyllä.", ah_scope_home: "Tekoäly näkee laitteesi, kotisi ja nimeämättömien tapahtumien ryhmät.", ah_off: "Ota tekoälyapu käyttöön (beta)", ah_off_d: "Ehdottaa nimiä tuntemattomille tapahtumille ja vastaa kysymyksiisi. Oletuksena pois.", ah_none: "Home Assistantissa ei ole vielä tekoälypalvelua. Lisää sinne AI Task, niin sen voi ottaa käyttöön täällä.", ah_pick: "Valitse käyttöön otettava tekoälypalvelu:", ah_busy: "Otetaan käyttöön…", ah_err: "Käyttöönotto epäonnistui. Ylläpitäjä voi ottaa sen käyttöön Asetuksissa.", fq_ph1: "vaihe {0}", fq_phN: "vaiheet {0}", fq_ph3: "kaikki kolme vaihetta", fq_small: "Jotain pientä", fq_medium: "Jotain keskikokoista", fq_large: "Jotain suurta", fq_sec: "noin {0} sekuntia", fq_min: "noin {0} minuuttia", fq_min1: "noin minuutti", fq_times: "{0} kertaa {1} jälkeen", fq_once: "{0}", fq_dont: "En tiedä", fq_dont_d: "Jatka tarkkailua", fq_calm: "Ei vastattavaa juuri nyt. Uudet asiat näkyvät tässä, kun jokin tuntematon alkaa.", fq_more: "Lisää tapoja opettaa", fq_more_d: "Kytke päälle, kerro laitteesta, kirjoita nimi", fq_names: "Parhaat arvaukseni", fq_more_q: "{0} asiaa lisää katsottavana", fq_more_q1: "1 asia lisää katsottavana", fq_open: "Avaa lista", d1_title: "Mitä kodistasi jo tiedetään", d1_sub: "Home Assistantin jo tallentamista tunneista.", d1_learning: "Opetellaan tuntemaan kotisi. Katso uudelleen huomenna.",
    d1_always: "Aina päällä", d1_always_w: "{0} W", d1_always_year: "noin {0} kWh vuodessa", d1_always_cost: "noin {0} kWh ja {1} vuodessa",
    d1_car: "Auton lataus", d1_car_pct: "{0} % energiastasi", d1_car_atleast: "vähintään {0} % energiastasi", d1_car_none: "ei havaittu",
    d1_heavy: "Voimakkaan lämmityksen päivät", d1_heavy_val: "{0} / {1} päivää", d1_ident: "Tunnistettu toistaiseksi", d1_ident_val: "{0} %", d1_est: "arvio",
    d1_next: "Paras seuraava askel", d1_step_always_on: "Vahvista, mikä on aina päällä", d1_step_check_new: "Tarkista ehdotus: {0}, nähty mittarissasi", d1_step_check: "Tarkista ehdotus: {0}, luultavasti {1}", d1_step_check_more: "ja {0} muuta", d1_step_test: "Testi käynnissä: {0}", d1_step_teach: "Nimeä se, mitä oppiminen kysyy",
    d1_step_plug: "Lisää älypistorasia suurimpaan laitteeseesi", d1_step_wait: "Jatka: paranee joka päivä", d1_step_done: "Mitään ei tarvita. Kaikki valmista.", d1_step_turnon: "Opeta laite käynnistämällä se", pg_title: "{0} % energiastasi tunnistettu", pg_measured: "Mitattu", pg_recognised: "Tunnistettu", pg_always: "Aina päällä, vahvistettu", pg_learning: "Oppii vielä", pg_learning_sub: "Luku näkyy tässä, kun tietoa on riittävästi.", pg_gain: "noin {0} kWh päivässä", pg_go: "Siirry",
    ao_title: "Aina päällä", ao_sub: "Asiat, jotka käyttävät sähköä koko ajan. Vahvista, korjaa tai poista kukin.", ao_sub_short: "Asiat, jotka käyttävät sähköä koko ajan. Vahvista kaikki tai avaa tiedot korjataksesi tai poistaaksesi yhden.", ao_confirm: "Vahvista", ao_remove: "Poista",
    ao_add: "Lisää jotain, mikä on aina päällä", ao_name: "Mikä se on?", ao_watts: "Watteja (valinnainen)", ao_save: "Lisää", ao_cancel: "Peruuta",
    ao_explained: "{0} W / {1} W selitetty", ao_left: "{0} W vielä selittämättä", ao_over: "Listasi on yli mitatun, joten se skaalataan alas.",
    ao_more: "Näytä {0} lisää", ao_fewer: "Näytä vähemmän", ao_typical: "tyypillisesti {0} W", ao_none: "Ei vielä ehdotuksia.", ao_show: "Näytä lista", ao_hide: "Piilota lista", ao_all: "Vahvista kaikki", ao_details: "Näytä tiedot", ao_nodetails: "Piilota tiedot", ao_preview: "Kaikkien vahvistaminen selittää noin {0} W / {1} W", ao_confirmed: "vahvistettu",
    sh_raw: "Näytä raakatiedosto", sh_see: "Katso tarkalleen, mitä jaetaan", sh_hide: "Piilota jaettava", sh_title: "Mitä jaettaisiin", sh_off: "Jakaminen on pois päältä. Mitään ei poistu kodistasi. Tämä on tiedosto, joka tarjottaisiin, jos kytkisit sen päälle.",
    sh_on: "Jakaminen on päällä.", sh_none: "Ei vielä mitään. Vain laitteet, jotka nimesit niiden toimiessa ja joilla on tyyppi, kelpaavat.", sh_count: "{0} laitetta tiedostossa",
    sh_note: "Vain tyyppi, merkki, malli, pyöristetty teho, kesto ja lukumäärät. Ei nimiä, huoneita, paikkoja, aikoja eikä laitetunnuksia.",
    to_title: "Opeta kytkemällä päälle", to_sub: "Nimeä laite, kytke se päälle ja katso, kuinka se opitaan.", to_name: "Mitä kytket päälle?", to_start: "Aloita",
    to_waiting: "Kytke se päälle nyt. Odotan muutosta…", to_running: "Näin sen: noin {0} W. Anna sen käydä ja paina nappia, kun se on pois.",
    to_running_more: "Jotkin laitteet kytkeytyvät päälle ja pois itsestään, kuten liesi tai uuni. Seuraa, kunnes se on todella valmis.",
    to_off: "Se on nyt pois", to_cancel: "Peruuta", to_done: "Nähty: noin {0} W{1}, {2}.", to_pulsing: ", kytkeytyy päälle ja pois", to_save: "Tallenna", to_again: "Yritä uudelleen",
    to_saved: "Opittu: {0}. Käytä sitä vielä kerran, niin se varmistuu.", to_more: "Vielä kerran", to_finish: "Valmis", to_undo: "Kumoa",
    to_not_seen: "Mikään ei muuttunut niin, että näkisin sen. Tarkista, että se on oikeasti päällä, ja yritä uudelleen.",
    to_too_small: "Se on liian pieni nähtäväksi luotettavasti. Yritä uudelleen, kun muu koti on hiljaa.",
    to_noisy: "Koti on juuri nyt liian vilkas pienen muutoksen näkemiseen. Yritä uudelleen rauhallisella hetkellä.", to_timeout: "Menetin suorat lukemat. Yritä uudelleen.",
    to_quiet: "Hiljainen taso {0} W, muutoksen on oltava vähintään {1} W", to_min: "{0} min", to_sec: "{0} s", to_own: "Ei vielä tunnistettu:",
    eu_title: "Viikkosi rahana", eu_sub: "Seitsemän viimeistä kokonaista päivää jo tallennetuista tunneista ja hinnoista.", eu_week: "Viimeiset 7 kokonaista päivää", eu_vs: "{0} % edelliseen viikkoon verrattuna",
    eu_top: "Maksavat eniten", eu_est: "arvio", eu_tips: "Halvempi aika vuorokaudesta", eu_tip: "{0} alkaa yleensä klo {1}:00. Aloitus klo {2}:00 maksaisi {3} % vähemmän, noin {4} vuodessa.",
    eu_kwh: "{0} kWh", eu_up: "{0} % enemmän energiaa kuin edellisellä viikolla", eu_down: "{0} % vähemmän energiaa kuin edellisellä viikolla",
    pf_title: "Kodistasi löydetyt laitteet", pf_sub: "Tämä on se, mitä oppiminen löysi ja mihin se kutakin käyttää.", pf_summary: "{0} löydetty, {1} käytössä, {2} opettelee",
    pf_using: "Käytössä", pf_estimated: "Käytössä (arvio)", pf_learning: "Opettelee vielä, miten tämä on kytketty. Auttaa, kun kytket sen kerran päälle ja pois.",
    pf_mirror: "Näyttää talon mittarin, joten sitä ei käytetä", pf_fast: "Vaihtaa nopeammin kuin raportoi, joten se lasketaan oman energiansa mukaan",
    pf_show: "Näytä laitteet", pf_hide: "Piilota laitteet", pf_w: "{0} W", pf_none: "Omaa tehoaan mittaavaa laitetta ei ole vielä löytynyt.",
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

// The short display name of an appliance for tiles, chart labels and tables: a long model text such as
// "Heat pump (Maker X-1 multi-split, Maker Y-2)" is cut at the first "(" or ","; a name that is still too long (or
// has no such mark) ends in an ellipsis. The full name stays in the detail card and in the tooltips.
// One display name for an appliance everywhere (tiles, details, panels): without "(dev)", and a raw device id is "Plug".
function displayName(name, plug) {
  // the library names a charger by its wiring ("EV charging (1-phase, 16 A)"): nobody is asked about phases, so the wiring is left out and the car is a car
  const out = String(name == null ? "" : name).replace(/\s*\(dev\)\s*/gi, " ").replace(/\s*\([^)]*(?:phase|\bfas\b|vaihe)[^)]*\)/gi, "").replace(/^EV charging/i, "Car charging").replace(/^Elbilsladdning/i, "Billaddning").trim();
  return /^(?=.*[0-9])[a-z0-9_.-]{10,}$/i.test(out.replace(/[…\u2026]/g, "")) ? plug : out;
}

function shortApplianceName(name, max = 24) {
  const s = String(name == null ? "" : name).trim();
  if (s.length <= max) return s;
  const at = s.search(/[(,]/);
  const cut = at > 0 ? s.slice(0, at).trim() : s;
  return cut.length > max ? cut.slice(0, max - 1).trimEnd() + "…" : cut;
}


// One date format inside Energy: "28 Dec" and "28 Dec 19:31", the month name in the language of Home Assistant.
function shortDate(d, lang, withTime) {
  const tag = lang === "sv" ? "sv-SE" : lang === "fi" ? "fi-FI" : "en-GB";
  let out = d.toLocaleDateString(tag, { day: "numeric", month: "short" }).replace(/\.$/, "");
  if (withTime) out += " " + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  return out;
}
// What an unknown load was, in plain words: its size by power (small under 300 W, large over 2 kW), about how long, how often.
// One teaching in plain words: what was saved, for which times and because of what ("Saved 6 events as Sauna, 19:48–21:07, because you answered in the chat.").
function teachTimes(t, lang) {
  const a = new Date(t.from * 1000), b = new Date(t.to * 1000), hm = (d) => String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  const today = a.toDateString() === new Date().toDateString();
  return (today ? hm(a) : shortDate(a, lang, true)) + "–" + (a.toDateString() === b.toDateString() ? hm(b) : shortDate(b, lang, true));
}
function teachLine(L, lang, t) {
  const why = L["why_" + (t.source === "recognised automatically" ? "auto" : t.source)] || L.why_tap || "";
  return (t.n === 1 ? L.saved1 : L.saved).split("{0}").join(String(t.n)).split("{1}").join(t.name).split("{2}").join(teachTimes(t, lang)).split("{3}").join(why);
}
function teachLabels(l) { return Object.fromEntries(["saved", "saved1", "undo", "why_tap", "why_chat", "why_statement", "why_announced", "why_notification", "why_service", "why_auto", "why_rename", "why_delete", "recent", "recent_d", "recent_none", "undone", "events", "events1"].map((k) => [k, T(l, "fq_" + k)])); }
function sizeKey(w) { return w < 300 ? "fq_small" : w > 2000 ? "fq_large" : "fq_medium"; }

// --- luxury building blocks (custom:button-card, styles inline) ----------------
// A glass button; desc (a text, or a [[[ ]]] template) is a small description under the title (settings cards).
function luxButton({ name, icon, rgb, tap_action, entity, nameJs, busyJs, desc, edge }) {
  const busy = busyJs ? `(${busyJs})` : "false";
  const card = {
    type: "custom:button-card", name: nameJs ? `[[[ return ${nameJs}; ]]]` : name,
    icon: busyJs ? `[[[ return ${busy} ? 'mdi:loading' : '${icon}'; ]]]` : icon,
    show_state: false, tap_action, hold_action: entity ? { action: "more-info" } : { action: "none" },
    styles: {
      card: [{ padding: "10px 14px" }, { "border-radius": "18px" }, { height: "100%" },
        { background: "var(--ha-card-background, var(--card-background-color))" },
        { border: edge ? `1px solid rgba(${edge},0.7)` : "1px solid rgba(255,255,255,0.12)" },
        { "box-shadow": "none" },
        { animation: busyJs ? `[[[ return ${busy} ? 'chpuls 1.6s ease-in-out infinite' : 'none'; ]]]` : "none" }],
      grid: [{ "grid-template-areas": desc ? "\"i n\" \"i d\"" : "\"i n\"" }, { "grid-template-columns": "28px 1fr" }, { "column-gap": "8px" }],
      icon: [{ width: "22px" }, { color: `rgb(${rgb})` }, { filter: "none" },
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

function luxAppliance(entity, l) {
  const heat = "entity.attributes.category === 'heating' || entity.attributes.category === 'sauna'";
  const on = "entity && entity.state === 'on'";
  const rgb = `(${heat} ? '255,112,67' : '255,179,0')`;
  const words = JSON.stringify({ on: l === "sv" ? "Igång" : l === "fi" ? "Päällä" : "Running",
    off: l === "sv" ? "Av" : l === "fi" ? "Pois" : "Off", today: l === "sv" ? "i dag" : l === "fi" ? "tänään" : "today" });
  const comma = DEC;
  return {
    type: "custom:button-card", entity, show_state: false, triggers_update: [entity],
    tap_action: { action: "more-info" },
    custom_fields: {
      st: `[[[ const w=${words}; if (!entity) return '–'; return entity.state === 'on' ? w.on : w.off; ]]]`,
      info: `[[[ const w=${words}; const a = entity ? entity.attributes : {}; const o = []; ` +
        `if (a.last_power_w) o.push(a.last_power_w < 999.5 ? Math.round(a.last_power_w) + ' W' : (a.last_power_w / 1000).toFixed(1).replace('.', '${comma}') + ' kW'); ` +
        `if (a.last_end) o.push(new Date(a.last_end).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})); ` +
        `if (a.energy_today_kwh != null) o.push(Number(a.energy_today_kwh).toFixed(1).replace('.', '${comma}') + ' kWh ' + w.today); ` +
        `return o.join(' · '); ]]]`,
    },
    styles: {
      card: [{ padding: "12px 14px" }, { "border-radius": "18px" }, { height: "100%" }, { transition: "all 0.4s ease" },
        { background: `[[[ if (!(${on})) return 'var(--ha-card-background, var(--card-background-color))'; const c = ${rgb}; return 'var(--ha-card-background, var(--card-background-color))'; ]]]` },
        { border: `[[[ if (!(${on})) return '1px solid rgba(255,255,255,0.06)'; return '1px solid rgba(' + ${rgb} + ',0.75)'; ]]]` },
        { "box-shadow": "none" }],
      grid: [{ "grid-template-areas": "\"i n\" \"st st\" \"info info\"" }, { "grid-template-columns": "30px 1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "column-gap": "8px" }],
      icon: [{ width: "26px" },
        { color: `[[[ return (${on}) ? 'rgb(' + ${rgb} + ')' : 'var(--secondary-text-color)'; ]]]` },
        { filter: "none" }],
      name: [{ "justify-self": "start" }, { "font-size": "14px" }, { "font-weight": "600" }, { "white-space": "nowrap" },
        { overflow: "hidden" }, { "text-overflow": "ellipsis" }],
      custom_fields: {
        st: [{ "justify-self": "start" }, { "font-size": "26px" }, { "font-weight": "300" }, { "line-height": "1.2" }, { "margin-top": "4px" }],
        info: [{ "justify-self": "start" }, { "font-size": "12px" }, { "white-space": "normal" }, { "text-align": "left" },
          { color: "var(--secondary-text-color)" }],
      },
    },
  };
}

// --- shared with the Cozify Hub dashboard: compact tiles and glass panels ----------
const OFF_BG = "var(--ha-card-background, var(--card-background-color))";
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
        { background: `[[[ if (!${on}) return '${OFF_BG}'; const c = ${rgbJs}; return 'var(--ha-card-background, var(--card-background-color))'; ]]]` },
        { border: `[[[ if (!${on}) return '1px solid rgba(255,255,255,0.06)'; return '1px solid rgba(' + (${rgbJs}) + ',0.75)'; ]]]` },
        { "box-shadow": "none" }],
      grid: [{ "grid-template-areas": "\"i\" \"n\" \"st\"" }, { "grid-template-columns": "1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "row-gap": "4px" }],
      img_cell: [{ "justify-self": "start" }, { width: "24px" }, { height: "24px" }],
      icon: [{ width: "22px" },
        { color: `[[[ return ${on} ? 'rgb(' + (${rgbJs}) + ')' : 'var(--secondary-text-color)'; ]]]` },
        { filter: "none" }],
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

// A flat panel whose border follows a colour; the body is HTML built in a template.
// The frame of a panel is one neutral grey. Only a gauge in its warning (amber) or high (red) zone colours its frame (warnFrame).
function luxPanel({ entity, update, htmlJs, rgbJs, tap, warnFrame }) {
  return {
    type: "custom:button-card", entity, triggers_update: update, show_name: false, show_icon: false, show_state: false,
    tap_action: tap || { action: "none" }, hold_action: { action: "none" },
    custom_fields: { body: `[[[ ${PANEL_JS} ${htmlJs} ]]]` },
    styles: {
      card: [{ padding: "14px 16px" }, { "border-radius": "18px" },
        { background: `[[[ ${PANEL_JS} const c = ${rgbJs}; return 'var(--ha-card-background, var(--card-background-color))'; ]]]` },
        { border: warnFrame ? `[[[ ${PANEL_JS} const c = String(${rgbJs}); return /^(255,179,0|239,83,80)$/.test(c) ? '1px solid rgba(' + c + ',0.6)' : '1px solid rgba(255,255,255,0.12)'; ]]]` : '1px solid rgba(255,255,255,0.12)' },
        { "box-shadow": "none" }],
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
  const display = ${displayName.toString()};
  const loc = (n) => display(((window.__cozifyDevEnergyDevNames || {})[n] || n), window.__cozifyDevEnergyPlug || 'Plug');
  const short = ${shortApplianceName.toString()};
  const nm = (n) => '<span title="' + escH(loc(n)) + '">' + escH(short(loc(n))) + '</span>';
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
  const when = (iso) => { if (!iso) return '–'; const d = new Date(iso); const p = (n) => String(n).padStart(2, '0');
    return d.getDate() + '.' + (d.getMonth() + 1) + '. ' + p(d.getHours()) + ':' + p(d.getMinutes()); };
  const GREEN = '102,187,106', RED = '239,83,80', AMBER = '255,179,0', GREY = '144,164,174', BLUE = '100,181,246';`;

// --- views -------------------------------------------------------------------
const heading = (text, icon) => ({ type: "heading", heading: text, icon });
const grid2 = (cards) => ({ type: "grid", columns: 2, square: false, cards });
const full = (card) => ({ ...card, grid_options: { columns: "full", rows: "auto" } });
// The decimal mark follows the number format chosen in Home Assistant (set when the dashboard is generated).
let DEC = ".";
// Power as people read it: whole watts below 1 kW, kW with one decimal above
// Bring what was just opened into view: on a phone its top under the header (what follows is still loading, so its height
// says nothing yet), on a wide screen only as far as needed
// What the user has open or typed lives here, not in the card elements: Home Assistant builds a strategy dashboard again, with all new card
// elements, when a device or entity registry changes (a phone moving between two mesh nodes is enough). A new element reads this on connect.
const UI = (window.__cozifyDevUi = window.__cozifyDevUi || { v: {}, focus: null, scroll: null, alive: null, userAt: 0 });
const uiGet = (scope, id, def) => { const k = scope + "|" + id; return k in UI.v ? UI.v[k] : def; };
const uiSet = (scope, id, val) => { UI.v[scope + "|" + id] = val; return val; };
const uiPage = (c) => ((c && c.entry_id) || "") + "|" + location.pathname;
// the element that scrolls the page above this one (Home Assistant's own scroller, else the document)
const uiScroller = (el) => {
  for (let n = el; n; n = n.parentNode || n.host) {
    if (n instanceof Element && n.scrollHeight > n.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(n).overflowY)) return n;
  }
  return document.scrollingElement || document.documentElement;
};
if (!UI.bound && typeof window.addEventListener === "function") {
  UI.bound = true;
  ["wheel", "touchstart", "keydown", "pointerdown"].forEach((ev) => window.addEventListener(ev, () => { UI.userAt = Date.now(); }, { capture: true, passive: true }));
  // a tap anywhere but in one of our fields takes the focus memory away: focus is given back only to a field the user was still typing in
  window.addEventListener("pointerdown", (e) => {
    if (!UI.focus) return;
    const p = e.composedPath ? e.composedPath() : [];
    if (!p.some((n) => n && n.hasAttribute && n.hasAttribute("data-cozify-field"))) UI.focus = null;
  }, true);
}
// every live card calls this now and then: where the page is, and that a page is alive here (so that a new set of cards knows it is a rebuild)
const uiBeat = (el) => {
  if (!el.isConnected || UI.restoring) return;
  const now = Date.now();
  if (UI.beatAt && now - UI.beatAt < 1000) return;
  UI.beatAt = now;
  const sc = uiScroller(el);
  UI.alive = { path: location.pathname, at: now };
  UI.scroll = { path: location.pathname, top: sc.scrollTop, at: now };
};
// a page built again: put the scroll position back once the cards have made the page tall enough, unless the user scrolls meanwhile
const uiRestoreScroll = (el) => {
  const a = UI.alive, s0 = UI.scroll, now = Date.now();
  if (UI.restoring || !a || !s0 || a.path !== location.pathname || s0.path !== location.pathname || now - a.at > 20000 || s0.top < 40) return;
  const top = s0.top, began = now;
  UI.restoring = true;
  let frames = 0, stable = 0;
  const tick = () => {
    const sc = uiScroller(el);
    if (UI.userAt > began || !el.isConnected || now + 3000 < Date.now()) { UI.restoring = false; return; }
    if (sc.scrollTop < top - 40) { sc.scrollTo({ top, behavior: "instant" }); stable = 0; } else stable += 1;
    frames += 1;
    if (stable >= 20) { UI.restoring = false; UI.scroll = { path: location.pathname, top: sc.scrollTop, at: Date.now() }; return; }
    setTimeout(tick, 40);          // a timer, not a frame: a page in a background tab draws no frames
  };
  tick();
};
const reveal = (el) => { const wide = window.innerWidth >= 900; el.style.scrollMarginTop = "72px"; el.scrollIntoView({ behavior: "smooth", block: wide ? "nearest" : "start" }); };
// The power of an event on more than one phase is the total: "2,7 kW in total, about 0,9 kW on each of L1, L2 and L3", or when uneven
// "5,2 kW in total: 2,9 kW on L1, 2,3 kW on L3". Nothing for one phase (or when the shares are not known).
const phaseSplit = (L, total, per, lines, dec) => {
  if (!per || !lines || !(total > 0)) return "";
  const act = per.map((w, i) => [w, "L" + (i + 1)]).filter(([w, n]) => w > 0 && lines.split("+").includes(n));
  const sum = act.reduce((a, [w]) => a + w, 0);
  if (act.length < 2 || !(sum > 0)) return "";
  const names = act.map(([, n]) => n), list = names.slice(0, -1).join(", ") + " " + L.phAnd + " " + names[names.length - 1];
  const t = powerText(total, dec), kw = (w) => (total >= 1000 ? `${(w / 1000).toFixed(1).replace(".", dec || DEC)} kW` : powerText(w, dec));      // the shares in the unit of the total
  const tol = act.length === 3 ? 0.07 : 0.04;           // evenly: each phase close to its equal share (as the learning counts it, a bit tighter on two)
  if (act.every(([w]) => Math.abs(w / sum - 1 / act.length) <= tol)) return L.phEven.replace("{0}", t).replace("{1}", kw(sum / act.length)).replace("{2}", list);
  return L.phUneven.replace("{0}", t).replace("{1}", act.map(([w, n]) => L.phPart.replace("{0}", n).replace("{1}", kw(w))).join(", "));
};
// which phase an event is on, in plain words: "phase 2", "phases 1 and 3", "all three phases" (nothing when not known)
const phaseWords = (L, lines) => { const n = String(lines || "").split("+").map((x) => x.replace(/^L/, "")).filter((x) => /^[123]$/.test(x)); if (!n.length || !L.fqPh1) return ""; return n.length === 3 ? L.fqPh3 : n.length === 1 ? L.fqPh1.replace("{0}", n[0]) : L.fqPhN.replace("{0}", n.join(" " + L.phAnd + " ")); };
// ONE figure for a length, from one source, said the same everywhere (row title, box, sentence): seconds under two minutes, minutes after
const lenSecs = (sec) => Math.max(1, Math.round(sec || 0));
const lenRow = (L, sec) => { const n = lenSecs(sec); return n < 120 ? L.fqSec.replace("{0}", n) : L.fqMin.replace("{0}", Math.round(n / 60)); };      // "about 22 seconds" / "about 6 minutes"
const lenBox = (L, sec) => { const n = lenSecs(sec); return n < 120 ? L.gS.replace("{0}", n) : L.uMin.replace("{0}", Math.round(n / 60)); };      // "22 s" / "6 min"
const powerText = (w, dec) => (Math.round(w) < 1000 ? `${Math.round(w)} W` : `${(w / 1000).toFixed(1).replace(".", dec || DEC)} kW`);
const decimalMark = (hass, l) => {
  const nf = hass && hass.locale && hass.locale.number_format;
  if (nf === "decimal_comma" || nf === "space_comma") return ",";
  if (nf === "comma_decimal" || nf === "none") return ".";
  try { return (1.1).toLocaleString((hass && hass.locale && hass.locale.language) || l).charAt(1) || "."; } catch (err) { return l === "en" ? "." : ","; }
};
const comma_of = () => DEC;
// What a person has typed outlives the card element: a card is re-created when the tab sleeps or the view is rebuilt.
// One object per key on the window, mirrored to sessionStorage (so a reload keeps it too), saved on every write.
const draftBox = (key) => {
  const all = (window.__cozifyDevDrafts = window.__cozifyDevDrafts || {});
  if (!all[key]) {
    let saved = {}; try { saved = JSON.parse(sessionStorage.getItem("cozify-draft-" + key) || "{}") || {}; } catch (e) { saved = {}; }
    all[key] = new Proxy(saved, { set(t, k, v) { t[k] = v; try { sessionStorage.setItem("cozify-draft-" + key, JSON.stringify(t)); } catch (e) { /* private mode: the window copy still works */ } return true; } });
  }
  return all[key];
};
const CUR_SYM = { EUR: "€", SEK: "kr", NOK: "kr", DKK: "kr", USD: "$", GBP: "£" };
// one money format everywhere: the decimal mark of Home Assistant and the symbol after the amount, as on the appliance tiles
const moneyText = (v, cur, digits) => `${Number(v).toFixed(digits == null ? (Math.abs(v) < 10 ? 2 : 0) : digits).replace(".", DEC)} ${CUR_SYM[cur] || cur || ""}`.trim();

const CURRENCY = { EUR: "€", SEK: "kr", NOK: "kr", DKK: "kr", USD: "$", GBP: "£" };

// Names of recognised appliances are shown in the dashboard's language, whatever Home Assistant's own is.
const LOC_KEY = "__cozifyDevEnergyDevNames";
const locName = (n) => ((typeof window !== "undefined" && window[LOC_KEY]) || {})[n] || n;
function setLocNames(meters, l) {
  const map = {};
  meters.forEach((m) => (m.seed_names || []).forEach((names) => {
    const mine = names[l] || names.en;
    Object.values(names).forEach((other) => { if (other !== mine) map[other] = mine; });
  }));
  window[LOC_KEY] = map;
  window[LOC_KEY + "Lang"] = l;
  window.__cozifyDevEnergyPlug = T(l, "plug");
}

// Words for the rooms of a home (English, Swedish, Finnish): a part of a name that contains one of them is a room, even
// when the home's areas are not known to the dashboard. The areas of Home Assistant are used too.
const ROOM_WORDS = /garage|garaget|autotalli|kitchen|k[öo]k|keitti[öo]|living ?room|vardagsrum|olohuone|bed ?room|sovrum|makuuhuone|bath ?room|badrum|kylpyhuone|hallway|tambur|eteinen|cellar|k[äa]llare|kellari|basement|attic|ullakko|office|kontor|ty[öo]huone|laundry room|tv[äa]ttstuga|pesutupa|balcon|balkong|parveke|yard|tr[äa]dg[åa]rd|piha|upstairs|downstairs|[öo]vre v[åa]ning|nedre v[åa]ning|yl[äa]kerta|alakerta|sauna room|bastu|utility room|b[äa]ckrum/i;

function isRoom(hass, text, own) {
  const t = String(text || "").trim().toLowerCase();
  if (!t) return false;
  const areas = [own, ...Object.values((hass && hass.areas) || {}).map((a) => a && a.name)].filter(Boolean).map((a) => String(a).toLowerCase());
  return areas.includes(t) || ROOM_WORDS.test(t);
}

// The name an appliance shows everywhere, as {main, sub}. A name with a comma is two parts, and which one is the
// name depends on what the appliance is:
//  - a charger ("<charger>, <car>"): the car leads and the charger is the small line;
//  - anything else: if one part is a room or area of the home ("<thing>, <room>" or "<room>, <thing>") the other
//    part is the name and the room the small line, whichever order they come in;
//  - when that cannot be told: the first part is the name.
function labelOf(hass, id, max) {
  const full = shortName(hass, id).replace(/…$/, "");
  const parts = full.split(",").map((x) => x.trim()).filter(Boolean);
  const out = (main, sub) => ({ main: shortApplianceName(main, max), sub: sub ? shortApplianceName(sub, max) : "" });
  if (parts.length < 2) return out(full, "");
  const st = hass.states[id];
  const category = st && st.attributes ? st.attributes.category : "";
  if (category === "ev") return out(parts[parts.length - 1], parts.slice(0, -1).join(", "));
  const ent = (hass.entities || {})[id], dev = ent && (hass.devices || {})[ent.device_id];
  const own = (ent && ent.area_id && hass.areas && hass.areas[ent.area_id] && hass.areas[ent.area_id].name)
    || (dev && dev.area_id && hass.areas && hass.areas[dev.area_id] && hass.areas[dev.area_id].name) || "";
  const first = parts[0], last = parts[parts.length - 1];
  if (isRoom(hass, last, own) && !isRoom(hass, first, own)) return out(parts.slice(0, -1).join(", "), last);
  if (isRoom(hass, first, own) && !isRoom(hass, last, own)) return out(parts.slice(1).join(", "), first);
  return out(first, parts.slice(1).join(", "));
}

// The name of an appliance as its tile shows it, so that a list of names reads the same as the Appliances page (a
// device's raw name or a long list of models is not something to pick from).
// the same two parts as on the tile (name, and the room or charger under it), for the title of the open details
window.__cozifyDevEnergyTileParts = (hass, name) => {
  try { const id = Object.keys(hass.states).find((k) => k.startsWith("binary_sensor.") && hass.states[k].attributes.appliance === name); return id ? labelOf(hass, id, 40) : null; } catch (err) { return null; }
};
function tileName(hass, name) {
  // a name offered from the library ("EV charging (1-phase)") is shown without its wiring; the lookup keeps the real name
  const id = Object.keys(hass.states).find((k) => k.startsWith("binary_sensor.") && hass.states[k].attributes.appliance === name);
  if (!id) return displayName((window.__cozifyDevEnergyDevNames || {})[name] || name, name);
  const { main, sub } = labelOf(hass, id, 40);
  return sub ? `${main}, ${sub}` : main;
}

function shortName(hass, id) {
  const st = hass.states[id];
  const n = String((st && st.attributes.friendly_name) || id);
  const ent = (hass.entities || {})[id];
  const dev = ent && (hass.devices || {})[ent.device_id];
  const dn = dev ? (dev.name_by_user || dev.name || "") : "";
  // a name the user gave is shown as written (it may be the starter library's word in another language); only the
  // starter library's names follow the dashboard's language
  const own = !!(st && st.attributes && st.attributes.source === "named");
  const bare = dn && n.startsWith(dn) ? n.slice(dn.length).trim() || n : n;
  // a raw device id (letters, digits, dashes, no spaces) is not a name
  return displayName(shortApplianceName(own ? bare : locName(bare)), T(window[LOC_KEY + "Lang"] || "en", "plug"));
}

// twelve colours that differ clearly from each other and read on a dark card; "always on" and "unidentified" have their own
const FLOW_COLORS = ["#ffb300", "#4fc3f7", "#ff7043", "#66bb6a", "#ab47bc", "#26a69a", "#ec407a", "#9ccc65", "#ffee58", "#7e57c2", "#29b6f6", "#ff8a65"];
// the same appliance has the same colour in every period (by its place among the names, not by its size)
const flowColor = (ids, id) => FLOW_COLORS[[...ids].sort().indexOf(id) % FLOW_COLORS.length];

// Today's consumption split into appliances and the rest: a sankey chart when that card is
// installed, flat bars otherwise.
// Flows under this many kWh are one "Other": the smallest labels are not readable on a phone.
const FLOW_MIN_KWH = 0.3;
function todayFlow(m, e, l, hass, lux, sankey) {
  if (!e.nilm_today) return [];
  // an appliance without an entity (removed, or not there yet while Home Assistant starts) would turn the whole chart into an error
  m = { ...m, appliances: m.appliances.filter((id) => hass.states[id]) };
  // The period is picked with three small buttons beside the heading (same row: the view gets no longer).
  const sel = lux ? e.nilm_period : null;
  const PER = [["today", T(l, "flow_total")], ["week", T(l, "flow_week")], ["month", T(l, "flow_month")]];
  const pill = ([key, text]) => ({
    type: "custom:button-card", name: text, show_icon: false, triggers_update: [sel],
    tap_action: { action: "perform-action", perform_action: "select.select_option", target: { entity_id: sel }, data: { option: key } },
    styles: {
      card: [{ padding: "5px 2px" }, { "border-radius": "12px" },
        { background: `[[[ return states['${sel}'] && states['${sel}'].state === '${key}' ? 'rgba(255,213,79,0.08)' : 'rgba(255,255,255,0.04)'; ]]]` },
        { border: `[[[ return states['${sel}'] && states['${sel}'].state === '${key}' ? '1px solid rgba(255,213,79,0.8)' : '1px solid rgba(255,255,255,0.10)'; ]]]` },
        { "box-shadow": "none" }],
      name: [{ "font-size": "12px" }, { "font-weight": "600" }, { "white-space": "nowrap" },
        { color: `[[[ return states['${sel}'] && states['${sel}'].state === '${key}' ? '#ffd54f' : 'var(--secondary-text-color)'; ]]]` }],
    } });
  const head = sel
    ? [{ ...heading(T(l, "flow_title"), "mdi:chart-sankey"), grid_options: { columns: 6, rows: "auto" } },
      { type: "grid", columns: 3, square: false, cards: PER.map(pill), grid_options: { columns: 6, rows: "auto" } }]
    : [heading(T(l, "today_flow"), "mdi:chart-sankey")];
  const ATTR = { today: "energy_today_kwh", week: "energy_week_kwh", month: "energy_month_kwh" };
  // short, readable names for the flow chart (a phone has little room); equal names get a number
  const seen = {};
  const flowNames = m.appliances.map((id) => {
    // "<charger>, <car>": the car matters more to the owner than the charger, so the car's name stands alone
    const base = labelOf(hass, id, 22).main;       // the same short name as on the tile
    seen[base] = (seen[base] || 0) + 1;
    return seen[base] > 1 ? `${base} ${seen[base]}` : base;
  });
  const chart = (key, text) => full({
    type: "custom:sankey-chart", show_names: true, show_icons: false, height: 260, wide: true,
    unit_prefix: "k", energy_date_selection: false, min_state: FLOW_MIN_KWH,
    round: 1,      // one decimal like the tiles: 0.5 kWh stays 0.5 (a whole-number chart showed it as 1) sort_by: "state", sort_dir: "desc",
    sections: [
      { entities: [{ entity_id: e.nilm_today, name: text, color: "#ffd54f",
        ...(key === "today" ? {} : { attribute: `${key}_total_kwh`, unit_of_measurement: "kWh" }),
        children: [...m.appliances, ...(e.nilm_base ? [e.nilm_base] : []), "cozify_energy_unknown"] }] },
      { entities: [
        ...m.appliances.map((id, i) => ({ entity_id: id, attribute: ATTR[key], unit_of_measurement: "kWh",
          name: flowNames[i] + guessMark(hass, id), color: flowColor(m.appliances, id) })),
        ...(e.nilm_base ? [{ entity_id: e.nilm_base, attribute: ATTR[key], unit_of_measurement: "kWh",
          name: T(l, "flow_base"), color: "#7986cb" }] : []),
        { entity_id: "cozify_energy_unknown", type: "remaining_parent_state", name: T(l, "flow_other"), color: "#90a4ae" }] },
    ] });
  if (sankey && m.appliances.length) {
    if (!sel) return [...head, chart("today", T(l, "flow_total"))];
    return [...head, ...PER.map(([key, text]) => ({ type: "conditional", grid_options: { columns: "full", rows: "auto" },
      conditions: [{ condition: "state", entity: sel, state: key }], card: chart(key, text) }))];
  }
  if (!lux) return [...head, full({ type: "entities", entities: [{ entity: e.nilm_today, name: T(l, "flow_total") }] })];
  const comma = DEC;
  return [...head, luxPanel({ entity: e.nilm_today, update: [e.nilm_today, ...(sel ? [sel] : [])], rgbJs: "AMBER", htmlJs: `
    const per = ${sel ? `(states['${sel}'] || {}).state` : "'today'"};
    const P = per === 'week' || per === 'month' ? (entity.attributes[per] || {}) : null;
    const a = P ? { ...entity.attributes, base_kwh: P.base_kwh, base_w: null, known_kwh: (P.appliances || []).reduce((x, r) => x + r.kwh, 0),
      unknown_kwh: Math.max(0, (P.total_kwh || 0) - (P.base_kwh || 0) - (P.appliances || []).reduce((x, r) => x + r.kwh, 0)) } : entity.attributes;
    const rows = P ? (P.appliances || []) : (a.appliances || []), total = P ? (P.total_kwh || 0) : (Number(entity.state) || 0);
    if (!total) return muted('${T(l, "flow_none")}');
    const C = ${JSON.stringify(FLOW_COLORS)}, UNK = '#90a4ae';
    const hash = (t) => { let h = 7; for (const ch of String(t)) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return h; };
    const n = (v, d) => Number(v).toFixed(d).replace('.', '${comma}');
    const cur = ${JSON.stringify(CURRENCY)}[a.currency] || a.currency || '';
    const big = rows.filter((r) => r.kwh >= ${FLOW_MIN_KWH}), small = rows.filter((r) => r.kwh < ${FLOW_MIN_KWH});
    const parts = big.map((r, i) => ({ name: nm(r.name), kwh: r.kwh, cost: r.cost, c: C[hash(r.name) % C.length] }));
    if (small.length) parts.push({ name: '${T(l, "flow_small")}', kwh: small.reduce((x, r) => x + r.kwh, 0), cost: small.reduce((x, r) => x + (r.cost || 0), 0), c: '#78909c' });
    if (a.base_kwh >= 0.01) parts.push({ name: '${T(l, "flow_base")}' + (a.base_w ? ' (' + a.base_w + ' W)' : ''), kwh: a.base_kwh, c: '#7986cb' });
    if (a.unknown_kwh >= 0.01) parts.push({ name: '${T(l, "flow_unknown")}', kwh: a.unknown_kwh, c: UNK });
    const pct = (v) => Math.max(0, Math.min(100, v / total * 100));
    const bar = '<div style="display:flex;height:16px;border-radius:8px;overflow:hidden;margin:8px 0 10px;background:rgba(255,255,255,0.06)">' +
      parts.map((x) => '<div style="width:' + pct(x.kwh) + '%;background:' + x.c + ';' + x.c + '"></div>').join('') + '</div>';
    const row = (x) => '<div style="padding:5px 0;border-bottom:1px solid rgba(255,255,255,0.06)">' +
      '<div style="display:flex;justify-content:space-between;gap:10px"><span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' +
      '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:' + x.c + ';' + x.c + ';margin-right:8px"></span>' + x.name + '</span>' +
      '<b style="white-space:nowrap">' + n(x.kwh, 1) + ' kWh' + (x.cost >= 0.005 ? ' · ' + n(x.cost, 2) + ' ' + cur : '') + '</b></div>' +
      '<div style="height:4px;border-radius:2px;margin-top:4px;width:' + Math.max(2, pct(x.kwh)) + '%;background:' + x.c + ';opacity:0.85"></div></div>';
    return '<div style="display:flex;justify-content:space-between;align-items:baseline">' +
      '<span style="font-size:26px;font-weight:300">' + n(total, 1) + ' kWh</span>' +
      muted(Math.round(pct(a.known_kwh)) + ' % ${T(l, "flow_known")}') + '</div>' + bar + parts.map(row).join('');` })];
}

const guessMark = (hass, id) => (((hass.states[id] || {}).attributes || {}).source === "recognised" ? " ?" : "");


// The appliance tapped: consumption and cost now, today, 7 days and this month, and its corrections.
// The words of the AI box, the same wherever it sits (the event card, an appliance's detail)
function askLabels(l) {
  return { ...teachLabels(l), wHead: T(l, "w_head"), wPower: T(l, "w_power"), wLen: T(l, "w_len"), wPh1: T(l, "w_ph1"), wPh3: T(l, "w_ph3"), wNight: T(l, "w_night"), wDay: T(l, "w_day"), lang: l, fqPh1: T(l, "fq_ph1"), fqPhN: T(l, "fq_phN"), fqPh3: T(l, "fq_ph3"), phAnd: T(l, "ph_and"), aboutApp: T(l, "ask_about_app"), scopeApp: T(l, "ask_scope_app"), regarding: T(l, "ask_regarding"), about: T(l, "ask_about"), scope: T(l, "ask_scope"), ai: T(l, "ask_title"), day: [T(l, "q_today"), T(l, "q_yesterday")], min: T(l, "q_min"), suggest: T(l, "q_ask"), asking: T(l, "q_asking"), explain: T(l, "q_explain"), scopeGroup: T(l, "ask_scope_group"), nameAllQ: T(l, "ask_name_all"), doAll: T(l, "ask_do_all"), nameAllBtn: T(l, "ask_name_btn"), hint: T(l, "ask_hint"), newChat: T(l, "ask_new"), send: T(l, "ask_send"), do: T(l, "ask_do"), uses: T(l, "ask_uses"), noted: T(l, "noted"), consentQ: T(l, "consent_q"), consentYes: T(l, "consent_yes"), consentNo: T(l, "consent_no"), checking: T(l, "checking"), fbFailed: T(l, "ai_fallback_failed"), fbGone: T(l, "ai_fallback_gone"),
          reading: T(l, "tell_reading"), failed: T(l, "ask_failed"), done: T(l, "ask_done"), waiting: T(l, "tell_waiting"),
          blocked: T(l, "tell_blocked"), none: T(l, "tell_none"), tell_proposal: T(l, "tell_proposal"), tell_proposal1: T(l, "tell_proposal1"), tell_yes: T(l, "tell_yes"), tell_yes1: T(l, "tell_yes1"), tell_no: T(l, "tell_no"), tell_general: T(l, "tell_general"), name_proposal: T(l, "ask_name"),
          rename: T(l, "fx_rename"), merge: T(l, "fix_merge"), remove: T(l, "fx_remove"), change_type: T(l, "fix_change_type"),
          add: T(l, "ch_add"), stop: T(l, "ch_stop"), link: T(l, "ch_link"), remember: T(l, "ch_remember"),
          undo: T(l, "ch_undo"), undone: T(l, "ch_undone"), skipped: T(l, "ch_skipped") };
}

function detailSection(e, l, inline, entryId) {
  if (!e.nilm_edit) return [];
  const comma = DEC;
  const press = (id, confirmation) => ({ action: "perform-action", perform_action: "button.press", target: { entity_id: id },
    ...(confirmation ? { confirmation: { text: confirmation } } : {}) });
  const picked = { condition: "state", entity: e.nilm_edit, state_not: "–" };
  const cqL = Object.fromEntries(Object.keys(STR.en).filter((k) => /^cq_/.test(k)).map((k) => [k, T(l, k)]));     // the words of the evidence lines
  const cards = [...(inline ? [] : [{ type: "conditional", conditions: [{ condition: "state", entity: e.nilm_edit, state: "–" }],
    card: { type: "markdown", content: T(l, "d_tap") } }]),
  { type: "conditional", conditions: [picked], card: luxPanel({ entity: e.nilm_edit, update: [e.nilm_edit], rgbJs: "BLUE",
    tap: { action: "perform-action", perform_action: "select.select_option", target: { entity_id: e.nilm_edit }, data: { option: "–" } }, htmlJs: `
    const a = entity.attributes, cur = ${JSON.stringify(CURRENCY)}[a.currency] || a.currency || '';
    const n = (v, d) => Number(v).toFixed(d).replace('.', '${comma}');
    const safe = (t) => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;');
    const use = (k, c) => (k == null ? '–' : n(k, k < 10 ? 2 : 1) + ' kWh') + (c >= 0.005 ? ' · ' + n(c, 2) + ' ' + cur : '');
    const tp = window.__cozifyDevEnergyTileParts ? window.__cozifyDevEnergyTileParts(hass, entity.state) : null;      // the title reads as the tile does
    const nh = a.named_how, dt = nh && nh.at ? new Date(nh.at * 1000).toLocaleDateString('${l === "en" ? "en-GB" : l}', { day: 'numeric', month: 'short' }) : '';
    const how = !dt ? '${T(l, "d_named")}' : nh.source === 'recognised automatically' ? '${T(l, "d_named_auto")}'.replace('{0}', dt) : nh.source === 'rename' ? '${T(l, "d_renamed_on")}'.replace('{0}', dt) : nh.source === 'announced' ? '${T(l, "d_announced_on")}'.replace('{0}', dt) : '${T(l, "d_named_on")}'.replace('{0}', dt);
    const src = a.source === 'measured' ? '${T(l, "d_measured")}' : a.source === 'derived' ? '${T(l, "d_derived")}' : a.source === 'named' ? how : '${T(l, "d_guess")}';
    // and why: what the person did (or the device measured) that gave the name, in the words Recent teachings uses
    const whyOf = { tap: ${JSON.stringify(T(l, "fq_why_tap"))}, chat: ${JSON.stringify(T(l, "fq_why_chat"))}, statement: ${JSON.stringify(T(l, "fq_why_statement"))}, announced: ${JSON.stringify(T(l, "fq_why_announced"))}, notification: ${JSON.stringify(T(l, "fq_why_notification"))},
      service: ${JSON.stringify(T(l, "fq_why_service"))}, rename: ${JSON.stringify(T(l, "fq_why_rename"))}, 'recognised automatically': ${JSON.stringify(T(l, "fq_why_auto"))} };
    // any appliance with a saved teaching says why (a measured device renamed today too); an old name with none says so
    const because = nh && whyOf[nh.source] ? ${JSON.stringify(T(l, "d_because"))}.replace('{0}', whyOf[nh.source]) : (a.source === 'named' ? ${JSON.stringify(T(l, "d_because_old"))} : '');
    const hm = (t) => { if (!t) return ''; const d = new Date(t * 1000), p = (x) => String(x).padStart(2, '0'); return p(d.getHours()) + ':' + p(d.getMinutes()); };
    const now = a.running ? (a.power_w >= 1 ? (a.power_w < 999.5 ? Math.round(a.power_w) + ' W' : n(a.power_w / 1000, 1) + ' kW') : '${T(l, "running_w")}') : (a.standby_w != null ? '${T(l, "standby_w")} ' + Math.round(a.standby_w) + ' W' : '${T(l, "off_w")}');
    let out = '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding-bottom:4px">' +
      '<span style="font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:rgb(' + BLUE + ')">' + (a.source === 'recognised' ? '${T(l, "k_guess")}' : '${T(l, "k_app")}') + '</span>' +
      '<span style="font-size:13px;line-height:1;padding:8px 14px;border-radius:12px;border:1px solid rgba(255,255,255,0.2);color:var(--primary-text-color)">✕ ${T(l, "k_close")}</span></div>';
    out += '<div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px"><span style="min-width:0"><b style="font-size:18px;overflow-wrap:anywhere">' +
      safe(tp && tp.main ? tp.main : loc(entity.state)) + (a.source === 'recognised' ? ' ?' : '') + '</b>' + (tp && tp.main && tp.sub ? '<br><span style="font-size:13px;color:var(--secondary-text-color)">' + safe(tp.sub) + '</span>' : '') + '</span>' + muted(src) + '</div>';
    if (because) out += '<div style="padding-top:2px">' + muted(because) + '</div>';
    // a suggested or estimated appliance (a small load found in the meter) shows the same evidence as on Teach: the backend's figures, one function
    const ev = a.evidence && window.__cozifyDevEvidence ? window.__cozifyDevEvidence(a.evidence, ${JSON.stringify(cqL)}, entity.state, '${l === "sv" ? "sv-SE" : l === "fi" ? "fi-FI" : "en-GB"}', ${JSON.stringify(DEC)}) : null;
    if (ev && (ev.headline || ev.lines.length || ev.tested)) {
      const li = (x) => '<li>' + safe(x) + '</li>';
      out += (ev.headline ? '<div data-evidence style="padding:8px 0 0;font-size:15px;line-height:1.45">' + safe(ev.headline) + '</div>' : '') +
        (ev.tested ? '<div data-tested style="padding-top:4px">' + safe(ev.tested) + '</div>' : '') +
        '<div data-sure style="font-weight:500;padding-top:6px">' + safe(ev.sure) + '</div>' +
        (ev.lines.length ? '<details data-more style="margin-top:2px"><summary style="cursor:pointer;font-size:14px;opacity:.8;padding:6px 0">' + ${JSON.stringify(T(l, "cq_more"))} + '</summary><ul style="margin:2px 0 0;padding-left:20px;font-size:14px;line-height:1.5">' + ev.lines.map(li).join('') + '</ul></details>' : '') +
        (a.evidence.state === 'confirmed' && !(a.evidence.tested && a.evidence.tested.verdict === 'proven') ? '<div style="padding-top:2px">' + muted(${JSON.stringify(T(l, "cq_est"))}.replace('{0}', a.evidence.avg_w)) + '</div>' : '');
    }
    // only a measuring device reports what is drawn this second; for anything else the figure is what it draws while it works ("when on"),
    // never presented as the live value of a heater that cycles on and off
    out += line(a.running ? AMBER : GREY, (a.source === 'measured' || a.power_w == null || !(a.power_w >= 1)) ? '${T(l, "d_now")}' : '${T(l, "d_when")}', now);
    // how it is used: what a person recognises the appliance by
    const u = a.pattern, span = (m) => (m >= 90 ? n(m / 60, 1) + ' ${T(l, "u_h")}' : Math.round(m) + ' ${T(l, "u_min")}');
    const day = (t) => { const d = new Date(t * 1000); return d.toLocaleDateString('${l === 'sv' ? 'sv-SE' : l === 'fi' ? 'fi-FI' : 'en-GB'}', { day: 'numeric', month: 'short' }).replace(/\\.$/, '') + ' ' + hm(t); };
    if (u || a.source !== 'measured') out += '<div style="padding:8px 0 2px;font-weight:600">${T(l, "u_title")}</div>';
    if (!u) { if (a.source !== 'measured') out += muted('${T(l, "u_none")}'); }
    else {
      const bits = [];
      let first = (u.per_day >= 1 && u.runs >= 5 ? '${T(l, "u_runs")}'.replace('{0}', n(u.per_day, u.per_day < 10 ? 1 : 0)) : '${T(l, "u_runs_rare")}'.replace('{0}', u.runs));
      if (u.every_min) {
        const h = u.every_min / 60;
        first += ', ' + (h >= 20 && h <= 30 ? '${T(l, "u_daily")}' : h > 30 ? '${T(l, "u_dayn")}'.replace('{0}', Math.round(h / 24)) : h >= 2 ? '${T(l, "u_everyh")}'.replace('{0}', Math.round(h)) : '${T(l, "u_every")}'.replace('{0}', span(u.every_min)));
      }
      if (u.minutes && a.category !== 'laundry') first += ', ' + '${T(l, "u_len")}'.replace('{0}', span(u.minutes));      // a heater block is not the length of a programme
      bits.push(first + '.');
      const shape = [];
      if (u.power_w) shape.push('${T(l, "u_power")}'.replace('{0}', u.power_w >= 1000 ? n(u.power_w / 1000, 1) + ' kW' : Math.round(u.power_w) + ' W'));
      if (u.resistive != null) shape.push(u.resistive ? (a.category === 'laundry' || a.type === 'dishwasher' || /dish|disk|astianpes|spül/i.test(a.name || '') ? '${T(l, "u_heat_part")}' : '${T(l, "u_resistive")}') : '${T(l, "u_motor")}');
      if (shape.length) bits.push(shape.join(', ').replace(/^./, (c) => c.toUpperCase()) + '.');
      if (u.part) bits.push('${T(l, "u_part_night")}|${T(l, "u_part_morning")}|${T(l, "u_part_day")}|${T(l, "u_part_evening")}'.split('|')[['night', 'morning', 'day', 'evening'].indexOf(u.part)].replace(/^./, (c) => c.toUpperCase()) + '.');
      out += '<div style="line-height:1.5">' + bits.join(' ') + '</div>';
      if ((u.last || []).length) out += '<div style="padding-top:4px">' + muted('${T(l, "u_last")}: ' + u.last.map(day).join(' · ')) + '</div>';
    }
    const tile = (lab, k, c) => '<div style="flex:1;min-width:0;border-radius:14px;padding:9px 10px;background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.12)">' +
      '<div style="font-size:12px;color:var(--secondary-text-color)">' + lab + '</div><div style="font-size:16px;font-weight:500;margin-top:2px;white-space:nowrap">' + (k == null ? '–' : n(k, k < 10 ? 2 : 1) + ' kWh') + '</div>' +
      '<div style="font-size:12px;color:var(--secondary-text-color);min-height:16px">' + (c >= 0.005 ? n(c, 2) + ' ' + cur : '') + '</div></div>';
    out += '<div style="padding:10px 0 2px;font-weight:600">${T(l, "u_use")}</div><div style="display:flex;gap:8px">' + tile('${T(l, "d_today")}', a.today_kwh, a.today_cost) +
      tile('${T(l, "d_week")}', a.week_kwh, a.week_cost) + tile('${T(l, "d_month")}', a.month_kwh, a.month_cost) + '</div>';
    return out;` }) },
  // a guessed or estimated appliance can be tested here too: the same card as on Teach (the same words, one test for the whole home)
  ...(entryId ? [{ type: "conditional", conditions: [picked], card: { type: `custom:${TYPE}-cooling-question-card`, entry_id: entryId, entity: e.nilm_edit, compact: true,
    dec: DEC, loc: l === "sv" ? "sv-SE" : l === "fi" ? "fi-FI" : "en-GB", labels: cqL, grid_options: { columns: "full", rows: "auto" } } }] : [])];
  if (e.nilm_rename) {
    const src = `(states['${e.nilm_edit}'] ? states['${e.nilm_edit}'].attributes.source : null)`;
    const only = (card, when) => card.type === "markdown" ? { type: "conditional", conditions: [{ condition: "state", entity: e.nilm_edit, state_not: "–" }, { condition: "template", value_template: `{{ state_attr('${e.nilm_edit}', 'source') == 'recognised' }}` }], card }
      : (card.triggers_update = [e.nilm_edit], card.styles.card.push({ display: `[[[ return ${when} ? 'block' : 'none'; ]]]` }), card);
    // short: the summary above, then "It is right" / "Wrong" for a guess; the name, make, model and type are behind one Edit row
    const editing = [
      // the four fields and the two buttons are ONE card in the dashboard's own flat style (no plain HA input fields)
      ...(entryId ? [{ type: `custom:${TYPE}-edit-card`, entry_id: entryId, entities: { pick: e.nilm_edit, name: e.nilm_edit_name, type: e.nilm_edit_type,
        type_custom: e.nilm_edit_type_custom, make: e.nilm_edit_make, model: e.nilm_edit_model }, labels: editLabels(l) }] : [])];
    cards.push({ type: "conditional", conditions: [picked], card: { type: "vertical-stack", cards: [
      only({ type: "markdown", content: `**${T(l, "fix_q")}**` }, `${src} === 'recognised'`),
      only(luxButton({ name: T(l, "fix_confirm"), icon: "mdi:check-decagram", rgb: "102,187,106", tap_action: press(e.nilm_confirm) }), `${src} === 'recognised'`),
      only(luxButton({ name: T(l, "fix_wrong"), icon: "mdi:close-octagon-outline", rgb: "239,83,80", tap_action: press(e.nilm_forget, T(l, "fix_wrong_q")) }), `${src} === 'recognised'`),
      only(luxButton({ name: T(l, "fix_unsure"), desc: T(l, "fix_unsure_d"), icon: "mdi:help-circle-outline", rgb: "144,164,174",
        tap_action: { action: "perform-action", perform_action: "select.select_option", target: { entity_id: e.nilm_edit }, data: { option: "–" } } }), `${src} === 'recognised'`),
      { type: `custom:${TYPE}-fold-card`, label: T(l, "ed_title"), desc: T(l, "ed_desc"), icon: "mdi:pencil-outline", cards: editing }] } });
    // what was just saved or deleted, one line with Undo; outside the picked appliance's details, since a deleted appliance is gone from them
    if (entryId) cards.push({ type: `custom:${TYPE}-edit-card`, role: "result", entry_id: entryId, entities: { pick: e.nilm_edit }, labels: editLabels(l) });
  }
  if (e.nilm_ask && e.nilm_ask_go && e.nilm_pick) {
    cards.push({ type: "conditional", conditions: [picked, { condition: "state", entity: e.nilm_ask_go, state_not: "unavailable" }], card: {
      type: `custom:${TYPE}-ask-card`, grid_options: { columns: "full", rows: "auto" },
      scope: { entity: e.nilm_edit },
      entities: { text: e.nilm_ask, go: e.nilm_ask_go, confirm: e.nilm_ask_confirm, fresh: e.nilm_ask_new, pick: e.nilm_pick },
      labels: { ...askLabels(l), ai: T(l, "pn_ai") } } });
  }
  return cards;
}

function luxAppliancesView(m, e, l, hass, sankey, part) {
  const sections = [];
  const comma = DEC;
  const named = m.appliances.length
    ? [{ type: `custom:${TYPE}-tiles-card`, grid_options: { columns: "full", rows: "auto" }, appliances: m.appliances, names: Object.fromEntries(m.appliances.map((id) => [id, labelOf(hass, id, 22)])), period: e.nilm_period, edit: e.nilm_edit, dec: DEC,
      labels: { today: T(l, "flow_total"), week: T(l, "flow_week"), month: T(l, "flow_month"), all: T(l, "f_all"), running: T(l, "f_running"), guesses: T(l, "f_guess"),
        runningNow: T(l, "running_w"), off: T(l, "off_w"), standby: T(l, "standby_w"), none: T(l, "t_none"), wait: T(l, "t_wait"), noneOn: T(l, "t_none_on"), noneGuess: T(l, "t_none_guess"),
        unusedToday: T(l, "unused_today"), unusedWeek: T(l, "unused_week"), unusedMonth: T(l, "unused_month"), suggested: T(l, "cq_sug"),
        kind_fridge: T(l, "cq_kt_fridge"), kind_freezer: T(l, "cq_kt_freezer"), kind_wine_cooler: T(l, "cq_kt_wine_cooler") }, detail: detailSection(e, l, true, m.entry_id),
      entry_id: m.entry_id || null,
      cq_ask: e.nilm_ask && e.nilm_ask_go && e.nilm_pick ? { entities: { text: e.nilm_ask, go: e.nilm_ask_go, confirm: e.nilm_ask_confirm, fresh: e.nilm_ask_new, pick: e.nilm_pick }, labels: { ...askLabels(l), ai: T(l, "pn_ai") } } : null,
      cq_labels: Object.fromEntries(Object.keys(STR.en).filter((k) => /^cq_/.test(k)).map((k) => [k, T(l, k)])), loc: l === "sv" ? "sv-SE" : l === "fi" ? "fi-FI" : "en-GB" }]
    : [{ type: "markdown", content: T(l, "none_named") }];
  const dayone = m.entry_id ? [{ type: `custom:${TYPE}-dayone-card`, entry_id: m.entry_id, comma, grid_options: { columns: "full", rows: "auto" },
    labels: Object.fromEntries(Object.keys(STR.en).filter((k) => /^(d1_|ao_|sh_|cq_maybe$|pg_gain$)/.test(k)).map((k) => [k.replace(/^d1_|^pg_/, ""), T(l, k)])) }] : [];
  const progressLabels = Object.fromEntries(Object.keys(STR.en).filter((k) => /^(pg_|d1_step_|d1_next$|cq_kt_)/.test(k)).map((k) => [k.replace(/^pg_/, "").replace(/^d1_/, ""), T(l, k)]));
  const progress = (compact) => m.entry_id ? [{ type: `custom:${TYPE}-progress-card`, entry_id: m.entry_id, comma, compact, grid_options: { columns: "full", rows: "auto" }, labels: progressLabels }] : [];
  const eurosCard = m.entry_id ? [{ type: `custom:${TYPE}-euros-card`, entry_id: m.entry_id, grid_options: { columns: "full", rows: "auto" },
    labels: Object.fromEntries(Object.keys(STR.en).filter((k) => /^eu_/.test(k)).map((k) => [k.replace(/^eu_/, ""), T(l, k)])) }] : [];
  const pairingCard = m.entry_id ? [{ type: `custom:${TYPE}-pairing-card`, entry_id: m.entry_id, grid_options: { columns: "full", rows: "auto" },
    labels: Object.fromEntries(Object.keys(STR.en).filter((k) => /^pf_/.test(k)).map((k) => [k.replace(/^pf_/, ""), T(l, k)])) }] : [];
  // The appliances come first: what the person came to see. The summaries sit below as closed rows that open on a tap, once there
  // is something to look at above them; on a fresh install (nothing named yet) they stay open, as the first thing to read.
  const folded = (label, icon, cards) => (m.appliances.length && cards.length ? [{ type: `custom:${TYPE}-fold-card`, grid_options: { columns: "full", rows: "auto" }, label, icon, cards: cards.map((c) => ({ ...c, folded: true })) }] : cards);
  sections.push({ type: "grid", cards: [heading(T(l, "running"), "mdi:home-lightning-bolt"), ...named, ...progress(true), ...(m.appliances.length ? [] : detailSection(e, l, false, m.entry_id)),
    ...folded(T(l, "d1_title"), "mdi:home-analytics", dayone), ...folded(T(l, "eu_title"), "mdi:cash-multiple", eurosCard), ...pairingCard] });

  const naming = [];
  if (e.nilm_pick && e.nilm_unknown) {
    const s = e.nilm_status, pick = e.nilm_pick;
    naming.push(heading(T(l, "q_title"), "mdi:help-circle-outline"));
    const actions = [];      // More than one thing / Keep watching / Never ask: in the event card, directly under the name buttons
    naming.push({ type: `custom:${TYPE}-event-card`, lang: l, plain: true, grid_options: { columns: "full", rows: "auto" }, actions,
      entities: { pick, choices: [1, 2, 3].map((i) => e["nilm_choice_" + i]).filter(Boolean), selected: e.nilm_edit, name: e.nilm_name, label: e.nilm_label }, comma,
      // the AI box is part of this card (one question, one card)
      ask: e.nilm_ask && e.nilm_ask_go ? { entry_id: m.entry_id, entities: { text: e.nilm_ask, go: e.nilm_ask_go, confirm: e.nilm_ask_confirm, fresh: e.nilm_ask_new, suggest: e.nilm_ask_ai, explain: e.nilm_explain_ai, pick },
        labels: { ...askLabels(l), ai: T(l, "pn_ai") }, quiet: true } : undefined,
      labels: { fq_small: T(l, "fq_small"), fq_medium: T(l, "fq_medium"), fq_large: T(l, "fq_large"), fqPh1: T(l, "fq_ph1"), fqPhN: T(l, "fq_phN"), fqPh3: T(l, "fq_ph3"),
        pnClose: "✕ " + T(l, "k_close"), pnKick: T(l, "k_event"), pnPower: T(l, "pn_power"), pnLength: T(l, "pn_length"), pnTimes: T(l, "pn_times"), pnStarted: T(l, "pn_started"), pnNameIt: T(l, "pn_name_it"),
        pnHint: T(l, "pn_hint"), pnSaveAll: T(l, "pn_save_all"), pnSave: T(l, "pn_save"), kicker: T(l, "k_event"), open: T(l, "k_open"), day: [T(l, "q_today"), T(l, "q_yesterday")], p1: T(l, "q_phase1"), pN: T(l, "q_phaseN"), phEven: T(l, "ph_even"), phUneven: T(l, "ph_uneven"), phPart: T(l, "ph_part"), phAnd: T(l, "ph_and"), phTotal: T(l, "ph_total"), started: T(l, "q_started"),
        for: T(l, "q_for"), min: T(l, "q_min"), min1: T(l, "q_min1"), changing: T(l, "tell_changing"), times: T(l, "q_times"), aiNote: T(l, "q_ai_note"), aiExplains: T(l, "q_ai_explains"),
        big: T(l, "q_big"), tap: T(l, "q_tap"), waiting: T(l, "q_waiting"), done: T(l, "q_done"),
        gSame: T(l, "g_same"), gSpan: T(l, "g_span"), gAbout: T(l, "g_about"), gGap: T(l, "g_gap"), gGapOften: T(l, "g_gap_often"), gS: T(l, "g_s"), gRuns: T(l, "g_r_runs"), gBlock1: T(l, "g_r_block1"), gBlocks: T(l, "g_r_blocks"), gHeat: T(l, "g_r_heat"), gPulses: T(l, "g_r_pulses"), gBursts: T(l, "g_r_bursts"), gAll: T(l, "g_all"),
        uMin: T(l, "g_min"), uH1: T(l, "g_h1"), uH: T(l, "g_h"), uD1: T(l, "g_d1"), uD: T(l, "g_d"),
        showAll: T(l, "q_all"), hideAll: T(l, "q_hide"), noneYet: T(l, "q_none"), other: T(l, "q_other"), else: T(l, "q_else"), save: T(l, "q_save"),
        newsMore: T(l, "news_more"), newsGuess: T(l, "news_guess"), watchCard: T(l, "watch_card"),
        wHead: T(l, "w_head"), wPower: T(l, "w_power"), wLen: T(l, "w_len"), wPh1: T(l, "w_ph1"), wPh3: T(l, "w_ph3"), wNight: T(l, "w_night"), wDay: T(l, "w_day") } });
    const press = (id) => ({ action: "perform-action", perform_action: "button.press", target: { entity_id: id } });
    const ask = { condition: "state", entity: pick, state_not: "–" };
    // The one box: a correction, a name, what happened or a question. The AI Task works out which; a change is
    // shown in plain words and done only by one tap
    // AI switched off: the Teach page has its own row for it, under the question (the AI help card)
    // Something else: a name field of our own sits in the event card (16 px, draft and focus kept), with Save; no default HA field.
    if (e.nilm_together) {
      const mixing = `(states['${pick}'] && states['${pick}'].attributes.mixing)`;
      const many = luxButton({ icon: "mdi:layers-plus", rgb: "255,179,0", tap_action: press(e.nilm_together), name: T(l, "q_many") });
      many.triggers_update = [pick];
      // only when at least two names are on screen to pick from
      many.styles.card.push({ display: `[[[ return ((states['${pick}'] && states['${pick}'].attributes.choices) || []).length >= 2 ? 'block' : 'none'; ]]]` });
      many.name = `[[[ return ${mixing} ? ${JSON.stringify(T(l, "q_many_on"))} : ${JSON.stringify(T(l, "q_many"))}; ]]]`;
      many.styles.name.push({ "white-space": "normal" }, { "text-align": "left" });
      actions.push({ type: "conditional", conditions: [ask], card: many });
      const together = luxButton({ name: T(l, "q_many_save"), icon: "mdi:layers-check", rgb: "255,179,0", tap_action: press(e.nilm_label) });
      together.triggers_update = [pick];
      together.styles.card.push({ display: `[[[ return ${mixing} && (states['${pick}'].attributes.together || []).length >= 2 ? 'block' : 'none'; ]]]` });
      actions.push({ type: "conditional", conditions: [ask], card: together });
    }
    if (e.nilm_watch) actions.push({ type: "conditional", conditions: [ask],
      card: luxButton({ name: T(l, "q_watch"), desc: T(l, "q_watch_d"), icon: "mdi:eye-outline", rgb: "100,181,246", tap_action: press(e.nilm_watch) }) });
    actions.push({ type: "conditional", conditions: [ask],
      card: luxButton({ name: T(l, "q_never"), desc: T(l, "q_never_d"), icon: "mdi:eye-off", rgb: "144,164,174", tap_action: press(e.nilm_ignore) }) });
  }
  // Teach: the one naming question, or a quiet "all done"
  if (part === "teach") {
    const list = e.nilm_unknown && e.nilm_pick ? [{ type: `custom:${TYPE}-teach-card`, noLand: true, lang: l, grid_options: { columns: "full", rows: "auto" }, entities: { unknown: e.nilm_unknown, pick: e.nilm_pick },
      cards: naming.slice(1), dec: DEC, undo: e.nilm_undo || null, labels: { ...askLabels(l), fqMin: T(l, "fq_min"), fqSec: T(l, "fq_sec"), fqTimes: T(l, "fq_times"), fqPh1: T(l, "fq_ph1"), fqPhN: T(l, "fq_phN"), phAnd: T(l, "ph_and"), fqPh3: T(l, "fq_ph3"), fq_small: T(l, "fq_small"), fq_medium: T(l, "fq_medium"), fq_large: T(l, "fq_large"), showAllRows: T(l, "t_all"), showFewerRows: T(l, "q_hide"), pnTimesShow: T(l, "pn_times_show"), pnTimesHide: T(l, "pn_times_hide"), header: T(l, "banner_n"), header1: T(l, "banner_n1"), similar: T(l, "similar"), gTitle: T(l, "g_title"), gAbout: T(l, "g_about"), phTotal: T(l, "ph_total"), gFold: T(l, "g_fold"),
        rName: T(l, "r_name"), rName1: T(l, "r_name1"), rIgnore: T(l, "r_ignore"), rIgnore1: T(l, "r_ignore1"), rChanged: T(l, "r_changed"), rWatch: T(l, "r_watch"), rWatch1: T(l, "r_watch1"), watching: T(l, "watching"), watchOnly: T(l, "watch_only") } }] : [];
    // The page starts with the one question worth most (its best names as buttons); every other way to teach is behind one row.
    // the calm sentence ("Nothing to answer right now") is said once, in the question card at the top, not again at the bottom
    const more = naming.length && !list.length ? [...naming] : [];
    // the unnamed groups (the ones to answer and the ones being watched) are the page itself, directly under the progress card: a group opens in the shared panel when tapped (and stays closed until then, as on Appliances), nothing important sits inside a fold
    const unnamed = list;
    if (m.tell && e.nilm_pick) more.unshift({ type: `custom:${TYPE}-report-card`, entry_id: m.entry_id, entities: { pick: e.nilm_pick }, grid_options: { columns: "full", rows: "auto" } });
    if (m.tell) more.unshift({ type: `custom:${TYPE}-tell-card`, entry_id: m.entry_id, dec: DEC, grid_options: { columns: "full", rows: "auto" } });
    // the saved-appliance question lives in one place: under the suggested tile on Appliances; Teach only points to it (the next step in the progress card)
    if (m.tell) more.unshift({ type: `custom:${TYPE}-turnon-card`, entry_id: m.entry_id, grid_options: { columns: "full", rows: "auto" },
      labels: Object.fromEntries(Object.keys(STR.en).filter((k) => /^to_/.test(k)).map((k) => [k.replace(/^to_/, ""), T(l, k)])) });
    const first = e.nilm_unknown && e.nilm_pick ? [{ type: `custom:${TYPE}-first-card`, grid_options: { columns: "full", rows: "auto" }, lang: l, dec: DEC,
      entities: { unknown: e.nilm_unknown, pick: e.nilm_pick, choices: [1, 2, 3].map((i) => e["nilm_choice_" + i]), watch: e.nilm_watch, undo: e.nilm_undo },
      labels: Object.fromEntries(Object.keys(STR.en).filter((k) => /^fq_/.test(k)).map((k) => [k.replace(/^fq_/, ""), T(l, k)])),
      ai: e.nilm_ask && e.nilm_ask_go && m.entry_id ? { type: `custom:${TYPE}-ai-help-card`, entry_id: m.entry_id, ai: m.ai || null,
        entities: { text: e.nilm_ask, go: e.nilm_ask_go, confirm: e.nilm_ask_confirm, fresh: e.nilm_ask_new, suggest: e.nilm_ask_ai, explain: e.nilm_explain_ai, pick: e.nilm_pick },
        labels: { ...askLabels(l), ai: T(l, "ah_title") },
        words: Object.fromEntries(Object.keys(STR.en).filter((k) => /^ah_/.test(k)).map((k) => [k, T(l, k)])) } : null }] : [{ type: "markdown", content: T(l, "teach_done") }];
    // what was saved and why: one closed row right under the question, in one place only
    const recent = e.nilm_pick && m.entry_id ? [{ type: `custom:${TYPE}-fold-card`, grid_options: { columns: "full", rows: "auto" }, label: T(l, "fq_recent"), desc: T(l, "fq_recent_d"), icon: "mdi:history",
      cards: [{ type: `custom:${TYPE}-teachings-card`, entry_id: m.entry_id, lang: l, entities: { pick: e.nilm_pick }, labels: teachLabels(l), inFold: true, grid_options: { columns: "full", rows: "auto" } }] }] : [];
    if (unnamed.length && first[0] && first[0].type) first[0].listBelow = true;
    const cards = [...(m.tell ? progress(false) : []), ...unnamed, ...first, ...recent,
      ...(more.length ? [{ type: `custom:${TYPE}-fold-card`, grid_options: { columns: "full", rows: "auto" }, label: T(l, "fq_more"), icon: "mdi:school-outline", desc: T(l, "fq_more_d"), cards: more }] : [])];
    return { title: T(l, "teach"), path: "teach", type: "sections", max_columns: 2, sections: [{ type: "grid", column_span: 2, cards }] };
  }
  return { title: T(l, "appliances"), path: "appliances", type: "sections", max_columns: 2, sections };
}


// --- Now: how is the house doing (gauges, last 24 hours, where it went, questions waiting) ----------------
// One semicircle gauge as a glass panel: all zones dimmed, the lit part in the zone colour, no glow.
const luxGauge = makeLuxGauge({ luxPanel: (o) => luxPanel({ ...o, warnFrame: true }), sized });
// The top of the power gauge: the main fuse, when the meter reports it (see fuseKw); without a usable fuse the
// strategy option max_kw stays in force.
const fuseMaxKw = (hass, meter, phases, fallback) => fuseKw(hass, meter && meter.fuse, phases, fallback);

// How many phases the fuse covers. The gauge reads the one total sensor, so its length says nothing: count the phase sensors,
// and when there are none assume three (the usual main fuse is 3 x the fuse current; as on the HAN gauge).
const phaseCount = (meter, power) => Math.max(((meter && meter.power) || []).filter(Boolean).length, power.length > 1 ? power.length : 3);

window.__cozifyDevEnergyInternals = { evidenceLines, askLabels, phaseCount, fuseMaxKw, labelOf, priceInfo, tellNames, cqLabels: (l) => Object.fromEntries(Object.keys(STR.en).filter((k) => /^cq_/.test(k)).map((k) => [k, T(l, k)])) };

// The amber line chart of the last 24 hours (Now and the Learning details); the built-in history when apexcharts is not there.
function powerChart(meter, power, apex, hass, l) {
  const comma = DEC;
  const unitW = power.some((id) => String((hass.states[id] || { attributes: {} }).attributes.unit_of_measurement || "").toLowerCase() === "w");
  return apex ? full({ type: "custom:apexcharts-card", graph_span: "24h", header: { show: false },
      chart_type: power.length > 1 && !meter.total ? "area" : "line", update_interval: "2min",
      now: { show: true, color: "#ffd54f", label: "" },
      apex_config: { chart: { height: 160, stacked: power.length > 1 && !meter.total }, legend: { show: false }, stroke: { width: 1.8 },
        fill: { type: "gradient", gradient: { opacityFrom: 0.45, opacityTo: 0.02 } }, grid: { borderColor: "rgba(255,255,255,0.08)" } },
      yaxis: [{ decimals: 1, min: 0, apex_config: { labels: { formatter: "EVAL:function (v) { return v.toFixed(1).replace('.', '" + comma + "') + ' kW'; }" } } }],
      series: power.map((id, i) => ({ entity: id, name: power.length > 1 && !meter.total ? `L${i + 1}` : T(l, "power_now"),
        color: ["#ffb300", "#ff7043", "#4fc3f7"][i % 3], extend_to: "now", type: "area",
        ...(unitW ? { transform: "return x / 1000;" } : {}) })) })
      : full({ type: "history-graph", hours_to_show: 24, entities: power.map((id, i) => ({ entity: id, ...(power.length > 1 && !meter.total ? { name: `L${i + 1}` } : {}) })) });
}

function nowView(m, e, l, hass, sankey, apex, cfg) {
  const meter = m.meter || {};
  const power = meterPower(m), price = meter.price;
  const sections = [];
  const hero = [];
  const comma = DEC;
  const fmt = `((x, d) => Number(x).toFixed(d).replace('.', '${comma}'))`;
  if (power.length) {
    const ids = JSON.stringify(power);
    const kwJs = `(${ids}.reduce((a, id) => { const s = states[id]; if (!s) return a; const n = parseFloat(s.state); if (Number.isNaN(n)) return a; return a + (String(s.attributes.unit_of_measurement || '').toLowerCase() === 'kw' ? n : n / 1000); }, 0))`;
    hero.push(luxGauge({ entity: power[0], update: power, valueJs: kwJs, max: fuseMaxKw(hass, meter, phaseCount(meter, power), cfg.max_kw), label: T(l, "power_now"), arcPx: 84,
      zones: [[0.5, "102,187,106"], [0.8, "255,179,0"], [1, "239,83,80"]], textJs: `((k) => (k > -0.9995 && k < 0.9995 ? Math.round(k * 1000) + ' W' : ${fmt}(k, 1) + ' kW'))(${kwJs})` }));
  }
  if (price) {
    // cents per kWh; green below price_medium, blue up to price_high, red above (set in the strategy options)
    const info = PRICE_JS(`states['${price}']`), cJs = `((p) => (p ? p.z : 0))(${info})`;
    // the limits of a Cozify HAN's own price settings when the price comes from one (same scale as on the HAN's dashboard)
    const limits = (hass.states[meter.price_limits] || hass.states[price] || {}).attributes || {}, lo = Number(limits.price_low), hi = Number(limits.price_high);
    const han = lo > 0 && hi > lo;
    const pm = han ? lo : cfg.price_medium, ph = han ? hi : cfg.price_high, top = ph * 1.5;
    hero.push(luxGauge({ entity: price, update: [price], valueJs: cJs, max: top, label: T(l, "price_now"), arcPx: 84,
      zones: [[pm / top, "102,187,106"], [ph / top, "79,195,247"], [1, "239,83,80"]], textJs: `((p) => (p ? ${fmt}(p.v, p.d) + ' ' + p.unit : '–'))(${info})` }));
  }
  if (e.nilm_today) {
    // What today costs, when the meter has that (a Cozify HAN does), with the kWh as the small line. Without it:
    // the kWh and how much of it is known.
    const cost = meter.cost_today && hass.states[meter.cost_today] ? meter.cost_today : null;
    if (cost && m.entry_id) hero.push({ type: `custom:${TYPE}-costgauge-card`, entry_id: m.entry_id, cost, today: e.nilm_today, dec: DEC,
      labels: { label: T(l, "cost_today"), usual: T(l, "cost_usual"), usualShort: T(l, "cost_usual_s") }, grid_options: { columns: 4, rows: "auto" } });
    else     hero.push(sized(heroBox(luxPanel({ entity: e.nilm_today, update: cost ? [e.nilm_today, cost] : [e.nilm_today], rgbJs: "BLUE", htmlJs: `
      const a = entity.attributes, total = Number(entity.state) || 0;
      const known = a.known_kwh != null && total > 0 ? Math.round(a.known_kwh / total * 100) : null;
      const cs = ${cost ? `states['${cost}']` : "null"}, money = cs ? parseFloat(cs.state) : NaN;
      if (cs && !Number.isNaN(money)) {
        const u = String(cs.attributes.unit_of_measurement || ''), sym = /^(eur|€)$/i.test(u) ? '€' : u;
        return '<div style="${HERO_INNER}"><div style="font-size:clamp(13px,4.2vw,19px);font-weight:300;white-space:nowrap">' + ${fmt}(money, 2) + ' ' + sym + '</div>' +
          '<div style="margin-top:4px;font-size:12px;color:rgb(' + BLUE + ')">' + ${fmt}(total, 1) + ' kWh</div>' +
          '<div style="margin-top:4px">' + muted('${T(l, "cost_today")}') + '</div></div>';
      }
      return '<div style="${HERO_INNER}"><div style="font-size:clamp(13px,4.2vw,19px);font-weight:300;white-space:nowrap">' + ${fmt}(total, 1) + ' kWh</div>' +
        (known != null ? '<div style="margin-top:4px;font-size:12px;color:rgb(' + BLUE + ')">' + '${T(l, "known_pct")}'.replace('{0}', known) + '</div>' : '') +
        '<div style="margin-top:4px">' + muted('${T(l, "today_kwh")}') + '</div></div>';` })), 4));
  }
  const cards = [];
  if (hero.length) cards.push({ type: "grid", columns: hero.length, square: false, grid_options: { columns: "full", rows: "auto" }, cards: hero });
  // questions waiting come right under the gauges
  if (e.nilm_unknown && e.nilm_pick) {
    cards.push({ type: "conditional", grid_options: { columns: "full", rows: "auto" }, conditions: [{ condition: "state", entity: e.nilm_pick, state_not: "–" }, { condition: "numeric_state", entity: e.nilm_unknown, attribute: "questions", above: 0 }],
      card: luxButton({ entity: e.nilm_unknown, icon: "mdi:help-circle-outline", rgb: "255,193,7", edge: "255,193,7",
        nameJs: `((n) => n === 1 ? '${T(l, "banner_n1")}' : '${T(l, "banner_n")}'.replace('{0}', n || ''))(entity && entity.attributes.questions != null ? entity.attributes.questions : ((entity && entity.attributes.events) || []).filter((x) => !x.watching && (x.group == null || x.group === x.id)).length)`, desc: T(l, "banner_d"),
        tap_action: { action: "navigate", navigation_path: "__TEACH__" } }) });
  }
  if (power.length) {
    cards.push(heading(T(l, "last24"), "mdi:chart-areaspline"));
    cards.push(powerChart(meter, power, apex, hass, l));
  }
  const flow = todayFlow(m, e, l, hass, true, sankey);
  cards.push(...flow);
  sections.push({ type: "grid", cards });
  return { title: T(l, "overview"), path: "now", type: "sections", max_columns: 1, sections };
}

function appliancesView(m, e, l, lux, hass, sankey, part) {
  if (lux && m.learning) return luxAppliancesView(m, e, l, hass, sankey, part);
  const sections = [];
  if (!m.learning) {
    sections.push({ type: "grid", cards: [heading(T(l, "learning_off"), "mdi:brain"),
      { type: "markdown", content: T(l, "learning_off_text") }] });
  } else {
    const named = m.appliances.length
      ? grid2(m.appliances.map((id) => lux ? { ...luxAppliance(id, l), name: shortName(hass, id) } : {
        type: "tile", entity: id, name: shortName(hass, id), vertical: true, state_content: ["state", "energy_today_kwh"] }))
      : { type: "markdown", content: T(l, "none_named") };
    sections.push({ type: "grid", cards: [heading(T(l, "running"), "mdi:home-lightning-bolt"), named] });

    const dc = DEC;
    const list = e.nilm_unknown ? {
      type: "markdown",
      content: `{% set ev = state_attr('${e.nilm_unknown}', 'events') or [] %}{% if not ev %}${T(l, "no_unknown")}{% else %}` +
        `| # | ${T(l, "when")} | kW | ${T(l, "phase_short")} | ${T(l, "suggestion")} |\n|---:|---|---:|:---:|---|\n` +
        `{% for x in ev %}| {{ x.id }} | {{ (x.start | as_datetime | as_local).strftime('%-d.%-m %H:%M') }} | ` +
        `{{ ('%.1f' | format(x.power_w / 1000)) | replace('.', '${dc}') }} | {{ x.lines or x.phases }} | {{ x.suggestion or '' }} |\n{% endfor %}{% endif %}`,
    } : null;
    const naming = [];
    if (e.nilm_pick) {
      naming.push(heading(T(l, "name_events"), "mdi:tag-text"));
      naming.push({ type: "markdown", content: T(l, "unknown_help") });
      naming.push({ type: "entities", show_header_toggle: false, entities: [
        { entity: e.nilm_pick, name: T(l, "pick") },
        { entity: e.nilm_name, name: T(l, "name") },
        { entity: e.nilm_category, name: T(l, "category") },
        ...(e.nilm_type ? [{ entity: e.nilm_type, name: T(l, "fix_type") + " (" + T(l, "optional") + ")" }] : []),
        ...(e.nilm_type_custom ? [{ entity: e.nilm_type_custom, name: T(l, "fix_type_custom") }] : []),
        ...(e.nilm_make ? [{ entity: e.nilm_make, name: T(l, "fix_make") + " (" + T(l, "optional") + ")" }] : []),
        ...(e.nilm_model ? [{ entity: e.nilm_model, name: T(l, "fix_model") + " (" + T(l, "optional") + ")" }] : [])] });
      const press = (id) => ({ action: "perform-action", perform_action: "button.press", target: { entity_id: id } });
      naming.push(grid2(lux ? [
        luxButton({ name: T(l, "do_name"), icon: "mdi:tag-check", rgb: "77,182,172", tap_action: press(e.nilm_label) }),
        luxButton({ name: T(l, "do_ignore"), icon: "mdi:eye-off", rgb: "144,164,174", tap_action: press(e.nilm_ignore) }),
      ] : [
        { type: "tile", entity: e.nilm_label, name: T(l, "do_name"), icon: "mdi:tag-check", color: "teal", tap_action: press(e.nilm_label), hide_state: true },
        { type: "tile", entity: e.nilm_ignore, name: T(l, "do_ignore"), icon: "mdi:eye-off", color: "grey", tap_action: press(e.nilm_ignore), hide_state: true },
      ]));
    }
    if (list) naming.push(heading(T(l, "unknown"), "mdi:help-circle-outline"), list);
    sections.push({ type: "grid", cards: naming });
  }
  return { title: T(l, "appliances"), path: "appliances", type: "sections", max_columns: 2, sections };
}

async function defined(tag, ms) {
  if (customElements.get(tag)) return true;
  return Promise.race([customElements.whenDefined(tag).then(() => true),
    new Promise((res) => setTimeout(() => res(false), ms))]);
}

// --- Learning: how the appliance learning is doing (advanced) ------------------
// The house meter's own power sensors: the total, or the phases when the meter shows no total.
function meterPower(m) {
  const meter = m.meter || {};
  return meter.total ? [meter.total] : (meter.power || []).filter(Boolean);
}

// Power now (and the price) of the house meter, with the last 24 hours as on Now. The price is written as on Now:
// cents per kWh in the number format of Home Assistant ("3,3 c").
function meterCards(m, l, lux, hass, apex) {
  const power = meterPower(m);
  const price = (m.meter || {}).price;
  if (!power.length && !price) return [];
  const phases = !(m.meter || {}).total && power.length === 3;
  const rows = [...power.map((id, i) => ({ entity: id, ...(phases ? { name: `L${i + 1}` } : { name: T(l, "power_now") }) })),
    ...(price && !lux ? [{ entity: price, name: T(l, "price_now") }] : [])];
  // the same flat row for each value (Power and Price): icon, name, the value on the right
  const flatRow = (entity, name, icon, rgb, valueJs) => ({ type: "custom:button-card", entity, name, show_state: false, icon,
    tap_action: { action: "more-info" }, custom_fields: { v: `[[[ return ${valueJs}; ]]]` },
    styles: { card: [{ padding: "10px 14px" }, { "border-radius": "18px" }, { background: "var(--ha-card-background, var(--card-background-color))" },
        { border: "1px solid rgba(255,255,255,0.12)" }, { "box-shadow": "none" }],
      grid: [{ "grid-template-areas": "\"i n v\"" }, { "grid-template-columns": "28px 1fr auto" }, { "column-gap": "8px" }],
      icon: [{ width: "22px" }, { color: `rgb(${rgb})` }], name: [{ "justify-self": "start" }, { "font-size": "14px" }, { "font-weight": "600" }],
      custom_fields: { v: [{ "justify-self": "end" }, { "font-size": "16px" }, { "font-weight": "300" }] } } });
  const kwJs = `((s) => { if (!s) return '–'; const n = parseFloat(s.state); if (Number.isNaN(n)) return '–'; ` +
    `const k = String(s.attributes.unit_of_measurement || '').toLowerCase() === 'kw' ? n : n / 1000; return Math.abs(k) < 0.9995 ? Math.round(k * 1000) + ' W' : k.toFixed(1).replace('.', '${DEC}') + ' kW'; })(entity)`;
  const powerRows = lux ? power.map((id, i) => flatRow(id, phases ? `L${i + 1}` : T(l, "power_now"), "mdi:flash", "255,179,0", kwJs)) : [];
  const priceJs = `((p) => (p ? p.v.toFixed(p.d).replace('.', '${DEC}') + ' ' + p.unit : '–'))(${PRICE_JS("entity")})`;
  const priceCard = lux && price ? flatRow(price, T(l, "price_now"), "mdi:cash", "255,179,0", priceJs) : null;
  return [heading(T(l, "meter_h"), "mdi:meter-electric-outline"),
    ...(lux ? powerRows : rows.length ? [{ type: "entities", show_header_toggle: false, entities: rows }] : []),
    ...(priceCard ? [priceCard] : []),
    ...(power.length ? [lux ? powerChart(m.meter || {}, power, apex, hass, l)
      : { type: "history-graph", hours_to_show: 24, entities: rows.slice(0, power.length) }] : [])];
}

function learnAction(m, l) {
  return { action: "perform-action", perform_action: `${DOMAIN}.learn_from_history`, data: { days: 7, entry_id: m.entry_id },
    confirmation: { text: T(l, "learn_confirm") } };
}
const integrationPage = { action: "navigate", navigation_path: `/config/integrations/integration/${DOMAIN}` };

// A link button of the Settings view (and of the Learning view): the same label and look wherever it is.
function linkButton(l, lux, key, icon, rgb, path) {
  const tap_action = { action: "navigate", navigation_path: path };
  return lux ? luxButton({ name: T(l, key), desc: T(l, key + "_d"), icon, rgb, tap_action })
    : { type: "button", name: T(l, key), icon, tap_action };
}
const reportButton = (l, lux) => linkButton(l, lux, "set_report", "mdi:email-fast-outline", GREEN, integrationPage.navigation_path);

function learningButtons(m, e, l, lux) {
  const s = e.nilm_status;
  const buttons = [];
  if (m.learning) buttons.push(lux ? luxButton({
    name: T(l, "learn_history"), icon: "mdi:history", rgb: "255,179,0", entity: s, tap_action: learnAction(m, l),
    nameJs: s ? `(entity && entity.attributes.history_running) ? '${T(l, "learning_running")} ' + entity.attributes.history_running.days_done + '/' + entity.attributes.history_running.days + ' ${T(l, "days")}' : '${T(l, "learn_history")}'` : null,
    busyJs: s ? "entity && entity.attributes.history_running" : null })
    : { type: "button", name: T(l, "learn_history"), icon: "mdi:history", tap_action: learnAction(m, l), show_state: false });
  buttons.push(lux ? luxButton({ name: T(l, "integration"), icon: "mdi:puzzle", rgb: "100,181,246", tap_action: integrationPage })
    : { type: "button", name: T(l, "integration"), icon: "mdi:puzzle", tap_action: integrationPage, show_state: false });
  return buttons;
}

// The left column of both variants: buttons, the learning-off note, the report button and the meter.
function learningLeft(m, e, l, lux, hass, apex) {
  const left = [heading(T(l, "integration"), "mdi:puzzle"), grid2(learningButtons(m, e, l, lux))];
  if (!m.learning) left.push(heading(T(l, "learning_off"), "mdi:brain"),
    { type: "markdown", content: T(l, "learning_off_text") });
  // Something wrong? The same button as in Settings.
  if (m.report) left.push(reportButton(l, lux));
  left.push(...meterCards(m, l, lux, hass, apex));
  return left;
}

const DISCLAIMER = (l) => full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "disclaimer")}</font>` });

function luxLearningView(m, e, l, hass, apex) {
  const left = learningLeft(m, e, l, true, hass, apex);
  const right = [];
  const s = e.nilm_status;
  if (m.learning && s) {
    right.push(heading(T(l, "learning"), "mdi:brain"));
    right.push(luxPanel({ entity: s, update: [s], rgbJs: `(at('${s}', 'history_running') ? AMBER : (at('${s}', 'unreliable') || []).length ? AMBER : BLUE)`, htmlJs: `
      const c = at('${s}', 'cycles') || {}, f = at('${s}', 'followed') || {}, h = at('${s}', 'last_history'), r = at('${s}', 'history_running');
      let out = line(c.new ? AMBER : GREEN, '${T(l, "unknown_cycles")}', c.new || 0);
      out += line(GREEN, '${T(l, "auto")}', c.auto || 0);
      out += line(GREEN, '${T(l, "labelled")}', c.labelled || 0);
      if (c.masked) out += line(GREY, '${T(l, "masked")}', c.masked);
      if (c.ignored) out += line(GREY, '${T(l, "ignored")}', c.ignored);
      out += line(GREY, '${T(l, "followed")}', escH(st('${s}')) + '<br>' + muted((f.power || 0) + ' ${T(l, "power_w")} · ' + (f.temperature || 0) + ' ${T(l, "temperature")} · ' + ((f.switch || 0) + (f.climate || 0)) + ' ${T(l, "switches")}'));
      const sub = at('${s}', 'subtracted_w') || 0; if (sub) out += line(BLUE, '${T(l, "subtracted")}', sub + ' W');
      out += line(GREY, '${T(l, "model")}', at('${s}', 'model_loaded') ? '${T(l, "loaded")}' : '${T(l, "none")}');
      const lost = (at('${s}', 'unreliable') || []).length;
      if (lost) out += line(AMBER, '${T(l, "misplaced")}'.replace('{0}', lost), '');   // the Choose rooms button is under the panel
      if (r) out += line(AMBER, '<b>${T(l, "history_running")}</b>', '${T(l, "day_of")}'.replace('{0}', r.days_done).replace('{1}', r.days) + '<br>' + muted(r.cycles_found + ' ${T(l, "cycles_so_far")}'));
      else if (h) out += line(GREY, '${T(l, "history_last")}', when(h.ran_at) + '<br>' + muted(h.cycles_found + ' ${T(l, "cycles")} · ' + h.unknown + ' ${T(l, "unknown_l")} · ' + (h.already_known || 0) + ' ${T(l, "known_l")}'));
      return out;` }));
    if (e.nilm_status) {
      const rooms = luxButton({ name: T(l, "choose_rooms"), icon: "mdi:floor-plan", rgb: "255,179,0", tap_action: integrationPage });
      rooms.triggers_update = [s];
      rooms.entity = s;
      rooms.styles.card.push({ display: `[[[ return ((entity && entity.attributes.unreliable) || []).length ? 'block' : 'none'; ]]]` });
      right.push(rooms);
    }
    right.push(heading(T(l, "metered"), "mdi:power-plug-outline"));
    right.push(luxPanel({ entity: s, update: [s], rgbJs: "BLUE", htmlJs: `
      const M = at('${s}', 'metered') || [];
      const all = M.filter((d) => !d.mirror && (d.subtracted || d.observations > 0));
      const used = [];
      for (const d of all) { const o = used.find((x) => x.name === d.name);
        if (!o) used.push({ ...d }); else { o.watts = Math.max(o.watts, d.watts); o.observations = Math.max(o.observations, d.observations);
          if (d.subtracted && !o.subtracted) { o.subtracted = true; o.shares = d.shares; } } }
      let out = '';
      for (const d of used) {
        const sh = d.shares ? muted(' · L1/L2/L3 ' + d.shares.join('/') + ' %') : '';
        out += line(d.subtracted ? GREEN : AMBER, nm(d.name) + '<br>' + (d.subtracted ? muted('${T(l, "subtracting")}') + sh : muted('${T(l, "learning_n")} ' + Math.min(d.observations, 6) + '/6')), d.watts + ' W');
      }
      if (!used.length) out += muted('${T(l, "no_metered")}');
      const rest = M.length - all.length;
      if (rest > 0) out += '<div style="padding-top:6px">' + muted('${T(l, "followed_more")}'.replace('{0}', rest)) + '</div>';
      return out;` }));
    // Hints are closed until tapped; the Python side has already merged rows of the same name, watts and phases.
    right.push(luxPanel({ entity: s, update: [s], rgbJs: "GREY", htmlJs: `
      const H = at('${s}', 'hints') || [];
      if (!H.length) return muted('${T(l, "no_hints")}');
      return '<details><summary style="cursor:pointer;font-weight:600">' + '${T(l, "hints_n")}'.replace('{0}', H.length) + '</summary>' +
        H.map((x) => line(GREY, nm(x.name), (x.power_w ? '~' + x.power_w + ' W' : '–') +
          (x.phases ? ' · ' + x.phases + ' ${T(l, "phase_short")}' : '') + '<br>' + muted(x.count + ' ×'))).join('') + '</details>';` }));
  }
  right.push(DISCLAIMER(l));
  return { title: T(l, "learning"), path: "learning", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards: left }, { type: "grid", cards: right }] };
}

function learningView(m, e, l, lux, hass, apex) {
  if (lux) return luxLearningView(m, e, l, hass, apex);
  const left = learningLeft(m, e, l, false, hass, apex);
  const right = [];
  const s = e.nilm_status;
  if (m.learning && s) {
    right.push(heading(T(l, "learning"), "mdi:brain"));
    right.push({ type: "markdown", content:
      `{% set s = '${s}' %}{% set c = state_attr(s, 'cycles') or {} %}{% set f = state_attr(s, 'followed') or {} %}` +
      `{% set h = state_attr(s, 'last_history') %}{% set r = state_attr(s, 'history_running') %}{% set u = state_attr(s, 'unreliable') or [] %}| | |\n|---|---|\n` +
      `| ${T(l, "unknown_cycles")} | {{ c.get('new', 0) }} |\n| ${T(l, "auto")} | {{ c.get('auto', 0) }} |\n` +
      `| ${T(l, "labelled")} | {{ c.get('labelled', 0) }} |\n| ${T(l, "masked")} | {{ c.get('masked', 0) }} |\n` +
      `| ${T(l, "ignored")} | {{ c.get('ignored', 0) }} |\n` +
      `| ${T(l, "followed")} | {{ states(s) }}: {{ f.get('power', 0) }} ${T(l, "power_w")}, {{ f.get('temperature', 0) }} ${T(l, "temperature")}, {{ f.get('switch', 0) + f.get('climate', 0) }} ${T(l, "switches")} |\n` +
      `| ${T(l, "subtracted")} | {{ state_attr(s, 'subtracted_w') }} W |\n` +
      `| ${T(l, "model")} | {{ '${T(l, "loaded")}' if state_attr(s, 'model_loaded') else '${T(l, "none")}' }} |\n` +
      `{% if u %}| ${T(l, "misplaced", "{{ u | length }}")} [${T(l, "choose_rooms")}](/config/integrations/integration/${DOMAIN}) | |\n{% endif %}` +
      `{% if r %}| **${T(l, "history_running")}** | **${T(l, "day_of", "{{ r.days_done }}", "{{ r.days }}")}** · {{ r.cycles_found }} ${T(l, "cycles_so_far")} · ${T(l, "started")} {{ (r.started | as_datetime | as_local).strftime('%H:%M') }} |` +
      `{% else %}| ${T(l, "history_last")} | {% if h %}{{ (h.ran_at | as_datetime | as_local).strftime('%-d.%-m %H:%M') }}: {{ h.cycles_found }} ${T(l, "cycles")}, {{ h.unknown }} ${T(l, "unknown_l")}, {{ h.already_known }} ${T(l, "known_l")}{% else %}–{% endif %} |{% endif %}` });
    right.push(heading(T(l, "metered"), "mdi:power-plug-outline"));
    right.push({ type: "markdown", content:
      `{% set m = state_attr('${s}', 'metered') or [] %}{% if not m %}${T(l, "no_metered")}{% else %}` +
      `| ${T(l, "device")} | ${T(l, "now")} | L1 / L2 / L3 | ${T(l, "status")} |\n|---|---:|:---:|---|\n` +
      `{% for d in m[:15] %}| {{ d.name }} | {{ d.watts }} W | {{ (d.shares | join(' / ')) ~ ' %' if d.shares else '–' }} | ` +
      `{{ '${T(l, "mirror")}' if d.mirror else ('${T(l, "subtracting")}' if d.subtracted else '${T(l, "learning_n")} ' ~ ([d.observations, 6] | min) ~ '/6') }} |\n{% endfor %}` +
      `{% if m | length > 15 %}\n… +{{ m | length - 15 }}{% endif %}{% endif %}` });
    right.push(heading(T(l, "hints"), "mdi:lightbulb-on-outline"));
    right.push({ type: "markdown", content:
      `{% set hs = state_attr('${s}', 'hints') or [] %}{% if not hs %}${T(l, "no_hints")}{% else %}` +
      `| ${T(l, "device")} | W | ${T(l, "phase_short")} | × |\n|---|---:|:---:|---:|\n` +
      `{% for x in hs %}| {{ x.name }} | {{ x.power_w or '–' }} | {{ x.phases or '–' }} | {{ x.count }} |\n{% endfor %}{% endif %}` });
  }
  right.push(DISCLAIMER(l));
  return { title: T(l, "learning"), path: "learning", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards: left }, { type: "grid", cards: right }] };
}

// The Settings view (docs/UI_STANDARD.md): always the last tab, also without the Learning tab. Features is for the
// switches of the meter (learning, show in dashboard); More has the links.
// The switches of the meters that are not shown, so a hidden meter always has a way back (HIDDEN is set from the
// websocket answer before the views are built).
let HIDDEN = [];
// one neutral look for the rows of Settings; gold is only for the main action
const NEUTRAL = "176,190,197";
// the colour of a function, the same as on the Cozify HAN and Hub Settings: switches blue or violet, settings amber,
// report green, notices red
const VIOLET_BLUE = "100,181,246", VIOLET = "179,157,219", AMBER = "255,202,40", GREEN = "129,199,132", RED = "239,154,154";
function hiddenCards(l, lux) {
  const on = T(l, "set_on"), off = T(l, "set_off");
  const cards = [];
  // per meter that is not in use: its name on a line of its own, its two switches (short texts) below it
  HIDDEN.forEach((h) => {
    const title = String(h.title || "").replace(/[?\s]/g, "") ? h.title : T(l, "set_unnamed");
    const sw = [["nilm_show_in_dashboard", "set_show_s", "set_show", "mdi:view-dashboard-outline", VIOLET_BLUE], ["nilm_learning", "set_learn_s", "set_learn", "mdi:brain", VIOLET]]
      .map(([k, short, full, icon, rgb]) => { const ent = (h.entities || {})[k]; if (!ent) return null;
        return lux ? luxButton({ entity: ent, icon, rgb, nameJs: `${JSON.stringify(T(l, short) + ": ")} + (entity.state === 'on' ? '${on}' : '${off}')`, tap_action: { action: "toggle" } })
          : { type: "button", entity: ent, name: T(l, full), icon, show_state: true, tap_action: { action: "toggle" } }; }).filter(Boolean);
    if (sw.length) cards.push({ type: "heading", heading: title, heading_style: "subtitle", icon: "mdi:meter-electric-outline" },
      { type: "grid", columns: sw.length, square: false, cards: sw });
  });
  return cards.length ? [heading(T(l, "set_hidden"), "mdi:eye-off-outline"), ...cards] : [];
}

function settingsView(m, e, l, lux, advanced) {
  const integration = `/config/integrations/integration/${DOMAIN}`;
  const link = (key, icon, rgb, path) => linkButton(l, lux, key, icon, rgb, path);
  const on = T(l, "set_on"), off = T(l, "set_off");
  // The meter's switches: "Name: On/Off", as in the Cozify HAN's Settings.
  const features = [["nilm_learning", "set_learn", "mdi:brain", VIOLET],
    ["nilm_show_in_dashboard", "set_show", "mdi:view-dashboard-outline", VIOLET_BLUE],
    ["nilm_just_on", "set_just", "mdi:flash-alert-outline", VIOLET],
    ["nilm_phone", "set_phone", "mdi:cellphone-message", VIOLET_BLUE, true]].filter(([k]) => e[k]).map(([k, label, icon, rgb, pick]) => {
    const name = T(l, label), desc = T(l, label + "_d");
    // the phone is a choice, not a switch: a tap opens the list of phones (it changes at once, nothing restarts)
    const tap = pick ? { action: "more-info" } : { action: "toggle" };
    const shown = pick ? `(entity.state === 'off' || entity.state === 'unknown' || entity.state === 'unavailable' ? '${off}' : String(entity.state).replace(/^mobile_app_/, '').replace(/_/g, ' '))`
      : `(entity.state === 'on' ? '${on}' : '${off}')`;
    return lux ? luxButton({ entity: e[k], icon, rgb, desc, nameJs: `${JSON.stringify(name + ": ")} + ${shown}`, tap_action: tap })
      : { type: "button", entity: e[k], name, icon, show_state: true, tap_action: tap };
  });
  const cards = [
    ...(features.length ? [heading(T(l, "set_features"), "mdi:toggle-switch-outline"), ...features] : []),
    ...(m.ai ? [{ type: `custom:${TYPE}-ai-card`, entry_id: m.entry_id, ai: m.ai, grid_options: { columns: "full", rows: "auto" } },
      ...(m.ai.ask ? [{ type: `custom:${TYPE}-memory-card`, entry_id: m.entry_id, grid_options: { columns: "full", rows: "auto" } }] : [])] : []),
    heading(T(l, "set_more"), "mdi:cog-outline"),
    link("set_configure", "mdi:cog", AMBER, integration),
    ...(m.report ? [reportButton(l, lux)] : []),
    ...(advanced ? [link("set_learning", "mdi:brain", VIOLET, "__LEARNING__")] : []),
    link("set_repairs", "mdi:wrench-outline", RED, "/config/repairs"),
    ...hiddenCards(l, lux),
    full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "set_note")}</font>` }),
    DISCLAIMER(l)];
  return { title: T(l, "settings"), path: "settings", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards }] };
}

// Tab labels (the Cozify rule, same as the other Cozify dashboards): the name of the tab as text; with six tabs
// or more they do not fit a phone, so then every tab gets an icon instead (the name stays as its label).
const TAB_ICONS = { now: "mdi:speedometer", appliances: "mdi:home-lightning-bolt", teach: "mdi:brain", learning: "mdi:brain", settings: "mdi:cog-outline" };
function tabIcons(views) {
  // Home Assistant's tab bar scrolls (and its arrow covers the last tab) when the tabs are wider than the bar; a tab is about its text
  // plus 32 px, an icon tab 56 px (measured live: Overview 89, Devices 82, Teach 70, cog 56; the bar runs from x = 52 to about 322 at
  // 375 px and about 342 at 402/412). One style on a phone with four tabs (below 430 px): "Overview" as the word, then three icons
  // (Appliances, Teach, and Settings as the cog, the same cog as on a wide screen): 89 + 3 x 56 = 257, the cog ends near x = 309
  // (about 13 px spare at 375, about 33 px at 402/412). With six tabs (advanced) every tab is an icon. Names stay as labels and tooltips.
  const few = views.filter((v) => !v.subview).length, w = window.innerWidth || 1000;
  if (few >= 6) { views.forEach((v) => { v.icon = TAB_ICONS[v.path] || "mdi:view-dashboard"; }); return; }
  views.forEach((v) => { if (/(^|-)settings$/.test(v.path || "")) v.icon = "mdi:cog-outline"; });
  if (few < 4 || w >= 430) return;
  views.forEach((v) => {
    if (/(^|-)(appliances|teach)$/.test(v.path || "")) v.icon = TAB_ICONS[(v.path || "").replace(/^.*-(?=appliances$|teach$)/, "")] || "mdi:view-dashboard";
  });
}

// Buttons that open the Settings view of their own meter: its path is known once the views are named.
function pointToSettings(views) {
  const dash = window.location.pathname.split("/")[1];
  const sv = views.find((v) => /(^|-)settings$/.test(v.path || ""));
  const tv = views.find((v) => /(^|-)teach$/.test(v.path || ""));
  const lv = views.find((v) => /(^|-)learning$/.test(v.path || ""));
  const walk = (o) => {
    if (Array.isArray(o)) o.forEach(walk);
    else if (o && typeof o === "object") {
      if (o.navigation_path === "__SETTINGS__") o.navigation_path = sv ? `/${dash}/${sv.path}` : `/${dash}`;
      if (o.navigation_path === "__LEARNING__") o.navigation_path = lv ? `/${dash}/${lv.path}` : `/${dash}`;
      if (o.navigation_path === "__TEACH__") o.navigation_path = tv ? `/${dash}/${tv.path}` : `/${dash}`;
      Object.values(o).forEach(walk);
    }
  };
  walk(views);
}

// Shown while Home Assistant starts and the meters are not there yet: asks again every few seconds and opens the page when they are.
class CozifyStartingCard extends HTMLElement {
  setConfig(config) { this._c = config; }
  set hass(hass) {
    this._hass = hass;
    if (!this.firstChild) this.innerHTML = `<ha-card style="padding:20px;border-radius:18px;display:flex;gap:14px;align-items:center"><ha-icon icon="mdi:progress-clock" style="color:#ffca28"></ha-icon><span></span></ha-card>`;
    if (!this._n) this.querySelector("span").textContent = this._c.text;
  }
  getCardSize() { return 1; }
  connectedCallback() { clearInterval(this._t); this._t = setInterval(() => this._look(), 4000); }
  disconnectedCallback() { clearInterval(this._t); }
  async _look() {
    const h = this._hass;
    if (!h || h.connected === false || this._busy) return;
    this._busy = true;
    try {
      const res = await h.callWS({ type: WS });
      const running = !h.config || !h.config.state || h.config.state === "RUNNING";
      if ((res.meters || []).length || running) { clearInterval(this._t); this._open(); }
    } catch (err) {                 // not there yet: asked again; after some minutes it says what to do instead
      this._n = (this._n || 0) + 1;
      if (this._n > 60 && this._c.none) this.querySelector("span").textContent = this._c.none;
    }
    this._busy = false;
  }
  _open() { window.location.reload(); }
}
if (!customElements.get(`${TYPE}-starting-card`)) customElements.define(`${TYPE}-starting-card`, CozifyStartingCard);

// What the page made last depends on (see registry_watch.js), so that a device of another integration that moves (a router's
// via_device_id) does not make the page again, and a real change does:
//  - the registry: this integration's own entities (a new or removed appliance), the entities the page lists (the appliances, the
//    meter's sensors, the switches) and the devices and rooms they are in; the rooms of the home all count (a room word in a name);
//  - the state of the appliances and the meter's sensors only where the page used it: gone or back (an appliance that is no longer
//    found is left out), its name, source, category and unit (not its value: that changes every second);
//  - the switches (learning on/off, shown in the dashboard), with the second page five seconds after a change;
//  - a request of a card after it saved a setting that is read only when the page is made (household, AI): window.__cozifyDevEnergyRegen().
let watched = { platforms: [DOMAIN], entities: new Set(), devices: new Set(), areaIds: new Set(), areaNames: new Set(), modes: {}, states: new Set(), areaCount: 0 };
const REGEN = { now: false, settleAt: 0 };
window.__cozifyDevEnergyRegen = () => { REGEN.now = true; };
const STATE_FIELDS = ["friendly_name", "appliance", "source", "category", "unit_of_measurement", "price_low", "price_high"];
const gone = (st) => !st || st.state === "unavailable" || st.state === "unknown";
function statesChanged(oldHass, newHass, ids) {
  try {
    const o = oldHass.states, n = newHass.states;
    if (!o || !n || o === n) return false;
    for (const id of ids) {
      const a = o[id], b = n[id];
      if (a === b) continue;
      if (gone(a) !== gone(b)) return true;
      if (a && b && STATE_FIELDS.some((f) => (a.attributes || {})[f] !== (b.attributes || {})[f])) return true;
    }
  } catch (err) { /* a check that fails never makes the page again */ }
  return false;
}

class CozifyEnergyDashboardStrategy extends HTMLElement {
  // Home Assistant asks on every update of hass whether the page must be made again.
  static shouldRegenerate(config, oldHass, newHass) {
    if (REGEN.now) { REGEN.now = false; REGEN.settleAt = Date.now() + SETTLE_MS; return true; }       // a card saved a setting: once now, once more when the integration is loaded again
    if (REGEN.settleAt && Date.now() >= REGEN.settleAt) { REGEN.settleAt = 0; return true; }
    if (registryChanged(oldHass, newHass, watched) || modeChanged(newHass, watched.modes)) return true;
    try {
      if (oldHass && newHass && oldHass !== newHass) {
        if (oldHass.config && newHass.config && oldHass.config.state !== newHass.config.state) return true;      // Home Assistant has started
        if (oldHass.areas !== newHass.areas && newHass.areas && Object.keys(newHass.areas).length !== watched.areaCount) return true;     // a room added or removed
        return statesChanged(oldHass, newHass, watched.states);
      }
    } catch (err) { /* nothing to compare */ }
    return false;
  }

  static async generate(config, hass) {
    const l = lang(hass);
    watched = { platforms: [DOMAIN], entities: new Set(), devices: new Set(), areaIds: new Set(), areaNames: new Set(), modes: watched.modes || {}, states: new Set(), areaCount: 0 };
    DEC = decimalMark(hass, l);
    let meters = [], starting = !!hass.config && !!hass.config.state && hass.config.state !== "RUNNING";
    try {
      const res = await hass.callWS({ type: WS });
      meters = res.meters || [];
      HIDDEN = res.hidden || [];
    } catch (err) {
      meters = [];
      HIDDEN = [];
      starting = starting || (err && err.code) === "unknown_command";        // the integration is not there yet
    }
    if (!meters.length && starting) {
      return { title: TITLE, views: [{ title: T(l, "appliances"), type: "sections", max_columns: 1,
        sections: [{ type: "grid", cards: [{ type: `custom:${TYPE}-starting-card`, text: T(l, "starting"), none: T(l, "no_meter"), grid_options: { columns: "full", rows: "auto" } }] }] }] };
    }
    if (!meters.length) {
      const lux0 = config.luxury === false ? false : await defined("button-card", 1500);
      return { title: TITLE, views: [{ title: T(l, "appliances"), type: "sections", max_columns: 1,
        sections: [{ type: "grid", cards: [{ type: "markdown", content: T(l, "no_meter") }, ...hiddenCards(l, lux0)] }] }] };
    }
    // wait for the custom cards at once (they load in parallel), at most 1.5 s
    const [hasButton, hasSankey, hasApex] = config.luxury === false ? [false, false, false]
      : await Promise.all([defined("button-card", 1500), defined("sankey-chart", 1500), defined("apexcharts-card", 1500)]);
    const cfg = { max_kw: Number(config.max_kw) > 0 ? Number(config.max_kw) : 11, price_medium: Number(config.price_medium) > 0 ? Number(config.price_medium) : 10, price_high: Number(config.price_high) > 0 ? Number(config.price_high) : 50 };
    const lux = hasButton;
    {
      const ents = [], sw = [], stateIds = [];
      HIDDEN.forEach((h) => Object.values(h.entities || {}).forEach((id) => { ents.push(id); sw.push(id); }));
      meters.forEach((m) => {
        Object.values(m.entities || {}).forEach((id) => { ents.push(id); if (String(id).startsWith("switch.")) sw.push(id); });
        (m.appliances || []).forEach((id) => { ents.push(id); stateIds.push(id); });
        const mt = m.meter || {};
        [...(mt.power || []), mt.total, mt.price, mt.price_limits, mt.cost_today].filter(Boolean).forEach((id) => { ents.push(id); stateIds.push(id); });
      });
      // the entities that say which appliance a name is (tileName): the page looks them up in the states
      Object.keys(hass.states || {}).forEach((k) => { if (k.startsWith("binary_sensor.") && hass.states[k].attributes && hass.states[k].attributes.appliance) { ents.push(k); stateIds.push(k); } });
      const previous = watched.modes;
      watched = usedBy(hass, { platforms: [DOMAIN], entities: ents });
      watched.modes = modesOf(hass, sw, previous);
      watched.states = new Set(stateIds);
      const areas = hass.areas || {};
      Object.keys(areas).forEach((id) => { watched.areaIds.add(id); if (areas[id] && areas[id].name) watched.areaNames.add(areas[id].name); });
      watched.areaCount = Object.keys(areas).length;
    }
    const build = (m) => {
      const e = m.entities || {};
      const views = [];
      if (lux && m.learning) {
        views.push(nowView(m, e, l, hass, lux && hasSankey, hasApex, cfg));
        views.push(appliancesView(m, e, l, lux, hass, lux && hasSankey, "appliances"));
        const teach = appliancesView(m, e, l, lux, hass, lux && hasSankey, "teach");
        views.push(teach);
        if (config.advanced) { const lv = learningView(m, e, l, lux, hass, hasApex); lv.subview = true; views.push(lv); }     // opened from Settings
      } else {
        views.push(appliancesView(m, e, l, lux, hass, lux && hasSankey));
        if (config.advanced) views.push(learningView(m, e, l, lux, hass, hasApex));
      }
      views.push(settingsView(m, e, l, lux, lux && m.learning && config.advanced));                // always last
      tabIcons(views);
      const hh = (collapsed) => ({ type: `custom:${TYPE}-household-card`, entry_id: m.entry_id, household: m.household || {},
        choices: m.choices || {}, collapsed, grid_options: { columns: "full", rows: "auto" } });
      if (!m.setup && views[0].sections) {
        // The setup questions have not been answered: the household card is open at the very top, gone once they are.
        views[0].sections.unshift({ type: "grid", column_span: 2, cards: [hh(false)] });
      }
      const last = views[views.length - 1];
      if (last.sections && last.sections[0] && m.choices) {
        // After the features, before "More".
        const cs = last.sections[0].cards, at = cs.findIndex((c) => c.heading === T(l, "set_more"));
        cs.splice(at < 0 ? 0 : at, 0, hh(true));
      }
      return views;
    };
    setLocNames(meters, l);
    const picked = meters.find((x) => x.entry_id === config.entry_id);
    // A device marked as a test device is not shown (it can still be picked by its entry).
    if (meters.some((x) => !x.test)) meters = meters.filter((x) => !x.test);
    // Two meters can share a title (the same Cozify HAN twice): number them so that their tabs can be told apart.
    const seen = {};
    meters.forEach((x) => { seen[x.title] = (seen[x.title] || 0) + 1; });
    const nth = {};
    meters.forEach((x) => { if (seen[x.title] > 1) { nth[x.title] = (nth[x.title] || 0) + 1; if (nth[x.title] > 1) x.title = `${x.title} (${nth[x.title]})`; } });
    if (picked || meters.length === 1) {
      const m = picked || meters[0];
      const own = build(m);
      pointToSettings(own);
      return { title: meters.length > 1 ? m.title : TITLE, views: own };
    }
    // Several meters: one tab per meter (its appliances); the meter's other views open from buttons on it.
    const slug = (t, i) => (String(t).toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "house") + "-" + (i + 1);
    const go = (path) => ({ action: "navigate", navigation_path: `/${window.location.pathname.split("/")[1]}/${path}` });
    const views = [];
    meters.forEach((m, i) => {
      const prefix = slug(m.title, i), own = build(m);
      const links = own.slice(1).map((v) => ({ title: v.title, path: `${prefix}-${v.path}`, icon: v.path === "learning" || v.path === "teach" ? "mdi:brain" : v.path === "settings" ? "mdi:cog-outline" : v.path === "now" ? "mdi:flash" : "mdi:home-lightning-bolt" }));
      own.forEach((v, k) => {
        v.path = k === 0 ? prefix : `${prefix}-${v.path}`;
        if (k === 0) { v.title = m.title; v.icon = undefined; } else { v.subview = true; v.title = `${m.title}: ${v.title}`; v.back_path = `/${window.location.pathname.split("/")[1]}/${prefix}`; }
      });
      pointToSettings(own);
      if (links.length) {
        const nav = { type: "grid", column_span: 2, cards: [{ type: "grid", columns: links.length, square: false,
          grid_options: { columns: "full", rows: "auto" },
          cards: links.map((x) => (lux ? luxButton({ name: x.title, icon: x.icon, rgb: "100,181,246", tap_action: go(x.path) })
            : { type: "button", name: x.title, icon: x.icon, tap_action: go(x.path) })) }] };
        own[0].sections = [nav, ...(own[0].sections || [])];
      }
      views.push(...own);
    });
    return { title: TITLE, views };
  }

  static async getConfigElement() {
    return document.createElement(`${TYPE}-strategy-editor`);
  }
}

class CozifyEnergyStrategyEditor extends HTMLElement {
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
      { name: "entry_id", selector: { text: {} } },
    ];
    this._form.computeLabel = (s) => T(l, `opt_${s.name}`);
  }
}



// One look for the two frames of the question: an amber frame for "what was it?" and a violet one for the prompt
// The blue panel both pages open under what was tapped: same frame, a pointer up to the tapped thing, the others step back
const PANEL_CSS = `
  .detail { grid-column: 1 / -1; min-width: 0; position: relative; box-sizing: border-box; margin-top: 6px; padding: 8px; border-radius: 22px;
    border: 2px solid rgba(100,181,246,0.95); background: rgba(100,181,246,0.07); }
  .detail::before { content: ""; position: absolute; top: -9px; left: calc(var(--px, 50%) - 8px); width: 14px; height: 14px; transform: rotate(45deg); border-radius: 3px 0 0 0;
    border-top: 2px solid rgba(100,181,246,0.95); border-left: 2px solid rgba(100,181,246,0.95); background: linear-gradient(135deg, #1b2530 50%, transparent 50%); }
  .detail[hidden] { display: none; }`;
const FRAME_CSS = `
  :host { display: block; }
  .frame { border-radius: 18px; padding: 14px 16px; box-sizing: border-box; }
  .frame.amber { background: var(--ha-card-background, var(--card-background-color)); border: 1px solid rgba(255,255,255,0.12); }      /* a frame is grey: colour only for a state */
  .frame.green { background: var(--ha-card-background, var(--card-background-color)); border: 1px solid rgba(102,187,106,0.5);  }
  .frame.violet { background: var(--ha-card-background, var(--card-background-color)); border: 1px solid rgba(255,255,255,0.12); padding: 12px; }
  .muted { color: var(--secondary-text-color); font-size: 12px; }
  .kick { font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: var(--secondary-text-color); padding-bottom: 4px; }
  .head { font-size: 16px; line-height: 1.45; } .head b.kw { font-size: 20px; }
  .opt { width: 100%; margin-top: 8px; border-radius: 12px; padding: 11px 14px; font: inherit; font-weight: 600; text-align: left; cursor: pointer; color: var(--primary-text-color);
    display: flex; align-items: center; gap: 10px; background: var(--ha-card-background, var(--card-background-color)); border: 1px solid rgba(255,255,255,0.16); }
  .opt ha-icon { --mdc-icon-size: 20px; color: var(--secondary-text-color); flex: none; } .opt:active { transform: scale(.98); }
`;
// The amber frame: when and how big it was, what the AI noted, and the tap answers
class CozifyEventCard extends HTMLElement {
  // the cards under the name buttons (More than one thing, Keep watching, Never ask): made once, kept, given every update
  async _actions() {
    if (this._actionSt) { this._actionSt.hass = this._hass; return; }
    if (this._makingActions || !this._c.actions || !this._c.actions.length || !window.loadCardHelpers) return;
    this._makingActions = true;
    try {
      const helpers = await window.loadCardHelpers();
      this._actionSt = helpers.createCardElement({ type: "vertical-stack", cards: this._c.actions });
      this._root.querySelector(".actionhost").append(this._actionSt);
      if (this._hass) this._actionSt.hass = this._hass;
    } catch (err) { this._makingActions = false; }
  }
  setConfig(config) {
    this._c = config;
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
      // The frame, the tap answers and the AI box are made once and only updated after that: a redraw that moved the AI box
      // would drop the keyboard of a phone and the text being typed.
      this._root.innerHTML = `<style>${FRAME_CSS}
        .askrow { width: 100%; box-sizing: border-box; font: inherit; cursor: pointer; display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 8px 14px; margin-top: 10px; text-align: left;
          color: var(--primary-text-color); background: rgba(179,157,219,0.10); border: 1px solid rgba(179,157,219,0.35); border-radius: 18px; }
        .askrow .at { flex: 1; font-weight: 600; } .askrow ha-icon { --mdc-icon-size: 20px; color: rgb(179,157,219); } .askrow:disabled { cursor: default; opacity: 1; }
        .askwrap[hidden], .askhost[hidden] { display: none; } .askwrap { padding-top: 12px; } .actionhost { padding-top: 8px; }
        .opt.sm { margin-top: 6px; padding: 8px 12px; font-weight: 500; min-height: 40px; } .more { margin-top: 10px; background: none; border: 0; padding: 8px 0; min-height: 44px; font: inherit; font-size: 13px; font-weight: 600; color: #4db6ac; cursor: pointer; text-align: left; }
        .namehost { padding-top: 12px; } .namehost[hidden] { display: none; } .namehost .row { display: flex; gap: 8px; align-items: stretch; flex-wrap: wrap; } .namehost .row input { flex: 1 1 200px; } .namehost .row button.save { flex: 1 1 auto; }
        .namehost input { flex: 1; min-width: 0; box-sizing: border-box; min-height: 48px; padding: 8px 14px; font: inherit; font-size: 16px; color: var(--primary-text-color); border-radius: 12px; outline: 0;
          background: rgba(255,255,255,0.05); border: 1px solid rgba(100,181,246,0.45); } .namehost input:focus { border-color: rgba(100,181,246,0.95); }
        .namehost button.save { flex: none; min-width: 48px; min-height: 48px; border-radius: 12px; cursor: pointer; font: inherit; font-weight: 600; padding: 0 14px; color: var(--primary-text-color);
          background: rgba(255,255,255,0.04); border: 1px solid rgba(100,181,246,0.95); } .namehost button:disabled { opacity: .45; cursor: default; }
        .namehost .hint { padding-bottom: 8px; font-size: 13px; color: var(--secondary-text-color); line-height: 1.4; } .namehost .nlab { font-size: 16px; font-weight: 600; }
        .namehost { border-top: 1px solid rgba(255,255,255,0.12); margin-top: 12px; }
        .namehost .whyline { font-size: 13px; line-height: 1.45; opacity: .8; padding: 0 0 10px; } .namehost .chips { display: flex; flex-wrap: wrap; gap: 8px; padding-bottom: 10px; } .namehost .chips:empty { display: none; }
        .chip { font: inherit; font-size: 14px; cursor: pointer; min-height: 40px; padding: 6px 14px; border-radius: 12px; color: var(--primary-text-color); display: inline-flex; align-items: center; gap: 6px;
          background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.16); } .chip:active { transform: scale(.97); } .chip.on { border-color: rgba(100,181,246,0.95); background: rgba(100,181,246,0.12); }
        .chip.sm { font-size: 13px; } .chipmore { font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; min-height: 40px; padding: 6px 4px; background: none; border: 0; color: rgb(100,181,246); }
        .top { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding-bottom: 4px; } .top[hidden] { display: none; }
        .kk { font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: rgb(100,181,246); }
        .ttl { font-size: 18px; font-weight: 700; line-height: 1.25; } .sub { font-size: 13px; color: var(--secondary-text-color); padding: 2px 0 10px; }
        .close { font: inherit; font-size: 13px; cursor: pointer; min-height: 36px; padding: 4px 14px; border-radius: 12px; color: var(--primary-text-color); background: transparent; border: 1px solid rgba(255,255,255,0.2); }
        .boxes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; } .bx { min-width: 0; border-radius: 14px; padding: 8px 10px; border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.03); }
        .bv { font-size: 18px; font-weight: 500; line-height: 1.25; overflow-wrap: anywhere; } .bl { font-size: 12px; color: var(--secondary-text-color); padding-top: 2px; }
        .what { font-size: 14px; line-height: 1.45; padding-top: 10px; }
        .frame.plain { border: 0; background: transparent; padding: 4px 6px 6px; }
      </style><div class="frame amber"><div class="top" hidden><span class="kk"></span><button class="close" type="button"></button></div><div class="body"></div><div class="namehost" hidden><div class="nlab"></div><div class="hint"></div><div class="chips"></div><div class="whyline" hidden></div><div class="row"><input type="text" maxlength="40" enterkeyhint="done" autocomplete="off"><button class="save" type="button" disabled></button></div></div><div class="actionhost"></div><div class="askwrap" hidden><div class="askhost"></div></div></div>`;
      this._nameHost = this._root.querySelector(".namehost"); this._drafts = draftBox("event-names");
      const inp = this._nameHost.querySelector("input"), sv = this._nameHost.querySelector("button.save");
      const nameIt = async (name) => {
        const cc = this._c.entities, n = String(name || "").trim();
        if (!n || !this._hass || !cc.name || !cc.label) return;
        await this._hass.callService("text", "set_value", { entity_id: cc.name, value: n });
        await this._hass.callService("button", "press", { entity_id: cc.label });
      };
      this._nameIt = nameIt;
      inp.addEventListener("input", () => { this._drafts[this._subj] = inp.value; sv.disabled = !inp.value.trim(); });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); sv.click(); } });
      sv.addEventListener("click", async () => { const v = inp.value; inp.value = ""; this._drafts[this._subj] = ""; sv.disabled = true; await nameIt(v); });
      this._frame = this._root.querySelector(".frame"); this._body = this._root.querySelector(".body"); this._host = this._root.querySelector(".askhost");
      this._askWrap = this._root.querySelector(".askwrap");
      // a tapped name only fills in the field; nothing is saved until Save (while mixing parts, a tap marks the part, as before)
      this._chipsEl = this._nameHost.querySelector(".chips");
      this._chipsEl.addEventListener("click", (ev) => {
        const more = ev.target.closest && ev.target.closest("button.chipmore");
        if (more) { this._all = !this._all; this._chipsKey = null; this._paint(); return; }
        const b = ev.target.closest && ev.target.closest("button.chip");
        if (!b) return;
        if (b.dataset.id) { if (this._hass) this._hass.callService("button", "press", { entity_id: b.dataset.id }); return; }
        inp.value = b.dataset.name; this._drafts[this._subj] = inp.value; sv.disabled = !inp.value.trim();
        this._chipsEl.querySelectorAll("button.chip").forEach((x) => x.classList.toggle("on", x === b));
        this._showWhy();
      });
      inp.addEventListener("input", () => { this._chipsEl.querySelectorAll("button.chip").forEach((x) => x.classList.toggle("on", !x.dataset.id && x.dataset.name === inp.value.trim())); this._showWhy(); });
      this._whyEl = this._nameHost.querySelector(".whyline");
      this._top = this._root.querySelector(".top"); this._closeBtn = this._root.querySelector(".close");
      this._closeBtn.addEventListener("click", () => { if (this._hass) this._hass.callService("select", "select_option", { entity_id: this._c.entities.pick, option: "–" }); });
    }
    // the AI box belongs to this question: it lives inside this card, under the tap answers
    if (config.ask && !this._ask) { this._ask = document.createElement(`${TYPE}-ask-card`); this._ask.setConfig({ ...config.ask, inPanel: true, quiet: true }); this._host.append(this._ask); }
  }
  // One "Why" line for the offered name that is picked (or the first one): the numbers of this event against what that
  // appliance usually does, from the backend (choice_why). Nothing is said when nothing is known: no empty line.
  _showWhy() {
    if (!this._whyEl) return;
    const L = this._L || {}, map = this._whyMap || {}, on = this._chipsEl.querySelector("button.chip.on") || this._chipsEl.querySelector("button.chip");
    const n = on && on.dataset.name, w = n && (map[n] || map[Object.keys(map).find((k) => k.replace(/\s*\(dev\)\s*/gi, " ").trim() === n)]);
    const f = (t, ...a) => { let o = t || ""; a.forEach((v, i) => { o = o.split(`{${i}}`).join(v); }); return o; };
    const num = (v) => (typeof v === "number" && isFinite(v) && v > 0 ? v : null);       // a missing or empty figure is not a figure
    const dur = (sec) => sec < 120 ? f(L.gS, Math.max(1, Math.round(sec))) : sec < 5400 ? f(L.uMin, Math.round(sec / 60)) : f(L.uH, Math.round(sec / 360) / 10);
    const parts = [];
    // each part is made only when its words and all its figures are there: a line is built from parts with content, never from blanks
    if (w && L.wHead) {
      const [ew, uw, es] = [num(w.event_w), num(w.usual_w), num(w.event_s)], us = Array.isArray(w.usual_s) ? [num(w.usual_s[0]), num(w.usual_s[1])] : [null, null];
      if (L.wPower && ew && uw) parts.push(f(L.wPower, ew, n, uw));
      if (L.wLen && es && us[0] && us[1] && es >= us[0] && es <= us[1]) parts.push(f(L.wLen, dur(es), n, dur(us[0]), dur(us[1])));
      if (w.phases_match && (w.phases === 3 ? L.wPh3 : L.wPh1)) parts.push(f(w.phases === 3 ? L.wPh3 : L.wPh1, n));
      if ((w.part_match === "night" || w.part_match === "day") && (w.part_match === "night" ? L.wNight : L.wDay)) parts.push(f(w.part_match === "night" ? L.wNight : L.wDay, n));
    }
    const clean = parts.filter((x) => typeof x === "string" && x.trim());
    this._whyEl.hidden = !clean.length;
    this._whyEl.innerHTML = clean.length ? `<b>${hhEsc(f(L.wHead, n))}</b> ${hhEsc(clean.join("; ") + ".")}` : "";
  }
  getCardSize() { return 6; }
  set hass(hass) { this._hass = hass; this._paint(); }
  _paint() {
    const h = this._hass, c = this._c, L = c.labels;
    if (!h || !c) return;
    const st = h.states[c.entities.pick], x = (st && st.attributes) || {};
    const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (ch) => "&#" + ch.charCodeAt(0) + ";");
    const names = window.__cozifyDevEnergyDevNames || {};
    let html;
    if (x.cycle_id == null) {
      this._chips = "";
      html = `<div class="frame green"><b>✓ ${esc(L.done)}</b></div>`;
    } else {
      const d = new Date(x.start * 1000), now = new Date(), p = (n) => String(n).padStart(2, "0");
      const mid = (t) => new Date(t.getFullYear(), t.getMonth(), t.getDate()).getTime();
      const age = Math.round((mid(now) - mid(d)) / 86400000);
      const day = age === 0 ? L.day[0] : age === 1 ? L.day[1] : shortDate(d, c.lang || "en");
      const mtext = (sec) => lenBox(L, sec);
      const g = x.group;
      const bx = (v, l) => `<div class="bx"><div class="bv">${esc(v)}</div><div class="bl">${esc(l)}</div></div>`;
      const choices = (x.choices || []).map((n, i) => [n, c.entities.choices[i]]).filter(([, id]) => id);
      // the rest of the home's known appliances, behind "Show all" (not while picking the parts of a mix)
      const cands = x.mixing ? [] : (x.candidates || []).filter((n) => !choices.some(([k]) => k === n));
      this._cands = cands;
      // ONE description of the thing, in the words and with the numbers of its row: how big, how long, how many times
      // (the typical length and the typical power, never a range that disagrees with the row), the phase in plain words
      let boxes, what, rhythm = "";
      const ph = phaseWords(L, g ? g.lines : x.lines);
      if (g) {
        const d1 = new Date(g.first * 1000), d2 = new Date(g.last * 1000), sd = (t) => shortDate(t, c.lang || "en");
        boxes = bx(powerText(g.power_typ, c.comma), L.pnPower) + bx(mtext(g.dur_typ || g.dur_max), L.pnLength) + bx(String(g.n), L.pnTimes);
        what = [L[sizeKey(g.power_typ)], ph, mid(d1) === mid(d2) ? sd(d2) : `${sd(d1)} – ${sd(d2)}`].filter(Boolean).join(" · ");
        // how far apart: said in minutes, hours or days as fits; "often" when the gaps vary widely; left out with too few events to tell
        const span2 = (sec) => { const m = Math.round(sec / 60); if (m < 90) return L.uMin.replace("{0}", Math.max(1, m)); const hh = Math.round(sec / 3600);
          if (hh < 48) return hh === 1 ? L.uH1 : L.uH.replace("{0}", hh); const dd = Math.round(sec / 86400); return dd === 1 ? L.uD1 : L.uD.replace("{0}", dd); };
        // a group made from runs says its rhythm in one plain line (how long a block, how long a pulse, how often); the spacing line is for the rest.
        // The number of runs is not said: it is a second count next to the number of times.
        const secs = (sec) => sec < 120 ? L.gS.replace("{0}", Math.max(1, Math.round(sec))) : span2(sec);
        const runLine = !g.runs ? "" : (() => {
          // a steady block IS the usual length: one number per group, the one in the box and in the list row
          if (g.rhythm === "steady") { const blk = g.dur_typ || g.dur_max || g.plateau_s; return blk == null ? "" : g.runs > 1 ? L.gBlocks.replace("{0}", secs(blk)) : L.gBlock1.replace("{0}", secs(blk)); }
          if (g.rhythm === "cycling" && g.period_s != null && g.pulse_s != null) {
            if (g.plateau_s != null && g.plateau_s >= 3 * g.pulse_s) return L.gHeat.replace("{0}", secs(g.plateau_s)).replace("{1}", secs(g.period_s));
            return L.gPulses.replace("{0}", secs(g.pulse_s)).replace("{1}", secs(g.period_s));
          }
          return L.gBursts.replace("{0}", secs(g.pulse_s ?? g.plateau_s ?? g.dur_typ ?? 60));
        })();
        rhythm = runLine ? runLine : g.gap_typ != null && g.n >= 3 ? L[g.gap_max > 5 * g.gap_typ ? "gGapOften" : "gGap"].replace("{0}", span2(g.gap_typ)) : "";
      } else {
        boxes = bx(powerText(x.power_w, c.comma), L.pnPower) + bx(mtext((x.end || x.start) - x.start), L.pnLength) + bx(`${day} ${p(d.getHours())}:${p(d.getMinutes())}`, L.pnStarted);
        what = [L[sizeKey(x.power_w)], ph, x.changing ? L.changing : ""].filter(Boolean).join(" · ");
      }
      const size = (g ? g.power_typ : x.power_w);
      const sub = what.split(" · ").filter((t, i) => i > 0).join(" · ");
      html = `<div class="frame amber"><div class="ttl">${esc(L[sizeKey(size)])}</div><div class="sub">${esc(sub)}</div><div class="boxes">${boxes}</div>` + (rhythm ? `<div class="muted" style="padding-top:6px">${esc(rhythm)}</div>` : "") +
        (x.news || x.watching ? `<div class="muted" style="padding-top:6px"><b>${esc(x.watching ? L.watchCard : x.news.guess ? L.newsGuess.replace("{0}", names[x.news.guess] || x.news.guess) : L.newsMore.replace("{0}", x.news.more))}</b></div>` : "") +
        (!g && x.similar > 1 ? `<div class="muted" style="padding-top:6px">${esc(L.times.replace("{0}", x.similar))}</div>` : "") +
        (x.power_w >= (x.mixed_hint_w || 10000) ? `<div class="muted" style="padding-top:6px">${esc(L.big)}</div>` : "") +
        (x.waiting ? `<div class="muted" style="padding-top:8px">${esc(L.waiting.replace("{0}", x.waiting))}</div>` : "") + `</div>`;
      // the names: suggestions are chips that fill in the field (while mixing parts, a chip marks the part)
      const chips = choices.map(([n, id]) => `<button class="chip" type="button" data-name="${esc(n.replace(/\s*\(dev\)\s*/gi, " ").trim())}"${x.mixing ? ` data-id="${esc(id)}"` : ""}>${x.mixing && (x.together || []).includes(n) ? "✓ " : ""}${esc(tileName(h, n))}</button>`).join("") +
        (this._all ? cands.map((n) => `<button class="chip sm" type="button" data-name="${esc(n)}">${esc(tileName(h, n))}</button>`).join("") : "") +
        (cands.length ? `<button class="chipmore" type="button">${esc(this._all ? L.hideAll : L.showAll.replace("{0}", cands.length))}</button>` : "");
      this._chips = chips;
      this._ids = choices.map(([, id]) => id);
    }
    // This card is only on Teach, where the question is always open: an appliance picked earlier on the Appliances page
    // stays picked there and does not fold it. (The AI box here is about this event, whatever is picked elsewhere.)
    const goId = c.ask && c.ask.entities.go, aiOn = !!(this._ask && goId && h.states[goId] && h.states[goId].state !== "unavailable");
    // html is one frame: its class and its inside go to the frame and body that stay in the page
    const m = /^<div class="([^"]*)"[^>]*>([\s\S]*)<\/div>$/.exec(html) || [];
    const fcls = m[1] + (c.plain ? " plain" : "");
    if (this._frame.className !== fcls) this._frame.className = fcls;
    this._top.hidden = !c.plain || x.cycle_id == null;
    if (this._closeBtn.textContent !== L.pnClose) this._closeBtn.textContent = L.pnClose;
    if (this._root.querySelector(".kk").textContent !== L.pnKick) this._root.querySelector(".kk").textContent = L.pnKick;
    if (this._html !== m[2]) { this._html = m[2]; this._body.innerHTML = m[2]; }
    // the AI box is open, with its one heading, directly under the name form (and the box keeps its node, text and focus: it is only hidden, never rebuilt)
    this._askWrap.hidden = !aiOn;
    if (aiOn) this._ask.hass = h;
    this._actions();
    // the name field of our own: always there while an event is open; its text is kept per question and it is never rebuilt
    const nh = this._nameHost, open = x.cycle_id != null;
    nh.hidden = !open;
    if (open) {
      const subj = x.subject != null ? x.subject : x.cycle_id, inp = nh.querySelector("input"), sv = nh.querySelector("button.save");
      this._subj = subj;
      if (this._shownSubj !== subj) { this._shownSubj = subj; inp.value = this._drafts[subj] || ""; this._chipsKey = null; }
      sv.disabled = !inp.value.trim();
      // one form for one thing: "Name it", the suggestions that fill the field, the field, and one Save that says how many times it covers
      const lab = nh.querySelector(".nlab"), hint = nh.querySelector(".hint"), g1 = x.group && x.group.n >= 2 ? x.group.n : 0;
      const labText = x.mixing ? L.other : L.pnNameIt, hintText = x.mixing ? L.tap : L.pnHint, saveText = g1 ? L.pnSaveAll.replace("{0}", g1) : L.pnSave;
      if (lab.textContent !== labText) lab.textContent = labText;
      if (hint.textContent !== hintText) hint.textContent = hintText;
      if (inp.placeholder !== L.else) inp.placeholder = L.else;
      if (sv.textContent !== saveText) sv.textContent = saveText;
      if (this._chipsKey !== this._chips) {
        this._chipsKey = this._chips; this._chipsEl.innerHTML = this._chips;
        this._chipsEl.querySelectorAll("button.chip").forEach((b2) => b2.classList.toggle("on", !b2.dataset.id && b2.dataset.name === inp.value.trim()));
      }
      this._L = L; this._whyMap = x.choice_why || {};
      this._showWhy();
    }
  }
}

// The prompt of the "Ask or tell" box: a grown-up text area with the send arrow inside it, Enter to send, a thinking
// animation and the answer as a bubble with one confirm tap. It only calls the entities' own actions.
// Whether the answer on screen was given for the subject of this chat: only then does it go into the chat.
// `last` is the subject the person last sent a message about, `x` the state of the box, `pa` the picked event.
function replyBelongs(key, last, x, pa, scoped) {
  const now = pa.subject != null ? pa.subject : pa.cycle_id;        // a picked group is "g<id>": its own conversation
  if (!scoped && x.subject != null && now != null && x.subject !== now) return false;
  if (scoped && x.subject != null && !String(x.subject).startsWith("app:")) return false;       // an answer about an event
  if (last === key) return true;
  return last === undefined && !scoped && x.subject != null && x.subject === now;      // an answer waiting when the page was opened
}
// A period of a fact in plain words, from its two ends (seconds, either may be null): "always", "from ... to now", "time not clear".
function periodWords(f, l) {
  if (f.unclear) return T(l, "p_unclear");
  if (f.from == null && f.to == null) return T(l, "p_always");
  const loc = l === "fi" ? "fi-FI" : l === "sv" ? "sv-SE" : "en-GB";
  const fmt = (t) => (Math.abs(t * 1000 - Date.now()) < 180000 ? T(l, "p_now") : new Date(t * 1000).toLocaleString(loc, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }));
  if (f.from == null) return `${T(l, "p_until")} ${fmt(f.to)}`;
  if (f.to == null) return `${T(l, "p_from")} ${fmt(f.from)}`;
  return `${fmt(f.from)} – ${fmt(f.to)}`;
}
window.__cozifyDevAskInternals = { replyBelongs };

function pre0(typed, pre) { return pre && typed.startsWith(pre) ? typed.slice(pre.length) : typed; }

class CozifyAskCard extends HTMLElement {
  setConfig(config) {
    this._c = config;
    this._sending = false;
    if (!this._root) this._build();
  }
  getCardSize() { return 3; }
  _build() {
    this._root = this.attachShadow({ mode: "open" });
    const emb = !!this._c.embedded;
    this._root.innerHTML = `<style>${FRAME_CSS}
      .emb { border-top: 1px solid rgba(186,104,200,0.45); margin-top: 14px; padding-top: 12px; }
      .box { border-radius: 18px; padding: 6px 6px 6px 14px; min-height: 60px; box-sizing: border-box; display: flex; align-items: flex-end; gap: 8px;
        background: rgba(0,0,0,0.25); border: 1px solid rgba(186,104,200,0.35); transition: border-color .2s; }
      .box:focus-within { border-color: rgba(186,104,200,0.9);  }
      textarea { flex: 1; min-width: 0; resize: none; border: 0; outline: 0; background: transparent; color: var(--primary-text-color);
        font: inherit; font-size: 16px; line-height: 1.4; padding: 8px 0; min-height: 48px;      /* 16 px: a smaller font makes iOS zoom the page when the box is focused */
         max-height: 160px; overflow-y: auto; box-sizing: border-box; }
      textarea::placeholder { color: var(--secondary-text-color); opacity: .8; }
      button.send { flex: none; width: 40px; height: 40px; border-radius: 50%; border: 0; cursor: pointer; color: #fff;
        background: rgb(126,87,194);  display: grid; place-items: center; }
      button.send:disabled { opacity: .35; cursor: default; box-shadow: none; }
      button.send ha-icon { --mdc-icon-size: 22px; }
      .who { padding: 0 2px 10px; } .who .ai { display: flex; align-items: center; gap: 6px; font-weight: 600; color: #ce93d8; font-size: 14px; }
      .who .ai ha-icon { --mdc-icon-size: 18px; } .who .ev { font-size: 15px; padding-top: 3px; } .who .sc { padding-top: 3px; line-height: 1.35; }
      .foot { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 10px 2px 0; } .chips { display: inline-flex; flex-wrap: wrap; gap: 8px; }
      .chip { border: 1px solid rgba(186,104,200,0.5); background: rgba(186,104,200,0.1); color: var(--primary-text-color); border-radius: 12px;
        padding: 6px 12px; font: inherit; font-size: 13px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
      .chip ha-icon { --mdc-icon-size: 16px; color: #ba68c8; }
      .chip:active { transform: scale(.97); }
      .uses { margin-left: auto; font-size: 12px; color: var(--secondary-text-color); display: inline-flex; align-items: center; gap: 4px; }
      .uses ha-icon { --mdc-icon-size: 14px; color: #ba68c8; }
      .bubble { margin-top: 10px; border-radius: 18px; padding: 12px 16px; font-size: 14px; line-height: 1.45; white-space: normal;
        overflow-wrap: break-word; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.14); }
      .bubble.proposal { background: var(--ha-card-background, var(--card-background-color)); border-color: rgba(255,202,40,0.55);  }
      .bubble.failed { border-color: rgba(239,83,80,0.6); }
      .bubble .note { padding-top: 6px; color: var(--secondary-text-color); }
      .dots span { display: inline-block; width: 8px; height: 8px; margin-right: 5px; border-radius: 50%; background: #ba68c8; animation: b 1.2s infinite ease-in-out; }
      .dots span:nth-child(2) { animation-delay: .2s; } .dots span:nth-child(3) { animation-delay: .4s; }
      @keyframes b { 0%, 80%, 100% { opacity: .25; transform: scale(.7); } 40% { opacity: 1; transform: scale(1); } }
      button.do { margin-top: 10px; width: 100%; border-radius: 12px; padding: 12px; font: inherit; font-weight: 600; cursor: pointer; color: var(--primary-text-color);
        background: rgba(255,255,255,0.04); border: 1px solid rgba(102,187,106,0.6);  }
      .out button.no { margin-top: 8px; width: 100%; border-radius: 12px; padding: 10px; font: inherit; cursor: pointer; color: var(--secondary-text-color);
        background: transparent; border: 1px solid rgba(255,255,255,0.12); }
      button.do:active, .out button.no:active, button.send:active { transform: scale(.97); }
      .log { display: flex; flex-direction: column; gap: 8px; padding: 2px 0 10px; }
      .log:empty { display: none; }
      .log .m { max-width: 88%; border-radius: 18px; padding: 9px 14px; font-size: 14px; line-height: 1.45; overflow-wrap: break-word; }
      .log .me { align-self: flex-end; background: rgba(100,181,246,0.16); border: 1px solid rgba(100,181,246,0.45); border-bottom-right-radius: 6px; }
      .log .ai { align-self: flex-start; background: rgba(186,104,200,0.10); border: 1px solid rgba(186,104,200,0.40); border-bottom-left-radius: 6px; }
      .log .ai.proposal { border-color: rgba(255,202,40,0.55); background: var(--ha-card-background, var(--card-background-color)); }
      .log .ai.failed { border-color: rgba(239,83,80,0.6); }
      .log .ai.done { border-color: rgba(102,187,106,0.6); }
      .log .m .note { padding-top: 5px; color: var(--secondary-text-color); font-size: 13px; }
      .chip.fresh { margin-left: auto; }
      .consent { margin-top: 10px; border-radius: 18px; padding: 12px 14px; font-size: 14px; line-height: 1.45; background: rgba(100,181,246,0.10); border: 1px solid rgba(100,181,246,0.45); }
      .consent[hidden] { display: none; } .consent .btns { display: flex; gap: 8px; margin-top: 10px; }
      .consent button { font: inherit; font-size: 14px; min-height: 40px; padding: 8px 18px; border-radius: 12px; cursor: pointer; color: var(--primary-text-color);
        background: rgba(100,181,246,0.16); border: 1px solid rgba(100,181,246,0.6); } .consent button.no { background: transparent; border-color: rgba(255,255,255,0.25); }
    </style>
    <div class="${emb ? "emb" : "frame violet"}"><div class="who"><div class="ai"><ha-icon icon="mdi:creation"></ha-icon><span class="t"></span></div><div class="ev" ${emb ? "hidden" : ""}></div><div class="muted sc"></div></div><div class="log"></div><div class="box"><textarea rows="2"></textarea><button class="send" type="button"><ha-icon icon="mdi:arrow-up"></ha-icon></button></div>
    <div class="foot"><span class="chips"></span><span class="uses"></span></div><div class="consent" hidden></div><div class="out"></div></div>`;
    this._ta = this._root.querySelector("textarea");
    this._btn = this._root.querySelector("button.send");
    this._ta.placeholder = this._c.labels.hint;
    // the draft is kept per subject, so no redraw, reattach or other event can lose what is being typed
    this._ta.setAttribute("data-cozify-field", "");
    this._born = Date.now();
    // where the cursor is and that the user is typing here: kept in the store, so that a page built again puts the user back in the field
    const mark = () => { this._log().sel = [this._ta.selectionStart, this._ta.selectionEnd]; if (this._root.activeElement === this._ta) UI.focus = { subject: this._subject(), at: Date.now() }; };
    this._ta.addEventListener("focus", () => { UI.focus = { subject: this._subject(), at: Date.now() }; mark(); });
    ["keyup", "select", "click"].forEach((ev) => this._ta.addEventListener(ev, mark));
    this._ta.addEventListener("input", () => { this._log().draft = this._ta.value; mark(); this._grow(); this._btn.disabled = !this._ta.value.trim(); });
    this._ta.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); this._send(); }
    });
    this._btn.addEventListener("click", () => this._send());
    this._btn.setAttribute("aria-label", this._c.labels.send);
  }
  _grow() {
    const ta = this._ta;
    ta.style.height = "auto";
    ta.style.height = Math.min(Math.max(ta.scrollHeight, 48), 160) + "px";
    requestAnimationFrame(() => { ta.style.height = "auto"; ta.style.height = Math.min(Math.max(ta.scrollHeight, 48), 160) + "px"; });
  }
  // The chat of this subject (an appliance, or the event on screen): kept for the life of the page, one per subject
  // the appliance this box is about: the one picked in the panel, or (a suggested tile) the name the card was given
  _scope() {
    const h = this._hass, c = this._c;
    return c.scope_name || (c.scope && h && h.states[c.scope.entity] ? h.states[c.scope.entity].state : null);
  }
  _subject() {
    const h = this._hass, c = this._c;
    const scope = this._scope();
    const pick = h && h.states[c.entities.pick];
    return scope ? "app:" + scope : (pick && pick.attributes.group ? "group:" : "event:") + String(pick && pick.attributes.start != null ? pick.attributes.start : "");
  }
  // something that must stay in view: a conversation, a typed text, a question waiting for an answer, the Yes/No about the home
  hasContent() {
    if (!this._root || !this._hass) return false;
    const chat = this._log(), cons = this._root.querySelector(".consent");
    return chat.items.length > 0 || !!(chat.draft && chat.draft.trim()) || !!(cons && !cons.hidden) || !!(this._ta && this._ta.value.trim()) || document.activeElement === this._ta || (this._root.activeElement === this._ta);
  }
  _log() {
    const all = (window.__cozifyDevAskChats = window.__cozifyDevAskChats || {});
    const k = this._subject();
    return (all[k] = all[k] || { items: [], seen: "", dismissed: "", draft: "", n: 0, sending: 0 });
  }
  async _fresh() {
    const chat = this._log(), h = this._hass, c = this._c;
    chat.items = []; chat.seen = ""; chat.dismissed = this._sig || ""; chat.draft = "";
    this._ta.value = ""; this._grow(); this._btn.disabled = true;
    const b = c.entities.fresh && h && h.states[c.entities.fresh];
    if (b && b.state !== "unavailable") { try {
      // the integration keeps a conversation for each subject: an appliance's box says which one is to be cleared
      if (this._scope() && this._prefix) await h.callService("text", "set_value", { entity_id: c.entities.text, value: this._prefix.trim() });
      await h.callService("button", "press", { entity_id: c.entities.fresh });
    } catch (err) { /* the chat on screen is cleared anyway */ } }
    this._paint();
  }
  // `ready`: a ready-made question (a chip); what is typed in the box is left alone then
  async _send(ready) {
    const v = ready || this._ta.value.trim();
    if (!v || !this._hass || this._sending) return;
    const { text, go } = this._c.entities;
    const chat = this._log(), key = this._subject();       // the integration keeps a conversation for each subject
    chat.items.push({ who: "me", text: v });
    // counted in the shared log, not in this element: the page may rebuild the card or show it twice, and the same answer
    // must not be taken for a new one then
    chat.n += 1;
    chat.sending += 1;
    this._sending = true;
    this._paint();
    try {
      window.__cozifyDevAskLast = key;
      await this._hass.callService("text", "set_value", { entity_id: text, value: (this._prefix || "") + v });
      if (!ready) { this._ta.value = ""; chat.draft = ""; this._grow(); this._btn.disabled = true; }
      await this._hass.callService("button", "press", { entity_id: go });
    } catch (err) { /* the answer area shows the state the integration reports */ }
    setTimeout(() => { this._sending = false; chat.sending -= 1; this._paint(); }, 800);
  }
  set hass(hass) { this._hass = hass; if (this._root) this._paint(); }
  _paint() {
    const h = this._hass, c = this._c, L = c.labels;
    if (!h || !this._root) return;
    const pick = h.states[c.entities.pick], x = (pick && pick.attributes.ask) || {};
    const aiName = (pick && pick.attributes.ai_name) || "";
    // which question this box belongs to: the event of the amber card above, named the same way
    const pa = (pick && pick.attributes) || {};
    const scope = this._scope();      // an appliance's box
    if (scope) {
      const nm = displayName(((window.__cozifyDevEnergyDevNames || {})[scope] || scope), T(window[LOC_KEY + "Lang"] || "en", "plug"));
      // the box sits inside the open appliance's own panel, under its name: saying "about this appliance" again is noise
      this._root.querySelector(".who .ev").hidden = true;
      this._root.querySelector(".who .sc").textContent = "";
      this._prefix = L.regarding.replace("{0}", nm) + " ";
    } else if (pa.start != null && !this._c.embedded && !this._c.general) {
      const d = new Date(pa.start * 1000), now = new Date(), p2 = (n) => String(n).padStart(2, "0");
      const mid = (t) => new Date(t.getFullYear(), t.getMonth(), t.getDate()).getTime();
      const age = Math.round((mid(now) - mid(d)) / 86400000);
      const clock = `${p2(d.getHours())}:${p2(d.getMinutes())}`, day = age === 0 ? L.day[0] + " " + clock : age === 1 ? L.day[1] + " " + clock : shortDate(d, L.lang || "en", true);
      const ph = phaseWords(L, pa.lines);
      this._root.querySelector(".who .ev").textContent = `${L.about}: ${day} · ${powerText(pa.power_w, DEC)}${ph ? " · " + ph : ""} · ${Math.max(1, Math.round(((pa.end || pa.start) - pa.start) / 60))} ${L.min}`;
    }
    this._root.querySelector(".who .t").textContent = L.ai;
    if (!scope) { this._prefix = ""; this._root.querySelector(".who .sc").textContent = c.general && L.scopeHome ? L.scopeHome : pa.group ? L.scopeGroup.replace("{0}", pa.group.n) : L.scope; }
    if (c.general || c.inPanel) this._root.querySelector(".who .ev").hidden = true;
    this._root.querySelector(".who .sc").hidden = !!c.quiet;          // inside the question card its own sentence is the description
    // The box keeps what is typed. It changes only when the subject changes (that subject's own draft comes back) or a
    // failed question gives its text back; a state update never touches the text, the focus or the cursor.
    const typed = (h.states[c.entities.text] || {}).state || "";
    const typedShown = pre0(typed, this._prefix);
    const draft = chat0 => chat0.draft || "";
    const subj = this._subject(), mine = this._log();
    if (this._shown !== subj) {
      this._shown = subj;
      if (this._ta.value !== draft(mine)) { this._ta.value = draft(mine); this._grow(); }
    } else if (x.state === "failed" && !this._ta.value && typedShown && typedShown !== "unknown" && !this._sending) {
      this._ta.value = typedShown; mine.draft = typedShown; this._grow();
    }
    if (c.prefill && !this._prefilled && !mine.prefilled && !this._ta.value && !mine.items.length && !mine.draft) {      // only in an empty conversation with nothing typed: never over a draft      // a ready-made sentence to edit: in the field with the cursor in it, nothing is sent
      this._prefilled = mine.prefilled = true; this._ta.value = c.prefill; mine.draft = c.prefill; this._grow();
      try { this._ta.focus(); this._ta.setSelectionRange(c.prefill.length, c.prefill.length); } catch (err) { /* no focus */ }
    }
    this._btn.disabled = !this._ta.value.trim();
    // a page that was built again: back into the field the user was typing in, with the cursor where it was (never when they have tapped elsewhere since)
    const uf = UI.focus;
    if (uf && uf.subject === subj && this._root.activeElement !== this._ta && Date.now() - uf.at < 120000 && Date.now() - this._born < 5000
        && (!document.activeElement || document.activeElement === document.body)) {
      this._ta.focus({ preventScroll: true });
      const sel = mine.sel; if (sel && this._root.activeElement === this._ta) { try { this._ta.setSelectionRange(sel[0], sel[1]); } catch (err) { /* no selection */ } }
    }
    const uses = this._root.querySelector(".uses");
    uses.innerHTML = aiName ? `<ha-icon icon="mdi:creation"></ha-icon>` : "";
    if (aiName) uses.append(aiName);
    uses.title = aiName ? L.uses.replace("{0}", aiName) : "";
    // the one question for someone who had the chat on before: may the home be looked at too? Until it is answered Yes nothing of it is sent
    const cons = this._root.querySelector(".consent"), askHome = !!aiName && pa.ai_on !== false && pa.ai_home === "ask" && !!c.entry_id;
    cons.hidden = !askHome;
    if (askHome && cons.dataset.name !== aiName) {
      cons.dataset.name = aiName;
      cons.innerHTML = `<div class="q"></div><div class="btns"><button class="yes" type="button"></button><button class="no" type="button"></button></div>`;
      cons.querySelector(".q").textContent = L.consentQ.replace("{0}", aiName);
      cons.querySelector(".yes").textContent = L.consentYes; cons.querySelector(".no").textContent = L.consentNo;
      for (const [cls, ans] of [["yes", true], ["no", false]]) {
        cons.querySelector("." + cls).addEventListener("click", async () => {
          try { await this._hass.callWS({ type: `${DOMAIN}/energy_ai_home`, entry_id: this._c.entry_id, answer: ans }); } catch (err) { /* the question stays until it is answered */ }
        });
      }
    }
    const chips = this._root.querySelector(".chips"), asking = pick && pick.attributes.ai_state === "asking";
    // Ready-made questions to begin with: a tap sends the question into the chat, where the answer comes like any other.
    // Not in the general box at the bottom of Teach: they are about one group, so they stay inside a group's panel.
    const want = (this._log().items.length || c.general ? [] : [["suggest", "mdi:help-circle-outline", L.suggest], ...(pick && pick.attributes.guessed === false ? [] : [["explain", "mdi:lightbulb-outline", L.explain]])])
      .filter(([k]) => c.entities[k] && h.states[c.entities[k]] && h.states[c.entities[k]].state !== "unavailable");
    const key = JSON.stringify(want);
    if (chips.dataset.k !== key) {
      chips.dataset.k = key;
      chips.innerHTML = "";
      want.forEach(([k, icon, label]) => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "chip"; b.innerHTML = `<ha-icon icon="${icon}"></ha-icon>`; b.append(label);
        b.addEventListener("click", () => this._send(label));
        chips.append(b);
      });
    }
    const out = this._root.querySelector(".out"), logEl = this._root.querySelector(".log");
    const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (ch) => "&#" + ch.charCodeAt(0) + ";");
    const state = x.state || "idle";
    const chat = this._log();
    const busy = this._sending || chat.sending > 0 || state === "reading" || asking;
    // the conversation the integration kept (it survives a reload and a restart): shown when the page has none of its own
    const mineNow = !busy && state !== "idle" && replyBelongs(this._subject(), window.__cozifyDevAskLast, x, pa, !!scope);
    if (!chat.items.length && !chat.seeded && Array.isArray(x.thread) && x.thread.length && !busy && !mineNow && !scope) {
      x.thread.forEach((t) => { chat.items.push({ who: "me", text: t.q }); chat.items.push({ who: "ai", state: "answer", text: t.a, lines: [], notes: [] }); });
      chat.seeded = true;
    }
    if (chat.items.length) chat.seeded = true;
    // what the assistant says for the state now: a reply bubble that goes into the chat (as text only)
    const line = (i) => (L[i.do === "rename" && i.merge ? "merge" : i.do] || "").replace("{0}", i.a || "").replace("{1}", i.b || "");
    let reply = null;
    if (!busy && state !== "idle" && replyBelongs(this._subject(), window.__cozifyDevAskLast, x, pa, !!scope)) {
      const listed = state === "proposal" && (x.kind === "changes" || ((x.items || []).length > 0));
      let t;
      if (listed && x.kind === "changes") t = "";
      else if (state === "answer") t = x.answer || "";
      else if (state === "proposal") t = x.kind === "fix" ? L[x.action === "rename" && x.merge ? "merge" : x.action] : x.kind === "tell" ? (Number(x.count) === 1 ? L.tell_proposal1 : L.tell_proposal) : x.group ? L.nameAllQ : L.name_proposal;
      else if (state === "done") t = x.saved && L.saved ? teachLine(L, L.lang || "en", x.saved) : L.done;
      else if (state === "undone") t = L.undone;
      else if (state === "failed") t = (L.failed || "").replace("{0}", aiName);
      else t = L[state] || "";
      const hhmm = (ts) => { if (ts == null) return ""; const d = new Date(ts * 1000); return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); };
      t = (t || "").replace("{0}", x.kind === "tell" ? x.count : x.group && x.kind === "name" ? x.group : (x.a || "")).split("{1}").join(x.kind === "tell" ? (x.a || "") : (x.b || "")).replace("{2}", hhmm(x.from)).replace("{3}", hhmm(x.to));
      const notes = [];
      if (state === "proposal" && (x.kind === "name" || x.kind === "changes") && x.answer) notes.push(x.answer);
      if (x.advice) notes.push(x.advice);
      if (x.kind === "tell" && x.general) notes.push(L.tell_general.replace("{0}", x.general));
      const lines = listed ? (x.items || []).map(line) : [];
      if (listed && (x.skipped || []).length) notes.push(`${L.skipped} ${x.skipped.join(" · ")}`);
      (x.noted || []).forEach((n) => notes.push(`${L.noted}: ${n.text}${n.from != null || n.to != null || n.unclear ? " (" + periodWords(n, lang(h)) + ")" : ""}`));
      if (pick.attributes.ai_notice === "failed") notes.push(L.fbFailed);
      else if (pick.attributes.ai_notice === "gone") notes.push(L.fbGone);
      if (state === "waiting" || state === "delegated") reply = null;
      else reply = { who: "ai", state, text: t, lines, notes };
    }
    this._sig = reply ? chat.n + "|" + JSON.stringify(reply) : "";
    if (reply && this._sig !== chat.seen && this._sig !== chat.dismissed) { chat.items.push(reply); chat.seen = this._sig; }
    const msgs = chat.items.map((m) => m.who === "me"
      ? `<div class="m me">${esc(m.text)}</div>`
      : `<div class="m ai ${esc(m.state === "proposal" || m.state === "done" || m.state === "failed" ? m.state : "")}">${esc(m.text)}${m.lines.map((i) => `<div>${esc(i)}</div>`).join("")}${m.notes.map((n) => `<div class="note">${esc(n)}</div>`).join("")}</div>`).join("");
    const keyed = this._subject() + "|" + msgs;
    if (logEl.dataset.html !== keyed) {
      const grew = chat.items.length > (this._painted || 0) && this._painted != null && this._subjectKey === this._subject();
      logEl.innerHTML = msgs;
      logEl.dataset.html = keyed;
      this._painted = chat.items.length; this._subjectKey = this._subject();
      if (grew && logEl.lastElementChild) requestAnimationFrame(() => logEl.lastElementChild && logEl.lastElementChild.scrollIntoView({ behavior: "smooth", block: "nearest" }));
    }
    // the chip that starts a new chat, only when there is something to clear
    const fresh = this._root.querySelector(".chip.fresh");
    if (chat.items.length && !fresh) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "chip fresh"; b.innerHTML = `<ha-icon icon="mdi:message-plus-outline"></ha-icon>`; b.append(L.newChat);
      b.addEventListener("click", () => this._fresh());
      this._root.querySelector(".foot").append(b);
    } else if (!chat.items.length && fresh) fresh.remove();
    // live part: the thinking animation, the one pending action, or the note of a suggestion; never an old proposal
    let html = "";
    if (busy) {
      html = `<div class="bubble"><span class="dots"><span></span><span></span><span></span></span>` +
        (x.checking ? `<div class="note">${esc(L.checking)}…</div>` : "") + `</div>`;
    } else if (state === "idle" && pick && (pick.attributes.ai_note || pick.attributes.ai_explain)) {
      const note = pick.attributes.ai_note, why = pick.attributes.ai_explain;
      html = `<div class="bubble">` + (note ? `<div>${esc(note)}</div>` : "") + (why ? `<div class="note">${esc(why)}</div>` : "") + `</div>`;
    } else if (state !== "idle" && mineNow) {       // a pending proposal or undo is offered only inside the chat it belongs to, never beside another item
      const conf = h.states[c.entities.confirm];
      // no bulk button ("Do it for all 3"): what a tap does is said in the sentence of the answer above it, with Yes and No beside it
      const yesName = state === "proposal" && (x.kind === "tell" || (x.kind === "name" && x.group)) ? (x.kind === "tell" && Number(x.count) === 1 ? L.tell_yes1 : L.tell_yes).split("{1}").join((x.kind === "tell" ? x.a : x.b) || "") : "";
      const tellYes = yesName;
      const tap = tellYes || (state === "proposal" ? L.do : (state === "done" || (state === "answer" && (x.noted || x.announced))) && x.undo ? L.undo : "");
      const noBtn = state === "proposal";
      if (tap && conf && conf.state !== "unavailable") html = `<button class="do" type="button">${esc(tap)}</button>` + (noBtn ? `<button class="no" type="button">${esc(L.tell_no)}</button>` : "");
    }
    if (out.dataset.html !== html) {
      out.innerHTML = html;
      out.dataset.html = html;
      const b = out.querySelector("button.do");
      if (b) b.addEventListener("click", () => h.callService("button", "press", { entity_id: c.entities.confirm }));
      const nb = out.querySelector("button.no");
      if (nb) nb.addEventListener("click", () => this._fresh());      // No: forget the proposal, nothing is saved
    }
  }
}

// --- the household settings card: the three questions answered inside the dashboard --------------------------
// Saved over the admin-only websocket command cozify/energy_settings_save (the same checks as Configure).
const HH_SAVE = `${DOMAIN}/energy_settings_save`;
const hhEsc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
class CozifyHouseholdCard extends HTMLElement {
  setConfig(config) {
    this._config = config;
    const h = config.household || {};
    this._s = { heating: h.heating || null, have: new Set(h.have || []), models: { ...(h.models || {}) }, open: !config.collapsed, msg: "" };
    this._render();
  }
  set hass(hass) { this._hass = hass; }
  getCardSize() { return this._s && this._s.open ? 8 : 1; }
  _l() { return lang(this._hass); }
  _render() {
    if (!this._config) return;
    const l = this._l(), c = this._config, s = this._s, ch = c.choices || {};
    const rgb = "255,202,40";
    const chip = (on, attr, label) => `<div role="button" tabindex="0" ${attr} style="cursor:pointer;padding:9px 14px;border-radius:18px;font-size:14px;` +
      `border:1px solid rgba(${rgb},${on ? 0.9 : 0.25});background:${on ? `rgba(255,255,255,0.04)` : "rgba(255,255,255,0.03)"};` +
      `color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    const heat = (ch.heating || []).map((k) => chip(s.heating === k, `data-heat="${hhEsc(k)}"`, T(l, "heat_" + k))).join("");
    const kinds = (ch.kinds || []).map((k) => chip(s.have.has(k), `data-kind="${hhEsc(k)}"`, T(l, "kind_" + k))).join("");
    const models = (ch.kinds || []).filter((k) => s.have.has(k)).map((k) =>
      `<label style="display:block;margin-top:10px;font-size:13px;opacity:.8">${hhEsc(T(l, "kind_" + k))}: ${hhEsc(T(l, "hh_model"))}` +
      `<input data-model="${hhEsc(k)}" maxlength="80" value="${hhEsc(s.models[k] || "")}" style="display:block;box-sizing:border-box;width:100%;margin-top:4px;` +
      `padding:10px 12px;border-radius:12px;border:1px solid rgba(${rgb},0.3);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font-size:16px"></label>`).join("");
    const head = `<div data-toggle role="button" tabindex="0" style="display:flex;align-items:center;gap:12px;cursor:${c.collapsed ? "pointer" : "default"}">` +
      `<ha-icon icon="mdi:home-heart" style="color:rgb(${rgb});"></ha-icon>` +
      `<div style="flex:1"><div style="font-size:17px;font-weight:500">${hhEsc(T(l, "hh_title"))}</div>` +
      `<div style="font-size:13px;opacity:.7">${hhEsc(T(l, "hh_sub"))}</div></div>` +
      (c.collapsed ? `<ha-icon icon="mdi:chevron-${s.open ? "up" : "down"}"></ha-icon>` : "") + `</div>`;
    const body = s.open ? `<div style="margin-top:16px"><div style="font-size:14px;font-weight:500;margin-bottom:8px">${hhEsc(T(l, "hh_heating"))}</div>` +
      `<div style="display:flex;flex-wrap:wrap;gap:8px">${heat}</div>` +
      `<div style="font-size:14px;font-weight:500;margin:16px 0 8px">${hhEsc(T(l, "hh_have"))}</div>` +
      `<div style="display:flex;flex-wrap:wrap;gap:8px">${kinds}</div>${models}` +
      `<div style="display:flex;align-items:center;gap:12px;margin-top:18px"><div data-save role="button" tabindex="0" style="cursor:pointer;padding:11px 26px;border-radius:12px;font-weight:500;` +
      `background:rgba(255,255,255,0.04);border:1px solid rgba(${rgb},0.9);color:var(--primary-text-color)">${hhEsc(T(l, "hh_save"))}</div>` +
      `<div style="font-size:13px;opacity:.85">${hhEsc(s.msg)}</div></div></div>` : "";
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);` +
      `background:var(--ha-card-background, var(--card-background-color));">${head}${body}</ha-card>`;
    this._wire();
  }
  _wire() {
    const s = this._s, q = (sel) => this.querySelectorAll(sel);
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    q("[data-toggle]").forEach((el) => act(el, () => { if (this._config.collapsed) { s.open = !s.open; this._render(); } }));
    q("[data-heat]").forEach((el) => act(el, () => { const k = el.getAttribute("data-heat"); s.heating = s.heating === k ? null : k; this._render(); }));
    q("[data-kind]").forEach((el) => act(el, () => { const k = el.getAttribute("data-kind"); if (s.have.has(k)) s.have.delete(k); else s.have.add(k); this._render(); }));
    q("[data-model]").forEach((el) => el.addEventListener("input", () => { s.models[el.getAttribute("data-model")] = el.value; }));
    q("[data-save]").forEach((el) => act(el, () => this._save()));
  }
  async _save() {
    const s = this._s, l = this._l();
    const models = {};
    for (const k of s.have) if ((s.models[k] || "").trim()) models[k] = s.models[k].trim();
    s.msg = "…"; this._render();
    try {
      await this._hass.callWS({ type: HH_SAVE, entry_id: this._config.entry_id, section: "household",
        values: { heating: s.heating, have: [...s.have], models } });
      s.msg = T(l, "hh_saved"); if (window.__cozifyDevEnergyRegen) window.__cozifyDevEnergyRegen();
    } catch (err) { s.msg = err?.code === "unauthorized" ? T(l, "hh_error") : T(l, "hh_failed"); }
    this._render();
  }
}
if (!customElements.get(`${TYPE}-household-card`)) customElements.define(`${TYPE}-household-card`, CozifyHouseholdCard);

// The AI Assistant on the Settings tab: on or off, which AI Task (a service of Home Assistant), and its two options.
// Saved by the same admin-only command as the household answers.
class CozifyAiCard extends HTMLElement {
  setConfig(config) {
    this._config = config;
    const a = config.ai || {};
    this._s = { on: !!a.entity, entity: a.entity || "", decide: !!a.decide, ask: !!a.ask, home: a.home || "off", chat: a.chat || "", quick: a.quick || "", msg: "" };
    this._render();
  }
  set hass(hass) {
    this._hass = hass;
    const key = this._services().map((x) => x.id + "|" + x.model).join();
    if (key !== this._svcKey) { this._svcKey = key; this._render(); }       // the list is drawn again once the services are known
  }
  getCardSize() { return 6; }
  _l() { return lang(this._hass); }
  _services() {
    const st = (this._hass && this._hass.states) || {};
    const reg = (this._hass && this._hass.entities) || {}, devs = (this._hass && this._hass.devices) || {};
    // the model of an AI Task is on its device in the registry (model or model_id); empty when the integration does not say
    const modelOf = (id) => { const d = reg[id] && devs[reg[id].device_id]; return (d && (d.model || d.model_id)) || ""; };
    const all = Object.keys(st).filter((id) => id.startsWith("ai_task.")).sort()
      .map((id) => ({ id, name: (st[id].attributes && st[id].attributes.friendly_name) || id, model: modelOf(id) }));
    // two services with the same name could not be told apart: those get their model, else a number, after the name
    // (never the entity id)
    const seen = {};
    return all.map((x) => { if (all.filter((y) => y.name === x.name).length < 2) return x; seen[x.name] = (seen[x.name] || 0) + 1; return { ...x, name: `${x.name} (${all.filter((y) => y.name === x.name && y.model === x.model).length < 2 && x.model ? x.model : seen[x.name]})` }; });
  }
  // "small" or "large" by the patterns of the data file (energy/ai_models.json), or "" when the model is not known
  _family(x) {
    const m = (this._config.ai && this._config.ai.models) || {}, text = ((x.model || "") + " " + (x.model ? "" : x.name)).toLowerCase();
    if (!text.trim()) return "";
    for (const k of ["small", "large"]) for (const pat of m[k] || []) { try { if (new RegExp(pat).test(text)) return k; } catch (e) { /* a bad pattern is skipped */ } }
    return "";
  }
  _render() {
    if (!this._config) return;
    const l = this._l(), s = this._s, rgb = "179,157,219";
    const chip = (on, attr, label, wide) => `<div role="button" tabindex="0" ${attr} style="cursor:pointer;padding:9px 14px;border-radius:18px;font-size:14px;` +
      `${wide ? "display:block;" : ""}border:1px solid rgba(${rgb},${on ? 0.9 : 0.25});background:${on ? `rgba(255,255,255,0.04)` : "rgba(255,255,255,0.03)"};` +
      `color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    const sw = (on, attr, label) => `<div role="switch" aria-checked="${on}" tabindex="0" ${attr} style="cursor:pointer;display:flex;align-items:center;gap:12px;margin-top:10px">` +
      `<div style="flex:0 0 auto;width:42px;height:24px;border-radius:12px;position:relative;border:1px solid rgba(${rgb},${on ? 0.9 : 0.3});` +
      `background:${on ? `rgba(255,255,255,0.04)` : "rgba(255,255,255,0.05)"};">` +
      `<div style="position:absolute;top:2px;${on ? "right:2px" : "left:2px"};width:18px;height:18px;border-radius:50%;background:${on ? `rgb(${rgb})` : "var(--secondary-text-color)"}"></div></div>` +
      `<div style="flex:1;font-size:14px">${hhEsc(label)}</div></div>`;
    const list = this._services();
    // one AI Task for each kind of job, only when there is more than one to choose from; a suggestion is a hint, never a switch
    const label = (x) => (x.model && x.name.includes(`(${x.model})`) ? x.name : `${x.name} · ${x.model ? x.model : T(l, "ai_model_unknown")}`);
    const picker = (key, title, desc, want) => {
      const main = list.find((x) => x.id === s.entity);
      const chips = [chip(!s[key], `data-job="${key}" data-id=""`, T(l, "ai_same") + (main ? ` (${main.name})` : ""), true)].concat(list.filter((x) => x.id !== s.entity).map((x) => {
        const hint = this._family(x) === want && x.id !== s.entity;
        const why = hint ? (want === "large" ? `${T(l, "ai_why_chat")} ${T(l, "ai_cost")}.` : T(l, "ai_why_quick")) : "";
        return chip(s[key] === x.id, `data-job="${key}" data-id="${hhEsc(x.id)}"`, label(x) + (hint ? ` · ${T(l, "ai_suggested")}` : ""), true) +
          (why ? `<div style="font-size:12px;opacity:.75;margin:-2px 0 2px 14px">${hhEsc(why)}</div>` : "");
      }));
      return `<div style="margin-top:14px"><div style="font-size:14px;font-weight:500">${hhEsc(title)}</div><div style="font-size:12px;opacity:.7;margin:2px 0 8px">${hhEsc(desc)}</div>` +
        `<div style="display:flex;flex-direction:column;gap:6px">${chips.join("")}</div></div>`;
    };
    const advanced = (inner) => `<div style="margin-top:14px"><div data-adv role="button" tabindex="0" aria-expanded="${!!s.adv}" style="cursor:pointer;display:flex;align-items:center;gap:8px;min-height:40px;padding:6px 12px;border-radius:12px;` +
      `border:1px solid rgba(255,255,255,0.12);background:rgba(255,255,255,0.04)"><span style="flex:1;font-size:14px;font-weight:500">${hhEsc(T(l, "ai_advanced"))}</span>` +
      `<ha-icon icon="mdi:chevron-${s.adv ? "up" : "down"}" style="--mdc-icon-size:20px;opacity:.7"></ha-icon></div>${s.adv ? inner : ""}</div>`;
    const jobs = list.length > 1 ? advanced(picker("chat", T(l, "ai_chat"), T(l, "ai_chat_d"), "large") + picker("quick", T(l, "ai_quick"), T(l, "ai_quick_d"), "small"))
      : (list.length === 1 ? `<div style="font-size:12px;opacity:.75;margin-top:12px">${hhEsc(T(l, "ai_more"))} ` +
        `<a href="/config/integrations" style="color:rgb(${rgb})">${hhEsc(T(l, "ai_more_link"))}</a></div>` : "");
    // the answer to looking at the home too: a small line, not a switch; a new user has said Yes by switching the chat on
    const cur = s.homeAns === undefined ? s.home : (s.homeAns ? "yes" : "no");
    const homeLine = s.ask && (this._config.ai.ask || s.homeAns !== undefined) && cur !== "off"
      ? `<div style="font-size:12px;opacity:.85;margin:4px 0 0 54px">${hhEsc(T(l, "ai_home"))}: ${hhEsc(T(l, cur === "yes" ? "consent_yes" : cur === "no" ? "consent_no" : "ai_home_unanswered"))} · ` +
        `<span data-homechange role="button" tabindex="0" style="cursor:pointer;text-decoration:underline;color:rgb(${rgb})">${hhEsc(T(l, "ai_home_change"))}</span></div>` : "";
    const body = s.on ? `<div style="margin-top:14px"><div style="font-size:14px;font-weight:500;margin-bottom:8px">${hhEsc(T(l, "ai_service"))}</div>` +
      `<div style="display:flex;flex-wrap:wrap;gap:8px">${list.map((x) => chip(s.entity === x.id, `data-svc="${hhEsc(x.id)}"`, label(x))).join("") || `<div style="font-size:13px;opacity:.8">${hhEsc(T(l, "ai_none"))}</div>`}</div>` +
      sw(s.decide, "data-decide", T(l, "ai_decide")) + sw(s.ask, "data-ask", T(l, "ai_ask")) +
      (s.ask ? homeLine : "") + jobs + `</div>` : "";
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);` +
      `background:rgba(255,255,255,0.04);">` +
      `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:creation-outline" style="color:rgb(${rgb});"></ha-icon>` +
      `<div style="flex:1"><div style="font-size:17px;font-weight:500">${hhEsc(T(l, "ai_title"))}</div>` +
      `<div style="font-size:13px;opacity:.7">${hhEsc(T(l, "ai_sub"))}</div></div></div>` +
      sw(s.on, "data-on", `${T(l, "ai_switch")}: ${T(l, s.on ? "set_on" : "set_off")}`) + body +
      `<div data-sent role="button" tabindex="0" aria-expanded="${!!s.sent}" style="cursor:pointer;font-size:13px;margin-top:12px;min-height:24px;color:rgb(${rgb});text-decoration:underline">${hhEsc(T(l, "ai_sent"))}</div>` +
      (s.sent ? `<div style="font-size:12px;opacity:.75;margin-top:4px;line-height:1.45">${hhEsc(T(l, "ai_privacy"))}</div><div style="font-size:12px;opacity:.75;margin-top:6px;line-height:1.45">${hhEsc(T(l, "ai_home_d"))}</div>` : "") +
      (s.msg ? `<div style="font-size:13px;opacity:.85;margin-top:10px">${hhEsc(s.msg)}</div>` : "") + `</ha-card>`;
    this._wire();
  }
  _wire() {
    const s = this._s, q = (sel) => this.querySelectorAll(sel);
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    // every switch and choice is saved at once (no Save button)
    q("[data-on]").forEach((el) => act(el, () => {
      s.on = !s.on;
      if (s.on && !s.entity) { const one = this._services(); if (one.length === 1) s.entity = one[0].id; }
      s.msg = ""; this._render(); this._later();
    }));
    q("[data-svc]").forEach((el) => act(el, () => { s.entity = el.getAttribute("data-svc"); if (s.chat === s.entity) s.chat = ""; if (s.quick === s.entity) s.quick = ""; s.msg = ""; this._render(); this._later(); }));
    q("[data-decide]").forEach((el) => act(el, () => { s.decide = !s.decide; this._render(); this._later(); }));
    q("[data-ask]").forEach((el) => act(el, () => { s.ask = !s.ask; s.homeAns = undefined; this._render(); this._later(); }));
    q("[data-homechange]").forEach((el) => act(el, () => { s.homeAns = !(s.homeAns === undefined ? s.home === "yes" : s.homeAns); this._render(); this._later(); }));
    q("[data-adv]").forEach((el) => act(el, () => { s.adv = !s.adv; this._render(); }));
    q("[data-sent]").forEach((el) => act(el, () => { s.sent = !s.sent; this._render(); }));
    q("[data-job]").forEach((el) => act(el, () => { s[el.getAttribute("data-job")] = el.getAttribute("data-id"); s.msg = ""; this._render(); this._later(); }));
  }
  // Saved a moment after the last change: several quick taps are one save (a save reloads the integration for a moment)
  _later() { clearTimeout(this._t); this._t = setTimeout(() => this._save(), 800); }
  async _save() {
    const s = this._s, l = this._l();
    if (s.on && !s.entity) { s.msg = T(l, "ai_pick"); this._render(); return; }
    s.msg = "…"; this._render();
    try {
      await this._hass.callWS({ type: HH_SAVE, entry_id: this._config.entry_id, section: "ai",
        values: { entity: s.on ? s.entity : "", decide: s.on && s.decide, ask: s.on && s.ask, ...(s.on && s.ask && s.homeAns !== undefined ? { home: s.homeAns } : {}),
          chat: s.on && s.chat !== s.entity ? s.chat : "", quick: s.on && s.quick !== s.entity ? s.quick : "" } });
      if (!s.on) { s.decide = false; s.ask = false; s.home = "off"; s.chat = ""; s.quick = ""; }
      s.msg = T(l, "ai_saved"); if (window.__cozifyDevEnergyRegen) window.__cozifyDevEnergyRegen();
    } catch (err) { s.msg = err?.code === "unauthorized" ? T(l, "ai_error") : T(l, "ai_failed"); }
    this._render();
  }
}
if (!customElements.get(`${TYPE}-ai-card`)) customElements.define(`${TYPE}-ai-card`, CozifyAiCard);

// --- Ask the AI, right under the question on Teach -------------------------------------------------------------------
// On: our own chat box (the same card as in the event, never a default HA field). Off: one row with a switch. No AI Task at
// all: one plain line. Saved by the same admin-only command as the AI card on Settings, in one tap.
class CozifyAiHelpCard extends HTMLElement {
  setConfig(config) {
    this._c = config;
    if (this._built) return;
    this._built = true; this._s = { busy: false, err: false }; this._mode = "home";
    this._on = document.createElement("div"); this._off = document.createElement("div"); this.append(this._on, this._off);
  }
  getCardSize() { return 3; }
  // "question": it belongs to the question above it ("Or ask the AI about this"); "home": it stands alone ("Ask the AI")
  set mode(m) {
    if (m === this._mode) return;
    this._mode = m; this._key = null;
    if (this._ask) { this._ask.remove(); this._help.remove(); this._ask = this._help = null; }      // built again for the other place
    this._paint();
  }
  set hass(hass) { this._hass = hass; this._paint(); }
  _tasks() {
    const st = (this._hass && this._hass.states) || {};
    return Object.keys(st).filter((id) => id.startsWith("ai_task.")).sort().map((id) => ({ id, name: (st[id].attributes && st[id].attributes.friendly_name) || id }));
  }
  _paint() {
    const h = this._hass, c = this._c, W = c.words || {}, go = h && h.states[c.entities.go];
    if (!h || !c) return;
    const q = this._mode === "question", inside = q, title = q ? W.ah_title_q : W.ah_title;
    const on = !!go && go.state !== "unavailable";
    this._on.hidden = !on; this._off.hidden = on;
    if (on) {
      const labels = { ...c.labels, ai: title, scopeHome: W.ah_scope_home };
      if (!this._ask) {
        this._ask = document.createElement(`${TYPE}-ask-card`);
        this._ask.setConfig({ type: `custom:${TYPE}-ask-card`, entry_id: c.entry_id, entities: c.entities, labels, embedded: q, quiet: q, general: !q });
        this._on.append(this._ask);
        this._help = document.createElement("div");
        this._help.style.cssText = "font-size:12px;opacity:.7;margin:6px 4px 0;line-height:1.4";
        this._help.textContent = (q ? W.ah_help : W.ah_help_home || W.ah_help) || "";
        this._on.append(this._help);
      }
      this._ask.hass = h;
      return;
    }
    const tasks = this._tasks(), s = this._s, rgb = "179,157,219";
    const key = JSON.stringify([tasks.map((t) => t.id), s.busy, s.err, this._mode]);
    if (key === this._key) return;
    this._key = key;
    const sw = (attr, label) => `<div role="switch" aria-checked="false" tabindex="0" ${attr} style="cursor:pointer;display:flex;align-items:center;gap:12px;min-height:44px">` +
      `<div style="flex:0 0 auto;width:42px;height:24px;border-radius:12px;position:relative;border:1px solid rgba(${rgb},0.3);background:rgba(255,255,255,0.05)">` +
      `<div style="position:absolute;top:2px;left:2px;width:18px;height:18px;border-radius:50%;background:var(--secondary-text-color)"></div></div>` +
      `<div style="flex:1;font-size:15px;font-weight:500">${hhEsc(label)}</div></div>`;
    const chip = (attr, label) => `<div role="button" tabindex="0" ${attr} style="cursor:pointer;padding:9px 14px;border-radius:12px;font-size:14px;min-height:22px;border:1px solid rgba(${rgb},0.5);background:rgba(255,255,255,0.04);color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    let body;
    if (!tasks.length) body = `<div style="font-size:13px;opacity:.8;margin-top:8px;line-height:1.45">${hhEsc(W.ah_none)}</div>`;
    else if (tasks.length === 1) body = sw(`data-turn="${hhEsc(tasks[0].id)}"`, s.busy ? W.ah_busy : W.ah_off);
    else body = `<div style="font-size:15px;font-weight:500;margin-top:6px">${hhEsc(W.ah_off)}</div><div style="font-size:13px;opacity:.75;margin:4px 0 8px">${hhEsc(W.ah_pick)}</div>` +
      `<div style="display:flex;gap:8px;flex-wrap:wrap">${tasks.map((t) => chip(`data-turn="${hhEsc(t.id)}"`, t.name)).join("")}</div>`;
    const head = `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:creation-outline" style="color:rgb(${rgb});flex:none"></ha-icon><div style="flex:1;min-width:0"><div style="font-size:${inside ? 15 : 17}px;font-weight:500">${hhEsc(title)}</div>` +
      `<div style="font-size:12px;opacity:.7;margin-top:2px;line-height:1.4">${hhEsc(W.ah_off_d)}</div></div></div>` + body +
      (s.err ? `<div style="font-size:13px;margin-top:8px;color:#ef9a9a">${hhEsc(W.ah_err)}</div>` : "");
    this._off.innerHTML = inside
      ? `<div style="border-top:1px solid rgba(186,104,200,0.45);margin-top:14px;padding-top:12px">${head}</div>`
      : `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">${head}</ha-card>`;
    this._off.querySelectorAll("[data-turn]").forEach((el) => {
      const fn = () => this._turnOn(el.getAttribute("data-turn"));
      el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } });
    });
  }
  async _turnOn(entity) {
    const s = this._s, a = this._c.ai || {};
    if (s.busy) return;
    s.busy = true; s.err = false; this._paint();
    try {
      await this._hass.callWS({ type: HH_SAVE, entry_id: this._c.entry_id, section: "ai",
        values: { entity, decide: true, ask: true, chat: a.chat && a.chat !== entity ? a.chat : "", quick: a.quick && a.quick !== entity ? a.quick : "" } });
      // the integration reloads for a moment; the box appears by itself when its entities are back
      if (window.__cozifyDevEnergyRegen) window.__cozifyDevEnergyRegen();
    } catch (err) { s.err = true; }
    s.busy = false; this._paint();
  }
}
if (!customElements.get(`${TYPE}-ai-help-card`)) customElements.define(`${TYPE}-ai-help-card`, CozifyAiHelpCard);

// What the home knows: the facts the owner told the chat, kept at once and used in every later chat. Visible, editable and
// deletable here (read and changed over the admin-only websocket command cozify/energy_memory).
const MEM_WS = `${DOMAIN}/energy_memory`;
class CozifyMemoryCard extends HTMLElement {
  setConfig(config) { this._config = config; this._s = this._s || { facts: null, editing: null, msg: "" }; this._render(); }
  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._load();
  }
  getCardSize() { return 3; }
  _l() { return lang(this._hass); }
  async _call(extra) {
    try {
      const r = await this._hass.callWS({ type: MEM_WS, entry_id: this._config.entry_id, ...extra });
      this._s.facts = r.facts || []; this._s.msg = "";
    } catch (err) { this._s.msg = T(this._l(), extra && extra.action && extra.action !== "list" ? "mem_failed" : "mem_load_failed"); if (!this._s.facts) this._s.facts = []; }
    this._s.editing = null; this._render();
  }
  _load() { return this._call({ action: "list" }); }
  _period(f) { return periodWords(f, this._l()); }
  _render() {
    if (!this._config) return;
    const l = this._l(), s = this._s, rgb = "255,202,40";
    const btn = (attr, label, strong) => `<div role="button" tabindex="0" ${attr} style="cursor:pointer;padding:8px 14px;border-radius:12px;font-size:13px;min-height:20px;` +
      `border:1px solid rgba(${rgb},${strong ? 0.9 : 0.3});background:${strong ? `rgba(255,255,255,0.04)` : "rgba(255,255,255,0.03)"};color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    const row = (f) => s.editing === f.id
      ? `<div style="padding:10px 0;border-top:1px solid rgba(255,255,255,0.08)"><textarea data-text rows="2" maxlength="240" style="display:block;box-sizing:border-box;width:100%;padding:10px 12px;border-radius:12px;` +
        `border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px;resize:vertical">${hhEsc(f.text)}</textarea>` +
        `<div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap">${btn(`data-save="${f.id}"`, T(l, "mem_save"), true)}${btn("data-cancel", T(l, "mem_cancel"))}<span style="flex:1"></span>${btn(`data-del="${f.id}"`, T(l, "mem_delete"))}</div></div>`
      : `<div data-edit="${f.id}" role="button" tabindex="0" style="cursor:pointer;padding:10px 0;border-top:1px solid rgba(255,255,255,0.08);min-height:44px;box-sizing:border-box"><div style="font-size:14px;line-height:1.4">${hhEsc(f.text)}</div>` +
        `<div style="font-size:12px;opacity:.65;margin-top:2px">${hhEsc(this._period(f))}</div></div>`;
    const facts = s.facts;
    const body = facts === null ? "" : facts.length ? facts.map(row).join("") : `<div style="font-size:13px;opacity:.75;padding-top:12px">${hhEsc(T(l, "mem_empty"))}</div>`;
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:brain" style="color:rgb(${rgb});"></ha-icon>` +
      `<div style="flex:1"><div style="font-size:17px;font-weight:500">${hhEsc(T(l, "mem_title"))}</div><div style="font-size:13px;opacity:.7">${hhEsc(T(l, "mem_sub"))}</div></div></div>` +
      `<div style="margin-top:8px">${body}</div>` + (s.msg ? `<div style="font-size:13px;margin-top:8px">${hhEsc(s.msg)}</div>` : "") + `</ha-card>`;
    const q = (sel) => this.querySelectorAll(sel);
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    q("[data-edit]").forEach((el) => act(el, () => { s.editing = el.getAttribute("data-edit"); this._render(); }));
    q("[data-cancel]").forEach((el) => act(el, () => { s.editing = null; this._render(); }));
    q("[data-del]").forEach((el) => act(el, () => this._call({ action: "delete", fact_id: el.getAttribute("data-del") })));
    q("[data-save]").forEach((el) => act(el, () => { const t = this.querySelector("[data-text]"); if (t && t.value.trim()) this._call({ action: "edit", fact_id: el.getAttribute("data-save"), text: t.value.trim() }); }));
  }
}
if (!customElements.get(`${TYPE}-memory-card`)) customElements.define(`${TYPE}-memory-card`, CozifyMemoryCard);

// --- Tell: say what an appliance is, also when nothing needs a name ---------------------------------------------
// One button at the top of Teach. "It is on now" lists the loads that are on and were not recognised, "I just used it" and "Earlier"
// the events around that time. Nothing technical is asked; a new appliance is saved without reloading the entry.
const TELL_WS = `${DOMAIN}/energy_tell`;
// The names to pick from in "Tell about an appliance": the household's own appliances the learning does not recognise
// yet first (st.own), then the rest; what a device measures by itself (st.metered: a plug, a battery) is left out of the
// short list and comes last when something is typed. A typed text matches all the names, whatever the short list shows.
const TELL_SHOW = 8;
// Which box of a card is being typed in, and where the caret is. The cards live inside shadow roots, where
// document.activeElement is only the outermost element, so the card's own root is asked.
function focusedField(card) {
  const root = card.getRootNode(), el = root && root.activeElement;
  const key = el && card.contains(el) && el.getAttribute("data-f");
  return key ? { key, start: el.selectionStart, end: el.selectionEnd } : null;
}
function refocusField(card, was) {
  const el = was && card.querySelector(`[data-f="${was.key}"]`);
  if (!el) return;
  el.focus();
  try { el.setSelectionRange(was.start, was.end); } catch (e) { /* a date field has no caret */ }
}
function tellNames(st, typed, expanded) {
  const lc = (n) => String(n).toLowerCase();
  const plain = (n) => lc(n).normalize("NFD").replace(/[\u0300-\u036f]/g, "");       // "cafe" finds "Café"
  const own = new Set((st.own || []).map(lc)), metered = new Set((st.metered || []).map(lc));
  const rank = (n) => (metered.has(lc(n)) ? 2 : own.has(lc(n)) ? 0 : 1);
  const sorted = (st.names || []).filter((n) => n !== typed).map((n, i) => [n, rank(n), i])
    .sort((a, b) => a[1] - b[1] || a[2] - b[2]).map((x) => x[0]);
  const q = lc(typed || "").trim();
  const pool = q ? sorted.filter((n) => plain(n).includes(plain(q))) : sorted.filter((n) => !metered.has(lc(n)));
  return { shown: expanded ? pool : pool.slice(0, TELL_SHOW), total: pool.length, more: pool.length > TELL_SHOW };
}

class CozifyTellCard extends HTMLElement {
  setConfig(config) {
    this._config = config; const d = draftBox("tell-" + (config.entry_id || ""));
    this._s = this._s || { open: !!d.open, st: null, when: d.when || "now", name: d.name || "", brand: d.brand || "", model: d.model || "", text: d.text || "", time: d.time || "", load: null, events: [], msg: "", busy: false, cands: null };
    this._d = d; this._render();
  }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first) this._load(); }
  getCardSize() { return 2; }
  _l() { return lang(this._hass); }
  async _call(extra) {
    return this._hass.callWS({ type: TELL_WS, entry_id: this._config.entry_id, ...extra });
  }
  async _load() {
    try { this._s.st = await this._call({ op: "state" }); } catch (err) { this._s.st = this._s.st || { loads: [], names: [], statements: [] }; }
    this._render();
  }
  _say(res) {
    const l = this._l(), s = this._s, n = (res.statements || []).length;
    const m = { pending: () => T(l, "tell_r_pending", s.name), unseen: () => T(l, "tell_r_unseen"), added: () => T(l, "tell_r_added", s.name), labelled: () => T(l, res.events === 1 ? "tell_r_labelled1" : "tell_r_labelled", res.events, s.name) + (res.changing ? " " + T(l, "tell_r_changes") : ""),
      unclear: () => T(l, "tell_r_unclear"), gone: () => T(l, "tell_r_gone"), undone: () => T(l, "tell_r_undone") }[res.status];
    return m ? m() : (n ? "" : "");
  }
  async _submit(extra) {
    const l = this._l(), s = this._s;
    if (!s.name.trim()) { s.msg = T(l, "tell_need_name"); this._render(); return; }
    s.busy = true; this._render();
    try {
      const res = await this._call({ op: "submit", name: s.name.trim(), brand: s.brand.trim(), model: s.model.trim(), text: s.text.trim(), when: s.when, ...extra });
      if (res.status === "candidates") { s.cands = res.events || []; s.msg = ""; s.events = []; }
      else { s.st = { loads: res.loads || [], names: res.names || [], statements: res.statements || [], now: res.now }; s.msg = this._say(res); s.cands = null; if (res.status !== "gone") { s.open = false; s.name = s.brand = s.model = s.text = s.time = ""; s.load = null; s.events = []; if (this._d) { this._d.name = this._d.brand = this._d.model = this._d.text = this._d.time = ""; this._d.open = false; } } }
    } catch (err) { s.msg = T(l, "tell_fail"); }
    s.busy = false; this._render();
  }
  async _undo(sid) {
    try { const res = await this._call({ op: "undo", statement: sid }); this._s.st = { loads: res.loads || [], names: res.names || [], statements: res.statements || [], now: res.now }; this._s.msg = this._say(res); } catch (err) { this._s.msg = T(this._l(), "tell_fail"); }
    this._render();
  }
  _render() {
    if (!this._config) return;
    const l = this._l(), s = this._s, rgb = "255,202,40", st = s.st || { loads: [], names: [], statements: [] };
    const clock = (t) => { const d = new Date(t * 1000); return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); };
    const kw = (w) => powerText(w, this._config.dec || ".");
    const chip = (attr, label, on, wide) => `<div role="button" tabindex="0" ${attr} aria-pressed="${on ? "true" : "false"}" style="cursor:pointer;padding:9px 14px;border-radius:12px;font-size:14px;min-height:22px;${wide ? "width:100%;box-sizing:border-box;" : ""}` +
      `border:1px solid rgba(${rgb},${on ? 0.95 : 0.3});background:${on ? `rgba(255,255,255,0.04)` : "rgba(255,255,255,0.03)"};${on ? `` : ""}color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    const field = (key, label, ph, area) => `<label style="display:block;margin-top:12px"><span style="display:block;font-size:12px;opacity:.7;margin-bottom:4px">${hhEsc(label)}</span>` +
      `<${area ? "textarea rows=\"2\"" : "input"} data-f="${key}" ${area ? "" : `value="${hhEsc(s[key])}"`} maxlength="${area ? 300 : 60}" placeholder="${hhEsc(ph || "")}" style="display:block;box-sizing:border-box;width:100%;padding:10px 12px;border-radius:12px;` +
      `border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px;resize:vertical">${area ? hhEsc(s[key]) : ""}</${area ? "textarea" : "input"}></label>`;
    const namesHtml = () => {
      const picked = tellNames(st, s.name, s.allNames), known = picked.shown;
      const moreChip = picked.more ? chip("data-allnames", s.allNames ? T(l, "tell_fewer") : T(l, "tell_all", picked.total), false) : "";
      return known.length ? `<div style="font-size:12px;opacity:.7;margin:10px 0 6px">${hhEsc(T(l, "tell_known"))}</div><div style="display:flex;flex-wrap:wrap;gap:6px">${known.map((n) => chip(`data-known="${hhEsc(n)}"`, n, false)).join("")}${moreChip}</div>` : "";
    };
    const whens = [["now", "tell_now"], ["used", "tell_used"], ["earlier", "tell_earlier"], ["add", "tell_add"]];
    let pick = "";
    if (s.when === "now") {
      pick = st.loads.length
        ? `<div style="font-size:12px;opacity:.7;margin:12px 0 6px">${hhEsc(T(l, "tell_which_on"))}</div><div style="display:flex;flex-direction:column;gap:6px">` +
          st.loads.map((x) => chip(`data-load="${hhEsc(x.id)}"`, T(l, "tell_kw_since", kw(x.power_w), clock(x.since)) + (x.lines ? " · " + x.lines : "") + (x.unclear ? " · " + T(l, "tell_unclear_load") : ""), s.load === x.id, true)).join("") + `</div>`
        : `<div style="font-size:13px;opacity:.75;margin-top:12px">${hhEsc(T(l, "tell_none_on"))}</div>`;
      pick += `<div style="margin-top:6px">${chip("data-noload", T(l, "tell_dont_see"), s.load === "", true)}</div>`;
    } else if (s.when === "used" || s.when === "earlier") {
      if (s.when === "earlier") pick += `<label style="display:block;margin-top:12px"><span style="display:block;font-size:12px;opacity:.7;margin-bottom:4px">${hhEsc(T(l, "tell_time"))}</span>` +
        `<input type="datetime-local" data-f="time" value="${hhEsc(s.time)}" style="display:block;box-sizing:border-box;width:100%;padding:10px 12px;border-radius:12px;border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px"></label>`;
      if (s.cands) pick += (s.cands.length
        ? `<div style="font-size:12px;opacity:.7;margin:12px 0 6px">${hhEsc(T(l, "tell_which_ev"))}</div><div style="display:flex;flex-direction:column;gap:6px">` +
          s.cands.map((c) => chip(`data-ev="${c.id}"`, T(l, "tell_ev_line", shortDate(new Date(c.start * 1000), l), clock(c.start), kw(c.power_w), c.minutes) + (c.lines ? " · " + c.lines : "") + (c.changing ? " · " + T(l, "tell_changing") : "") + (c.label ? " · " + T(l, "tell_guessed", c.label) : ""), s.events.includes(c.id), true)).join("") + `</div>`
        : `<div style="font-size:13px;opacity:.75;margin-top:12px">${hhEsc(T(l, "tell_none_ev"))}</div>`) +
        `<div style="margin-top:6px">${chip("data-noev", T(l, "tell_dont_see"), s.unseen === true, true)}</div>`;
    }
    const form = !s.open ? "" :
      `<div style="margin-top:6px">` + field("name", T(l, "tell_name"), "") +
      `<div data-names style="display:flow-root${s.namesH ? `;min-height:${s.namesH}px` : ""}">${namesHtml()}</div>` +
      field("brand", T(l, "tell_brand")) + field("model", T(l, "tell_model")) + field("text", T(l, "tell_text"), "", true) +
      `<div style="font-size:12px;opacity:.7;margin:14px 0 6px">${hhEsc(T(l, "tell_when"))}</div><div style="display:flex;flex-wrap:wrap;gap:6px">${whens.map(([k, key]) => chip(`data-when="${k}"`, T(l, key), s.when === k)).join("")}</div>` + pick +
      `<div style="display:flex;gap:8px;margin-top:16px">${chip("data-save", T(l, "tell_save"), true)}${chip("data-cancel", T(l, "tell_cancel"), false)}</div></div>`;
    const said = (st.statements || []).filter((x) => x.state !== "undone").slice(0, 4);
    const list = said.length ? `<div style="margin-top:12px;border-top:1px solid rgba(255,255,255,0.08);padding-top:8px"><div style="font-size:12px;opacity:.7;margin-bottom:4px">${hhEsc(T(l, "tell_said"))}</div>` +
      said.map((x) => `<div style="display:flex;gap:10px;align-items:center;padding:4px 0"><div style="flex:1;min-width:0;font-size:14px">${hhEsc(x.name)} <span style="opacity:.6;font-size:12px">· ${hhEsc(T(l, "tell_s_" + x.state))}${x.at ? " · " + hhEsc(new Date(x.at * 1000).toLocaleDateString(l, { day: "numeric", month: "numeric" }) + " " + clock(x.at)) : ""}</span></div>` +
        (x.state === "pending" || x.state === "applied" ? chip(`data-undo="${x.id}"`, T(l, "tell_undo"), false) : "") + `</div>`).join("") + `</div>` : "";
    const keep = focusedField(this);
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div data-toggle role="button" tabindex="0" style="display:flex;align-items:center;gap:12px;cursor:pointer;min-height:44px"><ha-icon icon="mdi:plus-circle-outline" style="color:rgb(${rgb});"></ha-icon>` +
      `<div style="flex:1"><div style="font-size:17px;font-weight:500">${hhEsc(T(l, "tell_btn"))}</div><div style="font-size:13px;opacity:.7">${hhEsc(T(l, "tell_sub"))}</div></div></div>` +
      form + (s.msg ? `<div style="font-size:13px;margin-top:10px;line-height:1.4">${hhEsc(s.msg)}</div>` : "") + list + `</ha-card>`;
    const q = (sel) => this.querySelectorAll(sel);
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    const bindNames = () => {
      q("[data-allnames]").forEach((el) => act(el, () => { s.allNames = !s.allNames; this._render(); }));
      q("[data-known]").forEach((el) => act(el, () => { s.name = el.getAttribute("data-known"); this._render(); }));
    };
    bindNames();
    q("[data-f]").forEach((el) => el.addEventListener("input", () => {
      s[el.getAttribute("data-f")] = el.value; if (this._d) this._d[el.getAttribute("data-f")] = el.value;
      // Typing a name narrows the names to pick from (all of them are searched). Only the names are redrawn: a new
      // text box would close the keyboard of a phone.
      if (el.getAttribute("data-f") === "name") {
        // the chip area keeps the height it had (the most it has had since the form opened): the fields below never move under the pointer
        const box = this.querySelector("[data-names]"), had = Math.max(s.namesH || 0, Math.ceil(box.getBoundingClientRect().height));
        s.namesH = had; box.innerHTML = namesHtml(); box.style.minHeight = had + "px"; bindNames();
      }
    }));
    q("[data-toggle]").forEach((el) => act(el, () => { s.open = !s.open; if (this._d) this._d.open = s.open; s.msg = ""; s.namesH = 0; if (s.open) this._load(); else this._render(); }));
    q("[data-when]").forEach((el) => act(el, () => { s.when = el.getAttribute("data-when"); if (this._d) this._d.when = s.when; s.load = null; s.events = []; s.cands = null; s.unseen = false; s.msg = ""; this._render(); }));
    q("[data-load]").forEach((el) => act(el, () => { s.load = el.getAttribute("data-load"); this._render(); }));
    q("[data-noload]").forEach((el) => act(el, () => { s.load = ""; this._render(); }));
    q("[data-ev]").forEach((el) => act(el, () => { const id = Number(el.getAttribute("data-ev")); s.events = s.events.includes(id) ? s.events.filter((x) => x !== id) : [...s.events, id]; s.unseen = false; this._render(); }));
    q("[data-noev]").forEach((el) => act(el, () => { s.unseen = !s.unseen; s.events = []; this._render(); }));
    q("[data-cancel]").forEach((el) => act(el, () => { s.open = false; s.msg = ""; s.namesH = 0; this._render(); }));
    q("[data-undo]").forEach((el) => act(el, () => this._undo(Number(el.getAttribute("data-undo")))));
    q("[data-save]").forEach((el) => act(el, () => {
      if (s.when === "now") this._submit({ load: s.load || null });
      else if (s.when === "add") this._submit({});
      else {
        const t = s.when === "earlier" ? Date.parse(s.time) / 1000 : null;
        if (s.when === "earlier" && !t) { s.msg = T(l, "tell_none_ev"); this._render(); return; }
        if (s.cands && (s.events.length || s.unseen)) this._submit({ events: s.events, unseen: !!s.unseen, time: t });
        else this._submit({ time: t });      // the first Save looks for the events around that time
      }
    }));
    refocusField(this, keep);
  }
}
if (!customElements.get(`${TYPE}-tell-card`)) customElements.define(`${TYPE}-tell-card`, CozifyTellCard);

// --- Report this to Cozify: a fault the chat saw, as a draft the user reads, changes and sends from their own mail app ----------
const REPORT_WS = `${DOMAIN}/energy_report`;
class CozifyReportCard extends HTMLElement {
  setConfig(config) { this._config = config; this._s = this._s || { open: false, own: null, draft: null, out: null, msg: "", busy: false, key: "" }; this._render(); }
  set hass(hass) {
    this._hass = hass;
    const o = this._offer();     // Home Assistant sets this at every change of any state: redraw only for a new report
    if ((o ? o.happened + "|" + o.said : "") !== this._s.key || !this.firstChild) this._render();
  }
  getCardSize() { return 2; }
  _l() { return lang(this._hass); }
  _offer() {
    const h = this._hass, pick = h && h.states[(this._config.entities || {}).pick];
    return (pick && pick.attributes && pick.attributes.ask && pick.attributes.ask.report) || null;
  }
  _draftText(o) {
    const l = this._l();
    return [o.happened && `${T(l, "rep_happened")}: ${o.happened}`, o.expected && `${T(l, "rep_expected")}: ${o.expected}`, o.suggestion && `${T(l, "rep_suggest")}: ${o.suggestion}`].filter(Boolean).join("\n");
  }
  async _prepare() {
    const s = this._s, l = this._l();
    s.busy = true; s.msg = ""; this._render();
    try {
      s.out = await this._hass.callWS({ type: REPORT_WS, entry_id: this._config.entry_id, area: "other", own: s.own || "", draft: s.draft || "", names: false });
    } catch (err) { s.msg = T(l, "rep_fail"); s.out = null; }
    s.busy = false; this._render();
  }
  _render() {
    if (!this._config) return;
    const o = this._offer(), s = this._s, l = this._l();
    if (!o) { this.style.display = "none"; s.key = ""; s.open = false; s.out = null; return; }
    this.style.display = "";
    const key = o.happened + "|" + o.said;
    if (s.key !== key) { s.key = key; s.own = o.said || ""; s.draft = this._draftText(o); s.open = false; s.out = null; s.msg = ""; }
    const rgb = "255,138,101";
    const chip = (attr, label, strong) => `<div role="button" tabindex="0" ${attr} style="cursor:pointer;padding:9px 14px;border-radius:12px;font-size:14px;min-height:22px;border:1px solid rgba(${rgb},${strong ? 0.95 : 0.3});` +
      `background:${strong ? `rgba(255,255,255,0.04)` : "rgba(255,255,255,0.03)"};color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    const area = (key2, label, val, rows) => `<label style="display:block;margin-top:12px"><span style="display:block;font-size:12px;opacity:.7;margin-bottom:4px">${hhEsc(label)}</span>` +
      `<textarea data-f="${key2}" rows="${rows}" maxlength="1200" style="display:block;box-sizing:border-box;width:100%;padding:10px 12px;border-radius:12px;border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px;resize:vertical">${hhEsc(val)}</textarea></label>`;
    const out = s.out ? `<div style="margin-top:14px;display:flex;flex-direction:column;gap:8px"><a href="${hhEsc(s.out.mailto)}" style="text-decoration:none">${chip("", T(l, "rep_open"), true)}</a>` +
      (s.out.file_url ? `<a href="${hhEsc(s.out.file_url)}" target="_blank" rel="noopener" style="text-decoration:none;font-size:13px;color:var(--primary-text-color);opacity:.8">${hhEsc(T(l, "rep_file"))}</a>` : "") + `</div>` : "";
    const keep = focusedField(this);
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:bug-outline" style="color:rgb(${rgb});"></ha-icon>` +
      `<div style="flex:1"><div style="font-size:17px;font-weight:500">${hhEsc(T(l, "rep_title"))}</div><div style="font-size:13px;opacity:.7">${hhEsc(T(l, "rep_sub"))}</div></div></div>` +
      (s.open ? area("own", T(l, "rep_own"), s.own, 3) + area("draft", T(l, "rep_draft"), s.draft, 5) +
        `<div style="display:flex;gap:8px;margin-top:14px">${chip("data-prepare", T(l, "rep_prepare"), true)}${chip("data-close", T(l, "rep_cancel"), false)}</div>` +
        `<div style="font-size:12px;opacity:.7;margin-top:10px">${hhEsc(T(l, "rep_nosend"))}</div>` + out
        : `<div style="margin-top:12px">${chip("data-open", T(l, "rep_btn"), true)}</div>`) +
      (s.msg ? `<div style="font-size:13px;margin-top:10px">${hhEsc(s.msg)}</div>` : "") + `</ha-card>`;
    const q = (sel) => this.querySelectorAll(sel);
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    q("[data-f]").forEach((el) => el.addEventListener("input", () => { s[el.getAttribute("data-f")] = el.value; s.out = null; }));
    q("[data-open]").forEach((el) => act(el, () => { s.open = true; this._render(); }));
    q("[data-close]").forEach((el) => act(el, () => { s.open = false; this._render(); }));
    q("[data-prepare]").forEach((el) => act(el, () => this._prepare()));
    refocusField(this, keep);
  }
}
if (!customElements.get(`${TYPE}-report-card`)) customElements.define(`${TYPE}-report-card`, CozifyReportCard);



// --- Turn it on now: a guided teaching on Teach ---------------------------------------------------------------------
const TURNON_WS = `${DOMAIN}/energy_turnon`;
class CozifyTurnOnCard extends HTMLElement {
  setConfig(config) { this._config = config; this._s = this._s || { st: { state: "idle" }, name: "", names: [] }; this._render(); }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first) { this._poll(true); this._loadNames(); } }
  connectedCallback() { if (this._hass) this._timer = this._timer || setInterval(() => this._poll(), 3000); }
  disconnectedCallback() { clearInterval(this._timer); this._timer = null; }
  getCardSize() { return 3; }
  async _call(extra) { return this._hass.callWS({ type: TURNON_WS, entry_id: this._config.entry_id, ...extra }); }
  async _loadNames() {
    try { const t = await this._hass.callWS({ type: TELL_WS, entry_id: this._config.entry_id, op: "state" }); this._s.names = (t.own || []).slice(0, 8); } catch (err) { /* the chips are optional */ }
    this._render();
  }
  async _poll(first) {
    const s = this._s;
    if (!first && (s.busy || !["waiting", "running"].includes(s.st.state))) return;
    try { s.st = await this._call({ op: "state" }); } catch (err) { /* keep the last view */ }
    if (first && !this._timer && this.isConnected) this._timer = setInterval(() => this._poll(), 3000);
    this._render();
  }
  async _do(op, extra) {
    const s = this._s; s.busy = true;
    try { const r = await this._call({ op, ...(extra || {}) }); s.st = r; if (op === "save") s.saved = r; } catch (err) { /* stays as it was */ }
    s.busy = false; this._render();
  }
  _spark(st, rgb) {
    const pts = (st.live || []).filter((p) => p[0] > -180);
    if (pts.length < 2) return "";
    const top = Math.max(st.limit_w * 2, ...pts.map((p) => p[1]), 1), x = (t) => 300 + (t / 180) * 300, y = (w) => 56 - Math.max(0, Math.min(w, top)) / top * 52;
    const line = pts.map((p) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
    return `<svg viewBox="0 0 300 60" preserveAspectRatio="none" style="width:100%;height:60px;margin-top:10px;display:block"><line x1="0" x2="300" y1="${y(st.limit_w).toFixed(1)}" y2="${y(st.limit_w).toFixed(1)}" stroke="rgba(255,255,255,0.3)" stroke-dasharray="3 3"/>` +
      `<polyline points="${line}" fill="none" stroke="rgb(${rgb})" stroke-width="2" style="filter:drop-shadow(0 0 3px rgba(${rgb},0.8))"/></svg>`;
  }
  _render() {
    if (!this._config) return;
    const L = this._config.labels || {}, s = this._s, st = s.st || { state: "idle" }, rgb = "129,199,132";
    const f = (k, ...a) => { let t = L[k] || k; a.forEach((x, i) => { t = t.replace(`{${i}}`, x); }); return t; };
    const dur = (sec) => sec >= 90 ? f("min", Math.round(sec / 60)) : f("sec", Math.max(1, Math.round(sec)));
    const chip = (attr, label, strong, c = rgb) => `<div role="button" tabindex="0" ${attr} style="display:inline-block;cursor:pointer;padding:10px 16px;border-radius:12px;font-size:15px;min-height:22px;border:1px solid rgba(${c},${strong ? 0.95 : 0.3});background:rgba(255,255,255,0.04);color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    const msg = (t) => `<div style="font-size:15px;line-height:1.4;margin-top:12px">${hhEsc(t)}</div>`;
    let body = "";
    const state = st.state;
    if (state === "idle" || s.saved && state === "saved") {
      if (state === "saved") {
        body = msg(f("saved", st.name)) + `<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">${chip("data-again", f("more"), true)}${chip("data-finish", f("finish"), false)}${chip(`data-undo="${hhEsc(st.id)}"`, f("undo"), false, "239,154,154")}</div>`;
      } else {
        body = `<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><input data-f="name" maxlength="40" placeholder="${hhEsc(f("name"))}" value="${hhEsc(s.name)}" style="flex:1;min-width:160px;box-sizing:border-box;padding:10px 12px;border-radius:12px;border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px">${chip("data-start", f("start"), true)}</div>` +
          (s.names.length ? `<div style="font-size:12px;opacity:.7;margin:12px 0 6px">${hhEsc(f("own"))}</div><div style="display:flex;gap:8px;flex-wrap:wrap">${s.names.map((n) => chip(`data-pick="${hhEsc(n)}"`, n, false)).join("")}</div>` : "");
      }
    } else if (state === "waiting" || state === "running") {
      body = msg(state === "waiting" ? f("waiting") : f("running", st.peak_w)) + (state === "running" && st.segments >= 2 ? `<div style="font-size:13px;opacity:.75;margin-top:6px">${hhEsc(f("running_more"))}</div>` : "") +
        this._spark(st, rgb) + `<div style="font-size:12px;opacity:.65;margin-top:4px">${hhEsc(f("quiet", st.quiet_w, st.limit_w))}</div>` +
        `<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">${state === "running" ? chip("data-off", f("off"), true) : ""}${chip("data-cancel", f("cancel"), false)}</div>`;
    } else if (state === "done" && st.result) {
      const r = st.result;
      body = msg(f("done", r.power_w, r.pulsing ? f("pulsing") : "", dur(r.duration_s))) + `<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">${chip("data-save", f("save"), true)}${chip("data-retry", f("again"), false)}</div>`;
    } else {
      body = msg(f(state)) + `<div style="margin-top:12px">${chip("data-retry", f("again"), true)}</div>`;
    }
    const keep = focusedField(this);
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:power-plug" style="color:rgb(${rgb});flex:none"></ha-icon><div style="flex:1;min-width:0">${this._config.folded ? "" : `<div style="font-size:17px;font-weight:500">${hhEsc(f("title"))}</div>`}<div style="font-size:13px;opacity:.7">${hhEsc(f("sub"))}</div></div></div>` + body + `</ha-card>`;
    const q = (sel) => this.querySelectorAll(sel);
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    const begin = (name) => { s.saved = null; this._do("start", { name }); };
    q("[data-f]").forEach((el) => el.addEventListener("input", () => { s.name = el.value; }));
    q("[data-pick]").forEach((el) => act(el, () => { s.name = el.getAttribute("data-pick"); this._render(); }));
    q("[data-start]").forEach((el) => act(el, () => { const n = (s.name || "").trim(); if (n) begin(n); }));
    q("[data-cancel]").forEach((el) => act(el, () => { s.saved = null; this._do("cancel"); }));
    q("[data-off]").forEach((el) => act(el, () => this._do("done")));
    q("[data-save]").forEach((el) => act(el, () => this._do("save")));
    q("[data-retry]").forEach((el) => act(el, () => { const n = (st.name || s.name || "").trim(); if (n) begin(n); else { s.st = { state: "idle" }; this._render(); } }));
    q("[data-again]").forEach((el) => act(el, () => begin(st.name)));
    q("[data-finish]").forEach((el) => act(el, () => { s.saved = null; s.st = { state: "idle" }; s.name = ""; this._render(); }));
    q("[data-undo]").forEach((el) => act(el, async () => { try { await this._hass.callWS({ type: TELL_WS, entry_id: this._config.entry_id, op: "undo", statement: Number(el.getAttribute("data-undo")) }); } catch (err) { /* nothing to undo */ } s.saved = null; s.st = { state: "idle" }; this._render(); }));
    refocusField(this, keep);
  }
}
if (!customElements.get(`${TYPE}-turnon-card`)) customElements.define(`${TYPE}-turnon-card`, CozifyTurnOnCard);

// The evidence behind a suggested device, as plain lines with numbers, made from the backend row (found.*, compressors.evidence):
// what the meter shows, what the maker says or the usual range of the kind, other signs, what else fits, how sure. ONE place,
// so Teach and Appliances say the same thing with the same figures. Returns { label, lines, sure }; a part without its figures is left out.
function evidenceLines(fd, L, name, loc, dec) {
  const f = (k, ...a) => { let t = L[k] || ""; a.forEach((x, i) => { t = t.split(`{${i}}`).join(x); }); return t; };
  if (!fd) return { label: name || "", title: name || "", headline: "", lines: [], sure: "", tested: "" };
  const nf = (x, d = 1) => {                  // the page's own decimal mark (the setting of the person's Home Assistant, else the language's)
    if (typeof x !== "number") return String(x);
    const t = x.toLocaleString(loc || "en-GB", { maximumFractionDigits: d, useGrouping: false }), mark = (1.1).toLocaleString(loc || "en-GB").charAt(1);
    return dec && mark && mark !== dec ? t.split(mark).join(dec) : t;
  };
  const who = [fd.brand, fd.model_name].filter(Boolean).join(" ");
  const kw = L["cq_k_" + fd.kind] ? f("cq_k_" + fd.kind) : "", kt = L["cq_kt_" + fd.kind] ? f("cq_kt_" + fd.kind) : "";
  const sub = (k, ...a) => f(k, ...a.map((x) => nf(x)));
  // ONE line outside "More", like with like: the year's energy against the maker's, or against the usual range of the kind
  let headline = "";
  if (fd.maker_kwh != null && fd.year_kwh != null) headline = f((fd.fit_pct == null || fd.fit_pct <= 25) ? "cq_one_maker_close" : "cq_one_maker_far", nf(fd.year_kwh, 0), nf(fd.maker_kwh, 0));
  else if (fd.range_w && fd.year_kwh != null && kt) headline = f(fd.in_range ? "cq_one_range_in" : "cq_one_range_out", kt, nf(fd.year_kwh, 0), nf(Math.round(fd.range_w[0] * 8.76 / 10) * 10, 0), nf(Math.round(fd.range_w[1] * 8.76 / 10) * 10, 0));
  else if (fd.year_kwh != null) headline = f("cq_one_meter", nf(fd.year_kwh, 0));
  else if (fd.seen && fd.seen.at) {                        // a new appliance the owner announced by name: the one run that was seen (when, how many W, which phase, how long)
    const sn = fd.seen, when = new Date(sn.at * 1000).toLocaleString(loc || "en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" });
    const h = Math.floor((sn.minutes || 0) / 60), m = (sn.minutes || 0) % 60, len = h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`;
    headline = f("cq_one_seen", when, nf(sn.w, 0), sn.phase ? f("cq_on_phase", sn.phase) : "", len);
  }
  const lines = [];                                       // all the rest: under "More"
  if (fd.model_name) lines.push(f("cq_ev_model", who));          // a make with no model is only the make
  else if (fd.brand) lines.push(f("cq_ev_make", fd.brand));
  if (fd.run_w != null && fd.on_min != null && fd.period_min != null && fd.avg_w != null && fd.year_kwh != null) lines.push(sub("cq_ev_meter", fd.run_w, fd.on_min, fd.period_min, fd.avg_w, fd.year_kwh));
  if (fd.maker_kwh != null && fd.maker_w) lines.push(fd.maker_src ? sub("cq_ev_maker_src", fd.maker_kwh, fd.maker_w, fd.maker_src, fd.fit_pct) : sub("cq_ev_maker", fd.maker_kwh, fd.maker_w, fd.fit_pct));
  else if (fd.range_w) lines.push(f("cq_ev_range", kw || name, nf(fd.range_w[0]), nf(fd.range_w[1]), nf(fd.avg_w), f(fd.in_range ? "cq_in" : "cq_out")));
  const signs = [fd.phase ? f("cq_s_phase", fd.phase) : "", fd.day_and_night ? f("cq_s_day") : "", fd.regular ? f("cq_s_regular") : ""].filter(Boolean);
  if (signs.length) lines.push(f("cq_ev_signs", signs.join(", ")));
  if ((fd.similar || []).length) lines.push(f("cq_ev_similar", fd.similar.join(", ")));
  // a test done before: when, and what it showed (the strongest evidence there is, so it is never behind "More")
  let tested = "";
  const t = fd.tested;
  if (t && t.at && t.verdict) {
    const day = new Date(t.at * 1000).toLocaleDateString(loc || "en-GB", { day: "numeric", month: "short" });
    const rsn = t.way === "unplug" && t.reason === "no_pause" ? "no_start" : t.reason;      // an unplug test waits for the load to start, not to pause
    tested = f("cq_ev_tested", day, t.verdict === "proven" ? (t.delay_s < 0 ? f("cq_tv_proven_before", t.step_w, t.phase ? f("cq_on_phase", t.phase) : "", -t.delay_s) : f("cq_tv_proven", t.step_w, t.phase ? f("cq_on_phase", t.phase) : "", t.delay_s)) : t.verdict === "no_change" ? f("cq_tv_none") : f(L["cq_tr_" + rsn] ? "cq_tr_" + rsn : "cq_tv_unclear", name || "", t.other_phase || ""));
  }
  const title = f(kw && (name || "").toLowerCase() !== kt.toLowerCase() ? (fd.sure === "fits" ? "cq_t" : "cq_t_maybe") : (fd.sure === "fits" ? "cq_t0" : "cq_t0_maybe"), name || "", kw);
  return { label: `${kw ? kw + " " : ""}${name}`, title, headline, lines: lines.filter((x) => x && x.trim()), sure: f(fd.sure === "fits" ? "cq_sure_fits" : "cq_sure_possible"), tested };
}
window.__cozifyDevEvidence = evidenceLines;
const BOOST_WS = `${DOMAIN}/energy_boosttest`;

// --- A small load found in the meter: a suggestion that shows its evidence --------------------------------------------
// The user cannot know which consumption pattern belongs to which appliance, so this never asks "is it yours?" as a fact.
// It says "Probably your <type> <name>", lists what the meter shows against what the maker says (or the usual range of the
// kind when no model is known), what else fits, and how sure this is. The figures come from the backend row (found.*),
// made once there. The row lives in the always-on list (that is where it is booked): "Count it as" is the same as Confirm.
const SUG_GRACE_MS = 5 * 60 * 1000;      // a suggestion missing from a read is kept this long (the backend draws them again now and then)
class CozifyCoolingQuestionCard extends HTMLElement {
  // what is open on this card (the AI box, "More"): in the store under the suggestion or the appliance it is about, so that a page built again has it back
  _uk() { const c = this._config || {}; return uiPage(c) + "|" + (c.row_key || "e:" + (this._picked || "")); }
  get _askOpen() { return !!uiGet("cq", "ask|" + this._uk(), false); }
  set _askOpen(v) { uiSet("cq", "ask|" + this._uk(), !!v); }
  get _sensorOpen() { return !!uiGet("cq", "sensor|" + this._uk(), false); }
  set _sensorOpen(v) { uiSet("cq", "sensor|" + this._uk(), !!v); }
  get _moreOpen() { return !!uiGet("cq", "more|" + this._uk(), false); }
  set _moreOpen(v) { uiSet("cq", "more|" + this._uk(), !!v); }
  setConfig(config) { this._config = config; this._s = this._s || { row: null, msg: "", busy: false, done: null, t: null, more: false }; this._render(); }
  set hass(hass) {
    const first = !this._hass; this._hass = hass;
    uiBeat(this);
    if (this._askEl) this._askEl.hass = hass;
    // on Appliances the card follows the appliance picked in the panel (the same card, the same words, a test started on Teach shows here)
    const c = this._config || {}, st = c.entity && hass.states ? hass.states[c.entity] : null, name = st && st.state && st.state !== "–" ? st.state : null;
    if (c.entity && name !== this._picked) { this._picked = name; if (!first) { this._pick(); this._render(); } }
    if (first) { this._load(); this._poll(true); }
  }
  getCardSize() { return 3; }
  // The one AI box of this panel, about this suggestion (it is made once, so what is typed stays when the card is drawn again)
  _mountAsk(r) {
    const c = this._config || {};
    if (!this._askOpen || !c.ask || !r) return;
    if (!this._askEl || this._askFor !== r.name) {
      const el = document.createElement(`${TYPE}-ask-card`);
      const L = c.labels || {};
      el.setConfig({ type: `custom:${TYPE}-ask-card`, entry_id: c.entry_id, entities: c.ask.entities, labels: c.ask.labels, scope_name: r.name,
                     prefill: L.cq_other_ex || "", inPanel: true, quiet: true });
      this._askEl = el; this._askFor = r.name;
    }
    if (!this._askHost) { this._askHost = document.createElement("div"); this._askHost.setAttribute("data-askhost", ""); this._askHost.style.cssText = "margin-top:12px"; }
    const host = this._askHost, card = this.querySelector(":scope > ha-card");
    if (card && (host.parentNode !== card || card.lastElementChild !== host)) card.append(host);
    if (host.firstChild !== this._askEl) host.append(this._askEl);
    if (this._hass) this._askEl.hass = this._hass;
  }
  _pick() {
    const s = this._s, c = this._config || {}, t = s.t, rows = (s.rows || []).filter((r) => r.source === "meter" && r.found);
    if (c.row_key) {
      s.row = rows.find((r) => r.key === c.row_key && (r.state === "proposed" || (t && t.key === r.key))) || null;
      // a read that lacks the row once (the backend draws its suggestions again) does not take the open card away: the last one stays for a while
      if (s.row) { this._lastRow = s.row; this._lastRowAt = Date.now(); }
      else if (this._lastRow && this._lastRow.key === c.row_key && Date.now() - this._lastRowAt < SUG_GRACE_MS && s.rows && !s.rows.some((r) => r.key === c.row_key && r.state !== "proposed")) s.row = this._lastRow;
    }
    else if (c.entity) s.row = this._picked ? rows.find((r) => r.name === this._picked && (r.state === "proposed" || (t && t.key === r.key))) || null : null;
    else { const mine = rows.filter((r) => r.state === "proposed"); s.row = (t && mine.find((r) => r.key === t.key)) || mine[0] || null; }
  }
  connectedCallback() { if (this._hass && !this._pt) this._poll(false); }
  disconnectedCallback() { clearTimeout(this._pt); clearInterval(this._tick); this._pt = null; this._tick = null; }
  _set(t) { this._s.t = t && t.state !== "idle" ? t : null; this._tAt = Date.now(); }
  async _load(extra) {
    const s = this._s;
    try {
      const d = await this._hass.callWS({ type: DAYONE_WS, entry_id: this._config.entry_id, op: extra ? "always_on_set" : "state", ...(extra || {}) });
      s.rows = (d && d.always_on && d.always_on.rows) || [];
      s.sensors = (d && d.sensors) || []; s.links = (d && d.sensor_links) || [];
      this._pick();
    } catch (err) { /* no suggestion when it cannot be made */ }
    s.busy = false; this._render();
    try { window.dispatchEvent(new CustomEvent("cozify-rows-changed", { detail: { from: this } })); } catch (err) { /* no events */ }
  }
  // the test lives in the backend: a page that reloads in the middle reads the same test. Polled while one is on.
  async _boost(op, key) {
    try { this._set(await this._hass.callWS({ type: BOOST_WS, entry_id: this._config.entry_id, op, ...(key ? { key } : {}) })); }
    catch (err) { this._set(null); }
    this._after();
  }
  async _poll(first) {
    clearTimeout(this._pt);
    if (!this._hass || !this._config) return;
    const s = this._s;
    this._idle = (this._idle || 0) + 1;
    if (first || (s.t && ["waiting", "ready", "watching", "holding"].includes(s.t.state)) || (s.row && this._idle % 4 === 0)) {     // idle: now and then, a test started on the other page shows up
      const was = !!s.t;
      try { this._set(await this._hass.callWS({ type: BOOST_WS, entry_id: this._config.entry_id, op: "state" })); } catch (err) { /* keep what is shown */ }
      if (was && !s.t) { this._sig = ""; this._load(); return this._poll_next(); }      // the test is gone (finished and read on another card): read the rows again
      this._after();
    }
    this._poll_next();
  }
  _poll_next() { clearTimeout(this._pt); this._pt = setTimeout(() => this._poll(false), (this._config.poll_ms || 3000)); }
  // after every answer of the backend: render when the step changed, and finish a proven test as a counted one
  _after() {
    const s = this._s, t = s.t;
    if (t && t.state === "done" && t.result && t.result.verdict === "proven") {
      const L = this._config.labels || {};
      s.done = { key: t.key, name: t.name, text: this._verdict(t, L), tested: true };
      s.t = null;
      this._hass.callWS({ type: BOOST_WS, entry_id: this._config.entry_id, op: "cancel" }).catch(() => {});
      this._load(); return;
    }
    const sig = t ? `${t.state}|${t.key}|${t.start || ""}|${t.unsteady ? 1 : 0}|${t.ends_at || ""}|${t.result ? t.result.verdict + t.result.reason : ""}` : "";
    if (sig !== this._sig) { this._sig = sig; this._pick(); this._render(); }
    if (t && !this._tick) this._tick = setInterval(() => this._count(), 1000);
    if (!t && this._tick) { clearInterval(this._tick); this._tick = null; }
    this._count();
  }
  _hm(ts) { const d = new Date(ts * 1000), p = (x) => String(x).padStart(2, "0"); return p(d.getHours()) + ":" + p(d.getMinutes()); }
  _count() {
    const t = this._s.t; if (!t) return;
    const L = this._config.labels || {}, f = (k, ...a) => { let x = L[k] || k; a.forEach((v, i) => { x = x.split(`{${i}}`).join(v); }); return x; };
    const el = this.querySelector("[data-count]");
    if (!el) return;
    if (t.state === "holding" && t.ends_at) { const left = Math.max(0, Math.round(t.ends_at - Date.now() / 1000)); el.textContent = f("cq_t_left", `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`); }
    if (t.state === "watching") el.textContent = f("cq_t_watch", Math.max(0, (t.watch_s || 0) + Math.round((Date.now() - (this._tAt || Date.now())) / 1000)));
  }
  _verdict(t, L) {
    const f = (k, ...a) => { let x = L[k] || k; a.forEach((v, i) => { x = x.split(`{${i}}`).join(v); }); return x; };
    const r = t.result || {};
    if (r.verdict === "proven") return (r.delay_s < 0 ? f("cq_v_proven_before", -r.delay_s, r.step_w, r.phase ? f("cq_on_phase", r.phase) : "", r.held_min) : f("cq_v_proven", r.delay_s, r.step_w, r.phase ? f("cq_on_phase", r.phase) : "", r.held_min)) + (t.off ? " " + f("cq_t_off", t.off) : "");
    if (r.verdict === "no_change") return f("cq_v_none", t.name);
    const rsn = t.way === "unplug" && r.reason === "no_pause" ? "no_start" : r.reason;
    if (rsn === "other_phase" && r.other_w) return f("cq_v_other_step", r.other_phase, t.name || "", r.other_w, r.other_at ? this._hm(r.other_at) : "", r.phase || "");      // what was seen, where and when
    if (rsn === "no_step") return f("cq_v_no_step", "", t.name || "", t.step_w || r.step_w || "");
    return L["cq_v_" + rsn] ? f("cq_v_" + rsn, r.other_phase || "", t.name || "") : f("cq_v_unclear");
  }
  _render() {
    if (!this._config) return;
    const L = this._config.labels || {}, s = this._s, r = s.row, dn = s.done, t = s.t, compact = !!this._config.compact;
    const f = (k, ...a) => { let x = L[k] || k; a.forEach((v, i) => { x = x.split(`{${i}}`).join(v); }); return x; };
    this.style.display = !r && !dn ? "none" : "";
    if (!r && !dn) { this.innerHTML = ""; return; }
    // the AI box of this suggestion is open from the start when it has a conversation or a draft (or was open): nothing to tap again
    if (r && !this._askSeen) {
      this._askSeen = true;
      const chat = (window.__cozifyDevAskChats || {})["app:" + r.name], was = (window.__cozifyDevAskOpen || {})[r.key];
      if (was || (chat && ((chat.items && chat.items.length) || (chat.draft && chat.draft.trim())))) this._askOpen = true;
    }
    const rgb = "77,182,172", fd = r && { ...r.found, tested: r.tested };
    const chip = (attr, label, strong) => `<div role="button" data-chip tabindex="0" ${attr} style="display:inline-block;cursor:pointer;padding:10px 16px;border-radius:12px;font-size:15px;min-height:22px;border:1px solid rgba(${rgb},${strong ? 0.95 : 0.3});background:rgba(${rgb},${strong ? 0.18 : 0.06});color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    const link = (attr, label) => `<div role="button" tabindex="0" ${attr} style="display:inline-block;cursor:pointer;padding:10px 4px;font-size:14px;min-height:22px;opacity:.8;text-decoration:underline;color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    let body = "";
    const doneHtml = dn ? `<div data-done style="font-size:15px;line-height:1.4;${r ? "margin-bottom:12px;padding-bottom:12px;border-bottom:1px solid rgba(255,255,255,0.1)" : "margin-top:12px"}">${hhEsc(dn.text)}<div style="margin-top:${r ? 2 : 10}px">${r ? link("data-undo", f("cq_undo")) : chip("data-undo", f("cq_undo"), false)}</div></div>` : "";
    const line = (txt, attr) => `<div ${attr || ""} style="font-size:15px;line-height:1.45;margin-top:12px">${hhEsc(txt)}</div>`;
    if (r) {
      const ev = evidenceLines(fd, L, r.name, this._config.loc, this._config.dec), label = ev.label, lines = ev.lines;
      // a test belongs to one suggestion: only its own card shows it; the other cards say that another test is running
      const mineT = t && t.key === r.key ? t : null, busyT = t && t.key !== r.key && !["done", "cancelled"].includes(t.state) ? t : null;
      const live = mineT && !["done"].includes(mineT.state) ? mineT : null;
      const verdictT = mineT && mineT.state === "done" ? mineT : null;
      s.title = ev.title;
      const stop = link("data-stop", f("cq_t_stop"));
      if (live) {                                         // one step at a time: one sentence, at most one button
        const st = live.state;
        if (st === "waiting") body = line(f(live.start === "running" ? "cq_t_wait_run" : "cq_t_wait", live.wait_min || 20, r.name, live.instruction || ""), "data-step") + (live.unsteady ? `<div data-unsteady style="font-size:14px;line-height:1.4;margin-top:8px;opacity:.85">${hhEsc(f("cq_t_unsteady", r.name))}</div>` : "") + `<div style="margin-top:4px">${stop}</div>`;
        else if (st === "ready") body = line(f("cq_t_ready", live.instruction || ""), "data-step") + `<div style="margin-top:12px">${chip("data-didit", f("cq_didit"), true)}</div><div style="margin-top:2px">${stop}</div>`;
        else if (st === "watching") body = line(f("cq_t_watch", live.watch_s || 0), "data-step data-count") + `<div style="margin-top:4px">${stop}</div>`;
        else body = line(f("cq_t_hold", live.minutes, this._hm(live.ends_at)), "data-step") + `<div data-count style="font-size:22px;font-weight:300;margin-top:6px">${hhEsc(f("cq_t_left", "…"))}</div><div style="margin-top:4px">${stop}</div>`;
      } else if (verdictT) {
        const res = verdictT.result || {};
        body = line(this._verdict(verdictT, L), "data-verdict") + `<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">` +
          (res.verdict === "no_change" ? chip("data-no", f("cq_not"), true) + "" : chip("data-test", f("cq_test_again"), true) + chip("data-no", f("cq_not"), false)) + `</div>` +
          (res.verdict === "no_change" ? `<div style="margin-top:2px">${link("data-test", f("cq_test_again"))}</div>` : "") +
          // after a test that told nothing, the card offers the other way by itself (the same action as before the test); after an unsteady phase it says when to try again
          (res.verdict !== "proven" && r.test && this._config.ask && !this._askOpen && verdictT.way !== "unplug" && res.reason !== "unsteady"
            ? `<div data-after style="font-size:14px;line-height:1.4;margin-top:12px;opacity:.85">${hhEsc(f("cq_other_after"))}</div><div style="margin-top:2px">${link("data-other", f("cq_other"))}</div>` : "") +
          (res.reason === "unsteady" ? `<div data-after style="font-size:14px;line-height:1.4;margin-top:12px;opacity:.85">${hhEsc(f("cq_retry_unsteady"))}</div>` : "");
      } else {
        const testable = !!r.test, li = (x) => `<li>${hhEsc(x)}</li>`;
        // outside "More": the one evidence line (and a test done before), how sure, what the test asks, the two buttons. Everything else is under "More".
        // a sensor in or next to it (a temperature tag or a measuring plug): the line it gives is evidence, choosing one sits under "More"
        const sens = r.sensor && r.sensor.line ? `<div data-sensor-line style="font-size:14px;line-height:1.45;margin-top:6px">${hhEsc(r.sensor.line)}</div>` +
          (r.sensor.agrees === false && r.sensor.other ? `<div data-sensor-other style="font-size:14px;line-height:1.45;margin-top:4px;opacity:.85">${hhEsc(f("cq_sensor_other", r.sensor.other.step_w, r.sensor.other.phase ? " " + f("cq_sensor_phase", r.sensor.other.phase) : ""))}</div>` : "") : "";
        const proof = (compact ? "" : (ev.headline ? `<div data-evidence style="font-size:15px;line-height:1.45;margin-top:12px">${hhEsc(ev.headline)}</div>` : "")) +
          (!compact && ev.tested ? `<div data-tested style="font-size:14px;line-height:1.45;margin-top:6px">${hhEsc(ev.tested)}</div>` : "") +
          (compact ? "" : sens) +
          (compact ? "" : `<div data-sure style="font-size:14px;font-weight:500;margin-top:6px">${hhEsc(ev.sure)}</div>`);
        const mine = (s.links || []).find((k) => k.appliance === r.name), all = s.sensors || [];
        const pick = (k) => `<div role="button" tabindex="0" data-sensor-pick="${hhEsc(k.id)}" style="cursor:pointer;min-height:22px;padding:8px 12px;margin-top:6px;border-radius:12px;font-size:14px;line-height:1.3;border:1px solid ${mine && mine.sensor === k.id ? "rgba(" + rgb + ",0.7)" : "rgba(255,255,255,0.14)"};background:${mine && mine.sensor === k.id ? "rgba(" + rgb + ",0.14)" : "rgba(255,255,255,0.04)"}">${hhEsc(k.name)}${k.kind === "power" ? " · " + hhEsc(f("cq_sensor_plug")) : ""}</div>`;
        const sensorLi = this._config.ask && r.test ? `<li data-sensor style="list-style:none;margin-left:-20px;padding-top:6px"><div style="font-size:14px;line-height:1.4">${hhEsc(mine ? f("cq_sensor_in", mine.name) : f("cq_sensor_hint"))}</div><div style="margin-top:2px">${link("data-sensor-open", this._sensorOpen ? f("cq_sensor_close") : mine ? f("cq_sensor_change") : f("cq_sensor_choose"))}</div>` +
          (this._sensorOpen ? `<div data-sensor-list style="max-height:220px;overflow:auto">${all.length ? all.map(pick).join("") + (mine ? `<div style="margin-top:6px">${link("data-sensor-out", f("cq_sensor_out"))}</div>` : "") : `<div style="font-size:14px;margin-top:6px;opacity:.8">${hhEsc(f("cq_sensor_none"))}</div>`}</div>` : "") + `</li>` : "";
        const more = (compact ? [] : lines).map(li).join("") + sensorLi + `<li data-leave style="list-style:none;margin-left:-20px;opacity:.75;padding-top:4px">${hhEsc(f("cq_leave"))}</li>` +
          (testable ? `<li style="list-style:none;margin-left:-20px">${link("data-yes", f("cq_count_link"))}</li>` : "");
        body = proof + (testable && !busyT ? `<div data-point style="font-size:14px;line-height:1.4;margin-top:12px">${hhEsc(f("cq_point", r.test.instruction || "", r.test.minutes || 20))}</div>` : "") +
          (busyT ? `<div data-busy style="font-size:14px;line-height:1.4;margin-top:12px">${hhEsc(f("cq_busy", busyT.name || ""))}</div>` : "") +
          `<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">${testable ? (busyT ? "" : chip("data-test", f("cq_test"), true)) : chip("data-yes", f("cq_count", r.name), true)}${chip("data-no", f("cq_not"), false)}</div>` +
          (testable && !busyT && this._config.ask && !this._askOpen ? `<div style="margin-top:2px">${link("data-other", f("cq_other"))}</div>` : "") +
          `<details data-more${this._moreOpen ? " open" : ""} style="margin-top:6px"><summary style="cursor:pointer;font-size:14px;opacity:.8;padding:6px 0;min-height:22px">${hhEsc(f("cq_more"))}</summary><ul style="margin:2px 0 0;padding-left:20px;font-size:14px;line-height:1.5">${more}</ul></details>`;
      }
    }
    // the frame is made once and only its inner part is drawn again: the AI box under it is never taken out of the page, so its focus (and the
    // keyboard of a phone) and its text stay through every redraw
    let frame = this.querySelector(":scope > ha-card");
    if (!frame) { this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));"><div data-main></div></ha-card>`; frame = this.querySelector(":scope > ha-card"); }
    frame.querySelector("[data-main]").innerHTML = (dn ? doneHtml : "") + (r && compact ? body : r ? `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="${r.found && r.found.kind === "new" ? "mdi:flash-outline" : "mdi:fridge-outline"}" style="color:rgb(${rgb});flex:none"></ha-icon><div style="min-width:0;flex:1"><div style="font-size:12px;letter-spacing:.06em;text-transform:uppercase;opacity:.7">${hhEsc(f("cq_title"))}</div>` +
      `<div data-title style="font-size:17px;font-weight:500;line-height:1.3">${hhEsc(s.title)}</div></div>${this._config.closable ? `<div role="button" tabindex="0" data-close style="flex:none;align-self:flex-start;cursor:pointer;font-size:13px;min-height:22px;padding:6px 14px;border-radius:12px;border:1px solid rgba(255,255,255,0.2)">${hhEsc(f("cq_close"))}</div>` : ""}</div>` + body : "");
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    const q = (sel) => this.querySelectorAll(sel);
    const go = (answer) => {
      if (!r || s.busy) return; s.busy = true;
      const had = s.t; s.t = null; this._sig = ""; if (had) this._hass.callWS({ type: BOOST_WS, entry_id: this._config.entry_id, op: "cancel" }).catch(() => {});
      s.done = { key: r.key, name: r.name, text: answer === "confirmed" ? f("cq_counted", r.name, r.found.avg_w) : f("cq_not_done", r.name) };
      this._load({ key: r.key, answer });
    };
    q("[data-sensor-open]").forEach((el) => act(el, () => { this._sensorOpen = !this._sensorOpen; this._render(); }));
    q("[data-sensor-pick]").forEach((el) => act(el, () => { if (!r || s.busy) return; s.busy = true; this._sensorOpen = false; this._load({ op: "sensor_link", sensor: el.getAttribute("data-sensor-pick"), appliance: r.name }); }));
    q("[data-sensor-out]").forEach((el) => act(el, () => { const k = (s.links || []).find((x) => x.appliance === r.name); if (!r || s.busy || !k) return; s.busy = true; this._sensorOpen = false; this._load({ op: "sensor_link", sensor: k.sensor, appliance: "" }); }));
    q("details[data-more]").forEach((el) => el.addEventListener("toggle", () => { this._moreOpen = el.open; }));
    q("[data-other]").forEach((el) => act(el, () => { this._askOpen = true; (window.__cozifyDevAskOpen = window.__cozifyDevAskOpen || {})[r.key] = true; this._render(); }));
    this._mountAsk(r);
    q("[data-close]").forEach((el) => act(el, () => { try { window.dispatchEvent(new CustomEvent("cozify-sug-close")); } catch (err) { /* no events */ } }));
    q("[data-yes]").forEach((el) => act(el, () => go("confirmed")));
    q("[data-no]").forEach((el) => act(el, () => go("removed")));
    q("[data-test]").forEach((el) => act(el, () => { if (!r || s.busy) return; s.done = null; this._boost("start", r.key); }));
    q("[data-didit]").forEach((el) => act(el, () => this._boost("tap")));
    q("[data-stop]").forEach((el) => act(el, () => this._boost("stop")));
    q("[data-undo]").forEach((el) => act(el, () => { if (!dn || s.busy) return; s.busy = true; const key = dn.key; s.done = null; this._load({ key, answer: "proposed" }); }));
  }
}
if (!customElements.get(`${TYPE}-cooling-question-card`)) customElements.define(`${TYPE}-cooling-question-card`, CozifyCoolingQuestionCard);


// --- Your week in money: what it cost, what cost most, and a cheaper time of day ------------------------------------------
const EUROS_WS = `${DOMAIN}/energy_euros`;
class CozifyEurosCard extends HTMLElement {
  setConfig(config) { this._config = config; this._s = this._s || { d: null }; this._render(); }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first) this._load(); }
  getCardSize() { return 4; }
  async _load() {
    try { this._s.d = await this._hass.callWS({ type: EUROS_WS, entry_id: this._config.entry_id }); } catch (err) { this._s.d = null; }
    this._render();
  }
  _render() {
    if (!this._config) return;
    const d = this._s.d, L = this._config.labels || {}, rgb = "255,202,40";
    if (!d || !d.ready) { this.style.display = "none"; return; }
    this.style.display = "";
    const f = (k, ...a) => { let t = L[k] || k; a.forEach((x, i) => { t = t.replace(`{${i}}`, x); }); return t; };
    const money = (v) => moneyText(v, d.currency || "EUR");
    const before = d.before && d.before.cost, pct = before ? Math.round(100 * (d.week.cost - before) / before) : null;
    const trend = pct == null ? "" : `<div style="font-size:13px;opacity:.75">${hhEsc(f("vs", (pct > 0 ? "+" : "") + pct))}</div>`;
    const rows = (d.top || []).map((r) => `<div style="display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-top:1px solid rgba(255,255,255,0.07);font-size:15px"><div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${hhEsc(r.name)}${r.estimated ? ` <span style="font-size:12px;opacity:.6">${hhEsc(f("est"))}</span>` : ""}</div><div style="flex:none">${hhEsc(money(r.cost))}</div></div>`).join("");
    const tips = (d.tips || []).map((t) => `<div style="font-size:14px;line-height:1.4;padding:8px 0;border-top:1px solid rgba(255,255,255,0.07)">${hhEsc(f("tip", t.name, t.usual, t.best, t.saving_pct, money(t.per_year)))}</div>`).join("");
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:cash-multiple" style="color:rgb(${rgb});flex:none"></ha-icon><div style="flex:1;min-width:0">${this._config.folded ? "" : `<div style="font-size:17px;font-weight:500">${hhEsc(f("title"))}</div>`}<div style="font-size:13px;opacity:.7">${hhEsc(f("sub"))}</div></div></div>` +
      `<div style="margin-top:12px"><div style="font-size:12px;opacity:.7">${hhEsc(f("week"))}</div><div style="font-size:30px;font-weight:300;line-height:1.2">${d.estimated ? "≈ " : ""}${hhEsc(money(d.week.cost))}</div><div style="font-size:13px;opacity:.75">${hhEsc(f("kwh", Math.round(d.week.kwh)))}</div>${trend}</div>` +
      (rows ? `<div style="margin-top:14px"><div style="font-size:12px;opacity:.7;margin-bottom:2px">${hhEsc(f("top"))}</div>${rows}</div>` : "") +
      (tips ? `<div style="margin-top:14px"><div style="font-size:12px;opacity:.7;margin-bottom:2px">${hhEsc(f("tips"))}</div>${tips}</div>` : "") + `</ha-card>`;
  }
}
if (!customElements.get(`${TYPE}-euros-card`)) customElements.define(`${TYPE}-euros-card`, CozifyEurosCard);


// --- Devices found and what each is used for (no question) ----------------------------------------------------------
const PAIRING_WS = `${DOMAIN}/energy_pairing`;
class CozifyPairingCard extends HTMLElement {
  setConfig(config) { this._config = config; this._s = this._s || { d: null, open: false }; this._render(); }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first) this._load(); }
  getCardSize() { return 2; }
  async _load() {
    try { this._s.d = await this._hass.callWS({ type: PAIRING_WS, entry_id: this._config.entry_id }); } catch (err) { this._s.d = null; }
    this._render();
  }
  _render() {
    if (!this._config) return;
    const d = this._s.d, L = this._config.labels || {}, rgb = "77,182,172";
    if (!d || !d.found) { this.style.display = d ? "" : "none"; if (d) this.innerHTML = ""; return; }
    this.style.display = "";
    const f = (k, ...a) => { let t = L[k] || k; a.forEach((x, i) => { t = t.replace(`{${i}}`, x); }); return t; };
    const dot = (st) => st === "using" || st === "estimated" ? "129,199,132" : st === "learning" ? "255,202,40" : "144,164,174";
    const why = (r) => r.status === "using" ? f("using") : r.status === "estimated" ? f("estimated") : r.status === "learning" ? f("learning") : r.status === "mirror" ? f("mirror") : f("fast");
    const rows = this._s.open ? d.rows.map((r) => `<div style="display:flex;gap:10px;padding:9px 0;border-top:1px solid rgba(255,255,255,0.07)"><div style="flex:none;width:10px;height:10px;border-radius:50%;margin-top:5px;background:rgb(${dot(r.status)});box-shadow:0 0 8px rgba(${dot(r.status)},0.8)"></div>` +
      `<div style="flex:1;min-width:0"><div style="display:flex;justify-content:space-between;gap:8px;font-size:15px"><div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${hhEsc(r.name)}</div><div style="flex:none;opacity:.75">${hhEsc(f("w", r.watts))}</div></div>` +
      `<div style="font-size:13px;opacity:.7;line-height:1.35">${hhEsc(why(r))}</div>` +
      (r.status === "learning" ? `<div style="height:4px;border-radius:2px;background:rgba(255,255,255,0.1);margin-top:6px"><div style="height:4px;border-radius:2px;width:${Math.round(r.progress * 100)}%;background:rgb(${dot(r.status)})"></div></div>` : "") + `</div></div>`).join("") : "";
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:power-plug-outline" style="color:rgb(${rgb});flex:none"></ha-icon><div style="flex:1;min-width:0">${this._config.folded ? "" : `<div style="font-size:17px;font-weight:500">${hhEsc(f("title"))}</div>`}<div style="font-size:13px;opacity:.7">${hhEsc(f("sub"))}</div></div></div>` +
      `<div style="font-size:15px;margin-top:12px">${hhEsc(f("summary", d.found, d.using, d.learning))}</div>` + rows +
      `<div style="margin-top:12px"><div role="button" tabindex="0" data-tg style="display:inline-block;cursor:pointer;padding:9px 14px;border-radius:12px;font-size:14px;border:1px solid rgba(${rgb},0.3);background:rgba(255,255,255,0.04);color:var(--primary-text-color)">${hhEsc(f(this._s.open ? "hide" : "show"))}</div></div></ha-card>`;
    const go = () => { this._s.open = !this._s.open; this._render(); };
    this.querySelectorAll("[data-tg]").forEach((el) => { el.addEventListener("click", go); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } }); });
  }
}
if (!customElements.get(`${TYPE}-pairing-card`)) customElements.define(`${TYPE}-pairing-card`, CozifyPairingCard);

// --- What we already know about your home, and the always-on list (one card on Appliances) --------------------------
const DAYONE_WS = `${DOMAIN}/energy_dayone`;
const AO_KEY = "cozify_open_always_on";
const SUG_KEY = "cozify_open_suggestion";
const SUG_FLAG_SET = (key) => { try { sessionStorage.setItem(SUG_KEY, JSON.stringify({ key, at: Date.now() })); } catch (err) { /* private mode */ } };
const SUG_FLAG_GET = () => { try { const v = JSON.parse(sessionStorage.getItem(SUG_KEY) || "null"); sessionStorage.removeItem(SUG_KEY); return v && Date.now() - v.at < 60000 ? v.key : null; } catch (err) { return null; } };
const AO_FLAG_SET = () => { try { sessionStorage.setItem(AO_KEY, String(Date.now())); } catch (err) { /* private mode */ } };
const AO_FLAG_GET = () => { try { const v = Number(sessionStorage.getItem(AO_KEY)); if (v) sessionStorage.removeItem(AO_KEY); return v > 0 && Date.now() - v < 60000; } catch (err) { return false; } };
const SHARE_WS = `${DOMAIN}/energy_share`;
class CozifyDayOneCard extends HTMLElement {
  setConfig(config) { this._config = config; this._s = this._s || { data: null, share: null, showShare: false, open: false, adding: false, name: "", watts: "", busy: false, edit: {} }; this._render(); }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first) this._load("state"); }
  getCardSize() { return 4; }
  async _load(op, extra) {
    const s = this._s;
    try { s.data = await this._hass.callWS({ type: DAYONE_WS, entry_id: this._config.entry_id, op, ...(extra || {}) }); s.err = false; }
    catch (err) { s.err = true; }
    s.busy = false;
    if (op === "state" && !s.err && AO_FLAG_GET()) s.open = true, s.scroll = true;     // the next-step button on Teach asked for the list
    this._render();
  }
  _reveal() {
    // opens the fold this card sits in (it can be inside the stack of a fold card) and brings the list into view
    let n = this;
    for (let i = 0; i < 12 && n; i++) {
      const r = n.getRootNode && n.getRootNode();
      n = r && r.host;
      if (n && typeof n.open === "function") { n.open(); break; }
    }
    const t = this.querySelector("[data-ao-list]") || this;
    if (t.scrollIntoView) t.scrollIntoView({ block: "start", behavior: "smooth" });
  }
  async _loadShare() {
    try { this._s.share = await this._hass.callWS({ type: SHARE_WS, entry_id: this._config.entry_id }); } catch (err) { this._s.share = null; }
    this._render();
  }
  _go(path) {
    const parts = location.pathname.split("/"); parts[parts.length - 1] = path;
    history.pushState(null, "", parts.join("/")); window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }
  _render() {
    if (!this._config) return;
    const L = this._config.labels || {}, s = this._s, d = s.data, pic = d && d.picture, ao = d && d.always_on;
    const rgb = "100,181,246", f = (k, ...a) => { let t = L[k] || k; a.forEach((x, i) => { t = t.replace(`{${i}}`, x); }); return t; };
    if (!d) { this.style.display = s.err ? "none" : ""; if (!s.err) this.innerHTML = ""; return; }
    this.style.display = "";
    const num = (n) => String(n).replace(".", this._config.comma || ".");
    const money = (v, cur) => moneyText(v, cur || "EUR", 0);
    const tile = (label, value, sub, c) => `<div style="padding:12px 14px;border-radius:16px;border:1px solid rgba(${c},0.35);background:var(--ha-card-background, var(--card-background-color));min-width:0">` +
      `<div style="font-size:12px;opacity:.75">${hhEsc(label)}</div><div style="font-size:22px;font-weight:300;line-height:1.25;margin:2px 0">${hhEsc(value)}</div>` +
      `<div style="font-size:12px;opacity:.7">${hhEsc(sub || "")}</div></div>`;
    const chip = (attr, label, strong, c = rgb) => `<div role="button" tabindex="0" ${attr} style="display:inline-block;cursor:pointer;padding:9px 14px;border-radius:12px;font-size:14px;min-height:22px;border:1px solid rgba(${c},${strong ? 0.95 : 0.3});background:rgba(255,255,255,0.04);color:var(--primary-text-color)">${hhEsc(label)}</div>`;
    let tiles = "";
    if (!pic || !pic.ready) tiles = `<div style="font-size:14px;opacity:.8;padding:6px 0">${hhEsc(f("learning"))}</div>`;
    else {
      const a = pic.always_on, car = pic.car, hv = pic.heavy_days, id = pic.identified;
      const aSub = a ? (a.cost_year != null ? f("always_cost", num(a.kwh_year), money(a.cost_year, a.currency)) : f("always_year", num(a.kwh_year))) : "";
      const cValue = !car || car.share == null ? f("car_none") : car.estimated ? f("car_atleast", Math.round(car.share * 100)) : f("car_pct", Math.round(car.share * 100));
      tiles = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:12px">` +
        (a ? tile(f("always"), f("always_w", a.watts), aSub + (a.estimated ? " · " + f("est") : ""), "255,202,40") : "") +
        tile(f("car"), cValue, car && car.estimated && car.share != null ? f("est") : "", "77,182,172") +
        (hv ? tile(f("heavy"), f("heavy_val", hv.days, hv.of), "", "255,112,67") : "") +
        (id ? tile(f("ident"), f("ident_val", Math.round(((pic.progress && pic.progress.total != null) ? pic.progress.total : id.share) * 100)), "", "129,199,132") : "") + `</div>`;
      const step = pic.next;
      tiles += `<div style="margin-top:14px;display:flex;align-items:center;gap:10px;flex-wrap:wrap"><div style="font-size:12px;opacity:.7;width:100%">${hhEsc(f("next"))}</div>` +
        chip(step === "always_on" ? "data-show" : step === "teach" || step === "turnon" ? "data-teach" : "", f("step_" + step) + (pic.next_gain != null ? " · " + f("gain", num(pic.next_gain)) : ""), step === "always_on" || step === "teach" || step === "turnon") + `</div>`;
    }
    let list = "";
    if (s.open && ao) {
      const bk = ao.booking || {}, allRows = ao.rows || [], cut = s.allRows || ao.shown == null ? allRows.length : Math.min(ao.shown, allRows.length), rows = allRows.slice(0, cut);
      // the short view first: what is still only proposed, grouped by kind (six Wi-Fi nodes are one line), one tap to confirm all of it;
      // the single rows, with their own watts, confirm and remove, are behind "Show details"
      const todo = allRows.filter((r) => r.state !== "confirmed" && r.source !== "owner" && !r.new), done = allRows.filter((r) => r.state === "confirmed" || r.source === "owner");
      const kinds = new Map(); todo.forEach((r) => { const k = r.found ? r.key : (r.label || r.name); if (!kinds.has(k)) kinds.set(k, []); kinds.get(k).push(r); });
      const sumW = todo.reduce((a, r) => a + (r.watts || 0), 0), floorW = ao.floor_w != null ? ao.floor_w : null;
      const foundText = (r) => { const fd = r.found; if (!fd) return ""; return f("ao_found", num(fd.avg_w), fd.on_min, fd.period_min) + (fd.maker_w ? ", " + f("ao_found_maker", fd.maker_w) : "") + ". " + f(fd.sure === "fits" ? "ao_fits" : "ao_poss"); };
      const brief = !s.details ? (kinds.size ? [...kinds].map(([k, rs]) => `<div style="display:flex;align-items:baseline;gap:8px;padding:8px 0;border-top:1px solid rgba(255,255,255,0.06)"><div style="flex:1;min-width:0"><div style="font-size:15px">${hhEsc(rs.length > 1 ? k + " (" + rs.length + ")" : rs[0].name)}</div>` +
        (rs.length === 1 && rs[0].found ? `<div style="font-size:12px;opacity:.7;line-height:1.4">${hhEsc(foundText(rs[0]))}</div>` : "") +
        (rs.length > 1 ? `<div style="font-size:12px;opacity:.65;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${hhEsc(rs.slice(0, 4).map((r) => r.name).join(", ") + (rs.length > 4 ? ", …" : ""))}</div>` : "") +
        `</div><div style="font-size:14px;white-space:nowrap">${hhEsc(num(Math.round(rs.reduce((a, r) => a + (r.watts || 0), 0))))} W</div></div>`).join("") +
        `<div style="font-size:13px;opacity:.75;margin:8px 0">${hhEsc(f("ao_preview", num(Math.round(floorW != null ? Math.min(sumW + (bk.explained_w || 0), floorW) : sumW)), num(Math.round(floorW != null ? floorW : sumW))))}</div>` +
        `<div style="display:flex;gap:8px;flex-wrap:wrap">${chip("data-okall", f("ao_all"), true, "129,199,132")}${chip("data-details", f("ao_details"), false)}</div>`
        : (done.length ? `<div style="font-size:14px;opacity:.7;margin-bottom:8px">${hhEsc(f("ao_confirmed"))}: ${done.length}</div>` : `<div style="font-size:14px;opacity:.7">${hhEsc(f("ao_none"))}</div>`) + `<div style="margin-top:8px">${chip("data-details", f("ao_details"), false)}</div>`) : "";
      list = `<div data-ao-list style="margin-top:16px;border-top:1px solid rgba(255,255,255,0.1);padding-top:14px;scroll-margin-top:70px"><div style="font-size:16px;font-weight:500">${hhEsc(f("ao_title"))}</div>` +
        `<div style="font-size:13px;opacity:.7;margin:2px 0 10px">${hhEsc(f(s.details ? "ao_sub" : "ao_sub_short"))}</div>` +
        (ao.floor_w != null ? `<div style="font-size:13px;margin-bottom:10px">${hhEsc(f("ao_explained", num(Math.round(bk.explained_w || 0)), num(Math.round(ao.floor_w))))} · ${hhEsc(f("ao_left", num(Math.round(bk.unexplained_w == null ? ao.floor_w : bk.unexplained_w))))}</div>` : "") +
        (bk.over_floor ? `<div style="font-size:13px;color:#ffb74d;margin-bottom:10px">${hhEsc(f("ao_over"))}</div>` : "") +
        brief +
        (!s.details ? "" : rows.length ? rows.map((r) => `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:8px 0;border-top:1px solid rgba(255,255,255,0.06)"><div style="flex:1;min-width:140px"><div style="font-size:15px">${hhEsc(r.name)}</div>` +
          `<div style="font-size:12px;opacity:.65">${hhEsc(r.found ? foundText(r) : r.state === "confirmed" ? f("ao_confirmed") : (r.low != null ? f("ao_typical", r.watts) : ""))}</div></div>` +
          `<input data-w="${hhEsc(r.key)}" inputmode="numeric" value="${hhEsc(s.edit[r.key] != null ? s.edit[r.key] : Math.round(r.watts || 0))}" style="width:64px;box-sizing:border-box;padding:8px;border-radius:10px;border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px;text-align:right"><span style="font-size:13px;opacity:.7">W</span>` +
          chip(`data-ok="${hhEsc(r.key)}"`, f("ao_confirm"), r.state !== "confirmed", "129,199,132") + chip(`data-rm="${hhEsc(r.key)}"`, f("ao_remove"), false, "239,154,154") + `</div>`).join("")
          : `<div style="font-size:14px;opacity:.7">${hhEsc(f("ao_none"))}</div>`) +
        (s.details ? `<div style="margin-top:10px">${chip("data-nodetails", f("ao_nodetails"), false)}</div>` : "") +
        (s.details && allRows.length > cut ? `<div style="margin-top:10px">${chip("data-more", f("ao_more", allRows.length - cut), false)}</div>` : s.allRows && ao.shown != null && allRows.length > ao.shown ? `<div style="margin-top:10px">${chip("data-fewer", f("ao_fewer"), false)}</div>` : "") +
        (s.details && s.adding ? `<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><input data-f="name" placeholder="${hhEsc(f("ao_name"))}" maxlength="40" value="${hhEsc(s.name)}" style="flex:2;min-width:150px;box-sizing:border-box;padding:10px 12px;border-radius:12px;border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px">` +
          `<input data-f="watts" inputmode="numeric" placeholder="${hhEsc(f("ao_watts"))}" value="${hhEsc(s.watts)}" style="flex:1;min-width:110px;box-sizing:border-box;padding:10px 12px;border-radius:12px;border:1px solid rgba(${rgb},0.4);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px">` +
          chip("data-save", f("ao_save"), true) + chip("data-cancel", f("ao_cancel"), false) + `</div>`
          : s.details ? `<div style="margin-top:12px">${chip("data-add", f("ao_add"), false)}</div>` : "") + `</div>`;
    }
    let shareBox = "";
    if (s.showShare && s.share) {
      const sh = s.share;
      shareBox = `<div style="margin-top:14px;border-top:1px solid rgba(255,255,255,0.1);padding-top:12px"><div style="font-size:16px;font-weight:500">${hhEsc(f("sh_title"))}</div>` +
        `<div style="font-size:13px;opacity:.75;margin:4px 0">${hhEsc(sh.enabled ? f("sh_on") : f("sh_off"))}</div><div style="font-size:13px;opacity:.75;margin-bottom:6px">${hhEsc(f("sh_note"))}</div>` +
        `<div style="font-size:14px;margin-bottom:6px">${hhEsc(sh.count ? f("sh_count", sh.count) : f("sh_none"))}</div>` +
        (sh.preview ? `<ul style="margin:0 0 6px;padding-left:20px;font-size:14px;line-height:1.5">${String(sh.preview).split("\n").filter(Boolean).map((x) => `<li>${hhEsc(x)}</li>`).join("")}</ul>` : "") +
        ((sh.models_left_out || []).length ? `<div style="font-size:13px;opacity:.75;margin:8px 0 2px">${hhEsc(f("sh_left"))}</div><ul style="margin:0 0 6px;padding-left:20px;font-size:13px;line-height:1.5;opacity:.85">${sh.models_left_out.map((x) => `<li>${hhEsc(x.name + ": " + f("sh_why_" + x.why))}</li>`).join("")}</ul>` : "") +
        `<details style="margin-top:6px"><summary style="cursor:pointer;font-size:13px;opacity:.75;min-height:32px">${hhEsc(f("sh_raw"))}</summary>` +
        `<pre style="margin:6px 0 0;padding:10px;border-radius:12px;background:rgba(255,255,255,0.05);font-size:12px;white-space:pre-wrap;word-break:break-all;max-height:260px;overflow:auto">${hhEsc(JSON.stringify(sh.file, null, 1))}</pre></details></div>`;
    }
    const shareChip = `<div style="margin-top:10px">${chip(s.showShare ? "data-shhide" : "data-shsee", f(s.showShare ? "sh_hide" : "sh_see"), false)}</div>`;
    const keep = focusedField(this);
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:home-search-outline" style="color:rgb(${rgb});flex:none"></ha-icon><div style="flex:1;min-width:0">${this._config.folded ? "" : `<div style="font-size:17px;font-weight:500">${hhEsc(f("title"))}</div>`}` +
      `<div style="font-size:13px;opacity:.7">${hhEsc(f("sub"))}</div></div></div>` + tiles +
      (ao && !s.open ? `<div style="margin-top:12px">${chip("data-show", f("ao_show"), false)}</div>` : s.open ? `<div style="margin-top:10px">${chip("data-hide", f("ao_hide"), false)}</div>` : "") + list + (s.open && s.details ? shareChip + shareBox : "") + `</ha-card>`;       // what is shared is explained at the bottom of the detailed view, not next to "Confirm all"
    const q = (sel) => this.querySelectorAll(sel);
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    const set = (key, answer, watts) => { s.busy = true; this._load("always_on_set", { key, answer, ...(watts != null && watts !== "" ? { watts: Number(watts) } : {}) }); };
    q("[data-show]").forEach((el) => act(el, () => { s.open = true; s.scroll = true; this._render(); }));
    if (s.scroll && s.open) { s.scroll = false; setTimeout(() => this._reveal(), 0); }
    q("[data-shsee]").forEach((el) => act(el, () => { s.showShare = true; this._loadShare(); }));
    q("[data-shhide]").forEach((el) => act(el, () => { s.showShare = false; this._render(); }));
    q("[data-hide]").forEach((el) => act(el, () => { s.open = false; this._render(); }));
    q("[data-teach]").forEach((el) => act(el, () => this._go("teach")));
    q("[data-w]").forEach((el) => el.addEventListener("input", () => { s.edit[el.getAttribute("data-w")] = el.value; }));
    q("[data-ok]").forEach((el) => act(el, () => { const k = el.getAttribute("data-ok"); const r = (ao.rows || []).find((x) => x.key === k); set(k, "confirmed", s.edit[k] != null ? s.edit[k] : r && r.watts); }));
    q("[data-rm]").forEach((el) => act(el, () => set(el.getAttribute("data-rm"), "removed")));
    q("[data-okall]").forEach((el) => act(el, () => { s.busy = true; this._load("always_on_set", { keys: (ao.rows || []).filter((r) => r.state !== "confirmed" && r.source !== "owner" && !r.new).map((r) => r.key) }); }));
    q("[data-details]").forEach((el) => act(el, () => { s.details = true; this._render(); }));
    q("[data-nodetails]").forEach((el) => act(el, () => { s.details = false; this._render(); }));
    q("[data-more]").forEach((el) => act(el, () => { s.allRows = true; this._render(); }));
    q("[data-fewer]").forEach((el) => act(el, () => { s.allRows = false; this._render(); }));
    q("[data-add]").forEach((el) => act(el, () => { s.adding = true; this._render(); }));
    q("[data-cancel]").forEach((el) => act(el, () => { s.adding = false; s.name = ""; s.watts = ""; this._render(); }));
    q("[data-f]").forEach((el) => el.addEventListener("input", () => { s[el.getAttribute("data-f")] = el.value; }));
    q("[data-save]").forEach((el) => act(el, () => {
      const name = (s.name || "").trim(); if (!name) return;
      const key = "own:" + name.toLowerCase().replace(/[^a-z0-9]+/g, "_") + ":" + Date.now().toString(36);
      s.adding = false; const w = s.watts; s.name = ""; s.watts = "";
      s.busy = true; this._load("always_on_set", { key, answer: "confirmed", name, own: true, ...(w !== "" && w != null ? { watts: Number(w) } : {}) });
    }));
    refocusField(this, keep);
  }
}
if (!customElements.get(`${TYPE}-dayone-card`)) customElements.define(`${TYPE}-dayone-card`, CozifyDayOneCard);

// The progress meter: how much of the home's energy is identified, in three parts, and the one next step with its gain.
// Compact (a row on Appliances) shows only the bar; at the top of Teach it also shows the step and a button that goes there.
class CozifyProgressCard extends HTMLElement {
  setConfig(config) { this._config = config; this._s = this._s || { data: null, err: false }; this._render(); }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first) this._load(); }
  getCardSize() { return this._config && this._config.compact ? 1 : 2; }
  async _load() {
    try { this._s.data = await this._hass.callWS({ type: DAYONE_WS, entry_id: this._config.entry_id, op: "state" }); this._s.err = false; }
    catch (err) { this._s.err = true; }
    try { const t = await this._hass.callWS({ type: BOOST_WS, entry_id: this._config.entry_id, op: "state" }); this._s.test = t && ["waiting", "ready", "watching", "holding"].includes(t.state) ? t : null; }
    catch (err) { this._s.test = null; }
    this._render();
  }
  _go(path) {
    const parts = location.pathname.split("/"); parts[parts.length - 1] = path;
    history.pushState(null, "", parts.join("/")); window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }
  _render() {
    if (!this._config) return;
    const L = this._config.labels || {}, d = this._s.data, pic = d && d.picture, pg = pic && pic.progress;
    const f = (k, ...a) => { let t = L[k] || k; a.forEach((x, i) => { t = t.replace(`{${i}}`, x); }); return t; };
    if (!d) { this.style.display = this._s.err ? "none" : ""; if (!this._s.err) this.innerHTML = ""; return; }
    this.style.display = "";
    const num = (n) => String(n).replace(".", this._config.comma || ".");
    const COL = { measured: "77,182,172", recognised: "129,199,132", always_on: "255,202,40" };
    // the three parts are rounded so that they add up to the total shown (largest remainder)
    const pct = (() => {
      if (!pg) return {};
      const keys = ["measured", "recognised", "always_on"], tot = Math.round(pg.total * 100), raw = keys.map((k) => pg[k] * 100), fl = raw.map(Math.floor);
      let left = tot - fl.reduce((x, y) => x + y, 0);
      raw.map((v, i) => [v - fl[i], i]).sort((x, y) => y[0] - x[0]).forEach(([, i]) => { if (left > 0) { fl[i] += 1; left -= 1; } });
      return Object.fromEntries(keys.map((k, i) => [k, Math.max(0, fl[i])]));
    })();
    const head = pg ? f("title", Math.round(pg.total * 100)) : f("learning");
    const bar = pg ? `<div style="display:flex;height:10px;border-radius:6px;overflow:hidden;background:rgba(255,255,255,0.08);margin-top:8px" role="img" aria-label="${hhEsc(head)}">` +
      ["measured", "recognised", "always_on"].map((k) => `<div style="width:${(pg[k] * 100).toFixed(1)}%;background:rgb(${COL[k]})"></div>`).join("") + `</div>` : "";
    const legend = pg && !this._config.compact ? `<div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:8px;font-size:12px;opacity:.8">` +
      [["measured", "measured"], ["recognised", "recognised"], ["always_on", "always"]].map(([k, lk]) =>
        `<span><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:rgb(${COL[k]});margin-right:5px"></span>${hhEsc(f(lk))} ${pct[k]} %</span>`).join("") + `</div>` : "";
    let step = pic && pic.ready && pic.next;
    // a small load the meter shows that may be a fridge or a freezer is a suggestion: its card is under its tile on Appliances. Here it is only the next step
    // (when it is worth more than the step that would be shown, by gain as always), or one line while its test runs.
    const rows = ((d.always_on && d.always_on.rows) || []).filter((r) => r.source === "meter" && r.found && r.state === "proposed");
    const sug = rows.find((r) => r.new) || rows[0], test = this._s.test, gainS = sug && sug.watts ? sug.watts * 24 / 1000 : 0;      // one the owner announced by name comes first
    let line = null, flag = null;
    if (test && test.name) { line = f("step_test", test.name); flag = test.key; }
    else if (sug && (sug.new || (pic && pic.next_gain != null ? pic.next_gain <= gainS : step !== "always_on"))) {
      line = (sug.new ? f("step_check_new", sug.name) : f("step_check", sug.name, f("cq_kt_" + sug.found.kind) === "cq_kt_" + sug.found.kind ? "" : f("cq_kt_" + sug.found.kind))) + (rows.length > 1 ? " " + f("step_check_more", rows.length - 1) : ""); flag = sug.key;
    }
    if (line) step = "suggestion";
    const goes = step === "always_on" || step === "suggestion" ? "appliances" : step === "teach" || step === "turnon" ? "teach" : "";
    const next = step && !this._config.compact ? `<div style="margin-top:12px;font-size:12px;opacity:.7">${hhEsc(f("next"))}</div><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:4px">` +
      `<div style="font-size:14px;flex:1;min-width:160px">${hhEsc(line || f("step_" + step))}${!line && pic.next_gain != null ? ` <span style="opacity:.7">· ${hhEsc(f("gain", num(pic.next_gain)))}</span>` : ""}</div>` +
      (goes ? `<div role="button" tabindex="0" data-go="${goes}" style="cursor:pointer;padding:9px 16px;border-radius:12px;font-size:14px;min-height:22px;border:1px solid rgba(100,181,246,0.95);background:rgba(255,255,255,0.04);color:var(--primary-text-color)">${hhEsc(f("go"))}</div>` : "") + `</div>` : "";
    this.innerHTML = `<ha-card style="padding:14px 16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">` +
      `<div style="display:flex;align-items:center;gap:10px"><ha-icon icon="mdi:progress-check" style="color:rgb(129,199,132);flex:none"></ha-icon>` +
      `<div style="flex:1;min-width:0"><div style="font-size:${this._config.compact ? 15 : 17}px;font-weight:500">${hhEsc(head)}</div>` +
      (pg ? "" : `<div style="font-size:12px;opacity:.7">${hhEsc(f("learning_sub"))}</div>`) + `</div></div>` + bar + legend + next + `</ha-card>`;
    this.querySelectorAll("[data-go]").forEach((el) => { const go = () => { if (step === "always_on") AO_FLAG_SET(); if (step === "suggestion") SUG_FLAG_SET(flag); this._go(el.getAttribute("data-go")); }; el.addEventListener("click", go); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } }); });
  }
}
if (!customElements.get(`${TYPE}-progress-card`)) customElements.define(`${TYPE}-progress-card`, CozifyProgressCard);


// --- Teach: the one question that matters most, with the best names as buttons ----------------------------------
class CozifyFirstQuestionCard extends HTMLElement {
  setConfig(config) { this._c = config; this._s = this._s || { want: null }; }
  getCardSize() { return 3; }
  set hass(hass) { this._hass = hass; if (this._c) this._paint(); }
  _choose(un) {
    const events = (un && un.attributes.events) || [], byId = new Map(events.map((e) => [e.id, e]));
    const groups = (un && un.attributes.groups) || events.map((e) => ({ n: 1, ids: [e.id], rep: e.id }));
    // the question worth most: not a watched one; the most energy (how many times x how big x how long)
    let best = null, bestV = -1;
    groups.forEach((g) => {
      const rep = byId.get(g.rep); if (!rep || rep.watching) return;
      const v = (g.n || 1) * (g.power_typ || rep.power_w || 0) * (g.dur_typ || (rep.end - rep.start) || 60);
      if (v > bestV) { best = { g, rep }; bestV = v; }
    });
    return best;
  }
  _paint() {
    const h = this._hass, c = this._c, L = c.labels, un = h.states[c.entities.unknown], pick = h.states[c.entities.pick];
    if (!un) { this.style.display = "none"; return; }
    this.style.display = "";
    // with the list of unnamed groups directly below, the list (and its panel) is the question: this card is then only the AI box
    // about the home, and the calm sentence only when there is truly nothing unnamed
    const waiting = c.listBelow && (((un.attributes && un.attributes.events) || []).length > 0);
    const best = c.listBelow ? null : this._choose(un), lang = c.lang || "en";
    const options = (pick && pick.attributes.options) || [];
    const f = (k, ...a) => { let t = L[k] || k; a.forEach((x, i) => { t = t.replace(`{${i}}`, x); }); return t; };
    let html, bottom = "";
    const said = !c.listBelow && pick && pick.attributes.undo && pick.attributes.result && pick.attributes.result.teach && pick.attributes.result.kind === "name" ? teachLine(L, lang, pick.attributes.result.teach) : "";
    const note = said ? `<div style="font-size:13px;line-height:1.45;margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid rgba(255,255,255,0.12)">${hhEsc(said)} <span role="button" tabindex="0" data-undo style="text-decoration:underline;cursor:pointer;white-space:nowrap;display:inline-block;padding:8px 6px;margin:-8px 0">${hhEsc(L.undo)}</span></div>` : "";
    if (waiting) {
      html = "";
    } else if (!best) {
      html = `<div style="display:flex;align-items:center;gap:12px"><ha-icon icon="mdi:check-circle-outline" style="color:var(--secondary-text-color);flex:none"></ha-icon><div style="font-size:15px;line-height:1.4">${hhEsc(L.calm)}</div></div>`;
    } else {
      const { g, rep } = best, n = g.n || 1;
      const opt = n >= 2 ? options.find((o) => String(o).startsWith("G#" + g.rep + " ")) : options.find((o) => String(o).startsWith("#" + rep.id + " "));
      // the picked event is this one: the naming buttons below act on it
      if (opt && pick && pick.state !== opt && this._s.want !== opt + "|" + pick.state) { this._s.want = opt + "|" + pick.state; h.callService("select", "select_option", { entity_id: c.entities.pick, option: opt }); }
      const w = n >= 2 ? (g.power_typ || rep.power_w) : rep.power_w;
      const lsec = lenSecs((n >= 2 ? (g.dur_typ || g.dur_max) : (rep.end || rep.start) - rep.start) || 60);
      const first = new Date((n >= 2 ? g.first : rep.start) * 1000);
      const when = n >= 2 ? f("times", n, shortDate(first, lang)) : f("once", shortDate(new Date(rep.start * 1000), lang, true));
      const names = ((pick && pick.attributes.choices) || []).slice(0, 3).map((n) => displayName(n, n));
      const choice = (i) => (c.entities.choices || [])[i];
      html = `<div style="font-size:17px;font-weight:500">${hhEsc(L.title)}</div>` +
        `<div style="font-size:15px;margin-top:6px;line-height:1.4">${hhEsc(L[sizeKey(w).replace("fq_", "")])}, ${hhEsc(lsec < 120 ? f("sec", lsec) : f("min", Math.round(lsec / 60)))}, ${hhEsc(when)}</div>` +
        `<div style="font-size:12px;opacity:.65;margin-top:2px">${hhEsc(powerText(w, c.dec) + (() => { const pw = phaseWords({ fqPh1: T(lang, "fq_ph1"), fqPhN: T(lang, "fq_phN"), fqPh3: T(lang, "fq_ph3"), phAnd: T(lang, "ph_and") }, (n >= 2 ? g.lines : rep.lines) || rep.lines); return pw ? " · " + pw : ""; })())}</div>` +
        (names.length ? `<div style="font-size:12px;opacity:.7;margin:14px 0 6px">${hhEsc(L.names)}</div><div style="display:flex;flex-direction:column;gap:8px">` +
          names.map((nm, i) => `<div role="button" tabindex="0" data-choice="${i}" style="${BTN}">${hhEsc(nm)}</div>`).join("") + `</div>` : "") +
        `<div role="button" tabindex="0" data-watch style="${BTN};margin-top:8px;opacity:.85"><span>${hhEsc(L.dont)}</span><span style="opacity:.6;font-size:12px;margin-left:8px">${hhEsc(L.dont_d)}</span></div>`;
      const more = ((un.attributes.questions != null ? un.attributes.questions : 1) - 1);
      if (more > 0) bottom = `<div style="font-size:12px;opacity:.65;margin-top:10px">${hhEsc(more === 1 ? L.more_q1 : f("more_q", more))}</div>`;
    }
    html = c.listBelow ? html : note + html;
    // the question is one card, and the AI field belongs to it: under "I don't know", behind a thin line. Without a question
    // (calm) the AI stands alone below the card and is about the home in general. The AI element is kept across redraws, so the
    // typed text and the focus stay.
    if (!this._frame) {
      this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));"><div data-top></div><div data-in></div><div data-bot></div></ha-card><div data-alone style="margin-top:12px"></div>`;
      this._frame = { top: this.querySelector("[data-top]"), inn: this.querySelector("[data-in]"), bot: this.querySelector("[data-bot]"), alone: this.querySelector("[data-alone]") };
    }
    if (c.ai) {
      if (!this._ai) { this._ai = document.createElement(`${TYPE}-ai-help-card`); this._ai.setConfig(c.ai); }
      const home = !best, target = home ? this._frame.alone : this._frame.inn;
      if (this._ai.parentNode !== target) target.append(this._ai);
      this._ai.mode = home ? "home" : "question";
      this._ai.hass = h;
    }
    // one AI box on the page: while a group's panel is open (it has its own box, saying what it is about) the general one is not drawn
    const panelOpen = !!(c.listBelow && pick && pick.state && !["–", "unavailable", "unknown"].includes(pick.state));
    this._frame.alone.hidden = !c.ai || !!best || panelOpen;
    this.querySelector("ha-card").style.display = html ? "" : "none";      // not the hidden attribute: ha-card sets its own display and would stay drawn as an empty bar
    const key = (html + "|" + bottom).replace(/\s+/g, " ");
    if (key === this._last) return;
    this._last = key;
    this._frame.top.innerHTML = html; this._frame.bot.innerHTML = bottom;
    const press = (id) => id && this._hass.callService("button", "press", { entity_id: id });
    const act = (el, fn) => { el.addEventListener("click", fn); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } }); };
    this.querySelectorAll("[data-choice]").forEach((el) => act(el, () => press((c.entities.choices || [])[Number(el.getAttribute("data-choice"))])));
    this.querySelectorAll("[data-watch]").forEach((el) => act(el, () => press(c.entities.watch)));
    this.querySelectorAll("[data-undo]").forEach((el) => act(el, () => press(c.entities.undo)));
  }
}
const BTN = "cursor:pointer;padding:11px 14px;border-radius:12px;font-size:15px;min-height:22px;display:flex;align-items:center;border:1px solid rgba(255,255,255,0.16);background:rgba(255,255,255,0.04);color:var(--primary-text-color)";
if (!customElements.get(`${TYPE}-first-card`)) customElements.define(`${TYPE}-first-card`, CozifyFirstQuestionCard);

// The last teachings: when, what, how many events, because of what, and Undo for exactly those events.
const TEACH_WS = `${DOMAIN}/energy_teachings`;
class CozifyTeachingsCard extends HTMLElement {
  setConfig(config) { this._c = config; }
  getCardSize() { return 3; }
  set hass(hass) {
    this._hass = hass;
    const st = hass.states[(this._c.entities || {}).pick], sig = st ? JSON.stringify(st.attributes.result || null) : "";
    if (!this._loaded || sig !== this._sig) { this._loaded = true; this._sig = sig; this._load(); }
  }
  async _load(op, id) {
    if (this._busy) return;
    this._busy = true;
    try {
      const r = await this._hass.callWS({ type: TEACH_WS, entry_id: this._c.entry_id, ...(op ? { op, teaching: id } : {}) });
      this._items = r.items || [];
    } catch (err) { this._items = this._items || []; }
    this._busy = false;
    this._paint();
  }
  _paint() {
    const L = this._c.labels, lang = this._c.lang || "en", items = this._items || [];
    const rows = items.filter((t) => !t.undone && t.n > 0).map((t) => {          // only what can still be taken back: nothing left to undo is not listed
      const when = shortDate(new Date(t.at * 1000), lang, true), count = (t.n === 1 ? L.events1 : L.events.replace("{0}", t.n));
      const why = L["why_" + (t.source === "recognised automatically" ? "auto" : t.source)] || "";
      return `<div style="display:flex;gap:10px;align-items:center;justify-content:space-between;padding:10px 0;border-top:1px solid rgba(255,255,255,0.08)${t.undone ? ";opacity:.55" : ""}">` +
        `<div style="min-width:0"><div style="font-size:15px;font-weight:500;overflow-wrap:anywhere">${hhEsc(t.name)} · ${hhEsc(count)}</div>` +
        `<div style="font-size:12px;opacity:.7;line-height:1.4">${hhEsc(teachTimes(t, lang))} · ${hhEsc(why)} · ${hhEsc(when)}</div></div>` +
        (t.can_undo ? `<div role="button" tabindex="0" data-undo="${t.id}" style="${BTN};flex:none;margin:0">${hhEsc(L.undo)}</div>` : `<div style="font-size:12px;opacity:.7;flex:none">${hhEsc(L.undone)}</div>`) + `</div>`;
    }).join("");
    const html = (this._c.inFold ? "" : `<div style="font-size:15px;font-weight:500">${hhEsc(L.recent)}</div><div style="font-size:12px;opacity:.7;margin:2px 0 6px">${hhEsc(L.recent_d)}</div>`) +
      (rows || `<div style="font-size:13px;opacity:.7;padding:6px 0">${hhEsc(L.recent_none)}</div>`);
    if (html === this._last) return;
    this._last = html;
    this.innerHTML = `<ha-card style="padding:16px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">${html}</ha-card>`;
    this.querySelectorAll("[data-undo]").forEach((el) => {
      const go = () => this._load("undo", Number(el.getAttribute("data-undo")));
      el.addEventListener("click", go); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } });
    });
  }
}
if (!customElements.get(`${TYPE}-teachings-card`)) customElements.define(`${TYPE}-teachings-card`, CozifyTeachingsCard);

// Edit one appliance: save its name (a name another appliance has asks first whether it is the same one), or delete it. What is saved is
// said in one line right here with Undo, and is also a line in the recent teachings.
function editLabels(l) { return Object.fromEntries(["save", "saved", "delete", "same_q", "same_yes", "no", "del_q", "ev0", "ev1", "evn", "pat0", "pat1", "patn", "del_yes", "cancel", "renamed", "deleted", "undo", "undone", "ph_make", "ph_model", "f_name", "f_type", "f_type_custom", "f_make", "f_model"].map((k) => [k, T(l, "ed_" + k)])); }
const MANAGE_WS = `${DOMAIN}/energy_manage`;
const EDIT_LAST = {};                                   // what was last saved or deleted, per entry: the "result" card shows it, also when the appliance is gone
class CozifyEditCard extends HTMLElement {
  setConfig(config) { this._c = config; if (config.role !== "result" && !this._host) { this.innerHTML = `<ha-card style="padding:0 14px 4px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));" data-shell><div data-fields></div><div data-actions></div></ha-card>`; this._host = this.querySelector("[data-fields]"); this._out = this.querySelector("[data-actions]"); this._shell = this.querySelector("[data-shell]"); } this._s = this._s || { mode: "idle", prev: null, name: null }; this._result = config.role === "result"; if (!this._on) { this._on = () => { if (!this._result && this._s.name) this._preview(); this._paint(); }; window.addEventListener("cozify-edit-result", this._on); } }
  disconnectedCallback() { if (this._on) { window.removeEventListener("cozify-edit-result", this._on); this._on = null; } }
  getCardSize() { return 1; }
  set hass(hass) {
    this._hass = hass;
    const pick = (hass.states[(this._c.entities || {}).pick] || {}).state, name = pick && pick !== "–" ? pick : null;
    if (this._result) {                                 // another appliance picked: the line about the last change is old news
      const last = EDIT_LAST[this._c.entry_id];
      if (last && name && !last.names.includes(name) && last.seenPick !== name) { delete EDIT_LAST[this._c.entry_id]; }
      else if (last && !last.seenPick) last.seenPick = name || "";
      this._paint(); return;
    }
    if (name !== this._s.name) { this._s = { mode: "idle", prev: null, name, msg: null }; this._fieldsFor = null; if (name) this._preview(); }
    this._fields();
    this._paint();
  }
  // The four fields are drawn once per picked appliance and never again while typing, so the keyboard stays open on a phone.
  _st(key) { const id = (this._c.entities || {})[key], st = id && this._hass && this._hass.states[id]; return st && st.state !== "unavailable" ? st : null; }
  _fields() {
    const name = this._s.name, host = this._host;
    if (!host || this._result) return;
    const sig = name ? [name, ...["name", "type", "make", "model"].map((k) => (this._st(k) ? 1 : 0))].join("|") : "";
    if (sig === this._fieldsFor) return;
    this._fieldsFor = sig; this._typed = {};
    if (!name) { host.innerHTML = ""; return; }
    const L = this._c.labels, val = (k) => { const st = this._st(k); return st && !["unknown", "None"].includes(st.state) ? String(st.state) : ""; };
    const lab = (t) => `<div style="font-size:12px;opacity:.7;margin:10px 0 4px">${hhEsc(t)}</div>`;
    const box = `display:block;box-sizing:border-box;width:100%;padding:10px 12px;border-radius:12px;border:1px solid rgba(255,255,255,0.16);background:rgba(255,255,255,0.04);color:var(--primary-text-color);font:inherit;font-size:16px;min-height:44px`;
    const inp = (k, ph, max) => `<input data-k="${k}" maxlength="${max}" placeholder="${hhEsc(ph)}" value="${hhEsc(val(k))}" autocomplete="off" style="${box}">`;
    let html = "";
    if (this._st("name")) html += lab(L.f_name) + `<input data-k="name" maxlength="40" value="${hhEsc(String(val("name") || name).replace(/\s*\(dev\)\s*/gi, " ").trim())}" autocomplete="off" style="${box}">`;
    const ty = this._st("type");
    if (ty) {
      const opts = (ty.attributes && ty.attributes.options) || [], cur = ty.state, nice = (o) => { try { const t = this._hass.formatEntityState && this._hass.formatEntityState(ty, o); if (t && t !== o) return t; } catch (err) { /* plain */ } return String(o).replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()); };
      html += lab(L.f_type) + `<select data-k="type" style="${box}">` + opts.map((o) => `<option value="${hhEsc(o)}"${o === cur ? " selected" : ""}>${hhEsc(nice(o))}</option>`).join("") + "</select>";
      if (this._st("type_custom")) html += `<div data-custom style="display:${cur === "other" ? "block" : "none"}">${lab(L.f_type_custom)}${inp("type_custom", "", 40)}</div>`;
    }
    if (this._st("make")) html += lab(L.f_make) + inp("make", L.ph_make, 40) + (this._st("model") ? lab(L.f_model) + inp("model", L.ph_model, 60) : "");
    host.innerHTML = html;
    host.querySelectorAll("[data-k]").forEach((el) => {
      const k = el.dataset.k, note = () => { this._typed[k] = el.value; if (k === "type") { const c = host.querySelector("[data-custom]"); if (c) c.style.display = el.value === "other" ? "block" : "none"; } };
      el.addEventListener("input", note); el.addEventListener("change", note);
    });
  }
  async _push() {                                        // what was typed goes to Home Assistant just before Save, not on every key
    const E = this._c.entities || {}, h = this._hass, t = this._typed || {};
    const text = async (k, v) => { if (k in t && E[k] && this._st(k) && (this._st(k).state === "unknown" ? "" : this._st(k).state) !== v) await h.callService("text", "set_value", { entity_id: E[k], value: v }); };
    if ("type" in t && this._st("type") && this._st("type").state !== t.type) await h.callService("select", "select_option", { entity_id: E.type, option: t.type });
    await text("type_custom", String(t.type_custom || "").trim()); await text("make", String(t.make || "").trim()); await text("model", String(t.model || "").trim());
  }
  _newName() { const t = this._typed || {}; if ("name" in t) return String(t.name).trim(); const st = this._st("name"); const v = st && st.state; return v && v !== "unknown" ? String(v).trim() : ""; }
  async _ws(msg) { return this._hass.callWS({ type: MANAGE_WS, entry_id: this._c.entry_id, ...msg }); }
  async _preview() { const nm = this._s.name; try { const p = await this._ws({ op: "preview", name: nm }); if (this._s.name === nm) { this._s.prev = p; this._paint(); } } catch (err) { /* the buttons stay hidden */ } }
  _say(line, teaching, names) { EDIT_LAST[this._c.entry_id] = { line, teaching, names, undone: false, seenPick: undefined }; window.dispatchEvent(new CustomEvent("cozify-edit-result")); }
  async _do(fn) { if (this._busy) return; this._busy = true; try { await fn(); } catch (err) { this._s.msg = String(err && err.message || err); this._s.mode = "idle"; } this._busy = false; this._paint(); }
  _save(same) { return this._do(async () => {
    const nm = this._s.name, nw = this._newName() || nm;
    await this._push();
    const r = await this._ws({ op: "rename", name: nm, new: nw, same: !!same });
    if (r.ask) { this._s.mode = "same"; this._s.other = r.name; this._s.msg = null; return; }
    this._s.mode = "idle"; this._s.name = nw; this._s.prev = null;
    this._say(r.done === "rename" ? this._c.labels.renamed.replace("{0}", nm).replace("{1}", nw) : this._c.labels.saved, r.done === "rename" && r.teaching ? r.teaching.id : null, [nm, nw]);
    this._preview(); }); }
  _delete() { return this._do(async () => { const nm = this._s.name, r = await this._ws({ op: "delete", name: nm });
    this._s = { mode: "idle", prev: null, name: nm, msg: null }; this._say(this._c.labels.deleted.replace("{0}", r.name), r.teaching && r.teaching.id, [nm]); }); }
  async _undo() { const last = EDIT_LAST[this._c.entry_id]; if (!last || this._busy) return; this._busy = true;
    try { await this._hass.callWS({ type: TEACH_WS, entry_id: this._c.entry_id, op: "undo", teaching: last.teaching }); last.line = this._c.labels.undone; last.teaching = null; last.undone = true; } catch (err) { /* stays as it was */ }
    this._busy = false; window.dispatchEvent(new CustomEvent("cozify-edit-result")); }
  _paint() {
    const L = this._c.labels, s = this._s, p = s.prev;
    let html = "";
    const btn = (attr, label, strong) => `<div role="button" tabindex="0" ${attr} style="${BTN};flex:1 1 140px;justify-content:center;${strong ? "border-color:rgba(100,181,246,0.95)" : ""}">${hhEsc(label)}</div>`;
    const row = (inner) => `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">${inner}</div>`;
    if (this._result) {
      const last = EDIT_LAST[this._c.entry_id];
      html = last ? `<div style="font-size:14px;line-height:1.4">${hhEsc(last.line)}</div>` + (last.teaching ? row(btn("data-undo", L.undo, true)) : "") : "";
    } else if (!s.name || !p) { html = ""; }
    else if (s.mode === "same") {
      html = `<div style="font-size:14px;line-height:1.4">${hhEsc(L.same_q.replace("{0}", s.other))}</div>` + row(btn("data-same", L.same_yes, true) + btn("data-no", L.no, false));
    } else if (s.mode === "sure") {
      const ev = p.events === 0 ? L.ev0 : p.events === 1 ? L.ev1 : L.evn.replace("{0}", p.events), pat = p.patterns === 0 ? L.pat0 : p.patterns === 1 ? L.pat1 : L.patn.replace("{0}", p.patterns);
      html = `<div style="font-size:14px;line-height:1.4">${hhEsc(L.del_q.replace("{0}", s.name).replace("{1}", ev + ", " + pat))}</div>` + row(btn("data-del-yes", L.del_yes, true) + btn("data-no", L.cancel, false));
    } else if (p.can_rename || p.can_delete) {
      html = row((p.can_rename ? btn("data-save", L.save, true) : "") + (p.can_delete ? btn("data-del", L.delete.replace("{0}", s.name), false) : "")) +
        (s.msg ? `<div style="font-size:13px;opacity:.8;margin-top:6px">${hhEsc(s.msg)}</div>` : "");
    }
    let frame;
    if (this._result) frame = html ? `<ha-card style="padding:12px 14px;border-radius:18px;border:1px solid rgba(255,255,255,0.12);background:var(--ha-card-background, var(--card-background-color));">${html}</ha-card>` : "";
    else { frame = html; this._shell.style.display = s.name && p ? "block" : "none"; }
    if (frame === this._last) return;
    this._last = frame; (this._result ? this : this._out).innerHTML = frame;
    const on = (sel, fn) => this.querySelectorAll(sel).forEach((el) => { const go = () => fn(); el.addEventListener("click", go); el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } }); });
    on("[data-save]", () => this._save(false)); on("[data-same]", () => this._save(true));
    on("[data-del]", () => { this._s.mode = "sure"; this._paint(); });
    on("[data-del-yes]", () => this._delete()); on("[data-undo]", () => this._undo());
    on("[data-no]", () => { this._s.mode = "idle"; this._paint(); });
  }
}
if (!customElements.get(`${TYPE}-edit-card`)) customElements.define(`${TYPE}-edit-card`, CozifyEditCard);


// --- the third top tile: what today has cost so far, as a gauge against a usual day (the average of the last 7 whole days
// from the week-in-money data). Plain text, as before, until there are 7 whole days. Drawn like the two other gauges. -----------
class CozifyCostGaugeCard extends HTMLElement {
  setConfig(config) { this._c = config; this.style.display = "block"; this.style.minWidth = "0"; this.style.maxWidth = "100%"; this._s = this._s || { d: null, asked: false }; this._paint(); }
  set hass(hass) { const first = !this._hass; this._hass = hass; if (first && !this._s.asked) { this._s.asked = true; this._load(); } this._paint(); }
  getCardSize() { return 2; }
  async _load() {
    try { this._s.d = await this._hass.callWS({ type: EUROS_WS, entry_id: this._c.entry_id }); } catch (err) { this._s.d = null; }
    this._paint();
  }
  _paint() {
    const c = this._c, h = this._hass; if (!c || !h) return;
    const cs = h.states[c.cost], ts = h.states[c.today], L = c.labels || {};
    const money = cs ? parseFloat(cs.state) : NaN, total = ts ? Number(ts.state) || 0 : 0;
    const unit = cs ? String(cs.attributes.unit_of_measurement || "") : "", sym = /^(eur|€)$/i.test(unit) ? "€" : unit;
    const num = (v, d) => Number(v).toFixed(d).replace(".", c.dec || ".");
    const d = this._s.d, usual = d && d.ready && d.week && d.week.cost > 0 ? d.week.cost / 7 : 0;
    const known = !Number.isNaN(money), f = known && usual ? Math.max(0, Math.min(1, money / (usual * 2))) : 0;
    // 0 .. twice a usual day; green to a usual day, amber up to one and a half, red above
    const Z = [[0.5, "102,187,106"], [0.75, "255,179,0"], [1, "239,83,80"]];
    const col = (Z.find((z) => f <= z[0]) || Z[2])[1];
    const pt = (g) => { const a = Math.PI * (1 - g); return [60 + 50 * Math.cos(a), 58 - 50 * Math.sin(a)]; };
    const arc = (g0, g1) => { const A = pt(g0), B = pt(g1); return `M${A[0].toFixed(1)} ${A[1].toFixed(1)}A50 50 0 0 1 ${B[0].toFixed(1)} ${B[1].toFixed(1)}`; };
    const muted = (t) => `<span style="color:var(--secondary-text-color);font-size:12px">${hhEsc(t)}</span>`;
    let body;
    if (usual && known) {
      let prev = 0, dim = "";
      Z.forEach((z) => { dim += `<path d="${arc(prev, z[0])}" fill="none" stroke="rgb(${z[1]})" stroke-opacity="0.45" stroke-width="9"/>`; prev = z[0]; });
      const K = pt(f), lit = f > 0.005 ? `<path d="${arc(0, f)}" fill="none" stroke="rgb(${col})" stroke-width="9" stroke-linecap="round"/>` : "";
      // a thin tick on the arc marks a usual day (halfway); the same size and the same lines as the other two gauges
      const T0 = pt(0.5), T1 = [60 + 58 * Math.cos(Math.PI * 0.5), 58 - 58 * Math.sin(Math.PI * 0.5)];
      const tick = `<line x1="${(60 + 44 * Math.cos(Math.PI * 0.5)).toFixed(1)}" y1="${(58 - 44 * Math.sin(Math.PI * 0.5)).toFixed(1)}" x2="${T1[0].toFixed(1)}" y2="${T1[1].toFixed(1)}" stroke="var(--primary-text-color)" stroke-opacity="0.8" stroke-width="1.6"/>`;
      // the layout of the HAN gauges that have a small line: the arc 84 px wide, the content from the top, value, label and the line
      // under it, each 15 px high; the same arc and top as the other two gauges, so all three line up
      body = `<div style="${HERO_INNER}justify-content:flex-start;" title="${hhEsc((L.usual || "{0}").replace("{0}", num(usual, 2) + " " + sym))}"><svg viewBox="0 0 120 66" style="width:100%;max-width:84px;height:auto;flex:none">${dim}${lit}${tick}<circle cx="${K[0].toFixed(1)}" cy="${K[1].toFixed(1)}" r="5.5" fill="rgb(${col})" stroke="#fff" stroke-width="1.5"/></svg>` +
        `<div style="font-size:clamp(13px,4.2vw,19px);font-weight:300;line-height:1.2;margin-top:2px;white-space:nowrap">${hhEsc(num(money, 2) + " " + sym)}</div>` +
        `<div style="line-height:15px">${muted(L.label || "")}</div>` +
        `<div data-usual style="line-height:15px;white-space:nowrap;max-width:100%;box-sizing:border-box;padding:0 8px">${muted((L.usual || "{0}").replace("{0}", num(usual, 2) + " " + sym))}</div></div>`;
    } else if (known) {
      body = `<div style="${HERO_INNER}"><div style="font-size:clamp(13px,4.2vw,19px);font-weight:300;white-space:nowrap">${hhEsc(num(money, 2) + " " + sym)}</div>` +
        `<div style="margin-top:4px;font-size:12px;color:var(--secondary-text-color)">${hhEsc(num(total, 1))} kWh</div><div style="margin-top:4px">${muted(L.label || "")}</div></div>`;
    } else body = `<div style="${HERO_INNER}">${muted("–")}</div>`;
    // the frame is grey; it takes the colour of the zone only in the warning and the high zone
    const edge = usual && known && f > 0.5 ? `rgba(${col},0.6)` : "rgba(255,255,255,0.12)";
    this.innerHTML = `<ha-card style="display:block;box-sizing:border-box;height:${GAUGE_H}px;padding:10px 8px;overflow:hidden;border-radius:18px;border:1px solid ${edge};background:var(--ha-card-background, var(--card-background-color));box-shadow:none">${body}</ha-card>`;
    // a money figure is never cut with an ellipsis: the line says the longest wording that fits the tile (see _fit)
    this._fig = num(usual, 2) + " " + sym;
    this._fit();
    // the first fit can run before the font is in (the text is narrower then) and the tile keeps its size when the font arrives, so no size
    // observer fires: fit again when the fonts are ready and once more shortly after the first paint
    if (typeof document !== "undefined" && document.fonts && document.fonts.ready) document.fonts.ready.then(() => this._fit(), () => {});
    clearTimeout(this._fitT); this._fitT = setTimeout(() => this._fit(), 350);
  }
  // a card that was drawn while hidden (another tab, a section opening later) has no width yet; it fits its line when it gets one, and again
  // when the tile changes size (a phone turned, a panel opened)
  connectedCallback() {
    if (typeof ResizeObserver === "undefined") return;
    this._ro = new ResizeObserver(() => this._fit());
    this._ro.observe(this);
  }
  disconnectedCallback() { clearTimeout(this._fitT); if (this._ro) { this._ro.disconnect(); this._ro = null; } }
  // the longest of: "A usual day 1,95 €", "Usual 1,95 €", "1,95 €" that fits inside the tile, side padding included
  _fit() {
    const line = this.querySelector("[data-usual]"), L = (this._c || {}).labels || {};
    if (!line || !line.firstElementChild || !this._fig) return;
    const span = line.firstElementChild, fig = this._fig;
    if (!line.clientWidth) return;                                              // not shown yet: the observer calls again
    // the line stands alone under "Cost today", so it has no bar in front; it keeps the tile's side padding (the box has it), so the text never touches the edge
    const tries = [[(L.usual || "{0}").replace("{0}", fig)]];
    if (L.usualShort) tries.push([L.usualShort.replace("{0}", fig)]);
    tries.push([fig]);
    const cs = getComputedStyle(line), room = line.clientWidth - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0);
    for (const [t] of tries) { span.textContent = t; if (span.getBoundingClientRect().width <= room + 1) return; }
  }
}
if (!customElements.get(`${TYPE}-costgauge-card`)) customElements.define(`${TYPE}-costgauge-card`, CozifyCostGaugeCard);

// --- the appliance tiles: equal height, the period picked here and on Now, filters, a share bar on each tile ---------
class CozifyTilesCard extends HTMLElement {
  // the open panel, the filter, the folded rows: in the store, so that a page built again has them back
  _ui() { return uiGet("tiles", uiPage(this._c), null) || uiSet("tiles", uiPage(this._c), { sug: null, filter: "all", unused: false, open: {} }); }
  get _sugKey() { return this._ui().sug; }
  set _sugKey(v) { this._ui().sug = v; }
  get _filter() { return this._ui().filter; }
  set _filter(v) { this._ui().filter = v; }
  get _unused() { return this._ui().unused; }
  set _unused(v) { this._ui().unused = v; }
  setConfig(config) {
    this._c = config;
    if (this._root) return;
    this._root = this.attachShadow({ mode: "open" });
    this._root.innerHTML = `<style>${FRAME_CSS}
      .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; padding-bottom: 10px; }
      .grp { display: inline-flex; gap: 6px; }
      .pill { font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; border-radius: 12px; padding: 6px 12px; min-height: 32px; color: var(--secondary-text-color);
        background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.10); }
      .pill.on { color: #ffd54f; border-color: rgba(255,213,79,0.8); background: rgba(255,255,255,0.04);  }
      .grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
      @media (min-width: 700px) { .grid { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); } }
      .tile { box-sizing: border-box; min-height: 132px; border-radius: 18px; padding: 10px 8px 9px; display: flex; flex-direction: column; gap: 3px; text-align: left; cursor: pointer;
        font: inherit; color: var(--primary-text-color); background: var(--ha-card-background, var(--card-background-color)); border: 1px solid rgba(255,255,255,0.12); transition: all .3s ease; }
      .tile.on { background: var(--ha-card-background, var(--card-background-color)); border-color: rgba(255,179,0,0.7);  }
      .tile.sel { outline: 2px solid rgba(100,181,246,0.95);  }
      .tile.sug { border-style: dashed; } .tile.sug .v { color: #4db6ac; font-size: 13px; }
      .tile ha-icon { --mdc-icon-size: 22px; flex: none; align-self: flex-start; }      /* icon, name and value share one left edge */
      .tile .nm, .tile .v, .tile .s { align-self: stretch; text-align: left; } .tile.on ha-icon { color: #ffb300; }
      .nm { font-size: clamp(10.5px, 3.1vw, 13px); font-weight: 600; line-height: 1.25; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 2.5em; overflow-wrap: break-word; } .sb { font-weight: 400; font-size: 12px; color: var(--secondary-text-color); }
      .v { font-size: 15px; font-weight: 500; } .s { font-size: 12px; color: var(--secondary-text-color); line-height: 1.3; }
      .share { margin-top: auto; height: 4px; border-radius: 2px; background: rgba(255,255,255,0.08); overflow: hidden; } .share i { display: block; height: 100%; background: #ffb300; }
      .empty { color: var(--secondary-text-color); padding: 8px 2px; }
      /* the tapped tile and everything about it read as one thing: same blue outline, a pointer up to the tile, the other tiles step back */
      ${PANEL_CSS}
      .grid.picked .tile:not(.sel) { opacity: .45; } .grid.picked .tile:not(.sel):hover { opacity: .8; }
      .tile.sel { background: rgba(100,181,246,0.07); }
      .fold { grid-column: 1 / -1; font: inherit; font-size: 13px; cursor: pointer; text-align: left; border-radius: 12px; padding: 9px 12px; min-height: 40px; color: var(--secondary-text-color);
        background: rgba(255,255,255,0.03); border: 1px dashed rgba(255,255,255,0.16); display: flex; justify-content: space-between; align-items: center; }
      .fold ha-icon { --mdc-icon-size: 18px; }
    </style><div class="bar"><span class="grp per"></span><span class="grp flt"></span></div><div class="grid"></div><div class="empty" hidden></div>`;
  }
  getCardSize() { return 4; }
  set hass(hass) {
    const first = !this._hass; this._hass = hass;
    uiBeat(this);
    if (first && this._c && this._c.entry_id) { this._onRows = () => { this._loadSug(); }; window.addEventListener("cozify-rows-changed", this._onRows); this._onClose = () => { this._sugKey = null; this._paint(); }; window.addEventListener("cozify-sug-close", this._onClose); this._loadSug(); }
    if (this._root) this._paint(); if (this._st) this._st.hass = hass; if (this._sugSt) this._sugSt.hass = hass;
  }
  disconnectedCallback() { if (this._onClose) { window.removeEventListener("cozify-sug-close", this._onClose); this._onClose = null; } if (this._onRows) { window.removeEventListener("cozify-rows-changed", this._onRows); this._onRows = null; } clearTimeout(this._sugT); }
  connectedCallback() { uiRestoreScroll(this); if (this._c && this._c.entry_id && !this._onRows) { this._onRows = () => { this._loadSug(); }; window.addEventListener("cozify-rows-changed", this._onRows); this._onClose = () => { this._sugKey = null; this._paint(); }; window.addEventListener("cozify-sug-close", this._onClose); } }
  // Small loads the meter shows that look like a fridge, a freezer or a wine cooler are suggestions: one tile each, marked as one, with the same card
  // under it as on Teach (title, one evidence line, the test). They have no entity yet, so they come from the backend, not from the states.
  async _loadSug() {
    const c = this._c;
    if (!this._hass || !c || !c.entry_id || typeof this._hass.callWS !== "function") return;
    try {
      const d = await this._hass.callWS({ type: DAYONE_WS, entry_id: c.entry_id, op: "state" });
      const rows = ((d && d.always_on && d.always_on.rows) || []).filter((r) => r.source === "meter" && r.found && r.state === "proposed");
      const now = Date.now(), seen = (this._sugSeen = this._sugSeen || {}), fresh = rows.map((r) => ({ key: r.key, name: r.name, kind: r.found.kind }));
      fresh.forEach((x) => { seen[x.key] = { x, at: now }; });
      // a suggestion that is missing from one read (the backend draws them again) keeps its tile for a while, and always while its panel is open
      const gone = (this._sug || []).filter((x) => !fresh.some((y) => y.key === x.key) && seen[x.key] && now - seen[x.key].at < SUG_GRACE_MS && !((d && d.always_on && d.always_on.rows) || []).some((r) => r.key === x.key));      // gone from the read altogether, not answered
      this._sug = fresh.concat(gone);
      if (this._sugKey && !this._sug.some((x) => x.key === this._sugKey)) this._sugKey = null;
      const want = SUG_FLAG_GET();        // sent here from the Teach next step: the tile's panel opens
      if (want && this._sug.some((x) => x.key === want)) { this._sugKey = want; this._reveal(); }
    } catch (err) { /* no suggestion tiles when they cannot be read */ }
    this._paint();
    clearTimeout(this._sugT); this._sugT = setTimeout(() => this._loadSug(), 60000);
  }
  async _sugStack() {
    if (this._sugMaking || !window.loadCardHelpers) return;
    const key = this._sugKey, c = this._c;
    if (this._sugSt && this._sugSt._key === key) return;
    this._sugMaking = true;
    try {
      const helpers = await window.loadCardHelpers();
      if (this._sugSt) this._sugSt.remove();
      this._sugSt = helpers.createCardElement({ type: `custom:${TYPE}-cooling-question-card`, entry_id: c.entry_id, row_key: key, closable: true, labels: c.cq_labels || {}, loc: c.loc, dec: c.dec, ask: c.cq_ask || null });
      this._sugSt._key = key; this._detail.append(this._sugSt);
      if (this._hass) this._sugSt.hass = this._hass;
    } catch (err) { /* nothing to open */ }
    this._sugMaking = false; this._paint();
  }
  async _stack() {
    if (this._st || this._making || !this._c.detail || !window.loadCardHelpers) return;
    this._making = true;
    try {
      const helpers = await window.loadCardHelpers();
      this._st = helpers.createCardElement({ type: "vertical-stack", cards: this._c.detail });
      this._detail.append(this._st);
      if (this._hass) this._st.hass = this._hass;
    } catch (err) { this._making = false; }
  }
  // The details open in the card under the tiles, which can be far below the tapped tile: bring them into view,
  // smoothly, and only as far as needed (a card already in view does not move the page).
  _reveal() {
    const up = (n) => (n && n.parentNode instanceof ShadowRoot ? n.parentNode.host : n && n.parentNode);
    clearTimeout(this._revealT);
    this._revealT = setTimeout(() => {
      if (this._detail && !this._detail.hidden && this._detail.parentNode) { reveal(this._detail); return; }
      // the first card after the tiles that shows: hidden ones (the hint that just went away) are passed over
      const shown = (x) => { for (let s = x.nextElementSibling; s; s = s.nextElementSibling) if (s.getBoundingClientRect().height > 0) return s; return null; };
      let n = this, next = null;
      while (n && n.nodeType === 1 && !(next = shown(n))) n = up(n);
      if (next) reveal(next);
    }, 350);
  }
  _paint() {
    const h = this._hass, c = this._c, L = c.labels, esc = (t) => String(t ?? "").replace(/[&<>"']/g, (ch) => "&#" + ch.charCodeAt(0) + ";");
    const per = (c.period && h.states[c.period] && h.states[c.period].state) || "today";
    const edit = c.edit && h.states[c.edit] ? h.states[c.edit].state : "";
    const cur = { EUR: "€", SEK: "kr", NOK: "kr", DKK: "kr", USD: "$", GBP: "£" };
    const num = (v, d) => Number(v).toFixed(d).replace(".", c.dec);
    let items = c.appliances.map((id) => {
      const st = h.states[id]; if (!st || st.state === "unavailable") return null;
      const a = st.attributes;
      const kwh = Number(per === "week" ? a.energy_week_kwh : per === "month" ? a.energy_month_kwh : a.energy_today_kwh) || 0;
      const cost = Number(per === "week" ? a.cost_week : per === "month" ? a.cost_month : a.cost_today) >= 0.005 ? Number(per === "week" ? a.cost_week : per === "month" ? a.cost_month : a.cost_today) : 0;
      return { id, st, a, kwh, cost, on: st.state === "on", ev: String(a.category || "").toLowerCase() === "ev", guess: a.source === "recognised",
        name: (c.names[id] || {}).main || a.friendly_name || id, sub: (c.names[id] || {}).sub || "" };
    }).filter(Boolean);
    const total = items.reduce((x, i) => x + i.kwh, 0) || 1;
    const sugs = (this._sug || []).filter((x) => !items.some((i) => i.name === x.name)).map((x) => ({ sug: true, key: x.key, name: x.name, kind: x.kind, kwh: 0, cost: 0, on: false, guess: true, a: {}, id: "sug:" + x.key, sub: "" }));
    const anyCost = items.some((i) => i.cost > 0);
    items.sort((x, y) => (y.ev - x.ev) || ((anyCost ? y.cost - x.cost : 0) || (y.kwh - x.kwh)) || String(x.name).localeCompare(String(y.name)));
    if (this._filter === "running") items = items.filter((i) => i.on);
    if (this._filter === "guess") items = items.filter((i) => i.guess);
    if (this._filter !== "running") items = items.concat(sugs);            // suggestions are never folded away: they are the way to test
    // tiles with no use in the period fold into one row (never a running or a selected one; the Running and Guesses
    // filters show everything that matches)
    const idle = this._filter === "all" ? items.filter((i) => !i.sug && !i.on && i.kwh < 0.005 && !(edit && i.a.appliance === edit)) : [];
    const fold = idle.length >= 2;
    if (fold && !this._unused) items = items.filter((i) => !idle.includes(i));
    const pills = [["today", L.today], ["week", L.week], ["month", L.month]];
    const perEl = this._root.querySelector(".per");
    const ph = c.period ? pills.map(([k, t]) => `<button class="pill${per === k ? " on" : ""}" type="button" data-per="${k}" aria-pressed="${per === k}">${esc(t)}</button>`).join("") : "";
    const flt = [["all", L.all], ["running", L.running], ["guess", L.guesses]];
    const fh = flt.map(([k, t]) => `<button class="pill${this._filter === k ? " on" : ""}" type="button" data-flt="${k}" aria-pressed="${this._filter === k}">${esc(t)}</button>`).join("");
    if (perEl.dataset.h !== ph) { perEl.innerHTML = ph; perEl.dataset.h = ph; perEl.querySelectorAll("[data-per]").forEach((b) => b.addEventListener("click", () => this._hass.callService("select", "select_option", { entity_id: c.period, option: b.dataset.per }))); }
    const fEl = this._root.querySelector(".flt");
    if (fEl.dataset.h !== fh) { fEl.innerHTML = fh; fEl.dataset.h = fh; fEl.querySelectorAll("[data-flt]").forEach((b) => b.addEventListener("click", () => { this._filter = b.dataset.flt; this._paint(); })); }
    const html = items.map((i) => {
      if (i.sug) {
        const on = this._sugKey === i.key;
        return `<button class="tile sug${on ? " sel" : ""}" type="button" data-sug="${esc(i.key)}" aria-pressed="${on}">` +
          `<ha-icon icon="${i.kind === "new" ? "mdi:flash-outline" : "mdi:fridge-outline"}"></ha-icon><span class="nm" title="${esc(i.name)}">${esc(i.name)} ?</span><span class="v">${esc(L.suggested || "")}</span><span class="s">${esc(String(L["kind_" + i.kind] || "").toLowerCase() === String(i.name || "").trim().toLowerCase() ? "" : (L["kind_" + i.kind] || ""))}</span></button>`;
      }
      const kw = i.on ? (i.a.power_w >= 1 ? powerText(i.a.power_w, c.dec) : L.runningNow) : (i.a.standby_w != null ? `${L.standby} ${powerText(i.a.standby_w, c.dec)}` : L.off);      // a measured device that draws a little is in standby, not off
      const used = `${num(i.kwh, 1)} kWh`, money = i.cost ? `${num(i.cost, 2)} ${cur[i.a.currency] || i.a.currency || ""}` : "";
      const sel = edit && i.a.appliance === edit && !this._sugKey;
      return `<button class="tile${i.on ? " on" : ""}${sel ? " sel" : ""}" type="button" data-id="${esc(i.id)}" aria-pressed="${!!sel}">` +
        `<ha-icon icon="${esc(i.a.icon || "mdi:power-plug")}"></ha-icon><span class="nm" title="${esc(i.sub ? i.name + ", " + i.sub : i.name)}">${esc(i.name)}${i.guess ? " ?" : ""}${i.sub ? `<br><span class="sb">${esc(i.sub)}</span>` : ""}</span>` +
        `<span class="v">${esc(kw)}</span><span class="s">${esc(used)}${money ? "<br>" + esc(money) : ""}</span><span class="share"><i style="width:${Math.max(i.kwh > 0 ? 3 : 0, Math.min(100, i.kwh / total * 100))}%"></i></span></button>`;
    }).join("");
    const word = { today: L.unusedToday, week: L.unusedWeek, month: L.unusedMonth }[per] || L.unusedToday;
    const foldHtml = fold ? `<button class="fold" type="button" data-fold="1" aria-expanded="${!!this._unused}"><span>${esc(String(word).replace("{0}", idle.length))}</span><ha-icon icon="mdi:chevron-${this._unused ? "up" : "down"}"></ha-icon></button>` : "";
    const grid = this._root.querySelector(".grid");
    const gridHtml = html + foldHtml;
    if (!this._detail) { this._detail = document.createElement("div"); this._detail.className = "detail"; this._detail.hidden = true; }
    // The open details are never taken out of the page while the tiles are drawn again: moving them would take the cursor
    // out of a field the user is typing in. The new tiles are put around them instead.
    if (grid.dataset.h !== gridHtml) {
      const keep = this._detail.parentNode === grid ? this._detail : null;
      const before = keep ? [...grid.children].indexOf(keep) : 0;
      [...grid.children].forEach((el) => { if (el !== keep) el.remove(); });
      const tpl = document.createElement("template"); tpl.innerHTML = gridHtml;
      const fresh = [...tpl.content.children];
      fresh.forEach((el, n) => { if (keep && n < before) keep.before(el); else grid.append(el); });
      grid.dataset.h = gridHtml;
      const fb = grid.querySelector("[data-fold]");
      if (fb) fb.addEventListener("click", () => { this._unused = !this._unused; this._paint(); });
      grid.querySelectorAll(".tile[data-sug]").forEach((b) => b.addEventListener("click", () => {
        const key = b.dataset.sug, opening = this._sugKey !== key;
        this._sugKey = opening ? key : null;
        if (c.edit && edit && edit !== "–") this._hass.callService("select", "select_option", { entity_id: c.edit, option: "–" });
        this._paint();
        if (opening) { this._sugStack(); this._reveal(); }
      }));
      grid.querySelectorAll(".tile:not([data-sug])").forEach((b) => b.addEventListener("click", () => {
        this._sugKey = null;
        const it = c.appliances.includes(b.dataset.id) && this._hass.states[b.dataset.id];
        const own = it && it.attributes.appliance;
        const opening = (this._hass.states[c.edit] || {}).state !== own;
        if (own && c.edit) this._hass.callService("select", "select_option", { entity_id: c.edit, option: opening ? own : "–" });
        if (own && c.edit && opening) this._reveal();         // closing it again does not move the page
      }));
    }
    // The details of the tapped appliance open right under its row of tiles (the cards are made once and stay)
    const selTile = grid.querySelector(".tile.sel");
    const sugOpen = !!(selTile && selTile.dataset.sug);
    this._detail.hidden = !selTile;
    if (this._st) this._st.style.display = sugOpen ? "none" : "";
    if (this._sugSt) this._sugSt.style.display = sugOpen ? "" : "none";
    grid.classList.toggle("picked", !!selTile);
    if (selTile) { const g = grid.getBoundingClientRect(), t = selTile.getBoundingClientRect(); if (g.width) this._detail.style.setProperty("--px", `${Math.round(t.left - g.left + t.width / 2)}px`); }
    if (!selTile && this._detail.parentNode) this._detail.remove();
    if (selTile && ((c.detail && c.detail.length) || sugOpen)) {
      const cols = Math.max(1, getComputedStyle(grid).gridTemplateColumns.split(" ").length);
      const tiles = [...grid.querySelectorAll(".tile")], at = tiles.indexOf(selTile);
      const last = tiles[Math.min(tiles.length - 1, (Math.floor(at / cols) + 1) * cols - 1)];
      const foldRow = grid.querySelector("[data-fold]");           // the "N not used" row stays directly under the tiles, above the details
      const anchor = last;                                         // directly under the tapped tile's row, so the pointer touches it; the "N not used" row comes after
      if (anchor.nextElementSibling !== this._detail) anchor.after(this._detail);
      if (sugOpen) this._sugStack(); else this._stack();
    }
    const empty = this._root.querySelector(".empty");
    empty.hidden = !!items.length || fold; empty.textContent = this._filter === "running" ? L.noneOn : this._filter === "guess" ? L.noneGuess : (c.appliances.length ? L.wait : L.none);
  }
}

const RESULT = { name: "rName", ignore: "rIgnore", watch: "rWatch" };      // what the last answer did, in the labels

// --- the Teach list: every unknown event as one row; tapping a row opens it (the cards under the list) ---------
class CozifyTeachCard extends HTMLElement {
  // which groups show all their single times: in the store (the open group itself is the picked entity of Home Assistant, which stays)
  get _open() { return uiGet("teach", uiPage(this._c), null) || uiSet("teach", uiPage(this._c), {}); }
  set _open(v) { /* kept in the store */ }
  // "landed on the first question" happens once per visit: a page built again (the same visit) must not open one again after the user closed it
  get _landed() { return this._landedHere || (!!uiGet("teach", uiPage(this._c) + "|landed", false) && !!UI.alive && UI.alive.path === location.pathname && Date.now() - UI.alive.at < 20000); }
  set _landed(v) { this._landedHere = v; uiSet("teach", uiPage(this._c) + "|landed", !!v); }
  setConfig(config) { this._c = config; if (!this._root) { this._root = this.attachShadow({ mode: "open" }); this._root.innerHTML = `<style>${FRAME_CSS}
    .rows { display: flex; flex-direction: column; gap: 8px; padding-top: 10px; }
    /* what was just saved, and the one way to take it back: in the same blue frame as the panel */
    .undo { margin: 0 0 10px; padding: 10px 12px; border-radius: 22px; border: 2px solid rgba(100,181,246,0.95); background: rgba(100,181,246,0.07);
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap; } .undo[hidden] { display: none; } .undo .line { flex: 1 1 160px; font-size: 14px; line-height: 1.4; }
    .undo button { font: inherit; font-size: 14px; color: var(--primary-text-color); cursor: pointer; border-radius: 12px; padding: 7px 16px; min-height: 40px; display: inline-flex; align-items: center; gap: 6px;
      background: rgba(255,255,255,0.04); border: 1px solid rgba(100,181,246,0.95); } .undo ha-icon { --mdc-icon-size: 16px; }
    .row { width: 100%; box-sizing: border-box; text-align: left; font: inherit; color: var(--primary-text-color); cursor: pointer; border-radius: 18px; padding: 11px 14px; min-height: 48px;
      display: flex; align-items: center; gap: 10px; background: var(--ha-card-background, var(--card-background-color)); border: 1px solid rgba(255,255,255,0.16); }
    .row .t { display: flex; flex-direction: column; min-width: 0; flex: 1; } .rw { display: flex; gap: 6px; align-items: stretch; } .rw.sub { margin-left: 22px; } .rw .row { flex: 1; min-width: 0; width: auto; } .rw.sub .row { min-height: 40px; }
    .chev { flex: none; width: 48px; min-width: 48px; min-height: 48px; padding: 0; border-radius: 12px; cursor: pointer; color: var(--primary-text-color); display: flex; align-items: center; justify-content: center;
      background: var(--ha-card-background, var(--card-background-color)); border: 1px solid rgba(255,255,255,0.16); } .chev ha-icon { --mdc-icon-size: 24px; color: #ffca28; } .chev:active { transform: scale(.94); }
    .row .n { font-size: 12px; font-weight: 700; color: var(--secondary-text-color); flex: none; }
    .row.sel { border-color: rgba(255,255,255,0.7);  background: var(--ha-card-background, var(--card-background-color)); }
    .row ha-icon { --mdc-icon-size: 20px; color: var(--secondary-text-color); flex: none; } .row .when { font-weight: 600; } .row .what { color: var(--secondary-text-color); font-size: 13px; }
    .row:active { transform: scale(.98); }
    .more { font: inherit; font-size: 13px; cursor: pointer; min-height: 40px; border-radius: 12px; color: var(--secondary-text-color); background: rgba(255,255,255,0.03); border: 1px dashed rgba(255,255,255,0.16); }
    /* the details of the tapped group open in the blue panel directly under its row, on a phone and on a desktop alike */
    ${PANEL_CSS}
    .wrap { display: block; max-width: 1100px; } .detail { margin: 2px 0 4px; }
    .rows.picked .rw:not(.cur) { opacity: .45; } .rows.picked .rw:not(.cur):hover { opacity: .8; } .rows.picked .detail .rw { opacity: 1; }
    .timeshost { padding: 6px 4px 2px; } .timeshost .more { width: 100%; } .timesbox { display: flex; flex-direction: column; gap: 8px; padding-top: 8px; } .timesbox:empty { display: none; }
    .row.sel { border-color: rgba(100,181,246,0.95); background: rgba(100,181,246,0.07); }
  </style><div class="undo" hidden><span class="line"></span><button type="button"><ha-icon icon="mdi:undo"></ha-icon><span></span></button></div><div class="wrap"><div class="frame amber"><div class="kick"></div><div class="rows"></div></div></div>`; this._detail = document.createElement("div"); this._detail.className = "detail"; this._detail.hidden = true; this._detail.innerHTML = `<div class="stackhost"></div><div class="timeshost"></div>`; } }
  getCardSize() { return 3; }
  set hass(hass) { this._hass = hass; if (this._root) this._paint(); }
  _paint() {
    const h = this._hass, c = this._c, L = c.labels;
    const un = h.states[c.entities.unknown], pick = h.states[c.entities.pick];
    const events = ((un && un.attributes.events) || []).slice();
    const byId = new Map(events.map((e) => [e.id, e]));
    // The groups come from the integration (one rule for the list, the card, the title and the naming): the same phases, a power
    // within 20 % of the biggest and a length of the same order. An event alone is a group of one.
    const groups = (un && un.attributes.groups) || events.map((e) => ({ n: 1, ids: [e.id], rep: e.id }));
    const picked = pick && pick.state;
    const options = (pick && pick.attributes.options) || [];
    const p2 = (n) => String(n).padStart(2, "0"), now = new Date();
    const mid = (t) => new Date(t.getFullYear(), t.getMonth(), t.getDate()).getTime();
    const dec = c.dec || ".";
    const dayOf = (d) => { const age = Math.round((mid(now) - mid(d)) / 86400000); return age === 0 ? L.day[0] : age === 1 ? L.day[1] : shortDate(d, c.lang || "en"); };
    const clock = (d) => `${p2(d.getHours())}:${p2(d.getMinutes())}`;
    const view = (ev) => {
      const d = new Date(ev.start * 1000);
      const opt = options.find((o) => String(o).startsWith("#" + ev.id + " "));
      const len = lenRow(L, (ev.end || ev.start) - ev.start);
      return { id: ev.id, opt, sel: !!opt && opt === picked, day: dayOf(d), time: clock(d), plain: `${L[sizeKey(ev.power_w)]}, ${len}`,
        what: `${powerText(ev.power_w, dec)}` + (phaseWords(L, ev.lines) ? " · " + phaseWords(L, ev.lines) : "") + (ev.changing ? " · " + L.changing : "") + (ev.watching ? " · " + L.watching : ""), watching: !!ev.watching };
    };
    const rows = [];
    groups.forEach((g) => {
      const members = g.ids.map((id) => byId.get(id)).filter(Boolean).map(view);
      if (!members.length) return;
      if (members.length === 1 || g.n < 2) { const m = members[0]; rows.push({ ...m, rk: "e" + m.id, when: m.plain, what: `${m.day} ${m.time} · ${m.what}` }); return; }
      // a group of events: its header is a row of its own (tap = answer them all), the single events fold under it
      const gopt = options.find((o) => String(o).startsWith("G#" + g.rep + " "));
      const pgs = pick && pick.attributes.group; const exp = members.some((x) => x.sel) || !!this._open[g.rep];      // the single times stay folded until "Show all times" (or one of them is the picked one)
      const d1 = new Date(g.first * 1000), d2 = new Date(g.last * 1000);
      const span = mid(d1) === mid(d2) ? `${dayOf(d2)} ${clock(d1)}–${clock(d2)}` : `${dayOf(d1)} ${clock(d1)} – ${dayOf(d2)} ${clock(d2)}`;
      // selected while this group is the picked one: by its events, not by the label (its count and newest event change)
      const pg = pick && pick.attributes.group;
      rows.push({ head: true, hasSel: members.some((x) => x.sel), rk: "h" + g.rep, key: String(g.rep), opt: gopt, sel: (!!gopt && gopt === picked) || (!!pg && g.ids.includes(pick.attributes.cycle_id)), exp, when: `${L[sizeKey(g.power_typ)]}, ${lenRow(L, g.dur_typ || g.dur_max)}, ${L.fqTimes.replace("{0}", g.n).replace("{1}", shortDate(d1, c.lang || "en"))}`,
        what: `${powerText(g.power_typ, dec)}` + (phaseWords(L, g.lines) ? " · " + phaseWords(L, g.lines) : "") + (members[0].watching ? " · " + L.watching : ""), watching: members[0].watching });
      if (exp) members.forEach((x) => rows.push({ ...x, rk: "e" + x.id, sub: true, when: `${x.day} ${x.time}`, what: x.what }));
    });
    // the list is short: the first few events (a group with its single events is one), the open one always, the rest behind "Show all"
    const SHOW = 4;
    const blocks = [];
    rows.forEach((r) => { if (r.sub && blocks.length) blocks[blocks.length - 1].push(r); else blocks.push([r]); });
    const keep = blocks.filter((b, i) => this._allRows || i < SHOW || b.some((r) => r.sel));
    this._hiddenBlocks = blocks.length - keep.length;
    this._blocks = blocks.length;
    rows.splice(0, rows.length, ...keep.flat());
    this._rows = rows;
    // Arriving on Teach (the banner on Now opens this tab) with no event open: the first one is opened, so the page
    // lands on a question. Only once per page: closing it again is the user's choice.
    if (events.length && !this._landed && !c.noLand) {
      this._landed = true;
      const first = (picked && picked !== "–") ? null : rows.find((r) => r.opt && !r.watching);
      if (first) this._hass.callService("select", "select_option", { entity_id: c.entities.pick, option: first.opt });
    }
    // Undo the last naming or ignoring (of a single event or of a whole group): only when the backend has the button and something to take back
    const undo = c.undo && h.states[c.undo] && pick && pick.attributes.undo ? this._root.querySelector(".undo") : null;
    this._root.querySelector(".undo").hidden = !undo;
    if (undo) {
      const r = pick.attributes.result, one = r && r.n === 1;
      const said = r && L[RESULT[r.kind]] && r.n > 0 && r.of >= r.n
        ? L[RESULT[r.kind] + (one ? "1" : "")].replace("{0}", r.n) + (r.of > r.n ? L.rChanged.replace("{0}", r.of - r.n) : "") + (r.kind === "name" && r.teach && r.teach.name ? ": " + r.teach.name : "") : "";
      undo.querySelector(".line").textContent = said; undo.querySelector(".line").hidden = !said;
      undo.querySelector("button span").textContent = L.undo;
      if (!undo._bound) { undo._bound = true; undo.querySelector("button").addEventListener("click", () => this._hass.callService("button", "press", { entity_id: this._c.undo })); }
    }
    this._root.querySelector(".kick").textContent = (() => {
      // things to name, not events: a group is one question (the backend counts them, also the ones not listed)
      const ask = un && un.attributes.questions != null ? un.attributes.questions : groups.filter((g) => { const r = byId.get(g.rep); return r && !r.watching; }).length;
      return ask === 1 ? L.header1 : ask || !events.length ? L.header.replace("{0}", ask) : L.watchOnly.replace("{0}", events.length);
    })();
    this._root.querySelector(".frame").hidden = !events.length;
    this._stack();
    // The rows are kept and updated in place (a state update changes a row's text, never its place), and the opened card is moved only
    // when something else is opened: moving it would drop the keyboard of a phone and the text being typed.
    const box = this._root.querySelector(".rows");
    if (!this._rowEls) {
      this._rowEls = new Map();
      box.addEventListener("click", async (ev) => {
        const chev = ev.target.closest && ev.target.closest("button.chev");
        if (chev) {                       // the chevron only folds and unfolds the single events of a group
          const r = chev.parentNode._r;
          if (r) { this._open[r.key] = !r.exp; this._paint(); }
          return;
        }
        const b = ev.target.closest && ev.target.closest("button.row");
        const r = b && b.parentNode._r;
        if (!r || !r.opt) return;
        // tapping the open row again closes it
        // the picked row goes to the top of the screen with its question card right under it (a phone), or the card is brought in view (wide):
        // done by the paint that opens the card, not by a timer, which could be earlier than the new state arrives
        this._wantReveal = !r.sel;
        await this._hass.callService("select", "select_option", { entity_id: this._c.entities.pick, option: r.sel ? "–" : r.opt });
      });
    }
    this._detail.style.setProperty("--px", "36px");      // the pointer touches the row's icon
    const want = [], seen = new Set();
    rows.forEach((r) => {
      let w = this._rowEls.get(r.rk);
      if (!w) {
        w = document.createElement("div");
        w.innerHTML = `<button type="button" class="row"><ha-icon></ha-icon><span class="t"><span class="when"></span><span class="what"></span></span></button>` +
          "";
        this._rowEls.set(r.rk, w);
      }
      seen.add(r.rk); w._r = r;
      const cls = `rw${r.sub ? " sub" : ""}${r.sel || r.hasSel ? " cur" : ""}`;
      if (w.className !== cls) w.className = cls;
      const b = w.querySelector(".row");
      const bcls = `row${r.sel ? " sel" : ""}${r.head ? " head" : ""}`;
      if (b.className !== bcls) b.className = bcls;
      b.setAttribute("aria-pressed", String(!!r.sel));
      const ic = b.querySelector("ha-icon"), icon = r.head ? "mdi:layers-triple-outline" : "mdi:help-circle-outline";
      if (ic.getAttribute("icon") !== icon) ic.setAttribute("icon", icon);
      const [wh, wt] = b.querySelectorAll(".when, .what");
      if (wh.textContent !== r.when) wh.textContent = r.when;
      if ((wt.textContent || "") !== (r.what || "")) wt.textContent = r.what || "";
      wt.hidden = !r.what;
      const chev = w.querySelector(".chev");
      if (chev) {
        chev.setAttribute("aria-expanded", String(!!r.exp)); chev.setAttribute("aria-label", L.gFold); chev.title = L.gFold;
        const ci = chev.querySelector("ha-icon"), cicon = r.exp ? "mdi:chevron-down" : "mdi:chevron-right";
        if (ci.getAttribute("icon") !== cicon) ci.setAttribute("icon", cicon);
      }
      want.push(w);
    });
    for (const [k, w] of this._rowEls) if (!seen.has(k)) { w.remove(); this._rowEls.delete(k); }
    if (!this._moreEl) {
      this._moreEl = document.createElement("button"); this._moreEl.type = "button"; this._moreEl.className = "more";
      this._moreEl.addEventListener("click", () => { this._allRows = !this._allRows; this._paint(); });
    }
    const showMore = this._hiddenBlocks > 0 || (this._allRows && this._blocks > SHOW);
    this._moreEl.textContent = this._allRows ? L.showFewerRows : L.showAllRows;
    this._moreEl.setAttribute("aria-expanded", String(!!this._allRows));
    const at = rows.findIndex((r) => r.sel), open = at >= 0 ? want[at] : null;
    this._detail.hidden = !open;
    box.classList.toggle("picked", !!open);
    // the details open directly under the row that was picked (a phone and a desktop alike): the row and the place to write about it are on screen together
    if (open) want.splice(at + 1, 0, this._detail);
    // a picked group of events: its single times are folded behind one button INSIDE the panel, and open there
    const head = open && open._r && open._r.head ? open._r : null;
    if (!this._timesEl) {
      this._timesEl = document.createElement("button"); this._timesEl.type = "button"; this._timesEl.className = "more times";
      this._timesEl.addEventListener("click", () => { const r = this._timesFor; if (r) { this._open[r.key] = !r.exp; this._paint(); } });
      this._timesBox = document.createElement("div"); this._timesBox.className = "timesbox";
      const th = this._detail.querySelector(".timeshost"); th.append(this._timesEl, this._timesBox);
    }
    this._timesFor = head;
    this._timesEl.hidden = !head;
    const inside = [];
    if (head) {
      this._timesEl.textContent = head.exp ? L.pnTimesHide : L.pnTimesShow;
      this._timesEl.setAttribute("aria-expanded", String(!!head.exp));
      for (let i = want.indexOf(this._detail) + 1; i < want.length && want[i]._r && want[i]._r.sub; i += 1) inside.push(want[i]);
      inside.forEach((w) => want.splice(want.indexOf(w), 1));
    }
    // the single times of the picked group sit in the panel, in their own order, kept as the same nodes
    let ic = this._timesBox.firstChild;
    for (const n of inside) { if (n === ic) ic = ic.nextSibling; else this._timesBox.insertBefore(n, ic); }
    while (ic) { const nx = ic.nextSibling; ic.remove(); ic = nx; }
    let cur = box.firstChild;
    if (showMore) want.push(this._moreEl);
    for (const n of want) { if (n === cur) cur = cur.nextSibling; else box.insertBefore(n, cur); }
    while (cur) { const nx = cur.nextSibling; cur.remove(); cur = nx; }
    if (this._wantReveal && open) {
      this._wantReveal = false;
      requestAnimationFrame(() => requestAnimationFrame(() => { if (!this._detail.hidden) reveal(open); }));
    }
    if (this._st) this._st.hass = h;
  }
  async _stack() {
    if (this._st || this._making || !this._c.cards || !window.loadCardHelpers) return;
    this._making = true;
    try {
      const helpers = await window.loadCardHelpers();
      this._st = helpers.createCardElement({ type: "vertical-stack", cards: this._c.cards });
      this._detail.querySelector(".stackhost").append(this._st);
      if (this._hass) this._st.hass = this._hass;
    } catch (err) { this._making = false; }
  }
}

// --- one closed row that opens other cards (the editing fields of an appliance). The cards inside are made once and
// stay, so a half-written text survives every update of the page; closing only hides them. ----------------------
class CozifyFoldCard extends HTMLElement {
  setConfig(config) {
    this._c = config;
    if (this._root) return;
    this._root = this.attachShadow({ mode: "open" });
    this._root.innerHTML = `<style>${FRAME_CSS}
      .head { width: 100%; box-sizing: border-box; font: inherit; cursor: pointer; display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 8px 14px; text-align: left;
        color: var(--primary-text-color); background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.12); border-radius: 18px; }
      .head ha-icon { --mdc-icon-size: 20px; color: var(--secondary-text-color); } .head .t { flex: 1; display: flex; flex-direction: column; min-width: 0; } .head .tt { font-weight: 600; } .head .td { font-size: 12px; color: var(--secondary-text-color); } .head .td:empty { display: none; } .head .c { transition: transform .2s ease; }
      .head[aria-expanded="true"] .c { transform: rotate(180deg); }
      .body { padding-top: 8px; } .body[hidden] { display: none; }
    </style><button class="head" type="button" aria-expanded="false"><ha-icon class="i"></ha-icon><span class="t"><span class="tt"></span><span class="td"></span></span><ha-icon class="c" icon="mdi:chevron-down"></ha-icon></button><div class="body" hidden></div>`;
    const head = this._root.querySelector(".head");
    head.addEventListener("click", () => {
      const body = this._root.querySelector(".body");
      body.hidden = !body.hidden;
      head.setAttribute("aria-expanded", String(!body.hidden));
    });
    this._root.querySelector(".tt").textContent = config.label || "";
    this._root.querySelector(".td").textContent = config.desc || "";
    this._root.querySelector(".i").setAttribute("icon", config.icon || "mdi:pencil-outline");
  }
  getCardSize() { return 1; }
  open() {
    const body = this._root && this._root.querySelector(".body"), head = this._root && this._root.querySelector(".head");
    if (body && body.hidden) { body.hidden = false; head.setAttribute("aria-expanded", "true"); }
  }
  set hass(hass) {
    this._hass = hass;
    if (this._st) this._st.hass = hass;
    else this._make();
  }
  async _make() {
    if (this._st || this._making || !this._c || !this._c.cards || !window.loadCardHelpers) return;
    this._making = true;
    try {
      const helpers = await window.loadCardHelpers();
      this._st = helpers.createCardElement({ type: "vertical-stack", cards: this._c.cards });
      this._root.querySelector(".body").append(this._st);
      if (this._hass) this._st.hass = this._hass;
    } catch (err) { this._making = false; }
  }
}

if (!customElements.get(`ll-strategy-dashboard-${TYPE}`)) {
  customElements.define(`${TYPE}-fold-card`, CozifyFoldCard);
  customElements.define(`${TYPE}-tiles-card`, CozifyTilesCard);
  customElements.define(`${TYPE}-teach-card`, CozifyTeachCard);
  customElements.define(`${TYPE}-ask-card`, CozifyAskCard);
  customElements.define(`${TYPE}-event-card`, CozifyEventCard);
  customElements.define(`ll-strategy-dashboard-${TYPE}`, CozifyEnergyDashboardStrategy);
  customElements.define(`${TYPE}-strategy-editor`, CozifyEnergyStrategyEditor);
  window.customStrategies = window.customStrategies || [];
  window.customStrategies.push({
    type: TYPE,
    strategyType: "dashboard",
    name: TITLE + " (dev)",
    description: T(lang(document.querySelector("home-assistant")?.hass), "strategy_desc"),
    documentationURL: "https://github.com/cozify/energy-home-assistant",
  });
}
