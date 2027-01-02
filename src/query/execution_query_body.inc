    check_cancelled(cancellation);
    if (algorithm && query.patterns.size() < 2) throw std::invalid_argument("join profiling requires at least two basic patterns");
    if (query.has_dataset_clause()) throw std::invalid_argument("FROM requires a Dataset with registered graph IRIs");
    if (query.returns_graph() || query.group || !query.order.empty() ||
        !query.aggregates.empty() || !query.group_by.empty() ||
        !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values || !query.select_expressions.empty() ||
        (storage.on_disk() && query.distinct && query.form == Query::Form::Select)) {
        if (algorithm) throw std::invalid_argument("join profiling requires a basic graph pattern");
        detail::execute_algebra(storage, query, [&](const auto& row) { emit(row); }, plan, profile,
                                cancellation, {}, 0, workers, operator_details);
        return;
    }
    ProfileClock clock(profile);
    auto planning = clock.measure(Phase::Planning);
    QueryMemory memory(query_memory(storage, query));
    std::vector<Pattern> patterns;
    patterns.reserve(query.patterns.size());
    std::unordered_map<std::string_view, std::size_t> slots;
    detail::ConstantLookup lookups;
    const bool reuse_constants = storage.on_disk() && query.patterns.size() > 1;
    const auto constant_id = [&](std::string_view key) {
        return lookups.get(key, reuse_constants, [&](std::string_view term) { return storage.lookup(term); });
    };
    bool missing_constant = false;
    for (const auto& source : query.patterns) {
        check_cancelled(cancellation);
        Pattern pattern{};
        const std::array terms{&source.subject, &source.predicate, &source.object};
        for (std::size_t i = 0; i < terms.size(); ++i) {
            const auto& term = *terms[i];
            if (term.variable) {
                const auto found = slots.try_emplace(term.text, slots.size()).first;
                pattern[i] = {found->second, 0, true};
            } else if (const auto found = constant_id(term.text); found != 0) {
                pattern[i] = {0, found, false};
            } else {
                missing_constant = true;
            }
        }
        patterns.push_back(pattern);
    }

    std::vector<std::size_t> projection;
    for (const auto& name : query.projection) {
        const auto found = slots.find(name);
        if (found == slots.end()) throw std::invalid_argument("unbound projected variable ?" + name);
        projection.push_back(found->second);
    }
    using Strategy = QueryPlan::Strategy;
    const bool existence_only = query.form == Query::Form::Ask;
    const bool skipped = missing_constant || query.limit == 0;
    const auto window = detail::row_window(query);
    const auto pair = skipped ? std::nullopt : costed_pair(storage, patterns);
    const auto hub = skipped || storage.on_disk() ? std::nullopt : merge_key(patterns);
    auto strategy = Strategy::Empty;
    std::size_t selected_workers = skipped ? 0 : 1;
    if (!skipped && patterns.empty()) {
        strategy = Strategy::Identity;
    } else if (!skipped && patterns.size() == 1) {
        strategy = Strategy::SerialScan;
        const auto& [subject, predicate, object] = patterns.front();
        const auto independent = subject.variable && object.variable && subject.slot != object.slot &&
            (!predicate.variable || (predicate.slot != subject.slot && predicate.slot != object.slot));
        if (!storage.on_disk() && !existence_only && workers > 1 && independent &&
            (!window || *window >= 1024)) {
            selected_workers = detail::scan_worker_count(storage, predicate.constant, workers);
            if (selected_workers > 1) strategy = Strategy::ParallelScan;
        }
    } else if (hub) {
        auto smallest = std::numeric_limits<std::uint64_t>::max();
        std::uint64_t largest = 0;
        for (const auto& pattern : patterns) {
            const auto count = estimate(storage, constants(pattern));
            smallest = std::min(smallest, count);
            largest = std::max(largest, count);
        }
        if (smallest == 0) selected_workers = 0;
        else {
            const bool indexed = pair && patterns.size() == 2 ? pair->prefer_index : largest / smallest >= 16;
            strategy = indexed ? Strategy::IndexedJoin : Strategy::MergeJoin;
        }
    } else if (!skipped) {
        strategy = storage.on_disk() ? Strategy::IndexedJoin : Strategy::SemiJoin;
    }

    if (algorithm) {
        if (storage.on_disk() && *algorithm != Store::JoinAlgorithm::Indexed)
            throw std::invalid_argument("bounded readers support indexed join profiling");
        if (*algorithm == Store::JoinAlgorithm::Merge && !merge_key(patterns))
            throw std::invalid_argument("merge profiling requires an ordered endpoint shared by every pattern");
        if (strategy != Strategy::Empty) {
            switch (*algorithm) {
                case Store::JoinAlgorithm::Indexed: strategy = Strategy::IndexedJoin; break;
                case Store::JoinAlgorithm::Merge: strategy = Strategy::MergeJoin; break;
                case Store::JoinAlgorithm::Candidate: strategy = Strategy::SemiJoin; break;
            }
        }
    }
    const auto seed = [&] {
        if (pair) return Candidate{pair->first, constants(patterns[pair->first])};
        if (strategy == Strategy::Empty || strategy == Strategy::Identity ||
            (!plan && (storage.on_disk() || workers < 2 || patterns.size() < 2))) {
            return Candidate{patterns.size()};
        }
        return choose_pattern(storage, patterns, std::vector<bool>(patterns.size()),
                              std::vector<Id>(slots.size()), nullptr);
    }();
    const auto serial_strategy = strategy == Strategy::ParallelScan ? Strategy::SerialScan : strategy;
    const auto row_bytes = std::max<std::size_t>(1, projection.size()) * sizeof(Id);
    if (!storage.on_disk() && workers > 1 && patterns.size() > 1 && seed.pattern != patterns.size() &&
        estimate(storage, seed.values) >= 4096 && row_bytes <= join_buffer_bytes / 5) {
        const auto fit = (join_buffer_bytes / row_bytes - 1) / 2;
        selected_workers = std::min({workers, detail::query_worker_limit(), fit});
        if (selected_workers > 1) strategy = Strategy::ParallelJoin;
    }
    const bool explain_only = plan && !profile;
    if (strategy == Strategy::ParallelScan) {
        selected_workers = std::min(selected_workers, detail::query_worker_limit());
        if (selected_workers < 2) strategy = serial_strategy;
    }
    detail::QueryWorkers reservation(explain_only ? 0 : selected_workers);
    const auto runtime_strategy = selected_workers > 1 && reservation.size() == 0 ? serial_strategy : strategy;
    const auto object_hub = [&](const Pattern& pattern) {
        return hub && (!pattern[0].variable || pattern[0].slot != *hub);
    };
    if (plan) {
        plan->strategy = strategy;
        if (pair) {
            constexpr auto maximum = std::numeric_limits<std::uint64_t>::max();
            const auto rounded = std::round(pair->rows);
            plan->estimated_join = QueryPlan::JoinEstimate{pair->first, pair->second,
                rounded >= maximum ? maximum : static_cast<std::uint64_t>(rounded)};
        }
        plan->workers = selected_workers;
        if (strategy == Strategy::SerialScan) plan->operators.emplace_back("column-scan");
        plan->patterns.reserve(patterns.size());
        for (const auto& pattern : patterns) {
            const auto missing = std::any_of(pattern.begin(), pattern.end(), [](const Operand& operand) {
                return !operand.variable && operand.constant == 0;
            });
            QueryPlan::PatternPlan scan;
            if (!missing) {
                const auto values = constants(pattern);
                Graph::Cursor cursor;
                cursor.reset(storage, values, strategy == Strategy::MergeJoin && object_hub(pattern));
                scan = std::move(cursor).describe();
                scan.estimated_rows = estimate(storage, values);
            }
            if (const auto* stats = storage.statistics(pattern[1].constant)) {
                scan.subjects = QueryPlan::PatternPlan::EndpointStats{stats->subjects.distinct, stats->subjects.peak};
                scan.objects = QueryPlan::PatternPlan::EndpointStats{stats->objects.distinct, stats->objects.peak};
            }
            plan->patterns.push_back(scan);
        }
        if (seed.pattern != patterns.size() && strategy != Strategy::MergeJoin) plan->first_pattern = seed.pattern;
        if (query.offset) plan->operators.emplace_back("offset");
        if (!profile) return;
    }
    if (profile) {
        profile->actual_strategy = runtime_strategy;
        profile->workers = selected_workers > 1 ? std::max(std::size_t{1}, reservation.size()) : selected_workers;
        profile->patterns.resize(patterns.size());
    }
    planning.finish();
    if (strategy == Strategy::Empty) return;

    Store::Row row(projection.size());
    std::pmr::vector<Id> projected(projection.size(), &memory);
    std::pmr::unordered_set<std::pmr::vector<Id>, RowHash> seen(&memory);
    std::pmr::vector<std::pmr::string> lexical(&memory);
    if (storage.on_disk()) lexical.resize(projection.size());
    auto remaining = query.limit;
    auto offset = query.offset;
    const auto output_ids = [&](std::span<const Id> ids) {
        auto project = clock.measure(Phase::Project);
        check_cancelled(cancellation);
        if (profile) ++profile->solutions;
        if (query.distinct && !existence_only) {
            auto distinct = clock.measure(Phase::Distinct);
            std::copy(ids.begin(), ids.end(), projected.begin());
            if (!seen.insert(projected).second) return false;
        }
        if (offset != 0) {
            --offset;
            if (profile) ++profile->offset_rows;
            return false;
        }
        if (existence_only) {
            if (profile) ++profile->output_rows;
            auto output = clock.measure(Phase::Output);
            emit(row);
            return true;
        }
        if (profile) ++profile->output_rows;
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (storage.on_disk()) {
                storage.read_term(ids[i], lexical[i]);
                row[i] = lexical[i];
            } else {
                row[i] = storage.term(ids[i]);
            }
        }
        auto output = clock.measure(Phase::Output);
        return emit(row) || (remaining && --*remaining == 0);
    };

    if (patterns.empty()) {
        output_ids({});
        return;
    }
    if (runtime_strategy == Strategy::SerialScan) {
        const auto& pattern = patterns.front();
        std::array<unsigned, 3> slot_column{};
        std::array<std::pair<unsigned, unsigned>, 2> equalities{};
        std::size_t filters = 0;
        for (unsigned col = 0; col < pattern.size(); ++col) {
            if (!pattern[col].variable) continue;
            slot_column[pattern[col].slot] = col;
            for (unsigned other = 0; other < col; ++other) {
                if (pattern[other].variable && pattern[other].slot == pattern[col].slot) {
                    equalities[filters++] = {other, col};
                    break;
                }
            }
        }
        Graph::Cursor cursor;
        cursor.reset(storage, constants(pattern), false, profile ? &profile->patterns.front().probe : nullptr);
        Graph::Cursor::Batch batch;
        std::vector<Id> ids(projection.size());
        for (;;) {
            check_cancelled(cancellation);
            auto cap = batch.capacity;
            if (existence_only) cap = 1;
            else if (remaining && *remaining < cap && offset < cap)
                cap = std::min<std::uint64_t>(cap, *remaining + offset);
            {
                auto scan = clock.measure(Phase::Scan);
                if (!cursor.next_batch(batch, cap)) return;
            }
            if (filters) {
                auto work = clock.measure(Phase::Filter);
                for (std::size_t i = 0; i < filters; ++i)
                    batch.equal_columns(equalities[i].first, equalities[i].second);
            }
            if (profile) {
                ++profile->column_batches;
                profile->column_input_rows += batch.size;
                profile->column_selected_rows += std::popcount(batch.selected);
            }
            for (auto mask = batch.selected; mask; mask &= mask - 1) {
                const auto row = std::countr_zero(mask);
                for (std::size_t i = 0; i < projection.size(); ++i) ids[i] = batch.columns[slot_column[projection[i]]][row];
                if (output_ids(ids)) return;
            }
        }
    }
    if (runtime_strategy == Strategy::ParallelJoin) {
        auto work = clock.measure(Phase::Join);
        const auto capacity = join_buffer_bytes / (row_bytes * (2 * reservation.size() + 1));
        const auto target = existence_only ? 1 : std::min<std::uint64_t>(128, window.value_or(128));
        const auto batch_rows = std::min<std::size_t>(capacity, target);
        join_parallel(storage, patterns, slots.size(), seed, projection, batch_rows,
                      reservation, profile, output_ids, cancellation);
        return;
    }

    Domains domains;
    JoinState join(storage, patterns, slots.size(), domains, profile ? &profile->patterns : nullptr);
    std::vector<Id> serial_ids(projection.size());
    const auto output = [&] {
        for (std::size_t i = 0; i < projection.size(); ++i) serial_ids[i] = join.bindings[projection[i]];
        return output_ids(serial_ids);
    };
    if (runtime_strategy == Strategy::ParallelScan) {
        auto work = clock.measure(Phase::Scan);
        const auto& pattern = patterns.front();
        detail::scan_parallel(storage, pattern[1].constant, reservation, [&](const Triple& triple) {
            for (std::size_t i = 0; i < pattern.size(); ++i) {
                if (pattern[i].variable) join.bindings[pattern[i].slot] = triple[i];
            }
            return output();
        }, profile ? &profile->patterns.front() : nullptr, cancellation);
        return;
    }

    struct MergeInput {
        Graph::Cursor cursor;
        std::size_t endpoint;
        Triple triple{};

        Id key() const { return triple[endpoint]; }
        void advance() {
            if (!cursor.next(triple)) triple[endpoint] = 0;
        }
    };
    if (runtime_strategy != Strategy::MergeJoin) {
        if (runtime_strategy == Strategy::SemiJoin) {
            auto work = clock.measure(Phase::Reduction);
            if (!reduce_domains(storage, patterns, slots.size(), domains, profile, cancellation)) return;
        }
        auto work = clock.measure(patterns.size() == 1 ? Phase::Scan : Phase::Join);
        join.run(output, nullptr, cancellation, 0, pair ? std::optional{pair->first} : std::nullopt);
        return;
    }

    auto work = clock.measure(Phase::Join);
    std::vector<MergeInput> scans;
    scans.reserve(patterns.size());
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        const bool reverse = object_hub(patterns[i]);
        auto& scan = scans.emplace_back(MergeInput{Graph::Cursor{}, reverse ? 2U : 0U});
        scan.cursor.reset(storage, constants(patterns[i]), reverse,
                          profile ? &profile->patterns[i].merge : nullptr);
    }

    // Merge on hub ID. Preserve matching groups for the final join, with a
    // per-input cap so a high-degree hub cannot force materialization.
    const auto per_input = merge_buffer_rows / scans.size();
    Groups groups(scans.size());
    for (auto& scan : scans) scan.advance();
#if defined(TRIPLEBIT_RMWG_SPECIALIZED_ENTRY) && defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP) && TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP
    advance_initial_merge_prefix(scans, patterns, slots.size(), hub, cancellation);
#endif
    Id target = 1;
    for (;;) {
        check_cancelled(cancellation);
        bool converged = true;
        for (auto& scan : scans) {
            while (scan.key() != 0 && scan.key() < target) {
                check_cancelled(cancellation);
                scan.advance();
            }
            if (scan.key() == 0) return;
            if (scan.key() > target) {
                target = scan.key();
                converged = false;
            }
        }
        if (!converged) continue;

        std::optional<std::size_t> streamed;
        bool peers_buffered = true;
        std::size_t buffered_rows = 0;
        for (std::size_t i = 0; i < scans.size(); ++i) {
            auto& group = groups[i];
            auto& scan = scans[i];
            group.clear();
            while (scan.key() == target && group.size() < per_input) {
                check_cancelled(cancellation);
                group.push_back(scan.triple);
                scan.advance();
            }
            buffered_rows += group.size();
            if (scan.key() == target) {
                if (streamed) {
                    peers_buffered = false;
                    break;
                }
                streamed = i;
            }
        }
        if (profile) profile->merge_peak_buffer_rows = std::max(profile->merge_peak_buffer_rows, buffered_rows);
        join.bindings[*hub] = target;
        if (streamed) {
            if (profile) ++profile->merge_streamed_groups;
            const auto seed = [&](const Triple& triple) {
                check_cancelled(cancellation);
                if (profile) ++profile->merge_streamed_rows;
                return join.seed(*streamed, triple, cancellation, output, peers_buffered ? &groups : nullptr);
            };
            // Replay the buffered prefix, then consume the rest directly from the
            // ordered cursor. Complete peer groups can be reused for every seed.
            for (const auto& triple : groups[*streamed]) {
                if (seed(triple)) return;
            }
            auto& scan = scans[*streamed];
            while (scan.key() == target) {
                if (seed(scan.triple)) return;
                scan.advance();
            }
        } else if (join.run(output, &groups, cancellation)) {
            return;
        }
        if (target == std::numeric_limits<Id>::max()) return;
        ++target;
    }
