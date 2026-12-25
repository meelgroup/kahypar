// external_tools/mini_deps, also compiled against the real Boost by the CI: both must pass
#include <boost/dynamic_bitset.hpp>
#include <boost/program_options.hpp>
#include <boost/range/irange.hpp>
#include <boost/range/numeric.hpp>

#include <cstdint>
#include <cstdio>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace po = boost::program_options;

static int failed = 0;
#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); failed++; } } while (0)

struct Options {
  int i = 7;
  uint32_t u = 7;
  double d = 7;
  bool b = false;
  std::string s, notified;
  std::vector<int> v;
};

static std::string read(const std::string& ini, Options& o, bool required = false) {
  po::options_description all, a, b("B", 80);
  a.add_options()
    ("int,i", po::value<int>(&o.i)->value_name("<int>"), "x")
    ("uint", po::value<uint32_t>(&o.u), "x")
    ("double", po::value<double>(&o.d), "x")
    ("vec", po::value<std::vector<int> >(&o.v)->multitoken(), "x");
  auto* s = po::value<std::string>(&o.s)->notifier([&](const std::string& x) { o.notified += "s" + x; });
  if (required) { s->required(); }
  b.add_options()
    ("bool", po::value<bool>(&o.b), "x")
    ("a-str", po::value<std::string>()->notifier([&](const std::string& x) { o.notified += "a" + x; }), "x")
    ("str", s, "x");
  all.add(a).add(b);
  std::istringstream in(ini);
  try {
    po::variables_map vm;
    po::store(po::parse_config_file(in, all, true), vm);
    po::notify(vm);
  } catch (const po::error&) {
    return "error";
  }
  return "ok";
}

static void options() {
  Options o;
  CHECK(read("# comment\n\n str = one two # c\r\nint=-3\nuint=-1\ndouble=1e-3\nbool=TRUE\na-str=x\nunknown=5\nvec=1\nvec=2\n", o) == "ok");
  CHECK(o.i == -3 && o.u == 4294967295u && o.d == 0.001 && o.b);
  CHECK(o.s == "one two");
  CHECK(o.notified == "axsone two");
  CHECK(o.v == (std::vector<int>{ 1, 2 }));
  for (const char* bad : { "int=x", "int=3.5", "int=", "int=1 2", "int=2147483648", "uint=4294967296", "double=1x",
                           "bool=maybe", "int=1\nint=2", "no equals sign" }) {
    Options t;
    if (read(bad, t) != "error") { printf("accepted: %s\n", bad); failed++; }
  }
  for (const char* good : { "int=2147483647", "int=-2147483648", "int=+4", "bool=no", "bool=0", "bool=on", "bool=", "str=" }) {
    Options t;
    if (read(good, t) != "ok") { printf("rejected: %s\n", good); failed++; }
  }
  Options t;
  CHECK(read("int=1", t, true) == "error");
  CHECK(t.u == 7);
}

static void bitset() {
  std::mt19937 rng(1);
  for (int round = 0; round < 200; round++) {
    size_t n = rng() % 300;
    boost::dynamic_bitset<> b(n);
    std::vector<bool> ref(n);
    for (int op = 0; op < 100; op++) {
      const size_t i = n ? rng() % n : 0;
      const size_t len = n ? rng() % (n - i + 1) : 0;
      switch (rng() % 7) {
        case 0: { n = rng() % 300; const bool v = rng() % 2; b.resize(n, v); ref.resize(n, v); break; }
        case 1: b.reset(); ref.assign(n, false); break;
        case 2: if (rng() % 4 == 0) { b.set(); ref.assign(n, true); } break;
        case 3: if (n) { b.reset(i); ref[i] = false; } break;
        case 4: if (n) { b.reset(i, len); for (size_t k = i; k < i + len; k++) { ref[k] = false; } } break;
        case 5: if (n) { b[i] = true; ref[i] = true; } break;
        default: if (n) { b.set(i); ref[i] = true; }
      }
      CHECK(b.size() == n);
      for (size_t k = 0; k < n; k++) { if (b[k] != ref[k]) { CHECK(!"bits differ"); return; } }
    }
  }
}

int main() {
  options();
  bitset();
  std::vector<int> seen;
  for (const int x : boost::irange<int>(3, 6)) { seen.push_back(x); }
  CHECK(seen == (std::vector<int>{ 3, 4, 5 }));
  CHECK(boost::accumulate(seen, 1) == 13);
  if (!failed) { printf("ok\n"); }
  return failed != 0;
}
