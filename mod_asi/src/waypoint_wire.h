#pragma once

#include "waypoint_queue.h"
#include <cstdint>
#include <string_view>

namespace waypoint::wire {
constexpr std::size_t request_size = 97;
constexpr std::size_t token_size = 64;
constexpr unsigned short port = 29000;

enum class Op { session = 0, submit = 1, status = 2 };
struct Request {
    Op op;
    std::uint64_t epoch;
    std::uint64_t id;
    Point point;
};

inline std::uint64_t little(const char* src, unsigned count) {
    std::uint64_t value = 0;
    for (unsigned i = 0; i < count; ++i)
        value |= static_cast<std::uint64_t>(static_cast<unsigned char>(src[i])) << (8 * i);
    return value;
}

inline double coordinate(const char* src) {
    const auto u = little(src, 4);
    return static_cast<double>(u < 0x80000000ULL ? static_cast<std::int64_t>(u) :
                               static_cast<std::int64_t>(u) - 0x100000000LL) / 100.0;
}

inline std::optional<Request> parse(std::string_view raw, std::string_view token) {
    if (raw.size() != request_size || token.size() != token_size) return std::nullopt;
    unsigned mismatch = 0;
    for (std::size_t i = 0; i < token_size; ++i)
        mismatch |= static_cast<unsigned char>(raw[5 + i] ^ token[i]);
    if (mismatch || raw.substr(0, 4) != "RWP1") return std::nullopt;
    const auto op = static_cast<unsigned char>(raw[4]);
    if (op > static_cast<unsigned>(Op::status)) return std::nullopt;
    Request r{static_cast<Op>(op), little(raw.data() + 69, 8), little(raw.data() + 77, 8),
              {coordinate(raw.data() + 85), coordinate(raw.data() + 89),
               coordinate(raw.data() + 93)}};
    if (r.op == Op::session && (r.epoch != 0 || r.id != 0)) return std::nullopt;
    if (r.op != Op::session && (r.epoch == 0 || r.id == 0 || r.id > Queue::max_id))
        return std::nullopt;
    if (r.op != Op::submit && (r.point.x != 0 || r.point.y != 0 || r.point.z != 0))
        return std::nullopt;
    return r;
}

inline const char* name(State state) {
    switch (state) {
        case State::disabled: return "disabled";
        case State::invalid: return "invalid";
        case State::busy: return "busy";
        case State::stale_id: return "stale_id";
        case State::conflict: return "conflict";
        case State::queued: return "queued";
        case State::running: return "running";
        case State::expired: return "expired";
        case State::not_story: return "not_story";
        case State::dispatched: return "dispatched";
        case State::unconfirmed: return "unconfirmed";
        default: return "unknown_id";
    }
}
} // namespace waypoint::wire
