"""Knowledge jobs (ADR-0102): audio/podcast, video, keyword research.

The Job API (root) creates a work folder per job
(`generated/wissen-jobs/<id>/`), starts `wissen_worker.py` as the service user
(sudo, nice) and then takes over the results as knowledge sources
(Markdown under docs/externe-quellen/<medien|recherche>/ + knowledge/sources/*.json),
followed by the knowledge pipeline + Qdrant index.
"""
from __future__ import annotations

import html
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from sprache import t  # ADR-0149: messages German/English per request

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
JOBS_DIR = REPO_ROOT / "generated" / "wissen-jobs"
KNOWLEDGE_SOURCES_DIR = REPO_ROOT / "knowledge" / "sources"
WORKER = HERE / "wissen_worker.py"
MAX_PARALLEL = {"media": 1, "crawl": 2}       # Whisper loads the CPU -- only one medium at a time

_lock = threading.Lock()
_save_source = None        # set by the Job API: (title, markdown, meta, job) -> source_id
_trigger = None            # set by the Job API: () -> Path (pipeline log)
_service_user = None


class WissenError(Exception):
    pass


def configure(save_source, trigger, service_user):
    global _save_source, _trigger, _service_user
    _save_source, _trigger, _service_user = save_source, trigger, service_user
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    # After a Job API restart: keep watching running workers (own systemd units),
    # take over finished ones, re-queue waiting ones.
    for d in JOBS_DIR.iterdir():
        f = d / "state.json"
        if not f.exists():
            continue
        st = json.loads(f.read_text())
        try:
            job = json.loads((d / "job.json").read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if st.get("status") == "queued":
            threading.Thread(target=_run, args=(d, job), daemon=True).start()
        elif st.get("status") in ("running", "importing"):
            threading.Thread(target=_watch, args=(d, job), daemon=True).start()


# --- Preview -----------------------------------------------------------------
# Services whose audio is DRM-protected: yt-dlp rejects them ("[DRM] ...").
# Not downloadable -- the user needs the podcast's RSS feed instead.
_DRM_HOSTS = ("spotify.com", "music.apple.com", "podcasts.apple.com")


def _og(url: str) -> tuple[str | None, str | None]:
    """og:title und og:description einer Seite lesen (für Titel und Showname)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Mnemosyneum-Wissen)"})
        with urllib.request.urlopen(req, timeout=15) as r:
            seite = r.read(200_000).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 -- resolving is only a help, never critical
        return None, None

    def meta(prop: str) -> str | None:
        m = re.search(r'(?:property|name)=["\']' + re.escape(prop) + r'["\'][^>]+content=["\']([^"\']+)', seite)
        return html.unescape(m.group(1).strip()) if m else None   # &amp; -> &
    return meta("og:title"), meta("og:description")


def _such_titel(url: str) -> list[str]:
    """Candidates for the feed search. For a Spotify episode og:title is the
    episode title -- that doesn't fit a podcast search. The show name is in
    og:description ("<Show> · Episode"); try that first."""
    titel, beschr = _og(url)
    kandidaten: list[str] = []
    if beschr:
        show = re.split(r"\s+·\s+", beschr)[0].strip()   # "<Show> · Episode" -> "<Show>"
        if show and show.lower() not in ("episode", "folge"):
            kandidaten.append(show)
    if titel:
        kandidaten.append(titel)
    return kandidaten


def _feed_suchen(titel: str) -> dict | None:
    """Öffentlichen RSS-Feed zu einem Podcast-Titel finden (fyyd, ohne Schlüssel)."""
    try:
        req = urllib.request.Request("https://api.fyyd.de/0.2/search/podcast?count=3&title=" + urllib.parse.quote(titel),
                                     headers={"User-Agent": "Mnemosyneum-Wissen/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read())
    except Exception:  # noqa: BLE001
        return None
    for pod in data.get("data", []):
        if pod.get("xmlURL"):
            return {"titel": pod.get("title"), "feed_url": pod["xmlURL"]}
    return None


def _drm_hinweis(url: str) -> dict:
    """For Spotify & co.: explain that the link can't be downloaded and -- if
    possible -- suggest the podcast's matching RSS feed. Some podcasts
    (e.g. Spotify exclusives) have no open feed at all; then only the
    explanation remains."""
    kandidaten = _such_titel(url)
    vorschlag = None
    for name in kandidaten:
        vorschlag = _feed_suchen(name)
        if vorschlag:
            break
    return {"type": "drm",
            "message": t("Dieser Link ist kopiergeschützt und lässt sich nicht direkt laden. "
                         "Podcasts fügst du über ihren RSS-Feed hinzu – dann kannst du jede Folge auswählen.",
                         "This link is copy-protected and can't be loaded directly. Add podcasts via their RSS "
                         "feed – then you can choose every episode."),
            "titel": kandidaten[0] if kandidaten else None, "vorschlag": vorschlag}


def preview(url: str) -> dict:
    """Detects a podcast feed (episode list), media page (title/duration/subtitles) or normal web page.
    Copy-protected services (Spotify, Apple) are detected and pointed to the RSS feed."""
    p = urllib.parse.urlsplit(url or "")
    if p.scheme not in ("http", "https") or not p.netloc:
        raise WissenError(t("Bitte eine vollständige http(s)://-Adresse angeben", "please give a complete http(s):// address"))
    host = p.netloc.lower().split("@")[-1].split(":")[0]
    if any(host == h or host.endswith("." + h) for h in _DRM_HOSTS):
        return _drm_hinweis(url)
    feed = _try_feed(url)
    if feed:
        return feed
    r = _as_service(["yt-dlp", "-J", "--no-playlist", "--no-warnings", url], timeout=120)
    if r.returncode == 0 and r.stdout.strip():
        try:
            m = json.loads(r.stdout)
        except json.JSONDecodeError:
            m = {}
        if m:
            subs = sorted(set(list((m.get("subtitles") or {}).keys())[:20]))
            auto = [k for k in (m.get("automatic_captions") or {}) if k.split("-")[0] in ("de", "en")][:6]
            video = bool(m.get("vcodec") and m.get("vcodec") != "none")
            return {"type": "media", "title": m.get("title"), "uploader": m.get("uploader") or m.get("channel"),
                    "duration_s": m.get("duration"), "video": video, "subtitles": subs, "auto_captions": auto,
                    "thumbnail": m.get("thumbnail"), "extractor": m.get("extractor_key")}
    return {"type": "page"}


def _try_feed(url: str) -> dict | None:
    try:
        import feedparser
    except ImportError:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mnemosyneum-Wissen/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            ctype = r.headers.get("Content-Type") or ""
            if not any(x in ctype for x in ("xml", "rss", "atom")) and not url.lower().endswith((".xml", ".rss", "/feed")):
                head = r.read(2048)
                if b"<rss" not in head and b"<feed" not in head:
                    return None
                body = head + r.read(20_000_000)
            else:
                body = r.read(20_000_000)
    except Exception:  # noqa: BLE001
        return None
    f = feedparser.parse(body)
    eps = []
    for e in f.entries[:200]:
        enc = next((l.get("href") for l in e.get("links", []) if l.get("rel") == "enclosure"), None)
        if not enc:
            continue
        eps.append({"title": e.get("title"), "published": e.get("published") or e.get("updated"),
                    "url": enc, "duration": e.get("itunes_duration"), "summary": re.sub(r"<[^>]+>", " ", e.get("summary", ""))[:300]})
    if not eps:
        return None
    return {"type": "feed", "title": f.feed.get("title"), "author": f.feed.get("author"), "episodes": eps}


def _as_service(cmd: list, timeout: int = 120):
    return subprocess.run(["sudo", "-u", _service_user, "-H"] + cmd, capture_output=True, text=True, timeout=timeout)


# --- Jobs --------------------------------------------------------------------
def _known_urls() -> list:
    urls = set()
    for f in KNOWLEDGE_SOURCES_DIR.glob("*.json"):
        try:
            s = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if s.get("origin_url"):
            urls.add(s["origin_url"])
        m = re.search(r"https?://\S+", s.get("description") or "")
        if m:
            urls.add(m.group(0).rstrip(").,"))
    return sorted(urls)


def create(kind: str, params: dict, client_id: str) -> dict:
    if kind not in ("media", "crawl"):
        raise WissenError(t("unbekannter Auftrag", "unknown job"))
    if not params.get("topic_id"):
        raise WissenError(t("Bitte ein Thema wählen", "please choose a topic"))
    if kind == "media":
        p = urllib.parse.urlsplit(params.get("url") or "")
        if p.scheme not in ("http", "https") or not p.netloc:
            raise WissenError(t("Bitte eine vollständige http(s)://-Adresse angeben", "please give a complete http(s):// address"))
        host = p.netloc.lower().split("@")[-1].split(":")[0]
        if any(host == h or host.endswith("." + h) for h in _DRM_HOSTS):
            # Would otherwise only fail in the background at yt-dlp's DRM block
            raise WissenError(t("Dieser Link ist kopiergeschützt (z. B. Spotify, Apple). "
                                "Füge den Podcast über seinen RSS-Feed hinzu – „Prüfen“ schlägt ihn vor.",
                                "This link is copy-protected (e.g. Spotify, Apple). Add the podcast via its RSS feed – "
                                "\"Check\" suggests it."))
        if params.get("model") not in (None, "", "base", "small", "medium"):
            raise WissenError(t("Whisper-Modell: base, small oder medium", "Whisper model: base, small or medium"))
    else:
        if len((params.get("query") or "").strip()) < 3:
            raise WissenError(t("Bitte ein Stichwort (mind. 3 Zeichen) angeben", "please give a keyword (at least 3 characters)"))
    jid = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    d = JOBS_DIR / jid
    d.mkdir(parents=True)
    # "kind" from the form (audio/video) must not overwrite the job type (media/crawl)
    # -- otherwise KeyError in _run and the job hangs in "queued" forever.
    media_kind = params.pop("kind", None)
    job = {"id": jid, "client": client_id, "created": time.time(), **params, "kind": kind}
    if media_kind:
        job["media_kind"] = media_kind
    if kind == "crawl":
        job["known_urls"] = _known_urls()
    (d / "job.json").write_text(json.dumps(job, ensure_ascii=False, indent=1))
    shutil.chown(d, _service_user)
    shutil.chown(d / "job.json", _service_user)
    _set_state(d, {"status": "queued", "kind": kind, "created": job["created"], "label": _label(job), "sources": []})
    threading.Thread(target=_run, args=(d, job), daemon=True).start()
    return status(jid)


def _label(job: dict) -> str:
    if job["kind"] == "crawl":
        return f"Recherche „{job['query']}“ (Tiefe {job.get('depth', 1)}, max. {job.get('max_pages', 15)} Seiten)"
    return (job.get("title") or job["url"])[:120]


def _set_state(d: Path, upd: dict):
    f = d / "state.json"
    st = json.loads(f.read_text()) if f.exists() else {}
    st.update(upd)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1))


def _running(kind: str) -> int:
    n = 0
    for d in JOBS_DIR.iterdir():
        f = d / "state.json"
        if f.exists():
            st = json.loads(f.read_text())
            if st.get("kind") == kind and st.get("status") == "running":
                n += 1
    return n


def _run(d: Path, job: dict):
    kind = job["kind"]
    while True:                       # queue: limits parallel jobs per type
        with _lock:
            if (d / "cancel").exists():
                _set_state(d, {"status": "cancelled"})
                return
            if _running(kind) < MAX_PARALLEL[kind]:
                _set_state(d, {"status": "running", "started": time.time()})
                break
        time.sleep(5)
    # Own systemd unit: keeps running even if the Job API restarts
    import pwd
    home = pwd.getpwnam(_service_user).pw_dir
    r = subprocess.run(["systemd-run", f"--unit=mnemo-wissen-{job['id']}", "--collect", f"--uid={_service_user}",
                        "--nice=15", "-p", "RuntimeMaxSec=21600", f"--setenv=HOME={home}",
                        f"--working-directory={d}", "python3", "-I", str(WORKER), kind, str(d)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        _set_state(d, {"status": "failed", "error": "Worker-Start fehlgeschlagen: " + r.stderr.strip()[:300]})
        return
    _watch(d, job)


def _unit_active(job: dict) -> bool:
    r = subprocess.run(["systemctl", "is-active", f"mnemo-wissen-{job['id']}"], capture_output=True, text=True)
    return r.stdout.strip() in ("active", "activating")


def _watch(d: Path, job: dict):
    while _unit_active(job):
        time.sleep(4)
    prog = _progress(d)
    if prog.get("status") not in ("done", "failed", "cancelled"):
        _set_state(d, {"status": "failed", "error": prog.get("error") or "Worker unerwartet beendet (Zeitlimit oder Absturz)"})
        return
    if prog.get("status") == "failed":
        _set_state(d, {"status": "failed", "error": prog.get("error")})
        return
    _set_state(d, {"status": "importing"})
    sources = []
    for md in sorted((d / "results").glob("*.md")) if (d / "results").exists() else []:
        meta = json.loads(md.with_suffix(".json").read_text())
        try:
            sources.append(_save_source(meta.pop("title"), md.read_text(), meta, job))
        except Exception as exc:  # noqa: BLE001
            _set_state(d, {"import_error": str(exc)})
        md.unlink(missing_ok=True)
        md.with_suffix(".json").unlink(missing_ok=True)
    st = json.loads((d / "state.json").read_text())
    sources = (st.get("sources") or []) + sources
    log = str(_trigger().relative_to(REPO_ROOT)) if sources else None
    final = "cancelled" if prog.get("status") == "cancelled" else "done"
    _set_state(d, {"status": final, "finished": time.time(), "sources": sources, "pipeline_log": log})
    shutil.rmtree(d / "results", ignore_errors=True)
    shutil.rmtree(d / "media", ignore_errors=True)


def _progress(d: Path) -> dict:
    try:
        return json.loads((d / "progress.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def status(jid: str) -> dict:
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", jid or ""):
        raise WissenError(t("unbekannter Auftrag", "unknown job"))
    d = JOBS_DIR / jid
    if not (d / "state.json").exists():
        raise WissenError(t("unbekannter Auftrag", "unknown job"))
    st = json.loads((d / "state.json").read_text())
    pr = _progress(d)
    return {"id": jid, **st, "step": pr.get("step"), "done": pr.get("done"), "total": pr.get("total"),
            "log": pr.get("log", [])[-15:], "error": st.get("error") or pr.get("error"),
            # Counters for the transparency display (how many visited/skipped)
            "visited": pr.get("visited"), "skipped_known": pr.get("skipped_known"),
            "skipped_shop": pr.get("skipped_shop"), "skipped_pr": pr.get("skipped_pr")}


def pipeline_status() -> dict:
    """Status of post-processing (embedding into searchable knowledge).

    A finished research/media job doesn't yet mean the knowledge
    is searchable -- a globally serialized pipeline takes care of that
    afterwards (scripts/knowledge-pipeline-run.sh). Its state used to be
    invisible in the UI ("Status nicht erkennbar"). We read it cheaply from
    the newest pipeline log instead of re-checking all sources: the pipeline
    itself writes lines like "... start: 101 offen, davon 101 frisch" there.

    Returns: {laeuft, offen, frisch} -- laeuft = the log is still being
    written (fresh mtime)."""
    reports = REPO_ROOT / "generated" / "reports"
    try:
        logs = sorted(reports.glob("knowledge-url-pipeline-*.log"),
                      key=lambda x: x.stat().st_mtime, reverse=True)
    except OSError:
        logs = []
    if not logs:
        return {"laeuft": False, "offen": 0, "frisch": 0}
    log = logs[0]
    laeuft = (time.time() - log.stat().st_mtime) < 120   # still writing -> running
    offen = frisch = 0
    try:
        # Only read the end; the last "offen" line counts.
        zeilen = log.read_text(errors="replace").splitlines()[-40:]
        for z in reversed(zeilen):
            m = re.search(r"(\d+) offen, davon (\d+) frisch", z)
            if m:
                offen, frisch = int(m.group(1)), int(m.group(2))
                break
    except OSError:
        pass
    return {"laeuft": laeuft, "offen": offen, "frisch": frisch}


def list_jobs(limit: int = 30) -> list:
    out = []
    for d in sorted(JOBS_DIR.iterdir(), reverse=True)[:limit]:
        try:
            out.append(status(d.name))
        except (WissenError, OSError, json.JSONDecodeError):
            continue
    return out


def cancel(jid: str) -> dict:
    status(jid)  # validates the ID
    f = JOBS_DIR / jid / "cancel"
    f.touch()
    shutil.chown(f, _service_user)
    return status(jid)
