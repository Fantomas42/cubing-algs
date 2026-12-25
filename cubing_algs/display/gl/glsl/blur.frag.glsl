// One direction of a Gaussian blur, on a picture small enough for the
// width of the blur to be the same number of its pixels at any size.
uniform sampler2D picture;
uniform vec2 blur_size;
uniform vec2 blur_along;
uniform float blur_width;

out vec4 f_color;

void main()
{
    vec4 sum = vec4(0.0);
    float weights = 0.0;
    int reach = int(ceil(3.0 * blur_width));

    for (int i = -reach; i <= reach; i++) {
        float weight = exp(
            -0.5 * float(i * i) / (blur_width * blur_width)
        );
        sum += weight * texture(
            picture, (gl_FragCoord.xy + float(i) * blur_along) / blur_size
        );
        weights += weight;
    }

    f_color = sum / weights;
}
