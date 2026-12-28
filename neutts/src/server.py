"""Wyoming text-to-speech server for NeuTTS Mini 1. Audio is sent while it is being made, sentence by sentence."""
import argparse
import asyncio
import json
import logging
import os
import threading
import time

import numpy as np
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.event import Event
from wyoming.info import Attribution, Describe, Info, TtsProgram, TtsVoice
from wyoming.server import AsyncEventHandler, AsyncServer
from wyoming.tts import Synthesize, SynthesizeChunk, SynthesizeStart, SynthesizeStop, SynthesizeStopped

import models
import voices
from neutts import RATE, NeuTTS
from text import SPOKEN, clean, pieces, split

log = logging.getLogger("neutts")
HERE = os.path.dirname(os.path.abspath(__file__))
ATTRIBUTION = Attribution(name="Neuphonic", url=models.PAGE)


def level(audio) -> float | None:
    """Loudness of the spoken parts in dBFS."""
    loud = audio[np.abs(audio) > 0.01]
    return float(20 * np.log10(np.sqrt(np.mean(loud ** 2)))) if len(loud) else None


class Speaker:
    def __init__(self, tts: NeuTTS, found: dict, options: dict):
        self.tts, self.voices, self.gain = tts, {}, {}
        self.english = "en-GB" if options.get("british_english") else "en"
        self.log_text = bool(options.get("log_text"))
        target = float(options.get("loudness_db", -16))
        for v in found.values():
            try:
                tts.add_voice(v.name, v.file, v.transcript, v.language)
                # one fixed gain per voice, since a sentence is already playing before its loudness is known
                db = v.level if v.level is not None else level(tts.synth(voices.SAMPLE[v.language], v.name, v.language))
            except RuntimeError as err:
                log.warning("voice %s left out: %s", v.name, err)
                continue
            self.voices[v.name] = v
            self.gain[v.name] = 1.0 if target >= 0 or db is None else float(10 ** (min(target - db, 18) / 20))
        if not self.voices:
            raise SystemExit("no usable voices")
        wanted = str(options.get("default_voice") or "amelia").strip().lower()
        self.default = next((n for n in self.voices if n.lower() == wanted), None)
        if self.default is None:
            self.default = next(iter(self.voices))
            log.warning("default_voice %r does not exist; using %s", wanted, self.default)

    def language(self, voice: str) -> str:
        return self.voices[voice].language

    def stream(self, text, voice, on_audio) -> None:
        language = self.language(voice)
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
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    with open(os.path.join(args.data, "options.json"), encoding="utf-8") as f:
        options = json.load(f)
    japanese = bool(options.get("japanese"))
    try:
        folder = models.get(os.path.join(args.data, "models"), os.path.join(args.config, "models"),
                            (options.get("hf_token") or "").strip(), japanese)
    except models.NeedsUser as err:
        log.error("%s. Then restart the add-on.", err)
        threading.Event().wait()  # stay up, so the message is the last thing in the log
    start = time.perf_counter()
    found = voices.load(os.path.join(HERE, "voices"), os.path.join(args.config, "voices"), japanese)
    speaker = Speaker(NeuTTS(os.path.join(HERE, "lib"), folder, int(options.get("threads", 3))), found, options)
    log.info("ready in %.1f s on %s, default voice %s, voices: %s", time.perf_counter() - start, args.uri, speaker.default,
             ", ".join(speaker.voices))
    await AsyncServer.from_uri(args.uri).run(lambda *a, **k: Handler(speaker, *a, **k))


if __name__ == "__main__":
    asyncio.run(main())
