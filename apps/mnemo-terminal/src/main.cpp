// =============================================================================
// Mnemo-Terminal -- a pocket terminal for the Mnemosyneum home server on the
// M5Stack Cardputer / Cardputer ADV (ESP32-S3, keyboard, 240x135 display).
// -----------------------------------------------------------------------------
// Pages (Tab = next page):
//   STATUS     time, battery, server health from /api/stats (no key)
//   FRAGEN     type a question, Enter -> Mnemo answers (/v1/terminal/frage)
//   EINKAUFEN  shopping list (read); type an item + Enter = PROPOSAL only,
//              the owner confirms it in the iPhone app
//   SETUP      Wi-Fi name / password typed on the keyboard, version, key state
// Fn + ; / .  scroll up / down.   Any key wakes a dimmed screen.
//
// Secrets: Wi-Fi password and the terminal key live only in this device's
// NVS (Preferences "mnemo"). The key is written over USB serial
// ("terminal-schluessel <key>", "terminal-schluessel -" removes it) and is
// never printed, never part of the firmware or the repository.
//
// Server: HTTPS checked against the server's own root CA (site.h).
// Look: Mnemosyneum -- black ground, white text, violet and cyan accents.
// =============================================================================
#include <M5Cardputer.h>
#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <WiFiClientSecure.h>
#include <FS.h>
#include <SD.h>
#include <SPI.h>
#include <time.h>
#include <algorithm>
#include <vector>

#include "logo.h"
#if __has_include("site.h")
#include "site.h"                      // addresses built in, optional
#else
static const char *STATS_URL = "", *API_HOME = "", *API_AWAY = "", MNEMO_ROOT_CA[] = "";
#endif
#include "relay_ca.h"
#include "gcm_stream.h"
#include "ima_adpcm.h"
#include "flat_json.h"
#include "mbedtls/gcm.h"
#include "mbedtls/aes.h"
#include "mbedtls/base64.h"
#include "mbedtls/pkcs5.h"
#include "esp_system.h"

// --- configuration -----------------------------------------------------------

static bool awayMode = false;   // set after the home server did not answer
// The server: from site.h, or set with "terminal-server" and "terminal-zertifikat".
static String apiHome, apiAway, statsUrl, rootCa;
static String apiBase() { return awayMode ? apiAway : apiHome; }

// Separate services instead of a Mnemosyneum server: an AI and, if wanted, speech recognition and a
// voice, each with its own address, key and model. They speak the OpenAI interface, which most
// services and home servers offer. As soon as an AI is set, questions go there.
struct Service { String url, key, model; };
static Service ai, hearing, speech;
static String speechVoice, aiPrompt, askLanguage;
static bool ownServices() { return ai.url.length(); }
static bool serverSet();                     // a Mnemosyneum server is used, too

static String deviceName;                    // "" = Mnemosyneum
static String showName() { return deviceName.length() ? deviceName : String("Mnemosyneum"); }
static String callName() { return deviceName.length() ? deviceName : String("Mnemo"); }
static const char *TZ_INFO = "CET-1CEST,M3.5.0,M10.5.0/3";

static const uint32_t STATS_EVERY_MS = 15000;    // only while the STATUS page is open
static const uint32_t LIST_EVERY_MS = 120000;
static const uint32_t PAGE_SETTLE_MS = 1200;     // no request while paging through with Tab
static const uint32_t DIM_AFTER_MS = 45000;
static const uint32_t OFF_AFTER_MS = 180000;
// An iPhone hides its hotspot soon after the last device has left, and the owner would have to
// open it by hand again. So the radio stays on for a while in the dark there.
static const uint32_t PHONE_KEEP_MS = OFF_AFTER_MS + 30 * 60 * 1000;
static const uint32_t PHONE_ALIVE_MS = 20000;

// Mnemosyneum palette (same as the dashboard / Mnemote / Mnemo-Band)
#ifndef LOGO_BEHIND_TEXT
#define LOGO_BEHIND_TEXT 48            // per cent; text over it has to stay easy to read
#endif
static const uint32_t C_BG = 0x000000, C_FG = 0xFFFFFF, C_MUTED = 0xC9D3F2, C_LINE = 0x3A3A50,
                      C_VIOLET = 0xAC82FF, C_CYAN = 0x3CDCFF, C_WARN = 0xFFB938, C_CRIT = 0xFF5F7A;

// --- state -------------------------------------------------------------------

enum Page { P_STATUS, P_FRAGEN, P_LISTE, P_SETUP, P_TASTEN, P_COUNT };
static const char *PAGE_NAMES[P_COUNT] = {"STATUS", "FRAGEN", "EINKAUF", "SETUP", "TASTEN"};

// No parent at construction: M5Cardputer.Display is not set up yet during static
// initialisation (that crashed 1.0.0); the display is passed when pushing.
static M5Canvas canvas;
static Preferences prefs;
static String key;
// Saved Wi-Fi networks (home, phone hotspot, ...). Up to MAX_WIFI; prefNet is tried first,
// the others follow in order. Edited on the SETUP page.
static const int MAX_WIFI = 8;
struct WifiNet { String ssid, pass; };
static std::vector<WifiNet> nets;
static int prefNet = 0;

static int page = P_STATUS;
static String input;                 // text being typed on the current page
static int scroll = 0;               // first visible line of long content
static int setupCursor = 0;          // selected network in the SETUP list
static int setupTop = 0;             // first visible row of the list
static int setupMode = 0;            // 0 = list, 1 = network name, 2 = its password,
                                     // 3 = current device password, 4 = new device password,
                                     // 5 = delete the kept answers?
static int editIndex = -1;           // network being edited, -1 = a new one
static String editName;              // name typed in stage 1
static uint32_t lastKeyMs = 0;
static int brightness = 2;           // 2 = full, 1 = dimmed, 0 = off
// Chosen with Fn + - and = (volume) and Fn + , and / (screen), kept in NVS. The alarm of a timer
// is always at full volume.
static const int LEVEL_MAX = 10;
static int volumeLevel = LEVEL_MAX, screenLevel = 7;   // 0 = silent; the screen starts at 1
static uint32_t levelUntil = 0;      // the bar with the new level is shown until then
static bool levelIsVolume = false;
static uint32_t pageSinceMs = 0;     // when the current page was opened
static String setupNote;             // result of the last action on the SETUP page

struct Stats {
    bool valid = false;
    uint32_t fetchedMs = 0;
    float cpu = -1, mem = -1, temp = -1;
    int containers = 0, healthy = 0;
    String night, error;
    std::vector<std::pair<String, String>> more;     // label and value, shown with Fn + .
} stats;

static std::vector<String> listItems;
static uint32_t listFetchedMs = 0;
static String listNote;              // last message on the list page
static String answer;                // last answer from Mnemo
static String lastQuestion;
static String speakerNote;           // shown under the answer: what the speaker did

// --- helpers -----------------------------------------------------------------

// 16-bit colour for the canvas. color888() here was cut to 16 bits and gave wrong colours.
static uint16_t col(uint32_t rgb) { return canvas.color565(rgb >> 16, (rgb >> 8) & 0xFF, rgb & 0xFF); }

// --- device password -----------------------------------------------------------
// Optional. Set on the SETUP page (key s), over USB or with the setup file. The device then
// locks at start, after the screen went dark and with Fn + L. Only a salted hash is stored.
// This keeps casual hands out. It does not protect the keys against someone who reads the
// flash chip: if the device is lost, revoke its keys on the server.
static const size_t LOCK_MIN_LEN = 4;
static bool lockOn = false;                  // a password is set
static bool locked = false;
static String lockNote;
static uint32_t lockWaitUntil = 0;           // no input before this time

static bool lockHash(const String &pw, const uint8_t salt[16], uint8_t out[32])
{
    return mbedtls_pkcs5_pbkdf2_hmac_ext(MBEDTLS_MD_SHA256, (const uint8_t *)pw.c_str(), pw.length(),
                                         salt, 16, 2000, 32, out) == 0;
}

static bool lockSet(const String &pw)        // empty = no password
{
    if (!pw.length()) { prefs.remove("pw"); prefs.remove("pwfail"); lockOn = false; return true; }
    uint8_t d[48];                           // salt + hash
    esp_fill_random(d, 16);
    if (pw.length() < LOCK_MIN_LEN || !lockHash(pw, d, d + 16)) return false;
    lockOn = prefs.putBytes("pw", d, sizeof d) == sizeof d;
    return lockOn;
}

static int lockWaitS()                       // seconds until the next try is allowed
{
    int32_t left = (int32_t)(lockWaitUntil - millis());
    return left > 0 ? (left + 999) / 1000 : 0;
}

static void lockPenalty(int fails)           // from the third wrong try on: 10, 20, 40 ... 300 s
{
    if (fails >= 3) lockWaitUntil = millis() + 1000UL * min(300, 10 << min(fails - 3, 5));
}

static bool lockCheck(const String &pw)
{
    uint8_t d[48], h[32], diff = 0;
    if (prefs.getBytes("pw", d, sizeof d) != sizeof d || !lockHash(pw, d, h)) return false;
    for (int i = 0; i < 32; i++) diff |= h[i] ^ d[16 + i];
    int fails = prefs.getInt("pwfail", 0);
    if (!diff) { if (fails) prefs.remove("pwfail"); return true; }
    prefs.putInt("pwfail", fails + 1);       // kept across a restart
    lockPenalty(fails + 1);
    return false;
}

static void lockNow()
{
    if (!lockOn) return;
    locked = true;
    lockNote = "";
    input = "";
    setupMode = 0;
}

// Word wrap for UTF-8 text by pixel width of the current font.
static std::vector<String> wrap(const String &text, int width)
{
    std::vector<String> lines;
    int start = 0;
    while (start <= (int)text.length()) {
        int nl = text.indexOf('\n', start);
        String para = text.substring(start, nl < 0 ? text.length() : nl);
        String line;
        int i = 0;
        while (i < (int)para.length()) {
            int sp = para.indexOf(' ', i);
            String word = para.substring(i, sp < 0 ? para.length() : sp + 1);
            if (canvas.textWidth(line + word) > width && line.length()) {
                lines.push_back(line);
                line = "";
            }
            line += word;
            i = sp < 0 ? para.length() : sp + 1;
        }
        lines.push_back(line);
        if (nl < 0) break;
        start = nl + 1;
    }
    return lines;
}

// --- Wi-Fi -----------------------------------------------------------------------
// Connects without waiting, one attempt at a time. The loop calls wifiStep(), so the
// connection is usually up before it is needed, also while the password is being typed.
static const uint32_t WIFI_TRY_MS = 8000;
static const uint32_t WIFI_GOOD_MS = 30 * 60 * 1000;
static uint32_t wifiStarted = 0;     // start of the running attempt, 0 = none
static int wifiTried = 0;            // attempts since the last connection
static int wifiGood = -1;            // network that worked last ...
static uint32_t wifiGoodMs = 0;      // ... and when
static bool wifiPhone = false;       // that network was an iPhone hotspot
static bool radioKept = false;       // dark, but still connected to the hotspot

// Away from home the name of the home server gets no answer from the DNS, a direct attempt
// then hangs for up to 17 s. So as soon as Wi-Fi is connected, a small task on the other core
// tries to reach the server. Until it succeeds, requests take the relay (if one is set up).
static const uint32_t PROBE_WAIT_MS = 2500;  // at home the answer takes a few milliseconds
static const uint32_t PROBE_AGAIN_MS = 5 * 60 * 1000;
static uint32_t probeMs = 0;                 // when the last probe was started
static volatile uint32_t probeNo = 0;        // number of the last probe
static volatile uint32_t probeDoneNo = 0;    // number of the last finished probe
static volatile uint32_t directNo = 0;       // number of the last successful probe
static volatile int probesRunning = 0;

static void probeTask(void *arg)
{
    uint32_t no = (uint32_t)(uintptr_t)arg;
    {
        String rest = apiHome.substring(8);              // without "https://"
        rest = rest.substring(0, rest.indexOf('/'));
        int colon = rest.indexOf(':');
        WiFiClient c;
        if (rest.length() && c.connect(rest.substring(0, colon).c_str(), colon < 0 ? 443 : rest.substring(colon + 1).toInt(), 2000)) directNo = no;
        c.stop();
    }
    probeDoneNo = no;
    probesRunning = probesRunning - 1;
    vTaskDelete(nullptr);
}

static void startProbe()
{
    probeMs = millis();
    probeNo = probeNo + 1;
    if (probesRunning >= 2) { probeDoneNo = probeNo; return; }   // old ones still hang in the DNS
    probesRunning = probesRunning + 1;
    if (xTaskCreatePinnedToCore(probeTask, "probe", 6144, (void *)(uintptr_t)probeNo, 1, nullptr, 0) != pdPASS) {
        probesRunning = probesRunning - 1;
        probeDoneNo = probeNo;
    }
}

static void wifiReset()              // radio switched off or list changed: start over
{
    WiFi.disconnect(true);
    wifiStarted = 0;
    wifiTried = 0;
}

static bool wifiStep()               // true when connected
{
    int n = nets.size();
    if (WiFi.status() == WL_CONNECTED) {
        if (wifiStarted) {           // just connected
            wifiStarted = 0;
            wifiTried = 0;
            wifiGood = -1;
            for (int i = 0; i < n; i++) if (nets[i].ssid == WiFi.SSID()) wifiGood = i;
            IPAddress ip = WiFi.localIP();       // iPhones always use 172.20.10.x
            wifiPhone = ip[0] == 172 && ip[1] == 20 && ip[2] == 10;
            configTzTime(TZ_INFO, "pool.ntp.org");
            startProbe();
        }
        wifiGoodMs = millis();
        return true;
    }
    if (!n || (wifiStarted && millis() - wifiStarted < WIFI_TRY_MS)) return false;
    // First the network that worked in the last half hour, otherwise the preferred one.
    bool recent = wifiGood >= 0 && wifiGood < n && millis() - wifiGoodMs < WIFI_GOOD_MS;
    const WifiNet &w = nets[((recent ? wifiGood : prefNet) + wifiTried) % n];
    wifiTried++;
    wifiStarted = max((uint32_t)1, (uint32_t)millis());
    WiFi.mode(WIFI_STA);
    WiFi.disconnect(false);
    if (w.ssid.length()) WiFi.begin(w.ssid.c_str(), w.pass.c_str());
    return false;
}

// A tiny packet to the phone now and then, so the hotspot does not look unused. No content.
static void phoneAlive()
{
    static uint32_t sentMs = 0;
    if (!wifiPhone || WiFi.status() != WL_CONNECTED || millis() - sentMs < PHONE_ALIVE_MS) return;
    sentMs = millis();
    WiFiUDP udp;
    if (udp.beginPacket(WiFi.gatewayIP(), 9)) {  // port 9 = discard
        udp.write((uint8_t)0);
        udp.endPacket();
    }
    udp.stop();
}

static bool wifiUp()                 // waits until connected or every network had its turn
{
    static uint32_t failedMs = 0;
    if (failedMs && millis() - failedMs < 3000) return wifiStep();   // just tried in vain
    int n = nets.size(), from = max(0, wifiTried - n);   // attempts in the background count, too
    while (!wifiStep()) {
        if (!n || wifiTried - from > n) { failedMs = millis(); return false; }
        delay(50);
    }
    failedMs = 0;
    return true;
}

// Own codes next to the negative ones of HTTPClient.
static const int CODE_NO_WIFI = -100;
static const int CODE_RELAY_FIRST = -102;    // direct route not tried
static const int CODE_INCOMPLETE = -103;     // the download stopped half way
static const int CODE_NO_SERVER = -104;      // no address set

// True if the server cannot have received the request. Only then another route may be tried:
// a slow server would otherwise get the same question again and become even slower.
static bool notDelivered(int code)
{
    return code < 0 && code != CODE_NO_SERVER && code != HTTPC_ERROR_READ_TIMEOUT && code != HTTPC_ERROR_CONNECTION_LOST;
}

static bool relayConfigured();

// One HTTPS request; returns the HTTP status (negative = connection error).
static int requestOnce(const String &url, const char *method, const String &body, String &out, uint32_t timeoutMs, bool withKey);

static int request(const String &url, const char *method, const String &body, String &out, uint32_t timeoutMs, bool withKey)
{
    // Every request starts at home. A single failure used to leave the device on the
    // remote address for good; now only the attempt in this call falls back.
    if (!url.length()) return CODE_NO_SERVER;
    if (url.startsWith(apiHome)) awayMode = false;
    int code = requestOnce(url, method, body, out, timeoutMs, withKey);
    // No connection at all (not a Wi-Fi problem): try the router's remote port once, unless
    // there is a relay, which works everywhere.
    if (code == CODE_NO_WIFI || !notDelivered(code) || relayConfigured() || !apiAway.length()) return code;
    String suffix;
    if (url.startsWith(apiHome)) suffix = url.substring(apiHome.length());
    else if (url.startsWith(apiAway)) suffix = url.substring(apiAway.length());
    else return code;
    awayMode = !awayMode;
    String other = apiBase() + suffix;
    return requestOnce(other, method, body, out, timeoutMs, withKey);
}

static int requestOnce(const String &url, const char *method, const String &body, String &out, uint32_t timeoutMs, bool withKey)
{
    if (!wifiUp()) return -100;
    WiFiClientSecure client;
    client.setCACert(rootCa.c_str());
    HTTPClient http;
    http.setTimeout(min(timeoutMs, (uint32_t)65000));   // 16 bits: 70000 became 4464 ms
    http.setConnectTimeout(6000);
    if (!http.begin(client, url)) return -101;
    if (withKey) http.addHeader("X-Mnemo-Api-Key", key);
    int code;
    if (!strcmp(method, "POST")) {
        http.addHeader("Content-Type", "application/json");
        code = http.POST(body);
    } else {
        code = http.GET();
    }
    if (code > 0) out = http.getString();
    http.end();
    return code;
}

static String serviceReason;                 // what a service said about its last error

static String httpError(int code)
{
    if (code == CODE_NO_WIFI) return "Kein WLAN (Seite SETUP)";
    if (code == CODE_NO_SERVER) return "Kein Server eingestellt";
    if (code < 0 && !notDelivered(code)) return "Server ist gerade ausgelastet";
    if (code == 401) return "Schlüssel ungültig oder gesperrt";
    if (code == 403) return "Schlüssel darf das nicht";
    if (code == 429) return "Zu viele Anfragen, kurz warten";
    if (code == 502 || code == 503) return "Server startet gerade neu, bitte gleich noch einmal";
    // Show the error code and the route (H = home, F = away), so the cause is visible on the device.
    if (code < 0) return String("Server nicht erreichbar (") + String(code) + (awayMode ? " F)" : " H)");
    return "Fehler HTTP " + String(code);
}

// --- relay (Weg A) -------------------------------------------------------------
// Fallback when the server cannot be reached directly (for example on the phone
// hotspot without a port forward): every request goes through the web space.
// The web space only ever sees ciphertext: AES-256-GCM, blob = base64(nonce ||
// ciphertext || tag). Each request is a job: POST <base>/<name> returns an id, the
// answer is polled from <base>/antwort/<id>. URL, bearer token and key are set
// over USB only (terminal-relay, terminal-relay-token, terminal-relay-key).

static String relayUrl, relayToken;
static std::vector<uint8_t> relayKey;   // 32 bytes, decoded from the base64 in NVS

static String b64enc(const uint8_t *src, size_t n)
{
    size_t cap = (n + 2) / 3 * 4 + 4;
    std::vector<uint8_t> out(cap);
    size_t olen = 0;
    mbedtls_base64_encode(out.data(), cap, &olen, src, n);
    return String((const char *)out.data(), olen);
}

static bool b64dec(const char *in, size_t len, std::vector<uint8_t> &out)
{
    out.assign(len * 3 / 4 + 4, 0);
    size_t olen = 0;
    if (mbedtls_base64_decode(out.data(), out.size(), &olen, (const uint8_t *)in, len)) return false;
    out.resize(olen);
    return true;
}

static bool b64dec(const String &in, std::vector<uint8_t> &out) { return b64dec(in.c_str(), in.length(), out); }

static bool serverSet() { return key.length() || !ownServices(); }
static bool relayConfigured() { return relayUrl.length() && relayToken.length() && relayKey.size() == 32; }

static bool relayNeeded(int code)            // after the direct route ended with `code`
{
    if (!relayConfigured() || code == CODE_NO_WIFI || !notDelivered(code)) return false;
    directNo = 0;                            // no more direct attempts until a probe succeeds
    return true;
}

static bool relayPreferred()
{
    if (!relayConfigured() || !wifiUp()) return false;
    while (probeDoneNo != probeNo && millis() - probeMs < PROBE_WAIT_MS) delay(10);
    return directNo != probeNo;
}

static bool relayEncrypt(const String &plain, String &blob)
{
    uint8_t iv[12];
    esp_fill_random(iv, sizeof(iv));
    size_t n = plain.length();
    std::vector<uint8_t> buf(12 + n + 16);
    memcpy(buf.data(), iv, 12);
    mbedtls_gcm_context ctx;
    mbedtls_gcm_init(&ctx);
    int r = mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, relayKey.data(), 256);
    if (!r) r = mbedtls_gcm_crypt_and_tag(&ctx, MBEDTLS_GCM_ENCRYPT, n, iv, 12, NULL, 0,
                                          (const uint8_t *)plain.c_str(), buf.data() + 12,
                                          16, buf.data() + 12 + n);
    mbedtls_gcm_free(&ctx);
    if (r) return false;
    blob = b64enc(buf.data(), buf.size());
    return true;
}

// Block cipher for the streaming GCM core: mbedtls AES-ECB with the relay key.
static void relayAesBlock(void *ctx, const uint8_t in[16], uint8_t out[16])
{
    mbedtls_aes_crypt_ecb((mbedtls_aes_context *)ctx, MBEDTLS_AES_ENCRYPT, in, out);
}

// Takes the decrypted answer piece by piece. It may be used only after end(): before that the
// tag is not checked. begin() starts over, for example after a broken download.
struct PlainSink {
    virtual ~PlainSink() {}
    virtual void begin() = 0;
    virtual void plain(const uint8_t *p, size_t n) = 0;
    virtual void end() {}
};

// Decrypts nonce || ciphertext || tag while it arrives. The last 16 bytes are always held
// back, because only the end shows where the tag starts.
class Unseal {
    mbedtls_aes_context aes;
    gcm_stream_t g;
    uint8_t buf[512 + 16];
    size_t n = 0;
    bool started = false;

    void drain(PlainSink &sink)
    {
        size_t k = n - 16;
        gcm_stream_update(&g, buf, k, buf);
        sink.plain(buf, k);
        memmove(buf, buf + k, 16);
        n = 16;
    }

public:
    void reset()
    {
        mbedtls_aes_init(&aes);
        mbedtls_aes_setkey_enc(&aes, relayKey.data(), 256);
        n = 0;
        started = false;
    }
    void feed(uint8_t b, PlainSink &sink)
    {
        buf[n++] = b;
        if (!started) {
            if (n == 12) { gcm_stream_init(&g, &aes, relayAesBlock, buf); started = true; n = 0; }
        } else if (n == sizeof buf) drain(sink);
    }
    bool finish(PlainSink &sink)             // true if the tag is right
    {
        if (!started || n < 16) return false;
        drain(sink);
        uint8_t want[16], diff = 0;
        gcm_stream_finish(&g, want);
        for (int i = 0; i < 16; i++) diff |= want[i] ^ buf[i];
        mbedtls_aes_free(&aes);
        return diff == 0;
    }
};

static void busy(const char *what);
static void voiceTime(const char *step);
static bool relayQuiet = true;               // background requests leave the bottom line alone

// The relay's answer, {"status":"offen"} or {"status":"fertig","c":"<blob>"}, read and
// decrypted while it is downloaded.
class RelayAnswer : public Print, public FlatJson {
    PlainSink *sink = nullptr;
    B64Stream b64;
    Unseal unseal;
    int field = 0;

    void beginValue(const char *key) override
    {
        field = !strcmp(key, "status") ? 1 : !strcmp(key, "c") ? 2 : 0;
        if (field != 2) return;
        if (!relayQuiet) { voiceTime("Warten"); busy("lade Antwort ..."); }
        unseal.reset();
        sink->begin();
        sealed = true;
    }
    void valueByte(uint8_t c) override
    {
        if (field == 1 && status.length() < 16) status += (char)c;
        if (field != 2) return;
        uint8_t out[3];
        int n = b64.feed(c, out);
        for (int i = 0; i < n; i++) unseal.feed(out[i], *sink);
    }

public:
    String status;
    bool sealed = false;                     // a blob was started

    void begin(PlainSink &s) { sink = &s; status = ""; field = 0; sealed = false; b64.reset(); FlatJson::reset(); }
    size_t write(uint8_t c) override { feed(c); return 1; }
    size_t write(const uint8_t *b, size_t n) override { for (size_t i = 0; i < n; i++) feed(b[i]); return n; }
    bool verified() { return sealed && finished() && b64.complete() && unseal.finish(*sink); }
};

// --- HTTP over a raw connection ----------------------------------------------------
struct RawAnswer { int code = 0; long length = -1; bool chunked = false, close = false, keep = false; String frage, antwort; };   // keep: not private, see STORED

static bool readLine(WiFiClient &c, String &line, uint32_t maxMs = 12000)
{
    line = "";
    uint32_t t = millis();
    while (true) {
        if (c.available() > 0) {
            int b = c.read();
            if (b == '\n') return true;
            if (b >= 0 && b != '\r') line += (char)b;
            continue;
        }
        if (!c.connected() || millis() - t > maxMs) return false;
        delay(2);
    }
}

static bool readHead(WiFiClient &c, RawAnswer &a)   // status and the headers of interest
{
    String line;
    if (!readLine(c, line) || !line.startsWith("HTTP/") || line.length() < 12) return false;
    a.code = line.substring(9, 12).toInt();
    while (readLine(c, line)) {
        if (!line.length()) return a.code > 0;
        int colon = line.indexOf(':');
        if (colon < 0) continue;
        String name = line.substring(0, colon), v = line.substring(colon + 1);
        name.toLowerCase();
        v.trim();
        if (name == "content-length") a.length = v.toInt();
        else if (name == "transfer-encoding") a.chunked = v.indexOf("chunked") >= 0;
        else if (name == "connection") { v.toLowerCase(); a.close = v == "close"; }
        else if (name == "x-frage") a.frage = v;
        else if (name == "x-antwort") a.antwort = v;
        else if (name == "x-privat") a.keep = v == "0";
    }
    return false;
}

// Reads what is there, up to `want` bytes; 0 if the connection ended or nothing came for 12 s.
// The library's readBytes() stops on a TLS connection as soon as no data is waiting for a
// moment, so it cannot be used here.
static size_t readSome(WiFiClient &c, uint8_t *buf, size_t want)
{
    uint32_t t = millis();
    while (true) {
        int n = c.available() > 0 ? c.read(buf, want) : 0;
        if (n > 0) return n;
        if (!c.connected() || millis() - t > 12000) return 0;
        delay(2);
    }
}

// Copies the body to `out`; false if it is not complete. Leaves the connection ready for the
// next request.
static bool readBody(WiFiClient &c, const RawAnswer &a, Print &out)
{
    static uint8_t buf[1024];
    String line;
    if (!a.chunked) {
        for (long left = a.length; left != 0;) {         // -1 = until the connection ends
            size_t n = readSome(c, buf, left < 0 ? sizeof buf : min((size_t)left, sizeof buf));
            if (!n) return left < 0;
            out.write(buf, n);
            if (left > 0) left -= n;
        }
        return true;
    }
    while (readLine(c, line)) {
        size_t left = strtoul(line.c_str(), nullptr, 16);
        if (!left) {                                     // last chunk, then lines up to an empty one
            while (readLine(c, line)) if (!line.length()) return true;
            return false;
        }
        while (left > 0) {
            size_t n = readSome(c, buf, min(left, sizeof buf));
            if (!n) return false;
            out.write(buf, n);
            left -= n;
        }
        if (!readLine(c, line)) return false;            // line break after the chunk
    }
    return false;
}

// The body while it is still arriving, without ever waiting: for sound that is played meanwhile.
class BodyStream {
    WiFiClientSecure &c;
    enum { SIZE, DATA, BREAK, ENDED, BROKEN } state;
    const bool chunked;
    size_t left = 0;                                     // of the current chunk
    String line;
public:
    BodyStream(WiFiClientSecure &link, const RawAnswer &a) : c(link), state(a.chunked ? SIZE : DATA), chunked(a.chunked) {}
    bool over() const { return state == ENDED || state == BROKEN; }
    bool broken() const { return state == BROKEN; }
    void giveUp() { state = BROKEN; }

    size_t read(uint8_t *buf, size_t want)               // 0 = nothing there at the moment, or over()
    {
        while (!over()) {
            if (c.available() <= 0) {
                if (!c.connected() && c.available() <= 0) state = chunked ? BROKEN : ENDED;
                return 0;
            }
            if (state == DATA) {
                int n = c.read(buf, chunked ? min(left, want) : want);
                if (n <= 0) return 0;
                if (chunked && !(left -= n)) state = BREAK;
                return n;
            }
            int b = c.read();
            if (b < 0) return 0;
            if (b != '\n') { if (b != '\r' && line.length() < 20) line += (char)b; continue; }
            if (state == SIZE) {
                left = strtoul(line.c_str(), nullptr, 16);
                state = left ? DATA : ENDED;
            } else state = SIZE;                         // the line break after a chunk
            line = "";
        }
        return 0;
    }
};

struct StringOut : Print {                               // small bodies go to a String
    String s;
    size_t write(uint8_t b) override { s += (char)b; return 1; }
};

static void showWaiting(uint32_t sinceMs)                // seconds, so it is clear that something happens
{
    uint32_t s = (millis() - sinceMs) / 1000;
    busy((callName() + " denkt nach ..." + (s < 3 ? String("") : " " + String(s) + " s")).c_str());
}

// --- relay: one connection for the job and all polls -----------------------------------
// A new TLS connection takes about 0.7 s, so it stays open until the answer is there.
class RelayLink {
    String host, base;
public:
    WiFiClientSecure c;

    RelayLink()
    {
        String rest = relayUrl.substring(8);             // without "https://"
        int slash = rest.indexOf('/');
        host = slash < 0 ? rest : rest.substring(0, slash);
        base = slash < 0 ? String("") : rest.substring(slash);
    }
    ~RelayLink() { c.stop(); }

    int open()                                           // 0 or a negative code
    {
        c.stop();
        if (!wifiUp()) return CODE_NO_WIFI;
        c.setCACert(RELAY_ROOT_CA);
        c.setTimeout(10000);                             // milliseconds; for connecting and writing
        return c.connect(host.c_str(), 443) ? 0 : HTTPC_ERROR_CONNECTION_REFUSED;
    }
    String head(const char *method, const String &path)
    {
        return String(method) + " " + base + path + " HTTP/1.1\r\nHost: " + host + "\r\nAuthorization: Bearer " + relayToken + "\r\n";
    }
    int answer(Print &out)                               // HTTP status or a negative code
    {
        RawAnswer a;
        if (!readHead(c, a)) { c.stop(); return HTTPC_ERROR_CONNECTION_LOST; }
        bool complete = readBody(c, a, out);
        if (!complete || a.close) c.stop();
        return complete ? a.code : CODE_INCOMPLETE;
    }
    int get(const String &path, Print &out)
    {
        bool kept = c.connected();                       // the server may have closed it meanwhile
        int code = kept ? 0 : open();
        if (code) return code;
        c.print(head("GET", path) + "\r\n");
        code = answer(out);
        if (code != HTTPC_ERROR_CONNECTION_LOST || !kept) return code;
        code = open();
        if (code) return code;
        c.print(head("GET", path) + "\r\n");
        return answer(out);
    }
};

static String relayError(int code)
{
    return code == CODE_NO_WIFI ? httpError(code) : code == CODE_INCOMPLETE ? String("Antwort kam unvollständig an")
         : code < 0 ? String("Relais nicht erreichbar") : "Relais HTTP " + String(code);
}

static int relayTakeId(RelayLink &link, String &id)      // confirmation of a new job
{
    StringOut body;
    int code = link.answer(body);
    if (code != 200 && code != 201) return code;
    JsonDocument d;
    if (deserializeJson(d, body.s) || !d["id"].is<const char *>()) return CODE_INCOMPLETE;
    id = d["id"].as<String>();
    return 0;
}

// The answer waits for five minutes on the web space, so a failed poll or a broken download is
// simply repeated. Only a refusal (4xx) or many failures in a row end the wait.
static bool relayFetch(RelayLink &link, const String &id, PlainSink &sink, uint32_t firstMs, uint32_t maxMs, String &err)
{
    static RelayAnswer answer;                           // static: the loop task has a small stack
    int fails = 0;
    uint32_t t = millis();
    delay(firstMs);
    while (millis() - t < maxMs) {
        if (!relayQuiet) showWaiting(t);
        answer.begin(sink);
        int code = link.get("/antwort/" + id, answer);
        if (code == 200 && answer.status == "offen") { fails = 0; delay(600); continue; }
        if (code == 200 && answer.verified()) { sink.end(); return true; }
        if (code == 200) code = CODE_INCOMPLETE;         // wrong tag: damaged on the way
        if (answer.sealed) sink.begin();                 // drops what arrived so far
        err = relayError(code);
        if (code >= 400 && code < 500 && code != 429) return false;
        if (++fails >= 8) return false;
        delay(400 * fails);
    }
    if (!fails) err = "Relais: keine Antwort";
    return false;
}

struct TextSink : PlainSink {
    String text;
    void begin() override { text = ""; }
    void plain(const uint8_t *p, size_t n) override { text.concat((const char *)p, n); }
};

// Runs one text job over the relay and waits for its answer. On failure `err` says why.
static bool relayJob(const char *name, const String &plain, String &result, uint32_t maxMs, String &err)
{
    String blob, id;
    if (!relayEncrypt(plain, blob)) { err = "Verschlüsselung fehlgeschlagen"; return false; }
    RelayLink link;
    int code = 0;
    for (int attempt = 0; attempt < 2; attempt++) {      // once more if the connection broke
        code = link.open();
        if (code == CODE_NO_WIFI) break;
        if (code) continue;
        link.c.print(link.head("POST", String("/") + name) + "Content-Type: application/json\r\nContent-Length: " +
                     String(blob.length() + 8) + "\r\n\r\n{\"c\":\"" + blob + "\"}");
        code = relayTakeId(link, id);
        if (code >= 0) break;
    }
    if (code) { err = relayError(code); return false; }
    TextSink sink;
    if (!relayFetch(link, id, sink, 700, maxMs, err)) return false;
    result = sink.text;
    return true;
}

static String voiceTimes;                    // how long each step of the last voice question took

static void voiceTime(const char *step)      // "" starts the clock
{
    static uint32_t last = 0;
    uint32_t t = millis();
    if (!*step) voiceTimes = "";
    else voiceTimes += String(voiceTimes.length() ? ", " : "") + step + " " + String((t - last) / 1000.0f, 1) + " s";
    last = t;
}

// The spoken answer, {"frage": ..., "antwort": ..., "wav": "<base64>"}. The texts stay in RAM,
// the sound goes straight to the card, so its size does not matter.
class VoiceSink : public PlainSink, public FlatJson {
    File wav;
    B64Stream b64;
    uint8_t buf[1024];
    size_t n = 0;
    String *text = nullptr;

    void beginValue(const char *key) override
    {
        text = !strcmp(key, "frage") ? &frage : !strcmp(key, "antwort") ? &antwort : !strcmp(key, "fehler") ? &fehler : nullptr;
        if (strcmp(key, "wav")) return;
        b64.reset();
        n = 0;
        wav = SD.open(path, FILE_WRITE);
    }
    void otherValue(const char *key, uint8_t first) override { if (!strcmp(key, "privat")) keep = first == 'f'; }
    void valueByte(uint8_t c) override
    {
        if (text) { if (text->length() < 6000) *text += (char)c; return; }
        if (!wav) return;
        n += b64.feed(c, buf + n);
        if (n > sizeof buf - 3) { wav.write(buf, n); n = 0; }
    }
    void endValue() override
    {
        text = nullptr;
        if (!wav) return;
        wav.write(buf, n);
        wav.close();
    }

public:
    String path, frage, antwort, fehler;
    bool keep = false;                       // the server says it is not private

    void begin() override
    {
        if (wav) wav.close();
        if (SD.exists(path)) SD.remove(path);
        frage = antwort = fehler = "";
        keep = false;
        text = nullptr;
        FlatJson::reset();
    }
    void plain(const uint8_t *p, size_t k) override { while (k--) feed(*p++); }
    void end() override { if (wav) wav.close(); }
};

// Sends one question (a recording or a text) straight to the server and waits for the answer. A
// raw connection instead of HTTPClient: that one gives up after 65 s at most and shows nothing
// meanwhile. Returns the HTTP status with the head read, the caller reads the body; or a
// negative code.
static int rawPost(const String &base, const String &path, const char *type, File *file, const String &text,
                   WiFiClientSecure &c, RawAnswer &a)
{
    if (!wifiUp()) return CODE_NO_WIFI;
    if (!base.length()) return CODE_NO_SERVER;
    String rest = base.substring(8);                     // without "https://"
    String host = rest.substring(0, rest.indexOf('/'));
    int colon = host.indexOf(':');
    size_t size = file ? file->size() : text.length();
    c.setCACert(rootCa.c_str());
    c.setTimeout(6000);                                  // milliseconds
    if (!c.connect(host.substring(0, colon).c_str(), colon < 0 ? 443 : host.substring(colon + 1).toInt())) return HTTPC_ERROR_CONNECTION_REFUSED;
    c.setTimeout(20000);
    c.print("POST " + rest.substring(rest.indexOf('/')) + path + " HTTP/1.1\r\nHost: " + host + "\r\nX-Mnemo-Api-Key: " + key +
            "\r\nContent-Type: " + type + "\r\nContent-Length: " + String(size) + "\r\nConnection: close\r\n\r\n" + text);
    static uint8_t buf[1024];
    if (file) file->seek(0);
    for (size_t left = file ? size : 0; left > 0;) {
        size_t n = file->read(buf, min(left, sizeof buf));
        if (!n || c.write(buf, n) != n) { c.stop(); return HTTPC_ERROR_SEND_PAYLOAD_FAILED; }
        left -= n;
    }
    voiceTime("Senden");
    uint32_t t = millis();
    for (uint32_t shown = 0; c.available() <= 0; delay(20)) {
        if (!c.connected()) { c.stop(); return HTTPC_ERROR_CONNECTION_LOST; }
        if (millis() - t > 150000) { c.stop(); return HTTPC_ERROR_READ_TIMEOUT; }
        if (millis() - shown > 1000) { shown = millis(); showWaiting(t); }
    }
    voiceTime("Warten");
    if (!readHead(c, a)) { c.stop(); return HTTPC_ERROR_CONNECTION_LOST; }
    return a.code;
}

// At home first. The router's remote port is only tried without a relay, and only if the first
// request did not get through.
static int directPost(const String &path, const char *type, File *file, const String &text, WiFiClientSecure &c, RawAnswer &a)
{
    int code = rawPost(apiHome, path, type, file, text, c, a);
    // The proxy says 502 or 503 while the service behind it is being restarted. That request is
    // lost, so it is sent once more.
    if (code == 502 || code == 503) {
        c.stop();
        busy("Server startet neu ...");
        delay(5000);
        a = RawAnswer();
        code = rawPost(apiHome, path, type, file, text, c, a);
    }
    if (code != CODE_NO_WIFI && notDelivered(code) && !relayConfigured() && apiAway.length()) code = rawPost(apiAway, path, type, file, text, c, a);
    return code;
}

// Uploads a recording as ONE encrypted request (no copy of the whole file in RAM): nonce, then
// ciphertext in blocks, then the tag, base64 on the fly. Returns 0 with the job id, or a code.
// The server recognises a request by its nonce `iv` (12 bytes) and carries it out only once, so
// sending the SAME recording again must use the same one, and nothing else may ever use it.
static int relayUpload(RelayLink &link, File &audio, const uint8_t *iv, String &id)
{
    int code = link.open();
    if (code) return code;
    voiceTime("Verbinden");
    size_t n = audio.size();
    size_t b64len = (n + 28 + 2) / 3 * 4;                // nonce + ciphertext + tag
    link.c.print(link.head("POST", "/sprache") + "Content-Type: application/json\r\nContent-Length: " + String(b64len + 8) + "\r\n\r\n");

    mbedtls_gcm_context ctx;
    mbedtls_gcm_init(&ctx);
    bool ok = !mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, relayKey.data(), 256) &&
              !mbedtls_gcm_starts(&ctx, MBEDTLS_GCM_ENCRYPT, iv, 12);

    // Writes and checks every block: a short write means the connection broke. Only whole
    // 3-byte groups are encoded, the rest waits for the next block or the end.
    std::vector<uint8_t> pending(iv, iv + 12);
    auto out = [&](const String &t) { return link.c.write((const uint8_t *)t.c_str(), t.length()) == t.length(); };
    auto flush = [&](bool last) {
        size_t take = last ? pending.size() : pending.size() / 3 * 3;
        String t = b64enc(pending.data(), take);
        pending.erase(pending.begin(), pending.begin() + take);
        return out(t);
    };
    static uint8_t in[768], ct[768];                     // static: the loop task has a small stack
    audio.seek(0);
    ok = ok && out("{\"c\":\"");
    for (size_t left = n; ok && left > 0;) {
        size_t k = audio.read(in, min((size_t)sizeof in, left)), olen = 0;
        ok = k && !mbedtls_gcm_update(&ctx, in, k, ct, sizeof ct, &olen) && olen == k;
        left -= k;
        pending.insert(pending.end(), ct, ct + olen);
        ok = ok && flush(false);
    }
    uint8_t tag[16];
    size_t olen = 0;
    ok = ok && !mbedtls_gcm_finish(&ctx, ct, sizeof ct, &olen, tag, sizeof tag);
    mbedtls_gcm_free(&ctx);
    pending.insert(pending.end(), tag, tag + sizeof tag);
    ok = ok && flush(true) && out("\"}");
    if (!ok) { link.c.stop(); return HTTPC_ERROR_SEND_PAYLOAD_FAILED; }
    code = relayTakeId(link, id);
    voiceTime("Senden");
    return code;
}

// Voice over the relay: uploads the recording (once more if the connection breaks) and fetches
// the answer; its sound is written to `wavPath`.
static bool relayVoice(File &audio, const String &wavPath, String &frage, String &antwort, String &err, bool &keep)
{
    RelayLink link;
    String id;
    uint8_t iv[12];
    esp_fill_random(iv, sizeof iv);
    int code = relayUpload(link, audio, iv, id);
    if (code < 0 && code != CODE_NO_WIFI) {
        busy("sende noch einmal ...");
        code = relayUpload(link, audio, iv, id);
    }
    if (code) { err = relayError(code); return false; }
    static VoiceSink sink;                               // static: the loop task has a small stack
    sink.path = wavPath;
    relayQuiet = false;
    bool ok = relayFetch(link, id, sink, 1500, 150000, err);
    relayQuiet = true;
    if (!ok) return false;
    voiceTime("Laden");
    frage = sink.frage;
    antwort = sink.antwort;
    keep = sink.keep;
    if (!antwort.length() && sink.fehler.length()) { err = "Serverfehler: " + sink.fehler; return false; }
    return true;
}

// --- server calls ------------------------------------------------------------

static void parseStats(const String &body);

static void fetchStats()
{
    String body;
    int code = relayPreferred() ? CODE_RELAY_FIRST : request(statsUrl, "GET", "", body, 6000, false);
    stats.fetchedMs = millis();
    if (code == 200) { parseStats(body); return; }
    if (relayNeeded(code)) {
        String err;
        if (relayJob("status", "{}", body, 20000, err)) { parseStats(body); return; }
        stats.error = err;
        return;
    }
    stats.error = httpError(code);
}

static void parseStats(const String &body)
{
    JsonDocument filter;
    filter["cpu"]["pct"] = true;
    filter["mem"]["pct"] = true;
    filter["temps"]["cpu"] = true;
    filter["containers"]["total"] = true;
    filter["containers"]["healthy"] = true;
    filter["nachtschicht"]["status"] = true;
    for (const char *k : {"util", "temp", "mem_used", "mem_total"}) filter["gpus"][0][k] = true;
    for (const char *k : {"name", "pct", "used", "total"}) filter["disks"][0][k] = true;
    filter["net"]["rx"] = filter["net"]["tx"] = filter["uptime"] = filter["cpu"]["load"] = filter["temps"]["nvme"] = true;
    filter["models"][0]["name"] = filter["tokens"]["heute"]["anfragen"] = filter["jobs"][0]["unit"] = true;
    filter["icloud"]["configured"] = filter["icloud"]["needs_auth"] = true;
    JsonDocument d;
    if (deserializeJson(d, body, DeserializationOption::Filter(filter))) { stats.error = "Antwort unlesbar"; return; }
    stats.valid = true;
    stats.error = "";
    stats.cpu = d["cpu"]["pct"] | -1.0f;
    stats.mem = d["mem"]["pct"] | -1.0f;
    stats.temp = d["temps"]["cpu"] | -1.0f;
    stats.containers = d["containers"]["total"] | 0;
    stats.healthy = d["containers"]["healthy"] | 0;
    stats.night = (const char *)(d["nachtschicht"]["status"] | "");

    // The rest is optional: an installation without a GPU or iCloud simply has fewer lines.
    auto &m = stats.more;
    m.clear();
    char b[64];
    int n = 0, gpus = d["gpus"].size();
    for (JsonVariant g : d["gpus"].as<JsonArray>()) {
        snprintf(b, sizeof b, "%.0f%%  %.0f°C  %.0f/%.0f GB", g["util"] | 0.0f, g["temp"] | 0.0f, (g["mem_used"] | 0.0f) / 1024, (g["mem_total"] | 0.0f) / 1024);
        m.push_back({gpus > 1 ? "GPU " + String(++n) : String("GPU"), b});
    }
    for (JsonVariant v : d["models"].as<JsonArray>()) m.push_back({"KI", String((const char *)(v["name"] | "")).substring(0, 26)});
    if (d["tokens"]["heute"]["anfragen"].is<int>()) m.push_back({"KI heute", String(d["tokens"]["heute"]["anfragen"].as<int>()) + " Anfragen"});
    for (JsonVariant v : d["disks"].as<JsonArray>()) {
        snprintf(b, sizeof b, "%.0f%% voll, %.0f GB frei", v["pct"] | 0.0f, ((v["total"] | 0.0) - (v["used"] | 0.0)) / 1e9);
        m.push_back({(const char *)(v["name"] | ""), b});
    }
    if (d["net"].is<JsonObject>()) {
        snprintf(b, sizeof b, "rein %.0f, raus %.0f KB/s", (d["net"]["rx"] | 0.0f) / 1024, (d["net"]["tx"] | 0.0f) / 1024);
        m.push_back({"Netz", b});
    }
    if (d["cpu"]["load"][0].is<float>()) { snprintf(b, sizeof b, "%.1f", d["cpu"]["load"][0].as<float>()); m.push_back({"Last", b}); }
    if (d["temps"]["nvme"].is<float>()) { snprintf(b, sizeof b, "%.0f°C", d["temps"]["nvme"].as<float>()); m.push_back({"SSD", b}); }
    if (d["icloud"]["configured"] | false) m.push_back({"iCloud", (d["icloud"]["needs_auth"] | false) ? "Anmeldung nötig" : "ok"});
    if (d["jobs"].is<JsonArray>()) m.push_back({"Jobs", d["jobs"].size() ? String((int)d["jobs"].size()) + " laufen" : String("keine")});
    if (d["uptime"].is<float>()) {
        uint32_t h = d["uptime"].as<float>() / 3600;
        m.push_back({"Läuft", String(h / 24) + " Tage, " + String(h % 24) + " Std"});
    }
}

// Notices from the server: proposals waiting for a yes in the iPhone app, and warnings. Read only.
// New ones are recognised by their ids, which are kept over a restart.
static std::vector<String> hints, hintIds;   // texts, newest first, and their ids
static int hintCount = 0;                    // all, also those not listed, but without the removed ones
static uint32_t hintsMs = 0;                 // last question, 0 = ask as soon as possible
static uint32_t hintNewsUntil = 0;           // the newest one is shown at the bottom until then
static bool hintsOpen = false;               // the list covers the page (Fn + M)
static const uint32_t HINTS_EVERY_MS = 120000;

// Timers of the server ("Timer 8 Minuten", "Weck mich um 7") arrive with the notices. From then on
// the device counts by itself and rings without a network, also dark or locked.
struct TimerEntry { String id, text; uint32_t due; };    // due: in millis(), at most 24 h ahead
static std::vector<TimerEntry> timers;       // the next one first
static std::vector<String> rung;             // ids that must not ring again
static int hintsSoon = 0;                    // ask at once, this many attempts: a timer was talked about
static bool hintsFailed = false;             // the last question got no answer

static int32_t timerLeftMs(const TimerEntry &t) { return (int32_t)(t.due - millis()); }
static bool timerDue() { return timers.size() && timerLeftMs(timers[0]) <= 0; }

static String timerLeft(const TimerEntry &t)
{
    int left = max((int32_t)0, timerLeftMs(t) + 999) / 1000;
    char b[16];
    if (left >= 3600) snprintf(b, sizeof b, "%d h %02d", left / 3600, left / 60 % 60);
    else snprintf(b, sizeof b, "%d:%02d", left / 60, left % 60);
    return b;
}

// A timer that is missing in an answer was stopped, unless it is just running out.
static void takeTimers(JsonArray list)
{
    std::vector<TimerEntry> now;
    for (auto &t : timers) if (timerLeftMs(t) < 2000) now.push_back(t);
    for (JsonVariant v : list) {
        TimerEntry t{v["id"] | "", v["text"] | "", (uint32_t)millis() + (uint32_t)(v["in_s"] | 0) * 1000};
        bool known = std::find(rung.begin(), rung.end(), t.id) != rung.end();
        for (auto &k : now) if (k.id == t.id) known = true;
        if (!known && t.id.length()) now.push_back(t);
    }
    std::sort(now.begin(), now.end(), [](const TimerEntry &a, const TimerEntry &b) { return (int32_t)(a.due - b.due) < 0; });
    timers = now;
}

static bool fetchHints()                     // true if something new is among them
{
    hintsMs = max((uint32_t)1, (uint32_t)millis());
    hintsFailed = true;
    if (hintsSoon) hintsSoon--;
    String body, err;
    int code = relayPreferred() ? CODE_RELAY_FIRST : request(apiBase() + "/hinweise", "GET", "", body, 6000, true);
    if (relayNeeded(code)) code = relayJob("status", "{\"was\": \"hinweise\"}", body, 15000, err) ? 200 : 0;
    JsonDocument d;
    if (code != 200 || deserializeJson(d, body) || !d["eintraege"].is<JsonArray>()) return false;   // tried again later
    hintsFailed = false;
    hintsSoon = 0;
    if (d["timer"].is<JsonArray>()) takeTimers(d["timer"].as<JsonArray>());
    String known = "," + prefs.getString("hints", "") + ",", ids;
    String removed = "," + prefs.getString("hintsoff", "") + ",", stillRemoved;
    bool news = false;
    int skipped = 0;
    hints.clear();
    hintIds.clear();
    for (JsonVariant v : d["eintraege"].as<JsonArray>()) {
        String id = v["id"] | "";
        ids += (ids.length() ? "," : "") + id;
        if (removed.indexOf("," + id + ",") >= 0) {
            stillRemoved += (stillRemoved.length() ? "," : "") + id;
            skipped++;
            continue;
        }
        hintIds.push_back(id);
        hints.push_back(String(v["art"] == "warnung" ? "! " : "- ") + (v["text"] | ""));
        if (known.indexOf("," + id + ",") < 0) news = true;
    }
    hintCount = max((d["anzahl"] | 0) - skipped, (int)hints.size());
    if ("," + ids + "," != known) prefs.putString("hints", ids);
    // An entry the server no longer sends is settled. If the same fault comes back, it is shown again.
    if ("," + stillRemoved + "," != removed) prefs.putString("hintsoff", stillRemoved);
    return news;
}

// Removes entry `i` from this device's list, -1 = all listed ones. Nothing is sent: a proposal still
// waits for its answer in the iPhone app.
static void removeHint(int i)
{
    if (i >= (int)hints.size() || !hints.size()) return;
    String off = prefs.getString("hintsoff", "");
    for (int k = hints.size() - 1; k >= 0; k--) {
        if (i >= 0 && k != i) continue;
        off += (off.length() ? "," : "") + hintIds[k];
        hintIds.erase(hintIds.begin() + k);
        hints.erase(hints.begin() + k);
        hintCount--;
    }
    prefs.putString("hintsoff", off);
}

static bool printable(const String &s)
{
    for (char c : s) if (isalnum((unsigned char)c) || (unsigned char)c >= 0xC3 && (unsigned char)c <= 0xC5) return true;
    return false;   // e.g. separator lines made of dashes only
}

static void fetchList()
{
    listFetchedMs = millis();
    if (!key.length()) { listNote = "Schlüssel fehlt (per USB eintragen)"; return; }
    String body;
    int code = relayPreferred() ? CODE_RELAY_FIRST : request(apiBase() + "/einkaufen", "GET", "", body, 8000, true);
    if (relayNeeded(code)) {
        String err;
        if (relayJob("einkaufen", "{}", body, 20000, err)) code = 200;
        else { listNote = err; return; }
    }
    if (code != 200) { listNote = httpError(code); return; }
    JsonDocument d;
    if (deserializeJson(d, body)) { listNote = "Antwort unlesbar"; return; }
    listItems.clear();
    for (JsonVariant v : d["eintraege"].as<JsonArray>()) {
        String s = v.as<String>();
        if (printable(s)) listItems.push_back(s);
    }
    listNote = "";
}

static void proposeItem(const String &title)
{
    JsonDocument d;
    d["titel"] = title;
    String body, out;
    serializeJson(d, body);
    int code = relayPreferred() ? CODE_RELAY_FIRST : request(apiBase() + "/einkaufen", "POST", body, out, 8000, true);
    if (relayNeeded(code)) {
        String err, plain, res;
        JsonDocument v;
        v["titel"] = title;
        serializeJson(v, plain);
        if (relayJob("einkaufen", plain, res, 20000, err)) { listNote = "Vorschlag gesendet - in der App bestätigen"; return; }
        listNote = err;
        return;
    }
    listNote = (code == 200 || code == 201) ? "Vorschlag gesendet - in der App bestätigen" : httpError(code);
}

static bool aiAnswer(const String &question, String &text, String &err);

static void ask(const String &question)
{
    lastQuestion = question;
    scroll = 0;
    speakerNote = "";                                    // belongs to the last spoken answer
    if (ownServices()) { String err; if (!aiAnswer(question, answer, err)) answer = err; return; }
    JsonDocument d;
    d["text"] = question;
    String body, err;
    serializeJson(d, body);
    WiFiClientSecure c;
    RawAnswer a;
    int code = relayPreferred() ? CODE_RELAY_FIRST : directPost("/frage", "application/json", nullptr, body, c, a);
    if (relayNeeded(code)) {
        String text;
        relayQuiet = false;
        answer = relayJob("frage", question, text, 120000, err) ? text : err;
        relayQuiet = true;
        return;
    }
    StringOut reply;
    JsonDocument r;
    bool complete = code > 0 && readBody(c, a, reply) && !deserializeJson(r, reply.s);
    c.stop();
    if (code != 200) answer = httpError(code);
    else answer = complete ? r["antwort"].as<String>() : String("Antwort kam unvollständig an");
}

static int speakerVolume() { return 255 * volumeLevel / LEVEL_MAX; }

static void screenLight()
{
    static const uint8_t LIGHT[LEVEL_MAX + 1] = {0, 12, 25, 45, 70, 95, 125, 160, 190, 220, 255};
    int full = LIGHT[screenLevel];
    M5.Display.setBrightness(brightness == 2 ? full : brightness == 1 ? min(30, full / 2) : 0);
}

// Fn + key: true if it was one of the four level keys.
static bool levelKey(char c)
{
    int step = c == '=' || c == '+' || c == '/' || c == '?' ? 1 : c == '-' || c == '_' || c == ',' || c == '<' ? -1 : 0;
    if (!step) return false;
    levelIsVolume = c == '=' || c == '+' || c == '-' || c == '_';
    int &level = levelIsVolume ? volumeLevel : screenLevel;
    int now = constrain(level + step, levelIsVolume ? 0 : 1, LEVEL_MAX);
    if (now != level) {
        level = now;
        prefs.putInt(levelIsVolume ? "volume" : "light", level);
        if (levelIsVolume) M5.Speaker.setVolume(speakerVolume());        // heard at once while reading aloud
        else screenLight();
    }
    levelUntil = millis() + 1500;
    if (!levelUntil) levelUntil = 1;
    return true;
}

static void drawLevel()
{
    int level = levelIsVolume ? volumeLevel : screenLevel;
    canvas.fillRoundRect(40, 42, 160, 50, 6, col(C_BG));
    canvas.drawRoundRect(40, 42, 160, 50, 6, col(C_VIOLET));
    canvas.setFont(&fonts::efontJA_12);
    canvas.setTextColor(col(C_FG));
    String text = levelIsVolume ? (level ? "Lautstärke " + String(level) : String("Ton aus")) : "Helligkeit " + String(level);
    canvas.drawCenterString(text, 120, 50);
    for (int i = 0; i < LEVEL_MAX; i++) canvas.fillRect(51 + i * 14, 72, 11, 10, col(i < level ? C_CYAN : C_LINE));
}

static void draw();
static void busy(const char *what)
{
    canvas.fillRect(0, 116, 240, 19, col(C_BG));
    canvas.drawFastHLine(0, 116, 240, col(C_LINE));
    canvas.setFont(&fonts::efontJA_12);
    canvas.setTextColor(col(C_VIOLET));
    canvas.drawString(what, 4, 120);
    canvas.pushSprite(&M5.Display, 0, 0);
}

// --- voice (push to talk) ------------------------------------------------------
// Hold Fn on the FRAGEN page to talk, release to send. The recording is written
// straight to the microSD card (16 kHz mono, up to 60 s), so long questions need
// no RAM. The server returns the answer as audio; the WAV and a text file with
// question and answer are saved on the card in /antworten, unless private (see STORED).
// microSD pins on the Cardputer ADV: SCK 40, MISO 39, MOSI 14, CS 12.

static const uint32_t VOICE_RATE = 16000;
static const uint32_t VOICE_MAX_S = 60;
static const int SD_CS = 12;
static SPIClass sdSpi(FSPI);
static bool sdOk = false;
static File voiceFile;
static String voiceStamp;            // name for the files that are kept
static uint32_t voiceSamples = 0;
static int32_t voicePeak = 0;        // loudest sample of the recording (0..32767), shown on the display
static bool talking = false;

// Recordings are stored compressed (a quarter of the size), so they are sent faster.
static const size_t WAV_HEAD = 60;

static void wavHeader(uint8_t *h, uint32_t samples, uint32_t dataBytes)
{
    auto put32 = [&](int at, uint32_t v) { h[at] = v; h[at + 1] = v >> 8; h[at + 2] = v >> 16; h[at + 3] = v >> 24; };
    auto put16 = [&](int at, uint16_t v) { h[at] = v; h[at + 1] = v >> 8; };
    memcpy(h, "RIFF", 4);
    put32(4, WAV_HEAD - 8 + dataBytes + 16);              // 16 = WAV_MARK at the end
    memcpy(h + 8, "WAVEfmt ", 8);
    put32(16, 20);
    put16(20, 0x11);                                      // IMA ADPCM
    put16(22, 1);
    put32(24, VOICE_RATE);
    put32(28, VOICE_RATE * IMA_BLOCK / IMA_SAMPLES);
    put16(32, IMA_BLOCK);
    put16(34, 4);
    put16(36, 2);
    put16(38, IMA_SAMPLES);
    memcpy(h + 40, "fact", 4);
    put32(44, 4);
    put32(48, samples);
    memcpy(h + 52, "data", 4);
    put32(56, dataBytes);
}

// Extra chunk at the end of every recording. It tells the server that this firmware can
// play compressed answers; it travels inside the encrypted recording on both routes.
static const uint8_t WAV_MARK[16] = {'m', 'n', 'm', 'o', 8, 0, 0, 0, 't', 'o', 'n', '=', 'i', 'm', 'a', 0};

// STORED: recording and spoken answer pass through the card under these names. Whoever takes the card
// out can read it, the device password does not protect it. So they get their lasting names, and the
// text is written, only once the server has said that the answer is not private. Everything else is
// deleted, also what is left after a crash or when the battery was empty.
static const char OPEN_REC[] = "/aufnahmen/offen.wav", OPEN_TEXT[] = "/aufnahmen/offen.txt", OPEN_ANSWER[] = "/antworten/offen.wav";

static bool dropOpen()                       // false if something could not be deleted
{
    bool ok = true;
    for (const char *p : {OPEN_REC, OPEN_TEXT, OPEN_ANSWER}) if (SD.exists(p) && !SD.remove(p)) ok = false;
    return ok;
}

static void keepAs(const char *from, const String &to)
{
    if (!SD.exists(from)) return;
    if (SD.exists(to)) SD.remove(to);        // names count from the start of the device and can repeat
    SD.rename(from, to);
}

// Deletes all kept recordings and answers. The list is read again after each round, because deleting
// while reading it could skip entries.
static int deleteKept()
{
    int count = 0;
    for (const char *folder : {"/aufnahmen", "/antworten"}) {
        for (bool more = true; more;) {
            std::vector<String> names;
            File dir = SD.open(folder);
            if (!dir) break;
            for (File f = dir.openNextFile(); f && names.size() < 40; f = dir.openNextFile())
                if (!f.isDirectory()) names.push_back(String(folder) + "/" + f.name());
            dir.close();
            more = false;
            for (auto &n : names) if (SD.remove(n)) { count++; more = true; }
            busy(("lösche ... " + String(count)).c_str());
        }
    }
    return count;
}

static void sdSetup()
{
    sdSpi.begin(40, 39, 14, SD_CS);
    sdOk = SD.begin(SD_CS, sdSpi, 25000000);
    if (sdOk) {
        SD.mkdir("/aufnahmen");
        SD.mkdir("/antworten");
        dropOpen();
    }
}

static String urlDecode(const String &in)
{
    String out;
    for (size_t i = 0; i < in.length(); i++) {
        char c = in[i];
        if (c == '+') out += ' ';
        else if (c == '%' && i + 2 < in.length() && isxdigit((unsigned char)in[i + 1]) && isxdigit((unsigned char)in[i + 2])) {
            out += (char)strtol(in.substring(i + 1, i + 3).c_str(), nullptr, 16);
            i += 2;
        } else out += c;
    }
    return out;
}

// The microphone chip delivers only a constant value for about one second after it was
// switched on, which cut off the first words. So it keeps running while the question page
// is open, and recording starts only once real samples arrive.
static uint32_t micSince = 0;                // when it was switched on, 0 = off or used by the speaker
static bool micLive = false;                 // delivers real samples
static bool micProbe = false;                // a short test block is queued
static int micGood = 0;                      // test blocks in a row that contain a signal

// Audio chip (ES8311). The amplifier behind it is always on, so every jump of the chip's output is
// heard as a click. In videos of the device one came 80 ms before the first word and one at the end
// of the sound file: that is where the library changes between microphone and speaker. The converter
// loses its clock while the output is connected, and the reference voltage goes off and on.
// So the output is connected only while the converter has a clock and plays silence, and the
// reference stays on when the microphone takes over. What is really silent can only be heard on the
// device: Fn + T plays the ways below one after the other, a digit keeps one.
enum { WAY_OUTPUT = 1, WAY_CONVERTER, WAY_MUTE, WAY_LIBRARY };   // off first: output, converter; only muted; as before 1.0.46
static int chipWay = WAY_OUTPUT;
static bool chipReference = false;           // the reference voltage is on
static bool micRestart = false;              // the microphone is only started again, not switched off
static bool micFullRestart = false;          // the whole chip is to be switched off and on
static bool micPowered = false;

typedef bool (*ChipSwitch)(void *, bool);
static ChipSwitch libSpeaker = nullptr, libMic = nullptr;        // the library's own switches

static void chip(uint8_t reg, uint8_t value) { M5.In_I2C.writeRegister8(0x18, reg, value, 400000); }

static void outputOff()
{
    chip(0x32, 0x00);                        // volume
    bool converter = chipWay == WAY_CONVERTER;
    chip(converter ? 0x12 : 0x13, converter ? 0x02 : 0x00);
    delay(5);
    chip(converter ? 0x13 : 0x12, converter ? 0x00 : 0x02);
    delay(5);
}

static void outputOn()
{
    chip(0x31, 0x00);                        // not muted
    chip(0x32, 0xBF);                        // volume 0 dB
    chip(0x12, 0x00);                        // converter
    delay(10);
    chip(0x13, 0x10);                        // output
    delay(10);
}

// begin() calls this before the clock starts, end() while it still runs.
static bool speakerSwitch(void *arg, bool on)
{
    if (chipWay == WAY_LIBRARY) return libSpeaker(arg, on);
    static const uint8_t ON[][2] = {{0x00, 0x80}, {0x01, 0xB5}, {0x02, 0x18}, {0x0D, 0x01}, {0x37, 0x08}};
    if (on) for (auto &r : ON) chip(r[0], r[1]);                 // as the library, but without the output
    else if (chipWay == WAY_MUTE) { chip(0x32, 0x00); chip(0x31, 0x60); delay(5); }
    else outputOff();
    return true;
}

static bool micSwitch(void *arg, bool on)
{
    if (!on && micRestart && chipWay != WAY_LIBRARY) return true;
    micPowered = on;
    if (!on && !micRestart && !micFullRestart) {                 // microphone off, on leaving the page or for the night
        chip(0x0E, 0x6A);                    // only its input: the library also cuts the reference, which clicks
        return true;
    }
    chipReference = on;
    if (!on || chipWay != WAY_MUTE) return libMic(arg, on);
    // As the library, but the converter keeps its clock (0xBF instead of 0xBA).
    static const uint8_t ON[][2] = {{0x00, 0x80}, {0x01, 0xBF}, {0x02, 0x18}, {0x0D, 0x01},
                                    {0x0E, 0x02}, {0x14, 0x10}, {0x17, 0xBF}, {0x1C, 0x6A}};
    for (auto &r : ON) chip(r[0], r[1]);
    return true;
}

// The library keeps the pointer to its switch protected; a derived class may name it.
template <class T> struct ChipAccess : T {
    static ChipSwitch replace(T &device, ChipSwitch by)
    {
        auto member = &ChipAccess::_cb_set_enabled;
        ChipSwitch old = device.*member;
        if (old) device.*member = by;        // only boards with this chip have one
        return old;
    }
};

// Recording buffers. record() only queues a pointer (two slots), the samples arrive later,
// so a block may be written to the card only once the microphone has released it.
static int16_t recBuf[3][2048];              // one filling, one queued, one being written
static uint32_t recQueued = 0, recWritten = 0;
static ImaWriter recIma;                     // packs the samples
static uint32_t recBytes = 0;                // stored on the card

static void recQueue()                       // keep both microphone slots busy
{
    while (recQueued - recWritten < 3 && M5.Mic.isRecording() < 2) {
        if (!M5.Mic.record(recBuf[recQueued % 3], 2048, VOICE_RATE)) break;
        recQueued++;
    }
}

static void recWriteDone(bool queueMore)     // finished blocks go to the card, in order
{
    while (recWritten < recQueued - M5.Mic.isRecording()) {
        if (queueMore) recQueue();           // first refill the queue: the card may be slow
        int16_t *b = recBuf[recWritten % 3];
        for (int i = 0; i < 2048; i++)
            if (recIma.add(b[i])) recBytes += voiceFile.write(recIma.block, IMA_BLOCK);
        voiceSamples += 2048;
        for (int i = 0; i < 2048; i++) {
            int32_t a = b[i] < 0 ? -(int32_t)b[i] : b[i];
            if (a > voicePeak) voicePeak = a;
        }
        recWritten++;
    }
    if (queueMore) recQueue();
}

// Called every loop while talking.
static void voiceRecordChunk()
{
    if (voiceSamples >= VOICE_RATE * VOICE_MAX_S) return;   // full: the loop sends it now
    if (micLive) recWriteDone(true);
}

// After the key was released: the blocks still in the microphone queue hold the last word.
static void recFinish()
{
    uint32_t t0 = millis();
    while (recWritten < recQueued && millis() - t0 < 1000) { recWriteDone(false); delay(2); }
    if (recIma.pad()) recBytes += voiceFile.write(recIma.block, IMA_BLOCK);
}

static bool micFull = false;                 // the last start switched the whole chip off and on

static void micStart(bool full = false)
{
    auto mc = M5.Mic.config();
    mc.magnification = 40;                   // the default was too quiet for speech across the table
    M5.Mic.config(mc);
    // Restart: the speaker shares the audio chip, after a playback the microphone was silent.
    micRestart = !full;
    micFullRestart = full;
    M5.Mic.end();
    micRestart = micFullRestart = false;
    M5.Mic.begin();
    micFull = full || chipWay == WAY_LIBRARY;
    micSince = max((uint32_t)1, (uint32_t)millis());
    micLive = micProbe = false;
    micGood = 0;
}

static void micStop()
{
    if (chipWay == WAY_MUTE) outputOff();    // while the converter still has its clock
    M5.Mic.end();
    micSince = 0;
    micPowered = false;
}

static void micService()                     // every loop until the microphone is live
{
    static int16_t probe[256];
    if (!micSince || micLive) return;
    if (micProbe) {
        if (M5.Mic.isRecording()) return;
        micProbe = false;
        bool signal = false;
        for (int i = 1; i < 256 && !signal; i++) signal = probe[i] != probe[0];
        uint32_t age = millis() - micSince;
        micGood = signal && age > 300 ? micGood + 1 : 0;   // the very first samples are leftovers
        if (micGood >= 3) { micLive = true; return; }
        if (age > 2500) {                                  // nothing: start the chip completely, once
            if (micFull) micLive = true; else micStart(true);
            return;
        }
    }
    micProbe = M5.Mic.record(probe, 256, VOICE_RATE);
}

static void voiceStart()
{
    if (!sdOk) { answer = "SD-Karte fehlt"; return; }
    if (!micSince) micStart();
    recQueued = recWritten = 0;
    if (micLive) recQueue();         // record from now on, while the file is being created
    voiceStamp = String(millis());
    voiceFile = SD.open(OPEN_REC, FILE_WRITE);
    if (!voiceFile) { answer = "Datei auf SD nicht anlegbar"; return; }
    uint8_t h[WAV_HEAD];
    wavHeader(h, 0, 0);              // placeholder, real sizes written when released
    voiceFile.write(h, WAV_HEAD);
    recIma.reset();
    recBytes = 0;
    voiceSamples = 0;
    voicePeak = 0;
    talking = true;
    answer = "";
}

static bool speakerOn()
{
    // Restart the speaker before each playback: the microphone shares the audio
    // chip and switching modes silenced the speaker after the second answer.
    bool cold = !chipReference;
    M5.Speaker.end();
    M5.Speaker.begin();
    micSince = 0;                                // the loop restarts the microphone afterwards
    M5.Speaker.setVolume(speakerVolume());
    if (!M5.Speaker.isEnabled()) return false;
    if (chipWay == WAY_LIBRARY) { chip(0x31, 0x00); return true; }
    delay(cold ? 200 : 20);                      // the clock runs now; the reference needs time to settle
    chipReference = true;
    outputOn();
    return true;
}

// After the last block. The output must not stay on: without a signal the amplifier plays noise.
static void speakerOff()
{
    while (M5.Speaker.isPlaying(0)) delay(5);
    delay(60);                                   // the last samples are still on their way
    M5.Speaker.end();                            // first switches the output off, see speakerSwitch()
    if (chipWay == WAY_LIBRARY) outputOff();
}

// Speaker test (Fn + T): one beep and way 1, two beeps and way 2 ... The beeps swell and fade, then
// half a second of silence is played before the speaker is switched off, and later the microphone
// started. So a click can only come from the switching, and a video shows from which step.
static void speakerTest()
{
    static int16_t play[3][1024];                // 64 ms each, see playWavFile()
    const int before = chipWay;
    String ready;
    for (int way = WAY_OUTPUT; way <= WAY_LIBRARY; way++) {
        busy(("Ton-Test " + String(way) + " von 4").c_str());
        chipWay = way;
        if (!speakerOn()) { chipWay = before; speakerNote = "Test: kein Lautsprecher"; return; }
        M5.Speaker.setVolume(255);
        for (int block = 0; block < way * 4 + 8; block++) {
            int16_t *p = play[block % 3];
            while (M5.Speaker.isPlaying(0) >= 2) delay(2);       // p was played
            bool beep = block < way * 4 && block % 4 < 2;
            for (int i = 0; i < 1024; i++) {
                float x = (block % 4 * 1024 + i) / 2048.0f, swell = sinf((float)M_PI * x);
                p[i] = beep ? (int16_t)(16000 * swell * swell * sinf(256 * (float)M_PI * x)) : 0;   // 1 kHz
            }
            M5.Speaker.playRaw(p, 1024, VOICE_RATE, false, 1, 0, false);
        }
        speakerOff();
        delay(600);
        micStart();
        uint32_t t0 = millis();
        while (!micLive && millis() - t0 < 6000) { micService(); delay(5); }
        ready += (way > 1 ? "/" : "") + String(millis() - t0);
        delay(400);
    }
    busy("Welche Zahl knackt nicht? 1-4");
    int choice = 0;
    bool done = false;
    for (uint32_t t0 = millis(); !done && millis() - t0 < 60000; delay(10)) {
        M5Cardputer.update();
        if (!M5Cardputer.Keyboard.isChange() || !M5Cardputer.Keyboard.isPressed()) continue;
        Keyboard_Class::KeysState k = M5Cardputer.Keyboard.keysState();
        for (char c : k.word) if (c >= '1' && c <= '4') choice = c - '0';
        done = choice || k.enter || k.del || k.tab;
    }
    chipWay = choice ? choice : before;
    if (choice) prefs.putInt("chipway", choice);
    speakerNote = "Schaltart " + String(chipWay) + ", Mikrofon " + ready + " ms";
    lastKeyMs = millis();
}

// Two soft notes for a new notice.
static void hintTone()
{
    if (!volumeLevel) return;
    static int16_t note[2][2048];                // 128 ms each
    if (!speakerOn()) return;
    for (int n = 0; n < 2; n++) {
        for (int i = 0; i < 2048; i++) {
            float x = i / 2048.0f, swell = sinf((float)M_PI * x);
            note[n][i] = (int16_t)(4500 * swell * swell * sinf(2 * (float)M_PI * (n ? 113 : 85) * x));
        }
        M5.Speaker.playRaw(note[n], 2048, VOICE_RATE, false, 1, 0, false);
    }
    speakerOff();
}

// Moves to the first sample. Returns the block size for IMA ADPCM, 0 for plain 16-bit PCM and a
// number no block has for anything else. Sets rate and channels for playRaw().
static uint32_t wavRate = VOICE_RATE;
static bool wavStereo = false;
static const size_t WAV_UNKNOWN = 99999;

static size_t wavOpen(File &f)
{
    uint8_t h[8], fmt[16];
    size_t block = 0;
    uint32_t pos = 12;
    wavRate = VOICE_RATE;
    wavStereo = false;
    while (pos + 8 <= f.size() && f.seek(pos) && f.read(h, 8) == 8) {
        if (!memcmp(h, "data", 4)) return block;
        uint32_t len = h[4] | h[5] << 8 | h[6] << 16 | (uint32_t)h[7] << 24;
        if (len > f.size()) break;
        if (!memcmp(h, "fmt ", 4) && f.read(fmt, 16) == 16) {
            wavRate = fmt[4] | fmt[5] << 8 | (uint32_t)fmt[6] << 16;
            wavStereo = fmt[2] == 2;
            block = fmt[0] == 0x11 && !wavStereo ? fmt[12] | fmt[13] << 8 : fmt[0] == 0x11 || fmt[14] != 16 ? WAV_UNKNOWN : 0;
            if (wavRate < 8000 || wavRate > 48000) block = WAV_UNKNOWN;
        }
        pos += 8 + len + (len & 1);
    }
    f.seek(44);
    return 0;
}

static const char READING[] = "spricht ...  Taste = Stopp";

// While an answer is read aloud: Fn + ; and . turn the pages of the text, the level keys work, any
// key without Fn ends the reading (then false).
static bool readingKeys(const char *footer)
{
    if (timerDue()) return false;            // the alarm goes first
    M5Cardputer.update();
    if (!M5Cardputer.Keyboard.isChange() || !M5Cardputer.Keyboard.isPressed()) {
        if (levelUntil && (int32_t)(levelUntil - millis()) <= 0) { levelUntil = 0; draw(); busy(footer); }
        return true;
    }
    Keyboard_Class::KeysState k = M5Cardputer.Keyboard.keysState();
    if (!k.fn) return false;
    int before = scroll;
    bool level = false;
    for (char c : k.word) {
        level |= levelKey(c);
        scroll += c == '.' ? 1 : c == ';' ? -1 : 0;
    }
    if (level || scroll != before) { draw(); busy(footer); }
    return true;
}

static bool readingWait(int blocks)          // until fewer than `blocks` are queued
{
    while (M5.Speaker.isPlaying(0) >= blocks) {
        delay(5);
        if (!readingKeys(READING)) return false;
    }
    return true;
}

static void readingStop()
{
    const int from = M5.Speaker.getVolume();
    for (int i = 15; i >= 0; i--) { M5.Speaker.setVolume(from * i / 16); delay(6); }   // a hard stop would click
    M5.Speaker.stop(0);
}

// playRaw() only queues a pointer, so a block must stay untouched until it was played: one buffer
// plays, one waits in the queue, the third is filled from the card.
static int16_t play[3][2048];
static uint8_t packed[1024];                 // one compressed block

// Plays a 16 kHz mono WAV from the card, block by block, through the speaker.
static void playWavFile(const String &path)
{
    File f = SD.open(path, FILE_READ);
    if (!f) { speakerNote = "ohne Ton"; return; }
    size_t block = wavOpen(f);
    if (block > sizeof packed) { speakerNote = "Ton: Format"; return; }
    int b = 0;
    speakerNote = "Ton: kein Lautsprecher";
    if (!speakerOn()) return;
    bool complete = true;
    while (complete) {
        size_t n = block ? ima_decode_block(packed, f.read(packed, block), play[b], 2048)
                         : f.read((uint8_t *)play[b], sizeof play[b]) / 2;
        if (n == 0) break;
        complete = readingWait(2);
        if (complete) M5.Speaker.playRaw(play[b], n, wavRate, wavStereo, 1, 0, false);
        b = (b + 1) % 3;
    }
    if (!complete || !readingWait(1)) { readingStop(); complete = false; }
    speakerOff();
    f.close();
    speakerNote = !complete ? "Ton gestoppt" : volumeLevel ? "Ton gespielt" : "Ton aus, Fn+= lauter";
}

// The alarm of the next timer: loud, until a key is pressed, at most two minutes. The beeps swell
// and fade within 10 ms, so the speaker does not click.
static void ringTimer()
{
    const TimerEntry t = timers[0];
    timers.erase(timers.begin());
    rung.push_back(t.id);
    if (rung.size() > 20) rung.erase(rung.begin());
    brightness = 2;
    screenLight();
    hintNewsUntil = 0;

    static const int LEN = 2048, RAMP = 160;                     // 128 ms, 10 ms
    for (int i = 0; i < LEN; i++) {
        float edge = min(1.0f, min(i, LEN - 1 - i) / (float)RAMP), swell = edge * edge * (3 - 2 * edge);
        play[0][i] = (int16_t)(30000 * swell * sinf(2 * (float)M_PI * 2000 * i / VOICE_RATE));
        play[1][i] = (int16_t)(30000 * swell * sinf(2 * (float)M_PI * 2600 * i / VOICE_RATE));
        play[2][i] = 0;
    }
    static const uint8_t PATTERN[] = {0, 1, 2, 0, 1, 2, 0, 1, 2, 2, 2, 2};   // which buffer; 1.5 s
    const bool sound = speakerOn();
    M5.Speaker.setVolume(255);                                   // an alarm has to be heard
    const uint32_t t0 = millis();
    bool pressed = false;
    for (int n = 0; !pressed && millis() - t0 < 120000; n++) {
        if (n % 4 == 0) {
            bool light = n / 4 % 2 == 0;
            canvas.fillSprite(col(light ? C_CYAN : C_BG));
            canvas.setTextColor(col(light ? C_BG : C_CYAN));
            canvas.setFont(&fonts::efontJA_24);
            canvas.drawCenterString("Zeit ist um", 120, 8);
            auto what = wrap(locked ? String("") : t.text, 230);  // others may see a locked device
            for (size_t i = 0; i < what.size() && i < 2; i++) canvas.drawCenterString(what[i], 120, 44 + 28 * i);
            canvas.setFont(&fonts::efontJA_12);
            canvas.drawCenterString("Taste = aus", 120, 112);
            canvas.pushSprite(&M5.Display, 0, 0);
        }
        if (sound) M5.Speaker.playRaw(play[PATTERN[n % sizeof PATTERN]], LEN, VOICE_RATE, false, 1, 0, false);
        const uint32_t block = millis();
        do {
            delay(5);
            M5Cardputer.update();
            pressed = M5Cardputer.Keyboard.isChange() && M5Cardputer.Keyboard.isPressed();
        } while (!pressed && (sound ? M5.Speaker.isPlaying(0) >= 2 : millis() - block < 128));
    }
    if (sound) {
        if (pressed) readingStop();
        speakerOff();
    }
    // The key only ends the alarm: Esc must not start a recording.
    for (uint32_t r0 = millis(); M5Cardputer.Keyboard.isPressed() && millis() - r0 < 3000; delay(5)) M5Cardputer.update();
    lastKeyMs = millis();
}

// Position of the first sample in the head of a WAV, 0 if it is not there yet.
static size_t wavData(const uint8_t *h, size_t n, size_t &block)
{
    for (size_t pos = 12; pos + 8 <= n;) {
        if (!memcmp(h + pos, "data", 4)) return pos + 8;
        uint32_t len = h[pos + 4] | h[pos + 5] << 8 | h[pos + 6] << 16 | (uint32_t)h[pos + 7] << 24;
        if (!memcmp(h + pos, "fmt ", 4) && pos + 24 <= n && h[pos + 8] == 0x11) block = h[pos + 20] | h[pos + 21] << 8;
        if (len > 1000) break;
        pos += 8 + len + (len & 1);
    }
    return 0;
}

// The server sends the sound sentence by sentence while it is still speaking the next one. It goes
// to the card as fast as it comes and is played from there, so a short stall of the network is not
// heard. If the sound runs out, silence is played: without a signal the chip loses its clock.
static void playWhileLoading(WiFiClientSecure &c, const RawAnswer &a, const String &path)
{
    static const char COMING[] = "Stimme kommt ...  Taste = Stopp";
    static const size_t AHEAD = 8192;                    // about one second before it starts
    static const int16_t silence[512] = {};              // 32 ms
    static uint8_t in[1024], head[256];
    File f = SD.open(path, "w+");
    if (!f) { speakerNote = "ohne Ton"; return; }
    BodyStream body(c, a);
    size_t got = 0, start = 0, block = 0;                // bytes on the card, first sample, block size
    uint32_t last = millis();
    auto load = [&]() {
        size_t n = body.read(in, sizeof in);
        if (!n) { if (!body.over() && millis() - last > 60000) body.giveUp(); return; }
        last = millis();
        if (got < sizeof head) memcpy(head + got, in, min(n, sizeof head - got));
        if (!f.seek(got) || f.write(in, n) != n) { body.giveUp(); return; }      // card full
        got += n;
        if (!start) start = wavData(head, min(got, sizeof head), block);
    };

    busy(COMING);
    bool stopped = false;
    while (!body.over() && !stopped && (!start || got < start + AHEAD)) {
        load();
        delay(2);
        stopped = !readingKeys(COMING);
    }
    bool good = start && block >= 4 && block <= sizeof packed && got >= start + block;
    if (!good || stopped) {
        c.stop();
        f.close();
        speakerNote = stopped ? "Ton gestoppt" : "ohne Ton";
        return;
    }

    if (!speakerOn()) {                                  // perhaps no memory beside the connection
        while (!body.over()) { load(); delay(1); }
        c.stop();
        f.close();
        playWavFile(path);
        return;
    }
    busy(READING);
    voiceTime("erster Ton");
    int b = 0, pauses = 0;
    uint32_t heap = ESP.getFreeHeap();
    for (size_t pos = start; !stopped;) {
        load();
        if (M5.Speaker.isPlaying(0) < 2 && got >= pos + block) {
            if (!f.seek(pos) || f.read(packed, block) != block) { body.giveUp(); break; }
            size_t n = ima_decode_block(packed, block, play[b], 2048);
            M5.Speaker.playRaw(play[b], n, VOICE_RATE, false, 1, 0, false);
            pos += block;
            b = (b + 1) % 3;
        } else if (body.over() && got < pos + block) break;
        else if (!M5.Speaker.isPlaying(0)) {
            M5.Speaker.playRaw(silence, 512, VOICE_RATE, false, 1, 0, false);
            pauses++;
        } else delay(2);
        stopped = !readingKeys(READING);
    }
    if (stopped || !readingWait(1)) { readingStop(); stopped = true; }
    speakerOff();
    c.stop();

    // The server did not know the length; other players need it.
    auto put32 = [&](size_t at, uint32_t v) {
        uint8_t h[4] = {(uint8_t)v, (uint8_t)(v >> 8), (uint8_t)(v >> 16), (uint8_t)(v >> 24)};
        f.seek(at);
        f.write(h, 4);
    };
    put32(4, got - 8);
    put32(start - 4, got - start);
    f.close();
    speakerNote = stopped ? "Ton gestoppt" : body.broken() ? "Ton unvollständig" : volumeLevel ? "Ton gespielt" : "Ton aus, Fn+= lauter";
    voiceTimes += ", Pausen " + String(pauses * 32) + " ms, frei " + String(heap / 1024) + " KB";
}

// Saves a text file with question and answer next to the audio.
static void saveText(const String &stamp, const String &frage, const String &antwort)
{
    File t = SD.open("/antworten/" + stamp + ".txt", FILE_WRITE);
    if (!t) return;
    t.print("Frage: "); t.println(frage);
    t.println();
    t.print("Antwort: "); t.println(antwort);
    t.println();
    t.print("Zeiten: "); t.println(voiceTimes);
    t.close();
    Serial.println("Zeiten: " + voiceTimes);
}

// Sends the recording straight to the server and stores the spoken answer on the card.
// Returns the HTTP status or a negative code (see notDelivered). `spoken` is set if the answer was
// already read aloud while it was arriving.
static int voiceDirect(File &audio, const String &wavPath, String &frage, String &antwort, String &err, bool &spoken, bool &keep)
{
    WiFiClientSecure c;
    RawAnswer a;
    int code = directPost("/sprache?stimme=1&fluss=1", "application/octet-stream", &audio, "", c, a);
    if (code <= 0) return code;
    frage = urlDecode(a.frage);
    antwort = urlDecode(a.antwort);
    keep = a.keep;
    if (code == 200 && antwort.length() && a.length < 0) {   // no length: the sound is still being made
        spoken = true;
        lastQuestion = frage;
        answer = antwort;
        draw();                                           // the text is there at once
        playWhileLoading(c, a, wavPath);
        c.stop();
        return code;
    }
    if (code == 200 && antwort.length()) {
        File out = SD.open(wavPath, FILE_WRITE);
        if (out) { readBody(c, a, out); out.close(); }    // an incomplete sound is still played
    } else {                                              // an error, or no voice: short JSON
        StringOut body;
        JsonDocument d;
        if (readBody(c, a, body) && !deserializeJson(d, body.s)) {
            frage = d["frage"] | "";
            antwort = d["antwort"] | "";
            err = d["error"]["message"] | "";
            keep = d["privat"].is<bool>() && !d["privat"].as<bool>();
        }
    }
    c.stop();
    voiceTime("Laden");
    return code;
}

// Sends a file (a recording or a typed request, see spokenRequest) and reads the answer aloud.
// Returns whether the server allows to keep question and answer on the card.
static bool voiceExchange(const char *path, const String &stamp)
{
    busy("sende Frage ...");
    File audio = SD.open(path, FILE_READ);
    if (!audio) { answer = "Aufnahme nicht lesbar"; return false; }

    String frage, antwort, err;
    voiceTime("");
    bool spoken = false, keep = false;
    int code = CODE_RELAY_FIRST;
    if (!relayPreferred()) {
        code = voiceDirect(audio, OPEN_ANSWER, frage, antwort, err, spoken, keep);
        if (notDelivered(code)) voiceTime("Direkt vergeblich");
    }
    bool ok = code == 200;
    if (relayNeeded(code)) ok = relayVoice(audio, OPEN_ANSWER, frage, antwort, err, keep);
    else if (!ok && !err.length()) err = httpError(code);
    audio.close();
    if (ok && !antwort.length()) { ok = false; err = "Leere Antwort vom Server"; }
    if (!ok) {
        answer = err;
        Serial.println("Fehler: " + err + " | " + voiceTimes);
        return false;
    }

    lastQuestion = frage;
    answer = antwort;
    if (keep) saveText(stamp, frage, antwort);
    if (!spoken) {
        draw();                                       // show the answer while it is spoken
        busy(READING);
        playWavFile(OPEN_ANSWER);
    }
    if (!keep && speakerNote == "Ton gespielt") speakerNote = "privat, nicht gespeichert";
    return keep;
}

// --- separate services -----------------------------------------------------------------
// Certificates of public services are checked against the list that comes with the system, those of
// a home server against the certificate set with "terminal-zertifikat".
extern const uint8_t PUBLIC_ROOTS[] asm("_binary_x509_crt_bundle_start");
extern const uint8_t PUBLIC_ROOTS_END[] asm("_binary_x509_crt_bundle_end");

static const char *hostOf(const String &url, String &host)      // "https://name:port/path" -> "name:port"
{
    int from = url.indexOf("://");
    host = url.substring(from < 0 ? 0 : from + 3);
    int slash = host.indexOf('/');
    if (slash >= 0) host = host.substring(0, slash);
    return host.c_str();
}

static WiFiClient *serviceConnect(const Service &s, const String &host)
{
    const bool tls = s.url.startsWith("https://");
    int colon = host.indexOf(':');
    const String name = colon < 0 ? host : host.substring(0, colon);
    const int port = colon < 0 ? (tls ? 443 : 80) : host.substring(colon + 1).toInt();
    if (!tls) {
        WiFiClient *c = new WiFiClient;
        c->setTimeout(20000);
        if (c->connect(name.c_str(), port, 6000)) return c;
        delete c;
        return nullptr;
    }
    for (int own = 0; own < (rootCa.length() ? 2 : 1); own++) {
        WiFiClientSecure *c = new WiFiClientSecure;
        if (own) c->setCACert(rootCa.c_str());
        else c->setCACertBundle(PUBLIC_ROOTS, PUBLIC_ROOTS_END - PUBLIC_ROOTS);
        c->setTimeout(20000);
        if (c->connect(name.c_str(), port)) return c;
        delete c;
    }
    return nullptr;
}

// Sends `head`, the recording as plain WAV (if there is one) and `tail`; the answer's body goes to
// `out`. Returns the HTTP status or a negative code.
static int servicePost(const Service &s, const char *path, const String &type, const String &head, File *rec, const String &tail, Print &out)
{
    if (!wifiUp()) return CODE_NO_WIFI;
    String host, base = s.url;
    hostOf(s.url, host);
    int slash = base.indexOf('/', 8);
    base = slash < 0 ? String("") : base.substring(slash);
    std::unique_ptr<WiFiClient> c(serviceConnect(s, host));
    if (!c) return HTTPC_ERROR_CONNECTION_REFUSED;
    const uint32_t sound = rec ? 44 + voiceSamples * 2 : 0;
    c->print("POST " + base + path + " HTTP/1.1\r\nHost: " + host + "\r\n" +
             (s.key.length() ? "Authorization: Bearer " + s.key + "\r\n" : String("")) + "Content-Type: " + type +
             "\r\nContent-Length: " + String(head.length() + sound + tail.length()) + "\r\nConnection: close\r\n\r\n");
    bool ok = c->write((const uint8_t *)head.c_str(), head.length()) == head.length();
    if (rec && ok) {
        uint8_t h[44];
        auto put32 = [&](int at, uint32_t v) { for (int i = 0; i < 4; i++) h[at + i] = v >> (8 * i); };
        memcpy(h, "RIFF", 4); put32(4, sound - 8);
        memcpy(h + 8, "WAVEfmt ", 8); put32(16, 16);
        put32(20, 1 | 1 << 16);                          // PCM, mono
        put32(24, VOICE_RATE); put32(28, VOICE_RATE * 2);
        put32(32, 2 | 16 << 16);                         // bytes per sample, bits
        memcpy(h + 36, "data", 4); put32(40, sound - 44);
        ok = c->write(h, 44) == 44;
        rec->seek(WAV_HEAD);
        // The microphone is done and the speaker not started, so their buffers are free.
        for (uint32_t left = voiceSamples; ok && left > 0;) {
            size_t n = ima_decode_block(packed, rec->read(packed, IMA_BLOCK), play[0], 2048);
            n = min((uint32_t)n, left);
            ok = n && c->write((const uint8_t *)play[0], n * 2) == n * 2;
            left -= n;
        }
    }
    ok = ok && (!tail.length() || c->write((const uint8_t *)tail.c_str(), tail.length()) == tail.length());
    if (!ok) { c->stop(); return HTTPC_ERROR_SEND_PAYLOAD_FAILED; }
    uint32_t t = millis();
    for (uint32_t shown = 0; c->available() <= 0; delay(20)) {
        if (!c->connected()) return HTTPC_ERROR_CONNECTION_LOST;
        if (millis() - t > 150000) { c->stop(); return HTTPC_ERROR_READ_TIMEOUT; }
        if (millis() - shown > 1000) { shown = millis(); showWaiting(t); }
    }
    RawAnswer a;
    bool complete = readHead(*c, a);
    int code = a.code;
    if (complete && code != 200) {                       // the reason, shown by serviceError()
        StringOut why;
        readBody(*c, a, why);
        JsonDocument d;
        serviceReason = "";
        if (!deserializeJson(d, why.s)) serviceReason = d["error"]["message"].is<const char *>() ? d["error"]["message"].as<String>()
                                                      : d["error"].is<const char *>() ? d["error"].as<String>() : String("");
    } else complete = complete && readBody(*c, a, out);
    c->stop();
    return !complete ? CODE_INCOMPLETE : code;
}

static String serviceError(const char *what, int code)
{
    String w = String(what) + ": ";
    if (code == CODE_NO_WIFI) return httpError(code);
    if (code == CODE_INCOMPLETE) return w + "Antwort kam unvollständig an";
    if (code == HTTPC_ERROR_READ_TIMEOUT) return w + "keine Antwort in 150 s";
    if (code < 0) return w + "nicht erreichbar (" + String(code) + ")";
    if (code == 401 || code == 403) return w + "Schlüssel fehlt oder ist falsch";
    if (code == 404) return w + "Adresse oder Modell gibt es dort nicht" + (serviceReason.length() ? ". " + serviceReason.substring(0, 160) : String(""));
    return w + "Fehler " + String(code) + (serviceReason.length() ? ". " + serviceReason.substring(0, 160) : String(""));
}

static bool aiAnswer(const String &question, String &text, String &err)
{
    JsonDocument d;
    if (ai.model.length()) d["model"] = ai.model;
    d["messages"][0]["role"] = "system";
    d["messages"][0]["content"] = aiPrompt.length() ? aiPrompt
        : String("Du antwortest auf einem sehr kleinen Bildschirm. Antworte in der Sprache der Frage, kurz und in einfachen Sätzen, ohne Formatierung.");
    d["messages"][1]["role"] = "user";
    d["messages"][1]["content"] = question;
    d["stream"] = false;
    String body;
    serializeJson(d, body);
    StringOut reply;
    int code = servicePost(ai, "/chat/completions", "application/json", body, nullptr, "", reply);
    if (code != 200) { err = serviceError("KI", code); return false; }
    JsonDocument filter, r;
    filter["choices"][0]["message"]["content"] = true;
    if (deserializeJson(r, reply.s, DeserializationOption::Filter(filter))) { err = "KI: Antwort unlesbar"; return false; }
    text = r["choices"][0]["message"]["content"] | "";
    int thought = text.lastIndexOf("</think>");          // some models write down their thoughts first
    if (thought >= 0) text = text.substring(thought + 8);
    text.trim();
    if (!text.length()) { err = "KI: leere Antwort"; return false; }
    return true;
}

static bool understand(const char *path, String &text, String &err)
{
    if (!hearing.url.length()) { err = "Keine Spracherkennung eingestellt (terminal-erkennung)"; return false; }
    File rec = SD.open(path, FILE_READ);
    if (!rec) { err = "Aufnahme nicht lesbar"; return false; }
    const String line = "----mnemo" + String(esp_random(), HEX) + String(esp_random(), HEX);
    auto field = [&](const char *name, const String &value) {
        return "--" + line + "\r\nContent-Disposition: form-data; name=\"" + name + "\"\r\n\r\n" + value + "\r\n";
    };
    String head;
    if (hearing.model.length()) head += field("model", hearing.model);
    if (askLanguage.length()) head += field("language", askLanguage);
    head += field("response_format", "json");
    head += "--" + line + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"frage.wav\"\r\nContent-Type: audio/wav\r\n\r\n";
    StringOut reply;
    int code = servicePost(hearing, "/audio/transcriptions", "multipart/form-data; boundary=" + line, head, &rec, "\r\n--" + line + "--\r\n", reply);
    rec.close();
    if (code != 200) { err = serviceError("Erkennung", code); return false; }
    JsonDocument r;
    if (deserializeJson(r, reply.s)) { err = "Erkennung: Antwort unlesbar"; return false; }
    text = r["text"] | "";
    text.trim();
    if (!text.length()) { err = "Nichts verstanden"; return false; }
    return true;
}

// Reads `answer` aloud. Problems go to the small note, the text stays on the screen.
static void speakAnswer()
{
    if (!speech.url.length() || !sdOk || !answer.length()) return;
    String text = answer;
    if (text.length() > 3500) {                          // services stop at about 4000 characters
        int end = text.lastIndexOf(". ", 3500);
        text = text.substring(0, end > 1000 ? end + 1 : 3500);
    }
    JsonDocument d;
    if (speech.model.length()) d["model"] = speech.model;
    if (speechVoice.length()) d["voice"] = speechVoice;
    d["input"] = text;
    d["response_format"] = "wav";
    String body;
    serializeJson(d, body);
    File out = SD.open(OPEN_ANSWER, FILE_WRITE);
    if (!out) { speakerNote = "ohne Ton"; return; }
    busy("lade Stimme ...");
    int code = servicePost(speech, "/audio/speech", "application/json", body, nullptr, "", out);
    out.close();
    if (code != 200) { speakerNote = "Stimme: Fehler " + String(code); Serial.println(serviceError("Stimme", code)); return; }
    draw();
    busy(READING);
    playWavFile(OPEN_ANSWER);
}

static void ownVoiceQuestion(const char *path)
{
    busy("sende Frage ...");
    String text, err;
    if (!understand(path, text, err)) { answer = err; return; }
    ask(text);
    draw();                                              // the text is there while the voice is made
    speakAnswer();
}

static void voiceAsk(const char *path, const String &stamp)
{
    if (ownServices()) {
        ownVoiceQuestion(path);
        if (!dropOpen()) speakerNote = "Karte: Löschen ging nicht";
        return;
    }
    if (voiceExchange(path, stamp)) {
        keepAs(OPEN_REC, "/aufnahmen/" + stamp + ".wav");
        keepAs(OPEN_ANSWER, "/antworten/" + stamp + ".wav");
    }
    if (!dropOpen()) speakerNote = "Karte: Löschen ging nicht";
}

static void voiceSend()
{
    talking = false;
    if (!voiceFile) return;
    recFinish();
    uint8_t h[WAV_HEAD];
    wavHeader(h, voiceSamples, recBytes);
    voiceFile.write(WAV_MARK, sizeof WAV_MARK);
    voiceFile.seek(0);
    voiceFile.write(h, WAV_HEAD);
    voiceFile.close();
    lastQuestion = "(Sprachfrage)";                   // replaced by the transcript, stays on an error
    speakerNote = "";
    scroll = 0;
    if (voiceSamples < VOICE_RATE / 2) { answer = "Zu kurz - länger halten"; dropOpen(); return; }
    voiceAsk(OPEN_REC, voiceStamp);
}

// "Lies mir ... vor", "Sag ...", "Sprich ...": a typed request that is to be heard, not only read.
static bool wantsSpeech(const String &text)
{
    String word;
    bool first = true;
    for (size_t i = 0; i <= text.length(); i++) {
        char c = i < text.length() ? tolower(text[i]) : ' ';
        if (isalnum((unsigned char)c) || (c & 0x80)) { word += c; continue; }
        if (!word.length()) continue;
        if (word == "vorlesen" || word == "vorzulesen") return true;
        if (first && (word == "lies" || word == "lese" || word == "les" || word == "sag" || word == "sage" ||
                      word == "sprich" || word == "spreche")) return true;
        String own = deviceName;
        own.toLowerCase();
        first = first && (word == own || word == "bitte" || word == "mnemo" || word == "nemo" || word == "hey");
        word = "";
    }
    return false;
}

// Sends a typed request the way a recording goes, so the answer comes back as sound. Instead of a
// WAV the file holds "mnmoTEXT", the text and WAV_MARK; the server then skips the speech recognition.
// False when the card cannot be used: then the answer is only shown.
static bool spokenRequest(const String &text)
{
    if (!sdOk) return false;
    if (ownServices()) {                         // no recognition needed, only the voice
        if (!speech.url.length()) return false;
        ask(text);
        draw();
        speakAnswer();
        dropOpen();
        return true;
    }
    File f = SD.open(OPEN_TEXT, FILE_WRITE);
    if (!f) return false;
    size_t n = f.write((const uint8_t *)"mnmoTEXT", 8);
    n += f.write((const uint8_t *)text.c_str(), text.length());
    n += f.write(WAV_MARK, sizeof WAV_MARK);
    f.close();
    bool ok = n == 8 + text.length() + sizeof WAV_MARK;
    if (ok) {
        lastQuestion = text;
        speakerNote = "";
        scroll = 0;
        voiceAsk(OPEN_TEXT, String(millis()));
    }
    dropOpen();
    return ok;
}

// Stores both networks and connects once.
static void loadNetworks()
{
    int n = prefs.getInt("wn", -1);
    if (n < 0) {   // older firmware: two fixed networks, home and hotspot
        if (prefs.getString("ssid", "").length()) nets.push_back({prefs.getString("ssid", ""), prefs.getString("pass", "")});
        if (prefs.getString("ssid2", "").length()) nets.push_back({prefs.getString("ssid2", ""), prefs.getString("pass2", "")});
        prefNet = (prefs.getInt("pref", 0) == 1 && nets.size() > 1) ? 1 : 0;
        return;
    }
    for (int i = 0; i < n && i < MAX_WIFI; i++)
        nets.push_back({prefs.getString(("ws" + String(i)).c_str(), ""), prefs.getString(("wp" + String(i)).c_str(), "")});
    prefNet = prefs.getInt("prefi", 0);
    if (prefNet < 0 || prefNet >= (int)nets.size()) prefNet = 0;
}

static void saveNetworks()
{
    prefs.putInt("wn", nets.size());
    for (int i = 0; i < MAX_WIFI; i++) {
        String ws = "ws" + String(i), wp = "wp" + String(i);
        if (i < (int)nets.size()) {
            prefs.putString(ws.c_str(), nets[i].ssid);
            prefs.putString(wp.c_str(), nets[i].pass);
        } else {
            prefs.remove(ws.c_str());
            prefs.remove(wp.c_str());
        }
    }
    prefs.putInt("prefi", prefNet);
    wifiGood = -1;
    wifiReset();                     // the loop connects again
}

// --- drawing -----------------------------------------------------------------

static void drawHeader()
{
    canvas.fillRect(0, 0, 240, 17, col(C_BG));
    canvas.setFont(&fonts::efontJA_10);
    int x = 4;
    for (int i = 0; i < P_COUNT && !locked; i++) {
        if (i == P_LISTE && !serverSet()) continue;
        canvas.setTextColor(col(i == page ? C_VIOLET : C_MUTED));
        canvas.drawString(PAGE_NAMES[i], x, 3);
        if (i == page) canvas.fillRect(x, 14, canvas.textWidth(PAGE_NAMES[i]), 2, col(C_VIOLET));
        x += canvas.textWidth(PAGE_NAMES[i]) + 6;
    }
    struct tm t;
    char b[24];
    int bat = M5Cardputer.Power.getBatteryLevel();
    const char *percent = hintCount && bat > 99 ? "" : "%";       // room for the number of notices
    // In its last hour the next timer takes the place of the clock.
    bool timer = timers.size() && timerLeftMs(timers[0]) < 3600000;
    if (timer) snprintf(b, sizeof b, "%s %d%s", timerLeft(timers[0]).c_str(), bat, percent);
    else if (getLocalTime(&t, 0)) snprintf(b, sizeof b, "%02d:%02d %d%s", t.tm_hour, t.tm_min, bat, percent);
    else snprintf(b, sizeof b, "%d%%", bat);
    canvas.setTextColor(col(bat >= 0 && bat < 15 ? C_CRIT : timer ? C_CYAN : C_FG));
    canvas.drawRightString(b, 236, 3);
    if (hintCount) {
        canvas.fillRoundRect(180, 2, 9, 12, 3, col(C_CYAN));
        canvas.setTextColor(col(C_BG));
        canvas.drawString(hintCount > 9 ? String("+") : String(hintCount), 182, 3);
    }
    canvas.drawFastHLine(0, 17, 240, col(C_LINE));
}

// Input line at the bottom, with a cursor; shows a hint when empty.
static void drawInput(const char *hint, bool secret = false)
{
    canvas.drawFastHLine(0, 116, 240, col(C_LINE));
    canvas.setFont(&fonts::efontJA_12);
    String shown = secret ? String(std::string(input.length(), '*').c_str()) : input;
    while (canvas.textWidth("> " + shown + "_") > 232 && shown.length()) shown.remove(0, 1);
    if (!input.length()) {
        canvas.setTextColor(col(C_MUTED));
        canvas.drawString(String("> ") + hint, 4, 120);
    } else {
        canvas.setTextColor(col(C_CYAN));
        canvas.drawString("> " + shown + "_", 4, 120);
    }
}

static void drawBar(int x, int y, int w, float pct, uint32_t c)
{
    canvas.fillRoundRect(x, y, w, 5, 2, col(C_LINE));
    if (pct > 0) canvas.fillRoundRect(x, y, (int)(w * min(pct, 100.0f) / 100), 5, 2, col(c));
}

static String waitText(const char *loading)   // what the page is waiting for
{
    if (WiFi.status() == WL_CONNECTED) return loading;
    return nets.size() ? "verbinde WLAN ..." : "Kein WLAN (Seite SETUP)";
}

static void drawStatus()
{
    const int rows = 6, count = stats.valid ? stats.more.size() : 0;
    scroll = constrain(scroll, 0, count ? max(1, count - rows + 1) : 0);
    if (count) {
        canvas.setFont(&fonts::efontJA_10);
        canvas.setTextColor(col(C_MUTED));
        canvas.drawRightString(scroll ? "Fn+; hoch  Fn+. runter" : "Fn+. mehr Werte", 236, 122);
    }
    if (scroll) {
        canvas.setFont(&fonts::efontJA_12);
        for (int r = 0; r < rows && scroll - 1 + r < count; r++) {
            auto &line = stats.more[scroll - 1 + r];
            canvas.setTextColor(col(C_MUTED));
            canvas.drawString(line.first, 8, 24 + r * 16);
            canvas.setTextColor(col(C_FG));
            canvas.drawString(wrap(line.second, 160)[0], 74, 24 + r * 16);
        }
        return;
    }
    struct tm t;
    canvas.setFont(&fonts::efontJA_24);
    canvas.setTextColor(col(C_FG));
    char b[48];
    static const char *wd[] = {"So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"};
    if (getLocalTime(&t, 0)) {
        snprintf(b, sizeof b, "%02d:%02d", t.tm_hour, t.tm_min);
        canvas.drawString(b, 8, 24);
        canvas.setFont(&fonts::efontJA_12);
        canvas.setTextColor(col(C_MUTED));
        snprintf(b, sizeof b, "%s %d.%d.%d", wd[t.tm_wday], t.tm_mday, t.tm_mon + 1, t.tm_year + 1900);
        canvas.drawString(b, 88, 32);
    } else {
        canvas.drawString("--:--", 8, 24);
    }

    canvas.setFont(&fonts::efontJA_12);
    int y = 56;
    if (!serverSet()) {                          // separate services: which ones are set
        const struct { const char *name; const Service &s; } LIST[] = {{"KI", ai}, {"Erkennung", hearing}, {"Stimme", speech}};
        for (auto &e : LIST) {
            String host = "nicht eingestellt";
            if (e.s.url.length()) hostOf(e.s.url, host);
            canvas.fillCircle(12, y + 6, 4, col(e.s.url.length() ? C_CYAN : C_LINE));
            canvas.setTextColor(col(C_MUTED));
            canvas.drawString(e.name, 22, y);
            canvas.setTextColor(col(e.s.url.length() ? C_FG : C_MUTED));
            canvas.drawString(wrap(host, 150)[0], 86, y);
            y += 18;
        }
        return;
    }
    if (!stats.valid) {
        canvas.setTextColor(col(stats.error.length() ? C_CRIT : C_MUTED));
        canvas.drawString(stats.error.length() ? stats.error : waitText("lade Server-Daten ..."), 8, y);
        return;
    }
    bool ok = stats.healthy >= stats.containers;
    canvas.fillCircle(12, y + 6, 4, col(ok ? C_CYAN : C_CRIT));
    canvas.setTextColor(col(C_VIOLET));
    String title = showName();
    title.toUpperCase();
    canvas.drawString(stats.error.length() ? String("") : title, 22, y);
    canvas.setTextColor(col(C_MUTED));
    uint32_t age = (millis() - stats.fetchedMs) / 1000;
    snprintf(b, sizeof b, "vor %lus", (unsigned long)age);
    canvas.drawRightString(stats.error.length() ? stats.error : String(b), 236, y);

    y += 18;
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString("CPU", 8, y);
    drawBar(44, y + 5, 100, stats.cpu, C_CYAN);
    canvas.setTextColor(col(stats.temp >= 85 ? C_WARN : C_FG));
    snprintf(b, sizeof b, "%.0f%%  %.0f°C", stats.cpu, stats.temp);
    canvas.drawString(b, 152, y);
    y += 16;
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString("RAM", 8, y);
    drawBar(44, y + 5, 100, stats.mem, C_VIOLET);
    canvas.setTextColor(col(C_FG));
    snprintf(b, sizeof b, "%.0f%%", stats.mem);
    canvas.drawString(b, 152, y);
    y += 16;
    canvas.setTextColor(col(ok ? C_CYAN : C_CRIT));
    snprintf(b, sizeof b, "Dienste %d/%d", stats.healthy, stats.containers);
    canvas.drawString(b, 8, y);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawRightString("Nachtschicht: " + (stats.night.length() ? stats.night : String("-")), 236, y);
}

// Scrollable text area between header and input line.
static void drawLines(const std::vector<String> &lines, int top, int bottom, uint32_t color, int x = 6)
{
    int lh = 14, rows = (bottom - top) / lh;
    int maxScroll = max(0, (int)lines.size() - rows);
    scroll = constrain(scroll, 0, maxScroll);
    canvas.setTextColor(col(color));
    for (int r = 0; r < rows && scroll + r < (int)lines.size(); r++) canvas.drawString(lines[scroll + r], x, top + r * lh);
    if (maxScroll > 0) {   // thin scroll indicator on the right
        int h = bottom - top, bh = max(8, h * rows / (int)lines.size());
        canvas.fillRect(236, top + (h - bh) * scroll / maxScroll, 2, bh, col(C_VIOLET));
    }
}

static void drawFragen()
{
    canvas.setFont(&fonts::efontJA_12);
    if (!key.length() && !ownServices()) {
        canvas.setTextColor(col(C_MUTED));
        canvas.drawString("Noch kein Dienst eingestellt:", 6, 24);
        canvas.drawString("mnemo-setup.txt auf die Karte legen", 6, 40);
        canvas.drawString("oder per USB eintragen (Anleitung).", 6, 56);
    } else if (!answer.length()) {
        canvas.setTextColor(col(C_MUTED));
        canvas.drawString("Frag " + callName() + " etwas - Enter sendet.", 6, 24);
    } else {
        std::vector<String> lines;
        for (auto &l : wrap("» " + lastQuestion, 226)) lines.push_back(l);
        size_t q = lines.size();
        for (auto &l : wrap(answer, 226)) lines.push_back(l);
        // question in violet, answer in white: draw twice with a split
        int lh = 14, top = 22, rows = (92 - top) / lh;   // note at 92, key hints at 104
        int maxScroll = max(0, (int)lines.size() - rows);
        scroll = constrain(scroll, 0, maxScroll);
        for (int r = 0; r < rows && scroll + r < (int)lines.size(); r++) {
            canvas.setTextColor(col(scroll + r < (int)q ? C_VIOLET : C_FG));
            canvas.drawString(lines[scroll + r], 6, top + r * lh);
        }
        if (maxScroll > 0) {
            int h = 92 - top, bh = max(8, h * rows / (int)lines.size());
            canvas.fillRect(236, top + (h - bh) * scroll / maxScroll, 2, bh, col(C_VIOLET));
        }
    }
    canvas.setFont(&fonts::efontJA_10);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawRightString("Fn+; hoch  Fn+. runter", 236, 104);
    canvas.drawString("Esc halten = sprechen", 4, 104);
    if (speakerNote.length()) canvas.drawRightString(speakerNote, 236, 92);
    drawInput(talking ? (micLive ? "Sprich jetzt ..." : "Moment ...") : "Frage eingeben");
}

static void drawListe()
{
    canvas.setFont(&fonts::efontJA_12);
    std::vector<String> lines;
    for (auto &s : listItems) lines.push_back("- " + s);
    if (lines.empty()) lines.push_back(listFetchedMs ? String("Die Liste ist leer.") : waitText("lade Liste ..."));
    drawLines(lines, 22, listNote.length() ? 100 : 114, C_FG);
    if (listNote.length()) {
        canvas.setTextColor(col(listNote.startsWith("Vorschlag") ? C_CYAN : C_WARN));
        canvas.drawString(listNote, 6, 101);
    }
    drawInput("Artikel vorschlagen");
}

static void drawSetup()
{
    canvas.setFont(&fonts::efontJA_12);
    char b[64];
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString("WLAN", 6, 22);
    bool up = WiFi.status() == WL_CONNECTED;
    canvas.setTextColor(col(up ? C_CYAN : C_WARN));
    String w = up ? WiFi.SSID() + "  " + WiFi.localIP().toString()
                  : (nets.size() ? String("nicht verbunden") : String("nicht eingerichtet"));
    canvas.drawString(w, 68, 22);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString(ownServices() ? "Dienste" : "Schlüssel", 6, 36);
    canvas.setTextColor(col(key.length() || ownServices() ? C_CYAN : C_WARN));
    canvas.drawString(ownServices() ? "eigene" : key.length() ? "gesetzt" : "fehlt (USB)", 68, 36);
    canvas.setTextColor(col(C_MUTED));
    snprintf(b, sizeof b, "Version %s", MNEMO_VERSION);
    canvas.drawRightString(b, 234, 36);
    canvas.drawString("Passwort", 6, 50);
    canvas.setTextColor(col(lockOn ? C_CYAN : C_WARN));
    canvas.drawString(lockOn ? "an, Taste s zum Ändern" : "aus, offen für alle! Taste s", 68, 50);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString("SD-Karte", 6, 64);
    canvas.setTextColor(col(sdOk ? C_FG : C_WARN));
    canvas.drawString(sdOk ? "Taste x leert Antworten" : "fehlt", 68, 64);

    // Saved networks, three rows at a time; '*' marks the preferred one.
    const int rows = 3;
    if (setupCursor >= (int)nets.size()) setupCursor = nets.size() ? nets.size() - 1 : 0;
    if (setupTop > setupCursor) setupTop = setupCursor;
    for (int r = 0; r < rows; r++) {
        int i = setupTop + r;
        if (i >= (int)nets.size()) break;
        int y = 79 + r * 12;
        bool sel = i == setupCursor;
        canvas.setTextColor(col(sel ? C_CYAN : C_FG));
        String line = String(sel ? "> " : "  ") + (i == prefNet ? "* " : "  ") + nets[i].ssid;
        canvas.drawString(line, 4, y);
    }
    if (!nets.size()) {
        canvas.setTextColor(col(C_MUTED));
        canvas.drawString("Noch kein WLAN. n = neues anlegen", 6, 82);
    }

    if (setupMode == 0) {
        canvas.drawFastHLine(0, 116, 240, col(C_LINE));
        canvas.setTextColor(col(C_MUTED));
        canvas.setFont(&fonts::efontJA_10);
        if (setupNote.length()) canvas.setTextColor(col(C_CYAN));
        canvas.drawString(setupNote.length() ? setupNote : String("WLAN: Enter ändern  n neu  d weg  p Vorzug"), 4, 120);
    } else {
        static const char *prompts[] = {"", "Netzname", "WLAN-Passwort", "bisheriges Passwort", "neues Passwort, leer = aus", "alle Antworten löschen? ja"};
        drawInput(prompts[setupMode], setupMode == 2 || setupMode == 3);
    }
}

// All keys that work on more than one page; the ones for Wi-Fi and password are on SETUP itself.
static void drawTasten()
{
    static const char *KEYS[][2] = {
        {"Tab", "nächste Seite"}, {"Fn+Tab", "vorige Seite"}, {"Esc halten", "auf FRAGEN: sprechen"},
        {"Fn+; Fn+.", "blättern, STATUS: mehr"},
        {"Fn+- Fn+=", "leiser, lauter"}, {"Fn+, Fn+/", "dunkler, heller"}, {"jede Taste", "stoppt das Vorlesen"}, {"Fn+L", "sperren"},
        {"Fn+M", "Meldungen öffnen"}, {"Fn+T", "Ton-Test gegen Knacken"}, {"Fn+R", "Neustart"}, {"Enter", "Eingabe absenden"}, {"Del", "Zeichen löschen"},
        {"Projekt", "github.com/Mark3rr/"}, {"", "mnemosyneum"}};
    canvas.setFont(&fonts::efontJA_12);
    std::vector<String> effects;
    for (auto &k : KEYS) effects.push_back(k[1]);
    drawLines(effects, 22, 114, C_FG, 90);
    canvas.setTextColor(col(C_CYAN));
    for (int r = 0; r < 6 && scroll + r < (int)effects.size(); r++) canvas.drawString(KEYS[scroll + r][0], 6, 22 + r * 14);
    canvas.drawFastHLine(0, 116, 240, col(C_LINE));
    canvas.setFont(&fonts::efontJA_10);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString(deviceName.length() ? "Fn+. zeigt mehr   basiert auf Mnemosyneum" : "Fn+. zeigt mehr", 4, 120);
}

static void drawLock()
{
    canvas.setFont(&fonts::efontJA_12);
    canvas.setTextColor(col(C_VIOLET));
    canvas.drawCenterString(showName(), 120, 44);
    int wait = lockWaitS();
    canvas.setTextColor(col(wait || lockNote.length() ? C_WARN : C_MUTED));
    canvas.drawCenterString(wait ? "Zu viele Versuche, noch " + String(wait) + " s"
                                 : lockNote.length() ? lockNote : String("Gesperrt"), 120, 66);
    drawInput("Passwort eingeben", true);
}

// The Mnemosyneum logo as small colour blocks, one per character: denser character = brighter.
// Colours as in the app icon: the frame and the M each run from cyan (top left) to violet (bottom
// right), the three nodes (drawn with @) have one colour each. `percent` dims it for the background.
static M5Canvas ownLogo;                         // /logo.png from the card, small: there is little RAM
static bool ownLogoSet = false;
static const int LOGO_W = 120, LOGO_H = 100;

static void loadLogo()
{
    if (!sdOk || !SD.exists("/logo.png")) return;
    File f = SD.open("/logo.png", FILE_READ);
    size_t n = f ? f.size() : 0;
    if (n < 8 || n > 40000) { setupNote = "logo.png: höchstens 40 KB"; return; }
    std::vector<uint8_t> png(n);
    n = f.read(png.data(), n);
    f.close();
    ownLogo.setColorDepth(8);
    if (!ownLogo.createSprite(LOGO_W, LOGO_H)) return;
    ownLogo.fillSprite(0);
    ownLogoSet = ownLogo.drawPng(png.data(), n, 0, 0, LOGO_W, LOGO_H, 0, 0, 0.0f, 0.0f, middle_center);   // 0 = fit
    ownLogo.releasePngMemory();                  // the decoder would keep about 45 KB
    if (!ownLogoSet) { ownLogo.deleteSprite(); setupNote = "logo.png nicht lesbar"; }
}

static void drawLogo(int percent)
{
    if (ownLogoSet) {
        for (int y = 0; y < LOGO_H; y++)
            for (int x = 0; x < LOGO_W; x++) {
                auto c = ownLogo.readPixelRGB(x, y);
                if (c.r | c.g | c.b)
                    canvas.drawPixel(120 - LOGO_W / 2 + x, 67 - LOGO_H / 2 + y,
                                     col((uint32_t)(c.r * percent / 100) << 16 | (c.g * percent / 100) << 8 | c.b * percent / 100));
            }
        return;
    }
    const int centreY = 67, rowHeight = 4;
    // Centred by its real bounding box, not by its padded text width.
    static int minx = 999, maxx = -1, miny = 999, maxy = -1;
    if (maxx < 0)
        for (int y = 0; y < LOGO_ROW_COUNT; y++)
            for (int x = 0; LOGO_ROWS[y][x]; x++)
                if (LOGO_ROWS[y][x] != ' ') { minx = min(minx, x); maxx = max(maxx, x); miny = min(miny, y); maxy = max(maxy, y); }
    const int cw = 3, w = (maxx - minx + 1) * cw, h = (maxy - miny + 1) * rowHeight;
    static const char *ramp = " .:-=+*#%@&";
    for (int y = miny; y <= maxy; y++)
        for (int x = 0; LOGO_ROWS[y][x]; x++) {
            char c = LOGO_ROWS[y][x];
            if (c == ' ') continue;
            const char *hit = strchr(ramp, c);
            int dim = min(255, 46 + (hit ? (int)(hit - ramp) : 5) * 24) * percent / 100;
            int px = (x - minx) * cw, py = (y - miny) * rowHeight, k = (px + py) * 255 / (w + h);
            if (c == '@') k = y < 8 ? 0 : x < 20 ? 140 : 255;
            else if (x >= 13 && x <= 34 && y >= 7 && y <= 15) k = constrain(((x - 13) * 12 + (y - 7) * 20) * 255 / 420, 0, 255);   // the M
            uint32_t r = (30 + 120 * k / 255) * dim / 255, g = (205 - 130 * k / 255) * dim / 255, bl = 255 * dim / 255;
            canvas.fillRect(120 - w / 2 + px, centreY - h / 2 + py, cw - 1, rowHeight - 1, col(r << 16 | g << 8 | bl));
        }
}

static void drawHints()
{
    canvas.setFont(&fonts::efontJA_12);
    std::vector<String> lines;
    for (auto &t : timers) lines.push_back(wrap("Noch " + timerLeft(t) + "  " + t.text, 226)[0]);
    for (size_t i = 0; i < hints.size(); i++) for (auto &l : wrap(String((int)i + 1) + " " + hints[i], 226)) lines.push_back(l);
    if (hintCount > (int)hints.size()) lines.push_back("und " + String(hintCount - (int)hints.size()) + " weitere");
    if (lines.empty()) lines.push_back("Keine Meldungen.");
    drawLines(lines, 22, 114, C_FG);
    canvas.drawFastHLine(0, 116, 240, col(C_LINE));
    canvas.setFont(&fonts::efontJA_10);
    canvas.setTextColor(col(C_MUTED));
    canvas.drawString(hints.size() ? "Zahl = entfernen   Del = alle   Tab = zurück" : "Taste = zurück", 4, 120);
}

static void draw()
{
    canvas.fillSprite(col(C_BG));
    drawLogo(LOGO_BEHIND_TEXT);
    drawHeader();
    if (locked) drawLock();
    else if (hintsOpen) drawHints();
    else switch (page) {
    case P_STATUS: drawStatus(); break;
    case P_FRAGEN: drawFragen(); break;
    case P_LISTE: drawListe(); break;
    case P_SETUP: drawSetup(); break;
    case P_TASTEN: drawTasten(); break;
    }
    if (hintNewsUntil && (int32_t)(hintNewsUntil - millis()) > 0 && hints.size() && !locked && !hintsOpen && !talking && !input.length()) {
        canvas.fillRect(0, 117, 240, 18, col(C_BG));
        canvas.setFont(&fonts::efontJA_10);
        canvas.setTextColor(col(C_CYAN));
        canvas.drawString(wrap("Neu, Fn+M öffnet: " + hints[0].substring(2), 232)[0], 4, 120);
    }
    if (levelUntil && (int32_t)(levelUntil - millis()) > 0) drawLevel();
    else levelUntil = 0;
    canvas.pushSprite(&M5.Display, 0, 0);
}


// --- keyboard ----------------------------------------------------------------

static void importSetupFile();

// After a question about a timer the device has to know it at once, not two minutes later.
static void askedForTimer()
{
    String q = lastQuestion;
    q.toLowerCase();
    if (q.indexOf("timer") >= 0 || q.indexOf("weck") >= 0) hintsSoon = 4;
}

static void submit()
{
    String text = input;
    text.trim();
    input = "";
    if (locked) {
        if (!text.length()) return;
        busy("prüfe ...");
        if (!lockCheck(text)) { lockNote = "Falsches Passwort"; return; }
        locked = false;
        pageSinceMs = millis();
        importSetupFile();
        return;
    }
    if (page == P_FRAGEN && text.length()) {
        if (!wantsSpeech(text) || !spokenRequest(text)) {
            busy((callName() + " denkt nach ...").c_str());
            ask(text);
        }
        askedForTimer();
        lastKeyMs = millis();                       // waiting for an answer is not idling
    } else if (page == P_LISTE && text.length()) {
        busy("sende Vorschlag ...");
        proposeItem(text);
        fetchList();
    } else if (page == P_SETUP) {
        if (setupMode == 0) {                       // Enter on the list: edit the selected one
            if (nets.size()) { editIndex = setupCursor; editName = ""; setupMode = 1; }
            else { editIndex = -1; editName = ""; setupMode = 1; }
        } else if (setupMode == 1) {                // name stage
            if (!text.length() && editIndex < 0) { setupMode = 0; return; }
            editName = text.length() ? text : nets[editIndex].ssid;
            setupMode = 2;
        } else if (setupMode == 3) {                // current device password
            bool ok = !lockWaitS() && lockCheck(text);
            setupMode = ok ? 4 : 0;
            if (!ok) setupNote = lockWaitS() ? "Zu viele Versuche, noch " + String(lockWaitS()) + " s" : String("Falsches Passwort");
        } else if (setupMode == 4) {                // new device password, visible while typing
            if (!lockSet(text)) { setupNote = "Mindestens " + String((int)LOCK_MIN_LEN) + " Zeichen"; setupMode = 0; return; }
            setupMode = 0;
            setupNote = lockOn ? "Passwort gespeichert, sperren mit Fn+L" : "Passwort ausgeschaltet";
        } else if (setupMode == 5) {                // recordings and answers on the card
            setupMode = 0;
            text.toLowerCase();
            setupNote = text == "ja" ? String(deleteKept()) + " Dateien gelöscht" : String("Nichts gelöscht");
        } else {                                    // password stage: store and connect
            String pw = text.length() ? text : (editIndex >= 0 ? nets[editIndex].pass : String(""));
            if (editIndex < 0) {
                if ((int)nets.size() >= MAX_WIFI) { setupMode = 0; return; }
                nets.push_back({editName, pw});
                setupCursor = nets.size() - 1;
            } else {
                nets[editIndex] = {editName, pw};
            }
            setupMode = 0;
            saveNetworks();
        }
    } else if (page == P_STATUS) {
        if (!serverSet()) return;
        busy("aktualisiere ...");
        fetchStats();
    }
}

static void handleKeys()
{
    if (!M5Cardputer.Keyboard.isChange() || !M5Cardputer.Keyboard.isPressed()) return;
    lastKeyMs = millis();
    if (brightness < 2) {   // first key only wakes the screen
        brightness = 2;
        screenLight();
        return;
    }
    Keyboard_Class::KeysState k = M5Cardputer.Keyboard.keysState();
    setupNote = "";
    if (k.fn && k.word.size() == 1 && levelKey(k.word[0])) return;     // on every page, also locked
    if (locked && (k.tab || k.fn || lockWaitS())) return;   // only typing, Del and Enter
    bool toggle = k.fn && k.word.size() == 1 && (k.word[0] == 'm' || k.word[0] == 'M');
    bool turn = k.fn && k.word.size() == 1 && (k.word[0] == ';' || k.word[0] == '.');
    if (toggle || (hintsOpen && !turn)) {            // any other key closes the list
        if (!toggle && k.fn && !k.word.size() && !k.tab) return;     // Fn alone, more follows
        bool digit = !k.fn && k.word.size() == 1 && k.word[0] >= '1' && k.word[0] <= '9';
        if (hintsOpen && hints.size() && (digit || k.del)) {
            removeHint(k.del ? -1 : k.word[0] - '1');
            scroll = 0;
            return;
        }
        hintsOpen = !hintsOpen;
        hintNewsUntil = 0;
        scroll = 0;
        return;
    }
    if (k.tab) {
        do page = (page + (k.fn ? P_COUNT - 1 : 1)) % P_COUNT;   // Fn + Tab = back
        while (page == P_LISTE && !serverSet());          // the shopping list is on the server
        pageSinceMs = millis();
        input = "";
        scroll = 0;
        setupMode = 0;
        // Pages draw cached data at once; the loop refreshes them after drawing.
        // The list page shows the cached list at once; the loop refreshes it later.
        return;
    }
    if (k.fn) {   // the page TASTEN lists them, see drawTasten()
        for (char c : k.word) {
            if (page == P_SETUP && setupMode == 0) {
                if (c == ';' && setupCursor > 0) setupCursor--;
                if (c == '.' && setupCursor + 1 < (int)nets.size()) setupCursor++;
                if (setupCursor < setupTop) setupTop = setupCursor;
                if (setupCursor >= setupTop + 3) setupTop = setupCursor - 2;
            }
            if (c == ';') scroll--;
            if (c == '.') scroll++;
            if (c == 'r' || c == 'R') { busy("Neustart ..."); delay(300); ESP.restart(); }
            if (c == 't' || c == 'T') speakerTest();
            if (c == 'l' || c == 'L') {
                if (!lockOn) { page = P_SETUP; pageSinceMs = millis(); input = ""; setupMode = 4; }   // set one first
                lockNow();
            }
        }
        return;
    }
    if (!locked && (page == P_TASTEN || (page == P_STATUS && !k.enter))) return;     // nothing to type here
    if (k.del) {
        if (input.length()) input.remove(input.length() - 1);
        else if (page == P_SETUP && setupMode) setupMode = 0;   // empty + Del cancels an edit
        return;
    }
    if (!locked && page == P_SETUP && setupMode == 0 && k.word.size() == 1) {   // list keys
        char c = k.word[0];
        int n = nets.size();
        if (c == 'n') { editIndex = -1; editName = ""; setupMode = 1; }
        else if (c == 'd' && n) {
            nets.erase(nets.begin() + setupCursor);
            if (prefNet >= n - 1) prefNet = 0;
            if (setupCursor >= n - 1 && setupCursor > 0) setupCursor--;
            saveNetworks();
        } else if (c == 'p' && n) {
            prefNet = setupCursor;
            saveNetworks();
        } else if (c == 's') setupMode = lockOn ? 3 : 4;
        else if (c == 'x' && sdOk) setupMode = 5;
        return;
    }
    if (k.enter) { submit(); return; }
    for (char c : k.word) {
        if (!locked && page == P_FRAGEN && (c == '`' || c == '~')) continue;   // the talk key is not text
        if (input.length() < 300) input += c;
    }
    if (k.space && input.length() < 300 && !k.word.size()) input += ' ';
}

// --- configuration commands ------------------------------------------------------
// The same commands work over USB and as lines of /mnemo-setup.txt on the card. "-" as value
// removes an entry. While the device is locked only the reset is accepted.

static void loadServer()
{
    String base = prefs.getString("srv", ""), pem = prefs.getString("ca", "");
    while (base.endsWith("/")) base.remove(base.length() - 1);
    apiHome = base.length() ? base + "/v1/terminal" : String(API_HOME);
    statsUrl = base.length() ? base + "/api/stats" : String(STATS_URL);
    apiAway = base.length() ? String("") : String(API_AWAY);
    rootCa = pem.length() ? pem : String(MNEMO_ROOT_CA);
}

static void loadService(Service &s, const String &id)
{
    s.url = prefs.getString((id + "url").c_str(), "");
    s.key = prefs.getString((id + "key").c_str(), "");
    s.model = prefs.getString((id + "model").c_str(), "");
}

// "<name>" = address, "<name>-schluessel", "<name>-modell". True if the command was one of them;
// serviceBad says why it was refused.
static String serviceBad;
static bool setService(const String &cmd, String v, const char *name, Service &s, const String &id)
{
    serviceBad = "";
    const bool url = cmd == name, key = cmd == String(name) + "-schluessel";
    if (!url && !key && cmd != String(name) + "-modell") return false;
    if (url) {
        while (v.endsWith("/")) v.remove(v.length() - 1);
        if (v.length() && !v.startsWith("https://") && !v.startsWith("http://")) { serviceBad = "https://... oder http://... erwartet"; return true; }
        if (v != s.url && s.key.length()) {              // a key belongs to one service
            s.key = "";
            prefs.remove((id + "key").c_str());
        }
    }
    (url ? s.url : key ? s.key : s.model) = v;
    prefs.putString((id + (url ? "url" : key ? "key" : "model")).c_str(), v);
    return true;
}

// What is set, without any secret.
static String showSettings()
{
    auto one = [](const char *name, const Service &s) {
        return "\n" + String(name) + ": " + (s.url.length() ? s.url + (s.model.length() ? ", Modell " + s.model : String("")) +
               (s.key.length() ? ", mit Schlüssel" : ", ohne Schlüssel") : String("nicht eingestellt"));
    };
    return "Version " + String(MNEMO_VERSION) + "\nName: " + showName() +
           (deviceName.length() ? ", basiert auf Mnemosyneum, https://github.com/Mark3rr/mnemosyneum" : "") + "\nServer: " + (apiHome.length() ? apiHome : String("nicht eingestellt")) +
           (key.length() ? ", mit Schlüssel" : ", ohne Schlüssel") + "\nRelais: " + (relayConfigured() ? "eingestellt" : "nicht eingestellt") +
           "\nEigenes Zertifikat: " + (rootCa.length() ? "ja" : "nein") + one("KI", ai) + one("Erkennung", hearing) + one("Stimme", speech) +
           "\nWLANs: " + String((int)nets.size());
}

static String handleCommand(const String &line)
{
    int sp = line.indexOf(' ');
    String cmd = sp < 0 ? line : line.substring(0, sp);
    String v = sp < 0 ? String("") : line.substring(sp + 1);
    v.trim();
    if (!cmd.startsWith("terminal-")) return "";
    if (cmd == "terminal-zuruecksetzen") {           // the way out if the password is forgotten
        if (v != "ja") return cmd + ": löscht Passwort, Schlüssel und WLANs, bestätigen mit: " + cmd + " ja";
        prefs.clear();
        Serial.println(cmd + ": gelöscht, Neustart");
        delay(300);
        ESP.restart();
    }
    if (locked) return cmd + ": Gerät ist gesperrt";
    if (cmd == "terminal-info") return showSettings();
    if (!v.length()) return cmd + ": Wert fehlt";
    if (v == "-") v = "";
    if (cmd == "terminal-schluessel") { key = v; prefs.putString("key", v); listFetchedMs = 0; }
    else if (cmd == "terminal-relay") { relayUrl = v; prefs.putString("rurl", v); }
    else if (cmd == "terminal-relay-token") { relayToken = v; prefs.putString("rtoken", v); }
    else if (cmd == "terminal-relay-key") {
        std::vector<uint8_t> k;
        if (v.length() && (!b64dec(v, k) || k.size() != 32)) return cmd + ": 32 Byte base64 erwartet";
        relayKey = k;
        prefs.putString("rkey", v);
    }
    else if (cmd == "terminal-name") {
        if (v.length() > 24) return cmd + ": höchstens 24 Zeichen";
        deviceName = v;
        prefs.putString("name", v);
    }
    else if (cmd == "terminal-wlan") {               // Name|Passwort
        int bar = v.indexOf('|');
        if (bar < 1) return cmd + ": Name|Passwort erwartet";
        WifiNet w{v.substring(0, bar), v.substring(bar + 1)};
        size_t i = 0;
        while (i < nets.size() && nets[i].ssid != w.ssid) i++;
        if (i == MAX_WIFI) return cmd + ": alle Plätze belegt";
        if (i == nets.size()) nets.push_back(w); else nets[i] = w;
        saveNetworks();
    }
    else if (cmd == "terminal-server") {
        if (v.length() && !v.startsWith("https://")) return cmd + ": https://Name:Port erwartet";
        const String before = apiHome;
        prefs.putString("srv", v);
        loadServer();
        if (apiHome != before && key.length()) {         // a key belongs to one server
            key = "";
            prefs.remove("key");
            return cmd + " gespeichert, der alte Schlüssel ist gelöscht: terminal-schluessel neu eintragen";
        }
    }
    else if (cmd == "terminal-zertifikat") {         // a file on the card; the content is kept, not the file
        String pem;
        if (v.length()) {
            File f = sdOk ? SD.open(v.startsWith("/") ? v : "/" + v, FILE_READ) : File();
            if (!f) return cmd + ": Datei nicht gefunden";
            if (f.size() > 3900) return cmd + ": höchstens 3900 Byte, nur das eine Zertifikat (PEM)";
            while (f.available()) pem += (char)f.read();
            f.close();
            if (pem.indexOf("-----BEGIN CERTIFICATE-----") < 0) return cmd + ": kein Zertifikat im PEM-Format";
        }
        prefs.putString("ca", pem);
        loadServer();
    }
    else if (setService(cmd, v, "terminal-ki", ai, "a") || setService(cmd, v, "terminal-erkennung", hearing, "h") ||
             setService(cmd, v, "terminal-stimme", speech, "s")) { if (serviceBad.length()) return cmd + ": " + serviceBad; }
    else if (cmd == "terminal-stimme-name") { speechVoice = v; prefs.putString("svoice", v); }
    else if (cmd == "terminal-ki-anweisung") { aiPrompt = v; prefs.putString("aprompt", v); }
    else if (cmd == "terminal-sprache") { askLanguage = v; prefs.putString("lang", v); }
    else if (cmd == "terminal-passwort") { if (!lockSet(v)) return cmd + ": mindestens " + String((int)LOCK_MIN_LEN) + " Zeichen"; }
    else return cmd + ": unbekannt";
    return cmd + (v.length() ? " gespeichert" : " entfernt");
}

// Reads the setup file once, at start or after unlocking. It can hold keys, so it is
// overwritten before it is deleted.
static void importSetupFile()
{
    static const char *PATH = "/mnemo-setup.txt";
    if (!sdOk || !SD.exists(PATH)) return;
    File f = SD.open(PATH, FILE_READ);
    if (!f) return;
    size_t size = f.size();
    std::vector<String> keys;
    while (f.available()) {
        String line = f.readStringUntil('\n');
        line.trim();
        if (line.startsWith("#") || !line.length()) continue;    // a note
        // Keys come last: a new address deletes the old key, whatever the order in the file.
        if (line.substring(0, line.indexOf(' ')).endsWith("-schluessel")) keys.push_back(line);
        else Serial.println(handleCommand(line));
    }
    for (auto &k : keys) Serial.println(handleCommand(k));
    f.close();
    f = SD.open(PATH, "r+");
    for (size_t i = 0; f && i < size; i++) f.write(' ');
    f.close();
    SD.remove(PATH);
    setupNote = "Einrichtungsdatei übernommen";
}

static void handleSerial()
{
    static String line;
    while (Serial.available()) {
        char c = Serial.read();
        if (c != '\n' && c != '\r') { if (line.length() < 1000) line += c; continue; }
        String reply = handleCommand(line);
        if (reply.length()) Serial.println(reply);
        line = "";
    }
}

// --- splash ------------------------------------------------------------------
static const char START_SOUND[] = "/startton.wav";     // 16 bit PCM, 8 to 48 kHz, or IMA ADPCM
static const uint32_t START_SOUND_MAX_MS = 10000;

static void drawSplash(uint32_t ms)
{
    canvas.fillSprite(col(C_BG));
    drawLogo(100);                               // same size and place as behind the pages
    canvas.setFont(&fonts::efontJA_10);
    canvas.setTextColor(col(C_VIOLET));
    canvas.drawCenterString(showName(), 120, 124);
    canvas.pushSprite(&M5.Display, 0, 0);
    // The start sound from the card plays meanwhile, as loud as everything else; a key ends both.
    // No file, no sound: it can be replaced or removed without new firmware.
    File f = volumeLevel && sdOk && SD.exists(START_SOUND) ? SD.open(START_SOUND, FILE_READ) : File();
    size_t block = f ? wavOpen(f) : 0;
    bool more = f && block <= sizeof packed, sound = false, pressed = false;
    if (more) {
        chipReference = false;                   // switched on a moment ago, speakerOn() has to let it settle
        more = sound = speakerOn();
    }
    int b = 0;
    uint32_t t0 = millis();
    while (!pressed && (millis() - t0 < ms || (sound && (more || M5.Speaker.isPlaying(0))))) {
        while (more && M5.Speaker.isPlaying(0) < 2) {
            size_t n = block ? ima_decode_block(packed, f.read(packed, block), play[b], 2048)
                             : f.read((uint8_t *)play[b], sizeof play[b]) / 2;
            more = n && millis() - t0 < START_SOUND_MAX_MS;
            if (n) M5.Speaker.playRaw(play[b], n, wavRate, wavStereo, 1, 0, false);
            b = (b + 1) % 3;
        }
        M5Cardputer.update();
        pressed = M5Cardputer.Keyboard.isChange() && M5Cardputer.Keyboard.isPressed();
        delay(10);
    }
    if (f) f.close();
    if (!sound) return;
    if (pressed) readingStop();
    speakerOff();
}

// --- main --- ----------------------------------------------------------------------

void setup()
{
    auto cfg = M5.config();
    M5Cardputer.begin(cfg, true);
    Serial.begin(115200);
    // Landscape on the panel that M5Unified actually drives (M5.Display); setting it
    // through the M5Cardputer alias left the ADV in portrait (1.0.1).
    M5.Display.setRotation(1);
    M5.Display.setBrightness(160);
    // The ADV's panel is registered with a rotation offset: setRotation(1) still gave
    // 135x240 (portrait) on the device. Pick the rotation that really is landscape
    // with the same effective direction as the original Cardputer's rotation 1.
    {
        int off = M5.Display.getPanel() ? M5.Display.getPanel()->config().offset_rotation : 0;
        M5.Display.setRotation((1 - off) & 3);
        if (M5.Display.width() < M5.Display.height()) M5.Display.setRotation((M5.Display.getRotation() + 1) & 3);
        Serial.printf("display board=%d off=%d rot=%d %dx%d\n", (int)M5.getBoard(), off, M5.Display.getRotation(),
                      M5.Display.width(), M5.Display.height());
    }
    outputOff();                                 // the chip keeps its state over a restart
    libSpeaker = ChipAccess<m5::Speaker_Class>::replace(M5.Speaker, speakerSwitch);
    libMic = ChipAccess<m5::Mic_Class>::replace(M5.Mic, micSwitch);
    if (libMic) {                                // the reference voltage goes on once and stays on
        chip(0x00, 0x80);
        chip(0x0D, 0x01);
        chipReference = true;
    }
    canvas.setColorDepth(16);
    canvas.createSprite(240, 135);

    prefs.begin("mnemo", false);
    volumeLevel = constrain(prefs.getInt("volume", volumeLevel), 0, LEVEL_MAX);
    screenLevel = constrain(prefs.getInt("light", screenLevel), 1, LEVEL_MAX);
    screenLight();
    chipWay = prefs.getInt("chipway", WAY_OUTPUT);
    if (chipWay < WAY_OUTPUT || chipWay > WAY_LIBRARY) chipWay = WAY_OUTPUT;
    loadNetworks();
    key = prefs.getString("key", "");
    loadServer();
    loadService(ai, "a");
    loadService(hearing, "h");
    loadService(speech, "s");
    speechVoice = prefs.getString("svoice", "");
    aiPrompt = prefs.getString("aprompt", "");
    askLanguage = prefs.getString("lang", "");
    deviceName = prefs.getString("name", "");
    relayUrl = prefs.getString("rurl", "");
    relayToken = prefs.getString("rtoken", "");
    prefs.remove("rssid");                       // remembered routes of 1.0.40 to 1.0.44
    prefs.remove("rnet");
    String rk = prefs.getString("rkey", "");
    if (rk.length()) { if (!b64dec(rk, relayKey) || relayKey.size() != 32) relayKey.clear(); }

    if (!nets.size()) page = P_SETUP;
    sdSetup();
    lockOn = prefs.getBytesLength("pw") == 48;
    if (!lockOn) importSetupFile();              // otherwise after unlocking
    loadLogo();
    wifiStep();                                  // connects while the logo is shown
    drawSplash(2500);
    lockNow();
    if (locked) lockPenalty(prefs.getInt("pwfail", 0));
    draw();
    lastKeyMs = millis();
}

void loop()
{
    static uint32_t lastDraw = 0;
    M5Cardputer.update();
    {   // push to talk: hold the Esc key (the ` key, top left) on the question page.
        // Fn stays free for scrolling.
        static bool talkDone = false;            // one recording per key press
        bool micWanted = sdOk && page == P_FRAGEN && brightness > 0 && !locked;
        if (micWanted && !micSince) micStart();
        if (!micWanted && !talking && (micSince || micPowered)) micStop();   // saves power
        micService();
        bool talkHeld = false;
        if (M5Cardputer.Keyboard.isPressed())
            for (char c : M5Cardputer.Keyboard.keysState().word) if (c == '`' || c == '~') talkHeld = true;
        if (!talkHeld) talkDone = false;
        if (page == P_FRAGEN && brightness > 0 && !locked) {
            if (talkHeld && !talking && !talkDone) { voiceStart(); talkDone = true; }
            if (talking && talkHeld) voiceRecordChunk();
            // Released, or the maximum length is reached: send what was recorded.
            if (talking && (!talkHeld || voiceSamples >= VOICE_RATE * VOICE_MAX_S)) {
                voiceSend();
                askedForTimer();
                talkDone = true;                 // Esc may have ended the reading: release it before the next recording
                lastKeyMs = millis();            // waiting and listening is not idling
            }
        }
    }
    handleKeys();
    handleSerial();
    if (timerDue() && !talking) ringTimer();

    uint32_t now = millis();
    // Dim, then switch the backlight off; Wi-Fi off too while dark, on a phone hotspot later.
    if (brightness == 2 && now - lastKeyMs > DIM_AFTER_MS) { brightness = 1; screenLight(); }
    if (brightness == 1 && now - lastKeyMs > OFF_AFTER_MS) {
        brightness = 0;
        screenLight();
        hintsMs = 0;                             // ask at once after waking
        hintsOpen = false;
        radioKept = wifiPhone && wifiGood >= 0;
        if (!radioKept) { wifiReset(); WiFi.mode(WIFI_OFF); }
        lockNow();
    }
    if (brightness > 0) radioKept = false;
    if (radioKept && now - lastKeyMs > PHONE_KEEP_MS) {
        radioKept = false;
        wifiReset();
        WiFi.mode(WIFI_OFF);
    }
    if (radioKept) {                             // only the connection, no request
        wifiTried = 0;                           // lost: try the hotspot again, not the others
        wifiStep();
    }
    phoneAlive();

    if (brightness > 0 && now - lastDraw > 80) { draw(); lastDraw = now; }
    // Refresh after drawing, so the page shows at once with the cached data. A request blocks
    // the keyboard, so it waits until the page has been open for a moment (paging with Tab).
    bool online = brightness > 0 && wifiStep();
    // The home server may be back, or was too slow for the first probe.
    if (online && !talking && relayConfigured() && directNo != probeNo && millis() - probeMs > PROBE_AGAIN_MS) startProbe();
    if (online && !locked && millis() - pageSinceMs > PAGE_SETTLE_MS) {
        if (page == P_STATUS && serverSet() && (!stats.fetchedMs || millis() - stats.fetchedMs > STATS_EVERY_MS)) fetchStats();
        // Once per visit, then at an interval.
        if (page == P_LISTE && (listFetchedMs <= pageSinceMs || millis() - listFetchedMs > LIST_EVERY_MS)) fetchList();
        // Not while something is typed or said: a question to the server blocks the keyboard.
        bool soon = hintsSoon && (!hintsFailed || millis() - hintsMs > 4000);
        if (key.length() && !talking && (soon || (!input.length() && setupMode == 0 && millis() - lastKeyMs > 3000 &&
            (!hintsMs || (!hintsOpen && millis() - hintsMs > HINTS_EVERY_MS)))) && fetchHints()) {   // open: the numbers stay
            hintNewsUntil = millis() + 10000;
            draw();
            hintTone();
        }
    }
    delay(brightness > 0 ? 10 : 50);
}
