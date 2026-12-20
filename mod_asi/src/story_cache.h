#pragma once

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
}
