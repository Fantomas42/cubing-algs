uniform sampler2D picture;

out vec4 f_color;

void main()
{
    f_color = texelFetch(picture, ivec2(landed()), 0);
}
