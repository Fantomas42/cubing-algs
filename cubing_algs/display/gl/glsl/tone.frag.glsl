// The last pass: the light of the picture, brought to what a screen shows.
uniform sampler2D picture;
uniform bool straight;
uniform bool mapped;

out vec4 f_color;

void main()
{
    vec4 light = texelFetch(picture, ivec2(gl_FragCoord.xy), 0);

    // An outline holds the light of the part it covers alone: it is told
    // apart from what lies behind before being mapped, not after.
    vec3 color = light.rgb / max(light.a, 1e-4);

    // What was drawn to be seen on a screen has been mapped already
    color = to_screen(mapped ? neutral(color) : color);

    f_color = vec4(straight ? color : color * light.a, light.a);
}
