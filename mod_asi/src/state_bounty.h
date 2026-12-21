#pragma once
#include "game_build.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <optional>

namespace state_bounty {
// Fixed ScriptHook scalar slots for the 1.0.1491.50 Post Office Story Mode
// path. The array's count slot is followed by 6 records, each 12 slots wide.
constexpr int story_mode_slot = 1572887 + 12;
constexpr int array_count_slot = 40 + 358;
constexpr std::uint32_t expected_count = 6;
constexpr std::uint32_t max_bounty_cents = 150000;
struct State { const char* key; int slot; };
constexpr std::array<State, 5> states{{
    {"ambarino", 399}, {"new_hanover", 411}, {"lemoyne", 423},
    {"west_elizabeth", 435}, {"new_austin", 447},
}};
// The sixth record is intentionally excluded (the regular Post Office total
// excludes it, and exposing it could reveal later-story geography).
static_assert(array_count_slot + 1 + 5 * 12 == 459);

// Missing or out-of-range data never becomes zero. No read if disabled or
// if the exact game version, script mode or array count cannot be established.
template<class Read>
void build(char* output, std::size_t capacity, bool enabled, const unsigned* version, Read read) {
    constexpr char unavailable[] = "{\"state\":\"unavailable\",\"by_state\":null}";
    std::snprintf(output, capacity, "%s", unavailable);
    if (!enabled || !game_build::matches_1_0_1491_50(version)) return;
    const auto mode = read(story_mode_slot);
    if (!mode || *mode != 0xffffffffu) return;
    const auto count = read(array_count_slot);
    if (!count || *count != expected_count) return;

    std::array<std::optional<std::uint32_t>, states.size()> amounts{};
    std::size_t known = 0;
    for (std::size_t i = 0; i < states.size(); ++i) {
        const auto value = read(states[i].slot);
        if (value && *value <= max_bounty_cents) {
            amounts[i] = *value;
            ++known;
        }
    }
    if (!known) return;

    std::size_t used = 0;
    const auto append = [&](const char* format, auto... args) {
        if (used >= capacity) return false;
        const auto n = std::snprintf(output + used, capacity - used, format, args...);
        if (n < 0 || static_cast<std::size_t>(n) >= capacity - used) return false;
        used += static_cast<std::size_t>(n);
        return true;
    };
    bool ok = append("{\"state\":\"%s\",\"layout_build\":\"1.0.1491.50\",\"source\":\"post_office_story_slots\",\"unit\":\"cents\",\"by_state\":{",
                     known == states.size() ? "observed" : "partial");
    for (std::size_t i = 0; ok && i < states.size(); ++i) {
        if (i) ok = append(",");
        if (ok) ok = amounts[i] ? append("\"%s\":%u", states[i].key, *amounts[i])
                               : append("\"%s\":null", states[i].key);
    }
    if (ok) ok = append("}}");
    if (!ok) std::snprintf(output, capacity, "%s", unavailable);
}
}
