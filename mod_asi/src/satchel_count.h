#pragma once
#include <cstdint>
#include <cstdio>

namespace satchel_count {
// Missing return pointers and negative sentinels never synthesize a zero.
template<class Word>
int append(char* out, std::size_t capacity, const Word* result,
           const char* catalog_key, bool first_item) {
    if (!result) return 0;
    const auto count = static_cast<std::int32_t>(static_cast<std::uint32_t>(result[0]));
    if (count < 0) return 0;
    const int n = std::snprintf(out, capacity, "%s\"%s\":%d",
                               first_item ? "" : ",", catalog_key, count);
    return n >= 0 && static_cast<std::size_t>(n) < capacity ? n : -1;
}
}
