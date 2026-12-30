// Page LISTEN: to-do lists on the card, one text file each ("[ ] milk", "[x] bread"), so they can also
// be read and edited on a computer. Needs no server and no network. Included by main.cpp.
#pragma once

struct TodoItem { String text; bool done; };
struct TodoList { String name; int open; };
static std::vector<TodoList> todoLists;
static std::vector<TodoItem> todoItems;      // of the open list
static String todoName, todoNote;            // "" = the overview is shown
static bool todoRead = false;
static int todoEdit = -1;                    // entry (or list in the overview) whose text is being changed
static uint32_t todoDelMs = 0;
static String cloudName;                     // the open list belongs to iCloud

static CloudList *openCloud() { for (auto &l : clouds) if (l.name == cloudName) return &l; return nullptr; }
static const size_t TODO_LISTS = 30, TODO_ITEMS = 100;

static String todoPath(const String &name) { return "/listen/" + name + ".txt"; }

static std::vector<TodoItem> readTodo(const String &name)
{
    std::vector<TodoItem> items;
    String s = readText(todoPath(name), 16000);
    while (s.length() && items.size() < TODO_ITEMS) {
        int nl = s.indexOf('\n');
        String line = nl < 0 ? s : s.substring(0, nl);
        s = nl < 0 ? String("") : s.substring(nl + 1);
        line.trim();
        if (line.startsWith("- ")) line = line.substring(2);
        bool done = line.startsWith("[x]") || line.startsWith("[X]");
        if (done || line.startsWith("[ ]")) line = line.substring(3);
        line.trim();
        if (line.length()) items.push_back({cutText(line, 200), done});
    }
    return items;
}

static bool saveTodo()                       // first a new file, then the names: a power cut loses nothing
{
    const String path = todoPath(todoName), fresh = "/listen/neu.tmp";
    File f = SD.open(fresh, FILE_WRITE);
    bool ok = (bool)f;
    for (auto &i : todoItems) {
        String line = String(i.done ? "[x] " : "[ ] ") + i.text + "\n";
        ok = ok && f.print(line) == line.length();
    }
    if (f) f.close();
    if (ok) {
        if (SD.exists(path)) SD.remove(path);
        ok = SD.rename(fresh, path);
    }
    if (!ok) todoNote = "Nicht gespeichert, Karte voll?";
    return ok;
}

static void readTodoLists()
{
    todoRead = true;
    todoLists.clear();
    loadClouds();
    if (!sdOk) return;
    std::vector<String> names;
    File dir = SD.open("/listen");
    if (!dir) return;
    for (File f = dir.openNextFile(); f && names.size() < TODO_LISTS; f = dir.openNextFile()) {
        String name = f.name();
        name = name.substring(name.lastIndexOf('/') + 1);
        if (!f.isDirectory() && name.endsWith(".txt") && !name.startsWith(".")) names.push_back(name.substring(0, name.length() - 4));
    }
    dir.close();
    for (auto &n : names) {
        int open = 0;
        for (auto &i : readTodo(n)) if (!i.done) open++;
        todoLists.push_back({n, open});
    }
    std::sort(todoLists.begin(), todoLists.end(), [](const TodoList &a, const TodoList &b) { return strcasecmp(a.name.c_str(), b.name.c_str()) < 0; });
}

static String todoFileName(String s)         // what a FAT card allows
{
    for (char c : {'/', '\\', ':', '*', '?', '"', '<', '>', '|'}) s.replace(String(c), "-");
    s = cutText(s, 40);
    while (s.endsWith(".") || s.endsWith(" ")) s.remove(s.length() - 1);
    while (s.startsWith(".")) s.remove(0, 1);
    s.trim();
    return s;
}

static void submitTodo(const String &text)
{
    if (!sdOk) { todoNote = "SD-Karte fehlt"; return; }
    todoNote = "";
    if (cloudName.length()) {
        CloudList *l = openCloud();
        if (!l) return;
        if (l->readOnly) { todoNote = "Diese Liste ist hier nur zum Lesen"; return; }
        if (!l->canAdd) { todoNote = "Hier kannst du nur abhaken"; return; }
        cloudChange(cloudName, cutText(text, 200), false);
        cursor = l->items.size() - 1;
        return;
    }
    if (todoName.length()) {
        if (todoEdit >= 0 && todoEdit < (int)todoItems.size()) todoItems[todoEdit].text = cutText(text, 200);
        else if (todoItems.size() >= TODO_ITEMS) { todoNote = "Höchstens " + String((int)TODO_ITEMS) + " Einträge"; return; }
        else { todoItems.push_back({cutText(text, 200), false}); cursor = todoItems.size() - 1; }
        todoEdit = -1;
        saveTodo();
        return;
    }
    const String name = todoFileName(text);
    const int edit = todoEdit;
    todoEdit = -1;
    if (!name.length()) { todoNote = "So ein Name geht nicht"; return; }
    for (auto &l : todoLists) if (!strcasecmp(l.name.c_str(), name.c_str())) { todoNote = "Die Liste gibt es schon"; return; }
    if (edit >= 0 && edit < (int)todoLists.size()) {
        if (!SD.rename(todoPath(todoLists[edit].name), todoPath(name))) todoNote = "Nicht umbenannt";
        readTodoLists();
        return;
    }
    if (todoLists.size() >= TODO_LISTS) { todoNote = "Höchstens " + String((int)TODO_LISTS) + " Listen"; return; }
    todoName = name;
    todoItems.clear();
    cursor = 0;
    if (!saveTodo()) todoName = "";
}

static void drawTodo()
{
    std::vector<Row> rows;
    const char *hint;
    CloudList *cloud = cloudName.length() ? openCloud() : nullptr;
    if (cloudName.length()) {
        if (cloud) for (auto &i : cloud->items)
            rows.push_back({String(i.state == 'x' ? "[x] " : "[ ] ") + plainText(i.title), i.state == ' ' ? "" : "wartet", i.state == ' ' ? C_FG : C_WARN});
        hint = cloud && cloud->readOnly ? "Nur zum Lesen   Esc zurück" : cloud && !cloud->canAdd ? "Enter hakt ab   Esc zurück" : "Neu   Enter Haken   Esc zurück";
        if (rows.empty()) drawHelp({"Nichts offen."});
    } else if (!todoName.length()) {
        for (auto &l : todoLists) rows.push_back({l.name, l.open ? String(l.open) + " offen" : String("fertig"), l.open ? C_FG : C_MUTED});
        for (auto &l : clouds) {
            int open = 0;
            for (auto &i : l.items) if (i.state != 'x') open++;
            rows.push_back({plainText(l.name), "iCloud  " + (open ? String(open) + " offen" : String("fertig")), open ? C_CYAN : C_MUTED});
        }
        hint = todoEdit >= 0 ? "Neuer Name" : rows.empty() ? "Name der ersten Liste" : "Neue Liste   Fn+E umbenennen";
        if (rows.empty()) drawHelp({sdOk ? "Noch keine Liste." : "SD-Karte fehlt.", "Namen tippen, Enter legt sie an."});
    } else {
        for (auto &i : todoItems) rows.push_back({String(i.done ? "[x] " : "[ ] ") + i.text, "", i.done ? C_MUTED : C_FG});
        hint = "Neu  Enter Haken  Fn+E ändern";
        if (rows.empty()) drawHelp({"Die Liste ist leer.", "Eintrag tippen, Enter.   Esc = zurück"});
    }
    if (rows.size()) drawRows(rows, 22, todoNote.length() || todoName.length() || cloudName.length() ? 5 : 6);
    if (todoNote.length()) drawNote(todoNote);
    else if (cloudName.length()) {
        canvas.setFont(&fonts::efontJA_10);
        canvas.setTextColor(col(C_CYAN));
        canvas.drawString(wrap("iCloud: " + plainText(cloudName), 228)[0], 6, 103);
    } else if (todoName.length()) {
        canvas.setFont(&fonts::efontJA_10);
        canvas.setTextColor(col(C_VIOLET));
        canvas.drawString(todoName, 6, 103);
        canvas.setTextColor(col(C_MUTED));
        if (canvas.textWidth(todoName) < 110) canvas.drawRightString("Del löscht  Esc zurück", 234, 103);
    }
    drawInput(hint);
}

static void editTodo()                       // Fn + E: the text goes to the input line
{
    if (cloudName.length() || (!todoName.length() && cursor >= (int)todoLists.size())) { todoNote = clouds.size() ? "Ändern geht nur in Apple Erinnerungen" : ""; return; }
    if (todoName.length() ? cursor >= (int)todoItems.size() : cursor >= (int)todoLists.size()) return;
    todoEdit = cursor;
    todoNote = "";
    input = todoName.length() ? todoItems[cursor].text : todoLists[cursor].name;
}

static bool keyTodo(char c, bool enter, bool del)
{
    const bool back = c == '`' || c == '~';
    const bool sure = todoDelMs && millis() - todoDelMs < 4000;
    todoEdit = -1;
    if (!del) todoDelMs = 0;
    if (cloudName.length()) {
        CloudList *l = openCloud();
        if (back || !l) { cloudName = todoNote = ""; cursor = 0; readTodoLists(); return true; }
        if (cursor >= (int)l->items.size()) return enter || del;
        const CloudItem i = l->items[cursor];
        if (del) todoNote = "Löschen geht nur in Apple Erinnerungen";
        else if (enter && l->readOnly) todoNote = "Diese Liste ist hier nur zum Lesen";
        else if (enter && i.state != ' ') todoNote = "Wartet auf dein Ja in der App";
        else if (enter) { todoNote = ""; cloudChange(cloudName, i.title, true); }
        return enter || del;
    }
    if (!todoName.length()) {
        const int cloud = cursor - (int)todoLists.size();
        if (cloud >= 0) {
            if (cloud < (int)clouds.size()) {
                if (enter) { cloudName = clouds[cloud].name; cursor = 0; todoNote = ""; }
                else if (del) todoNote = "Löschen geht nur in Apple Erinnerungen";
            }
            return enter || del || back;
        }
        if (enter) { todoName = todoLists[cursor].name; todoItems = readTodo(todoName); cursor = 0; todoNote = ""; }
        else if (del && !sure) { todoDelMs = max((uint32_t)1, (uint32_t)millis()); todoNote = "Noch mal Del löscht die ganze Liste"; }
        else if (del) { SD.remove(todoPath(todoLists[cursor].name)); todoDelMs = 0; todoNote = "Gelöscht"; readTodoLists(); }
        return enter || del || back;
    }
    if (back) {
        const String was = todoName;
        todoName = todoNote = "";
        readTodoLists();
        for (size_t i = 0; i < todoLists.size(); i++) if (todoLists[i].name == was) cursor = i;
        return true;
    }
    if (cursor >= (int)todoItems.size()) return enter || del;
    if (enter) { todoItems[cursor].done = !todoItems[cursor].done; todoNote = ""; saveTodo(); }
    else if (del && !sure && !todoItems[cursor].done) { todoDelMs = max((uint32_t)1, (uint32_t)millis()); todoNote = "Noch mal Del löscht den Eintrag"; }
    else if (del) { todoItems.erase(todoItems.begin() + cursor); todoDelMs = 0; todoNote = ""; saveTodo(); }
    return enter || del;
}
