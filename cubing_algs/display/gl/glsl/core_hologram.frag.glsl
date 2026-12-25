uniform vec3 core_color;

in vec3 v_normal;

// What the color of the core is multiplied by, to shine by itself.
const float CORE_SHINE = 1.8;

void main()
{
    f_color = shining(
        to_linear(core_color) * CORE_SHINE * (0.16 + 0.6 * grazing(v_normal))
    );
}
