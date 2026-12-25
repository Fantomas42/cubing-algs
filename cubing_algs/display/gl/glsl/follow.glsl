/*
 * What following the light takes, whatever the cube is made of.
 *
 * Samples are added up. The cube is kept apart from its ground, for it to
 * be finished as any other: ``traced_cube`` is its light, and how much it
 * covers, ``traced_seen`` what the ground reflects, the same way, and
 * ``traced_shade`` what is left of the light on it, then how many samples
 * there are.
 */
uniform vec2 picture_size;
uniform bool lamplit;
uniform bool grounded;
uniform float ground_shine;
uniform float ground_spill;
uniform vec3 core_color;

layout(location = 0) out vec4 traced_cube;
layout(location = 1) out vec4 traced_seen;
layout(location = 2) out vec4 traced_shade;

// The color of the main light, and how wide it is: its shadows are soft.
const vec3 KEY = vec3(1.02, 1.0, 0.96);
const float KEY_WIDTH = 0.07;

// The brightest a sample gets: a single one would show for long.
const float BRIGHTEST = 12.0;

// How rough the ground is, and how many samples are spent on what it
// reflects.
const float GROUND_ROUGHNESS = 0.03;
const float GROUND_MIRRORED = 0.3;

const vec3 UP = vec3(0.0, 1.0, 0.0);

// What the classic lighting has a metal reflect, from below and from above.
const vec2 METAL_GROUND_SKY = vec2(0.25, 1.05);

// Where the light of the studio comes from, somewhere in its lamp.
vec3 toward_light()
{
    return normalize(
        light_direction + KEY_WIDTH * (scattered(light_direction, chances())
            - light_direction)
    );
}

vec3 key_light()
{
    return lamplit ? vec3(1.0 - ambient) : KEY * key_strength;
}

// What there is in a direction where there is nothing: the studio, seen
// in something as rough as told, or by what gathers its light.
vec3 studio_light(vec3 ray, float roughness, bool gathered)
{
    if (lamplit) {
        return vec3(gathered ? ambient : mix(
            METAL_GROUND_SKY.x, METAL_GROUND_SKY.y,
            smoothstep(-0.7, 0.9, ray.y)
        ));
    }

    return gathered ? open_dome(ray) * ambient : environment(ray, roughness);
}

// The light an open ground is under.
vec3 open_ground()
{
    float high = max(light_direction.y, 0.0);

    return key_light() * high
        + (lamplit ? vec3(ambient) : dome(vec3(0.0, 1.0, 0.0)) * ambient);
}

// How far down a ray the ground is, and how much of it has melted there.
float to_ground(vec3 from, vec3 ray, out float gone)
{
    gone = 1.0;

    if (!grounded || ray.y > -1e-4 || from.y <= floor_height + 1e-4) {
        return FAR;
    }

    float away = (floor_height - from.y) / ray.y;
    gone = smoothstep(
        GROUND_FADE.x, GROUND_FADE.y, length((from + away * ray).xz)
    );

    return away;
}

// The way a sample of the ground goes on: to what it reflects, or to what
// lights it.
bool reflecting(inout vec3 ray)
{
    bool mirrored = chosen(GROUND_MIRRORED);
    vec3 loose = scattered(UP, chances());

    ray = mirrored
        ? normalize(reflect(ray, UP) + GROUND_ROUGHNESS * (loose - UP))
        : loose;

    return mirrored;
}

// Where a sample of the picture looks.
vec3 first_ray()
{
    start_chance(ivec2(gl_FragCoord.xy));

    vec2 place = (gl_FragCoord.xy - 0.5 + chances()) / picture_size;

    return normalize(view_rays * vec3(place * 2.0 - 1.0, 1.0));
}
