"""The voices: the engine's 22 stock voices, and the user's own from the add-on's config folder."""
import json
import logging
import os
from dataclasses import dataclass

log = logging.getLogger("neutts")
LANGUAGES = {"en": "English", "de": "German", "es": "Spanish", "fr": "French", "it": "Italian", "pt": "Portuguese",
             "ko": "Korean", "zh": "Chinese", "ja": "Japanese"}
# What Home Assistant is told. Regions are listed where they match the recordings.
CODES = {"en": ["en", "en-US", "en-GB"], "es": ["es", "es-419"], "pt": ["pt", "pt-BR"], "zh": ["zh", "zh-Hans"]}
FEMALE = {"amelia", "lena", "lucia", "carmen", "camille", "chloe", "giulia", "beatriz", "minji", "mei", "haruka"}
# Loudness in dBFS of each stock voice reading SAMPLE, measured once so that starting up doesn't have to.
LEVEL = {
    "amelia": -14.4, "oscar": -22.2, "jonas": -17.9, "lena": -20.3, "felix": -18.8, "lucia": -18.4, "carmen": -16.7,
    "diego": -18.9, "camille": -16.9, "chloe": -16.5, "louis": -19.2, "giulia": -16.4, "marco": -21.0, "rafael": -16.5,
    "beatriz": -22.8, "minji": -17.8, "junho": -18.1, "wei": -17.0, "mei": -16.7, "hao": -15.6, "haruka": -17.1, "kenji": -16.1,
}
SAMPLE = {
    "en": "The lights in the living room are on, and it is twelve degrees outside.",
    "de": "Das Licht im Wohnzimmer ist an, und draußen sind es zwölf Grad.",
    "es": "Las luces de la sala están encendidas y afuera hay doce grados.",
    "fr": "Les lumières du salon sont allumées et il fait douze degrés dehors.",
    "it": "Le luci del soggiorno sono accese e fuori ci sono dodici gradi.",
    "pt": "As luzes da sala estão acesas e lá fora faz doze graus.",
    "ko": "거실 불이 켜져 있고 바깥 기온은 십이 도입니다.",
    "zh": "客厅的灯开着，外面的气温是十二度。",
    "ja": "リビングの照明はついていて、外の気温は十二度です。",
}


@dataclass
class Voice:
    name: str
    file: str
    language: str
    transcript: str
    description: str
    level: float | None  # None: measure it

    @property
    def codes(self) -> list[str]:
        return CODES.get(self.language, [self.language])


def read(folder: str, own: bool) -> list[Voice]:
    path = os.path.join(folder, "voices.json")
    if not os.path.exists(path):
        return []
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)
        for name, v in entries.items():
            language, file = v["language"], os.path.join(folder, f"{name}.mtv")
            if language not in LANGUAGES:
                raise ValueError(f"{name}: language must be one of {', '.join(LANGUAGES)}")
            if not os.path.exists(file):
                raise ValueError(f"{name}.mtv is missing")
            kind = "custom" if own else "female" if name in FEMALE else "male"
            out.append(Voice(name, file, language, v["transcript"], f"{name.capitalize()} ({LANGUAGES[language]}, {kind})",
                             None if own else LEVEL.get(name)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        if not own:
            raise
        log.warning("voices/voices.json in the add-on's config folder: %s", f"no {err}" if isinstance(err, KeyError) else err)
    return out


def load(stock: str, own: str, japanese: bool) -> dict[str, Voice]:
    """All voices by name. One of the user's own replaces a stock voice of the same name."""
    found = {v.name: v for v in read(stock, False) + read(own, True)}
    return {n: v for n, v in found.items() if japanese or v.language != "ja"}
