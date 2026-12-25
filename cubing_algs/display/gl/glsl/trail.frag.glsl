// A thread of a ribbon, multiplied by how much of it there is.
uniform float trail_share;

flat in vec4 v_color;
flat in float v_half;
in float v_away;

out vec4 f_color;

void main()
{
    float covers = v_color.a * trail_share
        * clamp(v_half + 0.5 - abs(v_away), 0.0, 1.0);

    f_color = vec4(v_color.rgb * covers, covers);
}
