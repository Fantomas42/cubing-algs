/*
 * The form of the whole cube. Its pieces are laid out and turned as the
 * ones of a plain cube are, then two things happen to where they stand:
 * the corners of the cube are pressed into a ball, in the frame of each
 * piece at rest, and the cube is twisted around its vertical axis, once
 * its layers have turned.
 *
 * Pressing only depends on the distance to the center, so the side of a
 * layer stays a surface of revolution and the layer still turns.
 */
uniform mat4 world;
uniform bool shaped;
uniform float shape_twist;

// Where the pressing starts, and the radius nothing goes beyond.
uniform vec2 shape_pillow;

vec3 pressed(vec3 place)
{
    float away = length(place);

    if (shape_pillow.y <= 0.0 || away <= shape_pillow.x) {
        return place;
    }

    float room = shape_pillow.y - shape_pillow.x;

    return place / away * (
        shape_pillow.y - room * exp((shape_pillow.x - away) / room)
    );
}

// How pressing changes the directions around a place.
mat3 press_slope(vec3 place)
{
    float away = length(place);

    if (shape_pillow.y <= 0.0 || away <= shape_pillow.x) {
        return mat3(1.0);
    }

    float room = shape_pillow.y - shape_pillow.x;
    float left = exp((shape_pillow.x - away) / room);
    float share = (shape_pillow.y - room * left) / away;
    vec3 ray = place / away;

    return share * mat3(1.0) + (left - share) * outerProduct(ray, ray);
}

vec3 twisted(vec3 point)
{
    float c = cos(shape_twist * point.y);
    float s = sin(shape_twist * point.y);

    return vec3(c * point.x - s * point.z, point.y, s * point.x + c * point.z);
}

vec3 untwisted(vec3 point)
{
    float c = cos(shape_twist * point.y);
    float s = sin(shape_twist * point.y);

    return vec3(c * point.x + s * point.z, point.y, c * point.z - s * point.x);
}

// How twisting changes the directions around the place it led to.
mat3 twist_slope(vec3 point)
{
    float c = cos(shape_twist * point.y);
    float s = sin(shape_twist * point.y);

    return mat3(
        c, 0.0, s,
        -shape_twist * point.z, 1.0, shape_twist * point.x,
        -s, 0.0, c
    );
}
