uniform vec3 core_color;

in vec3 v_normal;

void main()
{
    f_color = shining(core_light(core_color, grazing(v_normal)));
}
