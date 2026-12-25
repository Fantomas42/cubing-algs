// How much a value changes from a pixel to the next: what is told inside a
// triangle gets nothing from multisampling, and is blended over that.
float across(float value)
{
    return fwidth(value);
}

vec3 across(vec3 value)
{
    return fwidth(value);
}
