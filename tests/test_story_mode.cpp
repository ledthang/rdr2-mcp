#include "story_mode.h"
#include "story_cache.h"
#include "horse_cargo.h"
#include <cstring>
#include <initializer_list>
#include <optional>

using B = NativeBool;
static_assert(checked_bool(0) == B::No && checked_bool(1) == B::Yes);
static_assert(checked_bool(2) == B::Unknown);
static_assert(allow_story_sample(B::No, B::No, B::No, B::Yes));
static_assert(!allow_story_sample(B::Yes, B::No, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::Yes, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::No, B::Yes, B::Yes));
static_assert(!allow_story_sample(B::Unknown, B::No, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::Unknown, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::No, B::Unknown, B::Yes));
static_assert(!allow_story_sample(B::No, B::No, B::No, B::Unknown));
static_assert(!allow_story_sample(B::No, B::No, B::No, B::No));
constexpr bool cache_regression() {
    story_cache::Refresh cache;
    const story_cache::Identity arthur{0, 100}, john{0, 200}, other{1, 200};
    if (!cache.needs_refresh(arthur, 1)) return false;
    for (int i = 0; i < 4; ++i)
        if (cache.needs_refresh(arthur, 1)) return false;
    if (!cache.needs_refresh(arthur, 1)) return false;
    if (!cache.needs_refresh(john, 1) || !cache.needs_refresh(other, 1)) return false;
    if (!cache.needs_refresh(other, -1) || cache.needs_refresh(other, -1)) return false;
    cache.invalidate(); // final Story denial: same identity on reentry still refreshes
    if (!cache.needs_refresh(other, -1) || cache.needs_refresh(other, -1)) return false;
    if (!cache.needs_refresh({}, 1) || !cache.needs_refresh(other, 1)) return false;
    return !arthur.matches(john) && !john.matches(other) && other.matches(other);
}
static_assert(cache_regression());
constexpr bool diagnostic_transition_regression() {
    story_cache::DiagnosticCadence cache;
    const story_cache::Identity arthur{0, 100}, john{0, 200}, other{1, 200};
    if (cache.track(arthur) || !cache.begin_probe(arthur, 0, 1000)) return false;
    if (!cache.track(john) || cache.accepts(arthur) || !cache.accepts(john)) return false;
    if (cache.begin_probe(john, 250, 1000) || !cache.begin_probe(john, 1000, 1000)) return false;
    if (cache.accepts(other) || cache.accepts({})) return false;
    cache.invalidate();
    if (cache.accepts(john) || cache.track(john) || cache.begin_probe(john, 1999, 1000)) return false;
    if (!cache.begin_probe(john, 2000, 1000)) return false;
    if (!cache.track(other) || cache.begin_probe(other, 2000, 1000)) return false;
    return cache.accepts(other) && !cache.accepts(john);
}
static_assert(diagnostic_transition_regression());
int main() {
    int pile_calls = 0;
    for (const auto observed : {std::optional<std::uint32_t>{0}, std::optional<std::uint32_t>{3},
                               std::optional<std::uint32_t>{4}, std::optional<std::uint32_t>{0xffffffffu},
                               std::optional<std::uint32_t>{}}) {
        const auto probe = [&](std::uint64_t hash, int mount,
                               std::uint64_t address) -> std::optional<std::uint32_t> {
            ++pile_calls;
            if (hash != 0x6F43C351A5D51E2FULL || mount != 7 || address % alignof(std::uint64_t))
                return 99;
            auto* out = reinterpret_cast<std::uint8_t*>(address);
            if (out[0] != 3) return 99;
            for (std::size_t n = 1; n < 128; ++n)
                if (out[n] != 0) return 99;
            out[127] = 255; // Highest byte of the largest published layout fits.
            return observed;
        };
        if (horse_cargo::ObservePeltCount(0, probe)) return 3;
        const auto expected = observed && *observed <= 3 ? observed : std::nullopt;
        if (horse_cargo::ObservePeltCount(7, probe) != expected) return 4;
    }
    if (pile_calls != 5) return 5;
    char payload[768];
    int calls = 0;
    const auto invoke = [&](std::uint64_t hash, auto... values) -> std::optional<std::uint32_t> {
        const std::uint64_t args[] = {static_cast<std::uint64_t>(values)...};
        ++calls;
        switch (hash) {
        case 0x6F43C351A5D51E2FULL:
            return sizeof...(values) == 2 ? std::optional<std::uint32_t>{3} : std::nullopt;
        case 0x608BC6A6AACD5036ULL:
            if (sizeof...(values) != 4) return std::nullopt;
            if (args[2] == 5) return std::nullopt;
            else {
                const std::uint64_t record[] = {1, 2, args[2], args[2] == 6 ? 0u : 42u};
                std::memcpy(reinterpret_cast<void*>(args[0]), record, sizeof record);
                return 1;
            }
        case 0xD42BD6EB2E0F1677ULL:
        case 0xCF8176912DDA4EA5ULL: return 1;
        case 0xB980061DA992779DULL: return 0;
        case 0x7BCC6087D130312AULL: return 2;
        default: return std::nullopt;
        }
    };
    horse_cargo::BuildHorseCargo(payload, sizeof payload, 0, invoke);
    if (calls || std::strstr(payload, "\"slots\"")) return 1;
    horse_cargo::BuildHorseCargo(payload, sizeof payload, 7, invoke);
    if (calls != 8 ||
        !std::strstr(payload, "\"coverage\":\"attachments_only\"") ||
        !std::strstr(payload, "\"observed_count\":3,\"capacity\":3,\"at_capacity\":true") ||
        !std::strstr(payload, "\"slot\":5,\"state\":\"unavailable\"") ||
        !std::strstr(payload, "\"slot\":6,\"state\":\"unavailable\"") ||
        !std::strstr(payload, "\"slot\":7,\"state\":\"observed\"") ||
        !std::strstr(payload, "\"skinning_quality\":\"high\"")) return 2;
    return 0;
}
