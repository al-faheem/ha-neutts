"""The add-on's page: make a voice from a recording, try it, keep it or delete it. Opened through Home Assistant."""
import asyncio
import io
import json
import logging
import os
import tempfile
import wave

import numpy as np
from aiohttp import web

import voices
from neutts import RATE
from text import SPOKEN, clean, pieces

log = logging.getLogger("neutts")
HERE = os.path.dirname(os.path.abspath(__file__))
DRAFT = " draft"  # as in server.py
MAX_SECONDS, MAX_TEXT = 20, 300


class Refused(Exception):
    """What the user should change."""


def read_wav(data: bytes):
    """The page converts every recording to a mono 16-bit WAV file, so nothing here has to decode MP3 and the like."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2 or not 8000 <= w.getframerate() <= 192000:
                raise Refused("The recording must be a mono 16-bit WAV file.")
            rate, pcm = w.getframerate(), w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        raise Refused("The recording must be a mono 16-bit WAV file.") from None
    audio = np.frombuffer(pcm[:len(pcm) // 2 * 2], "<i2").astype(np.float32) / 32768
    if len(audio) < rate:
        raise Refused("The recording is shorter than a second.")
    if len(audio) > (MAX_SECONDS + 0.5) * rate:
        raise Refused(f"The recording is longer than {MAX_SECONDS} seconds.")
    return audio, rate


class Page:
    def __init__(self, folder: str, japanese: bool, find_encoder, get_encoder):
        self.folder, self.find_encoder, self.get_encoder = folder, find_encoder, get_encoder
        self.languages = {k: v for k, v in voices.LANGUAGES.items() if japanese or k != "ja"}
        self.speaker, self.problem = None, ""  # the speaker once the model is loaded, or why it can't be
        self.draft, self.job, self.lock = None, {"state": "none"}, asyncio.Lock()
        self.task = None
        self.temp = tempfile.mkdtemp(prefix="neutts-")

    async def start(self, port: int, allowed: str) -> None:
        @web.middleware
        async def guard(request, handler):
            if allowed != "any" and request.remote != allowed:
                raise web.HTTPForbidden(text="Open this page from Home Assistant.")
            try:
                if request.path.startswith("/api/") and request.path != "/api/state" and self.speaker is None:
                    raise Refused(self.problem or "The model is still loading.")
                response = await handler(request)
            except Refused as err:
                response = web.json_response({"error": str(err)}, status=400)
            response.headers["Cache-Control"] = "no-store"
            return response

        app = web.Application(middlewares=[guard], client_max_size=10 * 1024 ** 2)
        app.add_routes([web.get("/", self.index), web.get("/api/state", self.state), web.post("/api/make", self.make),
                        web.post("/api/speak", self.speak), web.post("/api/keep", self.keep),
                        web.post("/api/delete", self.delete)])
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", port).start()

    async def index(self, _):
        return web.FileResponse(os.path.join(HERE, "page.html"))

    async def state(self, _):
        found = self.speaker.voices.values() if self.speaker else []
        return web.json_response({
            "ready": self.speaker is not None, "problem": self.problem, "languages": self.languages,
            "samples": voices.SAMPLE, "download": self.find_encoder() is None, "max_seconds": MAX_SECONDS, "job": self.job,
            "default": self.speaker.default if self.speaker else None,
            "voices": [{"name": v.name, "language": v.language, "description": v.description, "own": v.own} for v in found]})

    async def make(self, request):
        """Starts making a voice; the page then asks for the state until it is done. A download may take minutes."""
        form = await request.post()
        text = lambda key: " ".join(str(form.get(key, "")).split())
        name, language, transcript, recording = text("name"), text("language"), text("transcript"), form.get("audio")
        if text("consent") != "yes":
            raise Refused("Confirm that you may use this voice.")
        if wrong := voices.bad_name(name, self.speaker.voices):
            raise Refused(wrong)
        if language not in self.languages:
            raise Refused("Choose a language.")
        if not transcript or len(transcript) > 1000:
            raise Refused("Write exactly what is said in the recording.")
        if not hasattr(recording, "file"):
            raise Refused("Choose or record a clip.")
        audio, rate = read_wav(recording.file.read())
        if self.job["state"] in ("downloading", "making"):
            raise Refused("Another voice is being made. Wait a moment.")
        self.job = {"state": "making" if self.find_encoder() else "downloading"}
        self.task = asyncio.create_task(self.run(name, language, transcript, audio, rate))
        return web.json_response(self.job)

    async def run(self, name, language, transcript, audio, rate) -> None:
        file = os.path.join(self.temp, "draft.mtv")
        try:
            async with self.lock:
                self.draft = None
                encoder = await asyncio.to_thread(self.get_encoder)
                self.job = {"state": "making"}
                voice = voices.Voice(name, file, language, transcript, voices.describe(name, language, True), None, True)

                def work():
                    warnings = self.speaker.tts.create_voice(encoder, audio, rate, transcript, language, file)
                    self.speaker.open(DRAFT, voice)
                    return warnings

                warnings = await asyncio.to_thread(work)
                self.draft = voice
                self.job = {"state": "done", "name": name, "language": language, "warnings": warnings}
                log.info("made voice %s%s", name, f" (noticed: {', '.join(warnings)})" if warnings else "")
        except RuntimeError as err:  # the engine's message can blame the recording when it is the text that is wrong
            log.warning("could not make voice %s: %s", name, err)
            self.job = {"state": "failed", "error": f"{err}. If that does not seem right, check that the text is exactly "
                                                    "what is said in the selection"}
        except Exception as err:
            log.warning("could not make voice %s: %s", name, err)
            self.job = {"state": "failed", "error": str(err)}

    async def speak(self, request):
        body = await self.body(request)
        text, name = clean(str(body.get("text", "")))[:MAX_TEXT], body.get("voice")
        if name is None:
            if self.draft is None:
                raise Refused("There is no new voice to try.")
            key, language = DRAFT, self.draft.language
        elif name in self.speaker.voices:
            key, language = name, self.speaker.voices[name].language
        else:
            raise Refused("This voice no longer exists.")
        parts = [p for p in pieces(text, language) if SPOKEN.search(p)]
        if not parts:
            raise Refused("Write something to say.")

        def work():
            out = []
            for part in parts:
                self.speaker.stream(part, key, out.append, language)
            return self.speaker.pcm(np.concatenate(out), key)

        try:
            pcm = await asyncio.to_thread(work)
        except (RuntimeError, ValueError, KeyError) as err:
            raise Refused(f"Could not say this: {err}") from None
        data = io.BytesIO()
        with wave.open(data, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm)
        return web.Response(body=data.getvalue(), content_type="audio/wav")

    async def keep(self, request):
        async with self.lock:
            if self.draft is None:
                raise Refused("There is no new voice to keep.")
            if wrong := voices.bad_name(self.draft.name, self.speaker.voices):
                raise Refused(wrong)
            voice = await self.on_disk(voices.save, self.folder, self.draft)
            await asyncio.to_thread(self.speaker.keep_draft, voice)
            self.draft, self.job = None, {"state": "none"}
            log.info("kept voice %s", voice.name)
        return web.json_response({"kept": voice.name})

    async def delete(self, request):
        """One of the user's own voices, or without a name the new one."""
        name = (await self.body(request)).get("voice")
        async with self.lock:
            if name is None:
                self.draft, self.job = None, {"state": "none"}
                await asyncio.to_thread(self.speaker.tts.remove_voice, DRAFT)
                return web.json_response({})
            voice = self.speaker.voices.get(name)
            if voice is None or not voice.own:
                raise Refused("Only your own voices can be deleted.")
            await self.on_disk(voices.delete, self.folder, name)
            await asyncio.to_thread(self.speaker.remove, name)
            log.info("deleted voice %s", name)
        return web.json_response({"deleted": name})

    @staticmethod
    async def body(request) -> dict:
        try:
            body = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            raise Refused("This request is not valid.")
        return body

    @staticmethod
    async def on_disk(work, *args):
        try:
            return await asyncio.to_thread(work, *args)
        except (OSError, ValueError) as err:
            log.warning("own voices: %s", err)
            raise Refused(f"The voices folder in the add-on's config folder could not be changed: {err}") from None
