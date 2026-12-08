// ndk.js - the App Installer protocol (NDK1, apps/deck/src/ndk_proto.h) for the browser, a twin of
// installer/deck_client.py. No dependencies: BigInt X25519, WebCrypto SHA-256 / HMAC. Runs in Chrome/Edge
// (Web Serial to the ESP32 relay) and in node >= 20 (tests: tests/test_ndk.mjs).
//
//   relay = new SerialRelay(port)           Web Serial port (or any {readable, writable}); SLIP 'D' = NDK1, 'C'/'R' = commands
//   await relay.command("status")           -> reply text; the ' *XX' checksum of nbt_esp32 >= 1.0.1 is checked
//   const dev = await pair(relay, "Laptop", onCode)   onCode("123 456"): show it, the iDrive shows the same
//   const s = await Session.open(relay, dev)          dev = {client_id, key} (hex), stored by the page
//   await s.info() / s.install(blob, onProgress, onWait) / s.remove(app) / s.rollback(app)

export const PORT = 50020;
export const HDR = 20, MACLEN = 16, CHUNK = 1024;
export const T = { PAIR_REQ: 1, PAIR_POLL: 2, HELLO: 3, INFO: 0x10, BEGIN: 0x11, DATA: 0x12, COMMIT: 0x13,
                   STATUS: 0x14, REMOVE: 0x15, ROLLBACK: 0x16, UNPAIR: 0x17 };
export const S = { OK: 0, NOT_ALLOWED: 1, BUSY: 2, PENDING: 3, DENIED: 4, UNKNOWN_CLIENT: 5 };
export const STATUS_NAMES = ["ok", "not allowed", "busy", "pending", "denied", "not paired", "bad name", "too big",
                             "bad request", "bad package", "failed", "bad mac", "replay", "no session"];

export class DeckError extends Error {}

const enc = new TextEncoder(), dec = new TextDecoder("latin1");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const crypto_ = globalThis.crypto;

// ---- bytes ------------------------------------------------------------------------------------------------------
export function concat(...parts) {
    const n = parts.reduce((a, p) => a + p.length, 0), out = new Uint8Array(n);
    let o = 0;
    for (const p of parts) { out.set(p, o); o += p.length; }
    return out;
}
export const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
export function unhex(s) {
    const out = new Uint8Array(s.length / 2);
    for (let i = 0; i < out.length; i++) out[i] = parseInt(s.substr(i * 2, 2), 16);
    return out;
}
export const random = (n) => crypto_.getRandomValues(new Uint8Array(n));
function eq(a, b) {
    if (a.length !== b.length) return false;
    let d = 0;
    for (let i = 0; i < a.length; i++) d |= a[i] ^ b[i];
    return d === 0;
}
const u16 = (v) => new Uint8Array([v & 255, (v >> 8) & 255]);
const u32 = (v) => new Uint8Array([v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255]);
const rd16 = (b, o) => b[o] | (b[o + 1] << 8);
const rd32 = (b, o) => (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0;

export async function sha256(data) { return new Uint8Array(await crypto_.subtle.digest("SHA-256", data)); }
export async function mac16(key, nonce, data) {
    const k = await crypto_.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    return new Uint8Array(await crypto_.subtle.sign("HMAC", k, concat(nonce, data))).slice(0, MACLEN);
}

// ---- X25519 (RFC 7748) ------------------------------------------------------------------------------------------
const P = 2n ** 255n - 19n, A24 = 121665n;
const mod = (a) => ((a % P) + P) % P;
function pow(b, e) {
    let r = 1n;
    b = mod(b);
    while (e > 0n) { if (e & 1n) r = (r * b) % P; b = (b * b) % P; e >>= 1n; }
    return r;
}
const le2int = (b) => b.reduceRight((a, x) => (a << 8n) | BigInt(x), 0n);
function int2le(v) {
    const out = new Uint8Array(32);
    for (let i = 0; i < 32; i++) { out[i] = Number(v & 255n); v >>= 8n; }
    return out;
}
export function x25519(scalar, point) {
    const k = Uint8Array.from(scalar);
    k[0] &= 248; k[31] &= 127; k[31] |= 64;
    const kn = le2int(k), u = le2int(Uint8Array.from(point, (x, i) => (i === 31 ? x & 127 : x)));
    let x2 = 1n, z2 = 0n, x3 = u, z3 = 1n, swap = 0n;
    for (let t = 254n; t >= 0n; t--) {
        const bit = (kn >> t) & 1n;
        if (swap ^ bit) { [x2, x3] = [x3, x2]; [z2, z3] = [z3, z2]; }
        swap = bit;
        const a = mod(x2 + z2), aa = (a * a) % P, b = mod(x2 - z2), bb = (b * b) % P, e = mod(aa - bb);
        const c = mod(x3 + z3), d = mod(x3 - z3), da = (d * a) % P, cb = (c * b) % P;
        x3 = mod((da + cb) * (da + cb)); z3 = mod(u * mod((da - cb) * (da - cb)));
        x2 = (aa * bb) % P; z2 = mod(e * (aa + A24 * e));
    }
    if (swap) { [x2, x3] = [x3, x2]; [z2, z3] = [z3, z2]; }
    return int2le((x2 * pow(z2, P - 2n)) % P);
}
export const BASE = int2le(9n);

export async function derive(shared, cpub, hpub, cid) {
    const key = await sha256(concat(enc.encode("NDK1 key"), shared, cpub, hpub, cid));
    const h = await sha256(concat(enc.encode("NDK1 code"), shared, cpub, hpub));
    return { key, code: ((h[0] * 2 ** 24) + (h[1] << 16) + (h[2] << 8) + h[3]) % 1000000 };
}

// ---- SLIP + relay replies -----------------------------------------------------------------------------------------
const END = 0xc0, ESC = 0xdb, ESC_END = 0xdc, ESC_ESC = 0xdd;
export function slipEncode(kind, data) {
    const out = [END];
    for (const b of concat(enc.encode(kind), data)) {
        if (b === END) out.push(ESC, ESC_END);
        else if (b === ESC) out.push(ESC, ESC_ESC);
        else out.push(b);
    }
    out.push(END);
    return new Uint8Array(out);
}
export class SlipDecoder {
    constructor() { this.buf = []; this.esc = false; }
    feed(data) {
        const frames = [];
        for (const b of data) {
            if (this.esc) { this.buf.push(b === ESC_END ? END : b === ESC_ESC ? ESC : b); this.esc = false; }
            else if (b === ESC) this.esc = true;
            else if (b === END) { if (this.buf.length) frames.push(new Uint8Array(this.buf)); this.buf = []; }
            else this.buf.push(b);
        }
        return frames;
    }
}
// "text *XX" -> {text, ok: true|false}; no tail -> ok: null (nbt_esp32 1.0.0)
export function replyCheck(raw) {
    const m = /^(.*) \*([0-9A-Fa-f]{2})$/s.exec(raw);
    if (!m) return { text: raw, ok: null };
    let x = 0;
    for (let i = 0; i < m[1].length; i++) x ^= m[1].charCodeAt(i) & 255;
    return { text: m[1], ok: x === parseInt(m[2], 16) };
}
// "ok nbt_esp32 1.0.2 wifi=up ssid=X ip=... hu=172.16.224.1 deck=50020 ..." -> {version, wifi, hu, deck, ...}
export function parseStatus(text) {
    const out = { raw: text, ok: text.startsWith("ok") };
    const w = text.split(" ");
    if (w[1] === "nbt_esp32") out.version = w[2];
    for (const kv of w) { const i = kv.indexOf("="); if (i > 0) out[kv.slice(0, i)] = kv.slice(i + 1); }
    return out;
}

export class SerialRelay {
    // port: an opened Web Serial port, or anything with readable/writable streams of Uint8Array
    constructor(port, timeoutMs = 700) {
        this.port = port; this.timeout = timeoutMs; this.dec = new SlipDecoder(); this.queue = []; this.waiters = [];
        this.writer = port.writable.getWriter();
        this.reader = port.readable.getReader();
        this.closed = false;
        this.pump = this._pump();
    }
    async _pump() {
        try {
            for (;;) {
                const { value, done } = await this.reader.read();
                if (done) break;
                for (const f of this.dec.feed(value)) {
                    this.queue.push(f);
                    if (this.queue.length > 64) this.queue.shift();           // RaceChrono 'L' lines pile up
                }
                this.waiters.splice(0).forEach((w) => w());
            }
        } catch (e) { this.error = e; }
        this.closed = true;
        this.waiters.splice(0).forEach((w) => w());
    }
    async _next(kind, deadline, match) {
        for (;;) {
            const i = this.queue.findIndex((f) => f[0] === kind.charCodeAt(0) && (!match || match(f.subarray(1))));
            if (i >= 0) return this.queue.splice(i, 1)[0].subarray(1);
            this.queue = this.queue.filter((f) => f[0] !== kind.charCodeAt(0));   // other answers: stale
            const left = deadline - Date.now();
            if (left <= 0 || this.closed) return null;
            await new Promise((r) => { this.waiters.push(r); setTimeout(r, Math.min(left, 100)); });
        }
    }
    async exchange(pkt, match, tries) {
        for (let t = 0; t < tries; t++) {
            await this.writer.write(slipEncode("D", pkt));
            const d = await this._next("D", Date.now() + this.timeout, match);
            if (d) return d;
            if (this.closed) break;
        }
        throw new DeckError("no answer through the ESP32 (relay status: Wi-Fi up? App Installer running on the car?)");
    }
    async command(text, timeoutMs = 3000, tries = 4) {
        let damaged = false, plain = null;
        for (let t = 0; t < tries; t++) {
            this.queue = this.queue.filter((f) => f[0] !== 0x52);
            await this.writer.write(slipEncode("C", enc.encode(text)));
            const d = await this._next("R", Date.now() + timeoutMs);
            if (!d) continue;
            const r = replyCheck(dec.decode(d));
            if (r.ok === true) return r.text;
            if (r.ok === false) damaged = true;
            else if (plain === null || r.text.length > plain.length) plain = r.text;
            await sleep(50);
        }
        if (plain !== null && !damaged) return plain;
        throw new DeckError(damaged ? "the ESP32 answers with damaged replies (USB cable?)" : "the ESP32 does not answer");
    }
    async close() {
        this.closed = true;
        try { await this.reader.cancel(); } catch (e) { /* already gone */ }
        try { this.reader.releaseLock(); this.writer.releaseLock(); } catch (e) { /* ignore */ }
        await this.pump;
    }
}

export function quote(v) {
    if (v.includes('"')) throw new DeckError('the ESP32 cannot take a double quote (") in SSID / password');
    return '"' + v + '"';
}

// ---- NDK1 link ----------------------------------------------------------------------------------------------------
export class Link {
    constructor(transport, cid) { this.t = transport; this.cid = cid; this.seq = 0; this.key = null; this.nonce = null; }
    async request(ptype, payload = new Uint8Array(0), key = null, nonce = null, tries = 8) {
        const seq = ++this.seq;
        let pkt = concat(enc.encode("NDK1"), new Uint8Array([ptype, 0]), u16(payload.length), this.cid, u32(seq), payload);
        if (key) pkt = concat(pkt, await mac16(key, nonce, pkt));
        const cid = this.cid;
        const match = (d) => d.length >= HDR && d[0] === 78 && d[1] === 68 && d[2] === 75 && d[3] === 49 &&
            d[4] === (ptype | 0x80) && eq(d.subarray(8, 16), cid) && rd32(d, 16) === seq;
        const d = await this.t.exchange(pkt, match, tries);
        const status = d[5], n = rd16(d, 6);
        if (d.length !== HDR + n && d.length !== HDR + n + MACLEN) throw new DeckError("malformed answer");
        const body = d.slice(HDR, HDR + n);
        const authed = key && d.length === HDR + n + MACLEN && eq(d.subarray(HDR + n), await mac16(key, nonce, d.subarray(0, HDR + n)));
        if (key && !authed && (status === S.OK || status === S.PENDING))
            throw new DeckError("answer is not signed by the paired head unit - refused");
        return { status, body, text: dec.decode(body) };
    }
    async hello(key) {
        const r = await this.request(T.HELLO);
        if (r.status !== S.OK || r.body.length !== 16) throw new DeckError("HELLO: " + why(r));
        this.key = key; this.nonce = r.body; this.seq = 0;
    }
    call(ptype, payload, tries = 8) { return this.request(ptype, payload, this.key, this.nonce, tries); }
}
const why = (r) => (STATUS_NAMES[r.status] || r.status) + (r.text ? " - " + r.text : "");

// ---- commands -------------------------------------------------------------------------------------------------------
export async function pair(transport, name, onCode, timeoutMs = 150000) {
    const secret = random(32), cpub = x25519(secret, BASE), cid = random(8);
    const link = new Link(transport, cid);
    const r = await link.request(T.PAIR_REQ, concat(cpub, enc.encode(name.replace(/[^\x20-\x7e]/g, "?").slice(0, 24))));
    if (r.status !== S.OK || r.body.length !== 32) throw new DeckError("pairing refused: " + why(r) +
        (r.status === S.NOT_ALLOWED ? " (open App Installer > Pair new device on the iDrive first)" : ""));
    const hpub = r.body, shared = x25519(secret, hpub);
    if (shared.every((x) => x === 0)) throw new DeckError("bad head unit key");
    const { key, code } = await derive(shared, cpub, hpub, cid);
    onCode(String(Math.floor(code / 1000)).padStart(3, "0") + " " + String(code % 1000).padStart(3, "0"));
    const end = Date.now() + timeoutMs;
    while (Date.now() < end) {
        await sleep(1000);
        const p = await link.request(T.PAIR_POLL, new Uint8Array(0), key, hpub.slice(0, 16));
        if (p.status === S.PENDING) continue;
        if (p.status === S.OK) return { client_id: hex(cid), key: hex(key), name, paired: new Date().toISOString() };
        throw new DeckError("pairing: " + why(p));
    }
    throw new DeckError("pairing: no decision on the iDrive screen");
}

// 'deck 1.1.0\napp NAME VERSION... backups=N\ngone NAME backups=N' (same as nbt_apps.parse_info)
export function parseInfo(text) {
    let deck = null;
    const apps = {};
    for (const line of text.split(/\r?\n/)) {
        const w = line.split(/\s+/).filter(Boolean);
        if (w.length >= 2 && w[0] === "deck") deck = w[1];
        else if (w.length >= 3 && w[0] === "app" && w[w.length - 1].startsWith("backups=")) {
            const ver = w.slice(2, -1).join(" ") || "-";
            apps[w[1]] = { version: ver === "-" ? null : ver, backups: parseInt(w[w.length - 1].slice(8), 10) || 0, gone: false };
        } else if (w.length === 3 && w[0] === "gone" && w[2].startsWith("backups=") && !(w[1] in apps))
            apps[w[1]] = { version: null, backups: parseInt(w[2].slice(8), 10) || 0, gone: true };
    }
    return { deck, apps };
}

export function pkgName(blob) {
    const magic = dec.decode(blob.subarray(0, 8));
    if (magic !== "NDKPKG1\n" || blob.length < 60) throw new DeckError("not an App Installer package (.pkg)");
    const str = (a, b) => dec.decode(blob.subarray(a, b)).replace(/\0+$/, "");
    return { name: str(8, 40), version: str(40, 56), files: rd32(blob, 56) };
}

export class Session {
    static async open(transport, dev) {
        const s = new Session(new Link(transport, unhex(dev.client_id)));
        await s.link.hello(unhex(dev.key));
        return s;
    }
    constructor(link) { this.link = link; }
    async info() {
        const r = await this.link.call(T.INFO);
        if (r.status !== S.OK) throw new DeckError("INFO: " + why(r));
        return { text: r.text, ...parseInfo(r.text) };
    }
    async waitDecision(reqId, onWait, timeoutMs = 150000) {
        if (onWait) onWait();
        const end = Date.now() + timeoutMs;
        while (Date.now() < end) {
            const r = await this.link.call(T.STATUS, u32(reqId));
            if (r.status !== S.PENDING) {
                if (r.status === S.OK) return r.text;
                throw new DeckError(why(r));
            }
            await sleep(1000);
        }
        throw new DeckError("no decision on the iDrive screen");
    }
    async install(blob, onProgress, onWait) {
        const { name } = pkgName(blob);
        const sha = await sha256(blob);
        let r = await this.link.call(T.BEGIN, concat(u32(blob.length), sha, enc.encode(name)));
        if (r.status !== S.OK) throw new DeckError("BEGIN: " + why(r));
        for (let off = 0; off < blob.length; off += CHUNK) {
            r = await this.link.call(T.DATA, concat(u32(off), blob.subarray(off, off + CHUNK)), 12);
            if (r.status !== S.OK) throw new DeckError("DATA @" + off + ": " + why(r));
            if (onProgress) onProgress(Math.min(off + CHUNK, blob.length), blob.length);
        }
        r = await this.link.call(T.COMMIT);
        if (r.status !== S.OK || r.body.length !== 4) throw new DeckError("COMMIT: " + why(r));
        return this.waitDecision(rd32(r.body, 0), onWait);
    }
    async _byName(ptype, what, app, onWait) {
        const r = await this.link.call(ptype, enc.encode(app));
        if (r.status !== S.OK || r.body.length !== 4) throw new DeckError(what + ": " + why(r));
        return this.waitDecision(rd32(r.body, 0), onWait);
    }
    remove(app, onWait) { return this._byName(T.REMOVE, "Remove", app, onWait); }
    rollback(app, onWait) { return this._byName(T.ROLLBACK, "Roll back", app, onWait); }
    async unpair() { return (await this.link.call(T.UNPAIR)).status; }
}

// one row per app, like nbt_apps.merge: catalog {name: {title, version}}, installed = parseInfo().apps or null
export function merge(catalog, installed, ours) {
    const names = new Set(Object.keys(catalog));
    if (installed) for (const n of Object.keys(installed)) if (ours.includes(n)) names.add(n);
    const rows = [];
    for (const n of [...names].sort((a, b) => (ours.includes(a) ? 0 : 1) - (ours.includes(b) ? 0 : 1) || a.localeCompare(b))) {
        const c = catalog[n], i = installed ? installed[n] : null, gone = !!(i && i.gone);
        let state;
        if (!installed) state = "?";
        else if (!i) state = "not installed";
        else if (gone) state = "removed (backup)";
        else if (!c) state = "on car only";
        else if ((i.version || "-") === c.version) state = "up to date";
        else if (i.version === null && c.version === "dev") state = "installed";
        else state = "update";
        rows.push({ name: n, title: c ? c.title : "", local: c ? c.version : "", car: !i || gone ? "" : i.version || "(no version)",
                    backups: i ? i.backups : 0, state, canInstall: !!c && !!installed,
                    canRemove: !!i && !gone && n !== "Deck", canRollback: !!i && i.backups > 0 });
    }
    return rows;
}
