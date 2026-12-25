/*
 * The classic lighting: one lamp, an ambient share, and the darkening of
 * the grooves. Answers with the color of the screen, needing no tone
 * mapping: the palette comes out close to what it is.
 */
uniform vec3 light_direction;
uniform float ambient;
uniform float gamma;
uniform float groove_occlusion;
uniform float groove_falloff;
uniform float rim_strength;
uniform float rim_power;
uniform float specular_strength;
uniform float specular_power;
uniform float sticker_grain;
uniform float exposure;

// Scale the local coordinates are sampled at to draw the grain: fine
// enough to read as a texture, coarse enough to survive downsampling.
const float GRAIN_SCALE = 48.0;

/*
 * How deep in a groove a fragment sits, from 0 in the middle of a face
 * to 1 along an edge or a corner of its cubie.
 *
 * The second largest of the three local coordinates says it: on the
 * surface of a piece one of them is always extremal, and a second one
 * only comes close near an edge. No buffer, no sampling, no second
 * pass: the ambient occlusion of a cube is a matter of geometry.
 */
float groove(vec3 local)
{
    vec3 reach = abs(local);

    float widest = max(reach.x, max(reach.y, reach.z));
    float narrowest = min(reach.x, min(reach.y, reach.z));

    return clamp(reach.x + reach.y + reach.z - widest - narrowest, 0.0, 1.0);
}

// Pseudo random value in [0, 1], stable for a point of a cubie.
float hash(vec3 point)
{
    return fract(
        sin(dot(point, vec3(12.9898, 78.233, 37.719))) * 43758.5453
    );
}

/*
 * Light a point of a piece. ``shine`` is the strength of its highlight,
 * then how sharp it is.
 *
 * A sticker is glossy and printed, the plastic underneath is neither.
 * Letting the highlight reach the body would light the chamfers buried
 * between two pieces, and a lone lit facet in the middle of a groove
 * reads as a defect rather than as gloss.
 */
vec3 lamp(
    vec3 paint, bool printed, float seed, vec2 shine, vec3 local,
    vec3 normal, vec3 view
)
{
    vec3 half_vector = normalize(light_direction + view);

    float diffuse = max(dot(normal, light_direction), 0.0);
    float occlusion = 1.0 - groove_occlusion
        * pow(groove(local), groove_falloff);

    float rim = rim_strength
        * pow(1.0 - max(dot(normal, view), 0.0), rim_power);

    vec3 color = pow(paint, vec3(gamma));
    float gloss = 0.0;

    if (printed) {
        color *= 1.0 + sticker_grain
            * (2.0 * hash(local * GRAIN_SCALE + seed) - 1.0);

        gloss = shine.x * pow(max(dot(normal, half_vector), 0.0), shine.y);
    }

    vec3 lit = color * (
        (ambient + (1.0 - ambient) * diffuse) * occlusion + rim
    ) + gloss * occlusion * occlusion;

    return pow(max(lit * exposure, 0.0), vec3(1.0 / gamma));
}
