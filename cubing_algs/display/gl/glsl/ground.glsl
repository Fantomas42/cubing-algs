/*
 * The ground a cube stands on, and the background it melts into. It is
 * computed from where a ray of the camera meets it, and only ever laid
 * under the picture of the cube: nothing of it can come in front.
 */
uniform vec3 camera_position;
uniform mat3 view_rays;
uniform float floor_height;
uniform float floor_spread;
uniform vec3 ground_color;
uniform float ground_shine;
uniform float ground_shadow;
uniform float ground_spill;
uniform bool see_through;
uniform bool flattened;
uniform mat4 shadow_projection;
uniform float shadow_reach;
uniform float shadow_extent;
uniform sampler2D shadows;
uniform sampler2D mirror;

// Where the ground starts melting into the background, and where nothing
// is left of it. It goes away too as the camera comes down to its level.
const vec2 GROUND_FADE = vec2(2.6, 7.5);
const float GROUND_RISE = 0.8;

// What is left of the light in the shadow, and under the cube itself.
const float SHADOWED = 0.52;
const float UNDER = 0.35;

// How much wider a shadow gets for every unit the light goes further.
const float SOFTNESS = 0.15;

// How far around a point what hides the light from it is looked for.
const float SHADOW_SEARCH = 0.35;

const float GOLDEN_ANGLE = 2.39996;

// What stands around a place of the shadow: how far, then how much of it.
vec2 hidden(vec2 place, float radius, int taps)
{
    float scale = float(textureSize(shadows, 0).x) / (2.0 * shadow_extent);

    // Each tap answers for its share of the disc, and no hole is left
    float level = log2(max(radius * scale * 1.8 / sqrt(float(taps)), 1.0));
    vec2 sum = vec2(0.0);

    for (int i = 0; i < taps; i++) {
        float away = radius * sqrt((float(i) + 0.5) / float(taps));
        float angle = float(i) * GOLDEN_ANGLE;

        sum += textureLod(
            shadows,
            place + away * vec2(cos(angle), sin(angle))
                / (2.0 * shadow_extent),
            level
        ).ra;
    }

    return sum / float(taps);
}

// How much of the main light reaches a point of the ground.
float lit_ground(vec3 point)
{
    vec2 place = (shadow_projection * vec4(point, 1.0)).xy * 0.5 + 0.5;
    vec2 around = hidden(place, SHADOW_SEARCH, 12);

    if (around.y < 1e-3) {
        return 1.0;
    }

    float distance = around.x / around.y * shadow_reach;

    return 1.0 - hidden(place, max(SOFTNESS * distance, 0.01), 24).y;
}

/*
 * What is seen of the ground in a direction, multiplied by how much of
 * what is behind it hides: all of it, unless it is laid over a desktop.
 */
vec4 ground(vec2 place)
{
    vec3 ray = view_rays * vec3(place * 2.0 - 1.0, 1.0);
    float above = camera_position.y - floor_height;
    vec3 light = ground_color;
    float shade = 1.0;
    float fade = 0.0;
    vec4 seen = vec4(0.0);

    if (ray.y < 0.0 && above > 0.0) {
        vec3 point = camera_position - ray * above / ray.y;

        float gone = smoothstep(GROUND_FADE.x, GROUND_FADE.y, length(point.xz));

        fade = (1.0 - gone) * smoothstep(0.0, GROUND_RISE, above);

        if (fade > 0.0) {
            // An open cube is the closed one, seen from closer
            vec3 near = untwisted(point * mat3(world)) / floor_spread;
            float gap = cube_distance(near, false, UNKNOWN);

            if (shape_pillow.y > 0.0) {
                gap = max(gap, length(near) - shape_pillow.y);
            }

            gap *= floor_spread;
            shade = mix(1.0, mix(SHADOWED, 1.0, lit_ground(point))
                * mix(UNDER, 1.0, smoothstep(-0.1, 0.75, gap)), ground_shadow);

            seen = texture(mirror, place) * ground_shine;
            seen.rgb += ground_spill * exp(-1.5 * max(gap, 0.0))
                * textureLod(mirror, place, 5.0).rgb;
        }
    }

    if (flattened) {
        shade = tone_of(shade);
    }

    if (see_through) {
        // The desktop is darkened by the shadow, in the colors of a screen
        vec3 color = to_screen(neutral(seen.rgb / max(seen.a, 1e-4)));

        seen.a *= fade;
        return vec4(color * seen.a, 1.0 - (1.0 - seen.a)
            * pow(mix(1.0, shade, fade), 1.0 / 2.2));
    }

    light = mix(light, light * shade * (1.0 - seen.a) + seen.rgb, fade);

    return vec4(clamp(to_screen(neutral(light)), 0.0, 1.0), 1.0);
}
