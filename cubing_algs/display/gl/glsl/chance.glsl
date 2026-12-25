/*
 * What is drawn at random: always the same for a pixel and a sample of it,
 * so that a picture is the same every time, whatever the order it is
 * drawn in.
 *
 * The first draws of a sample are not left to chance alone. They follow a
 * sequence filling its space evenly from one sample to the next, moved by
 * another amount for every pixel: the noise goes away faster.
 */
uniform int sample_index;

// How many pairs are drawn from the sequence, and its steps: the powers
// of the root of x^11 = x + 1, as shares of 2^32.
const int EVEN_PAIRS = 5;
const uint STEPS[10] = uint[10](
    4020386219u, 3763359354u, 3522764445u, 3297550983u, 3086735617u,
    2889397865u, 2704676091u, 2531763745u, 2369905838u, 2218395651u
);

uint chance_pixel;
uint chance_state;
int chance_pair;
float chance_choice;

uint scrambled(uint value)
{
    uint state = value * 747796405u + 2891336453u;
    uint word = ((state >> ((state >> 28u) + 4u)) ^ state) * 277803737u;

    return (word >> 22u) ^ word;
}

// A value in [0, 1[.
float chance()
{
    chance_state = scrambled(chance_state);

    // Rounded down: a float may well make a one of the highest ones
    return float(chance_state >> 8u) / 16777216.0;
}

vec2 chances()
{
    if (chance_pair >= EVEN_PAIRS) {
        return vec2(chance(), chance());
    }

    int first = 2 * chance_pair;
    uint index = uint(sample_index);
    uvec2 from = uvec2(
        scrambled(chance_pixel + uint(first)),
        scrambled(chance_pixel + uint(first + 1))
    );

    chance_pair += 1;

    return vec2(
        (from + index * uvec2(STEPS[first], STEPS[first + 1])) >> 8u
    ) / 16777216.0;
}

void start_chance(ivec2 pixel)
{
    chance_pixel = scrambled(
        uint(pixel.x) + scrambled(uint(pixel.y) + scrambled(1u))
    );
    chance_state = scrambled(
        chance_pixel ^ (uint(sample_index) * 2654435769u)
    );
    chance_pair = 0;
    chance_choice = chances().x;
}

/*
 * Settle one of the choices of a path, taken as often as its share says.
 *
 * They are all settled by a single draw: what is left of it once a choice
 * is made settles the next one. Spread evenly, it goes evenly through all
 * the ways a path can take, where a draw for each would go through some of
 * them twice before others.
 */
bool chosen(float share)
{
    bool taken = chance_choice < share;

    chance_choice = taken ? chance_choice / share
        : (chance_choice - share) / (1.0 - share);

    // The digits it lost on the way
    chance_choice = min(
        chance_choice + chance() / 16777216.0 / max(share, 1e-3), 0.99999994
    );

    return taken;
}

// A direction leaving a surface, as often as it brings light to it.
vec3 scattered(vec3 normal, vec2 drawn)
{
    float high = 1.0 - 2.0 * drawn.x;
    float turn = 6.28318531 * drawn.y;
    float wide = sqrt(max(1.0 - high * high, 0.0));

    return normalize(
        normal + 0.999 * vec3(wide * cos(turn), wide * sin(turn), high)
    );
}
