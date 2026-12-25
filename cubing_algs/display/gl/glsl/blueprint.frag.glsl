// The plan of an architect: the edges, on squared paper.
uniform sampler2D inks;

const vec3 PAPER = vec3(0.05, 0.19, 0.42);
const vec3 CHALK = vec3(0.86, 0.94, 1.0);
const float HIDDEN_CHALK = 0.4;

// How much paler the lines of the grid are, then every fifth of them.
const vec2 GRID = vec2(0.05, 0.07);

// How much of the light of the picture the paper takes.
const float WASH = 0.22;

// How much of a pixel the lines of a grid cover.
float ruled(float pitch, float width)
{
    vec2 place = (gl_FragCoord.xy - 0.5 * draw_size) / pitch;
    vec2 away = (0.5 - abs(fract(place) - 0.5)) * pitch;
    float thick = max(width * pitch, 1.0);

    return clamp(0.5 * thick - min(away.x, away.y) + 0.5, 0.0, 1.0);
}

void main()
{
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    vec4 seen = texelFetch(picture, pixel, 0);
    vec2 inked = texelFetch(inks, pixel, 0).rg;

    vec3 color = PAPER + GRID.x * ruled(draw_pitch, 0.04)
        + GRID.y * ruled(5.0 * draw_pitch, 0.012)
        + WASH * dot(plain_color(seen), vec3(1.0 / 3.0));

    float ink = clamp(max(inked.r, HIDDEN_CHALK * inked.g), 0.0, 1.0);
    float covers = mix(seen.a, 1.0, ink);

    lay(mix(color * seen.a, CHALK, ink) / max(covers, 1e-4), covers);
}
