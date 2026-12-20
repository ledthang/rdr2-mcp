#include "story_mode.h"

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
int main() { return 0; }
