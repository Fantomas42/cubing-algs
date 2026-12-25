// What a point of a piece is made of, and what a material draws in it.
struct Surface {
    vec3 paint;
    float painted;
    float side;
    float roughness;
    float metalness;
    float coat;
    vec3 glow;
};

void adorn(inout Surface made, vec3 place, float facing);
