#pragma once

// Only what reading an ini file needs: no command line, no help text.

#include <algorithm>
#include <functional>
#include <istream>
#include <limits>
#include <locale>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

namespace boost {
namespace program_options {
class error : public std::logic_error {
 public:
  using std::logic_error::logic_error;
};

namespace detail {
inline std::string trim(const std::string& s) {
  const char* ws = " \t\r\n";
  const size_t b = s.find_first_not_of(ws);
  return b == std::string::npos ? "" : s.substr(b, s.find_last_not_of(ws) - b + 1);
}

template <typename T>
bool convert(const std::string& s, T& out) {
  if constexpr (std::is_same_v<T, std::string>) {
    out = s;
    return true;
  } else if constexpr (std::is_same_v<T, bool>) {
    std::string l(s);
    for (char& c : l) { if (c >= 'A' && c <= 'Z') { c += 'a' - 'A'; } }
    out = l.empty() || l == "on" || l == "yes" || l == "1" || l == "true";
    return out || l == "off" || l == "no" || l == "0" || l == "false";
  } else {
    if (s.empty() || detail::trim(s) != s) { return false; }
    if constexpr (std::is_integral_v<T>) {
      const bool neg = s[0] == '-';
      const size_t start = neg || s[0] == '+';
      if (start == s.size()) { return false; }
      const unsigned long long max = static_cast<unsigned long long>(std::numeric_limits<T>::max())
                                     + (neg && std::is_signed_v<T>);
      unsigned long long v = 0;
      for (size_t i = start; i < s.size(); ++i) {
        if (s[i] < '0' || s[i] > '9') { return false; }
        const unsigned d = s[i] - '0';
        if (v > (max - d) / 10) { return false; }
        v = v * 10 + d;
      }
      // like lexical_cast, -1 is the largest value of an unsigned type
      out = static_cast<T>(neg ? 0 - v : v);
      return true;
    } else {
      std::istringstream ss(s);
      ss.imbue(std::locale::classic());
      ss >> out;
      return !ss.fail() && ss.peek() == std::istringstream::traits_type::eof();
    }
  }
}
}  // namespace detail

class value_semantic {
 public:
  virtual ~value_semantic() = default;
  virtual void parse(const std::string& name, const std::string& s) = 0;
  virtual void notify() const = 0;
  bool is_required = false;
};

template <typename T>
class typed_value : public value_semantic {
  T* _store_to;
  T _v { };
  bool _set = false;
  std::function<void(const T&)> _notifier;

  template <typename E>
  static bool add(const std::string& s, std::vector<E>& out) {
    E e;
    if (!detail::convert(s, e)) { return false; }
    out.push_back(e);
    return true;
  }
  template <typename E>
  static bool add(const std::string& s, E& out) { return detail::convert(s, out); }
  template <typename E>
  static constexpr bool is_vector(const std::vector<E>*) { return true; }
  static constexpr bool is_vector(const void*) { return false; }

 public:
  explicit typed_value(T* store_to) : _store_to(store_to) { }
  typed_value* value_name(const std::string&) { return this; }
  typed_value* multitoken() { return this; }
  typed_value* required() { is_required = true; return this; }
  typed_value* notifier(std::function<void(const T&)> f) { _notifier = std::move(f); return this; }

  void parse(const std::string& name, const std::string& s) override {
    if (_set && !is_vector(static_cast<const T*>(nullptr))) {
      throw error("option '" + name + "' cannot be specified more than once");
    }
    if (!add(s, _v)) { throw error("the argument ('" + s + "') for option '" + name + "' is invalid"); }
    _set = true;
  }
  void notify() const override {
    if (_store_to) { *_store_to = _v; }
    if (_notifier) { _notifier(_v); }
  }
};

template <typename T>
typed_value<T>* value(T* store_to = nullptr) { return new typed_value<T>(store_to); }

using semantic_map = std::map<std::string, std::shared_ptr<value_semantic> >;

class options_description {
  semantic_map _opts;

 public:
  class adder {
    semantic_map& _opts;

   public:
    explicit adder(semantic_map& opts) : _opts(opts) { }
    adder& operator() (const char* name, value_semantic* s, const char* = nullptr) {
      const std::string n(name);
      _opts[n.substr(0, n.find(','))].reset(s);
      return *this;
    }
    adder& operator() (const char*, const char*) { return *this; }  // a flag: not in ini files
  };

  options_description() = default;
  explicit options_description(const std::string&, unsigned = 0) { }
  adder add_options() { return adder(_opts); }
  options_description& add(const options_description& o) {
    _opts.insert(o._opts.begin(), o._opts.end());
    return *this;
  }
  const semantic_map& options() const { return _opts; }
};

struct parsed_options {
  semantic_map registered;
  std::vector<std::pair<std::string, std::string> > values;
};

template <typename Char>
parsed_options parse_config_file(std::basic_istream<Char>& in, const options_description& desc,
                                 bool allow_unregistered = false) {
  parsed_options ret { desc.options(), { } };
  std::string line, section;
  while (std::getline(in, line)) {
    line = detail::trim(line.substr(0, line.find('#')));
    if (line.empty()) { continue; }
    if (line.front() == '[' && line.back() == ']') {
      section = line.substr(1, line.size() - 2);
      if (!section.empty() && section.back() != '.') { section += '.'; }
      continue;
    }
    const size_t eq = line.find('=');
    if (eq == std::string::npos) { throw error("the options configuration file contains an invalid line '" + line + "'"); }
    const std::string name = section + detail::trim(line.substr(0, eq));
    if (ret.registered.count(name)) {
      ret.values.emplace_back(name, detail::trim(line.substr(eq + 1)));
    } else if (!allow_unregistered) {
      throw error("unrecognised option '" + name + "'");
    }
  }
  return ret;
}

class variables_map {
 public:
  semantic_map registered;
  std::set<std::string> given;
};

inline void store(const parsed_options& p, variables_map& vm) {
  vm.registered = p.registered;
  for (const auto& v : p.values) {
    vm.registered.at(v.first)->parse(v.first, v.second);
    vm.given.insert(v.first);
  }
}

// In the order of the names, as Boost: notifiers may depend on each other
inline void notify(variables_map& vm) {
  for (const auto& o : vm.registered) {
    if (o.second->is_required && !vm.given.count(o.first)) {
      throw error("the option '" + o.first + "' is required but missing");
    }
  }
  for (const auto& name : vm.given) { vm.registered.at(name)->notify(); }
}
}  // namespace program_options
}  // namespace boost
