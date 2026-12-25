// What was baked, run over the empty room around it: a texture is read a
// little past the border of a piece, the further it is seen from.
uniform sampler2D baked;
uniform int spread_reach;

out vec4 f_color;

void main()
{
    ivec2 place = ivec2(gl_FragCoord.xy);
    ivec2 last = textureSize(baked, 0) - 1;
    vec4 found = texelFetch(baked, place, 0);
    int closest = 2 * spread_reach * spread_reach + 1;

    if (found.a == 0.0) {
        for (int y = -spread_reach; y <= spread_reach; y++) {
            for (int x = -spread_reach; x <= spread_reach; x++) {
                ivec2 other = clamp(place + ivec2(x, y), ivec2(0), last);
                vec4 near = texelFetch(baked, other, 0);

                if (near.a > 0.0 && x * x + y * y < closest) {
                    closest = x * x + y * y;
                    found = near;
                }
            }
        }
    }

    f_color = vec4(found.rgb, 1.0);
}
