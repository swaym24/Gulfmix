"""A rough English meaning for Gulf Arabizi and Arabic reviews when the AI isn't switched on.

Word by word with common phrases first, so "el akl ma kan zain el marra hathi" reads "the food wasn't good this time".
It's a reading aid, not a translation: words it doesn't know are left as they are.
"""
import re
import unicodedata

# several spellings of the same word share one meaning
_WORDS = {
    # food and drink
    "akl akel ekl 2akl a2l akil 6a3am ta3am t3am اكل أكل طعام": "food",
    "ta3m 6a3m ta3em t3m طعم": "taste",
    "shai chai shay شاي": "tea", "karak كرك": "karak tea", "gahwa qahwa 8ahwa ghahwa قهوة": "coffee",
    "laham la7am lahm لحم": "meat", "dijaj dyay djaj دجاج": "chicken", "rez ruz 3eish 3aish عيش رز": "rice",
    "khubz 5ubz khoboz خبز": "bread", "mai maay ماي ماء": "water", "7elo 7ilu helw 7lw hilw 7elw حلو": "nice",
    # good
    "zain zein zen zeen zayn زين": "good", "tayeb 6ayeb tayyib 6ayyib طيب": "good", "lazeez lathith lathee4 lathee6 lazeeth lazez لذيذ": "delicious",
    "mumtaz momtaz mumtaaz ممتاز": "excellent", "ro3a rou3a روعة": "amazing", "ra2e3 rae3 رائع": "great",
    "a7san ahsan a7sn احسن أحسن": "better / best", "afdhal afdal af6al افضل أفضل": "better", "nadeef natheef nadheef نظيف": "clean",
    "shukran shokran shukrun شكرا": "thanks", "mashallah masha2allah ماشاءالله": "well done",
    # bad
    "kharban 5arban 5arbaan kharbaan خربان": "bad / broken", "say2 sayye2 sayi2 sayea سيء سيئ": "bad", "say2a sayye2a سيئة": "bad",
    "ma3fan معفن": "rotten", "bayekh bayi5 baye5 bayikh بايخ": "stale / tasteless", "wasikh wa9e5 wasekh wasi5 وسخ": "dirty",
    "barid bared baared bard بارد": "cold", "7aar 7ar haar حار": "hot / spicy", "maal7 mel7 mali7 مالح": "salty",
    "ghali ghaali ghaly 8ali غالي": "expensive", "rkhees r5ees rakhees rkhis رخيص": "cheap", "ra2e7a ri7a re7a riha ريحة رائحة": "smell",
    "t2akhar ta2akhar t2a5ar ta2a5ar تأخر تاخر": "was late", "mit2akhir mt2a5er mit2a5ir muta2akher متأخر متاخر": "late",
    "ta3ban t3ban تعبان": "poor", "3adi 3ady عادي": "ordinary", "shain shayn شين": "bad", "za3lan z3lan زعلان": "upset", "ghalat 8alat غلط": "wrong",
    # more everyday review words
    "intithar entithar inti6ar intidhar انتظار": "waiting", "taweel 6aweel tawil طويل": "long", "gseer qaseer 8aseer قصير": "short",
    "sagheer sghayyer sgheer صغير": "small", "kbeer kabeer chbeer كبير": "big", "zbayen zabayen زباين زبائن": "customers",
    "wag7 waqi7 wa8e7 وقح": "rude", "m7taram mo7taram muhtaram محترم": "polite", "m7tarmeen mo7tarmeen محترمين": "polite",
    "ladeed لذيذ": "delicious", "7ar 7aar": "hot", "nadhafa nathafa نظافة": "cleanliness", "jowda jawda جودة": "quality",
    "kammiya kamiya كمية": "portion", "wajba waj6a وجبة": "meal", "mawjood mawjud موجود": "available",
    "khalas 5alas خلاص": "finished", "mushkila moshkela مشكلة": "problem", "mashakil مشاكل": "problems",
    "tatbeeq ta6beeq تطبيق": "app", "a7san": "better", "anse7 ansa7 انصح أنصح": "I recommend",
    # time and waiting
    "wagt wa8t waqt wakt وقت": "time", "sa3a sa3ah ساعة": "an hour", "sa3teen ساعتين": "two hours",
    "dageega da8ee8a dqeqa da2ee2a دقيقة": "minute", "dagayeg da8aye8 dqayq دقايق دقائق": "minutes",
    "ntitharna ntether intatharna nta6arna intadharna انتظرنا": "we waited", "nanti6er nantather ننتظر": "we wait",
    "ams amis امس أمس": "yesterday", "alyoum elyoum alyom اليوم": "today",
    # people and places
    "khidma 5idma 5edma khedma khdma خدمة": "service", "mo6afeen muwathafeen mwa6feen موظفين": "staff", "mo6af muwathaf موظف": "employee",
    "3ummal 3omal عمال": "workers", "ta3amul t3amol ta3amol تعامل": "attitude", "ma7al mahal محل": "shop",
    "mat3am mat3m مطعم": "restaurant", "makan mkan مكان": "place", "jaw جو": "atmosphere",
    "tawseel twseel tawsil توصيل": "delivery", "talab 6alab tlab طلب": "order", "talabi 6alabi طلبي": "my order",
    "si3r se3r سعر": "price", "as3ar es3ar اسعار أسعار": "prices", "fatoora fatora فاتورة": "bill",
    "ana انا أنا": "I", "e7na i7na ihna احنا": "we", "hum هم": "they", "inta enta انت": "you",
    # grammar words
    "kan kaan كان": "was", "kanat kaanat كانت": "was", "sar صار": "became", "ma ما": "not", "mo mu mob mub mesh msh mush مو مب": "not",
    "la لا": "no", "abadan abadn ابدا أبدا": "at all", "wayed wayid wajed waayed وايد": "very / a lot",
    "jiddan jedan jidan جدا": "very", "kilish kilsh kilesh كلش": "totally", "shway shwai shwaya shwayya شوي": "a little",
    "kteer katheer kthir كثير": "a lot", "galeel qaleel 8aleel قليل": "little", "akthar aktar اكثر أكثر": "more",
    "hatha hada haza hadha هذا": "this", "hathi hadi hathy hadhi هذي هذه": "this", "hathol hadol هذول": "these",
    "bas بس": "but / only", "laken lakin lakn لكن": "but", "3ashan 3shan ashan عشان": "because", "ya3ni y3ni يعني": "I mean",
    "wallah wallahi walla والله": "honestly", "inshallah enshallah انشالله": "hopefully", "akeed akid اكيد": "definitely",
    "kil kel kul كل": "every / all", "nafs نفس": "same", "zay zai zaiy مثل": "like", "ba3d ba3ad بعد": "after / still",
    "fee fi في": "in / there is", "min mn من": "from", "ila ela الى إلى": "to", "3la 3ala على": "on", "ma3 m3 مع": "with",
    "3ind 3nd عند": "at", "w و": "and", "wesal wsl wasal وصل": "arrived", "rje3t raja3t رجعت": "I went back",
    "yabgalha ybgalha ybgaha يبغالها": "it needs", "ta6weer taTweer tatweer تطوير": "improvement",
    "ba6ee2 bate2 batee2 ba6i2 بطيء بطيئ": "slow", "ba6ee2a batee2a بطيئة": "slow", "sare3 sari3 سريع": "fast",
    "3indahom 3ndhom عندهم": "they have", "thoug thoq ذوق": "manners", "zaghreen kbeer صغير كبير": "size",
    "3alay 3alai علي": "to me", "rad radd رد": "replied", "ga3ad gaa3ed قاعد": "keeps",
    "marra مرة": "very", "thanya thaniya ثانية": "second",
}
_PHRASES = {
    "el marra hathi": "this time", "al marra hathi": "this time", "il marra hathi": "this time", "el mara hathi": "this time",
    "hal marra": "this time", "hal mara": "this time", "kil marra": "every time", "kel marra": "every time",
    "marra thanya": "again", "mara thanya": "again", "ma kan": "wasn't", "ma kaan": "wasn't", "ma kanat": "wasn't",
    "mo zain": "not good", "mu zain": "not good", "mob zain": "not good", "ma wesal": "didn't arrive", "ma wsl": "didn't arrive",
    "ma arja3": "won't come back", "mara arja3": "won't come back", "marah arja3": "won't come back", "ma raja3": "won't come back",
    "ma fee": "there's no", "mafee": "there's no", "mafi": "there's no", "ma 3jabni": "I didn't like it",
    "3jabni": "I liked it", "ma rad": "didn't reply", "ma radaw": "didn't reply", "ما رد": "didn't reply", "ما ردوا": "didn't reply", "a3jabni": "I liked it",
    "ما كان": "wasn't", "ما كانت": "wasn't", "مو زين": "not good", "هالمرة": "this time", "المرة هذي": "this time",
    "ما وصل": "didn't arrive", "ما راح ارجع": "won't come back", "ماراح ارجع": "won't come back", "ما في": "there's no", "مافي": "there's no",
    "ما عجبني": "I didn't like it", "ma anse7": "I don't recommend", "ما انصح": "I don't recommend", "ما أنصح": "I don't recommend", "عجبني": "I liked it",
}
_ARTICLES = {"el", "al", "il", "l", "ال"}
_ADJ = {"good", "delicious", "excellent", "amazing", "great", "clean", "bad", "rotten", "stale", "dirty", "cold", "hot",
        "salty", "expensive", "cheap", "late", "slow", "fast", "nice", "poor", "upset", "wrong", "better", "small", "big",
        "long", "short", "rude", "polite"}

_LOOKUP = {}
for spellings, meaning in _WORDS.items():
    for w in spellings.split():
        _LOOKUP[w.lower()] = meaning
# feminine forms of describing words: zain -> zaina/zaine, زين -> زينة, mumtaz -> mumtaza
for w, meaning in list(_LOOKUP.items()):
    if meaning.split(" / ")[0] in ("good", "delicious", "excellent", "amazing", "great", "clean", "bad", "rotten", "stale",
                                   "dirty", "cold", "hot", "salty", "expensive", "cheap", "late", "slow", "fast", "nice", "poor",
                                   "upset", "wrong", "better", "small", "big", "long", "short", "rude", "polite"):
        forms = [w + "ة"] if re.search(r"[؀-ۿ]$", w) else [w + "a", w + "e", w + "ah"]
        for f in forms:
            _LOOKUP.setdefault(f, meaning)
_PH = {tuple(k.split()): v for k, v in _PHRASES.items()}
_MAX = max(len(k) for k in _PH)


def _norm(w: str) -> str:
    w = unicodedata.normalize("NFKC", w).lower()
    w = re.sub(r"[ً-ْـ]", "", w)                       # Arabic short vowels and stretching
    w = re.sub(r"[^\w']", "", w)
    return re.sub(r"(.)\1{2,}", r"\1", w)                    # zaaaain -> zain


def _word(w: str):
    """The meaning of one word, trying it as written, then without 'the'/'and' in front."""
    if w in _LOOKUP:
        return _LOOKUP[w]
    if re.sub(r"(.)\1", r"\1", w) in _LOOKUP:
        return _LOOKUP[re.sub(r"(.)\1", r"\1", w)]
    for pre, said in (("وال", "and the"), ("بال", "with the"), ("لل", "for the"), ("ال", "the"), ("و", "and"),
                      ("wel", "and the"), ("wal", "and the"), ("el", "the"), ("al", "the"), ("il", "the")):
        if w.startswith(pre) and len(w) > len(pre) + 1:
            rest = _word(w[len(pre):])
            if rest:
                return f"{said} {rest}"
    return None


def rough_english(text: str) -> dict:
    """{'text': rough meaning, 'known': share of words understood}."""
    raw = [t for t in str(text).split() if _norm(t)]
    toks = [_norm(t) for t in raw]
    out, known, i = [], 0, 0
    while i < len(toks):
        for n in range(min(_MAX, len(toks) - i), 0, -1):
            if tuple(toks[i:i + n]) in _PH:
                out.append(_PH[tuple(toks[i:i + n])]); known += n; i += n
                break
        else:
            w = toks[i]
            if w in _ARTICLES:
                out.append("the"); known += 1
            else:
                m = _word(w)
                if m:
                    out.append(m); known += 1
                else:
                    out.append(raw[i].strip(".,!?؟،"))        # unknown (often English already): keep as written
            i += 1
    # pick the first meaning of words with several ("very / a lot" -> "very"), and put "very" before the word it
    # describes, as English does ("slow very" -> "very slow")
    out = [o.split(" / ")[0] for o in out]
    for j in range(1, len(out)):
        if out[j] == "very" and out[j - 1] in _ADJ:
            out[j - 1], out[j] = out[j], out[j - 1]
    words = " ".join(out)
    words = re.sub(r"\bthe the\b", "the", words)
    words = re.sub(r"\bthe (this time|every time|I|we|they|you|my order)\b", r"\1", words)
    words = re.sub(r"\bin the weekend\b", "at the weekend", words)
    return {"text": words[:1].upper() + words[1:] if words else "", "known": round(known / len(toks), 2) if toks else 0.0}
