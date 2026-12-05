"""Loads the fine-tuned sentiment model.

MODEL_ID can be a Hugging Face Hub repo ("your-name/gulfmix-sentiment") or a local folder ("../gulfmix_model").
If it is not set, the API runs in DEMO mode with a small keyword model, so the frontend can still be built and tested.
"""
import os
import re
from .text_utils import normalise

LABELS = ["negative", "neutral", "positive"]


class DemoModel:
    """Keyword scorer used only when no trained model is configured."""
    name = "demo-keywords"
    POS = set("good great love amazing excellent fast nice friendly helpful clean zain 6ayeb 7ilo mumtaz mumtaza "
              "mashallah shukran mashkoreen ahsan ممتاز ممتازة زين حلو حلوة رائع شكرا".split())
    NEG = set("bad worst late cold rude slow expensive terrible crash crashing crashes never khayes 5arban ghalya "
              "ghali za7ma bared مب سيء بارد متأخر غالي غالية ضعيف يعلق".split())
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
            if score > 0:
                probs = [0.1, 0.2, 0.7]
            elif score < 0:
                probs = [0.7, 0.2, 0.1]
            else:
                probs = [0.2, 0.6, 0.2]
            out.append(probs)
        return out


class TransformerModel:
    def __init__(self, model_id):
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        self.torch = torch
        self.name = model_id
        self.tokenizer = AutoTokenizer.from_pretrained(model_id, token=os.getenv("HF_TOKEN"))
        self.model = AutoModelForSequenceClassification.from_pretrained(model_id, token=os.getenv("HF_TOKEN"))
        self.model.eval()

    def predict(self, texts, batch_size=32):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(texts), batch_size):
                enc = self.tokenizer([normalise(t) for t in texts[i:i + batch_size]], truncation=True,
                                     max_length=128, padding=True, return_tensors="pt")
                probs = self.torch.softmax(self.model(**enc).logits, dim=-1).tolist()
                out.extend(probs)
        return out


def load_model():
    model_id = os.getenv("MODEL_ID", "").strip()
    if not model_id:
        print("MODEL_ID not set -> DEMO mode (keyword model)")
        return DemoModel(), True
    print(f"Loading model {model_id} ...")
    return TransformerModel(model_id), False
