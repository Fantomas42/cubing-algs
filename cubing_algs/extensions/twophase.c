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
 * same solution.
 *
 * The tables (about 4.3 MB) are computed in memory on the first call,
 * while the GIL is held, then only read: the search itself runs with the
 * GIL released, on a state allocated per call.
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>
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
    MAX_LENGTH = 30,
};

enum { URF, UFL, ULB, UBR, DFR, DLF, DBL, DRB };
enum { UR, UF, UL, UB, DR, DF, DL, DB, FR, FL, BL, BR };
enum { COLOR_U, COLOR_R, COLOR_F, COLOR_D, COLOR_L, COLOR_B };

/* Results of a search, and causes of the errors raised to Python */
enum {
    SEARCH_NOT_FOUND = -1,
    SEARCH_TIMEOUT = -2,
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

/* URtoDF from URtoUL and UBtoDF, or -1 when the two collide */
static int merge_URtoDF(int URtoUL, int UBtoDF) {
    CubieCube a = IDENTITY;
    CubieCube b = IDENTITY;

    set_three_edges(&a, URtoUL, UR);
    set_three_edges(&b, UBtoDF, UB);
    for (int i = 0; i < 8; i++) {
        if (a.ep[i] != BR) {
            if (b.ep[i] != BR) {
                return -1;
            }
            b.ep[i] = a.ep[i];
        }
    }
    return get_URtoDF(&b);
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

/* Distances packed on 4 bits, two per byte */
static uint8_t slice_URFtoDLF_parity_prune[N_SLICE2 * N_URFtoDLF * N_PARITY / 2];
static uint8_t slice_URtoDF_parity_prune[N_SLICE2 * N_URtoDF * N_PARITY / 2];
static uint8_t slice_twist_prune[N_SLICE1 * N_TWIST / 2 + 1];
static uint8_t slice_flip_prune[N_SLICE1 * N_FLIP / 2];

static const int8_t PARITY_MOVE[2][N_MOVE] = {
    {1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1},
    {0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0},
};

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
 * entries below limit are kept, the others are 0: the six U and D edges
 * leave G1 by a phase 1 move, and URtoDF is only read in phase 2.
 */
static void build_move_table(uint16_t* table, int size, Getter get,
                             Setter set, Multiply multiply, int limit) {
    CubieCube cube = IDENTITY;

    for (int i = 0; i < size; i++) {
        set(&cube, i);
        for (int face = 0; face < 6; face++) {
            for (int power = 0; power < 3; power++) {
                multiply(&cube, &FACE_TURNS[face]);
                int value = get(&cube);
                table[i * N_MOVE + 3 * face + power] = (uint16_t)(value < limit ? value : 0);
            }
            /* the fourth quarter turn restores the cube */
            multiply(&cube, &FACE_TURNS[face]);
        }
    }
}

static int is_phase2_move(int move) {
    /* G1 is generated by U, D and the half turns of R, F, L, B */
    switch (move) {
    case 3: case 5: case 6: case 8: case 12: case 14: case 15: case 17:
        return 0;
    default:
        return 1;
    }
}

/* Phase 2 pruning: (24 * coordinate + slice) * 2 + parity */
static void build_phase2_prune(uint8_t* table, const uint16_t* move,
                               int size) {
    int total = N_SLICE2 * size * N_PARITY;
    int done = 1;

    memset(table, 0xff, (size_t)total / 2);
    set_prune(table, 0, 0);
    for (int depth = 0; done != total; depth++) {
        for (int i = 0; i < total; i++) {
            if (get_prune(table, i) != depth) {
                continue;
            }
            int parity = i % 2;
            int coordinate = (i / 2) / N_SLICE2;
            int slice = (i / 2) % N_SLICE2;
            for (int j = 0; j < N_MOVE; j++) {
                if (!is_phase2_move(j)) {
                    continue;
                }
                int next = (N_SLICE2 * move[coordinate * N_MOVE + j]
                            + FRtoBR_move[slice][j]) * 2
                           + PARITY_MOVE[parity][j];
                if (get_prune(table, next) == 0x0f) {
                    set_prune(table, next, depth + 1);
                    done++;
                }
            }
        }
    }
}

/* Phase 1 pruning: 495 * coordinate + slice position */
static void build_phase1_prune(uint8_t* table, size_t bytes,
                               const uint16_t* move, int size) {
    int total = N_SLICE1 * size;
    int done = 1;

    memset(table, 0xff, bytes);
    set_prune(table, 0, 0);
    for (int depth = 0; done != total; depth++) {
        for (int i = 0; i < total; i++) {
            if (get_prune(table, i) != depth) {
                continue;
            }
            int coordinate = i / N_SLICE1;
            int slice = i % N_SLICE1;
            for (int j = 0; j < N_MOVE; j++) {
                int next = N_SLICE1 * move[coordinate * N_MOVE + j]
                           + FRtoBR_move[slice * 24][j] / 24;
                if (get_prune(table, next) == 0x0f) {
                    set_prune(table, next, depth + 1);
                    done++;
                }
            }
        }
    }
}

static void build_tables(void) {
    build_move_table(&twist_move[0][0], N_TWIST, get_twist, set_twist,
                     corner_multiply, N_TWIST);
    build_move_table(&flip_move[0][0], N_FLIP, get_flip, set_flip,
                     edge_multiply, N_FLIP);
    build_move_table(&FRtoBR_move[0][0], N_FRtoBR, get_FRtoBR, set_FRtoBR,
                     edge_multiply, N_FRtoBR);
    build_move_table(&URFtoDLF_move[0][0], N_URFtoDLF, get_URFtoDLF,
                     set_URFtoDLF, corner_multiply, N_URFtoDLF);
    build_move_table(&URtoDF_move[0][0], N_URtoDF, get_URtoDF, set_URtoDF,
                     edge_multiply, N_URtoDF);
    build_move_table(&URtoUL_move[0][0], N_URtoUL, get_URtoUL, set_URtoUL,
                     edge_multiply, N_URtoUL);
    build_move_table(&UBtoDF_move[0][0], N_UBtoDF, get_UBtoDF, set_UBtoDF,
                     edge_multiply, N_UBtoDF);

    for (int i = 0; i < N_MERGE; i++) {
        for (int j = 0; j < N_MERGE; j++) {
            merge_table[i][j] = (int16_t)merge_URtoDF(i, j);
        }
    }

    build_phase2_prune(slice_URFtoDLF_parity_prune, &URFtoDLF_move[0][0],
                       N_URFtoDLF);
    build_phase2_prune(slice_URtoDF_parity_prune, &URtoDF_move[0][0],
                       N_URtoDF);
    build_phase1_prune(slice_twist_prune, sizeof(slice_twist_prune),
                       &twist_move[0][0], N_TWIST);
    build_phase1_prune(slice_flip_prune, sizeof(slice_flip_prune),
                       &flip_move[0][0], N_FLIP);

    tables_ready = 1;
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
    double deadline;  /* 0 for no deadline */
} Search;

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

/*
 * Phase 2 from the end of a phase 1 of depth_phase1 moves: the total
 * length, or -1 when phase 2 needs more than the moves left.
 */
static int total_depth(Search* s, int depth_phase1, int max_length) {
    int max_phase2 = max_length - depth_phase1;
    int mv;

    if (max_phase2 > MAX_PHASE2) {
        max_phase2 = MAX_PHASE2;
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

        mv = 3 * s->ax[n] + s->po[n] - 1;
        s->URFtoDLF[n + 1] = URFtoDLF_move[s->URFtoDLF[n]][mv];
        s->FRtoBR[n + 1] = FRtoBR_move[s->FRtoBR[n]][mv];
        s->parity[n + 1] = PARITY_MOVE[s->parity[n]][mv];
        s->URtoDF[n + 1] = URtoDF_move[s->URtoDF[n]][mv];
        s->min_dist_phase2[n + 1] = phase2_prune(s, n + 1);
    } while (s->min_dist_phase2[n + 1] != 0);

    return depth_phase1 + depth_phase2;
}

/*
 * Two-phase search of at most max_length moves from the coordinates in
 * slot 0: the length found, SEARCH_NOT_FOUND or SEARCH_TIMEOUT. The moves
 * are left in ax and po, the length of phase 1 in phase1_length.
 */
static int search(Search* s, int max_length) {
    int n = 0;
    int busy = 0;
    int depth_phase1 = 1;
    int mv;
    int length;

    s->po[0] = 0;
    s->ax[0] = 0;
    s->min_dist_phase1[1] = 1;

    for (;;) {
        do {
            if (depth_phase1 - n > s->min_dist_phase1[n + 1] && !busy) {
                /* next move: the first one allowed after the current */
                s->ax[n + 1] = (s->ax[n] == 0 || s->ax[n] == 3) ? 1 : 0;
                s->po[++n] = 1;
            } else if (++s->po[n] > 3) {
                do {
                    if (++s->ax[n] > 5) {
                        if (s->deadline > 0
                            && monotonic_seconds() > s->deadline) {
                            return SEARCH_TIMEOUT;
                        }
                        if (n == 0) {
                            if (depth_phase1 >= max_length) {
                                return SEARCH_NOT_FOUND;
                            }
                            depth_phase1++;
                            s->ax[n] = 0;
                            s->po[n] = 1;
                            busy = 0;
                            break;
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

        mv = 3 * s->ax[n] + s->po[n] - 1;
        s->flip[n + 1] = flip_move[s->flip[n]][mv];
        s->twist[n + 1] = twist_move[s->twist[n]][mv];
        s->slice[n + 1] = FRtoBR_move[s->slice[n] * 24][mv] / 24;
        int by_flip = get_prune(slice_flip_prune,
                                N_SLICE1 * s->flip[n + 1] + s->slice[n + 1]);
        int by_twist = get_prune(slice_twist_prune,
                                 N_SLICE1 * s->twist[n + 1] + s->slice[n + 1]);
        s->min_dist_phase1[n + 1] = by_flip > by_twist ? by_flip : by_twist;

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

static void start_search(Search* s, const CubieCube* cube, double deadline) {
    memset(s, 0, sizeof(*s));
    s->flip[0] = get_flip(cube);
    s->twist[0] = get_twist(cube);
    s->parity[0] = permutation_parity(cube->cp, 8);
    s->FRtoBR[0] = get_FRtoBR(cube);
    s->slice[0] = s->FRtoBR[0] / 24;
    s->URFtoDLF[0] = get_URFtoDLF(cube);
    s->URtoUL[0] = get_three_edges(cube, UR);
    s->UBtoDF[0] = get_three_edges(cube, UB);
    s->deadline = deadline;
}

/* A found solution: its moves and the length of its phase 1 */
typedef struct {
    int length;
    int phase1_length;
    int ax[MAX_LENGTH];
    int po[MAX_LENGTH];
} Solution;

static void keep(const Search* s, int length, Solution* solution) {
    solution->length = length;
    solution->phase1_length = s->phase1_length;
    memcpy(solution->ax, s->ax, sizeof(int) * (size_t)length);
    memcpy(solution->po, s->po, sizeof(int) * (size_t)length);
}

/*
 * Solve a cube: the first solution of at most max_length moves, or with
 * a time budget, the shortest one found before the budget runs out.
 */
static int solve_cube(const CubieCube* cube, int max_length,
                      double time_budget, Solution* solution) {
    Search s;
    double deadline = 0;
    int length;

    if (memcmp(cube, &IDENTITY, sizeof(IDENTITY)) == 0) {
        solution->length = 0;
        solution->phase1_length = 0;
        return 0;
    }
    if (time_budget > 0) {
        deadline = monotonic_seconds() + time_budget;
    }

    start_search(&s, cube, deadline);
    length = search(&s, max_length);
    if (length < 0) {
        return length;
    }
    keep(&s, length, solution);

    while (deadline > 0 && solution->length > 1) {
        start_search(&s, cube, deadline);
        length = search(&s, solution->length - 1);
        if (length < 0) {
            break;
        }
        keep(&s, length, solution);
    }
    return solution->length;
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

static PyObject* twophase_solve(PyObject* self, PyObject* args) {
    PyObject* source;
    PyObject* destination;
    int max_length;
    double time_budget;
    CubieCube source_cube;
    CubieCube destination_cube;
    CubieCube inverse;
    Solution solution;
    int validity;
    int length;

    if (!PyArg_ParseTuple(args, "UUid:solve", &source, &destination,
                          &max_length, &time_budget)) {
        return NULL;
    }
    if (max_length < 0 || max_length > MAX_LENGTH) {
        PyErr_Format(PyExc_ValueError,
                     "max_length must be between 0 and %d", MAX_LENGTH);
        return NULL;
    }
    if (!(time_budget >= 0)) {
        PyErr_SetString(PyExc_ValueError,
                        "time_budget must be a positive number");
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

    if (!tables_ready) {
        build_tables();
    }

    /* The cube to solve: the moves from source to destination solve it */
    invert(&destination_cube, &inverse);
    corner_multiply(&inverse, &source_cube);
    edge_multiply(&inverse, &source_cube);

    Py_BEGIN_ALLOW_THREADS
    length = solve_cube(&inverse, max_length, time_budget, &solution);
    Py_END_ALLOW_THREADS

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
     "solve(source, destination, max_length, time_budget)\n--\n\n"
     "Moves leading from the source facelets to the destination facelets,\n"
     "as a tuple of the phase 1 and phase 2 moves.\n\n"
     "With a time_budget of 0, the first solution of at most max_length\n"
     "moves; otherwise the shortest one found within time_budget seconds.\n"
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
