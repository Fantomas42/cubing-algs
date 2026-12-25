// A piece as a drawing paints it: its colors in flat tones, and the
// plastic in ink. What shines by itself does here too.
uniform vec3 camera_position;
uniform vec3 light_direction;
uniform float exposure;

flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;
in vec3 v_world;

out vec4 f_color;

void main()
{
    vec3 normal = normalize(v_frame * v_facing);
    Surface made = surface(v_local, v_place, max(
        dot(normal, normalize(camera_position - v_world)), 0.0
    ));

    f_color = vec4(
        to_linear(made.paint) * made.painted
            * tone_of(dot(normal, light_direction)) * exposure + made.glow,
        1.0
    );
}
