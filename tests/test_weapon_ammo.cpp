#include "weapon_ammo.h"
#include <climits>
#include <cstring>

int main() {
    char out[256] = {};
    unsigned calls = 0;
    auto count = [&](std::uint32_t hash) -> int {
        ++calls;
        if (hash == 0x64356159U) return 0;
        if (hash == 0x4970588DU) return -1;
        return 23;
    };
    if (!weapon_ammo::build(out, sizeof(out), 0x4A25B008U, count)) return 1;
    if (calls != 5 || !std::strstr(out, "\"family\":\"revolver\"") ||
        !std::strstr(out, "\"reported_type_hash\":\"0x4A25B008\"") ||
        !std::strstr(out, "\"regular\":0") || !std::strstr(out, "\"express\":null") ||
        !std::strstr(out, "\"split_point\":23")) return 2;
    calls = 0;
    if (weapon_ammo::build(out, sizeof(out), 0xDEADBEEFU, count) ||
        calls != 0 || std::strcmp(out, "null")) return 3;
    // Every listed subtype selects exactly its own family.
    for (const auto& family : weapon_ammo::families) {
        for (std::size_t i = 0; i < family.size; ++i) {
            calls = 0;
            if (weapon_ammo::find_family(family.types[i].hash) != &family) return 4;
            if (!weapon_ammo::build(out, sizeof(out), family.types[i].hash,
                    [&](std::uint32_t) { ++calls; return INT_MAX; }) ||
                calls != family.size || !std::strstr(out, "2147483647")) return 5;
        }
    }
    char short_buffer[100] = {};
    if (weapon_ammo::build(short_buffer, sizeof(short_buffer), 0x64356159U, count) ||
        std::strcmp(short_buffer, "null")) return 6;
    return 0;
}
