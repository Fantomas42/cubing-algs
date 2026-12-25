uniform vec3 core_color;
uniform bool flattened;

in vec3 v_normal;
in vec3 v_world;

out vec4 f_color;

void main()
{
    float seen = mirrored(v_world);
    vec3 normal = normalize(v_normal);
    vec3 light = dome(normal) * ambient;

    if (flattened) {
        light = vec3(tone_of(dot(normal, light_direction)));
    }

    f_color = vec4(to_linear(core_color) * light * exposure, 1.0) * seen;
}
