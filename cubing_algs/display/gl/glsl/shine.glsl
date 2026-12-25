/*
 * A piece made of light. Everything of it is seen, in front or behind,
 * and adds up: the sum is the same whatever comes first, so that nothing
 * is to be sorted. What is further is told by being fainter.
 */
// How fast the light fades from a layer of the cube to the next.
const float LAYER_FADE = 0.65;

// How far in front of its center the nearest layer of a cube stands.
const float NEAREST = 1.1;

// How much a side hides of what it is laid over. Nothing of it shows over
// black, and over white it is what light alone could not draw.
const float SMOKE = 0.22;

// What the color of the core is multiplied by, to shine by itself.
const float CORE_SHINE = 1.8;

// The light coming from a point of a surface, the cube seen from an eye.
vec4 light_from(vec3 color, vec3 point, vec3 eye)
{
    // A wall is all as near
    float behind = wall_extent.x > 0.0 ? 0.0
        : NEAREST - dot(point, normalize(eye));

    return vec4(color, SMOKE)
        * exp(-LAYER_FADE * max(behind, 0.0) * grid_size * 0.5);
}

// How much a surface is seen from its side.
float grazed(vec3 normal, vec3 view)
{
    return pow(1.0 - abs(dot(normal, view)), 2.2);
}

// The color a core shines with.
vec3 core_light(vec3 color, float grazing)
{
    return to_linear(color) * CORE_SHINE * (0.16 + 0.6 * grazing);
}
