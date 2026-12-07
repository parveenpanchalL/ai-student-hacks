# Background Music

Place royalty-free music files here for video background audio.

## Recommended Sources (Free)

| Site | License | Notes |
|------|---------|-------|
| [Pixabay Music](https://pixabay.com/music/) | Free for commercial use | Search "lofi", "upbeat", "corporate" |
| [YouTube Audio Library](https://studio.youtube.com/channel/UC/music) | Free with attribution | Requires YouTube account |
| [Free Music Archive](https://freemusicarchive.org/) | Various CC licenses | Check each track |
| [Incompetech](https://incompetech.filmmusic.io/) | CC BY 4.0 | Kevin MacLeod's library |
| [Streamsbeats](https://streamsbeats.com/) | Free for creators | Harris Heller's lofi beats |

## Usage

1. Download `.mp3` or `.wav` files
2. Place in this folder (`assets/music/`)
3. The video assembler will randomly pick one per video
4. Volume is controlled in `config/niche_config.yaml`:

```yaml
video:
  background_music:
    enabled: true
    volume: 0.15  # 15% volume (subtle)
    genre: "lofi_upbeat"
```

## Recommended Tracks for "AI Student Hacks"

- Lo-fi hip hop beats (study vibe)
- Upbeat corporate/tech background
- Minimal electronic ambient
- 60-120 BPM, no vocals

## Naming

Name files descriptively:
- `lofi_study_beat_1.mp3`
- `upbeat_tech_corporate.mp3`
- `ambient_minimal_focus.wav`

The system picks randomly, so variety helps!