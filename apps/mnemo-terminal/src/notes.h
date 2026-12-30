// Page NOTIZEN: every note is a text file on the card first, so none is lost without a network. With a
// Mnemosyneum server it is then handed over; until that worked it waits in /notizen/offen.
// Included by main.cpp.
#pragma once

struct NoteFile { String name, first; bool open; };
static std::vector<NoteFile> notes;          // newest first
static String noteText, noteNote;            // the note being read, and a message
static bool notesRead = false;
static uint32_t notesTryMs = 0, notesDelMs = 0;
static const size_t NOTES_SHOWN = 40;

static String notePath(const NoteFile &n) { return String(n.open ? "/notizen/offen/" : "/notizen/") + n.name; }

static String readText(const String &path, size_t most)
{
    File f = SD.open(path, FILE_READ);
    String s;
    while (f && f.available() && s.length() < most) s += (char)f.read();
    if (f) f.close();
    return s;
}

static void readNotes()
{
    notes.clear();
    notesRead = true;
    if (!sdOk) return;
    for (int open = 0; open < 2; open++) {
        File dir = SD.open(open ? "/notizen/offen" : "/notizen");
        if (!dir) continue;
        for (File f = dir.openNextFile(); f; f = dir.openNextFile()) {
            String name = f.name();
            name = name.substring(name.lastIndexOf('/') + 1);
            if (f.isDirectory() || !name.endsWith(".txt") || name.startsWith(".")) continue;
            notes.push_back({name, "", open == 1});
            // Only the newest ones stay in memory; the names start with the date.
            std::sort(notes.begin(), notes.end(), [](const NoteFile &a, const NoteFile &b) { return a.name > b.name; });
            if (notes.size() > NOTES_SHOWN) notes.pop_back();
        }
        dir.close();
    }
    for (auto &n : notes) {
        n.first = cutText(readText(notePath(n), 70), 60);
        n.first.replace("\n", " ");
    }
}

static bool notesWaiting() { for (auto &n : notes) if (n.open) return true; return false; }

// Hands the oldest waiting note over. The server knows the id, so a note sent twice arrives once.
static bool sendNote()
{
    notesTryMs = max((uint32_t)1, (uint32_t)millis());
    for (int i = (int)notes.size() - 1; i >= 0; i--) {
        if (!notes[i].open) continue;
        JsonDocument d;
        String body, out, err;
        d["was"] = "notiz";
        d["id"] = notes[i].name.substring(0, notes[i].name.length() - 4);
        d["text"] = readText(notePath(notes[i]), 2000);
        serializeJson(d, body);
        int code = relayPreferred() ? CODE_RELAY_FIRST : request(apiBase() + "/notiz", "POST", body, out, 10000, true);
        if (relayNeeded(code)) code = relayJob("status", body, out, 20000, err) ? 200 : -1;
        JsonDocument r;
        bool taken = (code == 200 || code == 201) && !deserializeJson(r, out) && r["notiz"].is<const char *>();
        if (!taken) { noteNote = code == 404 || code == 200 ? String("Gespeichert, der Server nimmt noch keine Notizen") : String("Gespeichert, wird später übertragen"); return false; }
        SD.rename(notePath(notes[i]), "/notizen/" + notes[i].name);
        notes[i].open = false;
        noteNote = "Übertragen, in der App bestätigen";
        notesTryMs = 0;                      // the next one at once
        return true;
    }
    return false;
}

static void submitNote(const String &text)
{
    if (!sdOk) { noteNote = "SD-Karte fehlt"; return; }
    if (!notesRead) readNotes();
    struct tm t;
    char b[40];
    if (clockTime(t)) strftime(b, sizeof b, "%Y%m%d-%H%M%S", &t);
    else snprintf(b, sizeof b, "00000000-%06lu", (unsigned long)(millis() / 1000));
    const bool hand = serverSet() && key.length();
    NoteFile n{String(b) + "-" + String((int)(esp_random() % 900 + 100)) + ".txt", cutText(text, 60), hand};
    File f = SD.open(notePath(n), FILE_WRITE);
    if (!f || f.print(text) != text.length()) { noteNote = "Nicht gespeichert, Karte voll?"; if (f) f.close(); return; }
    f.close();
    notes.insert(notes.begin(), n);
    if (notes.size() > NOTES_SHOWN) notes.pop_back();
    cursor = 0;
    noteNote = "Gespeichert";
    notesTryMs = 0;
}

static void drawNotizen()
{
    canvas.setFont(&fonts::efontJA_12);
    if (input.length()) {                    // the whole text while typing
        auto lines = wrap(input + "_", 226);
        std::vector<std::pair<String, uint32_t>> shown;
        for (size_t i = lines.size() > 6 ? lines.size() - 6 : 0; i < lines.size(); i++) shown.push_back({lines[i], C_CYAN});
        drawColoured(shown, 22, 108);
        canvas.drawFastHLine(0, 116, 240, col(C_LINE));
        canvas.setFont(&fonts::efontJA_10);
        canvas.setTextColor(col(C_MUTED));
        canvas.drawString("Enter = speichern", 4, 120);
        canvas.drawRightString(String((int)input.length()) + "/" + String((int)NOTE_CHARS), 236, 120);
        return;
    }
    if (noteText.length()) {
        std::vector<std::pair<String, uint32_t>> lines;
        for (auto &l : wrap(noteText, 226)) lines.push_back({l, C_FG});
        drawColoured(lines, 22, 114);
        canvas.drawFastHLine(0, 116, 240, col(C_LINE));
        canvas.setFont(&fonts::efontJA_10);
        canvas.setTextColor(col(C_MUTED));
        canvas.drawString("Esc = zurück   ; . blättern   Del = löschen", 4, 120);
        return;
    }
    std::vector<Row> rows;
    for (auto &n : notes) {
        String day = n.name.startsWith("0000") ? String("") : String((int)n.name.substring(6, 8).toInt()) + "." + String((int)n.name.substring(4, 6).toInt()) + ".";
        rows.push_back({n.first, (n.open ? "wartet " : "") + day, n.open ? C_WARN : C_FG});
    }
    if (rows.empty()) drawHelp({sdOk ? "Noch keine Notiz." : "SD-Karte fehlt.", "Einfach lostippen, Enter speichert."});
    else drawRows(rows, 22, noteNote.length() ? 5 : 6);
    if (noteNote.length()) drawNote(noteNote);
    drawInput("Neue Notiz tippen");
}

static bool keyNotizen(char c, bool enter, bool del)
{
    const bool there = cursor < (int)notes.size();
    if (noteText.length() && (c == '`' || c == '~' || enter)) { noteText = ""; scroll = 0; return true; }
    if (enter && there) { noteText = readText(notePath(notes[cursor]), 4000); scroll = 0; noteNote = ""; return true; }
    if (del && there) {
        if (!notesDelMs || millis() - notesDelMs > 4000) {
            notesDelMs = max((uint32_t)1, (uint32_t)millis());
            noteNote = "Noch mal Del löscht diese Notiz";
            noteText = "";
            return true;
        }
        notesDelMs = 0;
        SD.remove(notePath(notes[cursor]));
        notes.erase(notes.begin() + cursor);
        noteText = "";
        noteNote = "Gelöscht";
        return true;
    }
    return enter || del;
}
