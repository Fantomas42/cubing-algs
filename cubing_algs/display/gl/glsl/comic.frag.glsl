// A comic: dots where it is dark, and the edges in ink.
uniform sampler2D inks;

const vec3 INK = vec3(0.05);
const float HIDDEN_INK = 0.45;

void main()
{
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    vec4 seen = texelFetch(picture, pixel, 0);
    vec2 inked = texelFetch(inks, pixel, 0).rg;
    vec3 color = plain_color(seen);

    float dark = 0.5 - 0.62 * dot(color, vec3(0.30, 0.59, 0.11));
    color *= 1.0 - 0.55 * 0.8 * dots(0.5, dark);

    // A line goes past the outline, over what is behind the cube
    float ink = clamp(max(inked.r, HIDDEN_INK * inked.g), 0.0, 1.0);
    float covers = mix(seen.a, 1.0, ink);

    lay(mix(color * seen.a, INK, ink) / max(covers, 1e-4), covers);
}
