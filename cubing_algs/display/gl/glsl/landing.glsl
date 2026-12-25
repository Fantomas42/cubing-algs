/*
 * Where a pixel is in the picture being finished, from its own corner: the
 * picture may only take a part of what it lands in, next to another one.
 */
uniform vec2 landing;

vec2 landed()
{
    return gl_FragCoord.xy - landing;
}
