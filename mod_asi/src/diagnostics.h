#pragma once

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstddef>

namespace diagnostics {

// Fixed probe names, hashes and typed arguments. No network or caller input
// is used to select natives. STATS/INVENTORY signatures: see RUNBOOK.md.
constexpr std::size_t capacity = 8192;
constexpr std::uint64_t interval_ms = 1000;
constexpr std::size_t max_probes = 12;
constexpr std::uint64_t work_budget_ms = 10; // stop starting additional probes after this soft budget

constexpr std::uint32_t joaat(const char* name) {
    std::uint32_t hash = 0;
    while (*name) {
        unsigned char c = static_cast<unsigned char>(*name++);
        if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
        hash += c;
        hash += hash << 10;
        hash ^= hash >> 6;
    }
    hash += hash << 3;
    hash ^= hash >> 11;
    hash += hash << 15;
    return hash;
}

constexpr auto horseman = joaat("SP_CHAL_HORSE_ROOT");
constexpr auto horseman_rabbit = joaat("ACW_HORSE_RANK_01_RABBITS");
constexpr auto hunter = joaat("SP_CHAL_HUNT_ROOT");
constexpr auto hunter_rabbit = joaat("ACW_HUNT_RANK_02_RABBITS");
constexpr auto tobacco = joaat("CONSUMABLE_HERB_INDIAN_TOBACCO");
static_assert(tobacco == static_cast<std::uint32_t>(-597058368));

enum class Type { NonnegativeInt, InventoryId, Bool };

struct Result {
    bool returned = false;
    std::uint32_t raw = 0;
    std::uint64_t elapsed_ms = 0;
};

struct Writer {
    char* buffer;
    std::size_t size;
    std::size_t pos = 0;
    bool ok = true;

    template<typename... Args>
    void append(const char* format, Args... args) {
        if (!ok || pos >= size) { ok = false; return; }
        const auto n = std::snprintf(buffer + pos, size - pos, format, args...);
        if (n < 0 || static_cast<std::size_t>(n) >= size - pos) {
            ok = false;
            return;
        }
        pos += static_cast<std::size_t>(n);
    }
};

inline bool valid(Result result, Type type) {
    if (!result.returned) return false;
    if (type == Type::Bool) return result.raw <= 1;
    if (type == Type::InventoryId) return result.raw == 1; // INVENTORY_SP_PLAYER
    return result.raw <= 0x7fffffffU;
}

inline void record(Writer& out, const char* id, std::uint64_t hash, const char* inputs,
                   Type type, Result result, bool first = false) {
    const auto is_valid = valid(result, type);
    out.append("%s{\"id\":\"%s\",\"native_hash\":\"0x%016llX\",\"inputs\":%s,\"raw_u32\":",
               first ? "" : ",", id, static_cast<unsigned long long>(hash), inputs);
    if (result.returned) out.append("%u", result.raw);
    else out.append("null");
    out.append(",\"result\":");
    if (!is_valid) out.append("null");
    else if (type == Type::Bool) out.append("%s", result.raw ? "true" : "false");
    else out.append("%u", result.raw);
    out.append(",\"valid\":%s,\"elapsed_ms\":%llu}", is_valid ? "true" : "false",
               static_cast<unsigned long long>(result.elapsed_ms));
}

// Game version comes from numeric executable file version fields; no paths
// or arbitrary strings are included. Invoke is the in-process game-fiber adapter.
template<typename Invoke>
bool build(char* buffer, std::size_t size, const unsigned* file_version,
           std::uint32_t ped, Invoke invoke) {
    Writer out{buffer, size};
    out.append("{\"diagnostics_schema_version\":1,\"game_build\":");
    if (file_version) out.append("\"%u.%u.%u.%u\"", file_version[0], file_version[1],
                                file_version[2], file_version[3]);
    else out.append("null");
    out.append(",\"probes\":[");

    struct Goal {
        const char* prefix;
        std::uint32_t challenge;
        std::uint32_t goal;
    };
    const Goal goals[] = {{"horseman_1", horseman, horseman_rabbit},
                          {"master_hunter_2", hunter, hunter_rabbit}};
    struct Probe {
        const char* suffix;
        std::uint64_t hash;
        Type type;
        bool goal;
    };
    constexpr Probe probes[] = {
        {"ranks_completed", 0x58CB53DB63F84DE9ULL, Type::NonnegativeInt, false},
        {"max_ranks", 0x58CB53DB63F84DEAULL, Type::NonnegativeInt, false},
        {"progress", 0x808712E428F697B8ULL, Type::NonnegativeInt, true},
        {"complete", 0x77B97A827739D434ULL, Type::Bool, true},
        {"active", 0x04DAC3929796EB87ULL, Type::Bool, true},
    };
    static_assert(sizeof(goals) / sizeof(goals[0]) * (sizeof(probes) / sizeof(probes[0])) + 2 == max_probes);
    bool first = true;
    for (const auto& goal : goals) {
        for (const auto& probe : probes) {
            char id[64];
            std::snprintf(id, sizeof(id), "%s.%s", goal.prefix, probe.suffix);
            char inputs[128];
            const std::uint64_t args[] = {goal.challenge, goal.goal};
            if (probe.goal)
                std::snprintf(inputs, sizeof(inputs), "{\"challenge_hash\":%u,\"goal_hash\":%u}",
                              goal.challenge, goal.goal);
            else
                std::snprintf(inputs, sizeof(inputs), "{\"challenge_hash\":%u}", goal.challenge);
            record(out, id, probe.hash, inputs, probe.type,
                   invoke(probe.hash, args, probe.goal ? 2 : 1), first);
            first = false;
        }
    }

    constexpr std::uint64_t inventory_hash = 0x13D234A2A3F66E63ULL;
    constexpr std::uint64_t count_hash = 0xE787F05DFC977BDEULL;
    const std::uint64_t ped_args[] = {ped};
    const auto inventory = invoke(inventory_hash, ped_args, 1);
    char inputs[128];
    std::snprintf(inputs, sizeof(inputs), "{\"ped\":%u}", ped);
    record(out, "inventory.id", inventory_hash, inputs, Type::InventoryId, inventory);
    if (valid(inventory, Type::InventoryId)) {
        const std::uint64_t count_args[] = {inventory.raw, tobacco, 0};
        std::snprintf(inputs, sizeof(inputs), "{\"inventory_id\":%u,\"item_hash\":%u,\"p2\":false}",
                      inventory.raw, tobacco);
        record(out, "indian_tobacco.count", count_hash, inputs, Type::NonnegativeInt,
               invoke(count_hash, count_args, 3));
    } else {
        std::snprintf(inputs, sizeof(inputs), "{\"inventory_id\":null,\"item_hash\":%u,\"p2\":false}", tobacco);
        record(out, "indian_tobacco.count", count_hash, inputs, Type::NonnegativeInt, {});
    }
    out.append("]}");
    if (!out.ok && size >= 5) std::memcpy(buffer, "null", 5);
    return out.ok;
}
} // namespace diagnostics
