// Reads the newest episodes out of a podcast feed while it is being downloaded. A feed can have
// several megabytes, so nothing is kept but the fields of the first items.
#pragma once
#include <vector>

struct Episode { String title, url, date; uint32_t seconds = 0; };

// &amp; &#8211; ... -> UTF-8
static String xmlText(const String &s)
{
    String out;
    for (size_t i = 0; i < s.length(); i++) {
        int end = s[i] == '&' ? s.indexOf(';', i) : -1;
        if (end < 0 || end - (int)i > 9) { out += s[i]; continue; }
        String e = s.substring(i + 1, end);
        uint32_t c = 0;
        if (e == "amp") c = '&';
        else if (e == "lt") c = '<';
        else if (e == "gt") c = '>';
        else if (e == "quot") c = '"';
        else if (e == "apos") c = '\'';
        else if (e == "nbsp") c = ' ';
        else if (e.startsWith("#x") || e.startsWith("#X")) c = strtoul(e.c_str() + 2, nullptr, 16);
        else if (e.startsWith("#")) c = strtoul(e.c_str() + 1, nullptr, 10);
        if (!c || c > 0x10FFFF) { out += s[i]; continue; }
        if (c < 0x80) out += (char)c;
        else if (c < 0x800) { out += (char)(0xC0 | c >> 6); out += (char)(0x80 | (c & 63)); }
        else if (c < 0x10000) { out += (char)(0xE0 | c >> 12); out += (char)(0x80 | (c >> 6 & 63)); out += (char)(0x80 | (c & 63)); }
        else { out += (char)(0xF0 | c >> 18); out += (char)(0x80 | (c >> 12 & 63)); out += (char)(0x80 | (c >> 6 & 63)); out += (char)(0x80 | (c & 63)); }
        i = end;
    }
    return out;
}

// The font has no low quotation mark and no emoji: the one becomes ", the other is left out.
static String plainText(const String &s)
{
    String out;
    for (size_t i = 0; i < s.length(); i++) {
        const uint8_t c = s[i];
        if (c == 0xE2 && i + 2 < s.length() && (uint8_t)s[i + 1] == 0x80 && ((uint8_t)s[i + 2] == 0x9E || (uint8_t)s[i + 2] == 0x9A)) {
            out += (uint8_t)s[i + 2] == 0x9E ? '"' : '\'';
            i += 2;
        } else if (c >= 0xF0) i += 3;                            // four bytes: emoji and the like
        else if (c == 0xEF && i + 2 < s.length() && (uint8_t)s[i + 1] == 0xB8) i += 2;      // "show as emoji"
        else out += (char)c;
    }
    return out;
}

// Cuts at a whole UTF-8 character.
static String cutText(const String &s, size_t max)
{
    if (s.length() <= max) return s;
    while (max && ((uint8_t)s[max] & 0xC0) == 0x80) max--;
    return s.substring(0, max);
}

class RssItems : public Print {
public:
    std::vector<Episode> items;
    String show;                                 // title of the podcast
    bool otherFormat = false;                    // there were episodes, but not as MP3
    explicit RssItems(size_t most) : most(most) {}
    bool full() const { return items.size() >= most; }

    size_t write(uint8_t b) override
    {
        if (full()) return 1;
        const char ch = (char)b;
        switch (state) {
        case TEXT:
            if (ch == '<') { state = TAG; tag = ""; }
            else keep(ch);
            break;
        case TAG:
            if (tag == "![CDATA[") { state = CDATA; tail = 0; cdata(ch); break; }
            if (tag == "!--") { state = COMMENT; tail = 0; comment(ch); break; }
            if (ch == '>') { state = TEXT; element(); }
            else if (tag.length() < 1500) tag += ch;
            break;
        case CDATA: cdata(ch); break;
        case COMMENT: comment(ch); break;
        }
        return 1;
    }
    size_t write(const uint8_t *b, size_t n) override { for (size_t i = 0; i < n; i++) write(b[i]); return n; }

private:
    enum { TEXT, TAG, CDATA, COMMENT } state = TEXT;
    const size_t most;
    String tag, text;
    bool collecting = false, inItem = false;
    int tail = 0;                                // how much of "]]>" or "-->" was seen
    Episode now;

    void keep(char ch) { if (collecting && text.length() < 400) text += ch; }
    void cdata(char ch)
    {
        if (ch == ']') { if (tail < 2) tail++; else keep(']'); return; }
        if (ch == '>' && tail == 2) { state = TEXT; return; }
        for (; tail; tail--) keep(']');
        keep(ch);
    }
    void comment(char ch)
    {
        if (ch == '-') { if (tail < 2) tail++; return; }
        if (ch == '>' && tail == 2) state = TEXT;
        tail = 0;
    }
    static String attribute(const String &tag, const char *name)
    {
        int at = tag.indexOf(String(" ") + name + "=");
        if (at < 0) return "";
        at += 2 + strlen(name);
        char quote = tag[at];
        int end = tag.indexOf(quote, at + 1);
        return end < 0 ? String("") : xmlText(tag.substring(at + 1, end));
    }
    static uint32_t duration(const String &s)    // "3723", "62:03", "1:02:03"
    {
        uint32_t sum = 0, part = 0;
        for (size_t i = 0; i < s.length(); i++) {
            if (s[i] == ':') { sum = (sum + part) * 60; part = 0; }
            else if (s[i] >= '0' && s[i] <= '9') part = part * 10 + (s[i] - '0');
            else break;
        }
        return sum + part;
    }
    static String shortDate(const String &s)     // "Tue, 29 Dec 2026 05:00:00 +0000" -> "29.12."
    {
        static const char MONTHS[] = "JanFebMarAprMayJunJulAugSepOctNovDec";
        int comma = s.indexOf(',');
        String rest = comma < 0 ? s : s.substring(comma + 1);
        rest.trim();
        int day = rest.toInt(), sp = rest.indexOf(' ');
        if (day < 1 || day > 31 || sp < 0) return "";
        String m = rest.substring(sp + 1, sp + 4);
        const char *at = m.length() == 3 ? strstr(MONTHS, m.c_str()) : nullptr;
        return at ? String(day) + "." + String((int)(at - MONTHS) / 3 + 1) + "." : String("");
    }
    void element()
    {
        for (size_t i = 0; i < tag.length(); i++) if (tag[i] == '\n' || tag[i] == '\r' || tag[i] == '\t') tag[i] = ' ';
        int sp = tag.indexOf(' ');
        String name = sp < 0 ? tag : tag.substring(0, sp);
        if (name.endsWith("/")) name.remove(name.length() - 1);
        if (name == "item") { inItem = true; now = Episode(); collecting = false; return; }
        if (name == "/item") {
            inItem = false;
            if (now.url.length()) items.push_back(now);
            return;
        }
        if (name == "enclosure" && inItem) {
            String url = attribute(tag, "url"), type = attribute(tag, "type");
            type.toLowerCase();
            bool mp3 = type.indexOf("mpeg") >= 0 || type.indexOf("mp3") >= 0 || (!type.length() && url.indexOf(".mp3") >= 0);
            if (mp3) now.url = url; else otherFormat = true;
            return;
        }
        if (name == "title" || name == "pubDate" || name == "itunes:duration") {
            collecting = !tag.endsWith("/") && (inItem || (name == "title" && !show.length()));
            text = "";
            return;
        }
        if (!collecting) return;
        if (name == "/title") { text.trim(); String v = cutText(plainText(xmlText(text)), 120); if (inItem) now.title = v; else show = v; }
        else if (name == "/pubDate") now.date = shortDate(text);
        else if (name == "/itunes:duration") { text.trim(); now.seconds = duration(text); }
        else return;                             // another element inside
        collecting = false;
    }
};
