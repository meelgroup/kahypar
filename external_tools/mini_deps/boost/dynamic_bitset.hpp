#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace boost {
template <typename Block = uint64_t>
class dynamic_bitset {
  static constexpr size_t W = 64;
  std::vector<uint64_t> _b;
  size_t _n = 0;

 public:
  class reference {
    uint64_t& _w;
    uint64_t _m;

   public:
    reference(uint64_t& w, uint64_t m) : _w(w), _m(m) { }
    operator bool () const { return _w & _m; }
    reference& operator= (bool v) { if (v) { _w |= _m; } else { _w &= ~_m; } return *this; }
  };

  dynamic_bitset() = default;
  explicit dynamic_bitset(size_t n) : _b((n + W - 1) / W), _n(n) { }
  size_t size() const { return _n; }
  void reserve(size_t n) { _b.reserve((n + W - 1) / W); }
  void resize(size_t n, bool v = false) {
    const size_t old = _n;
    _b.resize((n + W - 1) / W);
    _n = n;
    if (n % W) { _b.back() &= (uint64_t(1) << (n % W)) - 1; }
    if (v) { for (size_t i = old; i < n; ++i) { set(i); } }
  }
  bool test(size_t i) const { return (_b[i / W] >> (i % W)) & 1; }
  bool operator[] (size_t i) const { return test(i); }
  reference operator[] (size_t i) { return reference(_b[i / W], uint64_t(1) << (i % W)); }
  dynamic_bitset& set(size_t i, bool v = true) { (*this)[i] = v; return *this; }
  dynamic_bitset& set() { std::fill(_b.begin(), _b.end(), ~uint64_t(0)); resize(_n); return *this; }
  dynamic_bitset& reset(size_t i) { return set(i, false); }
  dynamic_bitset& reset(size_t pos, size_t len) {
    const size_t end = pos + len;
    while (pos < end) {
      const size_t bits = std::min(W - pos % W, end - pos);
      _b[pos / W] &= ~((~uint64_t(0) >> (W - bits)) << (pos % W));
      pos += bits;
    }
    return *this;
  }
  dynamic_bitset& reset() { std::fill(_b.begin(), _b.end(), 0); return *this; }
};
}  // namespace boost
