flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;

// What the sides buried in the cube are made of.
const vec3 PALE = vec3(0.10, 0.22, 0.34);

// How bright a side is seen from the front, from its own side, and along
// its edges.
const vec3 SIDE = vec3(0.045, 0.13, 0.48);

// A ball has no edge: its outline takes their light.
const float OUTLINE = 0.55;

void main()
{
    Surface made = surface(v_local, v_place, 1.0);
    vec3 tone = mix(PALE, to_linear(made.paint) * 1.3 + 0.04, made.painted);

    float bright = SIDE.x
        + (round_pieces ? OUTLINE : SIDE.y) * grazing(v_frame * v_facing)
        + SIDE.z * wire(v_local);

    f_color = shining(tone * bright);
}
