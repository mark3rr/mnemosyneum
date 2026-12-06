"""Health data: Apple Health (export ZIP) + Strava (ADR-0099).

Everything private: the database lives in the private pool
(Private/Gesundheit/mnemosyneum-health/health.db), not in the Git repository;
Strava credentials in config/mnemo/health/strava.json (0600, gitignored).

- **Apple Health:** the Health app exports everything as a ZIP with a large
  export.xml. It is read as a stream (iterparse, no unpacking, even
  several GB) and condensed into daily values: steps, distance, active
  energy (per day the maximum across sources, because iPhone and Watch
  count twice), resting heart rate, heart rate (avg/min/max), HRV, VO2max,
  weight, sleep; plus all workouts. A repeated import replaces the
  values (idempotent).
- **Strava:** the user's own API application (client ID/secret), OAuth with
  redirect back to the page /gesundheit, then hourly sync
  of activities (timer mnemosyneum-health-sync) and on demand.
"""
from __future__ import annotations

import bisect
import contextlib
import contextvars
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from array import array
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from sprache import t  # ADR-0149: texts German/English per request

# --- Configuration: storage locations ----------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path("/srv/mnemo/private/Gesundheit/mnemosyneum-health")
if not DATA_DIR.parent.parent.exists():  # reference server without /srv/mnemo (ADR-0097)
    DATA_DIR = Path("/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Private/Gesundheit/mnemosyneum-health")
CONFIG_ROOT = REPO_ROOT / "config" / "mnemo" / "health"

# --- Multiple users (ADR-0100) -----------------------------------------------
# Own data and own Strava connection per Job API client.
#   Data:   <DATA_DIR>/users/<nutzer>/{health.db, import-state.json, uploads/}
#   Strava: config/mnemo/health/users/<nutzer>/strava.json
# The current user is kept in a ContextVar (set per request/thread via as_user()).
_USER = contextvars.ContextVar("health_user", default="")
_UID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")


@contextlib.contextmanager
def as_user(uid: str):
    if not _UID_RE.match(uid or ""):
        raise HealthError(t(f"ungültiger Nutzername: {uid!r}", f"invalid user name: {uid!r}"))
    tok = _USER.set(uid)
    try:
        yield
    finally:
        _USER.reset(tok)


def _uid() -> str:
    uid = _USER.get()
    if not uid:
        raise HealthError(t("kein Nutzer gesetzt (as_user)", "no user set (as_user)"))
    return uid


def _user_dir() -> Path:
    return DATA_DIR / "users" / _uid()


def _db_file() -> Path:
    return _user_dir() / "health.db"


def _upload_dir() -> Path:
    return _user_dir() / "uploads"


def _state_file() -> Path:
    return _user_dir() / "import-state.json"


def _config_dir() -> Path:
    return CONFIG_ROOT / "users" / _uid()


def _strava_file() -> Path:
    return _config_dir() / "strava.json"


def users() -> list:
    """Alle Nutzer mit Gesundheitsdaten oder Strava-Konfiguration."""
    found = set()
    for base in (DATA_DIR / "users", CONFIG_ROOT / "users"):
        if base.is_dir():
            found |= {p.name for p in base.iterdir() if p.is_dir() and _UID_RE.match(p.name)}
    return sorted(found)


def migrate_legacy(uid: str) -> bool:
    """One-off: assign data from the single-user store (before ADR-0100) to user uid."""
    moved = False
    with as_user(uid):
        for old, new in ((DATA_DIR / "health.db", _db_file()), (DATA_DIR / "import-state.json", _state_file()),
                         (CONFIG_ROOT / "strava.json", _strava_file())):
            if old.exists() and not new.exists():
                new.parent.mkdir(parents=True, exist_ok=True)
                os.chmod(new.parent, 0o700)
                old.replace(new)
                moved = True
    return moved

# --- Constants: Strava endpoints and Apple Health types ----------------------
STRAVA_AUTH = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN = "https://www.strava.com/oauth/token"
STRAVA_API = "https://www.strava.com/api/v3"

# Apple Health types -> (metric, aggregation)
SUM_TYPES = {
    "HKQuantityTypeIdentifierStepCount": "steps",
    "HKQuantityTypeIdentifierDistanceWalkingRunning": "distance_km",
    "HKQuantityTypeIdentifierActiveEnergyBurned": "active_kcal",
    "HKQuantityTypeIdentifierFlightsClimbed": "flights",
    "HKQuantityTypeIdentifierAppleExerciseTime": "exercise_min",
    "HKQuantityTypeIdentifierBasalEnergyBurned": "basal_kcal",
    # Nutrition -- e.g. from Yazio, MyFitnessPal, Lifesum (they write to Apple Health), ADR-0100
    "HKQuantityTypeIdentifierDietaryEnergyConsumed": "intake_kcal",
    "HKQuantityTypeIdentifierDietaryProtein": "protein_g",
    "HKQuantityTypeIdentifierDietaryCarbohydrates": "carbs_g",
    "HKQuantityTypeIdentifierDietaryFatTotal": "fat_g",
    "HKQuantityTypeIdentifierDietarySugar": "sugar_g",
    "HKQuantityTypeIdentifierDietaryFiber": "fiber_g",
    "HKQuantityTypeIdentifierDietaryWater": "water_l",
    "HKQuantityTypeIdentifierDietaryCaffeine": "caffeine_mg",
}
AVG_TYPES = {
    "HKQuantityTypeIdentifierRestingHeartRate": "resting_hr",
    "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": "hrv_ms",
    "HKQuantityTypeIdentifierWalkingHeartRateAverage": "walking_hr",
    "HKQuantityTypeIdentifierRespiratoryRate": "resp_rate",
    "HKQuantityTypeIdentifierOxygenSaturation": "spo2",
}
LAST_TYPES = {
    "HKQuantityTypeIdentifierBodyMass": "weight_kg",
    "HKQuantityTypeIdentifierVO2Max": "vo2max",
    "HKQuantityTypeIdentifierBodyFatPercentage": "body_fat",
}
HR_TYPE = "HKQuantityTypeIdentifierHeartRate"
SLEEP_TYPE = "HKCategoryTypeIdentifierSleepAnalysis"
ASLEEP_VALUES = ("Asleep",)  # AsleepCore/Deep/REM/Unspecified, older iOS: Asleep

_lock = threading.Lock()


class HealthError(Exception):
    pass


# --- Database ----------------------------------------------------------------
def _db() -> sqlite3.Connection:
    d = _user_dir()
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA_DIR, 0o700)
    os.chmod(d, 0o700)
    con = sqlite3.connect(_db_file(), timeout=30)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS daily (date TEXT, metric TEXT, value REAL, source TEXT,
                                          PRIMARY KEY (date, metric, source));
        CREATE TABLE IF NOT EXISTS workouts (id TEXT PRIMARY KEY, source TEXT, sport TEXT, name TEXT,
                                             start TEXT, duration_s REAL, distance_m REAL, elevation_m REAL,
                                             energy_kcal REAL, avg_hr REAL, max_hr REAL);
        CREATE INDEX IF NOT EXISTS workouts_start ON workouts(start);
    """)
    cols = {r[1] for r in con.execute("PRAGMA table_info(workouts)")}
    for col, typ in (("hr_hist", "TEXT"), ("suffer", "REAL"), ("detail", "INTEGER DEFAULT 0"), ("end_ts", "TEXT")):
        if col not in cols:   # training analysis (heart rate zones, load) -- ADR-0099 addendum
            con.execute(f"ALTER TABLE workouts ADD COLUMN {col} {typ}")
    return con


def _state() -> dict:
    try:
        return json.loads(_state_file().read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(st: dict) -> None:
    _user_dir().mkdir(parents=True, exist_ok=True)
    tmp = _state_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(_state_file())


# --- Apple Health ------------------------------------------------------------
def _day(ts: str) -> str:
    return ts[:10]  # "2026-11-07 08:12:00 +0100" -> local date


def _parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S %z")


def _find_export_xml(zf: zipfile.ZipFile) -> str:
    cands = [i for i in zf.infolist() if i.filename.lower().endswith(".xml")
             and "cda" not in i.filename.lower() and not i.filename.startswith("__MACOSX")]
    if not cands:
        raise HealthError(t("Keine export.xml im ZIP gefunden -- ist das ein Apple-Health-Export?", "no export.xml found in the ZIP -- is this an Apple Health export?"))
    return max(cands, key=lambda i: i.file_size).filename


def import_apple_zip(zip_path: Path) -> dict:
    """Liest den Export gestreamt und schreibt Tageswerte + Trainings."""
    st = {"status": "importing", "started": time.time(), "records": 0, "file": zip_path.name,
          **{k: v for k, v in _state().items() if k.startswith("auto_")}}   # keep auto-export status
    _save_state(st)
    sums = defaultdict(float)              # (date, metric, source) -> sum
    avgs = defaultdict(lambda: [0.0, 0])    # (date, metric) -> [sum, n]
    last = {}                               # (date, metric) -> (ts, value)
    hr = defaultdict(lambda: [0.0, 0, 999.0, 0.0])  # date -> sum, n, min, max
    sleep = defaultdict(float)              # date (wake-up day) -> minutes
    workouts = []
    hr_samples = array("q")                 # (epoch << 8) | bpm -- for heart rate zones per workout
    n = 0
    try:
        with zipfile.ZipFile(zip_path) as zf, zf.open(_find_export_xml(zf)) as fh:
            ctx = ET.iterparse(fh, events=("start", "end"))
            _, root = next(ctx)
            for ev, el in ctx:
                if ev != "end":
                    continue
                tag = el.tag
                if tag == "Record":
                    a = el.attrib
                    t = a.get("type", "")
                    n += 1
                    if t in SUM_TYPES:
                        v = _num(a.get("value"))
                        if v is not None:
                            unit = a.get("unit", "")
                            if SUM_TYPES[t] == "distance_km" and unit == "mi":
                                v *= 1.609344
                            elif SUM_TYPES[t] == "distance_km" and unit == "m":
                                v /= 1000
                            elif SUM_TYPES[t] == "water_l":
                                v = v / 1000 if unit == "mL" else v * 0.0295735 if unit.startswith("fl_oz") else v
                            elif SUM_TYPES[t] in ("intake_kcal", "basal_kcal", "active_kcal") and unit == "kJ":
                                v /= 4.184
                            elif SUM_TYPES[t] == "caffeine_mg" and unit == "g":
                                v *= 1000
                            sums[(_day(a["startDate"]), SUM_TYPES[t], a.get("sourceName", "?"))] += v
                    elif t in AVG_TYPES:
                        v = _num(a.get("value"))
                        if v is not None:
                            if AVG_TYPES[t] == "spo2" and v <= 1:
                                v *= 100
                            acc = avgs[(_day(a["startDate"]), AVG_TYPES[t])]
                            acc[0] += v; acc[1] += 1
                    elif t in LAST_TYPES:
                        v = _num(a.get("value"))
                        if v is not None:
                            if LAST_TYPES[t] == "weight_kg" and a.get("unit") == "lb":
                                v *= 0.45359237
                            if LAST_TYPES[t] == "body_fat" and v <= 1:
                                v *= 100
                            k = (_day(a["startDate"]), LAST_TYPES[t])
                            if k not in last or a["startDate"] >= last[k][0]:
                                last[k] = (a["startDate"], v)
                    elif t == HR_TYPE:
                        v = _num(a.get("value"))
                        if v is not None:
                            acc = hr[_day(a["startDate"])]
                            acc[0] += v; acc[1] += 1; acc[2] = min(acc[2], v); acc[3] = max(acc[3], v)
                            try:
                                if 25 <= v <= 250:
                                    hr_samples.append((int(_parse_ts(a["startDate"]).timestamp()) << 8) | int(round(v)))
                            except ValueError:
                                pass
                    elif t == SLEEP_TYPE and any(s in a.get("value", "") for s in ASLEEP_VALUES):
                        try:
                            mins = (_parse_ts(a["endDate"]) - _parse_ts(a["startDate"])).total_seconds() / 60
                            sleep[_day(a["endDate"])] += max(0.0, mins)
                        except (KeyError, ValueError):
                            pass
                    if n % 200000 == 0:
                        st["records"] = n
                        _save_state(st)
                    el.clear()
                    root.clear()
                elif tag == "Workout":
                    workouts.append(_apple_workout(el))
                    el.clear()
                    root.clear()
    except (zipfile.BadZipFile, ET.ParseError, OSError, KeyError) as exc:
        st.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        _save_state(st)
        raise HealthError(st["error"]) from exc

    st["records"] = n; st["phase"] = "Pulszonen"; _save_state(st)
    workouts = _attach_hr_hist(workouts, hr_samples)
    del hr_samples
    rows = []
    best = defaultdict(float)
    for (d, m, _src), v in sums.items():
        best[(d, m)] = max(best[(d, m)], v)   # avoid double counting iPhone+Watch
    rows += [(d, m, round(v, 2), "apple") for (d, m), v in best.items()]
    rows += [(d, m, round(s / c, 2), "apple") for (d, m), (s, c) in avgs.items() if c]
    rows += [(d, m, round(v, 2), "apple") for (d, m), (_ts, v) in last.items()]
    for d, (s, c, mn, mx) in hr.items():
        if c:
            rows += [(d, "hr_avg", round(s / c, 1), "apple"), (d, "hr_min", mn, "apple"), (d, "hr_max", mx, "apple")]
    rows += [(d, "sleep_h", round(m / 60, 2), "apple") for d, m in sleep.items() if m > 30]
    with _lock:
        con = _db()
        with con:
            con.execute("DELETE FROM daily WHERE source='apple'")
            con.executemany("INSERT OR REPLACE INTO daily VALUES (?,?,?,?)", rows)
            con.execute("DELETE FROM workouts WHERE source='apple'")
            con.executemany("""INSERT OR REPLACE INTO workouts (id, source, sport, name, start, duration_s, distance_m,
                               elevation_m, energy_kcal, avg_hr, max_hr, end_ts, hr_hist, detail)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,3)""", workouts)
        con.close()
    days = len({r[0] for r in rows})
    st.update(status="done", finished=time.time(), records=n, days=days, workouts=len(workouts),
              first_day=min((r[0] for r in rows), default=None), last_day=max((r[0] for r in rows), default=None))
    _save_state(st)
    try:
        zip_path.unlink()  # don't leave the raw file lying around (contains everything)
    except OSError:
        pass
    return st


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _apple_workout(el) -> tuple:
    a = el.attrib
    sport = a.get("workoutActivityType", "").replace("HKWorkoutActivityType", "") or "Workout"
    dur = _num(a.get("duration")) or 0
    if a.get("durationUnit") == "min":
        dur *= 60
    elif a.get("durationUnit") == "h":
        dur *= 3600
    dist = _num(a.get("totalDistance"))
    if dist is not None:
        dist *= {"km": 1000, "mi": 1609.344, "m": 1}.get(a.get("totalDistanceUnit", "km"), 1000)
    energy = _num(a.get("totalEnergyBurned"))
    avg_hr = max_hr = None
    for s in el.iter("WorkoutStatistics"):
        t = s.attrib.get("type", "")
        if t == HR_TYPE:
            avg_hr = _num(s.attrib.get("average")); max_hr = _num(s.attrib.get("maximum"))
        elif dist is None and "Distance" in t:
            dist = (_num(s.attrib.get("sum")) or 0) * (1000 if s.attrib.get("unit") == "km" else 1)
        elif energy is None and t == "HKQuantityTypeIdentifierActiveEnergyBurned":
            energy = _num(s.attrib.get("sum"))
    start = a.get("startDate", "")
    return (f"apple-{start}-{sport}", "apple", sport, None, start, dur, dist, None, energy, avg_hr, max_hr,
            a.get("endDate", ""))


def _hist_from_series(times, bpms) -> dict:
    """Seconds per heart rate (1-bpm bins); gaps > 60 s count as 60 s only."""
    hist = defaultdict(float)
    for i in range(len(times) - 1):
        dt = times[i + 1] - times[i]
        if dt > 0 and bpms[i]:
            hist[int(bpms[i])] += min(dt, 60)
    return {str(k): round(v) for k, v in hist.items() if v >= 1}


def _attach_hr_hist(workouts: list, samples: array) -> list:
    """Assign heart-rate curves from Apple's heart-rate entries to the workouts."""
    if not samples:
        return [w + (None,) for w in workouts]
    keys = array("q", sorted(samples))
    times = [k >> 8 for k in keys]
    out = []
    for w in workouts:
        hist = None
        try:
            t0 = int(_parse_ts(w[4]).timestamp()); t1 = int(_parse_ts(w[11]).timestamp())
            i, j = bisect.bisect_left(times, t0), bisect.bisect_right(times, t1)
            if j - i >= 5:
                h = _hist_from_series(times[i:j] + [min(t1, times[j - 1] + 5)], [k & 255 for k in keys[i:j]])
                hist = json.dumps(h, separators=(",", ":")) if h else None
        except (ValueError, IndexError):
            pass
        out.append(w + (hist,))
    return out


# --- Apple Health automatically (ADR-0101) -----------------------------------
# The app "Health Auto Export" (iOS) sends JSON via REST automation (aggregated daily values + workouts).
# Format: {"data": {"metrics": [{"name", "units", "data": [{"date", "qty" | "Avg"/"Min"/"Max" | sleep fields}]}],
#                   "workouts": [...]}} -- read defensively, unknown metrics are ignored.
HAE_SUM = {"step_count": "steps", "walking_running_distance": "distance_km", "active_energy": "active_kcal",
           "basal_energy_burned": "basal_kcal", "flights_climbed": "flights", "apple_exercise_time": "exercise_min",
           "dietary_energy": "intake_kcal", "protein": "protein_g", "carbohydrates": "carbs_g", "total_fat": "fat_g",
           "dietary_sugar": "sugar_g", "fiber": "fiber_g", "dietary_water": "water_l", "water": "water_l",
           "caffeine": "caffeine_mg"}
HAE_AVG = {"resting_heart_rate": "resting_hr", "heart_rate_variability": "hrv_ms",
           "walking_heart_rate_average": "walking_hr", "respiratory_rate": "resp_rate",
           "blood_oxygen_saturation": "spo2"}
HAE_LAST = {"weight_body_mass": "weight_kg", "vo2_max": "vo2max", "body_fat_percentage": "body_fat"}


def _hae_qty(v):
    if isinstance(v, dict):
        return _num(v.get("qty"))
    return _num(v)


def _hae_kcal(v):
    if not isinstance(v, dict):
        return _num(v)
    q = _num(v.get("qty"))
    return q / 4.184 if q is not None and str(v.get("units", "")).lower() == "kj" else q


def _hae_dist_m(v):
    if not isinstance(v, dict):
        return _num(v)
    q = _num(v.get("qty"))
    if q is None:
        return None
    return q * {"km": 1000, "mi": 1609.344, "m": 1, "yd": 0.9144}.get(str(v.get("units", "km")).lower(), 1000)


def keep_last_push(raw: bytes, meta: dict) -> None:
    """Keep the last delivery per automation (for debugging when the app changes its format)."""
    d = _user_dir()
    d.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", meta.get("Automation-Name") or "push")[:40]
    f = d / f"last-push-{name}.json"
    f.write_bytes(raw)
    os.chmod(f, 0o600)
    (d / f"last-push-{name}.meta.json").write_text(json.dumps({**meta, "at": time.time(), "bytes": len(raw)}))


def ingest_auto_export(payload: dict) -> dict:
    """Store one delivery of the iPhone app "Health Auto Export" (JSON push).

    Metrics are condensed to one value per day and kind -- sums (steps,
    energy), averages (resting pulse), last value (weight) -- and converted to
    the units of the daily table (km, l, kcal, kg, %). Heart rate becomes
    min/avg/max per day, sleep counts on the day of waking up. Workouts are
    stored with their heart-rate histogram; the same workout from an earlier
    export (start within 2 minutes) is replaced, because the app may change
    its sport name between exports. Returns counts for the page."""
    data = payload.get("data", payload) if isinstance(payload, dict) else {}
    # Condense per day within one delivery -- whether the app sends daily or single values.
    sums, avgs, lasts = defaultdict(float), defaultdict(list), {}
    hr = defaultdict(lambda: [999.0, 0.0, 0.0, 0])   # min, max, sum, n
    n_metrics = 0
    for m in data.get("metrics") or []:
        name, units = str(m.get("name", "")), str(m.get("units", ""))
        for p in m.get("data") or []:
            ts = str(p.get("date", ""))
            d = ts[:10]
            if len(d) != 10:
                continue
            key = HAE_SUM.get(name) or HAE_AVG.get(name) or HAE_LAST.get(name)
            if key:
                v = _num(p.get("qty"))
                if v is None:
                    continue
                if key == "distance_km":
                    v = v * 1.609344 if units == "mi" else v / 1000 if units == "m" else v
                elif key == "water_l":
                    v = v / 1000 if units.lower() == "ml" else v * 0.0295735 if "oz" in units else v
                elif key in ("intake_kcal", "basal_kcal", "active_kcal") and units.lower() == "kj":
                    v /= 4.184
                elif key == "weight_kg" and units == "lb":
                    v *= 0.45359237
                elif key in ("spo2", "body_fat") and v <= 1:
                    v *= 100
                if name in HAE_SUM:
                    sums[(d, key)] += v
                elif name in HAE_AVG:
                    avgs[(d, key)].append(v)
                elif (d, key) not in lasts or ts >= lasts[(d, key)][0]:
                    lasts[(d, key)] = (ts, v)
            elif name == "heart_rate":
                a = hr[d]
                lo, av, hi = _num(p.get("Min")), _num(p.get("Avg")), _num(p.get("Max"))
                av = av if av is not None else _num(p.get("qty"))
                if av is None:
                    continue
                a[0] = min(a[0], lo if lo is not None else av); a[1] = max(a[1], hi if hi is not None else av)
                a[2] += av; a[3] += 1
            elif name == "sleep_analysis":
                h = _num(p.get("totalSleep")) or _num(p.get("asleep"))
                if h is None:
                    h = sum(_num(p.get(k)) or 0 for k in ("core", "deep", "rem")) or None
                if h:
                    d2 = str(p.get("sleepEnd") or p.get("date") or "")[:10] or d   # day of waking up
                    sums[(d2, "sleep_h")] += h
            else:
                continue
            n_metrics += 1
    rows = [(d, k, round(v, 2), "apple") for (d, k), v in sums.items() if not (k == "sleep_h" and v < 0.5)]
    rows += [(d, k, round(sum(v) / len(v), 2), "apple") for (d, k), v in avgs.items() if v]
    rows += [(d, k, round(v, 2), "apple") for (d, k), (_t, v) in lasts.items()]
    for d, (lo, hi, sm, n) in hr.items():
        if n:
            rows += [(d, "hr_min", lo, "apple"), (d, "hr_max", hi, "apple"), (d, "hr_avg", round(sm / n, 1), "apple")]
    workouts = []
    for w in data.get("workouts") or []:
        start, end = str(w.get("start", "")), str(w.get("end", ""))
        if not start:
            continue
        sport = str(w.get("name") or "Workout")
        dur = _num(w.get("duration")) or 0
        try:
            t0 = _parse_ts(start); t1 = _parse_ts(end) if end else None
            if not dur and t1:
                dur = (t1 - t0).total_seconds()
        except ValueError:
            t0 = t1 = None
        # Own name: "hr" above is the per-day heart-rate collection.
        puls_reihe = w.get("heartRateData") or w.get("heartRate") or []
        hist, avg_hr, max_hr = None, _hae_qty(w.get("avgHeartRate")), _hae_qty(w.get("maxHeartRate"))
        if isinstance(puls_reihe, list) and len(puls_reihe) > 5:
            pts = []
            for q in puls_reihe:
                try:
                    pts.append((int(_parse_ts(str(q.get("date"))).timestamp()), _num(q.get("Avg") or q.get("qty"))))
                except (ValueError, TypeError):
                    pass
            pts = sorted(p for p in pts if p[1])
            if len(pts) > 5:
                hh = _hist_from_series([p[0] for p in pts] + [pts[-1][0] + 5], [p[1] for p in pts])
                hist = json.dumps(hh, separators=(",", ":")) if hh else None
                avg_hr = avg_hr or round(sum(p[1] for p in pts) / len(pts))
                max_hr = max_hr or max(p[1] for p in pts)
        workouts.append((f"apple-{start}-{sport}", "apple", sport, None, start, dur, _hae_dist_m(w.get("distance")),
                         _hae_qty(w.get("elevationUp")), _hae_kcal(w.get("activeEnergyBurned") or w.get("activeEnergy")),
                         avg_hr, max_hr, end, hist, t0))
    with _lock:
        con = _db()
        with con:
            con.executemany("INSERT OR REPLACE INTO daily VALUES (?,?,?,?)", rows)
            for w in workouts:
                if w[-1] is not None:   # replace the same workout from an earlier export (different sport name)
                    lo = (w[-1] - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
                    hi = (w[-1] + timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
                    con.execute("DELETE FROM workouts WHERE source='apple' AND substr(start,1,19) BETWEEN ? AND ?", (lo, hi))
                con.execute("""INSERT OR REPLACE INTO workouts (id, source, sport, name, start, duration_s, distance_m,
                               elevation_m, energy_kcal, avg_hr, max_hr, end_ts, hr_hist, detail)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,3)""", w[:-1])
        con.close()
    st = _state()
    st.update(auto_last=time.time(), auto_values=len(rows), auto_workouts=len(workouts),
              auto_days=len({r[0] for r in rows}))
    if st.get("status") is None:
        st["status"] = "auto"
    _save_state(st)
    return {"values": len(rows), "workouts": len(workouts), "days": len({r[0] for r in rows})}


def receive_upload(stream, length: int, filename: str) -> Path:
    up = _upload_dir()
    up.mkdir(parents=True, exist_ok=True)
    os.chmod(up, 0o700)
    path = up / f"apple-health-{int(time.time())}.zip"
    remaining = length
    with path.open("wb") as f:
        while remaining > 0:
            chunk = stream.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            f.write(chunk)
            remaining -= len(chunk)
    if remaining > 0:
        path.unlink(missing_ok=True)
        raise HealthError(t("Upload abgebrochen -- bitte erneut versuchen", "upload interrupted -- please try again"))
    if not zipfile.is_zipfile(path):
        path.unlink(missing_ok=True)
        raise HealthError(t("Das ist keine ZIP-Datei. In der Health-App: Profilbild → „Alle Gesundheitsdaten exportieren“.", "this is not a ZIP file. In the Health app: profile picture → \"Export All Health Data\"."))
    return path


def start_apple_import(path: Path) -> dict:
    if _state().get("status") == "importing":
        raise HealthError(t("Es läuft bereits ein Import", "an import is already running"))
    def run():
        try:
            import_apple_zip(path)
        except HealthError:
            pass
    ctx = contextvars.copy_context()   # pass the user on to the background thread
    threading.Thread(target=ctx.run, args=(run,), daemon=True).start()
    return {"started": True}


# --- Strava ------------------------------------------------------------------
def _strava_cfg() -> dict:
    try:
        return json.loads(_strava_file().read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _save_strava(cfg: dict) -> None:
    _config_dir().mkdir(parents=True, exist_ok=True)
    os.chmod(_config_dir(), 0o700)
    tmp = _strava_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=1))
    os.chmod(tmp, 0o600)
    tmp.replace(_strava_file())


def strava_set_app(client_id: str, client_secret: str) -> dict:
    client_id = (client_id or "").strip()
    client_secret = (client_secret or "").strip()
    if not re.fullmatch(r"\d{3,10}", client_id):
        raise HealthError(t("Client-ID besteht aus Ziffern (strava.com/settings/api)", "the client ID consists of digits (strava.com/settings/api)"))
    if not re.fullmatch(r"[0-9a-f]{40}", client_secret):
        raise HealthError(t("Client-Secret hat 40 Zeichen (0-9, a-f)", "the client secret has 40 characters (0-9, a-f)"))
    cfg = _strava_cfg()
    if cfg.get("client_id") != client_id:
        cfg = {}  # new app -> old tokens are no longer valid
    cfg.update(client_id=client_id, client_secret=client_secret)
    _save_strava(cfg)
    return strava_status()


LOCALHOST_REDIRECT = "http://localhost/health/strava/callback"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # noqa: D401 - keep 302 visible
        return None


def _redirect_accepted(client_id: str, redirect_uri: str) -> bool:
    """Ask Strava whether it accepts redirect_uri (302 = ok, 400 = callback domain mismatch)."""
    q = urllib.parse.urlencode({"client_id": client_id, "redirect_uri": redirect_uri,
                                "response_type": "code", "scope": "read"})
    try:
        urllib.request.build_opener(_NoRedirect).open(f"{STRAVA_AUTH}?{q}", timeout=15)
        return True
    except urllib.error.HTTPError as exc:
        return exc.code != 400
    except Exception:  # noqa: BLE001 - network trouble: just try the direct way
        return True


def strava_authorize_url(redirect_uri: str) -> dict:
    """Build the Strava consent URL.

    mode "direct": Strava redirects back to this page. mode "paste": the callback
    domain of the Strava app does not match this host, so we use localhost (always
    allowed by Strava); the browser then shows an error page whose address the user
    pastes back into the Gesundheit page (strava_code)."""
    cfg = _strava_cfg()
    if not cfg.get("client_id"):
        raise HealthError(t("Zuerst Client-ID und Client-Secret der Strava-App eintragen", "first enter client ID and client secret of the Strava app"))
    mode = "direct"
    if not redirect_uri or not _redirect_accepted(cfg["client_id"], redirect_uri):
        mode, redirect_uri = "paste", LOCALHOST_REDIRECT
    cfg["oauth_state"] = secrets.token_urlsafe(24)
    cfg["redirect_uri"] = redirect_uri
    _save_strava(cfg)
    q = urllib.parse.urlencode({"client_id": cfg["client_id"], "redirect_uri": redirect_uri,
                                "response_type": "code", "approval_prompt": "auto",
                                "scope": "read,activity:read_all,profile:read_all", "state": cfg["oauth_state"]})
    return {"url": f"{STRAVA_AUTH}?{q}", "mode": mode}


def strava_code(pasted: str) -> dict:
    """Finish the paste flow: accept the full localhost address (or its query) from Strava."""
    text = (pasted or "").strip()
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(text).query if "?" in text else text)
    if "error" in q:
        raise HealthError(t("Strava-Zustimmung wurde abgebrochen", "the Strava consent was cancelled"))
    strava_callback(q.get("code", [""])[0], q.get("state", [""])[0], q.get("scope", [""])[0])
    return strava_status()


def _post_form(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        antwort = exc.read()[:200].decode('utf-8', 'replace')   # read once: both language variants use it
        raise HealthError(t(f"Strava antwortet {exc.code}: {antwort}", f"Strava answers {exc.code}: {antwort}")) from exc


def user_for_state(state: str) -> str | None:
    """Strava's redirect comes without an API key -- find the user by the one-time state value."""
    if not state:
        return None
    for uid in users():
        with as_user(uid):
            if secrets.compare_digest(str(_strava_cfg().get("oauth_state", "")), state):
                return uid
    return None


def strava_callback(code: str, state: str, scope: str) -> None:
    cfg = _strava_cfg()
    if not code or not state or state != cfg.get("oauth_state"):
        raise HealthError(t("Ungültige Rückmeldung von Strava (state stimmt nicht) -- bitte neu verbinden", "invalid answer from Strava (state doesn't match) -- please connect again"))
    if "activity:read" not in (scope or ""):
        raise HealthError(t("Strava wurde ohne Zugriff auf Aktivitäten freigegeben -- Haken bei „Aktivitäten“ setzen", "Strava was authorised without access to activities -- tick \"activities\""))
    tok = _post_form(STRAVA_TOKEN, {"client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
                                    "code": code, "grant_type": "authorization_code"})
    cfg.update(access_token=tok["access_token"], refresh_token=tok["refresh_token"],
               expires_at=tok["expires_at"], athlete={k: tok.get("athlete", {}).get(k) for k in ("id", "firstname", "lastname")},
               connected_at=time.time())
    cfg.pop("oauth_state", None)
    _save_strava(cfg)


def _strava_token() -> str:
    cfg = _strava_cfg()
    if not cfg.get("refresh_token"):
        raise HealthError(t("Strava ist nicht verbunden", "Strava is not connected"))
    if cfg.get("expires_at", 0) < time.time() + 120:
        tok = _post_form(STRAVA_TOKEN, {"client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
                                        "grant_type": "refresh_token", "refresh_token": cfg["refresh_token"]})
        cfg.update(access_token=tok["access_token"], refresh_token=tok["refresh_token"], expires_at=tok["expires_at"])
        _save_strava(cfg)
    return cfg["access_token"]


class _RateLimited(Exception):
    pass


def _strava_get(path: str, token: str, params: dict | None = None):
    """GET against the Strava API; stops before the rate limit (100/15 min, 1000/day for reads)."""
    url = f"{STRAVA_API}{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
            usage = (r.headers.get("X-ReadRateLimit-Usage") or r.headers.get("X-RateLimit-Usage") or "").split(",")
            limit = (r.headers.get("X-ReadRateLimit-Limit") or r.headers.get("X-RateLimit-Limit") or "").split(",")
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise _RateLimited() from exc
        if exc.code == 404:
            return None
        raise HealthError(t(f"Strava antwortet {exc.code}", f"Strava answers {exc.code}")) from exc
    try:
        if int(usage[0]) >= int(limit[0]) - 5 or int(usage[1]) >= int(limit[1]) - 30:
            _strava_get.exhausted = True
    except (ValueError, IndexError):
        pass
    return data


_strava_get.exhausted = False

_UPSERT_STRAVA = """INSERT INTO workouts (id, source, sport, name, start, duration_s, distance_m, elevation_m,
                       energy_kcal, avg_hr, max_hr, suffer, end_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET sport=excluded.sport, name=excluded.name, start=excluded.start,
                       duration_s=excluded.duration_s, distance_m=excluded.distance_m, elevation_m=excluded.elevation_m,
                       energy_kcal=COALESCE(excluded.energy_kcal, workouts.energy_kcal), avg_hr=excluded.avg_hr,
                       max_hr=excluded.max_hr, suffer=excluded.suffer, end_ts=excluded.end_ts"""


def strava_sync(full: bool = False) -> dict:
    cfg = _strava_cfg()
    token = _strava_token()
    _strava_get.exhausted = False
    after = 0 if full or not cfg.get("last_activity_epoch") else int(cfg["last_activity_epoch"]) - 86400
    page, got, newest = 1, 0, cfg.get("last_activity_epoch", 0)
    rows = []
    try:
        while True:
            acts = _strava_get("/athlete/activities", token, {"after": after, "per_page": 100, "page": page}) or []
            if not acts:
                break
            for a in acts:
                start = a.get("start_date_local", "").replace("T", " ").replace("Z", "")
                ep = int(datetime.fromisoformat(a["start_date"].replace("Z", "+00:00")).timestamp())
                newest = max(newest, ep)
                try:
                    end = (datetime.strptime(start, "%Y-%m-%d %H:%M:%S") + timedelta(seconds=a.get("elapsed_time") or 0)).strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    end = None
                # Strava convention: kcal ≈ kJ of work (efficiency ~24 %, 1 kcal = 4.184 kJ)
                rows.append((f"strava-{a['id']}", "strava", a.get("sport_type") or a.get("type"), a.get("name"),
                             start, a.get("moving_time"), a.get("distance"), a.get("total_elevation_gain"),
                             a.get("kilojoules"), a.get("average_heartrate"), a.get("max_heartrate"),
                             a.get("suffer_score"), end))
            got += len(acts)
            page += 1
            if len(acts) < 100 or page > 40:
                break
    except _RateLimited:
        pass
    with _lock:
        con = _db()
        with con:
            con.executemany(_UPSERT_STRAVA, rows)
        con.close()
    cfg = _strava_cfg()
    cfg.update(last_sync=time.time(), last_activity_epoch=newest, last_sync_count=got)
    _save_strava(cfg)
    zones = _strava_zones(token)
    details = strava_backfill(token)
    return {"synced": got, "zones": bool(zones), **details}


def _strava_zones(token: str) -> list | None:
    """The athlete's heart-rate zones (Strava settings), refreshed once a day."""
    cfg = _strava_cfg()
    if cfg.get("hr_zones") and time.time() - cfg.get("hr_zones_at", 0) < 86400:
        return cfg["hr_zones"]
    try:
        z = _strava_get("/athlete/zones", token) or {}
    except (_RateLimited, HealthError):
        return cfg.get("hr_zones")
    zs = [[b.get("min", 0), b.get("max", -1)] for b in (z.get("heart_rate") or {}).get("zones", [])]
    if zs:
        cfg = _strava_cfg()
        cfg.update(hr_zones=zs, hr_zones_at=time.time())
        _save_strava(cfg)
    return zs or cfg.get("hr_zones")


def strava_backfill(token: str | None = None) -> dict:
    """Fetch heart rate curves (zones) and calories per activity -- newest first, until shortly before the rate limit.
    detail bits: 1 = heart rate curve done, 2 = calories done."""
    token = token or _strava_token()
    done = 0
    try:
        while not _strava_get.exhausted:
            con = _db()
            todo = con.execute("""SELECT id, avg_hr, energy_kcal, COALESCE(detail, 0) FROM workouts
                                  WHERE source='strava' AND ((COALESCE(detail,0) & 1) = 0 OR (COALESCE(detail,0) & 2) = 0)
                                  ORDER BY start DESC LIMIT 20""").fetchall()
            con.close()
            if not todo:
                break
            for wid, avg_hr, kcal, det in todo:
                aid = wid.split("-", 1)[1]
                hist, cal = None, None
                if not det & 1:
                    if avg_hr:
                        st = _strava_get(f"/activities/{aid}/streams", token,
                                         {"keys": "heartrate,time", "key_by_type": "true"}) or {}
                        t = (st.get("time") or {}).get("data") or []
                        h = (st.get("heartrate") or {}).get("data") or []
                        if len(t) == len(h) and len(t) > 5:
                            hh = _hist_from_series(t, h)
                            hist = json.dumps(hh, separators=(",", ":")) if hh else None
                    det |= 1
                if not det & 2 and not _strava_get.exhausted:
                    if kcal is None:
                        act = _strava_get(f"/activities/{aid}", token) or {}
                        cal = act.get("calories") or None
                    det |= 2
                with _lock:
                    con = _db()
                    with con:
                        con.execute("""UPDATE workouts SET hr_hist=COALESCE(?, hr_hist),
                                       energy_kcal=COALESCE(energy_kcal, ?), detail=? WHERE id=?""", (hist, cal, det, wid))
                    con.close()
                done += 1
                if _strava_get.exhausted:
                    break
    except _RateLimited:
        pass
    con = _db()
    left = con.execute("""SELECT count(*) FROM workouts WHERE source='strava'
                          AND ((COALESCE(detail,0) & 1) = 0 OR (COALESCE(detail,0) & 2) = 0)""").fetchone()[0]
    con.close()
    cfg = _strava_cfg()
    cfg.update(details_pending=left)
    _save_strava(cfg)
    return {"details_loaded": done, "details_pending": left}


def strava_disconnect() -> dict:
    cfg = _strava_cfg()
    for k in ("access_token", "refresh_token", "expires_at", "athlete", "connected_at", "last_activity_epoch"):
        cfg.pop(k, None)
    _save_strava(cfg)
    return strava_status()


def strava_status() -> dict:
    cfg = _strava_cfg()
    return {"app_configured": bool(cfg.get("client_id")), "client_id": cfg.get("client_id"),
            "connected": bool(cfg.get("refresh_token")), "athlete": cfg.get("athlete"),
            "last_sync": cfg.get("last_sync"), "last_sync_count": cfg.get("last_sync_count"),
            "details_pending": cfg.get("details_pending")}


# --- Overview ----------------------------------------------------------------
def summary(days: int = 90, end: str | None = None) -> dict:
    """Period = `days` days up to and including `end` (default: today). Up to 31 days grouped
    per day, beyond that per calendar week."""
    days = max(1, min(int(days), 3650))
    try:
        end_d = datetime.strptime(end, "%Y-%m-%d").date() if end else datetime.now().date()
    except ValueError:
        end_d = datetime.now().date()
    end_d = min(end_d, datetime.now().date())
    since = (end_d - timedelta(days=days - 1)).isoformat()
    until = end_d.isoformat()
    bucket = "day" if days <= 31 else "week"
    out = {"days": days, "since": since, "end": until, "bucket": bucket, "daily": {}, "workouts": [],
           "weekly": [], "latest": {}, "apple": _state(), "strava": strava_status()}
    if not _db_file().exists():
        return out
    con = _db()
    # For short periods (day/week) also deliver the daily values of the 30 days before -> "usual" comparison
    ctx_since = min(since, (end_d - timedelta(days=30)).isoformat())
    for d, m, v in con.execute("SELECT date, metric, value FROM daily WHERE date >= ? AND date <= ? ORDER BY date",
                               (ctx_since, until)):
        out["daily"].setdefault(m, []).append([d, v])
    out["daily_ctx"] = {m: [p for p in ser if p[0] < since] for m, ser in out["daily"].items()}
    out["daily"] = {m: [p for p in ser if p[0] >= since] for m, ser in out["daily"].items()}
    out["daily"] = {m: ser for m, ser in out["daily"].items() if ser}
    for m, d, v in con.execute("""SELECT metric, date, value FROM daily d1 WHERE date =
                                  (SELECT max(date) FROM daily d2 WHERE d2.metric = d1.metric)"""):
        out["latest"][m] = {"date": d, "value": v}
    cols = ("id", "source", "sport", "name", "start", "duration_s", "distance_m", "elevation_m", "energy_kcal",
            "avg_hr", "max_hr", "hr_hist", "suffer")
    load_since = (end_d - timedelta(days=days + 180)).isoformat()
    allrows = [dict(zip(cols, r)) for r in con.execute(
        f"SELECT {', '.join(cols)} FROM workouts WHERE start >= ? AND start < ? ORDER BY start DESC",
        (load_since, (end_d + timedelta(days=1)).isoformat()))]
    con.close()
    allrows = _merge_duplicates(allrows)
    zones, zsrc = _zones(allrows)
    for r in allrows:
        hist = json.loads(r.pop("hr_hist") or "null")
        r["zone_s"] = _zone_secs(hist, zones) if hist else None
        r["load"], r["load_est"] = _load(r, zones)
    rows = [r for r in allrows if r["start"][:10] >= since]
    out["workouts"] = rows[:40]
    weekly = defaultdict(lambda: defaultdict(float))
    for r in rows:
        try:
            wk = datetime.strptime(r["start"][:10], "%Y-%m-%d").strftime("%Y-%m-%d" if bucket == "day" else "%G-W%V")
        except ValueError:
            continue
        weekly[wk][_sport_group(r["sport"])] += (r["duration_s"] or 0) / 3600
    out["weekly"] = [{"week": w, **{k: round(v, 2) for k, v in s.items()}} for w, s in sorted(weekly.items())]
    out["training"] = _training(rows, allrows, zones, zsrc, since, end_d, bucket, out["daily"], out["daily_ctx"])
    out["nutrition"] = _nutrition(out["daily"], out["latest"])
    return out


def _nutrition(daily: dict, latest: dict) -> dict:
    """Energy balance and macros per day (intake from Yazio & co. via Apple Health)."""
    def m(name):
        return {d: v for d, v in daily.get(name, [])}
    intake, active, basal = m("intake_kcal"), m("active_kcal"), m("basal_kcal")
    prot, carbs, fat, water = m("protein_g"), m("carbs_g"), m("fat_g"), m("water_l")
    days = []
    for d in sorted(intake):
        if intake[d] < 300:      # day barely recorded -> don't count
            continue
        burn = (active.get(d) or 0) + (basal.get(d) or 0) if basal.get(d) else None
        days.append({"date": d, "intake": round(intake[d]), "active": round(active.get(d) or 0),
                     "burn": round(burn) if burn else None, "balance": round(intake[d] - burn) if burn else None,
                     "protein": round(prot.get(d) or 0), "carbs": round(carbs.get(d) or 0), "fat": round(fat.get(d) or 0),
                     "water": round(water.get(d) or 0, 2)})
    if not days:
        return {"days": []}
    n = len(days)
    avg = lambda k: round(sum((x[k] or 0) for x in days if x[k] is not None) / max(1, sum(1 for x in days if x[k] is not None)))
    bal = [x["balance"] for x in days if x["balance"] is not None]
    kc = {"protein": sum(x["protein"] for x in days) * 4, "carbs": sum(x["carbs"] for x in days) * 4, "fat": sum(x["fat"] for x in days) * 9}
    tot = sum(kc.values()) or 1
    weight = (latest.get("weight_kg") or {}).get("value")
    return {"days": days, "logged_days": n,
            "avg_intake": avg("intake"), "avg_burn": avg("burn") if bal else None,
            "avg_balance": round(sum(bal) / len(bal)) if bal else None,
            "kg_per_week": round(sum(bal) / len(bal) * 7 / 7700, 2) if bal else None,
            "avg_protein": avg("protein"), "protein_per_kg": round(avg("protein") / weight, 2) if weight else None,
            "avg_water": round(sum(x["water"] for x in days) / n, 2),
            "macro_pct": {k: round(v / tot * 100) for k, v in kc.items()}}


# --- Training: heart rate zones, load, recovery ------------------------------
ZONE_NAMES = ("Erholung", "Grundlage", "Tempo", "Schwelle", "Anaerob")
ZONE_NAMES_EN = ("Recovery", "Endurance", "Tempo", "Threshold", "Anaerobic")   # ADR-0149


def _ts(s: str):
    try:
        return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _merge_duplicates(rows: list) -> list:
    """Same workout from Apple Health and Strava (start < 10 min apart): keep the Strava entry,
    fill missing values (kcal, heart rate, HR curve) from Apple, hide the Apple entry."""
    strava = [(t, r) for r in rows if r["source"] == "strava" and (t := _ts(r["start"]))]
    strava.sort(key=lambda x: x[0])
    keys = [t for t, _ in strava]
    out = []
    for r in rows:
        if r["source"] != "apple" or not strava:
            out.append(r)
            continue
        t = _ts(r["start"])
        if t is None:
            out.append(r)
            continue
        i = bisect.bisect_left(keys, t)
        best = None
        for j in (i - 1, i):
            if 0 <= j < len(strava) and abs((strava[j][0] - t).total_seconds()) < 600:
                if best is None or abs((strava[j][0] - t).total_seconds()) < abs((best[0] - t).total_seconds()):
                    best = strava[j]
        if best is None:
            out.append(r)
            continue
        sr = best[1]
        for k in ("energy_kcal", "avg_hr", "max_hr", "hr_hist"):
            if sr.get(k) in (None, "") and r.get(k) not in (None, ""):
                sr[k] = r[k]
    return out


def _zones(rows: list) -> tuple:
    cfg = _strava_cfg()
    z = cfg.get("hr_zones")
    if z and len(z) == 5:
        return [[int(a), int(b)] for a, b in z], "Strava-Einstellungen"
    maxes = sorted(r["max_hr"] for r in rows if r.get("max_hr") and r["max_hr"] >= 100)
    hrmax = maxes[int(len(maxes) * 0.97)] if len(maxes) >= 10 else 185
    cuts = [0] + [round(hrmax * p) for p in (0.6, 0.7, 0.8, 0.9)]
    return [[cuts[i], cuts[i + 1] if i < 4 else -1] for i in range(5)], f"geschätzt (Max-Puls {round(hrmax)})"


def _zone_of(bpm: float, zones: list) -> int:
    i = 0
    for k, (lo, _hi) in enumerate(zones):
        if bpm >= lo:
            i = k
    return i


def _zone_secs(hist: dict, zones: list) -> list:
    z = [0] * 5
    for bpm, sec in hist.items():
        z[_zone_of(float(bpm), zones)] += sec
    return z


def _load(r: dict, zones: list) -> tuple:
    """Training load per Edwards TRIMP: minutes per zone × zone number (1–5).
    Without HR curve: minutes × zone of the average HR; without HR: minutes × 1 (estimated)."""
    mins = (r.get("duration_s") or 0) / 60
    if r.get("zone_s"):
        return round(sum(sec / 60 * (i + 1) for i, sec in enumerate(r["zone_s"])), 1), False
    if r.get("avg_hr"):
        return round(mins * (_zone_of(r["avg_hr"], zones) + 1), 1), True
    return round(mins, 1), True


def _training(rows: list, allrows: list, zones: list, zsrc: str, since: str, end_d=None, bucket: str = "week",
              daily_m: dict | None = None, daily_ctx: dict | None = None) -> dict:
    end_d = end_d or datetime.now().date()
    bfmt = "%Y-%m-%d" if bucket == "day" else "%G-W%V"
    hours = sum((r["duration_s"] or 0) for r in rows) / 3600
    hr_w = [(r["avg_hr"], r["duration_s"] or 0) for r in rows if r.get("avg_hr")]
    zsum = [0] * 5
    for r in rows:
        if r["zone_s"]:
            zsum = [a + b for a, b in zip(zsum, r["zone_s"])]
    totals = {"count": len(rows), "hours": round(hours, 1),
              "km": round(sum((r["distance_m"] or 0) for r in rows) / 1000, 1),
              "elev": round(sum((r["elevation_m"] or 0) for r in rows)),
              "kcal": round(sum((r["energy_kcal"] or 0) for r in rows)),
              "kcal_n": sum(1 for r in rows if r["energy_kcal"]),
              "avg_hr": round(sum(h * d for h, d in hr_w) / max(1, sum(d for _, d in hr_w))) if hr_w else None,
              "max_hr": max((r["max_hr"] for r in rows if r.get("max_hr")), default=None),
              "load": round(sum(r["load"] for r in rows))}
    weekly = defaultdict(lambda: {"zones": [0.0] * 5, "kcal": 0.0, "km": 0.0, "hours": 0.0, "load": 0.0})
    sports = defaultdict(lambda: {"count": 0, "hours": 0.0, "km": 0.0, "kcal": 0.0, "elev": 0.0})
    eff = []
    for r in rows:
        zeit = _ts(r["start"])      # not "t": that is the translation helper (ADR-0149)
        if not zeit:
            continue
        w = weekly[zeit.strftime(bfmt)]
        if r["zone_s"]:
            w["zones"] = [a + b / 3600 for a, b in zip(w["zones"], r["zone_s"])]
        w["kcal"] += r["energy_kcal"] or 0
        w["km"] += (r["distance_m"] or 0) / 1000
        w["hours"] += (r["duration_s"] or 0) / 3600
        w["load"] += r["load"]
        g = _sport_group(r["sport"])
        sp = sports[g]
        sp["count"] += 1; sp["hours"] += (r["duration_s"] or 0) / 3600; sp["km"] += (r["distance_m"] or 0) / 1000
        sp["kcal"] += r["energy_kcal"] or 0; sp["elev"] += r["elevation_m"] or 0
        # Aerobic efficiency: pace (m/min) per heartbeat -- rises as the base improves
        if g in ("Gehen", "Laufen", "Rad") and r.get("avg_hr") and r.get("distance_m") and (r["duration_s"] or 0) >= 1200:
            if "Virtual" not in (r["sport"] or ""):
                eff.append([r["start"][:10], g, round(r["distance_m"] / (r["duration_s"] / 60) / r["avg_hr"], 3)])
    # Fitness (CTL, 42 days), fatigue (ATL, 7 days), form (TSB = CTL - ATL) -- exponentially smoothed
    daily = defaultdict(float)
    for r in allrows:
        daily[r["start"][:10]] += r["load"]
    load = []
    ctl = atl = 0.0
    show_from = min(since, (end_d - timedelta(days=41)).isoformat())   # curves always with >= 6 weeks of context
    if allrows:
        d = datetime.strptime(min(daily), "%Y-%m-%d").date()
        while d <= end_d:
            ds = d.isoformat()
            ctl += (daily.get(ds, 0) - ctl) / 42
            atl += (daily.get(ds, 0) - atl) / 7
            tsb = ctl - atl            # state in the evening of this day = starting point for the next day
            if ds >= show_from:
                load.append([ds, round(ctl, 1), round(atl, 1), round(tsb, 1)])
            d += timedelta(days=1)
    recovery = _recovery(ctl, atl, daily, allrows, end_d, daily_m or {}, daily_ctx or {}) if allrows else None
    return {"zones": [{"name": f"Z{i + 1} {t(ZONE_NAMES[i], ZONE_NAMES_EN[i])}", "lo": lo, "hi": hi} for i, (lo, hi) in enumerate(zones)],
            "zone_source": zsrc, "zone_s": zsum,
            "zone_coverage": {"with_hr": sum(1 for r in rows if r["zone_s"]), "total": len(rows)},
            "totals": totals,
            "weekly": [{"week": k, "zones": [round(z, 2) for z in v["zones"]], "kcal": round(v["kcal"]),
                        "km": round(v["km"], 1), "hours": round(v["hours"], 2), "load": round(v["load"])}
                       for k, v in sorted(weekly.items())],
            "sports": sorted(({"group": g, "count": v["count"], "hours": round(v["hours"], 1), "km": round(v["km"], 1),
                               "kcal": round(v["kcal"]), "elev": round(v["elev"])} for g, v in sports.items()),
                             key=lambda x: -x["hours"]),
            "load": load, "efficiency": sorted(eff), "recovery": recovery, "bucket": bucket}


def _recovery(ctl: float, atl: float, daily: dict, allrows: list, end_d, daily_m: dict, daily_ctx: dict) -> dict:
    """Understandable assessment of fitness/fatigue/form with a concrete recommendation.

    Values apply after the last day of the period (i.e. "for tomorrow"). Thresholds relative to fitness,
    so they fit beginners and frequent athletes alike:
      form > +5 %      fresh         form -10 … +5 %  balanced
      form -30 … -10 % productive    form < -30 %     very fatigued"""
    tsb = ctl - atl
    rel = tsb / ctl * 100 if ctl > 1 else 0.0
    last7 = [(end_d - timedelta(days=i)).isoformat() for i in range(7)]
    sum7 = sum(daily.get(d, 0) for d in last7)
    top = sorted((r for r in allrows if r["start"][:10] in last7), key=lambda r: -r["load"])[:3]
    # How many rest days until form is back in the "balanced" (> -10 %) or "productive" (> -30 %) range?
    def days_until(threshold):
        c, a = ctl, atl
        for n in range(0, 30):
            if c > 1 and (c - a) / c * 100 > threshold:
                return n
            c -= c / 42; a -= a / 7
        return None
    ready, out_of_red = days_until(-10), days_until(-30)
    ready_date = (end_d + timedelta(days=ready)).isoformat() if ready is not None else None
    if rel < -30:
        state, colour = t("stark ermüdet", "very fatigued"), "red"
        advice = t("Du hast zuletzt deutlich mehr gemacht, als dein Körper aus den Wochen davor gewohnt ist. "
                   "Ruhetag oder nur sehr locker "
                   "(Spaziergang, lockeres Radeln in Zone 1–2, höchstens 30–45 Minuten). Harte oder lange Einheiten "
                   "erst wieder, wenn die Form über −10 % liegt",
                   "Lately you did clearly more than your body is used to from the weeks before. "
                   "Rest day or only very easy (walk, easy cycling in zone 1–2, at most 30–45 minutes). Hard or long "
                   "sessions only once the form is above −10 %") + \
            ((t(f" – ohne weiteres Training etwa in {ready} Tag{'en' if ready != 1 else ''} ({ready_date}).",
                f" – without further training in about {ready} day{'s' if ready != 1 else ''} ({ready_date}).")) if ready else ".")
    elif rel < -10:
        state, colour = t("produktiv belastet", "productively loaded"), "orange"
        advice = t("Du trainierst mehr als gewohnt – genau so wird man fitter. Normal weitertrainieren, aber nicht "
                   "weiter steigern; mindestens einen lockeren Tag pro Woche einplanen.",
                   "You train more than usual – that is exactly how you get fitter. Keep training normally, but don't "
                   "increase further; plan at least one easy day per week.") \
            + (t(f" Für eine harte Einheit oder einen Wettkampf wärst du nach etwa {ready} Ruhetag{'en' if ready != 1 else ''} frisch.",
                 f" For a hard session or a race you'd be fresh after about {ready} rest day{'s' if ready != 1 else ''}.")
               if ready else "")
    elif rel <= 5:
        state, colour = t("ausgewogen", "balanced"), "green"
        advice = t("Belastung und Erholung passen zusammen. Gute Phase für eine intensive oder lange Einheit; "
                   "wer fitter werden will, kann die Umfänge vorsichtig erhöhen (ca. +10 % pro Woche).",
                   "Load and recovery match. A good phase for an intense or long session; to get fitter, raise the "
                   "volume carefully (about +10 % per week).")
    else:
        state, colour = t("frisch / erholt", "fresh / recovered"), "blue"
        advice = t("Du bist ausgeruht – ideal für einen Wettkampf oder eine Schlüsseleinheit. Bleibt es länger so, "
                   "sinkt die Fitness langsam wieder: dann wieder regelmäßig trainieren.",
                   "You are rested – ideal for a race or a key session. If it stays like this for long, fitness slowly "
                   "drops again: then train regularly again.")
    big = [r for r in top if ctl > 1 and r["load"] > 3 * ctl]
    if big:
        b = big[0]
        name, tag, faktor = b["name"] or b["sport"], b["start"][:10], b["load"] / ctl
        advice += t(f" Hinweis: „{name}“ ({tag}) war eine außergewöhnlich lange Belastung "
                    f"(so viel wie ~{faktor:.0f} normale Trainingstage). Das Modell kennt nur den Puls – Muskeln, "
                    "Sehnen und Gelenke (z. B. Knie) brauchen danach oft länger als angezeigt. Bei Schmerzen oder "
                    "Schwellung gilt der Körper, nicht die Zahl.",
                    f" Note: \"{name}\" ({tag}) was an unusually long load (as much as ~{faktor:.0f} normal training "
                    "days). The model only knows the heart rate – muscles, tendons and joints (e.g. knees) often need "
                    "longer than shown. With pain or swelling the body counts, not the number.")
    signals = []
    def avg(series, n=None):
        v = [p[1] for p in series][-n:] if n else [p[1] for p in series]
        return sum(v) / len(v) if v else None
    for key, label, worse in (("resting_hr", t("Ruhepuls", "Resting heart rate"), 1), ("hrv_ms", "HRV", -1)):
        cur = avg(daily_m.get(key, []), 3)
        base = avg(daily_ctx.get(key, []) + daily_m.get(key, [])[:-3])
        if cur and base:
            diff = cur - base
            limit = 3 if key == "resting_hr" else base * 0.1
            if diff * worse > limit:
                signals.append(t(f"{label} der letzten Tage {'höher' if diff > 0 else 'niedriger'} als üblich "
                                 f"({cur:.0f} statt {base:.0f}) – spricht ebenfalls für mehr Erholung.",
                                 f"{label} of the last days {'higher' if diff > 0 else 'lower'} than usual "
                                 f"({cur:.0f} instead of {base:.0f}) – also points to more recovery."))
            elif abs(diff) <= limit:
                signals.append(t(f"{label} im üblichen Bereich ({cur:.0f}).", f"{label} in the usual range ({cur:.0f})."))
    return {"ctl": round(ctl), "atl": round(atl), "tsb": round(tsb), "rel": round(rel),
            "state": state, "colour": colour, "advice": advice, "signals": signals,
            "sum7": round(sum7), "avg7": round(sum7 / 7), "ready_in_days": ready, "ready_date": ready_date,
            "out_of_red_days": out_of_red,
            "top7": [{"date": r["start"][:10], "name": r["name"] or r["sport"], "load": round(r["load"])} for r in top]}


def _sport_group(s: str) -> str:
    s = (s or "").lower()
    if "ride" in s or "cycl" in s or "bike" in s:
        return "Rad"
    if "run" in s or "lauf" in s:
        return "Laufen"
    if "walk" in s or "hik" in s:
        return "Gehen"
    if "swim" in s:
        return "Schwimmen"
    if "weight" in s or "strength" in s or "functional" in s or "training" in s:
        return "Kraft"
    return "Sonstiges"


if __name__ == "__main__":  # timer: python3 health_manager.py sync-strava
    if len(sys.argv) > 1 and sys.argv[1] == "sync-strava":
        for _u in users():            # all users one after another (ADR-0100)
            with as_user(_u):
                if strava_status()["connected"]:
                    try:
                        print(_u, json.dumps(strava_sync()))
                    except HealthError as _e:
                        print(_u, "Fehler:", _e)
                else:
                    print(_u, "Strava nicht verbunden -- nichts zu tun")
