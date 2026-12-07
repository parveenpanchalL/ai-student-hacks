# 🤖 AI Student Hacks - Full Automation Pipeline

**Zero-cost, faceless YouTube/Shorts automation for the "AI for Students" niche.**

Generates viral Shorts daily: researches trending AI tools → writes scripts with local LLM → creates TTS audio → assembles videos → uploads to YouTube. All free, runs on GitHub Actions.

---

## 🎯 What This Does

| Step | Tool | Cost |
|------|------|------|
| **Research** | Product Hunt, GitHub Trending, HuggingFace, Reddit, Google Trends | Free |
| **Script** | Ollama (Llama 3.1 8B) local LLM | Free (needs 8GB RAM) |
| **Voice** | Piper TTS (local, neural) | Free |
| **Video** | MoviePy + FFmpeg | Free |
| **Upload** | YouTube Data API v3 | Free (10k units/day) |
| **Schedule** | GitHub Actions | Free (2000 min/mo) |

**Total monthly cost: $0** (if you have a machine for local dev, or use GitHub Actions)

---

## 🚀 Quick Start

### 1. Prerequisites

```bash
# Windows (PowerShell)
winget install Python.Python.3.11 Git.Git FFmpeg.FFmpeg

# macOS
brew install python git ffmpeg

# Linux
sudo apt install python3 git ffmpeg
```

### 2. Install Ollama + Model

```bash
# Install Ollama
curl -fsSL https://ollama.ai/install.sh | sh

# Pull model (8GB RAM recommended)
ollama pull llama3.1:8b

# Verify
ollama run llama3.1:8b "Say hello"
```

### 3. Install Piper TTS + Voice Model

```bash
# Install Piper
pip install piper-tts

# Download voice model (en_US-lessac-medium - fast & clear)
mkdir -p ~/.local/share/piper/voices
cd ~/.local/share/piper/voices
wget https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
wget https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json
```

### 4. Clone & Setup

```bash
git clone <your-repo> ai-student-hacks
cd ai-student-hacks

# Install Python deps
pip install -r requirements.txt

# Install MoviePy system deps (Ubuntu/Debian)
sudo apt install libsm6 libxext6  # Linux only
```

### 5. YouTube API Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create project → Enable **YouTube Data API v3**
3. Create **OAuth 2.0 Client ID** → Application type: **Desktop App**
4. Download JSON → Save as `config/youtube_credentials.json`

```bash
mkdir -p config
# Place your downloaded credentials here:
# config/youtube_credentials.json
```

### 6. Test Run

```bash
# Full pipeline (research → generate → upload)
python run.py --max 1

# Research only
python run.py --research-only

# Generate only (needs research first)
python run.py --generate-only --max 2

# Skip upload (local testing)
python run.py --max 2 --skip-upload
```

---

## 📁 Project Structure

```
ai-student-hacks/
├── config/
│   ├── niche_config.yaml      # Main configuration (EDIT THIS)
│   ├── youtube_credentials.json  # Your OAuth credentials (gitignored)
│   └── youtube_token.pickle      # Auto-generated token (gitignored)
├── research/
│   ├── fetch_trending.py      # Multi-source trend fetching
│   └── score_virality.py      # Heuristic virality scoring
├── generate/
│   ├── script_writer.py       # Ollama-powered script generation
│   ├── tts_piper.py           # Local TTS with Piper
│   └── video_assembler.py     # MoviePy video composition
├── upload/
│   └── youtube_uploader.py    # YouTube Data API v3 upload
├── scheduler/
│   └── github_actions.yml     # Daily automation workflow
├── assets/
│   ├── fonts/                 # Inter font (auto-downloaded)
│   ├── music/                 # Background tracks (add your own)
│   └── templates/             # Video templates (future)
├── output/
│   ├── scripts/               # Generated scripts & topic queues
│   ├── audio/                 # TTS audio files
│   ├── video/                 # Final MP4 videos
│   └── logs/                  # Run logs
├── run.py                     # Main entry point
└── requirements.txt
```

---

## ⚙️ Configuration

Edit `config/niche_config.yaml` to customize:

```yaml
niche:
  name: "AI for Students"
  # Change sub-niche: "AI for Coders", "AI for Researchers", etc.

pillars:  # Content types & rotation weights
  - id: "tool_demo"      # 30% - "This AI reads PDFs in seconds"
  - id: "comparison"     # 25% - "Perplexity vs ChatGPT"
  - id: "workflow"       # 20% - "My $0 AI study system"
  - id: "experiment"     # 15% - "I let AI take my exam"
  - id: "budget"         # 10% - "Free alternative to Notion AI"

schedule:
  shorts_per_day: 2
  longform_per_week: 3

monetization:
  enabled: true
  links:  # Add your affiliate codes
    - name: "Notion"
      url: "https://notion.so/?ref=YOUR_CODE"
      trigger_keywords: ["notion", "notes"]
```

---

## 🤖 GitHub Actions Automation (Fully Free)

### 1. Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/YOURUSER/ai-student-hacks.git
git push -u origin main
```

### 2. Add Secrets

Go to **Settings → Secrets and variables → Actions → New repository secret**:

| Secret Name | Value |
|-------------|-------|
| `YOUTUBE_CREDENTIALS_JSON` | Full content of your `config/youtube_credentials.json` |

### 3. Enable Workflow

Go to **Actions** tab → Enable workflows → The workflow runs daily at 6 AM UTC.

### 4. Manual Trigger

Go to **Actions → AI Student Hacks → Run workflow** → Choose options.

---

## 🎨 Customization Guide

### Change Niche

Edit `config/niche_config.yaml`:
- `niche.name`, `target_audience`, `tone`
- `keywords` (primary/secondary/negative)
- `pillars` (content types, hooks, weights)
- `monetization.links` (affiliate programs)

### Add New Data Source

Edit `research/fetch_trending.py`:
```python
async def fetch_your_source(self) -> List[TrendingTopic]:
    # Your fetching logic
    return topics

# Add to fetch_all():
results = await asyncio.gather(
    self.fetch_product_hunt(),
    self.fetch_github_trending(),
    self.fetch_your_source(),  # Add here
    ...
)
```

### Improve Script Quality

- Use a better local model: `ollama pull llama3.1:70b` (needs 48GB RAM)
- Or use API: Modify `ScriptWriter` to call OpenAI/Anthropic
- Edit pillar templates in `_build_prompt()`

### Better Video Assets

1. Add background music to `assets/music/` (royalty-free)
2. Implement Pexels/Pixabay API in `video_assembler.py`
3. Add screen recording automation (selenium/playwright)

---

## 📊 Monitoring & Analytics

### View Run Logs

```bash
# Local
cat output/logs/run_*.json | jq .

# GitHub Actions
# Go to Actions tab → Click run → View logs
```

### Track Performance

```bash
# Check uploaded videos
python -c "
from upload.youtube_uploader import YouTubeUploader
u = YouTubeUploader()
u.authenticate()
videos = u.list_my_videos(20)
for v in videos:
    print(v['snippet']['title'], v['id'])
"
```

---

## 🐛 Troubleshooting

| Issue | Fix |
|-------|-----|
| `ollama: command not found` | Restart terminal after install; check PATH |
| `Model not found` | Run `ollama pull llama3.1:8b` |
| `Piper model not found` | Download `.onnx` to `~/.local/share/piper/voices/` |
| `MoviePy import error` | `pip install --upgrade moviepy` + system deps |
| `YouTube upload 403` | Check OAuth consent screen published; quota not exceeded |
| `GitHub Actions timeout` | Reduce `max_videos` or optimize video rendering |
| `FFmpeg not found` | Install FFmpeg and ensure in PATH |

---

## 💡 Tips for Success

1. **Consistency > Perfection** - Post daily, improve over time
2. **Niche Down** - "AI for Biology Students" beats "AI for Students"
3. **Thumbnails Matter** - Add custom thumbnail generation later
4. **Engage** - Reply to comments, pin your own comment with links
5. **Analytics** - Check YouTube Studio weekly; double down on winners
6. **Diversify** - Cross-post to TikTok/Reels (same vertical format)

---

## 📜 License

MIT License - Use freely, modify, commercialize.

---

## 🙋 Support

- **Issues**: GitHub Issues
- **Discussions**: GitHub Discussions
- **Customization help**: Check `config/niche_config.yaml` comments

---

**Built with ❤️ for the student hustle. Now go automate!** 🚀