// Page KALENDER: the next two weeks, from the Mnemosyneum server or straight from Home Assistant.
// Kept on the card, so it can be read without a network. Included by main.cpp.
#pragma once

static Service calendar;                     // Home Assistant: address, key, model = "calendar.a,calendar.b"
struct CalendarLine { String text; bool day; };
static std::vector<CalendarLine> calendarLines;
static String calendarNote;
static uint32_t calendarMs = 0;              // last question, 0 = not yet
static time_t calendarAt = 0;                // age of what is shown
static const char CALENDAR_FILE[] = "/kalender.json";
static const uint32_t CALENDAR_EVERY_MS = 15 * 60 * 1000;
static const int CALENDAR_DAYS = 14;

static bool calendarSet() { return calendar.url.length() || (serverSet() && key.length()); }

static String dayTitle(const String &iso)    // "2026-12-30" -> "Morgen, Mi 30.12."
{
    static const char *wd[] = {"So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"};
    struct tm t = {}, now;
    t.tm_year = iso.substring(0, 4).toInt() - 1900;
    t.tm_mon = iso.substring(5, 7).toInt() - 1;
    t.tm_mday = iso.substring(8, 10).toInt();
    t.tm_hour = 12;
    t.tm_isdst = -1;
    time_t at = mktime(&t);
    char b[40];
    snprintf(b, sizeof b, "%s %d.%d.", wd[t.tm_wday], t.tm_mday, t.tm_mon + 1);
    if (!clockTime(now)) return b;
    now.tm_hour = 12; now.tm_min = now.tm_sec = 0; now.tm_isdst = -1;
    int days = (int)lround(difftime(at, mktime(&now)) / 86400);
    return days == 0 ? "Heute, " + String(b) : days == 1 ? "Morgen, " + String(b) : String(b);
}

static String today()
{
    struct tm t;
    if (!clockTime(t)) return "";
    char b[16];
    snprintf(b, sizeof b, "%04d-%02d-%02d", t.tm_year + 1900, t.tm_mon + 1, t.tm_mday);
    return b;
}

static bool showCalendar(const String &json)
{
    JsonDocument d;
    if (deserializeJson(d, json) || !d["termine"].is<JsonArray>()) return false;
    calendarAt = d["stand"] | 0;
    calendarLines.clear();
    String day;
    const String first = today();
    for (JsonVariant v : d["termine"].as<JsonArray>()) {
        String on = v["tag"] | "", from = v["von"] | "", until = v["bis"] | "", place = v["ort"] | "";
        if (on.length() != 10 || (first.length() && on < first)) continue;     // over since it was fetched
        if (on != day) { day = on; calendarLines.push_back({dayTitle(on), true}); }
        String line = (from.length() ? from + (until.length() ? "-" + until : String("")) : until.length() ? "bis " + until : String("ganztags")) + "  " + (v["titel"] | "");
        calendarLines.push_back({plainText(line + (place.length() ? ", " + place : String(""))), false});
    }
    return true;
}

// Home Assistant answers per calendar; the result gets the form the Mnemosyneum server uses.
static int calendarFromHome(String &json)
{
    struct Event { String day, from, until, title, place; };
    std::vector<Event> all;
    const String first = today();
    time_t now = time(nullptr);
    char a[24], b[24];
    struct tm t;
    time_t start = now - now % 86400, end = start + (CALENDAR_DAYS + 1) * 86400;
    gmtime_r(&start, &t); strftime(a, sizeof a, "%Y-%m-%dT%H:%M:%SZ", &t);
    gmtime_r(&end, &t); strftime(b, sizeof b, "%Y-%m-%dT%H:%M:%SZ", &t);
    String names = calendar.model.length() ? calendar.model : String("calendar.familie");
    while (names.length()) {
        int comma = names.indexOf(',');
        String name = comma < 0 ? names : names.substring(0, comma);
        names = comma < 0 ? String("") : names.substring(comma + 1);
        name.trim();
        String body;
        int code = webGet(calendar.url + "/api/calendars/" + name + "?start=" + a + "&end=" + b, calendar.key, body);
        if (code != 200) return code;
        JsonDocument filter, d;
        for (const char *k : {"summary", "location"}) filter[0][k] = true;
        for (const char *k : {"date", "dateTime"}) filter[0]["start"][k] = filter[0]["end"][k] = true;
        if (deserializeJson(d, body, DeserializationOption::Filter(filter))) return CODE_INCOMPLETE;
        for (JsonVariant v : d.as<JsonArray>()) {
            String s = v["start"]["dateTime"] | (v["start"]["date"] | ""), e = v["end"]["dateTime"] | "";
            if (s.length() < 10) continue;
            const bool running = first.length() && s.substring(0, 10) < first;       // started earlier: shown today
            if (running) s = first;
            all.push_back({s.substring(0, 10), s.length() > 15 ? s.substring(11, 16) : String(""), e.length() > 15 ? e.substring(11, 16) : String(""),
                           cutText(v["summary"] | "", 80), cutText(v["location"] | "", 60)});
        }
    }
    std::sort(all.begin(), all.end(), [](const Event &x, const Event &y) { return x.day != y.day ? x.day < y.day : x.from < y.from; });
    JsonDocument out;
    out["stand"] = (uint32_t)now;
    out["termine"].to<JsonArray>();
    for (size_t i = 0; i < all.size() && i < 60; i++) {
        JsonObject o = out["termine"].add<JsonObject>();
        o["tag"] = all[i].day; o["von"] = all[i].from; o["bis"] = all[i].until; o["titel"] = all[i].title; o["ort"] = all[i].place;
    }
    json = "";
    serializeJson(out, json);
    return 200;
}

static void loadCalendar()                   // from the card, at start
{
    if (!sdOk || !SD.exists(CALENDAR_FILE)) return;
    File f = SD.open(CALENDAR_FILE, FILE_READ);
    if (!f || f.size() > 20000) return;
    String s;
    while (f.available()) s += (char)f.read();
    f.close();
    showCalendar(s);
}

static void fetchCalendar()
{
    calendarMs = max((uint32_t)1, (uint32_t)millis());
    String body, err;
    int code;
    if (calendar.url.length()) code = calendarFromHome(body);
    else if (!key.length()) { calendarNote = "Schlüssel fehlt"; return; }
    else {
        code = relayPreferred() ? CODE_RELAY_FIRST : request(apiBase() + "/termine", "GET", "", body, 12000, true);
        if (relayNeeded(code)) {
            if (!relayJob("status", "{\"was\": \"termine\"}", body, 20000, err)) { calendarNote = err; return; }
            code = 200;
        }
    }
    if (code == 404) { calendarNote = "Der Server kennt den Kalender noch nicht"; return; }
    if (code != 200) { calendarNote = calendar.url.length() ? webError(code) : httpError(code); return; }
    if (!showCalendar(body)) { calendarNote = "Der Server liefert keinen Kalender"; return; }
    calendarNote = "";
    if (!sdOk) return;
    File f = SD.open(CALENDAR_FILE, FILE_WRITE);
    if (f) { f.print(body); f.close(); }
}

static void drawKalender()
{
    canvas.setFont(&fonts::efontJA_12);
    std::vector<std::pair<String, uint32_t>> lines;
    for (auto &l : calendarLines) {
        auto parts = wrap(l.text, l.day ? 226 : 214);
        for (size_t i = 0; i < parts.size(); i++) lines.push_back({l.day ? parts[i] : (i ? "    " : "  ") + parts[i], l.day ? C_VIOLET : C_FG});
    }
    if (lines.empty()) lines.push_back({calendarAt ? String("Keine Termine in den nächsten 14 Tagen.") : calendarNote.length() ? String("") : waitText("lade Kalender ..."), C_MUTED});
    drawColoured(lines, 22, 114);
    canvas.drawFastHLine(0, 116, 240, col(C_LINE));
    canvas.setFont(&fonts::efontJA_10);
    canvas.setTextColor(col(calendarNote.length() ? C_WARN : C_MUTED));
    String foot = calendarNote;
    if (!foot.length() && calendarAt) {
        struct tm t;
        char b[40];
        localtime_r(&calendarAt, &t);
        snprintf(b, sizeof b, "Stand %d.%d. %02d:%02d", t.tm_mday, t.tm_mon + 1, t.tm_hour, t.tm_min);
        foot = b;
    }
    canvas.drawString(foot, 4, 120);
    if (!calendarNote.length()) canvas.drawRightString("; .  Enter lädt", 236, 120);
}
