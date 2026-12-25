flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;
in vec3 v_world;

uniform vec3 camera_position;
uniform bool flattened;

out vec4 f_color;

// A reflection is too faint for the highlights and the shadows of what
// it shows to be told: the dome lights it, and a share of the main light.
const float MIRROR_KEY = 0.3;

void main()
{
    float seen = mirrored(v_world);
    vec3 normal = normalize(v_frame * v_facing);
    Surface made = surface(v_local, v_place, max(
        dot(normal, normalize(camera_position - v_world)), 0.0
    ));

    vec3 light = dome(normal) * ambient
        + MIRROR_KEY * max(dot(normal, light_direction), 0.0);

    if (flattened) {
        light = vec3(
            made.painted * tone_of(dot(normal, light_direction))
        );
    } else if (made.metalness > 0.0) {
        // A metal sheds no light of its own, it shows the studio in its
        // color: what it shows to who looks at the cube itself, or the
        // lamps over it would make its reflection brighter than it is
        vec3 above = vec3(
            camera_position.x, 2.0 * floor_height - camera_position.y,
            camera_position.z
        );

        light = mix(
            light, environment(
                reflect(normalize(v_world - above), normal), made.roughness
            ),
            made.metalness
        );
    }

    f_color = vec4(
        to_linear(made.paint) * light * exposure + made.glow, 1.0
    ) * seen;
}
