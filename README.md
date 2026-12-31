# WhatsApp Group Recap

Turn a WhatsApp exported `.zip` chat into a vertical (`1080×1920`) animated **Wrapped** video (`recap.mp4`) with stats, awards, custom member avatars, themed backgrounds, and looping background audio. Everything runs locally—nothing is uploaded to a server.

## Features

- **Local chat parsing**: Reads the `.txt` chat log inside a WhatsApp export `.zip`, handling 12/24-hour timestamps, DMY/MDY date formats, edited/deleted messages, system notices, and iOS/Android media markers.
- **Stats & fun awards**: Computes total messages, words, busiest month/day/hour/weekday, top word, top emoji, and playful member awards (*Most Chatative Member*, *The Speedrunner*, *The Emoji Addict*, *The Media Dealer*, *The One-Word Wonder*, *The NPC*), plus a "game your group would be" card.
- **Avatar support**: Uses optional images in `pics/` matched to each member's display name, falling back to initials.
- **Headless video rendering**: Renders animated HTML/CSS cards at `30 fps` (`3.5s` per card) via Playwright + Chromium and encodes `recap.mp4` with a looped, fade-out audio track via `ffmpeg`.

## Requirements

- **Python** with `playwright`
- **Chromium** (installed via Playwright)
- **`ffmpeg`** available on your `PATH`
- **`font.ttf`** placed next to `recap.py`
- **`track.mp3`** placed next to `recap.py`

## Project Layout

```text
whatsapp-group-recap/
├── recap.py
├── font.ttf          # Required
├── track.mp3         # Required
└── pics/             # Optional avatars
    └── <Name>.jpg    # Also supports .jpeg and .png
