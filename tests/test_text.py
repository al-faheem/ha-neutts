"""python3 tests/test_text.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "neutts", "src"))
from text import clean, pieces, split  # noqa: E402

CASES = [
    ("en", "Dr. Smith is here, e.g. now. It is 9.6 degrees. Bye", ["Dr. Smith is here, e.g. now. ", "It is 9.6 degrees. "], "Bye"),
    ("en", "It is 5 °C. The door is open", ["It is 5 °C. "], "The door is open"),
    ("de", "Am 3. Mai kommt Dr. Weber, z. B. um 9 Uhr. Gut", ["Am 3. Mai kommt Dr. Weber, z. B. um 9 Uhr. "], "Gut"),
    ("fr", "M. Dupont est là ! Il fait froid. Oui", ["M. Dupont est là ! ", "Il fait froid. "], "Oui"),
    ("es", "¿Quién es la Sra. López? No sé. Ya", ["¿Quién es la Sra. López? ", "No sé. "], "Ya"),
    ("it", "Il Sig. Rossi è qui. Bene", ["Il Sig. Rossi è qui. "], "Bene"),
    ("pt", "O Dr. Silva chegou. Bom", ["O Dr. Silva chegou. "], "Bom"),
    ("zh", "灯开着。外面12.5度！好", ["灯开着。", "外面12.5度！"], "好"),
    ("ja", "「はい。」電気をつけました。次", ["「はい。」", "電気をつけました。"], "次"),
    ("ko", "불을 켰습니다. 밖은 12.5도입니다. 네", ["불을 켰습니다. ", "밖은 12.5도입니다. "], "네"),
    ("en", "Lights:\nkitchen", ["Lights:\n"], "kitchen"),
]
for language, text, done, rest in CASES:
    assert split(text, language) == (done, rest), (text, split(text, language))
    # the same sentences when the text arrives letter by letter
    got, buffer = [], ""
    for letter in text:
        new, buffer = split(buffer + letter, language)
        got += new
    assert "".join(got) + buffer == text and [s.strip() for s in got] == [s.strip() for s in done], (text, got)
assert clean("**It's [on](http://x)** 🎉\n- `one`") == "It's on one"
for language, text, limit in (("en", "word, " * 200, 320), ("zh", "外面很冷，" * 60, 90), ("ja", "あ" * 350, 100), ("en", "a" * 700, 320)):
    out = pieces(text.strip(), language)
    assert max(map(len, out)) <= limit and "".join(out).replace(" ", "") == text.replace(" ", ""), (language, out)
print("ok")
