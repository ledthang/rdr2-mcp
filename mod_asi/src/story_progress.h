#pragma once
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <optional>

namespace story_progress {
// NativeDB's StatId has two hashes at distinct 8-byte field offsets.
struct alignas(8) StatId {
    std::uint32_t base;
    std::uint32_t pad0;
    std::uint32_t permutation;
    std::uint32_t pad1;
};
static_assert(sizeof(StatId) == 16 && offsetof(StatId, permutation) == 8);
template<class T>
struct alignas(8) StatValue {
    T value;
    std::uint32_t pad = 0;
};

constexpr StatId completed_required{0x362E5B2FU, 0, 0x1FBA9E8FU, 0};
constexpr StatId total_progress{0x486CDCFFU, 0, 0, 0};
constexpr int required_target = 107;

struct Observation {
    std::optional<int> required_completed;
    std::optional<float> completion_percent;
};

// The identifier, native types, and the range are fixed; callers cannot supply
// arbitrary stat IDs. They are pinned to the documented pause menu build.
template<class ReadInt, class ReadFloat>
Observation observe(bool enabled, bool exact_build, ReadInt read_int, ReadFloat read_float) {
    Observation out;
    if (!enabled || !exact_build) return out;
    StatId count_id = completed_required;
    StatValue<std::int32_t> count{(std::numeric_limits<std::int32_t>::min)()};
    if (read_int(&count_id, &count) && count.value >= 0 && count.value <= required_target)
        out.required_completed = count.value;

    StatId percent_id = total_progress;
    StatValue<float> percent{(std::numeric_limits<float>::quiet_NaN)()};
    if (read_float(&percent_id, &percent) && std::isfinite(percent.value)
        && percent.value >= 0 && percent.value <= 100)
        out.completion_percent = percent.value;
    return out;
}

// Do not claim current chapter or valid progression when both native reads fail.
inline bool format(char* output, std::size_t capacity, const Observation& o) {
    int n;
    if (!o.required_completed && !o.completion_percent) {
        n = std::snprintf(output, capacity, "null");
    } else {
        char count[16], percent[32];
        if (o.required_completed) std::snprintf(count, sizeof(count), "%d", *o.required_completed);
        else std::snprintf(count, sizeof(count), "null");
        if (o.completion_percent) std::snprintf(percent, sizeof(percent), "%.6f", static_cast<double>(*o.completion_percent));
        else std::snprintf(percent, sizeof(percent), "null");
        n = std::snprintf(output, capacity,
            "{\"state\":\"partial\",\"required_missions_completed_raw\":%s,"
            "\"total_completion_percent_raw\":%s,\"chapter\":null,"
            "\"source\":\"story_pause_menu_stats\"}", count, percent);
    }
    return n >= 0 && static_cast<std::size_t>(n) < capacity;
}
}
