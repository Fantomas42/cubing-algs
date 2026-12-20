/**
 * Solver for a 3x3x3 cube some facelets of which are unknown.
 *
 * Only the pieces showing a known facelet are tracked, each by the
 * position of one of its stickers, 0 to 23, among the stickers of the
 * edges or of the corners. A piece may end on any position of a set: the
 * four white stickers of a cross can take the places of one another.
 *
 * The search is an IDA*: every sequence of face turns of 0, 1, 2... moves,
 * so that the first solution is a shortest one. It is pruned by tables
 * giving the exact distance of four pieces at most to their goals. These
 * goals change with every call, and so do the tables: they are computed
 * at each one, breadth first from all the goals at once, and freed after.
 *
 * The geometry of the cube is not known here: the caller gives where each
 * of the 18 moves brings each position. The moves are expected three by
 * face, opposite faces being three faces apart (U R F D L B).
 *
 * The search runs with the GIL released, on a state allocated per call.
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "search_control.h"

enum {
    N_FACE = 6,
    N_MOVE = 18,
    N_STICKER = 24,          /* stickers of the edges, or of the corners */
    STILL = N_STICKER,       /* position of a missing piece, never moved */
    N_POSITION = 25,
    N_PAIR = N_POSITION * N_POSITION,
    N_GROUP = N_PAIR * N_PAIR,
    MAX_EDGES = 12,
    MAX_CORNERS = 8,
    MAX_PAIRS = (MAX_EDGES + MAX_CORNERS) / 2,
    MAX_TABLES = MAX_PAIRS,  /* at least: every pair must be in one */
    MAX_LENGTH = 30,
    UNREACHED = 0xFF,
};

/* A result of the search, beside those of search_control.h */
enum { SEARCH_NO_MEMORY = -5 };

typedef struct {
    int position;
    uint32_t goals;  /* one bit for each position allowed at the end */
} Piece;

/* Two pieces of the same kind, searched as one index below N_PAIR */
typedef struct {
    Piece pieces[2];
    int stickers;                       /* of a piece: 2 or 3 */
    const uint16_t (*moves)[N_PAIR];    /* index after each move */
} Pair;

/* Distance to the goals of the four pieces of two pairs */
typedef struct {
    int first;
    int second;
    uint8_t* distances;
} Table;

typedef struct {
    uint16_t edge_moves[N_MOVE][N_PAIR];
    uint16_t corner_moves[N_MOVE][N_PAIR];
    Pair pairs[MAX_PAIRS];
    Table tables[MAX_TABLES];
    int pair_count;
    int table_count;
    int solution[MAX_LENGTH];
    Control control;
} Search;

/* Nodes between two checks of the limits */
#define CHECK_NODES (1u << 14)

/* ------------------------------------------------------------------ */
/* Tables                                                              */
/* ------------------------------------------------------------------ */

/* The moves of two pieces from those of one, a missing piece never moving */
static void build_pair_moves(const uint8_t* moves,
                             uint16_t pair_moves[N_MOVE][N_PAIR]) {
    for (int mv = 0; mv < N_MOVE; mv++) {
        const uint8_t* move = moves + mv * N_STICKER;

        for (int a = 0; a < N_POSITION; a++) {
            int to_a = a == STILL ? STILL : move[a];

            for (int b = 0; b < N_POSITION; b++) {
                int to_b = b == STILL ? STILL : move[b];

                pair_moves[mv][a * N_POSITION + b] =
                    (uint16_t)(to_a * N_POSITION + to_b);
            }
        }
    }
}

/* Every index of a pair at its goals, two pieces never on the same place */
static int pair_goals(const Pair* pair, uint16_t goals[N_PAIR]) {
    int count = 0;

    for (int a = 0; a < N_POSITION; a++) {
        if (!(pair->pieces[0].goals >> a & 1)) {
            continue;
        }
        for (int b = 0; b < N_POSITION; b++) {
            if (pair->pieces[1].goals >> b & 1
                && (a == STILL || a / pair->stickers != b / pair->stickers)) {
                goals[count++] = (uint16_t)(a * N_POSITION + b);
            }
        }
    }
    return count;
}

/* Distances of a table, breadth first from its goals */
static void fill_table(const Search* s, Table* table, uint32_t* queue) {
    const Pair* first = &s->pairs[table->first];
    const Pair* second = &s->pairs[table->second];
    uint8_t* distances = table->distances;
    uint16_t first_goals[N_PAIR];
    uint16_t second_goals[N_PAIR];
    int first_count = pair_goals(first, first_goals);
    int second_count = pair_goals(second, second_goals);
    uint32_t head = 0;
    uint32_t tail = 0;

    memset(distances, UNREACHED, N_GROUP);
    for (int a = 0; a < first_count; a++) {
        for (int b = 0; b < second_count; b++) {
            uint32_t index = (uint32_t)first_goals[a] * N_PAIR
                + second_goals[b];

            distances[index] = 0;
            queue[tail++] = index;
        }
    }
    while (head < tail) {
        uint32_t index = queue[head++];
        uint32_t a = index / N_PAIR;
        uint32_t b = index % N_PAIR;
        uint8_t distance = (uint8_t)(distances[index] + 1);

        for (int mv = 0; mv < N_MOVE; mv++) {
            uint32_t to = (uint32_t)first->moves[mv][a] * N_PAIR
                + second->moves[mv][b];

            if (distances[to] == UNREACHED) {
                distances[to] = distance;
                queue[tail++] = to;
            }
        }
    }
}

/*
 * Choose which pairs go together, MAX_TABLES at most: the neighbours
 * first, then the pairs two apart, and so on around a circle, so that
 * every piece is in two tables or more. More tables prune better but cost
 * their computing, about 7 ms each, and a lookup a node: 15 solve no more
 * cubes in the same time, 28 fewer.
 */
static void choose_tables(Search* s) {
    for (int gap = 1; gap <= s->pair_count / 2; gap++) {
        for (int i = 0; i < s->pair_count; i++) {
            if (2 * gap == s->pair_count && i >= gap) {
                break;  /* the circle is already closed */
            }
            if (s->table_count == MAX_TABLES) {
                return;
            }
            s->tables[s->table_count].first = i;
            s->tables[s->table_count].second = (i + gap) % s->pair_count;
            s->table_count++;
        }
    }
}

/* Compute the tables: 0, or the reason to stop */
static int build_tables(Search* s) {
    uint32_t* queue;
    int stop = 0;

    choose_tables(s);
    if (s->table_count == 0) {
        return 0;
    }
    queue = malloc(N_GROUP * sizeof(*queue));
    if (queue == NULL) {
        return SEARCH_NO_MEMORY;
    }
    for (int i = 0; i < s->table_count && stop == 0; i++) {
        s->tables[i].distances = malloc(N_GROUP);
        if (s->tables[i].distances == NULL) {
            stop = SEARCH_NO_MEMORY;
        } else {
            fill_table(s, &s->tables[i], queue);
            stop = must_stop(&s->control) ? s->control.stop : 0;
        }
    }
    free(queue);
    return stop;
}

static void free_search(Search* s) {
    for (int i = 0; i < s->table_count; i++) {
        free(s->tables[i].distances);
    }
    PyMem_Free(s);
}

/* ------------------------------------------------------------------ */
/* Search                                                              */
/* ------------------------------------------------------------------ */

/* Moves needed at least, or more than limit as soon as one table says so */
static inline int lower_bound(const Search* s, const uint16_t* pairs,
                              int limit) {
    int bound = 0;

    for (int i = 0; i < s->table_count; i++) {
        const Table* table = &s->tables[i];
        int distance = table->distances[(uint32_t)pairs[table->first] * N_PAIR
                                        + pairs[table->second]];

        if (distance > bound) {
            bound = distance;
            if (bound > limit) {
                break;
            }
        }
    }
    return bound;
}

/*
 * Solutions of exactly `left` more moves, from the node at `depth`. Two
 * turns of a face never follow each other, and opposite faces are only
 * turned in one order. Returns the length of the solution,
 * SEARCH_NOT_FOUND, or the reason to stop.
 */
static int search_moves(Search* s, const uint16_t* pairs, int depth,
                        int left, int last_face) {
    uint16_t next[MAX_PAIRS];

    if (left == 0) {
        return depth;  /* its lower bound is 0: every piece is at a goal */
    }
    for (int mv = 0; mv < N_MOVE; mv++) {
        int face = mv / 3;
        int found;

        if (face == last_face || face == last_face - N_FACE / 2) {
            mv += 2;
            continue;
        }
        if (++s->control.nodes >= CHECK_NODES && must_stop(&s->control)) {
            return s->control.stop;
        }
        for (int i = 0; i < s->pair_count; i++) {
            next[i] = s->pairs[i].moves[mv][pairs[i]];
        }
        if (lower_bound(s, next, left - 1) > left - 1) {
            continue;
        }
        s->solution[depth] = mv;
        found = search_moves(s, next, depth + 1, left - 1, face);
        if (found != SEARCH_NOT_FOUND) {
            return found;
        }
    }
    return SEARCH_NOT_FOUND;
}

/* Length of the shortest solution of at most max_length moves */
static int solve_pieces(Search* s, int max_length) {
    uint16_t start[MAX_PAIRS];
    int stop = build_tables(s);

    if (stop != 0) {
        return stop;
    }
    for (int i = 0; i < s->pair_count; i++) {
        start[i] = (uint16_t)(s->pairs[i].pieces[0].position * N_POSITION
                              + s->pairs[i].pieces[1].position);
    }
    for (int length = lower_bound(s, start, MAX_LENGTH);
         length <= max_length; length++) {
        int found = search_moves(s, start, 0, length, 2 * N_FACE);

        if (found != SEARCH_NOT_FOUND) {
            return found;
        }
    }
    return SEARCH_NOT_FOUND;
}

/* ------------------------------------------------------------------ */
/* Python                                                              */
/* ------------------------------------------------------------------ */

static int read_moves(const Py_buffer* moves,
                      uint16_t pair_moves[N_MOVE][N_PAIR]) {
    const uint8_t* positions = moves->buf;

    if (moves->len != N_MOVE * N_STICKER) {
        PyErr_Format(PyExc_ValueError, "moves must hold %d positions",
                     N_MOVE * N_STICKER);
        return -1;
    }
    for (int i = 0; i < N_MOVE * N_STICKER; i++) {
        if (positions[i] >= N_STICKER) {
            PyErr_Format(PyExc_ValueError, "positions must be below %d",
                         N_STICKER);
            return -1;
        }
    }
    build_pair_moves(positions, pair_moves);
    return 0;
}

/* Read pieces of a kind, two by two, the last one maybe left alone */
static int read_pieces(Search* s, PyObject* pieces, int max_count,
                       int stickers, const uint16_t (*moves)[N_PAIR]) {
    Py_ssize_t count = PyTuple_GET_SIZE(pieces);

    if (count > max_count) {
        PyErr_Format(PyExc_ValueError, "at most %d pieces of %d stickers",
                     max_count, stickers);
        return -1;
    }
    for (Py_ssize_t i = 0; i < count; i++) {
        Pair* pair = &s->pairs[s->pair_count];
        Piece* piece = &pair->pieces[i % 2];
        PyObject* item = PyTuple_GET_ITEM(pieces, i);
        unsigned int goals;

        if (!PyTuple_Check(item)) {
            PyErr_SetString(PyExc_TypeError,
                            "a piece must be a tuple (position, goals)");
            return -1;
        }
        if (!PyArg_ParseTuple(item, "iI:solve", &piece->position, &goals)) {
            return -1;
        }
        if (piece->position < 0 || piece->position >= N_STICKER
            || goals >> N_STICKER) {
            PyErr_Format(PyExc_ValueError, "positions must be below %d",
                         N_STICKER);
            return -1;
        }
        piece->goals = goals;
        pair->stickers = stickers;
        pair->moves = moves;
        if (i % 2 == 0) {
            pair->pieces[1].position = STILL;
            pair->pieces[1].goals = 1u << STILL;
        }
        if (i % 2 == 1 || i == count - 1) {
            s->pair_count++;
        }
    }
    return 0;
}

static PyObject* raise_cause(const char* cause) {
    PyErr_SetString(PyExc_ValueError, cause);
    return NULL;
}

static PyObject* solution_tuple(const Search* s, int length) {
    PyObject* result = PyTuple_New(length);

    for (int i = 0; result != NULL && i < length; i++) {
        PyObject* move = PyLong_FromLong(s->solution[i]);

        if (move == NULL) {
            Py_CLEAR(result);
            break;
        }
        PyTuple_SET_ITEM(result, i, move);
    }
    return result;
}

static PyObject* run_search(Search* s, int max_length, double time_budget,
                            uint64_t node_limit) {
    int length;

    if (s->pair_count == 1) {
        /* A table needs two pairs: the second one holds no piece */
        Pair* still = &s->pairs[s->pair_count++];

        *still = s->pairs[0];
        for (int i = 0; i < 2; i++) {
            still->pieces[i].position = STILL;
            still->pieces[i].goals = 1u << STILL;
        }
    }

    start_control(&s->control, time_budget, node_limit);
    length = solve_pieces(s, max_length);
    end_control(&s->control);

    switch (length) {
        case SEARCH_INTERRUPTED:
            return NULL;  /* the exception of the signal handler is set */
        case SEARCH_NO_MEMORY:
            return PyErr_NoMemory();
        case SEARCH_TIMEOUT:
        case SEARCH_NODE_LIMIT:
            return raise_cause("timeout");
        case SEARCH_NOT_FOUND:
            return raise_cause("not-found");
        default:
            return solution_tuple(s, length);
    }
}

static PyObject* partial_solve(PyObject* self, PyObject* args) {
    Py_buffer edge_moves;
    Py_buffer corner_moves;
    PyObject* edges;
    PyObject* corners;
    int max_length;
    double time_budget;
    unsigned long long node_limit;
    PyObject* result = NULL;
    Search* s;

    if (!PyArg_ParseTuple(args, "y*y*O!O!idK:solve", &edge_moves,
                          &corner_moves, &PyTuple_Type, &edges,
                          &PyTuple_Type, &corners, &max_length,
                          &time_budget, &node_limit)) {
        return NULL;
    }
    s = PyMem_Calloc(1, sizeof(*s));
    if (s == NULL) {
        PyErr_NoMemory();
        goto release;
    }
    if (max_length < 0 || max_length > MAX_LENGTH) {
        PyErr_Format(PyExc_ValueError,
                     "max_length must be between 0 and %d", MAX_LENGTH);
    } else if (!(time_budget >= 0)) {
        PyErr_SetString(PyExc_ValueError,
                        "time_budget must be a positive number");
    } else if (read_moves(&edge_moves, s->edge_moves) == 0
               && read_moves(&corner_moves, s->corner_moves) == 0
               && read_pieces(s, edges, MAX_EDGES, 2, s->edge_moves) == 0
               && read_pieces(s, corners, MAX_CORNERS, 3,
                              s->corner_moves) == 0) {
        result = run_search(s, max_length, time_budget, node_limit);
    }
    free_search(s);
release:
    PyBuffer_Release(&edge_moves);
    PyBuffer_Release(&corner_moves);
    return result;
}

static PyMethodDef PartialMethods[] = {
    {"solve", partial_solve, METH_VARARGS,
     "solve(edge_moves, corner_moves, edges, corners, max_length,\n"
     "      time_budget, node_limit)\n--\n\n"
     "Shortest moves bringing every piece to one of its goals, as a tuple\n"
     "of numbers from 0 to 17.\n\n"
     "The moves are given as bytes: where each of the 18 moves, three by\n"
     "face in the order U R F D L B, brings each of the 24 positions of\n"
     "the edge stickers, then of the corner stickers; the stickers of a\n"
     "piece follow each other. A piece is a tuple (position, goals), goals\n"
     "having one bit set for each position allowed.\n\n"
     "A time_budget above 0 stops the search after that many seconds,\n"
     "math.inf setting no limit; a node_limit above 0 stops it after that\n"
     "many nodes, the same on every machine. A signal handler that raises,\n"
     "such as Ctrl-C, stops it too.\n\n"
     "Raises ValueError('not-found') when no solution of at most\n"
     "max_length moves exists, and ValueError('timeout') when a budget\n"
     "ran out first."},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef partialmodule = {
    PyModuleDef_HEAD_INIT,
    "partial",
    "Solver for a 3x3x3 cube some facelets of which are unknown",
    -1,
    PartialMethods
};

PyMODINIT_FUNC PyInit_partial(void) {
    return PyModule_Create(&partialmodule);
}
