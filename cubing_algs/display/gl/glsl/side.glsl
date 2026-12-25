// What the sides buried in a cube made of light are made of.
const vec3 PALE = vec3(0.10, 0.22, 0.34);

// How bright a side is seen from the front, from its own side, and along
// its edges.
const vec3 SIDE = vec3(0.045, 0.13, 0.48);

// A ball has no edge: its outline takes their light.
const float OUTLINE = 0.55;

// The color a side of a piece shines with.
vec3 side_light(Surface made, vec3 local, float grazing)
{
    vec3 tone = mix(PALE, to_linear(made.paint) * 1.3 + 0.04, made.painted);

    return tone * (
        SIDE.x + (round_pieces ? OUTLINE : SIDE.y) * grazing
            + SIDE.z * wire(local)
    );
}
