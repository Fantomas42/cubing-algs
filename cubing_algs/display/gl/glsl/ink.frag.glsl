/*
 * How much ink every pixel takes: the seen edges, then the hidden ones.
 * It is the share of a disc around the pixel which is of another side, or
 * of another piece: half of it on an edge, and nothing a radius away.
 * What color any of it is has no say in it.
 */
uniform sampler2D traces;
uniform vec2 ink_size;
uniform float ink_reach;
uniform float share;

out vec4 f_color;

const int INK_TAPS = 40;

// How many of them go around the disc: most of a picture stops there.
const int INK_RING = 8;
const float GOLDEN_ANGLE = 2.39996;

// The share an edge starts being inked at, and the one it is black from.
// Between the two there is no more than a pixel.
const float INKED = 0.26;

void main()
{
    // A number halfway between two pieces is the one of a third: what is
    // read is what was written, nothing being blended
    vec2 last = vec2(textureSize(traces, 0) - 1);
    vec2 scale = vec2(textureSize(traces, 0)) / ink_size;
    vec4 here = texelFetch(traces, ivec2(gl_FragCoord.xy * scale), 0);
    vec2 other = vec2(0.0);

    for (int i = INK_TAPS - 1; i >= 0; i--) {
        float away = ink_reach * sqrt((float(i) + 0.5) / float(INK_TAPS));
        float angle = float(i) * GOLDEN_ANGLE;
        vec2 place = gl_FragCoord.xy + away * vec2(cos(angle), sin(angle));
        vec4 there = texelFetch(
            traces, ivec2(clamp(place * scale, vec2(0.0), last)), 0
        );

        other += vec2(
            here.rg == there.rg ? 0.0 : 1.0, here.ba == there.ba ? 0.0 : 1.0
        );

        if (i == INK_TAPS - INK_RING && other == vec2(0.0)) {
            break;
        }
    }

    float soft = 0.3 / ink_reach;

    f_color = vec4(share * smoothstep(
        vec2(INKED - soft), vec2(INKED + soft), other / float(INK_TAPS)
    ), 0.0, 0.0);
}
