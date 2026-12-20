#pragma once

#include <cstddef>
#include <cstring>
#include <mutex>

template <typename Mutex, std::size_t Capacity>
class SnapshotStore {
public:
    struct Snapshot {
        unsigned long long sequence = 0;
        unsigned long long captured_at_unix_ms = 0;
        unsigned long long generation = 0;
        char payload[Capacity] = "null";
    };

    void publish(const char* payload, unsigned long long captured_at_unix_ms,
                 unsigned long long generation) {
        const auto size = std::strlen(payload);
        if (size >= Capacity) return;
        std::lock_guard<Mutex> guard(lock_);
        std::memcpy(state_.payload, payload, size + 1);
        state_.captured_at_unix_ms = captured_at_unix_ms;
        if (!state_.sequence) state_.generation = generation;
        ++state_.sequence;
    }

    Snapshot read() {
        std::lock_guard<Mutex> guard(lock_);
        return state_;
    }

private:
    Mutex lock_{};
    Snapshot state_{};
};
