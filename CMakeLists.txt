cmake_minimum_required(VERSION 3.20)
file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/VERSION" TRIPLEBIT_VERSION LIMIT_COUNT 1)
project(TripleBit VERSION "${TRIPLEBIT_VERSION}" LANGUAGES CXX)

set(CMAKE_CXX_EXTENSIONS OFF)
find_package(Threads REQUIRED)
add_library(triplebit_core
    src/retrieval/hybrid.cpp
    src/retrieval/text.cpp
    src/retrieval/vector.cpp
    src/rdf/regex.cpp
    src/rdf/digest.cpp
    src/rdf/rdf_value.cpp
    src/rdf/shacl.cpp
    src/sparql/syntax.cpp
    src/sparql/sparql_update.cpp
    src/query/algebra.cpp
    src/query/execution.cpp
    src/query/explore.cpp
    src/query/parallel/parallel_scan.cpp
    src/query/parallel/query_workers.cpp
    src/storage/storage.cpp
    src/storage/wal_changes.cpp
    src/storage/wal_dictionary.cpp
    src/storage/scan.cpp
    src/storage/snapshot.cpp
    src/storage/dataset_backup.cpp
    src/storage/dataset_vacuum.cpp
)
find_path(PCRE2_INCLUDE_DIR pcre2.h REQUIRED)
find_library(PCRE2_LIBRARY NAMES pcre2-8 REQUIRED)
target_include_directories(triplebit_core PRIVATE "${PCRE2_INCLUDE_DIR}")
target_link_libraries(triplebit_core PUBLIC Threads::Threads PRIVATE "${PCRE2_LIBRARY}")
if(NOT APPLE)
    find_package(OpenSSL REQUIRED COMPONENTS Crypto)
    target_link_libraries(triplebit_core PRIVATE OpenSSL::Crypto)
endif()
target_compile_features(triplebit_core PUBLIC cxx_std_20)
target_include_directories(triplebit_core
    PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include"
    PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src"
)
option(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE "Allow bounded single-peak merge for natural resident full-bag pairs" OFF)
if(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE)
    target_compile_definitions(triplebit_core PRIVATE TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE=1)
endif()
option(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR "Use a private ordered-pair physical decision" OFF)
if(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR)
    target_compile_definitions(triplebit_core PRIVATE TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=1)
endif()
add_executable(triplebit src/cli/main.cpp)
target_link_libraries(triplebit PRIVATE triplebit_core)

include(GNUInstallDirs)
include(CTest)
option(TRIPLEBIT_INSTALL_MEMORY_EXPLORER "Install the experimental resident shortest-path helper" OFF)
if(BUILD_TESTING)
    find_package(Python3 QUIET COMPONENTS Interpreter)
endif()

# The worker remains opt-in for installs, independently of whether regression tests are built.
function(triplebit_memory_tool target main_source)
    add_executable(${target} "${main_source}" experiments/memory/memory_adjacency.cpp)
    target_include_directories(${target} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(${target} PRIVATE triplebit_core)
endfunction()

if(TRIPLEBIT_INSTALL_MEMORY_EXPLORER OR (BUILD_TESTING AND Python3_Interpreter_FOUND))
    triplebit_memory_tool(memory_worker experiments/memory/worker.cpp)
endif()

if(BUILD_TESTING)
    add_executable(triplebit_worker_deadline_test tests/worker_deadline.cpp)
    target_include_directories(triplebit_worker_deadline_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_compile_features(triplebit_worker_deadline_test PRIVATE cxx_std_20)
    target_link_libraries(triplebit_worker_deadline_test PRIVATE Threads::Threads)
    add_test(NAME worker_deadline COMMAND triplebit_worker_deadline_test)
    set_tests_properties(worker_deadline PROPERTIES TIMEOUT 30)
    # The volatile CLI uses Linux RLIMIT_AS. Keep its preview tests private to
    # this platform; the existing portable durable tests remain unchanged.
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
        add_executable(triplebit_memory_session_test tests/memory_session.cpp)
        target_include_directories(triplebit_memory_session_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
        target_link_libraries(triplebit_memory_session_test PRIVATE triplebit_core)
        add_test(NAME memory_session_generations COMMAND triplebit_memory_session_test)
        set_tests_properties(memory_session_generations PROPERTIES TIMEOUT 30)
        add_executable(triplebit_memory_generation_test tests/memory_generation.cpp)
        target_include_directories(triplebit_memory_generation_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
        target_link_libraries(triplebit_memory_generation_test PRIVATE triplebit_core)
        add_test(NAME memory_generation_owner COMMAND triplebit_memory_generation_test)
        set_tests_properties(memory_generation_owner PROPERTIES TIMEOUT 30)
        if(Python3_Interpreter_FOUND)
            add_test(NAME memory_session_protocol
                     COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/memory_session_protocol.py"
                             "$<TARGET_FILE:triplebit>")
            set_tests_properties(memory_session_protocol PROPERTIES TIMEOUT 180)
        endif()
    endif()
    add_executable(triplebit_resident_analyzed_build_test tests/resident_analyzed_build.cpp)
    target_include_directories(triplebit_resident_analyzed_build_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_resident_analyzed_build_test PRIVATE triplebit_core)
    add_test(NAME resident_analyzed_build COMMAND triplebit_resident_analyzed_build_test)
    set_tests_properties(resident_analyzed_build PROPERTIES TIMEOUT 120)
    add_executable(triplebit_frozen_dictionary_test tests/frozen_dictionary.cpp)
    target_include_directories(triplebit_frozen_dictionary_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_frozen_dictionary_test PRIVATE triplebit_core)
    add_test(NAME frozen_dictionary_generations COMMAND triplebit_frozen_dictionary_test)
    set_tests_properties(frozen_dictionary_generations PROPERTIES TIMEOUT 120)
    add_executable(triplebit_receipt_policy_test tests/receipt_policy.cpp)
    target_include_directories(triplebit_receipt_policy_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_receipt_policy_test PRIVATE triplebit_core)
    if(Python3_Interpreter_FOUND)
        add_test(NAME receipt_policy COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/receipt_policy.py"
                 "$<TARGET_FILE:triplebit_receipt_policy_test>")
    endif()
    add_executable(triplebit_receipt_page_test tests/receipt_page.cpp)
    target_include_directories(triplebit_receipt_page_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_receipt_page_test PRIVATE triplebit_core)
    add_test(NAME receipt_page COMMAND triplebit_receipt_page_test)
    add_executable(triplebit_receipt_archive_test tests/receipt_archive.cpp)
    target_include_directories(triplebit_receipt_archive_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_receipt_archive_test PRIVATE triplebit_core)
    add_test(NAME receipt_archive COMMAND triplebit_receipt_archive_test)
    set_tests_properties(receipt_archive PROPERTIES TIMEOUT 60)
    add_executable(triplebit_dataset_create_atomic_test tests/dataset_create_atomic.cpp)
    target_include_directories(triplebit_dataset_create_atomic_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_dataset_create_atomic_test PRIVATE triplebit_core)
    add_test(NAME dataset_create_atomic COMMAND triplebit_dataset_create_atomic_test)
    set_tests_properties(dataset_create_atomic PROPERTIES TIMEOUT 60)
    add_executable(triplebit_receipt_rotation_test tests/receipt_rotation.cpp)
    target_include_directories(triplebit_receipt_rotation_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_receipt_rotation_test PRIVATE triplebit_core)
    add_test(NAME receipt_rotation COMMAND triplebit_receipt_rotation_test)
    set_tests_properties(receipt_rotation PROPERTIES TIMEOUT 120)
    add_executable(triplebit_receipt_cold_vacuum_test tests/receipt_cold_vacuum.cpp)
    target_include_directories(triplebit_receipt_cold_vacuum_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_receipt_cold_vacuum_test PRIVATE triplebit_core)
    add_test(NAME receipt_cold_vacuum COMMAND triplebit_receipt_cold_vacuum_test)
    set_tests_properties(receipt_cold_vacuum PROPERTIES TIMEOUT 120)
    # Optional same-dataset receipt lookup/recorded-write benchmark.
    add_executable(triplebit_receipt_preflight_bench EXCLUDE_FROM_ALL tests/benchmark_receipt_preflight.cpp)
    target_link_libraries(triplebit_receipt_preflight_bench PRIVATE triplebit_core)
    add_executable(triplebit_receipt_capacity_bench EXCLUDE_FROM_ALL tests/benchmark_receipt_capacity.cpp)
    target_link_libraries(triplebit_receipt_capacity_bench PRIVATE triplebit_core)
    add_executable(triplebit_cold_receipt_bench EXCLUDE_FROM_ALL tests/benchmark_cold_receipts.cpp)
    target_include_directories(triplebit_cold_receipt_bench PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_cold_receipt_bench PRIVATE triplebit_core)
    add_executable(triplebit_vacuum_prepare tests/vacuum_prepare.cpp)
    target_link_libraries(triplebit_vacuum_prepare PRIVATE triplebit_core)
    add_test(NAME managed_vacuum_prepare COMMAND triplebit_vacuum_prepare)
    set_tests_properties(managed_vacuum_prepare PROPERTIES TIMEOUT 60)
    add_executable(triplebit_overlay_estimates_test tests/overlay_estimates.cpp)
    target_include_directories(triplebit_overlay_estimates_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_overlay_estimates_test PRIVATE triplebit_core)
    add_test(NAME overlay_estimates COMMAND triplebit_overlay_estimates_test)
    add_executable(triplebit_checked_cursor_interior_test tests/checked_cursor_interior.cpp)
    target_link_libraries(triplebit_checked_cursor_interior_test PRIVATE triplebit_core)
    add_test(NAME checked_cursor_interior COMMAND triplebit_checked_cursor_interior_test)
    set_tests_properties(checked_cursor_interior PROPERTIES TIMEOUT 90)
    add_executable(triplebit_single_peak_merge_test tests/single_peak_merge.cpp)
    target_link_libraries(triplebit_single_peak_merge_test PRIVATE triplebit_core)
    if(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE)
        target_compile_definitions(triplebit_single_peak_merge_test PRIVATE TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE=1)
    endif()
    add_test(NAME single_peak_merge COMMAND triplebit_single_peak_merge_test)
    set_tests_properties(single_peak_merge PROPERTIES TIMEOUT 180)
    add_executable(triplebit_spm_resident_test tests/spm_resident.cpp)
    target_link_libraries(triplebit_spm_resident_test PRIVATE triplebit_core)
    if(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE)
        target_compile_definitions(triplebit_spm_resident_test PRIVATE TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE=1)
    endif()
    add_test(NAME spm_resident_exact COMMAND triplebit_spm_resident_test)
    set_tests_properties(spm_resident_exact PROPERTIES TIMEOUT 180)
    add_executable(triplebit_physical_basic_root_test tests/physical_basic_root.cpp)
    target_include_directories(triplebit_physical_basic_root_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_physical_basic_root_test PRIVATE triplebit_core)
    add_test(NAME physical_basic_root COMMAND triplebit_physical_basic_root_test)
    set_tests_properties(physical_basic_root PROPERTIES TIMEOUT 180)
    add_executable(triplebit_exact_pair_replay_test tests/exact_pair_replay.cpp)
    target_link_libraries(triplebit_exact_pair_replay_test PRIVATE triplebit_core)
    add_test(NAME exact_pair_replay COMMAND triplebit_exact_pair_replay_test)
    set_tests_properties(exact_pair_replay PROPERTIES TIMEOUT 90)
    add_executable(triplebit_aggregate_producer_test tests/aggregate_producer.cpp)
    target_include_directories(triplebit_aggregate_producer_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_aggregate_producer_test PRIVATE triplebit_core)
    add_test(NAME aggregate_producer_exact COMMAND triplebit_aggregate_producer_test)
    set_tests_properties(aggregate_producer_exact PROPERTIES TIMEOUT 180)

    add_executable(triplebit_eager_factorized_star_test tests/eager_factorized_star.cpp)
    target_link_libraries(triplebit_eager_factorized_star_test PRIVATE triplebit_core)
    add_test(NAME eager_factorized_star COMMAND triplebit_eager_factorized_star_test)
    set_tests_properties(eager_factorized_star PROPERTIES TIMEOUT 90)
    add_executable(triplebit_swar_decode_test tests/swar_decode.cpp)
    target_include_directories(triplebit_swar_decode_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_swar_decode_test PRIVATE triplebit_core)
    add_test(NAME swar_decode_default COMMAND triplebit_swar_decode_test)
    set_tests_properties(swar_decode_default PROPERTIES TIMEOUT 30)
    # The scalar regression uses one explicit alternate storage TU. Static
    # links resolve these symbols before the core archive, so its default
    # storage member is not selected. The linked policy witness detects a
    # wrong member; do not assume symbol interposition for shared builds.
    get_target_property(_triplebit_core_type triplebit_core TYPE)
    if(_triplebit_core_type STREQUAL "STATIC_LIBRARY")
        add_executable(triplebit_swar_decode_scalar_test tests/swar_decode.cpp src/storage/storage.cpp)
        target_compile_definitions(triplebit_swar_decode_scalar_test PRIVATE TRIPLEBIT_FORCE_SCALAR_ID_DECODE=1)
        target_include_directories(triplebit_swar_decode_scalar_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src" "${PCRE2_INCLUDE_DIR}")
        target_link_libraries(triplebit_swar_decode_scalar_test PRIVATE triplebit_core)
        add_test(NAME swar_decode_scalar COMMAND triplebit_swar_decode_scalar_test)
        set_tests_properties(swar_decode_scalar PROPERTIES TIMEOUT 30)
    endif()
    add_executable(triplebit_physical_ordered_pair_test tests/physical_ordered_pair.cpp)
    target_include_directories(triplebit_physical_ordered_pair_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_physical_ordered_pair_test PRIVATE triplebit_core)
    add_test(NAME physical_ordered_pair_exact COMMAND triplebit_physical_ordered_pair_test)
    set_tests_properties(physical_ordered_pair_exact PROPERTIES TIMEOUT 180)
    add_executable(triplebit_tests tests/engine.cpp)
    target_include_directories(triplebit_tests PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_tests PRIVATE triplebit_core)
    add_test(NAME engine COMMAND triplebit_tests)
    add_executable(triplebit_recovery_rounds tests/managed_recovery_rounds.cpp)
    target_include_directories(triplebit_recovery_rounds PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_recovery_rounds PRIVATE triplebit_core)
    add_test(NAME managed_recovery_rounds COMMAND triplebit_recovery_rounds)
    set_tests_properties(managed_recovery_rounds PROPERTIES TIMEOUT 120)
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
        # Explicit opt-in long resource/durability qualification. The
        # Python wrapper owns the synthetic seed clone and fixed cap.
        # Not part of default builds or CTest/CI.
        add_executable(triplebit_managed_backup_soak EXCLUDE_FROM_ALL tests/managed_backup_soak.cpp)
        target_include_directories(triplebit_managed_backup_soak PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
        target_link_libraries(triplebit_managed_backup_soak PRIVATE triplebit_core OpenSSL::Crypto)
    endif()
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
        add_executable(triplebit_late_enospc tests/managed_wal_overlap_fault.cpp)
        target_include_directories(triplebit_late_enospc PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
        target_link_libraries(triplebit_late_enospc PRIVATE triplebit_core)
    endif()
    add_executable(triplebit_contention tests/p2_managed_contention.cpp)
    target_include_directories(triplebit_contention PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_contention PRIVATE triplebit_core)
    add_test(NAME managed_contention COMMAND triplebit_contention --smoke --phases)
    add_test(NAME managed_write_admission COMMAND triplebit_contention --smoke --admission)
    set_tests_properties(managed_contention managed_write_admission PROPERTIES TIMEOUT 90)
    add_executable(triplebit_recorded_write_phases tests/p2_recorded_write_phases.cpp)
    target_include_directories(triplebit_recorded_write_phases PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_recorded_write_phases PRIVATE triplebit_core)
    add_test(NAME recorded_write_phases COMMAND triplebit_recorded_write_phases --smoke)
    add_test(NAME recorded_write_phases_paged COMMAND triplebit_recorded_write_phases --smoke --paged)
    add_test(NAME recorded_write_phases_collision COMMAND triplebit_recorded_write_phases --smoke --paged --collision)
    set_tests_properties(recorded_write_phases recorded_write_phases_paged recorded_write_phases_collision PROPERTIES TIMEOUT 90)
    add_executable(triplebit_personalized_rank_test tests/personalized_rank.cpp)
    target_include_directories(triplebit_personalized_rank_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_personalized_rank_test PRIVATE triplebit_core)
    add_test(NAME personalized_rank COMMAND triplebit_personalized_rank_test)
    set_tests_properties(personalized_rank PROPERTIES TIMEOUT 90)
    add_executable(triplebit_embedded_admission tests/embedded_graph_write_admission.cpp)
    target_link_libraries(triplebit_embedded_admission PRIVATE triplebit_core)
    add_test(NAME embedded_graph_write_admission COMMAND triplebit_embedded_admission)
    set_tests_properties(embedded_graph_write_admission PROPERTIES TIMEOUT 60)
    if(Python3_Interpreter_FOUND)
        add_executable(lubm_scale tests/lubm_scale.cpp)
        target_link_libraries(lubm_scale PRIVATE triplebit_core)
        add_test(NAME lubm_scale_correctness
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/lubm_scale.py"
                         "$<TARGET_FILE:triplebit>" "$<TARGET_FILE:lubm_scale>" --smoke)
        set_tests_properties(lubm_scale_correctness PROPERTIES TIMEOUT 120)
        add_test(NAME recorded_storage_reserve
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/recorded_storage_reserve.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(recorded_storage_reserve PROPERTIES TIMEOUT 60)
        add_test(NAME receipt_identity_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/receipt_identity_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(receipt_identity_verify PROPERTIES TIMEOUT 60)
        add_test(NAME catalog_identity_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/catalog_identity_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(catalog_identity_verify PROPERTIES TIMEOUT 60)
        add_test(NAME blank_namespace_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/blank_namespace_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(blank_namespace_verify PROPERTIES TIMEOUT 60)
        add_test(NAME static_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/static_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(static_verify PROPERTIES TIMEOUT 240)
        add_test(NAME static_backup_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/static_backup_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(static_backup_verify PROPERTIES TIMEOUT 240)
        add_test(NAME static_copy_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/static_copy_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(static_copy_verify PROPERTIES TIMEOUT 60)
        add_test(NAME live_wal_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/live_wal_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(live_wal_verify PROPERTIES TIMEOUT 240)
        add_test(NAME checkpoint_buffered_wal
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/checkpoint_buffered_wal.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(checkpoint_buffered_wal PROPERTIES TIMEOUT 240)
        add_test(NAME checkpoint_spill_order
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/checkpoint_spill_order.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(checkpoint_spill_order PROPERTIES TIMEOUT 240)
        add_test(NAME vacuum_verify
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/vacuum_verify.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(vacuum_verify PROPERTIES TIMEOUT 240)
        add_test(NAME runtime_multibgp_reference
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/runtime_multibgp_reference.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(runtime_multibgp_reference PROPERTIES TIMEOUT 120)
        add_test(NAME personalized_rank_cli
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/personalized_rank_cli.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(personalized_rank_cli PROPERTIES TIMEOUT 90)
        add_test(NAME personalized_rank_http
                 COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                         "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/personalized_rank_http.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(personalized_rank_http PROPERTIES TIMEOUT 120)
        add_test(NAME sum_error_semantics
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/sum_error_semantics.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(sum_error_semantics PROPERTIES TIMEOUT 120)
        add_test(NAME sum_error_http
                 COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                         "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/sum_error_http.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(sum_error_http PROPERTIES TIMEOUT 120)
        add_test(NAME avg_error_semantics
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/avg_error_semantics.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(avg_error_semantics PROPERTIES TIMEOUT 120)
        add_test(NAME avg_error_http
                 COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                         "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/avg_error_http.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(avg_error_http PROPERTIES TIMEOUT 120)
        add_test(NAME iri_percent_lexical
                 COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                         "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/iri_percent_lexical.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(iri_percent_lexical PROPERTIES TIMEOUT 120)
        add_test(NAME sequence_zero_length_domain
                 COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                         "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/sequence_zero_length_domain.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(sequence_zero_length_domain PROPERTIES TIMEOUT 120)
        add_test(NAME audit_rollover
                 COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                         "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/audit_rollover.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(audit_rollover PROPERTIES TIMEOUT 120)
        add_test(NAME command_surface
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/command_surface.py"
                         "$<TARGET_FILE:triplebit>")
        if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
            add_library(triplebit_post_publish_fsync_fault SHARED tests/post_publish_fsync_fault.cpp)
            target_link_libraries(triplebit_post_publish_fsync_fault PRIVATE "${CMAKE_DL_LIBS}")
            add_test(NAME post_publish_fsync
                     COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/post_publish_fsync.py"
                             "$<TARGET_FILE:triplebit>" "$<TARGET_FILE:triplebit_post_publish_fsync_fault>")
            set_tests_properties(post_publish_fsync PROPERTIES TIMEOUT 60)
            add_test(NAME update_preview_limit
                     COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/update_preview_limit.py"
                             "$<TARGET_FILE:triplebit>")
            set_tests_properties(update_preview_limit PROPERTIES TIMEOUT 240)
            add_test(NAME guarded_recorded_limit
                     COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/guarded_recorded_limit.py"
                             "$<TARGET_FILE:triplebit>")
            set_tests_properties(guarded_recorded_limit PROPERTIES TIMEOUT 240)
            add_test(NAME guarded_write_process
                     COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                             "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/guarded_write_process.py"
                             "$<TARGET_FILE:triplebit>")
            set_tests_properties(guarded_write_process PROPERTIES TIMEOUT 60)
            add_test(NAME recorded_append_http
                     COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                             "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/recorded_append_http.py"
                             "$<TARGET_FILE:triplebit>")
            set_tests_properties(recorded_append_http PROPERTIES TIMEOUT 90)
            add_test(NAME recorded_append_sdk
                     COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                             "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/recorded_append_sdk.py"
                             "$<TARGET_FILE:triplebit>")
            set_tests_properties(recorded_append_sdk PROPERTIES TIMEOUT 90)
            add_test(NAME explain_sdk
                     COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                             "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/explain_sdk.py"
                             "$<TARGET_FILE:triplebit>")
            set_tests_properties(explain_sdk PROPERTIES TIMEOUT 90)
        endif()
        add_test(NAME supply_chain_demo
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/examples/supply-chain/demo.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(supply_chain_demo PROPERTIES TIMEOUT 120)
        add_test(NAME supply_chain_query_only
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/examples/supply-chain/demo.py"
                         "$<TARGET_FILE:triplebit>" --query-only)
        set_tests_properties(supply_chain_query_only PROPERTIES TIMEOUT 120)
        add_test(NAME disk_term_pages
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/disk_term_pages.py"
                         "$<TARGET_FILE:triplebit>")
        add_test(NAME partial_group_counts
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/partial_group_counts.py"
                         "$<TARGET_FILE:triplebit>")
        add_test(NAME managed_join_degree_cache
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/managed_join_degree_cache.py"
                         "$<TARGET_FILE:triplebit>")
        add_test(NAME managed_wal_selectivity
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/managed_wal_selectivity.py"
                         "$<TARGET_FILE:triplebit>")
        add_test(NAME local_recovery_report_json
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/offline_read_handoff_report.py"
                         "$<TARGET_FILE:triplebit>")
        set_tests_properties(local_recovery_report_json PROPERTIES TIMEOUT 120)
        add_test(NAME managed_http_transport_accounting
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/managed_http_transport_accounting.py")
        add_test(NAME managed_http_mixed_workload
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark_managed_http_mix.py"
                         "$<TARGET_FILE:triplebit>" --smoke)
        set_tests_properties(managed_http_mixed_workload PROPERTIES TIMEOUT 120)
        add_test(NAME managed_http_fixed_load
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark_managed_http_mix.py"
                         "$<TARGET_FILE:triplebit>" --smoke --reads-per-client-second 4 --writes-per-second 4)
        set_tests_properties(managed_http_fixed_load PROPERTIES TIMEOUT 120)
        add_test(NAME managed_http_maintenance_recovery
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark_managed_maintenance.py"
                         "$<TARGET_FILE:triplebit>" "$<TARGET_FILE:triplebit_recovery_rounds>" --smoke)
        set_tests_properties(managed_http_maintenance_recovery PROPERTIES TIMEOUT 120)
        add_test(NAME managed_http_wal_matched_load
                 COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark_managed_wal_mixed.py"
                         "$<TARGET_FILE:triplebit>" "$<TARGET_FILE:triplebit>" --smoke)
        set_tests_properties(managed_http_wal_matched_load PROPERTIES TIMEOUT 90)
        triplebit_memory_tool(memory_probe experiments/memory/probe.cpp)
        foreach(script IN ITEMS http_worker_test version_switch_test named_graph_test predicate_subset_test metrics_test)
            add_test(NAME memory_${script}
                     COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
                             "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/experiments/memory/${script}.py"
                             "$<TARGET_FILE:triplebit>" "$<TARGET_FILE:memory_probe>" "$<TARGET_FILE:memory_worker>")
            set_tests_properties(memory_${script} PROPERTIES TIMEOUT 90)
        endforeach()
    endif()
endif()

install(TARGETS triplebit RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}")
install(FILES LICENSE NOTICE DESTINATION "${CMAKE_INSTALL_DATADIR}/triplebit")
install(FILES src/rdf/UNICODE-LICENSE.txt DESTINATION "${CMAKE_INSTALL_DATADIR}/triplebit/licenses")
if(TRIPLEBIT_INSTALL_MEMORY_EXPLORER)
    # Private helper protocol: no PATH discovery and no automatic service enablement.
    install(TARGETS memory_worker RUNTIME DESTINATION "${CMAKE_INSTALL_LIBEXECDIR}/triplebit")
endif()

add_executable(triplebit_bench EXCLUDE_FROM_ALL tests/benchmark.cpp)
target_link_libraries(triplebit_bench PRIVATE triplebit_core)

add_executable(triplebit_parallel_bench EXCLUDE_FROM_ALL tests/parallel_matrix.cpp)
target_link_libraries(triplebit_parallel_bench PRIVATE triplebit_core)

add_executable(triplebit_vector_bench EXCLUDE_FROM_ALL tests/benchmark_vectors.cpp)
target_link_libraries(triplebit_vector_bench PRIVATE triplebit_core)

add_executable(triplebit_retrieval_bench EXCLUDE_FROM_ALL tests/benchmark_retrieval.cpp)
target_link_libraries(triplebit_retrieval_bench PRIVATE triplebit_core)

# Opt-in warm eager count benchmark; not part of release or correctness gates.
add_executable(triplebit_eager_count_bench EXCLUDE_FROM_ALL tests/benchmark_eager_metadata_counts.cpp)
target_link_libraries(triplebit_eager_count_bench PRIVATE triplebit_core)
