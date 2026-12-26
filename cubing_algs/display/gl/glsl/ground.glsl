/*
 * The ground a cube stands on, and the background it melts into. It is
 * computed from where a ray of the camera meets it, and only ever laid
 * under the picture of the cube: nothing of it can come in front.
 */
uniform vec3 camera_position;
uniform mat3 view_rays;
uniform bool grounded;
uniform bool see_through;

// The ground goes away as the camera comes down to its level.
const float GROUND_RISE = 0.8;

// How wide a pixel is at a distance of one, for a picture of a given size.
float pixel_width(vec2 size)
{
    return 2.0 * length(view_rays[1]) / size.y;
}

/*
 * Find where the ground is seen in a direction, from -1 to 1 on both sides
 * of a picture. Answers with how much of it there is, none over the
 * horizon.
 */
float reached(vec2 place, out vec3 point)
{
    vec3 ray = view_rays * vec3(place, 1.0);
    float above = camera_position.y - floor_height;

    point = vec3(0.0);

    if (!grounded || ray.y >= 0.0 || above <= 0.0) {
        return 0.0;
    }

    point = camera_position - ray * above / ray.y;

    return (1.0 - ground_gone(point.xz)) * smoothstep(0.0, GROUND_RISE, above);
}

/*
 * What is seen of the ground, multiplied by how much of what is behind it
 * hides: all of it, unless it is laid over a desktop. ``seen`` is what it
 * reflects, multiplied by how much of the ground that hides, ``shade`` what
 * is left of the light on it, and ``fade`` how much of it there is, at a
 * ``place`` of a picture of a given size.
 */
vec4 lay_ground(vec2 place, vec2 size, vec4 seen, vec3 shade, float fade)
{
    if (see_through) {
        // The desktop is darkened by the shadow, in the colors of a screen
        vec3 color = to_screen(neutral(seen.rgb / max(seen.a, 1e-4)));

        seen.a *= fade;
        return vec4(color * seen.a, 1.0 - (1.0 - seen.a)
            * pow(mix(1.0, shade.g, fade), 1.0 / 2.2));
    }

    vec3 ray = normalize(view_rays * vec3(place * 2.0 - 1.0, 1.0));
    float pixel = pixel_width(size);
    vec3 light = behind_all(camera_position, ray, pixel);

    if (fade > 0.0) {
        vec3 paint = ground_paint(camera_position, ray, pixel);

        light = mix(light, paint * shade * (1.0 - seen.a) + seen.rgb, fade);
    }

    return vec4(clamp(to_screen(neutral(light)), 0.0, 1.0), 1.0);
}
