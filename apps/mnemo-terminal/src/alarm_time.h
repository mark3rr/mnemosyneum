// Alarm clock entries: reading what was typed, and when an alarm is due next. No hardware here.
#pragma once
#include <stdint.h>
#include <time.h>

struct AlarmEntry {
    int minute = 0;                              // of the day
    uint8_t days = 0;                            // bit 0 = Monday ... bit 6 = Sunday, 0 = only once
    bool on = true;
    String text;
    time_t next = 0;                             // 0 = not worked out yet
};

static const char *const DAY_NAMES[7] = {"mo", "di", "mi", "do", "fr", "sa", "so"};

static int dayIndex(const String &s)
{
    for (int i = 0; i < 7; i++) if (s == DAY_NAMES[i]) return i;
    return -1;
}

// "mo-fr", "sa", "mo,mi,fr", "täglich", "wochenende"; 0 = not a list of days
static uint8_t parseDays(String s)
{
    s.toLowerCase();
    if (s == "täglich" || s == "taeglich" || s == "immer") return 0x7F;
    if (s == "wochenende") return 0x60;
    if (s == "werktags") return 0x1F;
    uint8_t days = 0;
    while (s.length()) {
        int comma = s.indexOf(',');
        String part = comma < 0 ? s : s.substring(0, comma);
        s = comma < 0 ? String("") : s.substring(comma + 1);
        int dash = part.indexOf('-');
        int a = dayIndex(dash < 0 ? part : part.substring(0, dash)), b = dash < 0 ? a : dayIndex(part.substring(dash + 1));
        if (a < 0 || b < 0) return 0;
        for (int i = a;; i = (i + 1) % 7) { days |= 1 << i; if (i == b) break; }
    }
    return days;
}

static bool allDigits(const String &s)
{
    for (size_t i = 0; i < s.length(); i++) if (s[i] < '0' || s[i] > '9') return false;
    return s.length() > 0;
}

// "7", "7:30", "7.30", "0730" -> minute of the day, -1 = no time
static int parseTime(const String &s)
{
    int sep = s.indexOf(':');
    if (sep < 0) sep = s.indexOf('.');
    String h = sep < 0 ? s : s.substring(0, sep), m = sep < 0 ? String("0") : s.substring(sep + 1);
    if (sep < 0 && s.length() == 4) { h = s.substring(0, 2); m = s.substring(2); }
    if (!allDigits(h) || !allDigits(m) || h.length() > 2 || m.length() > 2 || (sep >= 0 && m.length() != 2)) return -1;
    int hour = h.toInt(), minute = m.toInt();
    return hour > 23 || minute > 59 ? -1 : hour * 60 + minute;
}

static String nextWord(String &rest)
{
    rest.trim();
    int sp = rest.indexOf(' ');
    String w = sp < 0 ? rest : rest.substring(0, sp);
    rest = sp < 0 ? String("") : rest.substring(sp + 1);
    rest.trim();
    return w;
}

// "7:30 mo-fr Aufstehen" -> entry; false if there is no time in front
static bool parseAlarm(String text, AlarmEntry &a)
{
    String word = nextWord(text);
    a.minute = parseTime(word);
    if (a.minute < 0) return false;
    if (text.startsWith("Uhr") || text.startsWith("uhr")) nextWord(text);
    String rest = text;
    word = nextWord(rest);
    a.days = parseDays(word);
    a.text = a.days ? rest : text;
    a.on = true;
    a.next = 0;
    return true;
}

// The next time after `now` this alarm rings, in the time zone of the device (also over a clock change).
static time_t alarmNext(const AlarmEntry &a, time_t now)
{
    for (int day = 0; day < 9; day++) {
        struct tm t;
        localtime_r(&now, &t);
        t.tm_mday += day;
        t.tm_hour = a.minute / 60;
        t.tm_min = a.minute % 60;
        t.tm_sec = 0;
        t.tm_isdst = -1;
        time_t at = mktime(&t);                  // also sets tm_wday
        if (at > now && (!a.days || a.days >> ((t.tm_wday + 6) % 7) & 1)) return at;
    }
    return 0;
}

static String daysText(uint8_t days)
{
    if (!days) return "einmal";
    if (days == 0x7F) return "täglich";
    if (days == 0x1F) return "Mo-Fr";
    if (days == 0x60) return "Sa+So";
    String s;
    for (int i = 0; i < 7; i++) if (days >> i & 1) {
        String d = DAY_NAMES[i];
        d[0] = d[0] - 'a' + 'A';
        s += (s.length() ? "," : "") + d;
    }
    return s;
}
