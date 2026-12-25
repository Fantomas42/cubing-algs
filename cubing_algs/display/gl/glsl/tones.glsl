// The light a color of a palette stands for, and back.
vec3 to_linear(vec3 color)
{
    return mix(
        color / 12.92,
        pow((color + 0.055) / 1.055, vec3(2.4)),
        step(vec3(0.04045), color)
    );
}

vec3 to_screen(vec3 color)
{
    return mix(
        color * 12.92,
        1.055 * pow(max(color, 0.0), vec3(1.0 / 2.4)) - 0.055,
        step(vec3(0.0031308), color)
    );
}

/*
 * Khronos PBR Neutral: below its shoulder a color comes out as the
 * palette wrote it, and above it a highlight goes white without turning
 * into another hue.
 */
const float SHOULDER = 0.76;
const float DESATURATION = 0.15;

vec3 neutral(vec3 color)
{
    float lowest = min(color.r, min(color.g, color.b));
    color -= lowest < 0.08 ? lowest - 6.25 * lowest * lowest : 0.04;

    float peak = max(color.r, max(color.g, color.b));
    if (peak < SHOULDER) {
        return color;
    }

    float room = 1.0 - SHOULDER;
    float reached = 1.0 - room * room / (peak + room - SHOULDER);
    float kept = 1.0 / (DESATURATION * (peak - reached) + 1.0);

    return mix(vec3(reached), color * reached / peak, kept);
}
