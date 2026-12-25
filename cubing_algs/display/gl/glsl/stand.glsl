/*
 * Where a point of a piece stands. The program writing the depth and the
 * ones painting the pieces have to agree on it to the last bit: the two
 * depths are compared for equality.
 */
uniform mat4 view_projection;

in vec3 in_position;

in mat4 in_model;
in vec3 in_cell;

invariant gl_Position;

// The place of the piece in the cube at rest.
vec3 home()
{
    return (in_cell + 0.5) * 2.0 / grid_size - 1.0;
}

vec4 stand()
{
    if (!shaped) {
        mat4 model = world * in_model;

        return model * vec4(in_position, 1.0);
    }

    vec3 inside = pressed(home() + in_position) - home();

    return world * vec4(twisted((in_model * vec4(inside, 1.0)).xyz), 1.0);
}
