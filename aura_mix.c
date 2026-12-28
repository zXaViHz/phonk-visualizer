// Build on Windows with:
//   .validation\cyber-deps\ziglang\zig.exe cc -O3 -march=x86_64_v3 -shared aura_mix.c -o .runtime/aura_mix_v1.dll
// Planar RGB compositor + limited-range BT.601 YUV420p converter for Phonk AURA.

#include <immintrin.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned char byte;

static inline int clamp_i(int v, int lo, int hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline byte blend_u8(int dst, int src, int a) {
    unsigned v = (unsigned)(dst * (255 - a) + src * a + 128);
    return (byte)((v + (v >> 8)) >> 8);
}

static inline __m256i mix16(__m256i a, __m256i b, __m256i k) {
    __m256i inv_k = _mm256_sub_epi16(_mm256_set1_epi16(255), k);
    __m256i v = _mm256_add_epi16(_mm256_mullo_epi16(a, inv_k), _mm256_mullo_epi16(b, k));
    v = _mm256_add_epi16(v, _mm256_set1_epi16(128));
    return _mm256_srli_epi16(_mm256_add_epi16(v, _mm256_srli_epi16(v, 8)), 8);
}

static inline void blend_const_row_avx2(byte *dst, int n, byte col, int alpha) {
    if (alpha <= 0) return;
    if (alpha >= 255) {
        memset(dst, col, (size_t)n);
        return;
    }
    const __m256i zero = _mm256_setzero_si256();
    const __m256i k = _mm256_set1_epi16(alpha);
    const __m256i c = _mm256_set1_epi16(col);
    int x = 0;
    for (; x + 31 < n; x += 32) {
        __m256i d = _mm256_loadu_si256((const __m256i *)(dst + x));
        __m256i lo = mix16(_mm256_unpacklo_epi8(d, zero), c, k);
        __m256i hi = mix16(_mm256_unpackhi_epi8(d, zero), c, k);
        _mm256_storeu_si256((__m256i *)(dst + x), _mm256_packus_epi16(lo, hi));
    }
    for (; x < n; ++x) dst[x] = blend_u8(dst[x], col, alpha);
}

static inline double hash01(int index, double salt) {
    double v = sin((index + 1) * 12.9898 + salt * 78.233) * 43758.5453;
    return v - floor(v);
}

static void box_blur_h(const uint16_t *src, uint16_t *dst, int w, int h, int rad) {
    if (rad <= 0) {
        memcpy(dst, src, (size_t)w * h * sizeof(uint16_t));
        return;
    }
    const int d = 2 * rad + 1;
    const uint32_t recip = (uint32_t)(((1ULL << 24) + d / 2) / d);
    for (int y = 0; y < h; ++y) {
        const uint16_t *row = src + y * w;
        uint16_t *out = dst + y * w;
        int32_t acc = 0;
        // Clamp-to-edge or zero border matching Pillow RGBa blur padding (zero outside strip).
        for (int k = 0; k <= rad && k < w; ++k) acc += row[k];
        for (int x = 0; x < w; ++x) {
            out[x] = (uint16_t)(((uint64_t)acc * recip + (1ULL << 23)) >> 24);
            int add_x = x + rad + 1;
            int sub_x = x - rad;
            if (add_x < w) acc += row[add_x];
            if (sub_x >= 0) acc -= row[sub_x];
        }
    }
}

static void box_blur_v(const uint16_t *src, uint16_t *dst, int w, int h, int rad, int32_t *col_acc) {
    if (rad <= 0) {
        memcpy(dst, src, (size_t)w * h * sizeof(uint16_t));
        return;
    }
    const int d = 2 * rad + 1;
    const uint32_t recip = (uint32_t)(((1ULL << 24) + d / 2) / d);
    memset(col_acc, 0, (size_t)w * sizeof(int32_t));
    for (int k = 0; k <= rad && k < h; ++k) {
        const uint16_t *row = src + k * w;
        for (int x = 0; x < w; ++x) col_acc[x] += row[x];
    }
    for (int y = 0; y < h; ++y) {
        uint16_t *out = dst + y * w;
        for (int x = 0; x < w; ++x) {
            out[x] = (uint16_t)(((uint64_t)col_acc[x] * recip + (1ULL << 23)) >> 24);
        }
        int add_y = y + rad + 1;
        int sub_y = y - rad;
        if (add_y < h) {
            const uint16_t *ar = src + add_y * w;
            for (int x = 0; x < w; ++x) col_acc[x] += ar[x];
        }
        if (sub_y >= 0) {
            const uint16_t *sr = src + sub_y * w;
            for (int x = 0; x < w; ++x) col_acc[x] -= sr[x];
        }
    }
}

static void blur_channel_3pass(uint16_t *buf, uint16_t *tmp, int32_t *col_acc, int w, int h, float sigma) {
    // SVG / W3C 3-pass box approximation matching Gaussian sigma.
    float ideal_d = sigma * 2.0f; // sqrt(12*sigma^2/3 + 1) ≈ 2*sigma for glow >= 2
    if (sigma >= 0.5f) {
        float w_f = sqrtf(4.0f * sigma * sigma + 1.0f);
        int wl = (int)floorf(w_f);
        if ((wl & 1) == 0) wl--;
        if (wl < 1) wl = 1;
        int wu = wl + 2;
        float m_f = (12.0f * sigma * sigma - 3.0f * wl * wl - 12.0f * wl - 9.0f) / (-4.0f * wl - 4.0f);
        int m = (int)llround(m_f);
        if (m < 0) m = 0;
        if (m > 3) m = 3;
        for (int p = 0; p < 3; ++p) {
            int rad = ((p < m ? wl : wu) - 1) / 2;
            if (rad <= 0) continue;
            box_blur_h(buf, tmp, w, h, rad);
            box_blur_v(tmp, buf, w, h, rad, col_acc);
        }
        (void)ideal_d;
    }
}

static void render_background(
    byte *wr, byte *wg, byte *wb,
    const byte *sr, const byte *sg, const byte *sb,
    const byte *vig, int w, int h,
    int bg_enabled, int bg_motion, int bx, int by, int bw, int bh
) {
    const int n = w * h;
    if (!bg_enabled) {
        memset(wr, 0, (size_t)n);
        memset(wg, 0, (size_t)n);
        memset(wb, 0, (size_t)n);
        return;
    }
    if (!bg_motion || (bx == 0 && by == 0 && bw == w && bh == h)) {
        memcpy(wr, sr, (size_t)n);
        memcpy(wg, sg, (size_t)n);
        memcpy(wb, sb, (size_t)n);
        if (bg_motion && vig) {
            const __m256i zero = _mm256_setzero_si256();
            for (int i = 0; i + 31 < n; i += 32) {
                __m256i v = _mm256_loadu_si256((const __m256i *)(vig + i));
                if (_mm256_testz_si256(v, v)) continue;
                __m256i vlo = _mm256_unpacklo_epi8(v, zero);
                __m256i vhi = _mm256_unpackhi_epi8(v, zero);
                byte *planes[3] = {wr + i, wg + i, wb + i};
                for (int c = 0; c < 3; ++c) {
                    __m256i p = _mm256_loadu_si256((const __m256i *)planes[c]);
                    __m256i lo = mix16(_mm256_unpacklo_epi8(p, zero), zero, vlo);
                    __m256i hi = mix16(_mm256_unpackhi_epi8(p, zero), zero, vhi);
                    _mm256_storeu_si256((__m256i *)planes[c], _mm256_packus_epi16(lo, hi));
                }
            }
        }
        return;
    }

    const double sx = (double)w / (double)bw;
    const double sy = (double)h / (double)bh;
    const int64_t step_x = (int64_t)llround(sx * 65536.0);
    const int64_t start_fx = (int64_t)llround(((0.5 - (double)bx) * sx - 0.5) * 65536.0);
    const int max_x = w - 1;
    const int max_y = h - 1;

    if (bx <= 0 && by <= 0 && bx + bw >= w && by + bh >= h && (w % 8) == 0 && start_fx >= 0) {
        // Fast AVX2 interior path using 6-bit subpixel weights (sum = 64*64 = 4096 = 1<<12).
        const __m256i v_step = _mm256_set1_epi32((int32_t)(step_x * 8));
        const __m256i v_offs = _mm256_setr_epi32(
            0, (int32_t)step_x, (int32_t)(step_x * 2), (int32_t)(step_x * 3),
            (int32_t)(step_x * 4), (int32_t)(step_x * 5), (int32_t)(step_x * 6), (int32_t)(step_x * 7));
        const __m256i v_max_fx = _mm256_set1_epi32((int32_t)(max_x - 1) << 16);
        const __m256i v_c64 = _mm256_set1_epi32(64);
        const __m256i v_c63 = _mm256_set1_epi32(63);
        const __m256i v_half32 = _mm256_set1_epi32(2048);
        const __m256i v_zero = _mm256_setzero_si256();
        const __m256i v_pack8_mask = _mm256_setr_epi8(
            0, 4, 8, 12, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
            0, 4, 8, 12, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1);

        for (int y = 0; y < h; ++y) {
            double fy_d = ((y + 0.5 - (double)by) * sy) - 0.5;
            if (fy_d < 0.0) fy_d = 0.0;
            if (fy_d > max_y) fy_d = max_y;
            int y0 = (int)fy_d;
            int y1 = y0 < max_y ? y0 + 1 : max_y;
            int wy = (int)llround((fy_d - y0) * 64.0);
            int wy0 = 64 - wy;
            const __m256i v_wy0 = _mm256_set1_epi32(wy0);
            const __m256i v_wy1 = _mm256_set1_epi32(wy);

            const int *sr0 = (const int *)(sr + y0 * w), *sr1 = (const int *)(sr + y1 * w);
            const int *sg0 = (const int *)(sg + y0 * w), *sg1 = (const int *)(sg + y1 * w);
            const int *sb0 = (const int *)(sb + y0 * w), *sb1 = (const int *)(sb + y1 * w);
            byte *dr = wr + y * w, *dg = wg + y * w, *db = wb + y * w;

            __m256i fx = _mm256_add_epi32(_mm256_set1_epi32((int32_t)start_fx), v_offs);
            for (int x = 0; x < w; x += 8, fx = _mm256_add_epi32(fx, v_step)) {
                __m256i cfx = _mm256_min_epi32(_mm256_max_epi32(fx, v_zero), v_max_fx);
                __m256i x0 = _mm256_srai_epi32(cfx, 16);
                __m256i wx = _mm256_and_si256(_mm256_srli_epi32(cfx, 10), v_c63);
                __m256i wx0 = _mm256_sub_epi32(v_c64, wx);
                __m256i w_pair = _mm256_or_si256(wx0, _mm256_slli_epi32(wx, 8));

                const int *bases[6] = {sr0, sr1, sg0, sg1, sb0, sb1};
                byte *dsts[3] = {dr + x, dg + x, db + x};
                for (int c = 0; c < 3; ++c) {
                    __m256i g0 = _mm256_i32gather_epi32(bases[c * 2], x0, 1);
                    __m256i g1 = _mm256_i32gather_epi32(bases[c * 2 + 1], x0, 1);
                    __m256i h0 = _mm256_maddubs_epi16(g0, w_pair); // low 16b of each 32b = lerp row0
                    __m256i h1 = _mm256_maddubs_epi16(g1, w_pair);
                    h0 = _mm256_and_si256(h0, _mm256_set1_epi32(0xFFFF));
                    h1 = _mm256_and_si256(h1, _mm256_set1_epi32(0xFFFF));
                    __m256i acc = _mm256_add_epi32(_mm256_mullo_epi32(h0, v_wy0), _mm256_mullo_epi32(h1, v_wy1));
                    acc = _mm256_srli_epi32(_mm256_add_epi32(acc, v_half32), 12);
                    __m256i b = _mm256_shuffle_epi8(acc, v_pack8_mask);
                    uint32_t lo4 = (uint32_t)_mm_cvtsi128_si32(_mm256_castsi256_si128(b));
                    uint32_t hi4 = (uint32_t)_mm_cvtsi128_si32(_mm256_extracti128_si256(b, 1));
                    uint64_t out8 = (uint64_t)lo4 | ((uint64_t)hi4 << 32);
                    memcpy(dsts[c], &out8, 8);
                }
            }
        }
        if (vig) {
            const __m256i zero = _mm256_setzero_si256();
            for (int i = 0; i + 31 < n; i += 32) {
                __m256i v = _mm256_loadu_si256((const __m256i *)(vig + i));
                if (_mm256_testz_si256(v, v)) continue;
                __m256i vlo = _mm256_unpacklo_epi8(v, zero);
                __m256i vhi = _mm256_unpackhi_epi8(v, zero);
                byte *planes[3] = {wr + i, wg + i, wb + i};
                for (int c = 0; c < 3; ++c) {
                    __m256i p = _mm256_loadu_si256((const __m256i *)planes[c]);
                    __m256i lo = mix16(_mm256_unpacklo_epi8(p, zero), zero, vlo);
                    __m256i hi = mix16(_mm256_unpackhi_epi8(p, zero), zero, vhi);
                    _mm256_storeu_si256((__m256i *)planes[c], _mm256_packus_epi16(lo, hi));
                }
            }
        }
        return;
    }

    for (int y = 0; y < h; ++y) {
        byte *dr = wr + y * w, *dg = wg + y * w, *db = wb + y * w;
        if (y < by || y >= by + bh) {
            memset(dr, 0, (size_t)w);
            memset(dg, 0, (size_t)w);
            memset(db, 0, (size_t)w);
            continue;
        }
        double fy_d = ((y + 0.5 - (double)by) * sy) - 0.5;
        if (fy_d < 0.0) fy_d = 0.0;
        if (fy_d > max_y) fy_d = max_y;
        int y0 = (int)fy_d;
        int y1 = y0 < max_y ? y0 + 1 : max_y;
        int wy = (int)llround((fy_d - y0) * 256.0);
        int wy0 = 256 - wy;

        const byte *sr0 = sr + y0 * w, *sr1 = sr + y1 * w;
        const byte *sg0 = sg + y0 * w, *sg1 = sg + y1 * w;
        const byte *sb0 = sb + y0 * w, *sb1 = sb + y1 * w;
        const byte *vrow = vig ? vig + y * w : NULL;

        int64_t fx = start_fx;
        for (int x = 0; x < w; ++x, fx += step_x) {
            if (x < bx || x >= bx + bw) {
                dr[x] = dg[x] = db[x] = 0;
                continue;
            }
            int64_t cfx = fx;
            if (cfx < 0) cfx = 0;
            int64_t max_fx = ((int64_t)max_x) << 16;
            if (cfx > max_fx) cfx = max_fx;
            int x0 = (int)(cfx >> 16);
            int x1 = x0 < max_x ? x0 + 1 : max_x;
            int wx = (int)((cfx & 0xFFFF) >> 8);
            int wx0 = 256 - wx;

            int w00 = wx0 * wy0, w10 = wx * wy0, w01 = wx0 * wy, w11 = wx * wy;
            int r = (sr0[x0]*w00 + sr0[x1]*w10 + sr1[x0]*w01 + sr1[x1]*w11 + 32768) >> 16;
            int g = (sg0[x0]*w00 + sg0[x1]*w10 + sg1[x0]*w01 + sg1[x1]*w11 + 32768) >> 16;
            int b = (sb0[x0]*w00 + sb0[x1]*w10 + sb1[x0]*w01 + sb1[x1]*w11 + 32768) >> 16;
            if (vrow && vrow[x]) {
                int va = vrow[x];
                r = blend_u8(r, 0, va);
                g = blend_u8(g, 0, va);
                b = blend_u8(b, 0, va);
            }
            dr[x] = (byte)r;
            dg[x] = (byte)g;
            db[x] = (byte)b;
        }
    }
}

static void apply_edge_aura(
    byte *wr, byte *wg, byte *wb, const uint16_t *edge_falloff, int w, int h,
    int er, int eg, int eb, double alpha_peak
) {
    if (!edge_falloff || alpha_peak <= 0.0) return;
    const uint32_t peak_q16 = (uint32_t)llround(alpha_peak * 255.0 * 65536.0 / 65535.0);
    const int n = w * h;
    const __m256i zero = _mm256_setzero_si256();
    const __m256i cr = _mm256_set1_epi16(er);
    const __m256i cg = _mm256_set1_epi16(eg);
    const __m256i cb = _mm256_set1_epi16(eb);
    const __m256i half = _mm256_set1_epi32(32768);
    const __m256i mul = _mm256_set1_epi32((int32_t)llround(alpha_peak * 255.0));
    int i = 0;
    for (; i + 15 < n; i += 16) {
        __m256i f = _mm256_loadu_si256((const __m256i *)(edge_falloff + i));
        if (_mm256_testz_si256(f, f)) continue;
        __m256i f_lo = _mm256_cvtepu16_epi32(_mm256_castsi256_si128(f));
        __m256i f_hi = _mm256_cvtepu16_epi32(_mm256_extracti128_si256(f, 1));
        __m256i a_lo = _mm256_srli_epi32(_mm256_add_epi32(_mm256_mullo_epi32(f_lo, mul), half), 16);
        __m256i a_hi = _mm256_srli_epi32(_mm256_add_epi32(_mm256_mullo_epi32(f_hi, mul), half), 16);
        __m256i a16 = _mm256_permute4x64_epi64(_mm256_packus_epi32(a_lo, a_hi), 0xd8);
        byte *planes[3] = {wr + i, wg + i, wb + i};
        __m256i cols[3] = {cr, cg, cb};
        for (int c = 0; c < 3; ++c) {
            __m128i p8 = _mm_loadu_si128((const __m128i *)planes[c]);
            __m256i p16 = _mm256_cvtepu8_epi16(p8);
            __m256i res = mix16(p16, cols[c], a16);
            __m256i packed = _mm256_permute4x64_epi64(_mm256_packus_epi16(res, zero), 0xd8);
            _mm_storeu_si128((__m128i *)planes[c], _mm256_castsi256_si128(packed));
        }
    }
    (void)peak_q16;
    for (; i < n; ++i) {
        if (!edge_falloff[i]) continue;
        int a = (int)((edge_falloff[i] * (uint32_t)llround(alpha_peak * 255.0) + 32768U) >> 16);
        if (a > 0) {
            wr[i] = blend_u8(wr[i], er, a);
            wg[i] = blend_u8(wg[i], eg, a);
            wb[i] = blend_u8(wb[i], eb, a);
        }
    }
}

static void apply_bottom_mist(
    byte *wr, byte *wg, byte *wb, int w, int h,
    const uint16_t *mist_lin_u16, int mist_top_y,
    const uint16_t *mist_rad_u16, int mist_rad_top,
    int mr, int mg, int mb, double mist_peak
) {
    if (mist_peak <= 0.0) return;
    const int32_t mp255 = (int32_t)llround(mist_peak * 255.0);
    if (mist_lin_u16 && mist_top_y < h) {
        for (int y = mist_top_y; y < h; ++y) {
            int a = (int)((mist_lin_u16[y - mist_top_y] * (uint32_t)mp255 + 32768U) >> 16);
            if (a <= 0) continue;
            blend_const_row_avx2(wr + y * w, w, (byte)mr, a);
            blend_const_row_avx2(wg + y * w, w, (byte)mg, a);
            blend_const_row_avx2(wb + y * w, w, (byte)mb, a);
        }
    }
    if (mist_rad_u16 && mist_rad_top < h) {
        const __m256i zero = _mm256_setzero_si256();
        const __m256i cr = _mm256_set1_epi16(mr);
        const __m256i cg = _mm256_set1_epi16(mg);
        const __m256i cb = _mm256_set1_epi16(mb);
        const __m256i half = _mm256_set1_epi32(32768);
        const __m256i mul = _mm256_set1_epi32(mp255);
        int start = mist_rad_top * w;
        int n = (h - mist_rad_top) * w;
        int i = 0;
        for (; i + 15 < n; i += 16) {
            __m256i f = _mm256_loadu_si256((const __m256i *)(mist_rad_u16 + i));
            if (_mm256_testz_si256(f, f)) continue;
            __m256i f_lo = _mm256_cvtepu16_epi32(_mm256_castsi256_si128(f));
            __m256i f_hi = _mm256_cvtepu16_epi32(_mm256_extracti128_si256(f, 1));
            __m256i a_lo = _mm256_srli_epi32(_mm256_add_epi32(_mm256_mullo_epi32(f_lo, mul), half), 16);
            __m256i a_hi = _mm256_srli_epi32(_mm256_add_epi32(_mm256_mullo_epi32(f_hi, mul), half), 16);
            __m256i a16 = _mm256_permute4x64_epi64(_mm256_packus_epi32(a_lo, a_hi), 0xd8);
            int idx = start + i;
            byte *planes[3] = {wr + idx, wg + idx, wb + idx};
            __m256i cols[3] = {cr, cg, cb};
            for (int c = 0; c < 3; ++c) {
                __m128i p8 = _mm_loadu_si128((const __m128i *)planes[c]);
                __m256i p16 = _mm256_cvtepu8_epi16(p8);
                __m256i res = mix16(p16, cols[c], a16);
                __m256i packed = _mm256_permute4x64_epi64(_mm256_packus_epi16(res, zero), 0xd8);
                _mm_storeu_si128((__m128i *)planes[c], _mm256_castsi256_si128(packed));
            }
        }
        for (; i < n; ++i) {
            int idx = start + i;
            int a = (int)((mist_rad_u16[i] * (uint32_t)mp255 + 32768U) >> 16);
            if (a > 0) {
                wr[idx] = blend_u8(wr[idx], mr, a);
                wg[idx] = blend_u8(wg[idx], mg, a);
                wb[idx] = blend_u8(wb[idx], mb, a);
            }
        }
    }
}

static void render_ribbon(
    byte *wr, byte *wg, byte *wb, int w, int h,
    const float *ribbon_y0, const float *ribbon_y1,
    int x_start, int x_end, int base_y,
    int r0, int g0, int b0, int a0,
    int r1, int g1, int b1, int a1,
    float glow_sigma, uint16_t *scratch
) {
    if (x_start < 0) x_start = 0;
    if (x_end > w) x_end = w;
    if (base_y > h) base_y = h;
    if (x_end <= x_start || base_y <= 0) return;

    int min_y = base_y;
    for (int x = x_start; x < x_end; ++x) {
        int y_a = (int)floorf(ribbon_y0[x]);
        int y_b = (int)floorf(ribbon_y1[x]);
        if (y_a < min_y) min_y = y_a;
        if (y_b < min_y) min_y = y_b;
    }
    int pad = glow_sigma > 0.0f ? (int)ceilf(glow_sigma * 4.0f + 4.0f) : 1;
    int top = clamp_i(min_y - pad, 0, h);
    int bottom = clamp_i(base_y + pad, top, h);
    int sh = bottom - top;
    if (sh <= 0) return;

    if (glow_sigma <= 0.0f) {
        int y_start = clamp_i(min_y, 0, base_y);
        const __m256i zero16 = _mm256_setzero_si256();
        for (int pass = 0; pass < 2; ++pass) {
            const float *ry = pass ? ribbon_y1 : ribbon_y0;
            const byte cr = (byte)(pass ? r1 : r0);
            const byte cg = (byte)(pass ? g1 : g0);
            const byte cb = (byte)(pass ? b1 : b0);
            const int ca = pass ? a1 : a0;
            if (ca <= 0) continue;
            const __m256i vcr = _mm256_set1_epi16(cr);
            const __m256i vcg = _mm256_set1_epi16(cg);
            const __m256i vcb = _mm256_set1_epi16(cb);
            const __m256i vca = _mm256_set1_epi16(ca);
            for (int y = y_start; y < base_y; ++y) {
                byte *dr = wr + y * w, *dg = wg + y * w, *db = wb + y * w;
                const float yf = (float)y;
                const __m256 vyf = _mm256_set1_ps(yf);
                const __m256 vyf1 = _mm256_set1_ps(yf + 1.0f);
                int x = x_start;
                for (; x + 15 < x_end; x += 16) {
                    __m256 f0 = _mm256_loadu_ps(ry + x);
                    __m256 f1 = _mm256_loadu_ps(ry + x + 8);
                    int m_below = _mm256_movemask_ps(_mm256_cmp_ps(f0, vyf1, _CMP_LT_OQ))
                                | (_mm256_movemask_ps(_mm256_cmp_ps(f1, vyf1, _CMP_LT_OQ)) << 8);
                    if (m_below == 0) continue;
                    int m_solid = _mm256_movemask_ps(_mm256_cmp_ps(f0, vyf, _CMP_LE_OQ))
                                | (_mm256_movemask_ps(_mm256_cmp_ps(f1, vyf, _CMP_LE_OQ)) << 8);
                    if (m_solid == 0xFFFF) {
                        __m256i pr = _mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)(dr + x)));
                        __m256i pg = _mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)(dg + x)));
                        __m256i pb = _mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)(db + x)));
                        pr = mix16(pr, vcr, vca);
                        pg = mix16(pg, vcg, vca);
                        pb = mix16(pb, vcb, vca);
                        _mm_storeu_si128((__m128i *)(dr + x), _mm256_castsi256_si128(_mm256_permute4x64_epi64(_mm256_packus_epi16(pr, zero16), 0xd8)));
                        _mm_storeu_si128((__m128i *)(dg + x), _mm256_castsi256_si128(_mm256_permute4x64_epi64(_mm256_packus_epi16(pg, zero16), 0xd8)));
                        _mm_storeu_si128((__m128i *)(db + x), _mm256_castsi256_si128(_mm256_permute4x64_epi64(_mm256_packus_epi16(pb, zero16), 0xd8)));
                        continue;
                    }
                    for (int k = 0; k < 16; ++k) {
                        float fy = ry[x + k];
                        if (fy >= yf + 1.0f) continue;
                        int ea = ca;
                        if (fy > yf) {
                            ea = (int)llround(ca * (yf + 1.0f - fy));
                            if (ea <= 0) continue;
                        }
                        dr[x + k] = blend_u8(dr[x + k], cr, ea);
                        dg[x + k] = blend_u8(dg[x + k], cg, ea);
                        db[x + k] = blend_u8(db[x + k], cb, ea);
                    }
                }
                for (; x < x_end; ++x) {
                    float fy = ry[x];
                    if (fy >= yf + 1.0f) continue;
                    int ea = ca;
                    if (fy > yf) {
                        ea = (int)llround(ca * (yf + 1.0f - fy));
                        if (ea <= 0) continue;
                    }
                    dr[x] = blend_u8(dr[x], cr, ea);
                    dg[x] = blend_u8(dg[x], cg, ea);
                    db[x] = blend_u8(db[x], cb, ea);
                }
            }
        }
        return;
    }

    // Premultiplied wave strip + blurred glow strip (8 * w * sh + w int32s inside scratch).
    const size_t plane_sz = (size_t)w * sh;
    uint16_t *pr = scratch;
    uint16_t *pg = pr + plane_sz;
    uint16_t *pb = pg + plane_sz;
    uint16_t *pa = pb + plane_sz;
    uint16_t *gr = pa + plane_sz;
    uint16_t *gg = gr + plane_sz;
    uint16_t *gb = gg + plane_sz;
    uint16_t *ga = gb + plane_sz;
    uint16_t *tmp = ga + plane_sz;
    int32_t *col_acc = (int32_t *)(tmp + plane_sz);

    memset(pr, 0, plane_sz * 4 * sizeof(uint16_t));
    // Row-major wave 0 + wave 1 premultiplied rasterization (sequential L1 cache writes).
    const int wave_y0 = clamp_i(min_y, top, base_y);
    const int p0r = (r0 * a0 + 128) >> 8, p0g = (g0 * a0 + 128) >> 8, p0b = (b0 * a0 + 128) >> 8;
    for (int y = wave_y0; y < base_y; ++y) {
        size_t row = (size_t)(y - top) * w;
        const float yf = (float)y;
        for (int x = x_start; x < x_end; ++x) {
            float fy0 = ribbon_y0[x];
            if (fy0 < yf + 1.0f) {
                size_t idx = row + x;
                if (fy0 <= yf) {
                    pr[idx] = (uint16_t)p0r; pg[idx] = (uint16_t)p0g; pb[idx] = (uint16_t)p0b; pa[idx] = (uint16_t)a0;
                } else {
                    int ea = (int)llround(a0 * (yf + 1.0f - fy0));
                    if (ea > 0) {
                        pr[idx] = (uint16_t)((r0 * ea + 128) >> 8);
                        pg[idx] = (uint16_t)((g0 * ea + 128) >> 8);
                        pb[idx] = (uint16_t)((b0 * ea + 128) >> 8);
                        pa[idx] = (uint16_t)ea;
                    }
                }
            }
            float fy1 = ribbon_y1[x];
            if (fy1 < yf + 1.0f) {
                int ea = a1;
                if (fy1 > yf) ea = (int)llround(a1 * (yf + 1.0f - fy1));
                if (ea > 0) {
                    size_t idx = row + x;
                    int inv = 255 - ea;
                    pr[idx] = (uint16_t)(((r1 * ea + 128) >> 8) + ((pr[idx] * inv + 128) >> 8));
                    pg[idx] = (uint16_t)(((g1 * ea + 128) >> 8) + ((pg[idx] * inv + 128) >> 8));
                    pb[idx] = (uint16_t)(((b1 * ea + 128) >> 8) + ((pb[idx] * inv + 128) >> 8));
                    int na = ea + ((pa[idx] * inv + 128) >> 8);
                    pa[idx] = (uint16_t)(na > 255 ? 255 : na);
                }
            }
        }
    }

    if (glow_sigma >= 3.0f && (w & 1) == 0 && sh >= 4) {
        const int gw = w >> 1;
        const int gh = sh >> 1;
        const size_t g_sz = (size_t)gw * gh;
        uint16_t *ds_r = gr, *ds_g = ds_r + g_sz, *ds_b = ds_g + g_sz, *ds_a = ds_b + g_sz;
        uint16_t *ds_tmp = ds_a + g_sz;
        int32_t *ds_acc = (int32_t *)(ds_tmp + g_sz);
        for (int gy = 0; gy < gh; ++gy) {
            const size_t s0 = (size_t)(gy * 2) * w, s1 = s0 + w;
            const size_t gd = (size_t)gy * gw;
            for (int gx = 0; gx < gw; ++gx) {
                int sx = gx * 2;
                ds_r[gd + gx] = (uint16_t)((pr[s0+sx] + pr[s0+sx+1] + pr[s1+sx] + pr[s1+sx+1] + 2) >> 2);
                ds_g[gd + gx] = (uint16_t)((pg[s0+sx] + pg[s0+sx+1] + pg[s1+sx] + pg[s1+sx+1] + 2) >> 2);
                ds_b[gd + gx] = (uint16_t)((pb[s0+sx] + pb[s0+sx+1] + pb[s1+sx] + pb[s1+sx+1] + 2) >> 2);
                ds_a[gd + gx] = (uint16_t)((pa[s0+sx] + pa[s0+sx+1] + pa[s1+sx] + pa[s1+sx+1] + 2) >> 2);
            }
        }
        const float half_sigma = glow_sigma * 0.5f;
        blur_channel_3pass(ds_r, ds_tmp, ds_acc, gw, gh, half_sigma);
        blur_channel_3pass(ds_g, ds_tmp, ds_acc, gw, gh, half_sigma);
        blur_channel_3pass(ds_b, ds_tmp, ds_acc, gw, gh, half_sigma);
        blur_channel_3pass(ds_a, ds_tmp, ds_acc, gw, gh, half_sigma);

        for (int y = top; y < bottom; ++y) {
            int sy = y - top;
            float fy = (sy + 0.5f) * 0.5f - 0.5f;
            if (fy < 0.0f) fy = 0.0f;
            if (fy > gh - 1) fy = (float)(gh - 1);
            int gy0 = (int)fy, gy1 = gy0 < gh - 1 ? gy0 + 1 : gy0;
            int wy = (int)llround((fy - gy0) * 64.0f), wy0 = 64 - wy;
            size_t row0 = (size_t)gy0 * gw, row1 = (size_t)gy1 * gw;
            size_t s_off = (size_t)sy * w, c_off = (size_t)y * w;
            for (int x = 0; x < w; ++x) {
                int gx0 = (x > 0 ? (x - 1) >> 1 : 0);
                int gx1 = (x + 1 < w ? (x + 1) >> 1 : gw - 1);
                int wx = (x & 1) ? 16 : 48; // 0.25 or 0.75 blend between half-res centers
                int wx0 = 64 - wx;
                if (x == 0 || x == w - 1) { wx0 = 64; wx = 0; }
                int w00 = wx0 * wy0, w10 = wx * wy0, w01 = wx0 * wy, w11 = wx * wy;
                int ga_v = (ds_a[row0+gx0]*w00 + ds_a[row0+gx1]*w10 + ds_a[row1+gx0]*w01 + ds_a[row1+gx1]*w11 + 2048) >> 12;
                int r = wr[c_off + x], g = wg[c_off + x], b = wb[c_off + x];
                if (ga_v > 0) {
                    int gr_v = (ds_r[row0+gx0]*w00 + ds_r[row0+gx1]*w10 + ds_r[row1+gx0]*w01 + ds_r[row1+gx1]*w11 + 2048) >> 12;
                    int gg_v = (ds_g[row0+gx0]*w00 + ds_g[row0+gx1]*w10 + ds_g[row1+gx0]*w01 + ds_g[row1+gx1]*w11 + 2048) >> 12;
                    int gb_v = (ds_b[row0+gx0]*w00 + ds_b[row0+gx1]*w10 + ds_b[row1+gx0]*w01 + ds_b[row1+gx1]*w11 + 2048) >> 12;
                    int inv = 255 - ga_v;
                    r = clamp_i(gr_v + ((r * inv + 128) >> 8), 0, 255);
                    g = clamp_i(gg_v + ((g * inv + 128) >> 8), 0, 255);
                    b = clamp_i(gb_v + ((b * inv + 128) >> 8), 0, 255);
                }
                int wa_v = pa[s_off + x];
                if (wa_v > 0) {
                    int inv = 255 - wa_v;
                    r = clamp_i(pr[s_off + x] + ((r * inv + 128) >> 8), 0, 255);
                    g = clamp_i(pg[s_off + x] + ((g * inv + 128) >> 8), 0, 255);
                    b = clamp_i(pb[s_off + x] + ((b * inv + 128) >> 8), 0, 255);
                }
                wr[c_off + x] = (byte)r;
                wg[c_off + x] = (byte)g;
                wb[c_off + x] = (byte)b;
            }
        }
        return;
    }

    memcpy(gr, pr, plane_sz * 4 * sizeof(uint16_t));
    blur_channel_3pass(gr, tmp, col_acc, w, sh, glow_sigma);
    blur_channel_3pass(gg, tmp, col_acc, w, sh, glow_sigma);
    blur_channel_3pass(gb, tmp, col_acc, w, sh, glow_sigma);
    blur_channel_3pass(ga, tmp, col_acc, w, sh, glow_sigma);

    for (int y = top; y < bottom; ++y) {
        size_t s_off = (size_t)(y - top) * w;
        size_t c_off = (size_t)y * w;
        for (int x = 0; x < w; ++x) {
            size_t si = s_off + x;
            size_t ci = c_off + x;
            int ga_v = ga[si], wa_v = pa[si];
            int r = wr[ci], g = wg[ci], b = wb[ci];
            if (ga_v > 0) {
                int inv = 255 - ga_v;
                r = clamp_i(gr[si] + ((r * inv + 128) >> 8), 0, 255);
                g = clamp_i(gg[si] + ((g * inv + 128) >> 8), 0, 255);
                b = clamp_i(gb[si] + ((b * inv + 128) >> 8), 0, 255);
            }
            if (wa_v > 0) {
                int inv = 255 - wa_v;
                r = clamp_i(pr[si] + ((r * inv + 128) >> 8), 0, 255);
                g = clamp_i(pg[si] + ((g * inv + 128) >> 8), 0, 255);
                b = clamp_i(pb[si] + ((b * inv + 128) >> 8), 0, 255);
            }
            wr[ci] = (byte)r;
            wg[ci] = (byte)g;
            wb[ci] = (byte)b;
        }
    }
}

static void apply_mask_overlay(
    byte *wr, byte *wg, byte *wb, int w,
    const byte *mask, int mask_top, int mask_h,
    const byte *col_r, const byte *col_g, const byte *col_b, int grad_cols
) {
    if (!mask || mask_h <= 0) return;
    for (int row = 0; row < mask_h; ++row) {
        int y = mask_top + row;
        const byte *m = mask + row * w;
        byte *dr = wr + y * w, *dg = wg + y * w, *db = wb + y * w;
        for (int x = 0; x < w; ++x) {
            int a = m[x];
            if (!a) continue;
            int ci = grad_cols ? x : 0;
            dr[x] = blend_u8(dr[x], col_r[ci], a);
            dg[x] = blend_u8(dg[x], col_g[ci], a);
            db[x] = blend_u8(db[x], col_b[ci], a);
        }
    }
}

static void apply_rgba_box(
    byte *wr, byte *wg, byte *wb, int w, int h,
    const byte *rgba, int bw, int bh, int dst_x, int dst_y
) {
    if (!rgba || bw <= 0 || bh <= 0) return;
    int x0 = clamp_i(dst_x, 0, w), x1 = clamp_i(dst_x + bw, 0, w);
    int y0 = clamp_i(dst_y, 0, h), y1 = clamp_i(dst_y + bh, 0, h);
    for (int y = y0; y < y1; ++y) {
        const byte *src = rgba + ((y - dst_y) * bw + (x0 - dst_x)) * 4;
        byte *dr = wr + y * w, *dg = wg + y * w, *db = wb + y * w;
        for (int x = x0; x < x1; ++x, src += 4) {
            int a = src[3];
            if (!a) continue;
            dr[x] = blend_u8(dr[x], src[0], a);
            dg[x] = blend_u8(dg[x], src[1], a);
            db[x] = blend_u8(db[x], src[2], a);
        }
    }
}

static void render_particles(
    byte *wr, byte *wg, byte *wb, int w, int h,
    double seconds, double particles_amt, double energy,
    int mr, int mg, int mb, int er, int eg, int eb
) {
    if (particles_amt <= 0.0) return;
    const double scale = w / 1920.0;
    const double two_pi = 6.283185307179586;

    for (int i = 0; i < 42; ++i) {
        double h0 = hash01(i, 1.0);
        double h1 = hash01(i, 2.0);
        double h2 = hash01(i, 3.0);
        double h3 = hash01(i, 4.0);
        double vy = 32.0 + 58.0 * h2;
        double vx = 10.0 + 18.0 * (h3 - 0.35);
        double mod_y = fmod(h1 * 1160.0 + vy * seconds, 1160.0);
        if (mod_y < 0.0) mod_y += 1160.0;
        double py = 1120.0 - mod_y;
        double sway = 18.0 * (0.4 + 0.6 * h2) * sin(seconds * (0.7 + 0.6 * h3) + h0 * two_pi);
        double mod_x = fmod(h0 * 2000.0 + vx * seconds + sway, 2000.0);
        if (mod_x < 0.0) mod_x += 2000.0;
        double px = mod_x - 40.0;
        double f1 = (py + 20.0) / 160.0; if (f1 < 0.0) f1 = 0.0; if (f1 > 1.0) f1 = 1.0;
        double f2 = (1100.0 - py) / 120.0; if (f2 < 0.0) f2 = 0.0; if (f2 > 1.0) f2 = 1.0;
        double edge_fade = f1 * f2;
        double twinkle = 0.65 + 0.35 * sin(seconds * (1.8 + 2.2 * h3) + i * 1.7);
        double alpha = particles_amt * (0.18 + 0.42 * h2) * twinkle * (0.75 + 0.55 * energy) * edge_fade;
        if (alpha > 0.90) alpha = 0.90;
        if (alpha <= 0.005) continue;

        double mix_t = 0.20 + 0.55 * h2;
        int cr = (int)llround((1.0 - mix_t) * er + mix_t * mr);
        int cg = (int)llround((1.0 - mix_t) * eg + mix_t * mg);
        int cb = (int)llround((1.0 - mix_t) * eb + mix_t * mb);
        double cx = px * scale;
        double cy = py * scale;

        if ((i & 3) == 0) {
            double length = (18.0 + 28.0 * h2) * (1.0 + 0.35 * energy) * scale;
            double thickness = (1.4 + 1.4 * h2) * scale;
            double angle = atan2(-vy, vx);
            double dx = cos(angle) * length * 0.5;
            double dy = sin(angle) * length * 0.5;
            float x1 = (float)(cx - dx), y1 = (float)(cy - dy);
            float x2 = (float)(cx + dx), y2 = (float)(cy + dy);
            float sx = x2 - x1, sy = y2 - y1;
            float len2 = sx * sx + sy * sy;
            float inv_len2 = len2 > 1e-6f ? 1.0f / len2 : 0.0f;

            const double passes[2][2] = {{thickness * 2.6, 0.20}, {thickness, 0.78}};
            for (int p = 0; p < 2; ++p) {
                int a_u8 = (int)llround(alpha * passes[p][1] * 255.0);
                if (a_u8 <= 0) continue;
                float r_cap = (float)(passes[p][0] * 0.5);
                int xmin = clamp_i((int)floorf((x1 < x2 ? x1 : x2) - r_cap - 1.0f), 0, w - 1);
                int xmax = clamp_i((int)ceilf((x1 > x2 ? x1 : x2) + r_cap + 1.0f), 0, w - 1);
                int ymin = clamp_i((int)floorf((y1 < y2 ? y1 : y2) - r_cap - 1.0f), 0, h - 1);
                int ymax = clamp_i((int)ceilf((y1 > y2 ? y1 : y2) + r_cap + 1.0f), 0, h - 1);
                for (int y = ymin; y <= ymax; ++y) {
                    float py_f = y + 0.5f;
                    byte *dr = wr + y * w, *dg = wg + y * w, *db = wb + y * w;
                    for (int x = xmin; x <= xmax; ++x) {
                        float px_f = x + 0.5f;
                        float t = ((px_f - x1) * sx + (py_f - y1) * sy) * inv_len2;
                        if (t < 0.0f) t = 0.0f;
                        if (t > 1.0f) t = 1.0f;
                        float rx = px_f - (x1 + t * sx);
                        float ry = py_f - (y1 + t * sy);
                        float dist = sqrtf(rx * rx + ry * ry);
                        float cov = r_cap + 0.5f - dist;
                        if (cov <= 0.0f) continue;
                        if (cov > 1.0f) cov = 1.0f;
                        int ea = (int)llround(a_u8 * cov);
                        if (ea > 0) {
                            dr[x] = blend_u8(dr[x], cr, ea);
                            dg[x] = blend_u8(dg[x], cg, ea);
                            db[x] = blend_u8(db[x], cb, ea);
                        }
                    }
                }
            }
        } else {
            double radius = (1.6 + 3.2 * pow(h2, 1.3)) * (1.0 + 0.25 * energy) * scale;
            const double passes[2][2] = {{radius * 2.4, 0.22}, {radius, 0.85}};
            for (int p = 0; p < 2; ++p) {
                int a_u8 = (int)llround(alpha * passes[p][1] * 255.0);
                if (a_u8 <= 0) continue;
                float pr = (float)passes[p][0];
                int xmin = clamp_i((int)floorf((float)cx - pr - 1.0f), 0, w - 1);
                int xmax = clamp_i((int)ceilf((float)cx + pr + 1.0f), 0, w - 1);
                int ymin = clamp_i((int)floorf((float)cy - pr - 1.0f), 0, h - 1);
                int ymax = clamp_i((int)ceilf((float)cy + pr + 1.0f), 0, h - 1);
                for (int y = ymin; y <= ymax; ++y) {
                    float dy_f = (y + 0.5f) - (float)cy;
                    byte *dr = wr + y * w, *dg = wg + y * w, *db = wb + y * w;
                    for (int x = xmin; x <= xmax; ++x) {
                        float dx_f = (x + 0.5f) - (float)cx;
                        float dist = sqrtf(dx_f * dx_f + dy_f * dy_f);
                        float cov = pr + 0.5f - dist;
                        if (cov <= 0.0f) continue;
                        if (cov > 1.0f) cov = 1.0f;
                        int ea = (int)llround(a_u8 * cov);
                        if (ea > 0) {
                            dr[x] = blend_u8(dr[x], cr, ea);
                            dg[x] = blend_u8(dg[x], cg, ea);
                            db[x] = blend_u8(db[x], cb, ea);
                        }
                    }
                }
            }
        }
    }
}

static void rgb_to_yuv420p(
    const byte *wr, const byte *wg, const byte *wb, int w, int h,
    byte *out_y, int sy, byte *out_u, int su, byte *out_v, int sv
) {
    // Limited-range BT.601 matching ffmpeg format=yuv420p & cyber_mix.py.
    const __m256i zero = _mm256_setzero_si256();
    const __m256i c66 = _mm256_set1_epi16(66);
    const __m256i c129 = _mm256_set1_epi16(129);
    const __m256i c25 = _mm256_set1_epi16(25);
    const __m256i c128 = _mm256_set1_epi16(128);
    const __m256i c16 = _mm256_set1_epi16(16);
    const __m256i c235 = _mm256_set1_epi16(235);

    for (int y = 0; y < h; ++y) {
        const byte *r = wr + y * w, *g = wg + y * w, *b = wb + y * w;
        byte *dy = out_y + y * sy;
        int x = 0;
        for (; x + 15 < w; x += 16) {
            __m256i vr = _mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)(r + x)));
            __m256i vg = _mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)(g + x)));
            __m256i vb = _mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)(b + x)));
            __m256i vy = _mm256_add_epi16(_mm256_mullo_epi16(vr, c66),
                         _mm256_add_epi16(_mm256_mullo_epi16(vg, c129),
                         _mm256_add_epi16(_mm256_mullo_epi16(vb, c25), c128)));
            vy = _mm256_add_epi16(_mm256_srli_epi16(vy, 8), c16);
            vy = _mm256_min_epi16(vy, c235);
            __m256i p = _mm256_permute4x64_epi64(_mm256_packus_epi16(vy, zero), 0xd8);
            _mm_storeu_si128((__m128i *)(dy + x), _mm256_castsi256_si128(p));
        }
        for (; x < w; ++x) {
            int yv = ((66 * r[x] + 129 * g[x] + 25 * b[x] + 128) >> 8) + 16;
            dy[x] = (byte)(yv > 235 ? 235 : yv);
        }
    }

    const __m256i cu_r = _mm256_set1_epi16(-38);
    const __m256i cu_g = _mm256_set1_epi16(-74);
    const __m256i cu_b = _mm256_set1_epi16(112);
    const __m256i cv_r = _mm256_set1_epi16(112);
    const __m256i cv_g = _mm256_set1_epi16(-94);
    const __m256i cv_b = _mm256_set1_epi16(-18);
    const __m256i c240 = _mm256_set1_epi16(240);
    const __m256i c16_signed = _mm256_set1_epi16(16);
    const __m256i c2 = _mm256_set1_epi16(2);
    const __m256i ones = _mm256_set1_epi8(1);

    for (int y = 0; y < h; y += 2) {
        const byte *r0 = wr + y * w, *r1 = r0 + w;
        const byte *g0 = wg + y * w, *g1 = g0 + w;
        const byte *b0 = wb + y * w, *b1 = b0 + w;
        byte *du = out_u + (y >> 1) * su;
        byte *dv = out_v + (y >> 1) * sv;
        int x = 0;
        for (; x + 31 < w; x += 32) {
            // Pairwise sum of adjacent horizontal pixels via maddubs(u8, 1), then add rows + 2 >> 2.
            __m256i rs = _mm256_add_epi16(
                _mm256_maddubs_epi16(_mm256_loadu_si256((const __m256i *)(r0 + x)), ones),
                _mm256_maddubs_epi16(_mm256_loadu_si256((const __m256i *)(r1 + x)), ones));
            __m256i gs = _mm256_add_epi16(
                _mm256_maddubs_epi16(_mm256_loadu_si256((const __m256i *)(g0 + x)), ones),
                _mm256_maddubs_epi16(_mm256_loadu_si256((const __m256i *)(g1 + x)), ones));
            __m256i bs = _mm256_add_epi16(
                _mm256_maddubs_epi16(_mm256_loadu_si256((const __m256i *)(b0 + x)), ones),
                _mm256_maddubs_epi16(_mm256_loadu_si256((const __m256i *)(b1 + x)), ones));
            rs = _mm256_srli_epi16(_mm256_add_epi16(rs, c2), 2);
            gs = _mm256_srli_epi16(_mm256_add_epi16(gs, c2), 2);
            bs = _mm256_srli_epi16(_mm256_add_epi16(bs, c2), 2);

            __m256i vu = _mm256_add_epi16(_mm256_mullo_epi16(rs, cu_r),
                         _mm256_add_epi16(_mm256_mullo_epi16(gs, cu_g),
                         _mm256_add_epi16(_mm256_mullo_epi16(bs, cu_b), c128)));
            vu = _mm256_add_epi16(_mm256_srai_epi16(vu, 8), c128);
            vu = _mm256_min_epi16(_mm256_max_epi16(vu, c16_signed), c240);
            __m256i pu = _mm256_permute4x64_epi64(_mm256_packus_epi16(vu, zero), 0xd8);
            _mm_storeu_si128((__m128i *)(du + (x >> 1)), _mm256_castsi256_si128(pu));

            __m256i vv = _mm256_add_epi16(_mm256_mullo_epi16(rs, cv_r),
                         _mm256_add_epi16(_mm256_mullo_epi16(gs, cv_g),
                         _mm256_add_epi16(_mm256_mullo_epi16(bs, cv_b), c128)));
            vv = _mm256_add_epi16(_mm256_srai_epi16(vv, 8), c128);
            vv = _mm256_min_epi16(_mm256_max_epi16(vv, c16_signed), c240);
            __m256i pv = _mm256_permute4x64_epi64(_mm256_packus_epi16(vv, zero), 0xd8);
            _mm_storeu_si128((__m128i *)(dv + (x >> 1)), _mm256_castsi256_si128(pv));
        }
        for (; x < w; x += 2) {
            int rm = (r0[x] + r0[x+1] + r1[x] + r1[x+1] + 2) >> 2;
            int gm = (g0[x] + g0[x+1] + g1[x] + g1[x+1] + 2) >> 2;
            int bm = (b0[x] + b0[x+1] + b1[x] + b1[x+1] + 2) >> 2;
            int u = ((-38*rm - 74*gm + 112*bm + 128) >> 8) + 128;
            int v = ((112*rm - 94*gm - 18*bm + 128) >> 8) + 128;
            du[x >> 1] = (byte)clamp_i(u, 16, 240);
            dv[x >> 1] = (byte)clamp_i(v, 16, 240);
        }
    }
}

typedef struct {
    int width, height;
    const byte *src_r, *src_g, *src_b;
    const byte *vig;
    const uint16_t *edge_falloff;
    const uint16_t *mist_lin_u16;
    int mist_top_y;
    const uint16_t *mist_rad_u16;
    int mist_rad_top;
    byte *work_r, *work_g, *work_b;
    uint16_t *ribbon_scratch;

    // Per-frame controls
    int bg_enabled, bg_motion, bx, by, bw, bh;
    double seconds, energy;
    double edge_alpha_peak, mist_peak, particles_amt;
    int mr, mg, mb, er, eg, eb; // main and end rgb
    int mist_r, mist_g, mist_b;

    int has_ribbon;
    const float *ribbon_y0, *ribbon_y1;
    int rx_start, rx_end, r_base_y, r_a0, r_a1;
    float r_glow_sigma;

    int has_mask;
    const byte *wave_mask;
    int mask_top, mask_h, grad_cols;
    const byte *wave_col_r, *wave_col_g, *wave_col_b;

    const byte *art_rgba;
    int art_w, art_h, art_x, art_y;

    const byte *text_rgba;
    int text_w, text_h, text_x, text_y;

    byte *out_y, *out_u, *out_v;
    int stride_y, stride_u, stride_v;
} AuraFrameParams;

__declspec(dllexport) void compose_aura(const AuraFrameParams *p) {
    const int w = p->width, h = p->height;
    render_background(
        p->work_r, p->work_g, p->work_b,
        p->src_r, p->src_g, p->src_b,
        p->vig, w, h,
        p->bg_enabled, p->bg_motion, p->bx, p->by, p->bw, p->bh
    );
    if (p->edge_alpha_peak > 0.0) {
        apply_edge_aura(p->work_r, p->work_g, p->work_b, p->edge_falloff, w, h,
                        p->er, p->eg, p->eb, p->edge_alpha_peak);
    }
    if (p->mist_peak > 0.0) {
        apply_bottom_mist(p->work_r, p->work_g, p->work_b, w, h,
                          p->mist_lin_u16, p->mist_top_y,
                          p->mist_rad_u16, p->mist_rad_top,
                          p->mist_r, p->mist_g, p->mist_b, p->mist_peak);
    }
    if (p->has_ribbon) {
        render_ribbon(p->work_r, p->work_g, p->work_b, w, h,
                      p->ribbon_y0, p->ribbon_y1,
                      p->rx_start, p->rx_end, p->r_base_y,
                      p->er, p->eg, p->eb, p->r_a0,
                      p->mr, p->mg, p->mb, p->r_a1,
                      p->r_glow_sigma, p->ribbon_scratch);
    } else if (p->has_mask) {
        apply_mask_overlay(p->work_r, p->work_g, p->work_b, w,
                           p->wave_mask, p->mask_top, p->mask_h,
                           p->wave_col_r, p->wave_col_g, p->wave_col_b, p->grad_cols);
    }
    if (p->art_rgba) {
        apply_rgba_box(p->work_r, p->work_g, p->work_b, w, h,
                       p->art_rgba, p->art_w, p->art_h, p->art_x, p->art_y);
    }
    if (p->particles_amt > 0.0) {
        render_particles(p->work_r, p->work_g, p->work_b, w, h,
                         p->seconds, p->particles_amt, p->energy,
                         p->mr, p->mg, p->mb, p->er, p->eg, p->eb);
    }
    if (p->text_rgba) {
        apply_rgba_box(p->work_r, p->work_g, p->work_b, w, h,
                       p->text_rgba, p->text_w, p->text_h, p->text_x, p->text_y);
    }
    rgb_to_yuv420p(p->work_r, p->work_g, p->work_b, w, h,
                   p->out_y, p->stride_y, p->out_u, p->stride_u, p->out_v, p->stride_v);
}
