# qrmzi-dl

Download an episode from qrmzi.tv (CDNPlus server) on iPhone / iPad using [a-Shell](https://apps.apple.com/app/id1473805438) — Python + ffmpeg, no other dependencies.

## Install (in a-Shell)

```sh
curl -L https://raw.githubusercontent.com/aradiyo/qrmzi-dl/main/qrmzi.py -o ~/Documents/qrmzi.py
```

Run the same command again any time to update.

## Use

```sh
python3 ~/Documents/qrmzi.py "<episode link>" [1080|720|480|360|best]
```

Without a quality it lists the available ones. Files are saved to **Files › a-Shell › Qrmzi**.
Keep a-Shell open with the screen on until it finishes — iOS pauses apps in the background.

## How it works

episode page → `anaplayer.online/albaplayer/...` → CDNPlus `embed-*.html` → unpacks the player's `p,a,c,k,e,d` script → `master.m3u8` → ffmpeg (`-c copy`) with the player's Referer/Origin.
