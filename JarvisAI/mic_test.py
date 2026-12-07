"""Record a short microphone sample and print openWakeWord scores."""

import argparse
import math
from pathlib import Path

from sunday.config import SundayConfig
from audio_devices import (
    pcm_rms_peak,
    pcm_to_16k_mono,
    query_input_devices,
    select_input_device,
)


BASE_DIR = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(
        description="Show live microphone RMS/peak and Hey Jarvis scores."
    )
    parser.add_argument("--duration", type=float, default=5.0)
    parser.add_argument(
        "--device",
        help="PyAudio device index or name substring (overrides SUNDAY_MIC_DEVICE).",
    )
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("--duration must be positive.")

    config = SundayConfig.load(BASE_DIR)
    configured_device = (
        args.device if args.device is not None
        else config.settings.mic_device or config.environ.get("SUNDAY_MIC_DEVICE", "")
    )
    pyaudio_devices, sounddevice_devices, default_pa, default_sd = query_input_devices()
    print("PyAudio input devices:")
    for device in pyaudio_devices:
        if device["max_input_channels"]:
            print(
                f"  {device['index']}: {device['name']} "
                f"({device['default_samplerate']:.0f} Hz, "
                f"{device['max_input_channels']} channel(s))"
            )
    print("sounddevice input devices:")
    for device in sounddevice_devices:
        if device["max_input_channels"]:
            print(
                f"  {device['index']}: {device['name']} "
                f"({device['default_samplerate']:.0f} Hz, "
                f"{device['max_input_channels']} channel(s))"
            )

    microphone = select_input_device(
        configured_device,
        pyaudio_devices,
        sounddevice_devices,
        default_pyaudio_index=default_pa,
        default_sounddevice_index=default_sd,
    )
    print(
        f"Selected: {microphone.name}; PyAudio index={microphone.pyaudio_index} "
        f"at {microphone.sample_rate} Hz, sounddevice index="
        f"{microphone.sounddevice_index} at "
        f"{microphone.sounddevice_sample_rate} Hz, "
        f"{microphone.channels} channel(s)."
    )
    print(
        f"Recording {args.duration:.1f} seconds. Say “Hey Jarvis” clearly "
        "several times during the recording."
    )

    import numpy as np
    import openwakeword
    import sounddevice as sd
    from openwakeword.model import Model

    model_paths = [
        path for path in openwakeword.get_pretrained_model_paths()
        if Path(path).name.startswith("hey_jarvis_")
    ]
    if not model_paths:
        raise RuntimeError("The packaged Hey Jarvis model file was not found.")
    model = Model(wakeword_model_paths=[model_paths[0]])
    model_name = Path(model_paths[0]).stem
    blocksize = max(1, int(round(microphone.sounddevice_sample_rate * 0.08)))
    block_count = int(math.ceil(
        args.duration * microphone.sounddevice_sample_rate / blocksize
    ))
    pending = []
    with sd.InputStream(
        device=microphone.sounddevice_index,
        samplerate=microphone.sounddevice_sample_rate,
        channels=microphone.channels,
        dtype="int16",
        blocksize=blocksize,
    ) as stream:
        for _ in range(block_count):
            audio, overflowed = stream.read(blocksize)
            if overflowed:
                print("Audio input overflow: a sample block may have been dropped.")
            samples = np.asarray(audio)
            converted = pcm_to_16k_mono(
                samples,
                microphone.sounddevice_sample_rate,
                microphone.channels,
                dtype_kind=samples.dtype.kind,
                dtype_bits=samples.dtype.itemsize * 8,
            )
            pending.extend(converted)
            while len(pending) >= 1280:
                frame = np.asarray(pending[:1280], dtype=np.int16)
                del pending[:1280]
                rms, peak = pcm_rms_peak(frame.tobytes(), 2)
                score = float(model.predict(frame).get(model_name, 0.0))
                print(f"rms={rms:7.1f} peak={peak:5d} hey_jarvis={score:.4f}")
    print("Diagnostic complete.")


if __name__ == "__main__":
    main()
