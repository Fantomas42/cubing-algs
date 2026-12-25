uniform mat4 view_projection;
uniform mat4 world;

in vec3 in_position;
in vec3 in_normal;

out vec3 v_normal;
out vec3 v_world;
out vec3 v_local;

void main()
{
    v_normal = mat3(world) * in_normal;
    v_local = in_position;

    vec4 position = world * vec4(in_position, 1.0);
    v_world = position.xyz;

    gl_Position = view_projection * position;
}
