uniform mat4 view_projection;
uniform mat4 world;

in vec3 in_position;
in vec3 in_color;

out vec3 v_color;

void main()
{
    v_color = in_color;

    gl_Position = view_projection * world * vec4(in_position, 1.0);
}
