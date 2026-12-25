// The core of a cube painted in flat tones.
uniform vec3 core_color;
uniform vec3 light_direction;
uniform float exposure;

in vec3 v_normal;

out vec4 f_color;

void main()
{
    f_color = vec4(
        to_linear(core_color) * exposure
            * tone_of(dot(normalize(v_normal), light_direction)),
        1.0
    );
}
