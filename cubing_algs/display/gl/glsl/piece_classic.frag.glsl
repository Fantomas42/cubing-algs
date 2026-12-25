uniform vec3 camera_position;

flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_facing;
in vec3 v_world;

out vec4 f_color;

void main()
{
    Surface made = surface(v_local);

    f_color = vec4(
        lamp(
            made.paint, made.painted > 0.5, made.side, v_local,
            normalize(v_frame * v_facing),
            normalize(camera_position - v_world)
        ),
        1.0
    );
}
