#pragma once
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <optional>
#include <string_view>

namespace compendium_progress {
constexpr std::uint64_t count_native = 0x729D52F61A5A9E22ULL;
constexpr std::uint64_t gangs_goal_native = 0x729D52461AEA9E22ULL;
constexpr std::uint64_t work_budget_ms = 5;
constexpr int max_count = 4096; // Reject implausible or malformed return values.
struct Category {
    const char* key;
    const char* native_key;
    int story_goal; // 0 = the game's dynamic gangs goal reader.
};
constexpr std::array<Category, 7> categories{{
    {"animals", "ANIMALS", 50},
    {"equipment", "EQUIPMENT", 10},
    {"fish", "FISH", 10},
    {"gangs", "GANGS", 0},
    {"horses", "horses", 10},
    {"herbs", "herbs", 20},
    {"weapons", "WEAPONS", 48},
}};
struct Sample {
    std::array<std::optional<int>, categories.size()> discovered{};
    std::optional<int> gangs_goal{};
};
inline std::optional<int> observed_count(const std::uint64_t* result) {
    if (!result) return std::nullopt;
    const auto value = static_cast<std::uint32_t>(*result);
    if (value > static_cast<std::uint32_t>(max_count)) return std::nullopt;
    return static_cast<int>(value);
}

template<class Invoke, class Clock>
Sample sample(bool enabled, bool exact_build, Invoke invoke, Clock now) {
    Sample result{};
    if (!enabled || !exact_build) return result;
    const auto start = now();
    for (std::size_t i = 0; i < categories.size(); ++i) {
        if (now() - start >= work_budget_ms) return result;
        result.discovered[i] = invoke(count_native, categories[i].native_key);
    }
    if (now() - start < work_budget_ms) {
        const auto goal = invoke(gangs_goal_native, categories[3].native_key);
        if (goal && *goal > 0) result.gangs_goal = goal;
    }
    return result;
}

inline bool serialize(const Sample& sample, char* out, std::size_t capacity) {
    if (capacity == 0) return false;
    bool any = false;
    for (const auto& count : sample.discovered) if (count) any = true;
    std::size_t pos = 0;
    const auto write = [&](const char* fmt, auto... args) {
        const int n = std::snprintf(out + pos, capacity - pos, fmt, args...);
        if (n < 0 || static_cast<std::size_t>(n) >= capacity - pos) return false;
        pos += static_cast<std::size_t>(n);
        return true;
    };
    if (write("{\"state\":\"%s\",\"coverage\":\"category_discovery_counts\",\"categories\":{",
              any ? "partial" : "unavailable")) {
        bool ok = true;
        for (std::size_t i = 0; ok && i < categories.size(); ++i) {
            char count[12] = "null";
            if (sample.discovered[i]) std::snprintf(count, sizeof(count), "%d", *sample.discovered[i]);
            char goal[12] = "null";
            const auto target = categories[i].story_goal > 0 ?
                std::optional<int>(categories[i].story_goal) : sample.gangs_goal;
            if (target) std::snprintf(goal, sizeof(goal), "%d", *target);
            ok = write("%s\"%s\":{\"discovered\":%s,\"story_completion_goal\":%s}",
                       i ? "," : "", categories[i].key, count, goal);
        }
        if (ok && write("}}")) return true;
    }
    out[0] = '\0';
    return false;
}

// Append only our bounded, internally serialized object. Failure leaves the
// previous valid core snapshot intact; it must not be truncated.
inline bool append_sample(char* core, std::size_t capacity, std::size_t size,
                          std::string_view sample) {
    constexpr std::string_view prefix = ",\"compendium\":";
    if (size <= 2 || size >= capacity || core[0] != '{' ||
        core[size - 1] != '}' || core[size] != '\0' ||
        sample.size() < 2 || sample.front() != '{' || sample.back() != '}' ||
        capacity - size <= prefix.size() ||
        capacity - size - prefix.size() <= sample.size()) return false;
    char* next = core + size - 1;
    std::memcpy(next, prefix.data(), prefix.size());
    next += prefix.size();
    std::memcpy(next, sample.data(), sample.size());
    next += sample.size();
    *next++ = '}';
    *next = '\0';
    return true;
}
}
