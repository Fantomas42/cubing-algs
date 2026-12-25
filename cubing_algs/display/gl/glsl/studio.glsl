/*
 * The studio: a dome and three softboxes, blurred by the roughness of
 * what reflects them, and a main light. Everything is computed in linear
 * light, and may well exceed one: the tone mapping comes last.
 */
uniform vec3 light_direction;
uniform vec2 studio_turn;
uniform float exposure;
uniform float ambient;
uniform float key_strength;
uniform float groove_occlusion;

struct Exposed {
    float sky;
    float light;
    float mirror;
};

float softbox(vec3 direction, vec3 center, vec2 size, float blur)
{
    vec3 axis = normalize(center);
    float facing = dot(direction, axis);

    if (facing <= 0.02) {
        return 0.0;
    }

    vec3 right = normalize(cross(vec3(0.0, 1.0, 0.01), axis));
    vec3 up = cross(axis, right);
    vec3 point = direction / facing;
    vec2 inside = size - abs(vec2(dot(point, right), dot(point, up)));
    vec2 share = smoothstep(vec2(-blur), vec2(blur), inside);

    return share.x * share.y;
}

// The softboxes hang around the main light, and turn with it.
vec3 in_studio(vec3 direction)
{
    return vec3(
        studio_turn.x * direction.x - studio_turn.y * direction.z,
        direction.y,
        studio_turn.y * direction.x + studio_turn.x * direction.z
    );
}

// What is seen in a direction, by a surface of a given roughness.
vec3 environment(vec3 world, float roughness)
{
    vec3 direction = in_studio(world);
    float blur = 0.04 + roughness * 1.1;

    vec3 light = mix(
        vec3(0.20, 0.21, 0.24), vec3(0.62, 0.65, 0.70),
        smoothstep(-0.7, 0.9, direction.y)
    );
    light += vec3(3.3, 3.2, 3.05) * mix(1.0, 0.55, roughness)
        * softbox(direction, vec3(0.25, 1.0, 0.15), vec2(0.75, 0.55), blur);
    light += vec3(1.5, 1.7, 2.1) * mix(1.0, 0.5, roughness)
        * softbox(direction, vec3(-1.0, 0.35, 0.25), vec2(0.22, 0.9), blur);
    light += vec3(2.1, 1.8, 1.5) * mix(1.0, 0.5, roughness)
        * softbox(direction, vec3(1.0, 0.25, -0.35), vec2(0.20, 0.8), blur);

    return light;
}

// What the dome sheds on a surface facing a direction.
vec3 dome(vec3 world)
{
    vec3 normal = in_studio(world);

    return mix(
        vec3(0.30, 0.31, 0.34), vec3(0.86, 0.88, 0.92), normal.y * 0.5 + 0.5
    ) + vec3(0.12, 0.15, 0.20) * max(-normal.x, 0.0);
}

/*
 * What is seen of the dome in a direction, by what gathers its light one
 * ray at a time: together, the rays leaving a surface bring it ``dome()``.
 */
vec3 open_dome(vec3 world)
{
    vec3 direction = in_studio(world);

    return vec3(0.58, 0.595, 0.63) + vec3(0.42, 0.4275, 0.435) * direction.y
        + vec3(0.36, 0.45, 0.60) * pow(max(-direction.x, 0.0), 4.0);
}

/*
 * Light a point under the studio.
 *
 * ``color`` is linear, ``gloss`` the strength of the reflections and
 * ``rim`` the light its outline catches, tinted by its own color.
 * ``scatter`` is the share of the light wandering inside the material
 * before it leaves it, which no shadow stops.
 */
vec3 studio(
    vec3 color, float roughness, float metalness, float gloss, float rim,
    float scatter, vec3 normal, vec3 view, Exposed exposed
)
{
    float facing = max(dot(normal, view), 0.0);
    float sky = 1.0 - groove_occlusion * (1.0 - exposed.sky);

    vec3 diffuse = (dome(normal) * ambient + rim) * sky
        + vec3(1.02, 1.0, 0.96) * key_strength
        * max(dot(normal, light_direction), 0.0) * exposed.light;

    if (scatter > 0.0) {
        float wrapped = max((dot(normal, light_direction) + 0.6) / 1.6, 0.0);
        vec3 wandering = vec3(
            0.55 * ambient + 0.88 * key_strength * wrapped
            + 0.5 * pow(1.0 - facing, 2.0)
        );

        diffuse = mix(diffuse, wandering, scatter);
    }

    // Schlick: whatever the material, a grazing look sees a mirror
    vec3 base = mix(vec3(0.04), color, metalness);
    vec3 fresnel = base + (max(vec3(1.0 - roughness), base) - base)
        * pow(1.0 - facing, 5.0);

    vec3 reflection = environment(reflect(-view, normal), roughness)
        * fresnel * gloss * exposed.mirror * mix(sky, 1.0, 0.3);

    return (color * (1.0 - metalness) * diffuse + reflection) * exposure;
}
