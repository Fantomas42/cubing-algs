/*
 * Plays what a Recording holds. Nothing here knows of a cube, of a move or
 * of a pass: the pieces, their turns, the shaders and the steps drawing a
 * picture all come from the recording.
 */
(() => {
'use strict';

// The most a side of a picture is drawn at, and the pixels of a screen
// drawn for each one of the page.
const LARGEST = 1600;
const DENSEST = 2;

// The samples of a pixel, and how long the shutter opens at the most.
const SAMPLES = 4;
const LONGEST = 1 / 25;

// A picture whose light is followed: how still it is before it starts, in
// milliseconds, how many samples it is given, how many it takes to be the
// only one shown, and its tiles: short, for the screen to stay alive.
const REST = 200;
const PATHS = 512;
const FADED = 32;
const TILE = 64;
const SMALLEST = 8;
const TILE_TIME = 12;
const GROWTH = 1.5;
const TABLE_ROWS = 8192;

const PITCH_LIMIT = 89.9 * Math.PI / 180;
const DEGREE = Math.PI / 180;
const GL_FAILED = 'This browser cannot draw the cube: it takes WebGL 2, '
    + 'with pictures made of floating point numbers.';

const clamp = (value, low, high) => Math.min(Math.max(value, low), high);
const still = matchMedia('(prefers-reduced-motion: reduce)');

/* Numbers. Matrices are written column after column. */

function multiply(a, b) {
    const product = new Float64Array(16);

    for (let column = 0; column < 4; column++) {
        for (let row = 0; row < 4; row++) {
            for (let i = 0; i < 4; i++) {
                product[column * 4 + row] += a[i * 4 + row] * b[column * 4 + i];
            }
        }
    }

    return product;
}

function rotation(axis, angle) {
    const matrix = new Float64Array(16);
    const next = (axis + 1) % 3;
    const last = (axis + 2) % 3;
    matrix[axis * 5] = matrix[15] = 1;
    matrix[next * 5] = matrix[last * 5] = Math.cos(angle);
    matrix[next * 4 + last] = Math.sin(angle);
    matrix[last * 4 + next] = -Math.sin(angle);
    return matrix;
}

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [
    a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
];

// The first three rows of the inverse of a matrix, none for a flat one.
function inverse(m) {
    const axes = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]];
    const place = [m[12], m[13], m[14]];
    const volume = dot(axes[0], cross(axes[1], axes[2]));

    return volume ? [0, 1, 2].flatMap(i => {
        const row = cross(axes[(i + 1) % 3], axes[(i + 2) % 3])
            .map(value => value / volume);
        return [...row, -dot(row, place)];
    }) : null;
}

/* What a camera gives the shaders. */
function look(camera, aspect) {
    const { yaw, pitch, roll, distance, fov } = camera;
    const [sy, cy] = [Math.sin(yaw), Math.cos(yaw)];
    const [sp, cp] = [Math.sin(pitch), Math.cos(pitch)];
    const [sr, cr] = [Math.sin(roll), Math.cos(roll)];
    const back = [cp * sy, sp, cp * cy];
    const level = [cy, 0, -sy];
    const over = [-sy * sp, cp, -cy * sp];
    const right = level.map((value, i) => cr * value + sr * over[i]);
    const up = over.map((value, i) => cr * value - sr * level[i]);
    const eye = back.map(value => value * distance);

    // The planes follow a camera going far away
    const [near, far] = distance + camera.reach <= camera.far
        ? [camera.near, camera.far]
        : [distance - camera.reach, distance + camera.reach];
    const high = Math.tan(fov / 2);
    const wide = high * aspect;
    const depth = near - far;
    const world = new Float64Array(16);

    [right, up, back].forEach((axis, row) => {
        axis.forEach((value, column) => { world[column * 4 + row] = value; });
        world[12 + row] = -dot(axis, eye);
    });
    world[15] = 1;

    return {
        eye,
        view: multiply([
            1 / wide, 0, 0, 0, 0, 1 / high, 0, 0,
            0, 0, (far + near) / depth, -1, 0, 0, 2 * far * near / depth, 0,
        ], world),
        rays: [
            ...right.map(value => value * wide),
            ...up.map(value => value * high), ...back.map(value => -value),
        ],
    };
}

const mirror = height => [
    1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1, 0, 0, 2 * height, 0, 1,
];

/* A recording, its buffers read as what they hold. */
class Recording {
    constructor(bytes) {
        const long = new DataView(bytes.buffer, bytes.byteOffset)
            .getUint32(0, true);
        const start = 4 + long;
        Object.assign(this, JSON.parse(
            new TextDecoder().decode(bytes.subarray(4, start)),
        ));
        this.buffers = this.buffers.map(
            ([place, size]) => bytes.slice(start + place, start + place + size),
        );
        this.views.forEach((view, i) => this.open(view, i));
    }

    open(view, number) {
        const floats = i => new Float32Array(this.buffers[i].buffer);
        const shorts = i => new Uint16Array(this.buffers[i].buffer);
        view.number = number;
        view.stands = floats(view.pieces);
        view.places = view.stands.length / 9;
        view.track = view.track === null ? null : floats(view.track);
        view.painted = view.states.map(state => ({
            colors: shorts(state.colors),
            reached: state.reached === null ? null : shorts(state.reached),
            anchors: new Int8Array(this.buffers[state.anchors].buffer),
            boxes: state.boxes,
        }));
    }

    // Where a view is at a time: what turns, how far, and from what.
    at(view, time) {
        let state = 0;

        for (const move of view.moves) {
            if (time < move.start) {
                break;
            }

            state = move.state;
            const share = clamp((time - move.start) / move.duration, 0, 1);

            if (move.turn && share < 1) {
                const place = share * (view.curve.length - 1);
                const point = Math.min(
                    Math.floor(place), view.curve.length - 2,
                );
                const [low, high] = view.curve.slice(point, point + 2);
                return {
                    state, turn: move.turn, live: time * view.speed,
                    progress: low + (high - low) * (place - point),
                };
            }

            state += move.turn ? 1 : 0;
        }

        return { state, turn: null, progress: 0, live: time * view.speed };
    }

    camera(view, time) {
        if (!view.track) {
            return view.camera;
        }

        const last = view.track.length / 2 - 1;
        const place = clamp(time * view.rate, 0, last);
        const low = Math.min(Math.floor(place), Math.max(last - 1, 0));
        const share = place - low;
        const [yaw, pitch] = [0, 1].map(i => {
            const from = view.track[low * 2 + i];
            const to = view.track[Math.min(low + 1, last) * 2 + i];
            return from + (to - from) * share;
        });
        return { ...view.camera, yaw, pitch };
    }

    // Calls back with the matrix, the colors and the rest of every piece.
    pieces(view, now, tell) {
        const { stands } = view;
        const { colors, reached, anchors } = view.painted[now.state];
        const share = clamp(now.progress, 0, 1);
        const spin = now.turn
            && rotation(now.turn.axis, now.turn.angle * now.progress);
        const painted = new Float32Array(18);

        for (let place = 0; place < view.places; place++) {
            const first = place * 6;

            if (colors[first] === 0xFFFF) {
                continue;
            }

            const at = place * 9;
            let model = [
                stands[at], 0, 0, 0, 0, stands[at + 1], 0, 0,
                0, 0, stands[at + 2], 0,
                stands[at + 3], stands[at + 4], stands[at + 5], 1,
            ];

            if (spin && now.turn.layers.includes(stands[at + 6 + now.turn.axis])) {
                model = multiply(spin, model);
            }

            for (let side = 0; side < 6; side++) {
                const color = view.colors[colors[first + side]];
                const goal = reached && now.turn
                    ? view.colors[reached[first + side]] : color;

                for (let i = 0; i < 3; i++) {
                    painted[side * 3 + i] = color[i]
                        + (goal[i] - color[i]) * share;
                }
            }

            tell(
                model, painted, stands.subarray(at + 6, at + 9),
                anchors.subarray(place * 3, place * 3 + 3),
            );
        }
    }
}

/* The one context of the page, and all it holds. */
class Painter {
    constructor(shaders) {
        this.shaders = shaders;
        this.canvas = document.createElement('canvas');
        this.samples = SAMPLES;
        this.lost = false;
        this.redraw = () => {};
        this.canvas.addEventListener('webglcontextlost', event => {
            event.preventDefault();
            this.lost = true;
        });
        this.canvas.addEventListener('webglcontextrestored', () => {
            this.start();
            this.lost = false;
            this.redraw();
        });
        this.gl = this.canvas.getContext('webgl2', {
            alpha: true, antialias: false, depth: false,
            powerPreference: 'high-performance',
        });

        if (!this.gl || !this.start()) {
            throw new Error(GL_FAILED);
        }
    }

    start() {
        const { gl } = this;
        const floats = gl.getExtension('EXT_color_buffer_float');
        this.traces = Boolean(floats && gl.getExtension('EXT_float_blend'));
        this.compiles = gl.getExtension('KHR_parallel_shader_compile');
        this.most = gl.getParameter(gl.MAX_SAMPLES);
        this.programs = new Map();
        this.held = new Map();
        this.buffers = new Map();
        this.arrays = new Map();
        this.read = gl.createFramebuffer();
        return Boolean(floats);
    }

    // Has a program compiled, away from this thread when it can be.
    program(name) {
        const { gl } = this;
        let program = this.programs.get(name);

        if (!program) {
            const id = gl.createProgram();
            const shaders = [gl.VERTEX_SHADER, gl.FRAGMENT_SHADER].map(
                (type, i) => {
                    const shader = gl.createShader(type);
                    const { header, chunks, programs } = this.shaders;
                    gl.shaderSource(shader, [
                        header, ...programs[name][i].map(c => chunks[c]),
                    ].join('\n'));
                    gl.compileShader(shader);
                    gl.attachShader(id, shader);
                    return shader;
                },
            );
            gl.linkProgram(id);
            program = { name, id, shaders, still: null, uniforms: null };
            this.programs.set(name, program);
        }

        return program;
    }

    ready(names) {
        const { gl, compiles } = this;
        const programs = names.map(name => this.program(name));

        return !compiles || programs.every(({ id, uniforms }) =>
            uniforms || gl.getProgramParameter(id, compiles.COMPLETION_STATUS_KHR));
    }

    link(name) {
        const { gl } = this;
        const program = this.program(name);

        if (program.uniforms) {
            return program;
        }

        if (!gl.getProgramParameter(program.id, gl.LINK_STATUS)) {
            const said = program.shaders.map(s => gl.getShaderInfoLog(s));
            throw new Error(`${name}: ${said.join(' ')}`);
        }

        const each = (count, read) => Array.from(
            { length: gl.getProgramParameter(program.id, count) },
            (_, i) => read.call(gl, program.id, i),
        );
        program.uniforms = each(gl.ACTIVE_UNIFORMS, gl.getActiveUniform).map(
            ({ name: uniform, type }) => ({
                name: uniform, type,
                place: gl.getUniformLocation(program.id, uniform),
            }),
        );
        program.attributes = new Map(
            each(gl.ACTIVE_ATTRIBUTES, gl.getActiveAttrib).map(
                ({ name: attribute, type }) => [
                    attribute,
                    [gl.getAttribLocation(program.id, attribute), type],
                ],
            ),
        );
        program.shaders.forEach(shader => gl.deleteShader(shader));
        return program;
    }

    // Nothing is the zero every uniform starts at.
    set({ type, place }, value) {
        const { gl } = this;
        const fill = count => value ?? new Array(count).fill(0);

        switch (type) {
        case gl.FLOAT: gl.uniform1f(place, value ?? 0); break;
        case gl.FLOAT_VEC2: gl.uniform2fv(place, fill(2)); break;
        case gl.FLOAT_VEC3: gl.uniform3fv(place, fill(3)); break;
        case gl.FLOAT_MAT3: gl.uniformMatrix3fv(place, false, fill(9)); break;
        case gl.FLOAT_MAT4: gl.uniformMatrix4fv(place, false, fill(16)); break;
        default: gl.uniform1i(place, value ?? 0);
        }
    }

    // A texture, or the samples of one, kept under a name.
    texture(key, shape, width, height) {
        const { gl } = this;
        const known = this.held.get(key);

        if (known) {
            return known;
        }

        const formats = {
            f1: gl.RGBA8, f2: gl.RGBA16F, f4: gl.RGBA32F, grid: gl.R8,
            depth: gl.DEPTH_COMPONENT24,
        };
        const format = formats[shape.kind];
        const held = { key, format, width, height, kind: shape.kind };

        if (shape.samples || shape.kind === 'depth') {
            held.buffer = gl.createRenderbuffer();
            gl.bindRenderbuffer(gl.RENDERBUFFER, held.buffer);
            gl.renderbufferStorageMultisample(
                gl.RENDERBUFFER,
                Math.min(shape.samples, this.samples, this.most),
                format, width, height,
            );
        } else {
            const target = shape.kind === 'grid' ? gl.TEXTURE_3D : gl.TEXTURE_2D;
            const levels = shape.filter === gl.LINEAR_MIPMAP_LINEAR
                ? 1 + Math.floor(Math.log2(Math.max(width, height))) : 1;
            const wrap = shape.repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE;
            held.target = target;
            held.id = gl.createTexture();
            gl.activeTexture(gl.TEXTURE0);
            gl.bindTexture(target, held.id);

            if (shape.kind === 'grid') {
                gl.texStorage3D(target, 1, format, width, width, width);
            } else {
                gl.texStorage2D(target, levels, format, width, height);
            }

            const near = shape.filter === gl.NEAREST || shape.kind === 'f4';
            gl.texParameteri(target, gl.TEXTURE_MIN_FILTER, near ? gl.NEAREST : shape.filter);
            gl.texParameteri(target, gl.TEXTURE_MAG_FILTER, near ? gl.NEAREST : gl.LINEAR);
            gl.texParameteri(target, gl.TEXTURE_WRAP_S, wrap);
            gl.texParameteri(target, gl.TEXTURE_WRAP_T, wrap);
        }

        this.held.set(key, held);
        return held;
    }

    // Gives back what is kept under the names a test picks.
    forget(picks) {
        for (const [key, held] of this.held) {
            if (picks(key)) {
                this.gl.deleteTexture(held.id ?? null);
                this.gl.deleteRenderbuffer(held.buffer ?? null);
                this.gl.deleteFramebuffer(held.frame ?? null);
                this.held.delete(key);
            }
        }
    }

    framebuffer(colors, depth) {
        const { gl } = this;
        const key = `frame ${colors.map(c => c.key)} ${depth?.key}`;
        let held = this.held.get(key);

        if (!held) {
            held = { frame: gl.createFramebuffer() };
            this.held.set(key, held);
            gl.bindFramebuffer(gl.FRAMEBUFFER, held.frame);
            const attach = (point, { id, buffer }) => (buffer
                ? gl.framebufferRenderbuffer(
                    gl.FRAMEBUFFER, point, gl.RENDERBUFFER, buffer,
                )
                : gl.framebufferTexture2D(
                    gl.FRAMEBUFFER, point, gl.TEXTURE_2D, id, 0,
                ));
            const points = colors.map((_, i) => gl.COLOR_ATTACHMENT0 + i);
            colors.forEach((color, i) => attach(points[i], color));

            if (depth) {
                attach(gl.DEPTH_ATTACHMENT, depth);
            }

            gl.drawBuffers(points);
        }

        return held.frame;
    }

    buffer(key, data, target) {
        const { gl } = this;
        let held = this.buffers.get(key);

        if (!held) {
            held = { id: gl.createBuffer(), bytes: data.byteLength };
            this.buffers.set(key, held);
            // The triangles belong to the array which is bound
            gl.bindVertexArray(null);
            gl.bindBuffer(target, held.id);
            gl.bufferData(target, data, gl.STATIC_DRAW);
        }

        return held;
    }
}

// The bytes of a layout, such as '3f 3f 4x', and what each part takes.
function layout(text) {
    const [parts, each] = text.split('/');
    let size = 0;
    const read = parts.split(' ').flatMap(part => {
        const [, count, kind] = /^(\d+)([fix])$/.exec(part);
        const start = size;
        size += count * (kind === 'x' ? 1 : 4);
        return kind === 'x' ? [] : [{ count: Number(count), kind, start }];
    });
    return { size, parts: read, each: each === 'i' ? 1 : 0 };
}

/* A picture being made: a tape, played for a view at a size. */
class Picture {
    constructor(painter, recording, name, width, height, owner) {
        Object.assign(this, { painter, recording, name, width, height, owner });
        this.tape = recording.tapes[name];
        this.key = `${recording.number} ${name}`;
        this.made();
    }

    extent([kind, ...size]) {
        if (kind === 'picture') {
            return [this.width * size[0], this.height * size[0]];
        }

        return kind === 'high'
            ? [Math.max(Math.round(size[0] * this.width / this.height), 1), size[0]]
            : size;
    }

    // Two pictures of a size share what they are made in, but for the sums.
    made() {
        const { painter, tape } = this;
        const counts = new Map();
        this.textures = tape.textures.map((shape, i) => {
            if (shape.table) {
                return shape.table;
            }

            const [width, height] = this.extent(shape.size);

            // Nothing is told of the ones no step names
            if (shape.kind === 'f4' && shape.size[0] !== 'picture') {
                return null;
            }

            if (shape.kind === 'f4') {
                return painter.texture(
                    `sum ${this.owner} ${i}`, shape, width, height,
                );
            }

            const spec = `${this.width}x${this.height} ${width}x${height} `
                + `${shape.kind} ${shape.samples} ${shape.filter} ${shape.repeat}`;
            const count = counts.get(spec) ?? 0;
            counts.set(spec, count + 1);
            return painter.texture(`${spec} ${count}`, shape, width, height);
        });
        this.frames = tape.framebuffers.map(({ colors, depth }) => {
            const held = colors.map(i => this.textures[i]);
            return held.every(Boolean) ? {
                id: painter.framebuffer(
                    held, depth === null ? null : this.textures[depth],
                ),
                width: held[0].width, height: held[0].height,
            } : null;
        });
    }

    value(tag, moments, extra) {
        const [kind, moment, height] = tag;
        const { now, seen } = moments[moment] ?? {};

        switch (kind) {
        case 'view': return seen.view;
        case 'mirrored-view': return multiply(seen.view, mirror(height));
        case 'eye': return seen.eye;
        case 'mirrored-eye':
            return [seen.eye[0], 2 * height - seen.eye[1], seen.eye[2]];
        case 'rays': return seen.rays;
        case 'time': return now.live;
        case 'axis': return this.partial(now) ? now.turn.axis : -1;
        case 'layers': return this.partial(now)
            ? [now.turn.layers[0], now.turn.layers.at(-1)] : [0, 0];
        case 'spin': {
            const angle = this.partial(now) ? now.turn.angle * now.progress : 0;
            return [Math.cos(angle), Math.sin(angle)];
        }
        case 'size': return this.extent(tag.slice(1));
        case 'length': return Math.max(
            tag[1] * Math.min(this.width, this.height), tag[2],
        );
        case 'sample': return extra.sample;
        default: throw new Error(`Unknown value: ${kind}`);
        }
    }

    partial(now) {
        return now.turn && !now.turn.whole;
    }

    // The pieces of a moment, and which places hold one.
    place(view, now, moment) {
        const { painter, recording } = this;
        const { gl } = painter;
        const key = `pieces ${recording.number} ${moment}`;
        const wanted = [
            view.number, now.state, now.turn ? now.turn.axis : '',
            now.turn ? now.turn.layers : '', now.turn ? now.turn.angle : '',
            now.progress,
        ].join(' ');
        const held = painter.buffers.get(key) ?? painter.buffer(
            key, new Float32Array(view.places * 40), gl.ARRAY_BUFFER,
        );

        if (held.shown !== wanted) {
            const data = new Float32Array(view.places * 40);
            const grid = new Uint8Array(view.grid ** 3);
            let count = 0;
            recording.pieces(view, now, (model, colors, cell, anchor) => {
                const start = 40 * count++;
                data.set(model, start);
                data.set(colors, start + 16);
                data.set(cell, start + 34);
                data.set(anchor, start + 37);
                grid[
                    cell[0] + view.grid * (cell[1] + view.grid * cell[2])
                ] = 255;
            });
            gl.bindBuffer(gl.ARRAY_BUFFER, held.id);
            gl.bufferSubData(gl.ARRAY_BUFFER, 0, data);
            Object.assign(held, { shown: wanted, count, grid });
        }

        this.placed = held;
        this.moment = moment;

        if (held.count < view.places) {
            this.fill(view, held.grid);
        }
    }

    fill(view, grid) {
        const { gl } = this.painter;
        this.grid = this.painter.texture(
            `grid ${view.grid}`, { kind: 'grid', filter: gl.NEAREST },
            view.grid, view.grid,
        );
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_3D, this.grid.id);
        gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
        gl.texSubImage3D(
            gl.TEXTURE_3D, 0, 0, 0, 0, view.grid, view.grid, view.grid,
            gl.RED, gl.UNSIGNED_BYTE, grid,
        );
    }

    array(step, number, program) {
        const { painter, recording } = this;
        const { gl } = painter;
        const key = `${this.key} ${number} ${this.moment}`;
        let held = painter.arrays.get(key);

        if (held) {
            return held;
        }

        const mesh = i => painter.buffer(
            `mesh ${recording.number} ${i}`, recording.buffers[i],
            i === step.index ? gl.ELEMENT_ARRAY_BUFFER : gl.ARRAY_BUFFER,
        );
        const index = step.index === null ? null : mesh(step.index);
        const sources = step.buffers.map(([i, ...rest]) => [
            i < 0 ? this.placed : mesh(i), ...rest,
        ]);
        held = { id: gl.createVertexArray(), count: step.vertices };
        painter.arrays.set(key, held);
        gl.bindVertexArray(held.id);

        for (const [buffer, text, ...names] of sources) {
            const { size, parts, each } = layout(text);
            gl.bindBuffer(gl.ARRAY_BUFFER, buffer.id);
            parts.forEach(({ count, kind, start }, i) => {
                const known = program.attributes.get(names[i]);

                if (!known) {
                    return;
                }

                // A matrix takes a place for each of its columns
                const [place, type] = known;
                const columns = { [gl.FLOAT_MAT4]: 4, [gl.FLOAT_MAT3]: 3 }[type] ?? 1;
                const rows = count / columns;

                for (let column = 0; column < columns; column++) {
                    const at = start + column * rows * 4;
                    gl.enableVertexAttribArray(place + column);
                    gl.vertexAttribDivisor(place + column, each);

                    if (kind === 'i') {
                        gl.vertexAttribIPointer(place + column, rows, gl.INT, size, at);
                    } else {
                        gl.vertexAttribPointer(place + column, rows, gl.FLOAT, false, size, at);
                    }
                }
            });

            if (!each && !held.count) {
                held.count = buffer.bytes / size;
            }

            if (each) {
                held.each = buffer.bytes / size;
            }
        }

        if (index) {
            gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, index.id);
            held.count = step.vertices || index.bytes / 4;
            held.index = true;
        }

        return held;
    }

    apply(step, moments, extra) {
        const { painter, recording } = this;
        const { gl } = painter;
        const program = painter.link(step.program);
        const values = recording.values[step.still];
        const applied = `${recording.number} ${step.still}`;
        let unit = 0;
        gl.useProgram(program.id);

        for (const uniform of program.uniforms) {
            const { name } = uniform;

            if (name in step.live) {
                painter.set(uniform, this.value(step.live[name], moments, extra));
            } else if (name in step.reads) {
                const read = this.textures[step.reads[name]];
                const held = { grid: this.grid, ...extra.tables }[read] ?? read;
                gl.activeTexture(gl.TEXTURE0 + unit);
                gl.bindTexture(
                    held?.target ?? gl.TEXTURE_2D, held?.id ?? null,
                );
                gl.uniform1i(uniform.place, unit++);
            } else if (uniform.type === gl.SAMPLER_3D || uniform.type === gl.SAMPLER_2D) {
                gl.uniform1i(uniform.place, unit++);
            } else if (program.still !== applied) {
                painter.set(uniform, values[name]);
            }
        }

        program.still = applied;
        return program;
    }

    masks({ mask, deep }) {
        const { gl } = this.painter;
        gl.colorMask(...mask.map(Boolean));
        gl.depthMask(Boolean(deep));
    }

    draw(step, number, moments, extra) {
        const { gl } = this.painter;
        const frame = this.frames[step.into];
        const program = this.apply(step, moments, extra);
        const array = this.array(step, number, program);
        const turned = (flag, name) => (step.flags & flag
            ? gl.enable(name) : gl.disable(name));
        gl.bindFramebuffer(gl.FRAMEBUFFER, frame.id);
        gl.viewport(...(extra.tile ?? [0, 0, frame.width, frame.height]));
        this.masks(step);
        turned(1, gl.BLEND);
        turned(2, gl.DEPTH_TEST);
        turned(4, gl.CULL_FACE);
        gl.blendFunc(...step.blend);
        gl.depthFunc({
            '<': gl.LESS, '<=': gl.LEQUAL, '==': gl.EQUAL, '>': gl.GREATER,
            '>=': gl.GEQUAL,
        }[step.depth]);
        gl.cullFace(step.cull === 'back' ? gl.BACK : gl.FRONT);
        gl.frontFace(step.front === 'ccw' ? gl.CCW : gl.CW);
        gl.bindVertexArray(array.id);
        const times = step.instances || this.placed.count;

        if (array.index) {
            gl.drawElementsInstanced(step.mode, array.count, gl.UNSIGNED_INT, 0, times);
        } else {
            gl.drawArraysInstanced(step.mode, 0, array.count, times);
        }
    }

    // Plays the tape, all of it but for the samples of its light.
    play(view, moments, extra = {}) {
        const { gl } = this.painter;
        this.tape.steps.forEach((step, number) => {
            const frame = this.frames[step.into];

            switch (step.do) {
            case 'place':
                this.place(view, moments[step.moment].now, step.moment);
                break;
            case 'clear':
                gl.bindFramebuffer(gl.FRAMEBUFFER, frame.id);
                this.masks(step);
                gl.clearColor(...step.color);
                gl.clearDepth(step.far);
                gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
                break;
            case 'resolve':
                gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.frames[step.from].id);
                gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, frame.id);
                gl.blitFramebuffer(
                    0, 0, frame.width, frame.height,
                    0, 0, frame.width, frame.height,
                    gl.COLOR_BUFFER_BIT, gl.NEAREST,
                );
                break;
            case 'mips':
                gl.activeTexture(gl.TEXTURE0);
                gl.bindTexture(gl.TEXTURE_2D, this.textures[step.texture].id);
                gl.generateMipmap(gl.TEXTURE_2D);
                break;
            case 'draw':
                this.draw(step, number, moments, extra);
                break;
            }
        });
    }

    // Copies the picture to a canvas of the page.
    show(context) {
        const { painter, width, height } = this;
        const { gl, canvas } = painter;

        if (canvas.width !== width || canvas.height !== height) {
            canvas.width = width;
            canvas.height = height;
        }

        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.frames[this.tape.landing].id);
        gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
        gl.colorMask(true, true, true, true);
        gl.blitFramebuffer(
            0, 0, width, height, 0, 0, width, height,
            gl.COLOR_BUFFER_BIT, gl.NEAREST,
        );
        context.drawImage(canvas, 0, 0);
    }

    pixels() {
        const { gl } = this.painter;
        const pixels = new Uint8Array(this.width * this.height * 4);
        gl.bindFramebuffer(gl.FRAMEBUFFER, this.frames[this.tape.landing].id);
        gl.readPixels(
            0, 0, this.width, this.height, gl.RGBA, gl.UNSIGNED_BYTE, pixels,
        );
        return pixels;
    }
}

/* The light of a picture followed, a short tile at a time. */
class Tracing {
    constructor(painter, recording, name, size, view, moment) {
        Object.assign(this, { painter, recording, view, moments: [moment] });
        const [width, height] = size;
        Object.assign(this, { width, height, side: TILE, sample: 0 });
        this.top = this.left = this.longest = 0;
        // There is a single light on the way: another one gave its place up
        painter.tracing = this;
        painter.forget(key => /^(frame )?(sum|table) /.test(key));
        this.picture = new Picture(painter, recording, name, width, height, 'poster');
        this.number = this.picture.tape.steps.findIndex(s => s.do === 'trace');
        this.step = this.picture.tape.steps[this.number];
        this.tables = this.fill(moment.now);
        const { gl } = painter;
        gl.bindFramebuffer(gl.FRAMEBUFFER, this.picture.frames[this.step.into].id);
        gl.colorMask(true, true, true, true);
        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
    }

    // The tables the shader reads: the pieces, then their boxes.
    fill(now) {
        const { recording, view } = this;
        const { world } = recording.values[this.step.still];
        const rows = [];
        recording.pieces(view, now, (model, colors, cell, anchor) => {
            const seen = inverse(view.bent ? model : multiply(world, model));

            if (seen) {
                rows.push(...seen, ...cell, 0, ...anchor, 0);

                for (let side = 0; side < 6; side++) {
                    rows.push(...colors.subarray(side * 3, side * 3 + 3), 0);
                }
            }
        });
        const boxes = recording.buffers[
            now.turn ? now.turn.boxes : view.painted[now.state].boxes
        ];
        return {
            pieces: this.table('pieces', new Float32Array(rows), 11),
            boxes: this.table('boxes', new Float32Array(boxes.buffer), 2),
        };
    }

    // A long table goes on beside its first rows.
    table(name, values, texels) {
        const { painter } = this;
        const { gl } = painter;
        const long = texels * 4;
        const rows = values.length / long;
        const columns = Math.ceil(rows / TABLE_ROWS);
        const high = Math.min(rows, TABLE_ROWS);
        const laid = new Float32Array(long * columns * high);

        for (let row = 0; row < rows; row++) {
            laid.set(
                values.subarray(row * long, (row + 1) * long),
                ((row % high) * columns + Math.floor(row / high)) * long,
            );
        }

        const held = painter.texture(
            `table ${name}`, { kind: 'f4', filter: gl.NEAREST },
            texels * columns, high,
        );
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, held.id);
        gl.texSubImage2D(
            gl.TEXTURE_2D, 0, 0, 0, texels * columns, high,
            gl.RGBA, gl.FLOAT, laid,
        );
        return held;
    }

    // Draws a tile, unless the last one is not over. True once a sample is.
    advance() {
        const { gl } = this.painter;

        if (this.fence) {
            const state = gl.clientWaitSync(this.fence, 0, 0);

            if (state === gl.TIMEOUT_EXPIRED) {
                return false;
            }

            gl.deleteSync(this.fence);
            this.fence = null;

            if (this.primed) {
                this.longest = Math.max(
                    this.longest, performance.now() - this.sent,
                );

                if (this.pass()) {
                    return true;
                }
            }

            this.primed = true;
        }

        const { left, top, side, width, height } = this;
        // The first one is where nobody sees it: what it takes to get the
        // shader ready is not the time of a tile
        const tile = this.primed ? [
            left, top, Math.min(side, width - left), Math.min(side, height - top),
        ] : [-2, -2, 1, 1];
        this.picture.draw(
            this.step, this.number, this.moments,
            { tables: this.tables, sample: this.sample, tile },
        );
        this.sent = performance.now();
        this.fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
        gl.flush();
        return false;
    }

    // Goes on to the next tile, the size following the time they take.
    pass() {
        this.left += this.side;

        if (this.left < this.width) {
            return false;
        }

        this.left = 0;
        this.top += this.side;
        const over = this.top >= this.height;

        if (over || this.longest > TILE_TIME) {
            const share = Math.sqrt(TILE_TIME / Math.max(this.longest, 1e-3));
            this.side = clamp(
                Math.floor(this.side * Math.min(share, GROWTH)),
                SMALLEST, Math.max(this.width, this.height),
            );
            this.longest = 0;
        }

        if (over) {
            this.top = 0;
            this.sample++;
        }

        return over;
    }

    finish() {
        this.picture.play(this.view, this.moments, { tables: this.tables });
    }

    stop() {
        if (this.fence) {
            this.painter.gl.deleteSync(this.fence);
            this.fence = null;
        }
    }
}

/* The notes of the moves, once somebody asked for them. */
class Voice {
    constructor({ notes, voice }) {
        Object.assign(this, { notes, voice, next: 0, on: false });
    }

    // Only from a gesture: a page is silent until then.
    async toggle() {
        this.on = !this.on;

        if (this.on) {
            this.context ??= new AudioContext();
            this.out ??= this.open();
            await this.context.resume();
        } else {
            this.hush();
        }

        return this.on;
    }

    open() {
        const out = this.context.createDynamicsCompressor();
        out.connect(this.context.destination);
        return out;
    }

    hush() {
        this.out?.disconnect();
        this.out = this.context ? this.open() : null;
    }

    seek(time) {
        this.next = this.notes.findIndex(([start]) => start >= time);
        this.next = this.next < 0 ? this.notes.length : this.next;
    }

    // Strikes what is due by a time.
    play(time) {
        while (this.next < this.notes.length && this.notes[this.next][0] <= time) {
            const [start, pitch, long] = this.notes[this.next++];

            if (this.on && time - start < 0.1) {
                this.strike(pitch, long);
            }
        }
    }

    strike(pitch, long) {
        const { context, voice } = this;
        const now = context.currentTime;
        const ring = voice.ring * (long ? 1.4 : 1);
        const wave = context.createOscillator();
        const dull = context.createBiquadFilter();
        const loud = context.createGain();
        wave.type = voice.wave;
        wave.frequency.value = pitch * voice.pitch;
        dull.type = 'lowpass';
        dull.frequency.setValueAtTime(voice.bright, now);
        dull.frequency.exponentialRampToValueAtTime(voice.dull, now + voice.ring);
        loud.gain.setValueAtTime(0.0001, now);
        loud.gain.exponentialRampToValueAtTime(0.3, now + 0.008);
        loud.gain.exponentialRampToValueAtTime(0.0001, now + ring);
        wave.connect(dull).connect(loud).connect(this.out);
        wave.start(now);
        wave.stop(now + ring);
    }
}

/* The page. */

function build(name, values = {}, ...children) {
    const element = document.createElement(name);

    for (const [key, value] of Object.entries(values)) {
        if (key.startsWith('on')) {
            element.addEventListener(key.slice(2), value);
        } else if (key === 'class' || key.includes('-') || key === 'role') {
            element.setAttribute(key, value);
        } else {
            element[key] = value;
        }
    }

    element.append(...children);
    return element;
}

const seconds = value => `${value.toFixed(1)} s`;

class Player {
    constructor(painter, recording, told, room) {
        Object.assign(this, { painter, recording, told });
        const { views } = recording;
        this.moves = views.some(view => view.moves.length);
        this.end = Math.max(...views.map(view => view.end));
        this.time = this.end ? -told.hold_start : 0;
        this.living = Boolean(recording.living);
        this.playing = false;
        this.played = 0;
        this.orbit = null;
        this.visible = false;
        this.dirty = true;
        this.voice = recording.voice && this.end ? new Voice(recording) : null;
        this.build(room);
    }

    build(room) {
        const { recording, told } = this;
        const several = recording.views.length > 1;
        this.element = build('section', {
            class: 'player', 'aria-label': told.title,
        });

        if (told.heading) {
            this.element.append(build('h2', { textContent: told.title }));
        }

        this.stages = recording.views.map((view, i) => {
            const side = told.sides[i];
            const canvas = build('canvas', {
                tabIndex: 0, role: 'img', 'aria-label': side.label,
                'aria-description': 'Drag or press the arrow keys to turn it '
                    + 'around, plus and minus to come closer, 0 to go back.',
                onkeydown: event => this.press(event),
                onpointerdown: event => this.grab(event),
                ondblclick: () => this.frame(),
            });
            canvas.style.aspectRatio = `${told.width} / ${told.height}`;
            const stage = build('div', { class: 'stage' }, canvas);
            stage.style.maxWidth = `${told.width}px`;
            const list = this.list(view);
            let clock = null;

            if (several) {
                clock = build('p', { class: 'clock' });
                stage.append(build('p', { textContent: side.label }), clock, list);
            }

            return {
                view, side, canvas, clock, list, stage,
                context: canvas.getContext('2d'),
            };
        });
        this.element.append(build(
            'div', { class: 'stages' }, ...this.stages.map(s => s.stage),
        ));
        this.controls();

        if (!several && this.moves) {
            this.element.append(this.stages[0].list);
        }

        if (told.legend) {
            const { title, low, high, ramp } = told.legend;
            const scale = build('i', { 'aria-hidden': 'true' });
            scale.style.background = `linear-gradient(to right, ${ramp})`;
            this.element.append(build(
                'p', { class: 'legend' }, build('b', { textContent: title }),
                build('span', { textContent: low }), scale,
                build('span', { textContent: high }),
            ));
        }

        room.append(this.element);
        new ResizeObserver(() => { this.dirty = true; wake(); })
            .observe(this.element);
        new IntersectionObserver(([entry]) => {
            this.visible = entry.isIntersecting;

            if (this.visible && !this.started) {
                this.started = true;

                // Nobody asked for it to move yet
                if (told.autoplay && !still.matches
                    && (this.end || this.living)) {
                    this.play();
                }
            }

            wake();
        }).observe(this.element);
    }

    list(view) {
        const list = build('ol', { class: 'moves', 'aria-label': 'Moves' });
        view.buttons = view.moves.map(move => build('button', {
            type: 'button', textContent: move.name,
            onclick: () => {
                this.seek(move.start);
                this.stopAt = move.start + move.duration;
                this.play();
            },
        }));
        list.append(...view.buttons.map(button => build('li', {}, button)));
        return list;
    }

    controls() {
        if (!this.end && !this.living) {
            return;
        }

        const button = (label, act, name = '') => build('button', {
            type: 'button', class: name, textContent: label,
            onclick: act, 'aria-label': label,
        });
        this.toggle = button('Play', () => this.switch(), 'play');
        const bar = build('div', {
            class: 'bar', role: 'group', 'aria-label': 'Playback',
        }, this.toggle);

        if (this.end) {
            const back = button('Previous move', () => this.hop(-1));
            const on = button('Next move', () => this.hop(1));
            back.textContent = '\u2039';
            on.textContent = '\u203a';
            this.slider = build('input', {
                type: 'range', min: 0, max: this.end, step: 0.01, value: 0,
                'aria-label': 'Time',
                oninput: () => {
                    this.pause();
                    this.seek(Number(this.slider.value));
                },
            });
            bar.append(back, this.slider, on);
        }

        if (this.voice) {
            this.sound = build('button', {
                type: 'button', textContent: 'Sound', 'aria-pressed': 'false',
                onclick: async () => {
                    const on = await this.voice.toggle();
                    this.voice.seek(this.time);
                    this.sound.setAttribute('aria-pressed', String(on));
                    this.sound.textContent = on ? 'Mute' : 'Sound';
                    this.sound.setAttribute('aria-label', 'Sound');
                },
            });
            bar.append(this.sound);
        }

        this.element.append(bar);
    }

    switch() {
        if (this.playing) {
            this.pause();
        } else {
            this.play();
        }
    }

    play() {
        if (this.end && this.time >= this.end) {
            this.played = 0;
            this.seek(0);
        }

        this.playing = true;
        this.say();
        wake();
    }

    pause() {
        this.playing = false;
        this.stopAt = undefined;
        this.say();
        wake();
    }

    say() {
        if (this.toggle) {
            const label = this.playing ? 'Pause' : 'Play';
            this.toggle.textContent = label;
            this.toggle.setAttribute('aria-label', label);
        }
    }

    seek(time) {
        this.time = clamp(time, 0, this.end);
        this.stopAt = undefined;
        this.voice?.seek(this.time);
        this.dirty = true;
        wake();
    }

    // Goes to where the move before, or after, starts.
    hop(way) {
        const dates = [...new Set([
            0, this.end,
            ...this.recording.views.flatMap(
                view => view.moves.flatMap(m => [m.start, m.start + m.duration]),
            ),
        ])].sort((a, b) => a - b);
        const time = Math.max(this.time, 0);
        this.pause();
        this.seek(way > 0
            ? dates.find(date => date > time + 0.001) ?? this.end
            : dates.findLast(date => date < time - 0.001) ?? 0);
    }

    camera(view, time) {
        const { orbit } = this;

        return orbit
            ? { ...view.camera, ...orbit }
            : this.recording.camera(view, time);
    }

    turn(yaw, pitch, factor = 1) {
        const from = this.camera(this.recording.views[0], this.time);
        this.orbit = {
            yaw: from.yaw + yaw,
            pitch: clamp(from.pitch + pitch, -PITCH_LIMIT, PITCH_LIMIT),
            distance: clamp(from.distance * factor, this.told.nearest, this.told.furthest),
        };
        this.dirty = true;
        wake();
    }

    frame() {
        this.orbit = null;
        this.dirty = true;
        wake();
    }

    grab(event) {
        if (event.button) {
            return;
        }

        const canvas = event.currentTarget;
        let { clientX, clientY } = event;
        canvas.setPointerCapture(event.pointerId);
        const move = to => {
            this.turn(
                (clientX - to.clientX) * DEGREE / 2,
                (to.clientY - clientY) * DEGREE / 2,
            );
            ({ clientX, clientY } = to);
        };
        const leave = () => {
            canvas.removeEventListener('pointermove', move);
            canvas.removeEventListener('pointerup', leave);
            canvas.removeEventListener('pointercancel', leave);
        };
        canvas.addEventListener('pointermove', move);
        canvas.addEventListener('pointerup', leave);
        canvas.addEventListener('pointercancel', leave);
    }

    press(event) {
        const step = 5 * DEGREE;
        const keys = {
            ArrowLeft: () => this.turn(-step, 0),
            ArrowRight: () => this.turn(step, 0),
            ArrowUp: () => this.turn(0, step),
            ArrowDown: () => this.turn(0, -step),
            '+': () => this.turn(0, 0, 1 / 1.1),
            '=': () => this.turn(0, 0, 1 / 1.1),
            '-': () => this.turn(0, 0, 1.1),
            0: () => this.frame(),
            ...this.toggle && { ' ': () => this.switch() },
            ...this.slider && {
                ',': () => this.hop(-1), '.': () => this.hop(1),
                Home: () => { this.pause(); this.seek(0); },
                End: () => { this.pause(); this.seek(this.end); },
            },
            ...this.sound && { m: () => this.sound.click() },
        };

        if (keys[event.key] && !event.ctrlKey && !event.metaKey && !event.altKey) {
            event.preventDefault();
            keys[event.key]();
        }
    }

    // Lets some time pass, in seconds.
    pass(delta) {
        if (!this.playing) {
            return;
        }

        this.time += delta;
        this.dirty = true;

        if (!this.end) {
            return;
        }

        this.voice?.play(this.time);

        if (this.stopAt !== undefined && this.time >= this.stopAt) {
            this.time = this.stopAt;
            this.pause();
        } else if (this.time >= this.end + this.told.hold_end) {
            this.played++;

            if (this.told.loop && this.played >= this.told.loop) {
                this.time = this.end;
                this.pause();
            } else {
                this.time = -this.told.hold_start;
                this.voice?.seek(this.time);
            }
        }
    }

    size(canvas) {
        const width = canvas.clientWidth;
        const dense = Math.min(devicePixelRatio || 1, DENSEST);
        const { told } = this;
        const scale = Math.min(
            width * dense / told.width, LARGEST / Math.max(told.width, told.height),
        );
        return [
            Math.max(Math.round(told.width * scale), 1),
            Math.max(Math.round(told.height * scale), 1),
        ];
    }

    moment(view, time, aspect) {
        const at = Math.max(time, 0);
        const { aspect: framed, ...camera } = this.camera(view, at);
        return {
            now: this.recording.at(view, at), camera,
            seen: look(camera, aspect ?? framed),
        };
    }

    // Tells which tape a camera asks for: nothing is reflected from below.
    kind(name, view, { seen }) {
        const { tapes } = this.recording;
        const below = view.ground !== null && seen.eye[1] <= view.ground;
        return below && tapes[`${name}-below`] ? `${name}-below` : name;
    }

    // Plays the tape of a moment, or of the ones the shutter saw.
    picture(view, time, [width, height], delta) {
        const { recording, painter } = this;
        const aspect = width / height;
        let moments = [this.moment(view, time, aspect)];
        let name = 'still';

        if (recording.tapes.blurred && delta) {
            const count = recording.tapes.blurred.steps.reduce(
                (most, step) => Math.max(most, (step.moment ?? 0) + 1), 1,
            );
            const open = recording.shutter * Math.min(delta, LONGEST);
            const taken = Array.from({ length: count }, (_, i) => this.moment(
                view, time - open * (count - 1 - i) / count, aspect,
            ));
            const told = ({ now, camera }) => JSON.stringify(
                [now.state, now.progress, camera],
            );

            if (told(taken[0]) !== told(taken.at(-1))) {
                [moments, name] = [taken, 'blurred'];
            }
        }

        const picture = new Picture(
            painter, recording, this.kind(name, view, moments.at(-1)),
            width, height, 'live',
        );
        picture.play(view, moments);
        return picture;
    }

    // Draws what changed. False while the shaders are being compiled.
    draw(delta) {
        const { painter, recording } = this;

        if (!painter.ready(recording.live)) {
            return false;
        }

        this.dirty = false;
        this.stopTracing();
        this.rested = performance.now();

        for (const stage of this.stages) {
            const { canvas, context, view } = stage;
            const [width, height] = this.size(canvas);

            if (canvas.width !== width || canvas.height !== height) {
                canvas.width = width;
                canvas.height = height;
                stage.live = null;
            }

            const picture = this.picture(
                view, this.time, [width, height], this.playing ? delta : 0,
            );
            context.globalCompositeOperation = 'copy';
            context.globalAlpha = 1;
            picture.show(context);
            stage.traced = false;
        }

        this.tell();
        return true;
    }

    tell() {
        const time = clamp(this.time, 0, this.end);

        if (this.slider) {
            this.slider.value = time;
            this.slider.setAttribute(
                'aria-valuetext', `${seconds(time)} of ${seconds(this.end)}`,
            );
        }

        for (const { view, side, clock } of this.stages) {
            const current = view.moves.findIndex(
                move => this.time >= move.start
                    && this.time < move.start + move.duration,
            );

            if (current !== view.current) {
                view.buttons[view.current]?.removeAttribute('aria-current');
                view.buttons[current]?.setAttribute('aria-current', 'step');
                view.current = current;
            }

            if (clock) {
                const gone = clamp(time * view.speed - side.late, 0, side.time);
                clock.textContent = `${side.count} \u00b7 ${gone.toFixed(2)} / `
                    + `${side.time.toFixed(2)}\u00a0s${side.kind}`;
            }
        }
    }

    stopTracing() {
        this.tracing?.stop();
        this.tracing = null;
    }

    /*
     * Follows the light of what has come to rest, a tile at a time. False
     * when there is nothing left to do.
     */
    refine() {
        const { painter, recording } = this;

        if (!recording.tapes.poster || !painter.traces || this.playing) {
            return false;
        }

        const stage = this.stages.find(s => !s.traced);

        if (!stage) {
            return false;
        }

        if (
            performance.now() - this.rested < REST
            || !painter.ready(recording.programs)
        ) {
            return true;
        }

        if (!this.tracing || painter.tracing !== this.tracing) {
            const { canvas, view } = stage;
            const size = [canvas.width, canvas.height];
            const moment = this.moment(view, this.time, size[0] / size[1]);
            this.stopTracing();
            // What it takes the place of
            stage.before ??= document.createElement('canvas');
            stage.before.width = canvas.width;
            stage.before.height = canvas.height;
            stage.before.getContext('2d').drawImage(canvas, 0, 0);
            this.tracing = new Tracing(
                painter, recording, this.kind('poster', view, moment),
                size, view, moment,
            );
        }

        const { tracing } = this;

        if (tracing.advance()) {
            const { sample } = tracing;
            const over = sample >= PATHS;

            // Finishing costs more than a sample of a small picture
            if (over || performance.now() - (this.shown ?? 0) > 250) {
                this.shown = performance.now();
                tracing.finish();
                this.blend(stage, tracing.picture, sample / FADED);
            }

            if (over) {
                stage.traced = true;
                this.stopTracing();
            }
        }

        return true;
    }

    blend({ context, before }, picture, share) {
        const faded = clamp(share, 0, 1) ** 2 * (3 - 2 * clamp(share, 0, 1));
        context.globalCompositeOperation = 'copy';
        context.globalAlpha = 1 - faded;
        context.drawImage(before, 0, 0);
        context.globalCompositeOperation = 'lighter';
        context.globalAlpha = faded;
        picture.show(context);
    }
}

// For whoever drives a page from outside
Player.Tracing = Tracing;

const players = [];
let painter = null;
let waiting = 0;
let following = 0;
let last = 0;

// Asks for an image, unless one is on its way.
function wake() {
    waiting ||= requestAnimationFrame(tick);
}

function tick(now) {
    waiting = 0;

    if (painter.lost) {
        return;
    }

    const delta = last ? Math.min((now - last) / 1000, 0.1) : 0;
    const shown = players.filter(player => player.visible);
    let busy = false;

    // Slower than the screen when an image rate is asked for
    const due = shown.filter(({ told }) =>
        !told.frame_rate || now - (told.last ?? 0) >= 990 / told.frame_rate);

    for (const player of due) {
        player.pass(player.told.frame_rate && player.told.last
            ? Math.min((now - player.told.last) / 1000, 0.1) : delta);
        player.told.last = now;

        if (player.dirty) {
            busy = !player.draw(player.told.frame_rate
                ? 1 / player.told.frame_rate : delta) || busy;
        }
    }

    const moving = shown.some(player => player.playing);
    last = moving ? now : 0;

    if (moving || busy || shown.some(player => player.dirty)) {
        wake();
    } else {
        follow();
    }
}

// Follows one light at a time, until something is to be drawn. Tiles are
// asked for between the images, whose pace would be taken for their time.
function follow() {
    if (
        waiting || following || document.hidden || painter.lost
        || !players.some(player => player.visible && player.refine())
    ) {
        return;
    }

    following = setTimeout(() => {
        following = 0;
        follow();
    });
}

async function read() {
    const packed = document.getElementById('cubing-data').textContent;
    const bytes = Uint8Array.from(atob(packed), c => c.charCodeAt(0));
    const stream = new Blob([bytes]).stream()
        .pipeThrough(new DecompressionStream('deflate-raw'));
    const data = new Uint8Array(await new Response(stream).arrayBuffer());
    const long = new DataView(data.buffer).getUint32(0, true);
    const told = JSON.parse(new TextDecoder().decode(data.subarray(4, 4 + long)));
    let start = 4 + long;
    told.recordings = told.lengths.map(length => {
        start += length;
        return data.slice(start - length, start);
    });
    return told;
}

/* The plan of a wall: which cube goes where, how to make it, what is done. */
function plan(told, room) {
    const { columns, rows, steps, colors, key } = told;
    const total = columns * rows;
    let done = new Set();

    try {
        done = new Set(JSON.parse(localStorage.getItem(key) ?? '[]'));
    } catch { /* A page opened from a file may be refused to keep anything */ }

    const count = build('p', { role: 'status' });
    const bar = build('progress', { max: total, 'aria-label': 'Cubes made' });
    const map = build('canvas', {
        class: 'map', width: columns * 3, height: rows * 3, role: 'img',
        'aria-label': 'The wall, the cubes made in full color',
    });
    const context = map.getContext('2d');
    const draw = (face, row, column) => {
        [...face].forEach((letter, i) => {
            context.globalAlpha = 1;
            context.fillStyle = '#808080';
            context.fillRect(column * 3 + i % 3, row * 3 + Math.floor(i / 3), 1, 1);
            context.globalAlpha = done.has(row * columns + column) ? 1 : 0.3;
            context.fillStyle = colors[letter][0];
            context.fillRect(column * 3 + i % 3, row * 3 + Math.floor(i / 3), 1, 1);
        });
    };
    const say = () => {
        count.textContent = `${done.size} of ${total} cubes made`;
        bar.value = done.size;
    };
    const boxes = [];
    const cards = steps.map(([face, moves, longer, places]) => {
        const shown = build('div', {
            class: 'face', role: 'img',
            'aria-label': `Face ${face.match(/.../g).join(' ')}`,
        });
        shown.append(...[...face].map(letter => {
            const sticker = build('span', { textContent: letter });
            [sticker.style.background, sticker.style.color] = colors[letter];
            return sticker;
        }));
        const chips = places.map(([row, column]) => {
            const place = row * columns + column;
            const box = build('input', {
                type: 'checkbox', checked: done.has(place),
                onchange: () => {
                    done[box.checked ? 'add' : 'delete'](place);
                    draw(face, row, column);
                    say();

                    try {
                        localStorage.setItem(key, JSON.stringify([...done]));
                    } catch { /* Nothing is kept then */ }
                },
            });
            boxes.push(box);
            draw(face, row, column);
            return build('label', {}, box, `row ${row + 1}, column ${column + 1}`);
        });
        return build('li', { class: 'card' }, shown, build(
            'div', {},
            build('p', {}, build('code', { textContent: moves || 'Nothing to turn' })),
            ...longer ? [build('p', { class: 'clock', textContent: 'Not known to be the shortest' })] : [],
            build('div', { class: 'places' }, ...chips),
        ));
    });
    say();

    // Asked in the page: the dialogs of the browser are ignored in a notebook
    const ask = asking => {
        asked.hidden = !asking;
        restart.hidden = asking;
        (asking ? keep : restart).focus();
    };
    const restart = build('button', {
        type: 'button', textContent: 'Start over', onclick: () => ask(true),
    });
    const keep = build('button', {
        type: 'button', textContent: 'Keep them', onclick: () => ask(false),
    });
    const asked = build(
        'span', { role: 'group', 'aria-label': 'Start over', class: 'ask', hidden: true },
        'Forget which cubes are made? ', keep, ' ',
        build('button', {
            type: 'button', textContent: 'Forget them',
            onclick: () => {
                boxes.filter(box => box.checked).forEach(box => box.click());
                ask(false);
            },
        }),
    );
    room.append(build(
        'section', { 'aria-label': 'Assembly plan' },
        build('h2', { textContent: 'Assembly plan' }),
        build('p', { textContent: told.intro }), map,
        build(
            'div', { class: 'plan-head' }, count, bar,
            build('button', {
                type: 'button', textContent: 'Print the plan',
                // The frame of a notebook ignores it without a word
                hidden: self !== top && self.origin === 'null',
                onclick: () => print(),
            }),
            ' ', restart, asked,
        ),
        build('ul', { class: 'cards' }, ...cards),
    ));
}

async function start() {
    const room = document.querySelector('main');

    try {
        if (!globalThis.DecompressionStream) {
            throw new Error('This browser is too old to open this page.');
        }

        const told = await read();

        if (told.plan) {
            // It is of use where nothing can be drawn
            queueMicrotask(() => plan(told.plan, room));
        }

        painter = new Painter(told.shaders);
        painter.redraw = () => {
            players.forEach(player => { player.stopTracing(); player.dirty = true; });
            wake();
        };
        told.recordings.forEach((bytes, i) => {
            const recording = new Recording(bytes);
            recording.number = i;
            recording.live = recording.programs.filter(
                name => !name.startsWith('poster-'),
            );
            players.push(new Player(painter, recording, told.players[i], room));
        });
    } catch (error) {
        room.append(build('p', {
            class: 'note message', role: 'alert', textContent: error.message,
        }));

        if (error.message !== GL_FAILED) {
            console.error(error);
        }
    }
}

document.addEventListener('visibilitychange', () => painter && wake());
globalThis.cubingPlayers = players;
start();
})();
