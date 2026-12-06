"""GulfMix's trained topic classifier: what a review is about (food, delivery, price, staff, service, ...).

Trained in the Colab notebook GulfMix_Topics.ipynb on the Gulf reviews generated for the sentiment model, and
tested on human-written reviews. This file is shared by the notebook and the website, so both turn text into
features in exactly the same way.

Model: TF-IDF on hashed character n-grams (2-5 letters, which copes with Arabizi spelling: wayed / wayid / wajid)
and word n-grams (1-2 words), then multinomial logistic regression. Small (a few MB), fast, needs only numpy.
"""
import os
import re
import unicodedata
import zlib

import numpy as np

N_FEATURES = 2 ** 17
TOPICS = ["food", "delivery", "price", "staff", "service", "app", "network", "cleanliness", "waiting time"]
SPELLING = {"wayid": "wayed", "wajid": "wayed", "wayd": "wayed", "zein": "zain", "mub": "mob", "habibi": "7abibi",
            "5alas": "khalas", "shokran": "shukran", "tayeb": "6ayeb", "helo": "7ilo", "a7san": "ahsan", "wasal": "wesal"}
MIN_CONFIDENCE = 0.35            # below this the review is "other"


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFKC", str(text)).lower()
    t = re.sub(r"https?://\S+|www\.\S+", " ", t)
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)                       # sooooo -> soo
    t = re.sub(r"[ً-ْـ]", "", t)                # Arabic diacritics and tatweel
    t = re.sub(r"[إأآ]", "ا", t).replace("ة", "ه").replace("ى", "ي")
    t = re.sub(r"[a-z0-9']+", lambda m: SPELLING.get(m.group(), m.group()), t)
    return re.sub(r"\s+", " ", t).strip()


def _grams(text: str):
    t = normalise(text)
    words = re.findall(r"[\w؀-ۿ']+", t)
    for w in words:
        yield "w:" + w
    for a, b in zip(words, words[1:]):
        yield f"b:{a} {b}"
    for w in words:
        p = f" {w} "
        for n in range(2, 6):
            for i in range(len(p) - n + 1):
                yield "c:" + p[i:i + n]


def hashed_counts(text: str) -> dict:
    out = {}
    for g in _grams(text):
        h = zlib.crc32(g.encode("utf-8")) % N_FEATURES
        out[h] = out.get(h, 0) + 1
    return out


def vectorise(texts, idf=None):
    """Sparse rows as (indices, values) with sublinear tf, idf and L2 normalisation."""
    rows = []
    for t in texts:
        c = hashed_counts(t)
        idx = np.fromiter(c.keys(), dtype=np.int64, count=len(c))
        val = 1.0 + np.log(np.fromiter(c.values(), dtype=np.float64, count=len(c)))
        if idf is not None:
            val = val * idf[idx]
        norm = np.sqrt((val ** 2).sum()) or 1.0
        rows.append((idx, val / norm))
    return rows


def to_scipy(rows):
    """For training in the notebook (scikit-learn wants a scipy matrix)."""
    from scipy.sparse import csr_matrix
    indptr = np.cumsum([0] + [len(i) for i, _ in rows])
    idx = np.concatenate([i for i, _ in rows]) if rows else np.array([], int)
    val = np.concatenate([v for _, v in rows]) if rows else np.array([])
    return csr_matrix((val, idx, indptr), shape=(len(rows), N_FEATURES))


class TopicModel:
    def __init__(self, path: str):
        z = np.load(path, allow_pickle=False)
        self.idf = z["idf"].astype(np.float64)
        self.coef = z["coef"].astype(np.float32)          # (classes, N_FEATURES)
        self.intercept = z["intercept"].astype(np.float32)
        self.classes = [str(c) for c in z["classes"]]
        self.info = {k: str(z[k]) for k in ("trained_on", "macro_f1", "human_accuracy", "keyword_human_accuracy") if k in z.files}

    def beats_keywords(self) -> bool:
        """Only replace the keyword rules if the notebook showed it's better on human-written reviews."""
        try:
            return float(self.info.get("human_accuracy", 0)) >= float(self.info.get("keyword_human_accuracy", 0))
        except ValueError:
            return False

    def predict_proba(self, texts):
        out = []
        for idx, val in vectorise(texts, self.idf):
            logits = self.coef[:, idx] @ val + self.intercept
            e = np.exp(logits - logits.max())
            out.append(e / e.sum())
        return np.array(out)

    def predict(self, texts):
        res = []
        for p in self.predict_proba(texts):
            k = int(np.argmax(p))
            res.append((self.classes[k] if p[k] >= MIN_CONFIDENCE else "other", float(p[k])))
        return res


_model = None
_tried = False


def get():
    """The trained model if there is one: TOPIC_MODEL_PATH, a file next to the backend, or topic_model.npz in the
    Hugging Face repo named by MODEL_ID. None otherwise (the website then uses the AI or keywords)."""
    global _model, _tried
    if _tried:
        return _model
    _tried = True
    paths = [os.getenv("TOPIC_MODEL_PATH", ""), os.path.join(os.path.dirname(__file__), "..", "topic_model.npz")]
    repo = os.getenv("MODEL_ID", "").strip()
    if repo and "/" in repo and not os.path.isdir(repo):
        try:
            from huggingface_hub import hf_hub_download
            paths.append(hf_hub_download(repo, "topic_model.npz", token=os.getenv("HF_TOKEN") or None))
        except Exception as e:
            print("No trained topic model on Hugging Face yet:", type(e).__name__)
    for p in paths:
        if p and os.path.exists(p):
            try:
                m = TopicModel(p)
                if not m.beats_keywords():
                    print("Topic model found but it wasn't better than keywords on human reviews; not using it.", m.info)
                    continue
                _model = m
                print("Topic model loaded from", p, _model.info)
                break
            except Exception as e:
                print("Topic model couldn't load:", e)
    return _model
