#include "state_bounty.h"
#include <cstdlib>
#include <cstring>
#include <vector>

static void require(bool condition) { if (!condition) std::abort(); }

int main() {
    const unsigned supported[] = {1, 0, 1491, 50};
    const unsigned unsupported[] = {1, 0, 1491, 51};
    constexpr char unavailable[] = "{\"state\":\"unavailable\",\"by_state\":null}";
    char output[384];
    std::vector<int> calls;
    bool deny_mode = false, bad_count = false, partial = false, no_data = false;
    auto read = [&](int slot) -> std::optional<std::uint32_t> {
        calls.push_back(slot);
        switch (slot) {
            case 1572899: return deny_mode ? 0u : 0xffffffffu;
            case 398: return bad_count ? 5u : 6u;
            case 399: return no_data ? std::nullopt : std::optional<std::uint32_t>{0};
            case 411: return no_data ? std::nullopt : std::optional<std::uint32_t>{partial ? 0xffffffffu : 12345u};
            case 423: return no_data ? std::nullopt : std::optional<std::uint32_t>{partial ? 150001u : 150000u};
            case 435: return no_data || partial ? std::nullopt : std::optional<std::uint32_t>{1};
            case 447: return no_data ? std::nullopt : std::optional<std::uint32_t>{4500};
            default: std::abort(); // No unrelated/global pointer traversal, sixth ordinal or scan.
        }
    };
    for (const auto* version : {static_cast<const unsigned*>(nullptr), unsupported}) {
        state_bounty::build(output, sizeof(output), true, version, read);
        require(calls.empty() && std::strcmp(output, unavailable) == 0);
    }
    state_bounty::build(output, sizeof(output), false, supported, read);
    require(calls.empty() && std::strcmp(output, unavailable) == 0);
    deny_mode = true;
    state_bounty::build(output, sizeof(output), true, supported, read);
    require(calls == std::vector<int>{1572899} && std::strcmp(output, unavailable) == 0);
    deny_mode = false; bad_count = true; calls.clear();
    state_bounty::build(output, sizeof(output), true, supported, read);
    require(calls == (std::vector<int>{1572899, 398}) && std::strcmp(output, unavailable) == 0);
    bad_count = false; calls.clear();
    state_bounty::build(output, sizeof(output), true, supported, read);
    require(calls == (std::vector<int>{1572899, 398, 399, 411, 423, 435, 447}));
    require(std::strcmp(output, "{\"state\":\"observed\",\"layout_build\":\"1.0.1491.50\",\"source\":\"post_office_story_slots\",\"unit\":\"cents\",\"by_state\":{\"ambarino\":0,\"new_hanover\":12345,\"lemoyne\":150000,\"west_elizabeth\":1,\"new_austin\":4500}}") == 0);
    partial = true; calls.clear();
    state_bounty::build(output, sizeof(output), true, supported, read);
    require(calls.size() == 7 && std::strstr(output, "\"state\":\"partial\"") &&
            std::strstr(output, "\"ambarino\":0,\"new_hanover\":null,\"lemoyne\":null,\"west_elizabeth\":null,\"new_austin\":4500"));
    no_data = true;
    state_bounty::build(output, sizeof(output), true, supported, read);
    require(std::strcmp(output, unavailable) == 0);
    no_data = false; partial = false;
    char short_output[64];
    state_bounty::build(short_output, sizeof(short_output), true, supported, read);
    require(std::strcmp(short_output, unavailable) == 0);
    auto no_sdk = [](int) -> std::optional<std::uint32_t> { return std::nullopt; };
    state_bounty::build(output, sizeof(output), true, supported, no_sdk);
    require(std::strcmp(output, unavailable) == 0);
}
