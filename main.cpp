#include "tripbit.hpp"

#include <charconv>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace {

void usage(std::ostream& out) {
    out << "Usage:\n"
        << "  tripbit build <triples.nt|-> <database.tb>\n"
        << "  tripbit insert <database.tb> <triples.nt|->\n"
        << "  tripbit delete <database.tb> <triples.nt|->\n"
        << "  tripbit update <database.tb> <delete.nt|-> <insert.nt|->\n"
        << "  tripbit query <database.tb> <query.rq|-> [--threads <1..64>]\n"
        << "  tripbit info  <database.tb>\n";
}

std::size_t query_threads(std::string_view option, std::string_view value) {
    std::size_t threads = 0;
    const auto end = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), end, threads);
    if (option != "--threads" || parsed.ec != std::errc{} || parsed.ptr != end ||
        threads == 0 || threads > tripbit::Store::max_query_workers) {
        throw std::invalid_argument("expected --threads <1..64>");
    }
    return threads;
}

template<class Action>
void with_input(std::string_view path, Action action) {
    if (path == "-") {
        action(std::cin);
        return;
    }
    std::ifstream file{std::string(path), std::ios::binary};
    if (!file) throw std::runtime_error("cannot open input " + std::string(path));
    action(file);
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const std::string_view command = argc > 1 ? argv[1] : "";
        if (command == "--help" || command == "-h") {
            usage(std::cout);
        } else if (command == "build" && argc == 4) {
            with_input(argv[2], [&](std::istream& input) {
                const auto store = tripbit::Store::build(input);
                store.save(argv[3]);
                std::cerr << "stored " << store.size() << " triples\n";
            });
        } else if ((command == "insert" || command == "delete") && argc == 4) {
            const auto edit = command == "insert" ? tripbit::Store::Edit::Insert : tripbit::Store::Edit::Delete;
            with_input(argv[3], [&](std::istream& input) {
                const auto changed = tripbit::Store::edit_snapshot(argv[2], input, edit);
                std::cerr << (command == "insert" ? "inserted " : "deleted ") << changed << " triples\n";
            });
        } else if (command == "update" && argc == 5) {
            if (std::string_view(argv[3]) == "-" && std::string_view(argv[4]) == "-") {
                throw std::invalid_argument("only one update input can use stdin");
            }
            with_input(argv[3], [&](std::istream& deletions) {
                with_input(argv[4], [&](std::istream& insertions) {
                    const auto result = tripbit::Store::update_snapshot(argv[2], deletions, insertions);
                    std::cerr << "deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
                });
            });
        } else if (command == "query" && (argc == 4 || argc == 6)) {
            const auto threads = argc == 6 ? query_threads(argv[4], argv[5]) : 1;
            const auto store = tripbit::Store::open(argv[2]);
            with_input(argv[3], [&](std::istream& input) {
                const auto query = tripbit::parse_query(input);
                if (query.form == tripbit::Query::Form::Ask) {
                    std::cout << (store.ask(query) ? "true" : "false") << '\n';
                    return;
                }
                store.select_parallel(query, [](const tripbit::Store::Row& row) {
                    for (std::size_t i = 0; i < row.size(); ++i) {
                        if (i != 0) std::cout << '\t';
                        std::cout << row[i];
                    }
                    std::cout << '\n';
                }, threads);
            });
        } else if (command == "info" && argc == 3) {
            std::cout << "triples\t" << tripbit::Store::open(argv[2]).size() << '\n';
        } else {
            usage(std::cerr);
            return 2;
        }
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("output write failed");
    } catch (const std::exception& error) {
        std::cerr << "tripbit: " << error.what() << '\n';
        return 1;
    }
}
