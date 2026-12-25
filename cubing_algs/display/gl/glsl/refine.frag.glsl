/*
 * A picture taking the place of the one shown while its samples come in:
 * the first ones are too few to be looked at.
 */
uniform sampler2D before;
uniform sampler2D after;
uniform sampler2D traced_shade;

out vec4 f_color;

// How many samples the other picture is gone at.
uniform float faded_paths;

void main()
{
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    float samples = texelFetch(traced_shade, pixel, 0).a;

    f_color = mix(
        texelFetch(before, pixel, 0), texelFetch(after, pixel, 0),
        smoothstep(0.0, faded_paths, samples)
    );
}
