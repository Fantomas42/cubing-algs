// The near side of a glass cube: what is behind it, dyed and bent, and
// the studio it reflects.
uniform mat4 view_projection;
uniform vec3 camera_position;
uniform float specular_strength;
uniform float cubie_half;
uniform sampler2D behind;
uniform bool flattened;

flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;
in vec3 v_world;

out vec4 f_color;

const float GLASS_INDEX = 1.42;

// How much of the color of a facelet is a film stopping the light, which
// is what tells it over any background, and how much of the bare glass.
const vec2 FILM = vec2(0.10, 0.30);

void main()
{
    vec3 view = normalize(camera_position - v_world);
    vec3 normal = normalize(v_frame * v_facing);
    float facing = max(dot(normal, view), 0.0);
    Surface made = surface(v_local, v_place, facing);

    // Where the light seen through the piece leaves it
    vec3 inside = refract(-view, normal, 1.0 / GLASS_INDEX);
    vec4 leaves = view_projection
        * vec4(v_world + inside * (cubie_half * piece_scale) * 1.6, 1.0);
    vec4 through = texture(behind, leaves.xy / leaves.w * 0.5 + 0.5);

    vec3 color = to_linear(made.paint);
    vec3 dye = mix(
        vec3(0.86, 0.93, 0.95), pow(color + 0.02, vec3(0.6)), made.painted
    );
    float film = mix(FILM.x, FILM.y, made.painted);
    vec3 light = dome(normal) * ambient
        + key_strength * max(dot(normal, light_direction), 0.0);

    float mirror = 0.04 + 0.96 * pow(1.0 - facing, 5.0);

    if (flattened) {
        light = vec3(tone_of(dot(normal, light_direction)));
        mirror = 0.0;
    }

    vec3 reflection = environment(reflect(-view, normal), made.roughness)
        * mirror * specular_strength * exposure;

    float covers = 1.0 - (1.0 - through.a) * (1.0 - film) * (1.0 - mirror);

    f_color = vec4(
        mix(through.rgb * dye, color * light * exposure, film) + reflection,
        covers
    );
}
