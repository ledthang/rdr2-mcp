#pragma once
#include <cstdint>
#include <cstring>
#include <optional>

namespace horse_identity {
struct Selection { int handle; const char* source; };
template<class Ridden, class Active, class Owned, class Last, class Valid>
Selection select(bool riding, Ridden ridden, Active active, Owned owned, Last last, Valid valid) {
    if (riding) {
        const int r = ridden();
        if (r > 0 && valid(r)) return {r, "ridden"};
    }
    const int a = active();
    if (a > 0 && valid(a)) return {a, "active"};
    const int o = owned();
    if (o > 0 && valid(o)) return {o, "owned"};
    const int l = last();
    if (l > 0 && valid(l)) return {l, "last_ridden"};
    return {0, "unavailable"};
}
template<class Word>
std::optional<float> normalized_stamina(const Word* raw) {
    if (!raw) return std::nullopt;
    const auto bits = static_cast<std::uint32_t>(raw[0]);
    float ratio;
    static_assert(sizeof ratio == sizeof bits);
    std::memcpy(&ratio, &bits, sizeof ratio);
    if (ratio >= 0.0f && ratio <= 1.0f) return ratio;
    return std::nullopt;
}
}
