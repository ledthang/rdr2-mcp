#include "story_progress.h"
#include <cstdlib>
#include <cstring>
#include <limits>

static void expect(bool ok) { if (!ok) std::abort(); }
int main() {
    int int_calls = 0, float_calls = 0;
    const auto read_int = [&](auto* id, auto* value) {
        ++int_calls;
        expect(id->base == 0x362E5B2F && id->permutation == 0x1FBA9E8F);
        expect(id->pad0 == 0 && id->pad1 == 0);
        value->value = 0;
        return true;
    };
    const auto read_float = [&](auto* id, auto* value) {
        ++float_calls;
        expect(id->base == 0x486CDCFF && !id->permutation);
        expect(id->pad0 == 0 && id->pad1 == 0);
        value->value = 23.5f;
        return true;
    };
    auto o = story_progress::observe(false, true, read_int, read_float);
    expect(!o.required_completed && !o.completion_percent);
    o = story_progress::observe(true, false, read_int, read_float);
    expect(!o.required_completed && !o.completion_percent && int_calls == 0 && float_calls == 0);

    o = story_progress::observe(true, true, read_int, read_float);
    expect(int_calls == 1 && float_calls == 1);
    expect(o.required_completed == 0 && o.completion_percent == 23.5f);

    char json[256];
    expect(story_progress::format(json, sizeof(json), o));
    expect(std::strstr(json, "\"required_missions_completed_raw\":0"));
    expect(std::strstr(json, "\"total_completion_percent_raw\":23.500000"));
    expect(std::strstr(json, "\"chapter\":null"));
    expect(!story_progress::format(json, 3, o));

    for (int v : {-1, 0, 1, 107, 108}) {
        auto r = [v](auto*, auto* dst) { dst->value = v; return true; };
        o = story_progress::observe(true, true, r, read_float);
        expect(o.required_completed.has_value() == (v >= 0 && v <= 107));
    }
    for (float v : {-1.0f, 0.0f, 10.0f, 100.0f, 101.0f,
                    (std::numeric_limits<float>::quiet_NaN)(),
                    (std::numeric_limits<float>::infinity)()}) {
        auto r = [v](auto*, auto* dst) { dst->value = v; return true; };
        o = story_progress::observe(true, true, read_int, r);
        expect(o.completion_percent.has_value() == (v >= 0 && v <= 100));
    }
    const auto no_write = [](auto*, auto*) { return true; };
    const auto failed = [](auto*, auto* dst) { dst->value = 0; return false; };
    o = story_progress::observe(true, true, no_write, failed);
    expect(!o.required_completed && !o.completion_percent);
    expect(story_progress::format(json, sizeof(json), o) && std::strcmp(json, "null") == 0);
    o = story_progress::observe(true, true, failed, read_float);
    expect(!o.required_completed && o.completion_percent == 23.5f);
    expect(story_progress::format(json, sizeof(json), o));
    expect(std::strstr(json, "\"required_missions_completed_raw\":null"));
}
