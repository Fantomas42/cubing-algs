flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;

void main()
{
    f_color = shining(side_light(
        surface(v_local, v_place, 1.0), v_local, grazing(v_frame * v_facing)
    ));
}
