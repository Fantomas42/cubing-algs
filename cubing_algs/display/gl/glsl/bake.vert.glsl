// A piece laid flat on the texture its pattern is baked in.
in vec2 in_flat;
in vec3 in_place;
in vec3 in_paint;

out vec3 v_place;
out vec3 v_paint;

void main()
{
    v_place = in_place;
    v_paint = in_paint;
    gl_Position = vec4(in_flat.x * 2.0 - 1.0, 1.0 - in_flat.y * 2.0, 0.0, 1.0);
}
