// A piece whose colors are painted by the fragment, on any mesh: nothing
// is read from the vertex but where it is and where it faces.
uniform mat4 view_projection;
uniform mat4 world;
uniform float cubie_half;
uniform float grid_size;

in vec3 in_position;
in vec3 in_normal;

in mat4 in_model;
in mat3 in_colors_low;
in mat3 in_colors_high;
in vec3 in_cell;

flat out mat3 v_colors_low;
flat out mat3 v_colors_high;
flat out mat3 v_frame;
flat out vec3 v_cell;
flat out float v_apart;
out vec3 v_local;
out vec3 v_facing;
out vec3 v_world;

invariant gl_Position;

void main()
{
    v_colors_low = in_colors_low;
    v_colors_high = in_colors_high;
    v_cell = in_cell;

    // How far the piece stands from where it belongs, along its own
    // ray: a layer turning keeps every distance to the center, a cube
    // opening up does not.
    vec3 home = (in_cell + 0.5) * 2.0 / grid_size - 1.0;
    v_apart = abs(length(in_model[3].xyz) / max(length(home), 1e-6) - 1.0);

    mat4 model = world * in_model;
    v_frame = mat3(model);

    v_local = in_position / cubie_half;
    v_facing = in_normal;

    vec4 position = model * vec4(in_position, 1.0);
    v_world = position.xyz;

    gl_Position = view_projection * position;
}
