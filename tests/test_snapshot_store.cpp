#include "snapshot_store.h"
#include "satchel_count.h"

#include <atomic>
#include <cstdio>
#include <thread>

int main() {
    using Word = std::uint64_t;
    char counts[64] = "untouched";
    const Word canonical = 1;
    const Word foreign_ids[] = {0, 2, 5, 6, 0xFFFFFFFFu, 0x12345678u};
    if (satchel_count::story_inventory_id<Word>(nullptr) != -1 ||
        satchel_count::story_inventory_id(&canonical) != 1) return 12;
    for (const auto foreign_id : foreign_ids)
        if (satchel_count::story_inventory_id(&foreign_id) != -1) return 13;
    const Word negative = 0xFFFFFFFFu, zero = 0, positive = 3;
    if (satchel_count::append<Word>(counts, sizeof counts, nullptr, "x", true) ||
        std::strcmp(counts, "untouched") != 0) return 8;
    if (satchel_count::append(counts, sizeof counts, &negative, "x", true) ||
        std::strcmp(counts, "untouched") != 0) return 9;
    if (satchel_count::append(counts, sizeof counts, &zero, "x", true) != 5 ||
        std::strcmp(counts, "\"x\":0") != 0) return 10;
    if (satchel_count::append(counts, sizeof counts, &positive, "x", false) != 6 ||
        std::strcmp(counts, ",\"x\":3") != 0) return 11;

    SnapshotStore<std::mutex, 96> store;
    auto initial = store.read();
    if (initial.sequence != 0 || std::strcmp(initial.payload, "null") != 0) return 1;

    constexpr unsigned long long last = 20000;
    std::atomic<int> ready{0};
    std::atomic<bool> good{true};
    auto reader = [&] {
        ++ready;
        unsigned long long seen = 0;
        do {
            const auto snap = store.read();
            char expected[96];
            std::snprintf(expected, sizeof(expected), "{\"seq\":%llu}", snap.sequence);
            if (snap.sequence < seen || (snap.sequence &&
                (snap.captured_at_unix_ms != 10000 + snap.sequence ||
                 snap.generation != 100001 || std::strcmp(snap.payload, expected) != 0))) {
                good = false;
            }
            seen = snap.sequence;
        } while (seen < last);
    };
    std::thread first(reader), second(reader);
    while (ready != 2) std::this_thread::yield();
    for (unsigned long long seq = 1; seq <= last; ++seq) {
        char payload[96];
        std::snprintf(payload, sizeof(payload), "{\"seq\":%llu}", seq);
        store.publish(payload, 10000 + seq, 100000 + seq);
    }
    first.join();
    second.join();
    return good ? 0 : 1;
}
