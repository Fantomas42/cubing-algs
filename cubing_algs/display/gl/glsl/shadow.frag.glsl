// The shadow a cube casts on the ground, drawn on the ground itself: how
// far along the light the lowest part of it hangs, and that there is one.
out vec4 f_color;

void main()
{
    f_color = vec4(gl_FragCoord.z, 0.0, 0.0, 1.0);
}
