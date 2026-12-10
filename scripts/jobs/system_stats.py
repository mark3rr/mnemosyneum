"""Live system values for the dashboard (ADR-0089).

A background thread measures CPU, RAM, temperatures, GPU, network and -- less often --
disks, containers, loaded AI models and running pipeline jobs every
INTERVAL seconds. `snapshot()` only returns the
cached state: a dashboard request therefore costs nothing,
no matter how many devices are watching at the same time.

Deliberately read-only and without secrets (no paths to keys, no
environment variables), because the endpoint is reachable without an API key
in the LAN/VPN.
"""
from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

# --- Configuration: sampling interval, network card, disks -------------------
INTERVAL = 2.0          # seconds between fast measurements
SLOW_EVERY = 5          # disks/containers/models only every 5th round
HISTORY = 90            # history points (= 3 minutes at 2 s)


def _default_iface() -> str:
    """Interface of the IPv4 default route, so no host-specific card name is hard-coded."""
    try:
        for line in Path("/proc/net/route").read_text().splitlines()[1:]:
            f = line.split()
            if f[1] == "00000000":
                return f[0]
    except OSError:
        pass
    return "eth0"


# Network card (auto-detected) and data disks of the reference system;
# adapt DISKS on other hosts.
NET_IFACE = os.environ.get("MNEMO_NET_IFACE") or _default_iface()
DISKS = [
    ("System", "/"),
    ("Archive", "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc"),
    ("Private", "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066"),
]
OLLAMA_PS = "http://localhost:11434/api/ps"

# --- State (written by the sampling thread, read by snapshot()) --------------
_lock = threading.Lock()
_state: dict = {}
_hist = {k: deque(maxlen=HISTORY) for k in ("cpu", "gpu", "ram", "net_rx", "net_tx")}
# Per-GPU utilisation history ("gpu0", "gpu1", ...), created on first sight of a card.
_gpu_hist: dict[str, deque] = {}
_started = False


# --- Measurements: CPU, temperature, GPU, RAM, network, disks ----------------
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


GPU_QUERY = ("index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,"
             "power.draw,power.limit,fan.speed,pstate")
GPU_FAN_CONF = Path("/etc/mnemosyneum/gpu-fan.conf")  # see scripts/gpu-fan-control.sh


def _num(v: str) -> float | None:
    """nvidia-smi prints "[N/A]" for values a card lacks (e.g. fan on passive cards)."""
    try:
        return float(v)
    except ValueError:
        return None


def _fan_conf() -> dict:
    """Host-local fan mapping of mnemosyneum-gpu-fan (shell KEY=value lines), {} without it."""
    conf = {}
    for line in _read(str(GPU_FAN_CONF)).splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            conf[k.strip()] = v.split("#", 1)[0].strip().strip('"')
    return conf


def _fans() -> list[dict]:
    """All spinning mainboard fans: label, RPM, PWM % and role.

    Role comes from the fan-control config: its GPU channels -> "gpu", its
    case channels -> "case"; a label containing "CPU" -> "cpu"; else "other".
    Headers reading 0 RPM (nothing connected) are left out.
    """
    conf = _fan_conf()
    roles = {c: "gpu" for c in conf.get("GPU_FAN_PWM", "").split()}
    roles.update({c: "case" for c in conf.get("GPU_FAN_CASE_PWM", "").split()})
    out = []
    for h in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        managed = _read(str(h / "name")) == conf.get("GPU_FAN_HWMON")
        for f in sorted(h.glob("fan*_input"), key=lambda p: int(p.name[3:-6])):
            n = f.name[3:-6]
            rpm = _read(str(f))
            if not rpm.isdigit() or int(rpm) == 0:
                continue
            label = _read(str(h / f"fan{n}_label")) or f"Fan {n}"
            pwm = _read(str(h / f"pwm{n}"))
            role = roles.get(n) if managed else None
            out.append({"label": label, "rpm": int(rpm),
                        "pwm_pct": round(int(pwm) * 100 / 255) if pwm.isdigit() else None,
                        "role": role or ("cpu" if "cpu" in label.lower() else "other")})
    return out


def _board_fans() -> list[int | None]:
    """RPM of the mainboard headers that cool passive GPUs, in GPU order.

    Passive data-centre cards report no fan of their own; their airflow comes
    from a header driven by mnemosyneum-gpu-fan. Its host-local config names
    the hwmon chip and one PWM channel per GPU (GPU_FAN_PWM="3 2" -> GPU0 on
    pwm3/fan3, GPU1 on pwm2/fan2). Without that config: empty list.
    """
    conf = _fan_conf()
    chip, channels = conf.get("GPU_FAN_HWMON"), conf.get("GPU_FAN_PWM", "").split()
    if not chip or not channels:
        return []
    hw = next((h for h in Path("/sys/class/hwmon").glob("hwmon*") if _read(str(h / "name")) == chip), None)
    if hw is None:
        return []
    return [int(r) if (r := _read(str(hw / f"fan{c}_input"))).isdigit() else None for c in channels]


def _gpus() -> list[dict]:
    """One dict per NVIDIA GPU (empty list without driver/card)."""
    try:
        r = subprocess.run(["nvidia-smi", f"--query-gpu={GPU_QUERY}", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    gpus = []
    for line in r.stdout.strip().splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) != 10:
            continue
        gpus.append({"index": int(f[0]), "name": f[1], "util": _num(f[2]), "mem_used": _num(f[3]),
                     "mem_total": _num(f[4]), "temp": _num(f[5]), "power": _num(f[6]),
                     "power_limit": _num(f[7]), "fan": _num(f[8]), "fan_rpm": None, "pstate": f[9]})
    # A single board header cools all cards -> report its RPM on each of them.
    fans = _board_fans()
    for i, g in enumerate(gpus):
        if fans:
            g["fan_rpm"] = fans[i] if i < len(fans) else fans[0] if len(fans) == 1 else None
    return gpus


def _gpu_summary(gpus: list[dict]) -> dict | None:
    """Aggregate under the old key "gpu", so clients that know only one GPU keep working.

    One card: that card unchanged. Several: utilisation averaged, memory and
    power summed, temperature/fan from the hottest card, name e.g. "2× <model>".
    """
    if not gpus:
        return None
    if len(gpus) == 1:
        return dict(gpus[0])
    vals = lambda k: [g[k] for g in gpus if g[k] is not None]  # noqa: E731
    hottest = max(gpus, key=lambda g: g["temp"] or 0)
    names = {g["name"] for g in gpus}
    return {"index": None, "count": len(gpus),
            "name": f"{len(gpus)}× {names.pop()}" if len(names) == 1 else " + ".join(g["name"] for g in gpus),
            "util": round(sum(vals("util")) / len(vals("util")), 1) if vals("util") else None,
            "mem_used": sum(vals("mem_used")) if vals("mem_used") else None,
            "mem_total": sum(vals("mem_total")) if vals("mem_total") else None,
            "temp": hottest["temp"], "power": round(sum(vals("power")), 1) if vals("power") else None,
            "power_limit": sum(vals("power_limit")) if vals("power_limit") else None, "fan": hottest["fan"],
            "fan_rpm": hottest["fan_rpm"], "pstate": hottest["pstate"]}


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


# --- Services: containers, models, jobs, pipeline, iCloud --------------------
def _containers() -> dict:
    # ps -a: ALL containers (including stopped ones), so the overview page shows
    # which exist and which are running. total/healthy stay related to the RUNNING
    # ones (dashboard short display unchanged); gesamt = all, items each with a
    # running flag.
    try:
        r = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"],
                           capture_output=True, text=True, timeout=10)
        rows = [l.split("\t", 1) for l in r.stdout.strip().splitlines() if "\t" in l]
        items = [{"name": n, "running": s.startswith("Up"),
                  "healthy": s.startswith("Up") and "unhealthy" not in s,
                  "status": s} for n, s in rows]
        items.sort(key=lambda i: (not i["running"], i["name"].lower()))   # running ones first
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
    """Running agent jobs (mnemo sprint/task, units mnemo-job-*) with title and phase.

    Before, the dashboard only showed knowledge pipelines; while Claude jobs were running
    (cloud model, local CPU/GPU almost idle), the system looked idle.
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
            continue  # e.g. mnemo-job-api.service itself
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
    """Short status of the iCloud sync (ADR-0092) for the dashboard."""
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
    """Short status of the night shift (ADR-0107) for the chip in the runtime area.

    Only reads generated/nachtschicht/state.json (written by the runner) and passes on
    status, reason and running task -- no content, no messages
    of the tasks, because this endpoint is reachable without an API key.
    """
    try:
        st = json.loads((Path(__file__).resolve().parents[2] / "generated" / "nachtschicht" / "state.json").read_text())
    except (OSError, ValueError):
        return None
    return {"status": st.get("status", "wartet"), "grund": str(st.get("grund", ""))[:80],
            "aufgabe": st.get("aufgabe", ""), "naechstes_fenster": st.get("naechstes_fenster")}


# One counter file per Ollama instance: the chat instance (card 0) and the coding
# instance (card 1). The dashboard shows the sum of both (ADR-0164, ADR-0172).
TOKEN_DATEIEN = [
    Path(__file__).resolve().parents[2] / "services" / "ki" / "ollama-zaehler" / "tokens.json",
    Path(__file__).resolve().parents[2] / "services" / "ki" / "ollama-zaehler-coder" / "tokens.json",
]
LIVE_MAX_ALTER = 6     # s; an older "live" entry means the generation has ended


def _lese_zaehler(pfad: Path) -> dict | None:
    """One counter file, or None when it is missing or unreadable."""
    try:
        return json.loads(pfad.read_text())
    except (OSError, ValueError):
        return None


def _tokens() -> dict | None:
    """Token numbers of both counters in front of Ollama (ADR-0164, scripts/rag/ollama_zaehler.py),
    added up: live rate, last generation, today, this week (Monday on), total.
    Only numbers and model names -- this endpoint is reachable without an API key."""
    daten = [d for d in (_lese_zaehler(p) for p in TOKEN_DATEIEN) if d is not None]
    if not daten:
        return None
    felder = ("ein", "aus", "einbettung", "anfragen")
    heute = datetime.date.today()
    woche = [(heute - datetime.timedelta(days=i)).isoformat() for i in range(heute.weekday() + 1)]

    def summe(tage: list[str]) -> dict:
        return {f: sum(d.get("tage", {}).get(t, {}).get(f, 0) for d in daten for t in tage) for f in felder}

    # Live: both cards may generate at once, so their rates add up; the model name comes from the busier one.
    lebendig = []
    for d in daten:
        live = d.get("live") or {}
        if time.time() - live.get("seit", 0) <= LIVE_MAX_ALTER and live.get("tok_s") is not None:
            lebendig.append(live)
    live_tok_s = sum(l["tok_s"] for l in lebendig) if lebendig else None
    live_modell = max(lebendig, key=lambda l: l["tok_s"]).get("modell") if lebendig else None
    # Last generation: the newest of the counters.
    letzte = max((d["letzte"] for d in daten if d.get("letzte")), key=lambda l: l.get("zeit", 0), default=None)
    tage_seit = sorted({t for d in daten for t in (d.get("tage") or {})})
    return {"live": live_tok_s, "live_modell": live_modell,
            "letzte": letzte,
            "heute": summe([heute.isoformat()]), "woche": summe(woche),
            "gesamt": {f: sum(d.get("gesamt", {}).get(f, 0) for d in daten) for f in felder},
            "seit": tage_seit[0] if tage_seit else None}


# --- Sampling loop (background thread) ---------------------------------------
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
            gpus = _gpus()
            gpu = _gpu_summary(gpus)
            if rnd % SLOW_EVERY == 0:
                slow = {"disks": _disks(), "containers": _containers(),
                        "models": _models(), "jobs": _jobs(), "icloud": _icloud(),
                        "nachtschicht": _nachtschicht()}
            rnd += 1
            load = os.getloadavg()
            with _lock:
                _hist["cpu"].append(cpu_pct)
                _hist["gpu"].append(gpu["util"] if gpu and gpu["util"] is not None else 0)
                for g in gpus:
                    _gpu_hist.setdefault(f"gpu{g['index']}", deque(maxlen=HISTORY)).append(g["util"] or 0)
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
                    "fans": _fans(),  # mainboard fans with role (cpu/gpu/case/other)
                    "gpu": gpu,      # summary (compat for single-GPU clients)
                    "gpus": gpus,    # one entry per card
                    "tokens": _tokens(),  # ADR-0164: every round -- the live rate changes per second
                    "net": {"iface": NET_IFACE, "rx": round(rx), "tx": round(tx)},
                    **slow,
                    "history": {k: list(v) for k, v in {**_hist, **_gpu_hist}.items()},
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


# --- Public interface for the Job API ----------------------------------------
def start() -> None:
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True, name="system-stats").start()


def snapshot() -> dict:
    with _lock:
        return json.loads(json.dumps(_state)) if _state else {"warming_up": True}
