#include "waypoint_queue.h"
#include "waypoint_wire.h"

#include <atomic>
#include <cstdlib>
#include <limits>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using waypoint::Point;
using waypoint::Queue;
using waypoint::State;

static void check(bool value) {
    if (!value) std::abort();
}

int main() {
    const Point p{10.25, -20.5};
    const std::string token(64, 'a');
    std::string frame(waypoint::wire::request_size, '\0');
    frame.replace(0, 4, "RWP1");
    frame.replace(5, 64, token);
    check(waypoint::wire::parse(frame, token)->op == waypoint::wire::Op::session);
    check(!waypoint::wire::parse(frame + "x", token));
    check(!waypoint::wire::parse(frame, std::string(64, 'b')));
    frame[4] = 1;
    check(!waypoint::wire::parse(frame, token));
    frame[69] = 1;
    frame[77] = 5;
    frame[85] = 100; // x = +1.00
    frame.replace(89, 4, "\x9c\xff\xff\xff", 4); // y = -1.00
    const auto request = waypoint::wire::parse(frame, token);
    check(request && request->epoch == 1 && request->id == 5 &&
          request->point.x == 1.0 && request->point.y == -1.0);
    frame[4] = 2;
    check(!waypoint::wire::parse(frame, token)); // status carries no coordinates

    Queue disabled;
    check(disabled.submit(1, p, 0).state == State::disabled);
    disabled.tick(0, [] { std::abort(); return true; },
                  [](Point) { std::abort(); return true; });

    Queue q(true);
    check(q.status(1, 0).state == State::unknown_id);
    check(q.submit(0, p, 0).state == State::invalid);
    check(q.submit(Queue::max_id + 1, p, 0).state == State::invalid);
    check(q.submit(1, {std::numeric_limits<double>::infinity(), 0}, 0).state == State::invalid);
    check(q.submit(1, {0, std::numeric_limits<double>::quiet_NaN()}, 0).state == State::invalid);
    check(q.submit(1, {Queue::coordinate_limit + 1, 0}, 0).state == State::invalid);

    check(q.submit(1, p, 100).state == State::queued);
    check(q.submit(1, p, 200).state == State::queued);
    check(q.submit(1, {11, 12}, 200).state == State::conflict);
    check(q.submit(2, p, 200).state == State::busy);
    q.tick(2100, [] { std::abort(); return true; }, [](Point) { std::abort(); return true; });
    check(q.status(1, 2100).state == State::expired);

    check(q.submit(2, p, 2101).state == State::queued);
    q.tick(2102, [] { return false; }, [](Point) { std::abort(); return true; });
    check(q.status(2, 2103).state == State::not_story);
    check(q.submit(1, p, 2103).state == State::stale_id);
    check(q.submit(2, p, 2103).state == State::not_story);

    int calls = 0;
    check(q.submit(3, p, 2200).state == State::queued);
    q.tick(2201, [] { return true; }, [&](Point actual) {
        check(actual.x == p.x && actual.y == p.y);
        check(q.status(3, 2202).state == State::running);
        check(q.submit(3, p, 2202).state == State::running);
        check(q.submit(4, p, 2202).state == State::busy);
        q.tick(2202, [] { std::abort(); return true; },
                     [](Point) { std::abort(); return true; });
        ++calls;
        return true;
    });
    check(calls == 1 && q.submit(3, p, 2203).state == State::dispatched);

    check(q.submit(4, p, 2300).state == State::queued);
    q.tick(2301, [] { return true; }, [](Point) -> bool { throw std::runtime_error("unknown"); });
    check(q.submit(4, p, 2302).state == State::unconfirmed);
    check(q.status(3, 2302).state == State::stale_id);

    check(q.submit(5, p, 2400).state == State::queued);
    check(q.status(5, 2399).state == State::expired);

    Queue raced(true);
    std::atomic<unsigned> effects{0};
    std::vector<std::thread> contenders;
    for (int i = 0; i < 24; ++i) {
        contenders.emplace_back([&] {
            auto receipt = raced.submit(1, p, 3000);
            check(receipt.state == State::queued || receipt.state == State::running ||
                  receipt.state == State::dispatched);
            raced.tick(3001, [] { return true; }, [&](Point) {
                ++effects;
                return true;
            });
        });
    }
    for (auto& contender : contenders) contender.join();
    check(effects == 1 && raced.status(1, 3002).state == State::dispatched);
}
