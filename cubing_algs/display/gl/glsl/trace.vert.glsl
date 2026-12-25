// Which piece a point belongs to, and which of its sides.
in vec3 in_normal;

flat out float v_piece;
out vec3 v_facing;

void main()
{
    // What holds it tells no more of them apart, and two neighbours of a
    // wall are never that far from one another
    v_piece = float(gl_InstanceID % 2039) + 1.0;
    v_facing = in_normal;

    gl_Position = view_projection * stand();
}
