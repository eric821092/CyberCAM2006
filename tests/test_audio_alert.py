import sys
import tempfile
import unittest
import wave
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "ai-vision" / "driver-dms"))
from audio_alert import SAMPLE_RATE, midi_frequency, write_pattern


class AudioAlertTests(unittest.TestCase):
    def test_midi_a4_is_440_hz(self):
        self.assertAlmostEqual(midi_frequency(69), 440.0)

    def test_patterns_are_stereo_48k_pcm(self):
        with tempfile.TemporaryDirectory() as directory:
            for level in (1, 2):
                path = Path(directory) / "{}.wav".format(level)
                write_pattern(path, level)
                with wave.open(str(path), "rb") as audio:
                    self.assertEqual(audio.getnchannels(), 2)
                    self.assertEqual(audio.getsampwidth(), 2)
                    self.assertEqual(audio.getframerate(), SAMPLE_RATE)
                    self.assertGreater(audio.getnframes(), SAMPLE_RATE // 2)


if __name__ == "__main__":
    unittest.main()
