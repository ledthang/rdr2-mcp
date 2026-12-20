#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string_view>
#include <type_traits>

namespace nearby {
constexpr int pool_limit = 32;
constexpr std::size_t result_limit = 8;
constexpr double radius = 100.0;
constexpr std::uint64_t interval_ms = 2000;
constexpr std::uint64_t budget_ms = 5;
struct Point { double x, y, z; };
inline bool valid(Point point) {
    return std::isfinite(point.x) && std::isfinite(point.y) && std::isfinite(point.z) &&
        std::fabs(point.x) <= 100000 && std::fabs(point.y) <= 100000 && std::fabs(point.z) <= 100000;
}

struct Animal {
    std::uint32_t species = 0;
    Point position{};
    int quality = -1;
    int compendium_observed = -1;
    double distance = 0;
};
struct Sample {
    bool available = false;
    std::uint64_t captured_ms = 0;
    std::array<Animal, result_limit> animals{};
    std::size_t size = 0;
};

// Append one trusted, serialized sample without modifying the core if it
// is incomplete, malformed at the boundary, or has insufficient space.
inline bool append_sample(char* core, std::size_t capacity, std::size_t size,
                          std::string_view sample) {
    constexpr std::string_view prefix = ",\"nearby_animals\":";
    if (size <= 2 || size >= capacity || core[0] != '{' ||
        core[size - 1] != '}' || core[size] != '\0' ||
        sample.size() < 2 || sample.front() != '{' || sample.back() != '}' ||
        capacity - size <= prefix.size() || capacity - size - prefix.size() <= sample.size())
        return false;
    char* next = core + size - 1;
    std::memcpy(next, prefix.data(), prefix.size());
    next += prefix.size();
    std::memcpy(next, sample.data(), sample.size());
    next += sample.size();
    *next++ = '}';
    *next = '\0';
    return true;
}

template <class Enumerate, class Inspect, class CheckStory, class Clock,
          class Observe = std::nullptr_t>
Sample scan(Point origin, int player, std::uint64_t start, Enumerate enumerate, Inspect inspect,
            CheckStory in_story, Clock now, Observe observe = nullptr) {
    Sample result{};
    if (!valid(origin) || player <= 0 || !in_story())
        return result;
    std::array<int, pool_limit> handles{};
    std::array<int, result_limit> retained{};
    const int count = enumerate(handles.data(), pool_limit);
    if (count < 0 || count > pool_limit || now() - start >= budget_ms)
        return result;
    int inspected = 0;
    for (int i = 0; i < count && now() - start < budget_ms; ++i) {
        const int handle = handles[i];
        if (handle <= 0 || handle == player ||
                std::find(handles.begin(), handles.begin() + i, handle) != handles.begin() + i)
            continue;
        Animal candidate{};
        ++inspected;
        if (!inspect(handle, candidate) || candidate.species == 0 || !valid(candidate.position))
            continue;
        const double dx = candidate.position.x - origin.x, dy = candidate.position.y - origin.y;
        const double dz = candidate.position.z - origin.z;
        const double squared = dx * dx + dy * dy + dz * dz;
        if (squared > radius * radius) continue;
        candidate.distance = std::sqrt(squared);
        if (candidate.quality < 0 || candidate.quality > 2) candidate.quality = -1;
        const auto first = result.animals.begin(), last = first + result.size;
        const auto index = static_cast<std::size_t>(std::upper_bound(first, last, candidate.distance,
            [](double distance, const Animal& animal) { return distance < animal.distance; }) - first);
        if (index == result_limit) continue;
        if (result.size < result_limit) ++result.size;
        std::move_backward(first + index, first + result.size - 1, first + result.size);
        std::move_backward(retained.begin() + index, retained.begin() + result.size - 1,
                           retained.begin() + result.size);
        retained[index] = handle;
        result.animals[index] = candidate;
    }
    if (!in_story() || (inspected == 0 && count != 0 && now() - start >= budget_ms))
        return Sample{};
    if constexpr (!std::is_same_v<Observe, std::nullptr_t>) {
        for (std::size_t i = 0; i < result.size && now() - start < budget_ms; ++i) {
            const int observed = observe(retained[i]);
            if (observed == 0 || observed == 1) result.animals[i].compendium_observed = observed;
        }
        if (!in_story()) return Sample{};
    }
    result.available = true;
    result.captured_ms = start;
    return result;
}
}
