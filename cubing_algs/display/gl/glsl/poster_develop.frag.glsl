/*
 * A cube whose light was followed, brought to the colors of a screen and
 * multiplied by what it covers, as ``develop`` does for any other one.
 */
uniform sampler2D traced_cube;
uniform sampler2D traced_shade;
uniform bool shining;
uniform bool lamplit;
uniform float gamma;

out vec4 f_color;

void main()
{
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    vec4 light = texelFetch(traced_cube, pixel, 0)
        / max(texelFetch(traced_shade, pixel, 0).a, 1.0);
    float covers = min(light.a, 1.0);
    vec3 color = light.rgb / max(shining ? 1.0 : light.a, 1e-4);

    color = lamplit ? pow(color, vec3(1.0 / gamma))
        : to_screen(neutral(color));
    color = clamp(color, 0.0, 1.0);

    if (shining) {
        f_color = vec4(
            color, max(covers, max(color.r, max(color.g, color.b)))
        );
        return;
    }

    f_color = vec4(color * covers, covers);
}
