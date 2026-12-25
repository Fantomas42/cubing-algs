// A sprite: each of its pixels is the mean of the ones it stands for.
void main()
{
    // Whole pixels, laid from the middle of the picture
    int side = max(int(draw_pitch + 0.5), 1);
    ivec2 size = ivec2(draw_size);
    ivec2 origin = size / 2 - (size / (2 * side) + 1) * side;
    ivec2 corner = origin + (ivec2(gl_FragCoord.xy) - origin) / side * side;
    vec4 sum = vec4(0.0);
    float count = 0.0;

    for (int y = max(corner.y, 0); y < min(corner.y + side, size.y); y++) {
        for (int x = max(corner.x, 0); x < min(corner.x + side, size.x); x++) {
            sum += texelFetch(picture, ivec2(x, y), 0);
            count += 1.0;
        }
    }

    lay(plain_color(sum), sum.a / count);
}
