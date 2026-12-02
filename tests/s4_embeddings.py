"""Encode the full S4 corpus and official queries into 768-dimensional float32 vectors."""
import argparse
import hashlib
from itertools import batched
import json
from pathlib import Path
import subprocess
import time

import numpy as np

from s4_corpus import SIZE

MODEL = "sentence-transformers/multi-qa-distilbert-cos-v1"
REVISION = "a5299a36f46714eb4121563ea0178b51cf0d4b78"
MODEL_FILE = "onnx/model_quint8_avx2.onnx"
MODEL_SHA256 = "4f28db0eea7ebd3a0f50139261208fb82a5b718eb1b643e0af5ac5e27f94f741"
WIDTH, TOKENS, BATCH = 768, 128, 24


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def download(name, path):
    subprocess.run(["curl", "-fLsS", "--retry", "3", "--max-time", "300", "-o", path,
                    f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"], check=True)


def pool(hidden, mask):
    if hidden.shape != (*mask.shape, WIDTH) or hidden.dtype != np.float32:
        raise ValueError("unexpected ONNX token representation")
    weights = mask.astype(np.float32)
    length = weights.sum(axis=1, keepdims=True)
    if np.any(length == 0):
        raise ValueError("empty encoder input")
    pooled = np.einsum("btd,bt->bd", hidden, weights) / length
    norm = np.linalg.norm(pooled, axis=1, keepdims=True)
    if not np.isfinite(norm).all() or np.any(norm == 0):
        raise ValueError("invalid pooled vector")
    return pooled / norm


def encode(texts, count, path, tokenizer, session):
    if path.exists():
        raise FileExistsError(path)
    vectors = np.lib.format.open_memmap(path, mode="w+", dtype="<f4", shape=(count, WIDTH))
    offset = 0
    for batch in batched(texts, BATCH):
        tokens = tokenizer.encode_batch(list(batch))
        ids = np.asarray([s.ids for s in tokens], dtype=np.int64)
        mask = np.asarray([s.attention_mask for s in tokens], dtype=np.int64)
        hidden, = session.run(None, {"input_ids": ids, "attention_mask": mask})
        output = pool(hidden, mask)
        vectors[offset:offset + len(batch)] = output
        offset += len(batch)
        if offset % (BATCH * 200) == 0:
            print(f"encoded {offset}/{count}", flush=True)
    if offset != count:
        raise ValueError(f"encoded {offset} of {count}")
    vectors.flush()
    del vectors
    return {"rows": count, "dimensions": WIDTH, "sha256": sha256(path), "bytes": path.stat().st_size}


def main(corpus, output):
    import onnxruntime as ort
    from tokenizers import Tokenizer
    import tokenizers

    manifest = json.loads((corpus / "manifest.json").read_text())
    docs = corpus / "documents.jsonl"
    if manifest["documents"] != SIZE or sha256(docs) != manifest["documents_sha256"]:
        raise ValueError("expected the verified 100K real texts")
    topics_path = corpus / "topics.json"
    if sha256(topics_path) != manifest["topics.json_sha256"]:
        raise ValueError("judged query source differs")
    topics = json.loads(topics_path.read_text())
    output.mkdir()
    model, vocab = output / "encoder.onnx", output / "tokenizer.json"
    download(MODEL_FILE, model)
    if sha256(model) != MODEL_SHA256:
        raise ValueError("ONNX weights differ from the published SHA-256")
    download("tokenizer.json", vocab)
    tokenizer = Tokenizer.from_file(str(vocab))
    tokenizer.enable_truncation(max_length=TOKENS)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("[PAD]"), pad_token="[PAD]")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    report = {"model": MODEL, "revision": REVISION, "onnx_sha256": MODEL_SHA256,
              "tokenizer_sha256": sha256(vocab), "documents_sha256": manifest["documents_sha256"],
              "topics_sha256": sha256(topics_path), "onnxruntime": ort.__version__, "numpy": np.__version__,
              "tokenizers": tokenizers.__version__, "batch_size": BATCH, "maximum_tokens": TOKENS,
              "document_order": "documents.jsonl line order", "query_order": sorted(topics)}
    begin = time.monotonic()
    with docs.open() as records:
        rows = (json.loads(line) for line in records)
        texts = (f"{doc['title']}\n{doc['text']}".strip() for doc in rows)
        report["documents"] = encode(texts, SIZE, output / "documents.npy", tokenizer, session)
    report["queries"] = encode((topics[q]["query"] for q in report["query_order"]), len(topics),
                               output / "queries.npy", tokenizer, session)
    report["encoding_seconds"] = time.monotonic() - begin
    (output / "embeddings.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corpus", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    main(args.corpus, args.output)
