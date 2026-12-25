#pragma once

#include <numeric>
#include <utility>

namespace boost {
template <typename Range, typename T>
T accumulate(const Range& r, T init) { return std::accumulate(r.begin(), r.end(), std::move(init)); }
}  // namespace boost
