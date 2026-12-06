#!/usr/bin/env python3
"""
Cartoon Story Bot v2 - narrated animated story shorts, 100% free tools.

Style: round-headed cartoon characters (drawn as smooth vector art with Cairo),
painted backgrounds from your own library, camera cuts (wide / medium / close-up)
with depth-of-field blur, lip-sync, and big word-by-word captions.

Pipeline:
  Gemini (free)  -> story with narrator + dialogue, cast looks, scenes, shots
  Gemini again   -> funny / safe review, retries if weak
  edge-tts       -> narrator + character voices with word timings
  Cairo + FFmpeg -> 1080x1920 video, optional background music
  Graph API      -> Facebook Reel

Backgrounds are painted automatically for every scene (Pollinations, free).
Optional folders next to this script:
  backgrounds/   your own images, used instead when the name matches, e.g. western_street_1.jpg
  music/         optional royalty-free music (.mp3/.wav), one is picked at random
  fonts/         downloaded automatically on first run

Run:
  python cartoon_bot.py --offline   # test render, built-in story, robot voices, no keys needed
  DRY_RUN=1 python cartoon_bot.py   # make a real video but don't publish
  python cartoon_bot.py             # make + publish
"""
import asyncio
import glob
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import cairo
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

# ----------------------------------------------------------------- settings
W, H, FPS, SR = 1080, 1920, 30, 24000
HERE = Path(__file__).resolve().parent
LANGUAGE = os.getenv("LANGUAGE", "english").lower()  # english | sinhala
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or ""  # empty = pick a working model automatically
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "")
FB_TOKEN = os.getenv("FB_PAGE_TOKEN", "")
GRAPH_VERSION = os.getenv("GRAPH_VERSION") or "v27.0"
TG_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.getenv("TELEGRAM_CHAT_ID", "")
POLLINATIONS_TOKEN = os.getenv("POLLINATIONS_TOKEN", "")  # optional, free at auth.pollinations.ai
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()  # Cloudflare Workers AI (free daily allowance)
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
MIN_SCORE = int(os.getenv("MIN_FUNNY_SCORE") or "7")  # empty GitHub variable = default
MUSIC_VOLUME = float(os.getenv("MUSIC_VOLUME") or "0.10")
DRY_RUN = os.getenv("DRY_RUN", "0") == "1"
CAPTION_Y = 0.70      # captions' height on screen (0 = top, 1 = bottom); a Page's plug-in may change it
NIGHT_DIM = None  # pages may set e.g. 0.35: characters darken and turn moon-blue in night scenes
RUN_EXIT = None  # pages may set True: a "run" leaves the picture (all runners the same way) and the runner stays
#                  away until they speak or act again (default None = the short dash toward the others)
GROUP_FACE = None  # pages may set a tuple of actions (e.g. ("pull",)): group_dir() says which way they all face
CAST_OVERLAY = None  # pages may set a function(ctx, t, view) drawn over the whole cast (a rope they all hold)
HOOK_CARD_AT = 1.5  # with INSERT_PANEL: a picture card on the very first line comes after this many seconds
INSERT_PANEL = None  # pages may set (top, height) as shares of H: a cutaway picture becomes a framed panel above
#                      the characters, who stay on screen (default None = the picture fills the screen)
HOOK_IN_VIDEO = None  # None = Toon Twist: hook on the cover only; True = also big on screen for the first 2.5 s
MAX_CAST = 3          # characters in one video (3 keeps stories easy to follow)
BEAT_GAPS = None      # None = the format's default silences between lines; a Page's plug-in may set its own
OFFLINE = "--offline" in sys.argv
OUT_DIR = Path(os.getenv("OUT_DIR", HERE / "output"))
BG_DIR, MUSIC_DIR, FONT_DIR = HERE / "backgrounds", HERE / "music", HERE / "fonts"
MIN_LEN, MAX_LEN = 12, 30  # seconds: short reels get watched to the end, which is what Facebook rewards
# Characters on a skeleton rig (toon_rig.py + rml_character.py next to this file): blended poses, 9 mouth shapes,
# glove hands. "off" (or a missing file) draws them the classic way.
TOON_RIG = (os.getenv("TOON_RIG") or "on").strip().lower() not in ("off", "0", "false", "classic")
# Measured from the big cartoon explainer channels: fast, steady narration (~3.7 words/s) with almost no gaps,
# loud and even sound (-14 LUFS), a camera that keeps pushing in, glides on small reframes and kicks on impacts.
LOUDNESS = -14.0  # LUFS
VOICE_RATE, LAST_LINE_RATE = 20, 8  # % faster than the voice's normal speed (never above +35 %)
LIGHTS = ("day", "golden", "night")
BG_STYLE = "toon3d_v2"  # crisp 3D-world backgrounds live in backgrounds/toon3d_v2/ (v1 came out foggy)

if LANGUAGE not in ("english", "sinhala"):
    sys.exit("LANGUAGE must be 'english' or 'sinhala'")

VOICES = {
    "english": {"narrator": "en-US-AndrewNeural",
                "male": ["en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-EricNeural"],
                "female": ["en-US-JennyNeural", "en-US-AriaNeural", "en-US-MichelleNeural"]},
    "sinhala": {"narrator": "si-LK-SameeraNeural",
                "male": ["si-LK-SameeraNeural"], "female": ["si-LK-ThiliniNeural"]},
}
EMOTIONS = ["neutral", "happy", "angry", "sad", "shocked", "smug", "nervous", "crying"]
HATS = ["cowboy", "cap", "tophat", "beanie", "crown", "helmet", "pirate", "chef", "wizard", "headband", "none"]
HAIRS = ["none", "short", "long", "bun"]
BUILDS = {"average": {"leg": 300, "wide": 1.0}, "tall": {"leg": 365, "wide": 0.9},
          "short": {"leg": 225, "wide": 1.05}, "round": {"leg": 265, "wide": 1.4},
          "kid": {"leg": 190, "wide": 0.85}}
SHOTS = ["wide", "far", "full", "medium", "closeup", "extreme_closeup", "low_angle", "over_shoulder", "dutch"]
ACTIONS = ["idle", "walk", "run", "jump", "fall", "point", "shrug", "facepalm", "tremble", "dizzy", "celebrate",
           "hug", "arrive"]
ACTIONS = ACTIONS + [a for a in ("sit", "sit_desk") if a not in ACTIONS]
PERSISTENT = ("fall", "dizzy", "hug", "sit", "sit_desk")  # actions that last until the character does something else
BLUR_FOR = {"far": 1.0, "wide": 1.5, "full": 2.5, "medium": 4, "dutch": 4, "low_angle": 4,
            "over_shoulder": 5, "closeup": 7, "extreme_closeup": 10}
BG_W, BG_H = int(W * 1.3), int(H * 1.15)  # background is bigger than the frame for parallax
# Toon Twist staging, measured from the big channels: characters stand IN the place (feet in the mid-ground),
# the place stays sharp in wide and full shots, and blur is kept for close, intimate shots.
STAGE_FEET, STAGE_SCALE = 0.63, 0.38  # world floor line (share of H) and character scale: 13 % of H tall
STAGE_ZOOM = {"far": 1.0, "wide": 1.45, "full": 2.7, "dutch": 3.0, "low_angle": 4.2, "medium": 6.0,
              "over_shoulder": 5.5, "closeup": 8.5, "extreme_closeup": 13.0}
BLUR_STAGE = {"far": 0, "wide": 0, "full": 0, "dutch": 1.0, "low_angle": 0.8, "medium": 1.2,
              "over_shoulder": 2.2, "closeup": 2.0, "extreme_closeup": 3.0}
OUTLINE = (0.15, 0.15, 0.21)

THEMES = ["a wild west duel", "a job interview", "a first day at school", "a cooking contest",
          "a bank robbery that goes wrong", "a superhero with a useless power", "a pirate captain",
          "a king and his advisor", "a gym trainer", "a detective solving a tiny mystery",
          "a fortune teller", "a space mission", "a restaurant waiter", "a magician's show",
          "a zombie who is too polite", "a village chief", "a doctor's appointment",
          "a talent show", "a lazy knight", "a treasure map", "a medieval castle siege",
          "ancient Egyptian pyramid builders", "a Viking voyage", "a Roman gladiator",
          "a samurai's training", "a caveman inventing something", "a haunted house tour",
          "an alien visiting Earth", "a robot learning to be human", "a time traveller",
          "a dragon and a knight", "a wizard school exam", "a spy mission", "a museum night guard",
          "a scientist's experiment", "an airplane pilot", "a deep sea diver", "a lighthouse keeper",
          "a mountain climber", "a jungle explorer", "a desert island castaway", "a ninja",
          "a chess championship", "a lost tourist", "a wedding speech", "a family road trip",
          "a neighbour dispute", "a lottery winner", "a game show", "a hotel receptionist",
          "a taxi driver", "a farmer and a stubborn cow", "a bakery", "a barber shop",
          "a library with strict rules", "a camping trip", "a ski lesson", "a submarine captain",
          "a royal food taster", "a historical invention that went wrong"]
FORMAT = (os.getenv("FORMAT") or "auto").lower()  # secret | history | relatable | emotional | auto
SECRET_MAX_LEN = 45  # seconds: a story with a skeptic, three escalations and a reason needs a little more room
# Where the hidden reasons come from. Most are told in an Old West / 1800s world, like the biggest channel's hits.
SECRET_TOPICS = [
    "con artists and swindles of the Old West", "gunfights, duels and quick-draw tricks", "gold rush mining tricks",
    "railroads, trains and track engineering", "bank robberies and how banks stop them", "cattle drives and ranching",
    "saloons, card games and gambling odds", "sheriffs, outlaws and how liars get caught", "stagecoaches and horses",
    "frontier doctors and old medicine", "blacksmiths, metal and fire", "sailing ships, knots and navigation",
    "lighthouses, fog and signals", "bridges, buildings and why they stand or fall", "early cars and road safety",
    "how casinos always win", "how shops and supermarkets steer shoppers", "how magicians fool the brain",
    "queues, crowds and herd behaviour", "what the eyes and brain miss", "prices, auctions and haggling",
    "heat, cold and the weather", "sound, echoes and noise", "animals that outsmart people", "farmers' old tricks",
    "fishing and hunting tricks", "the hidden math of games and sports", "lotteries, luck and coincidences",
    "detectives and how fakes get spotted", "army tricks and decoys", "the telegraph and the old post office",
    "fire, smoke and firefighting", "cooking and food science", "sleep, reflexes and the body",
    "everyday design: doors, elevators and signs", "water, wells and rivers", "trains, timetables and time zones"]
HISTORY_TOPICS = [
    "daily life in ancient Rome", "Roman soldiers and their gear", "Roman baths and toilets",
    "ancient Egyptian pyramid workers", "ancient Egyptian inventions", "mummies and how they were made",
    "the ancient Olympic Games", "ancient Greek inventions", "Viking ships and voyages", "everyday Viking life",
    "medieval knights and armour", "life in a medieval castle", "medieval jobs that no longer exist",
    "medieval medicine and doctors", "medieval food and feasts", "samurai training and swords",
    "ninjas, real history versus movies", "pirates of the Caribbean golden age", "life on a sailing ship",
    "the wild west, myths versus reality", "cowboys and cattle drives", "the gold rush",
    "strange jobs from history", "the history of money and coins", "the history of toilets",
    "the history of soap and bathing", "the origin of everyday words", "why we use the QWERTY keyboard",
    "the origin of traffic lights", "why there are 7 days in a week", "the history of the calendar",
    "the invention of the printing press", "the history of eyeglasses", "the history of chocolate",
    "the history of pizza", "the history of ice cream", "the history of coffee", "the history of tea",
    "the first alarm clocks", "the history of the postal service", "lighthouses and their keepers",
    "the history of chess", "the history of playing cards", "early flying machines",
    "the space race, as told by the rockets", "how ancient people told the time",
    "how castles were defended", "ancient Chinese inventions", "the Silk Road traders",
    "the history of maps and explorers", "Stone Age tools and fire", "the history of the bicycle",
    "early cars and the first speeding tickets", "the history of umbrellas", "the history of the toothbrush"]
RELATABLE_TOPICS = [
    "a job interview", "the first day at a new job", "Monday mornings", "starting a diet",
    "joining a gym", "a family road trip", "noisy neighbours", "a wedding speech", "online shopping",
    "slow Wi-Fi", "a group chat", "assembling flat-pack furniture", "a self-checkout machine",
    "parents learning technology", "a boss who replies all", "a cooking video that goes wrong",
    "camping for the first time", "a haircut gone wrong", "a delayed flight", "a meeting that could be an email",
    "a phone at 1% battery", "a surprise party", "learning to drive", "a strict landlord", "the last slice of pizza",
    "ordering at a drive-thru", "a coworker who microwaves fish", "the office coffee machine", "a group project",
    "a kid's school science fair", "mowing the lawn", "a garage sale", "a road trip with no gas stations",
    "a fitness tracker that judges you", "returning something to a store", "a smart speaker that mishears",
    "a dog that refuses to walk in the rain", "a cat that knocks things off tables", "a barbecue that goes wrong",
    "a parent-teacher meeting", "a password that must have 40 rules", "an online meeting on mute",
    "a parking ticket", "a neighbour's holiday lights competition", "a winter morning scraping ice off the car"]

# Silent, heart-warming stories (no narrator): a lonely or hard moment, then a small act of love.
EMOTIONAL_TOPICS = [
    "a birthday everyone seems to forget", "missing the last bus home in the rain", "the first day at a new school",
    "failing an important exam", "the first paycheck spent on parents", "moving out of the family home",
    "a grandparent who still cooks your favourite meal", "an old dog waiting at the door every evening",
    "a sibling who secretly helps", "a best friend moving to another city", "a dad working two jobs",
    "a mom working the night shift", "a kid who saved coins for a gift", "a stranger's small kindness",
    "eating lunch alone at school", "a job rejection email", "coming home late to a plate of food kept warm",
    "a grandparent learning to video call", "a teacher who believed in a student", "a lost toy found again",
    "a snow day with dad", "waiting at the airport arrivals gate", "a broken phone and an old note",
    "learning to ride a bike", "the first night in a new apartment", "a quiet Christmas Eve alone",
    "a neighbour who checks in on an old man", "a kid sharing an umbrella with a stranger",
    "a homemade birthday cake that went wrong", "a hospital waiting room", "graduation day",
    "a stray puppy following someone home", "grandpa's old watch", "a lunchbox note from mom",
    "the first snow of winter", "a long day at work and a hug at the door", "a friend who remembered",
    "a dad pretending he is not hungry", "an older brother at a school play", "finding mom's old letters"]

# A recurring family for the emotional stories: viewers recognise them from video to video.
FAMILY = {
    "Leo": {"gender": "male", "shirt": "#5f7fb8", "pants": "#2b2f3d", "jacket": "#3d4a66", "hat": "beanie",
            "hat_color": "#c84a4a", "hair": "none", "hair_color": "#3b2a20", "mustache": False, "glasses": False,
            "build": "average"},
    "Mia": {"gender": "female", "shirt": "#f2a7c3", "pants": "#4a4a6a", "jacket": None, "hat": "none",
            "hat_color": "#333333", "hair": "long", "hair_color": "#6b3f24", "mustache": False, "glasses": False,
            "build": "kid"},
    "Mom": {"gender": "female", "shirt": "#7fbf9f", "pants": "#3a3550", "jacket": "#e8d5b5", "hat": "none",
            "hat_color": "#333333", "hair": "bun", "hair_color": "#4a2f22", "mustache": False, "glasses": False,
            "build": "average"},
    "Dad": {"gender": "male", "shirt": "#e8e2d0", "pants": "#3a3a44", "jacket": "#6b4a32", "hat": "none",
            "hat_color": "#333333", "hair": "short", "hair_color": "#9a9a9a", "mustache": True, "glasses": True,
            "build": "round"},
    "Grandma": {"gender": "female", "shirt": "#b48fd6", "pants": "#4a4258", "jacket": "#f1e7d8", "hat": "none",
                "hat_color": "#333333", "hair": "bun", "hair_color": "#e8e8e8", "mustache": False, "glasses": True,
                "build": "short"},
    "Grandpa": {"gender": "male", "shirt": "#c9b28a", "pants": "#3e3a34", "jacket": "#5a6b4a", "hat": "cap",
                "hat_color": "#4a3a2a", "hair": "none", "hair_color": "#e8e8e8", "mustache": True, "glasses": True,
                "build": "short"},
}

# Facebook shows "engagement bait" (asking people to tag, share, like or comment a word) to fewer people.
BAIT = [re.compile(x, re.I) for x in (
    r"^\W*(please\s+)?(like|react|share|tag|comment|type|drop|follow|subscribe|smash|hit like)\b",
    r"\btag\s+(a|an|your|that|the|someone|them|him|her|friends?|\w+\s+who)\b",
    r"\bshare\s+(this|it|with|if)\b", r"\bcomment\s+([\"'\u201c]|yes\b|no\b|\d|below\b)",
    r"\bfollow\s+(us|for|the page|this page|me)\b", r"\b(like|react)\s+if\b")]


def is_bait(text):
    return any(b.search(text or "") for b in BAIT)


def strip_bait(text):
    """Drops sentences that beg for engagement, keeps honest questions."""
    parts = re.split(r"(?<=[.!?])\s+", str(text or "").strip())
    return " ".join(p for p in parts if p and not is_bait(p)).strip()


# Big holidays in the US, UK, Canada and Australia: (name, month, day or rule, days before, days after)
def _nth_weekday(year, month, weekday, n):
    import datetime as _dt
    d = _dt.date(year, month, 1)
    d += _dt.timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
    return d


def current_holiday(today=None):
    """Name of a big holiday coming up in the next few days (or today), if any."""
    import datetime as _dt
    today = today or _dt.datetime.utcnow().date()
    y = today.year
    days = [("Halloween", _dt.date(y, 10, 31), 6, 0),
            ("Thanksgiving", _nth_weekday(y, 11, 3, 4), 4, 0),
            ("Black Friday", _nth_weekday(y, 11, 3, 4) + _dt.timedelta(days=1), 0, 1),
            ("Christmas", _dt.date(y, 12, 25), 10, 1),
            ("New Year's Eve", _dt.date(y, 12, 31), 3, 1),
            ("Valentine's Day", _dt.date(y, 2, 14), 4, 0),
            ("St. Patrick's Day", _dt.date(y, 3, 17), 2, 0),
            ("April Fools' Day", _dt.date(y, 4, 1), 1, 0),
            ("Mother's Day", _nth_weekday(y, 5, 6, 2), 3, 0),
            ("Father's Day", _nth_weekday(y, 6, 6, 3), 3, 0),
            ("the Fourth of July", _dt.date(y, 7, 4), 3, 0),
            ("back to school season", _dt.date(y, 9, 2), 6, 3)]
    for name, day, before, after in days:
        if -after <= (day - today).days <= before:
            return name
    return None
HISTORY_FILE = HERE / "history.json"  # every story the bot has made, so it never repeats itself

SAMPLE_STORY = {
    "title": "Fastest gun in town",
    "caption": "He definitely drew first. 🤠",
    "hashtags": ["#funny", "#animation", "#cartoon", "#story"],
    "cast": {
        "Billy": {"gender": "male", "shirt": "#d8443a", "pants": "#3a3550", "jacket": None,
                  "hat": "cowboy", "hat_color": "#2c2a35", "hair": "none", "hair_color": "#3b2a20",
                  "mustache": False, "glasses": False, "build": "tall", "prop": "revolver"},
        "Sheriff": {"gender": "male", "shirt": "#2fb5a6", "pants": "#3a3550", "jacket": "#8a5a32",
                    "hat": "cowboy", "hat_color": "#e6d2a2", "hair": "none", "hair_color": "#3b2a20",
                    "mustache": True, "glasses": False, "build": "round", "prop": "mug"},
    },
    "scenes": [{
        "place": "wild west town main street",
        "characters": ["Billy", "Sheriff"],
        "beats": [
            {"speaker": "narrator", "text": "In the old west, every town had a fastest gun.", "shot": "far", "focus": "Billy", "emotion": "smug", "action": "walk", "event": "crowd"},
            {"speaker": "narrator", "text": "This is Billy. He says he is the fastest.", "shot": "low_angle", "focus": "Billy", "emotion": "smug", "action": "idle"},
            {"speaker": "narrator", "text": "Nobody has ever actually seen him draw.", "shot": "extreme_closeup", "focus": "Billy", "emotion": "nervous", "action": "tremble"},
            {"speaker": "Sheriff", "text": "Enough talk, kid. Draw!", "shot": "over_shoulder", "focus": "Sheriff", "emotion": "angry", "action": "point", "event": "lightning"},
            {"speaker": "narrator", "text": "So Billy drew.", "shot": "dutch", "focus": "Billy", "emotion": "happy", "action": "celebrate", "event": "confetti", "pause": True},
            {"speaker": "Billy", "text": "It's a horse! Look at the shading!", "shot": "closeup", "focus": "Billy", "emotion": "happy", "action": "idle"},
            {"speaker": "Sheriff", "text": "That is actually really good.", "shot": "medium", "focus": "Sheriff", "emotion": "shocked", "action": "fall", "event": "anvil_drop"},
            {"speaker": "narrator", "text": "The Sheriff never recovered.", "shot": "wide", "focus": "Sheriff", "emotion": "shocked", "action": "dizzy"},
        ]}],
}


def log(msg):
    print(time.strftime("[%H:%M:%S]"), msg, flush=True)


def notify(msg):
    log(msg)
    if TG_TOKEN and TG_CHAT:
        try:
            requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                          data={"chat_id": TG_CHAT, "text": msg[:4000]}, timeout=20)
        except Exception as e:
            log(f"Telegram failed: {e}")


# A character's job -> the uniform. Empty values keep what the writer chose. The details (badge, tie, apron,
# stripes, mask...) are drawn by toon_rig.py from look["role"].
ROLES = {
    "police": {"shirt": "#3558a8", "jacket": None, "pants": "#26314f", "hat": "police", "hat_color": "#26365f"},
    "sheriff": {"jacket": None, "pants": "#5a4632", "hat": "cowboy", "hat_color": "#a9713d"},
    "doctor": {"shirt": "#4fb7b0", "jacket": "#f6f6fa", "pants": "#3a4a6b", "hat": "none"},
    "chef": {"shirt": "#f6f6fa", "jacket": None, "pants": "#3a3a44", "hat": "chef"},
    "king": {"shirt": "#b0283a", "jacket": None, "pants": "#4a2a5a", "hat": "crown", "hat_color": "#f2c230"},
    "knight": {"shirt": "#9aa3b5", "jacket": None, "pants": "#5d6678", "hat": "helmet", "hat_color": "#aab3c5"},
    "business": {"shirt": "#f4f4f8", "jacket": "#2f3a55", "pants": "#2a3148", "hat": "none"},
    "farmer": {"shirt": "#c9483b", "jacket": None, "pants": "#3f6fb5", "hat": "straw", "hat_color": "#e8c66a"},
    "robber": {"shirt": "#f2f2f2", "jacket": None, "pants": "#2c2c3a", "hat": "beanie", "hat_color": "#2c2c3a"},
    "pirate": {"shirt": "#f2f2f2", "jacket": None, "pants": "#3a3550", "hat": "pirate", "hat_color": "#2c2a35"},
    "firefighter": {"shirt": "#e2b33a", "jacket": None, "pants": "#3a3a44", "hat": "helmet", "hat_color": "#c0392b"},
    "judge": {"shirt": "#34343f", "jacket": None, "pants": "#2c2c3a", "hat": "none"},
}
ROLE_ALIASES = {"cop": "police", "policeman": "police", "policewoman": "police", "officer": "police", "guard": "police",
                "queen": "king", "royal": "king", "prince": "king", "princess": "king", "emperor": "king",
                "soldier": "knight", "cook": "chef", "baker": "chef", "nurse": "doctor", "surgeon": "doctor",
                "scientist": "doctor", "banker": "business", "businessman": "business", "boss": "business",
                "lawyer": "business", "salesman": "business", "thief": "robber", "burglar": "robber",
                "prisoner": "robber", "fireman": "firefighter", "marshal": "sheriff", "deputy": "sheriff"}


def role_hint():
    if not toon_twist():
        return ""
    return (f"""\n  role = the character's job, when the story gives them one: one of {list(ROLES) + ["none"]}. The bot then
  dresses them in that full uniform (police badge and cap, doctor's white coat, chef's whites, a suit and tie
  for business people, striped shirt and mask for a robber...), so viewers see who is who without being told.
  Use "none" for ordinary people.""")


def apply_role(look):
    """Dresses a character for their job. Unknown jobs are dropped (the writer's own colours stay)."""
    role = str(look.get("role") or "none").strip().lower().replace(" ", "_")
    role = ROLE_ALIASES.get(role, role)
    if role not in ROLES:
        look.pop("role", None)
        return
    look["role"] = role
    look.update(ROLES[role])
    if role in ("robber", "pirate"):
        look["glasses"] = False  # the mask / the eye patch sits there


def hex_rgb(h, default=(0.5, 0.5, 0.5)):
    if not isinstance(h, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", h.strip()):
        return default
    h = h.strip().lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


# ----------------------------------------------------------------- backgrounds library
def background_library():
    lib = {}
    for p in sorted(BG_DIR.glob("*")):
        if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            lib.setdefault(re.sub(r"[_-]?\d+$", "", p.stem).lower(), []).append(p)
    return lib


BG_LIB = background_library()


# ----------------------------------------------------------------- 1-2. story
_model_cache = []


def gemini_models():
    """Text models this API key can use, newest fast models first."""
    if not _model_cache:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                         params={"key": GEMINI_KEY, "pageSize": 200}, timeout=60)
        r.raise_for_status()
        names = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        skip = ("image", "tts", "audio", "live", "embedding", "vision", "robotics", "computer", "gemma", "learnlm")
        names = [n for n in names if n.startswith("gemini") and not any(k in n for k in skip)]

        def rank(n):
            v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
            fast = any(k in n for k in ("flash", "hydrogen"))
            return (not fast, -(float(v.group(1)) if v else 0), "preview" in n or "exp" in n, "lite" in n, n)
        ordered = sorted(names, key=rank)
        _model_cache.extend(([GEMINI_MODEL] if GEMINI_MODEL else []) +
                            [n for n in ordered if n != GEMINI_MODEL])
        log(f"Gemini models to try: {', '.join(_model_cache[:6])}")
    return _model_cache


def gemini(prompt, temperature=1.0):
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"}}
    for model in list(gemini_models()[:8]):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": GEMINI_KEY}, json=body, timeout=180)
        except requests.RequestException as e:
            log(f"Model {model} network error ({e}), trying another")
            continue
        if r.status_code == 400 and "API key" in r.text:
            raise RuntimeError("Gemini says the API key is not valid")
        if r.status_code in (403, 404):  # gone or not allowed: never try it again
            log(f"Model {model} not available (HTTP {r.status_code}), skipping it")
            _model_cache.remove(model)
            continue
        if r.status_code in (429, 500, 502, 503, 504):  # busy or out of free quota: try the next one
            log(f"Model {model} busy (HTTP {r.status_code}), trying another")
            continue
        r.raise_for_status()
        _model_cache.remove(model)
        _model_cache.insert(0, model)  # remember the one that works
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text.strip().removeprefix("```json").removesuffix("```"))
    raise RuntimeError("All Gemini models were busy or unavailable")


def load_history():
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_history(story):
    hist = load_history()
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    hist.append({"date": time.strftime("%Y-%m-%d %H:%M"), "title": story["title"],
                 "theme": story.get("theme", ""), "places": [sc["place"] for sc in story["scenes"]],
                 "first": beats[0]["text"] or story.get("top_text", ""),
                 "punchline": beats[-1]["text"] or story.get("turn_text", ""),
                 "format": story.get("format", ""), "words": story_words(story),
                 "video_id": story.get("video_id", "")})
    HISTORY_FILE.write_text(json.dumps(hist[-500:], ensure_ascii=False, indent=1), encoding="utf-8")


def story_words(story):
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    extra = [story.get("top_text", ""), story.get("turn_text", "")] + [b.get("screen_text", "") for b in beats]
    return " ".join([b["text"] for b in beats] + [e for e in extra if e])


def word_set(text):
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 3}


def too_similar(story, hist):
    """True if this story's title or words overlap a lot with something already made."""
    title = story["title"].strip().lower()
    words = word_set(story_words(story))
    for h in hist:
        if h.get("title", "").strip().lower() == title:
            return f"same title as {h['date']}"
        old = word_set(h.get("words", ""))
        if words and old and len(words & old) / len(words | old) > 0.35:
            return f"too close to '{h['title']}' ({h['date']})"
    return None


def find_idea(fmt, theme, made):
    """Brainstorms 10 ideas, then a 'head of content' picks the one most likely to be watched and shared."""
    if fmt == "secret":
        ask = f"""You find ideas for a hugely popular animated channel whose videos get 10 million views each.
Every video reveals the hidden, TRUE reason behind something that looks crazy, told as a tiny story.
Topic area: {theme}.
Each idea: someone does something that looks stupid, wrong or impossible (or something keeps happening that
should not), and a REAL mechanism (psychology, physics, biology, economics, engineering, a known con or trick)
explains it. The style of the channel's biggest hits (do NOT reuse these): a gunslinger who never draws first
(reacting is faster than deciding); an engineer who saws gaps into a railroad (steel expands in summer heat);
a miner who shoots gold into his own mine (salting a mine to sell it); cars that keep hitting the only tree on
an empty road (target fixation); faked numbers that get caught (Benford's law).
The mechanism must be real and accurately described: no myths, no made-up science.
For each idea give:
 "question": the hook, the strange act or rule stated as a FACT (max 14 words),
    e.g. "He sawed gaps into a railroad every 39 feet.",
 "answer": the real mechanism in one sentence (with its name if it has one),
 "twist": the ironic payoff ending (what happens to the skeptic, or the final irony),
 "visual": the most striking moment to animate,
 "analogy": an everyday experience that makes the mechanism click (e.g. catching a phone before you think),
 "share": 1-10 how likely a viewer sends it to a friend ("did you know this?"),
 "surprise": 1-10 how surprising the reason is."""
    elif fmt == "history":
        ask = f"""You research ideas for a hugely popular funny animated history channel. Topic area: {theme}.
List 10 specific, surprising, TRUE facts or origin stories from this area that most people do not know.
Every one must be accurate and widely accepted by historians (never a myth told as fact; busting a myth is great).
For each idea give:
 "question": the curiosity hook, a question viewers NEED answered (max 12 words),
 "answer": the true answer in one sentence,
 "twist": the funniest irony or consequence of it,
 "visual": what would look funniest to animate,
 "share": 1-10 how likely a viewer sends it to a friend,
 "surprise": 1-10 how surprising the answer is."""
    elif fmt == "emotional":
        ask = f"""You find ideas for a hugely popular animated channel of short, SILENT, heart-warming stories
(no narrator, just one line of text on screen and music). Topic: {theme}.
List 10 ideas that make people feel something within 3 seconds and want to send it to their mom, dad,
sibling or best friend: a lonely, sad or hard moment everyone has lived through, then a small, surprising
act of love or kindness that turns it around. No tragedy, no death, nothing scary; warm, not cheesy.
For each idea give:
 "question": the opening line shown on screen (max 9 words, e.g. "12:00 AM. Nobody remembered."),
 "answer": what happens,
 "twist": the warm surprise at the end,
 "visual": the single most touching image to animate,
 "share": 1-10 how likely a viewer sends it to family or a friend,
 "surprise": 1-10 how unexpected and moving the turn is."""
    else:
        ask = f"""You find ideas for a hugely popular animated comedy channel about everyday life. Topic: {theme}.
List 10 painfully relatable situations people will tag their friends in, each with an unexpected twist.
For each idea give:
 "question": the hook, a relatable "Have you ever..." or "Why does..." line (max 12 words),
 "answer": what happens,
 "twist": the unexpected, funny turn,
 "visual": what would look funniest to animate,
 "share": 1-10 how likely a viewer tags a friend,
 "surprise": 1-10 how surprising the twist is."""
    ideas = gemini(f"""{ask}
Do not reuse anything from these already published videos:
{made}
Return ONLY JSON: {{"ideas": [{{"question": "", "answer": "", "twist": "", "visual": "", "analogy": "", "share": 0, "surprise": 0}}]}}""",
                   temperature=1.0).get("ideas") or []
    ideas = [i for i in ideas if isinstance(i, dict) and i.get("question")]
    if not ideas:
        return None
    ideas.sort(key=lambda i: -(float(i.get("share", 0) or 0) + float(i.get("surprise", 0) or 0)))
    top = ideas[:5]
    results = recent_results() if toon_twist() else []
    learned = ""
    if len(results) >= 4:
        ranked = sorted(results, key=lambda o: -o["seconds"])
        learned = ("\nWhat our viewers actually watched (average seconds watched per video):\n"
                   + "\n".join(f"- {o['seconds']}s: {o['title']} | opened with: {o['first']}" for o in ranked)
                   + "\nPrefer ideas and openings like the best ones, avoid what the worst ones did.")
    try:
        pick = gemini(f"""You are the head of content at a short-video cartoon channel with millions of followers.{learned}
Pick the ONE idea most likely to get millions of views: the strongest curiosity gap in the first 2 seconds,
the most surprising answer, the funniest to animate, and easy to understand with no context.
{"Reject any idea whose facts or mechanism you are not sure are true." if fmt in ("history", "secret") else ""}
Ideas: {json.dumps(top, ensure_ascii=False)}
Return ONLY JSON: {{"pick": 0, "why": "one sentence"}}""", temperature=0.3)
        idea = top[int(pick.get("pick", 0)) % len(top)]
        log(f"Idea chosen: {idea['question']} ({pick.get('why', '')})")
    except Exception as e:
        idea = top[0]
        log(f"Idea judge failed ({e}), using the top-rated idea: {idea['question']}")
    return idea


def write_story():
    hist = load_history()
    recent = {h.get("theme") for h in hist[-30:]}
    fmt = FORMAT if FORMAT in ("secret", "history", "relatable", "emotional") else (
        "relatable" if 7 <= time.gmtime().tm_hour < 13 else "secret")  # Toon Twist: 2 secret : 1 comedy per day
    pool = {"secret": SECRET_TOPICS, "history": HISTORY_TOPICS, "relatable": RELATABLE_TOPICS,
            "emotional": EMOTIONAL_TOPICS}[fmt]
    theme = random.choice([t for t in pool if t not in recent] or pool)
    holiday = current_holiday()
    # the 10M+ videos are evergreen: holidays now get one video in five instead of seven in ten
    if holiday and random.random() < (0.7 if fmt == "emotional" else 0.2):
        theme = {"history": f"the surprising true history of {holiday} traditions",
                 "secret": f"a hidden, real reason behind something strange people do at {holiday}",
                 "emotional": f"{holiday}: a quiet, heart-warming family or friendship moment"}.get(
            fmt, f"{holiday} (family, food, shopping, decorations, travel, expectations vs reality)")
        log(f"Holiday theme: {theme}")
    made = "\n".join(f"- {h['title']}: {h['first']} ... {h['punchline']}" for h in hist[-40:]) or "- (none yet)"
    try:
        idea = find_idea(fmt, theme, made)
    except Exception as e:
        log(f"Idea search failed ({e}), writing from the topic directly")
        idea = None
    if fmt == "emotional":
        story = write_emotional_story(theme, made, idea)
        story["theme"], story["format"] = theme, fmt
        if idea:
            story["idea"] = idea.get("question", "")
        return story
    idea_text = (f"""
BUILD THE VIDEO AROUND THIS IDEA:
- Hook: {idea.get('question')}
- The answer: {idea.get('answer')}
- The twist: {idea.get('twist')}
- Funny visual: {idea.get('visual')}
{f"- Everyday analogy: {idea.get('analogy')}" if idea.get('analogy') else ""}
""" if idea else "")
    lang = ("Sinhala (natural, casual spoken Sinhala in Sinhala script)"
            if LANGUAGE == "sinhala" else
            "simple, punchy, natural American English. The audience lives in the USA, UK, Canada and Australia: "
            "use situations, places, food, money ($) and references they instantly recognise, and humour that "
            "feels native to them. Be kind about every culture, never mock a nationality or group")
    if fmt == "secret":
        brief = f"""You write narrated animated shorts that reveal the hidden, REAL reason behind something that looks
crazy, told as a tiny story, like the biggest cartoon channels (their videos get 10 million views). Topic: {theme}.
- The mechanism must be real and explained accurately (science, psychology, economics, engineering or a known
  con). No myths, no made-up science.
- The world: the American Old West / 1800s frontier (dusty towns, saloons, banks, mines, railroads, ranches,
  canyons) unless the mechanism clearly belongs in a modern American town.
- Invent ordinary characters (no real people, no brands). Give the hero or the rival a memorable nickname
  ("Slow Eddie"). Tell it in the present tense ("He saws gaps...") or as "Imagine you're...".
- Exact, concrete numbers and details: "every 39 feet", "45 miles an hour", "ten feet past where he quit".
- Short character lines with attitude ("After you.", "You're wrecking my railroad.", "Completely insane.").
- One exaggeration joke ("He'd lose a race to the saloon against a guy carrying two beers.").
- 11 to 15 beats (about 110-140 words in all), 35-45 seconds read aloud. Every second shows something new."""
    elif fmt == "history":
        brief = f"""You write narrated animated shorts that teach a REAL piece of history in a funny way
(like popular cartoon history channels). Topic area: {theme}.
Pick one specific, surprising, TRUE fact or origin story from this area and build the video around it.
- The facts must be accurate and widely accepted by historians. Never present a myth as fact;
  busting a popular myth is a great angle.
- Do not name or show real historical people. Invent ordinary characters of that era to act it out
  (e.g. "Marcus, an unlucky Roman soldier").
- Tell it in the present tense about one ordinary person ("Meet Tom. It's 1831...") or as "Imagine you're...".
- Hold back the answer: viewers must want to stay to find out.
- 8 to 11 beats (about 70-90 words in all), mostly narrator with a few character lines. 20-30 seconds
  read aloud: short videos get watched to the end, and that is what Facebook rewards."""
    else:
        brief = f"""You write narrated animated comedy shorts about everyday life that viewers find
painfully relatable and want to tag their friends in. Topic: {theme}.
Invent original characters (no famous or real people, no brands). A narrator tells a tiny story,
characters say short lines, and it ends with a surprising, clever twist.
- 7 to 10 beats (about 60-80 words in all). 18-28 seconds read aloud: short videos get watched to the end."""
    if fmt == "secret":
        formula = """THE FORMULA (all five of the channel's 10M+ videos we studied follow it):
1. HOOK (beat 1, up to 14 words): the strange act or rule as a FACT, already happening on screen:
   "He sawed gaps into a railroad every 39 feet." / "If you plant a tree beside an empty road, cars will steer
   into it." / "The fastest gun in the West had one rule: never draw first." The focus character DOES it on
   beat 1 (an action and a prop). Nobody is introduced first. Give beat 1 an "insert": a close-up picture of the
   key object or act (it cuts in halfway through the line, as the second shot).
2. STAKES (1-2 beats): why it matters, with exact numbers ("whoever finishes first gets the whole country's
   business").
3. THE SKEPTIC (1-2 beats): a boss, rival, sheriff or rich buyer mocks it in a short line.
4. ESCALATION IN THREES (3-4 beats): it gets worse or weirder three times, each fix making it worse (an arrow
   on the tree -> the crashes double -> the sheriff chops it down -> and hits the stump). The exaggeration joke
   goes here.
5. THE QUESTION (1 beat): "So how does this keep happening?" / "How is that possible?"
6. THE REASON (2-3 beats): "Well, it's called <name>." or "You see," + an everyday experience everyone has had
   ("Think about the last time your phone slid off a table."). Or let the events reveal it.
7. PAYOFF (last 1-2 beats): the ironic consequence happens on screen (the "perfect" railroad kicks sideways
   like a snake; real gold ten feet past where he quit). End on the last word: no moral, no question."""
    elif fmt == "history":
        formula = """THE FORMULA (measured from the 20 latest videos of the biggest cartoon explainer channel; all 20 follow it):
1. HOOK (beat 1): the paradox stated as a FACT, no setup (a statement beats a question): a person did something that sounds
   dumb or impossible, with stakes ("Seventy-four soldiers knocked down an iron bridge just by walking on it.")
   or "If you X, you'd Y" or "X is illegal, yet ...". Beat 1 may use up to 14 words.
2. SETTING (1 beat): present tense, concrete details: the year, the place, a named everyman, a number.
3. ESCALATION (3-4 beats): others laugh, doubt or mock in short character lines, and the stakes climb.
   Put in one exaggeration joke (claim vs reality, "so slow that...").
4. MYSTERY (1 beat): a question the viewer is now asking, often starting with "Wait,".
5. THE PIVOT: a beat that starts with "You see," and gives the real reason through an everyday analogy
   ("Ever pushed a kid on a swing?", "Think about the last time you..."). Mark it "light": "night".
6. PAYOFF (last 1-2 beats): short and ironic, calls back to the hook. The video ends on the last word.
Plain spoken English with contractions; never describe what the viewer can already see."""
    else:
        formula = """THE FORMULA (measured from the biggest cartoon story channels):
1. HOOK (beat 1): the relatable paradox stated as a FACT or a bold claim, no setup (up to 14 words).
2. SETUP (1-2 beats): present tense, concrete details: a named everyman, the place, a number.
3. ESCALATION (3-5 beats): it goes wrong, then worse or weirder; others react in short lines; one exaggeration
   joke (claim vs reality). Show it with actions, props and events.
4. MYSTERY (optional, 1 beat): "Wait, ...?"
5. If there is a real reason behind it, one beat that starts with "You see," and explains it with an everyday analogy.
6. PAYOFF (last 1-2 beats): a short ironic twist that calls back to the hook. The video ends on the last word.
Plain spoken English with contractions; never describe what the viewer can already see."""
    prompt = f"""{brief}
{idea_text}
{formula}
SHOW, DON'T TELL: every beat must SHOW what the line says, with an action, a prop or a visual "event".
WHAT THE ANIMATION CAN SHOW: characters standing, walking, running, jumping, falling, pointing, shrugging,
facepalming, trembling, dizzy, celebrating, hugging, sitting on a chair or at a desk; the props listed below;
the visual gags ("event"); and full-screen cutaway pictures ("insert") of any object, place, animal or crowd.
It CANNOT show video calls, people inside screens, flashbacks or dreams, characters inside moving vehicles,
or small hand details. If a line depends on something the viewer must see, show it with a prop, event or insert.
COMIC TIMING: put "pause": true on the 1-2 beats that need a dramatic pause before them
(usually the reveal and the punchline).

Stories already published on this page. Do NOT repeat their ideas, jokes, twists or titles:
{made}
Language for all spoken text: {lang}. Character names may be in English letters.

Rules:
- 1 to 2 scenes, 1 to 3 characters per scene (max 3 in the cast).
- Each beat's text: max 10 words (beat 1 may have 14). Short lines = fast cuts = people keep watching.
- "light" for each scene: day, golden (sunset) or night. Most scenes are bright day or golden: colourful
  videos get watched. Use night only when the story really happens at night, never for every scene.
  A single beat may set its own "light": night-blue for the "You see," explanation, like the big channels do.
- Clothes: bright, readable colours that stand out from the place (no all-black or all-navy outfits).
- NO SLOW START: Facebook first shows each video to about 200 people and keeps pushing it only if they
  watch, and right now viewers leave after about 7 seconds. The conflict starts by beat 2 or 3. Never spend a
  beat only introducing someone ("Meet Tom.") - put the name inside the action ("Tom bets his farm on a pig.").
  Beat 1 or 2 opens a question that only the ending answers, so people stay for it.
- THE FIRST 2 SECONDS DECIDE EVERYTHING: beat 1 must stop a scrolling thumb with a bold, surprising
  claim or question, shot as a medium, full, closeup or low_angle with a visible action. Never open
  with a slow establishing shot (a far/wide shot can come second).
- "hook": 3 to 6 punchy words for the reel's cover picture, e.g. "Swords made of MUD?!".
  Also give "hook_options": 3 different alternative hooks; an editor picks the one that stops the most thumbs.
  The video itself opens on the act, not on text: beat 1's picture must SHOW the strange thing happening.
- The last beat is the punchline AND loops back to the first line (a callback), so the video
  feels seamless if it replays.
- "highlights": up to 8 key words from the spoken text (numbers, names of things, surprising words)
  that captions will show in yellow.
- Family friendly. No politics, religion, violence beyond cartoon slapstick, or stereotypes about any group.
- Never ask viewers to tag, share, like, follow or comment a specific word (Facebook shows that to fewer
  people). Do not start the title or hook with "Tag". A genuine, open question in the caption is fine.
- "place": a vivid, specific English description of where the scene happens, WITH 2-3 props from the story
  standing at the sides and ONE strong light source, e.g. "blacksmith workshop with a glowing forge on the left
  and an anvil on the right, warm firelight", "wild west saloon at night with a piano and a lantern",
  "pirate ship deck at sunset with barrels and a ship's wheel". It is used to paint the background, so the
  place itself helps tell the story. Vary the places and moods from video to video (night streets with neon,
  firelit rooms, bright shops, snowy towns, sunny beaches).
- "shot", cut like the biggest cartoon channels (aim for this mix):
  full = the whole body standing in the place (the most common shot, about 30 %),
  medium = waist up, for talking and reactions (about 30 %),
  wide = the place with the characters small in it (about 15 %),
  far = an establishing shot, tiny characters in a big place (1-2 per video),
  closeup = one face, only for the biggest reaction (at most 2 per video), extreme_closeup = the eyes (rare),
  low_angle = from below so the character looks powerful or menacing,
  over_shoulder = from behind another character's shoulder looking at the focus (needs 2+ characters),
  dutch = tilted camera for panic or chaos (at most once).
  Change the shot on almost every beat, never the same shot 3 times in a row.
- "action" (what the focus character does): one of {ACTIONS}.
  Use real actions on at least half the beats: walk/run when going somewhere, point when accusing,
  shrug, facepalm at stupidity, tremble when scared, jump or celebrate when happy,
  fall or dizzy for slapstick. sit = on a chair, sit_desk = at a desk or table (offices, classrooms,
  dinners, waiting rooms; a seated character stays seated until they do something else).
  idle = just standing (natural talking gestures are added automatically).
- "insert": on 3 or 4 beats (the big channels show a close picture of the thing being talked about on a
  fifth of their shots), when the line is about something our characters cannot act out (an object,
  a crowd, a place, a machine, an animal, a historical moment), describe a funny cutaway picture that SHOWS it,
  e.g. "a railway wagon overflowing with frozen turkeys". It fills the screen for that beat. No text in it.
- "event": a visual gag that happens during the beat, one of {list(EVENTS) + ["none"]}.
  Use events to show what the narrator says (lightning for a shock, explosion for a disaster,
  money_rain for riches, crowd for "everyone", anvil_drop for a painful surprise, lightbulb for an idea...).
  Aim for 3 to 6 events per video.
- "focus": the character the camera looks at (for a character's line, usually the speaker).
- "emotion" (of the focus character): one of {EMOTIONS}
- Character look fields: gender male|female, shirt/pants/jacket/hat_color/hair_color as #hex colors
  (jacket may be null), hat one of {HATS}, hair one of {HAIRS}, mustache true/false, glasses true/false,
  build one of {list(BUILDS)} (vary body shapes, it makes characters funnier and easier to tell apart),
  prop = something the character holds, one of {list(PROPS) + ["none"]}.{role_hint()}
- A beat may also have "prop" to hand the focus character a new item from that moment on
  (e.g. the moment someone draws a sword). Props make the gags visual, so use them.
  Make the costumes fit the story and era (helmet for soldiers or knights, pirate hat, chef hat,
  wizard hat, headband for samurai or ninjas, crown for royalty, cowboy hat for the wild west).

Return ONLY JSON:
{{"title": "max 6 words", "hook": "3-6 words", "hook_options": ["3-6 words", "3-6 words", "3-6 words"],
  "highlights": ["word"],
  "caption": "1-2 sentences that tease the surprise, then one easy question people want to answer in the comments (never ask for likes or shares)",
  "hashtags": ["3 to 5 tags"],
  "cast": {{"Name": {{"gender": "male", "shirt": "#hex", "pants": "#hex", "jacket": null, "hat": "none",
            "hat_color": "#hex", "hair": "short", "hair_color": "#hex", "mustache": false, "glasses": false,
            "build": "average", "prop": "none", "role": "none"}}}},
  "scenes": [{{"place": "...", "light": "day", "characters": ["Name"],
              "beats": [{{"speaker": "narrator or a Name", "text": "...", "shot": "closeup", "focus": "Name", "emotion": "neutral", "action": "idle", "event": "none", "pause": false}}]}}]}}"""
    story = gemini(prompt, temperature=1.1)
    story["theme"] = theme
    story["format"] = fmt
    if idea:
        story["idea"] = idea.get("question", "")
    return story


def write_emotional_story(theme, made, idea):
    """A silent story: images, faces, one line of text on screen and piano. Like a tiny Pixar short."""
    family = "\n".join(f"  - {n}: {d['gender']}, {d['build']} build" for n, d in FAMILY.items())
    idea_text = (f"""BUILD IT AROUND THIS IDEA: opening line "{idea.get('question')}"; what happens: {idea.get('answer')};
the warm surprise: {idea.get('twist')}; key image: {idea.get('visual')}.""" if idea else "")
    prompt = f"""You write SILENT animated micro-stories (20 to 30 seconds) that make millions of people feel something
and send the video to someone they love. Topic: {theme}.
{idea_text}
There is NO narrator and NO dialogue. The story is told by faces, actions, small visual details, one line of text
on a white card at the top of the screen, and music. Audience: USA, UK, Canada, Australia; American English.

STRUCTURE:
1. OPENING (beat 1): the lonely, sad or hard moment, in a closeup or medium shot. "top_text" explains it in
   max 9 words and ends with one fitting emoji, e.g. "Missed the last bus home. 😔".
2. IT GETS WORSE (2-4 beats): one painful, relatable detail (the phone dies, 0 new messages, eating alone...).
   Quiet, slow shots; let faces do the work (sad, crying, tremble).
3. THE TURN (one beat with "turn": true): someone shows up, or a small, surprising act of love is revealed.
   The music starts here and the text card switches to "turn_text" (max 10 words, ends with one emoji,
   e.g. "Dad never says it. He just shows up. ❤️").
4. WARM ENDING (2-3 beats): the reaction, a hug or a shared moment, and a final wide shot held 3-4 seconds.
No tragedy, no death, no illness drama, no romance between minors, nothing scary. Warm, true to life, not cheesy.

Stories already published. Do NOT repeat their ideas:
{made}

CHARACTERS: prefer this recurring family (use exactly these names; their looks are fixed):
{family}
You may add ONE extra character (a friend, teacher, neighbour or stranger) with a full look.
A dog appears with the event "dog" (it runs in and sits by the focus character), so never make the dog a cast member.

Rules:
- 7 to 11 beats, each with "duration" between 2.0 and 4.0 seconds, 20 to 30 seconds in total.
- 1 to 3 scenes, 1 to 3 characters per scene. "place" is a short English description used to paint the
  background (e.g. "rainy night bus stop", "small cozy kitchen at night", "school cafeteria").
- "weather" per scene: "rain", "snow" or "none".
- "shot": far, wide, medium, closeup, extreme_closeup, low_angle, over_shoulder (needs 2+ characters), dutch.
  Change the shot every beat. Use closeups for feelings, a wide shot for loneliness and for the ending.
- "emotion" of the focus character: one of {EMOTIONS}. "crying" shows tears.
- "action": one of {ACTIONS}. "arrive" = this character walks into the scene from the side and stays
  (they are hidden before that beat; perfect for the turn). "hug" = the focus character moves to the nearest
  person and hugs them. "tremble" for cold or fear. "idle" otherwise.
- "event" (optional): phone_dies (full-screen phone at 1% that dies), phone_screen (full-screen phone showing
  "screen_text", a short message or notification, e.g. "Mom: Dinner's in the microwave ❤️" or "0 new messages"),
  dog, hearts, sparkles, lightning, zzz, question_marks, rain, confetti, or none. Use 2 to 4 events.
- "prop" (optional, on a beat or in the cast): one of {list(PROPS)}.
- Never ask viewers to tag, share, like, follow or comment a specific word. The caption is 1-2 warm sentences,
  then one genuine, open question people want to answer (e.g. "Who always shows up for you?").

Return ONLY JSON:
{{"title": "max 6 words", "top_text": "...", "turn_text": "...", "caption": "...", "hashtags": ["3 to 5 tags"],
  "cast": {{"Leo": {{}}, "Extra": {{"gender": "female", "shirt": "#hex", "pants": "#hex", "jacket": null,
            "hat": "none", "hat_color": "#hex", "hair": "short", "hair_color": "#hex", "mustache": false,
            "glasses": false, "build": "average", "prop": "none"}}}},
  "scenes": [{{"place": "...", "weather": "none", "characters": ["Leo"],
              "beats": [{{"duration": 3.0, "shot": "closeup", "focus": "Leo", "emotion": "sad", "action": "idle",
                         "event": "none", "turn": false}}]}}]}}"""
    return gemini(prompt, temperature=1.0)


EVENT_LOOK = {
    "anvil_drop": "a cartoon anvil drops on the head", "explosion": "a cartoon explosion with BOOM!",
    "lightning": "a lightning bolt and a white flash", "bullet": "a bullet whizzes across the screen",
    "arrows": "arrows fly across the screen", "crowd": "a small crowd of people walks by behind",
    "chicken": "a chicken runs across", "money_rain": "dollar bills and coins rain down", "confetti": "confetti falls",
    "question_marks": "big question marks pop above the head", "lightbulb": "a lightbulb pops above the head",
    "brawl_cloud": "a cartoon fight cloud with stars", "zzz": "sleepy Zzz letters float up",
    "hearts": "hearts float above the head", "spotlight": "everything goes dark except a spotlight",
    "rain": "rain falls", "phone_dies": "a big phone at 1% battery fills the screen and goes black",
    "phone_screen": "a big phone fills the screen showing a short text", "sparkles": "sparkles float around",
    "dog": "a dog runs in"}
ACTION_LOOK = {"arrive": "walks in from the side", "hug": "walks to the nearest person and hugs them",
               "sit": "sits on a chair", "sit_desk": "sits at a desk/table", "idle": "stands and talks"}


def storyboard(story):
    """A plain description of exactly what the viewer will see and hear, beat by beat."""
    cast = story.get("cast") or {}
    held = {n: (l or {}).get("prop", "none") for n, l in cast.items()}
    lines, n = [], 0
    for sc in story.get("scenes") or []:
        for b in sc.get("beats") or []:
            n += 1
            if b.get("prop") and b.get("focus"):
                held[b["focus"]] = b["prop"]
            for name_h, prop_h in (b.get("hands") or {}).items():  # anybody's hands (only if a page sets them)
                if name_h in held:
                    held[name_h] = prop_h
            who = ", ".join(c + (f" holding a {held[c]}" if held.get(c) not in (None, "", "none") else "")
                            for c in sc.get("characters") or [])
            if b.get("insert"):
                seen = f"A full-screen cartoon picture of {b['insert']}"
            else:
                seen = (f"[{b.get('shot', 'medium')} shot of {sc.get('place', '')}] On screen: {who or 'nobody'}. "
                        f"{b.get('focus', '')} ({b.get('emotion', 'neutral')}) "
                        f"{ACTION_LOOK.get(b.get('action'), b.get('action', 'idle'))}.")
            ev = b.get("event", "none")
            if ev and ev != "none":
                seen += f" {EVENT_LOOK.get(ev, ev)}" + (f" '{b['screen_text']}'" if b.get("screen_text") else "") + "."
            voice = "Narrator" if b.get("speaker") == "narrator" else b.get("speaker", "Narrator")
            lines.append(f"{n}. {seen} {voice} says: \"{b.get('text', '')}\"")
    return "\n".join(lines)


def review_story(story):
    if story.get("format") == "emotional":
        prompt = f"""You are a harsh editor of short, silent, heart-warming animated stories for Facebook.
Story (told by images, one line of on-screen text and music):
{json.dumps(story, ensure_ascii=False)}

Score from 1-10 how moving, relatable and shareable it is for a general worldwide audience, and whether the
opening line would stop someone scrolling (7 = genuinely good; most drafts are 4-6).
Set safe=false if anything is offensive, sexual, scary, tragic, mocks a group, names real people or brands,
or asks viewers to tag, share, like or comment a word.
Return ONLY JSON: {{"funny_score": 0, "safe": true, "facts_ok": true, "reason": "one short sentence"}}"""
        return gemini(prompt, temperature=0.2)
    hooks = [h for h in [story.get("hook")] + list(story.get("hook_options") or []) if h]
    prompt = f"""You are a harsh comedy editor, the director and the safety reviewer of a family-friendly cartoon
page on Facebook. The video is simple 2D cartoon animation with captions of the spoken words.
Story:
{json.dumps({k: v for k, v in story.items() if k not in ("hook_options",)}, ensure_ascii=False)}

STORYBOARD (exactly what the viewer will see and hear, beat by beat):
{storyboard(story)}

1. funny_score 1-10: how funny, surprising and satisfying it is for a general worldwide audience, and whether
   the first line would stop someone scrolling (7 = genuinely good; most drafts are 4-6).
2. clarity 1-10: watching ONLY the storyboard, would a viewer follow every beat? A line about something that is
   not on screen (an object nobody holds, a place we never see, a person who is not there) or a picture that
   contradicts the words is a problem. 9-10 = crystal clear. Name each problem and how to fix it
   (add a prop, an event or an insert, or change the line).
3. best_hook: which of these on-screen hooks would make the most people stop scrolling? {json.dumps(hooks, ensure_ascii=False)}
Set safe=false if anything is offensive, hateful, sexual, mocks a group, or names or shows real people or brands.
Set facts_ok=false if ANY factual or historical claim is wrong, doubtful, or a myth told as fact
(for pure fiction with no factual claims, facts_ok=true).
Return ONLY JSON: {{"funny_score": 0, "clarity": 0, "best_hook": "", "safe": true, "facts_ok": true,
  "problems": ["beat N: what is unclear and how to fix it"], "reason": "one short sentence"}}"""
    r = gemini(prompt, temperature=0.2)

    def num(k, default=0):
        try:
            return int(round(float(r.get(k, default))))
        except (TypeError, ValueError):
            return default
    funny, clarity = num("funny_score"), num("clarity", 10)
    best = str(r.get("best_hook") or "").strip().strip('"')
    match = next((h for h in hooks if h.lower() == best.lower()), None)
    if match and match != story.get("hook"):
        log(f"Hook chosen by the editor: {match}")
        story["hook"] = match
    problems = r.get("problems") or []
    problems = [problems] if isinstance(problems, str) else problems
    problems = [str(p) for p in problems if str(p).strip()][:5]
    reason = f"funny {funny}, clarity {clarity}. {r.get('reason', '')}"
    if problems and clarity < 8:
        reason += " FIX: " + " | ".join(problems)
    r["funny_score"] = min(funny, clarity)
    r["reason"] = reason
    return r


INDOOR = ("office", "room", "kitchen", "factory", "warehouse", "shop", "store", "hall", "house", "home",
          "school", "class", "hospital", "restaurant", "lab", "studio", "castle interior", "library", "bank",
          "museum", "cafe", "diner", "bar", "garage", "basement", "attic", "corridor", "inside", "indoor")
DISTINCT_SHIRTS = ["#d8443a", "#2f80ed", "#27ae60", "#f2994a", "#9b51e0", "#e84393", "#16a085", "#f1c40f"]


def make_distinct(cast):
    """Characters in one video must be easy to tell apart at a glance: different colours, shapes, hats."""
    def rgb(h):
        h = str(h or "#888888").lstrip("#")
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return (136, 136, 136)
    seen_cols, seen_shapes = [], set()
    for name, look in cast.items():
        if name in FAMILY:
            continue
        top = look.get("jacket") or look.get("shirt")
        if any(sum(abs(a - b) for a, b in zip(rgb(top), c)) < 150 for c in seen_cols):
            new = next((c for c in DISTINCT_SHIRTS
                        if all(sum(abs(a - b) for a, b in zip(rgb(c), o)) >= 150 for o in seen_cols)), None)
            if new:
                look["shirt"], look["jacket"] = new, None
                top = new
        seen_cols.append(rgb(top))
        shape = (look.get("build"), look.get("hat"))
        if shape in seen_shapes:
            look["build"] = next(b for b in ("round", "short", "tall", "average", "kid")
                                 if (b, look.get("hat")) not in seen_shapes)
        seen_shapes.add((look.get("build"), look.get("hat")))


def vary_shots(beats, silent=False):
    """The big channels' mix: closeups are rare, establishing shots short and never back to back."""
    if silent:
        return
    counts = {}
    for i, b in enumerate(beats):
        prev = beats[i - 1]["shot"] if i else None
        sh = b["shot"]
        if sh in ("far", "wide") and prev in ("far", "wide"):
            sh = "full"
        if sh == "far" and len(b["text"].split()) > 9:
            sh = "wide"  # a long line on a tiny-character shot loses people
        if sh == "closeup" and counts.get("closeup", 0) >= 2 and i:
            sh = "medium"
        if sh == "extreme_closeup" and counts.get("extreme_closeup", 0) >= 1:
            sh = "closeup" if counts.get("closeup", 0) < 2 else "medium"
        if sh == "far" and counts.get("far", 0) >= 2:
            sh = "wide"
        if sh == prev and i >= 2 and beats[i - 2]["shot"] == prev:
            sh = "medium" if sh != "medium" else "full"
        b["shot"] = sh
        counts[sh] = counts.get(sh, 0) + 1


def readable_colors(look):
    """Clothes must stand out in any light: no near-black outfits, and the shirt differs from the trousers."""
    def rgb(h):
        h = str(h or "").lstrip("#")
        try:
            return [int(h[i:i + 2], 16) for i in (0, 2, 4)]
        except ValueError:
            return None

    def hexs(c):
        return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in c)

    def lum(c):
        return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]
    for key in ("shirt", "jacket", "pants"):
        c = rgb(look.get(key))
        if c and lum(c) < (60 if key != "pants" else 40):  # too dark: lift it, keep the hue
            k = (60 if key != "pants" else 40) / max(1.0, lum(c))
            look[key] = hexs([min(255, v * k + 18) for v in c])
    top, pants = rgb(look.get("jacket") or look.get("shirt")), rgb(look.get("pants"))
    if top and pants and sum(abs(a - b) for a, b in zip(top, pants)) < 90:  # a one-colour blob: darker trousers
        look["pants"] = hexs([v * 0.5 for v in pants]) if lum(pants) > 70 else "#2c2c3a"


def validate(story):
    cast = story.get("cast") or {}
    emotional = story.get("format") == "emotional" or story.get("mode") == "silent"
    if emotional:
        story["mode"] = "silent"
        for name in list(cast):
            if name in FAMILY:  # recurring characters always look the same
                prop = (cast[name] or {}).get("prop", "none")
                cast[name] = {**FAMILY[name], "prop": prop}
    if not 1 <= len(cast) <= MAX_CAST:
        raise ValueError(f"cast must have 1-{MAX_CAST} characters")
    for name, look in cast.items():
        look["gender"] = "female" if look.get("gender") == "female" else "male"
        for key, default in (("hat", "none"), ("hair", "none")):
            if look.get(key) not in (HATS if key == "hat" else HAIRS):
                look[key] = default
        look["mustache"] = bool(look.get("mustache"))
        look["build"] = look.get("build") if look.get("build") in BUILDS else "average"
        look["prop"] = look.get("prop") if look.get("prop") in PROPS else "none"
        look["glasses"] = bool(look.get("glasses"))
    scenes = story.get("scenes") or []
    if not 1 <= len(scenes) <= 3:
        raise ValueError("bad scene count")
    total, n_inserts = 0, 0
    make_distinct(cast)
    if not emotional and toon_twist():
        for look in cast.values():
            readable_colors(look)
            apply_role(look)  # a uniform wins over the writer's colours
    for sc in scenes:
        sc["place"] = str(sc.get("place") or sc.get("background") or "small town street").strip()[:120]
        sc["light"] = sc.get("light") if sc.get("light") in LIGHTS else "day"
        sc["characters"] = [c for c in sc.get("characters", []) if c in cast][:3] or [next(iter(cast))]
        for b in sc.get("beats", []):  # someone speaks or is filmed but was left out of the scene: bring them in
            for who in (b.get("speaker"), b.get("focus")):
                if who in cast and who not in sc["characters"] and len(sc["characters"]) < 3:
                    sc["characters"].append(who)
        for b in sc.get("beats", []):
            b["text"] = str(b.get("text", "")).strip()
            if not b["text"] and story.get("mode") != "silent":
                raise ValueError("empty beat")
            if b.get("speaker") not in cast:
                b["speaker"] = "narrator"
            if b.get("focus") not in sc["characters"]:
                b["focus"] = b["speaker"] if b["speaker"] in sc["characters"] else sc["characters"][0]
            b["shot"] = b.get("shot") if b.get("shot") in SHOTS else "medium"
            if b["shot"] == "dutch":  # the big channels tilt the camera on 2 % of shots: once is plenty
                n_dutch = sum(1 for sc2 in scenes for b2 in sc2.get("beats", []) if b2 is not b and b2.get("shot") == "dutch"
                              and b2.get("_seen"))
                if n_dutch:
                    b["shot"] = "full"
            b["_seen"] = True
            if b["shot"] == "over_shoulder" and len(sc["characters"]) < 2:
                b["shot"] = "medium"
            b["action"] = b.get("action") if b.get("action") in ACTIONS else "idle"
            if b.get("prop") not in list(PROPS) + ["none"]:
                b.pop("prop", None)
            b["event"] = b.get("event") if b.get("event") in EVENTS else "none"
            if b["event"] == "rain" and any(k in sc["place"].lower() for k in INDOOR):
                b["event"] = "none"  # no rain falling inside a room
            ins = str(b.get("insert") or "").strip()
            if ins and ins.lower() != "none" and n_inserts < 4:
                b["insert"] = ins[:160]
                n_inserts += 1
            else:
                b.pop("insert", None)
            if b["event"] == "anvil_drop" and b["action"] in ("fall", "jump", "run", "walk"):
                b["action"] = "dizzy"  # the anvil has to land on a head that is still there
            b["pause"] = bool(b.get("pause"))
            if b.get("light") not in LIGHTS:
                b.pop("light", None)
            b["emotion"] = b.get("emotion") if b.get("emotion") in EMOTIONS else "neutral"
            total += 1
    if not 3 <= total <= 18:
        raise ValueError("bad beat count")
    for sc in scenes:
        for b in sc["beats"]:
            b.pop("_seen", None)
    if toon_twist():  # Toon Twist only: Page #2 keeps its own editing
        vary_shots([b for sc in scenes for b in sc["beats"]], story.get("mode") == "silent")
    if emotional:
        beats = [b for sc in scenes for b in sc["beats"]]
        for b in beats:
            b["duration"] = min(4.5, max(1.6, float(b.get("duration") or 2.8)))
            b["text"] = ""
        turn = next((i for i, b in enumerate(beats) if b.get("turn") or b.get("music")), None)
        if turn is None:  # no turn marked: put it a little past the middle
            turn = max(1, int(len(beats) * 0.55))
        opening = str(story.get("top_text") or story.get("title") or "").strip()[:70]
        after = str(story.get("turn_text") or opening).strip()[:80]
        story["top_text"], story["turn_text"] = opening, after
        for i, b in enumerate(beats):
            b["music"] = i == turn
            b["top_text"] = opening if i < turn else after
            b["screen_text"] = str(b.get("screen_text") or "").strip()[:60]
        total_s = sum(b["duration"] for b in beats)
        if not 15 <= total_s <= 34:  # stretch or squeeze to a good length
            k = min(34, max(15, total_s)) / total_s
            for b in beats:
                b["duration"] = round(b["duration"] * k, 2)
        for sc in scenes:
            sc["weather"] = sc.get("weather") if sc.get("weather") in ("rain", "snow") else "none"
    story.setdefault("title", "")
    story["hook_options"] = [str(h).strip()[:48] for h in (story.get("hook_options") or [])
                             if isinstance(h, str) and 0 < len(str(h).split()) <= 8][:4]
    story["hook"] = str(story.get("hook") or story["title"]).strip()[:48]
    story["highlights"] = [str(w).lower().strip(".,!?\"'") for w in (story.get("highlights") or [])][:10]
    first = story["scenes"][0]["beats"][0]
    if first["shot"] in ("far", "wide"):
        first["shot"] = "low_angle" if first["action"] in ("point", "idle") else "closeup"
    if toon_twist() and story.get("mode") != "silent":  # frame 1 = the act, then the close-up cuts in
        if first.get("insert"):
            first["insert_from"] = 0.45
        if first["action"] in ("arrive", "walk", "run", "fall"):
            first["action"] = "point" if first["emotion"] in ("angry", "smug") else "idle"
        if first["shot"] not in ("closeup", "medium", "low_angle", "full"):  # full: the whole act in view
            first["shot"] = "medium"
    story.setdefault("caption", "")
    story.setdefault("hashtags", ["#funny", "#animation"])
    story["caption"] = strip_bait(story["caption"])  # Facebook demotes engagement bait
    for key in ("title", "hook"):
        story[key] = re.sub(r"^\s*tag\s+(that|a|your|the)\s+", "That ", str(story.get(key) or ""), flags=re.I)
        if is_bait(story[key]):
            story[key] = strip_bait(story[key]) or "Wait for it..."
    return story


def revise_story(story, note):
    """Punch-up pass: improve a promising draft using the editor's note instead of starting over."""
    keep = {k: story.get(k) for k in ("theme", "format", "idea")}
    draft = {k: v for k, v in story.items() if k not in ("theme", "format", "idea")}
    if story.get("format") == "emotional":
        prompt = f"""You write silent, heart-warming animated micro-stories. Improve this draft using the editor's note.
Editor's note: {note}

Make the opening line hit harder in the first 3 seconds, make the painful detail more relatable and the warm
turn more surprising and touching. Keep it silent (no dialogue), keep the same characters and JSON structure:
top_text, turn_text, caption, hashtags, cast, scenes with place/weather/characters and beats with
duration, shot, focus, emotion, action, event, optional prop and screen_text, and exactly one "turn": true.
Never ask viewers to tag, share, like or comment a word.

Draft:
{json.dumps(draft, ensure_ascii=False)}

Return ONLY the improved JSON."""
        out = gemini(prompt, temperature=0.9)
        out.update(keep)
        return out
    prompt = f"""You are a top comedy writer for animated shorts. Improve this draft using the editor's note.
Editor's note: {note}

Make the hook grab attention in the first line, sharpen the jokes, and make the final punchline
surprising and clever. Keep every factual or historical claim accurate (never add myths).
Keep the same characters, language and JSON structure, with the same fields on every beat
(speaker, text, shot, focus, emotion, action, event, pause, and insert where used). Max 10 words per beat.

Draft:
{json.dumps(draft, ensure_ascii=False)}

Return ONLY the improved JSON."""
    out = gemini(prompt, temperature=0.9)
    out.update(keep)
    return out


def get_good_story():
    """Writes, reviews and polishes stories until one is good enough."""
    if OFFLINE:
        return validate(json.loads(json.dumps(SAMPLE_STORY)))
    if not GEMINI_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing")
    best, best_score, note = None, -1, ""
    for attempt in range(1, 7):
        try:
            if best is not None and best_score >= 5 and note:
                log(f"Draft {attempt}: polishing '{best['title']}' with the editor's note")
                story = validate(revise_story(best, note))
            else:
                story = validate(write_story())
            dup = too_similar(story, load_history())
            if dup:
                log(f"Draft {attempt}: '{story['title']}' rejected, {dup}")
                best, best_score, note = None, -1, ""
                continue
            review = review_story(story)
            score = int(review.get("funny_score", 0) or 0)
            log(f"Draft {attempt}: '{story['title']}' score={score} "
                f"safe={review.get('safe')} facts_ok={review.get('facts_ok')} ({review.get('reason')})")
            if review.get("facts_ok") is False or review.get("safe") is not True:
                log(f"Draft {attempt} rejected: unsafe or a fact looks wrong")
                if best is story:
                    best, best_score = None, -1
                continue
            if score >= MIN_SCORE:
                return story
            if score > best_score:
                best, best_score = story, score
            note = review.get("reason", "")
        except Exception as e:
            log(f"Draft {attempt} failed: {e}")
        time.sleep(15)  # give busy models a moment
    if best is not None and best_score >= MIN_SCORE - 1:
        log(f"Using the best draft '{best['title']}' (score {best_score}) so today's slot is not missed")
        return best
    raise RuntimeError("Could not get a good enough story after 6 tries")


# ----------------------------------------------------------------- 3. audio
def load_audio(path):
    wav = Path(path).with_suffix(".conv.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
                    "-ac", "1", "-ar", str(SR), str(wav)], check=True)
    with wave.open(str(wav)) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return data.astype(np.float32) / 32768


def robot_voice(text, base):
    parts = []
    for _ in range(max(3, len(text) // 4)):
        d = random.uniform(0.09, 0.15)
        t = np.arange(int(SR * d)) / SR
        parts.append(0.3 * np.sin(np.pi * t / d) * np.sin(2 * np.pi * base * random.uniform(0.85, 1.2) * t))
        parts.append(np.zeros(int(SR * 0.025)))
    return np.concatenate(parts).astype(np.float32)


def assign_voices(story):
    pools = {k: list(v) for k, v in VOICES[LANGUAGE].items() if k != "narrator"}
    voices = {"narrator": (VOICES[LANGUAGE]["narrator"], "+0Hz")}
    for i, (name, look) in enumerate(story["cast"].items()):
        pool = pools[look["gender"]]
        voice = pool[i % len(pool)]
        pitch = "+0Hz" if len(VOICES[LANGUAGE][look["gender"]]) > 2 else ["+0Hz", "+25Hz", "-20Hz"][i % 3]
        voices[name] = (voice, pitch)
    return voices


async def edge_voice(text, voice, pitch, path, rate="+10%"):
    """Microsoft Edge voices (best quality). Returns (samples, word timings)."""
    import edge_tts
    last = None
    for attempt, (v, p, words_on) in enumerate([(voice, pitch, True), (voice, "+0Hz", False),
                                                (voice, "+0Hz", False)]):
        try:
            kw = {"boundary": "WordBoundary"} if words_on else {}
            try:
                comm = edge_tts.Communicate(text, v, rate=rate, pitch=p, **kw)
            except TypeError:
                comm = edge_tts.Communicate(text, v, rate=rate, pitch=p)
            words = []
            with open(path, "wb") as f:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        f.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        st = chunk["offset"] / 1e7
                        words.append((st, st + chunk["duration"] / 1e7, chunk["text"]))
            return load_audio(path), words
        except Exception as e:
            last = e
            await asyncio.sleep(3 + attempt * 3)
    raise RuntimeError(f"Edge voice failed: {last}")


def shift_voice(path, pitch=1.0, speed=1.0):
    """Changes pitch and speed with FFmpeg so characters sound different."""
    out = Path(path).with_suffix(".shift.wav")
    rate = int(SR * pitch)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-ac", "1",
                    "-af", f"aresample={SR},asetrate={rate},aresample={SR},atempo={speed / pitch:.4f}",
                    str(out)], check=True)
    return load_audio(out)


# (accent, pitch) per role for the backup voices
GOOGLE_STYLES = {"narrator": ("com", 1.0), "male": [("co.uk", 0.82), ("com.au", 0.88), ("co.in", 0.8)],
                 "female": [("com.au", 1.08), ("co.uk", 1.15), ("ca", 1.05)]}


def google_voice(text, style, path):
    """Backup: Google voices (free, also speaks Sinhala)."""
    from gtts import gTTS
    tld, pitch = style
    for attempt in range(3):
        try:
            gTTS(text, lang="si" if LANGUAGE == "sinhala" else "en", tld=tld).save(str(path))
            return shift_voice(path, pitch, 1.15)
        except Exception as e:
            last = e
            time.sleep(3 + attempt * 3)
    raise RuntimeError(f"Google voice failed: {last}")


def espeak_voice(text, variant, path):
    """Last resort: a voice built into the computer, always works."""
    subprocess.run(["espeak-ng", "-v", f"{'si' if LANGUAGE == 'sinhala' else 'en-us'}+{variant}",
                    "-s", "165", "-w", str(path), text], check=True)
    return load_audio(path)


def estimate_words(text, dur):
    """Fallback word timings, spread by word length."""
    ws = text.split()
    weights = np.array([len(w) + 2 for w in ws], float)
    edges = np.concatenate([[0], np.cumsum(weights) / weights.sum() * dur * 0.95])
    return [(edges[i], edges[i + 1], w) for i, w in enumerate(ws)]


async def synth_story(story, tmp, engine):
    """Voices every beat with one engine, so the whole video sounds consistent."""
    voices = assign_voices(story)
    styles, espeak = {"narrator": GOOGLE_STYLES["narrator"]}, {"narrator": "m3"}
    counts = {"male": 0, "female": 0}
    for name, look in story["cast"].items():
        g = look["gender"]
        styles[name] = GOOGLE_STYLES[g][counts[g] % 3]
        espeak[name] = (["m1", "m4", "m7"] if g == "male" else ["f2", "f4", "f1"])[counts[g] % 3]
        counts[g] += 1
    out = []
    for si, scene in enumerate(story["scenes"]):
        for bi, beat in enumerate(scene["beats"]):
            path = Path(tmp) / f"{engine}_s{si}b{bi}.mp3"
            sp = beat["speaker"]
            if engine == "robot":
                out.append((robot_voice(beat["text"], 120 if sp == "narrator" else 220), []))
            elif engine == "edge":
                last = si == len(story["scenes"]) - 1 and bi == len(scene["beats"]) - 1
                boost = _VOICE_BOOST[0]
                base, end = (VOICE_RATE, LAST_LINE_RATE) if toon_twist() else (10, 0)
                rate = min(35, (end if last else base) + boost)
                out.append(await edge_voice(beat["text"], *voices[sp], path, f"{rate:+d}%"))  # "+8%" or "-4%"
            elif engine == "google":
                out.append((google_voice(beat["text"], styles[sp], path), []))
            else:
                out.append((espeak_voice(beat["text"], espeak[sp], path.with_suffix(".wav")), []))
    return out


def build_silent_timeline(story):
    """Silent stories (no narrator): every beat simply lasts its own "duration" in seconds."""
    beats, t = [], 0.0
    for si, scene in enumerate(story["scenes"]):
        for beat in scene["beats"]:
            dur = float(beat.get("duration") or 3.0)
            beats.append({**beat, "scene": si, "start": t, "end": t + dur, "words": []})
            t += dur
    return np.zeros(int(SR * (t + 0.3)), np.float32), beats


async def build_audio(story, tmp):
    if story.get("mode") == "silent":
        return build_silent_timeline(story)
    engines = ["robot"] if OFFLINE else ["edge", "google", "espeak"]
    for engine in engines:
        try:
            clips = await synth_story(story, tmp, engine)
            log(f"Voices made with: {engine}")
            break
        except Exception as e:
            log(f"Voice engine '{engine}' failed ({e}), trying the next one")
    else:
        raise RuntimeError("All voice engines failed")

    tight = toon_twist()  # big channels: one steady voice, almost no gaps between lines
    lead, between, scene_gap, pause, tail = (0.1, 0.06, 0.18, 0.35, 0.6) if tight else (0.25, 0.14, 0.3, 0.45, 0.9)
    if BEAT_GAPS:  # a Page's own breathing room between lines (lead, between, scene, pause, tail)
        lead, between, scene_gap, pause, tail = BEAT_GAPS
    parts, beats, t, k = [np.zeros(int(SR * lead), np.float32)], [], lead, 0
    for si, scene in enumerate(story["scenes"]):
        for bi, beat in enumerate(scene["beats"]):
            clip, words = clips[k]
            k += 1
            if tight:
                clip, words = trim_silence(clip, words)
            last = si == len(story["scenes"]) - 1 and bi == len(scene["beats"]) - 1
            if (beat.get("pause") or last) and k > 1:  # comic timing: a beat of silence before the payoff
                parts.append(np.zeros(int(SR * pause), np.float32))
                t += pause
            dur = len(clip) / SR
            if not words:
                words = estimate_words(beat["text"], dur)
            beats.append({**beat, "scene": si, "start": t, "end": t + dur,
                          "words": [(t + a, t + b, w) for a, b, w in words]})
            parts.append(clip)
            t += dur
            gap = tail if last else (scene_gap if bi == len(scene["beats"]) - 1 else between)
            parts.append(np.zeros(int(SR * gap), np.float32))
            t += gap
    if tight:
        n_words = sum(len(b["text"].split()) for b in beats)
        talk = sum(b["end"] - b["start"] for b in beats) or 1
        log(f"Pace: {n_words / talk:.1f} words/s while talking, {n_words / t:.1f} overall (big channels: ~3.7)")
    return np.concatenate(parts), beats


def trim_silence(clip, words, floor=0.02):
    """Cuts the quiet start and end that voice engines leave on every line (keeps a breath of margin)."""
    if len(clip) < SR // 5:
        return clip, words
    loud = np.flatnonzero(np.abs(clip) > floor * (np.abs(clip).max() or 1))
    if not len(loud):
        return clip, words
    a = max(0, loud[0] - int(SR * 0.04))
    b = min(len(clip), loud[-1] + int(SR * 0.08))
    shift = a / SR
    words = [(max(0.0, w0 - shift), max(0.0, w1 - shift), w) for w0, w1, w in words]
    return clip[a:b], words


# ----------------------------------------------------------------- sound design
# Every sound effect and the music are generated here in code, so there is nothing to license.
def _env(n, attack=0.004, decay=0.3):
    t = np.arange(n) / SR
    return np.minimum(1, t / attack) * np.exp(-t / decay)


def tone(freq, dur, decay=0.3, harmonics=((1, 1.0),), attack=0.004):
    t = np.arange(int(SR * dur)) / SR
    w = sum(a * np.sin(2 * np.pi * freq * h * t) for h, a in harmonics)
    return (w * _env(len(t), attack, decay)).astype(np.float32)


def sweep(f0, f1, dur, decay):
    t = np.arange(int(SR * dur)) / SR
    f = f0 * (f1 / f0) ** (t / dur)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(t), 0.002, decay)).astype(np.float32)


def band(x, lo, hi):
    """Keeps only the frequencies between lo and hi (soft edges)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    return np.fft.irfft(X, len(x)).astype(np.float32)


def noise(dur, seed=0):
    return np.random.default_rng(seed).uniform(-1, 1, int(SR * dur)).astype(np.float32)


def sfx_whoosh(dur=0.45):
    n = noise(dur, 1)
    t = np.linspace(0, 1, len(n))
    low, high = band(n, 250, 1400), band(n, 1400, 6000)
    w = low * (1 - t) + high * t  # sweeps upward
    return (w * np.sin(np.pi * t) ** 2 * 1.6).astype(np.float32)


def sfx_thud():
    body = sweep(95, 42, 0.35, 0.12)
    hit = band(noise(0.06, 2), 60, 900) * np.exp(-np.arange(int(SR * 0.06)) / (SR * 0.015))
    out = body.copy()
    out[:len(hit)] += hit * 1.5
    return out


def sfx_pop():
    return sweep(950, 280, 0.09, 0.05)


def sfx_boing():
    t = np.arange(int(SR * 0.7)) / SR
    freq = 320 + 220 * np.sin(2 * np.pi * 7 * t) * np.exp(-3 * t)
    return (np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-3 * t)).astype(np.float32)


def sfx_ding(freq=1568):
    return tone(freq, 0.9, 0.35, ((1, 1), (2.76, 0.35), (5.4, 0.15)), 0.002)


def sfx_twinkle():
    out = np.zeros(int(SR * 1.0), np.float32)
    for k, f in enumerate((1568, 1976, 2349)):
        d = sfx_ding(f) * 0.7
        s0 = int(SR * k * 0.11)
        out[s0:s0 + len(d)] += d[:len(out) - s0]
    return out


def sfx_step():
    return band(noise(0.05, 3), 80, 1200) * np.exp(-np.arange(int(SR * 0.05)) / (SR * 0.012)) * 1.4


def sfx_rimshot():
    """Ba-dum-tss for the punchline."""
    out = np.zeros(int(SR * 1.2), np.float32)
    for t0, f in ((0.0, 190), (0.17, 140)):
        d = sweep(f, f * 0.7, 0.25, 0.09)
        s0 = int(SR * t0)
        out[s0:s0 + len(d)] += d
    cym = band(noise(0.8, 4), 5000, 11000) * np.exp(-np.arange(int(SR * 0.8)) / (SR * 0.22)) * 2.2
    s0 = int(SR * 0.34)
    out[s0:s0 + len(cym)] += cym[:len(out) - s0]
    return out


def sfx_boom():
    n = band(noise(1.4, 6), 30, 900) * np.exp(-np.arange(int(SR * 1.4)) / (SR * 0.35)) * 2.2
    out = n.copy()
    low = sweep(80, 35, 1.0, 0.4)
    out[:len(low)] += low
    return out


def sfx_crack():
    n = band(noise(0.25, 7), 2000, 11000) * np.exp(-np.arange(int(SR * 0.25)) / (SR * 0.05)) * 2.5
    out = np.zeros(int(SR * 1.6), np.float32)
    out[:len(n)] += n
    rumble = band(noise(1.4, 8), 30, 300) * np.exp(-np.arange(int(SR * 1.4)) / (SR * 0.5)) * 2
    out[int(SR * 0.15):int(SR * 0.15) + len(rumble)] += rumble[:len(out) - int(SR * 0.15)]
    return out


def sfx_cluck():
    out = np.zeros(int(SR * 0.6), np.float32)
    for k in range(3):
        c = sweep(900, 520, 0.11, 0.05) * 0.8
        s0 = int(SR * k * 0.16)
        out[s0:s0 + len(c)] += c
    return out


def sfx_rain(dur=3.0):
    n = band(noise(dur, 9), 1500, 8000) * 0.5
    fade = np.minimum(1, np.minimum(np.arange(len(n)), len(n) - np.arange(len(n))) / (SR * 0.3))
    return (n * fade).astype(np.float32)


def sfx_lowbatt():
    """Two soft falling chirps, like a phone warning about its battery."""
    return np.concatenate([tone(1175, 0.16, 0.08), np.zeros(int(SR * 0.06), np.float32),
                           tone(880, 0.22, 0.1)]).astype(np.float32)


def sfx_woof():
    """A small, friendly bark."""
    n = int(SR * 0.16)
    t = np.arange(n) / SR
    f = 520 * (1 - 0.45 * t / 0.16)
    w = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.35 * noise(0.16, 2)[:n]
    return (band(w, 250, 2500) * np.sin(np.pi * t / 0.16) * 0.8).astype(np.float32)


SFX = {"woof": sfx_woof, "lowbatt": sfx_lowbatt, "boom": sfx_boom, "crack": sfx_crack, "cluck": sfx_cluck, "rain": sfx_rain, "ding": sfx_ding,
       "whoosh": sfx_whoosh, "whip": lambda: sfx_whoosh(0.3), "thud": sfx_thud, "pop": sfx_pop,
       "boing": sfx_boing, "twinkle": sfx_twinkle, "step": sfx_step, "rimshot": sfx_rimshot}


def place(track, sound, t, gain):
    s0 = int(t * SR)
    if s0 < 0 or s0 >= len(track):
        return
    seg = sound[:len(track) - s0]
    track[s0:s0 + len(seg)] += seg * gain


def sfx_events(beats):
    """Which sound goes where, matched to what the animation shows."""
    ev = []
    for bi, b in enumerate(beats):
        st, dur, a = b["start"], b["end"] - b["start"], b["action"]
        if a == "jump":
            ev.append((st + 0.02, "boing", 0.32))
        elif a == "fall":
            ev += [(st, "whoosh", 0.3), (st + 0.33, "thud", 0.6)]
        elif a == "run":
            ev.append((st, "whoosh", 0.28))
            ev += [(st + 0.1 + k * 0.21, "step", 0.16) for k in range(int(dur / 0.21))]
        elif a == "walk":
            ev += [(st + 0.2 + k * 0.39, "step", 0.14) for k in range(int(dur / 0.39))]
        elif a == "arrive":
            ev += [(st + 0.1 + k * 0.39, "step", 0.16) for k in range(int(min(dur, 1.8) / 0.39))]
        elif a in ("celebrate", "dizzy"):
            ev.append((st, "twinkle", 0.2))
        if b["emotion"] == "shocked" and a == "idle":
            ev.append((st, "pop", 0.3))
        if (bi % 2 == 0 and bi + 1 < len(beats) and beats[bi + 1]["scene"] == b["scene"]
                and not b.get("silent_mode")):
            ev.append((beats[bi + 1]["start"] - 0.17, "whip", 0.2))  # matches the whip-pan cut
    for b in beats:  # sounds for the visual gags
        st, e = b["start"] + EVENT_DELAY, b.get("event", "none")
        ev += {"anvil_drop": [(st, "whoosh", 0.3), (st + 0.35, "thud", 0.7), (st + 0.4, "boing", 0.25)],
               "explosion": [(st, "boom", 0.6)], "lightning": [(st, "crack", 0.5)],
               "bullet": [(st, "whip", 0.35)], "arrows": [(st, "whip", 0.25), (st + 0.18, "whip", 0.25),
                                                          (st + 0.36, "whip", 0.25)],
               "chicken": [(st, "cluck", 0.35), (st + 0.8, "cluck", 0.3)],
               "money_rain": [(st, "twinkle", 0.25)], "confetti": [(st, "pop", 0.35), (st + 0.1, "twinkle", 0.25)],
               "question_marks": [(st, "pop", 0.3)], "lightbulb": [(st, "ding", 0.35)],
               "brawl_cloud": [(st + k * 0.28, "thud" if k % 2 else "pop", 0.3) for k in range(5)],
               "spotlight": [(st, "thud", 0.45)], "rain": [(st, "rain", 0.3)],
               "hearts": [(st, "twinkle", 0.2)],
               "phone_dies": [(st, "lowbatt", 0.35), (st + 1.55, "pop", 0.25)],
               "phone_screen": [(st + 0.35, "ding", 0.3)], "sparkles": [(st, "twinkle", 0.25)],
               "dog": [(st + 0.9, "woof", 0.4), (st + 1.25, "woof", 0.3)]}.get(e, [])
    if beats and beats[0].get("silent_mode"):
        return ev  # emotional stories end quietly: no title pop, no ba-dum-tss
    ev.append((0.02, "pop", 0.4))  # the hook title pops in
    ev.append((beats[-1]["end"] + 0.05, "rimshot", 0.38))
    return ev


def midi(m):
    return 440 * 2 ** ((m - 69) / 12)


def make_music(seconds, fmt, seed):
    """A light cartoon score: pizzicato bass, marimba arpeggios and a shaker."""
    rnd = random.Random(seed)
    bpm = 104 if fmt in ("history", "secret") else 118
    bt = 60 / bpm
    key = rnd.choice([48, 50, 53, 55])
    prog = rnd.choice([[0, 9, 5, 7], [0, 5, 7, 5], [9, 5, 0, 7], [0, 7, 9, 5]])
    out = np.zeros(int(SR * (seconds + 2)), np.float32)
    pluck = lambda m, d, g: tone(midi(m), d, 0.2, ((1, 1), (2, 0.35), (3, 0.12), (4, 0.05)), 0.003) * g
    shaker = band(noise(0.06, 5), 4000, 10000) * np.exp(-np.arange(int(SR * 0.06)) / (SR * 0.02))
    pats = [[0, 1, 2, 1, 0, 1, 2, 1], [0, 2, 1, 2, 0, 2, 1, 2], [0, 1, 2, 3, 2, 1, 0, 1]]
    t, bar = 0.0, 0
    while t < seconds:
        root = key + prog[bar % len(prog)]
        third = 3 if (root - key) % 12 in (2, 4, 9) else 4
        tones = [root, root + third, root + 7, root + 12]
        place(out, pluck(root - 12, bt * 1.6, 0.55), t, 1)
        place(out, pluck(root - 5, bt * 1.6, 0.45), t + 2 * bt, 1)
        pat = pats[(bar // 2) % len(pats)]
        for e in range(8):
            if rnd.random() < 0.12 and e % 2:
                continue  # little gaps keep it playful
            place(out, pluck(tones[pat[e]] + 12, bt * 0.9, 0.3 if e % 2 == 0 else 0.2), t + e * bt / 2, 1)
            if e % 2:
                place(out, shaker, t + e * bt / 2, 0.12)
        t += 4 * bt
        bar += 1
    root = key + prog[0]  # final chord on the tonic
    for m in (root - 12, root, root + 4, root + 7):
        place(out, pluck(m, 2.0, 0.4), t, 1)
    peak = np.abs(out).max() or 1
    return out / peak


def make_piano(seconds, seed):
    """A gentle piano score for emotional stories: broken chords, a sparse melody and a soft pad."""
    rnd = random.Random(seed)
    bt = 60 / 72
    key = rnd.choice([57, 60, 62])
    prog = [9, 5, 0, 7]  # vi - IV - I - V, the classic bittersweet loop
    out = np.zeros(int(SR * (seconds + 3)), np.float32)

    def piano(m, d, g):
        f = midi(m)
        t = np.arange(int(SR * d)) / SR
        w = sum(a * np.sin(2 * np.pi * f * h * (1 + 0.0004 * h * h) * t) * np.exp(-t * (1.2 + 0.9 * h))
                for h, a in ((1, 1.0), (2, 0.42), (3, 0.18), (4, 0.08), (5, 0.04)))
        return (w * np.minimum(1, t / 0.004) * g).astype(np.float32)

    t, bar = 0.0, 0
    while t < seconds:
        root = key + prog[bar % 4] - 12
        minor = prog[bar % 4] == 9
        chord = [root, root + (3 if minor else 4), root + 7, root + 12]
        for e, idx in enumerate([0, 2, 3, 2, 1, 2, 3, 2]):  # left hand: broken chord in eighths
            place(out, piano(chord[idx] - 12 + 12 * (idx > 0), bt * 2.5, 0.22 if e else 0.32), t + e * bt / 2, 1)
        for k in range(2 if bar % 2 == 0 else 3):  # right hand: a few singing notes
            m = rnd.choice([chord[1], chord[2], chord[3], chord[3] + 2]) + 12
            place(out, piano(m, bt * 3, 0.3), t + k * bt * (2 if bar % 2 == 0 else 1.3), 1)
        tt = np.arange(int(SR * bt * 4)) / SR  # soft pad underneath
        pad = sum(np.sin(2 * np.pi * midi(m) * tt) for m in chord[:3]) * 0.05
        pad *= np.minimum(1, tt / 0.8) * np.minimum(1, (tt[-1] - tt) / 0.8 + 1e-3)
        place(out, pad.astype(np.float32), t, 1)
        t += 4 * bt
        bar += 1
    rev = np.zeros_like(out)  # a little room reverb
    for d, g in ((0.031, 0.35), (0.067, 0.25), (0.113, 0.18), (0.197, 0.12), (0.293, 0.08)):
        k = int(SR * d)
        rev[k:] += out[:-k] * g
    out = out + rev
    return out / (np.abs(out).max() or 1)


def smooth(x, win):
    c = np.cumsum(np.concatenate([[0], x]))
    y = (c[win:] - c[:-win]) / win
    return np.concatenate([np.full(win // 2, y[0]), y, np.full(len(x) - len(y) - win // 2, y[-1])])


def silent_soundtrack(voice, beats, story):
    """No voices: room sound, weather, small sound effects, then piano when the story turns."""
    n = len(voice)
    for b in beats:
        b["silent_mode"] = True
    start = next((b["start"] for b in beats if b.get("music")), 0.0)
    music = np.zeros(n, np.float32)
    k0 = int(start * SR)
    if k0 < n:
        p = make_piano((n - k0) / SR, story.get("title", ""))[:n - k0]
        p *= np.minimum(1, np.arange(len(p)) / (SR * 2.5))  # swells in
        music[k0:k0 + len(p)] = p * 0.42
    amb = np.zeros(n, np.float32)
    rain_scenes = {i for i, sc in enumerate(story["scenes"]) if sc.get("weather") == "rain"}
    for b in beats:
        if b["scene"] in rain_scenes:
            t = b["start"]
            while t < b["end"]:
                place(amb, sfx_rain(3.0), t, 0.22 if b["start"] < start else 0.13)
                t += 2.6
    amb += band(noise(n / SR, 3), 80, 600)[:n] * 0.012  # quiet room tone
    music[-int(SR * 1.2):] *= np.linspace(1, 0, int(SR * 1.2))
    fx = np.zeros(n, np.float32)
    for t, name, gain in sfx_events(beats):
        place(fx, SFX[name](), t, gain)
    mix = music + amb + fx
    peak = np.abs(mix).max()
    if peak > 0.97:
        mix = mix * (0.97 / peak)
    return mix.astype(np.float32)


def soundtrack(voice, beats, story):
    """Voice + ducked music + sound effects."""
    if story.get("mode") == "silent":
        return silent_soundtrack(voice, beats, story)
    n = len(voice)
    tracks = [p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
    if tracks:  # your own music, if you ever add some
        music = load_audio(random.choice(tracks))
        music = np.tile(music, int(math.ceil(n / len(music))))
        music = music / (np.abs(music).max() or 1)
    else:
        music = make_music(n / SR, story.get("format", "history"), story.get("title", ""))
    music = music[:n] * (MUSIC_VOLUME * 2.2)
    env = smooth(np.abs(voice), int(SR * 0.15))
    music *= 1 - 0.6 * np.clip(env / 0.04, 0, 1)  # music dips while someone speaks
    music[:int(SR * 0.3)] *= np.linspace(0, 1, int(SR * 0.3))
    music[-int(SR * 0.5):] *= np.linspace(1, 0, int(SR * 0.5))  # short tail so the replay feels seamless
    fx = np.zeros(n, np.float32)
    for t, name, gain in sfx_events(beats):
        place(fx, SFX[name](), t, gain)
    mix = voice + music + fx
    peak = np.abs(mix).max()
    if peak > 0.97:
        mix = mix * (0.97 / peak)
    if toon_twist():
        mix = master_loudness(mix)
    return mix.astype(np.float32)


def master_loudness(mix, target=None):
    """Loud, even sound like the big channels: gentle compression, then -14 LUFS with -1.5 dB true peak."""
    target = LOUDNESS if target is None else target
    comp = "acompressor=threshold=0.125:ratio=3:attack=8:release=150:makeup=1.5"
    norm = f"loudnorm=I={target}:TP=-1.5:LRA=7"
    try:
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "in.wav", Path(d) / "out.wav"
            save_wav(mix, src)
            r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(src), "-af",
                                f"{comp},{norm}:print_format=json", "-f", "null", "-"],
                               capture_output=True, text=True, timeout=300)
            m = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
            second = (f"{comp},{norm}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
                      f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
                      f"offset={m['target_offset']}:linear=true")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", second, "-ar", str(SR), "-ac", "1",
                            str(dst)], check=True, timeout=300)
            out = load_audio(dst)
        if len(out) < len(mix):
            out = np.concatenate([out, np.zeros(len(mix) - len(out), np.float32)])
        out = out[:len(mix)]
        log(f"Sound mastered to {target:g} LUFS (was {float(m['input_i']):.1f})")
        return np.clip(out, -0.99, 0.99).astype(np.float32)
    except Exception as e:
        log(f"Loudness mastering skipped ({e})")
        return mix


def save_wav(audio, path):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((audio * 32767).astype(np.int16).tobytes())


def mouth_levels(voice, n):
    hop = SR // FPS
    lv = np.array([np.sqrt(np.mean(voice[i * hop:(i + 1) * hop] ** 2)) if i * hop < len(voice) else 0
                   for i in range(n)])
    return np.clip(lv / ((np.percentile(lv[lv > 0], 90) if np.any(lv > 0) else 1) or 1), 0, 1)


# ----------------------------------------------------------------- fonts & images
def ensure_fonts():
    FONT_DIR.mkdir(exist_ok=True)
    f = FONT_DIR / "Poppins-ExtraBold.ttf"
    if not f.exists():
        try:
            r = requests.get("https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-ExtraBold.ttf", timeout=60)
            r.raise_for_status()
            f.write_bytes(r.content)
        except Exception as e:
            log(f"Font download failed ({e}), using system font")
    latin = str(f) if f.exists() else None
    for pat in ("DejaVuSans-Bold.ttf",):
        hits = glob.glob(f"/usr/share/fonts/**/{pat}", recursive=True)
        latin = latin or (hits[0] if hits else None)
    if LANGUAGE == "sinhala":
        hits = sorted(glob.glob("/usr/share/fonts/**/NotoSansSinhala*Bold*.ttf", recursive=True) +
                      glob.glob("/usr/share/fonts/**/NotoSansSinhala*.ttf", recursive=True))
        if hits:
            return hits[0]
    return latin


_KEEP = []  # keeps pixel buffers alive for Cairo surfaces
_LIGHT = {"dir": -1, "shadow": (0.1, 0.1, 0.25)}  # set per scene from the background


def pil_to_surface(img):
    arr = np.asarray(img.convert("RGBA")).astype(np.float32)
    a = arr[..., 3:4] / 255
    pm = np.concatenate([arr[..., 2:3] * a, arr[..., 1:2] * a, arr[..., 0:1] * a, arr[..., 3:4]], axis=2)
    h, w = pm.shape[:2]
    stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, w)
    buf = bytearray(stride * h)
    np.frombuffer(buf, np.uint8).reshape(h, stride)[:, :w * 4] = pm.astype(np.uint8).reshape(h, w * 4)
    _KEEP.append(buf)
    return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, w, h, stride)


def procedural_background(seed):
    """Used only when the backgrounds/ folder is empty."""
    rnd = random.Random(seed)
    img = Image.new("RGB", (W, H))
    y = np.linspace(0, 1, H)[:, None, None]
    sky = np.array([70, 150, 235]) * (1 - y) + np.array([190, 225, 250]) * y
    img = Image.fromarray(np.repeat(sky, W, axis=1).astype(np.uint8))
    d = ImageDraw.Draw(img, "RGBA")
    horizon = int(H * 0.56)
    for _ in range(5):
        cx, cy = rnd.randint(-100, W + 100), rnd.randint(150, horizon - 350)
        for k in range(5):
            r = rnd.randint(60, 120)
            ox = rnd.randint(-150, 150)
            d.ellipse([cx + ox - r, cy - r // 1.6, cx + ox + r, cy + r // 1.6], fill=(255, 255, 255, 235))
    for i, col in enumerate([(205, 150, 140), (180, 120, 115)]):
        pts = [(0, horizon)]
        for x in range(0, W + 120, 120):
            pts.append((x, horizon - rnd.randint(60, 200) + i * 60))
        pts.append((W, horizon))
        d.polygon(pts, fill=col)
    ground = np.zeros((H - horizon, W, 3))
    gy = np.linspace(0, 1, H - horizon)[:, None]
    for c, (a, b) in enumerate([(232, 205), (205, 172), (160, 128)]):
        ground[..., c] = a * (1 - gy) + b * gy
    ground += np.random.default_rng(seed).normal(0, 4, ground.shape)
    img.paste(Image.fromarray(np.clip(ground, 0, 255).astype(np.uint8)), (0, horizon))
    d = ImageDraw.Draw(img, "RGBA")
    for side in (-1, 1):  # simple buildings on both sides, in perspective
        for k in range(4):
            x0 = W // 2 + side * (180 + k * 130)
            bw, bh = 120 + k * 40, 220 + k * 110
            col = rnd.choice([(150, 70, 60), (80, 110, 160), (170, 130, 90), (120, 90, 140)])
            xa, xb = sorted([x0, x0 + side * bw])
            d.rectangle([xa, horizon - bh, xb, horizon + 15 + k * 25], fill=col)
            d.rectangle([xa, horizon - bh, xb, horizon - bh + 25], fill=tuple(int(v * 0.7) for v in col))
    for _ in range(140):
        x, yy = rnd.randint(0, W), rnd.randint(horizon + 40, H)
        r = rnd.randint(2, 7)
        d.ellipse([x - r, yy - r * 0.6, x + r, yy + r * 0.6], fill=(150, 120, 95, 160))
    return img


def library_match(place):
    """A background from your own backgrounds/ folder whose name matches the place, if any."""
    words = set(re.findall(r"[a-z]+", place.lower()))
    best = max(BG_LIB, key=lambda k: len(words & set(k.split("_"))), default=None)
    if best and words & set(best.split("_")):
        return Image.open(random.choice(BG_LIB[best])).convert("RGB")
    return None


_bg_state = {"pollinations_ok": True, "gemini_image_models": None}


def bg_prompt(place):
    if toon_twist():
        return toon3d_prompt(place)
    return (f"Background art for a 2D cartoon, {place}. Vertical 9:16. Modern TV animation style: "
            f"clean shapes with soft cel shading, bold but simple outlines, rich saturated colors, "
            f"warm cinematic lighting with clear light direction, atmospheric depth (crisp foreground, "
            f"softer hazy distance), detailed but not cluttered. Eye-level camera, the ground or floor "
            f"fills the bottom half. Keep the centre of the floor and the whole bottom third completely clear: "
            f"no furniture, tables, tools or objects in the middle, put all props at the left and right edges "
            f"and in the far background, so characters can stand in the empty middle. "
            f"Empty scene: no people, no characters, no animals, no text, no letters, no logos.")


def toon3d_prompt(place):
    """The look of the big channels: flat cartoon characters standing in a painted 3D toon world."""
    return (f"Stylized 3D cartoon environment, {place}. Vertical 9:16 frame from a modern animated short film: "
            f"chunky simplified 3D shapes with hand-painted textures, crisp thin black ink outlines on every edge "
            f"and silhouette, bright rich saturated colours with strong contrast, clear light from one side with "
            f"coloured shadows (never muddy brown or grey). Everything in sharp focus from front to back: no fog, "
            f"no mist, no haze, no depth-of-field blur, no bokeh. Eye-level camera, a clear floor with visible "
            f"perspective fills the bottom half, the horizon a little below the middle. Keep the centre of "
            f"the floor and the whole bottom third completely clear: no furniture, tables, tools or objects in the "
            f"middle, put all props at the left and right edges and in the far background, so characters can stand "
            f"in the empty middle. Empty scene: no people, no characters, no animals, no text, no letters, no logos.")


def gemini_image_background(place):
    """Paints a background with a Gemini image model, using the same free API key."""
    import base64
    from io import BytesIO
    if _bg_state["gemini_image_models"] is None:
        try:
            r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                             params={"key": GEMINI_KEY, "pageSize": 200}, timeout=60)
            r.raise_for_status()
            names = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])
                     and "image" in m["name"] and "imagen" not in m["name"]]
            names.sort(key=lambda n: ("preview" in n, -float((re.search(r"(\d+(?:\.\d+)?)", n) or [0, 0])[1])))
            _bg_state["gemini_image_models"] = names
            log(f"Gemini image models: {', '.join(names) or 'none'}")
        except Exception as e:
            log(f"Could not list Gemini image models: {e}")
            _bg_state["gemini_image_models"] = []
    for model in list(_bg_state["gemini_image_models"]):
        for cfg in ({"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "9:16", "imageSize": "2K"}},
                    {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "9:16"}},
                    {"responseModalities": ["TEXT", "IMAGE"]}):
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  params={"key": GEMINI_KEY}, timeout=180,
                                  json={"contents": [{"parts": [{"text": bg_prompt(place)}]}], "generationConfig": cfg})
            except requests.RequestException as e:
                log(f"Gemini image {model}: {e}")
                break
            if r.status_code == 400:
                continue  # try the simpler settings
            if r.status_code in (403, 404):
                _bg_state["gemini_image_models"].remove(model)  # not on this key: don't ask again
                break
            if not r.ok:
                log(f"Gemini image {model}: HTTP {r.status_code}")
                break
            for part in r.json().get("candidates", [{}])[0].get("content", {}).get("parts", []):
                data = part.get("inlineData") or part.get("inline_data")
                if data and data.get("data"):
                    log(f"Painted background with {model}: {place}")
                    return Image.open(BytesIO(base64.b64decode(data["data"]))).convert("RGB")
            break
    return None


def pollinations_background(place):
    """Backup painter (Pollinations). Stops asking for the rest of the run if it wants payment."""
    if not _bg_state["pollinations_ok"]:
        return None
    from io import BytesIO
    url = "https://image.pollinations.ai/prompt/" + requests.utils.quote(bg_prompt(place))
    params = {"width": 1080, "height": 1920, "model": "flux", "nologo": "true", "seed": random.randint(1, 10**8)}
    headers = {"Authorization": f"Bearer {POLLINATIONS_TOKEN}"} if POLLINATIONS_TOKEN else {}
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=180)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                img = Image.open(BytesIO(r.content)).convert("RGB")
                if img.width >= 256:
                    log(f"Painted background with Pollinations: {place}")
                    return img
            log(f"Pollinations attempt {attempt + 1}: HTTP {r.status_code}")
            if r.status_code in (401, 402, 403):
                _bg_state["pollinations_ok"] = False
                return None
        except Exception as e:
            log(f"Pollinations attempt {attempt + 1} failed: {e}")
        time.sleep(17)
    return None


# Cloudflare text-to-image models, best first. "form" models take multipart fields, "json" ones a JSON body.
CF_MODELS = [("@cf/black-forest-labs/flux-2-klein-4b", "form"),
             ("@cf/black-forest-labs/flux-2-dev", "form"),
             ("@cf/black-forest-labs/flux-1-schnell", "json"),
             ("@cf/bytedance/stable-diffusion-xl-lightning", "json")]
_cf_dead = set()


def insert_prompt(desc):
    if toon_twist():
        return (f"Stylized 3D cartoon illustration with thin black ink outlines and hand-painted textures: {desc}. "
                f"Vertical 9:16 composition, rich saturated colours, warm light with violet-blue shadows, one clear "
                f"subject filling the frame, funny and expressive. No text, no letters, no logos, no realistic people.")
    return (f"Cartoon illustration in modern 2D TV animation style: {desc}. Vertical 9:16 composition, "
            f"bold clean outlines, soft cel shading, rich saturated colours, cinematic lighting, one clear subject "
            f"filling the frame, funny and expressive. No text, no letters, no logos, no realistic people.")


def insert_panel(ctx, ins, age, span):
    """The cutaway as a picture card with a gold frame in the top part of the screen: it pops in, tilts a little
    and pushes in slowly, while the characters below keep acting."""
    top, hgt = INSERT_PANEL
    pw, ph = W * 0.88, H * hgt
    age = max(0.0, age)
    k = min(1.0, age / 0.16)
    pop = 0.7 + 0.3 * k + 0.05 * math.sin(min(1.0, age / 0.3) * math.pi)
    ctx.save()
    ctx.translate(W / 2, H * top + ph / 2)
    ctx.scale(pop, pop)
    ctx.rotate(-0.012)
    ctx.translate(-pw / 2, -ph / 2)
    rrect(ctx, 8, 18, pw, ph, 46)  # soft shadow
    ctx.set_source_rgba(0, 0, 0, 0.32 * k)
    ctx.fill()
    rrect(ctx, -11, -11, pw + 22, ph + 22, 55)  # frame
    ctx.set_source_rgba(0.95, 0.75, 0.26, k)
    ctx.fill_preserve()
    ctx.set_source_rgba(*OUTLINE, k)
    ctx.set_line_width(5)
    ctx.stroke()
    ctx.save()
    rrect(ctx, 0, 0, pw, ph, 44)
    ctx.clip()
    iw, ih = ins.get_width(), ins.get_height()
    sc = max(pw / iw, ph / ih) * (1.0 + 0.06 * min(1.0, age / max(0.5, span)))
    ctx.translate(pw / 2, ph / 2)
    ctx.scale(sc, sc)
    ctx.set_source_surface(ins, -iw / 2, -ih / 2)
    ctx.get_source().set_filter(cairo.FILTER_GOOD)
    ctx.paint_with_alpha(k)
    ctx.restore()
    rrect(ctx, 0, 0, pw, ph, 44)
    ctx.set_source_rgba(*OUTLINE, k)
    ctx.set_line_width(5)
    ctx.stroke()
    ctx.restore()


def insert_image(desc):
    """A full-screen cutaway that SHOWS what the narrator is talking about."""
    if OFFLINE:
        return None
    img = cloudflare_background(desc, prompt=insert_prompt(desc), size=(768, 1344))
    if img is not None:
        log(f"Painted cutaway: {desc}")
    return img


def cloudflare_background(place, prompt=None, size=(1080, 1920)):
    """Paints a background with Cloudflare Workers AI (free daily allowance)."""
    import base64
    from io import BytesIO
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return None
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}"}
    for model, kind in CF_MODELS:
        if model in _cf_dead:
            continue
        url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{model}"
        try:
            if kind == "form":
                fields = {"prompt": prompt or bg_prompt(place), "width": str(size[0]), "height": str(size[1])}
                r = requests.post(url, headers=headers, timeout=180,
                                  files={k: (None, v) for k, v in fields.items()})
            else:
                body = {"prompt": prompt or bg_prompt(place), "width": 768, "height": 1344}
                if "schnell" in model:
                    body = {"prompt": prompt or bg_prompt(place), "steps": 8}
                r = requests.post(url, headers=headers, json=body, timeout=180)
        except requests.RequestException as e:
            log(f"Cloudflare {model}: {e}")
            continue
        if r.status_code in (400, 404, 405):
            log(f"Cloudflare {model} not usable here (HTTP {r.status_code}), trying the next model")
            _cf_dead.add(model)
            continue
        if r.status_code in (401, 403):
            log(f"Cloudflare refused the token (HTTP {r.status_code}). Check CF_ACCOUNT_ID and CF_API_TOKEN.")
            return None
        if r.status_code == 429:
            log("Cloudflare daily free allowance used up, trying another painter")
            return None
        if not r.ok:
            log(f"Cloudflare {model}: HTTP {r.status_code}")
            continue
        try:
            if r.headers.get("content-type", "").startswith("image"):
                raw = r.content
            else:
                res = r.json().get("result", {})
                data = res.get("image") if isinstance(res, dict) else None
                if not data:
                    raise ValueError("no image in reply")
                raw = (requests.get(data, timeout=120).content if str(data).startswith("http")
                       else base64.b64decode(data))
            img = Image.open(BytesIO(raw)).convert("RGB")
            log(f"Painted background with Cloudflare {model.split('/')[-1]}: {place}")
            return img
        except Exception as e:
            log(f"Cloudflare {model} reply unreadable: {e}")
    return None


def ai_background(place):
    return cloudflare_background(place) or gemini_image_background(place) or pollinations_background(place)


def slug(place):
    return "_".join(re.findall(r"[a-z0-9]+", place.lower()))[:60] or "place"


_STYLE_LIB = {}
LIGHT_WORDS = {"day": ", in bright clear daylight", "golden": ", at golden hour sunset: low warm sun, long shadows, peach and violet sky",
               "night": ", at night: deep blue sky, soft moonlight, warm glowing windows and street lamps"}


def load_background(place, seed, light="day"):
    """Reuses saved backgrounds once a place has 3 of them, otherwise paints and saves a new one."""
    key = slug(place) + ("" if light == "day" or not toon_twist() else f"_{light}")
    place = place + (LIGHT_WORDS.get(light, "") if toon_twist() else "")
    bg_dir, lib = BG_DIR, BG_LIB
    if toon_twist():  # the 3D-world backgrounds have their own library
        bg_dir = BG_DIR / BG_STYLE
        if not _STYLE_LIB:
            for p_ in sorted(bg_dir.glob("*")):
                if p_.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                    _STYLE_LIB.setdefault(re.sub(r"[_-]?\d+$", "", p_.stem).lower(), []).append(p_)
            _STYLE_LIB.setdefault("", [])
        lib = _STYLE_LIB
    saved = lib.get(key, [])
    img = Image.open(random.choice(saved)).convert("RGB") if len(saved) >= 3 else None
    if img is None and not OFFLINE:
        img = ai_background(place)
        if img is not None:
            img = img.crop((0, 0, img.width, int(img.height * 0.95)))  # trims any corner watermark
            bg_dir.mkdir(parents=True, exist_ok=True)
            path = bg_dir / f"{key}_{len(saved) + 1}.jpg"
            img.save(path, quality=90)
            lib.setdefault(key, []).append(path)
    if img is None:
        img = library_match(place)
    if img is not None:
        pass
    else:
        log("Using the simple built-in background")
        img = procedural_background(seed)
    sc = max(BG_W / img.width, BG_H / img.height)
    img = img.resize((math.ceil(img.width * sc), math.ceil(img.height * sc)), Image.LANCZOS)
    l, t = (img.width - BG_W) // 2, (img.height - BG_H) // 2
    img = img.crop((l, t, l + BG_W, t + BG_H))
    if sc > 1.05:  # was enlarged: bring back crisp edges
        img = img.filter(ImageFilter.UnsharpMask(radius=2.2, percent=90, threshold=2))
    # depth of field: closer shots see a blurrier background
    radii = set(BLUR_FOR.values()) | (set(BLUR_STAGE.values()) if toon_twist() else set())
    out = {r: pil_to_surface(img.filter(ImageFilter.GaussianBlur(r)) if r else img) for r in radii}
    out["stats"] = scene_light(img)
    return out


def scene_light(img):
    """Reads the background: its overall colour, the ground colour, and which side the light comes from."""
    a = np.asarray(img.resize((64, 64)), np.float32) / 255
    sky, ground = a[:28], a[40:]
    lum = sky.mean(axis=2)
    side = 1 if lum[:, 32:].mean() > lum[:, :32].mean() else -1
    avg = tuple(float(v) for v in a.reshape(-1, 3).mean(axis=0))
    grd = tuple(float(v) for v in ground.reshape(-1, 3).mean(axis=0))
    px = a.reshape(-1, 3)
    lum_all = px @ np.array([0.3, 0.59, 0.11], np.float32)
    order = np.argsort(lum_all)
    key = tuple(float(v) for v in px[order[-len(order) // 20:]].mean(axis=0))  # the brightest 5 %: the light
    dark = px[order[:len(order) // 3]].mean(axis=0)
    shade = tuple(float(v) for v in 0.5 * dark + 0.5 * np.array([0.32, 0.28, 0.62]))  # violet-blue, never brown
    return {"avg": avg, "ground": grd, "light": side, "bright": float(a.mean()), "key": key, "shade": shade}


# ----------------------------------------------------------------- 4. character drawing
def ellipse(ctx, cx, cy, rx, ry):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(rx, ry)
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()


def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def fill_stroke(ctx, rgb, lw=7):
    ctx.set_source_rgb(*rgb)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(lw)
    ctx.stroke()


def line(ctx, pts, lw, rgb=OUTLINE):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.set_source_rgb(*rgb)
    ctx.set_line_width(lw)
    ctx.stroke()


def draw_hat(ctx, look, cy, R, face):
    hat, col = look["hat"], hex_rgb(look.get("hat_color"), (0.3, 0.25, 0.3))
    band = tuple(c * 0.6 for c in col)
    if hat == "cowboy":
        top = cy - R * 0.62
        ctx.move_to(-R * 0.62, top)
        ctx.curve_to(-R * 0.7, top - R * 0.6, -R * 0.25, top - R * 0.78, 0, top - R * 0.55)
        ctx.curve_to(R * 0.25, top - R * 0.78, R * 0.7, top - R * 0.6, R * 0.62, top)
        ctx.close_path()
        fill_stroke(ctx, col)
        ctx.rectangle(-R * 0.62, top - R * 0.17, R * 1.24, R * 0.15)
        ctx.set_source_rgb(*band)
        ctx.fill()
        ctx.move_to(-R * 1.55, top + R * 0.02)
        ctx.curve_to(-R * 0.9, top + R * 0.22, R * 0.9, top + R * 0.22, R * 1.55, top + R * 0.02)
        ctx.curve_to(R * 1.2, top - R * 0.16, -R * 1.2, top - R * 0.16, -R * 1.55, top + R * 0.02)
        fill_stroke(ctx, col)
    elif hat == "cap":
        ctx.arc(0, cy - R * 0.32, R * 0.98, math.pi * 1.03, math.pi * 1.97)
        ctx.close_path()
        fill_stroke(ctx, col)
        d = face if face else 1
        ellipse(ctx, d * R * 0.75, cy - R * 0.36, R * 0.6, R * 0.13)
        fill_stroke(ctx, band)
    elif hat == "tophat":
        rrect(ctx, -R * 0.55, cy - R * 1.75, R * 1.1, R * 1.15, 10)
        fill_stroke(ctx, col)
        ctx.rectangle(-R * 0.55, cy - R * 0.85, R * 1.1, R * 0.18)
        ctx.set_source_rgb(0.75, 0.15, 0.2)
        ctx.fill()
        ellipse(ctx, 0, cy - R * 0.62, R * 1.0, R * 0.16)
        fill_stroke(ctx, col)
    elif hat == "beanie":
        ctx.arc(0, cy - R * 0.25, R * 1.0, math.pi, 2 * math.pi)
        ctx.close_path()
        fill_stroke(ctx, col)
        rrect(ctx, -R * 1.03, cy - R * 0.42, R * 2.06, R * 0.3, 14)
        fill_stroke(ctx, band)
        ctx.arc(0, cy - R * 1.28, R * 0.18, 0, 2 * math.pi)
        fill_stroke(ctx, band)
    elif hat == "helmet":
        ctx.arc(0, cy - R * 0.2, R * 1.04, math.pi, 2 * math.pi)
        ctx.close_path()
        hg = cairo.LinearGradient(-R, 0, R, 0)
        hg.add_color_stop_rgb(0, *[min(1, c * 1.25) for c in col])
        hg.add_color_stop_rgb(1, *band)
        ctx.set_source(hg)
        ctx.fill_preserve()
        ctx.set_source_rgb(*OUTLINE)
        ctx.set_line_width(7)
        ctx.stroke()
        rrect(ctx, -R * 1.08, cy - R * 0.32, R * 2.16, R * 0.2, 8)
        fill_stroke(ctx, band)
        if not look.get("glasses"):
            ctx.rectangle(-R * 0.07, cy - R * 0.3, R * 0.14, R * 0.55)  # nose guard
            fill_stroke(ctx, band, 5)
    elif hat == "police":  # a peaked cap: wide flat top, band, shiny visor, gold badge
        ctx.move_to(-R * 0.9, cy - R * 0.8)
        ctx.curve_to(-R * 1.25, cy - R * 1.42, R * 1.25, cy - R * 1.42, R * 0.9, cy - R * 0.8)
        ctx.close_path()
        fill_stroke(ctx, col)
        rrect(ctx, -R * 0.9, cy - R * 0.88, R * 1.8, R * 0.26, 8)
        fill_stroke(ctx, band)
        d = face if face else 0
        ellipse(ctx, d * R * 0.3, cy - R * 0.58, R * 0.8, R * 0.13)
        fill_stroke(ctx, (0.1, 0.1, 0.14))
        ctx.arc(d * R * 0.3, cy - R * 1.02, R * 0.13, 0, 2 * math.pi)
        fill_stroke(ctx, (0.96, 0.78, 0.25), 4)
    elif hat == "straw":  # a farmer's straw hat
        rrect(ctx, -R * 0.62, cy - R * 1.28, R * 1.24, R * 0.75, 26)
        fill_stroke(ctx, col)
        ctx.rectangle(-R * 0.6, cy - R * 0.82, R * 1.2, R * 0.16)
        ctx.set_source_rgb(0.75, 0.2, 0.2)
        ctx.fill()
        ellipse(ctx, 0, cy - R * 0.6, R * 1.5, R * 0.2)
        fill_stroke(ctx, col)
        ctx.set_source_rgba(*band, 0.5)
        ctx.set_line_width(3)
        for k in (-2, -1, 0, 1, 2):
            ctx.move_to(k * R * 0.45, cy - R * 0.72)
            ctx.line_to(k * R * 0.52, cy - R * 0.48)
            ctx.stroke()
    elif hat == "pirate":
        top = cy - R * 0.55
        ctx.move_to(-R * 1.35, top)
        ctx.curve_to(-R * 1.1, top - R * 0.9, -R * 0.4, top - R * 0.55, 0, top - R * 0.85)
        ctx.curve_to(R * 0.4, top - R * 0.55, R * 1.1, top - R * 0.9, R * 1.35, top)
        ctx.curve_to(R * 0.6, top + R * 0.22, -R * 0.6, top + R * 0.22, -R * 1.35, top)
        fill_stroke(ctx, col)
        ctx.move_to(-R * 1.2, top - R * 0.08)
        ctx.curve_to(-R * 0.5, top + R * 0.1, R * 0.5, top + R * 0.1, R * 1.2, top - R * 0.08)
        ctx.set_source_rgb(0.95, 0.8, 0.3)
        ctx.set_line_width(7)
        ctx.stroke()
    elif hat == "chef":
        rrect(ctx, -R * 0.62, cy - R * 0.95, R * 1.24, R * 0.4, 10)
        fill_stroke(ctx, (1, 1, 1))
        for bx, by, br in ((-R * 0.45, -R * 1.25, R * 0.38), (R * 0.45, -R * 1.25, R * 0.38), (0, -R * 1.45, R * 0.45)):
            ctx.arc(bx, cy + by, br, 0, 2 * math.pi)
            fill_stroke(ctx, (1, 1, 1))
        ctx.rectangle(-R * 0.58, cy - R * 1.2, R * 1.16, R * 0.3)
        ctx.set_source_rgb(1, 1, 1)
        ctx.fill()
    elif hat == "wizard":
        ctx.move_to(-R * 0.75, cy - R * 0.6)
        ctx.curve_to(-R * 0.3, cy - R * 1.4, R * 0.1, cy - R * 2.0, R * 0.45, cy - R * 2.25)
        ctx.curve_to(R * 0.3, cy - R * 1.6, R * 0.55, cy - R * 1.0, R * 0.75, cy - R * 0.6)
        ctx.close_path()
        fill_stroke(ctx, col)
        ellipse(ctx, 0, cy - R * 0.6, R * 1.25, R * 0.18)
        fill_stroke(ctx, col)
        for sx, sy in ((-R * 0.2, -R * 1.0), (R * 0.25, -R * 1.45)):
            star(ctx, sx, cy + sy, R * 0.13)
    elif hat == "headband":
        rrect(ctx, -R * 1.02, cy - R * 0.52, R * 2.04, R * 0.22, 8)
        fill_stroke(ctx, col)
        d = -(face or 1)
        ctx.move_to(d * R * 0.95, cy - R * 0.45)
        ctx.curve_to(d * R * 1.35, cy - R * 0.5, d * R * 1.5, cy - R * 0.2, d * R * 1.7, cy - R * 0.1)
        ctx.curve_to(d * R * 1.45, cy - R * 0.32, d * R * 1.3, cy - R * 0.38, d * R * 0.95, cy - R * 0.32)
        fill_stroke(ctx, col, 5)
    elif hat == "crown":
        b = cy - R * 0.7
        ctx.move_to(-R * 0.65, b)
        for i, x in enumerate(np.linspace(-0.65, 0.65, 7)):
            ctx.line_to(x * R, b - (R * 0.55 if i % 2 == 0 else R * 0.25))
        ctx.line_to(R * 0.65, b)
        ctx.close_path()
        fill_stroke(ctx, (0.98, 0.78, 0.2))
        for x in (-0.65, 0, 0.65):
            ctx.arc(x * R, b - R * 0.6, R * 0.08, 0, 2 * math.pi)
            fill_stroke(ctx, (0.85, 0.15, 0.25), 4)


def draw_eyes_and_brows(ctx, emo, cy, R, face, blink):
    ex = [-R * 0.36 + face * R * 0.13, R * 0.36 + face * R * 0.13]
    ey = cy - R * 0.02
    for i, x in enumerate(ex):
        side = -1 if i == 0 else 1  # -1 = left eye
        if blink:
            line(ctx, [(x - 15, ey), (x + 15, ey)], 7)
        elif emo == "happy":
            ctx.arc(x, ey + 6, 14, math.pi * 1.1, math.pi * 1.9)
            ctx.set_source_rgb(*OUTLINE)
            ctx.set_line_width(8)
            ctx.stroke()
        elif emo == "crying":  # squeezed shut
            ctx.arc(x, ey - 2, 14, math.pi * 0.15, math.pi * 0.85)
            ctx.set_source_rgb(*OUTLINE)
            ctx.set_line_width(8)
            ctx.stroke()
        elif emo == "shocked":
            ctx.arc(x, ey, 22, 0, 2 * math.pi)
            fill_stroke(ctx, (1, 1, 1), 6)
            ctx.arc(x + face * 4, ey, 7, 0, 2 * math.pi)
            ctx.set_source_rgb(*OUTLINE)
            ctx.fill()
        else:
            ellipse(ctx, x + face * 3, ey + 3, 9, 13)
            ctx.set_source_rgb(*OUTLINE)
            ctx.fill()
            if emo in ("neutral", "smug", "angry", "sad"):  # heavy upper lid = the "cool" look
                tilt = {"angry": 6 * side, "sad": -6 * side, "smug": 3, "neutral": 0}[emo]
                line(ctx, [(x - 17, ey - 3 + tilt), (x + 17, ey - 3 - tilt)], 8)
        # eyebrows
        by = ey - R * 0.38
        if emo == "angry":
            line(ctx, [(x - side * 22, by - 10), (x + side * 18, by + 10)], 10)
        elif emo in ("sad", "nervous", "crying"):
            line(ctx, [(x - side * 22, by + 8), (x + side * 18, by - 8)], 10)
        elif emo == "shocked":
            ctx.arc(x, by + 2, 22, math.pi * 1.15, math.pi * 1.85)
            ctx.set_source_rgb(*OUTLINE)
            ctx.set_line_width(10)
            ctx.stroke()
        elif emo == "smug" and side == 1:
            line(ctx, [(x - 20, by - 8), (x + 20, by - 14)], 10)
        else:
            line(ctx, [(x - 20, by), (x + 20, by - 2)], 10)


def draw_mouth(ctx, emo, cy, R, face, mouth, talking, t=0.0):
    mx, my = face * R * 0.12, cy + R * 0.47
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if talking and mouth > 0.08:
        # a few mouth shapes, like real speech: "ah" (open), "ee" (wide), "oo" (round)
        shape = (0, 1, 0, 2)[int(t * 11) % 4] if mouth > 0.25 else 0
        rx, ry = ((16 + 8 * mouth, 5 + 20 * mouth), (24 + 6 * mouth, 4 + 11 * mouth),
                  (10 + 4 * mouth, 8 + 15 * mouth))[shape]
        ellipse(ctx, mx, my, rx, ry)
        fill_stroke(ctx, (0.45, 0.1, 0.15), 5)
        if ry > 14:  # the tongue shows in a wide-open mouth
            ctx.save()
            ellipse(ctx, mx, my, rx - 3, ry - 3)
            ctx.clip()
            ellipse(ctx, mx, my + ry * 0.75, rx * 0.7, ry * 0.45)
            ctx.set_source_rgb(0.92, 0.42, 0.45)
            ctx.fill()
            ctx.restore()
    elif emo == "happy":
        ctx.move_to(mx - 26, my - 6)
        ctx.curve_to(mx - 16, my + 22, mx + 16, my + 22, mx + 26, my - 6)
        ctx.close_path()
        fill_stroke(ctx, (0.45, 0.1, 0.15), 5)
    elif emo == "shocked":
        ellipse(ctx, mx, my + 4, 11, 16)
        fill_stroke(ctx, (0.45, 0.1, 0.15), 5)
    elif emo == "crying":  # wobbly open frown
        ctx.move_to(mx - 22, my + 10)
        ctx.curve_to(mx - 12, my - 10, mx + 12, my - 10, mx + 22, my + 10)
        ctx.curve_to(mx + 8, my + 4, mx - 8, my + 4, mx - 22, my + 10)
        fill_stroke(ctx, (0.45, 0.1, 0.15), 5)
    elif emo in ("sad", "angry"):
        ctx.arc(mx, my + 18, 18, math.pi * 1.2, math.pi * 1.8)
        ctx.set_source_rgb(*OUTLINE)
        ctx.set_line_width(7)
        ctx.stroke()
    elif emo == "smug":
        line(ctx, [(mx - 18, my + 2), (mx + 8, my + 2), (mx + 20, my - 8)], 7)
    elif emo == "nervous":
        pts = [(mx - 22 + i * 11, my + (4 if i % 2 else -4)) for i in range(5)]
        line(ctx, pts, 6)
    else:
        line(ctx, [(mx - 16, my), (mx + 16, my)], 7)


def run_exit_dir(pos, acts):
    """Which way the runners of this moment leave the picture: the side they are nearer to, all together."""
    xs_ = [x for n, x in pos.items() if acts[n][0] == "run"]
    return 1 if not xs_ or sum(xs_) / len(xs_) >= W / 2 else -1


def group_dir(pos, acts, action, scene=None, before=None):
    """Which way everybody doing this action faces: the side they are nearer to (pages may replace this).
    before = what everyone did on the line before, in the same place. None/0 = each person's usual facing."""
    xs_ = [x for n, x in pos.items() if acts[n][0] == action]
    return 1 if not xs_ or sum(xs_) / len(xs_) >= W / 2 else -1


def char_shift(action, at, face):
    """How far a walking or running character has moved sideways."""
    f = face or 1
    if action == "walk":
        return f * min(at * 150, 320)
    if action == "run":
        return f * min(at * 480, 520)
    return 0.0


def pose(action, at, t, talking, face, breathe):
    """Where legs and hands go for each action. at = seconds since the action started."""
    f = face or 1
    p = {"legs": [(-26, -12), (26, -12)], "hands": [(-92, -322 + breathe), (92, -322 + breathe)],
         "rot": 0.0, "dy": 0.0, "dx": 0.0, "front": None, "extras": []}
    side_i = 0 if f < 0 else 1
    if talking and action in ("idle", "tremble", "dizzy"):
        p["hands"][side_i] = (f * 120, -420 + math.sin(t * 6) * 18)
    if action == "walk":
        ph = at * 8
        sw = math.sin(ph) * 45
        p["legs"] = [(-26 + sw, -12 - max(0, math.cos(ph)) * 18), (26 - sw, -12 - max(0, -math.cos(ph)) * 18)]
        p["hands"] = [(-92 - sw * 0.7, -322), (92 + sw * 0.7, -322)]
        p["dy"] = abs(math.sin(ph)) * 8
    elif action == "run":
        ph = at * 15
        sw = math.sin(ph) * 75
        p["legs"] = [(-20 + sw, -12 - max(0, math.cos(ph)) * 45), (20 - sw, -12 - max(0, -math.cos(ph)) * 45)]
        p["hands"] = [(-60 - sw, -400), (60 + sw, -400)]
        p["rot"] = 0.2 * f
        p["dy"] = abs(math.sin(ph)) * 18
        p["extras"].append("speed")
    elif action == "jump":
        h = abs(math.sin(at * 4.5))
        p["dy"] = h * 150
        p["hands"] = [(-120, -560), (120, -560)]
        if h > 0.2:
            p["legs"] = [(-40, -50), (40, -50)]
    elif action == "fall":
        k = min(1, at / 0.35)
        bounce = math.sin(min(1, max(0, (at - 0.35) / 0.3)) * math.pi) * 0.08
        p["rot"] = f * (k * math.pi / 2 - bounce)
        p["dy"] = k * 62
        p["hands"] = [(-140, -520 + 60 * math.sin(at * 20) * (1 - k)), (140, -500)]
        if 0.3 < at < 1.0:
            p["extras"].append("dust")
    elif action == "point":
        p["hands"][side_i] = (f * 205, -470)
    elif action == "shrug":
        p["hands"] = [(-135, -470), (135, -470)]
        p["dy"] = 6
    elif action == "facepalm":
        p["front"] = side_i
    elif action == "tremble":
        p["dx"] = math.sin(t * 60) * 5
        k = math.sin(t * 50) * 5
        p["legs"] = [(-14 + k, -12), (14 - k, -12)]
        p["extras"].append("shake")
    elif action == "dizzy":
        p["rot"] = 0.12 * math.sin(at * 3)
        p["extras"].append("stars")
    elif action == "hug":
        p["hands"] = [(f * 120 - 30, -430), (f * 175, -470)]
        p["rot"] = 0.06 * f
    elif action == "celebrate":
        w = math.sin(at * 10) * 25
        p["hands"] = [(-120 + w, -600), (120 - w, -600)]
        p["dy"] = abs(math.sin(at * 6)) * 40
    return p


def star(ctx, x, y, r):
    ctx.move_to(x, y - r)
    for k in range(1, 10):
        a = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        ctx.line_to(x + rr * math.cos(a), y + rr * math.sin(a))
    ctx.close_path()
    fill_stroke(ctx, (1, 0.85, 0.2), 4)


def ik(ax, ay, bx, by, l1, l2, bend):
    """Two-bone joint (elbow/knee) position so a limb of lengths l1+l2 reaches from a to b."""
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1e-6
    reach = l1 + l2 - 1e-3
    if d > reach:
        bx, by, d = ax + dx / d * reach, ay + dy / d * reach, reach
    d = max(d, abs(l1 - l2) + 1e-3)
    a = math.atan2(by - ay, bx - ax)
    off = math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
    ang = a + bend * off
    return (ax + l1 * math.cos(ang), ay + l1 * math.sin(ang)), (bx, by)


# ----------------------------------------------------------------- props (grip at 0,0)
def _p_sword(ctx, t):
    rrect(ctx, -34, -9, 52, 18, 6)
    fill_stroke(ctx, (0.15, 0.12, 0.2), 4)
    for k in range(3):
        line(ctx, [(-28 + k * 16, -8), (-20 + k * 16, 8)], 3, (0.6, 0.15, 0.2))
    ellipse(ctx, 22, 0, 7, 22)
    fill_stroke(ctx, (0.85, 0.7, 0.25), 4)
    ctx.move_to(29, -7)
    ctx.curve_to(110, -13, 170, -12, 222, -2)
    ctx.line_to(29, 7)
    ctx.close_path()
    fill_stroke(ctx, (0.86, 0.89, 0.93), 4)
    line(ctx, [(34, -3), (200, -5)], 2, (1, 1, 1))


def _p_revolver(ctx, t):
    ctx.move_to(-6, -6)
    ctx.line_to(14, -6)
    ctx.line_to(4, 42)
    ctx.line_to(-20, 38)
    ctx.close_path()
    fill_stroke(ctx, (0.45, 0.28, 0.15), 4)
    rrect(ctx, -10, -28, 52, 26, 7)
    fill_stroke(ctx, (0.35, 0.36, 0.4), 4)
    ellipse(ctx, 16, -15, 15, 13)
    fill_stroke(ctx, (0.45, 0.46, 0.5), 4)
    rrect(ctx, 38, -26, 58, 12, 4)
    fill_stroke(ctx, (0.3, 0.31, 0.35), 4)


def _p_mug(ctx, t):
    ctx.arc(24, -28, 13, -math.pi / 2, math.pi / 2)
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(7)
    ctx.stroke()
    rrect(ctx, -22, -52, 44, 50, 9)
    fill_stroke(ctx, (0.95, 0.95, 0.9), 5)
    rrect(ctx, -18, -48, 36, 10, 4)
    ctx.set_source_rgb(0.4, 0.22, 0.1)
    ctx.fill()
    for k in (-8, 6):
        y = -62 - 6 * math.sin(t * 3 + k)
        line(ctx, [(k, -58), (k + 5, y - 10), (k, y - 22)], 3, (1, 1, 1))


def _p_phone(ctx, t):
    rrect(ctx, -17, -64, 34, 62, 8)
    fill_stroke(ctx, (0.12, 0.12, 0.16), 4)
    rrect(ctx, -12, -58, 24, 48, 4)
    ctx.set_source_rgb(0.45, 0.75, 1)
    ctx.fill()


def _p_book(ctx, t):
    rrect(ctx, -28, -62, 56, 70, 5)
    fill_stroke(ctx, (0.55, 0.15, 0.2), 5)
    ctx.rectangle(-20, -56, 6, 58)
    ctx.set_source_rgb(0.95, 0.9, 0.75)
    ctx.fill()


def _p_scroll(ctx, t):
    ctx.rectangle(-30, -62, 60, 56)
    fill_stroke(ctx, (0.98, 0.92, 0.75), 4)
    for k in range(3):
        line(ctx, [(-20, -48 + k * 14), (18, -48 + k * 14)], 3, (0.55, 0.42, 0.3))
    for y in (-64, -4):
        rrect(ctx, -36, y - 7, 72, 14, 7)
        fill_stroke(ctx, (0.9, 0.75, 0.5), 4)


def _p_torch(ctx, t):
    line(ctx, [(0, 28), (0, -70)], 12, (0.45, 0.28, 0.15))
    fl = 1 + 0.12 * math.sin(t * 17)
    ctx.move_to(0, -150 * fl)
    ctx.curve_to(30, -110, 26, -76, 0, -70)
    ctx.curve_to(-26, -76, -30, -110, 0, -150 * fl)
    fill_stroke(ctx, (1, 0.55, 0.1), 4)
    ellipse(ctx, 0, -92, 10, 18)
    ctx.set_source_rgb(1, 0.9, 0.3)
    ctx.fill()


def _p_shield(ctx, t):
    ctx.arc(0, -10, 74, 0, 2 * math.pi)
    fill_stroke(ctx, (0.62, 0.15, 0.17), 6)
    ctx.arc(0, -10, 56, 0, 2 * math.pi)
    ctx.set_source_rgb(0.85, 0.7, 0.25)
    ctx.set_line_width(8)
    ctx.stroke()
    ctx.arc(0, -10, 16, 0, 2 * math.pi)
    fill_stroke(ctx, (0.8, 0.8, 0.85), 4)


def _p_money_bag(ctx, t):
    ctx.move_to(-10, 4)
    ctx.curve_to(-60, 30, -52, 96, 0, 96)
    ctx.curve_to(52, 96, 60, 30, 10, 4)
    ctx.close_path()
    fill_stroke(ctx, (0.8, 0.65, 0.4), 5)
    line(ctx, [(-14, 8), (14, 8)], 6, (0.45, 0.3, 0.15))
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(46)
    ctx.move_to(-13, 76)
    ctx.set_source_rgb(0.2, 0.45, 0.2)
    ctx.show_text("$")


def _p_spear(ctx, t):
    line(ctx, [(-120, 0), (210, 0)], 10, (0.45, 0.28, 0.15))
    ctx.move_to(205, -15)
    ctx.line_to(262, 0)
    ctx.line_to(205, 15)
    ctx.close_path()
    fill_stroke(ctx, (0.8, 0.82, 0.86), 4)


def _p_broom(ctx, t):
    line(ctx, [(-40, 0), (170, 0)], 10, (0.6, 0.4, 0.2))
    ctx.move_to(165, -12)
    ctx.line_to(235, -30)
    ctx.line_to(235, 30)
    ctx.line_to(165, 12)
    ctx.close_path()
    fill_stroke(ctx, (0.9, 0.75, 0.35), 4)


def _p_magnifier(ctx, t):
    line(ctx, [(-10, 0), (60, 0)], 14, (0.25, 0.18, 0.12))
    ctx.arc(98, 0, 36, 0, 2 * math.pi)
    ctx.set_source_rgba(0.75, 0.9, 1, 0.55)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(9)
    ctx.stroke()


def _p_lantern(ctx, t):
    line(ctx, [(0, 0), (0, 22)], 4)
    rrect(ctx, -22, 22, 44, 58, 8)
    ctx.set_source_rgba(1, 0.85, 0.35, 0.9)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(5)
    ctx.stroke()
    g = cairo.RadialGradient(0, 50, 5, 0, 50, 90)
    g.add_color_stop_rgba(0, 1, 0.9, 0.5, 0.35)
    g.add_color_stop_rgba(1, 1, 0.9, 0.5, 0)
    ctx.arc(0, 50, 90, 0, 2 * math.pi)
    ctx.set_source(g)
    ctx.fill()


def _p_flag(ctx, t):
    line(ctx, [(0, 25), (0, -230)], 9, (0.45, 0.28, 0.15))
    w = math.sin(t * 6) * 10
    ctx.move_to(4, -228)
    ctx.curve_to(40, -238 + w, 80, -218 - w, 120, -228 + w)
    ctx.line_to(120, -168 + w)
    ctx.curve_to(80, -158 - w, 40, -178 + w, 4, -168)
    ctx.close_path()
    fill_stroke(ctx, (0.9, 0.25, 0.25), 4)


def _p_bone(ctx, t):
    rrect(ctx, 0, -10, 120, 20, 8)
    fill_stroke(ctx, (0.97, 0.95, 0.88), 4)
    for x in (0, 120):
        for y in (-12, 12):
            ctx.arc(x, y, 14, 0, 2 * math.pi)
            fill_stroke(ctx, (0.97, 0.95, 0.88), 4)


def _p_fish(ctx, t):
    ellipse(ctx, 70, 0, 62, 26)
    fill_stroke(ctx, (0.45, 0.65, 0.85), 4)
    ctx.move_to(8, 0)
    ctx.line_to(-24, -24)
    ctx.line_to(-24, 24)
    ctx.close_path()
    fill_stroke(ctx, (0.35, 0.55, 0.78), 4)
    ctx.arc(110, -6, 5, 0, 2 * math.pi)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()


def _p_pizza(ctx, t):
    ctx.move_to(-36, -60)
    ctx.line_to(36, -60)
    ctx.line_to(0, 20)
    ctx.close_path()
    fill_stroke(ctx, (1, 0.8, 0.35), 4)
    rrect(ctx, -40, -70, 80, 16, 8)
    fill_stroke(ctx, (0.85, 0.55, 0.25), 4)
    for x, y in ((-10, -38), (10, -24), (-2, -6)):
        ctx.arc(x, y, 7, 0, 2 * math.pi)
        ctx.set_source_rgb(0.8, 0.2, 0.15)
        ctx.fill()


def _p_ice_cream(ctx, t):
    ctx.move_to(-22, -30)
    ctx.line_to(22, -30)
    ctx.line_to(0, 30)
    ctx.close_path()
    fill_stroke(ctx, (0.9, 0.7, 0.4), 4)
    ctx.arc(0, -46, 26, 0, 2 * math.pi)
    fill_stroke(ctx, (1, 0.75, 0.85), 4)


def _p_map(ctx, t):
    ctx.rectangle(-40, -70, 80, 66)
    fill_stroke(ctx, (0.96, 0.9, 0.72), 4)
    ctx.set_dash([6, 6])
    line(ctx, [(-28, -18), (-6, -40), (14, -26)], 3, (0.55, 0.3, 0.2))
    ctx.set_dash([])
    line(ctx, [(18, -36), (30, -24)], 4, (0.8, 0.15, 0.15))
    line(ctx, [(30, -36), (18, -24)], 4, (0.8, 0.15, 0.15))


def _p_bow(ctx, t):
    ctx.arc(0, 0, 110, -1.1, 1.1)
    ctx.set_source_rgb(0.5, 0.3, 0.15)
    ctx.set_line_width(9)
    ctx.stroke()
    line(ctx, [(110 * math.cos(-1.1), 110 * math.sin(-1.1)), (110 * math.cos(1.1), 110 * math.sin(1.1))], 2,
         (0.9, 0.9, 0.9))


def _p_coin(ctx, t):
    ellipse(ctx, 0, -14, 18 * abs(math.cos(t * 3)) + 3, 18)
    fill_stroke(ctx, (0.98, 0.8, 0.2), 4)


# name: (draw function, how it sits in the hand: along the forearm / upright / level / hanging)
def _p_umbrella(ctx, t):
    """Held by the handle; the canopy opens high above the head, wide enough for two."""
    line(ctx, [(0, 10), (0, -400)], 9, (0.25, 0.22, 0.22))
    ctx.arc(-16, 10, 16, 0, math.pi)  # J-shaped handle
    ctx.set_source_rgb(0.35, 0.22, 0.15)
    ctx.set_line_width(10)
    ctx.stroke()
    top, rx, ry = -470, 250, 125
    ctx.move_to(-rx, top + 40)
    ctx.curve_to(-rx, top - ry, rx, top - ry, rx, top + 40)
    for k in range(6, 0, -1):  # scalloped rim
        x1 = -rx + (k - 1) * rx / 3
        ctx.curve_to(x1 + rx / 3 - 10, top + 62, x1 + 10, top + 62, x1, top + 40)
    ctx.close_path()
    g = cairo.LinearGradient(-rx, 0, rx, 0)
    g.add_color_stop_rgb(0, 0.55, 0.12, 0.16)
    g.add_color_stop_rgb(0.45, 0.85, 0.22, 0.25)
    g.add_color_stop_rgb(1, 0.5, 0.1, 0.14)
    ctx.set_source(g)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(7)
    ctx.stroke()
    for k in (-2, -1, 0, 1, 2):  # ribs
        line(ctx, [(0, top - ry * 0.72), (k * rx / 3, top + 46)], 3, (0.35, 0.06, 0.1))
    line(ctx, [(0, top - ry * 0.74), (0, top - ry * 0.74 - 34)], 7)


def _p_cake(ctx, t):
    rrect(ctx, -46, -40, 92, 40, 10)
    fill_stroke(ctx, (0.98, 0.9, 0.8), 5)
    rrect(ctx, -46, -48, 92, 16, 8)
    fill_stroke(ctx, (0.95, 0.45, 0.6), 4)
    rrect(ctx, -5, -84, 10, 36, 3)
    fill_stroke(ctx, (0.55, 0.75, 1.0), 3)
    fl = 1 + 0.15 * math.sin(t * 17) + 0.08 * math.sin(t * 31)
    g = cairo.RadialGradient(0, -98, 2, 0, -98, 60)
    g.add_color_stop_rgba(0, 1, 0.85, 0.4, 0.5)
    g.add_color_stop_rgba(1, 1, 0.85, 0.4, 0)
    ctx.set_source(g)
    ctx.arc(0, -98, 60, 0, 2 * math.pi)
    ctx.fill()
    ellipse(ctx, 0, -100, 7, 13 * fl)
    ctx.set_source_rgb(1, 0.78, 0.2)
    ctx.fill()


def _p_gift(ctx, t):
    rrect(ctx, -36, -62, 72, 62, 6)
    fill_stroke(ctx, (0.35, 0.6, 0.95), 5)
    ctx.rectangle(-7, -62, 14, 62)
    ctx.set_source_rgb(0.95, 0.3, 0.35)
    ctx.fill()
    for sd in (-1, 1):
        ellipse(ctx, sd * 16, -72, 16, 10)
        fill_stroke(ctx, (0.95, 0.3, 0.35), 4)


def _p_flowers(ctx, t):
    for k, (dx, col) in enumerate(((-18, (1, 0.45, 0.55)), (0, (1, 0.85, 0.3)), (18, (0.85, 0.5, 1)))):
        line(ctx, [(0, 0), (dx, -70)], 5, (0.3, 0.6, 0.3))
        for j in range(5):
            a = j * 2 * math.pi / 5 + t * 0.5
            ctx.arc(dx + 10 * math.cos(a), -76 + 10 * math.sin(a), 8, 0, 2 * math.pi)
            ctx.set_source_rgb(*col)
            ctx.fill()
        ctx.arc(dx, -76, 5, 0, 2 * math.pi)
        ctx.set_source_rgb(1, 0.95, 0.6)
        ctx.fill()
    ctx.move_to(-22, -30)
    ctx.line_to(22, -30)
    ctx.line_to(8, 10)
    ctx.line_to(-8, 10)
    ctx.close_path()
    fill_stroke(ctx, (0.95, 0.92, 0.85), 4)


def _p_letter(ctx, t):
    rrect(ctx, -34, -48, 68, 46, 4)
    fill_stroke(ctx, (0.98, 0.96, 0.9), 4)
    line(ctx, [(-34, -48), (0, -22), (34, -48)], 3)
    star_y = -30
    ctx.move_to(0, star_y + 6)
    ctx.curve_to(-12, star_y - 4, -4, star_y - 14, 0, star_y - 6)
    ctx.curve_to(4, star_y - 14, 12, star_y - 4, 0, star_y + 6)
    ctx.set_source_rgb(0.9, 0.2, 0.3)
    ctx.fill()


PROPS = {"cake": (_p_cake, "upright"), "gift": (_p_gift, "upright"), "flowers": (_p_flowers, "upright"),
         "letter": (_p_letter, "upright"), "umbrella": (_p_umbrella, "upright"), "sword": (_p_sword, "along"), "revolver": (_p_revolver, "level"), "mug": (_p_mug, "upright"),
         "phone": (_p_phone, "upright"), "book": (_p_book, "upright"), "scroll": (_p_scroll, "upright"),
         "torch": (_p_torch, "upright"), "shield": (_p_shield, "upright"), "money_bag": (_p_money_bag, "hang"),
         "spear": (_p_spear, "along"), "broom": (_p_broom, "along"), "magnifier": (_p_magnifier, "along"),
         "lantern": (_p_lantern, "hang"), "flag": (_p_flag, "upright"), "bone": (_p_bone, "along"),
         "fish": (_p_fish, "along"), "pizza": (_p_pizza, "upright"), "ice_cream": (_p_ice_cream, "upright"),
         "map": (_p_map, "upright"), "bow": (_p_bow, "upright"), "coin": (_p_coin, "upright")}


def draw_prop(ctx, name, hand, elbow, face, t):
    fn, mode = PROPS[name]
    ctx.save()
    ctx.translate(*hand)
    if mode == "along":
        ctx.rotate(math.atan2(hand[1] - elbow[1], hand[0] - elbow[0]))
    elif mode == "level" and face < 0:
        ctx.scale(-1, 1)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    fn(ctx, t)
    ctx.restore()


# ----------------------------------------------------------------- visual gags ("events")
# Each event is drawn for a beat to SHOW what the narrator says. geo describes where the focus character is.
def _text(ctx, txt, x, y, size, rgb, alpha=1.0):
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size)
    ext = ctx.text_extents(txt)
    ctx.move_to(x - ext.width / 2 - ext.x_bearing, y + ext.height / 2)
    ctx.text_path(txt)
    ctx.set_source_rgba(*OUTLINE, alpha)
    ctx.set_line_width(size * 0.12)
    ctx.stroke_preserve()
    ctx.set_source_rgba(*rgb, alpha)
    ctx.fill()


def _ev_anvil(ctx, lt, g, t):
    s, x, head = g["s"], g["x"], g["head"]
    top = head - 108 * s - 70 * s
    if lt < 0.35:
        y = (head - 1400 * s) + (top - (head - 1400 * s)) * (lt / 0.35) ** 2
        ang, dx = 0, 0
    else:
        k = min(1, (lt - 0.35) / 0.6)
        y, ang, dx = top - 120 * s * math.sin(k * math.pi) + k * k * 900 * s, k * 2.2, k * 260 * s
    ctx.save()
    ctx.translate(x + dx, y)
    ctx.rotate(ang)
    ctx.scale(s, s)
    ctx.move_to(-90, -40)
    ctx.line_to(110, -40)
    ctx.curve_to(150, -40, 170, -20, 175, -10)
    ctx.line_to(60, -10)
    ctx.line_to(50, 20)
    ctx.line_to(80, 50)
    ctx.line_to(-80, 50)
    ctx.line_to(-50, 20)
    ctx.line_to(-60, -10)
    ctx.line_to(-90, -10)
    ctx.close_path()
    fill_stroke(ctx, (0.32, 0.33, 0.38), 6)
    _text(ctx, "100t", 0, 22, 34, (1, 1, 1))
    ctx.restore()
    if 0.35 < lt < 1.8:
        for j in range(3):
            a = t * 5 + j * 2.1
            ctx.save()
            ctx.translate(x + 95 * s * math.cos(a), head - 130 * s + 25 * s * math.sin(a))
            ctx.scale(s, s)
            star(ctx, 0, 0, 20)
            ctx.restore()


def _ev_explosion(ctx, lt, g, t):
    s, x, y = g["s"], g["x"], g["feet"] - 230 * g["s"]
    k = min(1, lt / 0.45)
    fade = max(0, 1 - max(0, lt - 0.6) / 0.8)
    if fade <= 0:
        return
    rnd = random.Random(7)
    for j in range(14):
        a = j / 14 * 2 * math.pi + rnd.random() * 0.4
        d = (60 + rnd.random() * 220) * s * k
        r = (60 + rnd.random() * 90) * s * (0.4 + k * 0.6)
        col = (1, 0.55 + 0.3 * rnd.random(), 0.15) if lt < 0.35 else (0.45, 0.42, 0.42)
        ctx.arc(x + math.cos(a) * d, y + math.sin(a) * d * 0.8, r, 0, 2 * math.pi)
        ctx.set_source_rgba(*col, 0.85 * fade)
        ctx.fill()
    if lt < 0.25:
        ctx.arc(x, y, 300 * s * lt / 0.25, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 0.8, 0.8 * (1 - lt / 0.25))
        ctx.fill()
    for j in range(10):  # flying debris
        a = j / 10 * 2 * math.pi
        d = lt * 900 * s
        ctx.rectangle(x + math.cos(a) * d, y + math.sin(a) * d * 0.7 + lt * lt * 600 * s, 18 * s, 12 * s)
        ctx.set_source_rgba(0.3, 0.22, 0.15, fade)
        ctx.fill()
    if lt < 0.6:
        vx0, vy0, vx1, vy1 = g.get("view", (0, 0, W, H))
        size = min(150 * s, (vx1 - vx0) * 0.22)
        tx = min(max(x, vx0 + size * 1.7), vx1 - size * 1.7)  # keep the word fully on screen
        ty = min(max(y - 330 * s, vy0 + size), vy1 - size)
        _text(ctx, "BOOM!", tx, ty, size, (1, 0.85, 0.1), min(1, (0.6 - lt) * 4))


def _ev_lightning(ctx, lt, g, t):
    if lt > 0.7 or (lt > 0.25 and int(lt * 30) % 3 == 0):
        return
    s, x, head = g["s"], g["x"], g["head"]
    rnd = random.Random(int(lt * 10))
    pts, y = [(x + 120 * s, head - 2200 * s)], head - 2200 * s
    while y < head - 120 * s:
        y += 160 * s
        pts.append((x + rnd.uniform(-90, 90) * s, min(y, head - 120 * s)))
    for w, col in ((34 * s, (1, 0.95, 0.4)), (12 * s, (1, 1, 1))):
        ctx.move_to(*pts[0])
        for pt in pts[1:]:
            ctx.line_to(*pt)
        ctx.set_source_rgb(*col)
        ctx.set_line_width(w)
        ctx.stroke()


def _ev_bullet(ctx, lt, g, t):
    if lt > 0.6:
        return
    s, y = g["s"], g["head"] + 40 * g["s"]
    x = -200 + (lt / 0.45) * (W + 400)
    for j in range(5):
        line(ctx, [(x - 60 - j * 50, y + (j % 2) * 6), (x - 110 - j * 50, y + (j % 2) * 6)], 5, (1, 1, 1))
    ellipse(ctx, x, y, 34 * s, 12 * s)
    fill_stroke(ctx, (0.85, 0.65, 0.25), 4)


def _ev_arrows(ctx, lt, g, t):
    s = g["s"]
    for j in range(3):
        k = (lt - j * 0.18) / 0.55
        if not 0 <= k <= 1:
            continue
        x = W + 200 - k * (W + 500)
        y = g["head"] + (j - 1) * 120 * s
        line(ctx, [(x, y), (x + 230 * s, y)], 7, (0.5, 0.32, 0.15))
        ctx.move_to(x - 30 * s, y)
        ctx.line_to(x, y - 14 * s)
        ctx.line_to(x, y + 14 * s)
        ctx.close_path()
        fill_stroke(ctx, (0.75, 0.77, 0.8), 3)
        for sgn in (-1, 1):
            line(ctx, [(x + 200 * s, y), (x + 235 * s, y + sgn * 22 * s)], 6, (0.85, 0.2, 0.2))


_CROWD = [{"gender": "male", "shirt": c, "pants": "#3a3550", "jacket": None, "hat": h, "hat_color": "#5a4632",
           "hair": "none", "hair_color": "#333", "mustache": m, "glasses": False, "build": b}
          for c, h, m, b in (("#c0392b", "cap", False, "average"), ("#2980b9", "none", True, "round"),
                             ("#27ae60", "beanie", False, "tall"), ("#8e44ad", "tophat", True, "short"),
                             ("#d35400", "none", False, "kid"), ("#16a085", "cowboy", False, "average"))]


def _ev_crowd(ctx, lt, g, t):
    s = g["s"] * 0.42
    y = g["feet"] - 150 * g["s"]
    for j, look in enumerate(_CROWD):
        x = -250 + ((lt * 260 + j * 240) % (W + 500))
        draw_character(ctx, look, x, y, s, 1, "happy" if j % 2 else "neutral", 0, False, False, t + j,
                       action="walk", at=lt + j * 0.3)


def _ev_chicken(ctx, lt, g, t):
    s = g["s"]
    k = lt / 1.6
    if k > 1:
        return
    x = W + 150 - k * (W + 300)
    y = g["feet"] + 30 * s - abs(math.sin(lt * 14)) * 30 * s
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s * 1.5, s * 1.5)
    for sd in (-1, 1):
        line(ctx, [(sd * 12, -10), (sd * 12 + math.sin(lt * 20 * sd) * 14, 30)], 6, (0.95, 0.6, 0.1))
    ellipse(ctx, 0, -60, 60, 48)
    fill_stroke(ctx, (1, 1, 1), 5)
    ellipse(ctx, 18, -70, 32, 16 + 14 * abs(math.sin(lt * 25)))
    fill_stroke(ctx, (0.95, 0.95, 0.95), 4)
    ctx.arc(-52, -118, 30, 0, 2 * math.pi)
    fill_stroke(ctx, (1, 1, 1), 5)
    ctx.move_to(-80, -120)
    ctx.line_to(-108, -112)
    ctx.line_to(-80, -104)
    ctx.close_path()
    fill_stroke(ctx, (1, 0.7, 0.1), 3)
    for j in range(3):
        ctx.arc(-58 + j * 12, -150, 9, 0, 2 * math.pi)
        ctx.set_source_rgb(0.9, 0.15, 0.15)
        ctx.fill()
    ctx.arc(-62, -124, 5, 0, 2 * math.pi)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    ctx.restore()


def _ev_rain_of(ctx, lt, g, t, kind):
    rnd = random.Random(11)
    for j in range(46 if kind == "confetti" else 30):
        x0 = rnd.uniform(0, W)
        speed = rnd.uniform(500, 900)
        y = -100 + (lt * speed + rnd.uniform(0, H)) % (H + 200)
        x = x0 + math.sin(lt * 3 + j) * 40
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(lt * rnd.uniform(-6, 6))
        if kind == "confetti":
            ctx.rectangle(-10, -5, 20, 10)
            ctx.set_source_rgb(*rnd.choice([(1, 0.3, 0.3), (0.3, 0.7, 1), (1, 0.85, 0.2), (0.4, 0.9, 0.4), (0.9, 0.4, 0.9)]))
            ctx.fill()
        elif j % 3:
            rrect(ctx, -38, -18, 76, 36, 4)
            fill_stroke(ctx, (0.55, 0.8, 0.5), 3)
            _text(ctx, "$", 0, 0, 26, (0.2, 0.45, 0.2))
        else:
            ellipse(ctx, 0, 0, 20 * abs(math.cos(lt * 6 + j)) + 3, 20)
            fill_stroke(ctx, (0.98, 0.8, 0.2), 3)
        ctx.restore()


def _ev_question(ctx, lt, g, t):
    s = g["s"]
    vy0 = g.get("view", (0, 0, W, H))[1]
    for j, dx in enumerate((-90, 0, 90)):
        k = min(1, max(0, (lt - j * 0.12) / 0.15))
        if k <= 0:
            continue
        _text(ctx, "?", g["x"] + dx * s, max(vy0 + 70 * s, g["head"] - (190 + 15 * math.sin(t * 4 + j)) * s),
              (70 + 30 * (j == 1)) * s * (0.5 + 0.5 * k), (1, 0.85, 0.15))


def _ev_bulb(ctx, lt, g, t):
    s = g["s"]
    k = min(1, lt / 0.15)
    x, y = g["x"], g["head"] - 230 * s
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s * (0.5 + 0.6 * k - 0.1 * min(1, max(0, lt - 0.15) / 0.1)), s * (0.5 + 0.6 * k))
    for j in range(10):
        a = j / 10 * 2 * math.pi + t
        line(ctx, [(math.cos(a) * 80, math.sin(a) * 80), (math.cos(a) * 115, math.sin(a) * 115)], 7, (1, 0.9, 0.3))
    ctx.arc(0, 0, 55, 0, 2 * math.pi)
    fill_stroke(ctx, (1, 0.95, 0.45), 6)
    rrect(ctx, -26, 45, 52, 34, 6)
    fill_stroke(ctx, (0.6, 0.6, 0.65), 5)
    ctx.restore()


def _ev_brawl(ctx, lt, g, t):
    s, x, y = g["s"] * 1.35, g["x"], g["feet"] - 380 * g["s"]
    rnd = random.Random(int(t * 12))
    for j in range(12):
        a = j / 12 * 2 * math.pi
        r = (90 + 30 * math.sin(t * 20 + j)) * s
        ctx.arc(x + math.cos(a) * 170 * s, y + math.sin(a) * 120 * s, r, 0, 2 * math.pi)
        ctx.set_source_rgb(0.88, 0.84, 0.78)
        ctx.fill()
    ctx.arc(x, y, 190 * s, 0, 2 * math.pi)
    ctx.set_source_rgb(0.92, 0.88, 0.82)
    ctx.fill()
    for j in range(3):  # limbs and stars poking out
        a = rnd.uniform(0, 2 * math.pi)
        px, py = x + math.cos(a) * 230 * s, y + math.sin(a) * 160 * s
        if j == 0:
            ctx.save()
            ctx.translate(px, py)
            ctx.scale(s, s)
            star(ctx, 0, 0, 26)
            ctx.restore()
        else:
            line(ctx, [(x + math.cos(a) * 150 * s, y + math.sin(a) * 110 * s), (px, py)], 12 * s, OUTLINE)
            ctx.arc(px, py, 18 * s, 0, 2 * math.pi)
            fill_stroke(ctx, (1, 1, 1), 4)


def _ev_zzz(ctx, lt, g, t):
    s = g["s"]
    for j in range(3):
        k = ((lt * 0.7 + j / 3) % 1)
        _text(ctx, "Z", g["x"] + (60 + k * 120) * s, max(g.get("view", (0, 0, W, H))[1] + 60 * s,
                                                         g["head"] - (120 + k * 260) * s), (40 + k * 50) * s,
              (0.7, 0.85, 1), 1 - k)


def _ev_hearts(ctx, lt, g, t):
    s = g["s"]
    for j in range(5):
        k = ((lt * 0.6 + j / 5) % 1)
        hx = g["x"] + math.sin(j * 2.1 + t * 2) * 140 * s
        hy = g["head"] - (60 + k * 330) * s
        r = (18 + 10 * j % 3) * s
        ctx.move_to(hx, hy + r)
        ctx.curve_to(hx - 2.2 * r, hy - 0.6 * r, hx - 0.8 * r, hy - 1.8 * r, hx, hy - 0.6 * r)
        ctx.curve_to(hx + 0.8 * r, hy - 1.8 * r, hx + 2.2 * r, hy - 0.6 * r, hx, hy + r)
        ctx.set_source_rgba(1, 0.3, 0.45, 1 - k)
        ctx.fill()


def _ev_spotlight(ctx, lt, g, t):
    sx, sy = g["screen"]
    k = min(1, lt / 0.25)
    pat = cairo.RadialGradient(sx, sy + 120, 200, sx, sy + 120, 420)
    pat.add_color_stop_rgba(0, 0, 0, 0, 0)
    pat.add_color_stop_rgba(1, 0, 0, 0.03, 0.8 * k)
    ctx.set_source(pat)
    ctx.paint()


def _ev_rain(ctx, lt, g, t):
    rnd = random.Random(5)
    ctx.set_source_rgba(0.2, 0.3, 0.5, 0.18)
    ctx.paint()
    for j in range(90):
        x = rnd.uniform(-200, W)
        y = (lt * 1800 + rnd.uniform(0, H)) % (H + 100) - 50
        line(ctx, [(x, y), (x + 18, y + 55)], 3, (0.8, 0.88, 1))


def _ev_phone_dies(ctx, lt, g, t):
    """Full-screen phone: 1% battery warning, a flicker, then the screen goes black."""
    k = min(1, lt / 0.25)
    pw, ph = 560, 1060
    ctx.save()
    ctx.translate(W / 2, H * 0.53 + (1 - k) * 120)
    ctx.scale(0.9 + 0.1 * k, 0.9 + 0.1 * k)
    rrect(ctx, -pw / 2 - 18, -ph / 2 - 18, pw + 36, ph + 36, 70)
    ctx.set_source_rgb(0.07, 0.07, 0.09)
    ctx.fill()
    rrect(ctx, -pw / 2, -ph / 2, pw, ph, 56)
    dead = lt > 1.55 or (1.3 < lt < 1.4)
    if dead:
        ctx.set_source_rgb(0.02, 0.02, 0.03)
        ctx.fill()
        rrect(ctx, -pw / 2 + 40, -ph / 2 + 60, 120, 600, 40)  # glass reflection
        ctx.set_source_rgba(1, 1, 1, 0.05)
        ctx.fill()
    else:
        sg = cairo.LinearGradient(0, -ph / 2, 0, ph / 2)
        sg.add_color_stop_rgb(0, 0.16, 0.18, 0.3)
        sg.add_color_stop_rgb(1, 0.06, 0.07, 0.14)
        ctx.set_source(sg)
        ctx.fill()
        _text(ctx, "11:48", 0, -ph / 2 + 230, 120, (0.95, 0.95, 1))
        blink = int(lt * 3) % 2 == 0
        rrect(ctx, -110, -40, 200, 100, 18)  # big battery
        ctx.set_source_rgb(0.95, 0.95, 0.98)
        ctx.set_line_width(10)
        ctx.stroke()
        rrect(ctx, 96, -8, 20, 36, 6)
        ctx.set_source_rgb(0.95, 0.95, 0.98)
        ctx.fill()
        if blink:
            rrect(ctx, -96, -26, 22, 72, 6)
            ctx.set_source_rgb(0.95, 0.2, 0.2)
            ctx.fill()
        _text(ctx, "1%", 0, 140, 90, (0.95, 0.3, 0.3))
    ctx.restore()


def _phone_frame(ctx, lt):
    k = min(1, lt / 0.25)
    ctx.translate(W / 2, H * 0.53 + (1 - k) * 120)
    ctx.scale(0.9 + 0.1 * k, 0.9 + 0.1 * k)
    rrect(ctx, -298, -548, 596, 1096, 70)
    ctx.set_source_rgb(0.07, 0.07, 0.09)
    ctx.fill()
    rrect(ctx, -280, -530, 560, 1060, 56)
    sg = cairo.LinearGradient(0, -530, 0, 530)
    sg.add_color_stop_rgb(0, 0.2, 0.24, 0.42)
    sg.add_color_stop_rgb(1, 0.08, 0.09, 0.18)
    ctx.set_source(sg)
    ctx.fill()


def _ev_phone_screen(ctx, lt, g, t):
    """Full-screen phone with one message or notification (the beat's "screen_text")."""
    txt = (g.get("text") or "1 new message").strip()
    ctx.save()
    _phone_frame(ctx, lt)
    _text(ctx, "9:41", 0, -330, 110, (0.95, 0.95, 1))
    if lt > 0.35:  # the notification slides in
        k = min(1, (lt - 0.35) / 0.25)
        ctx.save()
        ctx.translate(0, -60 + (1 - k) * 40)
        rrect(ctx, -260, -40, 520, 300, 40)
        ctx.set_source_rgba(1, 1, 1, 0.95 * k)
        ctx.fill()
        ctx.arc(-200, 40, 38, 0, 2 * math.pi)
        ctx.set_source_rgba(0.25, 0.8, 0.4, k)
        ctx.fill()
        ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(50)
        words, lines_, cur = txt.split(), [], ""
        for w in words:
            test = f"{cur} {w}".strip()
            if ctx.text_extents(test).width > 330 and cur:
                lines_.append(cur)
                cur = w
            else:
                cur = test
        lines_.append(cur)
        for j, ln in enumerate(lines_[:4]):
            ctx.move_to(-140, 55 + j * 62)
            ctx.set_source_rgba(0.1, 0.1, 0.15, k)
            ctx.show_text(ln)
        ctx.restore()
    ctx.restore()


def _ev_sparkles(ctx, lt, g, t):
    """Warm floating lights, for happy endings."""
    rnd = random.Random(21)
    for j in range(46):
        x = rnd.uniform(0, W)
        y = H - ((lt * rnd.uniform(60, 140) + rnd.uniform(0, H)) % (H + 100))
        r = rnd.uniform(3, 9) * (0.6 + 0.4 * math.sin(t * 3 + j))
        a = min(1, lt / 0.6) * rnd.uniform(0.4, 0.9)
        gl = cairo.RadialGradient(x, y, 0, x, y, r * 4)
        gl.add_color_stop_rgba(0, 1, 0.92, 0.6, a)
        gl.add_color_stop_rgba(1, 1, 0.92, 0.6, 0)
        ctx.set_source(gl)
        ctx.arc(x, y, r * 4, 0, 2 * math.pi)
        ctx.fill()


def _ev_dog(ctx, lt, g, t):
    """A small dog runs in from the right and sits by the focus character, wagging its tail."""
    s = g["s"]
    k = min(1, lt / 1.1)
    e = 1 - (1 - k) ** 3
    x = W + 200 + (g["x"] + 170 * s - W - 200) * e
    hop = abs(math.sin(lt * 14)) * 18 * s * (1 - k)
    y = g["feet"] - hop
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s * 1.15, s * 1.15)
    body, dark_ = (0.86, 0.66, 0.42), (0.55, 0.38, 0.22)
    wag = math.sin(t * 18) * 0.5
    ctx.save()
    ctx.translate(48, -70)
    ctx.rotate(-0.9 + wag)
    rrect(ctx, -6, -46, 12, 46, 6)
    fill_stroke(ctx, body, 4)
    ctx.restore()
    for lx in (-30, 30):  # legs
        rrect(ctx, lx - 8, -40, 16, 40, 7)
        fill_stroke(ctx, body, 4)
    ellipse(ctx, 0, -62, 58, 36)
    fill_stroke(ctx, body, 5)
    ctx.arc(-50, -112, 34, 0, 2 * math.pi)  # head
    fill_stroke(ctx, body, 5)
    for ex, ang in ((-74, 0.35), (-26, -0.35)):  # floppy ears
        ctx.save()
        ctx.translate(ex, -128)
        ctx.rotate(ang + 0.1 * math.sin(t * 6))
        ellipse(ctx, 0, 16, 11, 22)
        fill_stroke(ctx, dark_, 4)
        ctx.restore()
    ellipse(ctx, -72, -100, 16, 11)  # snout
    fill_stroke(ctx, (0.97, 0.88, 0.75), 3)
    ctx.arc(-84, -104, 6, 0, 2 * math.pi)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    for ex in (-60, -38):
        ctx.arc(ex, -120, 5, 0, 2 * math.pi)
        ctx.set_source_rgb(*OUTLINE)
        ctx.fill()
    if k >= 1:  # tongue out, happy
        ellipse(ctx, -74, -88, 6, 9)
        ctx.set_source_rgb(0.95, 0.45, 0.55)
        ctx.fill()
    ctx.restore()


def _weather_snow(ctx, t):
    rnd = random.Random(8)
    for j in range(110):
        x0 = rnd.uniform(0, W)
        sp = rnd.uniform(70, 160)
        y = (t * sp + rnd.uniform(0, H)) % (H + 60) - 30
        x = x0 + math.sin(t * rnd.uniform(0.5, 1.5) + j) * 30
        r = rnd.uniform(3, 9)
        ctx.arc(x, y, r, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 1, rnd.uniform(0.6, 0.95))
        ctx.fill()


# name: (draw, layer, lasts the whole beat?)  layer: back = behind characters, front = in front, screen = over everything
EVENTS = {"anvil_drop": (_ev_anvil, "front", False), "explosion": (_ev_explosion, "front", False),
          "lightning": (_ev_lightning, "front", False), "bullet": (_ev_bullet, "front", False),
          "arrows": (_ev_arrows, "front", False), "crowd": (_ev_crowd, "back", True),
          "chicken": (_ev_chicken, "front", False),
          "money_rain": (lambda c, lt, g, t: _ev_rain_of(c, lt, g, t, "money"), "screen", True),
          "confetti": (lambda c, lt, g, t: _ev_rain_of(c, lt, g, t, "confetti"), "screen", True),
          "question_marks": (_ev_question, "front", True), "lightbulb": (_ev_bulb, "front", True),
          "brawl_cloud": (_ev_brawl, "front", True), "zzz": (_ev_zzz, "front", True),
          "hearts": (_ev_hearts, "front", True), "spotlight": (_ev_spotlight, "screen", True),
          "rain": (_ev_rain, "screen", True), "phone_dies": (_ev_phone_dies, "screen", True),
          "phone_screen": (_ev_phone_screen, "screen", True), "sparkles": (_ev_sparkles, "screen", True),
          "dog": (_ev_dog, "front", True)}
EVENT_DELAY = 0.12


_HANDS = {}  # each character's current hand positions, so gestures blend smoothly instead of jumping
# Talking gestures, as hand targets in body space (+x = the way the character faces; y up is negative).
# (forward hand, back hand); None = hand at rest.
TALK_GESTURES = {"explain": ((135, -425), None), "explain2": ((150, -470), (-110, -365)),
                 "offer": ((140, -375), (-125, -370)), "beat": ((120, -395), None),
                 "both_up": ((125, -440), (-125, -440)), "rest": (None, None)}
TALK_ORDER = ["explain", "offer", "beat", "explain2", "rest", "both_up", "explain", "rest"]


def gesture_hands(look, p, action, at, talking, mouth, t, f, seated, key):
    """Hand targets for this moment, blended toward smoothly (no snapping between poses)."""
    rest = [(-92, -322), (92, -322)]
    fwd_i = 1 if f > 0 else 0
    tgt = [tuple(h) for h in p["hands"]]
    tau = 0.12
    if seated:
        knee = (f * (40 + 58 * look_wf(look)), -300)
        tgt = [(knee[0] - 18, knee[1] - 6), (knee[0] + 18, knee[1] - 6)]
        if action == "sit_desk":  # hands resting on the desk top
            tgt = [(f * 110 - 30, -398), (f * 110 + 30, -398)]
    if talking and action in ("idle", "sit", "sit_desk", "arrive", "hug") and not (action == "arrive" and at < 1.0):
        seed = (sum(map(ord, str(look.get("shirt", "")) + str(look.get("hat", "")))) % 97) * 0.37
        g = TALK_GESTURES[TALK_ORDER[(int((t + seed) / 0.85) * 5 + int(seed)) % len(TALK_ORDER)]]
        energy = min(1.0, 0.55 + mouth)
        for which, hand in ((fwd_i, g[0]), (1 - fwd_i, g[1])):
            if hand is not None:
                hx, hy = f * hand[0], hand[1] + math.sin(t * 7 + which) * 6  # a small beat on the words
                base = tgt[which]
                tgt[which] = (base[0] + (hx - base[0]) * energy, base[1] + (hy - base[1]) * energy)
    if action in ("walk", "run", "fall") or (action == "arrive" and at < 1.0):
        tau = 0.0  # fast actions follow their own swing exactly
    elif action in ("jump", "celebrate", "point", "facepalm"):
        tau = 0.07
    st = _HANDS.get(key)
    if st is None or not 0 < t - st["t"] < 0.5 or tau <= 0:
        st = {"t": t, "h": [list(h) for h in tgt]}
    else:
        k = 1 - math.exp(-(t - st["t"]) / tau)
        st["h"] = [[c + (g_ - c) * k for c, g_ in zip(cur, goal)] for cur, goal in zip(st["h"], tgt)]
        st["t"] = t
    _HANDS[key] = st
    return [tuple(h) for h in st["h"]]


def draw_chair(ctx, f, seat_y, wf):
    """A simple chair seen from the side, behind a seated character (flat Toon Twist colours)."""
    wood, dark = (0.66, 0.44, 0.27), (0.5, 0.32, 0.19)
    back_x = -f * 62 * wf
    front_x = back_x + f * 150 * wf
    rrect(ctx, back_x - 12, seat_y - 230, 24, 240, 10)
    fill_stroke(ctx, dark, 6)
    for lx in (back_x, front_x):
        rrect(ctx, lx - 9, seat_y, 18, -seat_y, 6)
        fill_stroke(ctx, dark, 5)
    x0 = min(back_x, front_x) - 18
    rrect(ctx, x0, seat_y - 8, abs(front_x - back_x) + 36, 26, 10)
    fill_stroke(ctx, wood, 6)


def draw_desk(ctx, f, top, floor_y=0.0):
    """A desk in front of a seated character; it hides the lap, like in a sitcom."""
    wood, dark = (0.72, 0.5, 0.3), (0.55, 0.36, 0.21)
    cx, w = f * 130, 440
    rrect(ctx, cx - w / 2 + 16, top + 24, w - 32, floor_y - top - 24, 8)
    fill_stroke(ctx, dark, 6)
    for k in (-1, 1):
        dx = cx + k * w * 0.22
        rrect(ctx, dx - w * 0.15, top + 58, w * 0.3, 64, 8)
        ctx.set_source_rgba(0, 0, 0, 0.2)
        ctx.set_line_width(4)
        ctx.stroke()
        ctx.arc(dx, top + 90, 7, 0, 2 * math.pi)
        ctx.set_source_rgb(0.95, 0.8, 0.35)
        ctx.fill()
    rrect(ctx, cx - w / 2, top - 8, w, 34, 12)
    fill_stroke(ctx, wood, 6)


def look_wf(look):
    return BUILDS.get(look.get("build"), BUILDS["average"])["wide"]


def seat_height(look):
    return BUILDS.get(look.get("build"), BUILDS["average"])["leg"] * 0.58


_RIG = {"mod": None, "tried": False}


def toon_twist():
    """True for Toon Twist itself; False when another Page's style (heart_style) has taken over the engine."""
    return getattr(draw_character, "__module__", "") == __name__


def toon_rig():
    """The skeleton rig module, or None when it is switched off or its files are not in the repo."""
    if not _RIG["tried"]:
        _RIG["tried"] = True
        if TOON_RIG:
            try:
                import rml_character  # noqa: F401  (the renderer the rig needs)
                import toon_rig as rig
                rig.install(sys.modules[__name__])
                _RIG["mod"] = rig
                log("Characters: skeleton rig (toon_rig.py)")
            except Exception as e:
                log(f"Characters: classic drawing ({e})")
    return _RIG["mod"]


def draw_character(ctx, look, *a, **k):
    """Toon Twist characters: on the skeleton rig when it is available, otherwise the classic drawing."""
    rig = toon_rig()
    if rig is not None:
        try:
            return rig.draw(ctx, look, *a, **k)
        except Exception as e:  # never lose a video over the rig: the classic drawing takes over
            log(f"Skeleton rig failed ({type(e).__name__}: {e}); classic drawing from now on")
            _RIG["mod"] = None
    return draw_classic_character(ctx, look, *a, **k)


def draw_classic_character(ctx, look, x, feet, s, face, emo, mouth, talking, blink, t, hop=0.0,
                           action="idle", at=0.0, loom=1.0, prop=None):
    ctx.save()
    ctx.translate(x, feet)
    ctx.scale(s, s * loom)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    breathe = math.sin(t * 2.4) * 3
    p = pose(action, at, t, talking, face, breathe)
    f = face or 1
    lift = hop + (0 if action == "fall" else p["dy"])

    # ground shadow (shrinks when the character is in the air, stretches when lying down)
    lying = action == "fall" and at > 0.3
    sw = 120 * max(0.45, 1 - lift / 300) * (2.6 if lying else 1)
    g = cairo.RadialGradient(0, 0, 5, 0, 0, sw)
    sh = _LIGHT["shadow"]
    g.add_color_stop_rgba(0, *sh, 0.5)
    g.add_color_stop_rgba(1, *sh, 0)
    ctx.save()
    ctx.translate((f * 300 if lying else 0) - _LIGHT["dir"] * 40, 0)  # shadow falls away from the light
    ctx.scale(1, 0.28)
    ctx.arc(0, 0, sw, 0, 2 * math.pi)
    ctx.set_source(g)
    ctx.fill()
    ctx.restore()
    if "dust" in p["extras"]:
        k = (at - 0.3) / 0.7
        for j in range(6):
            r = 20 + k * 60 + j * 6
            ctx.arc(f * (180 + j * 90), -15 - j % 2 * 20 - k * 30, r, 0, 2 * math.pi)
            ctx.set_source_rgba(0.85, 0.78, 0.65, 0.7 * (1 - k))
            ctx.fill()

    ctx.translate(p["dx"], -lift)
    sq = 1.0  # squash & stretch: stretch while flying, squash on landing
    if action in ("jump", "celebrate"):
        speed = 4.5 if action == "jump" else 6
        h = abs(math.sin(at * speed))
        sq = 1 - 0.14 * (1 - h / 0.15) if h < 0.15 else 1 + 0.09 * abs(math.cos(at * speed))
    elif hop > 0:
        sq = 1 + min(0.12, hop / 400)
    ctx.scale(1 / math.sqrt(sq), sq)
    if "speed" in p["extras"]:
        for j in range(6):
            y0 = -90 - j * 85
            x0 = -f * (110 + (j % 2) * 50)
            line(ctx, [(x0, y0), (x0 - f * (170 + j * 25), y0)], 7, (1, 1, 1))
    ctx.rotate(p["rot"])
    pants = hex_rgb(look.get("pants"), (0.22, 0.21, 0.3))
    shirt = hex_rgb(look.get("shirt"), (0.85, 0.3, 0.25))
    jacket = hex_rgb(look["jacket"]) if look.get("jacket") else None

    B = BUILDS.get(look.get("build"), BUILDS["average"])
    ext, wf = B["leg"] - 300, B["wide"]  # longer legs lift the upper body; wf = body width
    hip_y = -300 - ext
    seated = action in ("sit", "sit_desk")
    if seated:  # hips on the chair, thighs forward, shins down to the floor
        hip_y = -seat_height(look)
        ext = -hip_y - 300
        draw_chair(ctx, f, hip_y + 12, wf)
        for sd in (-1, 1):
            hx = sd * 14 * wf
            knee = (hx + f * (60 + 62 * wf), hip_y + 4)  # wider bodies need longer-looking thighs
            foot = (knee[0] + f * 12, -12)
            line(ctx, [(hx, hip_y), knee, foot], 13, pants)
            ellipse(ctx, foot[0] + f * 10, foot[1] + 4, 22, 10)
            ctx.set_source_rgb(*OUTLINE)
            ctx.fill()
    else:
        for sd, (fx, fy) in zip((-1, 1), p["legs"]):  # jointed legs: knees bend forward
            hx = sd * 26 * wf
            tx = fx + sd * 26 * (wf - 1)
            seg = (B["leg"] - 10) / 2  # straight when standing, knees bend when a foot lifts
            knee, foot = ik(hx, hip_y, tx, fy, seg, seg, -f)
            line(ctx, [(hx, hip_y), knee, foot], 13, pants)
            ellipse(ctx, foot[0] + f * 10, foot[1] + 4, 22, 10)
            ctx.set_source_rgb(*OUTLINE)
            ctx.fill()
    p["hands"] = gesture_hands(look, p, action, at, talking, mouth, t, f, seated, (id(look), s > 2))
    ctx.translate(0, -ext)  # everything above the hips

    # arms (behind body), with elbows
    sleeve = jacket or shirt
    arm_col = tuple(c * 0.55 for c in sleeve)
    joints = []
    for i, (side, hand) in enumerate(zip((-1, 1), p["hands"])):
        sx, sy = side * 62 * wf, -440 + breathe
        tx, ty = hand[0] + side * 62 * (wf - 1), hand[1]
        seg = max(64.0, math.hypot(tx - sx, ty - sy) / 2 + 3)  # rubber-hose arms: a gentle elbow bend
        elbow, hnd = ik(sx, sy, tx, ty, seg, seg, -side)
        joints.append((elbow, hnd))
        if p["front"] == i:
            continue
        line(ctx, [(sx, sy), elbow, hnd], 12, arm_col)
        ctx.arc(hnd[0], hnd[1], 15, 0, 2 * math.pi)
        fill_stroke(ctx, (1, 1, 1), 5)

    # torso
    top = -470 + breathe
    tw = 144 * wf
    rrect(ctx, -tw / 2, top, tw, 178 - breathe, 48 * min(wf, 1.2))
    fill_stroke(ctx, jacket or shirt)
    L = _LIGHT["dir"]
    ctx.save()  # cel shading: shadow side and a rim of light
    rrect(ctx, -tw / 2 + 4, top + 4, tw - 8, 170 - breathe, 44 * min(wf, 1.2))
    ctx.clip()
    ctx.rectangle(-L * tw / 2 - (36 if L > 0 else 0), top, 36, 200)
    ctx.set_source_rgba(0.05, 0.02, 0.15, 0.22)
    ctx.fill()
    ctx.rectangle(L * (tw / 2 - 14) - (10 if L < 0 else 0), top + 20, 10, 140)
    ctx.set_source_rgba(1, 1, 0.92, 0.28)
    ctx.fill()
    ctx.restore()
    if jacket:
        rrect(ctx, -26, top + 4, 52, 165 - breathe, 14)
        ctx.set_source_rgb(*shirt)
        ctx.fill()
        for by in (top + 50, top + 95):
            ctx.arc(34 * wf, by, 6, 0, 2 * math.pi)
            ctx.set_source_rgb(0.95, 0.75, 0.25)
            ctx.fill()
    line(ctx, [(-tw / 2 + 2, -305), (tw / 2 - 2, -305)], 10, (0.25, 0.18, 0.15))
    rrect(ctx, -16, -315, 32, 22, 6)
    fill_stroke(ctx, (0.95, 0.78, 0.3), 4)
    hold = 1 if f > 0 else 0
    if prop in PROPS and p["front"] != hold:
        elbow, hnd = joints[hold]
        draw_prop(ctx, prop, hnd, elbow, f, t)
        ctx.arc(hnd[0], hnd[1], 15, 0, 2 * math.pi)  # fingers wrap over the grip
        fill_stroke(ctx, (1, 1, 1), 5)

    # head
    R = 108
    cy = top - 82 + math.sin(t * 2.4 + 0.6) * 2
    hair = hex_rgb(look.get("hair_color"), (0.25, 0.18, 0.12))
    if look["hair"] == "long":
        rrect(ctx, -R * 1.08, cy - R * 0.9, R * 2.16, R * 2.0, R * 0.7)
        fill_stroke(ctx, hair)
    if look["hair"] == "bun":
        ctx.arc(0, cy - R * 1.02, R * 0.38, 0, 2 * math.pi)
        fill_stroke(ctx, hair)
    ctx.arc(0, cy, R, 0, 2 * math.pi)
    hg = cairo.LinearGradient(0, cy - R, 0, cy + R)
    hg.add_color_stop_rgb(0, 1, 1, 1)
    hg.add_color_stop_rgb(0.52, 0.98, 0.98, 1)
    hg.add_color_stop_rgb(0.62, 0.84, 0.85, 0.95)
    hg.add_color_stop_rgb(1, 0.78, 0.79, 0.92)
    ctx.set_source(hg)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(8)
    ctx.stroke()
    L = _LIGHT["dir"]
    ctx.save()
    ctx.arc(0, cy, R - 4, 0, 2 * math.pi)
    ctx.clip()
    ctx.arc(L * R * 0.55, cy - R * 0.2, R * 1.12, 0, 2 * math.pi)  # everything outside the lit circle is in shade
    ctx.rectangle(-2 * R, cy + 2 * R, 4 * R, -4 * R)
    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    ctx.set_source_rgba(0.25, 0.2, 0.45, 0.16)
    ctx.fill()
    ctx.set_fill_rule(cairo.FILL_RULE_WINDING)
    ctx.restore()
    ctx.arc(0, cy, R - 9, (-0.75 if L > 0 else math.pi - 0.15) , (0.15 if L > 0 else math.pi + 0.75))
    ctx.set_source_rgba(1, 1, 1, 0.75)
    ctx.set_line_width(6)
    ctx.stroke()
    if look["hair"] in ("short", "long", "bun"):
        ctx.save()
        ctx.arc(0, cy, R - 4, 0, 2 * math.pi)
        ctx.clip()
        ctx.move_to(-R, cy - R * 0.35)
        ctx.curve_to(-R * 0.4, cy - R * 0.55, R * 0.2, cy - R * 0.38, R, cy - R * 0.5)
        ctx.line_to(R, cy - R)
        ctx.line_to(-R, cy - R)
        ctx.close_path()
        ctx.set_source_rgb(*hair)
        ctx.fill()
        ctx.restore()

    draw_eyes_and_brows(ctx, emo, cy, R, face, blink)
    if look.get("glasses"):
        for gx in (-R * 0.36 + face * R * 0.13, R * 0.36 + face * R * 0.13):
            ctx.arc(gx, cy, 27, 0, 2 * math.pi)
            ctx.set_source_rgba(0.8, 0.9, 1, 0.25)
            ctx.fill_preserve()
            ctx.set_source_rgb(*OUTLINE)
            ctx.set_line_width(6)
            ctx.stroke()
        line(ctx, [(face * R * 0.13 - 12, cy - 4), (face * R * 0.13 + 12, cy - 4)], 6)
    draw_mouth(ctx, emo, cy, R, face, mouth, talking, t)
    if look.get("mustache"):
        mx, my = face * R * 0.12, cy + R * 0.3
        for side in (-1, 1):
            ctx.move_to(mx, my - 4)
            ctx.curve_to(mx + side * 20, my - 18, mx + side * 50, my - 8, mx + side * 54, my + 16)
            ctx.curve_to(mx + side * 40, my + 6, mx + side * 18, my + 12, mx, my + 8)
            ctx.close_path()
            ctx.set_source_rgb(*hair if look["hair"] != "none" else (0.2, 0.17, 0.17))
            ctx.fill()
    if emo == "crying":  # streams of tears and falling drops
        for side in (-1, 1):
            tx = side * R * 0.36 + face * R * 0.13
            ctx.move_to(tx - 6, cy + 8)
            ctx.curve_to(tx - 10, cy + R * 0.4, tx + 8, cy + R * 0.6, tx, cy + R * 0.85)
            ctx.set_source_rgba(0.45, 0.75, 1.0, 0.85)
            ctx.set_line_width(10)
            ctx.stroke()
            for k in range(2):
                ph = (t * 1.4 + k * 0.5 + (side > 0) * 0.25) % 1
                dy = cy + R * 0.85 + ph * R * 0.9
                ctx.move_to(tx, dy - 12)
                ctx.curve_to(tx + 7, dy, tx + 6, dy + 8, tx, dy + 8)
                ctx.curve_to(tx - 6, dy + 8, tx - 7, dy, tx, dy - 12)
                ctx.set_source_rgba(0.45, 0.75, 1.0, 0.9 * (1 - ph))
                ctx.fill()
    if emo == "nervous":  # sweat drop
        sx, sy = -face * R * 0.55 if face else -R * 0.6, cy - R * 0.15
        ctx.move_to(sx, sy - 26)
        ctx.curve_to(sx + 16, sy, sx + 14, sy + 16, sx, sy + 16)
        ctx.curve_to(sx - 14, sy + 16, sx - 16, sy, sx, sy - 26)
        fill_stroke(ctx, (0.45, 0.75, 1.0), 4)
    if emo == "angry":
        ctx.arc(0, cy, R - 5, 0, 2 * math.pi)
        ag = cairo.LinearGradient(0, cy - R, 0, cy)
        ag.add_color_stop_rgba(0, 0.95, 0.2, 0.2, 0.35)
        ag.add_color_stop_rgba(1, 0.95, 0.2, 0.2, 0)
        ctx.set_source(ag)
        ctx.fill()
    ctx.save()
    ctx.translate(0, -min(28, lift * 0.12))  # follow-through: the hat lags behind the head
    draw_hat(ctx, look, cy, R, face)
    ctx.restore()
    if p["front"] is not None:  # facepalm: hand over the face
        side = -1 if p["front"] == 0 else 1
        hx, hy = face * R * 0.12, cy - R * 0.08
        line(ctx, [(side * 62 * wf, -440 + breathe), (side * R * 0.75, cy + R * 0.6), (hx + side * R * 0.3, hy + 10)],
             12, arm_col)
        ellipse(ctx, hx, hy, R * 0.46, R * 0.22)  # palm across the eyes
        fill_stroke(ctx, (0.97, 0.97, 1), 5)
        for k in range(1, 4):  # finger gaps
            fx = hx - R * 0.46 + k * R * 0.23
            line(ctx, [(fx, hy - R * 0.17), (fx, hy - R * 0.02)], 4)
    if action == "sit_desk":  # back in floor space: the desk hides the lap
        ctx.save()
        ctx.translate(0, ext)
        draw_desk(ctx, f, -seat_height(look) - 85)
        ctx.restore()
    if "stars" in p["extras"]:
        for j in range(3):
            a = t * 4 + j * 2 * math.pi / 3
            star(ctx, 90 * math.cos(a), cy - R - 25 + 22 * math.sin(a), 18)
    if "shake" in p["extras"]:
        for side in (-1, 1):
            for j in range(2):
                ctx.arc(side * (R + 18 + j * 16), cy, 26 + j * 14, -0.6 if side > 0 else math.pi - 0.6,
                        0.6 if side > 0 else math.pi + 0.6)
                ctx.set_source_rgb(*OUTLINE)
                ctx.set_line_width(5)
                ctx.stroke()
    ctx.restore()


# ----------------------------------------------------------------- captions
YELLOW = (255, 214, 10)


def wrap(text, fnt, max_w):
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if fnt.getlength(test) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


class Captions:
    def __init__(self, font_path, highlights=()):
        layout = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
        self.font = ImageFont.truetype(font_path, 92, layout_engine=layout) if font_path else ImageFont.load_default(92)
        self.big = ImageFont.truetype(font_path, 118, layout_engine=layout) if font_path else ImageFont.load_default(118)
        self.small = ImageFont.truetype(font_path, 50, layout_engine=layout) if font_path else ImageFont.load_default(50)
        self.hl = {w.lower() for w in highlights}
        self.cache = {}

    def _is_key(self, word):
        w = word.lower().strip(".,!?;:\"'()")
        return bool(w) and (w in self.hl or any(ch.isdigit() for ch in w))

    def surface(self, text):
        """One caption chunk; key words and numbers in yellow."""
        if text not in self.cache:
            words = text.split()
            stroke = 11
            gap = word_gap(self.font, stroke)  # the outline must not swallow the space between words
            widths = [self.font.getlength(w) for w in words]
            tw = int(sum(widths) + gap * (len(words) - 1)) + 80
            img = Image.new("RGBA", (max(tw, 10), 170), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            x = 40
            for w, ww in zip(words, widths):
                d.text((x + 4, 92), w, font=self.font, anchor="lm", fill=(0, 0, 0, 120))
                d.text((x, 86), w, font=self.font, anchor="lm", fill=YELLOW if self._is_key(w) else "white",
                       stroke_width=stroke, stroke_fill=(20, 20, 30))
                x += ww + gap
            self.cache[text] = pil_to_surface(img)
        return self.cache[text]

    def note(self, text):
        """A white text card at the top (silent stories), with real colour emoji."""
        key = ("NOTE", text)
        if key not in self.cache:
            fnt = self.small
            emo_path = next(iter(glob.glob("/usr/share/fonts/**/NotoColorEmoji.ttf", recursive=True)), None)
            runs, cur, cur_e = [], "", None
            for ch in text:
                e = ord(ch) > 0x2100 or ch == "\ufe0f"
                if cur and e != cur_e:
                    runs.append((cur, cur_e))
                    cur = ""
                cur, cur_e = cur + ch, e
            if cur:
                runs.append((cur, cur_e))
            pieces = []
            for txt, is_emoji in runs:
                if is_emoji and emo_path:
                    ef = ImageFont.truetype(emo_path, 109)
                    im = Image.new("RGBA", (int(140 * len(txt)), 140), (0, 0, 0, 0))
                    ImageDraw.Draw(im).text((0, 0), txt, font=ef, embedded_color=True)
                    im = im.crop(im.getbbox() or (0, 0, 1, 1))
                    h = int(fnt.size * 0.95)
                    pieces.append(im.resize((max(1, int(im.width * h / im.height)), h), Image.LANCZOS))
                elif not is_emoji:
                    pieces.append(txt)
            widths = [fnt.getlength(p) if isinstance(p, str) else p.width + 8 for p in pieces]
            tw, th = int(sum(widths)) + 64, int(fnt.size * 1.75)
            img = Image.new("RGBA", (tw + 12, th + 12), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle([6, 8, tw + 6, th + 8], radius=22, fill=(0, 0, 0, 70))
            d.rounded_rectangle([0, 0, tw, th], radius=22, fill=(255, 255, 255, 245))
            x = 32
            for p, w in zip(pieces, widths):
                if isinstance(p, str):
                    d.text((x, th // 2), p, font=fnt, anchor="lm", fill=(25, 25, 30))
                else:
                    img.alpha_composite(p, (int(x + 4), th // 2 - p.height // 2))
                x += w
            self.cache[key] = pil_to_surface(img)
        return self.cache[key]

    def hook(self, text):
        """The big title shown in the first seconds, wrapped to two lines."""
        key = ("HOOK", text)
        if key not in self.cache:
            fnt, stroke = self.big, 16
            for size in (118, 104, 92, 82, 72):  # never cut words off: shrink until it fits in 3 lines
                fnt = self.big.font_variant(size=size) if hasattr(self.big, "font_variant") else self.big
                gap = word_gap(fnt, stroke)
                lines = wrap_spaced(text.upper().split(), fnt, gap, W - 140)
                if len(lines) <= 3:
                    break
            lh = int(getattr(fnt, "size", 118) * 1.12)
            img = Image.new("RGBA", (W, lh * len(lines) + 80), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            for k, ln in enumerate(lines):
                y = 40 + k * lh + lh // 2
                widths = [fnt.getlength(w) for w in ln]
                x = W / 2 - (sum(widths) + gap * (len(ln) - 1)) / 2
                for w, ww in zip(ln, widths):  # word by word, so the gaps survive the thick outline
                    d.text((x + 6, y + 8), w, font=fnt, anchor="lm", fill=(0, 0, 0, 140))
                    d.text((x, y), w, font=fnt, anchor="lm", fill=YELLOW if k % 2 == 0 else "white",
                           stroke_width=stroke, stroke_fill=(15, 15, 25))
                    x += ww + gap
            self.cache[key] = pil_to_surface(img)
        return self.cache[key]


def word_gap(font, stroke):
    """Space between outlined words: the font's own space plus both outlines."""
    return font.getlength(" ") + 2 * stroke


def wrap_spaced(words, font, gap, max_w):
    """Greedy line wrap that counts the wider gaps between outlined words."""
    lines, cur = [], []
    for w in words:
        trial = cur + [w]
        width = sum(font.getlength(x) for x in trial) + gap * (len(trial) - 1)
        if cur and width > max_w:
            lines.append(cur)
            cur = [w]
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def caption_chunks(beats):
    """Groups words into 1-2 word chunks with start times, like popular shorts."""
    chunks = []
    for b in beats:
        ws = b["words"]
        i = 0
        while i < len(ws):
            take = 2 if i + 1 < len(ws) and len(ws[i][2]) + len(ws[i + 1][2]) <= 11 else 1
            group = ws[i:i + take]
            chunks.append({"start": group[0][0], "end": group[-1][1],
                           "text": " ".join(w for _, _, w in group)})
            i += take
        if chunks:
            chunks[-1]["end"] = b["end"] + 0.15
    for a, b in zip(chunks, chunks[1:]):
        a["end"] = min(max(a["end"], b["start"]), b["start"])
    return chunks


# ----------------------------------------------------------------- 5. render
def smootherstep(k):
    k = min(1.0, max(0.0, k))
    return k * k * k * (k * (k * 6 - 15) + 10)


def plan_transitions(story, beats, scene_pos, inserts, feet0, s0):
    """How each beat begins: "glide" (small reframe in the same place), "cut", "whip" or "xfade" (new place).
    The big channels glide over ~20 frames, cut on big reframes and cross-fade 7 frames between places."""
    out, cuts, prev = [], 0, None
    staged = toon_twist()
    for bi, b in enumerate(beats):
        far = b["shot"] == "far" and not staged
        s = s0 * (0.55 if far else 1)
        feet = H * 0.87 if far else feet0
        xs = {k: (W / 2 + (x - W / 2) * 0.55 if far else x) for k, x in scene_pos[b["scene"]].items()}
        ext = BUILDS[story["cast"][b["focus"]].get("build", "average")]["leg"] - 300
        z, cx, cy, _, _ = (stage_shot if staged else plan_shot)(b, xs, feet, s, 0.0, ext)
        cam = (z, cx, cy)
        kind = "cut"
        if bi == 0:
            kind = "cut"
        elif beats[bi - 1]["scene"] != b["scene"]:
            a_, b_ = story["scenes"][beats[bi - 1]["scene"]], story["scenes"][b["scene"]]
            same_place = a_["place"] == b_["place"] and a_.get("light") == b_.get("light")
            kind = "cut" if same_place else "xfade"
        elif bi in inserts or (bi - 1) in inserts:
            kind = "cut"
        else:
            z0, cx0, cy0 = prev
            ratio = max(z / z0, z0 / z)
            move = math.hypot(cx - cx0, cy - cy0) * min(z, z0) / W
            if ratio <= 2.0 and move <= 0.45:
                kind = "glide"
            else:
                kind = "whip" if cuts % 2 == 0 else "cut"
                cuts += 1
        out.append(kind)
        prev = cam
    return out


def emphasis(beat):
    """Punch moments get a faster push-in and a little roll."""
    return bool(beat.get("pause")) or beat["emotion"] in ("shocked", "angry") or beat["event"] in (
        "explosion", "anvil_drop", "lightning")


def _curves(fns):
    x = np.linspace(0, 1, 256)
    return [np.clip(np.round(f(x) * 255), 0, 255).astype(np.uint8) for f in fns]


# colour curves (R, G, B): golden hour = warm light with violet-blue shade; night = blue, faces still readable
GRADE_LUTS = {
    "golden": _curves([lambda x: np.clip(1.06 * x ** 0.8, 0, 1), lambda x: 0.95 * x ** 0.95 + 0.01,
                       lambda x: 0.12 + 0.62 * x ** 1.2]),
    "night": _curves([lambda x: 0.03 + 0.58 * x ** 1.15, lambda x: 0.04 + 0.68 * x ** 1.1,
                      lambda x: 0.12 + 0.86 * x ** 0.95]),
}
_IDENTITY = np.arange(256, dtype=np.float32)


def grade_light(surf, ctx, mood, amount):
    """Golden hour or night-blue over the whole picture (the big channels change the light with the story)."""
    if amount <= 0.01 or mood not in GRADE_LUTS:
        return
    surf.flush()
    arr = np.ndarray((H, W, 4), np.uint8, surf.get_data(), strides=(surf.get_stride(), 4, 1))
    luts = GRADE_LUTS[mood]
    if amount < 0.99:
        luts = [(_IDENTITY + (lut.astype(np.float32) - _IDENTITY) * amount).astype(np.uint8) for lut in luts]
    for ch, lut in zip((2, 1, 0), luts):  # the frame is stored as B, G, R, A
        arr[..., ch] = lut[arr[..., ch]]
    surf.mark_dirty()
    if mood == "golden":  # a peach glow from the low sun at the top of the frame
        g = cairo.LinearGradient(0, 0, 0, H * 0.6)
        g.add_color_stop_rgba(0, 1.0, 0.7, 0.45, 0.3 * amount)
        g.add_color_stop_rgba(1, 1.0, 0.7, 0.45, 0)
        ctx.save()
        ctx.set_operator(cairo.OPERATOR_SCREEN)
        ctx.set_source(g)
        ctx.paint()
        ctx.restore()


def stage_shot(beat, xs, feet, s, fall=0.0, ext=0.0):
    """Toon Twist camera on the staged world: the big channels' shot sizes (head-top / feet positions measured)."""
    shot = beat["shot"]
    x = xs.get(beat["focus"], W / 2)
    z = STAGE_ZOOM.get(shot, 2.7)
    ground = feet
    top = feet - (660 + ext) * s  # top of the focus character's head
    rot, bg_dy, cx = 0.0, 0.0, x
    if shot == "far":
        cx, cy = W / 2, H / 2
    elif shot == "wide":
        cx = sum(xs.values()) / max(1, len(xs))
        cy = feet - 0.20 * H / z  # feet at 70 % of the frame
    elif shot in ("full", "dutch"):
        near = [ox for n, ox in xs.items() if n != beat["focus"] and abs(ox - x) < 0.3 * W]
        if near:  # a two-shot: frame the focus and the nearest person together
            other = min(near, key=lambda ox: abs(ox - x))
            cx = (x + other) / 2
            z = min(z, 0.82 * W / (abs(other - x) + 260 * s))
        cy = feet - 0.28 * H / z  # feet at 78 %
        if shot == "dutch":
            rot = 0.07 if (len(beat["text"]) % 2) else -0.07
    elif shot == "low_angle":  # close and from below: the character towers over the frame
        cy, bg_dy = feet - 0.44 * H / z, 0.08 * H
    elif shot in ("medium", "over_shoulder"):
        cy = top + 0.18 * H / z  # head top at 32 %
    elif shot == "closeup":
        cy = top + 0.28 * H / z  # head top at 22 %
    else:  # extreme_closeup: the eyes in the middle
        cy = feet - (552 + ext) * s
    if fall and shot not in ("wide", "far"):  # follow a falling character down to the ground
        z = min(z, 3.0)
        cx, cy = x + fall * 340 * s, ground - 140 * s
    return z, cx, cy, rot, bg_dy


def plan_shot(beat, xs, feet, s, fall=0.0, ext=0.0):
    """Camera for a beat: zoom, centre, tilt, and how far to slide the background down."""
    x = xs.get(beat["focus"], W / 2)
    ground = feet
    feet = feet - ext * s  # taller or shorter builds move the head
    shot, rot, bg_dy = beat["shot"], 0.0, 0.0
    head = feet - 552 * s
    if shot == "closeup":
        z, cx, cy = 2.2, x, feet - 560 * s
    elif shot == "extreme_closeup":
        z, cx, cy = 3.4, x, head + 10 * s
    elif shot == "medium":
        z, cx, cy = 1.45, x, feet - 420 * s
    elif shot == "low_angle":
        z, cx, cy, bg_dy = 1.35, x, feet - 330 * s, 0.12 * H
    elif shot == "dutch":
        z, cx, cy = 1.6, x, feet - 450 * s
        rot = 0.12 if (len(beat["text"]) % 2) else -0.12
    elif shot == "over_shoulder":
        z, cx, cy = 1.5, x, feet - 430 * s
    else:  # wide, far
        z, cx, cy = 1.0, W / 2, H / 2
    if fall and shot not in ("wide", "far"):  # follow a falling character down to the ground
        z, cx, cy, bg_dy = min(z, 1.7), x + fall * 340 * s, ground - 140 * s, 0.0
    return z, cx, cy, rot, bg_dy


def smear(surf, amount, direction):
    """Whip-pan motion blur between two shots."""
    tmp = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    c = cairo.Context(tmp)
    n = 7
    for k in range(n):
        pat = cairo.SurfacePattern(surf)
        pat.set_extend(cairo.EXTEND_PAD)
        m = cairo.Matrix()
        m.translate(-direction * amount * (k / (n - 1) - 0.5), 0)
        pat.set_matrix(m)
        c.set_source(pat)
        c.paint_with_alpha(1.0 / (k + 1))
    return tmp


def blurred_layer(layer, radius):
    """Soft focus for a foreground layer (rendered small, blurred, scaled back up)."""
    layer.flush()
    arr = np.ndarray((H, W, 4), np.uint8, layer.get_data(), strides=(layer.get_stride(), 4, 1)).copy()
    img = Image.frombuffer("RGBA", (W, H), arr.tobytes(), "raw", "RGBA", 0, 1)  # premultiplied BGRA bytes
    small = img.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius / 4))
    data = np.asarray(small.resize((W, H), Image.BILINEAR)).copy()
    stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, W)
    buf = bytearray(data.tobytes())
    _KEEP_FRAME[:] = [buf]
    return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, W, H, stride)


_KEEP_FRAME = []


def render(story, voice, audio, beats, out_path, tmp):
    dur = len(audio) / SR
    n = int(math.ceil(dur * FPS))
    levels = mouth_levels(voice, n)
    caps = Captions(ensure_fonts(), story.get("highlights", []))
    silent = story.get("mode") == "silent"
    chunks = [] if silent else caption_chunks(beats)
    bgs = []
    lights = [sc.get("light", "day") if toon_twist() and not silent else "day" for sc in story["scenes"]]
    for i, sc in enumerate(story["scenes"]):  # scenes in the same place and light share one background
        same = next((j for j in range(i) if story["scenes"][j]["place"] == sc["place"] and lights[j] == lights[i]),
                    None)
        bgs.append(bgs[same] if same is not None else load_background(sc["place"], i, lights[i]))
    staged = toon_twist() and not silent  # Toon Twist: characters stand in the place, like the big channels
    feet0, s0 = (H * STAGE_FEET, STAGE_SCALE) if staged else (H * 0.82, 1.2)
    blinks = {k: [random.uniform(0, dur) for _ in range(int(dur / 2.8) + 2)] for k in story["cast"]}
    inserts = {}
    for k2, b2 in enumerate(beats):  # cutaway pictures, painted once before rendering
        if b2.get("insert"):
            img = insert_image(b2["insert"])
            if img is not None:
                sc_ = max(W * 1.06 / img.width, H * 1.06 / img.height)
                img = img.resize((math.ceil(img.width * sc_), math.ceil(img.height * sc_)), Image.LANCZOS)
                if sc_ > 1.05:
                    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=80, threshold=2))
                inserts[k2] = pil_to_surface(img)

    scene_pos = []
    for sc in story["scenes"]:
        chars = sc["characters"]
        xs = ({1: [0.5], 2: [0.41, 0.59], 3: [0.33, 0.5, 0.67]} if staged
              else {1: [0.5], 2: [0.3, 0.7], 3: [0.2, 0.5, 0.8]})[len(chars)]
        if len(sc.get("positions") or []) == len(chars):  # a scene can place people itself
            xs = [float(v) for v in sc["positions"]]
        scene_pos.append({c: x * W for c, x in zip(chars, xs)})

    # emotion and action of every character at each beat
    emo, act = {k: "neutral" for k in story["cast"]}, {k: ("idle", 0.0) for k in story["cast"]}
    emo_at, act_at, prop_at = [], [], []
    held = {k: story["cast"][k].get("prop", "none") for k in story["cast"]}
    for b in beats:
        emo[b["focus"]] = b["emotion"]
        for name_r, emo_r in (b.get("reactions") or {}).items():  # listeners' faces (only if a page sets them)
            if name_r in emo and name_r != b["focus"] and emo_r in EMOTIONS:
                emo[name_r] = emo_r
        if b["speaker"] in emo and b["speaker"] != b["focus"] and emo[b["speaker"]] == "shocked":
            emo[b["speaker"]] = "neutral"
        for name in act:
            if name == b["focus"] or name in (b.get("together") or ()):
                if b["action"] != "idle" or act[name][0] not in PERSISTENT:
                    act[name] = (b["action"], b["start"])
            elif act[name][0] not in PERSISTENT:
                act[name] = ("idle", b["start"])
        if b.get("prop"):
            held[b["focus"]] = b["prop"]
        for name_h, prop_h in (b.get("hands") or {}).items():  # anybody's hands (only if a page sets them)
            if name_h in held:
                held[name_h] = prop_h
        emo_at.append(dict(emo))
        act_at.append(dict(act))
        prop_at.append(dict(held))

    ref_cam = toon_twist() and not silent  # the big channels' camera grammar (Toon Twist only)
    trans = plan_transitions(story, beats, scene_pos, inserts, feet0, s0) if ref_cam else []
    cam_state = {"last": None, "from": None, "bi": -1}
    xfade_src = [None]
    kicks = []  # (time, strength): the picture jumps and flips every frame, gone in 7 frames
    if ref_cam:
        for k2, b2 in enumerate(beats):
            if b2["event"] == "explosion":
                kicks.append((b2["start"] + EVENT_DELAY, 1.4))
            elif b2["event"] == "anvil_drop":
                kicks.append((b2["start"] + EVENT_DELAY + 0.42, 1.2))
            elif b2["event"] == "lightning":
                kicks.append((b2["start"] + EVENT_DELAY, 0.8))
            if b2["action"] == "fall":
                kicks.append((b2["start"] + 0.35, 1.0))
        log(f"Camera: {sum(k == 'glide' for k in trans)} glides, {sum(k in ('cut', 'whip') for k in trans)} cuts, "
            f"{sum(k == 'xfade' for k in trans)} cross-fades, {len(kicks)} impact kicks")

    wav = Path(tmp) / "mix.wav"
    save_wav(audio, wav)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    fg = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    # film look: vignette and grain, made once
    vignette = cairo.RadialGradient(W / 2, H * 0.45, H * 0.32, W / 2, H * 0.45, H * 0.78)
    vignette.add_color_stop_rgba(0, 0, 0, 0, 0)
    vignette.add_color_stop_rgba(1, 0.03, 0.02, 0.08, 0.36)
    rng = np.random.default_rng(7)
    grains = []
    for _ in range(4):
        g = rng.normal(128, 40, (H // 2, W // 2)).clip(0, 255).astype(np.uint8)
        grains.append(pil_to_surface(Image.fromarray(g, "L").convert("RGB")))
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav),
         "-vf", "eq=saturation=1.18:contrast=1.06,unsharp=5:5:0.35",  # punchier colour, crisper lines
         "-c:v", "libx264", "-preset", "medium", "-tune", "animation", "-crf", "18",
         "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
         "-movflags", "+faststart", str(out_path)], stdin=subprocess.PIPE)

    for i in range(n):
        t = i / FPS
        bi = max([k for k, b in enumerate(beats) if b["start"] - 0.05 <= t] or [0])
        beat = beats[bi]
        si = beat["scene"]
        shot = beat["shot"]
        far = shot == "far" and not staged
        s = s0 * (0.55 if far else 1)
        feet = H * 0.87 if far else feet0
        walk_k = (s0 / 1.2) if staged else (0.5 if far else 1)  # walking distance follows the character's size

        # where everyone stands right now (walkers and runners move, arrivals walk in and stay)
        xs, hidden = {}, set()
        for name in scene_pos[si]:
            arr = next((k for k, b2 in enumerate(beats) if b2["scene"] == si and b2["focus"] == name
                        and b2["action"] == "arrive"), None)
            if arr is not None and bi < arr:
                hidden.add(name)  # not in the scene yet
        if RUN_EXIT:  # pages that set it: whoever ran off stays away until they speak or act again
            for name in scene_pos[si]:
                gone = False
                for k2 in range(bi + 1):
                    b2 = beats[k2]
                    if b2["scene"] != si:
                        continue
                    runner = name == b2["focus"] or name in (b2.get("together") or ())
                    if runner or name == b2["speaker"]:
                        gone = runner and b2["action"] == "run" and k2 < bi
                if gone:
                    hidden.add(name)
        for name, x in scene_pos[si].items():
            x = W / 2 + (x - W / 2) * 0.55 if far else x
            face = 0 if len(scene_pos[si]) == 1 else (1 if scene_pos[si][name] < W / 2 else -1)
            a_name, a_start = act_at[bi][name]
            if RUN_EXIT and a_name == "run":
                face = run_exit_dir(scene_pos[si], act_at[bi])
            xs[name] = x + char_shift(a_name, t - a_start, face) * walk_k
            if a_name == "arrive":  # walks in from the nearest edge, then stays
                k_in = min(1, (t - a_start) / 1.6)
                edge = ((W + 260) if x >= W / 2 else -260) if not staged else (W * 1.12 if x >= W / 2 else -W * 0.12)
                xs[name] = edge + (xs[name] - edge) * (1 - (1 - k_in) ** 2)
            elif a_name == "hug":  # moves next to the nearest person
                others_x = [ox for on, ox in scene_pos[si].items() if on != name]
                if others_x:
                    tx_ = min(others_x, key=lambda ox: abs(ox - x))
                    gap = abs(tx_ - x) - 200 * (s / 1.2 if staged else (0.55 if far else 1))
                    xs[name] = x + math.copysign(1, tx_ - x) * max(0, gap) * min(1, (t - a_start) / 0.6)

        f_name, f_start = act_at[bi][beat["focus"]]
        f_face = 0 if len(scene_pos[si]) == 1 else (1 if scene_pos[si][beat["focus"]] < W / 2 else -1)
        fall = (f_face or 1) * min(1, (t - f_start) / 0.35) if f_name == "fall" else 0.0
        ext = BUILDS[story["cast"][beat["focus"]].get("build", "average")]["leg"] - 300
        if (act_at[bi][beat["focus"]][0] in ("sit", "sit_desk")
                and getattr(draw_character, "__module__", "") == __name__):
            ext = seat_height(story["cast"][beat["focus"]]) - 300
        z, cx, cy, rot, bg_dy = (stage_shot if staged else plan_shot)(beat, xs, feet, s, fall, ext)
        if staged and f_name == "arrive" and t - f_start < 1.6:  # someone walks in: a wider shot that shows it
            z = min(z, 2.0)
            cy = min(cy, feet - 0.26 * H / z)
        nxt = beats[bi + 1]["start"] if bi + 1 < len(beats) else dur
        if ref_cam:
            el = max(0.0, t - beat["start"])
            frames = el * FPS
            creep = {"far": 1.0035, "wide": 1.0025}.get(shot, 1.0016)  # wide views close in faster
            if emphasis(beat):  # punch words: a fast push for ~35 frames, then the slow creep
                fast = min(frames, 35)
                push = (1.006 ** fast) * (creep ** max(0.0, frames - 35))
                if not rot:
                    rot = (0.06 if bi % 2 else -0.06) * smootherstep(frames / 18)
            else:  # every hold keeps pushing in, never a dead-still camera
                push = creep ** frames
            if beat.get("steady"):  # (pages) a line framed exactly, e.g. everybody on one rope: barely any push
                push, rot = min(push, 1.04), 0.0
            z *= min({"far": 1.6, "wide": 1.45, "closeup": 1.12, "extreme_closeup": 1.08}.get(shot, 1.3), push)
            if rot:
                z *= 1 + abs(rot)
            if cam_state["bi"] != bi:  # a new beat starts: remember where the camera was
                cam_state["from"], cam_state["bi"] = cam_state["last"], bi
            if trans[bi] == "glide" and cam_state["from"] is not None:
                g = min(0.7, 0.6 * max(0.3, nxt - beat["start"]))
                k = smootherstep(el / g)
                z0, cx0, cy0, r0 = cam_state["from"]
                z = math.exp(math.log(z0) + (math.log(z) - math.log(z0)) * k)
                cx, cy, rot = cx0 + (cx - cx0) * k, cy0 + (cy - cy0) * k, r0 + (rot - r0) * k
            half_w, half_h = W / (2 * z), H / (2 * z)
            cx = min(max(cx, half_w), W - half_w)
            cy = min(max(cy, half_h), H - half_h)
            cam_state["last"] = (z, cx, cy, rot)
        else:
            prog = min(1, (t - beat["start"]) / max(0.5, nxt - beat["start"]))
            prog = prog * prog * (3 - 2 * prog)  # ease in and out, like a real camera operator
            z *= 1 + 0.06 * prog  # slow push-in
            cx += (prog - 0.5) * 40 * (1 if bi % 2 else -1)  # slow drift for parallax
            if rot:
                z *= 1.12
            half_w, half_h = W / (2 * z), H / (2 * z)
            cx = min(max(cx, half_w), W - half_w)
            cy = min(max(cy, half_h), H - half_h)

        # visual gags active right now (from this scene's beats)
        active = []
        for k2, b2 in enumerate(beats):
            if b2["event"] == "none" or b2["scene"] != si:
                continue
            fn, layer, lasting = EVENTS[b2["event"]]
            st = b2["start"] + EVENT_DELAY
            if story.get("hook") and (HOOK_IN_VIDEO if HOOK_IN_VIDEO is not None else not toon_twist()) \
                    and b2["event"] in ("question_marks", "lightbulb", "zzz", "hearts"):
                st = max(st, 2.6)  # don't stack gags on top of the hook title
            end2 = (beats[k2 + 1]["start"] + 0.15 if k2 + 1 < len(beats) else dur) if lasting else st + 2.2
            if st <= t <= end2:
                fx = xs.get(b2["focus"], W / 2)
                fext = BUILDS[story["cast"][b2["focus"]].get("build", "average")]["leg"] - 300
                head = feet - (552 + fext) * s
                active.append((b2["event"], fn, layer, t - st,
                               {"x": fx, "head": head, "feet": feet, "s": s, "text": b2.get("screen_text", ""),
                                "screen": (W / 2 + (fx - cx) * z, H / 2 + (head - cy) * z),
                                "view": (cx - W / (2 * z), cy - H / (2 * z), cx + W / (2 * z), cy + H / (2 * z))}))
        if ref_cam:  # impact kicks: the picture flips side every frame and settles within 7 frames
            for t0, g in kicks:
                fk = (t - t0) * FPS
                if 0 <= fk < 7:
                    a = g * (1 - fk / 7) * (1 if int(fk) % 2 == 0 else -1)
                    cx += 7 * a / z
                    cy += 4 * a / z
                    rot += 0.004 * a
        else:
            for name_ev, _, _, lt, _ in active:  # impacts shake the camera
                if (name_ev == "explosion" and lt < 0.5) or (name_ev == "anvil_drop" and 0.35 < lt < 0.6):
                    cx += random.uniform(-16, 16) / z
                    cy += random.uniform(-16, 16) / z

        # background moves less than the characters: that difference reads as depth
        if staged:  # a long lens: the place zooms much less than the people, so it stays sharp and readable
            zb = max(1.0, z) ** 0.3
            cxb, cyb = W / 2 + (cx - W / 2) * 0.5, H / 2 + (cy - H / 2) * 0.35
            mx, my = BG_W / 2 - W / (2 * zb) - 2, BG_H / 2 - H / (2 * zb) - 2
            cxb = min(max(cxb, W / 2 - mx), W / 2 + mx)
            cyb = min(max(cyb, H / 2 + bg_dy - my), H / 2 + bg_dy + my)
            blur = BLUR_STAGE.get(shot, 1.0)
        else:
            zb = 1 + (z - 1) * 0.75
            cxb, cyb = W / 2 + (cx - W / 2) * 0.75, H / 2 + (cy - H / 2) * 0.75
            blur = BLUR_FOR.get(shot, BLUR_FOR.get("medium", 0))
        ctx.save()
        ctx.translate(W / 2, H / 2)
        ctx.rotate(rot)
        ctx.scale(zb, zb)
        ctx.translate(-cxb, -cyb)
        ctx.set_source_surface(bgs[si][blur], W / 2 - BG_W / 2, H / 2 - BG_H / 2 + bg_dy)
        ctx.get_source().set_filter(cairo.FILTER_BILINEAR)
        ctx.paint()
        ctx.restore()
        if far:  # a little haze makes distance feel real
            ctx.set_source_rgba(0.85, 0.9, 1.0, 0.08)
            ctx.paint()

        stats = bgs[si]["stats"]
        _LIGHT["dir"] = stats["light"]
        _LIGHT["shadow"] = tuple(c * 0.35 for c in stats["ground"])
        others = [c for c in scene_pos[si] if c != beat["focus"]]
        shoulder = others[0] if shot == "over_shoulder" and others else None
        talking_now = beat["speaker"] if beat["start"] <= t <= beat["end"] else None
        ctx.push_group()  # characters on their own layer so they can take the scene's light
        ctx.save()
        ctx.translate(W / 2, H / 2)
        ctx.rotate(rot)
        ctx.scale(z, z)
        ctx.translate(-cx, -cy)
        for _, fn, layer, lt, geo in active:
            if layer == "back":
                fn(ctx, lt, geo, t)
        order = sorted(xs, key=lambda c: c == beat["focus"])  # focus drawn last, on top
        for name in order:
            if name == shoulder or name in hidden:
                continue
            face = 0 if len(xs) == 1 else (1 if scene_pos[si][name] < W / 2 else -1)
            a_name, a_start = act_at[bi][name]
            if RUN_EXIT and a_name == "run":  # runs the way it leaves
                face = run_exit_dir(scene_pos[si], act_at[bi])
            elif GROUP_FACE and a_name in GROUP_FACE:
                same = bi > 0 and beats[bi - 1]["scene"] == si
                face = group_dir(scene_pos[si], act_at[bi], a_name, story["scenes"][si],
                                 act_at[bi - 1] if same else None) or face
            hop = 0.0
            if emo_at[bi][name] == "shocked" and beat["focus"] == name and a_name == "idle":
                hop = max(0, 50 - (t - beat["start"]) * 220)
            loom = 1.1 if shot == "low_angle" and name == beat["focus"] else 1.0
            draw_act, draw_at = a_name, t - a_start
            if a_name == "arrive":
                draw_act = "walk" if draw_at < 1.6 else "idle"
            if a_name == "hug" and len(xs) > 1:  # face the person being hugged
                tx_ = min((ox for on, ox in xs.items() if on != name), key=lambda ox: abs(ox - xs[name]))
                face = 1 if tx_ > xs[name] else -1
            draw_character(ctx, story["cast"][name], xs[name], feet, s, face, emo_at[bi][name],
                           levels[i] if talking_now == name else 0, talking_now == name,
                           any(0 <= t - b < 0.11 for b in blinks[name]), t + hash(name) % 7, hop,
                           draw_act, draw_at, loom, None if draw_act == "hug" else prop_at[bi][name])
        if CAST_OVERLAY:  # view: where the background sits on screen right now, so a page can find a spot in it
            CAST_OVERLAY(ctx, t, {"bg": (zb, cxb, cyb, bg_dy, rot), "scene": si, "beat": beat})
        for _, fn, layer, lt, geo in active:
            if layer == "front":
                fn(ctx, lt, geo, t)
        ctx.restore()
        ctx.set_operator(cairo.OPERATOR_ATOP)  # tint the characters with the colour of the scene
        ctx.set_source_rgba(*stats["avg"], 0.10)
        ctx.paint()
        if staged and "key" in stats:  # lit by the place: warm key light on one side, violet-blue shade on the other
            lit = 0 if stats["light"] < 0 else W
            g = cairo.LinearGradient(lit, 0, W - lit, 0)
            g.add_color_stop_rgba(0, *stats["key"], 0.16)
            g.add_color_stop_rgba(0.55, *stats["key"], 0.04)
            g.add_color_stop_rgba(1, *stats["shade"], 0.2)
            ctx.set_source(g)
            ctx.paint()
        if NIGHT_DIM and stats["bright"] < 0.25:  # a dark (night) place: people take the moonlight too
            ctx.set_operator(cairo.OPERATOR_ATOP)
            ctx.set_source_rgba(0.04, 0.06, 0.2, NIGHT_DIM)
            ctx.paint()
        ctx.set_operator(cairo.OPERATOR_OVER)
        ctx.pop_group_to_source()
        ctx.paint()

        if shoulder:  # the other character, huge and out of focus in the foreground
            fc = cairo.Context(fg)
            fc.set_operator(cairo.OPERATOR_CLEAR)
            fc.paint()
            fc.set_operator(cairo.OPERATOR_OVER)
            left = xs[shoulder] < xs[beat["focus"]]
            draw_character(fc, story["cast"][shoulder], W * (0.06 if left else 0.94), H * 1.62, 3.0,
                           1 if left else -1, "neutral", 0, False, False, t, prop=prop_at[bi][shoulder])
            fc.set_source_rgba(0, 0, 0.05, 0.25)
            fc.set_operator(cairo.OPERATOR_ATOP)
            fc.paint()
            ctx.set_source_surface(blurred_layer(fg, 14), 0, 0)
            ctx.paint()

        weather = story["scenes"][si].get("weather")
        if weather == "rain":  # weather keeps falling across cuts
            _ev_rain(ctx, t, {}, t)
        elif weather == "snow":
            _weather_snow(ctx, t)
        for name_ev, fn, layer, lt, geo in active:
            if layer == "screen":
                fn(ctx, lt, geo, t)
            if name_ev == "lightning" and lt < 0.15:
                ctx.set_source_rgba(1, 1, 1, 0.55 * (1 - lt / 0.15))
                ctx.paint()

        ins = inserts.get(bi)
        span = max(0.5, nxt - beat["start"])
        if ins is not None and t - beat["start"] < beat.get("insert_from", 0) * span:
            ins = None  # the act first, the close-up later in the line
        if ins is not None and INSERT_PANEL:  # a framed picture above the cast (pages that set it)
            t0 = beat["start"] + beat.get("insert_from", 0) * span
            if bi == 0 and story.get("hook") and (HOOK_IN_VIDEO if HOOK_IN_VIDEO is not None else not toon_twist()):
                t0 = max(t0, HOOK_CARD_AT)  # the hook title first, then it makes room for the card
                if nxt - t0 < 0.8:
                    t0 = nxt  # a very short first line: no time for a card, the title stays
            if t >= t0:
                insert_panel(ctx, ins, t - t0, span)
            else:
                ins = None  # (a name tag stays in its usual place until the card is up)
        elif ins is not None:  # cutaway: the picture fills the screen with a slow push-in
            kk = min(1, max(0, (t - beat["start"]) / span))
            zi = 1.0 + 0.07 * (kk * kk * (3 - 2 * kk))
            ctx.save()
            ctx.translate(W / 2 + (kk - 0.5) * 24, H / 2)
            ctx.scale(zi, zi)
            ctx.set_source_surface(ins, -ins.get_width() / 2, -ins.get_height() / 2)
            ctx.get_source().set_filter(cairo.FILTER_GOOD)
            ctx.paint()
            ctx.restore()

        # colour grade: scene mood, vignette, fine film grain
        ctx.save()
        ctx.set_operator(cairo.OPERATOR_SOFT_LIGHT)
        ctx.set_source_rgba(*stats["avg"], 0.22)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_OVER)
        if ref_cam:  # the light follows the story: day, golden hour, night-blue for the explanation
            mood = beat.get("light") or story["scenes"][si].get("light", "day")
            prev_mood = None
            if bi > 0 and beats[bi - 1]["scene"] == si:
                prev_mood = beats[bi - 1].get("light") or story["scenes"][si].get("light", "day")
            k_l = min(1.0, (t - beat["start"]) / 0.5) if prev_mood and prev_mood != mood else 1.0
            painted = story["scenes"][si].get("light", "day")  # the background is already painted in this light

            def strength(m_):
                return 1.0 if m_ != painted else {"golden": 0.35, "night": 0.3}.get(m_, 0.0)
            if k_l < 1:
                grade_light(surf, ctx, prev_mood, (1 - k_l) * strength(prev_mood))
            grade_light(surf, ctx, mood, k_l * strength(mood))
        ctx.set_source(vignette)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_OVERLAY)
        ctx.scale(2, 2)
        ctx.set_source_surface(grains[i % 4], 0, 0)
        ctx.paint_with_alpha(0.07)
        ctx.restore()

        # whip pan on every other cut (not in quiet, emotional stories)
        whip_out = (trans[bi + 1] == "whip") if ref_cam and bi + 1 < len(beats) else (bi % 2 == 0)
        whip_in = (trans[bi] == "whip") if ref_cam else (bi > 0 and (bi - 1) % 2 == 0)
        if not silent and whip_out and bi + 1 < len(beats) and beats[bi + 1]["scene"] == si and 0 <= nxt - t < 0.1:
            k = 1 - (nxt - t) / 0.1
            surf.flush()
            sm = smear(surf, 220 * k, 1)
            ctx.save()
            ctx.set_operator(cairo.OPERATOR_SOURCE)
            ctx.set_source_surface(sm, 0, 0)
            ctx.paint()
            ctx.restore()
        if (not silent and bi > 0 and whip_in and beats[bi - 1]["scene"] == si
                and 0 <= t - beat["start"] < 0.1):
            k = 1 - (t - beat["start"]) / 0.1
            surf.flush()
            sm = smear(surf, 220 * k, 1)
            ctx.save()
            ctx.set_operator(cairo.OPERATOR_SOURCE)
            ctx.set_source_surface(sm, 0, 0)
            ctx.paint()
            ctx.restore()

        chunk = next((c for c in chunks if c["start"] <= t < c["end"]), None)
        if chunk:
            cs = caps.surface(chunk["text"])
            age = t - chunk["start"]
            pop = 0.82 + 0.18 * min(1, age / 0.08)
            ctx.save()
            ctx.translate(W / 2, H * CAPTION_Y)
            ctx.scale(pop, pop)
            ctx.set_source_surface(cs, -cs.get_width() / 2, -cs.get_height() / 2)
            ctx.paint()
            ctx.restore()

        label = beat.get("label")
        if label and hasattr(caps, "label") and not (story.get("hook") and t < 2.6):  # a name tag (pages that set it)
            ls = caps.label(label)
            age = t - beat["start"]
            k = min(1, age / 0.12)
            sc = 0.7 + 0.3 * k + 0.06 * math.sin(min(1, age / 0.25) * math.pi)
            ctx.save()
            on_card = INSERT_PANEL and ins is not None  # a picture card is up: the tag sits on its bottom edge
            ctx.translate(W / 2, H * (sum(INSERT_PANEL) + 0.004) if on_card else H * 0.13)
            ctx.scale(sc, sc)
            ctx.set_source_surface(ls, -ls.get_width() / 2, -ls.get_height() / 2)
            ctx.paint_with_alpha(k)
            ctx.restore()

        note = beat.get("top_text") or story.get("top_text")
        if silent and note:  # silent stories: one line of text on a white card at the top
            ns = caps.note(note)
            prev = beats[bi - 1].get("top_text") if bi > 0 else None
            a = min(1, (t - beat["start"]) / 0.3) if note != prev else 1
            ctx.set_source_surface(ns, W / 2 - ns.get_width() / 2, H * 0.085)
            ctx.paint_with_alpha(a)

        show_hook = (not toon_twist()) if HOOK_IN_VIDEO is None else HOOK_IN_VIDEO
        hook_end, hook_out = 2.6, 2.35
        if INSERT_PANEL and 0 in inserts:  # a picture card on the first line: the title leaves when it comes
            first_end = beats[1]["start"] if len(beats) > 1 else dur
            card_at = max(HOOK_CARD_AT, beats[0]["start"] + beats[0].get("insert_from", 0)
                          * max(0.5, first_end - beats[0]["start"]))
            if first_end - card_at >= 0.8:
                hook_end = min(2.6, card_at + 0.1)
                hook_out = hook_end - 0.25
        if story.get("hook") and t < hook_end and not silent and show_hook:  # big hook title (Page #2, Page #3)
            hs = caps.hook(story["hook"])
            k = min(1, t / 0.12)
            sc = 0.6 + 0.48 * k - 0.08 * max(0, min(1, (t - 0.12) / 0.1))
            sc *= 1 + 0.025 * math.sin(t * 9)
            out = max(0, (t - hook_out) / 0.25)
            ctx.save()
            ctx.translate(W / 2, H * 0.14 - out * 500)
            ctx.rotate(-0.04 + 0.02 * math.sin(t * 5))
            ctx.scale(sc, sc)
            ctx.set_source_surface(hs, -hs.get_width() / 2, -hs.get_height() / 2)
            ctx.paint_with_alpha(1 - out)
            ctx.restore()

        if ref_cam:
            shown = t - (beat["start"] - 0.05)  # a beat is on screen from 0.05 s before its first word
            if bi == 1 and story.get("hook") and 0 <= shown < 4 / FPS:  # white flash after the hook
                ctx.set_source_rgba(1, 1, 1, 0.85 * (1 - shown * FPS / 4))
                ctx.paint()
            if trans[bi] == "xfade" and xfade_src[0] is not None and 0 <= shown < 7 / FPS:
                ctx.set_source_surface(xfade_src[0], 0, 0)  # 7-frame cross-fade to a new place
                ctx.paint_with_alpha(1 - shown * FPS / 7)
            if bi + 1 < len(trans) and trans[bi + 1] == "xfade" and 0 <= (nxt - 0.05) - t < 1 / FPS:
                surf.flush()
                keep = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
                kc = cairo.Context(keep)
                kc.set_source_surface(surf, 0, 0)
                kc.paint()
                xfade_src[0] = keep
        elif (i > 0 and bi > 0 and beats[bi - 1]["scene"] != si and t - beat["start"] < 0.25
                and story["scenes"][beats[bi - 1]["scene"]]["place"] != story["scenes"][si]["place"]):
            ctx.set_source_rgba(0, 0, 0, 1 - (t - beat["start"]) / 0.25)  # fade in on scene change
            ctx.paint()

        surf.flush()
        proc.stdin.write(surf.get_data())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg failed")


# ----------------------------------------------------------------- 6. publish
def publish_reel(video_path, description):
    if not (FB_PAGE_ID and FB_TOKEN):
        raise RuntimeError("FB_PAGE_ID / FB_PAGE_TOKEN missing")
    base = f"https://graph.facebook.com/{GRAPH_VERSION}/{FB_PAGE_ID}/video_reels"
    r = requests.post(base, data={"upload_phase": "start", "access_token": FB_TOKEN}, timeout=60)
    r.raise_for_status()
    video_id, upload_url = r.json()["video_id"], r.json()["upload_url"]
    with open(video_path, "rb") as f:
        r = requests.post(upload_url, data=f, timeout=900, headers={
            "Authorization": f"OAuth {FB_TOKEN}", "offset": "0",
            "file_size": str(os.path.getsize(video_path))})
    r.raise_for_status()
    r = requests.post(base, timeout=60, data={
        "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
        "description": description, "access_token": FB_TOKEN})
    r.raise_for_status()
    return video_id


def make_cover(video_path, hook=None, at=0.55):
    """The opening frame (the act) with the hook words on top: the picture people see in the Page's grid."""
    frame = Path(video_path).with_suffix(".frame.png")
    cover = Path(video_path).with_suffix(".cover.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video_path), "-frames:v", "1",
                    str(frame)], check=True, timeout=60)
    surf = cairo.ImageSurface.create_from_png(str(frame))
    if hook:
        ctx = cairo.Context(surf)
        hs = Captions(ensure_fonts(), []).hook(hook)
        g = cairo.LinearGradient(0, 0, 0, H * 0.42)  # a soft shade behind the words so they read on any picture
        g.add_color_stop_rgba(0, 0, 0, 0, 0.45)
        g.add_color_stop_rgba(1, 0, 0, 0, 0)
        ctx.set_source(g)
        ctx.paint()
        ctx.set_source_surface(hs, (W - hs.get_width()) / 2, H * 0.09)
        ctx.paint()
    surf.write_to_png(str(cover))
    return cover


def set_cover(video_id, video_path, at=0.55, hook=None):
    """Puts the opening frame with the hook words on the reel as its cover instead of a random frame."""
    try:
        cover = make_cover(video_path, hook, at)
    except Exception as e:
        log(f"Cover: could not make the picture ({e})")
        return False
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{video_id}/thumbnails"
    for attempt in range(4):  # Facebook needs a moment to process a new reel
        time.sleep(20)
        try:
            with open(cover, "rb") as f:
                r = requests.post(url, timeout=60, files={"source": ("cover.png", f, "image/png")},
                                  data={"is_preferred": "true", "access_token": FB_TOKEN})
            if r.ok:
                log("Cover set: the opening frame with the hook words")
                return True
            log(f"Cover attempt {attempt + 1}: HTTP {r.status_code} {r.text[:160]}")
            if r.status_code in (401, 403):
                return False
        except requests.RequestException as e:
            log(f"Cover attempt {attempt + 1}: {e}")
    return False


INSIGHT_METRICS = "post_video_avg_time_watched,fb_reels_total_plays,post_impressions_unique"


_RESULTS = []


def recent_results(limit=12):
    """How the last reels did (needs the read_insights permission on the Page token; skipped quietly without)."""
    if OFFLINE or not FB_TOKEN:
        return []
    if _RESULTS:
        return _RESULTS[0]
    _RESULTS.append([])
    out = _RESULTS[0]
    for h in [h for h in load_history() if h.get("video_id")][-limit:]:
        try:
            r = requests.get(f"https://graph.facebook.com/{GRAPH_VERSION}/{h['video_id']}/video_insights",
                             params={"metric": INSIGHT_METRICS, "access_token": FB_TOKEN}, timeout=30)
        except requests.RequestException:
            continue
        if not r.ok:
            log(f"Results not readable yet (HTTP {r.status_code}); add read_insights to the token to turn this on")
            return []
        vals = {}
        for m in r.json().get("data", []):
            v = (m.get("values") or [{}])[-1].get("value")
            if isinstance(v, (int, float)):
                vals[m.get("name")] = v
        if vals:
            secs = vals.get("post_video_avg_time_watched", 0) / 1000
            out.append({"title": h["title"], "first": h.get("first", ""), "format": h.get("format", ""),
                        "seconds": round(secs, 1), "plays": vals.get("fb_reels_total_plays", 0)})
    if out:
        log("Recent results: " + "; ".join(f"{o['title']} {o['seconds']}s" for o in out[-6:]))
    return out


# ----------------------------------------------------------------- main
def video_qa(video):
    """Checks a finished video like the big channels' QA: black or frozen stretches, and the loudness."""
    problems, info = [], {}
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf",
                            "blackdetect=d=0.2:pix_th=0.06,freezedetect=n=0.002:d=1.0", "-af", "ebur128=peak=true",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=900)
        err = r.stderr
        black = sum(float(v) for v in re.findall(r"black_duration:\s*([\d.]+)", err))
        frozen = [float(v) for v in re.findall(r"freeze_duration:\s*([\d.]+)", err)]
        lufs = re.findall(r"I:\s*(-?[\d.]+) LUFS", err)
        info = {"black": round(black, 2), "frozen": round(max(frozen or [0]), 2),
                "lufs": float(lufs[-1]) if lufs else None}
        if black > 0.4:
            problems.append(f"{black:.1f}s of black picture")
        if frozen and max(frozen) >= 1.5:
            problems.append(f"the picture freezes for {max(frozen):.1f}s")
        if info["lufs"] is not None and not -18 <= info["lufs"] <= -11:
            problems.append(f"loudness {info['lufs']:.1f} LUFS (target {LOUDNESS:g})")
    except Exception as e:
        log(f"QA check skipped ({e})")
        return [], {}
    log(f"QA: black {info.get('black')}s, longest freeze {info.get('frozen')}s, loudness {info.get('lufs')} LUFS"
        f" -> {'; '.join(problems) or 'all good'}")
    return problems, info


def gemini_vision(prompt, images):
    """Gemini with pictures (frames of the finished video). Lite models first: they have the biggest free quota."""
    import base64
    parts = [{"text": prompt}] + [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(im).decode()}}
                                  for im in images]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    try:
        models = gemini_models()
    except Exception as e:
        log(f"Viewer check: could not list models ({e})")
        return None
    order = [m for m in models if "lite" in m] + [m for m in models if "lite" not in m]
    for model in order[:6]:
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": GEMINI_KEY}, json=body, timeout=180)
            if not r.ok:
                continue
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text.strip().removeprefix("```json").removesuffix("```"))
        except Exception:
            continue
    return None


def viewer_check(video, beats):
    """A first-time 'viewer' AI looks at one frame per line (captions burned in) and says if the story is clear."""
    frames, lines = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for b in beats:
            mid = b["start"] + (b["end"] - b["start"]) * 0.6
            path = f"{tmp}/f{len(frames)}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{mid:.2f}", "-i", str(video), "-frames:v", "1",
                            "-vf", "scale=360:-1", "-q:v", "5", path], check=False)
            try:
                frames.append(open(path, "rb").read())
            except OSError:
                continue
            who = "Narrator" if b.get("speaker") == "narrator" else b.get("speaker", "Narrator")
            lines.append(f"Frame {len(frames)}: {who} says \"{b.get('text', '')}\"")
    if not frames:
        return None
    prompt = f"""You are a first-time viewer scrolling Facebook Reels. These {len(frames)} frames are from one short
cartoon video, in order (one per line). What you hear during each frame:
{chr(10).join(lines)}

1. In one sentence, what is the story?
2. clarity 1-10: does what you SEE in each frame match what you HEAR, and is the story easy to follow?
   (9-10 = crystal clear; below 6 = confusing).
3. funny 1-10: would you laugh or smile?
4. List every frame where the picture and the words don't match or something is confusing.
Return ONLY JSON: {{"story": "...", "clarity": 0, "funny": 0, "problems": ["frame N: ..."]}}"""
    return gemini_vision(prompt, frames)


_VOICE_BOOST = [0]  # extra % speed when a draft runs a little long


async def main():
    """Writes, voices and renders a reel; an AI viewer checks the finished video and a confusing one is remade."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    best, renders = None, 0
    for attempt in range(4):
        if renders >= 2:  # at most two finished videos per run (GitHub minutes)
            break
        story = get_good_story()
        with tempfile.TemporaryDirectory() as tmp:
            log("Generating voices...")
            voice, beats = await build_audio(story, tmp)
            dur = len(voice) / SR
            max_len = SECRET_MAX_LEN if story.get("format") == "secret" and toon_twist() else MAX_LEN
            if max_len < dur <= max_len * 1.3 and not OFFLINE:  # a little long: speak faster, don't rewrite
                _VOICE_BOOST[0] = min(25, int((dur / max_len - 1) * 100) + 5)
                log(f"Story is {dur:.1f}s, re-recording the voices {_VOICE_BOOST[0]}% faster")
                try:
                    voice, beats = await build_audio(story, tmp)
                finally:
                    _VOICE_BOOST[0] = 0
                dur = len(voice) / SR
            if not MIN_LEN <= dur <= max_len * 1.05 and not OFFLINE:
                log(f"Story is {dur:.1f}s - outside {MIN_LEN}-{max_len}s, writing a new one")
                continue
            audio = soundtrack(voice, beats, story)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            out = OUT_DIR / f"reel-{stamp}.mp4"
            log(f"Rendering {dur:.1f}s video...")
            render(story, voice, audio, beats, out, tmp)
            renders += 1
        score = 7
        qa_problems = []
        if toon_twist() and story.get("mode") != "silent":
            qa_problems, qa_info = video_qa(out)
            story["qa"] = {**qa_info, "problems": qa_problems}
        if not OFFLINE and story.get("mode") != "silent":
            qa = viewer_check(out, beats)
            if qa is None:
                log("Viewer check unavailable right now (Gemini busy); trusting the editor's review")
            else:
                try:
                    score = int(round(float(qa.get("clarity", 0))))
                except (TypeError, ValueError):
                    score = 0
                log(f"Viewer check: clarity {score}/10, funny {qa.get('funny')}/10. Understood: {qa.get('story', '')} "
                    f"Problems: {qa.get('problems') or 'none'}")
                story["viewer_check"] = qa
        if any("black" in p or "freezes" in p for p in qa_problems):
            score = min(score, 4)  # a broken picture never gets posted when a remake is possible
            log("QA found a broken picture, treating this video as a failed take")
        (OUT_DIR / f"reel-{stamp}.json").write_text(json.dumps(story, ensure_ascii=False, indent=2))
        if best is None or score > best[0]:
            best = (score, story, out)
        if score >= 6:
            break
        log("The viewer found it confusing, making a new story")
    if best is None:
        raise RuntimeError("Could not make a story of the right length")
    score, story, out = best
    if score < 5:
        raise RuntimeError(f"Skipped this slot: the best video was still confusing (clarity {score}/10)")

    caption = story["caption"]
    if story.get("mode") == "silent" and story.get("top_text") and story["top_text"] not in caption:
        caption = f"{story['top_text']}\n\n{caption}"
    description = f"{caption}\n\n{' '.join(story['hashtags'])}".strip()
    if OFFLINE or DRY_RUN:
        log(f"Saved {out} (not published)")
        return
    vid = publish_reel(out, description)
    story["video_id"] = vid
    save_history(story)
    if toon_twist():
        try:
            set_cover(vid, out, hook=story.get("hook"))
        except Exception as e:  # the reel is already live: a cover problem must not fail the run
            log(f"Cover skipped ({e})")
    notify(f"✅ Published: {story['title']} (video id {vid})")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        notify(f"❌ Cartoon bot failed: {e}")
        sys.exit(1)
