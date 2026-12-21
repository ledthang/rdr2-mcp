/**
 * RDR2_MCP_Bridge - Native In-Game ScriptHook Telemetry Bridge for RDR2
 * Exposes real-time game state over a local HTTP server at http://127.0.0.1:28999
 * Built with pure Win32 + C runtime (zero C++ stdlib DLL dependencies).
 */

#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <winver.h>
#include <atomic>
#include <stdio.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <math.h>
#include <cmath>
#include "bridge_http.h"
#include "diagnostics.h"
#include "snapshot_store.h"
#include "nearby_animals.h"
#include "compendium_progress.h"
#include "game_build.h"
#include "state_bounty.h"
#include "honor_stat.h"
#include "story_progress.h"
#include "story_mode.h"
#include "horse_identity.h"
#include "story_cache.h"
#include "camp_ledger.h"
#include "horse_cargo.h"
#include "satchel_count.h"
#include "waypoint_wire.h"
#include "weapon_ammo.h"

#pragma comment(lib, "ws2_32.lib")

typedef uint64_t UINT64;

struct NativeVec3 {
    float x;
    uint32_t _pad0;
    float y;
    uint32_t _pad1;
    float z;
    uint32_t _pad2;
};

// ScriptHookRDR2 dynamic exports
typedef void (*fn_scriptRegister_t)(HMODULE, void (*)());
typedef void (*fn_scriptUnregister_t)(HMODULE);
typedef void (*fn_scriptWait_t)(DWORD);
typedef void (*fn_nativeInit_t)(UINT64);
typedef void (*fn_nativePush64_t)(UINT64);
typedef UINT64* (*fn_nativeCall_t)();
typedef UINT64* (*fn_getGlobalPtr_t)(int);

static fn_scriptRegister_t   fn_scriptRegister   = nullptr;
static fn_scriptUnregister_t fn_scriptUnregister = nullptr;
static fn_scriptWait_t       fn_scriptWait       = nullptr;
static fn_nativeInit_t       fn_nativeInit       = nullptr;
static fn_nativePush64_t     fn_nativePush64     = nullptr;
static fn_nativeCall_t       fn_nativeCall       = nullptr;
static fn_getGlobalPtr_t     fn_getGlobalPtr     = nullptr;

static HMODULE          g_hModule = nullptr;
static std::atomic<bool> g_running{true};
static volatile LONG    g_inTick = 0;
static std::atomic<bool> g_server_started{false};
static std::atomic<bool> g_http_ready{false};
static std::atomic<bool> g_waypoint_ready{false};

struct SnapshotLock {
    SRWLOCK value = SRWLOCK_INIT;
    void lock() { AcquireSRWLockExclusive(&value); }
    void unlock() { ReleaseSRWLockExclusive(&value); }
};

using PedEnumerator = int (*)(int*, int);
static PedEnumerator fn_worldGetAllPeds = nullptr;
static bool g_nearby_enabled = false;
static nearby::Sample g_nearby_sample{};
static std::uint64_t g_nearby_last_ms = 0;
static int g_nearby_last_ped = 0;
static int g_nearby_last_player = -1;

static constexpr size_t SNAPSHOT_CAPACITY = 16384;
static SnapshotStore<SnapshotLock, SNAPSHOT_CAPACITY> g_snapshots;
static SnapshotStore<SnapshotLock, diagnostics::capacity> g_diagnostic_snapshots;
static std::atomic<bool> g_diagnostics_enabled{false};
static unsigned g_game_file_version[4]{};
static bool g_game_file_version_known = false;
static bool g_honor_stat_enabled = false;
static bool g_state_bounty_enabled = false;
static bool g_camp_ledger_enabled = false;
static bool g_compendium_progress_enabled = false;
static bool g_story_progress_enabled = false;
static story_cache::DiagnosticCadence g_diagnostic_cache; // ScriptMain fiber only
static unsigned long long g_story_generation = 0; // ScriptMain fiber only

static story_cache::Refresh g_story_sections;

static const int SERVER_PORT = 28999;

// Lowercase Jenkins One-At-A-Time hash
static uint32_t joaat(const char* str) {
    uint32_t hash = 0;
    while (*str) {
        unsigned char c = (unsigned char)*str++;
        if (c >= 'A' && c <= 'Z') c += 32;
        hash += c;
        hash += (hash << 10);
        hash ^= (hash >> 6);
    }
    hash += (hash << 3);
    hash ^= (hash >> 11);
    hash += (hash << 15);
    return hash;
}

static inline UINT64 pack_float(float f) {
    UINT64 v = 0;
    memcpy(&v, &f, sizeof(float));
    return v;
}

static inline float unpack_float(UINT64 v) {
    float f = 0.0f;
    memcpy(&f, &v, sizeof(float));
    return f;
}

// ScriptHook native invocation helpers (must ONLY be called from ScriptMain fiber)
static int call_int_0(UINT64 hash) {
    fn_nativeInit(hash);
    UINT64* r = fn_nativeCall();
    return r ? (int)(int64_t)r[0] : 0;
}

static uint32_t call_u32_0(UINT64 hash) {
    fn_nativeInit(hash);
    UINT64* r = fn_nativeCall();
    return r ? (uint32_t)r[0] : 0;
}

static int call_int_1(UINT64 hash, UINT64 a0) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    UINT64* r = fn_nativeCall();
    return r ? (int)(int64_t)r[0] : 0;
}

static uint32_t call_u32_1(UINT64 hash, UINT64 a0) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    UINT64* r = fn_nativeCall();
    return r ? (uint32_t)r[0] : 0;
}

static int call_int_2(UINT64 hash, UINT64 a0, UINT64 a1) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    fn_nativePush64(a1);
    UINT64* r = fn_nativeCall();
    return r ? (int)(int64_t)r[0] : 0;
}

static int call_int_3(UINT64 hash, UINT64 a0, UINT64 a1, UINT64 a2) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    fn_nativePush64(a1);
    fn_nativePush64(a2);
    UINT64* r = fn_nativeCall();
    return r ? (int)(int64_t)r[0] : -1;
}

static int call_int_4(UINT64 hash, UINT64 a0, UINT64 a1, UINT64 a2, UINT64 a3) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    fn_nativePush64(a1);
    fn_nativePush64(a2);
    fn_nativePush64(a3);
    UINT64* r = fn_nativeCall();
    return r ? (int)(int64_t)r[0] : 0;
}

static int call_int_5(UINT64 hash, UINT64 a0, UINT64 a1, UINT64 a2, UINT64 a3, UINT64 a4) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    fn_nativePush64(a1);
    fn_nativePush64(a2);
    fn_nativePush64(a3);
    fn_nativePush64(a4);
    UINT64* r = fn_nativeCall();
    return r ? (int)(int64_t)r[0] : 0;
}

static float call_float_1(UINT64 hash, UINT64 a0) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    UINT64* r = fn_nativeCall();
    return r ? unpack_float(r[0]) : 0.0f;
}

static float call_float_3f(UINT64 hash, float f0, float f1, float f2) {
    fn_nativeInit(hash);
    fn_nativePush64(pack_float(f0));
    fn_nativePush64(pack_float(f1));
    fn_nativePush64(pack_float(f2));
    UINT64* r = fn_nativeCall();
    return r ? unpack_float(r[0]) : 0.0f;
}

static uint32_t call_zone_at_coords(float x, float y, float z, int zoneType,
                                    bool* read = nullptr) {
    if (read) *read = false;
    if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) return 0;
    fn_nativeInit(0x43AD8FC02B429D33ULL); // ZONE::_GET_MAP_ZONE_AT_COORDS
    fn_nativePush64(pack_float(x));
    fn_nativePush64(pack_float(y));
    fn_nativePush64(pack_float(z));
    fn_nativePush64((UINT64)(int64_t)zoneType);
    UINT64* r = fn_nativeCall();
    if (read) *read = r != nullptr;
    return r ? (uint32_t)r[0] : 0;
}

static void call_vec3_0(UINT64 hash, float* out_x, float* out_y, float* out_z) {
    fn_nativeInit(hash);
    UINT64* r = fn_nativeCall();
    if (r) {
        *out_x = unpack_float(r[0]);
        *out_y = unpack_float(r[1]);
        *out_z = unpack_float(r[2]);
    }
}

static void call_vec3_3(UINT64 hash, UINT64 a0, UINT64 a1, UINT64 a2, float* out_x, float* out_y, float* out_z) {
    fn_nativeInit(hash);
    fn_nativePush64(a0);
    fn_nativePush64(a1);
    fn_nativePush64(a2);
    UINT64* r = fn_nativeCall();
    if (r) {
        *out_x = unpack_float(r[0]);
        *out_y = unpack_float(r[1]);
        *out_z = unpack_float(r[2]);
    }
}

struct NamedHash {
    const char* name;
    uint32_t hash;
};

static const NamedHash WEAPONS_TABLE[] = {
    {"Cattleman Revolver", 0x169F59F7U},
    {"Schofield Revolver", 0x7BBD1FF6U},
    {"Double-Action Revolver", 0x0797FBF5U},
    {"Volcanic Pistol", 0x020D13FFU},
    {"Semi-Auto Pistol", 0x657065D6U},
    {"Mauser Pistol", 0x8580C63EU},
    {"M1899 Pistol", 0x5B78B8DDU},
    {"Carbine Repeater", 0xF5175BA1U},
    {"Lancaster Repeater", 0xA84762ECU},
    {"Litchfield Repeater", 0x95B24592U},
    {"Evans Repeater", 0x7194721EU},
    {"Varmint Rifle", 0xDDF7BC1EU},
    {"Springfield Rifle", 0x63F46DE6U},
    {"Bolt-Action Rifle", 0x772C8DD6U},
    {"Rolling Block Rifle", 0xE1D2B317U},
    {"Carcano Rifle", 0x53944780U},
    {"Double-Barreled Shotgun", 0x6DFA071BU},
    {"Sawed-Off Shotgun", 0x1765A8F8U},
    {"Pump-Action Shotgun", 0x31B7B9FEU},
    {"Semi-Auto Shotgun", 0x6D9BB970U},
    {"Repeating Shotgun", 0x63CA782AU},
    {"Bow", 0x88A8505CU},
    {"Lasso", 0x7A8A724AU}
};

static const char* ARROW_TYPES[] = {
    "AMMO_ARROW",
    "AMMO_ARROW_SMALL_GAME",
    "AMMO_ARROW_IMPROVED",
    "AMMO_ARROW_POISON",
    "AMMO_ARROW_FIRE",
    "AMMO_ARROW_DYNAMITE"
};

struct InventoryQuery {
    const char* key;
    const char* item_id;
};

static const InventoryQuery INVENTORY_TABLE[] = {
    {"buck_antler_trinket", "PROVISION_TRINKET_BUCK_ANTLER"},
    {"ram_horn_trinket", "PROVISION_TRINKET_RAM_HORN"},
    {"wolf_heart_trinket", "PROVISION_TRINKET_WOLF_HEART"},
    {"elk_antler_trinket", "PROVISION_TRINKET_ELK_ANTLER"},
    {"beaver_tooth_trinket", "PROVISION_TRINKET_BEAVER_TOOTH"},
    {"fox_claw_trinket", "PROVISION_TRINKET_FOX_CLAW"},
    {"coyote_fang_trinket", "PROVISION_TRINKET_COYOTE_FANG"},
    {"panther_eye_trinket", "PROVISION_TRINKET_PANTHER_EYE"},
    {"pronghorn_trinket", "PROVISION_TRINKET_PRONGHORN_ANTLER"},
    {"tatanka_bison_trinket", "PROVISION_TRINKET_TATANKA_BISON_HORN"},
    {"legendary_buck_antlers", "PROVISION_BUCK_ANTLERS_LEGENDARY"},
    {"gold_bar", "PROVISION_GOLD_BAR"},
    {"gold_nugget", "PROVISION_GOLD_NUGGET"},
    {"health_cure", "CONSUMABLE_MEDICINE"},
    {"health_cure_alt", "CONSUMABLE_HEALTH_CURE"},
    {"potent_health_cure", "CONSUMABLE_POTENT_MEDICINE"},
    {"potent_health_cure_alt", "CONSUMABLE_POTENT_HEALTH_CURE"},
    {"snake_oil", "CONSUMABLE_SNAKE_OIL"},
    {"potent_snake_oil", "CONSUMABLE_POTENT_SNAKE_OIL"},
    {"miracle_tonic", "CONSUMABLE_TONIC"},
    {"potent_miracle_tonic", "CONSUMABLE_POTENT_TONIC"},
    {"horse_reviver", "CONSUMABLE_HORSE_REVIVER"},
    {"oregano", "CONSUMABLE_HERB_OREGANO"},
    {"creeping_thyme", "CONSUMABLE_HERB_CREEPING_THYME"},
    {"wild_mint", "CONSUMABLE_HERB_WILD_MINT"},
    {"indian_tobacco", "CONSUMABLE_HERB_INDIAN_TOBACCO"},
    {"raw_big_game_meat", "PROVISION_BIG_GAME_MEAT"},
    {"raw_gristly_mutton", "PROVISION_GRISTLY_MUTTON"},
    {"raw_mature_venison", "PROVISION_MATURE_VENISON"},
    {"raw_prime_beef", "PROVISION_PRIME_BEEF"},
    {"rabbit_pelt_standard", "PROVISION_RABBIT_PELT"},
    {"rabbit_pelt_poor", "PROVISION_RABBIT_PELT_POOR"},
    {"rabbit_pelt_perfect", "PROVISION_RABBIT_PELT_PRISTINE"}
};

struct ChallengeCategory {
    const char* key;
    const char* root_id;
};

static const ChallengeCategory CHALLENGE_CATEGORIES[] = {
    {"bandit",         "SP_CHAL_BAND_ROOT"},
    {"explorer",       "SP_CHAL_EXPL_ROOT"},
    {"gambler",        "SP_CHAL_GAMB_ROOT"},
    {"herbalist",      "SP_CHAL_HERB_ROOT"},
    {"horseman",       "SP_CHAL_HORSE_ROOT"},
    {"master_hunter",  "SP_CHAL_HUNT_ROOT"},
    {"sharpshooter",   "SP_CHAL_SHOT_ROOT"},
    {"survivalist",    "SP_CHAL_SURV_ROOT"},
    {"weapons_expert", "SP_CHAL_WEAP_ROOT"}
};

struct ChallengeGoal {
    uint8_t cat_idx;
    uint8_t rank;
    const char* goal_id;
};

static const ChallengeGoal CHALLENGE_GOALS[] = {
    // 0: Bandit
    {0,  1, "ACW_BAND_RANK_01_TOWNSFOLK"},
    {0,  2, "ACW_BAND_RANK_02_COACHROBBERIES"},
    {0,  3, "ACW_BAND_RANK_03_SHOPROBBERIES"},
    {0,  4, "ACW_BAND_RANK_04_COACHESROBBEDINADAY"},
    {0,  5, "ACW_BAND_RANK_05_HIGHESTBOUNTY"},
    {0,  6, "ACW_BAND_RANK_06_HORSESFENCED"},
    {0,  7, "ACW_BAND_RANK_07_STEALCASH"},
    {0,  8, "ACW_BAND_RANK_08_WAGONSFENCED"},
    {0,  9, "ACW_BAND_RANK_09_HOGTIEDTRAINTRACKS"},
    {0, 10, "ACW_BAND_RANK_10_TRAINROBBERIES"},
    // 1: Explorer
    {1,  1, "ACW_EXPL_RANK_01_TREASURE"},
    {1,  2, "ACW_EXPL_RANK_02_TREASURE"},
    {1,  3, "ACW_EXPL_RANK_03_TREASURE"},
    {1,  4, "ACW_EXPL_RANK_04_TREASURE"},
    {1,  5, "ACW_EXPL_RANK_05_TREASURE"},
    {1,  6, "ACW_EXPL_RANK_06_TREASURE"},
    {1,  7, "ACW_EXPL_RANK_07_TREASURE"},
    {1,  8, "ACW_EXPL_RANK_08_TREASURE"},
    {1,  9, "ACW_EXPL_RANK_09_TREASURE"},
    {1, 10, "ACW_EXPL_RANK_10_TREASURE"},
    // 2: Gambler
    {2,  1, "ACW_GAMB_RANK_01_POKER"},
    {2,  2, "ACW_GAMB_RANK_02_BLACKJACK"},
    {2,  3, "ACW_GAMB_RANK_03_FIVEFINGERFILLET"},
    {2,  4, "ACW_GAMB_RANK_04_POKER_FNS"},
    {2,  4, "ACW_GAMB_RANK_04_POKER_SDN"},
    {2,  4, "ACW_GAMB_RANK_04_POKER_VAL"},
    {2,  5, "ACW_GAMB_RANK_05_DOMINOES"},
    {2,  6, "ACW_GAMB_RANK_06_BLACKJACK_RHO"},
    {2,  6, "ACW_GAMB_RANK_06_BLACKJACK_VAN"},
    {2,  7, "ACW_GAMB_RANK_07_FIVEFINGER_STR"},
    {2,  7, "ACW_GAMB_RANK_07_FIVEFINGER_VAL"},
    {2,  7, "ACW_GAMB_RANK_07_FIVEFINGER_VAN"},
    {2,  8, "ACW_GAMB_RANK_08_BLACKJACK"},
    {2,  9, "ACW_GAMB_RANK_09_DOMINOES"},
    {2, 10, "ACW_GAMB_RANK_10_POKERHANDS"},
    // 3: Herbalist
    {3,  1, "ACW_HERB_RANK_01_YARROW"},
    {3,  2, "ACW_HERB_RANK_02_BERRIES"},
    {3,  3, "ACW_HERB_RANK_03_SAGECRAFTING"},
    {3,  4, "ACW_HERB_RANK_04_FEEDMUSHROOMS"},
    {3,  4, "ACW_HERB_RANK_04_POTENTHERBIVOREBAIT"},
    {3,  5, "ACW_HERB_RANK_05_TOBACCOCRAFTING"},
    {3,  6, "ACW_HERB_RANK_06_PICKINGHERBS"},
    {3,  7, "ACW_HERB_RANK_07_CRAFTSPECIALTONIC"},
    {3,  7, "ACW_HERB_RANK_07_USESPECIALTONIC"},
    {3,  8, "ACW_HERB_RANK_08_POISONWEAPONS"},
    {3,  9, "ACW_HERB_RANK_09_ALLHERBS"},
    {3, 10, "ACW_HERB_RANK_10_BIGGAMEMEATSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_CRUSTACEANMEATSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_EXOTICBIRDSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_FLAKEYFISHSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_GAMEMEATSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_GRISTLYMUTTONSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_MATUREVENISONSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_PLUMPBIRDSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_PRIMEBEEFSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_SUCCULENTFISHSEASONING"},
    {3, 10, "ACW_HERB_RANK_10_TENDERPORKSEASONING"},
    // 4: Horseman
    {4,  1, "ACW_HORSE_RANK_01_RABBITS"},
    {4,  2, "ACW_HORSE_RANK_02_OBSTACLES"},
    {4,  3, "ACW_HORSE_RANK_03_TIMEDRIDE"},
    {4,  4, "ACW_HORSE_RANK_04_LASSODRAG"},
    {4,  5, "ACW_HORSE_RANK_05_TRAMPLE"},
    {4,  6, "ACW_HORSE_RANK_06_TIMEDRIDE"},
    {4,  7, "ACW_HORSE_RANK_07_KILLNODISMOUNT"},
    {4,  8, "ACW_HORSE_RANK_08_PREDATORS"},
    {4,  9, "ACW_HORSE_RANK_09_TIMEDRIDE"},
    {4, 10, "ACW_HORSE_RANK_10_AMERICAN_PAINT"},
    {4, 10, "ACW_HORSE_RANK_10_AMERICAN_STANDARDBRED"},
    {4, 10, "ACW_HORSE_RANK_10_APPALOOSA"},
    {4, 10, "ACW_HORSE_RANK_10_ARABIAN"},
    {4, 10, "ACW_HORSE_RANK_10_HUNGARIAN"},
    {4, 10, "ACW_HORSE_RANK_10_KENTUCKY"},
    {4, 10, "ACW_HORSE_RANK_10_MORGAN"},
    {4, 10, "ACW_HORSE_RANK_10_MUSTANG"},
    {4, 10, "ACW_HORSE_RANK_10_NOKOTA"},
    {4, 10, "ACW_HORSE_RANK_10_TENNESSEE"},
    // 5: Master Hunter
    {5,  1, "ACW_HUNT_RANK_01_SKIN"},
    {5,  2, "ACW_HUNT_RANK_02_RABBITS"},
    {5,  3, "ACW_HUNT_RANK_03_BINOCULARS"},
    {5,  4, "ACW_HUNT_RANK_04_CLEANKILL"},
    {5,  5, "ACW_HUNT_RANK_05_BEAR"},
    {5,  6, "ACW_HUNT_RANK_06_COUGARKILL"},
    {5,  6, "ACW_HUNT_RANK_06_COUGARSKIN"},
    {5,  7, "ACW_HUNT_RANK_07_BAITEDKILLS"},
    {5,  8, "ACW_HUNT_RANK_08_LOOTEDFISH"},
    {5,  9, "ACW_HUNT_RANK_09_POSSUM"},
    {5, 10, "ACW_HUNT_RANK_10_PANTHER"},
    // 6: Sharpshooter
    {6,  1, "ACW_SHOT_RANK_01_FLYING"},
    {6,  2, "ACW_SHOT_RANK_02_ANIMALS"},
    {6,  3, "ACW_SHOT_RANK_03_TRAIN"},
    {6,  4, "ACW_SHOT_RANK_04_TOMAHAWK"},
    {6,  5, "ACW_SHOT_RANK_05_SWITCHING"},
    {6,  6, "ACW_SHOT_RANK_06_SCOPEDRIFLE"},
    {6,  7, "ACW_SHOT_RANK_07_HEADSHOTS"},
    {6,  8, "ACW_SHOT_RANK_08_DISARM"},
    {6,  9, "ACW_SHOT_RANK_09_DISARM"},
    {6, 10, "ACW_SHOT_RANK_10_SNIPERRIFLE"},
    // 7: Survivalist
    {7,  1, "ACW_SURV_RANK_01_BLUEGILL"},
    {7,  2, "ACW_SURV_RANK_02_CARCASSDONATION"},
    {7,  3, "ACW_SURV_RANK_03_VARMINTRIFLE"},
    {7,  4, "ACW_SURV_RANK_04_DYNAMITEARROW"},
    {7,  4, "ACW_SURV_RANK_04_FIREARROW"},
    {7,  4, "ACW_SURV_RANK_04_IMPROVEDARROW"},
    {7,  4, "ACW_SURV_RANK_04_POISONARROW"},
    {7,  4, "ACW_SURV_RANK_04_SMALLGAMEARROW"},
    {7,  5, "ACW_SURV_RANK_05_FISHINGRIVERBOAT"},
    {7,  5, "ACW_SURV_RANK_05_FISHINGTRACKS"},
    {7,  6, "ACW_SURV_RANK_06_SCAVENGERKILL"},
    {7,  7, "ACW_SURV_RANK_07_SMALLGAME"},
    {7,  8, "ACW_SURV_RANK_08_HOMINGTOMAHAWK"},
    {7,  8, "ACW_SURV_RANK_08_IMPROVEDTOMAHAWK"},
    {7,  8, "ACW_SURV_RANK_08_VOLATILEDYNAMITE"},
    {7,  8, "ACW_SURV_RANK_08_VOLATILEFIREBOTTLE"},
    {7,  9, "ACW_SURV_RANK_09_HEAVYFISHCAUGHT"},
    {7, 10, "ACW_SURV_RANK_10_BLUEGILL"},
    {7, 10, "ACW_SURV_RANK_10_BULLHEADCATFISH"},
    {7, 10, "ACW_SURV_RANK_10_CHAINPICKEREL"},
    {7, 10, "ACW_SURV_RANK_10_CHANNELCATFISH"},
    {7, 10, "ACW_SURV_RANK_10_LAKESTURGEON"},
    {7, 10, "ACW_SURV_RANK_10_LARGEMOUTHBASS"},
    {7, 10, "ACW_SURV_RANK_10_LONGNOSEGAR"},
    {7, 10, "ACW_SURV_RANK_10_MUSKIE"},
    {7, 10, "ACW_SURV_RANK_10_NORTHERNPIKE"},
    {7, 10, "ACW_SURV_RANK_10_PERCH"},
    {7, 10, "ACW_SURV_RANK_10_REDFINPICKEREL"},
    {7, 10, "ACW_SURV_RANK_10_ROCKBASS"},
    {7, 10, "ACW_SURV_RANK_10_SMALLMOUTHBASS"},
    {7, 10, "ACW_SURV_RANK_10_SOCKEYESALMON"},
    {7, 10, "ACW_SURV_RANK_10_STEELHEADTROUT"},
    // 8: Weapons Expert
    {8,  1, "ACW_WEAP_RANK_01_KNIFEKILLS"},
    {8,  2, "ACW_WEAP_RANK_02_THROWINGKNIFE"},
    {8,  3, "ACW_WEAP_RANK_03_TOMAHAWK"},
    {8,  4, "ACW_WEAP_RANK_04_SHOTGUNCRAFTEDAMMO"},
    {8,  5, "ACW_WEAP_RANK_05_MOUNTED"},
    {8,  6, "ACW_WEAP_RANK_06_DYNAMITE"},
    {8,  7, "ACW_WEAP_RANK_07_TOMAHAWK"},
    {8,  8, "ACW_WEAP_RANK_08_SIDEARM"},
    {8,  9, "ACW_WEAP_RANK_09_BOW"},
    {8, 10, "ACW_WEAP_RANK_10_BEAR"}
};

static void BuildCampUpgradesJson(char* out_buf, size_t out_size) {
    const auto read = [](int scalar) -> std::optional<std::uint32_t> {
        const auto* slot = fn_getGlobalPtr ? fn_getGlobalPtr(scalar) : nullptr;
        return slot ? std::optional<std::uint32_t>{static_cast<std::uint32_t>(*slot)} : std::nullopt;
    };
    camp_ledger::build(out_buf, out_size, g_camp_ledger_enabled,
        g_game_file_version_known ? g_game_file_version : nullptr, read);
}

struct TrinketQuery {
    const char* key;
    const char* item_id;
};

static const TrinketQuery TRINKETS_TABLE[] = {
    // 6 Talismans
    {"alligator_tooth_talisman", "PROVISION_TALISMAN_ALLIGATOR_TOOTH"},
    {"bear_claw_talisman",       "PROVISION_TALISMAN_BEAR_CLAW"},
    {"bison_horn_talisman",      "PROVISION_TALISMAN_BUFFALO_HORN"},
    {"boar_tusk_talisman",       "PROVISION_TALISMAN_BOAR_TUSK"},
    {"raven_claw_talisman",      "PROVISION_TALISMAN_RAVEN_CLAW"},
    {"eagle_talon_talisman",     "PROVISION_TALISMAN_EAGLE_TALON"},
    // 13 Craftable Legendary Animal Trinkets
    {"beaver_tooth_trinket",       "PROVISION_TRINKET_BEAVER_TOOTH"},
    {"buck_antler_trinket",        "PROVISION_TRINKET_BUCK_ANTLER"},
    {"cougar_fang_trinket",        "PROVISION_TRINKET_COUGAR_FANG"},
    {"coyote_fang_trinket",        "PROVISION_TRINKET_COYOTE_FANG"},
    {"elk_antler_trinket",         "PROVISION_TRINKET_ELK_ANTLER"},
    {"fox_claw_trinket",           "PROVISION_TRINKET_FOX_CLAW"},
    {"lion_paw_trinket",           "PROVISION_TRINKET_LION_PAW"},
    {"moose_antler_trinket",       "PROVISION_TRINKET_MOOSE_ANTLER"},
    {"panther_eye_trinket",        "PROVISION_TRINKET_PANTHER_EYE"},
    {"pronghorn_horn_trinket",     "PROVISION_TRINKET_PRONGHORN_ANTLER"},
    {"ram_horn_trinket",           "PROVISION_TRINKET_RAM_HORN"},
    {"tatanka_bison_horn_trinket", "PROVISION_TRINKET_BISON_HORN"},
    {"wolf_heart_trinket",         "PROVISION_TRINKET_WOLF_HEART"},
    // 6 World-Found / Quest Trinkets
    {"cat_eye_trinket",      "PROVISION_TRINKET_CAT_EYE"},
    {"crow_beak_trinket",    "PROVISION_TRINKET_CROW_BEAK"},
    {"hawk_talon_trinket",   "PROVISION_TRINKET_HAWK_TALON"},
    {"owl_feather_trinket",  "PROVISION_TRINKET_OWL_FEATHER"},
    {"shark_tooth_trinket",  "PROVISION_TRINKET_SHARK_TOOTH"},
    {"turtle_shell_trinket", "PROVISION_TRINKET_TURTLE_SHELL"}
};

static const TrinketQuery TALISMAN_INGREDIENTS_TABLE[] = {
    {"silver_chain_bracelet",       "PROVISION_BRACELET_SILVER"},
    {"quartz_chunk",                "PROVISION_RC_QUARTZ_CHUNK"},
    {"gold_jointed_bracelet",       "PROVISION_BRACELET_GOLD"},
    {"vintage_civil_war_handcuffs", "PROVISION_CC_VINTAGE_HANDCUFFS"},
    {"abalone_shell_fragment",      "PROVISION_RS_ABALONE_SHELL_FRAGMENT"},
    {"silver_earring",              "PROVISION_EARRING_SILVER"},
    {"gold_earring",                "PROVISION_EARRING_GOLD"},
    {"cobalt_petrified_wood",       "PROVISION_RF_WOOD_COBALT"},
    {"old_brass_compass",           "PROVISION_TH_ANTIQUE_BRASS_COMPASS"}
};

static void BuildTrinketsJson(int inv_id, char* out_buf, size_t out_size) {
    int pos = snprintf(out_buf, out_size, "{\"owned\":{");
    size_t t_count = sizeof(TRINKETS_TABLE) / sizeof(TRINKETS_TABLE[0]);
    for (size_t i = 0; i < t_count && pos < (int)out_size - 96; ++i) {
        int qty = call_int_3(0xE787F05DFC977BDEULL, (UINT64)inv_id, (UINT64)joaat(TRINKETS_TABLE[i].item_id), 0);
        pos += snprintf(out_buf + pos, out_size - pos, "%s\"%s\":%d", i == 0 ? "" : ",", TRINKETS_TABLE[i].key, qty);
    }
    pos += snprintf(out_buf + pos, out_size - pos, "},\"ingredients\":{");
    size_t ing_count = sizeof(TALISMAN_INGREDIENTS_TABLE) / sizeof(TALISMAN_INGREDIENTS_TABLE[0]);
    for (size_t i = 0; i < ing_count && pos < (int)out_size - 64; ++i) {
        int qty = call_int_3(0xE787F05DFC977BDEULL, (UINT64)inv_id, (UINT64)joaat(TALISMAN_INGREDIENTS_TABLE[i].item_id), 0);
        pos += snprintf(out_buf + pos, out_size - pos, "%s\"%s\":%d", i == 0 ? "" : ",", TALISMAN_INGREDIENTS_TABLE[i].key, qty);
    }
    snprintf(out_buf + pos, out_size - pos, "}}");
}

// Unlike the generic native helpers, a missing return is NOT a zero challenge count.
static bool ReadChallengeInt(UINT64 hash, uint32_t root, const uint32_t* goal, int& value) {
    fn_nativeInit(hash);
    fn_nativePush64(root);
    if (goal) fn_nativePush64(*goal);
    UINT64* result = fn_nativeCall();
    if (!result) return false;
    value = static_cast<int>(result[0]);
    return true;
}

static bool AppendChallengeJson(char* out, size_t capacity, size_t& pos,
                                const char* format, ...) {
    if (pos >= capacity) return false;
    va_list args;
    va_start(args, format);
    const int written = vsnprintf(out + pos, capacity - pos, format, args);
    va_end(args);
    if (written < 0 || static_cast<size_t>(written) >= capacity - pos) return false;
    pos += static_cast<size_t>(written);
    return true;
}

// STATS::CHAL_ACHIEVEMENT_* has not been established as a reader for Story Mode
// challenge objectives. The Horseman I live repro returned a false zero. Do not
// turn that result (or an inactive goal) into a count or completion flag.
static bool TryBuildChallengesJson(char* out_buf, size_t out_size) {
    size_t pos = 0;
    const size_t cat_count = sizeof(CHALLENGE_CATEGORIES) / sizeof(CHALLENGE_CATEGORIES[0]);
    const size_t goal_count = sizeof(CHALLENGE_GOALS) / sizeof(CHALLENGE_GOALS[0]);
    if (!AppendChallengeJson(out_buf, out_size, pos, "{")) return false;

    for (size_t c = 0; c < cat_count; ++c) {
        uint32_t chal_hash = joaat(CHALLENGE_CATEGORIES[c].root_id);
        int completed = -1, max_ranks = -1;
        const bool completed_ok = ReadChallengeInt(0x58CB53DB63F84DE9ULL, chal_hash, nullptr, completed);
        const bool max_ok = ReadChallengeInt(0x58CB53DB63F84DEAULL, chal_hash, nullptr, max_ranks);
        // The catalog has exactly ten ranks per Story Mode category. Reject
        // missing, out-of-range or inconsistent reads instead of clamping.
        const bool rank_ok = completed_ok && max_ok && max_ranks == 10 &&
                             completed >= 0 && completed <= max_ranks;
        const char* comma = c == 0 ? "" : ",";
        const char* key = CHALLENGE_CATEGORIES[c].key;
        if (!rank_ok) {
            if (!AppendChallengeJson(out_buf, out_size, pos,
                    "%s\"%s\":{\"rank_state\":\"unavailable\",\"ranks_completed\":null,"
                    "\"max_ranks\":null,\"active_rank\":null,\"goals\":[]}", comma, key)) return false;
            continue;
        }
        const int active_rank = completed < max_ranks ? completed + 1 : 0;
        if (!AppendChallengeJson(out_buf, out_size, pos,
                "%s\"%s\":{\"rank_state\":\"observed\",\"ranks_completed\":%d,"
                "\"max_ranks\":%d,\"active_rank\":%d,\"goals\":[",
                comma, key, completed, max_ranks, active_rank)) return false;

        bool first = true;
        if (active_rank > 0) {
            for (size_t g = 0; g < goal_count; ++g) {
                if (CHALLENGE_GOALS[g].cat_idx != c || CHALLENGE_GOALS[g].rank != active_rank) continue;
                uint32_t goal_hash = joaat(CHALLENGE_GOALS[g].goal_id);
                int active = -1;
                const bool active_ok = ReadChallengeInt(0x04DAC3929796EB87ULL, chal_hash, &goal_hash, active);
                const char* active_json = !active_ok || (active != 0 && active != 1)
                    ? "null" : (active == 1 ? "true" : "false");
                if (!AppendChallengeJson(out_buf, out_size, pos,
                    "%s{\"id\":\"%s\",\"progress_state\":\"unavailable\",\"progress\":null,"
                    "\"complete\":null,\"active\":%s}",
                    first ? "" : ",", CHALLENGE_GOALS[g].goal_id, active_json)) return false;
                first = false;
            }
        }
        if (!AppendChallengeJson(out_buf, out_size, pos, "]}")) return false;
    }
    return AppendChallengeJson(out_buf, out_size, pos, "}");
}

static void BuildChallengesJson(char* out_buf, size_t out_size) {
    if (!TryBuildChallengesJson(out_buf, out_size))
        snprintf(out_buf, out_size, "{}"); // Never publish a truncated category/goal object.
}

static const char* LookupWeaponName(uint32_t hash) {
    if (hash == 0 || hash == 0xA2719263U) return "Unarmed";
    size_t count = sizeof(WEAPONS_TABLE) / sizeof(WEAPONS_TABLE[0]);
    for (size_t i = 0; i < count; ++i) {
        if (WEAPONS_TABLE[i].hash == hash) return WEAPONS_TABLE[i].name;
    }
    return nullptr;
}

static bool SendAll(SOCKET client, const char* data, int count, ULONGLONG deadline) {
    while (count > 0 && g_running) {
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline) return false;
        const DWORD remaining = static_cast<DWORD>(deadline - now);
        if (setsockopt(client, SOL_SOCKET, SO_SNDTIMEO,
                       reinterpret_cast<const char*>(&remaining), sizeof(remaining)) != 0) return false;
        int sent = send(client, data, count, 0);
        if (sent <= 0) return false;
        data += sent;
        count -= sent;
    }
    return count == 0;
}

static unsigned long long CaptureFileTime() {
    FILETIME time;
    GetSystemTimeAsFileTime(&time);
    ULARGE_INTEGER value;
    value.LowPart = time.dwLowDateTime;
    value.HighPart = time.dwHighDateTime;
    return value.QuadPart;
}

static void ServeTelemetry(SOCKET client, std::string_view host, std::string_view token) {
    char request[bridge_http::max_request] = {};
    size_t used = 0;
    const ULONGLONG deadline = GetTickCount64() + 500;
    int status = 431;
    while (g_running && used < sizeof(request)) {
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline) return;
        const DWORD remaining = static_cast<DWORD>(deadline - now);
        if (setsockopt(client, SOL_SOCKET, SO_RCVTIMEO,
                       reinterpret_cast<const char*>(&remaining), sizeof(remaining)) != 0) return;
        const int n = recv(client, request + used, static_cast<int>(sizeof(request) - used), 0);
        if (n <= 0) return;
        used += n;
        const std::string_view view(request, used);
        if (view.find("\r\n\r\n") != view.npos) {
            status = bridge_http::authorize(view, host, token, g_diagnostics_enabled.load());
            break;
        }
    }
    if (!g_running) return;
    char body[SNAPSHOT_CAPACITY + 1024];
    const char* reason = nullptr;
    switch (status) {
    case 200: {
        reason = "OK";
        const auto format = [&](const auto& snapshot) {
            snprintf(body, sizeof(body),
                "{\"schema_version\":2,\"asi_api_version\":\"2.1\",\"producer_id\":\"%lu-%llu\",\"sequence\":%llu,"
                "\"captured_at_unix_ms\":%llu,\"telemetry\":%s}",
                static_cast<unsigned long>(GetCurrentProcessId()), snapshot.generation,
                snapshot.sequence, snapshot.captured_at_unix_ms, snapshot.payload);
        };
        if (std::string_view(request, used).find("GET /diagnostics HTTP/1.1\r\n") == 0)
            format(g_diagnostic_snapshots.read());
        else
            format(g_snapshots.read());
        break;
    }
    case 403: reason = "Forbidden"; break;
    case 404: reason = "Not Found"; break;
    case 431: reason = "Request Header Fields Too Large"; break;
    default: reason = "Bad Request"; break;
    }
    if (status != 200) snprintf(body, sizeof(body), "{\"error\":\"Request rejected\"}");
    char header[256];
    const int body_len = static_cast<int>(strlen(body));
    const int size = snprintf(header, sizeof(header),
        "HTTP/1.1 %d %s\r\nContent-Type: application/json\r\n"
        "Cache-Control: no-store\r\nContent-Length: %d\r\nConnection: close\r\n\r\n",
        status, reason, body_len);
    const auto write_deadline = GetTickCount64() + 500;
    if (size > 0 && size < static_cast<int>(sizeof(header)) &&
        SendAll(client, header, size, write_deadline)) {
        SendAll(client, body, body_len, write_deadline);
    }
}

// Separate non-HTTP command port. Neither telemetry HTTP nor the MCP HTTP
// pilot has a command route. One worker receives requests; only ScriptMain
// may dispatch a game native.
static char g_waypoint_token[waypoint::wire::token_size + 1]{};
static std::optional<waypoint::Queue> g_waypoints;
static unsigned long long g_waypoint_epoch = 0;

static void ServeWaypoint(SOCKET client) {
    char raw[waypoint::wire::request_size];
    std::size_t used = 0;
    const ULONGLONG deadline = GetTickCount64() + 300;
    while (g_running && used < sizeof(raw)) {
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline) return;
        const DWORD timeout = static_cast<DWORD>(deadline - now);
        if (setsockopt(client, SOL_SOCKET, SO_RCVTIMEO,
                       reinterpret_cast<const char*>(&timeout), sizeof(timeout)) != 0) return;
        const int count = recv(client, raw + used, static_cast<int>(sizeof(raw) - used), 0);
        if (count <= 0) return;
        used += static_cast<std::size_t>(count);
    }
    // One exact frame followed by EOF: reject pipelining or trailing bytes.
    const ULONGLONG now = GetTickCount64();
    if (!g_running || now >= deadline) return;
    const DWORD timeout = static_cast<DWORD>(deadline - now);
    if (setsockopt(client, SOL_SOCKET, SO_RCVTIMEO,
                   reinterpret_cast<const char*>(&timeout), sizeof(timeout)) != 0) return;
    char extra;
    if (recv(client, &extra, 1, 0) != 0) return;
    const auto request = waypoint::wire::parse(std::string_view(raw, sizeof(raw)), g_waypoint_token);
    if (!request || !g_running) return;
    const char* state = "stale_instance";
    if (request->op == waypoint::wire::Op::session) {
        state = "ready";
    } else if (request->epoch == g_waypoint_epoch) {
        const auto receipt = request->op == waypoint::wire::Op::submit ?
            g_waypoints->submit(request->id, request->point, GetTickCount64()) :
            g_waypoints->status(request->id, GetTickCount64());
        state = waypoint::wire::name(receipt.state);
    }
    char reply[144];
    const int length = snprintf(reply, sizeof(reply), "{\"epoch\":\"%016llx\",\"state\":\"%s\",\"last_id\":%llu}\n",
                                g_waypoint_epoch, state,
                                static_cast<unsigned long long>(g_waypoints->last_id()));
    if (length > 0 && length < static_cast<int>(sizeof(reply)))
        SendAll(client, reply, length, deadline);
}

static bool SetNonblocking(SOCKET socket, bool enabled) {
    u_long mode = enabled ? 1 : 0;
    return ioctlsocket(socket, FIONBIO, &mode) == 0;
}

static DWORD WINAPI WaypointServerThread(LPVOID) {
    if (!g_running) return 0;
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return 1;
    const SOCKET sock = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock == INVALID_SOCKET) { WSACleanup(); return 1; }
    sockaddr_in address{};
    address.sin_family = AF_INET;
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    address.sin_port = htons(waypoint::wire::port);
    const int exclusive = 1;
    if (setsockopt(sock, SOL_SOCKET, SO_EXCLUSIVEADDRUSE,
                   reinterpret_cast<const char*>(&exclusive), sizeof(exclusive)) != 0 ||
        !g_running || bind(sock, reinterpret_cast<sockaddr*>(&address), sizeof(address)) != 0 ||
        !g_running || listen(sock, 4) != 0 || !SetNonblocking(sock, true)) {
        closesocket(sock);
        WSACleanup();
        return 1;
    }
    g_waypoint_ready.store(true);
    while (g_running) {
        fd_set ready;
        FD_ZERO(&ready);
        FD_SET(sock, &ready);
        timeval timeout{0, 100000};
        const int selected = select(0, &ready, nullptr, nullptr, &timeout);
        if (selected == SOCKET_ERROR) break;
        if (g_running && selected > 0) {
            const SOCKET client = accept(sock, nullptr, nullptr);
            if (client != INVALID_SOCKET) {
                if (SetNonblocking(client, false)) ServeWaypoint(client);
                closesocket(client);
            }
        }
    }
    g_waypoint_ready.store(false);
    closesocket(sock);
    WSACleanup();
    return 0;
}

// ScriptMain owns the returned handle; GPS startup failure is optional and
// must not prevent read-only telemetry from running.
static HANDLE StartWaypointServer() {
    if (!g_running) return nullptr;
    char flag[2]{};
    char bridge_token[65]{};
    char http_token[65]{};
    if (GetEnvironmentVariableA("RDR2_ENABLE_WAYPOINTS", flag, sizeof(flag)) != 1 || flag[0] != '1' ||
        GetEnvironmentVariableA("RDR2_WAYPOINT_TOKEN", g_waypoint_token, sizeof(g_waypoint_token)) != 64 ||
        !bridge_http::valid_token(g_waypoint_token) ||
        GetEnvironmentVariableA("RDR2_BRIDGE_TOKEN", bridge_token, sizeof(bridge_token)) != 64 ||
        !bridge_http::valid_token(bridge_token) || !strcmp(g_waypoint_token, bridge_token)) return nullptr;
    if (GetEnvironmentVariableA("RDR2_MCP_HTTP_TOKEN", http_token, sizeof(http_token)) == 64 &&
        !strcmp(g_waypoint_token, http_token)) return nullptr;
    if (BCryptGenRandom(nullptr, reinterpret_cast<PUCHAR>(&g_waypoint_epoch),
                        sizeof(g_waypoint_epoch), BCRYPT_USE_SYSTEM_PREFERRED_RNG) != 0 ||
        !g_waypoint_epoch || !g_running) return nullptr;
    g_waypoints.emplace(true);
    const HANDLE worker = CreateThread(nullptr, 0, WaypointServerThread, nullptr, 0, nullptr);
    if (!worker) g_waypoints.reset();
    return worker;
}

static DWORD RunHttpServer() {
    if (!g_running) return 0;
    char token[bridge_http::token_size + 1]{};
    const auto token_len = GetEnvironmentVariableA("RDR2_BRIDGE_TOKEN", token, sizeof(token));
    if (token_len != bridge_http::token_size || !bridge_http::valid_token(token)) return 1;
    char host[32];
    snprintf(host, sizeof(host), "127.0.0.1:%u", static_cast<unsigned>(SERVER_PORT));
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return 1;

    SOCKET listen_sock = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (listen_sock == INVALID_SOCKET) {
        WSACleanup();
        return 1;
    }
    int opt = 1;
    if (setsockopt(listen_sock, SOL_SOCKET, SO_EXCLUSIVEADDRUSE,
                   reinterpret_cast<const char*>(&opt), sizeof(opt)) != 0) {
        closesocket(listen_sock);
        WSACleanup();
        return 1;
    }

    sockaddr_in server_addr;
    memset(&server_addr, 0, sizeof(server_addr));
    server_addr.sin_family = AF_INET;
    server_addr.sin_addr.s_addr = inet_addr("127.0.0.1");
    server_addr.sin_port = htons(SERVER_PORT);

    if (!g_running || bind(listen_sock, (sockaddr*)&server_addr, sizeof(server_addr)) == SOCKET_ERROR) {
        closesocket(listen_sock);
        WSACleanup();
        return 1;
    }

    if (!g_running || listen(listen_sock, 8) == SOCKET_ERROR || !SetNonblocking(listen_sock, true)) {
        closesocket(listen_sock);
        WSACleanup();
        return 1;
    }

    g_http_ready.store(true);
    while (g_running) {
        fd_set read_fds;
        FD_ZERO(&read_fds);
        FD_SET(listen_sock, &read_fds);

        timeval tv;
        tv.tv_sec = 0;
        tv.tv_usec = 100000;
        int sel = select(0, &read_fds, nullptr, nullptr, &tv);
        if (!g_running || sel == SOCKET_ERROR) break;
        if (sel > 0 && FD_ISSET(listen_sock, &read_fds)) {
            SOCKET client_sock = accept(listen_sock, nullptr, nullptr);
            if (client_sock != INVALID_SOCKET) {
                if (SetNonblocking(client_sock, false)) ServeTelemetry(client_sock, host, token);
                closesocket(client_sock);
            }
        }
    }

    closesocket(listen_sock);
    WSACleanup();
    return 0;
}

static DWORD WINAPI HttpServerThread(LPVOID) {
    const DWORD result = RunHttpServer();
    g_http_ready.store(false);
    g_running.store(false);
    return result;
}

// SDK native signatures: alloc8or/rdr3-nativedb-data, NETWORK and PLAYER.
static NativeBool ReadModeBool(UINT64 hash, const UINT64* arg = nullptr) {
    fn_nativeInit(hash);
    if (arg) fn_nativePush64(*arg);
    const UINT64* value = fn_nativeCall();
    return value ? checked_bool(static_cast<unsigned int>(value[0])) : NativeBool::Unknown;
}

static bool AllowStorySample(UINT64 player) {
    // The caller is ScriptHook's registered callback. Any active or unknown
    // network state denies telemetry; a positively active local player is required.
    const auto active = ReadModeBool(0xD83C2B94E7508980ULL); // NETWORK_IS_SESSION_ACTIVE
    const auto in_session = ReadModeBool(0xCA97246103B63917ULL); // NETWORK_IS_IN_SESSION
    const auto network_game = ReadModeBool(0x10FAB35428CCC9D7ULL); // NETWORK_IS_GAME_IN_PROGRESS
    const auto playing = ReadModeBool(0xBFFB35986CAAE58CULL, &player); // IS_PLAYER_PLAYING
    return allow_story_sample(active, in_session, network_game, playing);
}

// Read executable version metadata once, not memory offsets or filenames in the response.
static void ResolveGameFileVersion() {
    wchar_t path[MAX_PATH]{};
    const DWORD length = GetModuleFileNameW(nullptr, path, MAX_PATH);
    if (!length || length >= MAX_PATH) return;
    const wchar_t* filename = wcsrchr(path, L'\\');
    if (_wcsicmp(filename ? filename + 1 : path, L"RDR2.exe") != 0) return;
    DWORD ignored = 0;
    const DWORD size = GetFileVersionInfoSizeW(path, &ignored);
    static unsigned char data[64 * 1024];
    if (!size || size > sizeof(data)) return;
    if (!GetFileVersionInfoW(path, 0, size, data)) return;
    void* value = nullptr;
    UINT value_size = 0;
    if (!VerQueryValueW(data, L"\\", &value, &value_size) ||
        !value || value_size < sizeof(VS_FIXEDFILEINFO)) return;
    const auto* version = static_cast<const VS_FIXEDFILEINFO*>(value);
    if (version->dwSignature != 0xFEEF04BD) return;
    g_game_file_version[0] = HIWORD(version->dwFileVersionMS);
    g_game_file_version[1] = LOWORD(version->dwFileVersionMS);
    g_game_file_version[2] = HIWORD(version->dwFileVersionLS);
    g_game_file_version[3] = LOWORD(version->dwFileVersionLS);
    g_game_file_version_known = true;
}

static void ReadHonorStatJson(char* output, size_t capacity) {
    const bool allow_build = game_build::matches_1_0_1491_50(
        g_game_file_version_known ? g_game_file_version : nullptr);
    const auto value = honor_stat::observe(g_honor_stat_enabled, allow_build, joaat("honor_current"),
        [](const auto* stat_id, auto* value) {
            fn_nativeInit(0x767FBC2AC802EF3EULL); // STAT_ID_GET_INT
            fn_nativePush64(reinterpret_cast<UINT64>(stat_id));
            fn_nativePush64(reinterpret_cast<UINT64>(value));
            const auto* raw = fn_nativeCall();
            return raw && checked_bool(static_cast<unsigned int>(raw[0])) == NativeBool::Yes;
        });
    if (value) snprintf(output, capacity, "%d", static_cast<int>(*value));
    else snprintf(output, capacity, "null");
}

static void ReadCompendiumProgressJson(char* output, size_t capacity) {
    const bool exact_build = game_build::matches_1_0_1491_50(
        g_game_file_version_known ? g_game_file_version : nullptr);
    const auto sample = compendium_progress::sample(g_compendium_progress_enabled, exact_build,
        [](UINT64 hash, const char* key) {
            fn_nativeInit(hash);
            fn_nativePush64(joaat(key));
            return compendium_progress::observed_count(fn_nativeCall());
        }, [] { return static_cast<std::uint64_t>(GetTickCount64()); });
    compendium_progress::serialize(sample, output, capacity);
}

static void ReadStoryProgressJson(char* output, size_t capacity) {
    const bool allow_build = game_build::matches_1_0_1491_50(
        g_game_file_version_known ? g_game_file_version : nullptr);
    const auto read_int = [](const auto* stat_id, auto* value) {
        fn_nativeInit(0x767FBC2AC802EF3EULL); // STAT_ID_GET_INT
        fn_nativePush64(reinterpret_cast<UINT64>(stat_id));
        fn_nativePush64(reinterpret_cast<UINT64>(value));
        const auto* raw = fn_nativeCall();
        return raw && checked_bool(static_cast<unsigned int>(raw[0])) == NativeBool::Yes;
    };
    const auto read_float = [](const auto* stat_id, auto* value) {
        fn_nativeInit(0xD7AE6C9C9C6AC54DULL); // STAT_ID_GET_FLOAT
        fn_nativePush64(reinterpret_cast<UINT64>(stat_id));
        fn_nativePush64(reinterpret_cast<UINT64>(value));
        const auto* raw = fn_nativeCall();
        return raw && checked_bool(static_cast<unsigned int>(raw[0])) == NativeBool::Yes;
    };
    const auto result = story_progress::observe(g_story_progress_enabled, allow_build, read_int, read_float);
    if (!story_progress::format(output, capacity, result))
        snprintf(output, capacity, "null");
}

// Story/sample identity gates are applied by TickTelemetryOnce before and after this read.
static void ReadStateBountyJson(char* output, size_t capacity) {
    const auto read = [](int scalar) -> std::optional<std::uint32_t> {
        const auto* slot = fn_getGlobalPtr ? fn_getGlobalPtr(scalar) : nullptr;
        return slot ? std::optional<std::uint32_t>{static_cast<std::uint32_t>(*slot)} : std::nullopt;
    };
    state_bounty::build(output, capacity, g_state_bounty_enabled,
        g_game_file_version_known ? g_game_file_version : nullptr, read);
}

static void PublishDiagnosticSnapshot(const char* payload) {
    const auto stamp = CaptureFileTime();
    g_diagnostic_snapshots.publish(payload, (stamp - 116444736000000000ULL) / 10000, g_story_generation);
}

static story_cache::Identity ReadStoryIdentity();

static void SampleDiagnostics(story_cache::Identity identity) {
    if (!g_diagnostics_enabled) return;
    const auto now = GetTickCount64();
    if (!g_diagnostic_cache.begin_probe(identity, now, diagnostics::interval_ms)) return;
    const auto invoke = [now](UINT64 hash, const UINT64* args, size_t count) {
        const auto start = GetTickCount64();
        if (start - now >= diagnostics::work_budget_ms) return diagnostics::Result{};
        fn_nativeInit(hash);
        for (size_t i = 0; i < count; ++i) fn_nativePush64(args[i]);
        const auto* result = fn_nativeCall();
        // Capture only the typed 32-bit return slot, never pointers or unrelated memory.
        return diagnostics::Result{result != nullptr, result ? static_cast<uint32_t>(result[0]) : 0,
                                   GetTickCount64() - start};
    };
    char payload[diagnostics::capacity];
    const bool built = diagnostics::build(payload, sizeof(payload),
        g_game_file_version_known ? g_game_file_version : nullptr,
        static_cast<uint32_t>(identity.ped), invoke);
    const bool accepted = built && AllowStorySample(static_cast<UINT64>(identity.player)) &&
        g_diagnostic_cache.accepts(ReadStoryIdentity());
    if (!accepted) g_diagnostic_cache.invalidate();
    PublishDiagnosticSnapshot(accepted ? payload : "null");
}

static void ResetNearbyAnimals();

static void PublishStorySnapshot(const char* payload) {
    const auto stamp = CaptureFileTime();
    if (!g_story_generation) g_story_generation = stamp;
    g_snapshots.publish(payload, (stamp - 116444736000000000ULL) / 10000, g_story_generation);
    if (!strcmp(payload, "null")) {
        g_story_sections.invalidate();
        ResetNearbyAnimals();
        if (g_diagnostics_enabled) {
            g_diagnostic_cache.invalidate();
            PublishDiagnosticSnapshot("null");
        }
    }
}

static bool InspectNearbyAnimal(int ped, nearby::Animal& animal) {
    const auto id = static_cast<UINT64>(ped);
    if (ReadModeBool(0xD42BD6EB2E0F1677ULL, &id) != NativeBool::Yes || // DOES_ENTITY_EXIST
        ReadModeBool(0xCF8176912DDA4EA5ULL, &id) != NativeBool::Yes || // IS_ENTITY_A_PED
        ReadModeBool(0xB980061DA992779DULL, &id) != NativeBool::No || // IS_PED_HUMAN
        ReadModeBool(0x7D5B1F88E7504BBAULL, &id) != NativeBool::No) // IS_ENTITY_DEAD
        return false;
    const auto model = static_cast<UINT64>(call_u32_1(0xDA76A9F39210D365ULL, id));
    if (!model || ReadModeBool(0x772A1969F649E902ULL, &model) != NativeBool::No) // IS_THIS_MODEL_A_HORSE
        return false;
    animal.species = call_u32_1(0x964000D355219FC0ULL, id); // _GET_PED_ANIMAL_TYPE
    if (!animal.species) return false;
    float x = NAN, y = NAN, z = NAN;
    call_vec3_3(0xA86D5F069399F44DULL, id, 1, 0, &x, &y, &z);
    animal.position = {x, y, z};
    if (!nearby::valid(animal.position)) return false;
    fn_nativeInit(0x7BCC6087D130312AULL); // _GET_PED_QUALITY; retain observed raw value only
    fn_nativePush64(id);
    if (const auto* value = fn_nativeCall()) animal.quality = static_cast<int>(*value);
    return true;
}

// Observe only retained, eligible animals during the same bounded sample.
static int ObserveNearbyCompendium(int ped) {
    const auto id = static_cast<UINT64>(ped);
    fn_nativeInit(0x1CFA0219D8E1CF25ULL); // COMPENDIUM_GET_ENTRY_BY_PED_INDEX
    fn_nativePush64(joaat("ANIMALS"));
    fn_nativePush64(id);
    const auto* entry = fn_nativeCall();
    // Zero is a valid index. Negative or absent means no reliable observation.
    if (!entry || static_cast<int32_t>(*entry) < 0) return -1;
    const auto observed = ReadModeBool(0x23B5E9C5160BC04FULL, &id);
    return observed == NativeBool::Yes ? 1 : observed == NativeBool::No ? 0 : -1;
}

static void NearbyAnimalsJson(char* out, size_t capacity, int player, int ped, nearby::Point origin) {
    snprintf(out, capacity, "null");
    if (!g_nearby_enabled || !fn_worldGetAllPeds || !nearby::valid(origin)) return;
    const auto now = GetTickCount64();
    if (player != g_nearby_last_player || ped != g_nearby_last_ped) {
        g_nearby_sample = {};
        g_nearby_last_ped = ped;
        g_nearby_last_player = player;
    }
    if (!g_nearby_last_ms || now - g_nearby_last_ms >= nearby::interval_ms) {
        g_nearby_last_ms = now;
        g_nearby_sample = nearby::scan(origin, ped, now, fn_worldGetAllPeds, InspectNearbyAnimal,
            [player] { return AllowStorySample(static_cast<UINT64>(player)); }, GetTickCount64,
            ObserveNearbyCompendium);
    }
    if (!g_nearby_sample.available || now - g_nearby_sample.captured_ms >= nearby::interval_ms) return;
    size_t used = 0;
    const auto append = [&](const char* format, auto... args) {
        const auto written = snprintf(out + used, capacity - used, format, args...);
        if (written < 0 || static_cast<size_t>(written) >= capacity - used) return false;
        used += static_cast<size_t>(written);
        return true;
    };
    bool ok = append("{\"state\":\"partial\",\"coverage\":\"bounded_loaded_pool\","
        "\"radius_m\":100,\"age_ms\":%llu,\"animals\":[",
        static_cast<unsigned long long>(now - g_nearby_sample.captured_ms));
    for (size_t i = 0; ok && i < g_nearby_sample.size; ++i) {
        const auto& item = g_nearby_sample.animals[i];
        char quality[8] = "null";
        if (item.quality >= 0) snprintf(quality, sizeof(quality), "%d", item.quality);
        ok = append("%s{\"species_hash\":\"0x%08X\",\"quality_raw\":%s,"
            "\"compendium_observed\":%s,\"distance_m\":%.1f,\"x\":%.2f,\"y\":%.2f,\"z\":%.2f}",
            i ? "," : "", item.species, quality,
            item.compendium_observed == 1 ? "true" : item.compendium_observed == 0 ? "false" : "null", item.distance,
            item.position.x, item.position.y, item.position.z);
    }
    if (!ok || !append("]}")) snprintf(out, capacity, "null");
}

static void ResetNearbyAnimals() {
    g_nearby_sample = {};
    // Keep the last scan timestamp across a mode transition so reentry cannot bypass the throttle.
    g_nearby_last_ped = 0;
    g_nearby_last_player = -1;
}

static story_cache::Identity ReadStoryIdentity() {
    fn_nativeInit(0x217E9DC48139933DULL); // PLAYER::PLAYER_ID
    const auto* raw_player = fn_nativeCall();
    if (!raw_player) return {};
    const int player = static_cast<int>(raw_player[0]);
    if (player < 0) return {};
    fn_nativeInit(0x096275889B8E0EE0ULL); // PLAYER::PLAYER_PED_ID
    const auto* raw_ped = fn_nativeCall();
    return {player, raw_ped ? static_cast<int>(raw_ped[0]) : 0};
}

static void TickTelemetryOnce() {
    if (InterlockedCompareExchange(&g_inTick, 1, 0) != 0) return;

    const auto identity = ReadStoryIdentity();
    const int playerId = identity.player;
    const int playerPed = identity.ped;
    if (!identity.valid() || !AllowStorySample(static_cast<UINT64>(playerId))) {
        PublishStorySnapshot("null");
        InterlockedExchange(&g_inTick, 0);
        return;
    }
    static char local_buf[SNAPSHOT_CAPACITY];
    int payload_written = 0;
    if (!playerPed || !call_int_1(0xD42BD6EB2E0F1677ULL, (UINT64)playerPed)) {
        PublishStorySnapshot("null");
        InterlockedExchange(&g_inTick, 0);
        return;
    } else {
            float px = NAN, py = NAN, pz = NAN;
            call_vec3_3(0xA86D5F069399F44DULL, (UINT64)playerPed, 1, 1, &px, &py, &pz); // GET_ENTITY_COORDS
            if (!nearby::valid({px, py, pz})) {
                // Missing or malformed native coordinates are not an observed origin.
                PublishStorySnapshot("null");
                InterlockedExchange(&g_inTick, 0);
                return;
            }
            char nearby_json[1536];
            NearbyAnimalsJson(nearby_json, sizeof(nearby_json), playerId, playerPed, {px, py, pz});
            float heading = call_float_1(0xC230DD956E2F5507ULL, (UINT64)playerPed);      // GET_ENTITY_HEADING
            int health = call_int_1(0x82368787EA73C0F7ULL, (UINT64)playerPed);           // GET_ENTITY_HEALTH
            int max_health = call_int_2(0x15D757606D170C3CULL, (UINT64)playerPed, 0);    // GET_ENTITY_MAX_HEALTH

            int health_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)playerPed, 0);   // _GET_ATTRIBUTE_CORE_VALUE
            int stamina_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)playerPed, 1);
            int dead_eye_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)playerPed, 2);

            int health_rank = call_int_2(0xA4C8E23E29040DE0ULL, (UINT64)playerPed, 0);   // GET_ATTRIBUTE_RANK
            int stamina_rank = call_int_2(0xA4C8E23E29040DE0ULL, (UINT64)playerPed, 1);
            int dead_eye_rank = call_int_2(0xA4C8E23E29040DE0ULL, (UINT64)playerPed, 2);
            char honor_json[12];
            ReadHonorStatJson(honor_json, sizeof(honor_json));

            int cash_cents = call_int_0(0x0C02DABFA3B98176ULL);                          // _MONEY_GET_CASH_BALANCE
            int bounty_cents = call_int_1(0x54310AAB97B92816ULL, (UINT64)playerId);      // LAW::GET_BOUNTY
            char state_bounty_json[384];
            ReadStateBountyJson(state_bounty_json, sizeof(state_bounty_json));
            int wanted_level = call_int_1(0xABC532F9098BFD9DULL, (UINT64)playerId);      // GET_PLAYER_WANTED_LEVEL

            const auto mission_flag = ReadModeBool(0xB15CD1CF58771DE1ULL); // MISC::GET_MISSION_FLAG
            int hours = call_int_0(0xC82CF208C2B19199ULL);                               // GET_CLOCK_HOURS
            int minutes = call_int_0(0x4E162231B823DBBFULL);                             // GET_CLOCK_MINUTES
            float temp_c = call_float_3f(0xB98B78C3768AF6E0ULL, px, py, pz);             // _GET_TEMPERATURE_AT_COORDS

            // Fixed read-only native with documented Hash*, Hash*, float* outputs.
            UINT64 weather_from_slot = 0, weather_to_slot = 0, weather_blend_slot = 0xBF800000ULL;
            float weather_blend;
            fn_nativeInit(0x0AC679B2342F14F2ULL);
            fn_nativePush64(reinterpret_cast<UINT64>(&weather_from_slot));
            fn_nativePush64(reinterpret_cast<UINT64>(&weather_to_slot));
            fn_nativePush64(reinterpret_cast<UINT64>(&weather_blend_slot));
            fn_nativeCall();
            const uint32_t weather_from = static_cast<uint32_t>(weather_from_slot);
            const uint32_t weather_to = static_cast<uint32_t>(weather_to_slot);
            const uint32_t blend_bits = static_cast<uint32_t>(weather_blend_slot);
            memcpy(&weather_blend, &blend_bits, sizeof(weather_blend));
            char weather_json[112] = "null";
            if (weather_from && weather_to && weather_blend >= 0.0f && weather_blend <= 1.0f) {
                snprintf(weather_json, sizeof(weather_json),
                         "{\"from_hash\":\"0x%08X\",\"to_hash\":\"0x%08X\",\"blend_to\":%.4f}",
                         weather_from, weather_to, weather_blend);
            }
            const UINT64 effect_ped = static_cast<UINT64>(playerPed);
            const auto drunk = ReadModeBool(0x50F124E6EF188B22ULL, &effect_ped);
            // FIRE::IS_ENTITY_ON_FIRE(Entity); a single selected status, not an effect enumeration.
            const auto on_fire = ReadModeBool(0x1BD7C371CE257C3EULL, &effect_ped);

            uint32_t state_hash = call_zone_at_coords(px, py, pz, 0);
            bool town_zone_read = false;
            uint32_t town_hash = call_zone_at_coords(px, py, pz, 1, &town_zone_read);
            uint32_t district_hash = call_zone_at_coords(px, py, pz, 10);

            int wp_active = call_int_0(0x202B1BBFC6AB5EE4ULL);                           // IS_WAYPOINT_ACTIVE
            float wpx = 0.0f, wpy = 0.0f, wpz = 0.0f;
            if (wp_active) {
                call_vec3_0(0x29B30D07C3F7873BULL, &wpx, &wpy, &wpz);                    // _GET_WAYPOINT_COORDS
            }
            const int on_mount = call_int_1(0x460BC76A0E10655EULL, (UINT64)playerPed);
            const auto horse_selection = horse_identity::select(
                on_mount == 1,
                [&] { return call_int_1(0xE7E11B8DCBED1058ULL, (UINT64)playerPed); },
                [&] { return call_int_1(0x46FA0AE18F4C7FA9ULL, (UINT64)playerId); },
                [&] { return call_int_1(0xF49F14462F0AE27CULL, (UINT64)playerId); },
                [&] { return call_int_1(0x4C8B59171957BCF7ULL, (UINT64)playerPed); },
                [&](int candidate) {
                    return call_int_1(0xD42BD6EB2E0F1677ULL, static_cast<UINT64>(candidate)) == 1;
                });
            const int mount = horse_selection.handle;
            const char* horse_source = horse_selection.source;
            const int has_horse = mount > 0;
            float hx = 0.0f, hy = 0.0f, hz = 0.0f, h_dist = 0.0f;
            int h_health = 0, h_max_health = 0, h_health_core = 0, h_stamina_core = 0;
            uint32_t h_model = 0;
            char horse_stamina[32] = "null";
            char horse_bonding_rank[32] = "null";
            char horse_bonding_points[32] = "null";
            const char* horse_breed = "null";
            const char* horse_coat = "null";
            if (has_horse) {
                call_vec3_3(0xA86D5F069399F44DULL, (UINT64)mount, 1, 1, &hx, &hy, &hz);
                float dx = px - hx, dy = py - hy, dz = pz - hz;
                h_dist = sqrtf(dx * dx + dy * dy + dz * dz);
                h_health = call_int_1(0x82368787EA73C0F7ULL, (UINT64)mount);
                h_max_health = call_int_2(0x15D757606D170C3CULL, (UINT64)mount, 0);
                h_health_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)mount, 0);
                h_stamina_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)mount, 1);
                // Read documented attribute index 7 (PA_BONDING) on the selected ped.
                fn_nativeInit(0xA4C8E23E29040DE0ULL); // GET_ATTRIBUTE_RANK
                fn_nativePush64(static_cast<UINT64>(mount));
                fn_nativePush64(7);
                const auto rank = horse_identity::nonnegative_attribute(fn_nativeCall(), 4);
                if (rank) snprintf(horse_bonding_rank, sizeof(horse_bonding_rank), "%u", *rank);
                fn_nativeInit(0x219DA04BAA9CB065ULL); // GET_ATTRIBUTE_POINTS
                fn_nativePush64(static_cast<UINT64>(mount));
                fn_nativePush64(7);
                const auto points = horse_identity::nonnegative_attribute(fn_nativeCall());
                if (points) snprintf(horse_bonding_points, sizeof(horse_bonding_points), "%u", *points);
                h_model = call_u32_1(0xDA76A9F39210D365ULL, (UINT64)mount);              // GET_ENTITY_MODEL
                fn_nativeInit(0x22F2A386D43048A9ULL); // _GET_PED_STAMINA_NORMALIZED
                fn_nativePush64(static_cast<UINT64>(mount));
                const auto stamina = horse_identity::normalized_stamina(fn_nativeCall());
                if (stamina) snprintf(horse_stamina, sizeof(horse_stamina), "%.4f", *stamina);
                switch (h_model) {
                case static_cast<uint32_t>(-2026265047):
                    horse_breed = "\"Ardennes\""; horse_coat = "\"Iron Grey Roan\""; break;
                case static_cast<uint32_t>(-1999198818):
                    horse_breed = "\"Arabian\""; horse_coat = "\"Black\""; break;
                case static_cast<uint32_t>(-925223936):
                    horse_breed = "\"Arabian\""; horse_coat = "\"White\""; break;
                case 446670976u:
                    horse_breed = "\"Tennessee Walker\""; horse_coat = "\"Mahogany Bay\""; break;
                case 802784330u:
                    horse_breed = "\"Shire\""; horse_coat = "\"Raven Black\""; break;
                }
            }

            // Do not attribute last-mounted fallback cargo to the active horse.
            char horse_cargo_json[768];
            const bool current_or_owned = has_horse &&
                ((on_mount && call_int_1(0xE7E11B8DCBED1058ULL, (UINT64)playerPed) == mount) ||
                 call_int_1(0xF49F14462F0AE27CULL, (UINT64)playerId) == mount);
            horse_cargo::BuildHorseCargo(horse_cargo_json, sizeof(horse_cargo_json),
                current_or_owned ? mount : 0,
                [](UINT64 hash, auto... args) -> std::optional<uint32_t> {
                    fn_nativeInit(hash);
                    (fn_nativePush64(static_cast<UINT64>(args)), ...);
                    const auto* value = fn_nativeCall();
                    if (!value) return std::nullopt;
                    return static_cast<uint32_t>(value[0]);
                });

            // Active weapon
            uint32_t cur_weapon_hash = 0;
            const bool weapon_observed =
                call_int_5(0x3A87E44BB9A01D54ULL, (UINT64)playerPed, (UINT64)&cur_weapon_hash, 1, 0, 0) == 1;
            char degradation_json[32] = "null";
            char barrels_json[64] = "null";
            char ammo_subtypes_json[256] = "null";
            if (weapon_observed && cur_weapon_hash && cur_weapon_hash != 0xA2719263U) {
                fn_nativeInit(0x7FEAD38B326B9F74ULL); // GET_PED_AMMO_TYPE_FROM_WEAPON
                fn_nativePush64((UINT64)playerPed);
                fn_nativePush64((UINT64)cur_weapon_hash);
                const UINT64* ammo_type_raw = fn_nativeCall();
                const uint32_t reported_type = ammo_type_raw ? (uint32_t)ammo_type_raw[0] : 0;
                weapon_ammo::build(ammo_subtypes_json, sizeof(ammo_subtypes_json),
                    reported_type, [playerPed](uint32_t type) {
                        fn_nativeInit(0x39D22031557946C1ULL); // GET_PED_AMMO_BY_TYPE
                        fn_nativePush64((UINT64)playerPed);
                        fn_nativePush64((UINT64)type);
                        const UINT64* count = fn_nativeCall();
                        return count ? (int32_t)(uint32_t)count[0] : -1;
                    });
                // Read the object from the same attachment point as the observed weapon.
                const int object = call_int_2(0x3B390A939AF0B5FCULL, (UINT64)playerPed, 0);
                if (object > 0 && call_int_1(0xD42BD6EB2E0F1677ULL, (UINT64)object) == 1) {
                    fn_nativeInit(0x0D78E1097F89E637ULL); // GET_WEAPON_DEGRADATION
                    fn_nativePush64((UINT64)object);
                    const UINT64* raw = fn_nativeCall();
                    if (raw) {
                        const float value = unpack_float(raw[0]);
                        if (value >= 0.0f && value <= 1.0f)
                            snprintf(degradation_json, sizeof(degradation_json), "%.4f", (double)value);
                    }
                    // Narrow model-specific catalog; other weapons stay unknown.
                    const char* barrel_short = nullptr;
                    const char* barrel_long = nullptr;
                    if (cur_weapon_hash == joaat("WEAPON_REVOLVER_CATTLEMAN")) {
                        barrel_short = "COMPONENT_REVOLVER_CATTLEMAN_BARREL_SHORT";
                        barrel_long = "COMPONENT_REVOLVER_CATTLEMAN_BARREL_LONG";
                    } else if (cur_weapon_hash == joaat("WEAPON_REVOLVER_SCHOFIELD")) {
                        barrel_short = "COMPONENT_REVOLVER_SCHOFIELD_BARREL_SHORT";
                        barrel_long = "COMPONENT_REVOLVER_SCHOFIELD_BARREL_LONG";
                    }
                    if (barrel_short && barrel_long) {
                        auto observe_barrel = [object](const char* component) {
                            fn_nativeInit(0x76A18844E743BF91ULL); // HAS_WEAPON_GOT_WEAPON_COMPONENT
                            fn_nativePush64((UINT64)object);
                            fn_nativePush64((UINT64)joaat(component));
                            const UINT64* raw = fn_nativeCall();
                            if (!raw || (uint32_t)raw[0] > 1) return "null";
                            return (uint32_t)raw[0] ? "true" : "false";
                        };
                        const char* short_value = observe_barrel(barrel_short);
                        const char* long_value = observe_barrel(barrel_long);
                        snprintf(barrels_json, sizeof(barrels_json),
                                 "{\"short\":%s,\"long\":%s}", short_value, long_value);
                    }
                }
            }
            const char* cur_wep_name = LookupWeaponName(cur_weapon_hash);
            char cur_wep_buf[64];
            if (cur_wep_name) {
                snprintf(cur_wep_buf, sizeof(cur_wep_buf), "%s", cur_wep_name);
            } else {
                snprintf(cur_wep_buf, sizeof(cur_wep_buf), "0x%08X", cur_weapon_hash);
            }

            // Build weapons JSON array
            char weapons_json[2048];
            int wpos = snprintf(weapons_json, sizeof(weapons_json), "[");
            size_t wep_count = sizeof(WEAPONS_TABLE) / sizeof(WEAPONS_TABLE[0]);
            int first_w = 1;
            unsigned ammo_type_reads = 0;
            uint32_t pool_types[8]{};
            unsigned pool_count = 0;
            char ammo_pools_json[384] = "{";
            size_t pool_pos = 1;
            for (size_t i = 0; i < wep_count && wpos < (int)sizeof(weapons_json) - 192; ++i) {
                int has_w = call_int_4(0x8DECB02F88F428BCULL, (UINT64)playerPed, (UINT64)WEAPONS_TABLE[i].hash, 0, 0);
                if (has_w) {
                    int ammo = call_int_2(0x015A522136D7F951ULL, (UINT64)playerPed, (UINT64)WEAPONS_TABLE[i].hash);
                    char pool_json[16] = "null";
                    if (ammo_type_reads < 8) {
                        ++ammo_type_reads;
                        fn_nativeInit(0x7FEAD38B326B9F74ULL); // GET_PED_AMMO_TYPE_FROM_WEAPON
                        fn_nativePush64((UINT64)playerPed);
                        fn_nativePush64((UINT64)WEAPONS_TABLE[i].hash);
                        const UINT64* raw = fn_nativeCall();
                        const uint32_t type = raw ? (uint32_t)raw[0] : 0;
                        if (type) {
                            snprintf(pool_json, sizeof(pool_json), "\"0x%08X\"", type);
                            unsigned i_pool = 0;
                            while (i_pool < pool_count && pool_types[i_pool] != type) ++i_pool;
                            if (i_pool == pool_count) {
                                pool_types[pool_count++] = type;
                                fn_nativeInit(0x39D22031557946C1ULL); // GET_PED_AMMO_BY_TYPE
                                fn_nativePush64((UINT64)playerPed);
                                fn_nativePush64((UINT64)type);
                                const UINT64* amount_raw = fn_nativeCall();
                                const int amount = amount_raw ? (int32_t)amount_raw[0] : -1;
                                char value[16] = "null";
                                if (amount >= 0) snprintf(value, sizeof(value), "%d", amount);
                                const int n = snprintf(ammo_pools_json + pool_pos,
                                    sizeof(ammo_pools_json) - pool_pos,
                                    "%s\"0x%08X\":%s", pool_pos == 1 ? "" : ",", type, value);
                                if (n > 0 && (size_t)n < sizeof(ammo_pools_json) - pool_pos - 1)
                                    pool_pos += (size_t)n;
                            }
                        }
                    }
                    wpos += snprintf(weapons_json + wpos, sizeof(weapons_json) - wpos,
                                     "%s{\"name\":\"%s\",\"hash\":\"0x%08X\",\"ammo\":%d,\"ammo_pool_hash\":%s}",
                                     first_w ? "" : ",", WEAPONS_TABLE[i].name, WEAPONS_TABLE[i].hash, ammo, pool_json);
                    first_w = 0;
                }
            }
            snprintf(weapons_json + wpos, sizeof(weapons_json) - wpos, "]");

            snprintf(ammo_pools_json + pool_pos, sizeof(ammo_pools_json) - pool_pos, "}");

            // Arrow ammo breakdown
            char arrows_json[512];
            int apos = snprintf(arrows_json, sizeof(arrows_json), "{");
            size_t arr_count = sizeof(ARROW_TYPES) / sizeof(ARROW_TYPES[0]);
            for (size_t i = 0; i < arr_count && apos < (int)sizeof(arrows_json) - 64; ++i) {
                int cnt = call_int_2(0x39D22031557946C1ULL, (UINT64)playerPed, (UINT64)joaat(ARROW_TYPES[i]));
                apos += snprintf(arrows_json + apos, sizeof(arrows_json) - apos,
                                 "%s\"%s\":%d", i == 0 ? "" : ",", ARROW_TYPES[i], cnt);
            }
            snprintf(arrows_json + apos, sizeof(arrows_json) - apos, "}");

            // Inventory / Satchel items & Trinkets
            fn_nativeInit(0x13D234A2A3F66E63ULL);
            fn_nativePush64(static_cast<UINT64>(playerPed));
            const auto* inventory_result = fn_nativeCall();
            const int inv_id = satchel_count::story_inventory_id(inventory_result);
            char inv_json[2048];
            int ipos = snprintf(inv_json, sizeof(inv_json), "{");
            bool first_item = true;
            size_t inv_count = sizeof(INVENTORY_TABLE) / sizeof(INVENTORY_TABLE[0]);
            for (size_t i = 0; inv_id > 0 && i < inv_count && ipos < (int)sizeof(inv_json) - 64; ++i) {
                fn_nativeInit(0xE787F05DFC977BDEULL);
                fn_nativePush64(static_cast<UINT64>(inv_id));
                fn_nativePush64(joaat(INVENTORY_TABLE[i].item_id));
                fn_nativePush64(0);
                const auto* count_result = fn_nativeCall();
                const int n = satchel_count::append(inv_json + ipos, sizeof(inv_json) - ipos,
                                                    count_result, INVENTORY_TABLE[i].key, first_item);
                if (n < 0) break;
                if (!n) continue;
                ipos += n;
                first_item = false;
            }
            snprintf(inv_json + ipos, sizeof(inv_json) - ipos, "}");

            // Challenges, Camp Upgrades & Trinkets (refreshed every ~1s = 5 ticks)
            static char compendium_progress_json[768] = "";
            static char challenges_json[8192] = "{}";
            static char camp_upgrades_json[1024] = "{\"available\":false}";
            static char trinkets_json[2048] = "{\"owned\":{},\"ingredients\":{}}";
            if (g_story_sections.needs_refresh(identity, inv_id)) {
                if (g_compendium_progress_enabled)
                    ReadCompendiumProgressJson(compendium_progress_json, sizeof(compendium_progress_json));
                BuildChallengesJson(challenges_json, sizeof(challenges_json));
                BuildCampUpgradesJson(camp_upgrades_json, sizeof(camp_upgrades_json));
                if (inv_id > 0) BuildTrinketsJson(inv_id, trinkets_json, sizeof(trinkets_json));
                else snprintf(trinkets_json, sizeof(trinkets_json), "null");
            }

            if (inv_id <= 0) snprintf(trinkets_json, sizeof(trinkets_json), "null");
            char story_progress_json[256];
            ReadStoryProgressJson(story_progress_json, sizeof(story_progress_json));
            payload_written = snprintf(local_buf, sizeof(local_buf),
                "{\n"
                "  \"bridge_active\": true,\n"
                "  \"in_game\": true,\n"
                "  \"player\": {\n"
                "    \"coords\": {\"x\": %.2f, \"y\": %.2f, \"z\": %.2f},\n"
                "    \"heading\": %.1f,\n"
                "    \"health\": %d,\n"
                "    \"max_health\": %d,\n"
                "    \"health_core\": %d,\n"
                "    \"stamina_core\": %d,\n"
                "    \"dead_eye_core\": %d,\n"
                "    \"health_rank\": %d,\n"
                "    \"stamina_rank\": %d,\n"
                "    \"dead_eye_rank\": %d,\n"
                "    \"honor_stat_raw\": %s,\n"
                "    \"cash_cents\": %d,\n"
                "    \"cash_dollars\": %.2f,\n"
                "    \"bounty_raw\": %d,\n"
                "    \"bounty_by_state\": %s,\n"
                "    \"wanted_level\": %d,\n"
                "    \"active_weapon\": \"%s\",\n"
                "    \"active_weapon_hash\": \"0x%08X\",\n"
                "    \"active_weapon_degradation\": %s,\n"
                "    \"active_weapon_barrels\": %s,\n"
                "    \"active_weapon_ammo_subtypes\": %s,\n"
                "    \"inventory_id\": %d,\n"
                "    \"owned_weapons\": %s,\n"
                "    \"ammo_pools\": %s,\n"
                "    \"arrows\": %s,\n"
                "    \"inventory\": %s\n"
                "  },\n"
                "  \"horse\": {\n"
                "    \"active\": %s,\n"
                "    \"selection\": \"%s\",\n"
                "    \"custom_name\": null,\n"
                "    \"breed\": %s,\n"
                "    \"coat\": %s,\n"
                "    \"stamina_fraction\": %s,\n"
                "    \"on_mount\": %s,\n"
                "    \"model_hash\": \"0x%08X\",\n"
                "    \"coords\": {\"x\": %.2f, \"y\": %.2f, \"z\": %.2f},\n"
                "    \"distance\": %.2f,\n"
                "    \"health\": %d,\n"
                "    \"max_health\": %d,\n"
                "    \"health_core\": %d,\n"
                "    \"stamina_core\": %d,\n"
                "    \"bonding_rank\": %s,\n"
                "    \"bonding_points_raw\": %s,\n"
                "    \"cargo\": %s\n"
                "  },\n"
                "  \"world\": {\n"
                "    \"mission_flag\": %s,\n"
                "    \"time\": \"%02d:%02d\",\n"
                "    \"temperature_c\": %.1f,\n"
                "    \"weather_transition\": %s,\n"
                "    \"player_drunk\": %s,\n"
                "    \"player_on_fire\": %s,\n"
                "    \"state_hash\": \"0x%08X\",\n"
                "    \"town_hash\": \"0x%08X\",\n"
                "    \"town_zone_read\": %s,\n"
                "    \"district_hash\": \"0x%08X\",\n"
                "    \"waypoint_active\": %s,\n"
                "    \"waypoint_coords\": {\"x\": %.2f, \"y\": %.2f}\n"
                "  },\n"
                "  \"challenges\": %s,\n"
                "  \"camp_upgrades\": %s,\n"
                "  \"story_progress\": %s,\n"
                "  \"trinkets\": %s\n"
                "}",
                px, py, pz,
                heading,
                health, max_health,
                health_core, stamina_core, dead_eye_core,
                health_rank, stamina_rank, dead_eye_rank, honor_json,
                cash_cents, (double)cash_cents / 100.0,
                bounty_cents, state_bounty_json, wanted_level,
                cur_wep_buf, cur_weapon_hash, degradation_json, barrels_json, ammo_subtypes_json,
                inv_id,
                weapons_json, ammo_pools_json,
                arrows_json,
                inv_json,
                has_horse ? "true" : "false",
                horse_source, horse_breed, horse_coat, horse_stamina,
                on_mount ? "true" : "false",
                h_model,
                hx, hy, hz,
                h_dist,
                h_health, h_max_health,
                h_health_core, h_stamina_core,
                horse_bonding_rank, horse_bonding_points, horse_cargo_json,
                mission_flag == NativeBool::Yes ? "true" : mission_flag == NativeBool::No ? "false" : "null",
                hours, minutes,
                temp_c,
                weather_json,
                drunk == NativeBool::Yes ? "true" : drunk == NativeBool::No ? "false" : "null",
                on_fire == NativeBool::Yes ? "true" : on_fire == NativeBool::No ? "false" : "null",
                state_hash, town_hash, town_zone_read ? "true" : "false", district_hash,
                wp_active ? "true" : "false",
                wpx, wpy,
                challenges_json,
                camp_upgrades_json,
                story_progress_json,
                trinkets_json
            );
            if (payload_written > 0 && static_cast<size_t>(payload_written) < sizeof(local_buf)) {
                nearby::append_sample(local_buf, sizeof(local_buf), static_cast<size_t>(payload_written), nearby_json);
                if (g_compendium_progress_enabled)
                    compendium_progress::append_sample(local_buf, sizeof(local_buf), strlen(local_buf),
                        compendium_progress_json);
            }
    }

    const bool story = identity.matches(ReadStoryIdentity()) &&
        AllowStorySample(static_cast<UINT64>(playerId));
    const bool payload_complete = payload_written > 0 &&
        static_cast<size_t>(payload_written) < sizeof(local_buf);
    const bool accepted = story && payload_complete;
    // Clear diagnostics from the old player/ped before making new core data visible.
    if (accepted && g_diagnostics_enabled && g_diagnostic_cache.track(identity))
        PublishDiagnosticSnapshot("null");
    PublishStorySnapshot(accepted ? local_buf : "null");
    if (accepted) SampleDiagnostics(identity);

    InterlockedExchange(&g_inTick, 0);
}

// The historical "waypoint" is a custom GPS multi-route, not the
// player's normal red map pin. Never clear the player's own waypoint.
static bool DispatchWaypoint(waypoint::Point point) {
    if (!g_running || !g_waypoint_ready) return false;
    fn_nativeInit(0x9E0AB9AAEE87CE28ULL); // MAP::CLEAR_GPS_MULTI_ROUTE
    fn_nativeCall();
    fn_nativeInit(0x3D3D15AF7BCAAF83ULL); // MAP::START_GPS_MULTI_ROUTE
    fn_nativePush64(joaat("COLOR_WAYPOINT"));
    fn_nativePush64(1);
    fn_nativePush64(1);
    fn_nativeCall();
    fn_nativeInit(0x64C59DD6834FA942ULL); // MAP::ADD_POINT_TO_GPS_MULTI_ROUTE
    fn_nativePush64(pack_float(static_cast<float>(point.x)));
    fn_nativePush64(pack_float(static_cast<float>(point.y)));
    fn_nativePush64(pack_float(static_cast<float>(point.z)));
    fn_nativePush64(0);
    fn_nativeCall();
    fn_nativeInit(0x4426D65E029A4DC0ULL); // MAP::SET_GPS_MULTI_ROUTE_RENDER
    fn_nativePush64(1);
    fn_nativeCall();
    return true; // Dispatch only: these void natives do not confirm map effect.
}

static bool VerifyWaypointStory() {
    if (!g_running || !g_waypoint_ready ||
        ReadModeBool(0x535384D6067BA42EULL) != NativeBool::No || // HUD::IS_PAUSE_MENU_ACTIVE
        ReadModeBool(0x71D4BF5890659B0CULL) != NativeBool::No)    // DLC::GET_IS_LOADING_SCREEN_ACTIVE
        return false;
    fn_nativeInit(0x217E9DC48139933DULL); // PLAYER::PLAYER_ID
    const auto* player_value = fn_nativeCall();
    if (!player_value) return false;
    const auto player = static_cast<int>(*player_value);
    if (player < 0) return false;
    fn_nativeInit(0x096275889B8E0EE0ULL); // PLAYER::PLAYER_PED_ID
    const auto* ped_value = fn_nativeCall();
    if (!ped_value || static_cast<int>(*ped_value) <= 0) return false;
    const UINT64 ped = static_cast<unsigned int>(*ped_value);
    return ReadModeBool(0xD42BD6EB2E0F1677ULL, &ped) == NativeBool::Yes &&
        AllowStorySample(static_cast<UINT64>(player));
}
// In-process integration only; never exposed on either socket or through MCP.
extern "C" __declspec(dllexport) void Rdr2McpRequestStop() {
    g_running.store(false);
}

// Never wait on a worker under the loader lock or block the game thread.
// Retain worker handles until the callback drains them. Winsock I/O already
// has finite per-request deadlines. The overall drain budget is independent
// of either worker's outcome; a scheduling/OS stall cannot force termination.
static void DrainWorkers(HANDLE http_worker, HANDLE waypoint_worker) {
    const ULONGLONG deadline = GetTickCount64() + 1500;
    HANDLE workers[] = {http_worker, waypoint_worker};
    while (true) {
        bool pending = false;
        for (HANDLE& worker : workers) {
            if (!worker) continue;
            if (WaitForSingleObject(worker, 0) == WAIT_TIMEOUT) {
                pending = true;
            } else {
                CloseHandle(worker);
                worker = nullptr;
            }
        }
        if (!pending || GetTickCount64() >= deadline) break;
        fn_scriptWait(25);
    }
    // Even if the budget is exhausted, the module and shared state stay alive
    // until process exit. Closing thread handles does not terminate workers.
    for (HANDLE worker : workers) {
        if (worker) CloseHandle(worker);
    }
}

static void ScriptMain() {
    // The supported callback is invoked outside DLL attach. The plugin is
    // process-lifetime once activated; ScriptHook has no pre-unload drain hook.
    if (!g_running || g_server_started.exchange(true)) return;
    g_story_sections.invalidate();
    HMODULE module = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                            GET_MODULE_HANDLE_EX_FLAG_PIN,
                            reinterpret_cast<LPCWSTR>(&g_server_started), &module)) {
        Rdr2McpRequestStop();
        return;
    }
    char diagnostics_flag[2]{};
    g_diagnostics_enabled = GetEnvironmentVariableA("RDR2_ENABLE_DIAGNOSTICS", diagnostics_flag,
        sizeof(diagnostics_flag)) == 1 && diagnostics_flag[0] == '1';
    char camp_flag[2]{};
    g_camp_ledger_enabled = GetEnvironmentVariableA("RDR2_ENABLE_EXPERIMENTAL_CAMP", camp_flag,
        sizeof(camp_flag)) == 1 && camp_flag[0] == '1';
    char honor_flag[2]{};
    g_honor_stat_enabled = GetEnvironmentVariableA("RDR2_ENABLE_HONOR_STAT", honor_flag,
        sizeof(honor_flag)) == 1 && honor_flag[0] == '1';
    char compendium_flag[2]{};
    g_compendium_progress_enabled = GetEnvironmentVariableA("RDR2_ENABLE_COMPENDIUM_PROGRESS", compendium_flag,
        sizeof(compendium_flag)) == 1 && compendium_flag[0] == '1';
    char story_progress_flag[2]{};
    g_story_progress_enabled = GetEnvironmentVariableA("RDR2_ENABLE_STORY_PROGRESS", story_progress_flag,
        sizeof(story_progress_flag)) == 1 && story_progress_flag[0] == '1';
    char state_bounty_flag[2]{};
    g_state_bounty_enabled = GetEnvironmentVariableA("RDR2_ENABLE_STATE_BOUNTY", state_bounty_flag,
        sizeof(state_bounty_flag)) == 1 && state_bounty_flag[0] == '1';
    if (g_diagnostics_enabled || g_camp_ledger_enabled || g_honor_stat_enabled ||
        g_compendium_progress_enabled || g_story_progress_enabled || g_state_bounty_enabled) ResolveGameFileVersion();
    char nearby_flag[2]{};
    g_nearby_enabled = GetEnvironmentVariableA("RDR2_ENABLE_NEARBY_ANIMALS", nearby_flag,
        sizeof(nearby_flag)) == 1 && nearby_flag[0] == '1';
    const HANDLE worker = CreateThread(nullptr, 0, HttpServerThread, nullptr, 0, nullptr);
    if (!worker) {
        Rdr2McpRequestStop();
        return;
    }
    HANDLE waypoint_worker = nullptr;
    bool initialized = false;
    const ULONGLONG startup_deadline = GetTickCount64() + 5000;
    while (g_running) {
        if (g_http_ready) {
            if (!initialized) {
                waypoint_worker = StartWaypointServer();
                initialized = true;
            }
            if (g_running && g_waypoint_ready && g_waypoints)
                g_waypoints->tick(GetTickCount64(), VerifyWaypointStory, DispatchWaypoint);
            if (g_running) TickTelemetryOnce();
        } else if (!initialized && GetTickCount64() >= startup_deadline) {
            Rdr2McpRequestStop();
            break;
        }
        if (g_running) fn_scriptWait(200);
    }
    Rdr2McpRequestStop();
    DrainWorkers(worker, waypoint_worker);
}

static bool ResolveScriptHook() {
    HMODULE hSH = GetModuleHandleA("ScriptHookRDR2.dll");
    if (!hSH) return false;

    fn_scriptRegister   = (fn_scriptRegister_t)  GetProcAddress(hSH, "?scriptRegister@@YAXPEAUHINSTANCE__@@P6AXXZ@Z");
    fn_scriptUnregister = (fn_scriptUnregister_t)GetProcAddress(hSH, "?scriptUnregister@@YAXPEAUHINSTANCE__@@@Z");
    fn_scriptWait       = (fn_scriptWait_t)      GetProcAddress(hSH, "?scriptWait@@YAXK@Z");
    fn_nativeInit       = (fn_nativeInit_t)      GetProcAddress(hSH, "?nativeInit@@YAX_K@Z");
    fn_nativePush64     = (fn_nativePush64_t)    GetProcAddress(hSH, "?nativePush64@@YAX_K@Z");
    fn_nativeCall       = (fn_nativeCall_t)      GetProcAddress(hSH, "?nativeCall@@YAPEA_KXZ");
    fn_getGlobalPtr     = (fn_getGlobalPtr_t)    GetProcAddress(hSH, "?getGlobalPtr@@YAPEA_KH@Z");

    fn_worldGetAllPeds = reinterpret_cast<PedEnumerator>(
        GetProcAddress(hSH, "?worldGetAllPeds@@YAHPEAHH@Z"));

    return (fn_scriptRegister && fn_scriptUnregister && fn_scriptWait &&
            fn_nativeInit && fn_nativePush64 && fn_nativeCall);
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID reserved) {
    switch (ul_reason_for_call) {
    case DLL_PROCESS_ATTACH:
        DisableThreadLibraryCalls(hModule);
        if (ResolveScriptHook()) {
            g_hModule = hModule;
            fn_scriptRegister(hModule, ScriptMain);
        }
        break;
    case DLL_PROCESS_DETACH:
        // Process exit reclaims sockets. Do not call out to ScriptHook or
        // Winsock under the loader lock during process termination.
        // An unactivated explicit unload only unregisters its SDK callback.
        if (!reserved && fn_scriptUnregister && g_hModule) {
            fn_scriptUnregister(g_hModule);
        }
        break;
    }
    return TRUE;
}
