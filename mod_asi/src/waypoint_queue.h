#pragma once

#include <cmath>
#include <cstdint>
#include <mutex>
#include <optional>

namespace waypoint {

struct Point {
    double x;
    double y;
    double z = 0;
};

enum class State { disabled, invalid, busy, stale_id, conflict, queued, running, expired,
                   not_story, dispatched, unconfirmed, unknown_id };

struct Receipt {
    std::uint64_t id;
    State state;
};

class Queue {
public:
    static constexpr std::uint64_t max_id = 9007199254740991ULL; // exact JSON/JS integer
    static constexpr std::uint64_t max_wait_ms = 2000;
    static constexpr double coordinate_limit = 10000.0; // absolute safety cap, not a map extent

    explicit Queue(bool enabled = false) : enabled_(enabled) {}

    Receipt submit(std::uint64_t id, Point point, std::uint64_t now_ms) {
        std::lock_guard<std::mutex> guard(mutex_);
        if (!enabled_) return {id, State::disabled};
        if (id == 0 || id > max_id || !valid(point)) return {id, State::invalid};
        expire(now_ms);
        if (entry_) {
            if (id == entry_->id) {
                if (point.x != entry_->point.x || point.y != entry_->point.y ||
                    point.z != entry_->point.z)
                    return {id, State::conflict};
                return {id, entry_->state};
            }
            if (id < entry_->id) return {id, State::stale_id};
            if (entry_->state == State::queued || entry_->state == State::running)
                return {id, State::busy};
        }
        entry_ = Entry{id, point, now_ms, State::queued};
        return {id, State::queued};
    }

    Receipt status(std::uint64_t id, std::uint64_t now_ms) {
        std::lock_guard<std::mutex> guard(mutex_);
        if (!enabled_) return {id, State::disabled};
        expire(now_ms);
        if (!entry_ || id > entry_->id) return {id, State::unknown_id};
        if (id < entry_->id) return {id, State::stale_id};
        return {id, entry_->state};
    }

    std::uint64_t last_id() {
        std::lock_guard<std::mutex> guard(mutex_);
        return entry_ ? entry_->id : 0;
    }

    // Only the registered game-thread callback may call this method. The verifier
    // must read current game state, never an earlier telemetry sample. The effect
    // runs outside the mutex; other callers can see running but cannot re-claim.
    template <typename VerifyStory, typename Dispatch>
    void tick(std::uint64_t now_ms, VerifyStory&& verify_story, Dispatch&& dispatch) {
        std::optional<Entry> claimed;
        {
            std::lock_guard<std::mutex> guard(mutex_);
            expire(now_ms);
            if (!enabled_ || !entry_ || entry_->state != State::queued) return;
            entry_->state = State::running;
            claimed = entry_;
        }

        State result = State::unconfirmed;
        try {
            if (!verify_story()) result = State::not_story;
            else if (dispatch(claimed->point)) result = State::dispatched;
        } catch (...) {
            // An effect can fail after it has begun. Never retry automatically.
        }

        std::lock_guard<std::mutex> guard(mutex_);
        entry_->state = result;
    }

private:
    struct Entry {
        std::uint64_t id;
        Point point;
        std::uint64_t submitted_ms;
        State state;
    };

    static bool valid(Point point) {
        return std::isfinite(point.x) && std::isfinite(point.y) && std::isfinite(point.z) &&
               std::abs(point.x) <= coordinate_limit && std::abs(point.y) <= coordinate_limit &&
               std::abs(point.z) <= coordinate_limit;
    }

    void expire(std::uint64_t now_ms) {
        if (entry_ && entry_->state == State::queued &&
            (now_ms < entry_->submitted_ms || now_ms - entry_->submitted_ms >= max_wait_ms))
            entry_->state = State::expired;
    }

    const bool enabled_;
    std::mutex mutex_;
    std::optional<Entry> entry_;
};

} // namespace waypoint
