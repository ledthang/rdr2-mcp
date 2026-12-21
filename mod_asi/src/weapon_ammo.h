#pragma once
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace weapon_ammo {
// Fixed Story Mode catalog. The native-reported type, not a weapon model
// guess, selects the one family to sample. No caller-supplied hashes.
struct AmmoType { const char* key; std::uint32_t hash; };
struct Family { const char* name; const AmmoType* types; std::size_t size; };

inline constexpr AmmoType revolver[] = {
    {"regular", 0x64356159U}, {"express", 0x4970588DU},
    {"explosive", 0x04A8EFBBU}, {"high_velocity", 0x83C5E860U},
    {"split_point", 0x4A25B008U},
};
inline constexpr AmmoType pistol[] = {
    {"regular", 0x743D4F54U}, {"express", 0x31E2AD5BU},
    {"explosive", 0x46A648C2U}, {"high_velocity", 0xABD96830U},
    {"split_point", 0x0E163B80U},
};
inline constexpr AmmoType repeater[] = {
    {"regular", 0xB0B80B9AU}, {"express", 0xDD871DC8U},
    {"explosive", 0x9C8B6796U}, {"high_velocity", 0x0DCBE210U},
    {"split_point", 0x44750C88U},
};
inline constexpr AmmoType rifle[] = {
    {"regular", 0x0D05319FU}, {"express", 0x62A11A4BU},
    {"explosive", 0x6D926443U}, {"high_velocity", 0x6ECB67F9U},
    {"split_point", 0x0BEFA5B2U},
};
inline constexpr AmmoType shotgun[] = {
    {"regular", 0x90083D3BU}, {"incendiary", 0xBFCB2621U},
    {"slug", 0x12C60041U}, {"explosive_slug", 0x2314B32AU},
};

template<std::size_t N>
constexpr Family make_family(const char* name, const AmmoType (&types)[N]) {
    static_assert(N <= 5, "fixed ammo read budget");
    return {name, types, N};
}
inline constexpr Family families[] = {
    make_family("revolver", revolver), make_family("pistol", pistol),
    make_family("repeater", repeater), make_family("rifle", rifle),
    make_family("shotgun", shotgun),
};

inline const Family* find_family(std::uint32_t reported_type) {
    for (const auto& family : families)
        for (std::size_t i = 0; i < family.size; ++i)
            if (family.types[i].hash == reported_type) return &family;
    return nullptr;
}

inline bool set_null(char* out, std::size_t capacity) {
    if (capacity < sizeof("null")) return false;
    std::memcpy(out, "null", sizeof("null"));
    return false;
}

// count() returns -1 for a missing/negative native result, otherwise the
// observed integer count. Zero is meaningful. Unsupported types do not read.
template<class Count>
bool build(char* out, std::size_t capacity, std::uint32_t reported_type, Count count) {
    if (capacity < sizeof("null")) return false;
    const Family* family = find_family(reported_type);
    if (!family) return set_null(out, capacity);
    int n = std::snprintf(out, capacity,
        "{\"family\":\"%s\",\"coverage\":\"catalog_only\",\"reported_type_hash\":\"0x%08X\",\"counts\":{",
        family->name, static_cast<unsigned>(reported_type));
    if (n < 0 || static_cast<std::size_t>(n) >= capacity) return set_null(out, capacity);
    std::size_t pos = static_cast<std::size_t>(n);
    for (std::size_t i = 0; i < family->size; ++i) {
        const int value = count(family->types[i].hash);
        char value_json[16] = "null";
        if (value >= 0) std::snprintf(value_json, sizeof(value_json), "%d", value);
        n = std::snprintf(out + pos, capacity - pos, "%s\"%s\":%s",
                          i == 0 ? "" : ",", family->types[i].key, value_json);
        if (n < 0 || static_cast<std::size_t>(n) >= capacity - pos) return set_null(out, capacity);
        pos += static_cast<std::size_t>(n);
    }
    n = std::snprintf(out + pos, capacity - pos, "}}");
    if (n < 0 || static_cast<std::size_t>(n) >= capacity - pos) return set_null(out, capacity);
    return true;
}
}
