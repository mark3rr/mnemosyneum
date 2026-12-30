// Battery level and charging state from the battery voltage alone.
//
// The Cardputer has no fuel gauge and no charge signal, only a voltage divider on an ADC pin.
// So the level is an estimate: many samples are averaged, a LiPo curve replaces the straight line
// of the library, and the shown value moves slowly and only in the direction that makes sense.
// Charging shows as a jump of the voltage when the cable is plugged in, or as a slow rise: without
// a charger the voltage never climbs while the load stays the same. A USB connection to a computer
// is certain; a plain charger can only be guessed. Measured on an ADV: hardly any jump, then 3.60 V
// to 3.90 V in about 90 minutes.
// With the side switch on OFF the battery is cut off and the pin shows the charger's own 4.2 V.
// That looks like a full battery, so a start at this voltage is reported as unsure().
#pragma once
#include <stdint.h>
#include <algorithm>

class Battery {
public:
    static const uint32_t EVERY_MS = 500;        // one call of add() this often

    int level() const { return ready ? (int)(shown + 0.5f) : -1; }     // percent, -1 = not known
    int millivolts() const { return ready ? mv : 0; }
    bool charging() const { return ready && (usb || rising); }
    bool unsure() const { return ready && open; }                      // full, or cut off by the switch

    // Mean of the middle half of the samples: single outliers do not count.
    static int average(int *v, int n)
    {
        std::sort(v, v + n);
        long sum = 0;
        for (int i = n / 4; i < n - n / 4; i++) sum += v[i];
        return sum / (n - 2 * (n / 4));
    }

    static float percent(int millivolt)
    {
        static const struct { int mv, pct; } curve[] = {
            {3300, 0}, {3500, 5}, {3580, 10}, {3660, 20}, {3710, 30}, {3750, 40},
            {3790, 50}, {3840, 60}, {3900, 70}, {3980, 80}, {4080, 90}, {4150, 100}};
        const int n = sizeof curve / sizeof curve[0];
        if (millivolt <= curve[0].mv) return 0;
        for (int i = 1; i < n; i++)
            if (millivolt < curve[i].mv)
                return curve[i - 1].pct + float(millivolt - curve[i - 1].mv) * (curve[i].pct - curve[i - 1].pct) /
                                              (curve[i].mv - curve[i - 1].mv);
        return 100;
    }

    // `load` is any number that changes when the device starts to draw clearly more or less
    // (display, Wi-Fi): the slow comparison then starts again.
    void add(uint32_t now, int sample, bool usbHost, int load)
    {
        if (sample < 2500 || sample > 5000) return;                    // no battery, or a wrong reading
        recent[count++ % RECENT] = sample;
        int v[RECENT], n = std::min<uint32_t>(count, RECENT);
        std::copy(recent, recent + n, v);
        std::sort(v, v + n);
        mv = v[n / 2];                                                 // rides over short dips
        if (usbHost && !usb) begin(shown >= 0 ? mv - rest(shown) : 0);
        usb = usbHost;
        if (!ready) {
            ready = true;
            firstMs = shownMs = agreeMs = now;
        }
        if (load != lastLoad) { lastLoad = load; quietMs = now; }
        if (now - lastMs > 3000) { quietMs = pauseMs = now; historyCount = confirm = 0; }   // sound, it pulls the voltage down
        lastMs = now;
        if (now - firstMs < SETTLE_MS && mv >= FULL_MV) open = true;
        if (open && mv < CUT_MV) {                                     // the battery is there now: start again
            open = false;
            end();
            shown = -1;
            count = 0;
            firstMs = now;
        }
        steps(now);
        slow(now, load);
        if (mv >= FULL_MV && !rising) begin(0);
        follow(now);
    }

private:
    static const int RECENT = 9, HISTORY = 8;
    static const int STEP_MV = 35, DRIFT_MV = 12, FULL_MV = 4190, CUT_MV = 4120, OFFSET_MV = 30, LOADS = 8;
    static const uint32_t SETTLE_MS = 20000, STEP_MS = 2000, QUIET_MS = 60000;
    static const uint32_t PERCENT_MS = 10000, WRONG_MS = 120000;

    int recent[RECENT], history[HISTORY];
    uint32_t count = 0, firstMs = 0, historyMs = 0, shownMs = 0, agreeMs = 0, lastMs = 0, quietMs = 0, pauseMs = 0;
    int historyCount = 0, mv = 0, offset = 0, offsetMv = 0, confirm = 0, lastLoad = -1, drift = 0;
    float smooth = 0, edge[LOADS] = {};                                // lowest (charging: highest) value per load
    float shown = -1;
    bool ready = false, rising = false, usb = false, open = false;

    static int rest(float pct)                                         // voltage that belongs to a level
    {
        int m = 3300;
        while (m < 4150 && percent(m) < pct) m += 5;
        return m;
    }

    void begin(int jump)                                               // the charger lifts the voltage by `jump`
    {
        rising = true;
        offset = std::max(0, std::min(jump, 200));
        offsetMv = mv;
        restart();
    }
    void end() { rising = false; offset = 0; restart(); }
    void restart()
    {
        historyCount = confirm = drift = 0;
        for (float &e : edge) e = 0;
        quietMs = lastMs;
    }

    // Cable plugged in or pulled out: a jump against the value of about 15 seconds ago, seen twice.
    void steps(uint32_t now)
    {
        if (now - firstMs < SETTLE_MS || now - pauseMs < SETTLE_MS || now - historyMs < STEP_MS) return;
        historyMs = now;
        int jump = historyCount ? mv - history[0] : 0;
        int least = now - quietMs < SETTLE_MS ? 2 * STEP_MV : STEP_MV; // the load just changed: only a clear jump
        int side = jump >= least ? 1 : jump <= -least ? -1 : 0;
        if (side && side == (confirm > 0 ? 1 : confirm < 0 ? -1 : side)) {
            confirm += side;
            if (confirm >= 2) { if (!rising) begin(jump); else restart(); return; }
            if (confirm <= -2) { end(); return; }
        } else confirm = 0;
        if (historyCount == HISTORY) { std::copy(history + 1, history + HISTORY, history); historyCount--; }
        history[historyCount++] = mv;
    }

    // Most chargers lift the voltage only slowly. Compared with the lowest value since the last change,
    // for each load on its own; while charging the other way round, with the highest.
    void slow(uint32_t now, int load)
    {
        if (now - quietMs < QUIET_MS) { smooth = mv; drift = 0; return; }
        smooth += (mv - smooth) / 60;
        if (now - quietMs < 2 * QUIET_MS) return;
        float &e = edge[load & (LOADS - 1)];
        if (!e || (rising ? smooth > e : smooth < e)) e = smooth;
        bool turned = rising ? smooth <= e - DRIFT_MV && mv < CUT_MV : smooth >= e + DRIFT_MV;
        drift = turned ? drift + 1 : 0;
        if (drift < 20) return;                                        // ten seconds in a row
        if (rising) end(); else begin(OFFSET_MV);
    }

    void follow(uint32_t now)
    {
        int m = mv;
        if (rising && offset && mv < FULL_MV)                          // the lift fades until the battery is full
            m -= std::min<long>(offset, (long)offset * (FULL_MV - mv) / std::max(1, FULL_MV - offsetMv));
        float want = percent(m);
        if (now - firstMs < SETTLE_MS || shown < 0) { shown = want; shownMs = agreeMs = now; return; }
        bool up = charging();
        bool right = up ? want >= shown : want <= shown;
        if (right || (want > shown ? want - shown : shown - want) < 8) agreeMs = now;
        float most = float(now - shownMs) / PERCENT_MS;
        shownMs = now;
        if (!right && now - agreeMs < WRONG_MS) return;                // against the direction only when it lasts
        shown = want > shown ? std::min(want, shown + most) : std::max(want, shown - most);
    }
};
