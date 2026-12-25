// How close to an edge of its piece a point is: two of its coordinates
// are nearly as large as they can be there.
float wire(vec3 local)
{
    vec3 reach = abs(local);
    float middle = reach.x + reach.y + reach.z
        - max(reach.x, max(reach.y, reach.z))
        - min(reach.x, min(reach.y, reach.z));

    return smoothstep(0.80, 0.95, middle);
}
