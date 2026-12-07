#!/usr/bin/env python3
"""
Video Assembler - Creates faceless videos using MoviePy + FFmpeg
Combines screen recordings, stock footage, captions, and audio
"""

import json
import sys
import asyncio
import random
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import yaml
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyyaml"])
    import yaml

try:
    from moviepy import (
        AudioFileClip,
        ColorClip,
        CompositeAudioClip,
        CompositeVideoClip,
        TextClip,
        VideoClip,
        concatenate_audioclips,
        vfx,
    )
    MOVIEPY_AVAILABLE = True
except ImportError:
    MOVIEPY_AVAILABLE = False
    print("MoviePy not installed. Run: pip install moviepy")


@dataclass
class VideoSegment:
    visual: str
    audio: str
    duration: float
    clip: Any = None


class VideoAssembler:
    def __init__(self, config_path: str = "config/niche_config.yaml"):
        with open(config_path) as f:
            self.config = yaml.safe_load(f)

        self.video_config = self.config.get("video", {})
        self.platforms = self.config.get("platforms", {})
        self.quality_gates = self.config.get("quality_gates", {})

        # Directories
        self.assets_dir = Path("assets")
        self.templates_dir = self.assets_dir / "templates"
        self.music_dir = self.assets_dir / "music"
        self.fonts_dir = self.assets_dir / "fonts"
        self.output_dir = Path("output/video")
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Default platform (shorts)
        self.platform = "youtube_shorts"
        self.specs = self.platforms.get(self.platform, {})
        self.width = self.specs.get("resolution", "1080x1920").split("x")[0]
        self.height = self.specs.get("resolution", "1080x1920").split("x")[1]
        self.fps = self.specs.get("fps", 30)

        # Ensure fonts exist
        self._ensure_fonts()

    def _ensure_fonts(self):
        """Download Inter font if not present"""
        self.fonts_dir.mkdir(parents=True, exist_ok=True)
        font_file = self.fonts_dir / "Inter-Bold.ttf"
        if not font_file.exists():
            try:
                import urllib.request
                # Use a reliable mirror for Inter font
                url = "https://github.com/rsms/inter/releases/download/v4.0/Inter-4.0.zip"
                # Actually, let's use a direct TTF from a reliable CDN
                url = "https://cdn.jsdelivr.net/gh/rsms/inter@4.0/docs/font-files/Inter-Bold.ttf"
                urllib.request.urlretrieve(url, font_file)
                print(f"Downloaded font to {font_file}")
            except Exception as e:
                print(f"Could not download font: {e}")
                # Fallback: try to use system font
                import os
                if os.name == 'nt':  # Windows
                    system_fonts = [
                        "C:/Windows/Fonts/segoeui.ttf",
                        "C:/Windows/Fonts/arial.ttf",
                        "C:/Windows/Fonts/calibri.ttf"
                    ]
                    for sf in system_fonts:
                        if os.path.exists(sf):
                            import shutil
                            shutil.copy2(sf, font_file)
                            print(f"Copied system font: {sf}")
                            break

    def _get_random_music(self) -> Optional[str]:
        """Get a random background music track"""
        if not self.video_config.get("background_music", {}).get("enabled", True):
            return None

        music_files = list(self.music_dir.glob("*.mp3")) + list(self.music_dir.glob("*.wav"))
        if music_files:
            return str(random.choice(music_files))
        return None

    @staticmethod
    def _hex_to_rgb(hex_color: str) -> tuple:
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

    def _create_caption_clip(self, text: str, duration: float, style: Dict = None) -> Any:
        """Create animated caption clip"""
        if not MOVIEPY_AVAILABLE:
            return None

        style = style or self.video_config.get("caption_style", {})

        # Create text clip
        txt_clip = TextClip(
            text=text,
            font_size=style.get("font_size", 72),
            color=style.get("color", "#FFFFFF"),
            font=str(self.fonts_dir / "Inter-Bold.ttf"),
            stroke_color=style.get("stroke_color", "#000000"),
            stroke_width=style.get("stroke_width", 3),
            method='caption',
            size=(int(int(self.width) * 0.9), None)
        ).with_duration(duration)

        # Position
        pos = style.get("position", "bottom_center")
        if pos == "bottom_center":
            txt_clip = txt_clip.with_position(("center", int(int(self.height) * 0.75)))
        elif pos == "center":
            txt_clip = txt_clip.with_position("center")

        # Add entrance fade-in animation
        txt_clip = txt_clip.with_effects([vfx.FadeIn(min(0.3, duration / 2))])

        return txt_clip

    def _create_background(self, duration: float, color: str = "#0f0f0f") -> Any:
        """Create solid color background"""
        if not MOVIEPY_AVAILABLE:
            return None
        return ColorClip(size=(int(self.width), int(self.height)), color=self._hex_to_rgb(color), duration=duration)

    def _create_gradient_background(self, duration: float, colors: List[str] = None) -> Any:
        """Create animated gradient background"""
        if not MOVIEPY_AVAILABLE:
            return None

        import numpy as np
        colors = colors or ["#1a1a2e", "#16213e", "#0f3460"]
        rgb_colors = [np.array(self._hex_to_rgb(c), dtype=np.float32) for c in colors]
        h, w = int(self.height), int(self.width)
        ratios = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]

        def make_frame(t):
            cycle = (t * 0.1) % 1.0
            idx1 = int(cycle * (len(rgb_colors) - 1))
            idx2 = min(idx1 + 1, len(rgb_colors) - 1)
            c1, c2 = rgb_colors[idx1], rgb_colors[idx2]
            col = (c1 * (1.0 - ratios) + c2 * ratios).astype(np.uint8)
            return np.broadcast_to(col, (h, w, 3)).copy()

        return VideoClip(make_frame, duration=duration).with_fps(self.fps)

    def _get_stock_footage(self, keyword: str, duration: float) -> Any:
        """Get stock footage clip (placeholder - implement Pexels/Pixabay API)"""
        # For now, return a color clip with keyword text
        # TODO: Integrate with Pexels/Pixabay API
        if not MOVIEPY_AVAILABLE:
            return None

        clip = ColorClip(
            size=(int(self.width), int(self.height)),
            color=self._hex_to_rgb("#1a1a2e"),
            duration=duration
        )

        # Add keyword as overlay
        txt = TextClip(
            text=f"[B-roll: {keyword}]",
            font_size=48,
            color="#FFFFFF",
            font=str(self.fonts_dir / "Inter-Bold.ttf")
        ).with_duration(duration).with_position("center")

        return CompositeVideoClip([clip, txt])

    def _create_screen_recording_placeholder(self, visual_cue: str, duration: float) -> Any:
        """Create placeholder for screen recording"""
        if not MOVIEPY_AVAILABLE:
            return None

        # Parse visual cue for tool name
        tool_name = "AI Tool"
        if "tool" in visual_cue.lower():
            import re
            match = re.search(r'\[screen:\s*([^\]]+)\]', visual_cue, re.IGNORECASE)
            if match:
                tool_name = match.group(1).strip()

        clip = ColorClip(
            size=(int(self.width), int(self.height)),
            color=self._hex_to_rgb("#0d1117"),
            duration=duration
        )

        # Add device frame simulation
        txt = TextClip(
            text=f"{tool_name} Demo",
            font_size=64,
            color="#58a6ff",
            font=str(self.fonts_dir / "Inter-Bold.ttf")
        ).with_duration(duration).with_position(("center", int(int(self.height) * 0.3)))

        sub_txt = TextClip(
            text="[Insert actual screen recording here]",
            font_size=36,
            color="#8b949e",
            font=str(self.fonts_dir / "Inter-Bold.ttf")
        ).with_duration(duration).with_position(("center", int(int(self.height) * 0.5)))

        return CompositeVideoClip([clip, txt, sub_txt])

    async def assemble(self, script_data: Dict, audio_file: str, topic_id: str) -> str:
        """Assemble final video from script and audio"""
        if not MOVIEPY_AVAILABLE:
            print("MoviePy not available, creating placeholder")
            return await self._create_placeholder_video(script_data, audio_file, topic_id)

        print(f"Assembling video for {topic_id}...")

        # Load audio to get total duration
        audio_clip = AudioFileClip(audio_file)
        total_duration = audio_clip.duration

        # Parse segments from script
        segments_data = script_data.get("segments", [])
        hook_text = script_data.get("hook", "")
        cta_text = script_data.get("cta", "")

        # Build timeline
        clips = []
        current_time = 0

        # Background
        bg_type = self.video_config.get("thumbnail", {}).get("background", "gradient")
        if bg_type == "gradient":
            background = self._create_gradient_background(total_duration)
        else:
            background = self._create_background(total_duration)

        clips.append(background)

        # Music
        music_file = self._get_random_music()
        music_clip = None
        if music_file:
            music_clip = AudioFileClip(music_file).with_volume_scaled(
                self.video_config.get("background_music", {}).get("volume", 0.15)
            )
            # Loop music if needed
            if music_clip.duration < total_duration:
                loops = int(total_duration / music_clip.duration) + 1
                music_clip = concatenate_audioclips([music_clip] * loops).subclipped(0, total_duration)
            else:
                music_clip = music_clip.subclipped(0, total_duration)

        # Hook segment (first 3 seconds)
        if hook_text:
            hook_duration = min(3, total_duration * 0.1)
            hook_visual = self._create_hook_visual(hook_text, hook_duration)
            if hook_visual:
                hook_visual = hook_visual.with_start(0).with_duration(hook_duration)
                clips.append(hook_visual)
            current_time = hook_duration

        # Process script segments
        for i, seg in enumerate(segments_data):
            visual_cue = seg.get("visual", "")
            audio_text = seg.get("audio", "")

            # Estimate segment duration proportionally
            seg_duration = self._estimate_segment_duration(audio_text, total_duration, len(segments_data))

            # Create visual for this segment
            visual_clip = self._create_segment_visual(visual_cue, seg_duration, i)
            if visual_clip:
                visual_clip = visual_clip.with_start(current_time).with_duration(seg_duration)
                clips.append(visual_clip)

            # Create caption
            if audio_text:
                caption = self._create_caption_clip(audio_text, seg_duration)
                if caption:
                    caption = caption.with_start(current_time).with_duration(seg_duration)
                    clips.append(caption)

            current_time += seg_duration

        # CTA segment
        if cta_text and current_time < total_duration:
            cta_duration = total_duration - current_time
            cta_visual = self._create_cta_visual(cta_text, cta_duration)
            if cta_visual:
                cta_visual = cta_visual.with_start(current_time).with_duration(cta_duration)
                clips.append(cta_visual)

        # Composite video
        final_video = CompositeVideoClip(clips, size=(int(self.width), int(self.height)))
        final_video = final_video.with_duration(total_duration).with_fps(self.fps)

        # Add audio
        audio_tracks = [audio_clip]
        if music_clip:
            audio_tracks.append(music_clip)
        final_audio = CompositeAudioClip(audio_tracks)
        final_video = final_video.with_audio(final_audio)

        # Export
        output_file = self.output_dir / f"{topic_id}.mp4"
        print(f"Rendering to {output_file}...")

        final_video.write_videofile(
            str(output_file),
            fps=self.fps,
            codec='libx264',
            audio_codec='aac',
            threads=4,
            preset='medium',
            bitrate='5000k'
        )

        # Cleanup
        audio_clip.close()
        if music_clip:
            music_clip.close()
        final_video.close()

        print(f"[OK] Video created: {output_file}")
        return str(output_file)

    def _create_hook_visual(self, text: str, duration: float) -> Any:
        """Create hook visual (big text + animation)"""
        if not MOVIEPY_AVAILABLE:
            return None

        # Main hook text
        main_txt = TextClip(
            text=text,
            font_size=80,
            color="#FFFFFF",
            font=str(self.fonts_dir / "Inter-Bold.ttf"),
            stroke_color="#000000",
            stroke_width=4,
            method='caption',
            size=(int(int(self.width) * 0.85), None)
        ).with_duration(duration).with_position("center")

        try:
            import numpy as np
            main_txt = main_txt.resized(lambda t: 1 + 0.03 * np.sin(t * 8))
        except:
            pass

        return main_txt

    def _create_segment_visual(self, visual_cue: str, duration: float, index: int) -> Any:
        """Create visual for a script segment"""
        visual_lower = visual_cue.lower()

        if "screen" in visual_cue.lower() or "demo" in visual_cue.lower():
            return self._create_screen_recording_placeholder(visual_cue, duration)
        elif "split" in visual_lower or "vs" in visual_lower or "comparison" in visual_lower:
            return self._create_comparison_visual(visual_cue, duration)
        elif "b-roll" in visual_lower or "stock" in visual_lower:
            keyword = visual_cue.split(":")[-1].strip(" []")
            return self._get_stock_footage(keyword, duration)
        else:
            # Default: gradient background with subtle animation
            return self._create_gradient_background(duration)

    def _create_comparison_visual(self, visual_cue: str, duration: float) -> Any:
        """Create split-screen comparison visual"""
        if not MOVIEPY_AVAILABLE:
            return None

        # Extract tool names if possible
        tools = ["Tool A", "Tool B"]
        import re
        matches = re.findall(r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)', visual_cue)
        if len(matches) >= 2:
            tools = matches[:2]

        w, h = int(self.width), int(self.height)

        # Left panel
        left = ColorClip(size=(w//2, h), color=self._hex_to_rgb("#1a1a2e"), duration=duration)
        left_txt = TextClip(text=tools[0], font_size=56, color="#58a6ff",
                           font=str(self.fonts_dir / "Inter-Bold.ttf"))\
            .with_duration(duration).with_position(("center", h//3))

        # Right panel
        right = ColorClip(size=(w//2, h), color=self._hex_to_rgb("#1a1a2e"), duration=duration)
        right = right.with_position((w//2, 0))
        right_txt = TextClip(text=tools[1], font_size=56, color="#f78166",
                            font=str(self.fonts_dir / "Inter-Bold.ttf"))\
            .with_duration(duration).with_position((w//2 + w//4, h//3))

        # Divider line
        divider = ColorClip(size=(4, h), color=self._hex_to_rgb("#ffffff"), duration=duration)
        divider = divider.with_position((w//2 - 2, 0))

        return CompositeVideoClip([left, left_txt, right, right_txt, divider])

    def _create_cta_visual(self, text: str, duration: float) -> Any:
        """Create CTA visual"""
        if not MOVIEPY_AVAILABLE:
            return None

        bg = self._create_gradient_background(duration, ["#1a1a2e", "#0f3460", "#16213e"])

        cta_txt = TextClip(
            text=text,
            font_size=64,
            color="#FFFFFF",
            font=str(self.fonts_dir / "Inter-Bold.ttf"),
            stroke_color="#000000",
            stroke_width=3,
            method='caption',
            size=(int(int(self.width) * 0.8), None)
        ).with_duration(duration).with_position("center")

        # Follow text
        follow_txt = TextClip(
            text="Follow for more AI study hacks!",
            font_size=40,
            color="#58a6ff",
            font=str(self.fonts_dir / "Inter-Bold.ttf")
        ).with_duration(duration).with_position(("center", int(int(self.height) * 0.65)))

        return CompositeVideoClip([bg, cta_txt, follow_txt])

    def _estimate_segment_duration(self, text: str, total_duration: float, num_segments: int) -> float:
        """Estimate duration for a segment based on word count"""
        words = len(text.split())
        # ~2.5 words per second speaking rate
        estimated = words / 2.5
        # Clamp to reasonable range
        min_dur = total_duration * 0.05
        max_dur = total_duration * 0.3
        return max(min_dur, min(max_dur, estimated))

    async def _create_placeholder_video(self, script_data: Dict, audio_file: str, topic_id: str) -> str:
        """Create placeholder video using FFmpeg directly"""
        output_file = self.output_dir / f"{topic_id}.mp4"

        # Simple FFmpeg command: solid color background + audio
        # Use color filter instead of gradient (more compatible)
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", f"color=c=0x1a1a2e:size={self.width}x{self.height}:rate={self.fps}",
            "-i", audio_file,
            "-c:v", "libx264",
            "-tune", "stillimage",
            "-c:a", "aac",
            "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-shortest",
            str(output_file)
        ]

        proc = await asyncio.create_subprocess_exec(*cmd)
        await proc.communicate()

        if output_file.exists():
            print(f"[OK] Placeholder video created: {output_file}")
            return str(output_file)
        else:
            print("[FAIL] Failed to create placeholder video")
            return ""


async def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", required=True, help="Path to script JSON file")
    parser.add_argument("--audio", required=True, help="Path to audio file")
    parser.add_argument("--topic-id", help="Topic ID")
    args = parser.parse_args()

    script_path = Path(args.script)
    audio_path = Path(args.audio)

    if not script_path.exists():
        print(f"Script not found: {script_path}")
        return
    if not audio_path.exists():
        print(f"Audio not found: {audio_path}")
        return

    with open(script_path) as f:
        script_data = json.load(f)

    topic_id = args.topic_id or script_path.stem

    assembler = VideoAssembler()
    output = await assembler.assemble(script_data, str(audio_path), topic_id)

    if output:
        print(f"Success: {output}")


if __name__ == "__main__":
    asyncio.run(main())