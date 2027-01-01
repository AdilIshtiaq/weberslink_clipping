# Script to video

Makes a vertical video from a text script: voiceover, footage and captions. It is a
command-line tool for now.

1. Put your script in `videos/script.txt`, one scene per line. Start a line with
   English `[search words]` to choose its footage (needed for Urdu lines).
2. Optional: add a free `PEXELS_API_KEY` to `.env` for stock footage, or put your
   own clips and pictures in `videos/media/` and add `--media videos/media`.
3. Run it:

```bash
docker compose run --rm --no-deps -v ./backend/scripts:/app/scripts -v ./videos:/app/videos backend uv run --no-sync --with edge-tts python scripts/script_to_video.py videos/script.txt -o videos/video.mp4
```

English lines use an English voice and Urdu lines a Pakistani Urdu voice. Use
`--voice` to pick another, and `--music` to add a background track.

## Things to know

- The voice uses Microsoft Edge's read-aloud service through `edge-tts`. It is free
  and needs no key, but it is unofficial: your script is sent to Microsoft, it can
  stop working, and commercial use rights are unclear. Use a paid speech service
  before selling videos.
- Check the Pexels licence, and only use music you are allowed to use.
- Captions are timed by phrase length, so they can drift slightly from the voice.
