#pragma once

#include <cstddef>
#include <iterator>

namespace boost {
template <typename T>
class integer_range {
  T _begin, _end;

 public:
  class iterator {
    T _v;

   public:
    using iterator_category = std::input_iterator_tag;
    using value_type = T;
    using difference_type = std::ptrdiff_t;
    using pointer = const T*;
    using reference = T;
    explicit iterator(T v) : _v(v) { }
    T operator* () const { return _v; }
    iterator& operator++ () { ++_v; return *this; }
    bool operator== (const iterator& o) const { return _v == o._v; }
    bool operator!= (const iterator& o) const { return !(_v == o._v); }
  };
  integer_range(T b, T e) : _begin(b), _end(e) { }
  iterator begin() const { return iterator(_begin); }
  iterator end() const { return iterator(_end); }
};

template <typename T>
integer_range<T> irange(T b, T e) { return integer_range<T>(b, e); }
}  // namespace boost
