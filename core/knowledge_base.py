"""Client knowledge base: search over approved past incidents.

Local version: word-based similarity, so the demo needs no model or vector database.
For production, keep search() and add() and replace the inside with pgvector embeddings.
"""
import math
import re
from collections import Counter

STOP = set("a an and are for from in is it of on or that the this to was were with after some who".split())


def words(text):
    return [w[:-1] if len(w) > 4 and w.endswith("s") else w
            for w in re.findall(r"[a-z][a-z0-9]+", text.lower()) if w not in STOP]


class KnowledgeBase:
    def __init__(self, store, tenants):
        self.store = store
        for client, records in tenants.knowledge.items():
            for r in records:
                if not store.get("knowledge", r["id"]):
                    self.add(client, r)

    def add(self, client, record):
        self.store.put("knowledge", record["id"], {**record, "client": client}, client)

    def search(self, client, text, top=3):
        docs = self.store.all("knowledge", client)  # never reads another client's records
        if not docs:
            return []
        bags = [Counter(words(f"{d['symptom']} {d['cause']} {d['fix']}")) for d in docs]
        df = Counter(w for b in bags for w in b)
        idf = lambda w: math.log(1 + len(docs) / (1 + df[w])) + 0.1
        vec = lambda b: {w: n * idf(w) for w, n in b.items()}
        norm = lambda v: math.sqrt(sum(x * x for x in v.values())) or 1
        q = vec(Counter(words(text)))
        scored = []
        for d, b in zip(docs, bags):
            v = vec(b)
            s = sum(q[w] * v[w] for w in q if w in v) / (norm(q) * norm(v))
            scored.append({**d, "score": round(s, 2)})
        return sorted(scored, key=lambda d: -d["score"])[:top]
