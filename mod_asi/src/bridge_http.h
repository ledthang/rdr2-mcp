#pragma once

#include <cstddef>
#include <string_view>

namespace bridge_http {
constexpr std::size_t max_request = 4096;
constexpr std::size_t token_size = 64;

inline bool valid_token(std::string_view token) {
    if (token.size() != token_size) return false;
    for (char ch : token) {
        if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
    }
    return true;
}

inline bool matches_token(std::string_view a, std::string_view b) {
    if (a.size() != token_size || b.size() != token_size) return false;
    unsigned diff = 0;
    for (std::size_t i = 0; i < token_size; ++i) diff |= a[i] ^ b[i];
    return diff == 0;
}

inline bool header_is(std::string_view name, std::string_view expected) {
    if (name.size() != expected.size()) return false;
    for (std::size_t i = 0; i < name.size(); ++i) {
        char ch = name[i];
        if (ch >= 'A' && ch <= 'Z') ch += 'a' - 'A';
        if (ch != expected[i]) return false;
    }
    return true;
}

inline int authorize(std::string_view request, std::string_view host, std::string_view token, bool diagnostics_enabled = false) {
    if (!valid_token(token)) return 403;
    if (request.size() > max_request) return 431;
    const auto end = request.find("\r\n\r\n");
    if (end == request.npos || end + 4 != request.size()) return 400;
    const auto first = request.find("\r\n");
    const auto line = request.substr(0, first);
    if (line != "GET /status HTTP/1.1" &&
        !(diagnostics_enabled && line == "GET /diagnostics HTTP/1.1")) return 404;
    request.remove_prefix(first + 2);
    bool seen_host = false, seen_auth = false, seen_length = false;
    while (!request.empty() && request != "\r\n") {
        const auto line_end = request.find("\r\n");
        if (line_end == request.npos) return 400;
        const auto line = request.substr(0, line_end);
        const auto colon = line.find(':');
        if (colon == line.npos || colon == 0) return 400;
        const auto name = line.substr(0, colon);
        auto value = line.substr(colon + 1);
        for (const char ch : name) {
            if (!((ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'Z')
                  || (ch >= 'a' && ch <= 'z') || ch == '-')) return 400;
        }
        for (const unsigned char ch : value) {
            if (ch < 32 || ch >= 127) return 400;
        }
        while (!value.empty() && value.front() == ' ') value.remove_prefix(1);
        while (!value.empty() && value.back() == ' ') value.remove_suffix(1);
        if (header_is(name, "host")) {
            if (seen_host || value != host) return 400;
            seen_host = true;
        } else if (header_is(name, "authorization")) {
            if (seen_auth || value.substr(0, 7) != "Bearer "
                || !matches_token(value.substr(7), token)) return 403;
            seen_auth = true;
        } else if (header_is(name, "content-length")) {
            if (seen_length || value != "0") return 400;
            seen_length = true;
        } else if (header_is(name, "origin") || header_is(name, "transfer-encoding")
                   || header_is(name, "expect")) {
            return 400;
        }
        request.remove_prefix(line_end + 2);
    }
    if (!seen_host) return 400;
    return seen_auth ? 200 : 403;
}
}  // namespace bridge_http
