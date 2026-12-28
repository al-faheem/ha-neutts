"""NeuTTS's C library (runtime/include/neutts.h, version 2.0.1) through ctypes: load once, stream audio as it is made."""
import ctypes as C
import os
import threading

import numpy as np

RATE = 24000
CALLBACK = C.CFUNCTYPE(C.c_int, C.POINTER(C.c_float), C.c_size_t, C.c_void_p)


class Options(C.Structure):
    _fields_ = [("n_threads", C.c_int), ("data_dir", C.c_char_p), ("neural_engine", C.c_int), ("telemetry", C.c_int),
                ("reserved", C.c_int * 4)]


class NeuTTS:
    def __init__(self, lib_dir: str, models: str, threads: int):
        lib = self.lib = C.CDLL(os.path.join(lib_dir, "libneutts.so"))
        P = C.c_void_p
        lib.neutts_last_error.restype = C.c_char_p
        lib.neutts_options_default.restype = Options
        lib.neutts_model_open.argtypes = [C.c_char_p, C.c_char_p, C.POINTER(Options), C.POINTER(P)]
        lib.neutts_voice_open.argtypes = [P, C.c_char_p, C.c_char_p, C.c_char_p, C.POINTER(P)]
        lib.neutts_synthesize_stream.argtypes = [P, P, C.c_char_p, C.c_char_p, C.c_uint64, CALLBACK, P, P]
        options = lib.neutts_options_default()
        options.n_threads, options.telemetry = threads, 0
        options.data_dir = os.path.join(lib_dir, "neutts-data").encode()
        self.model, self.voices, self.lock = P(), {}, threading.Lock()
        path = lambda name: os.path.join(models, name).encode()
        self._check(lib.neutts_model_open(path("neutts-backbone-q8_0.gguf"), path("neutts-decoder-q8_0.gguf"),
                                          C.byref(options), C.byref(self.model)))

    def add_voice(self, name: str, file: str, transcript: str, language: str) -> None:
        handle = C.c_void_p()
        self._check(self.lib.neutts_voice_open(self.model, file.encode(), transcript.encode(), language.encode(),
                                               C.byref(handle)))
        self.voices[name] = handle

    def _check(self, status):
        if status:
            raise RuntimeError((self.lib.neutts_last_error() or b"unknown error").decode("utf-8", "replace"))

    def stream(self, text, voice, on_audio, language, seed=1):
        """Calls on_audio(float32 samples) for every piece; it returns False to stop."""
        failed = []

        def callback(samples, n, _):
            try:
                return 0 if on_audio(np.ctypeslib.as_array(samples, (n,)).copy()) is False else 1
            except Exception as err:  # must not cross into C
                failed.append(err)
                return 0

        with self.lock:
            self._check(self.lib.neutts_synthesize_stream(self.model, self.voices[voice], text.encode(), language.encode(),
                                                          seed, CALLBACK(callback), None, None))
        if failed:
            raise failed[0]

    def synth(self, text, voice, language):
        out = []
        self.stream(text, voice, out.append, language)
        return np.concatenate(out) if out else np.zeros(0, np.float32)
