"""Prepare text for the engine: strip markup, find sentence ends as text streams in, and cut overlong sentences."""
import re

SPOKEN = re.compile(r"[^\W_]")
MARKUP = re.compile(r"[*`_#|]+|[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
# The engine speaks at most 30 s per request. These lengths stay well below that.
MAX_CHARS = {"zh": 90, "ja": 100, "ko": 120}
MAX_CHARS_DEFAULT = 320

LATIN_END = r"[.!?…]+[\"'”’»)\]]*\s+"
CJK_END = r"[。！？]+[”’」』）\"]*\s*(?=[^。！？”’」』）\"\s])"  # wait for the next letter: a closing quote may follow
END = re.compile(rf"{LATIN_END}|\n+")
END_CJK = re.compile(rf"{CJK_END}|{LATIN_END}|\n+")
# Words whose full stop does not end a sentence.
ABBREVIATIONS = {
    "en": r"Dr|Mr|Mrs|Ms|Prof|St|vs|e\.g|i\.e|No|approx",
    "de": r"Dr|Prof|Hr|Fr|Nr|St|Str|bzw|ca|evtl|inkl|z\.\s?B|d\.\s?h|u\.\s?a",
    "fr": r"M|MM|Mme|Mlle|Dr|St|av|env|p\.\s?ex",
    "es": r"Sr|Sra|Srta|Dr|Dra|Ud|Uds|EE|Av|aprox|p\.\s?ej",
    "it": r"Sig|Sigg|Dott|Dr|Prof|Avv|Ing|ca|p\.\s?es",
    "pt": r"Sr|Sra|Dr|Dra|Prof|Profa|Av|aprox|p\.\s?ex",
}
ABBREVIATION = {lang: re.compile(rf"(?<!\w)(?:{words})\.$") for lang, words in ABBREVIATIONS.items()}
ABBREVIATION["de"] = re.compile(rf"(?:(?<!\w)(?:{ABBREVIATIONS['de']})|\d)\.$")  # also ordinals: "am 3. Mai"
INITIAL = re.compile(r"(?<![\w°])[^\W\d_]\.$")  # J. Smith, z. B.


def clean(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # links: keep the words
    text = re.sub(r"^\s*(?:[-*•]+|#{1,6})\s+", "", text, flags=re.M)
    return re.sub(r"\s+", " ", MARKUP.sub(" ", text)).strip()


def split(text: str, language: str) -> tuple[list[str], str]:
    """The finished sentences in text, and the rest, which may still grow."""
    done, start = [], 0
    abbreviation = ABBREVIATION.get(language)
    for m in (END_CJK if language in ("zh", "ja", "ko") else END).finditer(text):
        before = text[start:m.end()].rstrip()
        if "\n" not in m.group() and (INITIAL.search(before) or abbreviation and abbreviation.search(before)):
            continue
        done.append(text[start:m.end()])
        start = m.end()
    return done, text[start:]


def pieces(sentence: str, language: str) -> list[str]:
    """Cut a very long sentence at commas, else at spaces."""
    limit, out = MAX_CHARS.get(language, MAX_CHARS_DEFAULT), []
    while len(sentence) > limit:
        low = limit // 4
        cut = max(sentence.rfind(c, low, limit) for c in (", ", "; ", ": ", "，", "、", "；", "："))
        cut = cut + 1 if cut > 0 else max(sentence.rfind(" ", low, limit), 0) or limit
        out.append(sentence[:cut].strip())
        sentence = sentence[cut:].strip()
    return out + [sentence] if sentence else out
