// What the device was doing when it restarted without being asked to. A small note in memory that
// survives a restart; at the next start it goes to /absturz.txt on the card and to the page SETUP.
// It holds no content: only the kind of work, free memory and running time. Included by main.cpp.
#pragma once
#include "esp_attr.h"

struct CrashNote { uint32_t magic; char step[24]; uint32_t heap, block, lowest, stack, seconds; };
static RTC_NOINIT_ATTR CrashNote crashNote;
static const uint32_t CRASH_MAGIC = 0x4D6E6D31;
static String crashText;                                     // "" = the last restart was a normal one

static void crashStep(const char *step)                      // before something that needs much memory
{
    strlcpy(crashNote.step, step, sizeof crashNote.step);
    crashNote.heap = ESP.getFreeHeap();
    crashNote.block = ESP.getMaxAllocHeap();
    crashNote.lowest = ESP.getMinFreeHeap();
    crashNote.stack = uxTaskGetStackHighWaterMark(nullptr);
    crashNote.seconds = millis() / 1000;
    crashNote.magic = CRASH_MAGIC;
}

static void crashCheck()                                     // at start, with the card ready
{
    const esp_reset_reason_t why = esp_reset_reason();
    const char *name = why == ESP_RST_PANIC ? "Absturz" : why == ESP_RST_INT_WDT || why == ESP_RST_TASK_WDT || why == ESP_RST_WDT ? "hing fest"
                     : why == ESP_RST_BROWNOUT ? "Spannung zu niedrig" : nullptr;
    if (name && crashNote.magic == CRASH_MAGIC) {
        crashNote.step[sizeof crashNote.step - 1] = 0;
        char b[200];
        snprintf(b, sizeof b, "%s bei: %s, frei %lu KB, am Stück %lu KB, tiefster Stand %lu KB, Stapel %lu, nach %lu s", name, crashNote.step,
                 (unsigned long)crashNote.heap / 1024, (unsigned long)crashNote.block / 1024, (unsigned long)crashNote.lowest / 1024,
                 (unsigned long)crashNote.stack, (unsigned long)crashNote.seconds);
        crashText = String(name) + ": " + crashNote.step + ", " + String((int)(crashNote.lowest / 1024)) + " KB";
        File f = sdOk ? SD.open("/absturz.txt", FILE_APPEND) : File();
        if (f) { f.print(String("Version " MNEMO_VERSION ": ") + b + "\n"); f.close(); }
        Serial.println(b);
    }
    crashStep("Start");
}
