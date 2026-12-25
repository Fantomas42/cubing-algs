uniform vec3 camera_position;
uniform vec3 core_color;
uniform float core_apart;
uniform float core_metalness;
uniform float core_specular_strength;
uniform float core_specular_power;
uniform float core_rim_strength;
uniform float core_rim_power;

in vec3 v_normal;
in vec3 v_world;
in vec3 v_local;

out vec4 f_color;

// The highlight of the core by default, and the roughness it stands for:
// a look tells the same of its core under both lightings.
const float PLAIN_STRENGTH = 0.45;
const float PLAIN_POWER = 18.0;
const float POLISHED = 0.15;

void main()
{
    vec3 normal = normalize(v_normal);
    vec3 view = normalize(camera_position - v_world);
    vec3 place = v_local;
    vec3 facing = normalize(v_local);
    vec3 light = light_direction * mat3(world);
    vec3 reflected = reflect(-view, normal) * mat3(world);

    if (shaped) {
        // A ball is twisted into itself: only the pieces around it moved
        mat3 back = inverse(twist_slope(v_local));

        place = untwisted(v_local);
        facing = normalize(place);
        light = normalize(back * light);
        reflected = normalize(back * reflected);
    }

    // The pieces it is seen between put it in the shade
    Exposed exposed = Exposed(
        open_sky(place, facing, false, false),
        open_light(place + facing * 0.004, light, false, false),
        open_mirror(place, reflected, false, UNKNOWN)
    );
    exposed.sky = mix(exposed.sky, 1.0, core_apart);
    exposed.light = mix(exposed.light, 1.0, core_apart);
    exposed.mirror = mix(exposed.mirror, 1.0, core_apart);

    float rim = core_rim_strength
        * pow(1.0 - max(dot(normal, view), 0.0), core_rim_power);

    // A sharper highlight is a smoother ball
    float roughness = POLISHED
        * sqrt((PLAIN_POWER + 2.0) / (core_specular_power + 2.0));

    f_color = vec4(
        studio(
            to_linear(core_color), roughness, core_metalness,
            core_specular_strength / PLAIN_STRENGTH, rim, 0.0,
            normal, view, exposed
        ),
        1.0
    );
}
