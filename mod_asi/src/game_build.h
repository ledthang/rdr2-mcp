#pragma once

namespace game_build {
// The caller supplies the loaded RDR2.exe's four numeric file-version parts,
// or nullptr if the fixed version resource could not be verified.
constexpr bool matches_1_0_1491_50(const unsigned* version) {
    return version && version[0] == 1 && version[1] == 0 &&
        version[2] == 1491 && version[3] == 50;
}
}
