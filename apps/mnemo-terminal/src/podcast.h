// Page PODCAST: search, subscribe, load episodes to the card and play them. Straight from the
// publishers, no server in between. An episode is loaded as fast as possible and then plays from the
// card with the radio off. Only MP3. Included by main.cpp.
#pragma once
#define MINIMP3_IMPLEMENTATION
#define MINIMP3_ONLY_MP3
#define MINIMP3_NO_SIMD
#include "minimp3.h"

struct Show { String name, url; };
struct Loaded { String id, title, show; bool byItself = false; };   // byItself: loaded without being asked
static std::vector<Show> shows, found;       // subscribed, and results of a search
static std::vector<Episode> episodes;        // of the open podcast
static std::vector<Loaded> loaded;           // on the card, newest first
enum PodView { V_SHOWS, V_FOUND, V_EPISODES, V_LOADED, V_LOADING, V_PLAYING };
static int podView = V_SHOWS;
static Show openShow;
static String podNote, podCountry = "DE";
static bool podRead = false;
static bool podConnecting = false;           // the loader itself opens a connection
static uint32_t podDelMs = 0;
static const char SHOWS_FILE[] = "/podcasts/abos.txt", LOADED_FILE[] = "/podcasts/geladen.txt";
static const size_t POD_KEEP = 3;                            // newest episodes of a subscription kept on the card

static String oneLine(String s) { s.replace("|", "/"); s.replace("\n", " "); s.replace("\r", " "); return s; }

static String podId(const String &url)       // short name for the file
{
    uint32_t a = 2166136261u, b = 5381;
    for (size_t i = 0; i < url.length(); i++) { a = (a ^ (uint8_t)url[i]) * 16777619u; b = b * 33 + (uint8_t)url[i]; }
    char s[20];
    snprintf(s, sizeof s, "%08lx%04lx", (unsigned long)a, (unsigned long)(b & 0xFFFF));
    return s;
}
static String podFile(const String &id, const char *end) { return "/podcasts/" + id + end; }

static void saveShows()
{
    File f = SD.open(SHOWS_FILE, FILE_WRITE);
    for (auto &s : shows) if (f) f.print(oneLine(s.name) + "|" + s.url + "\n");
    if (f) f.close();
}

static void saveLoaded()
{
    File f = SD.open(LOADED_FILE, FILE_WRITE);
    for (auto &l : loaded) if (f) f.print(String(l.byItself ? "*" : "") + l.id + "|" + oneLine(l.show) + "|" + oneLine(l.title) + "\n");
    if (f) f.close();
}

static void readPodcasts()
{
    podRead = true;
    shows.clear();
    loaded.clear();
    if (!sdOk) return;
    String s = SD.exists(SHOWS_FILE) ? readText(SHOWS_FILE, 12000) : String("");
    while (s.length()) {
        int nl = s.indexOf('\n');
        String line = nl < 0 ? s : s.substring(0, nl);
        s = nl < 0 ? String("") : s.substring(nl + 1);
        line.trim();
        int bar = line.indexOf('|');
        if (bar > 0 && line.substring(bar + 1).startsWith("http")) shows.push_back({line.substring(0, bar), line.substring(bar + 1)});
    }
    s = SD.exists(LOADED_FILE) ? readText(LOADED_FILE, 12000) : String("");
    while (s.length()) {
        int nl = s.indexOf('\n');
        String line = nl < 0 ? s : s.substring(0, nl);
        s = nl < 0 ? String("") : s.substring(nl + 1);
        int p = line.indexOf('|'), q = p < 0 ? -1 : line.indexOf('|', p + 1);
        if (q < 0) continue;
        const bool star = line[0] == '*';
        Loaded l{line.substring(star, p), line.substring(q + 1), line.substring(p + 1, q), star};
        if (SD.exists(podFile(l.id, ".mp3"))) loaded.push_back(l);
    }
}

static void subscribe(const Show &s)
{
    for (auto &k : shows) if (k.url == s.url) { podNote = "Schon abonniert"; return; }
    shows.push_back({oneLine(s.name), s.url});
    std::sort(shows.begin(), shows.end(), [](const Show &a, const Show &b) { return strcasecmp(a.name.c_str(), b.name.c_str()) < 0; });
    saveShows();
    podNote = "Abonniert";
}

static void searchPodcast(const String &text)
{
    if (text.startsWith("http://") || text.startsWith("https://")) { subscribe({cutText(text.substring(text.indexOf("://") + 3), 40), text}); return; }
    busy("suche ...");
    String body;
    int code = webGet("https://itunes.apple.com/search?media=podcast&limit=8&country=" + podCountry + "&term=" + urlEncode(text), "", body);
    if (code != 200) { podNote = webError(code); return; }
    JsonDocument filter, d;
    for (const char *k : {"collectionName", "feedUrl"}) filter["results"][0][k] = true;
    if (deserializeJson(d, body, DeserializationOption::Filter(filter))) { podNote = "Antwort unlesbar"; return; }
    found.clear();
    for (JsonVariant v : d["results"].as<JsonArray>()) {
        String url = v["feedUrl"] | "";
        if (url.length()) found.push_back({cutText(plainText(v["collectionName"] | ""), 70), url});
    }
    podNote = found.empty() ? "Nichts gefunden" : "";
    if (found.size()) { podView = V_FOUND; cursor = 0; }
}

// Reads the newest `most` episodes of a feed. False = podNote says why.
static bool readFeed(const Show &s, size_t most, std::vector<Episode> &list, String &name)
{
    RawAnswer a;
    std::unique_ptr<WiFiClient> c(webOpen(s.url, "", 0, a));
    if (!c || a.code != 200) { podNote = webError(a.code); return false; }
    struct Until : RssItems {                    // ends the connection as soon as there is enough
        WiFiClient &c;
        Until(WiFiClient &c, size_t most) : RssItems(most), c(c) {}
        size_t write(const uint8_t *b, size_t n) override { RssItems::write(b, n); if (full()) c.stop(); return n; }
        using RssItems::write;
    } feed(*c, most);
    readBody(*c, a, feed);
    c->stop();
    list = feed.items;
    name = feed.show;
    if (list.empty()) podNote = feed.otherFormat ? "Diesen Podcast gibt es nicht als MP3" : "Keine Folgen gefunden";
    return !list.empty();
}

static bool openPodcast(const Show &s)
{
    busy("lade Folgen ...");
    episodes.clear();                                         // room for the connection
    found.clear();
    openShow = s;
    String name;
    if (!readFeed(s, 15, episodes, name)) return false;
    if (name.length() && s.name.startsWith(cutText(s.url.substring(s.url.indexOf("://") + 3), 40)))
        for (auto &k : shows) if (k.url == s.url) { openShow.name = k.name = oneLine(name); saveShows(); }
    podNote = "";
    podView = V_EPISODES;
    cursor = 0;
    return true;
}

// --- loading ------------------------------------------------------------------------------

// Writes an episode to the card piece by piece, while it may already be playing. A broken connection
// is continued where it stopped, also after a restart.
class Loader {
    String url, id;
    std::unique_ptr<WiFiClient> c;
    std::unique_ptr<BodyStream> body;
    File &f;
    uint8_t *buf = nullptr;
    size_t fill = 0;
    uint32_t safe = 0;
    int tries = 0;
    uint32_t lastMs = 0, againMs = 0;
    static const size_t BUF = 4096;

    void flush()
    {
        if (!fill) return;
        // A card answers late or not at all now and then. Tried again, from the third time on with the card
        // started anew; the bytes stay in the buffer until they are written.
        bool ok = false;
        for (int n = 0; n < 5 && !ok; n++) {
            if (n) delay(50 * n);
            if (n >= 2) {
                f.close();
                cardAgain();
                f = SD.open(podFile(id, ".teil"), "r+");
            }
            ok = f && f.seek(got) && f.write(buf, fill) == fill;
        }
        if (ok) {
            got += fill;
            if (got - safe > 512 * 1024) { f.flush(); safe = got; }        // so a restart loses little
        } else {
            const uint64_t all = SD.totalBytes(), used = all ? SD.usedBytes() : 0;
            why = all && all - used < 4 * 1024 * 1024 ? "Karte voll" : "Karte antwortet nicht";
            failed = true;
        }
        fill = 0;
    }
    void lost()
    {
        flush();
        if (c) c->stop();
        body.reset();
        c.reset();
        if (failed) return;
        if (total && got >= total) { done = true; return; }
        if (++tries > 6) { failed = true; if (!why.length()) why = "Verbindung bricht immer wieder ab"; return; }
        againMs = millis() + 1000 * tries;
    }
public:
    uint32_t got = 0, total = 0;
    bool done = false, failed = false;
    String why;

    Loader(const String &url, const String &id, File &f, uint32_t have) : url(url), id(id), f(f), got(have) { buf = (uint8_t *)malloc(BUF); }
    ~Loader() { if (c) c->stop(); free(buf); }
    bool connected() const { return (bool)body; }
    // Gives the connection up for a while, because something else needs the memory. Not a failure.
    void pause()
    {
        if (done || failed) return;
        flush();
        if (c) c->stop();
        body.reset();
        c.reset();
        againMs = millis() + 1500;
    }

    bool connect()
    {
        RawAnswer a;
        c.reset(webOpen(url, "", got, a));
        if (!c) { why = webError(a.code); lost(); return false; }
        if (a.code == 200 && got) got = 0;                    // this server cannot continue: from the start
        if (a.code == 416) { c->stop(); done = got > 0; failed = !done; return done; }
        if (a.code != 200 && a.code != 206) { why = webError(a.code); failed = true; return false; }
        total = a.length > 0 ? got + a.length : 0;
        body.reset(new BodyStream(*c, a));
        lastMs = millis();
        why = "";
        return true;
    }
    // Takes what has arrived; true if there was something.
    bool step()
    {
        if (done || failed || !buf) return false;
        if (!body) {
            if ((int32_t)(millis() - againMs) < 0) return false;
            return connect();
        }
        size_t n = body->read(buf + fill, BUF - fill);
        if (n) {
            fill += n;
            lastMs = millis();
            tries = 0;
            if (fill == BUF) flush();
            return true;
        }
        if (total && got + fill >= total) { flush(); if (!failed) done = true; c->stop(); return false; }
        if (body->over()) {
            if (!total && !body->broken()) { flush(); done = !failed; c->stop(); }   // length unknown: the end is the end
            else lost();
        } else if (millis() - lastMs > 20000) lost();
        return false;
    }
};

static void runEpisode(const Loaded &e, const String &url, bool listen);

// --- decoding -----------------------------------------------------------------------------

// Reads frames from the card and gives mono sound, at half the rate above 32 kHz: enough for speech
// and for the small speaker, and half the work and memory.
class Mp3 {
    mp3dec_t *dec = nullptr;
    uint8_t *in = nullptr;
    int16_t *pcm = nullptr;
    size_t have = 0;
    int tapL = 0, tapM = 0;                                   // last two samples of the filter
    static const size_t IN = 6144;
public:
    uint32_t pos = 0;                                         // next byte to read from the file
    uint32_t rate = 0;                                        // of the output
    uint32_t kbps = 0;                                        // average so far
    uint32_t frames = 0;

    bool begin()
    {
        dec = (mp3dec_t *)malloc(sizeof(mp3dec_t));
        in = (uint8_t *)malloc(IN);
        pcm = (int16_t *)malloc(MINIMP3_MAX_SAMPLES_PER_FRAME * sizeof(int16_t));
        minimp3_scratch = (mp3dec_scratch_t *)malloc(sizeof(mp3dec_scratch_t));
        if (!dec || !in || !pcm || !minimp3_scratch) { end(); return false; }
        mp3dec_init(dec);
        return true;
    }
    bool ready() const { return dec; }
    void end()
    {
        pos -= have;
        have = 0;
        free(dec); free(in); free(pcm); free(minimp3_scratch);
        dec = nullptr; in = nullptr; pcm = nullptr; minimp3_scratch = nullptr;
    }
    ~Mp3() { end(); }

    void seek(uint32_t to) { pos = to; have = 0; if (dec) mp3dec_init(dec); }
    uint32_t heard() const { return pos - have; }             // first byte that was not decoded yet

    // Up to `room` samples into `out`, from bytes before `limit`; needs room for 1152. 0 = nothing there.
    // `last`: the file ends at `limit`. Otherwise more will come, and nothing is thrown away.
    size_t read(File &f, uint32_t limit, bool last, int16_t *out, size_t room)
    {
        size_t made = 0;
        while (made + 1152 <= room) {
            if (have < 2048 && pos < limit) {
                size_t want = min((uint32_t)(IN - have), limit - pos);
                f.seek(pos);
                size_t n = f.read(in + have, want);
                if (!n) break;
                have += n;
                pos += n;
            }
            if (!have || (!last && have < 2048)) break;
            mp3dec_frame_info_t info;
            int samples = mp3dec_decode_frame(dec, in, have, pcm, &info);
            if (!info.frame_bytes) {                          // no frame in here: keep a few bytes, read on
                if (pos >= limit && last) { have = 0; break; }
                size_t keep = min(have, (size_t)1500);
                memmove(in, in + have - keep, keep);
                have = have == keep ? 0 : keep;
                continue;
            }
            have -= info.frame_bytes;
            memmove(in, in + info.frame_bytes, have);
            if (!samples) continue;
            frames++;
            kbps = frames == 1 ? info.bitrate_kbps : (kbps * 15 + info.bitrate_kbps + 8) / 16;
            bool half = info.hz > 32000;
            uint32_t to = half ? info.hz / 2 : info.hz;
            if (rate && to != rate && made) { rate = to; break; }
            rate = to;
            for (int i = 0; i < samples; i++) {
                int m = info.channels == 2 ? (pcm[2 * i] + pcm[2 * i + 1]) / 2 : pcm[i];
                if (!half) { out[made++] = m; continue; }
                if (i & 1) out[made++] = (tapL + 2 * tapM + m) / 4;
                tapL = tapM;
                tapM = m;
            }
        }
        return made;
    }
};

static uint32_t mp3Start(File &f)                             // behind the ID3 tag, which can hold a picture
{
    uint8_t h[10];
    f.seek(0);
    if (f.read(h, 10) != 10 || memcmp(h, "ID3", 3)) return 0;
    return 10 + ((uint32_t)(h[6] & 127) << 21 | (h[7] & 127) << 14 | (h[8] & 127) << 7 | (h[9] & 127)) + (h[5] & 16 ? 10 : 0);
}

// --- playing ------------------------------------------------------------------------------

static String clockText(uint32_t s)
{
    char b[16];
    if (s >= 3600) snprintf(b, sizeof b, "%lu:%02lu:%02lu", (unsigned long)(s / 3600), (unsigned long)(s / 60 % 60), (unsigned long)(s % 60));
    else snprintf(b, sizeof b, "%lu:%02lu", (unsigned long)(s / 60), (unsigned long)(s % 60));
    return b;
}

static uint32_t readPlace(const String &id) { return SD.exists(podFile(id, ".pos")) ? readText(podFile(id, ".pos"), 12).toInt() : 0; }
static void savePlace(const String &id, uint32_t at)
{
    File f = SD.open(podFile(id, ".pos"), FILE_WRITE);
    if (f) { f.print(String(at)); f.close(); }
}

// The picture in memory takes 64 KB, and an encrypted connection plus the decoder need that room. So it
// has fewer colours while an episode is open.
static void smallCanvas(bool small)
{
    canvas.deleteSprite();
    canvas.setColorDepth(small ? 8 : 16);
    if (canvas.createSprite(240, 135)) return;
    canvas.setColorDepth(8);                                  // memory in pieces: a picture with fewer colours is fine, too
    canvas.createSprite(240, 135);
}

// --- loading in the background ------------------------------------------------------------

// Episodes wait here until they are on the card. The loop takes a small piece at a time, on every page
// and in the dark. Another request or a recording gets the memory first: the connection is given up
// and continued afterwards. The list is kept on the card, so a restart does not lose it.
struct PodJob { Loaded e; String url; bool listen; };
static std::vector<PodJob> podJobs;                           // the first one is being loaded
static std::unique_ptr<Loader> podLoad;
static File podPart;
static uint32_t podFrom = 0, podSince = 0;                    // for the speed
static uint32_t podRestMs = 0;                                // no network in the dark: not before this time
static uint32_t podWaitMs = 0;                                // the card did not answer: a minute of rest since then
static int podFresh = 0;                                      // loaded since the list was filled
static String podWatch;                                       // id shown with its bar (V_LOADING)
static const char JOBS_FILE[] = "/podcasts/warten.txt";
struct PodTidy { String show; std::vector<String> newest; };
static std::vector<PodTidy> podTidy;                          // what may go once everything new is there

static void saveJobs()
{
    if (podJobs.empty()) { if (SD.exists(JOBS_FILE)) SD.remove(JOBS_FILE); return; }
    File f = SD.open(JOBS_FILE, FILE_WRITE);
    for (auto &j : podJobs) if (f) f.print(String(j.e.byItself ? "*" : "") + j.e.id + "|" + j.url + "|" + oneLine(j.e.show) + "|" + oneLine(j.e.title) + "\n");
    if (f) f.close();
}

static void loadJobs()                                        // at start
{
    if (!sdOk || !SD.exists(JOBS_FILE)) return;
    if (!podRead) readPodcasts();
    String s = readText(JOBS_FILE, 20000);
    while (s.length()) {
        int nl = s.indexOf('\n');
        String line = nl < 0 ? s : s.substring(0, nl);
        s = nl < 0 ? String("") : s.substring(nl + 1);
        const bool star = line[0] == '*';
        int a = line.indexOf('|'), b = a < 0 ? -1 : line.indexOf('|', a + 1), c = b < 0 ? -1 : line.indexOf('|', b + 1);
        if (c > 0) podJobs.push_back({{line.substring(star, a), line.substring(c + 1), line.substring(b + 1, c), star}, line.substring(a + 1, b), false});
    }
}

static bool podBusy() { return podJobs.size() > 0; }

static void podLetGo()                                        // stops the running job, it stays in the list
{
    if (podLoad) podLoad->pause();
    podLoad.reset();
    if (podPart) podPart.close();
}

// Another connection is about to be opened. Two at a time need more memory than there is.
static void roomForRequest() { if (podLoad && !podConnecting) podLoad->pause(); }

static void podQueue(const Loaded &e, const String &url, bool listen)
{
    if (SD.exists(podFile(e.id, ".mp3"))) return;
    for (size_t i = 0; i < podJobs.size(); i++) if (podJobs[i].e.id == e.id) {
        if (!listen || !i) { podJobs[i].listen |= listen; return; }
        podJobs.erase(podJobs.begin() + i);
        break;
    }
    if (podJobs.empty()) podFresh = 0;
    if (listen) { podLetGo(); podJobs.insert(podJobs.begin(), {e, url, true}); }     // somebody is waiting for this one
    else podJobs.push_back({e, url, false});
    podRestMs = 0;
    saveJobs();
}

static void podDrop(const String &id)                         // by hand: also what is there of it
{
    for (size_t i = 0; i < podJobs.size(); i++) if (podJobs[i].e.id == id) {
        if (!i) podLetGo();
        podJobs.erase(podJobs.begin() + i);
        break;
    }
    if (SD.exists(podFile(id, ".teil"))) SD.remove(podFile(id, ".teil"));
    saveJobs();
}

static int podPercent() { return podLoad && podLoad->total ? (int)(100ULL * podLoad->got / podLoad->total) : 0; }

static void deleteEpisode(const String &id);

// One small piece. Needs the network; called by the loop.
static void podStep()
{
    if (podJobs.empty() || !sdOk) return;
    if (podWaitMs) { if (millis() - podWaitMs < 60000) return; podWaitMs = 0; }
    const PodJob j = podJobs[0];
    if (j.e.byItself && wifiPhone) return;                    // not over the phone's data plan
    const String whole = podFile(j.e.id, ".mp3"), part = podFile(j.e.id, ".teil");
    if (!podLoad) {
        if (!SD.exists(part)) { File n = SD.open(part, FILE_WRITE); if (n) n.close(); }
        podPart = SD.open(part, "r+");
        if (!podPart) { podNote = "Karte nicht beschreibbar"; podJobs.clear(); return; }
        podLoad.reset(new Loader(j.url, j.e.id, podPart, podPart.size()));
        podSince = 0;
    }
    // Opening a connection takes seconds in which no key is read: not while somebody is typing.
    if (!podLoad->connected() && brightness && podView != V_LOADING && (input.length() || millis() - lastKeyMs < 3000)) return;
    podConnecting = true;
    const uint32_t t = millis(), slice = brightness ? 40 : 200;
    while (millis() - t < slice && podLoad->step()) { }
    podConnecting = false;
    if (!podSince && podLoad->total) { podSince = max((uint32_t)1, (uint32_t)millis()); podFrom = podLoad->got; }
    if (!podLoad->done && !podLoad->failed) return;

    const bool good = podLoad->done, card = podLoad->why.startsWith("Karte");
    if (!good) podNote = podLoad->why;
    podLoad.reset();
    podPart.close();
    if (card && podNote != "Karte voll") {                    // the list stays, the next try in a minute
        podWaitMs = max((uint32_t)1, (uint32_t)millis());
        return;
    }
    podJobs.erase(podJobs.begin());
    if (card) podJobs.clear();
    if (good) {
        SD.rename(part, whole);
        loaded.erase(std::remove_if(loaded.begin(), loaded.end(), [&](const Loaded &l) { return l.id == j.e.id; }), loaded.end());
        loaded.insert(loaded.begin(), j.e);
        saveLoaded();
        podFresh++;
    }
    saveJobs();
    const bool watched = page == P_PODCAST && podView == V_LOADING && podWatch == j.e.id && !locked;
    if (podJobs.empty()) {
        for (auto &t : podTidy) {                             // older ones that came by themselves and were not started
            std::vector<String> old;
            for (auto &l : loaded)
                if (l.byItself && l.show == t.show && std::find(t.newest.begin(), t.newest.end(), l.id) == t.newest.end() && !SD.exists(podFile(l.id, ".pos"))) old.push_back(l.id);
            for (auto &id : old) deleteEpisode(id);
        }
        podTidy.clear();
        if (good) podNote = podFresh == 1 ? String("Geladen") : String(podFresh) + " Folgen geladen";
    }
    if (!watched) return;
    podView = episodes.size() ? V_EPISODES : V_SHOWS;
    if (good && j.listen) runEpisode(j.e, j.url, true);
}

// The page of the episode that is being loaded: a thick bar, percent, megabytes, remaining time.
static void drawPodLoading()
{
    size_t at = 0;
    while (at < podJobs.size() && podJobs[at].e.id != podWatch) at++;
    if (at == podJobs.size()) return;
    const Loaded &e = podJobs[at].e;
    canvas.setFont(&fonts::efontJA_12);
    canvas.setTextColor(col(C_VIOLET));
    canvas.drawString(wrap(e.show, 228)[0], 6, 22);
    canvas.setTextColor(col(C_FG));
    auto lines = wrap(e.title, 228);
    for (size_t i = 0; i < lines.size() && i < 3; i++) canvas.drawString(lines[i], 6, 37 + 14 * i);
    const uint32_t got = at || !podLoad ? 0 : podLoad->got, total = at || !podLoad ? 0 : podLoad->total;
    const int percent = total ? (int)(100ULL * got / total) : 0;
    canvas.drawRoundRect(6, 80, 228, 13, 3, col(C_MUTED));
    if (percent > 0) canvas.fillRoundRect(8, 82, max(4, 224 * percent / 100), 9, 2, col(C_CYAN));
    char b[64];
    String state;
    if (podWaitMs) state = "Karte antwortet nicht, gleich noch mal";
    else if (podPlaying) state = "wartet, bis das Hören pausiert";
    else if (at) state = "wartet, vorher noch " + String((int)at);
    else if (WiFi.status() != WL_CONNECTED) state = "wartet auf WLAN";
    else if (e.byItself && wifiPhone) state = "wartet auf ein anderes WLAN";
    else if (!total) state = podLoad && podLoad->why.length() ? "neuer Versuch: " + podLoad->why : String("verbinde ...");
    else { snprintf(b, sizeof b, "%d %%   %lu von %lu MB", percent, (unsigned long)(got >> 20), (unsigned long)((total + (1 << 19)) >> 20)); state = b; }
    canvas.setTextColor(col(C_FG));
    canvas.drawString(wrap(state, 228)[0], 6, 98);
    const uint32_t ms = podSince ? millis() - podSince : 0;
    if (total > got && ms > 3000 && got > podFrom) {
        const uint32_t s = (uint32_t)((uint64_t)(total - got) * ms / (got - podFrom) / 1000);
        canvas.setTextColor(col(C_MUTED));
        canvas.drawRightString(s < 60 ? String("gleich fertig") : "noch " + String((int)(s / 60 + 1)) + " min", 234, 98);
    }
    canvas.drawFastHLine(0, 116, 240, col(C_LINE));
    canvas.setFont(&fonts::efontJA_10);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString(podJobs[at].listen ? "Esc: lädt im Hintergrund weiter   Del bricht ab" : "Esc zurück   Del bricht ab", 4, 120);
}

// --- playing ------------------------------------------------------------------------------

// Plays on every page and in the dark. A task of its own decodes and feeds the speaker, so a page that
// waits for the network does not interrupt the sound. Everything else, also switching the sound chip,
// happens in the main loop. For speech and alarms it makes room and then goes on by itself.
static struct Player {
    Loaded e;
    File f;
    Mp3 mp3;
    uint32_t size = 0, start = 0;
    bool active = false;                                      // an episode is open, playing or not
    bool resume = false;                                      // goes on when speech or alarm are over
    volatile bool want = false, idle = true, ended = false, quit = false, gone = true, jump = false;
    volatile uint32_t at = 0, to = 0, kbps = 0;
    uint32_t savedMs = 0, pausedMs = 0, timerMs = 0;
    int timer = 0;                                            // minutes chosen with t, 0 = off, -1 = at the end of the episode
} pl;

static bool playerActive() { return pl.active; }

static void playerTask(void *)
{
    int b = 0;
    uint32_t work = 0, since = millis();
    while (!pl.quit) {
        if (!pl.want) { pl.idle = true; delay(10); since = millis(); work = 0; continue; }
        if (pl.jump) { pl.mp3.seek(pl.to); pl.at = pl.to; pl.jump = false; }
        if (M5.Speaker.isPlaying(0) >= 2) { delay(4); continue; }
        const uint32_t t = micros();
        const size_t n = pl.mp3.read(pl.f, pl.size, true, play[b], 2304);
        work += micros() - t;
        if (!n) { pl.ended = true; pl.want = false; continue; }
        M5.Speaker.playRaw(play[b], n, pl.mp3.rate, false, 1, 0, false);
        b = (b + 1) % 3;
        if (!pl.jump) pl.at = pl.mp3.heard();
        pl.kbps = pl.mp3.kbps;
        if (millis() - since > 5000) {                        // share of the time spent decoding
            podSlow = work / 1000 < (millis() - since) * 45 / 100;
            work = 0;
            since = millis();
        }
    }
    pl.gone = true;
    vTaskDelete(nullptr);
}

static void playerHold()                                      // silence; the place is kept
{
    if (!podPlaying) return;
    pl.idle = false;
    pl.want = false;
    for (uint32_t t = millis(); !pl.idle && millis() - t < 2000;) delay(2);
    podPlaying = false;
    if (!pl.ended) readingStop();
    speakerOff();
    savePlace(pl.e.id, pl.at);
    pl.pausedMs = millis();
    screenLight();                                            // the clock of the processor
}

static bool playerGo()
{
    crashStep("Podcast Ton");
    if (!pl.mp3.ready()) {
        if (!pl.mp3.begin()) { podNote = "Zu wenig Speicher (frei " + String((int)(ESP.getFreeHeap() / 1024)) + " KB)"; return false; }
        pl.mp3.seek(pl.at);
    }
    if (!speakerOn()) { podNote = "Kein Lautsprecher"; return false; }
    podPlaying = true;
    podSlow = false;
    pl.savedMs = millis();
    if (pl.timer > 0) pl.timerMs += millis() - pl.pausedMs;
    screenLight();
    pl.want = true;
    return true;
}

static void playerStop()
{
    if (!pl.active) return;
    playerHold();
    pl.quit = true;
    for (uint32_t t = millis(); !pl.gone && millis() - t < 2000;) delay(2);
    pl.mp3.end();
    pl.f.close();
    pl.active = pl.resume = false;
    podSlow = false;
    smallCanvas(false);
}

static void playerYield()                                     // the sound chip and the memory are needed
{
    if (!podPlaying) return;
    playerHold();
    pl.mp3.end();
    pl.resume = true;
}

static void playerToggle()
{
    pl.resume = false;
    if (podPlaying) { playerHold(); pl.mp3.end(); }           // loading may use the memory meanwhile
    else if (!playerGo()) playerStop();
}

static void playerStart(const Loaded &e)
{
    playerStop();
    podLetGo();                                               // loading goes on afterwards
    pl.f = SD.open(podFile(e.id, ".mp3"), "r");
    if (!pl.f) { podNote = "Datei nicht lesbar"; return; }
    podNote = "";
    pl.e = e;
    pl.size = pl.f.size();
    pl.start = mp3Start(pl.f);
    const uint32_t place = readPlace(e.id);
    pl.at = place > pl.start && place < pl.size ? place : pl.start;
    pl.kbps = 0;
    pl.timer = 0;
    pl.want = pl.ended = pl.quit = pl.jump = pl.gone = false;
    pl.idle = true;
    pl.active = true;
    smallCanvas(true);                                        // 32 KB more for the decoder beside a connection
    if (xTaskCreatePinnedToCore(playerTask, "podcast", 8192, nullptr, 2, nullptr, 0) != pdPASS) {
        pl.gone = true;
        podNote = "Zu wenig Speicher";
        playerStop();
        return;
    }
    if (!playerGo()) { playerStop(); return; }
    podView = V_PLAYING;
}

static uint32_t playerSecond() { return max((uint32_t)1000, (uint32_t)pl.kbps * 125); }    // bytes

static int playerTimerLeft()                                  // minutes, rounded up
{
    const uint32_t gone = (podPlaying ? millis() : pl.pausedMs) - pl.timerMs, all = pl.timer * 60000UL;
    return gone >= all ? 0 : (all - gone + 59999) / 60000;
}

static void playerStep()                                      // in every round of the loop
{
    if (!pl.active) return;
    if (pl.resume && !talking) { pl.resume = false; if (!playerGo()) playerStop(); return; }
    if (pl.ended) {
        const String id = pl.e.id;
        const bool sleep = pl.timer < 0;
        playerStop();
        SD.remove(podFile(id, ".pos"));
        podNote = "Zu Ende gehört";
        if (sleep && brightness) layDown = true;              // dark, like after a long time without a key
        return;
    }
    if (podPlaying && pl.timer > 0) {
        const uint32_t gone = millis() - pl.timerMs, all = pl.timer * 60000UL;
        if (gone >= all) {
            playerStop();
            podNote = "Timer abgelaufen, Stelle gemerkt";
            if (brightness) layDown = true;
            return;
        }
        if (all - gone < 15000) M5.Speaker.setVolume(speakerVolume() * (all - gone) / 15000);      // fades out
    }
    if (podPlaying && millis() - pl.savedMs > 60000) { pl.savedMs = millis(); savePlace(pl.e.id, pl.at); }
    if (!podPlaying && millis() - pl.pausedMs > 10 * 60 * 1000) playerStop();                       // forgotten: gives the memory back
}

static bool playerKeys(const Keyboard_Class::KeysState &k)    // on its own page
{
    if (k.tab) return false;
    if (k.enter) playerToggle();
    else if (k.del) { playerStop(); podNote = "Beendet, Stelle gemerkt"; }
    for (char c : k.word) {
        if (c == '`' || c == '~') { podView = episodes.size() ? V_EPISODES : V_SHOWS; cursor = 0; }
        else if (c == ';') levelKey('=');
        else if (c == '.') levelKey('-');
        else if (c == '=' || c == '-') levelKey(c);
        else if (c == 't') {
            pl.timer = pl.timer < 0 ? 0 : pl.timer >= 60 ? -1 : pl.timer + 15;
            pl.timerMs = millis();
            if (podPlaying) M5.Speaker.setVolume(speakerVolume());
        } else if ((c == ',' || c == '/') && podPlaying) {
            const uint32_t s = playerSecond(), at = pl.jump ? pl.to : pl.at;
            const uint32_t to = c == '/' ? at + 30 * s : at > pl.start + 15 * s ? at - 15 * s : pl.start;
            pl.to = max(pl.start, min(to, pl.size > 16384 ? pl.size - 16384 : pl.start));
            pl.jump = true;
        }
    }
    return true;
}

static void drawPlaying()
{
    canvas.setFont(&fonts::efontJA_12);
    canvas.setTextColor(col(C_VIOLET));
    canvas.drawString(wrap(pl.e.show, 228)[0], 6, 22);
    canvas.setTextColor(col(C_FG));
    auto lines = wrap(pl.e.title, 228);
    for (size_t i = 0; i < lines.size() && i < 3; i++) canvas.drawString(lines[i], 6, 37 + 14 * i);
    const uint32_t s = playerSecond(), at = pl.at > pl.start ? pl.at - pl.start : 0, all = pl.size - pl.start;
    drawBar(6, 82, 228, all ? 100.0f * at / all : 0, C_CYAN);
    canvas.setTextColor(col(C_FG));
    canvas.drawString(clockText(at / s) + (pl.kbps ? " / " + clockText(all / s) : String("")), 6, 95);
    canvas.setTextColor(col(C_CYAN));
    canvas.drawRightString(!podPlaying ? String("Pause") : pl.timer < 0 ? String("aus am Ende") : pl.timer ? "aus in " + String(playerTimerLeft()) + " min" : String("spielt"), 234, 95);
    canvas.drawFastHLine(0, 116, 240, col(C_LINE));
    canvas.setFont(&fonts::efontJA_10);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString("Leer Pause  , / springen  t Timer  Del Ende", 4, 120);
}

// Plays what is on the card. Otherwise loads it, and shows that until it is there or somebody leaves.
static void runEpisode(const Loaded &e, const String &url, bool listen)
{
    if (!SD.exists(podFile(e.id, ".mp3"))) {
        if (!url.length()) { podNote = "Die Datei fehlt auf der Karte"; return; }
        podNote = "";
        podQueue(e, url, listen);
        podWatch = e.id;
        podView = V_LOADING;
        return;
    }
    if (!listen) { podNote = "Ist schon auf der Karte"; return; }
    if (pl.active && pl.e.id == e.id) { podView = V_PLAYING; if (!podPlaying) playerToggle(); return; }
    playerStart(e);
}

static void deleteEpisode(const String &id)
{
    if (pl.active && pl.e.id == id) playerStop();
    podDrop(id);
    for (const char *end : {".mp3", ".teil", ".pos"}) if (SD.exists(podFile(id, end))) SD.remove(podFile(id, end));
    loaded.erase(std::remove_if(loaded.begin(), loaded.end(), [&](const Loaded &l) { return l.id == id; }), loaded.end());
    saveLoaded();
}

// --- the newest episodes without being asked ----------------------------------------------

static uint32_t podTryMs = 0;                                 // last attempt, 0 = none since the start

// Dark for two minutes, on the charger every six hours, otherwise with a good battery once a day.
static bool podSyncDue()
{
    struct tm t;
    if (!podAuto || !sdOk || !nets.size() || talking || radioKept || millis() - lastKeyMs < 120000 || !clockTime(t)) return false;
    if (podTryMs && millis() - podTryMs < 30 * 60 * 1000) return false;
    const uint32_t last = prefs.getUInt("podsync", 0), now = time(nullptr);
    const uint32_t every = battery.charging() ? 6 * 3600 : battery.level() >= 60 ? 24 * 3600 : 0;
    if (!every || (last && now - last < every)) return false;
    if (!podRead) readPodcasts();
    return shows.size() > 0;
}

// Asks every subscription for its three newest episodes and queues what is missing. Older ones that came
// the same way go when that is done. `shown`: somebody asked for it.
static void podSync(bool shown)
{
    podTryMs = max((uint32_t)1, (uint32_t)millis());
    crashStep("Podcasts holen");
    podNote = "";
    if (shown) busy("verbinde ...");
    podLetGo();
    bool stop = !wifiUp();
    if (stop) podNote = "Kein WLAN";
    if (!shown && wifiPhone) stop = true;                     // not over the phone's data plan
    const std::vector<Show> all = shows;
    size_t queued = 0;
    for (size_t i = 0; i < all.size() && !stop; i++) {
        std::vector<Episode> list;
        String name;
        if (shown) busy(("sehe nach: " + all[i].name).c_str());
        if (readFeed(all[i], POD_KEEP, list, name)) {
            PodTidy tidy{all[i].name, {}};
            for (auto &k : list) {
                const Loaded e{podId(k.url), oneLine(k.title), all[i].name, true};
                tidy.newest.push_back(e.id);
                if (!SD.exists(podFile(e.id, ".mp3"))) { podQueue(e, k.url, false); queued++; }
            }
            podTidy.push_back(tidy);
        }
        if (!shown) { M5Cardputer.update(); stop = M5Cardputer.Keyboard.isPressed(); }      // the loop wakes the screen
    }
    if (!stop) prefs.putUInt("podsync", (uint32_t)time(nullptr));
    if (shown && !podNote.length()) podNote = queued ? String((int)queued) + (queued == 1 ? " Folge wird geladen" : " Folgen werden geladen") : String("Alles da");
}

// --- page ---------------------------------------------------------------------------------

static bool isLoaded(const String &id) { for (auto &l : loaded) if (l.id == id) return true; return false; }

static void drawPodcast()
{
    if (podView == V_LOADING && !podBusy()) podView = episodes.size() ? V_EPISODES : V_SHOWS;
    if (podView == V_LOADING) { drawPodLoading(); return; }
    if (podView == V_PLAYING && !pl.active) podView = episodes.size() ? V_EPISODES : V_SHOWS;
    if (podView == V_PLAYING) { drawPlaying(); return; }
    std::vector<Row> rows;
    const char *hint = "Podcast suchen";
    if (podView == V_SHOWS) {
        if (pl.active) rows.push_back({String(podPlaying ? "Läuft: " : "Pause: ") + pl.e.title, clockText((pl.at > pl.start ? pl.at - pl.start : 0) / playerSecond()), C_CYAN});
        if (loaded.size()) rows.push_back({"Auf der Karte", String((int)loaded.size()), C_CYAN});
        for (auto &s : shows) {
            int here = 0;
            for (auto &l : loaded) if (l.show == s.name) here++;
            rows.push_back({s.name, here ? String(here) + " da" : String(""), C_FG});
        }
        if (podBusy()) rows.push_back({"Lädt: " + podJobs[0].e.title, podLoad && podLoad->total ? String(podPercent()) + " %" : String("wartet"), C_WARN});
        else if (shows.size()) rows.push_back({"Neueste Folgen jetzt laden", "", C_VIOLET});
        if (rows.empty()) drawHelp({sdOk ? "Noch kein Podcast." : "SD-Karte fehlt.", "Namen tippen, Enter sucht."});
    } else if (podView == V_FOUND) {
        for (auto &s : found) rows.push_back({s.name, "", C_FG});
        hint = "Enter abonniert   Esc zurück";
    } else if (podView == V_EPISODES) {
        for (auto &e : episodes) {
            String id = podId(e.url);
            bool waits = false;
            for (auto &j : podJobs) waits |= j.e.id == id;
            const bool now = waits && podJobs[0].e.id == id && podLoad && podLoad->total;
            rows.push_back({e.title, isLoaded(id) ? String("da") : now ? String(podPercent()) + " %" : waits ? String("wartet") : e.date, isLoaded(id) ? C_CYAN : waits ? C_WARN : C_FG});
        }
        hint = "Enter hören  l laden  Esc zurück";
    } else {
        for (auto &l : loaded) rows.push_back({l.title, "", C_FG});
        hint = "Enter hören  Del löscht  Esc zurück";
    }
    if (rows.size()) drawRows(rows, 22, podNote.length() ? 5 : 6);
    if (podNote.length()) drawNote(podNote);
    drawInput(hint);
}

static bool keyPodcast(char c, bool enter, bool del)
{
    const bool back = c == '`' || c == '~';
    const int run = pl.active ? 1 : 0, first = run + (loaded.size() ? 1 : 0);     // rows "Läuft" and "Auf der Karte"
    if (!sdOk) return enter || del || back;
    if (podView == V_SHOWS) {
        if (enter && run && cursor == 0) podView = V_PLAYING;
        else if (enter && first > run && cursor == run) { podView = V_LOADED; cursor = 0; podNote = ""; }
        else if (enter && cursor - first == (int)shows.size() && podBusy()) { podWatch = podJobs[0].e.id; podView = V_LOADING; }
        else if (enter && shows.size() && cursor - first == (int)shows.size()) podSync(true);
        else if (enter && cursor - first < (int)shows.size()) openPodcast(shows[cursor - first]);
        else if (del && cursor >= first && cursor - first < (int)shows.size()) {
            if (podDelMs && millis() - podDelMs < 4000) { shows.erase(shows.begin() + (cursor - first)); saveShows(); podDelMs = 0; podNote = "Abo entfernt"; }
            else { podDelMs = max((uint32_t)1, (uint32_t)millis()); podNote = "Noch mal Del entfernt das Abo"; }
        }
        return enter || del || back;
    }
    if (podView == V_LOADING) {
        if (del) { podDrop(podWatch); podNote = "Abgebrochen"; }
        if (del || back) podView = episodes.size() ? V_EPISODES : V_SHOWS;
        return true;
    }
    if (back) { podView = V_SHOWS; cursor = 0; podNote = ""; return true; }
    if (podView == V_FOUND) {
        if (enter && cursor < (int)found.size()) { Show s = found[cursor]; subscribe(s); openPodcast(s); }
        return enter || del;
    }
    if (podView == V_EPISODES) {
        if (cursor >= (int)episodes.size()) return true;
        const Episode e = episodes[cursor];
        const Loaded l{podId(e.url), oneLine(e.title), openShow.name};
        if (enter || c == 'l') runEpisode(l, e.url, enter);
        else if (del) { deleteEpisode(l.id); podNote = "Von der Karte gelöscht"; }
        return true;
    }
    if (cursor >= (int)loaded.size()) { podView = V_SHOWS; return true; }
    const Loaded l = loaded[cursor];
    if (enter) runEpisode(l, "", true);
    else if (del) {
        if (podDelMs && millis() - podDelMs < 4000) { deleteEpisode(l.id); podDelMs = 0; podNote = "Gelöscht"; if (loaded.empty()) podView = V_SHOWS; }
        else { podDelMs = max((uint32_t)1, (uint32_t)millis()); podNote = "Noch mal Del löscht die Folge"; }
    }
    return true;
}
