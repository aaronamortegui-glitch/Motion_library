// SS Versions — one comp per row of data: the template comp is duplicated and each row swaps texts, footage and colours.
// Use it for language versions (a row per language, right-to-left scripts set right to left), personalised or A/B
// variants and price/date/offer swaps; chain resize_comp to get every row in every format.
// Nothing else changes: keyframes, effects, expressions and every other layer carry over. A layer inside a precomp is
// addressed as "Precomp > Layer": the precomps on that path are duplicated for the row, the template is never edited.
// Usage: #include "ss_versions.jsx"
//        SSV.make(comp, rows, {name: "{lang}"})  ->  [{comp, name, done: [..], failed: [..]}]
// A row is {key: value}. Keys: "Layer" or "Layer:text" (the text, style kept), "Layer:file" (footage or image, cover-fitted
// into the box of the one it replaces), "Layer:color" ("#RRGGBB" or [r, g, b] 0-1: a text's fill, every fill of a shape,
// a Fill effect on anything else), "Layer:font" (a PostScript name, e.g. "SegoeUI-Bold" for Arabic, which Inter Tight
// lacks), "Layer:hide" (true hides the layer). Keys without a layer that exists, and the key
// "name", are row data: "name" (or opts.name, a pattern with {key} fields) names the comp "<template> · <name>".
var SSV = (function () {
    var RTL = /[֐-ࣿיִ-﷿ﹰ-﻿]/;   // Hebrew, Arabic, Syriac, Thaana… and their presentation forms

    function rgb(v) {
        if (v instanceof Array) return v.length > 3 ? v.slice(0, 3) : v;
        var m = /^#?([0-9a-f]{6})$/i.exec(String(v));
        if (!m) throw new Error("not a colour: " + v + " (use #RRGGBB)");
        var n = parseInt(m[1], 16);
        return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
    }

    function setText(L, txt) {
        var p = L.property("ADBE Text Properties").property("ADBE Text Document"), rtl = RTL.test(txt);
        function one(d) {
            d.text = txt;
            if (rtl) {   // right-to-left scripts: the Middle Eastern composer and paragraph direction (AE 2023+); else as is
                try { d.composerEngine = ComposerEngine.UNIVERSAL_TYPE_ENGINE; } catch (e) {}
                try { d.paragraphDirection = ParagraphDirection.DIRECTION_RIGHT_TO_LEFT; } catch (e2) {}
                try { if (d.justification === ParagraphJustification.LEFT_JUSTIFY) d.justification = ParagraphJustification.RIGHT_JUSTIFY; } catch (e3) {}
            }
            return d;
        }
        if (p.numKeys) { for (var k = 1; k <= p.numKeys; k++) p.setValueAtKey(k, one(p.keyValue(k))); }
        else p.setValue(one(p.value));
        return rtl ? "right to left" : "";
    }

    function setFont(L, ps) {   // a script the template's font lacks (Arabic in Inter Tight) needs its own font
        var p = L.property("ADBE Text Properties").property("ADBE Text Document");
        if (p.numKeys) { for (var k = 1; k <= p.numKeys; k++) { var d = p.keyValue(k); d.font = ps; p.setValueAtKey(k, d); } }
        else { var d2 = p.value; d2.font = ps; p.setValue(d2); }
        var got = p.value.font;
        if (got !== ps) throw new Error("font " + ps + " not installed (AE used " + got + ")");
        return ps;
    }

    function eachFill(g, col) {
        var n = 0;
        for (var i = 1; i <= g.numProperties; i++) {
            var q = g.property(i);
            if (q.matchName === "ADBE Vector Graphic - Fill") { q.property("ADBE Vector Fill Color").setValue(col); n++; }
            else if (q.propertyType !== PropertyType.PROPERTY) n += eachFill(q, col);
        }
        return n;
    }

    function setColor(L, v) {
        var col = rgb(v);
        if (L instanceof TextLayer) {
            var p = L.property("ADBE Text Properties").property("ADBE Text Document");
            if (p.numKeys) { for (var k = 1; k <= p.numKeys; k++) { var d = p.keyValue(k); d.fillColor = col; p.setValueAtKey(k, d); } }
            else { var d2 = p.value; d2.fillColor = col; p.setValue(d2); }
            return "text fill";
        }
        if (L instanceof ShapeLayer) {
            var n = eachFill(L.property("ADBE Root Vectors Group"), col);
            if (n) return n + " fill(s)";
        }
        var fx = L.property("ADBE Effect Parade"), f = null;
        for (var i = 1; i <= fx.numProperties; i++) if (fx.property(i).matchName === "ADBE Fill") { f = fx.property(i); break; }
        if (!f) f = fx.addProperty("ADBE Fill");
        f.property("ADBE Fill-0002").setValue(col);
        return "Fill effect";
    }

    var imported = {};
    function setFile(L, path) {
        var f = new File(path);
        if (!f.exists) throw new Error("file not found: " + path);
        if (!(L.source instanceof FootageItem) && !(L.source instanceof CompItem)) throw new Error(L.name + " has no source to replace");
        var it = imported[f.fsName] || (imported[f.fsName] = app.project.importFile(new ImportOptions(f)));
        var S = L.property("ADBE Transform Group").property("ADBE Scale"), s = S.value, ow = L.source.width * s[0] / 100, oh = L.source.height * s[1] / 100;
        L.replaceSource(it, false);
        if (it.width && it.height && !S.numKeys) {   // cover the box of the footage it replaces
            var k = Math.max(Math.abs(ow) / it.width, Math.abs(oh) / it.height) * 100;
            S.setValue([k * (s[0] < 0 ? -1 : 1), k * (s[1] < 0 ? -1 : 1)].concat(s.length > 2 ? [s[2]] : []));
        }
        return it.name;
    }

    function findIn(c, name) {
        for (var i = 1; i <= c.numLayers; i++) if (c.layer(i).name === name) return c.layer(i);
        return null;
    }

    // "Pre > Sub > Layer": walks the row's comp, duplicating each precomp on the way once per row (cache by path)
    function resolve(root, path, cache) {
        var parts = path.split(/\s*>\s*/), c = root, key = "";
        for (var i = 0; i < parts.length - 1; i++) {
            var L = findIn(c, parts[i]);
            if (!L || !(L.source instanceof CompItem)) return null;
            key += parts[i] + ">";
            if (!cache[key]) { var d = L.source.duplicate(); d.name = L.source.name + " · " + root.name.split(" · ").pop(); cache[key] = d; }
            if (L.source !== cache[key]) L.replaceSource(cache[key], false);
            c = cache[key];
        }
        return findIn(c, parts[parts.length - 1]);
    }

    function layerOf(template, key) { var path = key.split(":")[0]; return resolveExists(template, path) ? path : null; }
    function resolveExists(c, path) {
        var parts = path.split(/\s*>\s*/);
        for (var i = 0; i < parts.length - 1; i++) { var L = findIn(c, parts[i]); if (!L || !(L.source instanceof CompItem)) return false; c = L.source; }
        return !!findIn(c, parts[parts.length - 1]);
    }

    function title(row, i, pattern) {
        if (pattern) return String(pattern).replace(/\{([^}]+)\}/g, function (m, k) { return row[k] !== undefined ? String(row[k]) : m; });
        if (row.name !== undefined) return String(row.name);
        return "v" + (i + 1);
    }

    function make(template, rows, opts) {
        opts = opts || {};
        var out = [];
        for (var i = 0; i < rows.length; i++) {
            var row = rows[i], c = template.duplicate(), cache = {}, done = [], failed = [];
            c.name = template.name + " · " + title(row, i, opts.name);
            for (var key in row) {
                if (!row.hasOwnProperty(key) || key === "name") continue;
                var path = layerOf(template, key);
                if (!path) continue;   // row data (used in the name pattern), not a layer
                var kind = key.indexOf(":") > 0 ? key.split(":").pop().toLowerCase() : "text", val = row[key];
                try {
                    var L = resolve(c, path, cache), r = "";
                    if (kind === "text") { if (!(L instanceof TextLayer)) throw new Error("not a text layer"); r = setText(L, String(val)); }
                    else if (kind === "font") { if (!(L instanceof TextLayer)) throw new Error("not a text layer"); r = setFont(L, String(val)); }
                    else if (kind === "file") r = setFile(L, String(val));
                    else if (kind === "color") r = setColor(L, val);
                    else if (kind === "hide") { L.enabled = !(val === true || val === "true" || val === 1 || val === "1"); r = L.enabled ? "shown" : "hidden"; }
                    else throw new Error("unknown kind " + kind + " (text, font, file, color, hide)");
                    done.push(key + (r ? " (" + r + ")" : ""));
                } catch (e) { failed.push(key + ": " + e.message); }
            }
            out.push({ comp: c, name: c.name, done: done, failed: failed });
        }
        return out;
    }

    // keys of the rows that match no layer of the template (and are not used by the name pattern): likely a typo
    function unknown(template, rows, pattern) {
        var miss = {}, used = String(pattern || "");
        for (var i = 0; i < rows.length; i++) for (var k in rows[i]) {
            if (!rows[i].hasOwnProperty(k) || k === "name" || used.indexOf("{" + k + "}") >= 0) continue;
            if (!layerOf(template, k)) miss[k] = 1;
        }
        var o = []; for (var m in miss) if (miss.hasOwnProperty(m)) o.push(m);
        return o;
    }

    return { make: make, unknown: unknown, rgb: rgb };
})();
