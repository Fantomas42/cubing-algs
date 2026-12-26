// What the samples not hiding it tell of the ground.
uniform sampler2D traced_cube;
uniform sampler2D traced_seen;
uniform sampler2D traced_shade;
uniform bool shining;

// A drawing in flat tones has no light to follow.
const bool flattened = false;

// How much deeper than it is a shadow is drawn: the light a cube sends back
// around it fills its own, and it would not stand on anything.
const float DEEPENED = 2.0;

// Nothing on the ground is sharp: a pixel of it takes the samples of the
// ones around, over a width told as a share of the picture.
const float SMOOTHED = 1.0 / 640.0;

// The ground at a place of the picture.
vec4 ground(vec2 place, vec2 wide)
{
    ivec2 pixel = ivec2(landed());
    ivec2 size = textureSize(traced_shade, 0);
    float width = max(float(min(size.x, size.y)) * SMOOTHED, 0.3);
    int reach = int(ceil(2.0 * width));
    vec4 seen = vec4(0.0);
    vec3 shade = vec3(0.0);
    float samples = 0.0;
    vec3 point;
    float fade = reached(place * 2.0 - 1.0, point);

    for (int y = -reach; y <= reach; y++) {
        for (int x = -reach; x <= reach; x++) {
            ivec2 around = clamp(pixel + ivec2(x, y), ivec2(0), size - 1);
            float weight = exp(-0.5 * float(x * x + y * y) / (width * width));
            vec4 told = texelFetch(traced_shade, around, 0);

            seen += weight * texelFetch(traced_seen, around, 0);
            shade += weight * told.rgb;
            samples += weight * (
                shining ? told.a : told.a - texelFetch(traced_cube, around, 0).a
            );
        }
    }

    if (samples < 1e-3) {
        return lay_ground(place, wide, vec4(0.0), vec3(1.0), fade);
    }

    shade = pow(max(shade / samples, 0.0), vec3(DEEPENED));

    return lay_ground(
        place, wide, seen / samples, see_through ? min(shade, 1.0) : shade, fade
    );
}
