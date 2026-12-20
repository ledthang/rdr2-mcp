#pragma once
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <optional>

namespace horse_cargo {
inline constexpr std::uint32_t pelt_capacity = 3;

// HorsePeltIn has an input u8 capacity at offset zero. Reserve more than
// the largest published layout and never inspect undocumented entry padding.
template<class Invoke>
std::optional<std::uint32_t> ObservePeltCount(int horse, Invoke invoke) {
    if (horse <= 0) return std::nullopt;
    alignas(std::uint64_t) std::uint8_t buffer[256]{};
    buffer[0] = static_cast<std::uint8_t>(pelt_capacity);
    const auto count = invoke(0x6F43C351A5D51E2FULL, horse,
                              reinterpret_cast<std::uint64_t>(buffer));
    return count && *count <= pelt_capacity ? count : std::nullopt;
}

// NativeDB GET_CARRIED_ATTACHED_INFO_FOR_SLOT (32-byte script struct).
// Slots 5/6/7 are horse left/right/back in the documented TASK_CARRIABLE enum.
template<class Invoke>
void BuildHorseCargo(char* out, std::size_t capacity, int horse, Invoke invoke) {
    if (horse <= 0) {
        snprintf(out, capacity, "{\"state\":\"unavailable\",\"coverage\":\"attachments_and_bounded_pelt_count\"}");
        return;
    }
    struct alignas(8) AttachedInfo {
        uint64_t model, carry_config, slot, entity;
    };
    static_assert(sizeof(AttachedInfo) == 32);
    const auto count = ObservePeltCount(horse, invoke);
    char pile[112] = "{\"state\":\"unavailable\",\"capacity\":3}";
    if (count)
        snprintf(pile, sizeof(pile),
            "{\"state\":\"observed\",\"observed_count\":%u,\"capacity\":%u,\"at_capacity\":%s}",
            *count, pelt_capacity, *count == pelt_capacity ? "true" : "false");
    const int opened = snprintf(out, capacity,
        "{\"state\":\"partial\",\"coverage\":\"attachments_and_bounded_pelt_count\","
        "\"pelt_stack\":%s,\"slots\":[", pile);
    if (opened < 0 || static_cast<std::size_t>(opened) >= capacity) return;
    std::size_t used = static_cast<std::size_t>(opened);
    for (int slot = 5; slot <= 7; ++slot) {
        AttachedInfo info{};
        const auto native_result = invoke(0x608BC6A6AACD5036ULL,
            reinterpret_cast<uint64_t>(&info), horse, slot, 0);
        const bool observed = native_result && *native_result == 1
            && static_cast<uint32_t>(info.slot) == static_cast<uint32_t>(slot);
        const auto model = static_cast<uint32_t>(info.model);
        const auto config = static_cast<uint32_t>(info.carry_config);
        const auto entity = static_cast<int>(info.entity);
        const char* skinning_quality = "null";
        if (observed && model && entity > 0) {
            const uint64_t candidate = static_cast<uint64_t>(entity);
            if (invoke(0xD42BD6EB2E0F1677ULL, candidate) == 1 &&
                invoke(0xCF8176912DDA4EA5ULL, candidate) == 1 &&
                invoke(0xB980061DA992779DULL, candidate) == 0) {
                const auto quality = invoke(0x7BCC6087D130312AULL, candidate);
                if (quality) {
                    switch (*quality) {
                    case 0: skinning_quality = "\"low\""; break;
                    case 1: skinning_quality = "\"medium\""; break;
                    case 2: skinning_quality = "\"high\""; break;
                    default: break;
                    }
                }
            }
        }
        // No safely verified empty semantics, stack quantity or item receipt.
        const int n = observed && model && entity > 0
            ? snprintf(out + used, capacity - used,
                "%s{\"slot\":%d,\"state\":\"observed\",\"model_hash\":\"0x%08X\","
                "\"carry_config_hash\":\"0x%08X\",\"skinning_quality\":%s}",
                slot == 5 ? "" : ",", slot, model, config, skinning_quality)
            : snprintf(out + used, capacity - used,
                "%s{\"slot\":%d,\"state\":\"unavailable\"}", slot == 5 ? "" : ",", slot);
        if (n < 0 || static_cast<std::size_t>(n) >= capacity - used) {
            snprintf(out, capacity, "{\"state\":\"unavailable\",\"coverage\":\"attachments_and_bounded_pelt_count\"}");
            return;
        }
        used += static_cast<std::size_t>(n);
    }
    if (capacity - used < sizeof("]}"))
        snprintf(out, capacity, "{\"state\":\"unavailable\",\"coverage\":\"attachments_and_bounded_pelt_count\"}");
    else
        snprintf(out + used, capacity - used, "]}");
}

}
