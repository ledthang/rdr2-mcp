#include "camp_ledger.h"
#include <cstdlib>
#include <cstring>
void require(bool value) { if (!value) std::abort(); }

int main() {
    char output[1024];
    const unsigned supported[] = {1, 0, 1491, 50};
    const unsigned newer[] = {1, 0, 1491, 51};
    unsigned calls = 0;
    auto read = [&](int id) -> std::optional<std::uint32_t> {
        ++calls;
        if (id == camp_ledger::base + camp_ledger::donations_field) return 0;
        for (const auto& tier : camp_ledger::tiers)
            if (id == camp_ledger::base + tier.field)
                return tier.max_level + 1;
        std::abort();
    };
    for (const unsigned* version : {static_cast<const unsigned*>(nullptr), newer}) {
        camp_ledger::build(output, sizeof(output), true, version, read);
        require(calls == 0 && std::strcmp(output, "{\"available\":false}") == 0);
    }
    camp_ledger::build(output, sizeof(output), false, supported, read);
    require(calls == 0 && std::strcmp(output, "{\"available\":false}") == 0);
    camp_ledger::build(output, sizeof(output), true, supported, read);
    require(calls == 9 && std::strstr(output, "\"layout_build\":\"1.0.1491.50\"") &&
            std::strstr(output, "\"lodging\":{\"raw\":4,\"level\":3,\"max_level\":3}") &&
            std::strstr(output, "\"camp_money_donated_raw\":0"));
    auto unknown = [](int) -> std::optional<std::uint32_t> { return std::nullopt; };
    camp_ledger::build(output, sizeof(output), true, supported, unknown);
    require(std::strcmp(output, "{\"available\":false}") == 0);
    auto bad = [](int id) -> std::optional<std::uint32_t> {
        if (id == camp_ledger::base + camp_ledger::donations_field) return 0xffffffffu;
        return 1;
    };
    camp_ledger::build(output, sizeof(output), true, supported, bad);
    require(std::strstr(output, "\"camp_money_donated_raw\":null") != nullptr);
    char short_output[32];
    camp_ledger::build(short_output, sizeof(short_output), true, supported, read);
    require(std::strcmp(short_output, "{\"available\":false}") == 0);
}
