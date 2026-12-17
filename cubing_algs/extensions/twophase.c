/**
 * Two-phase solver for the 3x3x3 cube.
 *
 * Credit: this solver implements the Two-Phase Algorithm of Herbert
 * Kociemba, after his Java package org.kociemba.twophase and his pages on
 * the algorithm (https://kociemba.org/download.htm). The package is
 * published "for free" provided an appropriate credit line is included:
 * Two-Phase Algorithm and its Java reference implementation (c) Herbert
 * Kociemba.
 *
 * Phase 1 brings the cube into the subgroup G1 = <U, D, R2, F2, L2, B2>,
 * where every piece is oriented and the four UD-slice edges sit in the
 * UD slice; phase 2 solves the cube within G1. Both phases are an IDA*
 * search over coordinates, pruned by tables that give a lower bound of the
 * distance to the goal. The search order, the move order (U R F D L B,
 * then quarter, half and inverse turns) and the limit of 10 moves in
 * phase 2 are those of the Java package, so a given cube always gets the
 * same solution. Phase 1 adds a bound of its own, over corner twist and
 * edge flip: admissible, it only cuts paths that cannot reach G1 in
 * time, and leaves the solutions unchanged.
 *
 * Beyond the Java package, the cube can be searched together with its
 * rotations along the other two axes and its inverse, one phase 1 depth
 * at a time: the first solution comes sooner and is shorter on average.
 * That search raises the limit of phase 2 once phase 2 has taken a
 * budget of nodes: on cubes far in phase 2, such as the superflip, it
 * ends at once on a solution a move longer, instead of trying thousands
 * of phase 1 paths. After its first solution, that search goes on for a
 * fixed budget of nodes, the same on every machine: a cube a few moves
 * away then gets a solution as short, not one with a phase 2 of 10 moves.
 * The search can also go on for shorter solutions until none can exist,
 * within a time budget or not, and stops on a signal such as Ctrl-C.
 *
 * The tables (about 6.6 MB) are computed in memory on the first call, by
 * a few native threads while the GIL is held, then only read: the search
 * itself runs with the GIL released, on a state allocated per call.
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <pythread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif

enum {
    N_TWIST = 2187,      /* 3^7 corner orientations */
    N_FLIP = 2048,       /* 2^11 edge orientations */
    N_SLICE1 = 495,      /* 12 choose 4 positions of the UD-slice edges */
    N_SLICE2 = 24,       /* 4! permutations of the UD-slice edges in G1 */
    N_PARITY = 2,
    N_URFtoDLF = 20160,  /* 8!/2! permutations of six corners */
    N_FRtoBR = 11880,    /* 12!/8! permutations of the UD-slice edges */
    N_URtoUL = 1320,     /* 12!/9! permutations of UR, UF, UL */
    N_UBtoDF = 1320,     /* 12!/9! permutations of UB, DR, DF */
    N_URtoDF = 20160,    /* 8!/2! permutations of six U and D edges in G1 */
    N_MERGE = 336,       /* 8!/5! values of URtoUL and UBtoDF in G1 */
    N_MOVE = 18,
    N_FACELETS = 54,
    MAX_PHASE2 = 10,
    RAISED_PHASE2 = 12,  /* 11 is slower on the superflip, 14 longer */
    MAX_LENGTH = 30,
};

enum { URF, UFL, ULB, UBR, DFR, DLF, DBL, DRB };
enum { UR, UF, UL, UB, DR, DF, DL, DB, FR, FL, BL, BR };
enum { COLOR_U, COLOR_R, COLOR_F, COLOR_D, COLOR_L, COLOR_B };

/* Results of a search, and causes of the errors raised to Python */
enum {
    SEARCH_NOT_FOUND = -1,
    SEARCH_TIMEOUT = -2,
    SEARCH_INTERRUPTED = -3,
    SEARCH_POLISHED = -4,  /* the nodes to shorten the first solution ran out */
};

typedef struct {
    int8_t cp[8];
    int8_t co[8];
    int8_t ep[12];
    int8_t eo[12];
} CubieCube;

static const CubieCube IDENTITY = {
    {URF, UFL, ULB, UBR, DFR, DLF, DBL, DRB},
    {0, 0, 0, 0, 0, 0, 0, 0},
    {UR, UF, UL, UB, DR, DF, DL, DB, FR, FL, BL, BR},
    {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},
};

/* The six clockwise face turns, in the order U R F D L B */
static const CubieCube FACE_TURNS[6] = {
    {{UBR, URF, UFL, ULB, DFR, DLF, DBL, DRB},
     {0, 0, 0, 0, 0, 0, 0, 0},
     {UB, UR, UF, UL, DR, DF, DL, DB, FR, FL, BL, BR},
     {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}},
    {{DFR, UFL, ULB, URF, DRB, DLF, DBL, UBR},
     {2, 0, 0, 1, 1, 0, 0, 2},
     {FR, UF, UL, UB, BR, DF, DL, DB, DR, FL, BL, UR},
     {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}},
    {{UFL, DLF, ULB, UBR, URF, DFR, DBL, DRB},
     {1, 2, 0, 0, 2, 1, 0, 0},
     {UR, FL, UL, UB, DR, FR, DL, DB, UF, DF, BL, BR},
     {0, 1, 0, 0, 0, 1, 0, 0, 1, 1, 0, 0}},
    {{URF, UFL, ULB, UBR, DLF, DBL, DRB, DFR},
     {0, 0, 0, 0, 0, 0, 0, 0},
     {UR, UF, UL, UB, DF, DL, DB, DR, FR, FL, BL, BR},
     {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}},
    {{URF, ULB, DBL, UBR, DFR, UFL, DLF, DRB},
     {0, 1, 2, 0, 0, 2, 1, 0},
     {UR, UF, BL, UB, DR, DF, FL, DB, FR, UL, DL, BR},
     {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}},
    {{URF, UFL, UBR, DRB, DFR, DLF, ULB, DBL},
     {0, 0, 1, 2, 0, 0, 2, 1},
     {UR, UF, UL, BR, DR, DF, DL, BL, FR, FL, UB, DB},
     {0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 1}},
};

/*
 * Facelets of each corner and edge position, the U or D facelet first,
 * then clockwise; facelets are numbered U1..U9 = 0..8, then R, F, D, L, B.
 */
static const int CORNER_FACELETS[8][3] = {
    {8, 9, 20}, {6, 18, 38}, {0, 36, 47}, {2, 45, 11},
    {29, 26, 15}, {27, 44, 24}, {33, 53, 42}, {35, 17, 51},
};

static const int EDGE_FACELETS[12][2] = {
    {5, 10}, {7, 19}, {3, 37}, {1, 46}, {32, 16}, {28, 25},
    {30, 43}, {34, 52}, {23, 12}, {21, 41}, {50, 39}, {48, 14},
};

static const int CORNER_COLORS[8][3] = {
    {COLOR_U, COLOR_R, COLOR_F}, {COLOR_U, COLOR_F, COLOR_L},
    {COLOR_U, COLOR_L, COLOR_B}, {COLOR_U, COLOR_B, COLOR_R},
    {COLOR_D, COLOR_F, COLOR_R}, {COLOR_D, COLOR_L, COLOR_F},
    {COLOR_D, COLOR_B, COLOR_L}, {COLOR_D, COLOR_R, COLOR_B},
};

static const int EDGE_COLORS[12][2] = {
    {COLOR_U, COLOR_R}, {COLOR_U, COLOR_F}, {COLOR_U, COLOR_L},
    {COLOR_U, COLOR_B}, {COLOR_D, COLOR_R}, {COLOR_D, COLOR_F},
    {COLOR_D, COLOR_L}, {COLOR_D, COLOR_B}, {COLOR_F, COLOR_R},
    {COLOR_F, COLOR_L}, {COLOR_B, COLOR_L}, {COLOR_B, COLOR_R},
};

static const char FACE_NAMES[] = "URFDLB";

/* ------------------------------------------------------------------ */
/* Cubie level                                                         */
/* ------------------------------------------------------------------ */

/* a = a * b, restricted to the corners: b is applied after a */
static void corner_multiply(CubieCube* a, const CubieCube* b) {
    int8_t cp[8];
    int8_t co[8];

    for (int i = 0; i < 8; i++) {
        cp[i] = a->cp[b->cp[i]];
        co[i] = (int8_t)((a->co[b->cp[i]] + b->co[i]) % 3);
    }
    memcpy(a->cp, cp, sizeof(cp));
    memcpy(a->co, co, sizeof(co));
}

/* a = a * b, restricted to the edges */
static void edge_multiply(CubieCube* a, const CubieCube* b) {
    int8_t ep[12];
    int8_t eo[12];

    for (int i = 0; i < 12; i++) {
        ep[i] = a->ep[b->ep[i]];
        eo[i] = (int8_t)((a->eo[b->ep[i]] + b->eo[i]) % 2);
    }
    memcpy(a->ep, ep, sizeof(ep));
    memcpy(a->eo, eo, sizeof(eo));
}

static void invert(const CubieCube* c, CubieCube* inverse) {
    for (int i = 0; i < 8; i++) {
        inverse->cp[c->cp[i]] = (int8_t)i;
    }
    for (int i = 0; i < 8; i++) {
        inverse->co[i] = (int8_t)((3 - c->co[inverse->cp[i]]) % 3);
    }
    for (int i = 0; i < 12; i++) {
        inverse->ep[c->ep[i]] = (int8_t)i;
    }
    for (int i = 0; i < 12; i++) {
        inverse->eo[i] = c->eo[inverse->ep[i]];
    }
}

static int choose(int n, int k) {
    if (n < k) {
        return 0;
    }
    if (k > n / 2) {
        k = n - k;
    }
    int s = 1;
    for (int i = n, j = 1; i != n - k; i--, j++) {
        s *= i;
        s /= j;
    }
    return s;
}

static void rotate_left(int8_t* array, int left, int right) {
    int8_t first = array[left];

    for (int i = left; i < right; i++) {
        array[i] = array[i + 1];
    }
    array[right] = first;
}

static void rotate_right(int8_t* array, int left, int right) {
    int8_t last = array[right];

    for (int i = right; i > left; i--) {
        array[i] = array[i - 1];
    }
    array[left] = last;
}

/* Index of the order of pieces[0..count-1], pieces holding first..first+count-1 */
static int permutation_index(int8_t* pieces, int count, int first) {
    int b = 0;

    for (int j = count - 1; j > 0; j--) {
        int k = 0;
        while (pieces[j] != first + j) {
            rotate_left(pieces, 0, j);
            k++;
        }
        b = (j + 1) * b + k;
    }
    return b;
}

/* Inverse of permutation_index: orders pieces[0..count-1] from index b */
static void permutation_from_index(int8_t* pieces, int count, int b) {
    for (int j = 1; j < count; j++) {
        int k = b % (j + 1);
        b /= j + 1;
        while (k-- > 0) {
            rotate_right(pieces, 0, j);
        }
    }
}

static int get_twist(const CubieCube* c) {
    int twist = 0;

    for (int i = URF; i < DRB; i++) {
        twist = 3 * twist + c->co[i];
    }
    return twist;
}

static void set_twist(CubieCube* c, int twist) {
    int sum = 0;

    for (int i = DRB - 1; i >= URF; i--) {
        c->co[i] = (int8_t)(twist % 3);
        sum += c->co[i];
        twist /= 3;
    }
    c->co[DRB] = (int8_t)((3 - sum % 3) % 3);
}

static int get_flip(const CubieCube* c) {
    int flip = 0;

    for (int i = UR; i < BR; i++) {
        flip = 2 * flip + c->eo[i];
    }
    return flip;
}

static void set_flip(CubieCube* c, int flip) {
    int sum = 0;

    for (int i = BR - 1; i >= UR; i--) {
        c->eo[i] = (int8_t)(flip % 2);
        sum += c->eo[i];
        flip /= 2;
    }
    c->eo[BR] = (int8_t)((2 - sum % 2) % 2);
}

static int permutation_parity(const int8_t* pieces, int count) {
    int s = 0;

    for (int i = count - 1; i > 0; i--) {
        for (int j = i - 1; j >= 0; j--) {
            if (pieces[j] > pieces[i]) {
                s++;
            }
        }
    }
    return s % 2;
}

/* Permutation of the UD-slice edges FR, FL, BL, BR */
static int get_FRtoBR(const CubieCube* c) {
    int8_t edges[4];
    int a = 0;
    int x = 0;

    for (int j = BR; j >= UR; j--) {
        if (FR <= c->ep[j] && c->ep[j] <= BR) {
            a += choose(11 - j, x + 1);
            edges[3 - x++] = c->ep[j];
        }
    }
    return 24 * a + permutation_index(edges, 4, FR);
}

static void set_FRtoBR(CubieCube* c, int index) {
    int8_t slice[4] = {FR, FL, BL, BR};
    static const int8_t others[8] = {UR, UF, UL, UB, DR, DF, DL, DB};
    int a = index / 24;
    int x = 3;

    for (int i = 0; i < 12; i++) {
        c->ep[i] = DB;
    }
    permutation_from_index(slice, 4, index % 24);
    for (int j = UR; j <= BR; j++) {
        if (a - choose(11 - j, x + 1) >= 0) {
            c->ep[j] = slice[3 - x];
            a -= choose(11 - j, x-- + 1);
        }
    }
    x = 0;
    for (int j = UR; j <= BR; j++) {
        if (c->ep[j] == DB) {
            c->ep[j] = others[x++];
        }
    }
}

/* Permutation of the six corners URF, UFL, ULB, UBR, DFR, DLF */
static int get_URFtoDLF(const CubieCube* c) {
    int8_t corners[6];
    int a = 0;
    int x = 0;

    for (int j = URF; j <= DRB; j++) {
        if (c->cp[j] <= DLF) {
            a += choose(j, x + 1);
            corners[x++] = c->cp[j];
        }
    }
    return 720 * a + permutation_index(corners, 6, URF);
}

static void set_URFtoDLF(CubieCube* c, int index) {
    int8_t corners[6] = {URF, UFL, ULB, UBR, DFR, DLF};
    static const int8_t others[2] = {DBL, DRB};
    int a = index / 720;
    int x = 5;

    for (int i = 0; i < 8; i++) {
        c->cp[i] = DRB;
    }
    permutation_from_index(corners, 6, index % 720);
    for (int j = DRB; j >= 0; j--) {
        if (a - choose(j, x + 1) >= 0) {
            c->cp[j] = corners[x];
            a -= choose(j, x-- + 1);
        }
    }
    x = 0;
    for (int j = URF; j <= DRB; j++) {
        if (c->cp[j] == DRB) {
            c->cp[j] = others[x++];
        }
    }
}

/* Permutation of the six edges UR, UF, UL, UB, DR, DF */
static int get_URtoDF(const CubieCube* c) {
    int8_t edges[6];
    int a = 0;
    int x = 0;

    for (int j = UR; j <= BR; j++) {
        if (c->ep[j] <= DF) {
            a += choose(j, x + 1);
            edges[x++] = c->ep[j];
        }
    }
    return 720 * a + permutation_index(edges, 6, UR);
}

static void set_URtoDF(CubieCube* c, int index) {
    int8_t edges[6] = {UR, UF, UL, UB, DR, DF};
    static const int8_t others[6] = {DL, DB, FR, FL, BL, BR};
    int a = index / 720;
    int x = 5;

    for (int i = 0; i < 12; i++) {
        c->ep[i] = BR;
    }
    permutation_from_index(edges, 6, index % 720);
    for (int j = BR; j >= 0; j--) {
        if (a - choose(j, x + 1) >= 0) {
            c->ep[j] = edges[x];
            a -= choose(j, x-- + 1);
        }
    }
    x = 0;
    for (int j = UR; j <= BR; j++) {
        if (c->ep[j] == BR) {
            c->ep[j] = others[x++];
        }
    }
}

/* Permutation of three edges first..first+2, the others left as BR */
static int get_three_edges(const CubieCube* c, int first) {
    int8_t edges[3];
    int a = 0;
    int x = 0;

    for (int j = UR; j <= BR; j++) {
        if (first <= c->ep[j] && c->ep[j] <= first + 2) {
            a += choose(j, x + 1);
            edges[x++] = c->ep[j];
        }
    }
    return 6 * a + permutation_index(edges, 3, first);
}

static void set_three_edges(CubieCube* c, int index, int first) {
    int8_t edges[3] = {(int8_t)first, (int8_t)(first + 1), (int8_t)(first + 2)};
    int a = index / 6;
    int x = 2;

    for (int i = 0; i < 12; i++) {
        c->ep[i] = BR;
    }
    permutation_from_index(edges, 3, index % 6);
    for (int j = BR; j >= 0; j--) {
        if (a - choose(j, x + 1) >= 0) {
            c->ep[j] = edges[x];
            a -= choose(j, x-- + 1);
        }
    }
}

/* ------------------------------------------------------------------ */
/* Tables                                                              */
/* ------------------------------------------------------------------ */

static uint16_t twist_move[N_TWIST][N_MOVE];
static uint16_t flip_move[N_FLIP][N_MOVE];
static uint16_t FRtoBR_move[N_FRtoBR][N_MOVE];
static uint16_t URFtoDLF_move[N_URFtoDLF][N_MOVE];
static uint16_t URtoDF_move[N_URtoDF][N_MOVE];
static uint16_t URtoUL_move[N_URtoUL][N_MOVE];
static uint16_t UBtoDF_move[N_UBtoDF][N_MOVE];
static int16_t merge_table[N_MERGE][N_MERGE];

/* The positions of the UD-slice edges alone: FRtoBR / 24 */
static uint16_t slice_move[N_SLICE1][N_MOVE];

/*
 * FRtoBR and the corner parity in G1, 2 * FRtoBR + parity, after a
 * phase 2 move: only read while the phase 2 pruning tables are built.
 */
static uint16_t slice_parity_move[N_SLICE2 * N_PARITY][N_MOVE];

/* Distances packed on 4 bits, two per byte */
static uint8_t slice_URFtoDLF_parity_prune[N_SLICE2 * N_URFtoDLF * N_PARITY / 2];
static uint8_t slice_URtoDF_parity_prune[N_SLICE2 * N_URtoDF * N_PARITY / 2];
static uint8_t slice_twist_prune[N_SLICE1 * N_TWIST / 2 + 1];
static uint8_t slice_flip_prune[N_SLICE1 * N_FLIP / 2];
static uint8_t twist_flip_prune[N_TWIST * N_FLIP / 2];

static const int8_t PARITY_MOVE[2][N_MOVE] = {
    {1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1},
    {0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0},
};

static const int ALL_MOVES[N_MOVE] = {
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17,
};

/* G1 is generated by U, D and the half turns of R, F, L, B */
static const int PHASE2_MOVES[10] = {0, 1, 2, 4, 7, 9, 10, 11, 13, 16};

/* Set once, under the GIL, after every table is complete */
static int tables_ready = 0;

static inline int get_prune(const uint8_t* table, int index) {
    if ((index & 1) == 0) {
        return table[index / 2] & 0x0f;
    }
    return table[index / 2] >> 4;
}

static inline void set_prune(uint8_t* table, int index, int value) {
    if ((index & 1) == 0) {
        table[index / 2] &= (uint8_t)(0xf0 | value);
    } else {
        table[index / 2] &= (uint8_t)(0x0f | (value << 4));
    }
}

typedef int (*Getter)(const CubieCube*);
typedef void (*Setter)(CubieCube*, int);
typedef void (*Multiply)(CubieCube*, const CubieCube*);

static int get_URtoUL(const CubieCube* c) { return get_three_edges(c, UR); }
static void set_URtoUL(CubieCube* c, int index) { set_three_edges(c, index, UR); }
static int get_UBtoDF(const CubieCube* c) { return get_three_edges(c, UB); }
static void set_UBtoDF(CubieCube* c, int index) { set_three_edges(c, index, UB); }

/*
 * Move table of one coordinate: entry [i][3 * face + power - 1] is the
 * coordinate i after the face turned power quarter turns. Only the
 * quarter turns need the cubies: the half and inverse turns chain them.
 * The faces of half_turns_only, whose quarter turns leave the domain of
 * the coordinate, get their half turns alone and 0 elsewhere: the six U
 * and D edges of URtoDF leave G1 by a quarter turn of R, F, L or B, and
 * URtoDF is only read in phase 2.
 */
static void build_move_table(uint16_t* table, int size, Getter get,
                             Setter set, Multiply multiply,
                             int half_turns_only) {
    memset(table, 0, sizeof(uint16_t) * (size_t)size * N_MOVE);
    for (int i = 0; i < size; i++) {
        for (int face = 0; face < 6; face++) {
            int half = (half_turns_only >> face) & 1;
            CubieCube cube = IDENTITY;

            set(&cube, i);
            multiply(&cube, &FACE_TURNS[face]);
            if (half) {
                multiply(&cube, &FACE_TURNS[face]);
            }
            table[i * N_MOVE + 3 * face + half] = (uint16_t)get(&cube);
        }
    }

    for (int i = 0; i < size; i++) {
        uint16_t* row = table + i * N_MOVE;

        for (int face = 0; face < 6; face++) {
            if ((half_turns_only >> face) & 1) {
                continue;
            }
            int half = table[row[3 * face] * N_MOVE + 3 * face];
            row[3 * face + 1] = (uint16_t)half;
            row[3 * face + 2] = table[half * N_MOVE + 3 * face];
        }
    }
}

/*
 * Pruning table over two coordinates, at index a * size_b + b: the
 * distance to index 0 with the given moves. A breadth-first search over
 * a byte per entry, packed at the end: forward while the frontier is
 * small, then backward once half of the table is known, each unknown
 * entry looking for a neighbor at the current depth, which a move set
 * closed under inversion allows. Returns -1 when memory runs out.
 */
static int build_prune(uint8_t* table, size_t bytes,
                       const uint16_t* move_a, int size_a,
                       const uint16_t* move_b, int size_b,
                       const int* moves, int count) {
    int total = size_a * size_b;
    int done = 1;
    uint8_t* distance = malloc((size_t)total);

    if (distance == NULL) {
        return -1;
    }
    memset(distance, 0x0f, (size_t)total);
    distance[0] = 0;

    for (int depth = 0; done < total; depth++) {
        int backward = done > total / 2;
        int before = done;

        for (int a = 0; a < size_a; a++) {
            const uint16_t* row_a = move_a + a * N_MOVE;

            for (int b = 0; b < size_b; b++) {
                int i = a * size_b + b;

                if (distance[i] != (backward ? 0x0f : depth)) {
                    continue;
                }
                const uint16_t* row_b = move_b + b * N_MOVE;
                for (int k = 0; k < count; k++) {
                    int next = row_a[moves[k]] * size_b + row_b[moves[k]];

                    if (backward) {
                        if (distance[next] == depth) {
                            distance[i] = (uint8_t)(depth + 1);
                            done++;
                            break;
                        }
                    } else if (distance[next] == 0x0f) {
                        distance[next] = (uint8_t)(depth + 1);
                        done++;
                    }
                }
            }
        }
        if (done == before) {
            break;  /* unreachable entries: never with these coordinates */
        }
    }

    memset(table, 0xff, bytes);
    for (int i = 0; i < total; i++) {
        set_prune(table, i, distance[i]);
    }
    free(distance);
    return 0;
}

/*
 * The tables are built by tasks: each returns 0, or -1 when memory runs
 * out. The move tables come in three independent groups, then the five
 * pruning tables, which only read the move tables.
 */
typedef int (*Task)(void);

static int build_orientation_tables(void) {
    build_move_table(&twist_move[0][0], N_TWIST, get_twist, set_twist,
                     corner_multiply, 0);
    build_move_table(&flip_move[0][0], N_FLIP, get_flip, set_flip,
                     edge_multiply, 0);
    build_move_table(&FRtoBR_move[0][0], N_FRtoBR, get_FRtoBR, set_FRtoBR,
                     edge_multiply, 0);
    build_move_table(&URtoUL_move[0][0], N_URtoUL, get_URtoUL, set_URtoUL,
                     edge_multiply, 0);
    build_move_table(&UBtoDF_move[0][0], N_UBtoDF, get_UBtoDF, set_UBtoDF,
                     edge_multiply, 0);

    for (int slice = 0; slice < N_SLICE1; slice++) {
        for (int j = 0; j < N_MOVE; j++) {
            slice_move[slice][j] = FRtoBR_move[slice * N_SLICE2][j] / N_SLICE2;
        }
    }
    for (int slice = 0; slice < N_SLICE2; slice++) {
        for (int parity = 0; parity < N_PARITY; parity++) {
            for (int j = 0; j < N_MOVE; j++) {
                slice_parity_move[2 * slice + parity][j] = (uint16_t)(
                    2 * FRtoBR_move[slice][j] + PARITY_MOVE[parity][j]);
            }
        }
    }
    return 0;
}

static int build_corner_tables(void) {
    build_move_table(&URFtoDLF_move[0][0], N_URFtoDLF, get_URFtoDLF,
                     set_URFtoDLF, corner_multiply, 0);
    return 0;
}

static int build_edge_tables(void) {
    /* the quarter turns of R, F, L and B leave G1 */
    const int half_turns_only = (1 << 1) | (1 << 2) | (1 << 4) | (1 << 5);

    build_move_table(&URtoDF_move[0][0], N_URtoDF, get_URtoDF, set_URtoDF,
                     edge_multiply, half_turns_only);

    /* URtoDF of each pair URtoUL, UBtoDF in G1, -1 for the others */
    memset(merge_table, 0xff, sizeof(merge_table));
    for (int i = 0; i < N_URtoDF; i++) {
        CubieCube cube = IDENTITY;

        set_URtoDF(&cube, i);
        merge_table[get_URtoUL(&cube)][get_UBtoDF(&cube)] = (int16_t)i;
    }
    return 0;
}

static int build_corner_prune(void) {
    return build_prune(slice_URFtoDLF_parity_prune,
                       sizeof(slice_URFtoDLF_parity_prune),
                       &URFtoDLF_move[0][0], N_URFtoDLF,
                       &slice_parity_move[0][0], N_SLICE2 * N_PARITY,
                       PHASE2_MOVES, 10);
}

static int build_edge_prune(void) {
    return build_prune(slice_URtoDF_parity_prune,
                       sizeof(slice_URtoDF_parity_prune),
                       &URtoDF_move[0][0], N_URtoDF,
                       &slice_parity_move[0][0], N_SLICE2 * N_PARITY,
                       PHASE2_MOVES, 10);
}

static int build_twist_prune(void) {
    return build_prune(slice_twist_prune, sizeof(slice_twist_prune),
                       &twist_move[0][0], N_TWIST,
                       &slice_move[0][0], N_SLICE1, ALL_MOVES, N_MOVE);
}

static int build_flip_prune(void) {
    return build_prune(slice_flip_prune, sizeof(slice_flip_prune),
                       &flip_move[0][0], N_FLIP,
                       &slice_move[0][0], N_SLICE1, ALL_MOVES, N_MOVE);
}

static int build_twist_flip_prune(void) {
    return build_prune(twist_flip_prune, sizeof(twist_flip_prune),
                       &twist_move[0][0], N_TWIST,
                       &flip_move[0][0], N_FLIP, ALL_MOVES, N_MOVE);
}

/* A task run by a thread, and the lock it releases once done */
typedef struct {
    Task task;
    int status;
    PyThread_type_lock done;
} Job;

static void run_job(void* argument) {
    Job* job = argument;

    job->status = job->task();
    PyThread_release_lock(job->done);
}

/*
 * Run tasks at the same time: the first in the calling thread, the others
 * each in a thread of its own, or in the calling thread when a thread
 * cannot start. The tasks touch no Python object. Returns 0 when every
 * task succeeded, -1 otherwise.
 */
static int run_tasks(const Task* tasks, int count) {
    Job jobs[8];
    int status = 0;

    for (int i = 1; i < count; i++) {
        jobs[i].task = tasks[i];
        jobs[i].status = 0;
        jobs[i].done = PyThread_allocate_lock();
        if (jobs[i].done != NULL) {
            PyThread_acquire_lock(jobs[i].done, WAIT_LOCK);
            if (PyThread_start_new_thread(run_job, &jobs[i])
                == PYTHREAD_INVALID_THREAD_ID) {
                PyThread_release_lock(jobs[i].done);
                PyThread_free_lock(jobs[i].done);
                jobs[i].done = NULL;
            }
        }
        if (jobs[i].done == NULL) {
            jobs[i].status = tasks[i]();
        }
    }

    status |= tasks[0]();
    for (int i = 1; i < count; i++) {
        if (jobs[i].done != NULL) {
            PyThread_acquire_lock(jobs[i].done, WAIT_LOCK);
            PyThread_release_lock(jobs[i].done);
            PyThread_free_lock(jobs[i].done);
        }
        status |= jobs[i].status;
    }
    return status < 0 ? -1 : 0;
}

/* Every table, or -1 when memory runs out */
static int build_tables(void) {
    static const Task MOVE_TASKS[] = {
        build_edge_tables, build_corner_tables, build_orientation_tables,
    };
    static const Task PRUNE_TASKS[] = {
        build_twist_flip_prune, build_twist_prune, build_flip_prune,
        build_corner_prune, build_edge_prune,
    };

    if (run_tasks(MOVE_TASKS, 3) < 0 || run_tasks(PRUNE_TASKS, 5) < 0) {
        return -1;
    }

    tables_ready = 1;
    return 0;
}

/* ------------------------------------------------------------------ */
/* Facelets                                                            */
/* ------------------------------------------------------------------ */

/* Causes of an invalid cube, as raised to Python */
typedef enum {
    VALID = 0,
    INVALID_LENGTH,
    INVALID_COLORS,
    INVALID_ORIENTATION,
    INVALID_EDGES,
    INVALID_FLIP,
    INVALID_CORNERS,
    INVALID_TWIST,
    INVALID_PARITY,
} Validity;

static const char* const VALIDITY_NAMES[] = {
    "valid", "length", "colors", "orientation", "edges", "flip",
    "corners", "twist", "parity",
};

static int color_of(char facelet) {
    const char* found = facelet ? strchr(FACE_NAMES, facelet) : NULL;
    return found ? (int)(found - FACE_NAMES) : -1;
}

/* Read the cubies of a facelets string; unknown pieces are left at -1 */
static Validity facelets_to_cubies(const char* facelets, Py_ssize_t length,
                                   CubieCube* cube) {
    int colors[N_FACELETS];
    int count[6] = {0};

    if (length != N_FACELETS) {
        return INVALID_LENGTH;
    }
    for (int i = 0; i < N_FACELETS; i++) {
        colors[i] = color_of(facelets[i]);
        if (colors[i] < 0) {
            return INVALID_COLORS;
        }
        count[colors[i]]++;
    }
    for (int i = 0; i < 6; i++) {
        if (count[i] != 9) {
            return INVALID_COLORS;
        }
    }
    for (int i = 0; i < 6; i++) {
        if (colors[9 * i + 4] != i) {
            return INVALID_ORIENTATION;
        }
    }

    for (int i = 0; i < 8; i++) {
        int ori = 0;
        cube->cp[i] = -1;
        cube->co[i] = 0;
        while (ori < 3 && colors[CORNER_FACELETS[i][ori]] != COLOR_U
               && colors[CORNER_FACELETS[i][ori]] != COLOR_D) {
            ori++;
        }
        if (ori == 3) {
            continue;
        }
        int first = colors[CORNER_FACELETS[i][(ori + 1) % 3]];
        int second = colors[CORNER_FACELETS[i][(ori + 2) % 3]];
        for (int j = 0; j < 8; j++) {
            if (first == CORNER_COLORS[j][1] && second == CORNER_COLORS[j][2]) {
                cube->cp[i] = (int8_t)j;
                cube->co[i] = (int8_t)ori;
                break;
            }
        }
    }

    for (int i = 0; i < 12; i++) {
        int first = colors[EDGE_FACELETS[i][0]];
        int second = colors[EDGE_FACELETS[i][1]];
        cube->ep[i] = -1;
        cube->eo[i] = 0;
        for (int j = 0; j < 12; j++) {
            if (first == EDGE_COLORS[j][0] && second == EDGE_COLORS[j][1]) {
                cube->ep[i] = (int8_t)j;
                break;
            }
            if (first == EDGE_COLORS[j][1] && second == EDGE_COLORS[j][0]) {
                cube->ep[i] = (int8_t)j;
                cube->eo[i] = 1;
                break;
            }
        }
    }
    return VALID;
}

/* Solvability of a cube, in the order of the Java package */
static Validity verify(const CubieCube* cube) {
    int edges[12] = {0};
    int corners[8] = {0};
    int sum = 0;

    for (int i = 0; i < 12; i++) {
        if (cube->ep[i] < 0 || ++edges[cube->ep[i]] != 1) {
            return INVALID_EDGES;
        }
    }
    for (int i = 0; i < 12; i++) {
        sum += cube->eo[i];
    }
    if (sum % 2 != 0) {
        return INVALID_FLIP;
    }
    for (int i = 0; i < 8; i++) {
        if (cube->cp[i] < 0 || ++corners[cube->cp[i]] != 1) {
            return INVALID_CORNERS;
        }
    }
    sum = 0;
    for (int i = 0; i < 8; i++) {
        sum += cube->co[i];
    }
    if (sum % 3 != 0) {
        return INVALID_TWIST;
    }
    if (permutation_parity(cube->ep, 12) != permutation_parity(cube->cp, 8)) {
        return INVALID_PARITY;
    }
    return VALID;
}

/* ------------------------------------------------------------------ */
/* Search                                                              */
/* ------------------------------------------------------------------ */

static double monotonic_seconds(void) {
#ifdef _WIN32
    LARGE_INTEGER frequency;
    LARGE_INTEGER counter;

    QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&counter);
    return (double)counter.QuadPart / (double)frequency.QuadPart;
#else
    struct timespec now;

    clock_gettime(CLOCK_MONOTONIC, &now);
    return (double)now.tv_sec + (double)now.tv_nsec * 1e-9;
#endif
}

#define SLOTS (MAX_LENGTH + 2)

/* Phase 1 nodes between two checks of the clock */
#define CHECK_NODES (1u << 16)

/*
 * Phase 2 nodes of a call before its limit of phase 2 is raised: 1 of
 * 80 000 random cubes takes more than 2 million, none more than 2.3
 * million; the superflip takes 26 million. At 1 million, 11 did, and
 * their solutions got longer without being found sooner.
 */
#define PHASE2_BUDGET 2000000u

/* Seconds between two checks of the signals, which take the GIL */
#define SIGNAL_INTERVAL 0.05

/*
 * Nodes searched for shorter solutions once the first one is found, by
 * the search with the rotations and the inverse. The first solution
 * reaches G1 in the fewest moves, then takes up to 10 moves of phase 2:
 * 3 % of 4-move scrambles and 26 % of 8-move ones got a longer solution,
 * up to 9 moves longer. With this budget, none of 600 scrambles of 4, 6
 * or 8 moves does, 0.2 % of 10-move ones; a scrambled cube takes about
 * 1 ms more. Four times as many nodes cost 2 ms more and only help from
 * 12-move scrambles on.
 */
#define POLISH_BUDGET CHECK_NODES

/* What stops the searches of one call from outside */
typedef struct {
    double deadline;            /* 0 for no deadline */
    double next_signal_check;
    int (*interrupted)(void* context);  /* nonzero to stop, or NULL */
    void* context;
    unsigned nodes;             /* nodes since the last check */
    uint64_t checked_nodes;     /* nodes of the call up to the last check */
    uint64_t node_limit;        /* 0 for no limit */
    uint64_t phase2_nodes;      /* phase 2 nodes of the call */
    int stop;                   /* SEARCH_TIMEOUT, SEARCH_INTERRUPTED or
                                   SEARCH_POLISHED */
} Control;

/* What a call looks for */
typedef struct {
    int max_length;     /* no solution longer than this */
    int target_length;  /* the first solution this short ends the search */
    int max_phase2;     /* moves of phase 2 at most */
    int raised_phase2;  /* the same, once phase 2 took PHASE2_BUDGET */
    int orientations;   /* 1 for the cube alone, 6 with its rotations
                           and its inverse */
    unsigned polish_nodes;  /* nodes searched for shorter solutions once
                               the first one is found, or 0 */
} Goal;

/* State of one search, allocated per call: tables are only read */
typedef struct {
    int ax[SLOTS];  /* face of the move: U R F D L B */
    int po[SLOTS];  /* power of the move: 1, 2, 3 quarter turns */
    int flip[SLOTS];
    int twist[SLOTS];
    int slice[SLOTS];
    int parity[SLOTS];
    int URFtoDLF[SLOTS];
    int FRtoBR[SLOTS];
    int URtoUL[SLOTS];
    int UBtoDF[SLOTS];
    int URtoDF[SLOTS];
    int min_dist_phase1[SLOTS];
    int min_dist_phase2[SLOTS];
    int phase1_length;
    int max_phase2;
    int raised_phase2;
    Control* control;
} Search;

/*
 * True once the nodes of the call reach their limit, the deadline passed
 * or a signal asks to stop. The nodes are counted here, every CHECK_NODES
 * phase 1 nodes, and not in the search: their limit is reached a little
 * late, but on the same node on every machine.
 */
static int must_stop(Control* control) {
    double now;

    control->checked_nodes += control->nodes;
    control->nodes = 0;
    if (control->node_limit > 0
        && control->checked_nodes >= control->node_limit) {
        control->stop = SEARCH_POLISHED;
        return 1;
    }
    if (control->deadline == 0 && control->interrupted == NULL) {
        return 0;
    }
    now = monotonic_seconds();
    if (control->deadline > 0 && now > control->deadline) {
        control->stop = SEARCH_TIMEOUT;
        return 1;
    }
    if (control->interrupted != NULL && now >= control->next_signal_check) {
        control->next_signal_check = now + SIGNAL_INTERVAL;
        if (control->interrupted(control->context)) {
            control->stop = SEARCH_INTERRUPTED;
            return 1;
        }
    }
    return 0;
}

static inline int same_axis(int a, int b) {
    return a == b || a - 3 == b;
}

static int phase2_prune(const Search* s, int i) {
    int edges = get_prune(slice_URtoDF_parity_prune,
                          (N_SLICE2 * s->URtoDF[i] + s->FRtoBR[i]) * 2
                          + s->parity[i]);
    int corners = get_prune(slice_URFtoDLF_parity_prune,
                            (N_SLICE2 * s->URFtoDLF[i] + s->FRtoBR[i]) * 2
                            + s->parity[i]);
    return edges > corners ? edges : corners;
}

/* The nodes of one phase 2 search, added to those of the call */
static inline void count_phase2(Control* control, unsigned nodes) {
    control->nodes += nodes;
    control->phase2_nodes += nodes;
}

/*
 * Phase 2 from the end of a phase 1 of depth_phase1 moves: the total
 * length, or -1 when phase 2 needs more than the moves left.
 */
static int total_depth(Search* s, int depth_phase1, int max_length) {
    int max_phase2 = max_length - depth_phase1;
    int mv;

    if (s->control->phase2_nodes > PHASE2_BUDGET) {
        s->max_phase2 = s->raised_phase2;
    }
    if (max_phase2 > s->max_phase2) {
        max_phase2 = s->max_phase2;
    }

    for (int i = 0; i < depth_phase1; i++) {
        mv = 3 * s->ax[i] + s->po[i] - 1;
        s->URFtoDLF[i + 1] = URFtoDLF_move[s->URFtoDLF[i]][mv];
        s->FRtoBR[i + 1] = FRtoBR_move[s->FRtoBR[i]][mv];
        s->parity[i + 1] = PARITY_MOVE[s->parity[i]][mv];
    }
    int d1 = get_prune(slice_URFtoDLF_parity_prune,
                       (N_SLICE2 * s->URFtoDLF[depth_phase1]
                        + s->FRtoBR[depth_phase1]) * 2
                       + s->parity[depth_phase1]);
    if (d1 > max_phase2) {
        return -1;
    }

    for (int i = 0; i < depth_phase1; i++) {
        mv = 3 * s->ax[i] + s->po[i] - 1;
        s->URtoUL[i + 1] = URtoUL_move[s->URtoUL[i]][mv];
        s->UBtoDF[i + 1] = UBtoDF_move[s->UBtoDF[i]][mv];
    }
    int URtoUL = s->URtoUL[depth_phase1];
    int UBtoDF = s->UBtoDF[depth_phase1];
    if (URtoUL >= N_MERGE || UBtoDF >= N_MERGE
        || merge_table[URtoUL][UBtoDF] < 0) {
        return -1;  /* not in G1: unreachable for a verified cube */
    }
    s->URtoDF[depth_phase1] = merge_table[URtoUL][UBtoDF];

    int d2 = get_prune(slice_URtoDF_parity_prune,
                       (N_SLICE2 * s->URtoDF[depth_phase1]
                        + s->FRtoBR[depth_phase1]) * 2
                       + s->parity[depth_phase1]);
    if (d2 > max_phase2) {
        return -1;
    }

    s->min_dist_phase2[depth_phase1] = d1 > d2 ? d1 : d2;
    if (s->min_dist_phase2[depth_phase1] == 0) {
        return depth_phase1;
    }

    int depth_phase2 = 1;
    int n = depth_phase1;
    int busy = 0;
    unsigned nodes = 0;  /* counted here: through control, 17 % slower */
    s->po[depth_phase1] = 0;
    s->ax[depth_phase1] = 0;
    s->min_dist_phase2[n + 1] = 1;

    do {
        do {
            if (depth_phase1 + depth_phase2 - n > s->min_dist_phase2[n + 1]
                && !busy) {
                /* next move: the first one allowed after the current */
                if (s->ax[n] == 0 || s->ax[n] == 3) {
                    s->ax[++n] = 1;
                    s->po[n] = 2;
                } else {
                    s->ax[++n] = 0;
                    s->po[n] = 1;
                }
            } else if ((s->ax[n] == 0 || s->ax[n] == 3)
                           ? (++s->po[n] > 3)
                           : ((s->po[n] = s->po[n] + 2) > 3)) {
                do {
                    if (++s->ax[n] > 5) {
                        if (n == depth_phase1) {
                            if (depth_phase2 >= max_phase2) {
                                count_phase2(s->control, nodes);
                                return -1;
                            }
                            depth_phase2++;
                            s->ax[n] = 0;
                            s->po[n] = 1;
                            busy = 0;
                            break;
                        }
                        n--;
                        busy = 1;
                        break;
                    }
                    s->po[n] = (s->ax[n] == 0 || s->ax[n] == 3) ? 1 : 2;
                    busy = 0;
                } while (n != depth_phase1 && same_axis(s->ax[n - 1], s->ax[n]));
            } else {
                busy = 0;
            }
        } while (busy);

        nodes++;
        mv = 3 * s->ax[n] + s->po[n] - 1;
        s->URFtoDLF[n + 1] = URFtoDLF_move[s->URFtoDLF[n]][mv];
        s->FRtoBR[n + 1] = FRtoBR_move[s->FRtoBR[n]][mv];
        s->parity[n + 1] = PARITY_MOVE[s->parity[n]][mv];
        s->URtoDF[n + 1] = URtoDF_move[s->URtoDF[n]][mv];
        s->min_dist_phase2[n + 1] = phase2_prune(s, n + 1);
    } while (s->min_dist_phase2[n + 1] != 0);

    count_phase2(s->control, nodes);
    return depth_phase1 + depth_phase2;
}

/*
 * The phase 1 paths of exactly depth_phase1 moves, in the order of the
 * Java package, each followed by the shortest phase 2 that fits: the
 * length of the first solution of at most max_length moves,
 * SEARCH_NOT_FOUND once every path is tried, or the stop of the control.
 * The moves are left in ax and po, the length of phase 1 in
 * phase1_length. Searching the depths one after the other, from 1, gives
 * the solutions of the Java package.
 */
static int search_depth(Search* s, int depth_phase1, int max_length) {
    int n = 0;
    int busy = 0;
    int mv;
    int length;

    s->po[0] = 0;
    s->ax[0] = 0;
    /* no bound yet: the first move is tried before going deeper */
    s->min_dist_phase1[1] = MAX_LENGTH;

    for (;;) {
        do {
            if (depth_phase1 - n > s->min_dist_phase1[n + 1] && !busy) {
                /* next move: the first one allowed after the current */
                s->ax[n + 1] = (s->ax[n] == 0 || s->ax[n] == 3) ? 1 : 0;
                s->po[++n] = 1;
            } else if (++s->po[n] > 3) {
                do {
                    if (++s->ax[n] > 5) {
                        if (n == 0) {
                            return SEARCH_NOT_FOUND;
                        }
                        n--;
                        busy = 1;
                        break;
                    }
                    s->po[n] = 1;
                    busy = 0;
                } while (n != 0 && same_axis(s->ax[n - 1], s->ax[n]));
            } else {
                busy = 0;
            }
        } while (busy);

        if (++s->control->nodes >= CHECK_NODES && must_stop(s->control)) {
            return s->control->stop;
        }
        mv = 3 * s->ax[n] + s->po[n] - 1;
        s->flip[n + 1] = flip_move[s->flip[n]][mv];
        s->twist[n + 1] = twist_move[s->twist[n]][mv];
        s->slice[n + 1] = slice_move[s->slice[n]][mv];
        int by_flip = get_prune(slice_flip_prune,
                                N_SLICE1 * s->flip[n + 1] + s->slice[n + 1]);
        int by_twist = get_prune(slice_twist_prune,
                                 N_SLICE1 * s->twist[n + 1] + s->slice[n + 1]);
        int by_both = get_prune(twist_flip_prune,
                                N_FLIP * s->twist[n + 1] + s->flip[n + 1]);
        int dist = by_flip > by_twist ? by_flip : by_twist;
        s->min_dist_phase1[n + 1] = dist > by_both ? dist : by_both;

        if (s->min_dist_phase1[n + 1] == 0 && n >= depth_phase1 - 5) {
            /* in G1: any value above 5 keeps the search going deeper */
            s->min_dist_phase1[n + 1] = 10;
            if (n == depth_phase1 - 1
                && (length = total_depth(s, depth_phase1, max_length)) >= 0) {
                if (length == depth_phase1
                    || (s->ax[depth_phase1 - 1] != s->ax[depth_phase1]
                        && s->ax[depth_phase1 - 1] != s->ax[depth_phase1] + 3)) {
                    s->phase1_length = depth_phase1;
                    return length;
                }
            }
        }
    }
}

static void start_search(Search* s, const CubieCube* cube, const Goal* goal,
                         Control* control) {
    memset(s, 0, sizeof(*s));
    s->flip[0] = get_flip(cube);
    s->twist[0] = get_twist(cube);
    s->parity[0] = permutation_parity(cube->cp, 8);
    s->FRtoBR[0] = get_FRtoBR(cube);
    s->slice[0] = s->FRtoBR[0] / N_SLICE2;
    s->URFtoDLF[0] = get_URFtoDLF(cube);
    s->URtoUL[0] = get_three_edges(cube, UR);
    s->UBtoDF[0] = get_three_edges(cube, UB);
    s->max_phase2 = goal->max_phase2;
    s->raised_phase2 = goal->raised_phase2;
    s->control = control;
}

/*
 * S_URF3, the rotation of the whole cube by 120 degrees around the URF
 * corner: S^-1 C S is the cube C seen along another axis, and a turn of
 * face f of S^-1 C S is the turn of face ROTATED_FACE[f] of C.
 */
static const CubieCube S_URF3 = {
    {URF, DFR, DLF, UFL, UBR, DRB, DBL, ULB},
    {1, 2, 1, 2, 2, 1, 2, 1},
    {UF, FR, DF, FL, UB, BR, DB, BL, UR, DR, DL, UL},
    {1, 0, 1, 0, 1, 0, 1, 0, 1, 1, 1, 1},
};

static const int ROTATED_FACE[6] = {2, 0, 1, 5, 3, 4};  /* F U R B D L */

/* The cube to solve as one orientation searches it */
typedef struct {
    CubieCube cube;
    int rotations;  /* turns of S_URF3: 0, 1 or 2 */
    int inverse;    /* the inverse of the cube */
    Search search;
} Orientation;

static void orient(const CubieCube* cube, int rotations, int inverse,
                   CubieCube* oriented) {
    CubieCube inverse_rotation;

    if (inverse) {
        invert(cube, oriented);
    } else {
        *oriented = *cube;
    }
    invert(&S_URF3, &inverse_rotation);
    for (int r = 0; r < rotations; r++) {
        CubieCube turned = inverse_rotation;

        corner_multiply(&turned, oriented);
        edge_multiply(&turned, oriented);
        corner_multiply(&turned, &S_URF3);
        edge_multiply(&turned, &S_URF3);
        *oriented = turned;
    }
}

/* A found solution: its moves and the length of its phase 1 */
typedef struct {
    int length;
    int phase1_length;
    int ax[MAX_LENGTH];
    int po[MAX_LENGTH];
} Solution;

/*
 * The solution of an orientation, as moves of the cube to solve: faces
 * turned back, and for the inverse, the moves reversed and inverted, its
 * phase 2 coming first.
 */
static void keep(const Orientation* o, int length, Solution* solution) {
    const Search* s = &o->search;

    solution->length = length;
    solution->phase1_length = o->inverse
        ? length - s->phase1_length : s->phase1_length;
    for (int i = 0; i < length; i++) {
        int j = o->inverse ? length - 1 - i : i;
        int face = s->ax[j];

        for (int r = 0; r < o->rotations; r++) {
            face = ROTATED_FACE[face];
        }
        solution->ax[i] = face;
        solution->po[i] = o->inverse ? 4 - s->po[j] : s->po[j];
    }
}

/*
 * Solve a cube: the depths of phase 1 one after the other, each searched
 * in every orientation, until a solution of at most target_length moves
 * is found. Each solution lowers the bound of the next ones, so the
 * search ends on its own once no shorter solution can exist. With
 * polish_nodes, the first solution does not end the search: it goes on
 * for shorter ones until that many more nodes are searched. Returns the
 * length of the solution kept, SEARCH_NOT_FOUND, SEARCH_TIMEOUT when the
 * deadline passed before any solution, or SEARCH_INTERRUPTED.
 */
static int solve_cube(const CubieCube* cube, const Goal* goal,
                      Control* control, Solution* solution) {
    Orientation orientations[6];
    int count = 0;
    int bound = goal->max_length;
    int target = goal->target_length;
    int found = SEARCH_NOT_FOUND;

    if (memcmp(cube, &IDENTITY, sizeof(IDENTITY)) == 0) {
        solution->length = 0;
        solution->phase1_length = 0;
        return 0;
    }

    for (int k = 0; k < goal->orientations; k++) {
        Orientation* o = &orientations[count];
        int duplicate = 0;

        o->rotations = k % 3;
        o->inverse = k / 3;
        orient(cube, o->rotations, o->inverse, &o->cube);
        for (int i = 0; i < count; i++) {
            duplicate |= memcmp(&orientations[i].cube, &o->cube,
                                sizeof(CubieCube)) == 0;
        }
        if (!duplicate) {
            start_search(&o->search, &o->cube, goal, control);
            count++;
        }
    }

    for (int depth = 1; depth <= bound; depth++) {
        for (int i = 0; i < count && depth <= bound; i++) {
            for (;;) {
                int length = search_depth(&orientations[i].search, depth,
                                          bound);

                if (length == SEARCH_NOT_FOUND) {
                    break;
                }
                if (length == SEARCH_INTERRUPTED
                    || (length == SEARCH_TIMEOUT && found < 0)) {
                    return length;
                }
                if (length == SEARCH_TIMEOUT || length == SEARCH_POLISHED) {
                    return found;
                }
                keep(&orientations[i], length, solution);
                if (found < 0 && goal->polish_nodes > 0) {
                    control->node_limit = control->checked_nodes
                        + control->nodes + goal->polish_nodes;
                    target = 0;
                }
                found = length;
                bound = length - 1;
                if (length <= target || depth > bound) {
                    break;
                }
            }
            if (found >= 0 && found <= target) {
                return found;
            }
        }
    }
    return found;
}

/* ------------------------------------------------------------------ */
/* Python                                                              */
/* ------------------------------------------------------------------ */

static PyObject* raise_invalid(const char* cause, const char* side) {
    PyObject* args = Py_BuildValue("(sz)", cause, side);

    if (args != NULL) {
        PyErr_SetObject(PyExc_ValueError, args);
        Py_DECREF(args);
    }
    return NULL;
}

static PyObject* moves_to_string(const Solution* solution, int start,
                                 int end) {
    char text[MAX_LENGTH * 3 + 1];
    char* cursor = text;

    for (int i = start; i < end; i++) {
        if (i > start) {
            *cursor++ = ' ';
        }
        *cursor++ = FACE_NAMES[solution->ax[i]];
        if (solution->po[i] == 2) {
            *cursor++ = '2';
        } else if (solution->po[i] == 3) {
            *cursor++ = '\'';
        }
    }
    return PyUnicode_FromStringAndSize(text, cursor - text);
}

/*
 * Read and check a facelets string: VALID or the cause of the error, or
 * -1 with a Python exception set. The length is counted in characters,
 * and a non ASCII character is not a color.
 */
static int read_cube(PyObject* facelets, CubieCube* cube) {
    Py_ssize_t length;
    const char* text;
    Validity validity;

    if (PyUnicode_GET_LENGTH(facelets) != N_FACELETS) {
        return INVALID_LENGTH;
    }
    if (!PyUnicode_IS_ASCII(facelets)) {
        return INVALID_COLORS;
    }
    text = PyUnicode_AsUTF8AndSize(facelets, &length);
    if (text == NULL) {
        return -1;
    }
    validity = facelets_to_cubies(text, length, cube);
    return validity == VALID ? verify(cube) : validity;
}

/* Run the signal handlers, the GIL taken back for a moment */
static int signals_raised(void* context) {
    PyThreadState** thread = context;
    int raised;

    PyEval_RestoreThread(*thread);
    raised = PyErr_CheckSignals() < 0;
    *thread = PyEval_SaveThread();
    return raised;
}

static PyObject* twophase_solve(PyObject* self, PyObject* args) {
    PyObject* source;
    PyObject* destination;
    double time_budget;
    CubieCube source_cube;
    CubieCube destination_cube;
    CubieCube inverse;
    Solution solution;
    Goal goal;
    Control control = {0};
    PyThreadState* thread;
    double now;
    int validity;
    int length;

    if (!PyArg_ParseTuple(args, "UUidii:solve", &source, &destination,
                          &goal.max_length, &time_budget,
                          &goal.target_length, &goal.orientations)) {
        return NULL;
    }
    if (goal.max_length < 0 || goal.max_length > MAX_LENGTH) {
        PyErr_Format(PyExc_ValueError,
                     "max_length must be between 0 and %d", MAX_LENGTH);
        return NULL;
    }
    if (!(time_budget >= 0)) {
        PyErr_SetString(PyExc_ValueError,
                        "time_budget must be a positive number");
        return NULL;
    }
    if (goal.target_length < 0 || goal.target_length > MAX_LENGTH) {
        PyErr_Format(PyExc_ValueError,
                     "target_length must be between 0 and %d", MAX_LENGTH);
        return NULL;
    }
    if (goal.orientations != 1 && goal.orientations != 6) {
        PyErr_SetString(PyExc_ValueError, "orientations must be 1 or 6");
        return NULL;
    }

    validity = read_cube(source, &source_cube);
    if (validity < 0) {
        return NULL;
    }
    if (validity != VALID) {
        return raise_invalid(VALIDITY_NAMES[validity], "source");
    }
    validity = read_cube(destination, &destination_cube);
    if (validity < 0) {
        return NULL;
    }
    if (validity != VALID) {
        return raise_invalid(VALIDITY_NAMES[validity], "destination");
    }

    if (!tables_ready && build_tables() < 0) {
        return PyErr_NoMemory();
    }

    /* The cube to solve: the moves from source to destination solve it */
    invert(&destination_cube, &inverse);
    corner_multiply(&inverse, &source_cube);
    edge_multiply(&inverse, &source_cube);

    /*
     * The first solution keeps the phase 2 limit of the Java package,
     * raised after a while when the rotations and the inverse are
     * searched too; a search for shorter ones lifts it, so that it ends
     * on the shortest.
     */
    goal.max_phase2 = goal.target_length >= goal.max_length
        ? MAX_PHASE2 : MAX_LENGTH;
    goal.raised_phase2 = goal.orientations == 1
        || goal.max_phase2 > RAISED_PHASE2
        ? goal.max_phase2 : RAISED_PHASE2;
    /* The first solution of the classic search stays that of the Java
       package */
    goal.polish_nodes = goal.orientations == 6
        && goal.target_length >= goal.max_length ? POLISH_BUDGET : 0;
    now = monotonic_seconds();
    control.next_signal_check = now + SIGNAL_INTERVAL;
    if (time_budget > 0) {
        control.deadline = now + time_budget;  /* math.inf: no deadline */
    }
    control.interrupted = signals_raised;
    control.context = &thread;

    thread = PyEval_SaveThread();
    length = solve_cube(&inverse, &goal, &control, &solution);
    PyEval_RestoreThread(thread);

    if (length == SEARCH_INTERRUPTED) {
        return NULL;  /* the exception of the signal handler is set */
    }
    if (length < 0) {
        return raise_invalid(
            length == SEARCH_TIMEOUT ? "timeout" : "not-found", NULL);
    }

    PyObject* phase1 = moves_to_string(&solution, 0, solution.phase1_length);
    PyObject* phase2 = moves_to_string(&solution, solution.phase1_length,
                                       solution.length);
    PyObject* result = NULL;
    if (phase1 != NULL && phase2 != NULL) {
        result = PyTuple_Pack(2, phase1, phase2);
    }
    Py_XDECREF(phase1);
    Py_XDECREF(phase2);
    return result;
}

static PyMethodDef TwophaseMethods[] = {
    {"solve", twophase_solve, METH_VARARGS,
     "solve(source, destination, max_length, time_budget, target_length,\n"
     "      orientations)\n--\n\n"
     "Moves leading from the source facelets to the destination facelets,\n"
     "as a tuple of two parts.\n\n"
     "The search stops on the first solution of at most target_length\n"
     "moves, and never returns one longer than max_length. With a\n"
     "target_length below max_length, each solution found lowers the\n"
     "bound until none shorter can exist: the result is then the shortest\n"
     "solution. A time_budget above 0 stops the search after that many\n"
     "seconds, on the shortest solution found; math.inf sets no limit.\n"
     "A signal handler that raises, such as Ctrl-C, stops it too.\n\n"
     "With orientations 1, the cube alone is searched: the parts are the\n"
     "phases, and the first solution is the one of kociemba 1.2.1. With\n"
     "orientations 6, its rotations along the three axes and its inverse\n"
     "are searched together, for shorter solutions found sooner: the\n"
     "parts then only matter joined. There, a target_length of at least\n"
     "max_length returns the shortest solution found within a fixed\n"
     "budget of nodes after the first one, the same on every machine.\n\n"
     "Raises ValueError((cause, side)) on an invalid cube, where side is\n"
     "'source' or 'destination', or (cause, None) when no solution is\n"
     "found, cause being 'not-found' or 'timeout'."},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef twophasemodule = {
    PyModuleDef_HEAD_INIT,
    "twophase",
    "Two-phase solver of Herbert Kociemba for the 3x3x3 cube",
    -1,
    TwophaseMethods
};

PyMODINIT_FUNC PyInit_twophase(void) {
    return PyModule_Create(&twophasemodule);
}
