#!/usr/bin/env python3
"""
TTS Generator using Piper (local, fast, free)
Falls back to system TTS if Piper unavailable
"""

import json
import sys
import subprocess
import asyncio
import os
from pathlib import Path
from typing import Optional, List
from dataclasses import dataclass

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import yaml
except ImportError:
    import subprocess as sp
    sp.check_call([sys.executable, "-m", "pip", "install", "pyyaml"])
    import yaml


@dataclass
class AudioSegment:
    text: str
    file_path: str
    duration: float
    sample_rate: int = 22050


class PiperTTS:
    def __init__(self, config_path: str = "config/niche_config.yaml"):
        with open(config_path) as f:
            self.config = yaml.safe_load(f)

        self.tts_config = self.config.get("tts", {})
        self.engine = self.tts_config.get("engine", "piper")

        # Piper settings
        self.piper_config = self.tts_config.get("piper", {})
        self.model = self.piper_config.get("model", "en_US-lessac-medium")
        self.speed = self.piper_config.get("speed", 1.1)
        self.noise_scale = self.piper_config.get("noise_scale", 0.667)
        self.length_scale = self.piper_config.get("length_scale", 1.0)

        # Paths
        self.models_dir = Path.home() / ".local" / "share" / "piper" / "voices"
        self.output_dir = Path("output/audio")
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self._check_piper()

    def _check_piper(self):
        """Verify Piper is installed and model exists"""
        try:
            result = subprocess.run(["piper", "--help"], capture_output=True, timeout=5)
            self.piper_available = result.returncode == 0
        except Exception:
            self.piper_available = False

        if self.piper_available:
            model_path = self.models_dir / f"{self.model}.onnx"
            if not model_path.exists():
                print(f"Model not found: {model_path}")
                print(f"Download from: https://huggingface.co/rhasspy/piper-voices/tree/main/{self.model}")
                self.piper_available = False

    def _split_text(self, text: str, max_chars: int = 500) -> List[str]:
        """Split text into chunks for TTS (Piper has limits)"""
        sentences = text.replace('!', '.').replace('?', '.').split('.')
        chunks = []
        current = ""

        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            if len(current) + len(sent) < max_chars:
                current += sent + ". "
            else:
                if current:
                    chunks.append(current.strip())
                current = sent + ". "
        if current:
            chunks.append(current.strip())

        return chunks

    async def generate(self, script_text: str, topic_id: str) -> List[AudioSegment]:
        """Generate audio from full script text"""
        if self.piper_available:
            return await self._generate_piper(script_text, topic_id)
        else:
            return await self._generate_fallback(script_text, topic_id)

    async def _generate_piper(self, text: str, topic_id: str) -> List[AudioSegment]:
        """Generate using Piper TTS"""
        chunks = self._split_text(text)
        segments = []

        for i, chunk in enumerate(chunks):
            output_file = self.output_dir / f"{topic_id}_part{i:02d}.wav"

            cmd = [
                "piper",
                "--model", str(self.models_dir / f"{self.model}.onnx"),
                "--output_file", str(output_file),
                "--length_scale", str(self.length_scale),
                "--noise_scale", str(self.noise_scale),
                "--sentence_silence", "0.2"
            ]

            # Adjust speed via length_scale (inverse relationship)
            # speed 1.1 ≈ length_scale 0.9
            adjusted_length = self.length_scale / self.speed
            cmd[cmd.index("--length_scale") + 1] = str(adjusted_length)

            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                stdout, stderr = await proc.communicate(input=chunk.encode())

                if proc.returncode != 0:
                    print(f"Piper error on chunk {i}: {stderr.decode()}")
                    continue

                # Get duration using ffprobe
                duration = await self._get_audio_duration(output_file)
                segments.append(AudioSegment(
                    text=chunk,
                    file_path=str(output_file),
                    duration=duration
                ))

            except Exception as e:
                print(f"Failed to generate chunk {i}: {e}")

        return segments

    async def _generate_fallback(self, text: str, topic_id: str) -> List[AudioSegment]:
        """Fallback: Use system TTS (Windows SAPI / macOS say / Linux espeak)"""
        print("Using fallback TTS (system)...")
        chunks = self._split_text(text, max_chars=1000)
        segments = []

        for i, chunk in enumerate(chunks):
            output_file = self.output_dir / f"{topic_id}_part{i:02d}.wav"

            if sys.platform == "win32":
                # Windows: Use PowerShell with SAPI
                ps_script = f'''
                Add-Type -AssemblyName System.Speech
                $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
                $synth.Rate = 1
                $synth.Volume = 100
                $synth.SetOutputToWaveFile("{output_file}")
                $synth.Speak("{chunk.replace('"', '\\"')}")
                $synth.Dispose()
                '''
                cmd = ["powershell", "-Command", ps_script]
            elif sys.platform == "darwin":
                # macOS: Use say command
                cmd = ["say", "-v", "Samantha", "-r", "200", "-o", str(output_file), chunk]
            else:
                # Linux: Use espeak-ng
                cmd = ["espeak-ng", "-v", "en+f3", "-s", "175", "-w", str(output_file), chunk]

            try:
                proc = await asyncio.create_subprocess_exec(*cmd)
                await proc.communicate()

                if output_file.exists():
                    duration = await self._get_audio_duration(output_file)
                    segments.append(AudioSegment(
                        text=chunk,
                        file_path=str(output_file),
                        duration=duration
                    ))
            except Exception as e:
                print(f"Fallback TTS failed: {e}")

        return segments

    async def _get_audio_duration(self, file_path: Path) -> float:
        """Get audio duration using ffprobe"""
        try:
            cmd = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(file_path)
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            return float(stdout.decode().strip())
        except Exception:
            return 0.0

    async def combine_segments(self, segments: List[AudioSegment], topic_id: str) -> str:
        """Combine audio segments into single file"""
        if len(segments) == 1:
            return segments[0].file_path

        output_file = self.output_dir / f"{topic_id}_combined.wav"

        # Create concat file for ffmpeg
        concat_file = self.output_dir / f"{topic_id}_concat.txt"
        with open(concat_file, 'w') as f:
            for seg in segments:
                f.write(f"file '{Path(seg.file_path).absolute()}'\n")

        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy", str(output_file)
        ]

        proc = await asyncio.create_subprocess_exec(*cmd)
        await proc.communicate()

        # Cleanup concat file
        concat_file.unlink(missing_ok=True)

        return str(output_file) if output_file.exists() else segments[0].file_path


async def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", required=True, help="Path to script JSON file")
    parser.add_argument("--topic-id", help="Topic ID (defaults to script filename)")
    args = parser.parse_args()

    script_path = Path(args.script)
    if not script_path.exists():
        print(f"Script not found: {script_path}")
        return

    with open(script_path) as f:
        script_data = json.load(f)

    topic_id = args.topic_id or script_path.stem
    full_script = script_data.get("full_script", "")

    if not full_script:
        print("No script text found")
        return

    tts = PiperTTS()
    print(f"Generating audio for: {topic_id}")
    segments = await tts.generate(full_script, topic_id)

    if segments:
        combined = await tts.combine_segments(segments, topic_id)
        total_duration = sum(s.duration for s in segments)
        print(f"✓ Audio generated: {combined}")
        print(f"  Segments: {len(segments)}")
        print(f"  Total duration: {total_duration:.1f}s")

        # Save metadata
        meta_file = Path("output/audio") / f"{topic_id}_meta.json"
        with open(meta_file, 'w') as f:
            json.dump({
                "topic_id": topic_id,
                "combined_file": combined,
                "total_duration": total_duration,
                "segments": [
                    {"text": s.text, "file": s.file_path, "duration": s.duration}
                    for s in segments
                ]
            }, f, indent=2)
    else:
        print("✗ No audio generated")


if __name__ == "__main__":
    asyncio.run(main())