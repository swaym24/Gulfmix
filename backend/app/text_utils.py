"""Writing-style detection and text normalisation (same rules as Notebook 1)."""
import re
import unicodedata

ARABIC_RE = re.compile(r"[؀-ۿ]")
LATIN_RE = re.compile(r"[A-Za-z]")
NUM_IN_WORD = re.compile(r"(?i)(?=.*[a-z])(?=.*[2356789])^[a-z2356789']+$")
ARABIZI_WORDS = set("""
wayed wayid wajid zain zein mob mub mo ma mashallah inshallah insha wallah walla yalla khalas 5alas
3adi 7abibi habibi shukran shokran mashkoor mashkoreen akeed bas el al w wa ya shu shou sho hatha
hni hena ahsan a7san marra kil kel shwaiya shway wesal wasal wagt waqt bait beit 3ala 3alay feeh fih
ta3am akl mat3am flous flousi ghali ghalya sa3r si3r as3ar 6ayeb tayeb 7ilo helo nadheef shabab
mumtaz mumtaza ziyada kan kanat bared barid wayed mushkila mushkla 9ara7a sara7a barja3 arja3 ra7at za7ma intidhar 6aweel taweel
""".split())
ENGLISH_HINT = set("the a an is was were and but very good bad service food app order late fast price staff".split())

SPELLING_MAP = {"wayid": "wayed", "wajid": "wayed", "wayd": "wayed", "zein": "zain", "mub": "mob",
                "habibi": "7abibi", "5alas": "khalas", "shokran": "shukran", "tayeb": "6ayeb",
                "helo": "7ilo", "sara7a": "9ara7a", "a7san": "ahsan", "wasal": "wesal"}


def _tokens(text):
    return re.findall(r"[A-Za-z0-9']+", str(text).lower())


def word_script(word: str) -> str:
    """Script of a single word, for highlighting in the UI."""
    if ARABIC_RE.search(word):
        return "arabic"
    w = re.sub(r"[^A-Za-z0-9']", "", word).lower()
    if not w or w.isdigit():
        return "other"
    if NUM_IN_WORD.match(w) or w in ARABIZI_WORDS:
        return "arabizi"
    if LATIN_RE.search(w):
        return "english"
    return "other"


def detect_style(text: str) -> str:
    t = str(text)
    has_ar, has_lat = bool(ARABIC_RE.search(t)), bool(LATIN_RE.search(t))
    if has_ar and not has_lat:
        return "arabic"
    if has_ar and has_lat:
        return "mixed"
    toks = [w for w in _tokens(t) if not w.isdigit()]
    if not toks:
        return "english"
    arz = sum(1 for w in toks if NUM_IN_WORD.match(w) or w in ARABIZI_WORDS)
    eng = sum(1 for w in toks if w in ENGLISH_HINT)
    share = arz / len(toks)
    if share >= 0.5 and eng <= 1:
        return "arabizi"
    if arz >= 1 and (share >= 0.15 or eng >= 1):
        return "mixed" if eng >= 1 else "arabizi"
    return "english"


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFKC", str(text))
    t = re.sub(r"https?://\S+|www\.\S+", " URL ", t)
    t = re.sub(r"@\w+", " @user ", t)
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)
    t = re.sub(r"[ً-ْـ]", "", t)
    t = re.sub(r"[إأآ]", "ا", t)
    t = re.sub(r"[A-Za-z0-9']+", lambda m: SPELLING_MAP.get(m.group().lower(), m.group()), t)
    return re.sub(r"\s+", " ", t).strip().lower()


def tokens_with_script(text: str):
    return [{"word": w, "script": word_script(w)} for w in str(text).split()]
