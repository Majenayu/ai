"""Microphone selection shared by SpeechRecognition and sounddevice."""

from dataclasses import dataclass
import re


EXCLUDED_DEVICE_TERMS = (
    "droidcam",
    "oculus",
    "stereo mix",
    "loopback",
    "virtual",
)


@dataclass(frozen=True)
class InputDevice:
    name: str
    pyaudio_index: int
    sounddevice_index: int
    sample_rate: int
    sounddevice_sample_rate: int
    channels: int


def _normalized_name(name):
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def _is_excluded(name):
    normalized = _normalized_name(name)
    return any(term in normalized for term in EXCLUDED_DEVICE_TERMS)


def _matching_device_name(left, right):
    left = _normalized_name(left)
    right = _normalized_name(right)
    return left == right or (len(left) >= 8 and left in right) or (
        len(right) >= 8 and right in left
    )


def select_input_device(
    configured_device,
    pyaudio_devices,
    sounddevice_devices,
    default_pyaudio_index=None,
    default_sounddevice_index=None,
):
    """Choose one physical input and map its name to both audio backends.

    Numeric selections refer to SpeechRecognition/PyAudio's device index.
    """
    usable_pyaudio = [
        device
        for device in pyaudio_devices
        if device.get("max_input_channels", 0) > 0
        and not _is_excluded(device.get("name", ""))
    ]
    usable_sounddevice = [
        device
        for device in sounddevice_devices
        if device.get("max_input_channels", 0) > 0
        and not _is_excluded(device.get("name", ""))
    ]
    setting = str(configured_device or "").strip()

    automatic = not setting or setting.lower() == "auto"
    if not automatic:
        if setting.isdecimal():
            index = int(setting)
            candidates = [device for device in usable_pyaudio if device["index"] == index]
        else:
            needle = _normalized_name(setting)
            candidates = [
                device for device in usable_pyaudio
                if needle and needle in _normalized_name(device.get("name", ""))
            ]
        if not candidates:
            raise ValueError(f"No physical input device matches SUNDAY_MIC_DEVICE={setting!r}.")
        selected = candidates[0]
    else:
        candidates = sorted(
            usable_pyaudio,
            key=lambda device: device["index"] != default_pyaudio_index,
        )
        if not candidates:
            raise RuntimeError("No non-virtual microphone input device is available.")
        selected = None
        sd_matches = []
        for candidate in candidates:
            matches = [
                device for device in usable_sounddevice
                if _matching_device_name(candidate.get("name", ""), device.get("name", ""))
            ]
            if matches:
                selected = candidate
                sd_matches = matches
                break
    if not automatic:
        sd_matches = [
            device for device in usable_sounddevice
            if _matching_device_name(selected.get("name", ""), device.get("name", ""))
        ]
    if selected is None:
        raise RuntimeError(
            "No physical microphone is shared by PyAudio and sounddevice."
        )
    if not sd_matches:
        raise RuntimeError(
            f"Microphone {selected.get('name', 'unknown')!r} is not available in sounddevice."
        )
    sounddevice_device = next(
        (device for device in sd_matches
         if device["index"] == default_sounddevice_index),
        sd_matches[0],
    )
    sample_rate = int(round(float(selected.get("default_samplerate") or 16000)))
    sounddevice_sample_rate = int(round(float(
        sounddevice_device.get("default_samplerate") or sample_rate
    )))
    channels = min(
        8,
        int(selected.get("max_input_channels", 1)),
        int(sounddevice_device.get("max_input_channels", 1)),
    )
    return InputDevice(
        name=str(selected.get("name", "Unknown microphone")),
        pyaudio_index=int(selected["index"]),
        sounddevice_index=int(sounddevice_device["index"]),
        sample_rate=max(1, sample_rate),
        sounddevice_sample_rate=max(1, sounddevice_sample_rate),
        channels=max(1, channels),
    )


def query_input_devices():
    """Return input-only device descriptions and both backends' default indices."""
    import pyaudio
    import sounddevice as sd

    audio = pyaudio.PyAudio()
    try:
        pyaudio_devices = []
        for index in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(index)
            pyaudio_devices.append({
                "index": index,
                "name": info.get("name", ""),
                "max_input_channels": info.get("maxInputChannels", 0),
                "default_samplerate": info.get("defaultSampleRate", 16000),
            })
        try:
            default_pyaudio_index = int(
                audio.get_default_input_device_info()["index"]
            )
        except (OSError, KeyError, TypeError, ValueError):
            default_pyaudio_index = None
    finally:
        audio.terminate()

    sounddevice_devices = [
        {"index": index, **dict(info)}
        for index, info in enumerate(sd.query_devices())
    ]
    try:
        default_sounddevice_index = int(sd.default.device[0])
    except (TypeError, ValueError, IndexError):
        default_sounddevice_index = None
    return (
        pyaudio_devices,
        sounddevice_devices,
        default_pyaudio_index,
        default_sounddevice_index,
    )


def discover_input_device(configured_device=""):
    """Resolve the selected physical microphone for both audio APIs."""
    return select_input_device(
        configured_device,
        *query_input_devices(),
    )


def pcm_to_16k_mono(samples, sample_rate, channels, dtype_kind="i", dtype_bits=16):
    """Downmix and resample one audio block into openWakeWord int16 samples."""
    if sample_rate <= 0 or channels <= 0:
        raise ValueError("sample_rate and channels must be positive.")
    if hasattr(samples, "tolist"):
        samples = samples.tolist()

    mono = []
    for frame in samples:
        values = frame if isinstance(frame, (list, tuple)) else (frame,)
        if not values:
            continue
        values = values[:channels]
        converted = []
        for value in values:
            if dtype_kind == "f":
                sample = float(value) * 32768.0
            elif dtype_kind == "u":
                sample = (float(value) - (2 ** (dtype_bits - 1))) * (
                    2 ** (16 - dtype_bits)
                )
            else:
                sample = float(value) * (2 ** (16 - dtype_bits))
            converted.append(max(-32768, min(32767, int(round(sample)))))
        mono.append(int(round(sum(converted) / len(converted))))

    if not mono:
        return []
    output_length = max(1, int(round(len(mono) * 16000 / sample_rate)))
    if output_length == 1 or len(mono) == 1:
        return [mono[0]] * output_length

    output = []
    scale = (len(mono) - 1) / max(1, output_length - 1)
    for index in range(output_length):
        position = index * scale
        left = int(position)
        right = min(left + 1, len(mono) - 1)
        fraction = position - left
        output.append(
            max(-32768, min(32767, int(round(
                mono[left] * (1 - fraction) + mono[right] * fraction
            ))))
        )
    return output


def calibrated_energy_threshold(noise_rms, dynamic_ratio=1.5, minimum=100):
    """Return a speech-recognition threshold derived from measured room noise."""
    return max(float(minimum), float(noise_rms) * float(dynamic_ratio))


def pcm_rms_peak(data, sample_width):
    """Measure little-endian PCM bytes from a SpeechRecognition mic stream."""
    import math
    import struct

    formats = {1: "b", 2: "h", 4: "i"}
    if sample_width not in formats or len(data) < sample_width:
        return 0.0, 0
    usable = len(data) - len(data) % sample_width
    values = (value[0] for value in struct.iter_unpack(
        "<" + formats[sample_width], data[:usable]
    ))
    values = list(values)
    if not values:
        return 0.0, 0
    if sample_width == 1:
        values = [value * 256 for value in values]
    rms = math.sqrt(sum(value * value for value in values) / len(values))
    peak = max(abs(value) for value in values)
    return rms, peak
