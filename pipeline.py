#!/usr/bin/env python3
"""Telugu Mythology Shorts Autopilot — oka Telugu puranika katha Short ni tayaru chesi YouTube lo post chestundi.

Steps:
  1. Agnes AI (free) text model tho Telugu script + title + visual prompts raayadam
  2. Local ga run avutunna agnes-video-generator server tho vertical video clips create cheyyadam
  3. Edge TTS (te-IN voice) tho Telugu narration + subtitles
  4. ffmpeg tho clips + voice + Telugu subtitles kalipi 1080x1920 Short
  5. YouTube Data API tho upload

Environment variables (GitHub Secrets):
  AGNES_API_KEY       - https://platform.agnes-ai.com nundi free key
  YT_CLIENT_ID        - Google Cloud OAuth client id
  YT_CLIENT_SECRET    - Google Cloud OAuth client secret
  YT_REFRESH_TOKEN    - get_refresh_token.py tho techukunnadi
Optional:
  PRIVACY             - public / unlisted / private (default: public)
  DRY_RUN             - "1" aithe video tayaru chestundi kani upload cheyyadu
  TTS_VOICE           - te-IN-MohanNeural (male) / te-IN-ShrutiNeural (female)
  AGNES_SERVER        - default http://127.0.0.1:8765
  NUM_CLIPS           - default 4 (prati clip 10 seconds)
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
STATE_FILE = ROOT / "state" / "history.json"
TOPICS_FILE = ROOT / "topics.txt"
FONT_DIR = Path(os.environ.get("FONT_DIR") or (ROOT / "fonts" if (ROOT / "fonts").is_dir() else "/usr/share/fonts/truetype/noto"))
FONT_NAME = "Noto Sans Telugu"

AGNES_CHAT_URL = os.environ.get("AGNES_CHAT_URL", "https://apihub.agnes-ai.com/v1/chat/completions")
AGNES_TEXT_MODEL = os.environ.get("AGNES_TEXT_MODEL", "agnes-3.0-flash")
AGNES_SERVER = os.environ.get("AGNES_SERVER", "http://127.0.0.1:8765").rstrip("/")
TTS_VOICE = os.environ.get("TTS_VOICE", "te-IN-MohanNeural")
NUM_CLIPS = int(os.environ.get("NUM_CLIPS", "4"))
CLIP_SECONDS = 10
MAX_SHORT_SECONDS = 58.0
W, H = 1080, 1920


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd[:3])}...\n{res.stderr[-3000:]}")
    return res.stdout


def media_duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


# ─────────────────────────────── 1. Script ───────────────────────────────

def load_history() -> list[dict]:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return []


def next_topic(history: list[dict]) -> str | None:
    """TOPIC env (manual run) > topics.txt lo inka vadani modati topic > AI choice."""
    if os.environ.get("TOPIC", "").strip():
        return os.environ["TOPIC"].strip()
    if not TOPICS_FILE.exists():
        return None
    used = {h.get("topic", "").strip() for h in history}
    for line in TOPICS_FILE.read_text(encoding="utf-8").splitlines():
        t = line.strip()
        if t and not t.startswith("#") and t not in used:
            return t
    return None


def agnes_chat(system: str, user: str) -> str:
    key = os.environ["AGNES_API_KEY"].strip()
    last_err = None
    for attempt in range(4):
        try:
            r = requests.post(
                AGNES_CHAT_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"model": AGNES_TEXT_MODEL, "temperature": 0.9, "max_tokens": 3000,
                      "messages": [{"role": "system", "content": system},
                                   {"role": "user", "content": user}]},
                timeout=180,
            )
            if r.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001
            last_err = e
            wait = 15 * (attempt + 1)
            log(f"Agnes chat retry {attempt + 1} ({e}); {wait}s wait")
            time.sleep(wait)
    raise RuntimeError(f"Agnes chat failed: {last_err}")


def llm_chat(system: str, user: str) -> str:
    """Gemini (free, Telugu lo baga raastundi) modata; pani cheyyakapothe Agnes."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        models = [m.strip() for m in os.environ.get("LLM_MODEL", "gemini-flash-latest,gemini-2.5-flash").split(",") if m.strip()]
        for model in models:
            for attempt in range(3):
                try:
                    r = requests.post(
                        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                        json={"model": model, "temperature": 0.7,
                              "messages": [{"role": "system", "content": system},
                                           {"role": "user", "content": user}]},
                        timeout=240,
                    )
                    if r.status_code == 404:
                        log(f"  model {model} not found")
                        break
                    r.raise_for_status()
                    content = r.json()["choices"][0]["message"]["content"]
                    log(f"  script model: {model}")
                    return content
                except Exception as e:  # noqa: BLE001
                    log(f"Gemini {model} retry {attempt + 1} ({str(e)[:150]})")
                    time.sleep(15 * (attempt + 1))
        log("Gemini failed -> Agnes text model")
    return agnes_chat(system, user)


def extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


SYSTEM_PROMPT = """You are a Telugu YouTube Shorts storyteller specialising in Hindu mythology
(Ramayana, Mahabharata, Bhagavatam, Puranas, temple sthala puranas). You narrate in warm, natural
spoken Telugu (Telugu script only), like a grandparent telling a story. Follow the traditional
version of each story faithfully; if versions differ, use the best-known one and do not invent
events. Be respectful to all deities, sages and traditions; no mockery, no controversy, no claims
that the story is proven history. Output ONLY valid JSON."""


def write_script(history: list[dict], topic: str | None) -> dict:
    recent = [h.get("title", "") for h in history[-40:]]
    topic_line = (f"Topic for today: {topic}" if topic else
                  "Choose yourself a lesser-known but authentic story or episode from the Ramayana, "
                  "Mahabharata, Bhagavatam or a Purana that Telugu viewers will find gripping.")
    user = f"""{topic_line}

Do NOT repeat any of these earlier videos: {json.dumps(recent, ensure_ascii=False)}

Write a YouTube Short (about 40-50 seconds when spoken). Return JSON with exactly these keys:
{{
  "topic": "short English label of the topic",
  "title": "catchy Telugu title, max 70 characters, no hashtags",
  "source": "which epic/purana the story is from, in Telugu",
  "narration": "spoken Telugu story, 100-125 words, short sentences, open with a gripping hook question, tell the episode with its key moment, end with the moral or meaning in one line and then a call to action like 'ఇలాంటి మరిన్ని పురాణ కథల కోసం సబ్‌స్క్రైబ్ చేయండి'",
  "description": "2-3 line Telugu description",
  "tags": ["8-12 tags, mix of Telugu and English, e.g. telugu mythology, puranalu, ramayanam"],
  "visual_prompts": ["exactly {NUM_CLIPS} English prompts for vertical 9:16 cinematic AI video clips that match the narration in order; style: PHOTOREALISTIC live-action cinematic shot like a big-budget Indian mythological film (not painting, not cartoon, not CGI-looking), real human actors in authentic ancient Indian costumes and jewellery, real animals, natural skin and fabric texture, real ancient stone temples, forests, rivers, palaces; one clear subject per shot with simple slow camera motion (slow push-in, gentle pan or orbit); golden-hour or dramatic natural lighting, volumetric light, 35mm lens, shallow depth of field; depict deities respectfully and traditionally (correct iconography); no text, no logos, no modern objects, no crowds of small figures"]
}}"""
    for attempt in range(3):
        raw = llm_chat(SYSTEM_PROMPT, user)
        try:
            data = extract_json(raw)
            assert data["narration"].strip() and data["title"].strip()
            prompts = [p for p in data.get("visual_prompts", []) if str(p).strip()]
            assert prompts
            while len(prompts) < NUM_CLIPS:
                prompts.append(prompts[len(prompts) % len(prompts)])
            data["visual_prompts"] = prompts[:NUM_CLIPS]
            data["topic"] = topic or data.get("topic", data["title"])
            return data
        except Exception as e:  # noqa: BLE001
            log(f"Script JSON parse failed (attempt {attempt + 1}): {e}")
    raise RuntimeError("Could not get a valid script from Agnes")


# ─────────────────────────────── 2. Video clips ───────────────────────────────

def make_clip(prompt: str, dest: Path) -> Path:
    full_prompt = prompt + ", vertical 9:16 composition, epic Indian mythology, cinematic, high detail, respectful, no text, no watermark"
    for attempt in range(3):
        r = requests.post(f"{AGNES_SERVER}/api/tasks/simple", data={
            "prompt": full_prompt, "mode": "t2v", "duration": str(CLIP_SECONDS),
            "video_width": "720", "video_height": "1280", "video_size": "720P",
        }, timeout=60)
        r.raise_for_status()
        task_id = r.json()["task_id"]
        log(f"  clip task {task_id} submitted")
        deadline = time.time() + 25 * 60
        status = {}
        while time.time() < deadline:
            time.sleep(15)
            status = requests.get(f"{AGNES_SERVER}/api/tasks/{task_id}", timeout=30).json()
            st, step = status.get("current_status"), status.get("current_step")
            if step == "done" and st == "completed":
                v = requests.get(f"{AGNES_SERVER}/api/video/{task_id}", timeout=300)
                v.raise_for_status()
                dest.write_bytes(v.content)
                log(f"  clip ready: {dest.name} ({len(v.content) // 1024} KB)")
                return dest
            if st in ("failed", "stopped", "error"):
                log(f"  clip failed: {status.get('current_message')}")
                break
        else:
            log("  clip timed out")
        time.sleep(60)  # free tier: video submit ~1/min per key
    raise RuntimeError(f"Clip generation failed for prompt: {prompt[:80]}")


# ─────────────────────────────── 3. Voice + subtitles ───────────────────────────────

CLIP_SUFFIX = (", vertical 9:16, photorealistic live-action cinematic film shot, ultra realistic, natural lighting, "
               "35mm lens, shallow depth of field, sharp focus, highly detailed textures, smooth slow camera motion, "
               "respectful traditional Indian mythology, no text, no watermark")


def submit_clip(prompt: str) -> str:
    r = requests.post(f"{AGNES_SERVER}/api/tasks/simple", data={
        "prompt": prompt + CLIP_SUFFIX, "mode": "t2v", "duration": str(CLIP_SECONDS),
        "video_width": "720", "video_height": "1280", "video_size": "720P",
    }, timeout=60)
    r.raise_for_status()
    return r.json()["task_id"]


def image_clip(prompt: str, workdir: Path, i: int) -> Path:
    """Video dorakakapothe: AI image tayaru chesi slow zoom (Ken Burns) tho 10s clip."""
    img = workdir / f"img_{i:02d}.png"
    last = None
    for attempt in range(3):
        try:
            r = requests.post(f"{AGNES_SERVER}/api/image/generate",
                              data={"prompt": prompt + CLIP_SUFFIX, "size": "768x1344"}, timeout=400)
            r.raise_for_status()
            tid = r.json()["task_id"]
            g = requests.get(f"{AGNES_SERVER}/api/image/{tid}", timeout=120)
            g.raise_for_status()
            img.write_bytes(g.content)
            break
        except Exception as e:  # noqa: BLE001
            last = e
            log(f"  image retry {attempt + 1} ({e})")
            time.sleep(30)
    else:
        raise RuntimeError(f"image failed: {last}")
    dest = workdir / f"clip_{i:02d}.mp4"
    frames = CLIP_SECONDS * 30
    zoom = "min(zoom+0.0007,1.2)" if i % 2 == 0 else "if(eq(on,1),1.2,max(zoom-0.0007,1.0))"
    run(["ffmpeg", "-y", "-loop", "1", "-i", str(img), "-vf",
         f"scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
         f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=30,format=yuv420p",
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(dest)])
    log(f"  clip {i + 1} made from AI image")
    return dest


def make_clips(prompts: list[str], workdir: Path) -> list[Path]:
    """Anni clips ni okesari submit chesi (1/min free limit), parallel ga wait chestam.
    Konni fail ayina migatha clips tho video tayaru avutundi."""
    pending: dict[int, list] = {}
    use_video = os.environ.get("VISUAL_MODE", "auto") != "images"
    wait_min = float(os.environ.get("VIDEO_WAIT_MIN", "60"))
    if use_video:
        # Agnes "long task mode" + auto fast-retry: free queue full ga unte ekkuva sepu try chestundi
        try:
            requests.post(f"{AGNES_SERVER}/api/config/long-task",
                          data={"enabled": "true", "minutes": str(max(5, min(480, int(wait_min))))}, timeout=30)
            requests.post(f"{AGNES_SERVER}/api/config/fast-retry", data={"auto": "true"}, timeout=30)
            log(f"  Agnes long-task mode on ({int(wait_min)} min)")
        except Exception as e:  # noqa: BLE001
            log(f"  long-task config failed: {e}")
    for i, p in enumerate(prompts if use_video else []):
        if i:
            time.sleep(65)
        pending[i] = [submit_clip(p), 1]
        log(f"  clip {i + 1}/{len(prompts)} submitted ({pending[i][0]})")
    done: dict[int, Path] = {}
    deadline = time.time() + wait_min * 60
    while pending and time.time() < deadline:
        time.sleep(20)
        for i, (task_id, tries) in list(pending.items()):
            try:
                st = requests.get(f"{AGNES_SERVER}/api/tasks/{task_id}", timeout=30).json()
            except Exception:  # noqa: BLE001
                continue
            status, step = st.get("current_status"), st.get("current_step")
            if step == "done" and status == "completed":
                dest = workdir / f"clip_{i:02d}.mp4"
                v = requests.get(f"{AGNES_SERVER}/api/video/{task_id}", timeout=300)
                v.raise_for_status()
                dest.write_bytes(v.content)
                done[i] = dest
                del pending[i]
                log(f"  clip {i + 1} ready ({len(v.content) // 1024} KB)")
            elif status in ("failed", "stopped", "error"):
                log(f"  clip {i + 1} failed: {st.get('current_message')}")
                if tries < 3:
                    time.sleep(65)
                    pending[i] = [submit_clip(prompts[i]), tries + 1]
                    log(f"  clip {i + 1} resubmitted (try {tries + 1})")
                else:
                    del pending[i]
    if pending:
        log(f"  {len(pending)} clip(s) not ready in time -> using AI images instead")
    for i in range(len(prompts)):
        if i not in done:
            try:
                done[i] = image_clip(prompts[i], workdir, i)
            except Exception as e:  # noqa: BLE001
                log(f"  image for clip {i + 1} failed: {e}")
    if not done:
        raise RuntimeError("No visuals could be generated")
    return [done[i] for i in sorted(done)]


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?।|])\s+", text.replace("\n", " ").strip())
    return [p.strip() for p in parts if p.strip()]


def chunk_words(sentence: str, max_words: int = 4) -> list[str]:
    words = sentence.split()
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]


async def _tts(text: str, path: Path, rate: str) -> None:
    import edge_tts
    await edge_tts.Communicate(text, TTS_VOICE, rate=rate).save(str(path))


def ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def make_voice_and_subs(narration: str, workdir: Path) -> tuple[Path, Path, float]:
    sentences = split_sentences(narration)
    rate = "+5%"
    parts, events, t = [], [], 0.0
    for i, s in enumerate(sentences):
        p = workdir / f"tts_{i:02d}.mp3"
        asyncio.run(_tts(s, p, rate))
        d = media_duration(p)
        chunks = chunk_words(s)
        total_chars = sum(len(c) for c in chunks) or 1
        ct = t
        for c in chunks:
            cd = d * len(c) / total_chars
            events.append((ct, ct + cd, c))
            ct += cd
        parts.append(p)
        t += d

    listfile = workdir / "tts_list.txt"
    listfile.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    voice = workdir / "voice.m4a"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
         "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "160k", str(voice)])
    dur = media_duration(voice)

    # Short 58s kanna ekkuva aithe audio ni speed up chesi timings ni scale chestam
    speed = 1.0
    if dur > MAX_SHORT_SECONDS:
        speed = min(dur / MAX_SHORT_SECONDS, 1.35)
        fast = workdir / "voice_fast.m4a"
        run(["ffmpeg", "-y", "-i", str(voice), "-filter:a", f"atempo={speed:.4f}",
             "-c:a", "aac", "-b:a", "160k", str(fast)])
        voice, dur = fast, media_duration(fast)
        events = [(a / speed, b / speed, c) for a, b, c in events]
        log(f"  narration sped up x{speed:.2f}")

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{FONT_NAME},92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,3,2,80,80,560,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{c.replace(chr(10), ' ')}"
             for a, b, c in events]
    subs = workdir / "subs.ass"
    subs.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    (workdir / "subs.json").write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")
    return voice, subs, dur


# ─────────────────────────────── 4. Compose ───────────────────────────────

MUSIC_EXPR = ("st(0,floor(mod(t,16)/4));"
              "st(1,if(eq(ld(0),0),146.83,if(eq(ld(0),1),130.81,if(eq(ld(0),2),116.54,130.81))));"
              "st(2,if(eq(ld(0),0),220,if(eq(ld(0),1),196,if(eq(ld(0),2),174.61,196))));"
              "st(3,0.5-0.5*cos(2*PI*mod(t,4)/4));"
              "0.05*sin(2*PI*73.42*t)+0.07*ld(3)*(sin(2*PI*ld(1)*t)+0.8*sin(2*PI*ld(2)*t))")


def make_music(seconds: float, workdir: Path) -> Path:
    """Copyright lekunda chinna tanpura-style drone + soft pad background music."""
    music = workdir / "music.m4a"
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{MUSIC_EXPR}':s=48000:d={seconds:.2f}",
         "-af", f"lowpass=f=1500,aecho=0.8:0.7:140|300:0.35|0.25,afade=t=in:d=1.5,"
                f"afade=t=out:st={max(seconds - 2.5, 0):.2f}:d=2.5",
         "-ac", "2", "-c:a", "aac", "-b:a", "128k", str(music)])
    return music


SUB_BOX_H = 420
SUB_Y = 1090  # subtitle box top (1080x1920 lo kinda madhyalo)


def find_telugu_font() -> str:
    cands = (sorted(FONT_DIR.glob("*Telugu*Bold*.ttf")) + sorted(FONT_DIR.glob("*Telugu*.ttf"))
             + sorted(Path("/usr/share/fonts").rglob("NotoSansTelugu-Bold.ttf"))
             + sorted(Path("/usr/share/fonts").rglob("*Telugu*.ttf")))
    if not cands:
        raise RuntimeError("Telugu font not found")
    return str(cands[0])


def render_sub_track(events: list, total: float, workdir: Path) -> Path:
    """Telugu subtitles ni Pillow + raqm (HarfBuzz) tho PNG ga raasi, ffconcat list istundi.
    (ffmpeg/libass Telugu aksharalanu tappuga chupistondi: ప->వ, స->న.)"""
    from PIL import Image, ImageDraw, ImageFont, features
    if not features.check("raqm"):
        log("  WARNING: Pillow raqm ledu - Telugu shaping tappu avvochu")
    font_path = find_telugu_font()
    font = ImageFont.truetype(font_path, 76, layout_engine=ImageFont.Layout.RAQM)
    log(f"  subtitle font: {font_path}")
    blank = workdir / "sub_blank.png"
    Image.new("RGBA", (W, SUB_BOX_H), (0, 0, 0, 0)).save(blank)
    entries: list[tuple[Path, float]] = []
    t = 0.0
    for k, (a, b, text) in enumerate(events):
        if a > t + 0.01:
            entries.append((blank, a - t))
        lines, cur = [], ""
        for w in str(text).split():
            trial = (cur + " " + w).strip()
            if cur and font.getlength(trial) > W - 140:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        if cur:
            lines.append(cur)
        img = Image.new("RGBA", (W, SUB_BOX_H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        lh = 106
        y0 = SUB_BOX_H / 2 - lh * (len(lines) - 1) / 2
        for j, ln in enumerate(lines):
            d.text((W / 2, y0 + j * lh), ln, font=font, fill=(255, 255, 255, 255), anchor="mm",
                   stroke_width=6, stroke_fill=(0, 0, 0, 255))
        p = workdir / f"sub_{k:03d}.png"
        img.save(p)
        entries.append((p, max(b - max(a, t), 0.04)))
        t = max(b, t)
    if not entries:
        entries.append((blank, total))
    elif total > t:
        entries.append((blank, total - t))
    lst = workdir / "subs_list.txt"
    lst.write_text("ffconcat version 1.0\n"
                   + "".join(f"file '{p.name}'\nduration {d:.3f}\n" for p, d in entries)
                   + f"file '{entries[-1][0].name}'\n", encoding="utf-8")
    return lst


def compose(clips: list[Path], voice: Path, subs: Path, dur: float, workdir: Path, out: Path) -> Path:
    norm = []
    for i, c in enumerate(clips):
        n = workdir / f"norm_{i:02d}.mp4"
        run(["ffmpeg", "-y", "-i", str(c), "-an",
             "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
                   "unsharp=5:5:0.6:5:5:0.0,eq=contrast=1.04:saturation=1.08,fps=30,setsar=1,format=yuv420p",
             "-c:v", "libx264", "-preset", "medium", "-crf", "16", str(n)])
        norm.append(n)
    listfile = workdir / "clips_list.txt"
    listfile.write_text("".join(f"file '{p.name}'\n" for p in norm), encoding="utf-8")
    visuals = workdir / "visuals.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", str(visuals)])

    total = min(dur + 0.8, 59.0)
    music = make_music(total, workdir)
    events = json.loads((subs.parent / "subs.json").read_text(encoding="utf-8"))
    sub_list = render_sub_track(events, total, workdir)
    run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(visuals), "-i", str(voice), "-i", str(music),
         "-f", "concat", "-safe", "0", "-i", str(sub_list),
         "-filter_complex",
         f"[3:v]fps=30,format=rgba[s];[0:v][s]overlay=0:{SUB_Y}:eof_action=pass:format=auto,format=yuv420p[v];"
         "[1:a]apad[vo];[2:a]volume=0.35[bg];[vo][bg]amix=inputs=2:duration=first:normalize=0[a]",
         "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-ac", "2", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)])
    return out


# ─────────────────────────────── 5. Upload ───────────────────────────────

def scheduled_publish_at() -> str | None:
    """PUBLISH_TIME_IST (e.g. 17:45) ivvi unte, ah roju ah time ki YouTube lo publish ayyela schedule."""
    hhmm = os.environ.get("PUBLISH_TIME_IST", "").strip()
    if not hhmm:
        return None
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    now = dt.datetime.now(ist)
    h, m = (int(x) for x in hhmm.split(":"))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target < now + dt.timedelta(minutes=15):
        return None
    return target.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def upload_youtube(video: Path, script: dict) -> str:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    title = script["title"].strip()[:90] + " #Shorts"
    tags = [str(t)[:30] for t in script.get("tags", [])][:15]
    src = script.get("source", "").strip()
    description = (script.get("description", "").strip() + (f"\n\nమూలం: {src}" if src else "") + "\n\n"
                   + " ".join("#" + re.sub(r"\s+", "", t) for t in tags[:5]) + " #Shorts #Telugu #TeluguMythology #Puranalu")
    body = {
        "snippet": {"title": title, "description": description[:4900], "tags": tags,
                    "categoryId": "24", "defaultLanguage": "te", "defaultAudioLanguage": "te"},
        "status": {"privacyStatus": os.environ.get("PRIVACY", "public"),
                   "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    publish_at = scheduled_publish_at()
    if publish_at and body["status"]["privacyStatus"] == "public":
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at
        log(f"  scheduled to publish at {publish_at} (UTC)")
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), mimetype="video/mp4",
                                                        chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log(f"  upload {int(status.progress() * 100)}%")
    vid = resp["id"]
    log(f"Uploaded: https://youtube.com/shorts/{vid}  (privacy: {resp['status']['privacyStatus']})")
    return vid


# ─────────────────────────────── main ───────────────────────────────

def main() -> int:
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    workdir = OUT / stamp
    workdir.mkdir(parents=True, exist_ok=True)
    history = load_history()

    log("1/5 Writing Telugu script...")
    script = write_script(history, next_topic(history))
    (workdir / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"  title: {script['title']}")

    log("2/5 Generating voice + subtitles...")
    voice, subs, dur = make_voice_and_subs(script["narration"], workdir)
    log(f"  narration {dur:.1f}s")

    log(f"3/5 Generating {NUM_CLIPS} AI video clips (takes a while)...")
    clips = make_clips(script["visual_prompts"], workdir)

    log("4/5 Composing the Short...")
    final = compose(clips, voice, subs, dur, workdir, OUT / "short.mp4")
    log(f"  final: {final} ({media_duration(final):.1f}s)")

    if os.environ.get("DRY_RUN") == "1":
        log("DRY_RUN=1 -> upload skipped")
        return 0

    log("5/5 Uploading to YouTube...")
    vid = upload_youtube(final, script)
    history.append({"date": dt.date.today().isoformat(), "topic": script["topic"],
                    "title": script["title"], "video_id": vid})
    STATE_FILE.parent.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
