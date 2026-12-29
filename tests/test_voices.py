"""python3 tests/test_voices.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "neutts", "src"))
import voices  # noqa: E402

for name in ("anna", "Anna B", "Ünal-2", "小明", "a"):
    assert voices.bad_name(name, ["amelia"]) is None, name
for name in ("", "../x", "a/b", ".x", "a.", " a", "a ", "a" * 33, "de", "Amelia", "a\nb", "a:b"):
    assert voices.bad_name(name, ["amelia"]), name

with tempfile.TemporaryDirectory() as d:
    own = os.path.join(d, "voices")

    def make(name, level):
        file = os.path.join(d, "draft.mtv")
        open(file, "wb").write(b"x")
        return voices.save(own, voices.Voice(name, file, "en", "Hello.", "", level, True))

    make("anna", -20.04), make("Ünal", None)
    got = {v.name: v for v in voices.read(own, True)}
    assert list(got) == ["anna", "Ünal"] and got["anna"].level == -20.0 and got["Ünal"].level is None and got["anna"].own
    voices.delete(own, "anna")
    assert [v.name for v in voices.read(own, True)] == ["Ünal"] and sorted(os.listdir(own)) == ["voices.json", "Ünal.mtv"]
    # a file the user broke by hand is reported, not overwritten
    open(os.path.join(own, "voices.json"), "w").write("{oops")
    try:
        make("ben", None)
        raise SystemExit("saved over a broken voices.json")
    except ValueError:
        assert open(os.path.join(own, "voices.json")).read() == "{oops" and not os.path.exists(os.path.join(own, "ben.mtv"))
print("ok")
