"""Live-Systemwerte für das Dashboard (ADR-0089).

Ein Hintergrund-Thread misst alle INTERVAL Sekunden CPU, RAM, Temperaturen,
GPU, Netzwerk und -- seltener -- Datenträger, Container, geladene
KI-Modelle und laufende Pipeline-Jobs. `snapshot()` liefert nur den
zwischengespeicherten Stand: ein Dashboard-Abruf kostet damit nichts,
egal wie viele Geräte gleichzeitig zuschauen.

Bewusst nur lesend und ohne Geheimnisse (keine Pfade zu Schlüsseln, keine
Umgebungsvariablen), weil der Endpunkt ohne API-Schlüssel im LAN/VPN
erreichbar ist.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

# --- Konfiguration: Messtakt, Netzwerkkarte, Datenträger ---------------------
INTERVAL = 2.0          # Sekunden zwischen schnellen Messungen
SLOW_EVERY = 5          # Datenträger/Container/Modelle nur jede 5. Runde
HISTORY = 90            # Punkte Verlauf (= 3 Minuten bei 2 s)
# Netzwerkkarte und Datenträger des Referenzsystems (siehe inventory/);
# auf anderer Hardware hier anpassen.
NET_IFACE = "enp42s0"
DISKS = [
    ("System", "/"),
    ("Archive", "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc"),
    ("Private", "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066"),
]
OLLAMA_PS = "http://localhost:11434/api/ps"

# --- Zustand (vom Mess-Thread geschrieben, von snapshot() gelesen) -----------
_lock = threading.Lock()
_state: dict = {}
_hist = {k: deque(maxlen=HISTORY) for k in ("cpu", "gpu", "ram", "net_rx", "net_tx")}
_started = False


# --- Messwerte: CPU, Temperatur, GPU, RAM, Netz, Datenträger -----------------
def _read(path: str) -> str:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def _cpu_times() -> tuple[int, int, list[tuple[int, int]]]:
    total = idle = 0
    cores = []
    for line in _read("/proc/stat").splitlines():
        if not line.startswith("cpu"):
            continue
        parts = [int(x) for x in line.split()[1:]]
        t, i = sum(parts[:8]), parts[3] + parts[4]
        if line.startswith("cpu "):
            total, idle = t, i
        else:
            cores.append((t, i))
    return total, idle, cores


def _temps() -> dict:
    out = {}
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        name = _read(str(h / "name"))
        t = _read(str(h / "temp1_input"))
        if t:
            key = {"k10temp": "cpu", "amdgpu": "igpu", "nvme": "nvme"}.get(name, name)
            out[key] = round(int(t) / 1000, 1)
    return out


def _gpu() -> dict | None:
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,"
             "temperature.gpu,power.draw,fan.speed,pstate", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
        )
        name, util, mu, mt, temp, power, fan, pstate = [x.strip() for x in r.stdout.strip().split(",")]
        num = lambda v: float(v) if v.replace(".", "", 1).isdigit() else None  # noqa: E731
        return {"name": name, "util": num(util), "mem_used": num(mu), "mem_total": num(mt),
                "temp": num(temp), "power": num(power), "fan": num(fan), "pstate": pstate}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _mem() -> dict:
    info = {}
    for line in _read("/proc/meminfo").splitlines():
        k, v = line.split(":", 1)
        info[k] = int(v.split()[0]) * 1024
    total, avail = info.get("MemTotal", 0), info.get("MemAvailable", 0)
    return {"total": total, "used": total - avail,
            "pct": round(100 * (total - avail) / total, 1) if total else 0}


def _net_bytes() -> tuple[int, int]:
    base = f"/sys/class/net/{NET_IFACE}/statistics/"
    return int(_read(base + "rx_bytes") or 0), int(_read(base + "tx_bytes") or 0)


def _disks() -> list[dict]:
    out = []
    for label, path in DISKS:
        try:
            u = shutil.disk_usage(path)
            out.append({"name": label, "total": u.total, "used": u.used,
                        "pct": round(100 * u.used / u.total, 1)})
        except OSError:
            pass
    return out


# --- Dienste: Container, Modelle, Jobs, Pipeline, iCloud ---------------------
def _containers() -> dict:
    # ps -a: ALLE Container (auch gestoppte), damit die Uebersichtsseite zeigt,
    # welche es gibt und welche laufen. total/healthy bleiben auf die LAUFENDEN
    # bezogen (Dashboard-Kurzanzeige unveraendert); gesamt = alle, items je mit
    # running-Flag.
    try:
        r = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"],
                           capture_output=True, text=True, timeout=10)
        rows = [l.split("\t", 1) for l in r.stdout.strip().splitlines() if "\t" in l]
        items = [{"name": n, "running": s.startswith("Up"),
                  "healthy": s.startswith("Up") and "unhealthy" not in s,
                  "status": s} for n, s in rows]
        items.sort(key=lambda i: (not i["running"], i["name"].lower()))   # laufende zuerst
        running = sum(i["running"] for i in items)
        return {"total": running, "healthy": sum(i["healthy"] for i in items),
                "gesamt": len(items), "items": items}
    except (OSError, subprocess.TimeoutExpired):
        return {"total": 0, "healthy": 0, "gesamt": 0, "items": []}


def _models() -> list[dict]:
    try:
        with urllib.request.urlopen(OLLAMA_PS, timeout=3) as r:
            data = json.load(r)
        return [{"name": m.get("name"), "size": m.get("size"),
                 "vram": m.get("size_vram"), "ctx": m.get("context_length")}
                for m in data.get("models", [])]
    except (OSError, ValueError):
        return []


def _jobs() -> list[dict]:
    """Laufende Wissens-Pipelines/Migrationen (systemd-Units mit mnemo-*)."""
    try:
        r = subprocess.run(
            ["systemctl", "list-units", "--type=service", "--state=running", "--no-legend",
             "--plain", "mnemo-*pipeline*", "mnemo-adr*", "knowledge-url-*", "mnemo-wiki-pipeline-*"],
            capture_output=True, text=True, timeout=5,
        )
        jobs = []
        for line in r.stdout.strip().splitlines():
            unit = line.split()[0]
            jobs.append({"unit": unit, "progress": _pipeline_progress()})
        return _agent_jobs() + jobs
    except (OSError, subprocess.TimeoutExpired):
        return []


_PHASES = {"ANALYSE": "Analyse", "PLANUNG": "Planung", "IMPLEMENTIERUNG": "Umsetzung",
           "TESTS": "Tests", "DOKUMENTATION": "Doku", "GIT": "Commit", "ABSCHLUSS": "Abschluss"}


def _agent_jobs() -> list[dict]:
    """Laufende Agent-Aufträge (mnemo sprint/task, Units mnemo-job-*) mit Titel und Phase.

    Vorher zeigte das Dashboard nur Wissens-Pipelines; während Claude-Aufträge liefen
    (Cloud-Modell, lokale CPU/GPU fast unbelastet), wirkte das System im Leerlauf.
    """
    try:
        r = subprocess.run(
            ["systemctl", "list-units", "--type=service", "--state=running", "--no-legend",
             "--plain", "mnemo-job-*"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    base = Path(__file__).resolve().parents[2] / "generated" / "mnemo-jobs"
    out = []
    for line in r.stdout.strip().splitlines():
        unit = line.split()[0]
        job_id = unit.removeprefix("mnemo-job-").removesuffix(".service")
        if not (base / job_id / "status.json").is_file():
            continue  # z. B. mnemo-job-api.service selbst
        title, phase = job_id, None
        try:
            title = json.loads((base / job_id / "status.json").read_text()).get("title") or job_id
        except (OSError, ValueError):
            pass
        try:
            raw = (base / job_id / "phase").read_text().strip()
            phase = _PHASES.get(raw, raw.title()) if raw else None
        except OSError:
            pass
        out.append({"unit": "Auftrag: " + title, "progress": phase, "job_id": job_id, "kind": "agent"})
    return out


def _pipeline_progress() -> str | None:
    """Letzte Fortschrittszeile des neuesten Pipeline-Logs (knowledge-pipeline-run.sh)."""
    reports = Path(__file__).resolve().parents[2] / "generated" / "reports"
    logs = sorted(
        [p for pat in ("knowledge-pipeline-run-*.log", "adr-*-migration-*.log", "knowledge-url-pipeline-*.log")
         for p in reports.glob(pat)],
        key=lambda p: p.stat().st_mtime, reverse=True,
    )
    if not logs:
        return None
    try:
        with open(logs[0], "rb") as f:
            f.seek(max(0, os.path.getsize(logs[0]) - 20000))
            tail = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for line in reversed(tail):
        if line.startswith("[pipeline-run]"):
            return line.split("] ", 1)[1].split(" ", 1)[1] if "] " in line else line
    return None


def _icloud() -> dict | None:
    """Kurzstatus der iCloud-Synchronisierung (ADR-0092) fürs Dashboard."""
    try:
        import icloud_manager
        st = icloud_manager.status()
    except Exception:  # noqa: BLE001
        return None
    if not st.get("apple_id"):
        return {"configured": False}
    ph, dr = st["photos"], st["drive"]
    return {"configured": True, "photos_phase": ph["phase"],
            "needs_auth": ph["phase"] == "needs_auth" or dr["needs_auth"] or dr["pending_code"],
            "reauth_due_days": st.get("reauth_due_days")}


def _nachtschicht() -> dict | None:
    """Kurzstatus der Nachtschicht (ADR-0107) für den Chip im Laufzeit-Bereich.

    Liest nur generated/nachtschicht/state.json (schreibt der Runner) und gibt
    Status, Grund und laufende Aufgabe weiter -- keine Inhalte, keine Meldungen
    der Aufgaben, weil dieser Endpunkt ohne API-Schlüssel erreichbar ist.
    """
    try:
        st = json.loads((Path(__file__).resolve().parents[2] / "generated" / "nachtschicht" / "state.json").read_text())
    except (OSError, ValueError):
        return None
    return {"status": st.get("status", "wartet"), "grund": str(st.get("grund", ""))[:80],
            "aufgabe": st.get("aufgabe", ""), "naechstes_fenster": st.get("naechstes_fenster")}


# --- Mess-Schleife (Hintergrund-Thread) --------------------------------------
def _loop() -> None:
    prev_cpu = _cpu_times()
    prev_net, prev_t = _net_bytes(), time.monotonic()
    rnd = 0
    slow: dict = {}
    while True:
        time.sleep(INTERVAL)
        try:
            cur = _cpu_times()
            dt_total = cur[0] - prev_cpu[0]
            cpu_pct = round(100 * (1 - (cur[1] - prev_cpu[1]) / dt_total), 1) if dt_total else 0.0
            cores = [round(100 * (1 - (ci - pi) / (ct - pt)), 0) if ct != pt else 0
                     for (ct, ci), (pt, pi) in zip(cur[2], prev_cpu[2])]
            prev_cpu = cur
            net, now = _net_bytes(), time.monotonic()
            el = now - prev_t
            rx, tx = (net[0] - prev_net[0]) / el, (net[1] - prev_net[1]) / el
            prev_net, prev_t = net, now
            mem = _mem()
            gpu = _gpu()
            if rnd % SLOW_EVERY == 0:
                slow = {"disks": _disks(), "containers": _containers(),
                        "models": _models(), "jobs": _jobs(), "icloud": _icloud(),
                        "nachtschicht": _nachtschicht()}
            rnd += 1
            load = os.getloadavg()
            with _lock:
                _hist["cpu"].append(cpu_pct)
                _hist["gpu"].append(gpu["util"] if gpu and gpu["util"] is not None else 0)
                _hist["ram"].append(mem["pct"])
                _hist["net_rx"].append(round(rx))
                _hist["net_tx"].append(round(tx))
                _state.clear()
                _state.update({
                    "ts": time.time(),
                    "interval": INTERVAL,
                    "uptime": float(_read("/proc/uptime").split()[0] or 0),
                    "hostname": os.uname().nodename,
                    "cpu": {"pct": cpu_pct, "cores": cores, "load": [round(x, 2) for x in load],
                            "threads": len(cores), "model": _cpu_model()},
                    "mem": mem,
                    "temps": _temps(),
                    "gpu": gpu,
                    "net": {"iface": NET_IFACE, "rx": round(rx), "tx": round(tx)},
                    **slow,
                    "history": {k: list(v) for k, v in _hist.items()},
                })
        except Exception:  # noqa: BLE001 -- the sampler must never die
            time.sleep(INTERVAL)


_CPU_MODEL: str | None = None


def _cpu_model() -> str:
    global _CPU_MODEL
    if _CPU_MODEL is None:
        _CPU_MODEL = next((l.split(":", 1)[1].strip() for l in _read("/proc/cpuinfo").splitlines()
                           if l.startswith("model name")), "")
    return _CPU_MODEL


# --- Öffentliche Schnittstelle für die Job API -------------------------------
def start() -> None:
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True, name="system-stats").start()


def snapshot() -> dict:
    with _lock:
        return json.loads(json.dumps(_state)) if _state else {"warming_up": True}
