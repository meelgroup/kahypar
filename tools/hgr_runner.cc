// Runs an hMetis file through the C API, for tools/cnf_fuzz/fuzz.py.
// usage: HgrRunner CONF.ini HGR K EPS SEED OUT [fixed=F] [blockweights=w0,w1,..] [improve=PART:ITERS] [api=array|object]
#include <libkahypar.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

static std::vector<kahypar_partition_id_t> read_ids(const std::string& fname, size_t n) {
  std::ifstream f(fname);
  if (!f) { std::cerr << "cannot open " << fname << std::endl; exit(2); }
  std::vector<kahypar_partition_id_t> v;
  long x;
  while (f >> x) v.push_back(static_cast<kahypar_partition_id_t>(x));
  if (v.size() != n) { std::cerr << fname << " has " << v.size() << " entries, need " << n << std::endl; exit(2); }
  return v;
}

int main(int argc, char** argv) {
  if (argc < 7) {
    std::cerr << "usage: " << argv[0] << " CONF.ini HGR K EPS SEED OUT [fixed=F] [blockweights=w0,w1,..]"
              << " [improve=PART:ITERS] [api=array|object]" << std::endl;
    return 2;
  }
  const char* conf = argv[1];
  const char* hgr = argv[2];
  const kahypar_partition_id_t k = atoi(argv[3]);
  const double eps = atof(argv[4]);
  const int seed = atoi(argv[5]);
  const char* out = argv[6];
  std::string fixed_fname, improve_fname, api = "array";
  size_t improve_iters = 0;
  std::vector<kahypar_hypernode_weight_t> block_weights;
  for (int i = 7; i < argc; i++) {
    std::string a = argv[i];
    if (a.rfind("fixed=", 0) == 0) fixed_fname = a.substr(6);
    else if (a.rfind("api=", 0) == 0) api = a.substr(4);
    else if (a.rfind("improve=", 0) == 0) {
      const auto c = a.find(':');
      improve_fname = a.substr(8, c-8);
      improve_iters = std::stoul(a.substr(c+1));
    } else if (a.rfind("blockweights=", 0) == 0) {
      std::stringstream ss(a.substr(13));
      std::string w;
      while (std::getline(ss, w, ',')) block_weights.push_back(std::stoi(w));
    } else { std::cerr << "unknown arg " << a << std::endl; return 2; }
  }

  kahypar_hypernode_id_t nv = 0;
  kahypar_hyperedge_id_t ne = 0;
  size_t* idx = nullptr;
  kahypar_hyperedge_id_t* pins = nullptr;
  kahypar_hyperedge_weight_t* ew = nullptr;
  kahypar_hypernode_weight_t* vw = nullptr;
  kahypar_read_hypergraph_from_file(hgr, &nv, &ne, &idx, &pins, &ew, &vw);

  kahypar_context_t* ctx = kahypar_context_new();
  kahypar_configure_context_from_file(ctx, conf);
  kahypar_set_seed(ctx, seed);
  kahypar_supress_output(ctx, true);
  if (!block_weights.empty()) {
    if ((kahypar_partition_id_t)block_weights.size() != k) { std::cerr << "need k block weights" << std::endl; return 2; }
    kahypar_set_custom_target_block_weights(k, block_weights.data(), ctx);
  }

  std::vector<kahypar_partition_id_t> part(nv, -1);
  kahypar_hyperedge_weight_t obj = 0;
  if (!improve_fname.empty()) {
    const auto in = read_ids(improve_fname, nv);
    kahypar_improve_partition(nv, ne, eps, k, vw, ew, idx, pins, in.data(), improve_iters, &obj, ctx, part.data());
  } else if (api == "object" || !fixed_fname.empty()) {
    kahypar_hypergraph_t* hg = kahypar_create_hypergraph(k, nv, ne, idx, pins, ew, vw);
    std::vector<kahypar_partition_id_t> fixed;
    if (!fixed_fname.empty()) {
      fixed = read_ids(fixed_fname, nv);
      kahypar_set_fixed_vertices(hg, fixed.data());
    }
    kahypar_partition_hypergraph(hg, k, eps, &obj, ctx, part.data());
    kahypar_hypergraph_free(hg);
  } else {
    kahypar_partition(nv, ne, eps, k, vw, ew, idx, pins, &obj, ctx, part.data());
  }

  std::ofstream f(out);
  for (const auto p : part) f << p << "\n";
  std::cout << "objective " << obj << std::endl;
  kahypar_context_free(ctx);
  delete[] idx;
  delete[] pins;
  delete[] ew;
  delete[] vw;
  return 0;
}
