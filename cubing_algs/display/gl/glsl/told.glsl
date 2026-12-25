// What the light meets, told one hit at a time: the colors of the six
// sides of the piece, and its place in the grid.
mat3 v_colors_low;
mat3 v_colors_high;
vec3 v_cell;

// The samples of a pixel are spread all over it: a border drawn sharp is
// blended by them, and nothing of its width is to be known.
vec3 across(vec3 value)
{
    return vec3(1e-4);
}
