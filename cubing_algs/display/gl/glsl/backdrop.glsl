/*
 * What is seen behind a cube and its ground: a plain color, the walls of a
 * room, or space. It is computed from the way it is looked at, in linear
 * light, and is no object of the scene: nothing of it is lit by the cube,
 * nor seen in its reflections.
 */
uniform float floor_height;
uniform vec3 ground_color;
uniform int backdrop;
uniform vec3 backdrop_ink;
uniform vec3 backdrop_mark;

// Where the ground starts melting into the background, and where nothing
// is left of it.
const vec2 GROUND_FADE = vec2(2.6, 7.5);

// The backdrops, in the order ``BACKDROPS`` names them.
const int ROOM = 1;
const int SPACE = 2;

// How far the walls of a room are from its middle, and how high it is.
const float ROOM_SIDE = 6.0;
const float ROOM_HEIGHT = 8.0;

// Further than anything there is.
const float BEYOND = 1e6;

// The ruling of a room: how far apart the lines are, half their width, and
// how much of the ink they are drawn with, from the thinnest to the
// thickest.
const vec3 RULED = vec3(0.25, 1.0, 3.0);
const vec3 RULED_WIDTH = vec3(0.006, 0.012, 0.03);
const vec3 RULED_INK = vec3(0.14, 0.42, 0.8);

// The circle around the cube: how far, half its width, how much of it.
const vec3 MARKED = vec3(2.4, 0.03, 0.85);

// How many stars there are in a direction, one cell in so many having one.
const float STAR_CELLS = 34.0;
const float STARRED = 0.16;

// How much of a pixel lines cover, a pixel being so wide on both axes. A
// ruling finer than the pixels becomes the tone it would print.
float ruled(vec2 place, vec2 wide, float pitch, float half_width)
{
    vec2 away = abs(fract(place / pitch + 0.5) - 0.5) * pitch;
    vec2 thin = min(2.0 * half_width / wide, 1.0);
    vec2 drawn = thin * clamp(
        (max(vec2(half_width), 0.5 * wide) + 0.5 * wide - away) / wide, 0.0, 1.0
    );

    drawn = mix(
        drawn, vec2(2.0 * half_width / pitch),
        smoothstep(0.3, 1.0, wide / pitch)
    );

    return max(drawn.x, drawn.y);
}

/*
 * A closed room, empty and ruled. Its walls are the ones a ray leaves it
 * by: from outside, the near ones are seen through.
 */
vec3 in_room(vec3 from, vec3 ray, float pixel)
{
    vec3 middle = vec3(0.0, floor_height + 0.5 * ROOM_HEIGHT, 0.0);
    vec3 extent = vec3(ROOM_SIDE, 0.5 * ROOM_HEIGHT, ROOM_SIDE);

    // A ray along a wall never meets it, and is not to divide by zero
    vec3 way = mix(ray, vec3(1e-6), lessThan(abs(ray), vec3(1e-6)));
    vec3 leaving = (middle - from) / way + extent / abs(way);

    // The ones behind the camera are no wall: from under the ground, the
    // others go on down
    leaving = mix(leaving, vec3(BEYOND), lessThanEqual(leaving, vec3(0.0)));

    float far = min(leaving.x, min(leaving.y, leaving.z));

    if (far >= BEYOND) {
        return ground_color;
    }

    vec3 point = from + far * way - middle;

    // How far the walls ahead are, the near ones being seen through
    vec3 corner = extent - point * sign(way);
    vec2 place;
    vec2 slant;
    float tone = 1.0;
    float nearest_edge;
    bool level = far == leaving.y;

    if (level) {
        place = point.xz;
        slant = way.xz / way.y;
        nearest_edge = min(corner.x, corner.z);
    } else if (far == leaving.x) {
        place = point.zy;
        slant = way.zy / way.x;
        tone = 0.86;
        nearest_edge = min(corner.y, corner.z);
    } else {
        place = point.xy;
        slant = way.xy / way.z;
        tone = 0.93;
        nearest_edge = min(corner.x, corner.y);
    }

    // The lines of a wall are counted from the ground
    if (!level) {
        place.y += extent.y;
        tone *= mix(0.86, 1.06, smoothstep(0.0, 0.6 * ROOM_HEIGHT, place.y));
    }

    vec2 wide = far * pixel * sqrt(1.0 + slant * slant);
    vec3 color = ground_color * tone;

    for (int i = 0; i < 3; i++) {
        color = mix(color, backdrop_ink, RULED_INK[i] * ruled(
            place, wide, RULED[i], RULED_WIDTH[i]
        ));
    }

    if (level && point.y < 0.0) {
        float soft = max(wide.x, wide.y);
        float away = abs(length(place) - MARKED.x) - MARKED.y;

        color = mix(
            color, backdrop_mark,
            MARKED.z * clamp(0.5 - away / soft, 0.0, 1.0)
        );
    }

    // Less light gets where two walls meet
    return color * mix(0.72, 1.0, smoothstep(0.0, 1.6, nearest_edge));
}

// The few stars there are, each on its own in a cell of the sky.
vec3 stars(vec3 ray, float pixel)
{
    vec3 size = abs(ray);
    vec3 sky;

    // The sky is the inside of a box: a side, and a place on it
    if (size.x > max(size.y, size.z)) {
        sky = vec3(ray.yz / size.x, ray.x > 0.0 ? 1.0 : 2.0);
    } else if (size.y > size.z) {
        sky = vec3(ray.xz / size.y, ray.y > 0.0 ? 3.0 : 4.0);
    } else {
        sky = vec3(ray.xy / size.z, ray.z > 0.0 ? 5.0 : 6.0);
    }

    vec2 place = sky.xy * STAR_CELLS;
    vec3 cell = vec3(floor(place) + 100.0, 17.0 * sky.z);

    if (scatter_of(cell) > STARRED) {
        return vec3(0.0);
    }

    // Most of them are faint, and very few are not
    float bright = pow(scatter_of(cell + 5.3), 5.0);
    vec2 center = 0.2 + 0.6 * vec2(
        scatter_of(cell + 3.1), scatter_of(cell + 9.7)
    );
    float radius = 0.014 + 0.016 * bright;

    // One smaller than a pixel would blink: it is spread over a whole one
    float shown = max(radius, 0.7 * pixel * STAR_CELLS);
    float away = length(fract(place) - center) / shown;

    return mix(
        vec3(0.70, 0.82, 1.0), vec3(1.0, 0.84, 0.66), scatter_of(cell + 1.9)
    ) * (0.10 + 1.9 * bright) * (radius / shown) * exp(-away * away);
}

// Space: next to nothing. A veil too faint to be called a color, and a few
// stars, far enough to only depend on where one looks.
vec3 in_space(vec3 ray, float pixel)
{
    float band = dot(ray, vec3(0.352, 0.755, -0.553)) + 0.1;

    return vec3(0.0010, 0.0013, 0.0026)
        + vec3(0.0035, 0.0045, 0.0100) * exp(-9.0 * band * band)
        * clouds(ray * 2.6 + 3.0)
        + stars(ray, pixel);
}

// What is seen from a place, looking along a ray of length one, through a
// pixel as wide as told at a distance of one.
vec3 behind_all(vec3 from, vec3 ray, float pixel)
{
    if (backdrop == ROOM) {
        return in_room(from, ray, pixel);
    }

    return backdrop == SPACE ? in_space(ray, pixel) : ground_color;
}

// The color of the ground where the same ray meets it.
vec3 ground_paint(vec3 from, vec3 ray, float pixel)
{
    return backdrop == ROOM ? in_room(from, ray, pixel) : ground_color;
}

// How much of the ground is gone at a place of it.
float ground_gone(vec2 place)
{
    if (backdrop == ROOM) {
        return step(ROOM_SIDE, max(abs(place.x), abs(place.y)));
    }

    return smoothstep(GROUND_FADE.x, GROUND_FADE.y, length(place));
}
