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
    """Keyword scorer used only when no trained model is configured."""
    name = "demo-keywords"
    POS = set("good great love amazing excellent fast nice friendly helpful clean zain 6ayeb 7ilo mumtaz mumtaza "
              "mashallah shukran mashkoreen ahsan ممتاز ممتازة زين حلو حلوة رائع شكرا".split())
    NEG = set("bad worst late cold rude slow expensive terrible crash crashing crashes never khayes 5arban ghalya "
              "ghali za7ma bared barid مب سيء بارد متأخر غالي غالية ضعيف يعلق".split())
    NEGATORS = {"mob", "mub", "not", "no", "ma", "مب", "ما", "مو"}

    def predict(self, texts):
        out = []
        for t in texts:
            words = re.findall(r"[\w؀-ۿ]+", normalise(t))
            score = 0
            for i, w in enumerate(words):
                s = 1 if w in self.POS else -1 if w in self.NEG else 0
                if s and i > 0 and words[i - 1] in self.NEGATORS:
                    s = -s
                score += s
            out.append([0.1, 0.2, 0.7] if score > 0 else [0.7, 0.2, 0.1] if score < 0 else [0.2, 0.6, 0.2])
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
        self.name = f"{source} (distilled)"
        self.info = self.m.info

    def predict(self, texts, batch_size=64):
        return [[float(p[i]) for i in self.order] for p in self.m.predict_proba([normalise(t) for t in texts])]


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
    m = OnnxModel(model_id)
    LABELS = m.labels
    return m, False
