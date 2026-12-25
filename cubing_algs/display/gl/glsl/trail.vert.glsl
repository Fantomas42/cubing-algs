/*
 * A ribbon, one arc at a time: the way a sticker takes during a move. No
 * vertex is read but its number, which says the thread, how far along the
 * arc and which side of the thread, in a single strip.
 */
uniform mat4 view_projection;
uniform vec3 camera_position;
uniform vec2 draw_size;

// How far an open cube has thrown its pieces.
uniform float trail_apart;

// How far over the center of a piece the first thread is, then how much
// further each next one, in halves of a piece.
uniform vec2 trail_inset;

// How the ribbon swells along the algorithm.
uniform vec3 trail_swell;

// How wide a thread is in the middle of the picture, in pixels.
uniform float trail_width;

// How many times the ribbons light up along the algorithm, and which share
// of them is bright at once.
uniform vec2 trail_waves;

in vec3 in_center;
in vec3 in_facing;

// The axis, the angle, then the share of the algorithm the move starts at
// and lasts.
in vec4 in_turn;
in vec3 in_color;

flat out vec4 v_color;
flat out float v_half;
out float v_away;

const int STEPS = 18;
const int VERTICES = 2 * STEPS + 4;
const float TURN = 6.2831853;

// A step small enough to tell which way a thread goes.
const float ALONG = 0.01;

// How bright a thread is and how wide, far from the camera, then what is
// added on this side of the cube.
const vec2 BRIGHT = vec2(0.12, 0.38);
const vec2 WIDE = vec2(0.5, 0.7);

// What is left of a faded ribbon, times the share of the bright ones.
const float FADED = 0.1;

vec3 place(float share, float thread)
{
    vec3 point = in_center * (1.0 + trail_apart)
        + in_facing * (trail_inset.x + trail_inset.y * thread);
    int axis = int(in_turn.x + 0.5);
    int first = (axis + 1) % 3;
    int second = (axis + 2) % 3;
    float c = cos(in_turn.y * share);
    float s = sin(in_turn.y * share);
    vec3 turned = point;

    turned[first] = c * point[first] - s * point[second];
    turned[second] = s * point[first] + c * point[second];

    float gone = TURN * (in_turn.z + in_turn.w * share);

    turned *= trail_swell.x + trail_swell.y * sin(gone)
        + trail_swell.z * cos(gone);

    if (shaped) {
        turned = twisted(pressed(turned));
    }

    return (world * vec4(turned, 1.0)).xyz;
}

/*
 * How bright the ribbon is there: all of it unless there are too many,
 * then most of them fade for the others to be told apart. A whole number
 * of waves, a closed ribbon is as bright where it ends as where it starts.
 */
float lit(float share)
{
    float wave = fract((in_turn.z + in_turn.w * share) * trail_waves.x) - 0.5;
    float away = wave / (0.4 * trail_waves.y);

    return mix(
        max(exp(-away * away), FADED * trail_waves.y), 1.0,
        step(1.0, trail_waves.y)
    );
}

vec2 pixel(vec4 seen)
{
    return seen.xy / seen.w * 0.5 * draw_size;
}

void main()
{
    float thread = float(gl_VertexID / VERTICES);

    // The first and the last ones are doubled, to join the threads
    int corner = clamp(gl_VertexID % VERTICES - 1, 0, VERTICES - 3);
    float side = corner % 2 == 1 ? 1.0 : -1.0;
    float share = float(corner / 2) / float(STEPS);

    vec3 point = place(share, thread);
    vec4 seen = view_projection * vec4(point, 1.0);
    vec2 along = pixel(
        view_projection * vec4(place(share + ALONG, thread), 1.0)
    ) - pixel(
        view_projection * vec4(place(share - ALONG, thread), 1.0)
    );
    vec2 across = length(along) > 1e-6
        ? normalize(vec2(-along.y, along.x)) : vec2(0.0, 1.0);

    float near = clamp(
        dot(point, normalize(camera_position)) / 3.2 + 0.5, 0.0, 1.0
    );
    float width = trail_width * (WIDE.x + WIDE.y * near);

    // Thinner than a pixel, a thread is dimmer instead
    float drawn = max(width, 1.0);

    v_half = 0.5 * drawn;
    v_away = side * (v_half + 0.5);
    v_color = vec4(
        in_color, (BRIGHT.x + BRIGHT.y * near) * width / drawn * lit(share)
    );

    seen.xy += across * v_away / (0.5 * draw_size) * seen.w;
    gl_Position = seen;
}
