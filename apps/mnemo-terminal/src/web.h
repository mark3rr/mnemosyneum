// Downloads from public addresses: follows redirects, checks certificates against the list that comes
// with the system (or the one set with terminal-zertifikat). Included by main.cpp.
#pragma once

// Opens `url` and reads the head of the answer. nullptr = failed, a.code says why. `from` > 0 asks for
// the rest of a file. The key goes only to the first address, never to one it was redirected to.
static WiFiClient *webOpen(String url, String bearer, uint32_t from, RawAnswer &a)
{
    if (!wifiUp()) { a.code = CODE_NO_WIFI; return nullptr; }
    for (int hop = 0; hop < 8; hop++) {
        a = RawAnswer();
        Service s;
        s.url = url;
        String host;
        hostOf(url, host);
        crashStep("verbinden");
        std::unique_ptr<WiFiClient> c(serviceConnect(s, host));
        if (!c) { a.code = HTTPC_ERROR_CONNECTION_REFUSED; return nullptr; }
        int slash = url.indexOf('/', url.indexOf("://") + 3), hash = url.indexOf('#');
        String path = slash < 0 ? String("/") : hash > slash ? url.substring(slash, hash) : url.substring(slash);
        path.replace(" ", "%20");
        c->print("GET " + path + " HTTP/1.1\r\nHost: " + host + "\r\nUser-Agent: Mnemo-Terminal/" MNEMO_VERSION "\r\nAccept: */*\r\n" +
                 (bearer.length() ? "Authorization: Bearer " + bearer + "\r\n" : String("")) +
                 (from ? "Range: bytes=" + String(from) + "-\r\n" : String("")) + "Connection: close\r\n\r\n");
        if (!readHead(*c, a)) { c->stop(); a.code = HTTPC_ERROR_READ_TIMEOUT; return nullptr; }
        if (a.code < 300 || a.code > 399) return c.release();
        c->stop();
        if (!a.location.length()) return nullptr;
        if (a.location.startsWith("//")) url = url.substring(0, url.indexOf("//")) + a.location;
        else if (a.location.startsWith("/")) url = url.substring(0, slash < 0 ? url.length() : slash) + a.location;
        else url = a.location;
        bearer = "";
        if (!url.startsWith("https://") && !url.startsWith("http://")) { a.code = CODE_INCOMPLETE; return nullptr; }
    }
    a.code = CODE_INCOMPLETE;                    // goes round in circles
    return nullptr;
}

static String webError(int code)
{
    if (code == CODE_NO_WIFI) return httpError(code);
    if (code == CODE_INCOMPLETE) return "Unvollständig geladen";
    if (code < 0) return "Nicht erreichbar (" + String(code) + ", frei " + String((int)(ESP.getFreeHeap() / 1024)) + " KB)";
    return code == 404 ? String("Gibt es dort nicht mehr (404)") : "Fehler " + String(code);
}

static String urlEncode(const String &s)
{
    String out;
    char b[4];
    for (size_t i = 0; i < s.length(); i++) {
        uint8_t c = s[i];
        if (isalnum(c) || c == '-' || c == '_' || c == '.') out += (char)c;
        else { snprintf(b, sizeof b, "%%%02X", c); out += b; }
    }
    return out;
}

// Small answers as text.
static int webGet(const String &url, const String &bearer, String &out)
{
    RawAnswer a;
    std::unique_ptr<WiFiClient> c(webOpen(url, bearer, 0, a));
    if (!c) return a.code;
    StringOut body;
    bool complete = readBody(*c, a, body);
    c->stop();
    out = body.s;
    return a.code == 200 && !complete ? CODE_INCOMPLETE : a.code;
}
