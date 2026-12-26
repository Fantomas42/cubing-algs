/*
 * A sample of every pixel, the light followed from one bounce to the next
 * through the very cube the other programs draw: its pieces where they
 * are, its materials, its studio. What they work out from the grid, the
 * shade of a groove, the shadow on the ground, is here what happens.
 *
 * A compiler writes a function again wherever it is called: a path from
 * the camera, one from the ground and the light asked for on the way go
 * through the same lines, without which it takes a minute.
 */
uniform int bounces;
uniform bool glassy;
uniform float ground_shadow;
uniform bool surrounded;
uniform float gamma;
uniform float rim_strength;
uniform float rim_power;
uniform float specular_strength;
uniform float specular_power;
uniform float material_scatter;
uniform float core_metalness;
uniform float core_specular_strength;
uniform float core_specular_power;
uniform float core_rim_strength;
uniform float core_rim_power;

// After how many bounces a path is left to chance, the darkest first.
const int SURE_BOUNCES = 5;

// What bends the light in glass, and what a mass of it takes from it.
const float GLASS_INDEX = 1.42;
const vec3 GLASS_MASS = vec3(0.16, 0.08, 0.06);

// How deep on a side of a piece its glass is dyed.
const vec2 DYED = vec2(0.90, 0.94);

// How much of the studio is seen through glass with nothing behind it: the
// rest lets through whatever the picture is laid over.
const float VEIL = 0.55;

// How far apart, in halves of a piece, two sides are a groove, the light
// they send one another being left out: two white pieces would not be told
// apart.
const float GROOVE = 0.6;

// The highlight of a core by default, and the roughness it stands for.
const float PLAIN_STRENGTH = 0.45;
const float PLAIN_POWER = 18.0;
const float POLISHED = 0.15;

// The roughness the highlight of the classic lamp stands for.
const float PLAIN_ROUGHNESS = 0.34;

// The light that comes from what shines on the way of a path, told apart.
vec3 shone;

// Whether a path met the cube.
bool met;

vec3 dye_of(Surface made, vec3 local)
{
    vec3 outer = max(
        step(vec3(grid_size - 1.5), v_cell) * local,
        step(v_cell, vec3(0.5)) * -local
    );
    float share = made.painted;

    // A ball is of its color all around
    if (!round_pieces) {
        share *= smoothstep(
            DYED.x, DYED.y, max(outer.x, max(outer.y, outer.z))
        );
    }

    return mix(
        vec3(1.0), pow(to_linear(made.paint) + 0.02, vec3(0.6)), share
    );
}

/*
 * How much of a light reaches a point: all of it or nothing, but through
 * glass, which dyes it. The light is not bent on its way: where it should
 * gather is out of reach of a path going to a lamp.
 */
vec3 reaching(vec3 from, vec3 ray)
{
    vec3 left = vec3(1.0);

    float core = core_radius > 0.0 ? enter_ball(from, ray, core_radius) : FAR;

    if (core > 0.0 && core < FAR) {
        return vec3(0.0);
    }

    Course way = course(from, ray);
    Hit hit;
    int node = 0;

    while (next_piece(way, FAR, node, hit)) {
        if (!glassy) {
            return vec3(0.0);
        }

        vec3 local;
        vec3 place;
        vec3 normal;
        vec3 point = from + hit.away * ray;
        tell(hit.body);

        for (int i = 0; i < 2; i++) {
            look_at(hit, point, local, place, normal);
            left *= dye_of(surface(local, place, 1.0), local) * 0.96;

            if (i == 0) {
                point += CLEAR * ray;
                point += leave(point, ray, hit.body) * ray;
            }
        }
    }

    return left;
}

vec3 linear(vec3 color)
{
    return lamplit ? pow(color, vec3(gamma)) : to_linear(color);
}

/*
 * The light coming back along a ray, and how much of what is behind it
 * hides. ``landed`` tells that the ray leaves the ground, gathering what
 * lights it.
 */
vec4 followed(vec3 from, vec3 ray, bool landed)
{
    vec3 left = vec3(1.0);
    vec3 sum = vec3(0.0);
    bool through = !landed;
    bool gathered = landed;
    float gain = landed ? 1.0 : exposure;
    float roughness = 0.0;
    int body = NOTHING;

    // The main light is asked for, a path never finding it: where it comes
    // from, and how much there is of it to come
    vec3 light = toward_light();
    vec3 awaited = landed && light.y > 0.0
        ? key_light() * light_direction.y : vec3(0.0);

    shone = vec3(0.0);
    met = false;

    for (int bounce = 0; bounce <= bounces; bounce++) {
        if (awaited != vec3(0.0)) {
            sum += awaited * reaching(from, light);
            awaited = vec3(0.0);
        }

        if (bounce == bounces || left == vec3(0.0)) {
            break;
        }

        Hit hit = Hit(FAR, NOTHING);
        float gone = 1.0;
        float ground = FAR;

        if (body == NOTHING) {
            hit = nearest(from, ray);
            ground = to_ground(from, ray, gone);
        } else {
            hit = Hit(leave(from, ray, body), body);
        }

        if (ground < hit.away && !chosen(gone)) {
            // The ground seen by the cube, in the light left on it
            vec3 paint = ground_paint(from, ray, pixel_width(picture_size));

            light = toward_light();
            from += ground * ray;
            from.y = floor_height + CLEAR;
            gain = through ? 1.0 : gain;
            left *= paint / open_ground();
            awaited = light.y > 0.0
                ? left * gain * key_light() * light_direction.y : vec3(0.0);
            ray = scattered(UP, chances());
            through = false;
            gathered = true;
            continue;
        }

        if (hit.away >= FAR) {
            // What melted into the background is the background
            if (through && surrounded) {
                vec3 seen = behind_all(from, ray, pixel_width(picture_size));

                return vec4(min(sum + left * seen, BRIGHTEST), 1.0);
            }

            float veil = through ? VEIL : 1.0;

            sum += veil * left * gain * studio_light(ray, roughness, gathered);

            return vec4(
                min(sum, BRIGHTEST),
                1.0 - (1.0 - veil) * max(left.r, max(left.g, left.b))
            );
        }

        vec3 local;
        vec3 place;
        vec3 normal;
        vec3 point = from + hit.away * ray;

        look_at(hit, point, local, place, normal);
        gain = exposure;
        met = true;

        float facing = abs(dot(normal, ray));
        Surface made;
        float rim;
        float scatter = 0.0;

        if (hit.body == CORE) {
            made = Surface(
                core_color, 1.0, 0.0,
                POLISHED * sqrt(
                    (PLAIN_POWER + 2.0) / (core_specular_power + 2.0)
                ),
                core_metalness, core_specular_strength / PLAIN_STRENGTH,
                vec3(0.0)
            );
            rim = core_rim_strength * pow(1.0 - facing, core_rim_power);
        } else {
            tell(hit.body);
            made = surface(local, place, facing);
            rim = rim_strength * pow(1.0 - facing, rim_power);
            scatter = material_scatter * made.painted;
        }

        if (glassy && hit.body != CORE) {
            bool inside = body != NOTHING;
            vec3 near = inside ? -normal : normal;
            vec3 bent = refract(
                ray, near, inside ? GLASS_INDEX : 1.0 / GLASS_INDEX
            );
            // A look leaving the glass is as grazing as it is outside
            float seen = inside && bent != vec3(0.0) ? dot(-near, bent)
                : dot(-ray, near);
            float mirror = bent == vec3(0.0) ? 1.0
                : 0.04 + 0.96 * pow(1.0 - clamp(seen, 0.0, 1.0), 5.0);

            if (inside) {
                left *= exp(-hit.away * GLASS_MASS);
            }

            roughness = made.roughness;
            gathered = false;

            if (chosen(mirror)) {
                ray = reflect(ray, near);
                from = point + near * CLEAR;
                through = false;
            } else {
                left *= dye_of(made, local);
                ray = bent;
                from = point - near * CLEAR;
                body = inside ? NOTHING : hit.body;
            }
        } else {
            vec3 color = linear(made.paint);
            vec3 base = mix(vec3(lamplit ? 0.0 : 0.04), color, made.metalness);
            float gloss = max(made.coat, made.metalness)
                * (hit.body == CORE || lamplit ? 1.0 : specular_strength);
            vec3 mirror = lamplit ? base : (
                base + (max(vec3(1.0 - made.roughness), base) - base)
                    * pow(1.0 - facing, 5.0)
            ) * gloss;
            vec3 matte = color * (1.0 - made.metalness);
            float most = max(mirror.r, max(mirror.g, mirror.b));
            float mirrored = most
                / max(most + max(matte.r, max(matte.g, matte.b)), 1e-4);

            if (gathered) {
                left *= smoothstep(0.0, GROOVE, hit.away / cubie_half);
            }

            through = false;
            shone += left * made.glow;
            sum += left * made.glow;

            light = toward_light();
            float lit = dot(normal, light_direction);

            from = point + normal * CLEAR;

            if (scatter > 0.0) {
                sum += left * gain * matte * scatter * vec3(
                    0.55 * ambient + 0.5 * pow(1.0 - facing, 2.0)
                    + 0.88 * key_strength * max((lit + 0.6) / 1.6, 0.0)
                );
                matte *= 1.0 - scatter;
            }

            sum += left * gain * matte * rim;

            if (lit > 0.0 && dot(normal, light) > 0.0) {
                vec3 bright = matte * key_light() * lit;

                if (lamplit) {
                    float sharp = PLAIN_ROUGHNESS / made.roughness;

                    bright += specular_strength * made.coat * made.painted
                        * pow(
                            max(dot(normal, normalize(light_direction - ray)),
                                0.0),
                            specular_power * sharp * sharp
                        );
                }

                awaited = left * gain * bright;
            }

            vec2 drawn = chances();

            if (chosen(mirrored)) {
                float rough = made.roughness * made.roughness;

                left *= mirror / mirrored;
                roughness = made.roughness;
                gathered = false;
                ray = reflect(ray, normal);
                ray = normalize(
                    ray + rough * (scattered(normal, drawn) - normal)
                );
            } else {
                left *= matte / (1.0 - mirrored);
                gathered = true;
                ray = scattered(normal, drawn);
            }

            if (dot(ray, normal) <= 0.0) {
                left = vec3(0.0);
            }
        }

        if (bounce >= SURE_BOUNCES && left != vec3(0.0)) {
            float most = max(left.r, max(left.g, left.b));

            if (!chosen(clamp(most, 0.05, 1.0))) {
                left = vec3(0.0);
            }
            left /= clamp(most, 0.05, 1.0);
        }
    }

    return vec4(min(sum, BRIGHTEST), 1.0);
}

void main()
{
    vec3 ray = first_ray();
    vec3 from = camera_position;
    float gone;
    float ground = to_ground(from, ray, gone);
    bool cube = nearest(from, ray).away < ground;
    bool mirrored = false;

    traced_cube = traced_seen = vec4(0.0);
    traced_shade = vec4(1.0);

    if (!cube) {
        if (gone >= 1.0) {
            return;
        }

        from += ground * ray;
        from.y = floor_height + CLEAR;
        mirrored = reflecting(ray);
    }

    vec4 light = followed(from, ray, !cube && !mirrored);

    if (cube) {
        traced_cube = light;
        traced_shade.rgb = vec3(1.0 - light.a);
    } else if (mirrored) {
        // Nothing but the cube is reflected, the ground being dull
        traced_seen = met ? light * ground_shine / GROUND_MIRRORED : vec4(0.0);
        traced_shade.rgb = vec3(0.0);
    } else {
        float share = 1.0 / (1.0 - GROUND_MIRRORED);

        traced_seen.rgb = min(shone, BRIGHTEST) * ground_spill * share;
        traced_shade.rgb = share * mix(
            vec3(1.0), (light.rgb - min(shone, light.rgb)) / open_ground(),
            ground_shadow
        );
    }
}
