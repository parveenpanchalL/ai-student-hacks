#!/usr/bin/env python3
"""
Virality Scorer - Ranks topics by predicted performance
Uses heuristics + historical data (when available)
"""

import json
import sys
from pathlib import Path
from typing import List, Dict, Any
from dataclasses import dataclass
import re

sys.path.insert(0, str(Path(__file__).parent.parent))


@dataclass
class ScoredTopic:
    topic_id: str
    title: str
    source: str
    base_score: float
    virality_score: float
    confidence: float
    pillar_match: str
    estimated_views: str
    reasoning: List[str]


class ViralityScorer:
    def __init__(self, config_path: str = "config/niche_config.yaml"):
        import yaml
        with open(config_path) as f:
            self.config = yaml.safe_load(f)
        self.pillars = {p["id"]: p for p in self.config["pillars"]}

    def score_topic(self, topic: Dict[str, Any]) -> ScoredTopic:
        title = topic.get("title", "")
        desc = topic.get("description", "")
        source = topic.get("source", "")
        base_score = topic.get("score", 0)

        reasoning = []
        virality_score = base_score
        confidence = 0.5

        # 1. Source credibility boost
        source_weights = {
            "product_hunt": 1.3,      # Real products launching
            "github_trending": 1.2,   # Dev interest = early adopters
            "huggingface": 1.1,       # Technical but niche
            "reddit_ArtificialIntelligence": 1.15,
            "reddit_StudentAids": 1.4,  # Direct audience match
            "reddit_college": 1.3,
            "google_trends": 1.5,     # Proven search interest
        }
        weight = source_weights.get(source, 1.0)
        virality_score *= weight
        if weight > 1.1:
            reasoning.append(f"Strong source: {source} (x{weight})")

        # 2. Title pattern analysis
        title_lower = title.lower()

        # High-performing patterns
        patterns = [
            (r'\b(free|zero cost|\$0)\b', 2.5, "Free tool mention"),
            (r'\b(student|college|exam|essay|homework)\b', 2.0, "Student keyword"),
            (r'\b(ai|chatgpt|claude|perplexity|notion)\b', 1.5, "Known tool mention"),
            (r'\b(hack|trick|secret|hidden|nobody knows)\b', 2.0, "Curiosity gap"),
            (r'\d+\s*(tools?|apps?|sites?|minutes?|seconds?)', 1.5, "Specific number"),
            (r'\b(vs|versus|alternative|replace|killed)\b', 1.8, "Comparison frame"),
            (r'\b(stop|don\'t|never|avoid|mistake)\b', 1.5, "Negative framing"),
            (r'\b(how i|my |i used|i tried|experiment)\b', 1.8, "Personal story"),
        ]

        for pattern, boost, reason in patterns:
            if re.search(pattern, title_lower):
                virality_score += boost
                reasoning.append(reason)

        # 3. Pillar matching
        best_pillar = None
        best_pillar_score = 0
        for pillar_id, pillar in self.pillars.items():
            pillar_score = 0
            for hook in pillar.get("hooks", []):
                hook_words = set(re.findall(r'\b\w+\b', hook.lower()))
                title_words = set(re.findall(r'\b\w+\b', title_lower))
                overlap = len(hook_words & title_words)
                pillar_score += overlap * 0.5
            if pillar_score > best_pillar_score:
                best_pillar_score = pillar_score
                best_pillar = pillar_id

        if best_pillar:
            virality_score += best_pillar_score
            reasoning.append(f"Matches pillar: {best_pillar} (+{best_pillar_score:.1f})")

        # 4. Description quality
        if len(desc) > 100:
            virality_score += 1
            reasoning.append("Detailed description")
        if any(kw in desc.lower() for kw in ["tutorial", "demo", "walkthrough", "step by step"]):
            virality_score += 1.5
            reasoning.append("Actionable content signal")

        # 5. Novelty check (simplified)
        novelty_keywords = ["new", "just launched", "recently", "update", "version", "beta", "alpha"]
        if any(kw in title_lower or kw in desc.lower() for kw in novelty_keywords):
            virality_score += 1.5
            reasoning.append("Novelty signal")

        # 6. Confidence calculation
        confidence = min(0.9, 0.3 + len(reasoning) * 0.1 + (base_score / 20))

        # 7. Estimated views tier
        if virality_score >= 20:
            est_views = "100K-1M+"
        elif virality_score >= 15:
            est_views = "50K-100K"
        elif virality_score >= 10:
            est_views = "10K-50K"
        elif virality_score >= 7:
            est_views = "5K-10K"
        else:
            est_views = "<5K"

        return ScoredTopic(
            topic_id=topic.get("id", ""),
            title=title,
            source=source,
            base_score=base_score,
            virality_score=round(virality_score, 1),
            confidence=round(confidence, 2),
            pillar_match=best_pillar or "unknown",
            estimated_views=est_views,
            reasoning=reasoning
        )

    def score_queue(self, queue_file: str = "output/scripts/topic_queue.json") -> List[ScoredTopic]:
        with open(queue_file) as f:
            data = json.load(f)

        topics = data.get("topics", [])
        scored = [self.score_topic(t) for t in topics]
        scored.sort(key=lambda s: s.virality_score, reverse=True)

        # Save scored queue
        output = {
            "scored_at": __import__('datetime').datetime.now().isoformat(),
            "topics": [
                {
                    "topic_id": s.topic_id,
                    "title": s.title,
                    "source": s.source,
                    "base_score": s.base_score,
                    "virality_score": s.virality_score,
                    "confidence": s.confidence,
                    "pillar_match": s.pillar_match,
                    "estimated_views": s.estimated_views,
                    "reasoning": s.reasoning
                }
                for s in scored
            ]
        }

        scored_file = Path(queue_file).parent / "scored_queue.json"
        with open(scored_file, 'w') as f:
            json.dump(output, f, indent=2)

        print(f"Scored {len(scored)} topics, saved to {scored_file}")
        return scored


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", default="output/scripts/topic_queue.json")
    parser.add_argument("--top", type=int, default=10, help="Show top N")
    args = parser.parse_args()

    scorer = ViralityScorer()
    scored = scorer.score_queue(args.queue)

    print(f"\nTop {args.top} Viral Topics:")
    print("=" * 80)
    for i, s in enumerate(scored[:args.top]):
        print(f"\n{i+1}. [{s.virality_score:.1f}] {s.title}")
        print(f"   Source: {s.source} | Pillar: {s.pillar_match} | Est. Views: {s.estimated_views}")
        print(f"   Confidence: {s.confidence:.0%}")
        print(f"   Why: {', '.join(s.reasoning)}")


if __name__ == "__main__":
    main()