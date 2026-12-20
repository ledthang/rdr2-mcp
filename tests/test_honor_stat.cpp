#include "honor_stat.h"
#include <cstdlib>

static void expect(bool ok) { if (!ok) std::abort(); }

int main() {
    int calls = 0;
    auto valid = [&](auto* id, auto* v) {
        ++calls;
        expect(id->key == 7 && !id->reserved[0] && !id->reserved[1] && !id->reserved[2]);
        expect(v->value == honor_stat::missing);
        v->value = 0;
        return true;
    };
    expect(!honor_stat::observe(false, true, 7, valid));
    expect(!honor_stat::observe(true, false, 7, valid));
    expect(!honor_stat::observe(true, true, 0, valid));
    expect(calls == 0);
    expect(honor_stat::observe(true, true, 7, valid) == 0);
    expect(calls == 1);
    for (const int v : {-321, -320, -1, 0, 320, 321}) {
        auto raw = [v](auto*, auto* out) { out->value = v; return true; };
        const auto result = honor_stat::observe(true, true, 7, raw);
        expect(result.has_value() == (v >= -320 && v <= 320));
        if (result) expect(*result == v);
    }
    expect(!honor_stat::observe(true, true, 7, [](auto*, auto*) { return true; }));
    expect(!honor_stat::observe(true, true, 7, [](auto*, auto* v) {
        v->value = 0; return false;
    }));
}
