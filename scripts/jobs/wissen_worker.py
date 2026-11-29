#!/usr/bin/env python3
"""Wissen-Worker (ADR-0102): holt externe Inhalte als unprivilegierter Dienstnutzer.

Läuft NICHT als root: die Job API startet ihn per
`sudo -u <service_user> python3 wissen_worker.py <auftrag> <arbeitsordner>`.
Er liest `job.json` aus dem Arbeitsordner, schreibt Fortschritt nach
`progress.json` und Ergebnisse nach `results/NNN.md` + `results/NNN.json`.
Die Job API (root) übernimmt die Ergebnisse danach als Wissensquellen.

Aufträge:
  media  -- Audio/Podcast/Video-URL: Untertitel (Video) oder Whisper-Transkript
  crawl  -- Stichwort-Recherche: SearXNG-Suche, Seiten abrufen, Links bis Tiefe N folgen
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import deque
from pathlib import Path

SEARXNG = os.environ.get("MNEMO_SEARXNG", "http://127.0.0.1:8888")
UA = "Mnemosyneum-Wissen/1.0 (privater Wissensspeicher; +https://github.com/)"
MAX_MEDIA_SECONDS = 4 * 3600
STOP = set("""und oder aber nach nach vor bei mit ohne für fur von vom zum zur der die das den dem des ein eine einer
eines einem wie was wer wann warum wo ist sind war auf aus über ueber unter durch gegen beim im in am an als auch nicht
the and for with from what how why when are was""".split())
SKIP_EXT = re.compile(r"\.(pdf|zip|jpe?g|png|gif|webp|svg|mp[34]|m4a|avi|mov|exe|dmg|docx?|xlsx?|pptx?)(\?|$)", re.I)

# --- Werbe-/Shop-/Katalogseiten aussortieren (Nutzerwunsch 2026-11-17) ----------------------
# Recherche soll Wissen sammeln, keine Produktkataloge (Beispiel: bei „Sauna"
# landeten Shop-/Katalogseiten im Wissen). Erkennung an drei Signalen; nur
# deren Kombination filtert, damit ein Ratgeber mit einem beiläufigen Preis
# NICHT fälschlich wegfällt.
# 1) Marktplätze/Preisvergleiche: ganze Domain raus.
SHOP_HOSTS = re.compile(
    r"(^|\.)(amazon|ebay|otto|idealo|geizhals|kaufland|shopping\.google|guenstiger|"
    r"billiger|preis(vergleich|\.de)|check24|booking|expedia|aliexpress|temu|shein|"
    r"etsy|kleinanzeigen|wish)\.", re.I)
# 2) Shop-typische Pfade in der Adresse.
SHOP_PFAD = re.compile(
    r"/(shop|store|produkt(e)?|product(s)?|artikel|kategorie|category|katalog|catalog|"
    r"collections?|warenkorb|cart|checkout|kasse|kaufen|bestellen|angebot(e)?|sortiment|"
    r"prospekt|preisliste)(/|$|\?)", re.I)
# 3) Shop-typische Formulierungen im Text.
SHOP_WORTE = re.compile(
    r"in den warenkorb|zum warenkorb|jetzt kaufen|jetzt bestellen|in den einkaufswagen|"
    r"add to cart|zzgl\.? versand|inkl\.? mwst|inkl\.? versand|kostenloser versand|"
    r"lieferzeit|sofort lieferbar|auf lager|art\.?-?nr|unverb\.? preisempfehlung|\buvp\b|"
    r"mengenrabatt|produktdetails|versandkosten", re.I)
# Preisangaben wie „1.299,00 €" oder „€ 19,99".
PREIS = re.compile(r"(€\s?\d[\d.]*[,.]\d{2})|(\d[\d.]*[,.]\d{2}\s?(€|eur\b))", re.I)


def ist_werbung_oder_katalog(url: str, text: str, titel: str) -> bool:
    """True, wenn die Seite wie ein Shop/Katalog/Werbung aussieht. Konservativ:
    Marktplatz-Domain reicht; sonst braucht es mehrere Signale zusammen."""
    if SHOP_HOSTS.search(urllib.parse.urlsplit(url).netloc):
        return True
    low = (titel + " " + text).lower()
    worte = len(SHOP_WORTE.findall(low))
    preise = len(PREIS.findall(text))
    pfad = bool(SHOP_PFAD.search(url))
    # Shop-Pfad + ein Kaufsignal -> Katalog; oder viele Kaufsignale/Preise zusammen.
    return (pfad and (worte >= 1 or preise >= 3)) or (worte >= 2 and preise >= 3)


# --- PR-/Pressemitteilungen aussortieren (Nutzerwunsch 2026-11-19) ----------------------
# Recherche „Künstliche Intelligenz" zog massenhaft Unternehmens-PR (Microsoft
# News Center) und Pressemitteilungen herein -- Marketing/Verlautbarung, kein
# Wissen. Bewusst NUR an Host, Adresse oder Titel erkannt (keine Textheuristik),
# damit ein echter Artikel, der eine Pressemitteilung bloß erwähnt, bleibt.
# 1) Reine PR-Verteiler/Newsrooms als ganze Domain.
PR_HOSTS = re.compile(
    r"(^|\.)(prnewswire|businesswire|presseportal|openpr|pressebox|lifepr|"
    r"newsaktuell|globenewswire|prweb|einpresswire)\.|"
    r"(^|\.)news\.microsoft\.|(^|\.)news-?center\.|(^|\.)newsroom\.", re.I)
# 2) Eindeutige PR-Pfade in der Adresse.
PR_PFAD = re.compile(
    r"/(press(e)?(-?(mitteilung(en)?|release(s)?|room|center|centre|meldung(en)?))?|"
    r"medienmitteilung(en)?|newsroom|news-?center)(/|$|\?)", re.I)
# 3) PR-typische Titel-Marker (Microsoft hängt „ | News Center Microsoft" an).
PR_TITEL = re.compile(r"\bnews center\b|pressemitteilung|press release|medienmitteilung", re.I)


def ist_pr_oder_presse(url: str, titel: str) -> bool:
    """True bei Unternehmens-PR/Pressemitteilung -- an Host, Adresse oder Titel."""
    if PR_HOSTS.search(urllib.parse.urlsplit(url).netloc):
        return True
    return bool(PR_PFAD.search(url) or PR_TITEL.search(titel or ""))


class Worker:
    def __init__(self, workdir: Path):
        self.dir = workdir
        self.job = json.loads((workdir / "job.json").read_text())
        self.results = workdir / "results"
        self.results.mkdir(exist_ok=True)
        self.n = 0
        self.state = {"status": "running", "step": "", "done": 0, "total": 0, "log": [], "started": time.time()}

    # --- Fortschritt ---------------------------------------------------------
    def progress(self, step: str | None = None, **kw):
        if step:
            self.state["step"] = step
            self.state["log"] = (self.state["log"] + [f"{time.strftime('%H:%M:%S')} {step}"])[-60:]
        self.state.update(kw)
        tmp = self.dir / "progress.tmp"
        tmp.write_text(json.dumps(self.state, ensure_ascii=False))
        tmp.replace(self.dir / "progress.json")

    def cancelled(self) -> bool:
        return (self.dir / "cancel").exists()

    def result(self, title: str, markdown: str, meta: dict):
        self.n += 1
        (self.results / f"{self.n:03d}.md").write_text(markdown.rstrip() + "\n")
        (self.results / f"{self.n:03d}.json").write_text(json.dumps({"title": title, **meta}, ensure_ascii=False))

    # --- Medien --------------------------------------------------------------
    def media(self):
        url = self.job["url"]
        model = self.job.get("model", "small")
        prefer = self.job.get("prefer", "auto")          # auto | subtitles | whisper
        lang = self.job.get("language") or None
        tmp = self.dir / "media"
        tmp.mkdir(exist_ok=True)
        self.progress("Metadaten abrufen …")
        meta = {}
        r = subprocess.run(["yt-dlp", "-J", "--no-playlist", "--no-warnings", url], capture_output=True, text=True, timeout=180)
        if r.returncode == 0 and r.stdout.strip():
            try:
                meta = json.loads(r.stdout)
            except json.JSONDecodeError:
                meta = {}
        title = self.job.get("title") or meta.get("title") or Path(urllib.parse.urlsplit(url).path).stem or "Medium"
        duration = meta.get("duration") or 0
        if duration and duration > MAX_MEDIA_SECONDS:
            raise RuntimeError(f"Zu lang ({duration // 60} min) -- höchstens {MAX_MEDIA_SECONDS // 3600} Stunden")
        info = {"origin_url": url, "uploader": meta.get("uploader") or meta.get("channel") or self.job.get("podcast"),
                "upload_date": meta.get("upload_date") or self.job.get("published"), "duration_s": duration,
                "kind": self.job.get("media_kind") or self.job.get("kind")}
        text, method = None, None
        has_video = bool(meta.get("vcodec") and meta.get("vcodec") != "none") or meta.get("extractor_key", "").lower() in ("youtube", "vimeo")
        if info["kind"] not in ("audio", "video"):
            info["kind"] = "video" if has_video else "audio"
        if prefer != "whisper" and (has_video or meta.get("subtitles") or meta.get("automatic_captions")):
            text, method = self._subtitles(url, meta, tmp)
        if text is None:
            if prefer == "subtitles":
                raise RuntimeError("Keine Untertitel gefunden (Option „nur Untertitel“ gewählt)")
            if self.cancelled():
                return
            self.progress("Audio herunterladen …")
            r = subprocess.run(["yt-dlp", "-f", "bestaudio/best", "--no-playlist", "--no-warnings", "--max-filesize", "1500M",
                                "-o", str(tmp / "audio.%(ext)s"), url], capture_output=True, text=True, timeout=3600)
            files = [p for p in tmp.iterdir() if p.name.startswith("audio.") and not p.name.endswith(".part")]
            if r.returncode != 0 or not files:
                raise RuntimeError("Download fehlgeschlagen: " + (r.stderr.strip().splitlines() or ["unbekannt"])[-1][:300])
            text, method, lang_found = self._whisper(files[0], model, lang, duration)
            info["language"] = lang_found
            for f in files:
                f.unlink(missing_ok=True)
        info["method"] = method
        md = self._media_markdown(title, url, info, text)
        self.result(title, md, info)
        self.progress("fertig", done=1, total=1)

    def _subtitles(self, url, meta, tmp):
        self.progress("Untertitel suchen …")
        subs = meta.get("subtitles") or {}
        auto = meta.get("automatic_captions") or {}
        orig = (meta.get("language") or "").split("-")[0]
        cands = []
        for code in ([orig] if orig else []) + ["de", "en"]:
            for k in subs:
                if k.split("-")[0] == code and k not in [c[0] for c in cands]:
                    cands.append((k, "Untertitel"))
        for code in ([orig] if orig else []) + ["de", "en"]:
            for k in (f"{code}-orig", code):
                if k in auto and k not in [c[0] for c in cands]:
                    cands.append((k, "automatische Untertitel"))
        for lang, kind in cands[:3]:
            for p in tmp.glob("subs*"):
                p.unlink()
            flag = "--write-subs" if kind == "Untertitel" else "--write-auto-subs"
            subprocess.run(["yt-dlp", "--skip-download", flag, "--sub-langs", lang, "--sub-format", "vtt/best",
                            "--convert-subs", "vtt", "--no-playlist", "--no-warnings", "-o", str(tmp / "subs.%(ext)s"), url],
                           capture_output=True, text=True, timeout=300)
            files = list(tmp.glob("subs*.vtt"))
            if files:
                text = _vtt_to_text(files[0].read_text(errors="replace"))
                if len(text) > 200:
                    return text, f"{kind} ({lang})"
        return None, None

    def _whisper(self, path: Path, model: str, lang, duration):
        self.progress(f"Transkribieren mit Whisper {model} (CPU) …", done=0, total=int(duration or 0))
        from faster_whisper import WhisperModel
        threads = max(2, min(8, (os.cpu_count() or 4) // 2))
        wm = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
        segments, info = wm.transcribe(str(path), language=lang, vad_filter=True, beam_size=1)
        total = int(info.duration or duration or 0)
        self.progress(total=total)
        out, last = [], 0.0
        for seg in segments:
            if self.cancelled():
                raise RuntimeError("abgebrochen")
            out.append((seg.start, seg.text.strip()))
            if time.time() - last > 5:
                self.progress(done=int(seg.end))
                last = time.time()
        text = _paragraphs(out)
        return text, f"Whisper {model} ({info.language}, {info.language_probability:.0%})", info.language

    @staticmethod
    def _media_markdown(title, url, info, text):
        dur = info.get("duration_s") or 0
        lines = [f"# {title}", "",
                 f"- Quelle: {url}",
                 f"- Art: {'Video' if info.get('kind') == 'video' else 'Audio/Podcast'}"]
        if info.get("uploader"):
            lines.append(f"- Von: {info['uploader']}")
        if info.get("upload_date"):
            d = str(info["upload_date"])
            lines.append(f"- Veröffentlicht: {d[:4]}-{d[4:6]}-{d[6:8]}" if re.fullmatch(r"\d{8}", d) else f"- Veröffentlicht: {d}")
        if dur:
            lines.append(f"- Dauer: {int(dur) // 3600}:{int(dur) % 3600 // 60:02d}:{int(dur) % 60:02d}")
        lines += [f"- Text: {info.get('method')}", "", "## Transkript", "", text]
        return "\n".join(lines)

    # --- Recherche -----------------------------------------------------------
    def crawl(self):
        q = self.job["query"].strip()
        depth = max(0, min(int(self.job.get("depth", 1)), 6))   # Obergrenze: über die Oberfläche bis 6 einstellbar
        max_pages = max(1, min(int(self.job.get("max_pages", 15)), 150))
        same_domain = bool(self.job.get("same_domain", True))
        lang = self.job.get("language", "de")
        known = set(self.job.get("known_urls") or [])
        terms = [t for t in (w.lower() for w in re.findall(r"\w{3,}", q)) if t not in STOP]
        need = max(1, -(-len(terms) * 6 // 10))          # mind. 60 % der Suchbegriffe im Text
        self.progress(f"Suche „{q}“ …", done=0, total=max_pages)
        seeds = []
        for page in range(1, 4):
            try:
                u = f"{SEARXNG}/search?" + urllib.parse.urlencode({"q": q, "format": "json", "language": lang, "pageno": page})
                with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30) as r:
                    res = json.load(r).get("results", [])
            except Exception as exc:  # noqa: BLE001
                if page == 1:
                    raise RuntimeError(f"Suchmaschine nicht erreichbar ({exc}) -- läuft der Container searxng?")
                break
            for x in res:
                url = x.get("url")
                if url and url not in seeds and not SKIP_EXT.search(url):
                    seeds.append(url)
            if len(seeds) >= max_pages * 2:
                break
        if not seeds:
            raise RuntimeError("Die Suche hat nichts gefunden")
        self.progress(f"{len(seeds)} Suchtreffer – Seiten werden gelesen …")
        # Tiefe > 0: nur die besten Treffer als Startpunkte, deren Links folgen; übrige Treffer als Reserve
        n_primary = max(3, -(-max_pages // (depth + 1)))
        queue = deque((u, 0, urllib.parse.urlsplit(u).netloc) for u in seeds[:n_primary])
        reserve = deque((u, 0, urllib.parse.urlsplit(u).netloc) for u in seeds[n_primary:])
        seen, hashes, robots, last_hit = set(), set(), {}, {}
        saved = skipped = skipped_shop = skipped_pr = 0
        while (queue or reserve) and saved < max_pages:
            if self.cancelled():
                break
            url, d, seed_host = (queue or reserve).popleft()
            url = url.split("#")[0]
            if url in seen or SKIP_EXT.search(url):
                continue
            seen.add(url)
            if url in known:
                skipped += 1
                continue
            host = urllib.parse.urlsplit(url).netloc
            if not self._allowed(url, robots):
                continue
            wait = 1.0 - (time.time() - last_hit.get(host, 0))   # höflich: max. 1 Abruf/s je Website
            if wait > 0:
                time.sleep(wait)
            last_hit[host] = time.time()
            html = _fetch(url)
            if not html:
                continue
            page = _extract(html, url)
            if not page:
                continue
            text = page["text"]
            if ist_werbung_oder_katalog(url, text, page.get("title") or ""):
                skipped_shop += 1
                continue          # Shop-/Katalog-/Werbeseite -- kein Wissen (Nutzerwunsch)
            if ist_pr_oder_presse(url, page.get("title") or ""):
                skipped_pr += 1
                continue          # Unternehmens-PR/Pressemitteilung -- kein Wissen (Nutzerwunsch)
            low = text.lower()
            hits = sum(low.count(t) for t in terms)
            covered = sum(1 for t in terms if t in low)
            head = ((page.get("title") or "") + " " + url).lower()
            if len(text) < 1200 or (terms and (covered < need or not any(t in head for t in terms))):
                continue          # zu kurz oder nicht zum Thema (Begriffe im Text + mind. einer in Titel/Adresse)
            h = hashlib.sha1(re.sub(r"\s+", " ", text[:4000]).encode()).hexdigest()
            if h in hashes:
                continue
            hashes.add(h)
            title = page.get("title") or host
            md = (f"# {title}\n\n- Quelle: {url}\n- Gefunden über Recherche: „{q}“ (Tiefe {d})\n"
                  + (f"- Autor: {page['author']}\n" if page.get("author") else "")
                  + (f"- Datum: {page['date']}\n" if page.get("date") else "")
                  + f"\n{text}\n")
            self.result(title, md, {"origin_url": url, "kind": "crawl", "query": q, "depth": d,
                                    "relevance_hits": hits, "chars": len(text)})
            saved += 1
            # Zähler live mitführen, damit die Oberfläche schon während des Laufs
            # zeigt, was übersprungen wurde (nicht erst am Ende).
            self.progress(f"gespeichert: {title[:70]}", done=saved,
                          skipped_known=skipped, skipped_shop=skipped_shop,
                          skipped_pr=skipped_pr, visited=len(seen))
            if d < depth:
                for link in _links(html, url, terms)[:12]:
                    lh = urllib.parse.urlsplit(link).netloc
                    if same_domain and lh != seed_host:
                        continue
                    if link not in seen:
                        queue.append((link, d + 1, seed_host))
        self.progress("fertig", done=saved, total=max_pages, skipped_known=skipped,
                      skipped_shop=skipped_shop, skipped_pr=skipped_pr, visited=len(seen))

    @staticmethod
    def _allowed(url, cache):
        p = urllib.parse.urlsplit(url)
        base = f"{p.scheme}://{p.netloc}"
        if not _public(url):
            return False
        if base not in cache:
            rp = urllib.robotparser.RobotFileParser()
            try:
                with _opener.open(urllib.request.Request(base + "/robots.txt", headers={"User-Agent": UA}), timeout=8) as r:
                    rp.parse(r.read().decode("utf-8", "replace").splitlines())
            except Exception:  # noqa: BLE001 -- kein robots.txt = erlaubt
                rp = None
            cache[base] = rp
        rp = cache[base]
        return rp is None or rp.can_fetch(UA, url)


# --- Hilfen ------------------------------------------------------------------
def _public(url: str) -> bool:
    """Nur öffentliche Adressen abrufen: kein localhost, kein Heimnetz, keine Link-Local-/Docker-Netze
    (sonst könnte eine präparierte Seite den Crawler auf interne Dienste lenken)."""
    import ipaddress
    import socket
    host = urllib.parse.urlsplit(url).hostname or ""
    if not host or host.endswith((".local", ".fritz.box", ".lan", ".internal", ".home")):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


class _PublicOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _public(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_PublicOnlyRedirect)


def _fetch(url: str) -> str | None:
    if not _public(url):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "de,en;q=0.7"})
        with _opener.open(req, timeout=20) as r:
            if "html" not in (r.headers.get("Content-Type") or ""):
                return None
            return r.read(5_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None


def _extract(html: str, url: str) -> dict | None:
    import trafilatura
    doc = trafilatura.bare_extraction(html, url=url, output_format="python", include_comments=False,
                                      include_tables=True, with_metadata=True, favor_precision=True)
    if not doc:
        return None
    d = doc if isinstance(doc, dict) else doc.as_dict()
    text = trafilatura.extract(html, url=url, output_format="markdown", include_comments=False,
                               include_tables=True, favor_precision=True) or d.get("text") or ""
    return {"text": text.strip(), "title": d.get("title"), "author": d.get("author"), "date": d.get("date")}


def _links(html: str, base: str, terms: list) -> list:
    out = []
    for href, label in re.findall(r'<a\s[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        u = urllib.parse.urljoin(base, href)
        if not u.startswith(("http://", "https://")) or SKIP_EXT.search(u):
            continue
        lab = re.sub(r"<[^>]+>", " ", label).lower()
        score = sum(t in lab or t in u.lower() for t in terms)
        if score:
            out.append((score, u))
    seen, res = set(), []
    for _s, u in sorted(out, key=lambda x: -x[0]):
        if u not in seen:
            seen.add(u)
            res.append(u)
    return res


def _vtt_to_text(vtt: str) -> str:
    """WebVTT -> Fließtext mit Zeitmarken; entfernt die Wiederholungen automatischer YouTube-Untertitel."""
    segs, cur_t, last = [], 0.0, ""
    for block in re.split(r"\n\s*\n", vtt):
        m = re.search(r"(\d+):(\d\d):(\d\d)[.,]\d+\s+-->", block) or re.search(r"(\d\d):(\d\d)[.,]\d+\s+-->", block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        cur_t = g[0] * 3600 + g[1] * 60 + g[2] if len(g) == 3 else g[0] * 60 + g[1]
        lines = [re.sub(r"<[^>]+>", "", ln).strip() for ln in block.splitlines()[1:] if "-->" not in ln]
        for ln in lines:
            if ln and ln != last and not last.endswith(ln):
                segs.append((cur_t, ln))
                last = ln
    return _paragraphs(segs)


def _paragraphs(segs: list, every: int = 120) -> str:
    """Segmente zu Absätzen mit Zeitmarke alle ~2 Minuten."""
    paras, buf, mark = [], [], None
    for t, s in segs:
        if mark is None:
            mark = t
        buf.append(s)
        if t - mark >= every and s.rstrip().endswith((".", "?", "!")):
            paras.append(f"[{_ts(mark)}] " + " ".join(buf))
            buf, mark = [], None
    if buf:
        paras.append(f"[{_ts(mark or 0)}] " + " ".join(buf))
    return "\n\n".join(paras)


def _ts(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def main() -> int:
    kind, workdir = sys.argv[1], Path(sys.argv[2])
    w = Worker(workdir)
    try:
        getattr(w, kind)()
        if w.cancelled():
            w.progress("abgebrochen", status="cancelled")
        else:
            w.progress(status="done")
    except Exception as exc:  # noqa: BLE001
        w.progress(f"Fehler: {exc}", status="failed", error=str(exc)[:500])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
