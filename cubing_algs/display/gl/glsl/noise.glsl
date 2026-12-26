// Chance, the same at the same place, and what is drawn with it.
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
