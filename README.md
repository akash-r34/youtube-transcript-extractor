# YouTube Channel Transcript Extractor

Downloads transcripts (captions) from every video on a YouTube channel and saves them as text files. No account, no API key needed.

---

## Step 1 — Install Python

You need Python 3.9 or newer.

- **Check if you already have it:** open Terminal and type `python3 --version`
- **If not installed:** download from https://www.python.org/downloads/ and install it

---

## Step 2 — Download this project

Put the `yt_transcripts.py` and `requirements.txt` files in a folder on your computer.

---

## Step 3 — Open Terminal in that folder

**Mac:** right-click the folder in Finder → "New Terminal at Folder"  
**Windows:** open the folder, click the address bar, type `cmd`, press Enter

---

## Step 4 — Set up (one time only)

Run these two commands, one at a time:

```
python3 -m venv .venv
```

**Mac:**
```
.venv/bin/pip install -r requirements.txt
```

**Windows:**
```
.venv\Scripts\pip install -r requirements.txt
```

---

## Step 5 — Run it

**Mac:**
```
.venv/bin/python yt_transcripts.py https://www.youtube.com/@ChannelName
```

**Windows:**
```
.venv\Scripts\python yt_transcripts.py https://www.youtube.com/@ChannelName
```

Replace `https://www.youtube.com/@ChannelName` with the actual channel URL.

---

## What happens

- A `transcripts/` folder is created in the same directory
- Each video gets its own `.txt` file
- You'll see live progress in the terminal, e.g.:
  ```
  [1/143] Saved: "How to start dropshipping" (abc123) [en]
  [2/143] Skipped (no transcript): "Intro video" (xyz789)
  ```
- A `transcript_log.csv` file is saved listing every video and its status

**It's safe to stop and restart** — already-downloaded transcripts are skipped automatically.

---

## How long does it take?

About **1.5 seconds per video** (to avoid getting blocked by YouTube).  
A 100-video channel takes ~2-3 minutes. A 500-video channel takes ~12-15 minutes.

---

## Common issues

**"No videos found"** — double-check the channel URL is correct and the channel is public.

**Some videos say "no transcript"** — those videos have captions turned off by the channel owner. Nothing you can do.

**Script stops mid-way** — just run the same command again. It will skip already-downloaded files and pick up where it left off.
