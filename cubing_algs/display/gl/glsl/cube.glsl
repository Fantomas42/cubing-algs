// How many pieces an edge of the cube is made of.
uniform float grid_size;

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
