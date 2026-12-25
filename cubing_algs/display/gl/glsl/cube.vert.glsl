uniform mat4 view_projection;
uniform mat4 world;
uniform vec3 plastic_color;
uniform float cubie_half;

in vec3 in_position;
in vec3 in_normal;
in int in_face;

in mat4 in_model;
in mat3 in_colors_low;
in mat3 in_colors_high;

flat out vec3 v_color;
flat out vec3 v_normal;
flat out int v_face;
out vec3 v_local;
out vec3 v_world;

void main()
{
    vec3 color = plastic_color;

    if (in_face > -1) {
        color = in_face < 3
            ? in_colors_low[in_face]
            : in_colors_high[in_face - 3];
    }

    v_color = color;
    v_face = in_face;

    // Where the cubie stands, and where the whole cube stands: the
    // second one is the identity unless something outside holds the
    // cube, a bluetooth sensor reporting how it is being turned.
    mat4 model = world * in_model;

    // The model matrix is a rotation and a translation, never a scale,
    // so it transforms a normal as it transforms a direction.
    v_normal = mat3(model) * in_normal;

    // Where the fragment stands inside its own cubie, from -1 to 1 on
    // each axis: this is what tells how deep in a groove it sits, and
    // it follows the piece when the piece turns.
    v_local = in_position / cubie_half;

    vec4 position = model * vec4(in_position, 1.0);
    v_world = position.xyz;

    gl_Position = view_projection * position;
}
