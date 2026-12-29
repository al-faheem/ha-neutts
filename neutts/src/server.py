"""Wyoming text-to-speech server for NeuTTS Mini 1. Audio is sent while it is being made, sentence by sentence."""
import argparse
import asyncio
import json
import logging
import os
import time

import numpy as np
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.event import Event
from wyoming.info import Attribution, Describe, Info, TtsProgram, TtsVoice
from wyoming.server import AsyncEventHandler, AsyncServer
from wyoming.tts import Synthesize, SynthesizeChunk, SynthesizeStart, SynthesizeStop, SynthesizeStopped

import models
import voices
import web
from neutts import RATE, NeuTTS
from text import SPOKEN, clean, pieces, split

log = logging.getLogger("neutts")
HERE = os.path.dirname(os.path.abspath(__file__))
ATTRIBUTION = Attribution(name="Neuphonic", url=models.PAGE)


def level(audio) -> float | None:
    """Loudness of the spoken parts in dBFS."""
    loud = audio[np.abs(audio) > 0.01]
    return float(20 * np.log10(np.sqrt(np.mean(loud ** 2)))) if len(loud) else None


DRAFT = " draft"  # a voice being tried on the page; Home Assistant is not told about it


class Speaker:
    def __init__(self, tts: NeuTTS, found: dict, options: dict):
        self.tts, self.voices, self.gain = tts, {}, {}
        self.english = "en-GB" if options.get("british_english") else "en"
        self.log_text = bool(options.get("log_text"))
        self.target = float(options.get("loudness_db", -16))
        for v in found.values():
            try:
                self.open(v.name, v)
            except RuntimeError as err:
                log.warning("voice %s left out: %s", v.name, err)
                continue
            self.voices[v.name] = v
        if not self.voices:
            raise SystemExit("no usable voices")
        self.wanted = str(options.get("default_voice") or "amelia").strip().lower()
        if self.default.lower() != self.wanted:
            log.warning("default_voice %r does not exist; using %s", self.wanted, self.default)

    @property
    def default(self) -> str:
        return next((n for n in self.voices if n.lower() == self.wanted), None) or next(iter(self.voices))

    def open(self, key: str, v: voices.Voice) -> None:
        self.tts.add_voice(key, v.file, v.transcript, v.language)
        # one fixed gain per voice, since a sentence is already playing before its loudness is known
        if v.level is None:
            v.level = level(self.tts.synth(voices.SAMPLE[v.language], key, v.language))
        self.gain[key] = 1.0 if self.target >= 0 or v.level is None else float(10 ** (min(self.target - v.level, 18) / 20))

    def keep_draft(self, v: voices.Voice) -> None:
        self.tts.rename_voice(DRAFT, v.name)
        self.gain[v.name] = self.gain.pop(DRAFT)
        self.voices[v.name] = v

    def remove(self, name: str) -> None:
        """It may still be speaking for somebody: those requests go on with the default voice."""
        self.voices.pop(name, None)
        self.tts.remove_voice(name)

    def language(self, voice: str) -> str:
        return self.voices.get(voice, self.voices[self.default]).language

    def stream(self, text, voice, on_audio, language=None) -> None:
        language = language or self.language(voice)
        self.tts.stream(text, voice, on_audio, self.english if language == "en" else language)

    def pcm(self, audio, voice) -> bytes:
        y = audio * self.gain[voice]
        over = np.abs(y) > 0.7  # soft limit
        y[over] = np.sign(y[over]) * (0.7 + 0.28 * np.tanh((np.abs(y[over]) - 0.7) / 0.28))
        return (y * 32767).astype("<i2").tobytes()


class Handler(AsyncEventHandler):
    def __init__(self, speaker: Speaker, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.speaker, self.voice = speaker, speaker.default
        self.streaming, self.buffer, self.started, self.closed = False, "", False, False

    def pick(self, voice) -> None:
        """The voice asked for, else one for the language asked for, else the default."""
        known, self.voice = self.speaker.voices, self.speaker.default
        if not voice:
            return
        if voice.name in known:
            self.voice = voice.name
            return
        wanted = voice.language or voice.name or ""  # the library puts the language in name when only that was given
        language = wanted.replace("_", "-").split("-")[0].lower()
        if language not in voices.LANGUAGES:
            log.warning("no voice %r; using %s", voice.name, self.voice)
        elif self.speaker.language(self.voice) != language:
            self.voice = next((n for n, v in known.items() if v.language == language), self.voice)

    async def handle_event(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(self.info().event())
        elif SynthesizeStart.is_type(event.type):
            self.pick(SynthesizeStart.from_event(event).voice)
            self.streaming, self.buffer, self.started = True, "", False
        elif SynthesizeChunk.is_type(event.type) and self.streaming:
            self.buffer += SynthesizeChunk.from_event(event).text
            done, self.buffer = split(self.buffer, self.speaker.language(self.voice))
            for sentence in done:
                await self.speak(sentence)
        elif SynthesizeStop.is_type(event.type) and self.streaming:
            await self.speak(self.buffer)
            await self.finish()
            await self.write_event(SynthesizeStopped().event())
            self.streaming, self.buffer = False, ""
        elif Synthesize.is_type(event.type) and not self.streaming:  # streaming clients send this one too
            request = Synthesize.from_event(event)
            self.pick(request.voice)
            self.started = False
            done, rest = split(request.text, self.speaker.language(self.voice))
            for sentence in done + [rest]:
                await self.speak(sentence)
            await self.finish()
        return True

    async def disconnect(self) -> None:
        self.closed = True

    def info(self) -> Info:
        found = [TtsVoice(name=v.name, description=v.description, attribution=ATTRIBUTION, installed=True, version=None,
                          languages=v.codes) for v in self.speaker.voices.values()]
        return Info(tts=[TtsProgram(name="neutts", description="NeuTTS Mini 1 (CPU)", attribution=ATTRIBUTION, installed=True,
                                    version="2.0.1", voices=found, supports_synthesize_streaming=True)])

    async def speak(self, text: str) -> None:
        if self.voice not in self.speaker.voices:  # deleted since this request began
            self.voice = self.speaker.default
        for piece in pieces(clean(text), self.speaker.language(self.voice)):
            if SPOKEN.search(piece):
                await self.speak_piece(piece)

    async def speak_piece(self, text: str) -> None:
        loop, queue, voice, start = asyncio.get_running_loop(), asyncio.Queue(), self.voice, time.perf_counter()
        shown = f" {text[:70]!r}" if self.speaker.log_text else ""
        stop = False

        def on_audio(audio):
            loop.call_soon_threadsafe(queue.put_nowait, audio)
            return not (stop or self.closed)

        def work():
            try:
                self.speaker.stream(text, voice, on_audio)
            except Exception as err:
                log.warning("%s: could not speak%s: %s", voice, shown, err)
            loop.call_soon_threadsafe(queue.put_nowait, None)

        job = loop.run_in_executor(None, work)
        first, n = None, 0
        try:
            while (audio := await queue.get()) is not None:
                first = first or time.perf_counter() - start
                n += len(audio)
                await self.begin()
                await self.write_event(AudioChunk(rate=RATE, width=2, channels=1, audio=self.speaker.pcm(audio, voice)).event())
        finally:
            stop = True
            await job
        took = time.perf_counter() - start
        log.info("%s: first audio %.2f s, %.2f s for %.2f s of audio%s", voice, first or 0, took, n / RATE, shown)

    async def begin(self) -> None:
        if not self.started:
            self.started = True
            await self.write_event(AudioStart(rate=RATE, width=2, channels=1).event())

    async def finish(self) -> None:
        await self.begin()
        await self.write_event(AudioStop().event())
        self.started = False


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default="tcp://0.0.0.0:10221")
    ap.add_argument("--data", default="/data", help="options.json, and the downloaded model")
    ap.add_argument("--config", default="/config", help="the user's own voices, and optionally model files")
    ap.add_argument("--web-port", type=int, default=8099)
    ap.add_argument("--web-from", default="172.30.32.2", help="only this address may open the page (Home Assistant's "
                    "ingress, which checks the login); 'any' for testing")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    with open(os.path.join(args.data, "options.json"), encoding="utf-8") as f:
        options = json.load(f)
    japanese, token = bool(options.get("japanese")), (options.get("hf_token") or "").strip()
    downloads, own = os.path.join(args.data, "models"), os.path.join(args.config, "models")
    page = web.Page(os.path.join(args.config, "voices"), japanese, lambda: models.find_encoder(downloads, own),
                    lambda: models.get_encoder(downloads, own, token))
    await page.start(args.web_port, args.web_from)
    try:
        folder = await asyncio.to_thread(models.get, downloads, own, token, japanese)
    except models.NeedsUser as err:
        page.problem = f"{err}. Then restart the add-on."
        log.error("%s", page.problem)
        await asyncio.Event().wait()  # stay up, so the message is the last thing in the log
    start = time.perf_counter()
    found = voices.load(os.path.join(HERE, "voices"), os.path.join(args.config, "voices"), japanese)
    speaker = await asyncio.to_thread(
        lambda: Speaker(NeuTTS(os.path.join(HERE, "lib"), folder, int(options.get("threads", 3))), found, options))
    page.speaker = speaker
    log.info("ready in %.1f s on %s, default voice %s, voices: %s", time.perf_counter() - start, args.uri, speaker.default,
             ", ".join(speaker.voices))
    await AsyncServer.from_uri(args.uri).run(lambda *a, **k: Handler(speaker, *a, **k))


if __name__ == "__main__":
    asyncio.run(main())
