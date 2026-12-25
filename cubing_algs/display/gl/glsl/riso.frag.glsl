// A risograph: three inks on a cream paper, each through its own screen.
const vec3 PAPER = vec3(0.96, 0.94, 0.89);
const vec3 RED = vec3(1.0, 0.36, 0.42);
const vec3 BLUE = vec3(0.10, 0.40, 0.78);
const vec3 YELLOW = vec3(1.0, 0.86, 0.18);

// What a paper left bare lets through of the lightest tones.
const float BARE = 0.05;

void main()
{
    vec4 seen = texelFetch(picture, ivec2(gl_FragCoord.xy), 0);
    vec3 missing = 1.0 - plain_color(seen);

    lay(
        PAPER
            * mix(vec3(1.0), RED, dots(0.26, missing.g - BARE))
            * mix(vec3(1.0), BLUE, dots(1.31, missing.r - BARE))
            * mix(vec3(1.0), YELLOW, dots(0.0, missing.b * 0.8 - BARE)),
        seen.a
    );
}
