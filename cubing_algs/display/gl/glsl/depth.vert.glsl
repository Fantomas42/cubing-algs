// Where a piece stands and nothing more, at the very depth the program
// painting it finds: the two are compared for equality.
uniform mat4 view_projection;
uniform mat4 world;

in vec3 in_position;

in mat4 in_model;

invariant gl_Position;

void main()
{
    mat4 model = world * in_model;
    vec4 position = model * vec4(in_position, 1.0);

    gl_Position = view_projection * position;
}
