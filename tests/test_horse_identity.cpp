#include "horse_identity.h"

int main() {
    using namespace horse_identity;
    int queries = 0;
    auto lookup = [&](int mount) { ++queries; return mount; };
    auto valid = [](int mount) { return mount > 1; };
    auto ridden = [&] { return lookup(3); };
    auto active = [&] { return lookup(2); };
    auto owned = [&] { return lookup(1); };
    auto last = [&] { return lookup(4); };
    auto missing = [] { return 0; };
    if (select(true, ridden, active, owned, last, valid).handle != 3 || queries != 1) return 1;
    const auto a = select(false, ridden, active, owned, last, valid);
    if (a.handle != 2 || std::strcmp(a.source, "active") || queries != 2) return 2;
    const auto l = select(false, ridden, missing, owned, last, valid);
    if (l.handle != 4 || std::strcmp(l.source, "last_ridden")) return 3;
    if (select(false, ridden, missing, owned, missing, valid).handle) return 4;
    const std::uint64_t zero = 0, half = 0x3F000000u, over = 0x40000000u, nan = 0x7FC00000u;
    if (normalized_stamina<std::uint64_t>(nullptr) || normalized_stamina(&over) ||
        normalized_stamina(&nan) || normalized_stamina(&zero) != 0.0f ||
        normalized_stamina(&half) != 0.5f) return 5;
    return 0;
}
