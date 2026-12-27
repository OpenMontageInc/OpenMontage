"""Regression test: Corpus.load maps clip_ids to records row, not JSONL line.

_id_to_row[rec.clip_id] was set to the raw enumerate() line number while the
record was appended to self.records (and embeddings are indexed by record
position). Any blank line in index.jsonl shifted every later id, so get()
returned the wrong clip or raised IndexError and kNN used the wrong rows.
"""

import sys
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from lib.corpus import EMBED_DIM, ClipRecord, Corpus


def test_blank_line_in_index_does_not_shift_id_to_row(tmp_path):
    corpus = Corpus(tmp_path)
    corpus.ensure_dirs()
    embeddings = {}
    for i, clip_id in enumerate(["a", "b", "c"]):
        embedding = np.zeros(EMBED_DIM, dtype=np.float32)
        embedding[i] = 1.0
        embeddings[clip_id] = embedding
        corpus.add(
            ClipRecord(
                clip_id=clip_id,
                source="test",
                source_id=clip_id,
                source_url="",
                local_path=f"{clip_id}.mp4",
            ),
            embedding,
            embedding,
        )
    corpus.save()

    lines = corpus.index_path.read_text(encoding="utf-8").splitlines()
    lines.insert(1, "")
    corpus.index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    reloaded = Corpus(tmp_path)
    reloaded.load()

    assert [record.clip_id for record in reloaded.records] == ["a", "b", "c"]
    assert reloaded._id_to_row == {"a": 0, "b": 1, "c": 2}
    for clip_id in ("a", "b", "c"):
        record = reloaded.get(clip_id)
        assert record is not None and record.clip_id == clip_id
        row = reloaded._id_to_row[clip_id]
        assert np.array_equal(reloaded.clip_embeddings[row], embeddings[clip_id])
