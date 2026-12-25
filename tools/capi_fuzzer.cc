// Fuzzes kahypar_partition (k=2) with random small/degenerate hypergraphs.
// usage: CApiFuzzer SEED NUM config/a.ini [config/b.ini ...]
#include <libkahypar.h>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>
#include <algorithm>
int main(int argc, char** argv) {
  if (argc < 4) {
    fprintf(stderr, "usage: %s SEED NUM CONF.ini...\n", argv[0]);
    return 2;
  }
  const unsigned seed = atoi(argv[1]);
  const int num = atoi(argv[2]);
  std::mt19937 rng(seed);
  auto rnd = [&](int lo, int hi) { return std::uniform_int_distribution<int>(lo, hi)(rng); };
  unsigned long long hash = 14695981039346656037ull;  // of all partitions: builds can be compared
  for (int t = 0; t < num; t++) {
    const char* conf = argv[3 + rnd(0, argc-4)];
    const int shape = rnd(0, 5);
    uint32_t nv = shape == 0 ? rnd(8, 12) : (shape == 1 ? rnd(8, 30) : rnd(8, 1500));
    uint32_t nn = shape == 2 ? 1 : rnd(1, std::max<int>(1, nv*2));
    std::vector<size_t> idx{0};
    std::vector<kahypar_hyperedge_id_t> pins;
    for (uint32_t e = 0; e < nn; e++) {
      int sz = rnd(0, 9) == 0 ? rnd(2, nv) : rnd(2, std::min<int>(nv, 6));
      if (rnd(0, 20) == 0) sz = 1;
      std::vector<uint32_t> p;
      while ((int)p.size() < sz) {
        uint32_t v = rnd(0, rnd(0, 3) == 0 ? std::max<int>(0, nv/10) : nv-1);
        if (std::find(p.begin(), p.end(), v) == p.end()) p.push_back(v);
      }
      for (auto v : p) pins.push_back(v);
      idx.push_back(pins.size());
    }
    std::vector<kahypar_hyperedge_weight_t> w(nn);
    for (auto& x : w) x = rnd(0, 3) == 0 ? rnd(1, 1000) : 1;
    const double imb = std::vector<double>{0.001, 0.01, 0.03, 0.1, 0.5, 1.0}[rnd(0, 5)];
    kahypar_context_t* ctx = kahypar_context_new();
    kahypar_supress_output(ctx, true);
    kahypar_configure_context_from_file(ctx, conf);
    kahypar_set_seed(ctx, 42);
    std::vector<kahypar_partition_id_t> part(nv, -1);
    kahypar_hyperedge_weight_t obj = 0;
    fprintf(stderr, "t %d seed %u conf %s nv %u nn %u pins %zu imb %g\n", t, seed, conf, nv, nn, pins.size(), imb);
    kahypar_partition(nv, nn, imb, 2, nullptr, w.data(), idx.data(), pins.data(), &obj, ctx, part.data());
    for (uint32_t v = 0; v < nv; v++) if (part[v] != 0 && part[v] != 1) {
      printf("BAD partition: test %d seed %u vertex %u part %d\n", t, seed, v, part[v]);
      return 1;
    }
    for (const int p : part) hash = (hash ^ (p + 1)) * 1099511628211ull;
    kahypar_hyperedge_weight_t cut = 0;
    for (uint32_t e = 0; e < nn; e++) {
      bool in[2] = {false, false};
      for (size_t i = idx[e]; i < idx[e+1]; i++) in[part[pins[i]]] = true;
      if (in[0] && in[1]) cut += w[e];
    }
    if (cut != obj) {
      printf("BAD objective: test %d seed %u reported %d real cut %d\n", t, seed, obj, cut);
      return 1;
    }
    kahypar_context_free(ctx);
  }
  printf("ok seed %u partitions %016llx\n", seed, hash);
  return 0;
}
