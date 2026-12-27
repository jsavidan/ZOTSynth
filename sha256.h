/* sha256.h -- SHA-256 (FIPS 180-4), implémentation compacte pour ZOTSynth.
 * Utilisé pour les SHA256 des vecteurs PCM dans les sidecars (arbitrage
 * Q4 : sidecar obligatoire avec SHA256 du .pcm). Libc seule. */

#ifndef SHA256_H
#define SHA256_H

#include <stdint.h>
#include <stddef.h>

typedef struct {
    uint32_t state[8];
    uint64_t bitlen;
    uint8_t  buffer[64];
    size_t   buffer_len;
} SHA256_CTX;

void sha256_init(SHA256_CTX *ctx);
void sha256_update(SHA256_CTX *ctx, const uint8_t *data, size_t len);
void sha256_final(SHA256_CTX *ctx, uint8_t out[32]);

/* Helper : hex lowercase de 32 octets → 65 caractères (with NUL). */
void sha256_hex(const uint8_t digest[32], char out[65]);

#endif /* SHA256_H */
