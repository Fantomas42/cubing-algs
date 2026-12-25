uniform vec3 camera_position;

flat in mat3 v_frame;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;
in vec3 v_world;

out vec4 f_color;

// The roughness the highlight of the lamp stands for.
const float PLAIN_ROUGHNESS = 0.34;

// The highlight a metal adds, and the light of the ground and of the sky
// it reflects in its own color, there being nothing else around the cube.
const float METAL_SHINE = 0.45;
const vec2 METAL_GROUND_SKY = vec2(0.25, 1.05);

void main()
{
    vec3 normal = normalize(v_frame * v_facing);
    vec3 view = normalize(camera_position - v_world);
    Surface made = surface(
        v_local, v_place, max(dot(normal, view), 0.0)
    );

    float sharpness = PLAIN_ROUGHNESS / made.roughness;
    vec2 shine = vec2(
        specular_strength * made.coat + METAL_SHINE * made.metalness,
        specular_power * sharpness * sharpness
    );

    if (made.metalness > 0.0) {
        float seen = mix(
            METAL_GROUND_SKY.x, METAL_GROUND_SKY.y,
            smoothstep(-0.7, 0.9, reflect(-view, normal).y)
        );
        made.paint = to_screen(
            to_linear(made.paint) * mix(1.0, seen, made.metalness)
        );
    }

    vec3 lit = lamp(
        made.paint, made.painted > 0.5, made.side, shine, v_local,
        normal, view
    );

    // What glows needs no lamp, and is brought to the screen on its own
    if (made.glow != vec3(0.0)) {
        lit = to_screen(min(to_linear(lit) + neutral(made.glow), 1.0));
    }

    f_color = vec4(lit, 1.0);
}
