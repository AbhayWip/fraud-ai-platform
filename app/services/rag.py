import json
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class RuleKnowledgeBase:
    """Small local RAG implementation: TF-IDF retrieval over rule documents."""
    def __init__(self, path: str):
        self.path = Path(path)
        self.rules = json.loads(self.path.read_text(encoding="utf-8"))
        self.documents = [" ".join(str(v) for v in rule.values()) for rule in self.rules]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.matrix = self.vectorizer.fit_transform(self.documents)

    def get_by_id(self, rule_id: str) -> dict | None:
        return next((r for r in self.rules if r["rule_id"] == rule_id), None)

    def retrieve(self, query: str, top_k: int = 3) -> list[dict]:
        scores = cosine_similarity(self.vectorizer.transform([query]), self.matrix)[0]
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:top_k]
        return [{**self.rules[i], "retrieval_score": round(float(score), 4)}
                for i, score in ranked if score > 0]
