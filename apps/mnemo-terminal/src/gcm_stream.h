// Streaming AES-256-GCM decryption without the mbedtls GCM streaming API.
// The block cipher is supplied by the caller (mbedtls AES-ECB on the device, OpenSSL in the
// host test), so only CTR and GHASH are done here. Input may arrive in pieces of any size.
// Usage: init(nonce 12 bytes) -> update(ciphertext pieces) -> finish(tag) and compare.
#pragma once
#include <stdint.h>
#include <string.h>

typedef void (*gcm_block_fn)(void *cipher, const uint8_t in[16], uint8_t out[16]);

typedef struct {
    void *cipher;
    gcm_block_fn blk;
    uint8_t H[16];        // hash key E(0)
    uint8_t S[16];        // GHASH state
    uint8_t ctr[16];      // next counter block
    uint8_t ks[16];       // current keystream block
    size_t ksPos;         // bytes of ks used (16 = none left)
    uint8_t hbuf[16];     // ciphertext bytes waiting for a full GHASH block
    size_t hLen;
    uint64_t clen;        // ciphertext bytes so far
    uint8_t ej0[16];      // E(J0), XORed into the tag at the end
} gcm_stream_t;

static uint32_t gcm_be32(const uint8_t *p)
{
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

static void gcm_mul(uint8_t x[16], const uint8_t h[16])   // x = x * h in GF(2^128), in 32-bit words
{
    uint32_t z0 = 0, z1 = 0, z2 = 0, z3 = 0;
    uint32_t v0 = gcm_be32(h), v1 = gcm_be32(h + 4), v2 = gcm_be32(h + 8), v3 = gcm_be32(h + 12);
    for (int w = 0; w < 4; w++) {
        uint32_t xw = gcm_be32(x + 4 * w);
        for (int i = 0; i < 32; i++, xw <<= 1) {
            uint32_t m = 0u - (xw >> 31);             // all ones if this bit of x is set
            z0 ^= v0 & m; z1 ^= v1 & m; z2 ^= v2 & m; z3 ^= v3 & m;
            uint32_t r = 0u - (v3 & 1);
            v3 = v3 >> 1 | v2 << 31;
            v2 = v2 >> 1 | v1 << 31;
            v1 = v1 >> 1 | v0 << 31;
            v0 = (v0 >> 1) ^ (r & 0xE1000000u);
        }
    }
    const uint32_t z[4] = {z0, z1, z2, z3};
    for (int i = 0; i < 16; i++) x[i] = (uint8_t)(z[i >> 2] >> (24 - 8 * (i & 3)));
}

static void gcm_ghash_block(gcm_stream_t *g, const uint8_t blk[16])
{
    for (int i = 0; i < 16; i++) g->S[i] ^= blk[i];
    gcm_mul(g->S, g->H);
}

static void gcm_inc32(uint8_t c[16])
{
    for (int i = 15; i >= 12; i--) if (++c[i] != 0) break;
}

static void gcm_stream_init(gcm_stream_t *g, void *cipher, gcm_block_fn blk, const uint8_t nonce[12])
{
    memset(g, 0, sizeof *g);
    g->cipher = cipher;
    g->blk = blk;
    uint8_t zero[16] = {0};
    blk(cipher, zero, g->H);
    uint8_t j0[16];
    memcpy(j0, nonce, 12);
    j0[12] = 0; j0[13] = 0; j0[14] = 0; j0[15] = 1;
    blk(cipher, j0, g->ej0);
    memcpy(g->ctr, j0, 16);
    gcm_inc32(g->ctr);                  // first data block uses counter 2
    g->ksPos = 16;
}

// Decrypts `n` ciphertext bytes; writes exactly `n` plaintext bytes to `out`.
static void gcm_stream_update(gcm_stream_t *g, const uint8_t *in, size_t n, uint8_t *out)
{
    for (size_t i = 0; i < n; i++) {
        uint8_t c = in[i];
        if (g->ksPos == 16) {
            g->blk(g->cipher, g->ctr, g->ks);
            gcm_inc32(g->ctr);
            g->ksPos = 0;
        }
        out[i] = c ^ g->ks[g->ksPos++];
        g->hbuf[g->hLen++] = c;
        if (g->hLen == 16) { gcm_ghash_block(g, g->hbuf); g->hLen = 0; }
        g->clen++;
    }
}

// Completes GHASH over the lengths and returns the expected tag.
static void gcm_stream_finish(gcm_stream_t *g, uint8_t tag[16])
{
    if (g->hLen) {
        memset(g->hbuf + g->hLen, 0, 16 - g->hLen);
        gcm_ghash_block(g, g->hbuf);
        g->hLen = 0;
    }
    uint8_t lens[16] = {0};
    uint64_t bits = g->clen * 8;
    for (int i = 0; i < 8; i++) lens[15 - i] = (uint8_t)(bits >> (8 * i));
    gcm_ghash_block(g, lens);
    for (int i = 0; i < 16; i++) tag[i] = g->S[i] ^ g->ej0[i];
}
