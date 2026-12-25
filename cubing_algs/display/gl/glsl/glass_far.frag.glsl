// The sides of a glass piece turning their back to the camera, seen from
// the inside: the far ones close the cube, the near ones are thin walls.
uniform float veil;
uniform bool flattened;

flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;
in vec3 v_world;

out vec4 f_color;

const float EDGE_LIGHT = 0.45;
const float EDGE_SHARE = 0.55;

void main()
{
    vec3 normal = normalize(v_frame * v_facing);
    Surface made = surface(v_local, v_place, 1.0);

    vec3 light = dome(normal) * ambient
        + key_strength * max(dot(normal, light_direction), 0.0);

    if (flattened) {
        light = vec3(tone_of(dot(normal, light_direction)));
    }

    vec3 color = to_linear(made.paint) * light;
    float share = veil * mix(0.5, 1.0, made.painted);

    // An edge gathers the light of the whole piece
    float edge = wire(v_local);
    color = mix(color, color * 0.9 + EDGE_LIGHT, edge);
    share = mix(share, max(share, EDGE_SHARE), edge);

    f_color = vec4(color * exposure, 1.0) * share;
}
