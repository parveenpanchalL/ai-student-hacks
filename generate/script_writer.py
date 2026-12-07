#!/usr/bin/env python3
"""
Script Writer - Generates video scripts using local LLM (Ollama)
Supports multiple pillar templates for variety
"""

import json
import sys
import asyncio
import re
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
import subprocess

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import yaml
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyyaml"])
    import yaml


@dataclass
class Script:
    topic_id: str
    title: str
    pillar: str
    hook: str
    segments: List[Dict[str, str]]
    full_script: str
    word_count: int
    estimated_duration: float
    cta: str
    hashtags: List[str]
    description: str
    affiliate_links: List[Dict[str, str]]


class ScriptWriter:
    def __init__(self, config_path: str = "config/niche_config.yaml"):
        with open(config_path) as f:
            self.config = yaml.safe_load(f)

        self.ollama_model = "llama3.1:8b"  # Fast, good quality
        self.pillars = {p["id"]: p for p in self.config["pillars"]}
        self.platforms = self.config["platforms"]
        self.monetization = self.config.get("monetization", {})

        # Verify Ollama is available
        self._check_ollama()

    def _check_ollama(self):
        try:
            result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=5)
            if self.ollama_model not in result.stdout:
                print(f"Warning: Model {self.ollama_model} not found. Run: ollama pull {self.ollama_model}")
        except Exception:
            print("Warning: Ollama not found. Install from https://ollama.ai")

    def _build_prompt(self, topic: Dict[str, Any], pillar_id: str) -> str:
        pillar = self.pillars[pillar_id]
        platform = "youtube_shorts"  # Default to shorts
        max_duration = self.platforms[platform]["max_duration"]
        max_words = int(max_duration * 2.5)  # ~150 wpm speaking rate

        title = topic.get("title", "")
        desc = topic.get("description", "")
        source = topic.get("source", "")

        # Pillar-specific instructions
        pillar_instructions = {
            "tool_demo": """
STRUCTURE: Hook (0-3s) → Problem (3-8s) → Tool Reveal (8-15s) → Live Demo (15-40s) → Results (40-50s) → CTA (50-60s)
STYLE: Fast-paced, screen-record focused, show don't just tell
KEY PHRASES: "Watch this", "Here's the result", "No signup required"
            """,
            "comparison": """
STRUCTURE: Hook (0-3s) → Contenders Intro (3-10s) → Criteria (10-15s) → Rapid Fire Comparison (15-45s) → Winner (45-55s) → CTA (55-60s)
STYLE: Objective, data-driven, quick cuts between tools
KEY PHRASES: "Round 1", "The winner", "But there's a catch"
            """,
            "workflow": """
STRUCTURE: Hook (0-3s) → Before/After (3-8s) → Step 1 (8-18s) → Step 2 (18-30s) → Step 3 (30-42s) → Full System View (42-52s) → CTA (52-60s)
STYLE: Systematic, replicable, "steal this system"
KEY PHRASES: "Step 1", "Here's my exact setup", "Link in description"
            """,
            "experiment": """
STRUCTURE: Hook (0-3s) → Hypothesis (3-8s) → Setup (8-15s) → The Test (15-40s) → Results Reveal (40-50s) → Verdict (50-55s) → CTA (55-60s)
STYLE: Story-driven, suspense, authentic reaction
KEY PHRASES: "I didn't expect this", "The result shocked me", "Here's what happened"
            """,
            "budget": """
STRUCTURE: Hook (0-3s) → Expensive Tool Problem (3-10s) → Free Alternative Reveal (10-20s) → Feature Match (20-40s) → Trade-offs (40-50s) → CTA (50-60s)
STYLE: Money-saving hero, transparent about limitations
KEY PHRASES: "Save $20/month", "90% of features free", "The only catch"
            """
        }

        instruction = pillar_instructions.get(pillar_id, pillar_instructions["tool_demo"])

        # Affiliate link insertion guidance
        affiliate_guidance = ""
        if self.monetization.get("enabled"):
            links = self.monetization.get("links", [])
            if links:
                affiliate_guidance = f"""
AFFILIATE INTEGRATION: Naturally mention these if relevant (don't force):
{json.dumps(links, indent=2)}
Only include 1-2 max. Format: "I use [Tool] - link in description"
"""

        prompt = f"""You are a viral Shorts/Reels scriptwriter for "AI Student Hacks" - a channel helping students study smarter with AI.

TOPIC: "{title}"
SOURCE: {source}
CONTEXT: {desc[:300]}

PILLAR: {pillar_id.upper()} - {pillar['name']}
{instruction}

CONSTRAINTS:
- Target duration: {max_duration} seconds ({max_words} words max)
- Platform: {platform} (vertical, fast retention)
- Tone: {self.config['niche']['tone']}
- Audience: {self.config['niche']['target_audience']}
- NO fluff, NO "in this video", NO "subscribe now"
- Every sentence must earn its keep
- Include visual cues [BRACKETED] for editor
{affiliate_guidance}

OUTPUT FORMAT (JSON only):
{{
  "hook": "First 3 seconds - visual + audio",
  "segments": [
    {{"visual": "[Screen: Tool homepage]", "audio": "Spoken narration"}},
    {{"visual": "[Demo: Upload PDF]", "audio": "Watch it summarize instantly"}}
  ],
  "cta": "Final call to action",
  "hashtags": ["#AItools", "#StudentLife", "#StudyHacks"],
  "description": "SEO-optimized description (2-3 lines)",
  "affiliate_mentions": [{{"tool": "Notion", "context": "for organizing notes"}}]
}}

Generate the script NOW:"""

        return prompt

    async def generate_script(self, topic: Dict[str, Any], pillar_id: Optional[str] = None) -> Script:
        # Auto-select best pillar if not specified
        if not pillar_id:
            pillar_id = self._select_pillar(topic)

        prompt = self._build_prompt(topic, pillar_id)

        # Call Ollama
        try:
            result = subprocess.run(
                ["ollama", "run", self.ollama_model, prompt],
                capture_output=True,
                text=True,
                timeout=120
            )

            if result.returncode != 0:
                raise Exception(f"Ollama error: {result.stderr}")

            # Extract JSON from response
            response = result.stdout.strip()
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if not json_match:
                raise Exception("No JSON found in response")

            script_data = json.loads(json_match.group())

            # Build full script
            segments = script_data.get("segments", [])
            full_script = script_data.get("hook", "") + " "
            for seg in segments:
                full_script += seg.get("audio", "") + " "
            full_script += script_data.get("cta", "")

            word_count = len(full_script.split())
            estimated_duration = word_count / 2.5  # seconds at 150 wpm

            # Validate against quality gates
            gates = self.config.get("quality_gates", {})
            if word_count < gates.get("min_script_words", 150):
                print(f"Warning: Script too short ({word_count} words)")
            if word_count > gates.get("max_script_words", 1200):
                print(f"Warning: Script too long ({word_count} words)")

            # Check banned phrases
            banned = gates.get("banned_phrases", [])
            for phrase in banned:
                if phrase.lower() in full_script.lower():
                    print(f"Warning: Banned phrase detected: '{phrase}'")

            return Script(
                topic_id=topic.get("id", ""),
                title=topic.get("title", ""),
                pillar=pillar_id,
                hook=script_data.get("hook", ""),
                segments=segments,
                full_script=full_script.strip(),
                word_count=word_count,
                estimated_duration=round(estimated_duration, 1),
                cta=script_data.get("cta", ""),
                hashtags=script_data.get("hashtags", []),
                description=script_data.get("description", ""),
                affiliate_links=script_data.get("affiliate_mentions", [])
            )

        except Exception as e:
            print(f"Script generation failed: {e}")
            return self._fallback_script(topic, pillar_id)

    def _select_pillar(self, topic: Dict[str, Any]) -> str:
        """Select best pillar based on topic content"""
        title = topic.get("title", "").lower()
        desc = topic.get("description", "").lower()
        text = f"{title} {desc}"

        # Keyword mapping to pillars
        pillar_signals = {
            "tool_demo": ["tool", "app", "site", "website", "extension", "plugin", "launcher"],
            "comparison": ["vs", "versus", "compare", "alternative", "better", "best", "top"],
            "workflow": ["system", "workflow", "process", "method", "routine", "setup", "stack"],
            "experiment": ["test", "try", "experiment", "challenge", "let ai", "i used", "happened"],
            "budget": ["free", "alternative", "cheap", "budget", "save money", "$0", "instead of"]
        }

        scores = {}
        for pillar, keywords in pillar_signals.items():
            scores[pillar] = sum(1 for kw in keywords if kw in text)

        return max(scores, key=scores.get) if max(scores.values()) > 0 else "tool_demo"

    def _fallback_script(self, topic: Dict[str, Any], pillar_id: str) -> Script:
        """Template-based fallback when LLM fails"""
        title = topic.get("title", "AI Tool for Students")
        pillar = self.pillars[pillar_id]

        templates = {
            "tool_demo": {
                "hook": f"Stop doing {title.lower()} manually! [STOP]",
                "segments": [
                    {"visual": "[Screen: Problem - slow manual way]", "audio": "Most students waste hours reading long PDFs and taking notes by hand. It is exhausting and slow."},
                    {"visual": "[Screen: Tool reveal]", "audio": f"But {title} changes everything. This free AI tool reads any document in seconds and gives you the key points."},
                    {"visual": "[Demo: Tool in action]", "audio": "Watch - upload your PDF, click summarize, and boom. You get a perfect summary with citations. Seconds not hours."},
                    {"visual": "[Screen: Features]", "audio": "It handles 100-page papers. It cites sources. It works on mobile. And it is completely free with no signup required."},
                    {"visual": "[Screen: Result]", "audio": "I used this for my biology textbook and cut my study time in half. My grades actually went up."}
                ],
                "cta": "Try it yourself - link in bio!"
            },
            "comparison": {
                "hook": f"{title} - which one actually works?",
                "segments": [
                    {"visual": "[Split screen: Tool A vs Tool B]", "audio": "I tested both so you don't have to. Both claim to be the best AI for students."},
                    {"visual": "[Speed test]", "audio": "Speed test: Tool A processes a 50-page PDF in 3 seconds. Tool B takes 12 seconds. Tool A wins."},
                    {"visual": "[Quality test]", "audio": "Quality test: Tool B gives better citations and fewer hallucinations. But Tool A is good enough for most use cases."},
                    {"visual": "[Price comparison]", "audio": "Here is the kicker. Tool A is completely free. Tool B costs twenty dollars a month after the trial."},
                    {"visual": "[Verdict]", "audio": "My verdict: Start with Tool A. Upgrade only if you need the extra citation accuracy."}
                ],
                "cta": "My pick in the comments!"
            }
        }

        t = templates.get(pillar_id, templates["tool_demo"])
        full_script = t["hook"] + " " + " ".join(s["audio"] for s in t["segments"]) + " " + t["cta"]

        return Script(
            topic_id=topic.get("id", ""),
            title=title,
            pillar=pillar_id,
            hook=t["hook"],
            segments=t["segments"],
            full_script=full_script,
            word_count=len(full_script.split()),
            estimated_duration=len(full_script.split()) / 2.5,
            cta=t["cta"],
            hashtags=["#AItools", "#StudentHacks", "#StudySmart"],
            description=f"Discover {title} - the AI tool every student needs.",
            affiliate_links=[]
        )

    async def process_queue(self, queue_file: str = "output/scripts/scored_queue.json", max_scripts: int = 5):
        """Generate scripts for top-scored topics"""
        with open(queue_file) as f:
            data = json.load(f)

        topics = data.get("topics", [])[:max_scripts]
        scripts = []

        for topic in topics:
            print(f"Generating script for: {topic['title'][:60]}...")
            script = await self.generate_script(topic)
            scripts.append(script)

            # Save individual script
            script_file = Path("output/scripts") / f"{script.topic_id}.json"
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

        print(f"\nGenerated {len(scripts)} scripts in output/scripts/")
        return scripts


async def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", default="output/scripts/scored_queue.json")
    parser.add_argument("--max", type=int, default=3, help="Max scripts to generate")
    parser.add_argument("--topic-id", help="Generate for specific topic ID")
    args = parser.parse_args()

    writer = ScriptWriter()
    await writer.process_queue(args.queue, args.max)


if __name__ == "__main__":
    asyncio.run(main())