// test_ndk.mjs - ndk.js against the real App Installer daemon (apps/Deck/build/deck-host) on the host:
// X25519 vectors, relay reply checksum, then pair -> info -> install -> update -> rollback -> remove through a
// SLIP "serial" pair that a JS twin of the ESP32 relay forwards to the daemon over UDP. The iDrive screen is
// emulated through the daemon's state files (screen.txt / cmd), like apps/Deck/tests/test_deck.py.
//   node --test installer/web/tests/test_ndk.mjs      (after apps/deck/build.sh)
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import dgram from "node:dgram";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as ndk from "../ndk.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DAEMON = path.resolve(HERE, "..", "..", "vendor", "deck", "build", "deck-host");   // vendor/deck -> apps/deck
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

test("x25519 RFC 7748 vector", () => {
    const k = ndk.unhex("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4");
    const u = ndk.unhex("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c");
    assert.equal(ndk.hex(ndk.x25519(k, u)), "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552");
});

test("relay reply checksum and status", () => {
    const body = "ok nbt_esp32 1.0.2 wifi=up ssid=MyCar ip=172.16.224.5 rssi=-50 hu=172.16.224.1 deck=50020 tx=1";
    let x = 0;
    for (const c of body) x ^= c.charCodeAt(0);
    const good = body + " *" + x.toString(16).toUpperCase().padStart(2, "0");
    assert.deepEqual(ndk.replyCheck(good), { text: body, ok: true });
    assert.equal(ndk.replyCheck(body.slice(0, 40) + " *" + x.toString(16).padStart(2, "0")).ok, false);
    assert.equal(ndk.replyCheck("ok legacy").ok, null);
    const st = ndk.parseStatus(body);
    assert.equal(st.version, "1.0.2"); assert.equal(st.wifi, "up"); assert.equal(st.hu, "172.16.224.1"); assert.equal(st.deck, "50020");
});

test("slip roundtrip with escapes", () => {
    const data = new Uint8Array([1, 0xc0, 2, 0xdb, 3]);
    const f = new ndk.SlipDecoder().feed(ndk.slipEncode("D", data));
    assert.equal(f.length, 1); assert.equal(f[0][0], 68); assert.deepEqual(f[0].slice(1), data);
});

test("info parse and merge", () => {
    const i = ndk.parseInfo("deck 1.1.0\napp Deck 1.1.0 backups=2\napp OtherApp 2026-11-25 d930e2e+ c backups=0\ngone RCDash backups=1\n");
    assert.equal(i.deck, "1.1.0");
    assert.equal(i.apps.OtherApp.version, "2026-11-25 d930e2e+ c");
    assert.equal(i.apps.RCDash.gone, true);
    const rows = ndk.merge({ Deck: { title: "App Installer", version: "1.1.0" }, RCDash: { title: "RC", version: "1.1.0" } },
                           i.apps, ["Deck", "RCDash"]);
    assert.deepEqual(rows.map((r) => [r.name, r.state, r.canRemove, r.canRollback]),
                     [["Deck", "up to date", false, true], ["RCDash", "removed (backup)", false, true]]);
});

// ---- end to end ------------------------------------------------------------------------------------------------------
function makePkg(dir, name, version) {
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, name), "#!/bin/sh\necho " + version + "\n" + "x".repeat(3000), { mode: 0o755 });
    fs.writeFileSync(path.join(dir, name + ".manifest"), "name=" + name + "\n");
    fs.writeFileSync(path.join(dir, "version.txt"), version + "\n");
    const out = path.join(dir, "..", name + "-" + version + ".pkg");
    execFileSync("python3", ["-I", path.resolve(HERE, "..", "..", "deck_client.py"), "pack", dir, out], { stdio: "ignore" });
    return new Uint8Array(fs.readFileSync(out));
}

class Screen {
    constructor(state) { this.state = state; }
    text() { try { return fs.readFileSync(path.join(this.state, "screen.txt"), "utf8"); } catch { return ""; } }
    async cmd(line) {
        const p = path.join(this.state, "cmd");
        for (let i = 0; i < 100 && fs.existsSync(p); i++) await sleep(50);
        fs.writeFileSync(p, line + "\n");
    }
    async approveNext(check) {
        for (let i = 0; i < 1200; i++) {
            const first = this.text().split("\n", 1)[0];
            if (first.startsWith("id=") && first !== "id=0") {
                if (check) check(this.text());
                return this.cmd("approve " + first.slice(3));
            }
            await sleep(50);
        }
        throw new Error("no pending request: " + this.text());
    }
}

// the ESP32 relay in JS: two in-memory streams play the USB serial line, D frames go to the daemon over UDP
function fakeRelay(huPort) {
    const udp = dgram.createSocket("udp4");
    udp.bind(0, "127.0.0.1");
    let toPage;
    const readable = new ReadableStream({ start(c) { toPage = c; } });
    const sdec = new ndk.SlipDecoder();
    const reply = (t) => {
        let x = 0;
        for (const c of t) x ^= c.charCodeAt(0);
        toPage.enqueue(ndk.slipEncode("R", new TextEncoder().encode(t + " *" + x.toString(16).toUpperCase().padStart(2, "0"))));
    };
    udp.on("message", (m) => {
        toPage.enqueue(ndk.slipEncode("L", new TextEncoder().encode("RCD1 noise")));     // RaceChrono lines in between
        toPage.enqueue(ndk.slipEncode("D", new Uint8Array(m)));
    });
    const writable = new WritableStream({
        write(chunk) {
            for (const f of sdec.feed(chunk)) {
                if (f[0] === 68) udp.send(f.subarray(1), huPort, "127.0.0.1");
                else if (f[0] === 67) reply("ok nbt_esp32 9.9.9 wifi=up hu=127.0.0.1 deck=" + huPort);
            }
        },
    });
    return { port: { readable, writable }, close: () => { udp.close(); try { toPage.close(); } catch { /* closed */ } } };
}

test("pair, install, update, rollback, remove through the serial relay", { skip: !fs.existsSync(DAEMON) && "build apps/Deck first", timeout: 120000 }, async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "ndkjs."));
    const state = path.join(tmp, "state"), plugins = path.join(tmp, "plugins");
    fs.mkdirSync(plugins);
    const s = dgram.createSocket("udp4");
    await new Promise((r) => s.bind(0, "127.0.0.1", r));
    const huPort = s.address().port;
    s.close();
    const proc = spawn(DAEMON, ["serve", "--state", state, "--data", path.join(tmp, "data"), "--plugins", plugins, "--port", String(huPort)],
                       { stdio: "ignore" });
    const screen = new Screen(state);
    const relay = fakeRelay(huPort);
    const r = new ndk.SerialRelay(relay.port);
    try {
        for (let i = 0; i < 100 && !screen.text(); i++) await sleep(50);
        const st = ndk.parseStatus(await r.command("status"));
        assert.equal(st.deck, String(huPort));

        await assert.rejects(ndk.pair(r, "Test laptop", () => {}), /pairing refused: not allowed/);
        await screen.cmd("pair");
        await sleep(400);
        let shown = null;
        const approved = screen.approveNext((t) => assert.ok(shown && t.includes(shown.replace(" ", "")) || t.includes(shown), "codes match: " + t));
        const dev = await ndk.pair(r, "Test laptop", (c) => { shown = c; });
        await approved;
        assert.equal(dev.key.length, 64);

        const sess = await ndk.Session.open(r, dev);
        assert.ok((await sess.info()).deck);

        const v1 = makePkg(path.join(tmp, "src1", "WebTest"), "WebTest", "1.0");
        let a = screen.approveNext(), progress = 0;
        await sess.install(v1, (d) => { progress = d; });
        await a;
        assert.equal(progress, v1.length);
        assert.equal((await sess.info()).apps.WebTest.version, "1.0");
        assert.ok(fs.readFileSync(path.join(plugins, "WebTest", "WebTest"), "utf8").includes("echo 1.0"));

        const v2 = makePkg(path.join(tmp, "src2", "WebTest"), "WebTest", "2.0");
        a = screen.approveNext(); await sess.install(v2); await a;
        assert.equal((await sess.info()).apps.WebTest.version, "2.0");

        a = screen.approveNext(); await sess.rollback("WebTest"); await a;
        assert.equal((await sess.info()).apps.WebTest.version, "1.0");

        a = screen.approveNext(); await sess.remove("WebTest"); await a;
        const after = (await sess.info()).apps.WebTest;
        assert.ok(!after || after.gone);
        assert.ok(!fs.existsSync(path.join(plugins, "WebTest", "WebTest")));

        // a tampered key is refused by the daemon
        const bad = { ...dev, key: "00".repeat(32) };
        await assert.rejects((async () => { const b = await ndk.Session.open(r, bad); await b.info(); })(), /INFO|signed/);
    } finally {
        await r.close();
        relay.close();
        proc.kill();
        fs.rmSync(tmp, { recursive: true, force: true });
    }
});
