// A piece whose colors are painted by the fragment, on any mesh: nothing
// is read from the vertex but where it is and where it faces.
uniform float cubie_half;

in vec3 in_normal;

in mat3 in_colors_low;
in mat3 in_colors_high;
in vec3 in_anchor;

flat out mat3 v_colors_low;
flat out mat3 v_colors_high;
flat out mat3 v_frame;
flat out vec3 v_cell;
flat out float v_apart;
out vec3 v_local;
out vec3 v_place;
out vec3 v_facing;
out vec3 v_world;

/*
 * Where a point of the cube at rest was when its piece was given its
 * pattern. Each axis of then is one of now, its number from 1 to 3, read
 * backwards when it is negative: a piece only ever makes quarter turns.
 */
vec3 anchored(vec3 point)
{
    ivec3 axis = ivec3(abs(in_anchor) - 0.5);

    return sign(in_anchor) * vec3(point[axis.x], point[axis.y], point[axis.z]);
}

void main()
{
    v_colors_low = in_colors_low;
    v_colors_high = in_colors_high;
    v_cell = in_cell;

    // How far the piece stands from where it belongs, along its own
    // ray: a layer turning keeps every distance to the center, a cube
    // opening up does not.
    vec3 place = home();
    v_apart = abs(length(in_model[3].xyz) / max(length(place), 1e-6) - 1.0);

    mat4 model = world * in_model;
    v_frame = mat3(model);

    v_local = in_position / cubie_half;
    v_facing = in_normal;
    v_place = anchored(place + in_position);

    vec4 position = stand();
    v_world = position.xyz;

    if (shaped) {
        // A side bent with the cube, its normal told in the frame of the
        // piece, where every other one is
        mat3 turned = mat3(in_model);
        mat3 slope = twist_slope(position.xyz * mat3(world))
            * turned * press_slope(place + in_position);

        v_facing = normalize(transpose(inverse(slope)) * in_normal) * turned;
    }

    gl_Position = view_projection * position;
}
