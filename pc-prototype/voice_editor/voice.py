"""Offline audio: Porcupine wake word + Vosk speech-to-text. Nothing leaves the computer.
Imports are lazy so text mode and tests run without audio libraries installed."""
import json
import queue
import struct
import time

SAMPLE_RATE = 16000


class Listener:
    def __init__(self, vosk_model_path: str):
        import vosk
        vosk.SetLogLevel(-1)
        self.model = vosk.Model(vosk_model_path)

    def transcribe(self, seconds_max: float = 6.0) -> str:
        """Record from the default mic until Vosk detects end of utterance (or timeout)."""
        import sounddevice as sd
        import vosk
        rec = vosk.KaldiRecognizer(self.model, SAMPLE_RATE)
        q: queue.Queue = queue.Queue()
        with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=4000, dtype="int16", channels=1,
                               callback=lambda d, *_: q.put(bytes(d))):
            start = time.time()
            while time.time() - start < seconds_max:
                if rec.AcceptWaveform(q.get()):
                    text = json.loads(rec.Result()).get("text", "")
                    if text:
                        return text
            return json.loads(rec.FinalResult()).get("text", "")


class WakeWord:
    """Porcupine wake word. Access key comes from env/config only, never from code."""

    def __init__(self, access_key: str, keyword: str = "porcupine", keyword_path: str | None = None):
        import pvporcupine
        if keyword_path:
            self.porcupine = pvporcupine.create(access_key=access_key, keyword_paths=[keyword_path])
        else:
            self.porcupine = pvporcupine.create(access_key=access_key, keywords=[keyword])

    def wait(self) -> None:
        import sounddevice as sd
        n = self.porcupine.frame_length
        with sd.RawInputStream(samplerate=self.porcupine.sample_rate, blocksize=n,
                               dtype="int16", channels=1) as stream:
            while True:
                data, _ = stream.read(n)
                if self.porcupine.process(struct.unpack_from(f"{n}h", bytes(data))) >= 0:
                    return

    def close(self):
        self.porcupine.delete()
