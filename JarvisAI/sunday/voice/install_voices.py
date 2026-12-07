"""Download missing Piper voices for Sunday's specialist agents."""

import json
import subprocess
import sys
from pathlib import Path

from sunday.agents import load_agents


def main() -> int:
    base_dir = Path(__file__).resolve().parents[2]
    voices_dir = base_dir / "voices"
    voices_dir.mkdir(parents=True, exist_ok=True)
    agents, errors = load_agents(base_dir / "agents")
    if errors:
        print("Skipped invalid agents:", ", ".join(sorted(errors)))

    voice_ids = []
    for profile in agents.values():
        voice = profile.get("voice", {})
        if voice.get("provider") == "piper":
            voice_ids.append(str(voice.get("id", "")))
    missing = sorted({voice_id for voice_id in voice_ids if voice_id and not (voices_dir / f"{voice_id}.onnx").is_file()})

    if not missing:
        print("All configured Piper voices are already installed.")
        return 0

    print(f"Downloading {len(missing)} missing voice(s) into {voices_dir}")
    for voice_id in missing:
        print(f"[voice] {voice_id}")
        result = subprocess.run(
            [sys.executable, "-m", "piper.download_voices", voice_id, "--download-dir", str(voices_dir)],
            check=False,
        )
        if result.returncode != 0:
            print(f"[voice] Failed to download {voice_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
