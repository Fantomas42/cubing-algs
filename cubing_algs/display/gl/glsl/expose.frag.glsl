// One of the moments an image is made of, added to the others: as light,
// which is what a film adds up, and no brighter than the part of the time
// it lasts.
uniform sampler2D picture;
uniform float share;

out vec4 f_color;

void main()
{
    vec4 seen = texelFetch(picture, ivec2(gl_FragCoord.xy), 0);

    f_color = share * vec4(
        to_linear(seen.rgb / max(seen.a, 1e-4)) * seen.a, seen.a
    );
}
