#pragma once
#include "game_build.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <optional>

namespace camp_ledger {
struct Tier {
    const char* name;
    int field;
    unsigned max_level;
};

// Fixed scalar fields in the documented build, no pointer traversal or scan.
constexpr int base = 40 + 4283;
constexpr int donations_field = 324;
constexpr std::array<Tier, 8> tiers{{
    {"lodging", 321, 3}, {"provisions", 318, 3}, {"medicine", 319, 3},
    {"munitions", 320, 3}, {"leather_working_tools", 315, 1}, {"horse_station", 322, 1},
    {"chicken_coop", 313, 1}, {"boat", 314, 1},
}};

template<class Read>
void build(char* output, std::size_t capacity, bool enabled, const unsigned* version, Read read) {
    constexpr char unavailable[] = "{\"available\":false}";
    std::snprintf(output, capacity, "%s", unavailable);
    if (!enabled || !game_build::matches_1_0_1491_50(version)) return;
    std::array<unsigned, tiers.size()> raw{};
    for (std::size_t i = 0; i < tiers.size(); ++i) {
        const auto value = read(base + tiers[i].field);
        if (!value || *value < 1 || *value > tiers[i].max_level + 1) return;
        raw[i] = *value;
    }

    std::size_t used = 0;
    const auto append = [&](const char* format, auto... args) {
        const auto n = std::snprintf(output + used, capacity - used, format, args...);
        if (n < 0 || static_cast<std::size_t>(n) >= capacity - used) return false;
        used += static_cast<std::size_t>(n);
        return true;
    };
    bool ok = append("{\"available\":true,\"layout_build\":\"1.0.1491.50\"");
    for (std::size_t i = 0; ok && i < tiers.size(); ++i) {
        ok = append(",\"%s\":{\"raw\":%u,\"level\":%u,\"max_level\":%u}",
                    tiers[i].name, raw[i], raw[i] - 1, tiers[i].max_level);
    }
    if (ok) {
        const auto donation = read(base + donations_field);
        // The ledger binds a signed nonnegative integral value. Keep it raw.
        if (donation && *donation <= 0x7fffffffu)
            ok = append(",\"camp_money_donated_raw\":%u}", *donation);
        else
            ok = append(",\"camp_money_donated_raw\":null}");
    }
    if (!ok) std::snprintf(output, capacity, "%s", unavailable);
}
}
