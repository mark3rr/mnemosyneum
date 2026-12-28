// Reads a flat JSON object with text values, {"key": "value", ...}, byte by byte, so a long
// value (a sound of some hundred KB) never has to fit in RAM. Escapes are resolved, \uXXXX
// becomes UTF-8. Of other values only the first character is reported.
#pragma once
#include <stdint.h>
#include <string.h>

class FlatJson {
public:
    virtual ~FlatJson() {}
    void reset() { state = S_START; high = 0; }
    bool finished() const { return state == S_DONE; }      // the closing brace was read

    void feed(uint8_t c)
    {
        switch (state) {
        case S_START: if (c == '{') state = S_KEY_WAIT; break;
        case S_KEY_WAIT:
            if (c == '"') { keyLen = 0; state = S_KEY; }
            else if (c == '}') state = S_DONE;
            break;
        case S_KEY:
            if (c == '"') { key[keyLen] = 0; state = S_COLON; }
            else if (keyLen < sizeof key - 1) key[keyLen++] = (char)c;
            break;
        case S_COLON: if (c == ':') state = S_VALUE_WAIT; break;
        case S_VALUE_WAIT:
            if (c == ' ' || c == '\n' || c == '\r' || c == '\t') break;
            if (c == '"') { beginValue(key); state = S_TEXT; break; }
            otherValue(key, c);
            state = S_OTHER;
            depth = 0;
            inText = escaped = false;
            other(c);
            break;
        case S_TEXT:
            if (c == '"') { endValue(); state = S_KEY_WAIT; }
            else if (c == '\\') state = S_ESCAPE;
            else valueByte(c);
            break;
        case S_ESCAPE:
            if (c == 'u') { hex = 0; hexLen = 0; state = S_HEX; break; }
            valueByte(c == 'n' ? '\n' : c == 't' || c == 'r' || c == 'b' || c == 'f' ? ' ' : c);
            state = S_TEXT;
            break;
        case S_HEX:
            hex = hex << 4 | (uint32_t)(c <= '9' ? c - '0' : (c | 32) - 'a' + 10) % 16;
            if (++hexLen == 4) { codePoint(hex); state = S_TEXT; }
            break;
        case S_OTHER: other(c); break;
        case S_DONE: break;
        }
    }

protected:
    virtual void beginValue(const char *key) = 0;
    virtual void valueByte(uint8_t c) = 0;
    virtual void endValue() {}
    virtual void otherValue(const char *, uint8_t) {}      // no text; its first character ('t' = true)

private:
    enum State { S_START, S_KEY_WAIT, S_KEY, S_COLON, S_VALUE_WAIT, S_TEXT, S_ESCAPE, S_HEX, S_OTHER, S_DONE } state = S_START;
    char key[16];
    uint8_t keyLen = 0, hexLen = 0;
    uint32_t hex = 0, high = 0;              // high = first half of a surrogate pair
    int depth = 0;
    bool inText = false, escaped = false;

    void other(uint8_t c)                    // number, true, null, object or list
    {
        if (inText) {
            if (escaped) escaped = false;
            else if (c == '\\') escaped = true;
            else if (c == '"') inText = false;
        }
        else if (c == '"') inText = true;
        else if (c == '{' || c == '[') depth++;
        else if (depth && (c == '}' || c == ']')) depth--;
        else if (!depth && c == ',') state = S_KEY_WAIT;
        else if (!depth && c == '}') state = S_DONE;
    }

    void codePoint(uint32_t u)
    {
        if (u >= 0xD800 && u < 0xDC00) { high = u; return; }
        if (u >= 0xDC00 && u < 0xE000 && high) u = 0x10000 + ((high - 0xD800) << 10) + (u - 0xDC00);
        high = 0;
        if (u < 0x80) { valueByte(u); return; }
        if (u < 0x800) valueByte(0xC0 | u >> 6);
        else {
            if (u < 0x10000) valueByte(0xE0 | u >> 12);
            else { valueByte(0xF0 | u >> 18); valueByte(0x80 | (u >> 12 & 0x3F)); }
            valueByte(0x80 | (u >> 6 & 0x3F));
        }
        valueByte(0x80 | (u & 0x3F));
    }
};

// Base64, one character at a time. feed() returns how many bytes it wrote to `out` (0 to 3).
struct B64Stream {
    uint32_t v = 0;
    uint8_t n = 0;
    bool ended = false, bad = false;
    void reset() { v = 0; n = 0; ended = bad = false; }

    int feed(uint8_t c, uint8_t out[3])
    {
        if (c == '=') {                      // the first one ends the data
            if (ended) return 0;
            ended = true;
            if (n == 2) { out[0] = v >> 4; return 1; }
            if (n == 3) { out[0] = v >> 10; out[1] = v >> 2; return 2; }
            bad = true;
            return 0;
        }
        int d = c >= 'A' && c <= 'Z' ? c - 'A' : c >= 'a' && c <= 'z' ? c - 'a' + 26
              : c >= '0' && c <= '9' ? c - '0' + 52 : c == '+' ? 62 : c == '/' ? 63 : -1;
        if (d < 0 || ended) { bad = true; return 0; }
        v = v << 6 | (uint32_t)d;
        if (++n < 4) return 0;
        out[0] = v >> 16; out[1] = v >> 8; out[2] = v;
        v = 0;
        n = 0;
        return 3;
    }
    bool complete() const { return !bad && (n == 0 || ended); }
};
