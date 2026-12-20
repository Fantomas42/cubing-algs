/**
 * What stops a search from outside, common to the solvers: a limit of
 * nodes, a deadline, or a signal such as Ctrl-C.
 *
 * A search runs between start_control and end_control, with the GIL
 * released. It counts its nodes in `nodes`, calls must_stop every few
 * thousands of them, and returns `stop` when that is true.
 */

#ifndef CUBING_ALGS_SEARCH_CONTROL_H
#define CUBING_ALGS_SEARCH_CONTROL_H

#include <Python.h>
#include <stdint.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif

/* Results of a search that gives no length; -5 and below are free */
enum {
    SEARCH_NOT_FOUND = -1,
    SEARCH_TIMEOUT = -2,
    SEARCH_INTERRUPTED = -3,  /* the exception of the handler is set */
    SEARCH_NODE_LIMIT = -4,
};

/* Seconds between two checks of the signals, which take the GIL */
#define SIGNAL_INTERVAL 0.05

typedef struct {
    double deadline;            /* 0 for no deadline */
    double next_signal_check;
    PyThreadState* thread;
    unsigned nodes;             /* nodes since the last check */
    uint64_t checked_nodes;     /* nodes of the call up to the last check */
    uint64_t node_limit;        /* 0 for no limit */
    int stop;                   /* why the search stops */
} Control;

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

/* Start a search, a time_budget of 0 or math.inf setting no deadline */
static void start_control(Control* control, double time_budget,
                          uint64_t node_limit) {
    double now = monotonic_seconds();

    *control = (Control){0};
    control->next_signal_check = now + SIGNAL_INTERVAL;
    if (time_budget > 0) {
        control->deadline = now + time_budget;
    }
    control->node_limit = node_limit;
    control->thread = PyEval_SaveThread();
}

static void end_control(Control* control) {
    PyEval_RestoreThread(control->thread);
}

/* Run the signal handlers, the GIL taken back for a moment */
static int signals_raised(Control* control) {
    int raised;

    PyEval_RestoreThread(control->thread);
    raised = PyErr_CheckSignals() < 0;
    control->thread = PyEval_SaveThread();
    return raised;
}

/*
 * True once the nodes of the call reach their limit, the deadline passed
 * or a signal asks to stop. The limit of nodes is reached a little late,
 * but on the same node on every machine.
 */
static int must_stop(Control* control) {
    double now;

    control->checked_nodes += control->nodes;
    control->nodes = 0;
    if (control->node_limit > 0
        && control->checked_nodes >= control->node_limit) {
        control->stop = SEARCH_NODE_LIMIT;
        return 1;
    }
    now = monotonic_seconds();
    if (control->deadline > 0 && now > control->deadline) {
        control->stop = SEARCH_TIMEOUT;
        return 1;
    }
    if (now >= control->next_signal_check) {
        control->next_signal_check = now + SIGNAL_INTERVAL;
        if (signals_raised(control)) {
            control->stop = SEARCH_INTERRUPTED;
            return 1;
        }
    }
    return 0;
}

#endif
