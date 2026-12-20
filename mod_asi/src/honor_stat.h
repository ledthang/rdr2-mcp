#pragma once
#include <cstdint>
#include <limits>
#include <optional>

namespace honor_stat {
// The first word is the stat-name hash; the second field and padding
// stay zero. Explicit padding keeps each native output in its own storage.
struct alignas(8) StatId {
    std::uint32_t key;
    std::uint32_t reserved[3]{};
};
constexpr std::int32_t missing = (std::numeric_limits<std::int32_t>::min)();
struct alignas(8) StatValue {
    std::int32_t value = missing;
    std::uint32_t reserved = 0;
};
static_assert(sizeof(StatId) == 16 && sizeof(StatValue) == 8);

template<class Invoke>
std::optional<std::int32_t> observe(bool enabled, bool exact_build,
                                    std::uint32_t key, Invoke invoke) {
    if (!enabled || !exact_build || !key) return std::nullopt;
    StatId id{key};
    StatValue result{};
    if (!invoke(&id, &result) || result.value < -320 || result.value > 320)
        return std::nullopt;
    return result.value;
}
}
