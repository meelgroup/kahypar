# Next to the DLL, or Windows does not find it
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY $<TARGET_FILE_DIR:kahypar>)
add_executable(CApiFuzzer ${PROJECT_SOURCE_DIR}/tools/capi_fuzzer.cc)
target_link_libraries(CApiFuzzer PRIVATE kahypar)
add_executable(mini-deps-test mini_deps_test.cc)
target_include_directories(mini-deps-test PRIVATE ${PROJECT_SOURCE_DIR}/external_tools/mini_deps)
add_test(NAME mini_deps COMMAND mini-deps-test)

set(CONFIGS ${PROJECT_SOURCE_DIR}/tools/cnf_fuzz/configs/ganak_fast.ini
  ${PROJECT_SOURCE_DIR}/tools/cnf_fuzz/configs/ganak_quality.ini)
foreach(c cut_kKaHyPar cut_rKaHyPar km1_kKaHyPar_eco km1_kKaHyPar km1_rKaHyPar)
  list(APPEND CONFIGS ${PROJECT_SOURCE_DIR}/config/${c}_sea20.ini)
endforeach()
foreach(seed RANGE 1 8)
  add_test(NAME capi_fuzz_${seed} COMMAND CApiFuzzer ${seed} 10 ${CONFIGS})
endforeach()
