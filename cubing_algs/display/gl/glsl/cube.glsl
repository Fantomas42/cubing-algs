// How many pieces an edge of the cube is made of.
uniform float grid_size;

/*
 * What the pieces are drawn at, and half the sides of the wall of cubes
 * they make: none when they make a single one, drawn at its own size.
 */
uniform float piece_scale;
uniform vec3 wall_extent;

/*
 * Where a point of the cube at rest was when its piece was given its
 * pattern. Each axis of then is one of now, its number from 1 to 3, read
 * backwards when it is negative: a piece only ever makes quarter turns.
 */
vec3 anchored(vec3 anchor, vec3 point)
{
    ivec3 axis = ivec3(abs(anchor) - 0.5);

    return sign(anchor) * vec3(point[axis.x], point[axis.y], point[axis.z]);
}

// Index of the widest of three values.
int widest(vec3 values)
{
    if (values.x > values.y) {
        return values.x > values.z ? 0 : 2;
    }
    return values.y > values.z ? 1 : 2;
}

// Index of the side at one end of an axis, in the order U R F D L B.
int side_of(int axis, float place)
{
    int side = axis == 0 ? 1 : axis == 1 ? 0 : 2;

    return place > 0.0 ? side : side + 3;
}
