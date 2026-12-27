# S4 benchmark data attribution

The S4 benchmark materials contain third-party data from the Webis Group's
Touché 2020 shared task, as distributed through the BEIR
`webis-touche2020` dataset. The project's Apache-2.0 license for its own
code and documentation does not replace third-party terms.

## Sources

- **Touché20-Argument-Retrieval-for-Controversial-Questions**, Webis Group
  (2020): [original task](https://touche.webis.de/clef20/touche20-web/argument-retrieval-for-controversial-questions.html)
  and [original topics and judgments DOI](https://doi.org/10.5281/zenodo.6067666).
  The [bibliographic record](https://dblp.org/rec/data/10/PotthastGWHFBAS20c)
  credits Martin Potthast, Lukas Gienapp, Henning Wachsmuth, Matthias Hagen,
  Maik Fröbe, Alexander Bondarenko, Yamen Ajjour and Benno Stein.
- **BEIR**, Nandan Thakur, Nils Reimers, Andreas Rücklé, Abhishek Srivastava
  and Iryna Gurevych (2021), [BEIR benchmark paper](https://openreview.net/forum?id=wCu6T5xFjeJ),
  [dataset catalog](https://github.com/beir-cellar/beir#beir-datasets),
  [publisher dataset card](https://huggingface.co/datasets/BeIR/webis-touche2020)
  and [publisher relevance judgments card](https://huggingface.co/datasets/BeIR/webis-touche2020-qrels).
  The cards identify the license as **CC BY-SA 4.0**:
  [license](https://creativecommons.org/licenses/by-sa/4.0/).
  They identify the Touché dataset in the catalog with MD5
  `46f650ba5a527fc69e0a6521c5a23563`, matching the source archive pinned by
  [the preparation script](../../../tests/s4_corpus.py).

These are the recorded publisher license indications for the BEIR data
used in the experiment. The original Zenodo record's rights metadata
could not be independently accessed in this review. This attribution
does not determine the complete rights chain, extend permissions from
third-party materials, or imply institutional or author endorsement.

## Transformation and distribution scope

- [5d0bcc23-corpus.zip](5d0bcc23-corpus.zip) contains a manifest binding source and
  prepared-data bytes, 49 source query texts and 2,214 query/document
  relevance judgments (2,099 distinct judged document identifiers) in
  sorted JSON, and a derived title-token eligibility/relevance filter.
  The benchmark selects all judged documents and a deterministic
  background sample to form a 100,000-document evaluation population;
  it does not include those document texts in this archive.
- [managed-100k-evidence.zip](managed-100k-evidence.zip) repeats the same
  filter and corpus manifest, adds the encoder manifest, experiment scripts,
  generated rankings and relevance metrics, and timing logs.
  It does not include the source corpus text or the model weights,
  tokenizer, or document/query embedding matrices.

The included or transformed third-party dataset material retains its
applicable upstream copyright and license terms. Separately authored
TripleBit experiment code remains subject to the project's own license
where applicable. The archives are repository benchmark evidence, not
inputs shipped as part of the ordinary Linux or macOS native distribution,
Python wheel, Java SDK JAR, or service container. The original corpus and
encoder are obtained externally for the optional research experiment.
Their availability for research, and this attribution record, do not
constitute a legal clearance for further redistribution or use.

The historical archive bytes remain unchanged:

| Archive | SHA-256 |
|---|---|
| `5d0bcc23-corpus.zip` | `2ae5cec53d5698d14431fea30ec95d7d883b5c8c0bcd9ce9a9b65b3fa95e79b4` |
| `managed-100k-evidence.zip` | `46ee85a750aa875eda2dd73b8965d97e7894984d893745b2c44a8130fecbbae7` |
