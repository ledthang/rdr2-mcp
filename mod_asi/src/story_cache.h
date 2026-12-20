#pragma once
#include <cstdint>

namespace story_cache {
struct Identity {
    int player = -1;
    int ped = 0;
    constexpr bool valid() const { return player >= 0 && ped > 0; }
    constexpr bool matches(Identity other) const {
        return valid() && other.valid() && player == other.player && ped == other.ped;
    }
};

// Game-thread only. Caller invalidates whenever a sample is discarded.
class Refresh {
    Identity identity_{};
    int inventory_ = -1;
    unsigned age_ = 0;

public:
    constexpr void invalidate() { identity_ = {}; inventory_ = -1; age_ = 0; }

    // Refresh at once on identity/slot change, otherwise after five polls.
    constexpr bool needs_refresh(Identity identity, int inventory) {
        if (!identity.valid()) {
            invalidate();
            return true;
        }
        if (!identity_.matches(identity) || inventory != inventory_ || ++age_ >= 5) {
            identity_ = identity;
            inventory_ = inventory;
            age_ = 0;
            return true;
        }
        return false;
    }
};

// Game-thread only. A Story identity transition invalidates diagnostic data,
// but never resets the rate limit or permits an earlier native probe.
class DiagnosticCadence {
    Identity identity_{};
    std::uint64_t last_probe_ = 0;
    bool probed_ = false;

public:
    constexpr void invalidate() { identity_ = {}; }

    constexpr bool track(Identity now) {
        if (identity_.matches(now)) return false;
        const bool had_identity = identity_.valid();
        identity_ = now.valid() ? now : Identity{};
        return had_identity;
    }

    constexpr bool accepts(Identity now) const { return identity_.matches(now); }

    constexpr bool begin_probe(Identity now, std::uint64_t tick, std::uint64_t interval) {
        if (!accepts(now) || (probed_ && tick - last_probe_ < interval)) return false;
        last_probe_ = tick;
        probed_ = true;
        return true;
    }
};
}
