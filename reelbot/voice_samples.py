"""Makes a short MP3 per candidate voice so you can pick one:  python -m reelbot.voice_samples"""
import subprocess

from . import config, tts

TEXT = ("In 1932, Australia sent its army to fight... birds. "
        "Twenty thousand emus were eating the wheat. And the emus? They won.")
VOICES = ["am_fenrir", "am_puck", "am_michael", "am_onyx", "am_echo", "bm_george", "bm_fable", "bm_lewis"]


def main() -> None:
    out = config.OUT_DIR / "voice-samples"
    out.mkdir(parents=True, exist_ok=True)
    for v in VOICES:
        config.KOKORO_VOICE = v
        wav = out / f"{v}.wav"
        try:
            tts._kokoro_speak(TEXT, wav, "excited")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k",
                            str(out / f"voice-{v}.mp3")], check=True)
            wav.unlink()
            print(f"[samples] {v} ok")
        except Exception as e:  # noqa: BLE001
            print(f"[samples] {v} failed: {e}")


if __name__ == "__main__":
    main()
