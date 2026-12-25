"""Generate diagnostic-only source patch; never apply to product checkout."""
from pathlib import Path
import difflib,sys
root=Path(sys.argv[1]);p=root/"src/storage/snapshot.cpp";old=p.read_text();s=old
def add(anchor,replacement):
    global s
    assert s.count(anchor)==1,anchor
    s=s.replace(anchor,replacement,1)
add('void Graph::Disk::read(std::uint64_t offset, void* buffer, std::size_t size) const {',
'''void Graph::Disk::read(std::uint64_t offset, void* buffer, std::size_t size) const {
    std::fprintf(stderr, "LEX_DIAG read\\n");''')
add('Graph::Disk::Record Graph::Disk::record(Table table, std::uint64_t index) const {',
'''Graph::Disk::Record Graph::Disk::record(Table table, std::uint64_t index) const {
    std::fprintf(stderr, "LEX_DIAG record\\n");''')
add('std::pair<std::uint64_t, Id> Graph::Disk::lexical_position(std::string_view term, LexicalProbes* cache) const {',
'''std::pair<std::uint64_t, Id> Graph::Disk::lexical_position(std::string_view term, LexicalProbes* cache) const {
    std::fprintf(stderr, "LEX_DIAG lookup\\n");''')
add('            observe_recovery_stage(RecoveryStage::DiskLexicalProbeReuse);',
'''            std::fprintf(stderr, "LEX_DIAG hit %llu\\n", static_cast<unsigned long long>(index));
            observe_recovery_stage(RecoveryStage::DiskLexicalProbeReuse);''')
add('        const auto fits = remembered && entry[1] + entry[3] <= remembered->text.size();',
'''        std::fprintf(stderr, "LEX_DIAG miss %llu %llu\\n",
            static_cast<unsigned long long>(index), static_cast<unsigned long long>(entry[1] + entry[3]));
        const auto fits = remembered && entry[1] + entry[3] <= remembered->text.size();''')
print("".join(difflib.unified_diff(old.splitlines(keepends=True),s.splitlines(keepends=True),fromfile="a/src/storage/snapshot.cpp",tofile="b/src/storage/snapshot.cpp")),end="")
