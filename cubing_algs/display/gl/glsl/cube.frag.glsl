uniform vec3 camera_position;

flat in vec3 v_color;
flat in vec3 v_normal;
flat in int v_face;
in vec3 v_local;
in vec3 v_world;

out vec4 f_color;

void main()
{
    f_color = vec4(
        lamp(
            v_color, v_face > -1, float(v_face),
            vec2(specular_strength, specular_power), v_local,
            normalize(v_normal), normalize(camera_position - v_world)
        ),
        1.0
    );
}
