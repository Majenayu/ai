import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio_devices import (
    calibrated_energy_threshold,
    pcm_rms_peak,
    pcm_to_16k_mono,
    select_input_device,
)


class AudioDeviceTests(unittest.TestCase):
    def setUp(self):
        self.pyaudio_devices = [
            {
                "index": 0,
                "name": "DroidCam Virtual Audio",
                "max_input_channels": 2,
                "default_samplerate": 48000,
            },
            {
                "index": 1,
                "name": "Microphone Array (Realtek(R) Audio)",
                "max_input_channels": 2,
                "default_samplerate": 44100,
            },
            {
                "index": 2,
                "name": "Stereo Mix",
                "max_input_channels": 2,
                "default_samplerate": 44100,
            },
        ]
        self.sounddevice_devices = [
            {
                "index": 0,
                "name": "Microphone Array (Realtek(R) Audio)",
                "max_input_channels": 2,
                "default_samplerate": 48000,
            },
            {
                "index": 1,
                "name": "DroidCam Virtual Audio",
                "max_input_channels": 2,
                "default_samplerate": 48000,
            },
        ]

    def test_auto_selection_skips_virtual_default_and_maps_by_name(self):
        selected = select_input_device(
            "",
            self.pyaudio_devices,
            self.sounddevice_devices,
            default_pyaudio_index=0,
            default_sounddevice_index=1,
        )

        self.assertEqual(selected.name, "Microphone Array (Realtek(R) Audio)")
        self.assertEqual(selected.pyaudio_index, 1)
        self.assertEqual(selected.sounddevice_index, 0)
        self.assertEqual(selected.sample_rate, 44100)
        self.assertEqual(selected.sounddevice_sample_rate, 48000)
        self.assertEqual(selected.channels, 2)

    def test_explicit_name_and_index_choose_the_same_physical_device(self):
        by_name = select_input_device(
            "Realtek",
            self.pyaudio_devices,
            self.sounddevice_devices,
        )
        by_index = select_input_device(
            "1",
            self.pyaudio_devices,
            self.sounddevice_devices,
        )

        self.assertEqual(by_name, by_index)

    def test_explicit_virtual_or_missing_device_is_rejected(self):
        for setting in ("0", "Oculus", "not present"):
            with self.subTest(setting=setting):
                with self.assertRaises(ValueError):
                    select_input_device(
                        setting,
                        self.pyaudio_devices,
                        self.sounddevice_devices,
                    )

    def test_auto_selection_skips_devices_not_shared_by_both_backends(self):
        mismatched_sounddevice = [
            {
                "index": 4,
                "name": "USB Headset",
                "max_input_channels": 1,
                "default_samplerate": 48000,
            },
            self.sounddevice_devices[0],
        ]
        selected = select_input_device(
            "",
            self.pyaudio_devices,
            mismatched_sounddevice,
            default_pyaudio_index=1,
            default_sounddevice_index=4,
        )

        self.assertEqual(selected.sounddevice_index, 0)


class AudioConversionTests(unittest.TestCase):
    def test_stereo_pcm_is_downmixed_to_mono_int16(self):
        converted = pcm_to_16k_mono(
            [[1000, -1000], [2000, 0]],
            sample_rate=16000,
            channels=2,
        )

        self.assertEqual(converted, [0, 1000])

    def test_float_audio_is_scaled_and_clipped_to_int16(self):
        converted = pcm_to_16k_mono(
            [[1.0], [-1.0], [0.5]],
            sample_rate=16000,
            channels=1,
            dtype_kind="f",
            dtype_bits=32,
        )

        self.assertEqual(converted, [32767, -32768, 16384])

    def test_lower_bit_depth_integer_audio_is_scaled_to_int16(self):
        converted = pcm_to_16k_mono(
            [[127], [-128]],
            sample_rate=16000,
            channels=1,
            dtype_kind="i",
            dtype_bits=8,
        )

        self.assertEqual(converted, [32512, -32768])

    def test_44100_hz_audio_is_resampled_to_16khz(self):
        converted = pcm_to_16k_mono(
            [1000] * 4410,
            sample_rate=44100,
            channels=1,
        )

        self.assertEqual(len(converted), 1600)
        self.assertEqual(set(converted), {1000})

    def test_noise_threshold_uses_measured_ambient_rms(self):
        self.assertEqual(calibrated_energy_threshold(333), 499.5)
        self.assertEqual(calibrated_energy_threshold(20), 100)

    def test_pcm_meter_reports_rms_and_peak(self):
        rms, peak = pcm_rms_peak(b"\xe8\x03\x18\xfc", 2)

        self.assertEqual(rms, 1000)
        self.assertEqual(peak, 1000)


if __name__ == "__main__":
    unittest.main()
