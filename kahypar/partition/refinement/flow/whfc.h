#pragma once

// WHFC's asserts and its #ifndef NDEBUG verify*() passes cost far more than the rest of the
// Debug checks together, so they only run with KAHYPAR_SLOW_DEBUG. All WHFC includes must go
// through this header: NDEBUG has to be set when WHFC is first parsed.
#include "kahypar-resources/macros.h"

#if !defined(NDEBUG) && !defined(KAHYPAR_SLOW_DEBUG)
#define KAHYPAR_WHFC_NDEBUG
#define NDEBUG
#endif
#include <cassert>

#include <WHFC/algorithm/dinic.h>
#include <WHFC/algorithm/hyperflowcutter.h>
#include <WHFC/datastructure/flow_hypergraph.h>
#include <WHFC/datastructure/flow_hypergraph_builder.h>
#include <WHFC/datastructure/node_border.h>
#include <WHFC/datastructure/queue.h>
#include <WHFC/io/hmetis_io.h>
#include <WHFC/io/whfc_io.h>

#ifdef KAHYPAR_WHFC_NDEBUG
#undef KAHYPAR_WHFC_NDEBUG
#undef NDEBUG
#undef assert
#include <cassert>
#endif
