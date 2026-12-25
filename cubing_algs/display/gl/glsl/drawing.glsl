/*
 * What the graphic styles share. Each one is given the picture, whose
 * colors are multiplied by what they cover, and lays its own over it. A
 * screen of dots or a grid is drawn on the paper: it stays where it is
 * when the cube moves, and only what is under a dot changes its size.
 */
uniform sampler2D picture;
uniform vec2 draw_size;
uniform float draw_pitch;
uniform bool straight;

out vec4 f_color;

// The color of a pixel, told apart from what is behind it.
vec3 plain_color(vec4 seen)
{
    return seen.rgb / max(seen.a, 1e-4);
}

/*
 * How much of a pixel the dots of a screen cover, for a tone from 0 to 1.
 * The screen is laid from the middle of the picture, and turned: two of
 * them at the same angle would draw a pattern of their own.
 */
float dots(float angle, float amount)
{
    float c = cos(angle);
    float s = sin(angle);
    vec2 place = mat2(c, s, -s, c)
        * (gl_FragCoord.xy - 0.5 * draw_size) / draw_pitch;
    float soft = max(0.06, 0.5 / draw_pitch);

    return smoothstep(
        soft, -soft,
        length(fract(place) - 0.5) - 0.72 * sqrt(clamp(amount, 0.0, 1.0))
    );
}

// Hand over a color covering a share of what is behind it.
void lay(vec3 color, float covers)
{
    f_color = vec4(straight ? color : color * covers, covers);
}
