/*
 * What is drawn in the mass of a material: veins, molten rock, a galaxy,
 * a film of oil, or the light a color gives. It is computed from a place carved in the piece, which
 * goes wherever the piece does, and never from where the piece stands.
 */
uniform int material_pattern;
uniform float material_glow;
uniform float material_flow;
uniform float scene_time;

// The patterns, in the order ``PATTERNS`` names them.
const int MARBLE = 1;
const int IRIDESCENT = 2;
const int LAVA = 3;
const int GALAXY = 4;
const int NEON = 5;

// How many units of a pattern half a cube is long.
const float PATTERN_SCALE = 1.5;

float scatter_of(vec3 point)
{
    vec3 folded = fract(point * vec3(0.1031, 0.1030, 0.0973));
    folded += dot(folded, folded.yxz + 33.33);

    return fract((folded.x + folded.y) * folded.z);
}

// A value in [0, 1] changing smoothly from a unit of space to the next.
float noise(vec3 point)
{
    vec3 cell = floor(point);
    vec3 share = fract(point);
    vec2 step_to = vec2(0.0, 1.0);

    share = share * share * (3.0 - 2.0 * share);

    return mix(
        mix(
            mix(
                scatter_of(cell), scatter_of(cell + step_to.yxx), share.x
            ),
            mix(
                scatter_of(cell + step_to.xyx),
                scatter_of(cell + step_to.yyx), share.x
            ),
            share.y
        ),
        mix(
            mix(
                scatter_of(cell + step_to.xxy),
                scatter_of(cell + step_to.yxy), share.x
            ),
            mix(
                scatter_of(cell + step_to.xyy),
                scatter_of(cell + 1.0), share.x
            ),
            share.y
        ),
        share.z
    );
}

// The same, with finer and finer details.
float clouds(vec3 point)
{
    float sum = 0.0;
    float weight = 0.5;

    for (int i = 0; i < 4; i++) {
        sum += weight * noise(point);
        point = point * 2.03 + 7.1;
        weight *= 0.5;
    }

    return sum;
}

/*
 * Draw the pattern of the material over its color.
 *
 * ``place`` is where the point was in the cube when its piece was given
 * its pattern, and ``facing`` how much it is seen face on.
 */
void adorn(inout Surface made, vec3 place, float facing)
{
    vec3 point = place * PATTERN_SCALE;
    vec3 color = to_linear(made.paint);
    float time = scene_time * material_flow;

    if (material_pattern == MARBLE) {
        float vein = pow(1.0 - abs(sin(
            dot(point, vec3(2.2, 1.4, 1.8)) + 5.0 * clouds(point * 1.6)
        )), 9.0);

        color = mix(color, vec3(0.62, 0.60, 0.57), 0.34)
            * (0.82 + 0.3 * clouds(point * 3.0));
        color = mix(color, vec3(0.93, 0.90, 0.84), vein * 0.85);
    } else if (material_pattern == IRIDESCENT) {
        float depth = clouds(point * 1.2);
        vec3 film = 0.52 + 0.48 * cos(6.2832 * (
            facing * 1.5 + 1.1 + 0.55 * depth + vec3(0.0, 0.33, 0.67)
        ));

        // As bright as what it covers, for a dimmed facelet to stay dim
        film *= max(max(color.r, max(color.g, color.b)), 0.15);

        // Thin where a facelet is seen face on: its color has to be told
        float share = 0.16 * smoothstep(0.35, 0.6, depth)
            + 0.9 * pow(1.0 - facing, 3.5);
        color = mix(color, film, min(share, 1.0)) + film * 0.05;
    } else if (material_pattern == LAVA) {
        float crack = abs(
            clouds(point * 2.3 + vec3(0.0, time * 0.05, 0.0)) - 0.47
        );
        float heat = exp(-crack * 34.0) * (0.75 + 0.25 * sin(
            time * 1.7 + point.x * 3.0 + point.y * 2.0
        ));

        made.glow = (color * 3.2 + 0.10) * heat * material_glow;
        color = mix(vec3(0.035, 0.032, 0.034), color * 0.10, 0.4)
            * (0.5 + clouds(point * 9.0));
    } else if (material_pattern == GALAXY) {
        float cloud = clouds(point * 1.7 + time * 0.03);
        float star = pow(noise(point * 34.0), 26.0) * 9.0
            * (0.6 + 0.4 * sin(time * 3.0 + cloud * 40.0));

        // A star smaller than a pixel would blink at the least movement
        star *= clamp(2.0 - 34.0 * length(fwidth(point)), 0.0, 1.0);

        made.glow = (
            color * pow(cloud, 2.4) * 2.1 + vec3(0.9, 0.95, 1.0) * star
        ) * material_glow;
        color = vec3(0.006, 0.007, 0.014);
    } else if (material_pattern == NEON) {
        made.glow = color * material_glow;
        color *= 0.05;
    }

    made.paint = to_screen(color);
}
