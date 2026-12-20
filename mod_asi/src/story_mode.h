#pragma once

enum class NativeBool { Unknown, No, Yes };

constexpr NativeBool checked_bool(unsigned int value) {
    return value == 0 ? NativeBool::No : value == 1 ? NativeBool::Yes : NativeBool::Unknown;
}

constexpr bool allow_story_sample(NativeBool active_session, NativeBool in_session,
                                  NativeBool network_game, NativeBool player_playing) {
    return active_session == NativeBool::No && in_session == NativeBool::No
        && network_game == NativeBool::No && player_playing == NativeBool::Yes;
}
