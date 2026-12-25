/*
 * Where the pieces of the cube are, as a distance: what a point is hidden
 * from the light by is asked to this, where no other piece can be seen
 * from a fragment.
 *
 * The cube is the grid it is at rest, one layer of it turned. A place of
 * the grid holding no piece is empty: the inside of a big cube, and the
 * holes dug by a mask.
 */
uniform float cubie_half;
uniform float cubie_rounding;
uniform float core_radius;
uniform int turning_axis;
uniform vec2 turning_layers;
uniform vec2 turning_spin;
uniform bool pierced;
uniform sampler3D pieces;

const float FAR = 1000.0;
const float UNKNOWN = -1.0;

// Turn a point as the layers have, or back with the opposite sine.
vec3 spin(vec3 point, float c, float s)
{

    if (turning_axis == 0) {
        return vec3(
            point.x, c * point.y - s * point.z, s * point.y + c * point.z
        );
    }
    if (turning_axis == 1) {
        return vec3(
            c * point.x + s * point.z, point.y, c * point.z - s * point.x
        );
    }
    return vec3(
        c * point.x - s * point.y, s * point.x + c * point.y, point.z
    );
}

bool vacant(vec3 cell)
{
    if (all(greaterThan(cell, vec3(0.5)))
            && all(lessThan(cell, vec3(grid_size - 1.5)))) {
        return true;
    }
    return pierced && texelFetch(pieces, ivec3(cell + 0.5), 0).r < 0.5;
}

// Distance to a piece, of a point given from its center.
float piece(vec3 local)
{
    vec3 d = abs(local) - cubie_half + cubie_rounding;

    return length(max(d, 0.0))
        + min(max(d.x, max(d.y, d.z)), 0.0) - cubie_rounding;
}

// Distance to the pieces standing between two corners of the grid.
float block(vec3 point, vec3 low, vec3 high)
{
    float pitch = 2.0 / grid_size;
    float middle = (grid_size - 1.0) * 0.5;
    vec3 cell = clamp(floor(point / pitch + middle + 0.5), low, high);
    vec3 local = point - (cell - middle) * pitch;

    if (!vacant(cell)) {
        return piece(local);
    }

    // In an empty place, the closest wall is the one of a neighbor.
    float closest = pitch;
    vec3 reach = abs(local);
    vec3 beyond = max(reach - cubie_half, 0.0);

    for (int axis = 0; axis < 3; axis++) {
        vec3 next = cell;
        next[axis] += local[axis] < 0.0 ? -1.0 : 1.0;

        if (reach[axis] < pitch * 0.5
                && next[axis] > low[axis] - 0.5
                && next[axis] < high[axis] + 0.5
                && !vacant(next)) {
            vec3 gap = beyond;
            gap[axis] = pitch - cubie_half - reach[axis];
            float wall = length(gap);

            // A ball is further than the box it is in
            if (cubie_rounding > 0.5 * cubie_half) {
                gap = reach;
                gap[axis] -= pitch;
                wall = piece(gap);
            }

            closest = min(closest, wall);
        }
    }

    return closest;
}

/*
 * Distance to the cube, of a point given in the frame of the layers it
 * belongs to: ``turned`` says whether they are the ones turning. A point
 * over the flat of a face knows how far its own layers are, and gives it
 * as ``own``: only the other ones are looked at. ``UNKNOWN`` otherwise.
 */
float cube_distance(vec3 point, bool turned, float own)
{
    vec3 low = vec3(0.0);
    vec3 high = vec3(grid_size - 1.0);
    bool known = own >= 0.0;
    float closest = known ? own : length(point) - core_radius;

    if (turning_axis < 0) {
        return min(closest, block(point, low, high));
    }

    vec3 still = turned ? spin(point, turning_spin.x, turning_spin.y) : point;
    vec3 moved = turned ? point : spin(point, turning_spin.x, -turning_spin.y);

    // The layers of the point come first, being the closest most of the
    // time: a slab further than what was already found is not even looked
    // into, and each one is dear.
    float pitch = 2.0 / grid_size;
    float along = point[turning_axis];
    float bottom = turning_layers.x * pitch - 1.0;
    float top = (turning_layers.y + 1.0) * pitch - 1.0;

    vec3 from = low;
    vec3 to = high;
    from[turning_axis] = turning_layers.x;
    to[turning_axis] = turning_layers.y;

    if (turned && !known) {
        closest = min(closest, block(moved, from, to));
    }
    if (turned || !known) {
        if (turning_layers.x > 0.5 && along - bottom < closest) {
            vec3 under = high;
            under[turning_axis] = turning_layers.x - 1.0;
            closest = min(closest, block(still, low, under));
        }
        if (turning_layers.y < grid_size - 1.5 && top - along < closest) {
            vec3 over = low;
            over[turning_axis] = turning_layers.y + 1.0;
            closest = min(closest, block(still, over, high));
        }
    }
    if (!turned && max(bottom - along, along - top) < closest) {
        closest = min(closest, block(moved, from, to));
    }

    return closest;
}

// How far around itself a point looks for what hides the sky.
const float SKY_REACH = 0.44;

// How far above a face the corner of a layer turning next to it stands,
// at the most: half the diagonal of the cube, less half its side.
const float OVERHANG = 0.4143;

// Whether a span along the axis of the turn, between two places given in
// any order, meets one of the planes the layers slide on: the sides of
// the cube are none of them.
bool meets_turn(float from, float to)
{
    vec2 planes = vec2(turning_layers.x, turning_layers.y + 1.0)
        * 2.0 / grid_size - 1.0;
    planes = mix(planes, vec2(FAR), greaterThan(abs(planes), vec2(0.999)));

    return any(lessThan(
        abs(planes - 0.5 * (from + to)), vec2(0.5 * abs(to - from))
    ));
}

// How much of the sky a point sees, the pieces around hiding the rest.
// ``level`` says it is on the flat of an outer face, here and below.
float open_sky(vec3 point, vec3 normal, bool turned, bool level)
{
    float hidden = 0.0;
    float weight = 1.0;

    for (int i = 1; i <= 4; i++) {
        float reach = 0.0275 * float(i * i);
        hidden += weight * (reach - cube_distance(
            point + normal * reach, turned, level ? reach : UNKNOWN
        ));
        weight *= 0.55;
    }

    return clamp(1.0 - 3.2 * hidden, 0.0, 1.0);
}

// How far along a ray leaves a box, zero when it never meets it.
float way_out(vec3 point, vec3 direction, vec3 low, vec3 high)
{
    vec3 across = 1.0 / (direction + mix(
        vec3(0.0), vec3(1e-6), lessThan(abs(direction), vec3(1e-6))
    ));
    vec3 first = (low - point) * across;
    vec3 last = (high - point) * across;
    vec3 enter = min(first, last);
    vec3 leave = max(first, last);
    float far = min(leave.x, min(leave.y, leave.z));

    return max(enter.x, max(enter.y, enter.z)) < far ? max(far, 0.0) : 0.0;
}

// How wide of a turning layer a ray still catches its soft shadow.
const float PENUMBRA = 0.1;

// How far a ray has something to meet: the end of the cube, and the one
// of the layers turning out of it when it goes their way.
float light_reach(vec3 point, vec3 light, bool turned)
{
    if (turning_axis < 0) {
        return way_out(point, light, vec3(-1.0), vec3(1.0));
    }

    float s = turned ? turning_spin.y : -turning_spin.y;
    vec3 other_point = spin(point, turning_spin.x, s);
    vec3 other_light = spin(light, turning_spin.x, s);
    vec3 low = vec3(-1.0 - PENUMBRA);
    vec3 high = vec3(1.0 + PENUMBRA);
    low[turning_axis] = turning_layers.x * 2.0 / grid_size - 1.0 - PENUMBRA;
    high[turning_axis] = (turning_layers.y + 1.0) * 2.0 / grid_size - 1.0
        + PENUMBRA;

    return max(
        way_out(
            turned ? other_point : point, turned ? other_light : light,
            vec3(-1.0), vec3(1.0)
        ),
        way_out(
            turned ? point : other_point, turned ? light : other_light,
            low, high
        )
    );
}

// How much of the main light reaches a point, its shadow softened by the
// distance to what casts it. A flat face never shades itself, so the
// light leaving it only looks for the other layers.
float open_light(vec3 point, vec3 light, bool turned, bool level)
{
    float lit = 1.0;
    float along = 0.02;
    float reach = light_reach(point, light, turned);

    for (int i = 0; i < 24 && along < reach; i++) {
        float gap = cube_distance(
            point + light * along, turned, level ? FAR : UNKNOWN
        );

        if (gap < 0.001) {
            return 0.0;
        }

        lit = min(lit, 9.0 * gap / along);
        along += clamp(gap, 0.01, 0.3);
    }

    return smoothstep(0.0, 1.0, lit);
}

// How much of what a point reflects is the studio, and not the cube.
float open_mirror(vec3 point, vec3 reflected, bool turned, float own)
{
    return clamp(
        cube_distance(point + reflected * 0.12, turned, own) / 0.12, 0.0, 1.0
    );
}
