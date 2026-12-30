// Notices that the device is picked up, from the direction of gravity.
//
// Lying still for a moment arms it, a clear tilt that lasts then counts as lifted. Bumps against the
// table do not tilt, and in a pocket while walking it never lies still. Only the change of the
// direction counts, so it does not matter how the sensor is mounted.
#pragma once
#include <stdint.h>
#include <math.h>

class Lift {
public:
    static const uint32_t EVERY_MS = 100;        // one call of add() this often

    void restart() { have = armed = false; tilted = 0; }

    bool add(uint32_t now, float x, float y, float z)      // in g; true once per lift
    {
        float n = sqrtf(x * x + y * y + z * z);
        if (n < 0.3f || n > 3) return false;               // free fall, a hard knock or no reading
        float in[3] = {x / n, y / n, z / n};
        if (!have) { have = true; copy(cur, in); copy(ref, in); stillMs = now; return false; }
        for (int i = 0; i < 3; i++) cur[i] += (in[i] - cur[i]) * 0.5f;
        if (armed) {
            tilted = angle(cur, rest) > TILT ? tilted + 1 : 0;
            if (tilted >= 3) { armed = false; tilted = 0; copy(ref, cur); stillMs = now; return true; }
        }
        if (angle(cur, ref) > STILL || fabsf(n - 1) > 0.15f) { copy(ref, cur); stillMs = now; }
        else if (now - stillMs >= REST_MS) { copy(rest, cur); armed = true; }
        return false;
    }

private:
    static constexpr float TILT = 18, STILL = 4;           // degrees
    static const uint32_t REST_MS = 1500;
    float cur[3], ref[3], rest[3];
    uint32_t stillMs = 0;
    int tilted = 0;
    bool have = false, armed = false;

public:
    static void copy(float *a, const float *b) { for (int i = 0; i < 3; i++) a[i] = b[i]; }
    static float angle(const float *a, const float *b)
    {
        float d = 0, p = 0, q = 0;
        for (int i = 0; i < 3; i++) { d += a[i] * b[i]; p += a[i] * a[i]; q += b[i] * b[i]; }
        d /= sqrtf(p * q) + 1e-6f;
        return acosf(d > 1 ? 1 : d < -1 ? -1 : d) * 57.29578f;
    }
};

// Notices that the device was put down: it was in a hand, and then lies more quietly than a hand can
// hold it. If it lies as it did the last time, one second is enough, otherwise two and a half.
// A key press starts over: somebody who types on the table is not left in the dark, because the table
// is quiet again at once, while a hand keeps trembling.
class PutDown {
public:
    void restart() { have = moved = false; }

    bool add(uint32_t now, float x, float y, float z)      // in g, every Lift::EVERY_MS; true once
    {
        float n = sqrtf(x * x + y * y + z * z);
        if (n < 0.3f || n > 3) { quietMs = now; return false; }
        float in[3] = {x / n, y / n, z / n};
        if (!have) { have = true; Lift::copy(cur, in); Lift::copy(ref, in); Lift::copy(from, in); quietMs = startMs = now; return false; }
        for (int i = 0; i < 3; i++) cur[i] += (in[i] - cur[i]) * 0.6f;     // the trembling of a hand has to stay visible
        if (Lift::angle(cur, from) > MOVED) moved = true;
        if (Lift::angle(cur, ref) > QUIET || fabsf(n - 1) > 0.15f) {
            Lift::copy(ref, cur);
            quietMs = now;
            if (now - startMs > TREMBLE_MS) moved = true;
        }
        if (now - quietMs < FAST_MS) return false;
        const bool known = haveLay && Lift::angle(cur, lay) < SAME;
        if (now - quietMs < SLOW_MS && !known) return false;
        if (now - quietMs >= SLOW_MS) { Lift::copy(lay, cur); haveLay = true; }
        if (!moved) return false;
        restart();
        return true;
    }

private:
    static constexpr float MOVED = 8, QUIET = 0.7f, SAME = 12;             // degrees
    static const uint32_t FAST_MS = 1000, SLOW_MS = 2500, TREMBLE_MS = 700;
    float cur[3], ref[3], from[3], lay[3];                 // lay: how it lay the last time
    uint32_t quietMs = 0, startMs = 0;
    bool have = false, moved = false, haveLay = false;
};
