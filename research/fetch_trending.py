#!/usr/bin/env python3
"""
Trending Topic Fetcher for AI Student Hacks
Fetches viral topics from multiple free sources
"""

import asyncio
import aiohttp
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
import hashlib
import re

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import yaml
except ImportError:
    print("Installing pyyaml...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyyaml"])
    import yaml


@dataclass
class TrendingTopic:
    id: str
    title: str
    description: str
    source: str
    url: str
    score: float
    keywords: List[str]
    published_at: str
    raw_data: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class TrendingFetcher:
    def __init__(self, config_path: str = "config/niche_config.yaml"):
        self.config = self._load_config(config_path)
        self.keywords = self.config["keywords"]["primary"] + self.config["keywords"]["secondary"]
        self.negative_keywords = self.config["keywords"]["negative"]
        self.session: Optional[aiohttp.ClientSession] = None

    def _load_config(self, path: str) -> Dict:
        with open(path, 'r') as f:
            return yaml.safe_load(f)

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def _score_topic(self, title: str, description: str) -> float:
        """Heuristic virality score based on keywords, novelty, utility"""
        text = f"{title} {description}".lower()
        score = 0.0

        # Keyword matches
        for kw in self.keywords:
            if kw.lower() in text:
                score += 2.0

        # Negative keywords
        for nk in self.negative_keywords:
            if nk.lower() in text:
                score -= 5.0

        # Viral signals
        viral_patterns = [
            (r'\b(free|zero cost|no money)\b', 3),
            (r'\b(best|top|ultimate|complete)\b', 2),
            (r'\b(hack|trick|secret|hidden)\b', 3),
            (r'\b(student|college|university|exam|essay)\b', 2),
            (r'\b(ai|artificial intelligence|chatgpt|claude|perplexity)\b', 2),
            (r'\d+\s*(tools?|apps?|sites?|ways?)', 2),
            (r'\b(save|hours?|time|fast|quick|instant)\b', 2),
            (r'\b(vs|versus|comparison|alternative)\b', 1.5),
        ]
        for pattern, weight in viral_patterns:
            if re.search(pattern, text):
                score += weight

        # Length penalty (too long = clickbait)
        if len(title) > 100:
            score -= 1

        return max(0, score)

    def _deduplicate(self, topics: List[TrendingTopic]) -> List[TrendingTopic]:
        """Remove duplicates by title similarity"""
        seen = set()
        unique = []
        for topic in topics:
            # Normalize title for comparison
            norm = re.sub(r'[^a-z0-9]', '', topic.title.lower())
            if norm not in seen:
                seen.add(norm)
                unique.append(topic)
        return unique

    async def fetch_product_hunt(self) -> List[TrendingTopic]:
        """Fetch latest AI tools from Product Hunt"""
        topics = []
        try:
            # Product Hunt GraphQL API (public, no key needed for basic queries)
            query = """
            {
              posts(first: 20, order: VOTES, topic: "artificial-intelligence") {
                edges {
                  node {
                    name
                    tagline
                    description
                    url
                    votesCount
                    createdAt
                    topics { edges { node { name } } }
                  }
                }
              }
            }
            """
            async with self.session.post(
                "https://api.producthunt.com/v2/api/graphql",
                json={"query": query},
                headers={"Content-Type": "application/json"}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    for edge in data.get("data", {}).get("posts", {}).get("edges", []):
                        node = edge["node"]
                        title = node["name"]
                        desc = node.get("tagline", "") + " " + node.get("description", "")
                        score = node.get("votesCount", 0) / 100  # Normalize
                        topic = TrendingTopic(
                            id=f"ph_{hashlib.md5(title.encode()).hexdigest()[:8]}",
                            title=title,
                            description=desc[:500],
                            source="product_hunt",
                            url=node["url"],
                            score=score + self._score_topic(title, desc),
                            keywords=[t["node"]["name"] for t in node.get("topics", {}).get("edges", [])],
                            published_at=node["createdAt"],
                            raw_data=node
                        )
                        topics.append(topic)
        except Exception as e:
            print(f"[Product Hunt] Error: {e}")
        return topics

    async def fetch_github_trending(self) -> List[TrendingTopic]:
        """Fetch trending AI repos from GitHub Search API"""
        topics = []
        try:
            async with self.session.get(
                "https://api.github.com/search/repositories",
                params={
                    "q": "ai student OR study OR productivity in:name,description",
                    "sort": "stars",
                    "order": "desc",
                    "per_page": 15,
                },
                headers={"User-Agent": "AIStudentHacks/1.0", "Accept": "application/vnd.github+json"},
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    for repo in data.get("items", []):
                        title = repo.get("name", "Unknown")
                        description = repo.get("description") or ""
                        stars = repo.get("stargazers_count", 0)
                        topic = TrendingTopic(
                            id=f"gh_{hashlib.md5(title.encode()).hexdigest()[:8]}",
                            title=f"{title}: {description[:80]}" if description else title,
                            description=description,
                            source="github_trending",
                            url=repo.get("html_url", ""),
                            score=min(stars / 500, 10) + self._score_topic(title, description),
                            keywords=["open-source", "github", "python"],
                            published_at=repo.get("updated_at", datetime.now().isoformat()),
                            raw_data=repo
                        )
                        topics.append(topic)
        except Exception as e:
            print(f"[GitHub Trending] Error: {e}")
        return topics

    async def fetch_huggingface_trending(self) -> List[TrendingTopic]:
        """Fetch trending models from HuggingFace"""
        topics = []
        try:
            async with self.session.get(
                "https://huggingface.co/api/models",
                params={"sort": "likes7d", "direction": "-1", "limit": 15}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    for model in data:
                        title = model.get("id", model.get("modelId", "")).split("/")[-1]
                        if not title:
                            continue
                        tags = model.get("tags", [])
                        desc = model.get("description", "") or ", ".join(tags[:5])
                        downloads = model.get("downloads", 0)
                        likes = model.get("likes", 0)
                        topic = TrendingTopic(
                            id=f"hf_{hashlib.md5(title.encode()).hexdigest()[:8]}",
                            title=f"New Trending AI Model: {title}",
                            description=str(desc)[:500],
                            source="huggingface",
                            url=f"https://huggingface.co/{model.get('id', model.get('modelId', ''))}",
                            score=min((downloads + likes * 10) / 10000, 10) + self._score_topic(title, str(desc)),
                            keywords=["model", "huggingface", "local-llm"] + tags[:5],
                            published_at=datetime.now().isoformat(),
                            raw_data=model
                        )
                        topics.append(topic)
        except Exception as e:
            print(f"[HuggingFace] Error: {e}")
        return topics

    async def fetch_hacker_news(self) -> List[TrendingTopic]:
        """Fetch AI & student productivity stories from Hacker News Algolia API"""
        topics = []
        try:
            async with self.session.get(
                "https://hn.algolia.com/api/v1/search",
                params={"tags": "story", "query": "AI tool student study", "hitsPerPage": 15}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    for hit in data.get("hits", []):
                        title = hit.get("title") or ""
                        if not title:
                            continue
                        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}"
                        points = hit.get("points") or 0
                        topic = TrendingTopic(
                            id=f"hn_{hit.get('objectID', hashlib.md5(title.encode()).hexdigest()[:8])}",
                            title=title,
                            description=title,
                            source="hacker_news",
                            url=url,
                            score=min(points / 50, 10) + self._score_topic(title, ""),
                            keywords=["hacker-news", "ai", "tools"],
                            published_at=hit.get("created_at", datetime.now().isoformat()),
                            raw_data=hit
                        )
                        topics.append(topic)
        except Exception as e:
            print(f"[Hacker News] Error: {e}")
        return topics

    async def fetch_reddit(self) -> List[TrendingTopic]:
        """Fetch hot posts from relevant subreddits"""
        topics = []
        subreddits = [
            "ArtificialIntelligence", "MachineLearning", "LocalLLaMA",
            "ChatGPT", "StudentAids", "college", "ProductivityApps"
        ]
        try:
            for sub in subreddits:
                async with self.session.get(
                    f"https://www.reddit.com/r/{sub}/hot.json",
                    params={"limit": 10, "t": "day"},
                    headers={"User-Agent": "AIStudentHacks/1.0"}
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        for post in data.get("data", {}).get("children", []):
                            p = post["data"]
                            title = p.get("title", "")
                            # Filter for student/AI relevance
                            text = f"{title} {p.get('selftext', '')}".lower()
                            if any(kw in text for kw in ["student", "study", "homework", "essay", "exam", "ai tool", "chatgpt", "productivity"]):
                                score = p.get("score", 0) / 100
                                topic = TrendingTopic(
                                    id=f"rd_{p.get('id', '')}",
                                    title=title,
                                    description=p.get("selftext", "")[:500],
                                    source=f"reddit_{sub}",
                                    url=f"https://reddit.com{p.get('permalink', '')}",
                                    score=score + self._score_topic(title, p.get("selftext", "")),
                                    keywords=[sub.lower()],
                                    published_at=datetime.fromtimestamp(p.get("created_utc", 0)).isoformat(),
                                    raw_data=p
                                )
                                topics.append(topic)
        except Exception as e:
            print(f"[Reddit] Error: {e}")
        return topics

    async def fetch_google_trends(self) -> List[TrendingTopic]:
        """Fetch trending searches via pytrends (if available)"""
        topics = []
        try:
            # Try to import pytrends
            from pytrends.request import TrendReq
            pytrends = TrendReq(hl='en-US', tz=360)

            # Get trending searches
            trending = pytrends.trending_searches(pn='united_states')
            for _, row in trending.head(20).iterrows():
                term = row[0]
                text = term.lower()
                if any(kw in text for kw in ["ai", "student", "study", "homework", "chatgpt", "tool"]):
                    topic = TrendingTopic(
                        id=f"gt_{hashlib.md5(term.encode()).hexdigest()[:8]}",
                        title=f"Trending: {term}",
                        description=f"Google Trends shows rising interest in '{term}'",
                        source="google_trends",
                        url=f"https://trends.google.com/trends/explore?q={term}",
                        score=self._score_topic(term, ""),
                        keywords=["trending", "google"],
                        published_at=datetime.now().isoformat(),
                        raw_data={"term": term}
                    )
                    topics.append(topic)
        except ImportError:
            print("[Google Trends] pytrends not installed, skipping")
        except Exception as e:
            print(f"[Google Trends] Error: {e}")
        return topics

    async def fetch_all(self) -> List[TrendingTopic]:
        """Fetch from all sources in parallel"""
        print("Fetching trending topics from all sources...")
        results = await asyncio.gather(
            self.fetch_product_hunt(),
            self.fetch_github_trending(),
            self.fetch_huggingface_trending(),
            self.fetch_hacker_news(),
            self.fetch_reddit(),
            self.fetch_google_trends(),
            return_exceptions=True
        )

        all_topics = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"Source {i} failed: {result}")
            elif isinstance(result, list):
                all_topics.extend(result)
                print(f"  Source {i}: {len(result)} topics")

        # Deduplicate and sort by score
        unique = self._deduplicate(all_topics)
        unique.sort(key=lambda t: t.score, reverse=True)

        print(f"Total unique topics: {len(unique)}")
        return unique[:50]  # Top 50


async def main():
    fetcher = TrendingFetcher()
    async with fetcher:
        topics = await fetcher.fetch_all()

        # Save to topic queue
        output_dir = Path("output/scripts")
        output_dir.mkdir(parents=True, exist_ok=True)

        queue_file = output_dir / "topic_queue.json"
        queue_data = {
            "generated_at": datetime.now().isoformat(),
            "topics": [t.to_dict() for t in topics]
        }

        with open(queue_file, 'w') as f:
            json.dump(queue_data, f, indent=2)

        print(f"\nSaved {len(topics)} topics to {queue_file}")
        print("\nTop 10 topics:")
        for i, topic in enumerate(topics[:10]):
            print(f"  {i+1}. [{topic.score:.1f}] {topic.title[:80]} ({topic.source})")


if __name__ == "__main__":
    asyncio.run(main())