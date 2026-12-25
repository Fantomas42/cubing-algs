/*
 * A piece made of light. Everything of it is seen, in front or behind,
 * and adds up: the sum is the same whatever comes first, so that nothing
 * is to be sorted. What is further is told by being fainter.
 */
uniform vec3 camera_position;
uniform bool mirroring;

in vec3 v_world;

out vec4 f_color;

// How fast the light fades from a layer of the cube to the next.
const float LAYER_FADE = 0.65;

// How far in front of its center the nearest layer of a cube stands.
const float NEAREST = 1.1;

// How much a side hides of what it is laid over. Nothing of it shows over
// black, and over white it is what light alone could not draw.
const float SMOKE = 0.22;

vec4 shining(vec3 color)
{
    float behind = NEAREST - dot(v_world, normalize(camera_position));
    float share = exp(-LAYER_FADE * max(behind, 0.0) * grid_size * 0.5);

    return vec4(color, SMOKE) * share
        * (mirroring ? mirrored(v_world) : 1.0);
}

// How much a surface is seen from its side.
float grazing(vec3 normal)
{
    vec3 view = normalize(camera_position - v_world);

    return pow(1.0 - abs(dot(normalize(normal), view)), 2.2);
}
