uniform vec3 core_color;

in vec3 v_normal;
in vec3 v_world;

out vec4 f_color;

void main()
{
    float seen = mirrored(v_world);

    f_color = vec4(
        to_linear(core_color) * dome(normalize(v_normal)) * ambient * exposure,
        1.0
    ) * seen;
}
