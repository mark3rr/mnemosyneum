// Lists of Apple Reminders (iCloud) on the page LISTEN. The iPhone app shares them with the server; the
// terminal shows them and proposes new entries and ticks, the owner confirms in the app. What cannot be
// sent waits on the card. Included by main.cpp before todo.h.
#pragma once

struct CloudItem { String title; char state; };              // ' ' open, 'x' tick proposed, '+' entry proposed
struct CloudList { String name; bool readOnly, canAdd; std::vector<CloudItem> items; };
static std::vector<CloudList> clouds;
static std::vector<String> cloudQueue;                       // changes not sent yet, one JSON each
static uint32_t cloudMs = 0, cloudTryMs = 0;
static bool cloudWorks = false;                              // the server knows the lists
static const char CLOUD_FILE[] = "/icloud.json", CLOUD_QUEUE[] = "/listen/warten.jsonl";
static const uint32_t CLOUD_EVERY_MS = 5 * 60 * 1000;

static void cloudMark(const String &list, const String &title, bool tick)
{
    for (auto &l : clouds) if (l.name == list) {
        for (auto &i : l.items) if (i.title == title) { if (tick) i.state = 'x'; return; }
        if (!tick) l.items.push_back({title, '+'});
        return;
    }
}

static bool cloudWaiting(const String &list, const String &title)      // still on the card
{
    for (auto &q : cloudQueue) {
        JsonDocument c;
        if (!deserializeJson(c, q) && c["liste"] == list && c["titel"] == title) return true;
    }
    return false;
}

static bool showClouds(const String &json)
{
    JsonDocument d;
    if (deserializeJson(d, json) || !d["listen"].is<JsonArray>()) return false;
    clouds.clear();
    for (JsonVariant v : d["listen"].as<JsonArray>()) {
        CloudList l{v["name"] | "", v["nur_lesen"] | false, v["hinzufuegen"] | true, {}};
        for (JsonVariant e : v["eintraege"].as<JsonArray>()) if (e.is<const char *>()) l.items.push_back({e.as<String>(), ' '});
        clouds.push_back(l);
        for (JsonVariant w : v["wartet"].as<JsonArray>()) cloudMark(l.name, w["titel"] | "", w["aktion"] == "abhaken");
    }
    for (auto &q : cloudQueue) {
        JsonDocument c;
        if (!deserializeJson(c, q)) cloudMark(c["liste"] | "", c["titel"] | "", c["aktion"] == "abhaken");
    }
    return true;
}

static void saveCloudQueue()
{
    if (cloudQueue.empty()) { if (SD.exists(CLOUD_QUEUE)) SD.remove(CLOUD_QUEUE); return; }
    File f = SD.open(CLOUD_QUEUE, FILE_WRITE);
    for (auto &q : cloudQueue) if (f) f.print(q + "\n");
    if (f) f.close();
}

static void loadClouds()                                     // once, from the card
{
    static bool done = false;
    if (done || !sdOk) return;
    done = true;
    String s = SD.exists(CLOUD_QUEUE) ? readText(CLOUD_QUEUE, 12000) : String("");
    while (s.length()) {
        int nl = s.indexOf('\n');
        String line = nl < 0 ? s : s.substring(0, nl);
        s = nl < 0 ? String("") : s.substring(nl + 1);
        if (line.startsWith("{")) cloudQueue.push_back(line);
    }
    if (SD.exists(CLOUD_FILE)) showClouds(readText(CLOUD_FILE, 30000));
}

static void cloudChange(const String &list, const String &title, bool tick)
{
    struct tm t;
    char b[40];
    if (clockTime(t)) strftime(b, sizeof b, "%Y%m%d-%H%M%S", &t);
    else snprintf(b, sizeof b, "00000000-%06lu", (unsigned long)(millis() / 1000));
    JsonDocument d;
    d["was"] = "liste";
    d["id"] = String(b) + "-" + String((int)(esp_random() % 90000 + 10000));
    d["liste"] = list;
    d["titel"] = title;
    d["aktion"] = tick ? "abhaken" : "hinzufuegen";
    String line;
    serializeJson(d, line);
    cloudQueue.push_back(line);
    saveCloudQueue();
    cloudMark(list, title, tick);
    cloudTryMs = 0;
}

// Sends the oldest change. The server knows the id, so one sent twice arrives once.
static String sendCloudChange()                              // a message for the page, "" = nothing to say
{
    static int refused = 0;
    cloudTryMs = max((uint32_t)1, (uint32_t)millis());
    String out, err;
    int code = relayPreferred() ? CODE_RELAY_FIRST : request(apiBase() + "/liste", "POST", cloudQueue[0], out, 10000, true);
    if (relayNeeded(code)) code = relayJob("status", cloudQueue[0], out, 20000, err) ? 200 : -1;
    JsonDocument r;
    const bool taken = (code == 200 || code == 201) && !deserializeJson(r, out) && r["liste"].is<const char *>();
    const char *no = code == 403 ? "Diese Liste ist hier nur zum Lesen" : code == 409 ? "Nicht eindeutig, bitte in Erinnerungen abhaken" : nullptr;
    if (!taken && !no && !(cloudWorks && WiFi.status() == WL_CONNECTED && ++refused >= 3)) return "Wartet auf der Karte, wird später gesendet";
    refused = 0;
    cloudQueue.erase(cloudQueue.begin());
    saveCloudQueue();
    cloudTryMs = 0;
    if (cloudQueue.empty()) cloudMs = 0;                     // ask for the new state
    return taken ? "Gesendet, in der App bestätigen" : no ? no : "Der Server hat die Änderung abgelehnt";
}

static void fetchClouds()
{
    cloudMs = max((uint32_t)1, (uint32_t)millis());
    String body, err;
    int code = relayPreferred() ? CODE_RELAY_FIRST : request(apiBase() + "/listen", "GET", "", body, 10000, true);
    if (relayNeeded(code)) code = relayJob("status", "{\"was\": \"listen\"}", body, 20000, err) ? 200 : -1;
    if (code != 200 || !showClouds(body)) return;            // the last state stays
    cloudWorks = true;
    if (!sdOk) return;
    File f = SD.open(CLOUD_FILE, FILE_WRITE);
    if (f) { f.print(body); f.close(); }
}
