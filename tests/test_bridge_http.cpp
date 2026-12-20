#include "bridge_http.h"
#include <iostream>
#include <string>

int main() {
    const std::string host = "127.0.0.1:28999";
    const std::string token(bridge_http::token_size, 'a');
    const std::string request = "GET /status HTTP/1.1\r\nHost: " + host + "\r\n";
    const std::string auth = "Authorization: Bearer " + token + "\r\n";
    const auto verify = [&](std::string r, int expected, std::string_view key) {
        const auto result = bridge_http::authorize(r, host, key);
        if (result == expected) return true;
        std::cerr << "expected " << expected << ", got " << result << '\n';
        return false;
    };
    bool ok = true;
    ok &= verify(request + auth + "\r\n", 200, token);
    ok &= verify(request + "\r\n", 403, token);
    ok &= verify(request + auth + "\r\n", 403, std::string(64, 'b'));
    ok &= verify(request + auth + "\r\n", 403, "");
    ok &= verify(request + auth + auth + "\r\n", 403, token);
    ok &= verify(request + auth + "Origin: https://example.invalid\r\n\r\n", 400, token);
    ok &= verify(request + auth + "Content-Length: 1\r\n\r\n", 400, token);
    ok &= verify("POST /waypoint HTTP/1.1\r\nHost: " + host + "\r\n" + auth + "\r\n", 404, token);
    ok &= verify(std::string(bridge_http::max_request + 1, 'X'), 431, token);
    const auto diag = "GET /diagnostics HTTP/1.1\r\nHost: " + host + "\r\n";
    ok &= verify(diag + auth + "\r\n", 404, token);
    ok &= bridge_http::authorize(diag + auth + "\r\n", host, token, true) == 200;
    ok &= bridge_http::authorize(diag + "\r\n", host, token, true) == 403;
    ok &= bridge_http::authorize(diag + auth + "Content-Length: 1\r\n\r\n", host, token, true) == 400;
    ok &= bridge_http::authorize("GET /diagnostics?hash=123 HTTP/1.1\r\nHost: " +
                                 host + "\r\n" + auth + "\r\n", host, token, true) == 404;
    return ok ? 0 : 1;
}
