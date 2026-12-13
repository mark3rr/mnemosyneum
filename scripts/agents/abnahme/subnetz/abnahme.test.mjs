// =============================================================================
// abnahme.test.mjs -- acceptance tests for "subnetz" (from the planner)
// -----------------------------------------------------------------------------
// Subnet calculator for IPv4/IPv6, see VERTRAG.md next to this file. Python's
// `ipaddress` is the oracle: every expected value is computed by python3 for random
// inputs of this run, so fixed answers cannot pass. Project modules are imported
// inside the tests, so a missing file fails each case with one short line.
// Run (cwd = project): node --test abnahme/abnahme.test.mjs   -- Node 18 compatible.
// First case set written WITHOUT a reference solution (Projektwerkstatt test 2026-12-13).
// =============================================================================
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const PROJEKT = resolve(process.env.WERKSTATT_PROJEKT || process.cwd());

async function modul(name) {
  const p = join(PROJEKT, name);
  assert.ok(existsSync(p), `${name} fehlt im Projektordner`);
  return import(pathToFileURL(p).href);
}

// --- Oracle: python3 ipaddress -------------------------------------------------------------
const ORAKEL_PY = String.raw`
import ipaddress, json, sys
art, eingabe, extra = sys.argv[1], sys.argv[2], sys.argv[3]
def v4(e):
    if "/" in e: a, p = e.split("/")
    else: a, m = e.split(); p = ipaddress.IPv4Network("0.0.0.0/" + m).prefixlen
    n = ipaddress.IPv4Network(f"{a}/{p}", strict=False); p = n.prefixlen
    if p >= 31: erster, letzter, hosts = (n[0], n[-1], n.num_addresses)
    else: erster, letzter, hosts = (n[1], n[-2], n.num_addresses - 2)
    privat = any(ipaddress.IPv4Address(a) in ipaddress.IPv4Network(x) for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
    return dict(adresse=a, praefix=p, maske=str(n.netmask), wildcard=str(n.hostmask), netz=str(n.network_address),
                broadcast=str(n.broadcast_address), erster=str(erster), letzter=str(letzter), hosts=hosts, privat=privat)
if art == "v4": print(json.dumps(v4(eingabe)))
elif art == "teile":
    n = ipaddress.IPv4Network(eingabe, strict=False)
    print(json.dumps([dict(netz=str(s.network_address), praefix=s.prefixlen, broadcast=str(s.broadcast_address)) for s in n.subnets(new_prefix=int(extra))]))
else:
    i = ipaddress.IPv6Interface(eingabe); n = i.network
    print(json.dumps(dict(adresse=i.ip.compressed, praefix=n.prefixlen, netz=n.network_address.compressed,
                          erster=n.network_address.compressed, letzter=n[-1].compressed, anzahl=str(n.num_addresses))))
`;
function orakel(art, eingabe, extra = "") {
  return JSON.parse(execFileSync("python3", ["-c", ORAKEL_PY, art, eingabe, String(extra)]).toString());
}

// --- Random inputs (new per run) -------------------------------------------------------------
const zz = (n) => Math.floor(Math.random() * n);
const v4zufall = () => [1 + zz(223), zz(256), zz(256), zz(256)].join(".");
const ZUF4 = Array.from({ length: 6 }, () => `${v4zufall()}/${1 + zz(30)}`);
const PRIV = [`10.${zz(256)}.${zz(256)}.${zz(256)}/${8 + zz(23)}`, `172.${16 + zz(16)}.${zz(256)}.${1 + zz(254)}/${12 + zz(19)}`,
  `192.168.${zz(256)}.${1 + zz(254)}/${16 + zz(15)}`];
const hex = () => zz(0x10000).toString(16);
const v6zufall = () => {
  const b = ["2001", "db8", hex(), "0", "0", hex(), "0", hex()];          // runs of zero blocks
  if (zz(2)) b[5] = "0";                                               // sometimes a longer run
  return b.join(":");
};
const ZUF6 = Array.from({ length: 4 }, () => `${v6zufall()}/${32 + zz(97)}`);

// --- 1. IPv4 -----------------------------------------------------------------------------
test("IPv4: Zufallsnetze /1 bis /30 wie Pythons ipaddress", async () => {
  const { analysiere } = await modul("ipv4.js");
  for (const e of ZUF4) assert.deepEqual(analysiere(e), orakel("v4", e), `analysiere("${e}")`);
});

test("IPv4: Sonderfälle /0, /31, /32 und Leerzeichen am Rand", async () => {
  const { analysiere } = await modul("ipv4.js");
  const a = v4zufall();
  for (const e of [`${a}/0`, `${a}/31`, `${a}/32`]) assert.deepEqual(analysiere(e), orakel("v4", e), `analysiere("${e}")`);
  assert.deepEqual(analysiere(`  ${a}/24  `), orakel("v4", `${a}/24`), "Leerzeichen am Rand werden ignoriert");
});

test("IPv4: Punktmaske statt /n", async () => {
  const { analysiere } = await modul("ipv4.js");
  for (const p of [8, 20, 27]) {
    const maske = orakel("v4", `0.0.0.0/${p}`).maske;
    const e = `${v4zufall()} ${maske}`;
    assert.deepEqual(analysiere(e), orakel("v4", e), `analysiere("${e}")`);
  }
});

test("IPv4: privat nur in RFC-1918-Netzen", async () => {
  const { analysiere } = await modul("ipv4.js");
  for (const e of PRIV) assert.equal(analysiere(e).privat, true, `${e} ist privat`);
  for (const e of [`8.8.${zz(256)}.${zz(256)}/24`, `172.32.${zz(256)}.1/16`, `100.64.${zz(256)}.1/10`])
    assert.equal(analysiere(e).privat, false, `${e} ist nicht privat`);
});

test("IPv4: ungültige Eingaben werfen verständliche Fehler", async () => {
  const { analysiere } = await modul("ipv4.js");
  for (const [e, muster] of [["300.1.2.3/24", /300\.1\.2\.3/], ["10.0.0.1/33", /33/], ["10.0.0.1 255.0.255.0", /255\.0\.255\.0/],
    ["hallo/24", /hallo/], ["10.0.0/24", /10\.0\.0/]])
    assert.throws(() => analysiere(e), muster, `analysiere("${e}") soll einen Fehler mit ${muster} werfen`);
});

test("IPv4: teile -- Teilnetze wie Pythons subnets()", async () => {
  const { teile } = await modul("ipv4.js");
  const e = `${v4zufall()}/${18 + zz(5)}`;
  const neu = 24 + zz(4);
  assert.deepEqual(teile(e, neu), orakel("teile", e, neu), `teile("${e}", ${neu})`);
  assert.deepEqual(teile(`${v4zufall()}/32`, 32).length, 1, "/32 in /32 ergibt genau ein Netz");
});

test("IPv4: teile -- Fehler bei kleinerem Präfix und bei zu vielen Netzen", async () => {
  const { teile } = await modul("ipv4.js");
  assert.throws(() => teile("10.0.0.0/24", 20), /20/, "neues Präfix kleiner als das alte");
  assert.throws(() => teile("10.0.0.0/24", 33), /33/, "neues Präfix über 32");
  assert.throws(() => teile("10.0.0.0/8", 24), /1024/, "mehr als 1024 Teilnetze");
});

// --- 2. IPv6 -----------------------------------------------------------------------------
test("IPv6: Zufallsnetze wie Pythons ipaddress (kurze Form nach RFC 5952)", async () => {
  const { analysiere6 } = await modul("ipv6.js");
  for (const e of ZUF6) assert.deepEqual(analysiere6(e), orakel("v6", e), `analysiere6("${e}")`);
});

test("IPv6: lange Schreibweise, Großbuchstaben, /0 und /128", async () => {
  const { analysiere6 } = await modul("ipv6.js");
  const lang = `2001:0DB8:0000:0000:${hex().padStart(4, "0").toUpperCase()}:0000:0000:0001`;
  for (const e of [`${lang}/64`, `${lang}/128`, `::/0`, `::1/128`, `fe80::${hex()}/10`])
    assert.deepEqual(analysiere6(e), orakel("v6", e), `analysiere6("${e}")`);
});

test("IPv6: ungültige Eingaben werfen verständliche Fehler", async () => {
  const { analysiere6 } = await modul("ipv6.js");
  for (const [e, muster] of [["2001:db8::1/129", /129/], ["2001:db8:::1/64", /2001:db8:::1/], ["2001:db8::g1/64", /2001:db8::g1/],
    ["1:2:3:4:5:6:7:8:9/64", /1:2:3:4:5:6:7:8:9/]])
    assert.throws(() => analysiere6(e), muster, `analysiere6("${e}") soll einen Fehler mit ${muster} werfen`);
});

// --- 3. The page in a real browser -----------------------------------------------------
const PW_MODUL = process.env.WERKSTATT_PLAYWRIGHT || "/opt/mnemosyneum-node/node_modules/playwright-core/index.mjs";
const CHROMIUM = process.env.WERKSTATT_CHROMIUM ?? "/usr/bin/chromium";
const KURZ = 10000;
let browserZusage = null, httpServer = null;

async function seiteStarten() {
  const http = await import("node:http");
  const { extname, sep } = await import("node:path");
  const typen = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css" };
  httpServer = http.createServer((req, res) => {
    const pfad = decodeURIComponent(new URL(req.url, "http://x").pathname);
    const d = resolve(PROJEKT, "." + (pfad.endsWith("/") ? pfad + "index.html" : pfad));
    if (!d.startsWith(PROJEKT + sep) || !existsSync(d)) { res.writeHead(404); return res.end(); }
    try { res.writeHead(200, { "content-type": typen[extname(d)] || "application/octet-stream" }); res.end(readFileSync(d)); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise((ok) => httpServer.listen(0, "127.0.0.1", ok));
  return `http://127.0.0.1:${httpServer.address().port}/`;
}
function browser() {
  browserZusage ??= (async () => {
    let chromium;
    try { ({ chromium } = await import(PW_MODUL)); }
    catch (e) { throw new Error(`Playwright nicht ladbar (${PW_MODUL}): ${e.message.split("\n")[0]}`); }
    const b = await chromium.launch(CHROMIUM && existsSync(CHROMIUM) ? { executablePath: CHROMIUM } : {});
    return { b, url: await seiteStarten() };
  })();
  return browserZusage;
}
test.after(async () => {
  if (browserZusage) { try { (await browserZusage).b.close(); } catch {} }
  if (httpServer) httpServer.close();
});

async function neueSeite() {
  assert.ok(existsSync(join(PROJEKT, "index.html")), "index.html fehlt im Projektordner");
  const { b, url } = await browser();
  const ctx = await b.newContext();
  const page = await ctx.newPage();
  const fehler = [];
  page.on("pageerror", (e) => fehler.push(e.message));
  page.on("dialog", (d) => { fehler.push(`Dialog „${d.message()}“ -- Meldungen gehören in #fehler`); d.dismiss().catch(() => {}); });
  await page.goto(url + "index.html");
  const el = async (sel) => {
    const l = page.locator(sel);
    assert.ok(await l.count() > 0, `Element ${sel} fehlt (VERTRAG.md, Abschnitt Oberfläche)`);
    return l.first();
  };
  const s = {
    page,
    async text(sel) { return ((await (await el(sel)).textContent()) || "").trim(); },
    async rechne(eingabe) {
      await (await el("#eingabe")).fill(eingabe); await (await el("#berechnen")).click();
      try { await page.waitForFunction(() => document.querySelector("#netz")?.textContent.trim() || document.querySelector("#fehler")?.textContent.trim(), null, { timeout: KURZ }); }
      catch { assert.fail("nach „Berechnen“ zeigen #netz und #fehler nichts"); }
    },
    async teile(praefix) {
      await (await el("#teilen-praefix")).fill(String(praefix)); await (await el("#teilen")).click();
      try { await page.waitForFunction(() => document.querySelectorAll(".subnetz").length || document.querySelector("#fehler")?.textContent.trim(), null, { timeout: KURZ }); }
      catch { assert.fail("nach „Teilen“ gibt es keine .subnetz-Elemente und keinen Text in #fehler"); }
      return page.$$eval(".subnetz", (xs) => xs.map((x) => x.textContent.trim()));
    },
    async fertig() { assert.deepEqual(fehler, [], "JavaScript-Fehler oder Dialoge auf der Seite"); await ctx.close(); },
  };
  return s;
}

test("Oberfläche: IPv4 berechnen und aufteilen", async () => {
  const s = await neueSeite();
  const e = `${v4zufall()}/${20 + zz(4)}`;
  const o = orakel("v4", e);
  await s.rechne(e);
  assert.equal(await s.text("#fehler"), "", "#fehler bleibt bei gültiger Eingabe leer");
  for (const f of ["netz", "erster", "letzter", "maske", "wildcard", "broadcast"]) assert.equal(await s.text(`#${f}`), o[f], `#${f}`);
  assert.equal(await s.text("#hosts"), String(o.hosts), "#hosts");
  assert.equal(await s.text("#privat"), o.privat ? "ja" : "nein", "#privat");
  const neu = o.praefix + 2;
  assert.deepEqual(await s.teile(neu), orakel("teile", e, neu).map((t) => `${t.netz}/${t.praefix}`), ".subnetz-Liste");
  assert.equal((await s.teile(o.praefix + 1)).length, 2, "die vorherige Liste wird ersetzt, nicht ergänzt");
  await s.fertig();
});

test("Oberfläche: IPv6 berechnen", async () => {
  const s = await neueSeite();
  const e = ZUF6[0];
  const o = orakel("v6", e);
  await s.rechne(e);
  for (const f of ["netz", "erster", "letzter"]) assert.equal(await s.text(`#${f}`), o[f], `#${f}`);
  assert.equal(await s.text("#hosts"), o.anzahl, "#hosts zeigt die Anzahl");
  for (const f of ["maske", "wildcard", "broadcast", "privat"]) assert.equal(await s.text(`#${f}`), "–", `#${f} bei IPv6`);
  await s.fertig();
});

test("Oberfläche: ungültige Eingabe zeigt eine Meldung in #fehler", async () => {
  const s = await neueSeite();
  await (await s.page.locator("#eingabe")).fill("10.0.0.1/40");
  await s.page.locator("#berechnen").click();
  try { await s.page.waitForFunction(() => /40/.test(document.querySelector("#fehler")?.textContent || ""), null, { timeout: KURZ }); }
  catch { assert.fail("#fehler nennt das ungültige Präfix 40 nicht"); }
  await s.fertig();
});
