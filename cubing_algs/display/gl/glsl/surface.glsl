/*
 * What a point of a piece is made of: the color of a side, or the
 * plastic. It is read off the place of the point in its piece, never off
 * the mesh, so any form of piece is painted the same way.
 */
uniform vec3 plastic_color;
uniform bool material_printed;
uniform float material_roughness;
uniform float material_metalness;
uniform float material_coat;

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
};

// Lower than any place on a piece.
const float NOWHERE = -1000.0;

// How far down the sides of a groove a color molded in the piece runs,
// as a share of its half extent: past it, the plastic shows.
const float COLOR_DEPTH = 0.25;

// A printed sticker: its half extent, and the radius of its corners.
const float STICKER_EXTENT = 0.86;
const float STICKER_CORNER = 0.20;
const float STICKER_DEPTH = 0.90;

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

Surface surface(vec3 local)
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
    int side = side_of(first, local[first]);

    vec3 others = reach;
    others[first] = 2.0 * NOWHERE;
    int second = widest(others);

    vec3 color = side_color(side);
    float share = clamp(
        (depth - reach[second]) / (pixel[first] + pixel[second]) + 0.5,
        0.0, 1.0
    );
    color = mix(side_color(side_of(second, local[second])), color, share);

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

    return Surface(
        mix(plastic_color, color, painted),
        painted,
        float(side),
        mix(PLASTIC_ROUGHNESS, material_roughness, painted),
        material_metalness * painted,
        mix(PLASTIC_COAT, material_coat, painted)
    );
}
