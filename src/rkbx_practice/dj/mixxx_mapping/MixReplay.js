// MixReplay: envía el estado de los decks de Mixxx a la app MixReplay por SysEx.
// Solo lee controles (engine.getValue / getParameter); nunca cambia nada en Mixxx.
// Formato de los mensajes: src/rkbx_practice/dj/mixxx_protocol.py (deben coincidir).
// Licencia: GPL-2.0-or-later (como Mixxx), para poder distribuirlo con sus mapeos.

var MixReplay = {};

MixReplay.HEADER = [0xF0, 0x7D, 0x4D, 0x58];
MixReplay.INTERVAL_MS = 20;      // mínimo de engine.beginTimer
MixReplay.KEEPALIVE_MS = 1000;   // aunque no cambie nada, se reenvía cada segundo
MixReplay.timer = 0;
MixReplay.last = {};
MixReplay.lastSent = {};
MixReplay.connections = [];

MixReplay.numDecks = function () {
    var n = engine.getValue("[App]", "num_decks");
    if (!n) { n = engine.getValue("[Master]", "num_decks"); }
    if (!n) { n = 2; }
    return Math.max(1, Math.min(4, n));
};

MixReplay.int = function (v, n) {
    var out = [];
    v = Math.max(0, Math.min(Math.round(v), Math.pow(2, 7 * n) - 1));
    for (var k = n - 1; k >= 0; k--) {
        out.push(Math.floor(v / Math.pow(2, 7 * k)) & 0x7F);
    }
    return out;
};

MixReplay.unit = function (x) {
    if (!(x >= 0)) { x = 0; }
    if (x > 1) { x = 1; }
    return MixReplay.int(Math.round(x * 16383), 2);
};

MixReplay.send = function (bytes) {
    midi.sendSysexMsg(bytes, bytes.length);
};

MixReplay.deckMessage = function (n) {
    var g = "[Channel" + n + "]";
    var eq = "[EqualizerRack1_" + g + "_Effect1]";
    var loaded = engine.getValue(g, "track_loaded") > 0;
    var dur = engine.getValue(g, "duration") || 0;
    var loop = engine.getValue(g, "loop_enabled") > 0;
    var rate = engine.getValue("[App]", "samplerate") || 44100;
    var ls = loop ? engine.getValue(g, "loop_start_position") : -1;
    var le = loop ? engine.getValue(g, "loop_end_position") : -1;
    // loop_*_position va en muestras estéreo (2 por frame)
    var lsMs = ls > 0 ? ls / 2 / rate * 1000 : 0;
    var leMs = le > 0 ? le / 2 / rate * 1000 : 0;
    var flags = (engine.getValue(g, "play") > 0 ? 1 : 0) | (loaded ? 2 : 0) | (loop ? 4 : 0);
    var msg = MixReplay.HEADER.concat([0x01, n, flags]);
    msg = msg.concat(MixReplay.int(engine.getValue(g, "playposition") * dur * 1000, 4));
    msg = msg.concat(MixReplay.int(engine.getValue(g, "bpm") * 100, 3));
    msg = msg.concat(MixReplay.unit(engine.getParameter(g, "volume")));
    msg = msg.concat(MixReplay.unit(engine.getParameter(eq, "parameter1")));
    msg = msg.concat(MixReplay.unit(engine.getParameter(eq, "parameter2")));
    msg = msg.concat(MixReplay.unit(engine.getParameter(eq, "parameter3")));
    msg = msg.concat(MixReplay.unit(engine.getParameter(g, "pregain")));
    msg = msg.concat(MixReplay.unit(engine.getParameter("[QuickEffectRack1_" + g + "]", "super1")));
    msg = msg.concat(MixReplay.unit(engine.getParameter("[Master]", "crossfader")));
    msg = msg.concat(MixReplay.int(dur * 1000, 4));
    msg = msg.concat(MixReplay.int(engine.getValue(g, "file_bpm") * 100, 3));
    msg = msg.concat([engine.getValue(g, "file_key") & 0x7F]);
    msg = msg.concat(MixReplay.int(lsMs, 4));
    msg = msg.concat(MixReplay.int(leMs, 4));
    msg.push(0xF7);
    return msg;
};

MixReplay.textMessage = function (n, kind, text) {
    var msg = MixReplay.HEADER.concat([0x02, n, kind]);
    // UTF-8 en nibbles (4 bits por byte MIDI)
    var utf8 = unescape(encodeURIComponent(String(text || "")));
    for (var i = 0; i < utf8.length && i < 400; i++) {
        var b = utf8.charCodeAt(i) & 0xFF;
        msg.push(b >> 4, b & 0x0F);
    }
    msg.push(0xF7);
    return msg;
};

MixReplay.sendTrackInfo = function (n) {
    // Mixxx 2.7+: título y artista del tema cargado (en 2.5 no existe; la app lo
    // identifica por duración, BPM y tonalidad).
    if (typeof engine.getPlayer !== "function") { return; }
    try {
        var p = engine.getPlayer("[Channel" + n + "]");
        if (!p) { return; }
        MixReplay.send(MixReplay.textMessage(n, 1, p.title));
        MixReplay.send(MixReplay.textMessage(n, 2, p.artist));
        if (p.trackLocation) { MixReplay.send(MixReplay.textMessage(n, 3, p.trackLocation)); }
    } catch (e) {
        // sin datos del tema: no pasa nada
    }
};

MixReplay.tick = function () {
    var now = Date.now();
    var decks = MixReplay.numDecks();
    for (var n = 1; n <= decks; n++) {
        var msg = MixReplay.deckMessage(n);
        var key = msg.join(",");
        if (key !== MixReplay.last[n] || now - (MixReplay.lastSent[n] || 0) >= MixReplay.KEEPALIVE_MS) {
            MixReplay.send(msg);
            MixReplay.last[n] = key;
            MixReplay.lastSent[n] = now;
        }
    }
};

MixReplay.init = function (id, debugging) {
    for (var n = 1; n <= 4; n++) {
        (function (deck) {
            var c = engine.makeConnection("[Channel" + deck + "]", "track_loaded", function (v) {
                if (v > 0) {
                    engine.beginTimer(200, function () { MixReplay.sendTrackInfo(deck); }, true);
                }
                MixReplay.last[deck] = "";   // enviar el estado nuevo al momento
            });
            if (c) { MixReplay.connections.push(c); }
        })(n);
    }
    MixReplay.timer = engine.beginTimer(MixReplay.INTERVAL_MS, MixReplay.tick);
};

MixReplay.shutdown = function () {
    if (MixReplay.timer) { engine.stopTimer(MixReplay.timer); }
    for (var i = 0; i < MixReplay.connections.length; i++) {
        MixReplay.connections[i].disconnect();
    }
    MixReplay.connections = [];
};
