/*
 * What tells the edges of a cube: the number of a piece, then the one of
 * its side. A side is where the normal points, in the frame of the piece:
 * an edge is as sharp once rounded, and a ball has none.
 */
uniform bool round_pieces;

flat in float v_piece;
in vec3 v_facing;

out vec4 f_color;

void main()
{
    int ahead = widest(abs(v_facing));
    float side = round_pieces ? 0.0 : float(side_of(ahead, v_facing[ahead]));

    // Twice, for what is hidden to be written next to what is seen
    f_color = vec4(v_piece, side, v_piece, side);
}
