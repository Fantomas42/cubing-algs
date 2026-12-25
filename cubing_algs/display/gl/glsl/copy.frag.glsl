uniform sampler2D picture;

out vec4 f_color;

void main()
{
    f_color = texelFetch(picture, ivec2(gl_FragCoord.xy), 0);
}
