#include "nearby_animals.h"
#include <cstdlib>
#include <limits>

void expect(bool value) { if (!value) std::abort(); }

int main() {
    char empty[40] = "{}";
    expect(!nearby::append_sample(empty, sizeof(empty), 2, "{}"));
    char combined[60] = "{\"horse_cargo\":null}";
    const auto length = std::strlen(combined);
    expect(!nearby::append_sample(combined, length + 2, length, "{}"));
    expect(!nearby::append_sample(combined, sizeof(combined), length - 1, "{}"));
    expect(!nearby::append_sample(combined, sizeof(combined), length, "null"));
    expect(std::strcmp(combined, "{\"horse_cargo\":null}") == 0);
    expect(nearby::append_sample(combined, sizeof(combined), length, "{}"));
    expect(std::strcmp(combined, "{\"horse_cargo\":null,\"nearby_animals\":{}}") == 0);
    std::uint64_t now = 1000;
    bool story = true;
    int calls = 0;
    auto clock = [&] { return now; };
    auto mode = [&] { return story; };
    auto enumerate = [](int* out, int capacity) {
        expect(capacity == nearby::pool_limit);
        out[0] = 1; out[1] = -2; out[2] = 3; out[3] = 3; out[4] = 4;
        out[5] = 5; out[6] = 6; out[7] = 7;
        return 8;
    };
    auto inspect = [&](int handle, nearby::Animal& animal) {
        ++calls;
        animal.species = static_cast<unsigned>(handle);
        animal.position = {double(handle == 3 ? 40 : 20), 0, 0};
        animal.quality = handle == 3 ? 2 : 9;
        if (handle == 5) animal.position.x = 101;
        if (handle == 6) animal.position.z = std::numeric_limits<double>::quiet_NaN();
        return handle != 7;
    };
    auto sample = nearby::scan({0,0,0}, 1, now, enumerate, inspect, mode, clock);
    expect(sample.available && sample.size == 2 && calls == 5);
    expect(sample.animals[0].species == 4 && sample.animals[0].quality == -1);
    expect(sample.animals[1].species == 3 && sample.animals[1].distance == 40);
    for (int invalid : {-1, nearby::pool_limit + 1}) {
        auto bad = [invalid](int*, int) { return invalid; };
        expect(!nearby::scan({0,0,0}, 1, now, bad, inspect, mode, clock).available);
    }
    auto full = [](int* out, int capacity) {
        for (int i=0; i<capacity; ++i) out[i] = i+2;
        return capacity;
    };
    auto all = [](int handle, nearby::Animal& animal) {
        animal.species = static_cast<unsigned>(handle);
        animal.position = {double(50-handle), 0, 0};
        return true;
    };
    sample = nearby::scan({0,0,0}, 1, now, full, all, mode, clock);
    expect(sample.size == nearby::result_limit && sample.animals[0].species == 33);
    auto delayed = [&](int*, int) { now += nearby::budget_ms; return 0; };
    expect(!nearby::scan({0,0,0}, 1, now, delayed, inspect, mode, clock).available);
    int observations = 0;
    auto observe = [&](int handle) {
        ++observations;
        if (handle == 4) return 0;
        return handle == 3 ? 1 : 9;
    };
    sample = nearby::scan({0,0,0}, 1, now, enumerate, inspect, mode, clock, observe);
    expect(sample.available && observations == 2);
    expect(sample.animals[0].compendium_observed == 0 && sample.animals[1].compendium_observed == 1);
    sample = nearby::scan({0,0,0}, 1, now, full, all, mode, clock, observe);
    expect(sample.animals[0].compendium_observed == -1 && observations == 2 + static_cast<int>(nearby::result_limit));
    auto limited_observe = [&](int) { now += nearby::budget_ms; return 1; };
    sample = nearby::scan({0,0,0}, 1, now, enumerate, inspect, mode, clock, limited_observe);
    expect(sample.available && sample.animals[0].compendium_observed == 1 &&
           sample.animals[1].compendium_observed == -1);
    auto mode_loss = [&](int) { story = false; return 1; };
    expect(!nearby::scan({0,0,0}, 1, now, enumerate, inspect, mode, clock, mode_loss).available);
    story = true;
    const auto before = calls;
    story = false;
    expect(!nearby::scan({0,0,0}, 1, now, enumerate, inspect, mode, clock).available);
    expect(calls == before);
    story = true;
    auto ending = [&](int*, int) { story = false; return 0; };
    expect(!nearby::scan({0,0,0}, 1, now, ending, inspect, mode, clock).available);
}
