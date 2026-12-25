/*
 * The ribbons over a finished picture: trails of light. They were added
 * up, in no order. Where many cross, the light grows but keeps the hue of
 * their average, only its heart whitening, and each thread is told from
 * what surrounds it, which the glow is the average of. Over a ground it is added to
 * what is behind, which it hides the more the brighter that is: light
 * alone would not show on a white sticker. Without one, what is behind is
 * not known, and how much light there is becomes how much it covers.
 */
uniform sampler2D picture;
uniform sampler2D ribbons;
uniform sampler2D glow;
uniform bool straight;
uniform bool opaque;

out vec4 f_color;

// How much light spills around a ribbon, and how fast it covers.
const float SPILT = 0.7;
const float GAIN = 3.4;

// How much of the gray in a color is taken out, how much brighter a dim one
// gets, and how white the heart of many ribbons, as fast as they add up.
const float VIVID = 1.2;
const float LIFT = 0.45;
const vec2 HEART = vec2(0.35, 0.05);

// Where the ribbons are dense, as fast as they get so: how far the color of
// a thread is driven from the ones around, and how much fuller than them a
// thread is to hide what is behind.
const float DENSE = 0.8;
const float APART = 2.4;
const float RELIEF = 1.8;

const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);

void main()
{
    vec4 behind = texelFetch(picture, ivec2(gl_FragCoord.xy), 0);
    vec2 place = gl_FragCoord.xy / vec2(textureSize(picture, 0));
    vec4 threads = texelFetch(ribbons, ivec2(gl_FragCoord.xy), 0);
    vec4 around = texture(glow, place);
    vec4 light = threads + SPILT * around;
    float dense = 1.0 - exp(-DENSE * around.a);
    float relief = threads.a / max(threads.a + around.a, 1e-5);
    float covers = (1.0 - exp(-GAIN * light.a))
        * mix(1.0, min(RELIEF * relief, 1.0), dense);
    vec3 mean = light.rgb / max(light.a, 1e-5);

    mean = max(
        mean + APART * dense * (mean - around.rgb / max(around.a, 1e-5)), 0.0
    );

    float top = max(max(mean.r, mean.g), max(mean.b, 1e-4));
    float bright = pow(top, LIFT);

    // The same taken from the three keeps the hue; a white has none to show
    float gray = min(mean.r, min(mean.g, mean.b)) / top;
    float taken = VIVID * gray * (1.0 - gray);
    vec3 shine = (mean / top - taken) / (1.0 - taken) * bright;

    shine = mix(
        shine, vec3(bright),
        HEART.x * (1.0 - exp(-HEART.y * light.a * light.a))
    );

    float hides = opaque ? covers * dot(behind.rgb, LUMA) : covers;
    vec4 seen = min(
        behind * (1.0 - hides) + vec4(shine, 1.0) * covers, vec4(1.0)
    );

    f_color = vec4(
        straight ? seen.rgb / max(seen.a, 1e-4) : seen.rgb, seen.a
    );
}
