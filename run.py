#!/usr/bin/env python3
"""
AI Student Hacks - Main Pipeline Runner
Orchestrates the full automation pipeline: Research → Generate → Upload
"""

import json
import sys
import asyncio
import argparse
from pathlib import Path
from typing import List, Optional
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

# Import pipeline modules
from research.fetch_trending import TrendingFetcher
from research.score_virality import ViralityScorer
from generate.script_writer import ScriptWriter
from generate.tts_piper import PiperTTS
from generate.video_assembler import VideoAssembler
from upload.youtube_uploader import YouTubeUploader, upload_from_metadata


class Pipeline:
    def __init__(self, config_path: str = "config/niche_config.yaml"):
        self.config_path = config_path
        self.output_dir = Path("output")
        self.output_dir.mkdir(exist_ok=True)

    async def run_research(self) -> List[dict]:
        """Step 1: Fetch and score trending topics"""
        print("\n" + "="*60)
        print("STEP 1: RESEARCH - Fetching Trending Topics")
        print("="*60)

        fetcher = TrendingFetcher(self.config_path)
        async with fetcher:
            topics = await fetcher.fetch_all()

        if not topics:
            print("[WARN] No topics found!")
            return []

        print(f"[OK] Found {len(topics)} unique topics")

        # Score them
        print("\nScoring virality...")
        scorer = ViralityScorer(self.config_path)
        scored = scorer.score_queue("output/scripts/topic_queue.json")

        print(f"[OK] Scored {len(scored)} topics")
        for i, s in enumerate(scored[:5]):
            print(f"  {i+1}. [{s.virality_score:.1f}] {s.title[:60]} ({s.estimated_views})")

        return scored

    async def run_generate(self, topics: List[dict], max_scripts: int = 2) -> List[dict]:
        """Step 2: Generate scripts, audio, and videos"""
        print("\n" + "="*60)
        print("STEP 2: GENERATE - Creating Content")
        print("="*60)

        # Load full topic data for selected topics
        with open("output/scripts/scored_queue.json") as f:
            data = json.load(f)
        topic_map = {t["topic_id"]: t for t in data.get("topics", [])}

        results = []
        writer = ScriptWriter(self.config_path)
        tts = PiperTTS(self.config_path)
        assembler = VideoAssembler(self.config_path)

        for i, scored_topic in enumerate(topics[:max_scripts]):
            topic_id = scored_topic.topic_id
            print(f"\n--- Generating video {i+1}/{min(max_scripts, len(topics))}: {topic_id} ---")

            # Get full topic data
            topic = topic_map.get(topic_id)
            if not topic:
                print(f"  [WARN] Topic data not found for {topic_id}")
                continue

            # Generate script
            print("  [SCRIPT] Writing script...")
            script = await writer.generate_script(topic)

            # Save script
            script_file = self.output_dir / "scripts" / f"{topic_id}.json"
            script_file.parent.mkdir(parents=True, exist_ok=True)
            with open(script_file, 'w') as f:
                json.dump({
                    "topic_id": script.topic_id,
                    "title": script.title,
                    "pillar": script.pillar,
                    "hook": script.hook,
                    "segments": script.segments,
                    "full_script": script.full_script,
                    "word_count": script.word_count,
                    "estimated_duration": script.estimated_duration,
                    "cta": script.cta,
                    "hashtags": script.hashtags,
                    "description": script.description,
                    "affiliate_links": script.affiliate_links
                }, f, indent=2)

            print(f"  [OK] Script: {script.word_count} words, ~{script.estimated_duration:.1f}s")

            # Generate audio
            print("  [AUDIO] Generating audio...")
            segments = await tts.generate(script.full_script, topic_id)
            if not segments:
                print("  [FAIL] Audio generation failed")
                continue

            combined_audio = await tts.combine_segments(segments, topic_id)
            total_duration = sum(s.duration for s in segments)
            print(f"  [OK] Audio: {total_duration:.1f}s total")

            # Assemble video
            print("  [VIDEO] Assembling video...")
            video_file = await assembler.assemble(
                {
                    "topic_id": script.topic_id,
                    "title": script.title,
                    "pillar": script.pillar,
                    "hook": script.hook,
                    "segments": script.segments,
                    "full_script": script.full_script,
                    "cta": script.cta,
                    "hashtags": script.hashtags,
                    "description": script.description,
                    "affiliate_links": script.affiliate_links,
                    "estimated_duration": script.estimated_duration
                },
                combined_audio,
                topic_id
            )

            if video_file:
                print(f"  [OK] Video: {video_file}")
                results.append({
                    "topic_id": topic_id,
                    "title": script.title,
                    "script_file": str(script_file),
                    "audio_file": combined_audio,
                    "video_file": video_file,
                    "duration": total_duration,
                    "pillar": script.pillar
                })
            else:
                print("  [FAIL] Video assembly failed")

        return results

    async def run_upload(self, generated: List[dict], privacy: str = "public") -> List[dict]:
        """Step 3: Upload to YouTube"""
        print("\n" + "="*60)
        print("[UPLOAD] STEP 3: UPLOAD - Publishing to YouTube")
        print("="*60)

        uploader = YouTubeUploader(self.config_path)
        if not uploader.authenticate():
            print("[FAIL] YouTube authentication failed")
            return []

        results = []
        for item in generated:
            print(f"\n--- Uploading: {item['title'][:50]} ---")

            script_file = item["script_file"]
            video_file = item["video_file"]

            result = await upload_from_metadata(script_file, video_file)

            if result.status == "success":
                print(f"  [OK] Uploaded: {result.url}")
                item["youtube_id"] = result.video_id
                item["youtube_url"] = result.url
                item["upload_status"] = "success"
            else:
                print(f"  [FAIL] Failed: {result.error}")
                item["upload_status"] = "failed"
                item["error"] = result.error

            results.append(item)

        return results

    async def run_full(self, max_videos: int = 2, skip_upload: bool = False, privacy: str = "public"):
        """Run the complete pipeline"""
        print("\n" + "[AI] AI STUDENT HACKS - AUTOMATION PIPELINE")
        print(f"[DATE] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"[TARGET] Target: {max_videos} videos | Upload: {'No' if skip_upload else 'Yes'}")

        # Step 1: Research
        scored_topics = await self.run_research()
        if not scored_topics:
            print("[STOP] Pipeline stopped: No topics found")
            return

        # Step 2: Generate
        generated = await self.run_generate(scored_topics, max_videos)
        if not generated:
            print("[STOP] Pipeline stopped: No videos generated")
            return

        # Step 3: Upload (optional)
        if not skip_upload:
            uploaded = await self.run_upload(generated, privacy)
        else:
            uploaded = generated
            for item in uploaded:
                item["upload_status"] = "skipped"

        # Summary
        self._print_summary(uploaded)

        # Save run log
        log_file = self.output_dir / "logs" / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, 'w') as f:
            json.dump({
                "timestamp": datetime.now().isoformat(),
                "max_videos": max_videos,
                "skip_upload": skip_upload,
                "topics_researched": len(scored_topics),
                "videos_generated": len(generated),
                "videos_uploaded": len([u for u in uploaded if u.get("upload_status") == "success"]),
                "results": uploaded
            }, f, indent=2)

        print(f"\n📄 Run log saved: {log_file}")

    def _print_summary(self, results: List[dict]):
        print("\n" + "="*60)
        print("[SUMMARY] PIPELINE SUMMARY")
        print("="*60)

        success = [r for r in results if r.get("upload_status") == "success"]
        failed = [r for r in results if r.get("upload_status") == "failed"]
        skipped = [r for r in results if r.get("upload_status") == "skipped"]

        print(f"[OK] Generated: {len(results)}")
        print(f"[UPLOAD] Uploaded: {len(success)}")
        if failed:
            print(f"[STOP] Failed: {len(failed)}")
        if skipped:
            print(f"[SKIP] Skipped: {len(skipped)}")

        print("\n[VIDEO] Videos:")
        for r in results:
            status = r.get("upload_status", "unknown")
            icon = "[OK]" if status == "success" else "[STOP]" if status == "failed" else "[SKIP]"
            url = r.get("youtube_url", r.get("video_file", "N/A"))
            print(f"  {icon} {r['title'][:50]} ({r.get('pillar', '?')})")
            if status == "success":
                print(f"      → {url}")


async def main():
    parser = argparse.ArgumentParser(description="AI Student Hacks Automation Pipeline")
    parser.add_argument("--max", type=int, default=2, help="Max videos to generate")
    parser.add_argument("--skip-upload", action="store_true", help="Skip YouTube upload")
    parser.add_argument("--private", action="store_true", help="Upload as private")
    parser.add_argument("--research-only", action="store_true", help="Only run research step")
    parser.add_argument("--generate-only", action="store_true", help="Only run generation (needs scored_queue.json)")
    parser.add_argument("--upload-only", action="store_true", help="Only upload existing videos")
    parser.add_argument("--config", default="config/niche_config.yaml", help="Config file path")

    args = parser.parse_args()

    pipeline = Pipeline(args.config)

    if args.research_only:
        await pipeline.run_research()
    elif args.generate_only:
        # Load scored topics
        with open("output/scripts/scored_queue.json") as f:
            data = json.load(f)
        from research.score_virality import ScoredTopic
        topics = [ScoredTopic(**t) for t in data.get("topics", [])]
        await pipeline.run_generate(topics, args.max)
    elif args.upload_only:
        # Find generated videos
        video_dir = Path("output/video")
        scripts_dir = Path("output/scripts")
        generated = []
        for script_file in scripts_dir.glob("*.json"):
            topic_id = script_file.stem
            video_file = video_dir / f"{topic_id}.mp4"
            if video_file.exists():
                generated.append({
                    "topic_id": topic_id,
                    "script_file": str(script_file),
                    "video_file": str(video_file),
                    "title": topic_id
                })
        await pipeline.run_upload(generated, "private" if args.private else "public")
    else:
        await pipeline.run_full(
            max_videos=args.max,
            skip_upload=args.skip_upload,
            privacy="private" if args.private else "public"
        )


if __name__ == "__main__":
    asyncio.run(main())