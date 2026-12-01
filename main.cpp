#include "triplebit.hpp"

#include <charconv>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {

void usage(std::ostream& out) {
    out << "Usage:\n"
        << "  triplebit build <triples.nt|-> <database.tb>\n"
        << "  triplebit pack <input.tb> <output.tb>\n"
        << "  triplebit insert <database.tb> <triples.nt|->\n"
        << "  triplebit delete <database.tb> <triples.nt|->\n"
        << "  triplebit update <database.tb> <delete.nt|-> <insert.nt|->\n"
        << "  triplebit sparql-update <database.tb> <request.ru|->\n"
        << "  triplebit transaction <database.tb> <script|->\n"
        << "  triplebit checkpoint <database.tb>\n"
        << "  triplebit query <database.tb> <query.rq|-> [--threads <1..64>] [--memory-mib <N>]\n"
        << "  triplebit explain <database.tb> <query.rq|-> [--threads <1..64>] [--memory-mib <N>]\n"
        << "  triplebit profile <database.tb> <query.rq|-> [--threads <1..64>] [--memory-mib <N>]\n"
        << "  Query commands also accept --named-graph '<iri>' <snapshot.tb> (repeatable).\n"
        << "  triplebit info <database.tb> [--memory-mib <N>]\n";
}

std::string_view strategy_name(triplebit::QueryPlan::Strategy strategy) {
    using Strategy = triplebit::QueryPlan::Strategy;
    switch (strategy) {
        case Strategy::Empty: return "empty";
        case Strategy::Identity: return "identity";
        case Strategy::SerialScan: return "serial-scan";
        case Strategy::ParallelScan: return "parallel-scan";
        case Strategy::IndexedJoin: return "indexed-join";
        case Strategy::SemiJoin: return "indexed-join-with-reduction";
        case Strategy::MergeJoin: return "merge-join";
        case Strategy::ParallelJoin: return "parallel-join";
        case Strategy::Algebra: return "algebra";
    }
    throw std::logic_error("unknown query strategy");
}

void print_plan(std::ostream& out, const triplebit::Query& query, const triplebit::QueryPlan& plan) {
    out << "strategy=" << strategy_name(plan.strategy) << " planned_workers=" << plan.workers;
    if (plan.first_pattern) out << " initial_pattern=" << *plan.first_pattern + 1;
    out << '\n';
    for (const auto& operation : plan.operators) out << "operator=" << operation << '\n';
    for (std::size_t i = 0; i < plan.patterns.size(); ++i) {
        const auto& pattern = query.patterns[i];
        const auto& scan = plan.patterns[i];
        out << "pattern=" << i + 1 << " estimated_rows=" << scan.estimated_rows
            << " so_chunks=" << scan.so_chunks << " os_chunks=" << scan.os_chunks << "  ";
        for (const auto* term : {&pattern.subject, &pattern.predicate, &pattern.object}) {
            if (term != &pattern.subject) out << ' ';
            if (term->variable) out << '?';
            out << term->text;
        }
        out << '\n';
    }
}

void print_profile(std::ostream& out, const triplebit::Query& query, const triplebit::QueryProfile& profile) {
    print_plan(out, query, profile.plan);
    out << "actual_workers=" << profile.workers << " actual_strategy=" << strategy_name(profile.actual_strategy)
        << " solutions=" << profile.solutions
        << " output_rows=" << profile.output_rows << '\n';
    if (profile.actual_strategy == triplebit::QueryPlan::Strategy::ParallelJoin) {
        out << "join_active_workers=" << profile.join_active_workers << " join_batches=" << profile.join_batches
            << " join_seed_rows=" << profile.join_seed_rows << " join_produced_rows="
            << profile.join_produced_rows << '\n';
    }
    for (std::size_t i = 0; i < profile.patterns.size(); ++i) {
        const auto& pattern = profile.patterns[i];
        const auto scan = [&](std::string_view phase, const triplebit::QueryProfile::Scan& counters) {
            if (counters.opens == 0) return;
            out << "pattern=" << i + 1 << " phase=" << phase << " opens=" << counters.opens
                << " actual_rows=" << counters.rows << " chunks=" << counters.chunks;
            if (counters.disk_reads || counters.disk_hits) {
                out << " disk_reads=" << counters.disk_reads << " disk_hits=" << counters.disk_hits;
            }
            out << '\n';
        };
        scan("reduction", pattern.reduction);
        scan("merge", pattern.merge);
        scan("probe", pattern.probe);
        scan("group", {pattern.group_opens, pattern.group_rows, 0});
        if (pattern.parallel.opens != 0) {
            scan("parallel", pattern.parallel);
            out << "pattern=" << i + 1 << " parallel_decoded_rows=" << pattern.parallel_decoded_rows << '\n';
        }
    }
}

void print_row(const triplebit::Store::Row& row) {
    for (std::size_t i = 0; i < row.size(); ++i) {
        if (i != 0) std::cout << '\t';
        std::cout << row[i];
    }
    std::cout << '\n';
}

std::size_t number_option(std::string_view value, std::size_t max, const char* message) {
    std::size_t number = 0;
    const auto end = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), end, number);
    if (parsed.ec != std::errc{} || parsed.ptr != end || number == 0 || number > max) {
        throw std::invalid_argument(message);
    }
    return number;
}

struct QueryOptions {
    std::size_t threads = 1;
    std::size_t memory = 0;
    std::vector<std::pair<std::string, std::string>> named_graphs;
};

QueryOptions query_options(int argc, char** argv, int first, bool allow_threads) {
    QueryOptions options;
    bool has_threads = false;
    for (int i = first; i < argc; i += 2) {
        if (i + 1 == argc) throw std::invalid_argument("missing query option value");
        const std::string_view option = argv[i];
        if (allow_threads && option == "--named-graph") {
            if (i + 2 == argc) throw std::invalid_argument("expected --named-graph '<iri>' <snapshot.tb>");
            options.named_graphs.emplace_back(argv[i + 1], argv[i + 2]);
            ++i;
        } else if (option == "--memory-mib" && options.memory == 0) {
            constexpr std::size_t mib = 1024 * 1024;
            options.memory = mib * number_option(argv[i + 1], std::numeric_limits<std::size_t>::max() / mib,
                                                  "expected a positive --memory-mib value");
        } else if (allow_threads && option == "--threads" && !has_threads) {
            options.threads = number_option(argv[i + 1], triplebit::Store::max_query_workers,
                                            "expected --threads <1..64>");
            has_threads = true;
        } else {
            throw std::invalid_argument("unexpected or duplicate query option " + std::string(option));
        }
    }
    return options;
}

triplebit::Store open_for_query(const char* path, const QueryOptions& options) {
    return options.memory == 0 ? triplebit::Store::open(path) :
                                 triplebit::Store::open_disk(path, options.memory);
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

void transaction(const char* path, std::istream& script) {
    using triplebit::Store;
    std::optional<Store::Transaction> active;
    std::optional<bool> commit;
    std::string line;
    while (std::getline(script, line)) {
        std::string_view text(line);
        constexpr std::string_view whitespace = " \t\r";
        const auto first = text.find_first_not_of(whitespace);
        if (first == std::string_view::npos || text[first] == '#') continue;
        text = text.substr(first, text.find_last_not_of(whitespace) - first + 1);
        if (commit) throw std::invalid_argument("unexpected statement after COMMIT or ROLLBACK");
        if (!active) {
            if (text != "BEGIN") throw std::invalid_argument("transaction script must start with BEGIN");
            active.emplace(Store::begin(path));
            continue;
        }
        if (text == "COMMIT" || text == "ROLLBACK") {
            commit = text == "COMMIT";
            continue;
        }
        const auto separator = text.find_first_of(whitespace);
        const auto command = text.substr(0, separator);
        if (separator == std::string_view::npos || (command != "INSERT" && command != "DELETE")) {
            throw std::invalid_argument("expected INSERT <file>, DELETE <file>, COMMIT or ROLLBACK");
        }
        const auto file = text.substr(text.find_first_not_of(whitespace, separator));
        if (file == "-") throw std::invalid_argument("transaction statements require a triple file path");
        with_input(file, [&](std::istream& triples) {
            active->apply(triples, command == "INSERT" ? Store::Edit::Insert : Store::Edit::Delete);
        });
    }
    if (!script.eof() || script.bad()) throw std::runtime_error("read transaction script failed");
    if (!commit) throw std::invalid_argument("transaction script must end with COMMIT or ROLLBACK");
    if (*commit) {
        const auto result = active->commit();
        std::cerr << "committed: deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
    } else {
        active->rollback();
        std::cerr << "rolled back\n";
    }
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const std::string_view command = argc > 1 ? argv[1] : "";
        if (command == "--help" || command == "-h") {
            usage(std::cout);
        } else if (command == "build" && argc == 4) {
            with_input(argv[2], [&](std::istream& input) {
                const auto store = triplebit::Store::build(input);
                store.save(argv[3]);
                std::cerr << "stored " << store.size() << " triples\n";
            });
        } else if (command == "pack" && argc == 4) {
            if (std::filesystem::exists(argv[3]) && std::filesystem::equivalent(argv[2], argv[3])) {
                throw std::invalid_argument("pack requires a separate output snapshot");
            }
            triplebit::Store::open(argv[2]).save(argv[3]);
        } else if (command == "transaction" && argc == 4) {
            with_input(argv[3], [&](std::istream& script) { transaction(argv[2], script); });
        } else if (command == "sparql-update" && argc == 4) {
            with_input(argv[3], [&](std::istream& request) {
                const auto result = triplebit::Store::sparql_update(argv[2], request);
                std::cerr << "deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
            });
        } else if (command == "checkpoint" && argc == 3) {
            triplebit::Store::checkpoint(argv[2]);
        } else if ((command == "insert" || command == "delete") && argc == 4) {
            const auto edit = command == "insert" ? triplebit::Store::Edit::Insert : triplebit::Store::Edit::Delete;
            with_input(argv[3], [&](std::istream& input) {
                const auto changed = triplebit::Store::edit_snapshot(argv[2], input, edit);
                std::cerr << (command == "insert" ? "inserted " : "deleted ") << changed << " triples\n";
            });
        } else if (command == "update" && argc == 5) {
            if (std::string_view(argv[3]) == "-" && std::string_view(argv[4]) == "-") {
                throw std::invalid_argument("only one update input can use stdin");
            }
            with_input(argv[3], [&](std::istream& deletions) {
                with_input(argv[4], [&](std::istream& insertions) {
                    const auto result = triplebit::Store::update_snapshot(argv[2], deletions, insertions);
                    std::cerr << "deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
                });
            });
        } else if ((command == "query" || command == "explain" || command == "profile") &&
                   argc >= 4) {
            const auto options = query_options(argc, argv, 4, true);
            const auto threads = options.threads;
            triplebit::Dataset store(open_for_query(argv[2], options));
            for (const auto& [name, path] : options.named_graphs) {
                store.add_graph(name, open_for_query(path.c_str(), options));
            }
            with_input(argv[3], [&](std::istream& input) {
                const auto query = triplebit::parse_query(input);
                if (command == "explain") {
                    print_plan(std::cout, query, store.explain(query, threads));
                } else if (command == "profile") {
                    const auto profile = store.profile(query, print_row, threads);
                    if (query.form == triplebit::Query::Form::Ask) {
                        std::cout << (profile.output_rows != 0 ? "true" : "false") << '\n';
                    }
                    print_profile(std::cerr, query, profile);
                } else if (query.form == triplebit::Query::Form::Ask) {
                    std::cout << (store.ask(query, threads) ? "true" : "false") << '\n';
                } else {
                    store.select(query, print_row, threads);
                }
            });
        } else if (command == "info" && argc >= 3) {
            std::cout << "triples\t" << open_for_query(argv[2], query_options(argc, argv, 3, false)).size() << '\n';
        } else {
            usage(std::cerr);
            return 2;
        }
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("output write failed");
    } catch (const std::exception& error) {
        std::cerr << "triplebit: " << error.what() << '\n';
        return 1;
    }
}
