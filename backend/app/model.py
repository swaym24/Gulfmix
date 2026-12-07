"""Loads the sentiment model.

The server runs a small 8-bit ONNX version of the fine-tuned XLM-RoBERTa (made in the notebook's last section).
No PyTorch needed, so it fits in Render's free 512 MB.

MODEL_ID can be:
  - a Hugging Face Hub repo:  "your-username/gulfmix-sentiment-web"
  - a local folder:           "../gulfmix_web"
If MODEL_ID is empty, the API runs in DEMO mode with a small keyword model.

SENTIMENT_MODEL chooses which version runs:
  - "full" (default when MODEL_ID is set): the fine-tuned transformer. Needs about 1.6 GB of memory.
  - "small": the distilled model from GulfMix_Distill.ipynb (sentiment_small.npz, a few MB). For 512 MB servers
    like Render's free plan. If it hasn't been uploaded yet, the keyword model runs instead (never the full one,
    which would crash a small server).
"""
import json
import os
import re

import numpy as np

from .text_utils import normalise

DEFAULT_LABELS = ["negative", "neutral", "positive"]
LABELS = DEFAULT_LABELS


class DemoModel:
    """Keyword scorer, used only when no trained model is available.

    Gulf Arabizi and Arabic words are first turned into rough English with GulfMix's word list (gloss.py), then
    scored with a general English sentiment word list. "Not" flips the next few words, so "ma kan zain" (wasn't good)
    and "mob zain" (not good) count as complaints. The word lists are general ones, not picked from the test reviews.
    """
    name = "demo-keywords"
    POS = set("good great love loved lovely excellent amazing awesome perfect fast quick friendly helpful clean delicious "
              "tasty fresh recommend recommended smooth easy best better nice polite respectful happy satisfied thanks "
              "liked enjoy enjoyed professional reasonable worth beautiful kind wonderful fantastic tidy".split())
    NEG = set("bad worst late cold rude slow expensive terrible awful horrible disgusting dirty broken wrong poor "
              "disappointed disappointing overpriced stale tasteless rotten upset tired never waste wasted crash crashes "
              "crashing problem problems issue issues complaint refund delay delayed noisy unprofessional unacceptable "
              "smell hate hated".split())
    # Arabic and Arabizi words the word list doesn't cover
    POS_RAW = set("6ayeb 7ilo mumtaza mashkoreen ممتازة حلوة رائع راقي محترمين انصح أنصح".split())
    NEG_RAW = set("khayes ghalya za7ma يعلق ضعيف شين سيئة خايس".split())
    NEUTRAL = set("ok okay fine normal average ordinary 3adi عادي".split())
    NEGATORS = set("not no never nobody nothing without wasn't didn't don't doesn't won't isn't aren't can't".split())
    BAD_EVENTS = ("didn't reply", "didn't arrive", "won't come back", "there's no", "i didn't like it")

    def _score(self, text: str) -> float:
        from . import gloss
        eng = gloss.rough_english(text)["text"].lower()
        score = sum(-1.0 for p in self.BAD_EVENTS if p in eng)
        for p in self.BAD_EVENTS:
            eng = eng.replace(p, " ")
        words = re.findall(r"[a-z']+|[؀-ۿ]+", eng.replace("’", "'"))
        raw = set(re.findall(r"[\w؀-ۿ]+", normalise(text)))
        neg_left, neutral = 0, 0
        for w in words:
            if w in self.NEGATORS:
                neg_left = 3
                continue
            s = 1 if w in self.POS else -1 if w in self.NEG else 0
            if w in self.NEUTRAL:
                neutral += 1
            if s and neg_left:
                s = -s
            score += s
            neg_left = max(0, neg_left - 1)
        score += sum(1 for w in raw if w in self.POS_RAW) - sum(1 for w in raw if w in self.NEG_RAW)
        return score, neutral

    def predict(self, texts):
        out = []
        for t in texts:
            score, neutral = self._score(t)
            if score > 0:
                out.append([0.1, 0.2, 0.7])
            elif score < 0:
                out.append([0.7, 0.2, 0.1])
            else:
                out.append(list(NO_SIGNAL))
        return out


class OnnxModel:
    def __init__(self, model_id: str):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        folder = model_id
        if not os.path.isdir(model_id):
            from huggingface_hub import snapshot_download
            folder = snapshot_download(model_id, token=os.getenv("HF_TOKEN") or None,
                                       allow_patterns=["onnx/model_quantized.onnx", "tokenizer.json", "config.json"])
        self.name = model_id

        with open(os.path.join(folder, "config.json")) as f:
            cfg = json.load(f)
        id2label = cfg.get("id2label") or {}
        self.labels = [id2label.get(str(i), id2label.get(i, DEFAULT_LABELS[i])) for i in range(len(id2label) or 3)]

        self.tok = Tokenizer.from_file(os.path.join(folder, "tokenizer.json"))
        self.tok.enable_truncation(max_length=128)
        self.tok.enable_padding(pad_id=cfg.get("pad_token_id", 1), pad_token="<pad>")

        opts = ort.SessionOptions()
        opts.enable_cpu_mem_arena = False          # keeps memory low on small servers
        opts.intra_op_num_threads = 1
        self.sess = ort.InferenceSession(os.path.join(folder, "onnx", "model_quantized.onnx"), opts,
                                         providers=["CPUExecutionProvider"])

    def predict(self, texts, batch_size=16):
        out = []
        for i in range(0, len(texts), batch_size):
            enc = self.tok.encode_batch([normalise(t) for t in texts[i:i + batch_size]])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            logits = self.sess.run(["logits"], {"input_ids": ids, "attention_mask": mask})[0]
            e = np.exp(logits - logits.max(axis=1, keepdims=True))
            out.extend((e / e.sum(axis=1, keepdims=True)).tolist())
        return out


class SmallModel:
    """The distilled student: hashed character n-grams + logistic regression, trained to copy the transformer."""
    def __init__(self, path: str, source: str):
        from .topic_model import TopicModel
        self.m = TopicModel(path)
        self.order = [self.m.classes.index(l) for l in DEFAULT_LABELS]
        self.info = self.m.info
        # the notebook decides, on held-out reviews, whether averaging with the keyword rules does better
        self.blend = float(self.info.get("blend_keywords", 0) or 0)
        self.kw = DemoModel() if self.blend else None
        self.name = f"{source} (distilled" + (" + keywords)" if self.blend else ")")

    def predict(self, texts, batch_size=64):
        out = [[float(p[i]) for i in self.order] for p in self.m.predict_proba([normalise(t) for t in texts])]
        if self.kw:
            out = blend(out, self.kw.predict(texts), self.blend)
        return out


NO_SIGNAL = [0.2, 0.6, 0.2]          # what the keyword rules say when they find no sentiment word


def blend(model_probs, keyword_probs, weight):
    """Average a model with the keyword rules, but only where the rules found a sentiment word: otherwise their
    "neutral, I don't know" would pull good answers towards neutral."""
    out = []
    for m, k in zip(model_probs, keyword_probs):
        m = [float(x) for x in m]
        out.append(m if list(k) == NO_SIGNAL else [(1 - weight) * a + weight * b for a, b in zip(m, k)])
    return out


def _small_path(model_id: str):
    local = [os.getenv("SENTIMENT_SMALL_PATH", ""), os.path.join(os.path.dirname(__file__), "..", "sentiment_small.npz")]
    for p in local:
        if p and os.path.exists(p):
            return p, "local file"
    if model_id and not os.path.isdir(model_id):
        try:
            from huggingface_hub import hf_hub_download
            return hf_hub_download(model_id, "sentiment_small.npz", token=os.getenv("HF_TOKEN") or None), model_id
        except Exception as e:
            print("No distilled sentiment model on Hugging Face yet:", type(e).__name__)
    elif model_id and os.path.exists(os.path.join(model_id, "sentiment_small.npz")):
        return os.path.join(model_id, "sentiment_small.npz"), model_id
    return None, None


def load_model():
    global LABELS
    model_id = os.getenv("MODEL_ID", "").strip()
    mode = os.getenv("SENTIMENT_MODEL", "").strip().lower() or "full"
    if mode == "small":
        path, source = _small_path(model_id)
        if path:
            m = SmallModel(path, source)
            print("Sentiment: distilled model", m.info)
            LABELS = DEFAULT_LABELS
            return m, False
        print("SENTIMENT_MODEL=small but no sentiment_small.npz found -> keyword model (run GulfMix_Distill.ipynb)")
        return DemoModel(), True
    if not model_id:
        print("MODEL_ID not set -> DEMO mode (keyword model)")
        return DemoModel(), True
    print(f"Loading model {model_id} ...")
    try:
        m = OnnxModel(model_id)
    except Exception as e:
        # no internet, Hugging Face down, wrong MODEL_ID or not enough memory: keep the server running on the
        # distilled model (or keywords) and say why, instead of crashing so the website can't reach it at all
        print(f"Couldn't load the full model ({type(e).__name__}: {e}).")
        path, source = _small_path(model_id)
        if path:
            print("Using the distilled model instead.")
            LABELS = DEFAULT_LABELS
            return SmallModel(path, source), False
        print("Using the keyword model instead. Check MODEL_ID and your internet connection, then restart.")
        return DemoModel(), True
    LABELS = m.labels
    return m, False


class BackgroundModel:
    """Loads the sentiment model in the background so the server answers at once (the full model takes 10-60 s,
    longer on the first run while it downloads). Until it's ready, /health says so and anything that needs the
    model waits for it."""

    def __init__(self):
        import threading
        self._ready = threading.Event()
        self.m, self.demo, self.error = None, False, None
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            self.m, self.demo = load_model()
        except Exception as e:                      # last resort: never leave requests waiting forever
            self.error = f"{type(e).__name__}: {e}"
            print("Sentiment model failed to load:", self.error)
            self.m, self.demo = DemoModel(), True
        self._ready.set()

    @property
    def ready(self) -> bool:
        return self._ready.is_set()

    @property
    def name(self) -> str:
        return self.m.name if self.ready else "loading"

    @property
    def info(self):
        return getattr(self.m, "info", None) if self.ready else None

    def wait(self, timeout=None) -> bool:
        return self._ready.wait(timeout)

    def predict(self, texts, *a, **k):
        self._ready.wait()
        return self.m.predict(texts, *a, **k)
