/*
 * The light of a drawing: three flat tones, by how much of the light a
 * surface faces, whatever the lighting is.
 */
const vec2 TONE_ENDS = vec2(0.42, 0.62);
const vec3 TONES = vec3(0.46, 0.72, 1.0);

float tone_of(float lit)
{
    // Multisampling sees no border inside a triangle: each one is
    // blended over the width of a pixel
    vec2 passed = clamp(
        (lit - TONE_ENDS) / max(across(lit), 1e-4) + 0.5, 0.0, 1.0
    );

    return mix(mix(TONES.x, TONES.y, passed.x), TONES.z, passed.y);
}
