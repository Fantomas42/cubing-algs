/*
 * What a point of a piece is made of: the color of a side, or the
 * plastic. It is read off the place of the point in its piece, never off
 * the mesh, so any form of piece is painted the same way. What the
 * material draws in its color is left to ``adorn()``, which another chunk
 * writes.
 */
uniform vec3 plastic_color;
uniform bool round_pieces;
uniform bool material_printed;
uniform float material_roughness;
uniform float material_metalness;
uniform float material_coat;
uniform vec3 material_tint;
uniform float material_tinted;

flat in mat3 v_colors_low;
flat in mat3 v_colors_high;
flat in vec3 v_cell;

struct Surface {
    vec3 paint;
    float painted;
    float side;
    float roughness;
    float metalness;
    float coat;
    vec3 glow;
};

void adorn(inout Surface made, vec3 place, float facing);

// Lower than any place on a piece.
const float NOWHERE = -1000.0;

// How far down the sides of a groove a color molded in the piece runs,
// as a share of its half extent: past it, the plastic shows.
const float COLOR_DEPTH = 0.25;

// A printed sticker: its half extent, and the radius of its corners.
const float STICKER_EXTENT = 0.86;
const float STICKER_CORNER = 0.20;
const float STICKER_DEPTH = 0.90;

// The same on a ball, which is colored all over: a sticker is a cap, and
// the ones of a corner stay clear of one another.
const float BALL_STICKER = 0.80;

// The plastic itself, darker and duller than what is painted on it.
const float PLASTIC_ROUGHNESS = 0.45;
const float PLASTIC_COAT = 0.60;

// Index of the widest of three values.
int widest(vec3 values)
{
    if (values.x > values.y) {
        return values.x > values.z ? 0 : 2;
    }
    return values.y > values.z ? 1 : 2;
}

// Index of the side at one end of an axis, in the order U R F D L B.
int side_of(int axis, float place)
{
    int side = axis == 0 ? 1 : axis == 1 ? 0 : 2;

    return place > 0.0 ? side : side + 3;
}

vec3 side_color(int side)
{
    return side < 3 ? v_colors_low[side] : v_colors_high[side - 3];
}

/*
 * ``local`` is the place of the point in its piece, ``place`` the one its
 * pattern is read at, and ``facing`` how much it is seen face on.
 */
Surface surface(vec3 local, vec3 place, float facing)
{
    // Only the sides on the outside of the cube carry a color. The other
    // ones are pushed out of the comparison.
    vec3 high = step(vec3(grid_size - 1.5), v_cell);
    vec3 low = step(v_cell, vec3(0.5));
    vec3 reach = max(
        mix(vec3(NOWHERE), local, high), mix(vec3(NOWHERE), -local, low)
    );

    // Borders drawn inside a triangle get nothing from multisampling:
    // each one is blended over the width of a pixel instead.
    vec3 pixel = max(fwidth(local), vec3(1e-5));

    int first = widest(reach);
    float depth = reach[first];

    // A ball is of its color all around, and has no other side
    vec3 ends = high - low;
    vec3 toward = round_pieces ? mix(ends, local, equal(ends, vec3(0.0)))
        : local;
    int side = side_of(first, toward[first]);

    vec3 others = reach;
    others[first] = 2.0 * NOWHERE;
    int second = widest(others);

    vec3 color = side_color(side);
    float share = clamp(
        (depth - reach[second]) / (pixel[first] + pixel[second]) + 0.5,
        0.0, 1.0
    );
    color = mix(side_color(side_of(second, toward[second])), color, share);

    float painted;

    if (material_printed) {
        vec2 place = abs(
            first == 0 ? local.yz : first == 1 ? local.xz : local.xy
        );
        vec2 border = first == 0 ? pixel.yz : first == 1 ? pixel.xz : pixel.xy;
        vec2 corner = place - STICKER_EXTENT + STICKER_CORNER;
        float outside = length(max(corner, 0.0))
            + min(max(corner.x, corner.y), 0.0) - STICKER_CORNER;

        painted = clamp(0.5 - outside / max(border.x, border.y), 0.0, 1.0)
            * step(STICKER_DEPTH, depth);
        color = side_color(side);
    } else {
        painted = clamp((depth - COLOR_DEPTH) / pixel[first] + 0.5, 0.0, 1.0);
    }

    if (round_pieces) {
        painted = material_printed
            ? clamp((depth - BALL_STICKER) / pixel[first] + 0.5, 0.0, 1.0)
            : 1.0;
    }

    if (material_tinted > 0.0) {
        color = to_screen(
            mix(to_linear(color), material_tint, material_tinted)
        );
    }

    Surface made = Surface(
        color, painted, float(side), material_roughness,
        material_metalness, material_coat, vec3(0.0)
    );
    adorn(made, place, facing);

    // Whatever it is made of, the color stops where the plastic starts
    made.paint = mix(plastic_color, made.paint, painted);
    made.roughness = mix(PLASTIC_ROUGHNESS, made.roughness, painted);
    made.metalness *= painted;
    made.coat = mix(PLASTIC_COAT, made.coat, painted);
    made.glow *= painted;

    return made;
}
