/*
 * The cube alone, brought to the colors of a screen and multiplied by what
 * it covers, before anything is put behind it or around it.
 */
uniform sampler2D picture;
uniform bool mapped;
uniform bool shining;

out vec4 f_color;

void main()
{
    vec4 light = texelFetch(picture, ivec2(gl_FragCoord.xy), 0);

    // A light over nothing covers as much as it is bright: over black it
    // is all there is, and over white it only leaves its hue
    if (shining) {
        vec3 color = clamp(to_screen(neutral(light.rgb)), 0.0, 1.0);

        f_color = vec4(color, max(
            min(light.a, 1.0), max(color.r, max(color.g, color.b))
        ));
        return;
    }

    vec3 color = light.rgb / max(light.a, 1e-4);

    if (mapped) {
        color = to_screen(neutral(color));
    }

    f_color = vec4(clamp(color, 0.0, 1.0) * light.a, light.a);
}
