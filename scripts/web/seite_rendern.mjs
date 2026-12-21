// =============================================================================
// seite_rendern.mjs -- render a public web page with JavaScript, safely (ADR-0193)
// -----------------------------------------------------------------------------
// Loads a PUBLIC http(s) page in headless Chromium (so JS-built pages become
// readable) and prints {title, text, url} as one JSON line. Used by the MCP tool
// web_seite_rendern (scripts/mcp/mnemo_mcp.py) via the sandbox wrapper
// scripts/web/rendern_sandbox.sh. Stand-alone too:
//   WERKSTATT_CHROMIUM=/usr/bin/chromium node scripts/web/seite_rendern.mjs <url> [maxZeichen]
//
// Why the SSRF defense lives IN THE BROWSER, not only on the input URL:
//   A rendered page runs its own JavaScript and can fetch/XHR/<img> to ANY
//   address -- including 127.0.0.1:5060/5070/8888 and the home LAN. Checking only
//   the input URL is not enough. OS-level IP filtering (systemd IPAddressDeny)
//   was found INEFFECTIVE in this managed-container host (loopback still
//   reachable), so we do not rely on it. Instead every request the page makes is
//   intercepted here (context.route) and ABORTED unless its host resolves to
//   exclusively public IPs -- independent of the kernel, and DNS-rebinding safe
//   because we resolve and check the actual addresses, not just the hostname.
// Process isolation (unprivileged user, timeout, private tmp) is added by the
// wrapper; this file is the request allowlist.
//
// Playwright/Chromium come from the server's own install, like the workshop's
// look checks (scripts/agents/abnahme/_optik): playwright-core under
// /opt/mnemosyneum-node, the system Chromium at /usr/bin/chromium.
// Dependencies: Node (>=18) and playwright-core only.
// =============================================================================
import dns from "node:dns/promises";
import net from "node:net";

const PW_MODUL = process.env.WERKSTATT_PLAYWRIGHT || "/opt/mnemosyneum-node/node_modules/playwright-core/index.mjs";
const CHROMIUM = process.env.WERKSTATT_CHROMIUM || "/usr/bin/chromium";
const URL_ARG = process.argv[2] || "";
const MAX = Math.max(200, Math.min(8000, parseInt(process.argv[3] || "4000", 10) || 4000));
const LADEN_TIMEOUT = 20000;   // ms for navigation
const GESAMT_TIMEOUT = 35000;  // ms hard cap for the whole run

// --- SSRF guard: a host is allowed only if ALL its IPs are public -------------
function istPrivat(ip) {
  const v = net.isIP(ip);
  if (v === 4) {
    const o = ip.split(".").map(Number);
    return (
      o[0] === 127 ||                                   // loopback
      o[0] === 10 ||                                    // private
      (o[0] === 172 && o[1] >= 16 && o[1] <= 31) ||     // private
      (o[0] === 192 && o[1] === 168) ||                 // private
      (o[0] === 169 && o[1] === 254) ||                 // link-local
      o[0] === 0 || o[0] >= 224                          // this-net / multicast / reserved
    );
  }
  if (v === 6) {
    const l = ip.toLowerCase();
    return (
      l === "::1" || l === "::" ||                      // loopback / unspecified
      l.startsWith("fe80") ||                           // link-local
      l.startsWith("fc") || l.startsWith("fd") ||       // unique-local
      l.startsWith("::ffff:")                            // IPv4-mapped -> treat cautiously
    );
  }
  return true;                                           // unknown form -> refuse
}

const aufloesCache = new Map();
async function hostOeffentlich(host) {
  if (!host) return false;
  if (net.isIP(host)) return !istPrivat(host);           // literal IP
  if (aufloesCache.has(host)) return aufloesCache.get(host);
  let ok = false;
  try {
    const adressen = await dns.lookup(host, { all: true });
    ok = adressen.length > 0 && adressen.every((a) => !istPrivat(a.address));
  } catch {
    ok = false;                                          // cannot resolve -> refuse
  }
  aufloesCache.set(host, ok);
  return ok;
}

function fertig(obj) {
  process.stdout.write(JSON.stringify(obj) + "\n");
}

async function main() {
  // Guard the entry URL up front (defense in depth; the route guard covers the rest).
  let ziel;
  try { ziel = new URL(URL_ARG); } catch { return fertig({ error: "ungültige Adresse" }); }
  if (ziel.protocol !== "http:" && ziel.protocol !== "https:") return fertig({ error: "nur http(s)-Adressen" });
  if (!(await hostOeffentlich(ziel.hostname))) return fertig({ error: "Adresse nicht öffentlich erreichbar (blockiert)" });

  let chromium;
  try { ({ chromium } = await import(PW_MODUL)); }
  catch (e) { return fertig({ error: `Playwright nicht ladbar: ${String(e.message).split("\n")[0]}` }); }

  const browser = await chromium.launch({
    executablePath: CHROMIUM,
    chromiumSandbox: false,          // OS-level isolation is the wrapper's job
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  try {
    const kontext = await browser.newContext({ javaScriptEnabled: true });
    // The real SSRF defense: allow a request only to a public host, abort the rest.
    await kontext.route("**/*", async (route) => {
      try {
        const u = new URL(route.request().url());
        if (u.protocol !== "http:" && u.protocol !== "https:") return route.abort();
        if (!(await hostOeffentlich(u.hostname))) return route.abort();
        return route.continue();
      } catch { return route.abort(); }
    });
    const seite = await kontext.newPage();
    await seite.goto(ziel.href, { waitUntil: "networkidle", timeout: LADEN_TIMEOUT });
    const titel = (await seite.title()) || "";
    const text = (await seite.evaluate(() => document.body?.innerText || "")).replace(/\s+/g, " ").trim();
    fertig({ title: titel.replace(/\s+/g, " ").trim(), text: text.slice(0, MAX), url: ziel.href });
  } finally {
    await browser.close().catch(() => {});
  }
}

// Hard overall timeout so a stuck page cannot hang the caller.
const wecker = setTimeout(() => { fertig({ error: "Zeitüberschreitung beim Rendern" }); process.exit(0); }, GESAMT_TIMEOUT);
main().then(() => { clearTimeout(wecker); process.exit(0); })
      .catch((e) => { clearTimeout(wecker); fertig({ error: String(e.message || e).split("\n")[0] }); process.exit(0); });
