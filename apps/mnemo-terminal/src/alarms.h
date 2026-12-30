// Alarm clock on the device itself (page WECKER): needs no server and no network, only the time.
// Included by main.cpp.
#pragma once

static std::vector<AlarmEntry> alarms;
static const size_t MAX_ALARMS = 12;
static const int ALARM_LATE_S = 600;         // switched off at that time: later than this it is skipped
static String alarmNote;

static void saveAlarms()                     // one line each: on|minute|days|text
{
    String s;
    for (auto &a : alarms) s += String(a.on ? 1 : 0) + "|" + String(a.minute) + "|" + String((int)a.days) + "|" + a.text + "\n";
    prefs.putString("alarms", s);
}

static void loadAlarms()
{
    String s = prefs.getString("alarms", "");
    alarms.clear();
    while (s.length() && alarms.size() < MAX_ALARMS) {
        int nl = s.indexOf('\n');
        String line = nl < 0 ? s : s.substring(0, nl);
        s = nl < 0 ? String("") : s.substring(nl + 1);
        int p = line.indexOf('|'), q = p < 0 ? -1 : line.indexOf('|', p + 1), r = q < 0 ? -1 : line.indexOf('|', q + 1);
        if (r < 0) continue;
        AlarmEntry a;
        a.on = line[0] == '1';
        a.minute = constrain((int)line.substring(p + 1, q).toInt(), 0, 1439);
        a.days = line.substring(q + 1, r).toInt() & 0x7F;
        a.text = line.substring(r + 1);
        alarms.push_back(a);
    }
}

// Index of an alarm that has to ring now, -1 = none. Works out the times as soon as the clock is set.
static int alarmDue()
{
    struct tm t;
    if (!alarms.size() || !clockTime(t)) return -1;
    time_t now = time(nullptr);
    for (size_t i = 0; i < alarms.size(); i++) {
        AlarmEntry &a = alarms[i];
        if (!a.on) continue;
        // Set again if the clock was corrected backwards by a lot.
        if (!a.next || a.next - now > 8 * 86400) a.next = alarmNext(a, now);
        if (a.next && a.next <= now) {
            if (now - a.next < ALARM_LATE_S) return i;
            a.next = alarmNext(a, now);
        }
    }
    return -1;
}

static time_t nextAlarm()                    // 0 = none
{
    time_t first = 0;
    for (auto &a : alarms) if (a.on && a.next && (!first || a.next < first)) first = a.next;
    return first;
}

static bool somethingDue() { return timerDue() || alarmDue() >= 0; }

static void localTimer(const String &text, uint32_t ms, bool snooze)
{
    static int no = 0;
    timers.push_back({(snooze ? "lokal-w" : "lokal-t") + String(millis()) + "-" + String(no++), text, (uint32_t)millis() + ms});
    std::sort(timers.begin(), timers.end(), [](const TimerEntry &a, const TimerEntry &b) { return (int32_t)(a.due - b.due) < 0; });
}

