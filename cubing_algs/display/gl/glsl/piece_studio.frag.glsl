uniform vec3 camera_position;
uniform float rim_strength;
uniform float rim_power;
uniform float specular_strength;
uniform float material_scatter;

flat in mat3 v_frame;
flat in float v_apart;
in vec3 v_local;
in vec3 v_place;
in vec3 v_facing;
in vec3 v_world;

out vec4 f_color;

void main()
{
    vec3 view = normalize(camera_position - v_world);
    vec3 facing = normalize(v_facing);
    vec3 normal = normalize(v_frame * facing);
    Surface made = surface(
        v_local, v_place, max(dot(normal, view), 0.0)
    );

    // What hides the light is looked for where the piece belongs, in the
    // frame of its own layers: directions go back there with it.
    float middle = (grid_size - 1.0) * 0.5;
    vec3 place = (v_cell - middle) * 2.0 / grid_size + v_local * cubie_half;
    bool turned = turning_axis >= 0
        && v_cell[max(turning_axis, 0)] > turning_layers.x - 0.5
        && v_cell[max(turning_axis, 0)] < turning_layers.y + 0.5;
    vec3 light = normalize(light_direction * v_frame);
    vec3 reflected = normalize(reflect(-view, normal) * v_frame);

    if (shaped) {
        // The light bends with the cube, for a straight one to hide it
        // as the bent one does right there. The side it falls on is the
        // one of the piece before it was bent.
        mat3 held = mat3(world);
        mat3 back = inverse(
            transpose(v_frame) * held * twist_slope(v_world * held)
                * transpose(held) * v_frame * press_slope(place)
        );
        float flat_part = 1.0 - cubie_rounding / cubie_half;

        facing = normalize(
            v_local - clamp(v_local, vec3(-flat_part), vec3(flat_part))
        );
        light = normalize(back * light);
        reflected = normalize(back * reflected);
    }

    // On its own, a point still reflects its own surface as it grazes it
    Exposed exposed = Exposed(1.0, 1.0, max(dot(facing, reflected), 0.0));

    // The flat of an outer face has nothing above it, unless a layer
    // turns and its corners stand out: most of a picture stops here.
    int ahead = widest(abs(facing));
    bool outer = facing[ahead] > 0.0
        ? v_cell[ahead] > grid_size - 1.5 : v_cell[ahead] < 0.5;
    bool level = outer && abs(facing[ahead]) > 0.9999;
    bool sheltered = !level;
    bool shaded = !level;

    if (level && turning_axis >= 0 && turning_axis != ahead) {
        float along = place[turning_axis];
        float drift = light[turning_axis] * OVERHANG
            / max(dot(facing, light), 0.001);

        sheltered = meets_turn(along - SKY_REACH, along + SKY_REACH);
        shaded = meets_turn(along, along + drift);
    }

    if (sheltered) {
        exposed.sky = open_sky(place, facing, turned, level);
        exposed.mirror = open_mirror(
            place, reflected, turned, level ? 0.12 * exposed.mirror : UNKNOWN
        );
    }
    if (dot(facing, light) <= 0.0) {
        exposed.light = 0.0;
    } else if (shaded) {
        exposed.light = open_light(
            place + facing * 0.004, light, turned, level
        );
    }

    // A piece taken away from its neighbors is hidden by them no more
    float apart = min(v_apart * 2.0, 1.0);
    exposed.sky = mix(exposed.sky, 1.0, apart);
    exposed.light = mix(exposed.light, 1.0, apart);
    exposed.mirror = mix(exposed.mirror, 1.0, apart);

    float rim = rim_strength
        * pow(1.0 - max(dot(normal, view), 0.0), rim_power);

    f_color = vec4(
        studio(
            to_linear(made.paint), made.roughness, made.metalness,
            max(made.coat, made.metalness) * specular_strength, rim,
            material_scatter * made.painted, normal, view, exposed
        ) + made.glow,
        1.0
    );
}
