/*
 * The pieces of the cube, for a ray to meet: each one a box whose edges
 * are rounded, up to a ball, wherever its matrix puts it. They are sorted
 * in boxes within boxes, read one after the other: one that is missed
 * tells which comes next.
 *
 * The pieces of a bent cube are met in the frame of the cube, by walking
 * along the ray; the other ones in the world, by solving where it enters.
 */
uniform sampler2D piece_table;
uniform sampler2D box_table;
uniform int box_count;
uniform float cubie_half;
uniform float cubie_rounding;
uniform float core_radius;

// What a hit tells it met, beside the number of a piece.
const int NOTHING = -1;
const int CORE = -2;

const float FAR = 1000.0;

// How far from a surface a ray leaves it, the pieces at their own size.
const float CLEARANCE = 0.0015;
#define CLEAR (CLEARANCE * piece_scale)

// How many values a piece is told in, and a box, four at a time.
const int PIECE_TEXELS = 11;
const int BOX_TEXELS = 2;

// The rows of the table a piece is told in.
const int POSE = 0;
const int CELL = 3;
const int ANCHOR = 4;
const int COLORS = 5;

// How a ray walks along a bent piece: how many steps at most, the shortest
// one as a share of the half of a piece, and how many times the place it
// enters at is then halved.
const int STRIDES = 96;
const float SHORTEST = 0.03;
const int HALVINGS = 9;

struct Hit {
    float away;
    int body;
};

struct Piece {
    mat3 turn;
    vec3 shift;
};

// A texture is only so high: a long table goes on in its next columns.
vec4 fetched(sampler2D table, int texels, int texel, int row)
{
    int high = textureSize(table, 0).y;

    return texelFetch(
        table, ivec2(texel + texels * (row / high), row % high), 0
    );
}

vec4 told(int body, int row)
{
    return fetched(piece_table, PIECE_TEXELS, row, body);
}

// How the world, or the cube when it is bent, is seen from a piece.
Piece pose(int body)
{
    vec4 x = told(body, POSE);
    vec4 y = told(body, POSE + 1);
    vec4 z = told(body, POSE + 2);

    return Piece(
        transpose(mat3(x.xyz, y.xyz, z.xyz)), vec3(x.w, y.w, z.w)
    );
}

// Have the colors of a piece at hand for ``surface()``.
void tell(int body)
{
    v_cell = told(body, CELL).xyz;
    v_colors_low = mat3(
        told(body, COLORS).rgb, told(body, COLORS + 1).rgb,
        told(body, COLORS + 2).rgb
    );
    v_colors_high = mat3(
        told(body, COLORS + 3).rgb, told(body, COLORS + 4).rgb,
        told(body, COLORS + 5).rgb
    );
}

// The place of a piece in the cube at rest.
vec3 home_of(vec3 cell)
{
    return (cell + 0.5) * 2.0 / grid_size - 1.0;
}

// Where a line enters a ball around the origin, ``FAR`` when it misses.
float enter_ball(vec3 from, vec3 ray, float radius)
{
    float a = dot(ray, ray);
    float b = dot(from, ray);
    vec3 closest = from - ray * b / a;
    float h = radius * radius - dot(closest, closest);

    return h < 0.0 ? FAR : (-b - sqrt(h * a)) / a;
}

/*
 * Where a line enters a rounded box around the origin, ``FAR`` when it
 * misses it. The ray is of any length, and what comes out is told in it.
 */
float enter_box(vec3 from, vec3 ray)
{
    float flat_part = cubie_half - cubie_rounding;

    if (flat_part < 1e-5) {
        return enter_ball(from, ray, cubie_rounding);
    }

    vec3 slope = 1.0 / mix(ray, vec3(1e-9), lessThan(abs(ray), vec3(1e-9)));
    vec3 middle = -from * slope;
    vec3 reach = abs(slope) * cubie_half;
    vec3 enters = middle - reach;
    vec3 leaves = middle + reach;
    float near = max(enters.x, max(enters.y, enters.z));

    if (near > min(leaves.x, min(leaves.y, leaves.z))) {
        return FAR;
    }

    // Everything happens in the corner of the box the line comes in by, and
    // is solved from there: seen from hundreds of pieces away, as on a
    // wall, a rounding is lost in the squares of the distance
    vec3 point = from + near * ray;
    from = point;
    vec3 side = mix(vec3(-1.0), vec3(1.0), greaterThanEqual(point, vec3(0.0)));
    from *= side;
    ray *= side;
    point = point * side - flat_part;
    point = max(point, point.yzx);

    if (min(point.x, min(point.y, point.z)) < 0.0) {
        return near;
    }

    vec3 gap = from - flat_part;
    vec3 rays = ray * ray;
    vec3 gaps = gap * gap;
    vec3 both = gap * ray;
    float square = cubie_rounding * cubie_rounding;
    float found = enter_ball(gap, ray, cubie_rounding);

    for (int axis = 0; axis < 3; axis++) {
        vec3 kept = vec3(1.0);
        kept[axis] = 0.0;

        float a = dot(rays, kept);
        float b = dot(both, kept);
        float h = b * b - a * (dot(gaps, kept) - square);

        if (h > 0.0 && a > 0.0) {
            h = (-b - sqrt(h)) / a;

            if (h < found && abs(from[axis] + ray[axis] * h) < flat_part) {
                found = h;
            }
        }
    }

    return found < FAR ? near + found : FAR;
}

// Where a point of a bent cube was, its piece at rest, and how much the
// room around it was pressed.
vec3 unbent(vec3 point, Piece piece, vec3 home, out float pressing)
{
    vec3 place = piece.turn * untwisted(point) + piece.shift + home;
    float away = length(place);

    pressing = 1.0;

    if (shape_pillow.y > 0.0 && away > shape_pillow.x) {
        float room = shape_pillow.y - shape_pillow.x;

        pressing = max((shape_pillow.y - away) / room, 1e-3);
        place *= (shape_pillow.x - room * log(pressing)) / away;
    }

    return place;
}

// Distance to a bent piece, less than the true one.
float bent_piece(vec3 point, Piece piece, vec3 home)
{
    float pressing;
    vec3 place = unbent(point, piece, home, pressing) - home;
    vec3 gap = abs(place) - cubie_half + cubie_rounding;

    float away = (
        length(max(gap, 0.0)) + min(max(gap.x, max(gap.y, gap.z)), 0.0)
        - cubie_rounding
    ) * pressing / (1.0 + abs(shape_twist));

    // Out of the ball everything is pressed in, the way to it is known
    return shape_pillow.y > 0.0
        ? max(away, length(point) - shape_pillow.y) : away;
}

// Walk along a ray to the surface of a bent piece, from either side of it.
float walk(vec3 from, vec3 ray, int body, vec2 span, float side)
{
    Piece piece = pose(body);
    vec3 home = home_of(told(body, CELL).xyz);
    float least = cubie_half * SHORTEST;
    float before = span.x;
    float away = span.x;

    for (int i = 0; i < STRIDES && away < span.y; i++) {
        float gap = side * bent_piece(from + away * ray, piece, home);

        if (gap < 0.0 && i > 0) {
            for (int j = 0; j < HALVINGS; j++) {
                float middle = 0.5 * (before + away);

                if (side * bent_piece(from + middle * ray, piece, home)
                        < 0.0) {
                    away = middle;
                } else {
                    before = middle;
                }
            }
            return before;
        }

        before = away;
        away += max(gap, least);
    }

    return FAR;
}

// Where a ray inside a piece comes out of it.
float leave(vec3 from, vec3 ray, int body)
{
    if (shaped) {
        return walk(
            from * mat3(world), ray * mat3(world), body,
            vec2(0.0, 5.0 * cubie_half), -1.0
        );
    }

    // The way out is the way in, seen from the other end
    Piece piece = pose(body);
    vec3 way = piece.turn * ray;
    vec3 start = piece.turn * from + piece.shift;
    float beyond = 4.0 * cubie_half / length(way);
    float back = enter_box(start + way * beyond, -way);

    return back >= FAR ? CLEAR : beyond - back;
}

// Where a ray meets a box of the table, before a given distance.
vec2 within(vec3 low, vec3 high, vec3 from, vec3 slope, float limit)
{
    vec3 one = (low - from) * slope;
    vec3 other = (high - from) * slope;
    vec3 enters = min(one, other);
    vec3 leaves = max(one, other);

    return vec2(
        max(max(enters.x, enters.y), max(enters.z, 0.0)),
        min(min(leaves.x, leaves.y), min(leaves.z, limit))
    );
}

// Where a ray enters a piece, once it is known to go through its box.
float enter(vec3 from, vec3 ray, int body, vec2 span)
{
    if (shaped) {
        return walk(from, ray, body, span, 1.0);
    }

    Piece piece = pose(body);

    return enter_box(piece.turn * from + piece.shift, piece.turn * ray);
}

// A ray as the table of boxes is told, and how it goes through one.
struct Course {
    vec3 from;
    vec3 ray;
    vec3 slope;
};

Course course(vec3 from, vec3 ray)
{
    if (shaped) {
        from = from * mat3(world);
        ray = ray * mat3(world);
    }

    return Course(
        from, ray,
        1.0 / mix(ray, vec3(1e-9), lessThan(abs(ray), vec3(1e-9)))
    );
}

/*
 * The next piece a ray meets before a given distance, in the order of the
 * table and not of the ray. ``node`` is where to go on from.
 */
bool next_piece(Course way, float limit, inout int node, out Hit hit)
{
    while (node < box_count) {
        vec4 low = fetched(box_table, BOX_TEXELS, 0, node);
        vec4 high = fetched(box_table, BOX_TEXELS, 1, node);
        vec2 span = within(low.xyz, high.xyz, way.from, way.slope, limit);

        if (span.x > span.y) {
            // Always forward, whatever the table holds: a loop with no end
            // would have the driver reset the screen
            node = max(int(low.w), node + 1);
            continue;
        }

        node += 1;

        if (high.w >= 0.0) {
            hit = Hit(enter(way.from, way.ray, int(high.w), span), int(high.w));

            if (hit.away > 0.0 && hit.away < limit) {
                return true;
            }
        }
    }

    return false;
}

Hit nearest(vec3 from, vec3 ray)
{
    Course way = course(from, ray);
    Hit found = Hit(FAR, NOTHING);
    Hit hit;
    int node = 0;

    if (core_radius > 0.0) {
        float away = enter_ball(from, ray, core_radius);

        if (away > 0.0 && away < FAR) {
            found = Hit(away, CORE);
        }
    }

    while (next_piece(way, found.away, node, hit)) {
        found = hit;
    }

    return found;
}

/*
 * What a ray met: its place in the piece, the one its pattern is read at,
 * and which way the surface faces.
 */
void look_at(
    Hit hit, vec3 point, out vec3 local, out vec3 place, out vec3 normal
)
{
    if (hit.body == CORE) {
        local = place = vec3(0.0);
        normal = normalize(point);
        return;
    }

    Piece piece = pose(hit.body);
    vec3 home = home_of(told(hit.body, CELL).xyz);
    float flat_part = cubie_half - cubie_rounding;
    vec3 inside;

    if (shaped) {
        float pressing;
        vec3 seen = point * mat3(world);

        place = unbent(seen, piece, home, pressing);
        inside = place - home;
        normal = inside - clamp(inside, vec3(-flat_part), vec3(flat_part));

        mat3 slope = twist_slope(seen) * inverse(piece.turn)
            * press_slope(place);
        normal = mat3(world) * (transpose(inverse(slope)) * normal);
    } else {
        inside = piece.turn * point + piece.shift;
        place = home + inside;
        normal = inside - clamp(inside, vec3(-flat_part), vec3(flat_part));
        normal = transpose(piece.turn) * normal;
    }

    normal = normalize(normal);
    local = inside / cubie_half;
    place = anchored(told(hit.body, ANCHOR).xyz, place);
}
