#include "diagnostics.h"
#include <iostream>
#include <string>
#include <vector>

int main() {
    char payload[diagnostics::capacity];
    const unsigned version[] = {1, 0, 1491, 50};
    unsigned calls = 0;
    bool inputs_ok = true;
    const auto invoke = [&](uint64_t hash, const uint64_t* args, size_t count) {
        ++calls;
        // Check each group has only expected fixed inputs and argument counts.
        if (calls <= 10) {
            const bool horseman = calls <= 5;
            const unsigned index = (calls - 1) % 5;
            constexpr uint64_t hashes[] = {0x58CB53DB63F84DE9ULL, 0x58CB53DB63F84DEAULL,
                0x808712E428F697B8ULL, 0x77B97A827739D434ULL, 0x04DAC3929796EB87ULL};
            inputs_ok &= hash == hashes[index] && count == (index < 2 ? 1 : 2) &&
                args[0] == (horseman ? diagnostics::horseman : diagnostics::hunter);
            if (count == 2) inputs_ok &= args[1] == (horseman ? diagnostics::horseman_rabbit : diagnostics::hunter_rabbit);
            if (index == 2) return diagnostics::Result{true, 0xFFFFFFFFU, 7};
            if (index == 3) return diagnostics::Result{false, 0, 1};
            if (index == 4) return diagnostics::Result{true, 2, 2}; // invalid BOOL, not coerced to true
            return diagnostics::Result{true, 1, 0};
        }
        if (calls == 11) {
            inputs_ok &= hash == 0x13D234A2A3F66E63ULL && count == 1 && args[0] == 42;
            return diagnostics::Result{true, 1, 1};
        }
        inputs_ok &= hash == 0xE787F05DFC977BDEULL && count == 3 && args[0] == 1 &&
            args[1] == diagnostics::tobacco && args[2] == 0;
        return diagnostics::Result{true, 3, 1};
    };
    if (!diagnostics::build(payload, sizeof(payload), version, 42, invoke) ||
        calls != diagnostics::max_probes || !inputs_ok) return 1;
    const std::string data(payload);
    for (auto expected : {"\"game_build\":\"1.0.1491.50\"", "\"raw_u32\":4294967295,\"result\":null,\"valid\":false",
                          "\"raw_u32\":2,\"result\":null,\"valid\":false",
                          "\"raw_u32\":null,\"result\":null,\"valid\":false",
                          "\"raw_u32\":3,\"result\":3,\"valid\":true"}) {
        if (data.find(expected) == std::string::npos) {
            std::cerr << "Missing " << expected << '\n';
            return 2;
        }
    }

    unsigned unavailable_calls = 0;
    const auto unavailable = [&](uint64_t, const uint64_t*, size_t) {
        ++unavailable_calls;
        return diagnostics::Result{};
    };
    if (!diagnostics::build(payload, sizeof(payload), nullptr, 42, unavailable) ||
        unavailable_calls != diagnostics::max_probes - 1) return 3;
    const std::string missing(payload);
    if (missing.find("\"game_build\":null") == missing.npos ||
        missing.find("\"inventory_id\":null") == missing.npos) return 4;
    char small[8];
    if (diagnostics::build(small, sizeof(small), nullptr, 42, unavailable) ||
        std::string(small) != "null") return 5;
    return 0;
}
