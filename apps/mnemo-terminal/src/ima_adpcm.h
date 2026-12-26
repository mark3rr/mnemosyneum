// IMA ADPCM (WAV format 0x11, mono): 4 bits per sample, a quarter of the PCM size. Used for
// the recorded question and the spoken answer, so both travel faster over the phone hotspot.
// Rounds like ffmpeg, so both sides follow each other exactly.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>

static const size_t IMA_BLOCK = 1024;                    // bytes per block, ffmpeg's default
static const size_t IMA_SAMPLES = (IMA_BLOCK - 4) * 2 + 1;   // 2041 samples per block

static const int16_t IMA_STEP[89] = {
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66,
    73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408,
    449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066,
    2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630,
    9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767};

struct ImaState { int32_t value = 0; int index = 0; };

static int16_t ima_apply(ImaState &s, uint8_t v)         // one 4-bit step, for both directions
{
    static const int8_t ADJ[8] = {-1, -1, -1, -1, 2, 4, 6, 8};
    int32_t d = ((2 * (v & 7) + 1) * IMA_STEP[s.index]) >> 3;
    s.value += v & 8 ? -d : d;
    if (s.value > 32767) s.value = 32767;
    if (s.value < -32768) s.value = -32768;
    s.index += ADJ[v & 7];
    if (s.index < 0) s.index = 0;
    if (s.index > 88) s.index = 88;
    return (int16_t)s.value;
}

// Decodes one block (4 bytes header, then nibbles, low one first) and returns the number
// of samples written, at most `maxOut`.
static size_t ima_decode_block(const uint8_t *in, size_t n, int16_t *out, size_t maxOut)
{
    if (n < 4 || !maxOut) return 0;
    ImaState s;
    s.value = (int16_t)(in[0] | in[1] << 8);
    s.index = in[2] > 88 ? 88 : in[2];
    size_t o = 0;
    out[o++] = (int16_t)s.value;
    for (size_t i = 8; i < n * 2 && o < maxOut; i++) out[o++] = ima_apply(s, i & 1 ? in[i >> 1] >> 4 : in[i >> 1] & 15);
    return o;
}

// Packs samples into blocks. add() returns true when `block` is full and must be stored.
struct ImaWriter {
    uint8_t block[IMA_BLOCK];
    size_t pos = 0;                                      // in nibbles, 0 = empty
    ImaState s;

    void reset() { pos = 0; s = ImaState(); }
    bool add(int16_t v)
    {
        if (!pos) {                                      // the first sample goes into the header
            memset(block, 0, sizeof block);
            s.value = v;
            block[0] = (uint8_t)v;
            block[1] = (uint8_t)(v >> 8);
            block[2] = (uint8_t)s.index;
            pos = 8;
            return false;
        }
        int32_t d = v - s.value, q = (d < 0 ? -d : d) * 4 / IMA_STEP[s.index];
        uint8_t code = (uint8_t)((q > 7 ? 7 : q) | (d < 0 ? 8 : 0));
        ima_apply(s, code);
        block[pos >> 1] |= pos & 1 ? code << 4 : code;
        if (++pos < IMA_BLOCK * 2) return false;
        pos = 0;
        return true;
    }
    bool pad() { while (pos) if (add((int16_t)s.value)) return true; return false; }   // fill the last block
};
