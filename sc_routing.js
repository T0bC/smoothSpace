// sc_routing.js - sidechain source menus through the Live API
//
// What: fills the strip's "From" menu (track / input) and the "Tap" menu (Pre FX / Post FX / Post
//       Mixer ...) from this device's audio SIDECHAIN input (a Live Device I/O object), and sets the
//       routing when the user picks an entry.
// Why:  the Live API gives both lists, the current choice and notifications, and lets From be filtered.
// Safety: audio_inputs[0] is the device's MAIN input and audio_outputs[0] its main output - this
//       file never reads or writes them. Only audio_inputs[1] (sidechain pair 3/4 of
//       `plugin~ 1 2 3 4`) is used.
// Messages in: bang (from live.thisdevice: Live API ready -> init), type <menu index>,
//       channel <menu index>, clear (empty both menus until the next bang, so that freezing saves no
//       track names; the routing stays).
// Outlets: 0 -> From live.menu, 1 -> Tap live.menu (`_parameter_range <name> ...` then `set <index>`),
//       2 -> `scOn 0|1` (a sidechain source is chosen; sent at load and on every routing refresh).
//       Trailing "-" items (empty list / current routing not listed) are placeholders: picking one is ignored.
// From lists only tracks, return tracks, Main and No Input (hardware inputs hidden). MIDI tracks that
//       output audio (with an instrument) are tracks of the set too, so they stay selectable.
// Other UI languages: names are matched first. A types list without an entry "No Input" is read by
//       position (Live ends the list with Main, No Input): the last two entries stay selectable and the
//       last one means "no source" (told apart by identifier). Not used if the last entry is a track or
//       return track of the set, or if the track names cannot be read.
// Own track: listed on purpose, so the device can be keyed by its own track. Live delays such a
//       sidechain by one buffer; with Post FX / Post Mixer it contains the device's own output,
//       with Pre FX it does not.
// Cost (runs on Live's main thread, in every instance): one LiveAPI object per id, kept; track names
//       are read only when the list of routing types changed; observer
//       notifications are collected into one refresh. Observers are detached before they are dropped.
// Setting a dict property: the exact LiveAPI set syntax for dict values is not in the local docs,
//       so setRouting() tries three forms and reads the value back; the first that works is kept
//       and reported once in the Max Console ("smoothSpace: routing set via ...").

"use strict";

// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 1;
outlets = 3;
var self = this;   // the js object: Max's outlet() needs it as `this` (strict mode: plain calls have none)

var AUDIO_SC_INDEX = 1;   // audio_inputs[1] = sidechain pair (index 0 = main input, never touched)
var SET_FORMS = ["object", "json", "key-value"];
var REFRESH_MS = 100;     // notifications within this time share one refresh

var ready = false;        // true after init() set up the Device I/O object
var sidechainIo = null;          // LiveAPI Device I/O of the sidechain input
var observers = [];       // LiveAPI observers (kept referenced so they stay alive)
var refreshTask = null;   // Task of the scheduled refresh (created on first use)
var pending = false;      // refreshTask is scheduled
var thisDev = null;       // LiveAPI "this_device" (created once)
var setApi = null;        // LiveAPI "live_set" (created once)
var mainTrackApi = null;     // LiveAPI "live_set master_track" (created once)
var objs = Object.create(null);   // id -> LiveAPI of tracks and return tracks
var shown = [[], []];     // per outlet: list of {display_name, identifier} currently in the menu
var filling = false;      // true while fillMenu() sends to a menu: its output is not a user pick
var DEBUG = (typeof DEBUG_ON !== "undefined") ? DEBUG_ON : false;  // informational Console output (tests set DEBUG_ON); errors always print
var shownKey = ["", ""];  // per outlet: items signature, to skip re-filling an unchanged menu
var shownSel = [-1, -1];  // per outlet: index last sent with `set` (re-sent after an ignored "-" pick)
var scanKey = null;       // available types of the last successful scan (null = scan)
var scanNames = null;     // allowed From names of that scan
var scanTracks = null;    // the track and return track names among them
var noInputId = null;     // identifier of the No Input entry found by position, null = none
var workingSetForm = -1;         // index into SET_FORMS that worked, -1 = unknown yet

// log(text): one Max Console line, only for problems and the one-time set-form note.
function log(text) {
    post("smoothSpace: " + text + "\n");
}

// idsOf(value): object ids from a LiveAPI list value like ["id", 28, "id", 29].
function idsOf(value) {
    var ids = [];
    if (!value) return ids;
    for (var i = 0; i < value.length - 1; i++) {
        if (value[i] === "id") ids.push(value[i + 1]);
    }
    return ids;
}

// readRaw(api, prop): a dict property of a Device I/O as LiveAPI returns it, a JSON string like
// '{"routing_type": {...}}'. null on error.
function readRaw(api, prop) {
    try {
        var v = api.get(prop);
        return (v && v.join) ? v.join(" ") : String(v);
    } catch (e) {
        return null;
    }
}

// parseProp(raw, prop): the value in such a string (list or {display_name, identifier}); null on error.
function parseProp(raw, prop) {
    try {
        var o = JSON.parse(raw);
        return (o && o[prop] !== undefined) ? o[prop] : null;
    } catch (e) {
        return null;
    }
}

// readProp(api, prop): readRaw() + parseProp().
function readProp(api, prop) {
    return parseProp(readRaw(api, prop), prop);
}

// fillMenu(out, list, current): rebuild one live.menu (only if its items changed) and select `current`.
// Protocol (live.menu, verified): ONE `_parameter_range <item> ...` message replaces all items
// (each name is one atom, names with spaces stay one symbol), then `set <index>`. Empty list -> item "-" + set 0.
// Never fewer than two items (a one-item enum shows "0" instead of its name): "-" is appended as padding.
// Current entry not in the list (a hardware input in an old set) -> extra trailing "-" item, selected; real names keep 0..n-1.
// `shown` is updated before any outlet call, and picks arriving during those calls are ignored.
function fillMenu(out, list, current) {
    list = list || [];
    var names = [];
    for (var i = 0; i < list.length; i++) names.push(list[i].display_name || "-");
    var idx = -1;
    if (current) {
        for (var j = 0; j < list.length; j++) {
            if (list[j].identifier === current.identifier) idx = j;
        }
    }
    var items = names.slice();
    var sel = idx;
    if (names.length === 0) { items = ["-"]; sel = 0; }
    else if (idx < 0 && current && out === 0) { items.push("-"); sel = names.length; }
    if (items.length < 2) items.push("-");   // a one-item live.menu shows the number 0
    var key = items.join("\u0001");
    shown[out] = list;
    filling = true;
    try {
        if (key !== shownKey[out] || names.length === 0) {
            outlet.apply(self, [out, "_parameter_range"].concat(items));
            shownKey[out] = key;
        }
        if (sel >= 0) { outlet(out, "set", sel); shownSel[out] = sel; }
    } finally {
        filling = false;
    }
}

// nameOf(api): the "name" property of a LiveAPI object as one string.
function nameOf(api) {
    var v = api.get("name");
    return (v && v.join) ? v.join(" ") : String(v);
}

// thisDevice(): the cached LiveAPI object "this_device".
function thisDevice() {
    if (!thisDev) thisDev = new LiveAPI("this_device");
    return thisDev;
}

// apiFor(id): the LiveAPI object of an id, created on first use and reused afterwards (one object
// per id: an existing object is never re-pointed to another one).
function apiFor(id) {
    var key = String(id);
    if (!objs[key]) objs[key] = new LiveAPI("id " + id);
    return objs[key];
}

// sourceNames(types): set of allowed From entries = names of the set's tracks, return tracks (also
// with Live's "A-" letter prefix), the main track, plus "Main" and "No Input". Track names are read
// only when `types` (the raw available_routing_types, which changes with every add / delete / rename)
// differs from the last successful scan; else the stored result is returned. LiveAPI objects are
// reused; those of deleted tracks are released. The track and return track names alone are stored in
// scanTracks. null if the Live API fails (nothing is filtered, not stored).
function sourceNames(types) {
    if (types === scanKey) return scanNames;
    scanKey = null;
    var names = Object.create(null);   // no inherited keys: a track may be called "constructor"
    var trackNames = Object.create(null);
    try {
        if (!setApi) setApi = new LiveAPI("live_set");
        var seen = Object.create(null);
        var tracks = idsOf(setApi.get("tracks"));
        for (var i = 0; i < tracks.length; i++) {
            seen[tracks[i]] = 1;
            trackNames[nameOf(apiFor(tracks[i]))] = 1;
        }
        var returnTracks = idsOf(setApi.get("return_tracks"));
        for (var r = 0; r < returnTracks.length; r++) {
            seen[returnTracks[r]] = 1;
            var n = nameOf(apiFor(returnTracks[r]));
            trackNames[n] = 1;
            trackNames[String.fromCharCode(65 + r) + "-" + n] = 1;
        }
        if (!mainTrackApi) mainTrackApi = new LiveAPI("live_set master_track");
        for (var t in trackNames) names[t] = 1;
        names[nameOf(mainTrackApi)] = 1;
        names["Main"] = 1;
        names["No Input"] = 1;
        for (var id in objs) {   // release the objects of deleted tracks
            if (!seen[id]) delete objs[id];
        }
    } catch (e) {
        return null;
    }
    scanKey = types;
    scanNames = names;
    scanTracks = trackNames;
    return names;
}

// byPosition(list): true if the No Input (and Main) entries must be found by position: no entry is
// called "No Input" and the last one is no track or return track (scanTracks of the current list).
function byPosition(list) {
    for (var i = 0; i < list.length; i++) {
        if (list[i].display_name === "No Input") return false;
    }
    return list.length > 0 && !scanTracks[list[list.length - 1].display_name];
}

// tracksOnly(raw): the list in the raw available_routing_types string without hardware entries
// (Ext. In, All Ins, audio interfaces); tracks, return tracks, Main and No Input stay
// (names from sourceNames(), else by position, see byPosition(); the list is unfiltered if the scan
// fails). Sets noInputId.
function tracksOnly(raw) {
    noInputId = null;
    var list = parseProp(raw, "available_routing_types");
    if (!list) return list;
    var names = sourceNames(raw);
    if (!names) return list;
    var positional = byPosition(list);
    if (positional) noInputId = list[list.length - 1].identifier;
    var out = [];
    for (var i = 0; i < list.length; i++) {
        if (names[list[i].display_name] || (positional && i >= list.length - 2)) out.push(list[i]);
    }
    return out;
}

// sendScOn(type): tell the dimming whether a sidechain source is chosen (none: no type, "No Input" by
// name, or the entry noInputId).
function sendScOn(type) {
    outlet(2, "scOn", type && type.display_name !== "No Input" && type.identifier !== noInputId ? 1 : 0);
}

// refresh(): show the sidechain input's types (From) and channels (Tap) with their selection.
function refresh() {
    if (!ready) return;
    if (!sidechainIo) {
        fillMenu(0, [], null);
        fillMenu(1, [], null);
        sendScOn(null);
        return;
    }
    var curType = readProp(sidechainIo, "routing_type");
    fillMenu(0, tracksOnly(readRaw(sidechainIo, "available_routing_types")), curType);
    sendScOn(curType);
    fillMenu(1, readProp(sidechainIo, "available_routing_channels"), readProp(sidechainIo, "routing_channel"));
}

// onLiveChange(): observer callback (track added / renamed / routing changed) -> schedule one refresh.
// Further notifications leave the scheduled time alone, so a steady stream cannot postpone it.
function onLiveChange() {
    if (pending) return;
    if (!refreshTask) refreshTask = new Task(runRefresh, self);
    pending = true;
    refreshTask.schedule(REFRESH_MS);
}

// runRefresh(): the Task function; `pending` is cleared first so the next notification schedules again.
function runRefresh() {
    pending = false;
    refresh();
}

// cancelRefresh(): drop a scheduled refresh.
function cancelRefresh() {
    pending = false;
    if (refreshTask) refreshTask.cancel();
}

// observe(id): watch the four routing properties of one Device I/O.
function observe(id) {
    var props = ["available_routing_types", "routing_type", "available_routing_channels", "routing_channel"];
    for (var i = 0; i < props.length; i++) {
        var o = new LiveAPI(onLiveChange, "id " + id);
        o.property = props[i];
        observers.push(o);
    }
}

// stopObservers(): detach every observer (no property, no object) and drop the references; an
// observer that is only dropped keeps calling back until it is garbage collected.
function stopObservers() {
    for (var i = 0; i < observers.length; i++) {
        try { observers[i].property = ""; } catch (e) { /* object already gone */ }
        try { observers[i].id = 0; } catch (e) { /* object already gone */ }
    }
    observers = [];
}

// ioApi(old, id): the Device I/O object for an id, reusing `old` when it already points at it.
function ioApi(old, id) {
    return (old && String(old.id) === String(id)) ? old : new LiveAPI("id " + id);
}

// init(): find the sidechain audio input of this device and start observing it.
function init() {
    ready = false;
    stopObservers();
    shownKey = ["", ""];
    shownSel = [-1, -1];
    scanKey = null;
    try {
        var dev = thisDevice();
        var audioInputs = idsOf(dev.get("audio_inputs"));
        sidechainIo = audioInputs.length > AUDIO_SC_INDEX ? ioApi(sidechainIo, audioInputs[AUDIO_SC_INDEX]) : null;
        if (!sidechainIo) log("no audio sidechain input (audio_inputs count " + audioInputs.length + ")");
        if (sidechainIo) observe(audioInputs[AUDIO_SC_INDEX]);
        cancelRefresh();   // setting `property` fired the observers once; init refreshes itself
        ready = true;
        refresh();
    } catch (e) {
        log("sidechain routing init failed: " + e);
        sendScOn(null);
    }
}

// notifydeleted(): Max calls this when the js object is deleted -> stop the observers and release
// the cached LiveAPI objects.
function notifydeleted() {
    ready = false;
    stopObservers();
    cancelRefresh();
    objs = Object.create(null);
    thisDev = setApi = mainTrackApi = sidechainIo = null;
    scanKey = scanNames = scanTracks = noInputId = null;
}

// trySet(api, prop, id, form): one attempt to set a dict property in one syntax form.
function trySet(api, prop, id, form) {
    if (SET_FORMS[form] === "object") api.set(prop, { identifier: id });
    else if (SET_FORMS[form] === "json") api.set(prop, JSON.stringify({ identifier: id }));
    else api.set(prop, "identifier", id);
}

// setRouting(api, prop, id): set routing_type / routing_channel to the entry with this identifier,
// verified by reading it back. Tries the known-good form first, then the others.
function setRouting(api, prop, id) {
    var order = [];
    if (workingSetForm >= 0) order.push(workingSetForm);
    for (var f = 0; f < SET_FORMS.length; f++) if (f !== workingSetForm) order.push(f);
    for (var i = 0; i < order.length; i++) {
        try {
            trySet(api, prop, id, order[i]);
        } catch (e) {
            // wrong form for this LiveAPI version - try the next one
        }
        var now = readProp(api, prop);
        if (now && now.identifier === id) {
            if (workingSetForm !== order[i]) {
                workingSetForm = order[i];
                if (DEBUG) log("routing set via " + SET_FORMS[workingSetForm] + " form");
            }
            return true;
        }
    }
    log("could not set " + prop + " (identifier " + id + ")");
    return false;
}

// pick(out, prop, idx): user chose menu entry idx in umenu `out` -> set that property, refresh.
function pick(out, prop, idx) {
    if (!ready) return;
    var item = shown[out][idx];
    if (idx >= shown[out].length) {   // trailing "-" placeholder picked: no routing change, show the real state
        if (shownSel[out] >= 0) outlet(out, "set", shownSel[out]);
        return;
    }
    if (!sidechainIo || !item) return;
    setRouting(sidechainIo, prop, item.identifier);
    refresh();
}

// clear(): back to the menus of the patch source (two "-" items), so a freeze saves no track names.
// Observers and the pending refresh go first; nothing fills the menus again until the next bang.
function clear() {
    ready = false;
    stopObservers();
    cancelRefresh();
    fillMenu(0, [], null);
    fillMenu(1, [], null);
}

// bang(): live.thisdevice fired, the Live API is ready.
function bang() {
    init();
}

// type(idx): From menu pick.
function type(idx) {
    if (filling) return;
    pick(0, "routing_type", idx | 0);
}

// channel(idx): Tap menu pick.
function channel(idx) {
    if (filling) return;
    pick(1, "routing_channel", idx | 0);
}
