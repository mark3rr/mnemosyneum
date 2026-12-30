// Page WECKER. Included by main.cpp.
#pragma once

static void submitAlarm(const String &text)
{
    if (text.startsWith("+")) {              // "+10 Tee": a timer
        String rest = text.substring(1), word = nextWord(rest);
        int minutes = allDigits(word) && word.length() < 5 ? word.toInt() : 0;
        if (minutes < 1 || minutes > 1439) { alarmNote = "Minuten zwischen 1 und 1439"; return; }
        localTimer(rest.length() ? rest : "Timer " + String(minutes) + " Minuten", minutes * 60000UL, false);
        alarmNote = "Timer läuft: " + String(minutes) + " Minuten";
        return;
    }
    AlarmEntry a;
    if (!parseAlarm(text, a)) { alarmNote = "So: 7:30 mo-fr Aufstehen  oder +10 Tee"; return; }
    if (alarms.size() >= MAX_ALARMS) { alarmNote = "Höchstens " + String((int)MAX_ALARMS) + " Wecker"; return; }
    alarms.push_back(a);
    std::sort(alarms.begin(), alarms.end(), [](const AlarmEntry &x, const AlarmEntry &y) { return x.minute < y.minute; });
    saveAlarms();
    struct tm t;
    alarmNote = clockTime(t) ? String("Wecker gestellt") : String("Gestellt, aber die Uhrzeit fehlt noch (WLAN)");
}

static std::vector<int> localTimers()        // positions in `timers`
{
    std::vector<int> at;
    for (size_t i = 0; i < timers.size(); i++) if (timers[i].id.startsWith("lokal")) at.push_back(i);
    return at;
}

static void drawWecker()
{
    std::vector<Row> rows;
    char b[64];
    for (auto &a : alarms) {
        snprintf(b, sizeof b, "%02d:%02d  %s", a.minute / 60, a.minute % 60, daysText(a.days).c_str());
        rows.push_back({String(b) + (a.text.length() ? "  " + a.text : String("")), a.on ? "an" : "aus", a.on ? C_FG : C_MUTED});
    }
    for (int i : localTimers()) rows.push_back({"Timer  " + timers[i].text, timerLeft(timers[i]), C_CYAN});
    if (rows.empty()) drawHelp({"Noch kein Wecker. So stellst du einen:", "7:30             einmal", "7:30 mo-fr Aufstehen", "+10 Tee          in 10 Minuten"});
    else drawRows(rows, 22, alarmNote.length() ? 5 : 6);
    if (alarmNote.length()) drawNote(alarmNote);
    drawInput(rows.empty() ? "Zeit eingeben" : "Neu  Enter an/aus  Del löschen");
}

static bool keyWecker(char c, bool enter, bool del)
{
    const int n = alarms.size();
    auto local = localTimers();
    if (enter && cursor < n) {
        alarms[cursor].on = !alarms[cursor].on;
        alarms[cursor].next = 0;
        saveAlarms();
        alarmNote = "";
        return true;
    }
    if (del && cursor < n + (int)local.size()) {
        if (cursor < n) { alarms.erase(alarms.begin() + cursor); saveAlarms(); }
        else timers.erase(timers.begin() + local[cursor - n]);
        alarmNote = "Gelöscht";
        return true;
    }
    return enter || del;
}
