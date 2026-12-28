# Instagram feed: images and captions (English only)

Decision: the account is **English only** (images and captions).

## The grid

Images in `cuadricula/` (1080 × 1440, 3:4: the profile grid's current shape, so nothing is cropped and the pieces line up).
They are made with `python marketing/instagram/render.py` from the captures in `marketing/dossier/capturas/`.
Each triptych is **3 separate posts**. Instagram puts the newest post top-left, so **upload each one in reverse: `_3`, then `_2`, then `_1`**.

Upload order (the first triptych uploaded ends up at the bottom):

| Order | Triptych | Files | Final position on the profile |
|---|---|---|---|
| 1st | Logo | `logo_3`, `logo_2`, `logo_1` | 4th row (bottom) |
| 2nd | The page | `app_3`, `app_2`, `app_1` | 3rd row |
| 3rd | Replay | `replay_3`, `replay_2`, `replay_1` | 2nd row |
| 4th | How it works | `pasos_3`, `pasos_2`, `pasos_1` | 1st row (top) |

The 3 posts of a triptych share the same caption. Post them one right after the other (or the grid looks broken in between). Don't pin posts: pinning moves them out of the grid.

---

## 1. Logo — `logo_*`

```
MixReplay keeps your DJ sets with their analysis. Press play and watch every mix the way you played it.

The app that records them is free, for Windows. Link in bio.

#djpractice #djset #djlife #rekordbox #mixreplay
```

## 2. The page — `app_*`

```
Upload your DJ set and watch it play: your faders, your EQ, every transition, cut and bass swap.

The page draws the controller you recorded with. It knows twelve, and you can also pick a booth with players and a mixer.

Works with specific versions of Rekordbox, Serato DJ and Mixxx. The list is on the website, link in bio.

#djpractice #rekordbox #seratodj #mixxx #ddjflx4 #bedroomdj
```

## 3. Replay — `replay_*`

```
Did that transition sound good? Listen back and look at what you did.

One waveform per deck, taller the louder you hear it. Every transition with its length and its keys. A warning when two basslines clash. And whether each fader cut landed on the beat.

Link in bio.

#djpractice #djmix #djtips #learntodj #bassswap
```

## 4. How it works — `pasos_*`

```
1. Open MixReplay next to your DJ software and record. It never writes to your library.
2. When you stop, upload the session. The analysis is already inside, and your first one is free.
3. Listen in any browser. Share the link, or make a 30 or 60 second video of the best parts.

The app is for Windows. Link in bio.

#djpractice #djtips #learntodj #djlife #rekordbox
```

## Reel — `marketing/reel/reel.mp4`

15 seconds, vertical, **no sound**: add the music in Instagram.

```
Your DJ set, with every fader move. Upload it and press play. Link in bio.

#djset #djpractice #djlife #ddjflx4 #rekordbox
```

---

### Notes

- The tracks in the images and the reel are from a real recording, so real artist and track names can be read.
- Check before posting that everything mentioned is in the version people can download (rule: only real features; no lights).
- Best time for a UK/US audience from Spain: 19:00-23:00 Spanish time.
- Hashtags: 5-8 per post, at the end of the caption or in the first comment.
