// What a material draws in its color, or the light it gives.
uniform bool glowing;
uniform float glow_peak;

in vec3 v_place;
in vec3 v_paint;

out vec4 f_color;

// How much of the side of a piece is faced from the default point of view,
// for a pattern telling it: a texture is the same from everywhere.
const float BAKED_FACING = 0.58;

void main()
{
    Surface made = Surface(
        to_screen(v_paint), 1.0, 0.0, 0.0, 0.0, 0.0, vec3(0.0)
    );
    adorn(made, v_place, BAKED_FACING);

    f_color = vec4(
        glowing ? to_screen(min(made.glow / glow_peak, 1.0)) : made.paint, 1.0
    );
}
