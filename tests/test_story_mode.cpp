#include "story_mode.h"
#include "story_cache.h"

using B = NativeBool;
static_assert(checked_bool(0) == B::No && checked_bool(1) == B::Yes);
static_assert(checked_bool(2) == B::Unknown);
static_assert(allow_story_sample(B::No, B::No, B::No, B::Yes));
static_assert(!allow_story_sample(B::Yes, B::No, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::Yes, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::No, B::Yes, B::Yes));
static_assert(!allow_story_sample(B::Unknown, B::No, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::Unknown, B::No, B::Yes));
static_assert(!allow_story_sample(B::No, B::No, B::Unknown, B::Yes));
static_assert(!allow_story_sample(B::No, B::No, B::No, B::Unknown));
static_assert(!allow_story_sample(B::No, B::No, B::No, B::No));
constexpr bool cache_regression() {
    story_cache::Refresh cache;
    const story_cache::Identity arthur{0, 100}, john{0, 200}, other{1, 200};
    if (!cache.needs_refresh(arthur, 1)) return false;
    for (int i = 0; i < 4; ++i)
        if (cache.needs_refresh(arthur, 1)) return false;
    if (!cache.needs_refresh(arthur, 1)) return false;
    if (!cache.needs_refresh(john, 1) || !cache.needs_refresh(other, 1)) return false;
    if (!cache.needs_refresh(other, -1) || cache.needs_refresh(other, -1)) return false;
    cache.invalidate(); // final Story denial: same identity on reentry still refreshes
    if (!cache.needs_refresh(other, -1) || cache.needs_refresh(other, -1)) return false;
    if (!cache.needs_refresh({}, 1) || !cache.needs_refresh(other, 1)) return false;
    return !arthur.matches(john) && !john.matches(other) && other.matches(other);
}
static_assert(cache_regression());
int main() { return 0; }
