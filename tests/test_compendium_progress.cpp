#include "compendium_progress.h"
#include <cstdlib>
#include <string>

static void expect(bool ok) { if (!ok) std::abort(); }

int main() {
    using namespace compendium_progress;
    expect(!observed_count(nullptr));
    for (std::uint64_t n : {0ULL, 1ULL, 100ULL, 4096ULL, 4097ULL, 0xffffffffULL}) {
        const auto value = observed_count(&n);
        expect(value.has_value() == (n <= 4096));
        if (value) expect(static_cast<std::uint64_t>(*value) == n);
    }
    std::uint64_t tick = 1;
    auto now = [&] { return tick; };
    std::size_t calls = 0;
    const auto read = [&](std::uint64_t hash, const char* key) -> std::optional<int> {
        expect(calls < categories.size() + 1);
        if (calls < categories.size()) {
            expect(hash == count_native && std::string(key) == categories[calls].native_key);
            ++calls;
            return calls == 2 ? std::optional<int>{} : std::optional<int>{0};
        }
        expect(hash == gangs_goal_native && std::string(key) == "GANGS");
        ++calls;
        return 6;
    };
    auto blocked = sample(false, true, read, now);
    expect(!blocked.discovered[0] && calls == 0);
    blocked = sample(true, false, read, now);
    expect(!blocked.discovered[0] && calls == 0);
    auto result = sample(true, true, read, now);
    expect(calls == 8 && result.discovered[0] == 0 && !result.discovered[1]);
    expect(result.gangs_goal == 6);
    char json[768];
    expect(serialize(result, json, sizeof(json)));
    const std::string body(json);
    expect(body.find("\"state\":\"partial\"") != std::string::npos);
    expect(body.find("\"animals\":{\"discovered\":0,\"story_completion_goal\":50}") != std::string::npos);
    expect(body.find("\"equipment\":{\"discovered\":null,\"story_completion_goal\":10}") != std::string::npos);
    expect(body.find("\"gangs\":{\"discovered\":0,\"story_completion_goal\":6}") != std::string::npos);
    char core[1024] = "{\"in_game\":true}";
    const auto size = std::strlen(core);
    expect(!append_sample(core, size + 3, size, body));
    expect(std::string(core) == "{\"in_game\":true}");
    expect(append_sample(core, sizeof(core), size, body));
    expect(std::string(core) == "{\"in_game\":true,\"compendium\":" + body + "}");
    calls = 0;
    result = sample(true, true, [&](auto hash, const char* key) {
        ++calls;
        expect(hash == count_native && std::string(key) == "ANIMALS");
        tick += work_budget_ms;
        return std::optional<int>{12};
    }, now);
    expect(calls == 1 && result.discovered[0] == 12 && !result.discovered[1] && !result.gangs_goal);
    expect(serialize(blocked, json, sizeof(json)));
    expect(std::string(json).find("\"state\":\"unavailable\"") != std::string::npos);
    expect(!serialize(result, json, 8) && json[0] == '\0');
}
