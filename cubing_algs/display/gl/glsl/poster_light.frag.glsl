/*
 * A sample of every pixel of a cube made of light, which goes straight
 * through it, and of the ground it lights.
 */
// Everything a ray goes through in a cube made of light.
vec4 glowing(vec3 from, vec3 ray)
{
    vec4 sum = vec4(0.0);
    Course way = course(from, ray);
    Hit hit;
    int node = 0;
    vec3 local;
    vec3 place;
    vec3 normal;

    while (next_piece(way, FAR, node, hit)) {
        vec3 point = from + hit.away * ray;
        tell(hit.body);

        for (int i = 0; i < 2; i++) {
            look_at(hit, point, local, place, normal);
            sum += light_from(side_light(
                surface(local, place, 1.0), local, grazed(normal, ray)
            ), point, camera_position);

            if (i == 0) {
                point += CLEAR * ray;
                point += leave(point, ray, hit.body) * ray;
            }
        }
    }

    float core = core_radius > 0.0 ? enter_ball(from, ray, core_radius) : FAR;

    if (core > 0.0 && core < FAR) {
        vec3 point = from + core * ray;

        sum += light_from(
            core_light(core_color, grazed(point / core_radius, ray)), point,
            camera_position
        );
    }

    return sum;
}

void main()
{
    vec3 ray = first_ray();
    float gone;
    float ground = to_ground(camera_position, ray, gone);

    traced_seen = vec4(0.0);
    traced_shade = vec4(1.0);

    vec3 from = camera_position;
    bool mirrored = false;

    // The cube first, then the ground behind it
    for (int i = 0; i < 2; i++) {
        vec4 light = glowing(from, ray);

        if (i == 0) {
            traced_cube = light;

            if (gone >= 1.0) {
                return;
            }

            from += ground * ray;
            from.y = floor_height + CLEAR;
            mirrored = reflecting(ray);
        } else if (mirrored) {
            traced_seen = light * ground_shine / GROUND_MIRRORED;
        } else {
            traced_seen.rgb = min(light.rgb, BRIGHTEST) * ground_spill
                / (1.0 - GROUND_MIRRORED);
        }
    }
}
