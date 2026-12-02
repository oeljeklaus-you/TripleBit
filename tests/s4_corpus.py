"""Prepare the fixed 100K-document S4 retrieval corpus and its official judgments."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

SIZE = 100_000
URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/webis-touche2020.zip"
BEIR_MD5 = "46f650ba5a527fc69e0a6521c5a23563"
ARCHIVE_SHA256 = "1a706ed9c03ecc75cf012495bd8e37b761f7b0350a939910d0f54862e26fc601"


def tokens(text):
    return set(re.findall(r"[a-z]{3,}", text.casefold()))


def records(archive, path):
    with archive.open("webis-touche2020/" + path) as stream:
        for line in stream:
            yield json.loads(line)


def prepare(archive, destination):
    with archive.open("webis-touche2020/qrels/test.tsv") as stream:
        qrels = {}
        for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8"), delimiter="\t"):
            qid, doc, grade = row["query-id"], row["corpus-id"], int(row["score"])
            labels = qrels.setdefault(qid, {})
            if doc in labels and labels[doc] != grade:
                raise ValueError(f"conflicting judgment for {qid}, {doc}")
            labels[doc] = grade
    queries = {r["_id"]: r["text"] for r in records(archive, "queries.jsonl") if r["_id"] in qrels}
    if queries.keys() != qrels.keys():
        raise ValueError("missing judged query text")

    # Retain positive and negative official judgments, then select background
    # documents by the stable hash of their identifier, independent of rank.
    judged = set().union(*(set(v) for v in qrels.values()))
    seen = set()
    background = []
    for row in records(archive, "corpus.jsonl"):
        doc = row["_id"]
        if doc in seen:
            raise ValueError(f"duplicate corpus ID {doc}")
        seen.add(doc)
        if doc not in judged:
            background.append((hashlib.sha256(doc.encode()).digest(), doc))
    if not judged <= seen or not len(judged) <= SIZE <= len(seen):
        raise ValueError("source cannot supply the requested judged 100K subset")
    background.sort()
    selected = judged | {doc for _, doc in background[:SIZE - len(judged)]}

    query_tokens = set().union(*(tokens(q) for q in queries.values()))
    title_members = {w: set() for w in query_tokens}
    data_hash = hashlib.sha256()
    n = 0
    with (destination / "documents.jsonl").open("xb") as output:
        for row in records(archive, "corpus.jsonl"):
            doc = row["_id"]
            if doc not in selected:
                continue
            title, body = row.get("title", ""), row["text"]
            if not (title.strip() or body.strip()):
                raise ValueError(f"empty selected text {doc}")
            for word in tokens(title) & query_tokens:
                title_members[word].add(doc)
            data = (json.dumps({"id": doc, "title": title, "text": body}, ensure_ascii=False) + "\n").encode()
            output.write(data)
            data_hash.update(data)
            n += 1
    if n != SIZE:
        raise ValueError(f"selected {n} documents")

    # Freeze one selective filter for later comparison of all three rankers.
    # Judgments select a stress case only; they are never input to its ranker.
    cases = []
    for qid, text in queries.items():
        positives = {doc for doc, grade in qrels[qid].items() if grade > 0}
        for word in tokens(text):
            members = title_members[word]
            if len(members) <= SIZE // 20 and len(positives & members) >= 10:
                cases.append((len(members), qid, word))
    if not cases:
        raise ValueError("no title-token filter at <=5% selectivity with ten judged positives")
    _, qid, word = min(cases)
    eligible = title_members[word]
    positives = sorted(doc for doc, grade in qrels[qid].items() if grade > 0 and doc in eligible)
    topics = {qid: {"query": text, "judgments": dict(sorted(qrels[qid].items()))}
              for qid, text in sorted(queries.items())}
    (destination / "topics.json").write_text(json.dumps(topics, ensure_ascii=False, indent=2) + "\n")
    restriction = {"query_id": qid, "title_token": word, "eligible": sorted(eligible), "relevant": positives}
    (destination / "filter.json").write_text(json.dumps(restriction, indent=2) + "\n")
    return {"documents": n, "documents_sha256": data_hash.hexdigest(), "source_documents": len(seen),
            "judged_documents": len(judged), "test_queries": len(queries), "filter_query": qid,
            "filter_token": word, "eligible_documents": len(eligible), "eligible_judged_relevant": len(positives)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.archive.open("rb") as f:
        if hashlib.file_digest(f, "md5").hexdigest() != BEIR_MD5:
            raise ValueError("archive differs from the published BEIR checksum")
        f.seek(0)
        digest = hashlib.file_digest(f, "sha256").hexdigest()
        if digest != ARCHIVE_SHA256:
            raise ValueError("archive differs from the verified S4 input")
    args.output.mkdir()
    with ZipFile(args.archive) as source:
        report = prepare(source, args.output)
    report.update(source=URL, archive_sha256=digest)
    for filename in ("topics.json", "filter.json"):
        report[filename + "_sha256"] = hashlib.sha256((args.output / filename).read_bytes()).hexdigest()
    (args.output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
