// Whether the picture is made of light, still to be mapped to a screen.
uniform bool lit;

in vec3 v_color;

out vec4 f_color;

void main()
{
    f_color = vec4(lit ? to_linear(v_color) : v_color, 1.0);
}
