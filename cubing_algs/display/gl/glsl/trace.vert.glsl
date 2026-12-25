// Which piece a point belongs to, and which of its sides.
in vec3 in_normal;

flat out float v_piece;
out vec3 v_facing;

void main()
{
    v_piece = float(gl_InstanceID) + 1.0;
    v_facing = in_normal;

    gl_Position = view_projection * stand();
}
