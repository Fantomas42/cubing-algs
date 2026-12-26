// The last pass of a picture with something around the cube: its halo
// over it, and the ground and the backdrop under both.
uniform sampler2D picture;
uniform sampler2D near_halo;
uniform sampler2D far_halo;
uniform float halo;
uniform bool surrounded;
uniform bool straight;

out vec4 f_color;

// How strong the halo close to the cube is, then the wide one.
const vec2 HALO = vec2(0.40, 0.35);

void main()
{
    vec4 cube = texelFetch(picture, ivec2(landed()), 0);
    vec2 size = vec2(textureSize(picture, 0));
    vec2 place = landed() / size;

    if (halo > 0.0) {
        vec3 spilt = halo * (
            HALO.x * texture(near_halo, place).rgb
            + HALO.y * texture(far_halo, place).rgb
        );

        // It covers what it is over as little as it can while being there
        float covers = max(spilt.r, max(spilt.g, spilt.b));

        cube.a += (1.0 - cube.a) * min(covers, 1.0);
        cube.rgb = min(cube.rgb + spilt, cube.a);
    }

    // A tone is blended over how much it changes to the next pixel, which
    // has to be computed too, even under the cube
    if (surrounded && (flattened || cube.a < 1.0)) {
        cube += (1.0 - cube.a) * ground(place, size);
    }

    f_color = vec4(
        straight ? cube.rgb / max(cube.a, 1e-4) : cube.rgb, cube.a
    );
}
