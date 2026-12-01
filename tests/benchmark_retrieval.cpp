#include <triplebit_search.hpp>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;

struct Topic {
    const char* query;
    const char* language;
    const char* expected;
};

void hybrid_benchmark() {
    // For each topic there are two exact lexical ties and a different nearest
    // vector. Only the judged resource ranks in both two-resource windows.
    const std::vector<std::string> words{"railway", "énergie", "地铁", "鉄道"};
    std::ostringstream rdf;
    const std::string type = "\"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .\n";
    for (std::size_t i = 0; i < words.size(); ++i) {
        const auto id = std::to_string(i);
        rdf << "<urn:a" << id << "> <name> \"" << words[i] << "\" .\n"
            << "<urn:b" << id << "> <name> \"" << words[i] << "\" .\n";
        for (const auto& [prefix, weight] : std::vector<std::pair<char,int>>{{'b', 2}, {'z', 0}}) {
            const std::string subject = "<urn:" + std::string(1, prefix) + id + ">";
            rdf << subject << " <vec> \"[";
            for (std::size_t j = 0; j < words.size(); ++j) rdf << (i == j ? 10 : weight) << ',';
            rdf << "0]" << type << subject << " <eligible> <yes> .\n"
                << subject << " <source> <urn:doc" << id << "> .\n"
                << "<urn:doc" << id << "> <source> <urn:archive> .\n";
        }
        rdf << "<urn:a" << id << "> <eligible> <yes> .\n";
    }
    for (int i = 0; i < 1000; ++i)
        rdf << "<urn:other" << i << "> <name> \"background reference " << i << "\" .\n"
            << "<urn:other" << i << "> <vec> \"[0,0,0,0,1]" << type;
    std::istringstream input(rdf.str()), sparql("SELECT ?resource { ?resource <eligible> <yes> }");
    const auto view = triplebit::Store::build(input);
    const auto start = Clock::now();
    const triplebit::HybridIndex index(view, "<vec>", "<name>");
    const auto built = Clock::now();
    const auto filter = triplebit::parse_query(sparql);
    triplebit::HybridOptions opts;
    opts.filter = &filter;
    opts.limit = opts.candidates = opts.depth = opts.edges = 2;
    opts.expand_predicate = "<source>";
    std::vector<double> times;
    double gain = 0;
    for (int repeat = 0; repeat < 40; ++repeat) {
        for (std::size_t i = 0; i < words.size(); ++i) {
            std::vector<float> q(5);
            q[i] = 1;
            const auto before = Clock::now();
            const auto hits = index.search(words[i], q, opts);
            times.push_back(std::chrono::duration<double, std::micro>(Clock::now() - before).count());
            const auto expected = "<urn:b" + std::to_string(i) + ">";
            for (std::size_t rank = 0; rank < hits.size(); ++rank) {
                const auto& hit = hits[rank];
                if (hit.resource != expected) continue;
                if (!hit.text || !hit.embedding || hit.graph.size() != 2 ||
                    hit.graph.back().object != "<urn:archive>") throw std::runtime_error("missing hybrid evidence");
                gain += 1 / std::log2(rank + 2.0);
            }
        }
    }
    std::sort(times.begin(), times.end());
    const double quality = gain / times.size();
    std::cout << "hybrid_topics=" << words.size() << " distractors=1000 ndcg_at_2=" << quality
              << " build_ms=" << std::chrono::duration<double, std::milli>(built - start).count()
              << " p95_us=" << times[static_cast<std::size_t>(std::ceil(times.size() * 0.95)) - 1] << '\n';
    if (quality != 1.0) throw std::runtime_error("hybrid relevance regression");
}

int main() {
    std::ostringstream data;
    data << R"(<urn:rail> <label> "railway station timetable"@en .
<urn:solar> <label> "solar energy prediction"@en .
<urn:wind> <label> "wind energy forecast"@en .
<urn:cafe> <label> "café de quartier"@fr .
<urn:metro> <label> "北京地铁时刻表"@zh .
<urn:park> <label> "北京公园"@zh .
<urn:osaka> <label> "大阪地下鉄"@ja .
<urn:tokyo> <label> "東京公園"@ja .
)";
    for (int i = 0; i < 1000; ++i)
        data << "<urn:item" << i << "> <label> \"station energy reference "
             << i << "\"@en .\n";
    std::istringstream input(data.str());
    const auto view = triplebit::Store::build(input);
    const auto start = Clock::now();
    const triplebit::TextIndex index(view, "<label>");
    const auto built = Clock::now();
    const std::vector<Topic> topics = {
        {"railway timetable", "en", "<urn:rail>"}, {"solar energy", "", "<urn:solar>"},
        {"WIND forecast", "en", "<urn:wind>"}, {"CAFÉ", "fr", "<urn:cafe>"},
        {"北京地铁", "zh", "<urn:metro>"}, {"北京公园", "zh", "<urn:park>"},
        {"大阪", "ja", "<urn:osaka>"}, {"東京", "ja", "<urn:tokyo>"},
    };
    std::vector<double> elapsed;
    double gain = 0;
    for (int repeat = 0; repeat < 20; ++repeat) {
        for (const auto& topic : topics) {
            const auto before = Clock::now();
            const auto result = index.search(topic.query, 5, topic.language);
            elapsed.push_back(std::chrono::duration<double, std::micro>(Clock::now() - before).count());
            for (std::size_t i = 0; i < result.hits.size(); ++i)
                if (result.hits[i].resource == topic.expected) gain += 1 / std::log2(i + 2.0);
        }
    }
    std::sort(elapsed.begin(), elapsed.end());
    const auto quality = gain / elapsed.size();
    std::cout << "text_documents=" << index.size() << " topics=" << topics.size()
              << " ndcg_at_5=" << quality << " build_ms="
              << std::chrono::duration<double, std::milli>(built - start).count()
              << " p95_us=" << elapsed[static_cast<std::size_t>(std::ceil(elapsed.size() * 0.95)) - 1] << '\n';
    if (quality != 1.0) throw std::runtime_error("text relevance regression");
    hybrid_benchmark();
}
