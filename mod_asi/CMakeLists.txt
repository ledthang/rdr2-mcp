cmake_minimum_required(VERSION 3.15)
project(RDR2_MCP_Bridge LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_definitions(-D_CRT_SECURE_NO_WARNINGS -DWIN32_LEAN_AND_MEAN)

include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/src
)

set(SOURCES
    src/main.cpp
)

add_library(${PROJECT_NAME} SHARED ${SOURCES})

# Target output as .asi
set_target_properties(${PROJECT_NAME} PROPERTIES
    SUFFIX ".asi"
    PREFIX ""
    OUTPUT_NAME "RDR2_MCP_Bridge"
)

target_link_libraries(${PROJECT_NAME}
    ws2_32
    user32
    bcrypt
    version
)

if(MSVC)
    target_link_options(${PROJECT_NAME} PRIVATE /Brepro)
endif()

include(CTest)
if(BUILD_TESTING)
    add_executable(diagnostics_test ../tests/test_diagnostics.cpp)
    target_include_directories(diagnostics_test PRIVATE src)
    add_test(NAME diagnostics_fixed_probes COMMAND diagnostics_test)
endif()
if(BUILD_TESTING)
    add_executable(bridge_http_test ../tests/test_bridge_http.cpp)
    target_include_directories(bridge_http_test PRIVATE src)
    add_test(NAME bridge_http_request_validation COMMAND bridge_http_test)
endif()

if(BUILD_TESTING)
    add_executable(snapshot_store_test ../tests/test_snapshot_store.cpp)
    target_include_directories(snapshot_store_test PRIVATE src)
    add_test(NAME snapshot_store_concurrent_reads COMMAND snapshot_store_test)
    set_tests_properties(snapshot_store_concurrent_reads PROPERTIES TIMEOUT 15)
endif()

if(BUILD_TESTING)
    add_executable(story_mode_test ../tests/test_story_mode.cpp)
    target_include_directories(story_mode_test PRIVATE src)
    add_test(NAME story_mode_fails_closed COMMAND story_mode_test)
endif()

if(BUILD_TESTING)
    add_executable(waypoint_queue_test ../tests/test_waypoint_queue.cpp)
    target_include_directories(waypoint_queue_test PRIVATE src)
    add_test(NAME waypoint_queue_safety COMMAND waypoint_queue_test)
    set_tests_properties(waypoint_queue_safety PROPERTIES TIMEOUT 15)
endif()

if(BUILD_TESTING AND MSVC AND CMAKE_SIZEOF_VOID_P EQUAL 8)
    add_library(fake_scripthook SHARED ../tests/fake_scripthook.cpp)
    set_target_properties(fake_scripthook PROPERTIES PREFIX "" OUTPUT_NAME "ScriptHookRDR2")
    add_executable(native_lifecycle_test ../tests/test_native_lifecycle.cpp)
    target_link_libraries(native_lifecycle_test PRIVATE ws2_32)
    foreach(variant no-hook before-callback invalid-token port-in-use slow-client-stop
                    stop-before-callback stop-during-startup waypoint-port-in-use
                    invalid-waypoint-token process-exit)
        add_test(NAME native_lifecycle_${variant}
            COMMAND native_lifecycle_test ${variant}
            "$<TARGET_FILE:fake_scripthook>" "$<TARGET_FILE:${PROJECT_NAME}>")
        set_tests_properties(native_lifecycle_${variant} PROPERTIES
            TIMEOUT 15 RESOURCE_LOCK native_loopback_ports)
    endforeach()
endif()

if(BUILD_TESTING)
    add_executable(nearby_animals_test ../tests/test_nearby_animals.cpp)
    target_include_directories(nearby_animals_test PRIVATE src)
    add_test(NAME nearby_animals_bounded_sampler COMMAND nearby_animals_test)
endif()

if(BUILD_TESTING)
    add_executable(horse_identity_test ../tests/test_horse_identity.cpp)
    target_include_directories(horse_identity_test PRIVATE src)
    add_test(NAME horse_identity_selection_stamina COMMAND horse_identity_test)
endif()

if(BUILD_TESTING)
    add_executable(camp_ledger_test ../tests/test_camp_ledger.cpp)
    target_include_directories(camp_ledger_test PRIVATE src)
    add_test(NAME camp_ledger_build_gate COMMAND camp_ledger_test)
endif()

if(BUILD_TESTING)
    add_executable(honor_stat_test ../tests/test_honor_stat.cpp)
    target_include_directories(honor_stat_test PRIVATE src)
    add_test(NAME honor_stat_fixture COMMAND honor_stat_test)
endif()

if(BUILD_TESTING)
    add_executable(weapon_ammo_test ../tests/test_weapon_ammo.cpp)
    target_include_directories(weapon_ammo_test PRIVATE src)
    add_test(NAME weapon_ammo_bounded_catalog COMMAND weapon_ammo_test)
    add_executable(compendium_progress_test ../tests/test_compendium_progress.cpp)
    target_include_directories(compendium_progress_test PRIVATE src)
    add_test(NAME compendium_progress_fixture COMMAND compendium_progress_test)
    add_executable(story_progress_test ../tests/test_story_progress.cpp)
    target_include_directories(story_progress_test PRIVATE src)
    add_test(NAME story_progress_fixed_stats COMMAND story_progress_test)
    add_executable(state_bounty_test ../tests/test_state_bounty.cpp)
    target_include_directories(state_bounty_test PRIVATE src)
    add_test(NAME state_bounty_build_gate COMMAND state_bounty_test)
endif()
