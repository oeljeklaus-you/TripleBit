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
}
