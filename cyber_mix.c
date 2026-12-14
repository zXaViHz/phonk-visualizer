// Build on Windows with zig cc -O3 -march=x86_64_v3 -shared cyber_mix.c -o .runtime/cyber_mix_v3.dll
// One plane per call. Source frames and palette are already limited-range YUV.
#include <immintrin.h>
typedef unsigned char byte;
static inline __m256i mix16(__m256i a, __m256i b, __m256i k) {
    __m256i v = _mm256_add_epi16(_mm256_mullo_epi16(a,_mm256_sub_epi16(_mm256_set1_epi16(255),k)),
                                 _mm256_mullo_epi16(b,k));
    v = _mm256_add_epi16(v,_mm256_set1_epi16(128));
    return _mm256_srli_epi16(_mm256_add_epi16(v,_mm256_srli_epi16(v,8)),8);
}
static inline int blend(int a, int b, int k) {
    unsigned v = a * (255-k) + b*k + 128;
    return (v + (v >> 8)) >> 8;
}
// Center the pixels at 128 so one unsigned-by-signed dot product
// handles each pair. The weights sum to 255, so no pair saturates.
static inline __m256i thin_mix(__m256i pairs, __m256i weights) {
    __m256i v = _mm256_maddubs_epi16(weights, pairs);
    // floor((sum+128)*257/65536) == round(sum/255) for 0..65025.
    v = _mm256_xor_si256(v, _mm256_set1_epi16(-32768));
    return _mm256_mulhi_epu16(v, _mm256_set1_epi16(257));
}
__declspec(dllexport) void compose(byte *restrict out, int stride,
    const byte *restrict rest, const byte *restrict peak, int pitch, int pulse,
    const byte *mask, const byte *colors, int scale, const float *wave,
    const byte *gradient, int aligned) {
    const int w=1920/scale, h=1080/scale;
    if (aligned == 2) {
        const __m256i center = _mm256_set1_epi8(-128);
        const __m256i weights = _mm256_set1_epi16((pulse << 8) | (255-pulse));
        for (int y=0; y<h; ++y) {
            byte *dst=out+y*stride;
            const byte *a=rest+y*w, *b=peak+y*pitch;
            for (int x=0; x<w; x+=32) {
                __m256i u=_mm256_xor_si256(_mm256_loadu_si256((const __m256i*)(a+x)),center);
                __m256i v=_mm256_xor_si256(_mm256_loadu_si256((const __m256i*)(b+x)),center);
                __m256i lo=thin_mix(_mm256_unpacklo_epi8(u,v),weights);
                __m256i hi=thin_mix(_mm256_unpackhi_epi8(u,v),weights);
                _mm256_storeu_si256((__m256i*)(dst+x),_mm256_packus_epi16(lo,hi));
            }
        }
    } else for (int y=0; y<h; ++y) {
        byte *dst=out+y*stride;
        const byte *a=rest+y*w, *b=peak+y*pitch;
        __m256i zero=_mm256_setzero_si256(), k=_mm256_set1_epi16(pulse);
        for (int x=0; x<w; x+=32) {
            __m256i u=_mm256_loadu_si256((const __m256i*)(a+x)), v=_mm256_loadu_si256((const __m256i*)(b+x));
            __m256i lo=mix16(_mm256_unpacklo_epi8(u,zero),_mm256_unpacklo_epi8(v,zero),k);
            __m256i hi=mix16(_mm256_unpackhi_epi8(u,zero),_mm256_unpackhi_epi8(v,zero),k);
            _mm256_storeu_si256((__m256i*)(dst+x),_mm256_packus_epi16(lo,hi));
        }
    }
    if (!aligned) {
        // Work in short horizontal spans. Interior rows have no edge tests
        // and can use the same integer blending as the two background layers.
        for (int x=0; x<w; x+=32) {
            int top=h, inside=0;
            byte ramp[32];
            for (int j=0; j<32; ++j) {
                int ix=(x+j)*scale;
                float front=wave[ix], back=wave[1920+ix];
                int first=(int)((front<back?front:back)-2)/scale;
                int last=(int)((front>back?front:back)+2)/scale+1;
                if (first<top) top=first;
                if (last>inside) inside=last;
                ramp[j]=gradient[ix];
            }
            for (int y=top; y<inside && y<h; ++y) {
                float row=(y+.5f)*scale;
                byte *dst=out+y*stride+x;
                for (int j=0; j<32; ++j) {
                    int ix=(x+j)*scale;
                    float front=wave[ix], back=wave[1920+ix];
                    int v=dst[j];
                    if (row>=back) v=blend(v,colors[22],194);
                    if (row>=back-1 && row<back+1) v=blend(v,colors[24],240);
                    if (row>=front) v=blend(v,ramp[j],235);
                    if (row>=front-1.5f && row<front+1.5f) v=gradient[1920+ix];
                    dst[j]=v;
                }
            }
            __m256i zero=_mm256_setzero_si256(), bg=_mm256_set1_epi16(colors[22]);
            __m256i fg=_mm256_loadu_si256((const __m256i*)ramp);
            for (int y=inside; y<h; ++y) {
                byte *dst=out+y*stride+x;
                __m256i v=_mm256_loadu_si256((const __m256i*)dst);
                __m256i lo=mix16(_mm256_unpacklo_epi8(v,zero),bg,_mm256_set1_epi16(194));
                __m256i hi=mix16(_mm256_unpackhi_epi8(v,zero),bg,_mm256_set1_epi16(194));
                lo=mix16(lo,_mm256_unpacklo_epi8(fg,zero),_mm256_set1_epi16(235));
                hi=mix16(hi,_mm256_unpackhi_epi8(fg,zero),_mm256_set1_epi16(235));
                _mm256_storeu_si256((__m256i*)dst,_mm256_packus_epi16(lo,hi));
            }
        }
    }
    // Each HUD pixel is a palette index 0..10. Shuffle color and alpha in
    // register. For 4:2:0, average all four composited samples at bar edges.
    __m256i lut=_mm256_loadu_si256((const __m256i*)colors);
    __m256i even=_mm256_setr_epi8(0,2,4,6,8,10,12,14,1,3,5,7,9,11,13,15,
                                  0,2,4,6,8,10,12,14,1,3,5,7,9,11,13,15);
    lut=_mm256_permute4x64_epi64(_mm256_shuffle_epi8(lut,even),0xd8);
    __m256i rgb=_mm256_permute2x128_si256(lut,lut,0);
    __m256i alpha=_mm256_permute2x128_si256(lut,lut,0x11);
    const __m256i zero=_mm256_setzero_si256(), ones=_mm256_set1_epi8(1);
    for (int y=0; y<h; ++y) {
        // At 1080p with Thin Aligned (no lightning arcs), top HUD ends by row 98,
        // thin bars start at 573 and end at 994 (bottom HUD ends at 933).
        if (aligned==2 && ((y*scale>=112 && y*scale<560) || y*scale>=1000)) continue;
        const byte *line=mask+y*scale*1920;
        byte *dst=out+y*stride;
        for (int col=0; col<1920; col+=32) {
            __m256i top=_mm256_loadu_si256((const __m256i*)(line+col));
            __m256i bottom=scale==2 ? _mm256_loadu_si256((const __m256i*)(line+col+1920)) : zero;
            __m256i active=_mm256_or_si256(top,bottom);
            if (_mm256_testz_si256(active,active)) continue;
            __m256i pixels;
            if (scale==1) pixels=_mm256_loadu_si256((const __m256i*)(dst+col));
            else {
                __m128i uv=_mm_loadu_si128((const __m128i*)(dst+col/2));
                pixels=_mm256_mullo_epi16(_mm256_cvtepu8_epi16(uv),_mm256_set1_epi16(257));
            }
            __m256i sum=zero;
            for (int r=0; r<scale; ++r) {
                __m256i ids=r ? bottom : top;
                __m256i c=_mm256_shuffle_epi8(rgb,ids), k=_mm256_shuffle_epi8(alpha,ids);
                __m256i lo=mix16(_mm256_unpacklo_epi8(pixels,zero),_mm256_unpacklo_epi8(c,zero),_mm256_unpacklo_epi8(k,zero));
                __m256i hi=mix16(_mm256_unpackhi_epi8(pixels,zero),_mm256_unpackhi_epi8(c,zero),_mm256_unpackhi_epi8(k,zero));
                __m256i result=_mm256_packus_epi16(lo,hi);
                if (scale==1) _mm256_storeu_si256((__m256i*)(dst+col),result);
                else sum=_mm256_add_epi16(sum,_mm256_maddubs_epi16(result,ones));
            }
            if (scale==2) {
                sum=_mm256_srli_epi16(_mm256_add_epi16(sum,_mm256_set1_epi16(2)),2);
                _mm_storeu_si128((__m128i*)(dst+col/2),_mm_packus_epi16(_mm256_castsi256_si128(sum),_mm256_extracti128_si256(sum,1)));
            }
        }
    }
}
