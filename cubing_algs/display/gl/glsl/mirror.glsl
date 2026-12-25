/*
 * What the ground reflects: the cube seen from under the ground, fading
 * as it rises over it. What hangs below the ground is reflected by none.
 */
uniform float floor_height;

const float MIRROR_FADE = 1.1;

float mirrored(vec3 world)
{
    float height = world.y - floor_height;

    if (height < 0.0) {
        discard;
    }

    return exp(-MIRROR_FADE * height);
}
