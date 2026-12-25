// A cube made of light, or what the ground reflects of it.
uniform vec3 camera_position;
uniform bool mirroring;

in vec3 v_world;

out vec4 f_color;

vec4 shining(vec3 color)
{
    return light_from(color, v_world, camera_position)
        * (mirroring ? mirrored(v_world) : 1.0);
}

float grazing(vec3 normal)
{
    return grazed(normalize(normal), normalize(camera_position - v_world));
}
