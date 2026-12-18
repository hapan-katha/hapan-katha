"""Hapan Katha (හපන් කතා), Page #3: the Toon Twist engine in SINHALA.

Same characters, camera, sound and QA as Toon Twist (cartoon_bot.py + toon_rig.py + rml_character.py), with:
  - stories, captions, cover words, caption text and hashtags in natural spoken Sinhala,
  - Sri Lankan topics in three formats (one of each every day, rotating through the time slots):
    "the real reason" (secret), Andare / Mahadenamutta style folk tales, and funny true Sri Lankan history,
  - Sinhala voices (edge-tts si-LK-SameeraNeural / si-LK-ThiliniNeural, characters told apart by pitch),
  - a Sinhala font (Noto Sans Sinhala ExtraBold) that is shaped correctly (Pillow + libraqm),
  - its own schedule: 7:30 AM, 12:30 PM and 8:30 PM Sri Lanka time.

Run it instead of cartoon_bot.py:   python hapan_katha.py      (offline test: python hapan_katha.py --offline)
cartoon_bot.py itself is NOT changed, so Toon Twist and Tiny Heart Tales keep working exactly as before.
"""
import asyncio
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

os.environ["LANGUAGE"] = "sinhala"  # must be set before the engine is imported
if (os.environ.get("DRY_RUN") or "").strip().lower() == "preview":  # free preview: make the video, never post
    os.environ["DRY_RUN"] = "1"

import cairo  # noqa: E402
import requests  # noqa: E402
from PIL import Image, ImageDraw, ImageFont, features  # noqa: E402

import cartoon_bot as cb  # noqa: E402

PAGE_NAME = "හපන් කතා"
PAGE_TAG = "#HapanKatha"  # English only (owner, 5 Dec 2026): easy to type and search
SL_OFFSET = 5.5  # Sri Lanka is UTC+5:30

# ----------------------------------------------------------------- topics (Sri Lankan, never Old West)
RELATABLE_SI = [
    "a crowded private bus and its conductor", "a three-wheeler ride and the meter that is 'not working'",
    "a power cut at the worst possible moment", "A/L tuition class life", "the family WhatsApp group",
    "relatives at a wedding asking 'when is yours?'", "mom's rice and curry portions for guests",
    "the neighbour's dog barking all night", "a government office queue for one signature",
    "the boutique shop's credit book", "the monthly electricity bill", "the uncle who gives career advice",
    "tea time at 4 PM with biscuits", "guests arriving without telling", "a school sports meet",
    "exam results day", "a cricket match in the backyard with neighbours", "a kottu shop at night",
    "rain that starts the moment you leave without an umbrella", "the crowded train to Kandy",
    "mobile data running out", "Sri Lankan time: a 9 o'clock event that starts at 11",
    "a lunch packet in the office", "short eats in a bakery display", "a village kade (shop) that sells everything",
    "dad and the TV remote", "a mother who calls 20 times when you are out", "the first job interview",
    "an online class with a bad connection", "school prefect duty", "a bus stop with no timetable",
    "a mosquito in the room at 2 AM", "a new phone and the parents who want to learn it",
    "a wedding photo shoot", "the office tea maker", "a road with endless road works",
    "sharing one bathroom in a big family", "a birthday cake that must be cut at midnight",
    "grandma's home remedies", "returning home from abroad with gifts for everyone"]
SECRET_SI = [
    "ancient Sri Lankan irrigation tanks and the valve pit (bisokotuwa)", "old farmers' tricks in the paddy fields",
    "stilt fishermen and fishing tricks on the south coast", "the outrigger canoe (oruwa) and why it does not tip over",
    "tea estates: why tea grows on hills and why only 'two leaves and a bud' are plucked",
    "cinnamon peeling and the spice trade", "gem mining in Ratnapura: how heavy gems are found in gravel",
    "railway engineering in the hill country (the Demodara loop, the Nine Arch Bridge)",
    "village market (pola) haggling and prices", "clay pots, cooling and old kitchen science",
    "monsoon winds, rain and the weather", "kite flying and the wind", "cricket: swing, spin and the ball",
    "buses, three-wheelers and road physics", "old ways to keep food without a fridge",
    "coconut trees, climbers and their rope tricks", "why shopkeepers arrange goods the way they do",
    "how con men and tricksters fool people", "sound, echoes and old buildings", "animals that outsmart people",
    "the body, sleep and reflexes", "old medicine and herbal tricks that turned out to work",
    "water, wells and rivers", "fire, smoke and cooking with firewood", "lighthouses and ships at Galle",
    "the hidden math of games, lotteries and luck"]
HISTORY_SI = [
    "the ancient hospital at Mihintale", "the irrigation tanks of Anuradhapura", "the Sigiriya mirror wall graffiti",
    "everyday life in ancient Anuradhapura", "Portuguese words that became everyday Sinhala words",
    "how Ceylon switched from coffee to tea after the coffee leaf disease", "the first train in Sri Lanka (1864)",
    "the first postage stamp of Ceylon", "pearl fishing in the Gulf of Mannar", "the old cinnamon trade",
    "Galle Fort and its builders", "the history of Sri Lankan coins and money", "ancient ships and sea traders",
    "the history of the three-wheeler in Sri Lanka", "the history of the Sinhala alphabet",
    "the old post office and the telegraph in Ceylon", "the first cars and buses in Ceylon",
    "ancient engineers and how they measured slopes", "old village games and where they came from",
    "the history of rice and curry", "the history of hoppers (appa)", "the history of tea plucking"]
FOLK_SI = [
    "Andare tricks the king", "Andare and a feast", "Andare and the royal treasury",
    "Mahadenamutta solves a simple problem in the most complicated way",
    "Mahadenamutta and his disciples go on a journey", "Mahadenamutta gives expert advice",
    "Andare and the king's new elephant", "Mahadenamutta catches a thief", "Mahadenamutta and the village well",
    "Andare and the greedy rich man", "Mahadenamutta teaches his disciples to count", "Andare at a wedding",
    "Mahadenamutta predicts the rain", "Andare sells something useless to the king",
    "Mahadenamutta builds a bridge", "Andare's clever excuse for being late"]
TOPICS = {"relatable": RELATABLE_SI, "secret": SECRET_SI, "history": HISTORY_SI, "folk": FOLK_SI}

# ONE SERIES FOR NOW (owner, 4 Dec 2026: "limit the scope: one topic, different stories", chose Mahadenamutta and
# his disciples). Every video is a folk tale with these three, in a few places, and the same kind of joke: an
# order obeyed WORD FOR WORD that backfires. Fewer things to go wrong, and viewers know the characters from video
# to video. Variable HAPAN_FOCUS = off goes back to all formats and characters.
FOCUS_CAST = ("Mahadenamutta", "Golaya", "Golaya2")
FOCUS_PLACES = ["Mahadenamutta's veranda", "old village road", "paddy field", "village market",
                "inside an old mud hut", "old village kitchen", "village well", "rich man's manor yard (walauwa)"]
FOCUS_SETS = {"teacher_veranda", "village_road", "paddy_field", "village_market", "old_hut", "old_kitchen",
              "village_well", "walauwa"}
FOCUS_TOPICS = [
    "Mahadenamutta sends the disciples to buy something at the market", "Mahadenamutta tells them to guard the house",
    "Mahadenamutta asks for something to be brought quickly", "Mahadenamutta tells them to cook rice",
    "Mahadenamutta teaches them good manners for a visitor", "Mahadenamutta tells them to water the paddy field",
    "Mahadenamutta tells them to clean the house before a guest comes", "Mahadenamutta tells them to wake him early",
    "Mahadenamutta tells them to keep the rain off something", "Mahadenamutta asks them to measure something",
    "Mahadenamutta tells them to follow him wherever he goes", "Mahadenamutta tells them not to say a word",
    "Mahadenamutta tells them to look after his walking stick", "Mahadenamutta sends them with a message",
    "Mahadenamutta tells them to light the lamp when it gets dark", "Mahadenamutta asks them to count the coconuts",
    "Mahadenamutta tells them to chase the crows away", "Mahadenamutta tells them to keep the fire going",
    "Mahadenamutta tells them to bring water from the well", "Mahadenamutta tells them to sell a pot at the market",
    "Mahadenamutta tells them to save time", "Mahadenamutta tells them to fix a hole in the roof"]
FOCUS_IDEA = """Each idea: Mahadenamutta gives his two disciples (Golaya and Golaya2) an everyday order in a few Sinhala
words that can ALSO be taken word for word in a second way. They obey it WORD FOR WORD in three steps, each
bigger than the one before, missing its meaning and proud of it; the result is a funny disaster that a
10-year-old gets at once. Mahadenamutta finds out the way it would really happen (he comes back pleased, or needs
the thing; he never asks about it out of nowhere), and the last line is the disciple's proud answer quoting the
order with the same words. Only these three characters: nobody else comes, speaks, gives or takes anything.
Old kings' times village life.
 "question": the order and what they did (max 12 words), "answer": the three steps and how he finds out,
 "twist": the proud last line,"""


def focus_on():
    return (os.getenv("HAPAN_FOCUS") or "mahadenamutta").lower() not in ("off", "no", "none", "")

# Recurring folk characters: always the same look, so viewers recognise them from video to video.
FOLK_CAST = {
    "Andare": {"gender": "male", "shirt": "#f2c230", "pants": "#c0392b", "jacket": None, "hat": "andare_cap",
               "hat_color": "#b3202c", "hair": "short", "hair_color": "#1d1512", "mustache": True,
               "glasses": False, "build": "average", "role": "andare", "beard": "goatee"},
    "Mahadenamutta": {"gender": "male", "shirt": "#f4f1e6", "pants": "#f5f3ec", "jacket": "#25232b",
                      "hat": "none", "hat_color": "#333333", "hair": "none", "hair_color": "#f4f4f6",
                      "mustache": False, "glasses": True, "build": "round", "role": "elder"},
    "Kamala": {"gender": "female", "shirt": "#3f6fb0", "pants": "#8ec5e8", "jacket": None, "hat": "none",
               "hat_color": "#333333", "hair": "bun", "hair_color": "#1d1512", "mustache": False,
               "glasses": False, "build": "average", "role": "teacher_saree", "pretty": True},  # Kamala Miss
    "Golaya": {"gender": "male", "shirt": "#f6f6f2", "pants": "#a0623c", "jacket": None, "hat": "none",
               "hat_color": "#333333", "hair": "none", "hair_color": "#1d1512", "mustache": False,
               "glasses": False, "build": "short", "role": "villager"},  # Mahadenamutta's disciple
    "Golaya2": {"gender": "male", "shirt": "#f6f6f2", "pants": "#3f6fb5", "jacket": None, "hat": "none",
                "hat_color": "#333333", "hair": "short", "hair_color": "#1d1512", "mustache": False,
                "glasses": False, "build": "round", "role": "villager"},  # his second disciple
    "Sunil": {"gender": "male", "shirt": "#f3efe6", "pants": "#d8c9a8", "jacket": None, "hat": "none",
              "hat_color": "#333333", "hair": "curly", "hair_color": "#1d1512", "mustache": False,
              "glasses": False, "build": "average", "role": "retro"},  # the recurring young man: 80s style
    "Mudalali": {"gender": "male", "shirt": "#f4f1e6", "pants": "#c9a13a", "jacket": "#6b2737", "hat": "none",
                 "hat_color": "#333333", "hair": "short", "hair_color": "#1d1512", "mustache": True,
                 "glasses": False, "build": "round", "role": "elder"},  # the greedy rich merchant
    "Raja": {"gender": "male", "shirt": "#b3202c", "pants": "#f4efe2", "jacket": None, "hat": "kandyan",
             "hat_color": "#b3202c", "hair": "short", "hair_color": "#1d1512", "mustache": True,
             "glasses": False, "build": "round", "role": "kandyan_king", "beard": "short"},
}

FOLK_SKIN = {"Andare": "#c68a5c", "Mahadenamutta": "#d9a477", "Raja": "#d4a070", "Sunil": "#c98e60",
             "Mudalali": "#b97c50",
             "Kamala": "#ecc49e"}  # Kamala Miss: fair, as the owner asked
SKINS = ["#e3b48a", "#d6a173", "#c98e60", "#b97c50", "#a66d45"]  # warm Sri Lankan skin tones


def beautify(name, look):
    """The Sinhala page's warmer look (drawn by toon_rig.py): skin tone, ears, cheeks, shiny eyes, Sri Lankan hair."""
    look["beauty"] = True
    look["skin"] = FOLK_SKIN.get(name) or SKINS[sum(map(ord, name)) % len(SKINS)]
    if look.get("gender") == "male" and look.get("hair") == "short" and look.get("build") != "kid":
        look["hair"] = "side_part"
    if name in FOLK_CAST and FOLK_CAST[name].get("jacket"):  # Mahadenamutta's black coat (the engine would
        look["jacket"] = FOLK_CAST[name]["jacket"]            # otherwise lighten a near-black outfit)
        look["pants"] = FOLK_CAST[name]["pants"]              # and his white sarong
    if name in FOLK_CAST and FOLK_CAST[name].get("pretty"):  # Kamala: earrings, chain, bangles, fine brows
        look["pretty"] = True
    if look.get("role") == "teacher_saree":  # every woman teacher: neat saree, bun with jasmine, gold jewellery
        look["pretty"] = True
        look["hair"] = "bun"
    if name in FOLK_CAST and FOLK_CAST[name].get("beard"):  # the king's trimmed beard
        look["beard"] = FOLK_CAST[name]["beard"]
    if name == "Mahadenamutta":  # his trademark: the traditional tortoise-shell comb on the crown
        look["comb"] = True
    if look.get("role") == "elder" and name != "Mudalali":  # wise old men: long white beard, bushy brows
        look["beard"] = True
        look["hair_color"] = "#f4f4f6"


# Sri Lankan clothes (drawn by toon_rig.py). The sarong / saree / redda takes the character's "pants" colour.
SL_ROLES = {
    "villager": {"jacket": None, "hat": "none"},            # sarong + banian (men)
    "elder": {"hat": "none"},                               # sarong + long shirt (+ coat) + shoulder cloth
    "villager_f": {"jacket": None, "hat": "none"},          # redda hatte (women)
    "teacher": {"shirt": "#f4f1e6", "jacket": None, "pants": "#3a3f55", "hat": "none"},  # men
    "teacher_saree": {"jacket": None, "hat": "none"},       # saree (women)
    "andare": {"jacket": None, "hat": "andare_cap"},
    "retro": {"jacket": None, "hat": "none"},                # Sunil: 80s print shirt, gold chain, curls       # Andare: court jacket, sash, wrap, flat cap
    "kandyan_king": {"shirt": "#b3202c", "jacket": None, "pants": "#f4efe2", "hat": "kandyan",
                     "hat_color": "#b3202c"},               # a Sri Lankan king: Kandyan crown and royal dress
}
SL_ALIASES = {"sarong": "villager", "village": "villager", "villager_man": "villager", "mudalali": "villager",
              "shopkeeper": "villager", "fisherman": "villager", "grandfather": "elder", "seeya": "elder",
              "village_woman": "villager_f", "redda": "villager_f", "grandmother": "villager_f",
              "saree": "teacher_saree", "teacher_woman": "teacher_saree", "principal": "teacher",
              "sir": "teacher", "miss": "teacher_saree", "tuition": "teacher", "king": "kandyan_king",
              "raja": "kandyan_king", "royal": "kandyan_king"}
WOMEN = {"villager": "villager_f", "elder": "villager_f", "teacher": "teacher_saree"}
MEN = {v: k for k, v in WOMEN.items() if k != "elder"}


def sl_role(look):
    """Picks the Sri Lankan outfit that fits the character's gender (a woman teacher wears a saree...)."""
    role = str(look.get("role") or "none").strip().lower().replace(" ", "_")
    role = SL_ALIASES.get(role, role)
    if look.get("gender") == "female":
        role = WOMEN.get(role, role)
    else:
        role = MEN.get(role, role)
    if role in SL_ROLES:
        look["role"] = role


# ----------------------------------------------------------------- schedule: 7:30 AM / 12:30 PM / 8:30 PM
def sl_now():
    return time.gmtime(time.time() + SL_OFFSET * 3600)


FORMATS = ("secret", "folk", "history")  # the owner chose these three (no everyday comedy on this page)


def pick_format():
    """Three slots a day (7:30 AM, 12:30 PM, 8:30 PM) and three formats: one of each every day, and they move
    one slot each day so every format gets every time of day (also shows which time works best)."""
    fmt = (os.getenv("FORMAT") or "auto").lower()
    if fmt in TOPICS:
        return fmt
    if focus_on():
        return "folk"
    now = sl_now()
    slot = 0 if now.tm_hour < 10 else 1 if now.tm_hour < 16 else 2
    # the GitHub variable MIX can change the daily mix, e.g. "folk,folk,secret" = two folk tales a day
    mix = [m.strip() for m in (os.getenv("MIX") or "").lower().split(",") if m.strip() in TOPICS] or list(FORMATS)
    return mix[(slot + now.tm_yday) % len(mix)]


def sl_holiday(today=None):
    """Big Sri Lankan seasons everyone shares (no religious festivals: the page stays away from religion)."""
    import datetime as _dt
    today = today or _dt.date(*sl_now()[:3])
    y = today.year
    days = [("Sinhala and Tamil New Year (Avurudu: kavum, kokis, games, auspicious times)", _dt.date(y, 4, 14), 10, 2),
            ("Christmas season and December school holidays", _dt.date(y, 12, 25), 8, 1),
            ("New Year's Eve", _dt.date(y, 12, 31), 3, 1),
            ("Valentine's Day", _dt.date(y, 2, 14), 3, 0)]
    for name, day, before, after in days:
        if -after <= (day - today).days <= before:
            return name
    return None


# ----------------------------------------------------------------- the writing rules for Sinhala
SPOKEN = """LANGUAGE: every spoken line, the hook, the title, the caption and the highlights are in natural, casual
SPOKEN Sinhala, written in Sinhala script, the way a popular Sri Lankan YouTube storyteller talks to friends:
- spoken verb forms ("යනවා", "කළා", "ගියා", "කියනවා", "නෑ", "ඕනේ"), NEVER literary/written forms
  ("යයි", "කරයි", "විය", "නොමැත", "ඇත", "පවසයි").
- English words that Sri Lankans really say are fine, but write them in Sinhala script ("ෆෝන් එක", "බස් එක",
  "කරන්ට් එක", "ඔෆිස් එක"). Never use English (Latin) letters in spoken text, the hook or the caption.
- short, punchy sentences; numbers as digits (6, 39, 1864) so they show in yellow.
- punctuation: only commas, full stops, "!" and "?"; never colons, semicolons, quotation marks or dashes
  (write "රජතුමා කිව්වා, ..." not "රජතුමා කිව්වා: ...").
- it must sound written by a Sri Lankan, never like a translation from English."""
CAST = """CAST (our recurring characters; use these exact cast keys, their looks and clothes are fixed, so viewers
know them from video to video; in spoken Sinhala use the Sinhala names):
- "Raja" (රජතුමා): the Kandyan king. Dignified, calm, proud, never silly; carries only his kastane sword.
- "Mahadenamutta" (මහදැනමුත්තා): the pompous old 'wise man' with a long white beard, black coat, white sarong and a
  walking stick; always sure of himself, his clever plans always backfire.
- "Andare" (අන්දරේ): the king's cheeky, clever jester; outsmarts everyone with a straight face.
- "Golaya" and "Golaya2" (ගෝලයෝ): Mahadenamutta's two simple disciples. They obey every order WORD FOR WORD
  and miss its meaning; they are proud of it. (Show both when the text says ගෝලයෝ, plural.)
- "Mudalali" (මුදලාලි): the greedy rich village merchant (round, moustache, maroon coat, gold sarong); loud,
  stingy, always after money; the one Andare loves to fool. Use him for every rich man, trader or landlord.
- "Sunil" (සුනිල්): a confident young village guy in 80s style (curly hair, print shirt, gold chain); quick to
  boast, easily fooled, lovable.
- "Kamala" (කමලා මිස්): Kamala Miss, the kind, clever village school teacher in a saree; calm, explains things
  simply; the voice of good sense, never the butt of the joke.
ERAS: Raja, Mahadenamutta, Golaya, Golaya2, Andare and Mudalali live ONLY in the old kings' time (folk tales). Sunil and
Kamala live ONLY in today's Sri Lanka (secret and history videos): never in a folk tale.
Pick the 2-4 who fit the story. Other people only when needed (max 3 in a scene, max 5 in a video)."""

COMEDY = """MAKE SRI LANKANS LAUGH OUT LOUD (this decides everything):
- THE OWNER TESTED JOKES ON REAL VIEWERS. What made them laugh: the classic Sinhala folk humour where an order
  is obeyed WORD FOR WORD and the meaning is missed, told simply, with a punchline everybody gets at once.
  What did NOT work: clever twists that need thinking ("he meant X, not Y" logic), modern references that need
  explaining, and absurd ideas with no everyday logic. When unsure, choose the simpler, more obvious joke.
- THE GOLDEN RULE: a 10-year-old and a grandmother must both get the punchline in one second, without thinking.
  The punchline is ONE short line, said by the character who is proud of the mistake.
- THE MODEL STORY (the owner laughed at this; make new ones in this spirit, never copy it):
  Mahadenamutta is told to guard the king's treasure. "ගෝලයෝ, අහගන්න! රෑ තිස්සේම ඇස් ඇරගෙන ඉන්න!" The disciples
  never close their eyes. A thief comes and carries the treasure away while they watch him, wide awake. Morning:
  "ඔයාලා නිදාගත්තද?" "නෑ ගුරුතුමනි! අපි ඇස් ඇරගෙනම හිටියා. ඔබතුමා කිව්වේ ඇස් ඇරගෙන ඉන්න කියලා විතරයිනේ."
  Why it works: a clear order, a picture everyone imagines, the literal obedience, the proud wrong answer.
- Comedy comes from CHARACTER: each one reacts only the way they would. Mahadenamutta is 100 % sure of a stupid
  plan and explains it with big words; Andare answers with a straight face and a logic nobody can argue with; the
  king's calm, serious face reacting to chaos is a joke by itself; Sunil boasts right before he fails; Kamala Miss
  says the obvious thing that everyone missed.
- A laugh at least every 3 beats. No beat that only sets up: every beat moves the story AND has a little joke,
  a funny picture or a surprising word.
- Use the classics: the rule of three (two normal, the third breaks the pattern); a misunderstanding of a word;
  taking an order too literally; the confident expert who is completely wrong; the tiny cause of a huge disaster;
  the deadpan answer to a crazy question; exaggeration with an exact number ("බත් පිඟන් 47ක්").
- Sinhala wordplay is gold: a word with two meanings, a village saying taken literally, a proverb (පිරුළක්) twisted
  at the end. Only if it works naturally in spoken Sinhala.
- The ending: a twist nobody expected, then (if there is room) ONE short "button" line after it, a last small
  laugh from another character (often the king's dry one-word reaction, or Andare's deadpan).
- Running gags make people binge the page: use at most ONE per video, the same words every time:
  Mahadenamutta: "ගෝලයෝ, අහගන්න!" before a terrible plan; Andare: "එහෙමද රජතුමනි?" with a straight face;
  Raja: a long-suffering "අන්දරේ..."; Sunil: "මම නම් ඉතින්..." before he fails; Kamala Miss: "ළමයි, හිතලා බලන්න."
- THE LAST LINE IS THE PUNCHLINE ITSELF: a complete, clear funny line. Never end on "...", a half sentence,
  a threat ("උඹේ ඔය කට නම්..."), a question to the viewer or a moral.
- ONE JOKE PER VIDEO: the whole video builds ONE simple funny idea. Every beat sets it up or pays it off;
  nothing else (no side facts, no second joke idea, no words the viewer must decode).
- Never mean: laugh WITH the characters, never at a group of people, an accent, a body, poverty or illness."""

SAFETY = """SAFETY AND RESPECT (very important in Sri Lanka):
- No religion at all: no monks, priests, temples, churches, kovils, mosques, Buddha, gods or religious rituals.
- No politics, politicians, parties, elections, ethnic or caste jokes, and never mock any community
  (Sinhala, Tamil, Muslim, Burgher), region, accent or village. Be kind to everyone.
- No jokes about foreigners or any nationality or skin colour ("සුද්දෝ", white people, Indians, Chinese...).
- No rude words or insults as the joke ("කට වහගනින්", "shut up", "මෝඩයා"), no jokes about death or dying.
- No real people (no kings, presidents, cricketers or celebrities by name), no brands or company names.
- Family friendly: cartoon slapstick only, no alcohol jokes, nothing sexual or scary."""


def format_brief(fmt, theme):
    if fmt == "secret":
        return f"""You write narrated animated shorts that reveal the hidden, REAL reason behind something in Sri Lanka
that looks crazy, told as a tiny story (like the biggest cartoon channels, 10 million views each). Topic: {theme}.
- The mechanism must be real and explained accurately (science, engineering, psychology, economics, nature,
  a known trick). No myths, no made-up science, no legends told as fact.
- The world: Sri Lanka (a village, a paddy field, the hill country, the coast, a pola, a town, an old kingdom).
- OUR RECURRING CAST (see CAST below): usually "Sunil" meets the strange thing (does it, laughs at it, gets
  fooled) and "Kamala" (Kamala Miss) reveals the real reason at the end. You may add ONE invented ordinary
  character with a Sri Lankan name (a farmer, a fisherman, a trader, a boss...). Present tense.
- Exact, concrete numbers and details. Short character lines with attitude. One exaggeration joke.
- 11 to 14 beats (about 80-105 Sinhala words in all), 35-45 seconds read aloud."""
    if fmt == "history":
        return f"""You write narrated animated shorts that teach a REAL piece of Sri Lankan history in a funny way.
Topic area: {theme}. Pick one specific, surprising, TRUE fact or origin story and build the video around it.
- The facts must be accurate and accepted by historians. Never present a legend or myth as fact
  (busting a popular myth is a great angle).
- Do not name or show real historical people (no kings by name). Our recurring cast tells it: "Sunil" asks or
  doubts, "Kamala" (Kamala Miss) tells the true story; ONE invented ordinary person of that time may act it out
  (e.g. "a tired tank builder called Appuhamy"). When the story needs a king, use "Raja" (never named).
- ERA RULES: the folk-tale characters (Mahadenamutta, his disciples Golaya and Golaya2, Andare) are legends and
  NEVER appear in a history video. "Raja" only for facts from the time of the Sri Lankan kings (before 1815).
  For later history (colonial times, 1800s-1900s) the invented person must belong to that time and place
  (e.g. a hill-country villager of the 1860s, an estate kangani, a railway worker), with clothes, plants,
  tools and places of that exact time.
- JOKE vs FACT: a character may be funny or wrong, but the viewer must never mistake a joke for history. The
  narrator says the real fact clearly ("ඇත්තටම නම් ...") so nobody leaves believing the funny version.
- Choose only a WELL-KNOWN, well-documented fact you are completely sure of (the kind in school books or museum
  boards). If you are not 100 % sure every detail is true, pick a different fact.
- The narrator states the true fact ONCE, in plain everyday words. Characters may react and joke, but never
  claim, add or change any fact (no invented taxes, trades, numbers or customs).
- The fact must be easy: a viewer understands it the first time without knowing any history.
- Hold back the answer: viewers must want to stay to find out.
- 8 to 11 beats (about 55-75 Sinhala words in all), mostly narrator with a few character lines, 22-32 seconds."""
    if fmt == "folk":
        return f"""You write a NEW, original funny folk tale in the spirit of the classic Sri Lankan stories of Andare
(the king's clever, cheeky jester) and Mahadenamutta (the pompous 'wise' teacher who solves everything in the
most foolish way, followed by his disciples). Topic: {theme}.
- Write a brand-new adventure: never retell a known story (no pot-on-the-bull's-head, no known endings).
- Recurring cast (use exactly these names as cast keys, their looks are fixed): "Andare", "Mahadenamutta",
  "Raja" (the king), and Mahadenamutta's disciples "Golaya" and "Golaya2". Sometimes "Sunil" or "Kamala"
  (Kamala Miss) meets them. Max 3 characters in a scene, 4 in the video.
  In Sinhala text call them අන්දරේ, මහදැනමුත්තා, රජතුමා, ගෝලයෝ.
- Best shape (viewers laugh most at it): Mahadenamutta gives an order, the disciples (or he himself) follow the
  WORDS and miss the meaning, and the proud wrong answer is the punchline.
- The king (Raja) carries only royal things (his kastane sword, a scroll, a flag); never phones, mugs or tools.
- The king (Raja) is always dignified and majestic: calm, serious, proud, sometimes angry or shocked, never silly
  (his emotions: neutral, angry, shocked, smug, nervous; not "happy" grinning). The comedy comes from the others.
- A great shape: someone is WRONGLY BLAMED (often Andare, or a villager), everyone believes it, then the truth
  comes out in a funny way. Or Mahadenamutta is sure he is right while the viewer sees he is wrong.
- ERA: always the old-kingdom world (palace, village, paddy field, tank, market of the kings' time). No modern
  things at all (no phones, vehicles, tea estates, money notes, schools, colonial people or real dates).
  Keep the classic flavour: Andare outsmarts everyone, Mahadenamutta's 'clever' plan backfires.
- 8 to 11 beats (about 55-75 Sinhala words in all), 22-32 seconds read aloud."""
    return f"""You write narrated animated comedy shorts about everyday life in Sri Lanka that viewers find painfully
relatable and want to send to their friends. Topic: {theme}.
Invent original characters with Sri Lankan names (no famous or real people, no brands). A narrator tells a tiny
story, characters say short lines, and it ends with a surprising, clever twist.
- 7 to 10 beats (about 45-65 Sinhala words in all), 20-30 seconds read aloud."""


SERIES_FORMULA = """THE FORMULA OF THIS SERIES (Mahadenamutta and his disciples; 7 to 10 beats, 25 to 45 seconds):
1. THE ORDER (beat 1-2): Mahadenamutta gives ONE short, clear order in a few exact words. The viewer must hear
   those exact words.
2. "YES MASTER" (1 beat): a disciple repeats the order proudly, with the SAME words.
3. WHAT THEY DID (2-4 beats): we SEE them do it word for word, missing its meaning. It gets bigger or sillier
   once or twice. The narrator tells what the kit cannot show, a picture card shows it.
4. THE DISCOVERY (1-3 beats): Mahadenamutta sees the result and is shocked or angry ("මොකක්ද මේ?").
   HE FINDS OUT THE WAY IT WOULD REALLY HAPPEN: he never asks about the spoiled thing out of nowhere ("where is the
   sugar?" the moment he walks in: how would he know?). When the result is something MISSING (melted, eaten, burnt,
   gone), he first NEEDS it: he is hungry and opens the parcel; pleased with them, he says "now let us have a cup
   of tea" and finds the sugar pot empty. A word of praise first makes the shock funnier.
5. THE PROUD ANSWER (1 beat): the disciple, proud, quotes the order back WITH EXACTLY THE SAME WORDS as beat 1
   ("ඔබතුමා කිව්වේ ... කියලනේ!"). This is the punchline: the viewer hears the same words and laughs.
6. (optional, the last beat) Mahadenamutta's short pompous reply that makes it worse.
Never change the order's words between beat 1 and the proud answer: the joke IS that they are the same words.
NEVER SAY WHAT NOBODY CAN SEE: a line that describes something on screen (bananas on their heads, soaked
clothes, a stuck pot) must be shown: by the kit (actions, props, icons), by a picture card, or by the one
character card ("@Golaya: ..."). If none of these can show it, leave the line out.
THE PROUD ANSWER is ONE short line (at most 8 words, said in 2-3 seconds): "ඔබතුමා කිව්වේ ... කියලනේ!", nothing explained after
it; Mahadenamutta's optional last line is just as short. Short punchlines are funnier and make people share.
NOBODY UNSEEN: every person or animal the story says comes, speaks, takes or gives something is ON SCREEN in
that scene (in "characters"; at most ONE villager besides our three). Never "a guest came" or "the trader said"
about someone the viewer does not see: he cannot know it happened.
SLAPSTICK IS CARTOON, NEVER PAIN: falls, bumps and mud end in stars, a dizzy wobble and a silly grin; nobody bleeds,
cries from pain or gets hurt, and everybody is fine at the end (children watch too).
The disciples NEVER doubt, question or argue with the order before doing it ("but master, why...?" kills the
joke): they are eager, proud and sure they understood. Only the viewer sees the misunderstanding coming.
WHAT THEY DID must be SEEN, not only told: the disciples on screen doing it (e.g. both standing with eyes wide
open, proud, while the narrator says the thief walks off with the box) plus a picture card of the result.
When time passes ("that night", "next morning") start a NEW scene with its own "light" (night = "night").
Every line says EXACTLY what happened. Never a line that suggests something that did not happen (he opened the
wrong parcel = "this is not my lunch parcel!", NOT "who put dung in my rice?": that says the rice was spoiled).
In a classic tale keep its real ending (the empty house, the moon in the sky): show it with a picture card."""


# Videos the page owner watched and LOVED (he laughed). The writer copies their rhythm, their spoken Sinhala and
# their shape, never their jokes. A small step of "learning": when the owner loves a new video, add it here.
LIKED_EXAMPLES = """FOUR VIDEOS THE PAGE OWNER LOVED (copy their rhythm, short spoken lines and shape; NEVER copy their jokes):
1. Mahadenamutta: ගෝලයෝ! කරත්තෙන් වැටෙන හැම දේම පරිස්සමට අරන් තියන්න! / Golaya: හරි ගුරුතුමනි! වැටෙන එකක්වත් අපි
අරින්නේ නෑ! / narrator: කරත්තේ පස්සෙන් යද්දී ගොනා පාරේ ගොම දැම්මා. / Golaya2: අන්න වැටුණා! උණු උණුවෙම කෙසෙල් කොළයක
ඔතමු! / narrator: ගෝලයෝ ඒ මුලත් බත් මුල ළඟින්ම කරත්තේ තිබ්බා. / Golaya: අපි නම් අද නියමෙටම වැඩේ කළා! / narrator: හවස
බඩගින්නේ මහදැනමුත්තා එක මුලක් ඇරියා. / Mahadenamutta: අපොයි! මේ මගේ බත් මුල නෙවෙයිනේ! මේ ගොම! / Golaya: ඔබතුමා කිව්වේ
වැටෙන හැම දේම අරන් තියන්න කියලනේ!
2. Mahadenamutta: රන් පෙට්ටිය ළඟ රෑම ඇස් ඇරගෙන ඉන්න! / Golaya: හරි ගුරුතුමනි! එළිවෙනකම්ම ඇස් ඇරගෙන ඉන්නම්! / Golaya2:
ඇහැට කූඹියෙක් ගියත් ඇස් පිල්ලමක්වත් ගහන්නේ නෑ! / narrator: ඔන්න ඔය වෙලාවෙම හොරෙක් හොරෙන්ම ඇතුළට රිංගුවා. / Golaya2:
අර හොරා පෙට්ටිය ගන්නවා! ඇස් පිල්ලම් ගහන්න එපා! / narrator: දෙන්නාගේ ඇස් ඉස්සරහම හොරා පෙට්ටිය අරන් දිව්වා! /
Mahadenamutta: හත්වලාමේ! රන් පෙට්ටිය කෝ? / Golaya: ඔබතුමා කිව්වේ ඇස් ඇරගෙන ඉන්න කියලනේ!
3. Mahadenamutta: සල්ලිකාර ගෙදරදී හිනා නොවෙන්න මම කරන දේම කරපන්! / Golaya: හරි ගුරුතුමනි! / narrator: පඩියේ පැටලිලා
මහදැනමුත්තා බිම ඇදගෙන වැටුණා! / Golaya: ඔන්න අපිත් බිමට පනිනවා! / Mahadenamutta: අපොයි, මගේ ඔළුව කැරකෙනවා! / Golaya2:
ඔන්න අපිත් කරකැවෙනවා! / Mahadenamutta: මොකක්ද මේ? මෝඩයෝ! / Golaya2: මෝඩයෝ! මෝඩයෝ! / Mahadenamutta: ඈ? මටත් මෝඩයෝ
කියනවද? / Golaya: ඔබතුමා කිව්වේ මම කරන දේම කරපන් කියලනේ!
4. Mahadenamutta: ගෝලයෝ, මට නොකියා කොහේවත් යන්න එපා! / Golaya: හරි ගුරුතුමනි! නොකියා අඩියක්වත් යන්නේ නෑ! / narrator:
ගුරුතුමා දවල් නින්දට පුටුවේ හාන්සි වුණා. / Golaya: ගුරුතුමනි! ගුරුතුමනි! මම වතුර බොන්න යනවා! / Mahadenamutta: හා හා,
ගිහින් වරෙන්! / Golaya2: ගුරුතුමනි! මම මිදුල අතුගාන්න යනවා! / Golaya: ගුරුතුමනි! මම වතුර බීලා ආපහු ආවා! / narrator:
හවස් වෙනකම්ම ගුරුතුමාට ඇහැ පියාගන්න බැරි වුණා. / Mahadenamutta: හත්වලාමේ! මට නිදාගන්න දෙන්නේ නැත්තේ ඇයි? / Golaya:
ඔබතුමා කිව්වේ නොකියා කොහේවත් යන්න එපා කියලනේ!
What they share: the order in a few words, an eager "yes master", the silly deed SEEN on screen, one escalation,
the discovery, the proud answer with the SAME words. Every line short, spoken, 3 to 9 words."""


def format_formula(fmt):
    if fmt == "folk" and focus_on():
        return SERIES_FORMULA + "\n\n" + LIKED_EXAMPLES
    if fmt == "secret":
        return """THE FORMULA:
1. HOOK (beat 1, up to 12 words): the strange act or rule as a FACT, already happening on screen. The focus
   character DOES it on beat 1 (an action and a prop). Nobody is introduced first. Give beat 1 an "insert":
   a close-up picture of the key object or act.
2. STAKES (1-2 beats): why it matters, with exact numbers.
3. THE SKEPTIC (1-2 beats): a boss, rival, neighbour or rich buyer mocks it in a short line.
4. ESCALATION IN THREES (3-4 beats): it gets worse or weirder three times. The exaggeration joke goes here.
5. THE QUESTION (1 beat): "ඉතින් මේක කොහොමද වෙන්නේ?" or similar.
6. THE REASON (2-3 beats): "ඔයා දන්නවද," / "කාරණේ මේකයි:" + an everyday experience every Sri Lankan has had.
   Mark that beat "light": "night".
7. PAYOFF (last 1-2 beats): the ironic consequence happens on screen. End on the last word: no moral, no question."""
    if fmt in ("history", "folk"):
        return """THE FORMULA:
1. HOOK (beat 1): the paradox or the funny situation stated as a FACT, no setup (up to 12 words).
2. SETTING (1 beat): present tense, concrete details: the place, a named character, a number.
3. ESCALATION (3-4 beats): others laugh, doubt or mock in short lines and the stakes climb. One exaggeration joke.
4. MYSTERY (1 beat): a question the viewer is now asking ("ඒත් ඉන්න...?").
5. THE PIVOT / THE TRICK (1-2 beats): the real reason (history) or the clever trick (folk).
   For history, mark the explanation beat "light": "night".
6. PAYOFF (last 1-2 beats): short and ironic, calls back to the hook. The video ends on the last word."""
    return """THE FORMULA:
1. HOOK (beat 1): the relatable situation stated as a FACT or a bold claim, no setup (up to 12 words).
2. SETUP (1-2 beats): present tense, concrete details: a named character, the place, a number.
3. ESCALATION (3-5 beats): it goes wrong, then worse or weirder; others react in short lines; one exaggeration
   joke. Show it with actions, props and events.
4. PAYOFF (last 1-2 beats): a short ironic twist that calls back to the hook. The video ends on the last word."""


def find_idea(fmt, theme, made):
    """Ten Sri Lankan ideas, then a 'head of content' picks the one most likely to be watched and shared."""
    kind = {"secret": """Each idea: someone in Sri Lanka does something that looks stupid, wrong or impossible (or
something keeps happening that should not), and a REAL mechanism (physics, engineering, biology, psychology,
economics, a known trick) explains it. The mechanism must be real and accurately described.
 "question": the hook, the strange act stated as a FACT (max 14 words),
 "answer": the real mechanism in one sentence, "twist": the ironic payoff,
 "analogy": an everyday Sri Lankan experience that makes the mechanism click,""",
            "history": """Each idea: a specific, surprising, TRUE fact or origin story from Sri Lankan history that most
people do not know, accepted by historians (never a legend told as fact).
 "question": a curiosity hook (max 12 words), "answer": the true answer in one sentence,
 "twist": the funniest irony or consequence,""",
            "folk": """Each idea: a brand-new funny adventure of Andare (the king's cheeky jester) or Mahadenamutta
(the pompous 'wise' teacher whose clever plans backfire), never a retelling of a known story.
 "question": the funny situation in one line (max 12 words), "answer": what happens,
 "twist": the clever trick or the backfire at the end,""",
            "relatable": """Each idea: a painfully relatable everyday Sri Lankan situation people send to their friends,
with an unexpected twist.
 "question": the hook (max 12 words), "answer": what happens, "twist": the unexpected, funny turn,"""}[fmt]
    ask = f"""You find ideas for a hugely popular Sinhala-language animated cartoon page for Sri Lankan viewers.
Format: {fmt}. Topic: {theme}.
{kind}
 "visual": the funniest moment to animate,
 "share": 1-10 how likely a Sri Lankan viewer sends it to a friend,
 "surprise": 1-10 how surprising it is.
Write the ideas in English (a Sinhala writer will turn the chosen one into the script).
{"Ideas must NOT use the folk-tale characters (Mahadenamutta, Golaya, Andare): they are legends. Use only "
 "people who fit that exact time (invented ordinary people, or Kamala Miss telling it to Sunil today)."
 if fmt == "history" else "Ideas should star our recurring characters:" + chr(10) + CAST}
{"ONE SERIES ONLY (this overrides the above): " + FOCUS_IDEA if focus_on() and fmt == "folk" else ""}
{f"THE TOPIC NAMES {star_of(theme)}: every idea must have {star_of(theme)} as the MAIN character. "
 f"Do not swap in another lead." if star_of(theme) and fmt != "history" else ""}
The best ideas make a Sri Lankan laugh out loud and want to watch the next one: a strong character clash,
a picture that is funny on its own, and an ending nobody sees coming.
{SAFETY}
Do not reuse anything from these already published videos:
{made}
Return ONLY JSON: {{"ideas": [{{"question": "", "answer": "", "twist": "", "visual": "", "analogy": "", "share": 0, "surprise": 0}}]}}"""
    ideas = cb.gemini(ask, temperature=1.0).get("ideas") or []
    ideas = [i for i in ideas if isinstance(i, dict) and i.get("question")]
    if not ideas:
        return None
    ideas.sort(key=lambda i: -(float(i.get("share", 0) or 0) + float(i.get("surprise", 0) or 0)))
    top = ideas[:5]
    results = cb.recent_results()
    learned = ""
    if len(results) >= 4:
        ranked = sorted(results, key=lambda o: -o["seconds"])
        learned = ("\nWhat our viewers actually watched (average seconds watched per video):\n"
                   + "\n".join(f"- {o['seconds']}s: {o['title']} | opened with: {o['first']}" for o in ranked)
                   + "\nPrefer ideas and openings like the best ones, avoid what the worst ones did.")
    try:
        pick = cb.gemini(f"""You are the head of content at a Sinhala cartoon page with millions of Sri Lankan followers.{learned}
Pick the ONE idea most likely to get millions of views in Sri Lanka: the strongest curiosity in the first
2 seconds, the most surprising answer, the funniest to animate, easy to understand with no context, and 100 %
respectful (no religion, politics or mocking any group).
{"Reject any idea whose facts or mechanism you are not sure are true." if fmt in ("history", "secret") else ""}
Ideas: {json.dumps(top, ensure_ascii=False)}
Return ONLY JSON: {{"pick": 0, "why": "one sentence"}}""", temperature=0.3)
        idea = top[int(pick.get("pick", 0)) % len(top)]
        cb.log(f"Idea chosen: {idea['question']} ({pick.get('why', '')})")
    except Exception as e:
        idea = top[0]
        cb.log(f"Idea judge failed ({e}), using the top-rated idea: {idea['question']}")
    return idea


# ----------------------------------------------------------------- THE KIT (closed on purpose)
# Everything a video can show. Every story used to need "one more thing" drawn in code, and that never ends.
# Studios that make cheap cartoon series do the opposite: a fixed kit of people, places, moves and things,
# and stories written to fit it. So the writer gets this list, kit_check() rejects what the kit cannot show,
# and validate() drops anything outside it. A new need = rewrite the story, NOT new drawing code.
KIT_ACTIONS = {
    "idle": "stands and talks (hands move by themselves)", "point": "points at someone or something",
    "shrug": "shrugs, 'how should I know?'", "celebrate": "arms up, bouncing with joy or pride",
    "jump": "jumps up (joy or shock)", "tremble": "shakes (fear, cold, or straining hard at something)",
    "dizzy": "sways, confused", "walk": "walks a few steps", "arrive": "walks into the picture from the side",
    "run": "runs right out of the picture and stays away", "sit": "sits on a chair",
    "fall": "sits down hard on the ground seeing stars, and stays there", "hug": "hugs the person next to them",
    "pull": "leans back and heaves on a rope with both hands; everyone who pulls at the same moment holds the "
            "SAME rope, which runs out of the picture to the thing they pull (a well, a cart, a stuck goat)",
}
KIT_PROPS = {
    "old": {"clay_pot": "a clay pot (any pot, jar or bowl)", "money_bag": "a cloth pouch of gold coins",
            "coin": "one gold coin", "scroll": "a rolled letter", "lantern": "a lamp", "torch": "a burning torch",
            "broom": "a broom", "fish": "a fish", "flowers": "a bunch of flowers", "map": "a map",
            "door": "a whole wooden house door, carried (taken off its hinges)",
            "closed_umbrella": "a big umbrella, rolled up and NOT opened, held like a stick"},
    "new": {"phone": "a phone", "book": "a book", "letter": "a letter", "umbrella": "an umbrella", "mug": "a cup of tea",
            "gift": "a wrapped gift", "cake": "a cake", "flowers": "flowers", "magnifier": "a magnifying glass",
            "map": "a map", "ice_cream": "an ice cream", "broom": "a broom", "fish": "a fish", "coin": "a coin",
            "lantern": "a lamp", "torch": "a torch"},
}
KIT_EVENTS = {
    "old": {"question_marks": "confused", "lightbulb": "an idea", "zzz": "asleep", "sparkles": "shiny or magic",
            "hearts": "love", "money_rain": "gold coins raining", "confetti": "a celebration", "rain": "rain",
            "lightning": "a flash of lightning", "bees": "bees or wasps attacking", "chicken": "a chicken runs past",
            "dog": "a dog runs past"},
}
KIT_EVENTS["new"] = {**KIT_EVENTS["old"], "phone_screen": "a message on a phone", "phone_dies": "the phone dies",
                     "spotlight": "a spotlight"}
KIT_PLACES = {
    "old": ["palace courtyard", "royal throne hall", "old village road", "paddy field", "village tank bund (lake)",
            "fishing beach", "village market", "ancient town street", "inside an old mud hut", "jungle path",
            "river bank", "Mahadenamutta's veranda", "village well", "rich man's manor yard (walauwa)",
            "old village kitchen"],
}
KIT_PLACES["new"] = KIT_PLACES["old"] + ["village house living room", "school classroom", "railway station",
                                         "tea estate"]
KIT_CANNOT = ("climb, carry or lift big things, push, dig, cook, eat, drink, swim, ride, dance, fight or touch "
              "each other, hand things to each other, lie down, kneel, write, paint, tie, cut, open or close "
              "things, change clothes or hide. Animals never walk around (an animal is a picture card). No crowds. "
              "Nothing in the background moves or changes")


def kit_era(fmt):
    return "old" if fmt == "folk" else "new"


def kit_text(fmt):
    era = kit_era(fmt)
    focus = focus_on() and fmt == "folk"
    lines = lambda d: "; ".join(f"{k} = {v}" for k, v in d.items())
    people = ("ONLY Mahadenamutta, Golaya and Golaya2 (this page is one series about them: never the king, Andare "
              "or the Mudalali), and at most ONE ordinary village person (a farmer, a child, a vendor, a thief)"
              if focus else "our fixed characters (above)" + (" and at most ONE extra person (a thief, a farmer, a "
              "child, a wife)" if era == "old" else " and at most two extra people"))
    return f"""THE KIT: this is ALL the video can show. Nothing else exists, so write the story to fit it.
- PEOPLE: {people}.
- PLACES (one for each scene, copy the words): {", ".join(FOCUS_PLACES if focus else KIT_PLACES[era])}.
- WHAT A PERSON CAN DO ("action"): {lines(KIT_ACTIONS)}.
- WHAT A PERSON CAN HOLD ("prop"): {lines(KIT_PROPS[era])}. (Mahadenamutta always has his walking stick, the king
  his sword of state; they hold nothing else.)
- A NEW THING TO CARRY ("new_props": at most 2 in a story, only when the joke needs it): a thing that is not in
  that list (a chair, a hen, a basket of mangoes, a sack, a ladder...) is painted for this story. Add it to the
  top-level list "new_props" as {{"name": "chair" (one or two English words), "what": "a simple old wooden
  village chair with four legs and a straight back" (English, 6 to 14 words: the thing ALONE and how it looks),
  "word": "පුටුව" (its Sinhala name exactly as the lines say it), "carry": "head", "size": "big"}} and put its
  name in "prop" on the line where the person has it. "carry": "hand" = held in one hand (a mango, a hen, a
  bottle, a basket); "head" = balanced on top of the head, hands free (a chair, a sack, a basket, a bundle of
  firewood); "ground" = it stands on the ground beside the person (a ladder, a table, a goat on its rope, a cart
  wheel). "size": small | medium | big. The person only CARRIES it or stands with it: nobody sits on it, opens
  it, eats it or hands it over on screen, and it never moves by itself. It is held until that scene ends: in a
  later scene give it again if he still has it. The lines of that scene must say its Sinhala name. Never for
  Mahadenamutta. Never a person, a weapon or a religious thing.{made_line()}
- SMALL ICONS ("event"): {lines(KIT_EVENTS[era])}.
- PICTURE CARDS ("insert"): a picture of any THING (an object, an animal, a place, food, the sky) that appears
  above the characters while they talk. Never a person.
- THE CHARACTERS CANNOT: {KIT_CANNOT.replace("carry or lift big things", "lift, throw or put down things (a big thing is carried only as a NEW THING, above)")}.
- A MOMENT THE KIT CANNOT SHOW is told like this: the NARRATOR says it in one short line, the people in it
  "tremble" (straining), "jump" or stand with a strong face, and a PICTURE CARD shows the thing or the result
  (narrator "they dug all night" + they tremble + a card of a deep hole with a spade beside it; narrator "the
  goat's head got stuck" + a card of the goat with the pot on its head).
- WRITE FOR THE KIT: the best jokes here live in WORDS and FACES (an order taken word for word, a proud wrong
  answer, a clever reply) and need only standing, pointing, walking in, running off, falling down, one thing
  in a hand and one or two picture cards. If the joke only works when people DO something from the CANNOT
  list on screen, choose another joke."""


def kit_check(story):
    """Can the kit SHOW this story? A separate small call compares each spoken line with what its picture will
    really show, so a story that talks about things nobody can see is sent back with a way to fix it."""
    rows = []
    for sc in story["scenes"]:
        rows.append(f"[place: {sc.get('place')}]")
        for b in sc["beats"]:
            pic = f"{b.get('focus')} {b.get('action', 'idle')}"
            if b.get("prop") in MADE_SPECS:  # a thing made for the story: say what it is and how it is carried
                pic += f", carrying {MADE_SPECS[b['prop']]['what']} {CARRY_WORDS[MADE_SPECS[b['prop']]['carry']]}"
            elif b.get("prop"):
                pic += f", holding {b['prop']}"
            if b.get("event") not in (None, "", "none"):
                pic += f", icon {b['event']}"
            if b.get("insert"):
                pic += f", picture card: {b['insert']}"
            rows.append(f"- {b['speaker']}: {b['text']}  ||  PICTURE: {pic}")
    key = joke_key(story)
    if key and len(key) > 3:  # the bot itself hands out this joke's thing, after this check
        rows.append(f"(On the line where it happens the picture also shows {key[3]['who']} carrying "
                    f"{key[3]['what']} {CARRY_WORDS[key[3]['carry']]}, and a picture card of that moment.)")
    r = cb.gemini(f"""You check the storyboard of a short Sinhala cartoon that is made with a small fixed animation kit.
{kit_text(story.get("format", "folk"))}

THE STORYBOARD (spoken line || what the picture shows at that moment):
{chr(10).join(rows)}

A viewer must SEE what the words say. Find every line where the words describe people DOING or CHANGING something
that its picture does not show: an action from the CANNOT list, a thing nobody holds and no picture card shows,
an animal or object with no picture card. These are FINE: talking, pointing, walking in, running off, falling,
reacting; and a NARRATOR line whose picture card shows the thing or its result.
"match": 10 = every line is shown; 7 = small gaps, the joke is still seen; 5 = the main funny moment is not
shown; 3 = most of the story is only talked about.
Return ONLY JSON: {{"match": 0, "not_shown": ["the line: what the viewer cannot see"],
 "fix": "one or two sentences: how to tell the SAME joke using only the kit"}}""", temperature=0.2)
    return r if isinstance(r, dict) else {}


IDEAS_FILE = Path("ideas.txt")


# Classic village folk tales Sri Lankans already know and laugh at (old folklore, retold in our own words).
# Gemini's brand-new jokes kept landing flat; these have made people laugh for generations. Used one per folk
# slot after the owner's own ideas, each once. Variable CLASSICS = no turns them off.
CLASSIC_TALES = [
    "The moon fell in the well: at night the two disciples go to the village well and see the moon in the "
    "water. They run to Mahadenamutta: 'the moon has fallen into the well!' He orders them to pull it out with "
    "a hook tied to a rope. The hook catches a stone, they all pull, the rope snaps, all three fall on their "
    "backs and see the moon up in the sky. Mahadenamutta, proud: 'see? I saved the moon!' "
    "SHOW IT WITH: place 'village well' at night; point, run (both disciples), pull (all three together on one "
    "rope), fall (all three together); picture cards: looking straight down into the well with the moon "
    "reflected in the dark water (on the line where they first see it); at the end, lying on their backs, they "
    "look UP and point: 'the moon is back in the sky!' with a card of the full moon high in the sky, and "
    "Mahadenamutta proudly takes the credit ('see? I put the moon back!'). The viewer must understand it was only "
    "the moon's reflection in the water.",
    "The disciples count themselves after crossing a river: Mahadenamutta tells them to count everyone after "
    "they wade across. Each disciple counts the others and forgets himself, so one is 'missing'. They run up "
    "and down the bank crying for the lost one. A village boy makes each one shout his own number; they are "
    "amazed that the lost one is back, and Mahadenamutta thanks the boy for 'finding' him. "
    "SHOW IT WITH: pointing while counting, tremble and run (panic), celebrate; the boy is the one extra person; "
    "picture card: a wide river.",
    "Look after the door: Mahadenamutta goes to the fair and tells the disciple at home to 'look after the "
    "door'. The disciple wants to see the fair too, so he takes the door off its hinges and carries it there on "
    "his back, proud that he never took his eyes off it. Meanwhile the open house stands empty for anyone. "
    "SHOW IT WITH: the disciple walks in holding the whole door (prop 'door') on the carrying line and keeps it "
    "at the market; Mahadenamutta jumps in shock; picture cards: '@Golaya: walking along a village road carrying "
    "a whole wooden house door on his shoulder, proud' (on the carrying line), and the empty hut with no door, its "
    "pots and chest gone and muddy footprints going in (thieves were there).",
    "Whatever falls from the cart: Mahadenamutta tells the disciples walking behind the bullock cart to pick up "
    "anything that falls off it. When the bull drops dung on the road, they proudly wrap it in a banana leaf and "
    "put it in the cart right next to Mahadenamutta's lunch, also wrapped in a banana leaf: the two parcels look "
    "EXACTLY the same. In the evening, hungry, he opens the WRONG parcel. His line must say exactly that, e.g. "
    "'අපොයි! මේ මගේ බත් මුල නෙවෙයිනේ! මේ ගොම!' (never 'who put dung IN my rice': nobody did). The disciple, proud, "
    "quotes the order with the same words. "
    "SHOW IT WITH: walk, point, celebrate (proud disciples), Mahadenamutta jumps in shock; picture cards: a "
    "bullock cart on a village road with fresh dung on the road behind it, two identical banana-leaf parcels side "
    "by side in the cart, the opened parcel with dung inside.",
    "Andare and the two 'deaf' people: Andare's wife wants to meet the king. Andare tells the king, kindly, "
    "that his wife is hard of hearing, and tells his wife that the king is hard of hearing. When they meet, both "
    "shout every word as loud as they can, each wondering why the other shouts, while Andare stands between "
    "them with a straight face. (The king stays dignified: he only speaks loudly to be kind.) "
    "SHOW IT WITH: all talk; the wife is the one extra person (arrive); big shocked and confused faces, "
    "question_marks; Andare smug; no picture cards needed.",
    "Keep your eyes open (the page's best joke): Mahadenamutta must guard the king's gold box at night and orders "
    "the disciples to keep their eyes open all night. A thief comes and takes the box while they watch with eyes "
    "wide open. Next morning: 'you only told us to keep our eyes open!'",
]


def next_unused(items):
    """The first item not used yet. A PREVIEW run is never written into the history, so it would take the same
    first item every time (the owner got the moon tale again and again): previews walk through the unused
    items by the run's number instead, so every preview shows a different story."""
    if not items:
        return None
    if cb.DRY_RUN and not cb.OFFLINE:
        return items[int(os.getenv("GITHUB_RUN_NUMBER") or 0) % len(items)]
    return items[0]


# The series' own jokes (owner, 5 Dec 2026: new stories written from a bare topic scored 6 and were muddled, the
# classic tales 9-10). Each one is a COMPLETE joke: an everyday Sinhala saying given as an order, the disciples
# do it word for word, a result anyone gets, and the proud answer quoting the same words. The writer only tells
# it. Used after the classic tales, once each (same history as the classics); CLASSICS = no skips only the tales.
SERIES_JOKES = [
    # 'use your head' removed (owner, 5 Dec 2026: the head-bang itself was never seen in the video)
    # The chair joke is gone for good (owner, 6 Dec 2026, its third try: "the guest is said to come but is never
    # seen, so nobody knows if he came; no humour, it does not fit, it feels made up"). Lesson: a story never leans
    # on a person nobody sees, and "give him a chair" = "give it away" is not a mistake a Sinhala listener makes.
    # WASH EVERYTHING, third telling (owner, 6 Dec 2026). First video: "he should not ask 'where are the salt and
    # the sugar?' straight away; first he praises the two, then 'shall we have a cup of tea?', and only then he
    # learns there is no sugar and no tea: that is how it would really happen". Second video: "not 'let us wash the
    # sugar and the tea leaves' but 'let us wash the sugar POT and the tea-leaf POT'; him opening the pots and
    # looking is not shown; why does he JUMP saying 'let us have tea'? nothing natural in it". Its lines and its
    # acting now stand word for word in READY below and are not written by the AI again; this text is what the
    # AI writer would get if READY_SCRIPTS = off. The words "(wash everything, tea pots)" make it a new entry in
    # the history, so it is made again; it stands first so the owner's next run shows it.
    "'හැම දේම හෝදලා තියන්න!' (wash everything, tea pots): before the festival Mahadenamutta says wash everything "
    "in the kitchen and goes out. They wash the pots, the spoons... and then the sugar POT and the tea-leaf POT "
    "too, with the sugar and the tea leaves still in them ('දැන් සීනි මුට්ටියයි තේ කොළ මුට්ටියයි හෝදමු!'): the sugar "
    "melts away and the tea leaves float off with the water. HOW HE FINDS OUT, in this order: he comes back and "
    "does NOT ask where anything is. 1) He looks around, pleased, and praises them: 'ෂා! කුස්සිය දිලිසෙනවා! හපන් "
    "ළමයි!' 2) Calmly, standing still: 'එහෙනම් අපි තේ එකක් බොමුද?' 3) narrator: he opens the sugar pot and the "
    "tea-leaf pot and looks in. 4) 'හත්වලාමේ! සීනිත් නෑ! තේ කොළත් නෑ!' Proud answer: 'ඔබතුමා කිව්වේ හැම දේම හෝදලා "
    "තියන්න කියලනේ!' No salt in this story. SHOW IT WITH: celebrate (the proud disciples only), tremble "
    "(Mahadenamutta, shocked); place 'old village kitchen'; card: shining clean clay pots and wooden spoons on a "
    "kitchen shelf.",
    "'අත අරින්න එපා!' (don't let go): Mahadenamutta hands Golaya2 the goat's rope for the market and says never let "
    "go. The goat runs off and Golaya2 is towed behind it like a kite, feet flying, through the paddy field and the "
    "market, still holding the rope and waving proudly. Proud answer: 'ඔබතුමා කිව්වේ අත අරින්න එපා කියලනේ!' SHOW IT WITH: pull, run, fall; cards: a "
    "frightened white goat running down a village road trailing a long rope, a trampled paddy field.",
    "'ලිප නිවෙන්න දෙන්න එපා!' (don't let the fire go out): Mahadenamutta goes to bathe and tells them to keep the "
    "hearth burning. The firewood runs out, so they burn the broom, the stools, the mat... and his walking-stick "
    "rack. Proud answer: 'ඔබතුමා කිව්වේ ලිප නිවෙන්න දෙන්න එපා කියලනේ!' SHOW IT WITH: point, celebrate, tremble "
    "(Mahadenamutta); cards: a clay hearth burning a broken wooden stool, a bare hut with nothing left in it.",
    # (the first chair joke was removed on 6 Dec 2026: the disciples carried a DOOR, the kit had no chair, and the
    # farmer was a stranger nobody knows; its new version is at the top of this list)
    # (the washing joke moved to the top of this list on 6 Dec 2026, told in a new way)
    "'කට වහගෙන ඉන්න!' (keep your mouth shut): Mahadenamutta is tired of their chatter and says keep your mouths "
    "shut. Then the neighbour's cow walks into his vegetable garden; the disciples see it and can only point and "
    "hum 'mm! mm!' while the cow eats everything. Proud answer (only now opening the mouth): 'ඔබතුමා කිව්වේ කට "
    "වහගෙන ඉන්න කියලනේ!' SHOW IT WITH: point, jump (trying to warn), tremble; card: a brown cow happily eating "
    "the last cabbage in a village vegetable garden.",
    "'හිස් අතින් යන්න එපා!' (don't go empty-handed): they are sent to a wedding with the order not to go empty "
    "handed, so they arrive holding whatever was near: a dried fish, a clay pot with no lid and a live hen. Proud "
    "answer: 'ඔබතුමා කිව්වේ හිස් අතින් යන්න එපා කියලනේ!' SHOW IT WITH: Golaya2 holds the prop fish; the bot "
    "gives Golaya the hen (do not give him a prop); celebrate; card: a wedding gift table with a dried fish and a hen standing among the gifts.",
    "'කෙටි පාරෙන් එන්න!' (come by the short way): Mahadenamutta says hurry home by the short way. They come in a "
    "straight line: through the paddy mud, through the thorn bushes and through the tank, arriving soaked, muddy "
    "and covered in thorns, long after him. Proud answer: 'ඔබතුමා කිව්වේ කෙටි පාරෙන් එන්න කියලනේ!' SHOW IT WITH: "
    "run, fall, tremble; cards: two muddy footprint trails going straight through a paddy field and a thorn bush.",
    "'කුඩේ අරගෙන යන්න!' (take the umbrella): it looks like rain, Mahadenamutta hands Golaya his big umbrella "
    "and says take the umbrella. It pours; Golaya walks the whole way home soaked to the skin, the umbrella "
    "closed under his arm, perfectly dry. Proud answer: 'ඔබතුමා කිව්වේ කුඩේ අරගෙන යන්න කියලනේ! ඉහලන්න කිව්වේ "
    "නෑනේ!' SHOW IT WITH: prop closed_umbrella on Golaya in the rain scene, walk, rain, tremble (cold); card: a closed black umbrella, bone dry, "
    "leaning on a wall beside a big puddle.",
    "'කාවවත් ගෙදරට ගන්න එපා!' (let nobody into the house): Mahadenamutta goes to the fair and orders them to let "
    "nobody in. He comes back late at night tired and they will not let HIM in either; he sleeps on the veranda "
    "step. Proud answer: 'ඔබතුමා කිව්වේ කාවවත් ගෙදරට ගන්න එපා කියලනේ!' SHOW IT WITH: point, shrug, sit "
    "(Mahadenamutta outside), zzz, night; card: a closed hut door at night with a walking stick leaning on it.",
    "'මට නොකියා කොහේවත් යන්න එපා!' (don't go anywhere without telling me): Mahadenamutta lies down for his "
    "afternoon sleep. Every few minutes a disciple wakes him: 'ගුරුතුමනි, මම වතුර බොන්න යනවා!', 'ගුරුතුමනි, මම "
    "මිදුලට යනවා!' He never sleeps. Proud answer: 'ඔබතුමා කිව්වේ නොකියා කොහේවත් යන්න එපා කියලනේ!' SHOW IT "
    "WITH: sit, zzz then jump awake, dizzy (Mahadenamutta); card: a reed mat and a pillow on a veranda floor.",
    "'මම එනකම් මෙතනින් යන්න එපා!' (don't move from here until I come): at the market Mahadenamutta tells them "
    "to wait right there. The market closes, it rains, night falls, he forgets them; next morning he finds them "
    "on the very same spot, wet and sleepy. Proud answer: 'ඔබතුමා කිව්වේ ඔබතුමා එනකම් මෙතනින් යන්න එපා "
    "කියලනේ!' SHOW IT WITH: idle, rain, tremble, zzz, a new scene next morning; card: an empty village market "
    "at night in the rain.",
    "'පොළෙන් ලාභම අඹ ටික ගේන්න!' (bring the cheapest mangoes): they come back proudly with the cheapest "
    "mangoes in the market: rotten, black and squashed. Proud answer: 'ඔබතුමා කිව්වේ ලාභම ඒවා ගේන්න "
    "කියලනේ!' SHOW IT WITH: celebrate (proud), tremble (Mahadenamutta), cards: a heap of "
    "black rotten mangoes thrown away behind a stall, a market stall with fresh golden mangoes.",
    # written to fit the kit exactly (owner, 5 Dec: "super jokes, but they must fit our video exactly")
    "'එයාට අතක් දීපන්!' (give him a hand = help him): Golaya2 staggers along the village road under a heavy clay "
    "pot of rice. Mahadenamutta orders Golaya: 'එයාට අතක් දීපන්!'. Golaya runs up, proudly holds out his empty "
    "hand ('මෙන්න අත!') and just stands there; Golaya2 topples and the pot smashes. Proud answer: 'ඔබතුමා කිව්වේ "
    "අතක් දීපන් කියලනේ! මම දුන්නනේ!' SHOW IT WITH: prop clay_pot on Golaya2, tremble (Golaya2), point (Golaya's "
    "hand out), fall (Golaya2); card: a smashed clay pot with white rice spilled on a dusty village road.",
    "'පරිස්සමෙන් පාර පැනපන්!' (cross the road carefully; පනිනවා also means to jump): on the way to the market "
    "Mahadenamutta tells them to cross the road carefully. They take a run-up and JUMP across the road with "
    "enormous leaps and land head first in the muddy ditch on the other side. Proud answer, covered in mud: "
    "'ඔබතුමා කිව්වේ පරිස්සමෙන් පාර පැනපන් කියලනේ! අපි පැන්නා!' SHOW IT WITH: run, jump (proud, happy), fall, "
    "dizzy; card: a deep muddy ditch beside a village road with mud splashed high.",
    # (told again, 8 Dec 2026: the first video said "climbing the steps" and no steps were to be seen; the owner did
    # not publish it. "(..., at the steps)" makes it a new entry in the history.)
    # (third telling, 8 Dec 2026 evening: the second video lost the picture of the steps to the picture checker.)
    "'මම කරන දේම කරපන්!' (do exactly as I do, steps in view): before a rich man's feast he says do as I do, "
    "so nobody laughs at us. He trips on the step and falls: both disciples throw themselves down too. He gets up "
    "dizzy: they wobble dizzy. He shouts 'මෝඩයෝ!': they shout 'මෝඩයෝ!' back at him. Proud answer: 'ඔබතුමා කිව්වේ "
    "මම කරන දේම කරපන් කියලනේ!' SHOW IT WITH: fall together, dizzy together, point; place \"rich man's manor yard "
    "(walauwa)\" for the WHOLE story (the fall happens right there, in front of the house); card: the front steps "
    "of a white manor house with a red clay-tiled roof.",
    "'ඔළුව උස්සගෙන යන්න!' (walk with your head held high = be proud, not shy): before walking through the "
    "village market Mahadenamutta says hold your heads high. They march with their noses pointing at the sky, "
    "bump into each other and walk straight into a fruit stall: the whole pile of mangoes and bananas comes "
    "tumbling down on them and they sit in the fruit with a banana on each head, still noses up. Proud answer: "
    "'ඔබතුමා කිව්වේ ඔළුව උස්සගෙන යන්න කියලනේ!' SHOW IT WITH: walk (proud), fall (the two disciples only: "
    "Mahadenamutta was not walking with them, he arrives after), dizzy; place village market; cards: a toppled "
    "market fruit stall with mangoes and bananas rolling over the ground (on the crash line), and the CHARACTER "
    "card '@Golaya: sitting on the ground in a heap of mangoes with a bunch of bananas on top of his head, his "
    "nose pointing proudly up at the sky' on the line about the bananas on their heads.",
]


# THE BOT WRITES ITS OWN JOKES (owner, 7 Dec 2026: "I cannot keep asking for jokes. It must go on being made and
# published by itself, without me and without you"). The list above is used once each; when it is used up the
# bot writes six new jokes of the same recipe (an everyday order with a second, word-for-word meaning; three
# steps, each bigger; he finds out the way it would really happen; the proud answer with the same words), a strict
# editor throws the forced ones out, and the rest are kept in made_props/jokes.json (the workflow already saves
# that folder). Each carries its own key picture, result picture and the words that find the deed, so it runs
# through the same pipeline as the hand-written ones. When the page's own numbers can be read (read_insights on
# the token), the jokes that held viewers longest are shown to the writer as the ones to learn from.
JOKES_FILE = "jokes.json"
JOKES_AT_ONCE = 6
# (owner, 7 Dec 2026: "put a good FULL prompt in the form of the list, then the new ones that come when the list is
# used up follow it too". These are the two jokes he published, the fire one watched to the end by half of 8,500
# viewers, written out in every field the writer must fill.)
MODEL_JOKES = [
    {"order": "ලිප නිවෙන්න දෙන්න එපා!", "order_en": "keep the fire going -> they burn everything to keep it alive",
     "setup": "On his veranda Mahadenamutta says it before he goes to the well to bathe",
     "steps": ["the firewood runs out in five minutes, so they break the broom and burn it",
               "then the chair and the reed mat go into the hearth",
               "at last the master's own bed and the house door are burnt"],
     "discovery": "He comes back from his bath, sees the bare house and thinks of thieves: \"හත්වලාමේ! හොරු ඇවිත් "
                  "මුළු ගේම සුද්ද කරලද?\"",
     "proud": "ඔබතුමා කිව්වේ ලිප නිවෙන්න දෙන්න එපා කියලනේ!", "away": True, "place": "old village kitchen",
     "key_card": "a clay village hearth with a big fire burning a broken wooden stool, a broom and a reed mat "
                 "stuffed into it, sparks flying up",
     "result_card": "a heap of grey ash with burnt black chair legs and a charred broom handle in front of a clay "
                    "village hearth",
     "deed_words": ["ලිපට", "දැම්මා", "පිච්චුවා", "පුටුව"],
     "moment": "the disciples burning the furniture to keep the fire going"},
    {"order": "කට වහගෙන ඉන්න!", "order_en": "be quiet -> they will not open their mouths even to warn him",
     "setup": "On his veranda Mahadenamutta is tired of their chatter, says it and goes inside to rest",
     "steps": ["a cow walks into his vegetable garden and they can only point and hum 'mm! mm!'",
               "the cow eats the cabbages one after another while they hum louder",
               "the whole garden is eaten down to the stumps"],
     "discovery": "He comes out to pick a cabbage for lunch and sees the bare garden: \"හත්වලාමේ! මගේ මුළු ගෝවා "
                  "වත්තම කවුද කෑවේ?\"",
     "proud": "ඔබතුමා කිව්වේ කට වහගෙන ඉන්න කියලනේ!", "away": True, "place": "Mahadenamutta's veranda",
     "key_card": "a brown cow with a big green cabbage leaf hanging out of its open chewing mouth, standing in a "
                 "village vegetable garden among bitten half eaten cabbages",
     "result_card": "a bare garden bed of trampled brown soil with short bitten green stumps and deep cow hoof "
                    "prints, a broken stick fence beside it",
     "deed_words": ["එළදෙන", "ගෝවා", "කෑවා", "හපලා"], "moment": "the cow eating the vegetable garden"},
]
_REFILLED = []


def auto_jokes_on():
    return (os.getenv("AUTO_JOKES") or "yes").strip().lower() not in ("no", "off", "0", "false")


def joke_bank():
    try:
        data = json.loads((PROP_DIR / JOKES_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [j for j in data if isinstance(j, dict) and j.get("text") and j.get("saying")
            and str(j["saying"]) in str(j["text"])[:60]] if isinstance(data, list) else []


def all_jokes():
    return SERIES_JOKES + ([j["text"] for j in joke_bank()] if focus_on() else [])


def bank_joke(theme):
    """The bot's own joke this theme belongs to (its pictures and words), or None."""
    theme = str(theme or "")
    if not theme.startswith("classic: "):
        return None
    return next((j for j in joke_bank() if j["saying"] in theme[:80]), None)


# Orders the owner threw out (their jokes never come back, in any wording).
REJECTED = [
    "ඔළුව පාවිච්චි කරන්න: 'use your head', they bang their heads against the thing",
    "අමුත්තාට පුටුවක් දෙන්න: 'give the guest a chair', they carry the chair away and give it to him to keep",
]


def earlier_jokes(hist):
    """Every joke of this page so far, one line each: 'the order: what they did'. Built-in list, the bot's own
    bank, the ones the owner threw out, and whatever else the history holds (a classic tale, an owner's idea)."""
    out, seen = [], set()

    def add(order, what):
        order = str(order or "").strip(" '!?.")
        if order and order not in seen:
            seen.add(order)
            out.append(f"{order}: {re.sub(chr(92) + 's+', ' ', str(what or '')).strip()[:170]}")
    for t in SERIES_JOKES:
        add(order_of(t), t.split("): ", 1)[-1].split(" Proud answer")[0].split(" HOW HE FINDS OUT")[0])
    for j in joke_bank():
        add(j["saying"], j.get("moment"))
    for r in REJECTED:
        add(*r.split(": ", 1))
    for h in hist[-150:]:
        o = order_of(str(h.get("theme", "")).replace("classic: ", "", 1))
        if o and o in seen:
            continue
        add(o or h.get("title"), f"{h.get('title', '')} | {h.get('first', '')} ... {h.get('punchline', '')}")
    return out


def _too_close(a, b):
    """Two orders that share most of their words ('හැම දේම හෝදලා තියන්න' / 'හැම දේම සෝදලා තියන්න')."""
    x, y = set(_si_words(a)), set(_si_words(b))
    return bool(x and y) and (a in b or b in a or len(x & y) / len(x | y) >= 0.6)


def order_of(text):
    """'ලිප නිවෙන්න දෙන්න එපා' from a joke text that starts 'ලිප නිවෙන්න දෙන්න එපා!' (..."""
    m = re.match(r"\s*'([^']+)'", str(text or ""))
    return m.group(1).strip(" !?.") if m else ""


def _si_words(text):
    return re.findall(r"[\u0d80-\u0dff\u200d]+", str(text or ""))


def joke_from(it, known):
    """One joke as the writer gave it -> a bank entry, or None when a part is missing or unusable."""
    if not isinstance(it, dict):
        return None
    g = lambda k: re.sub(r"\s+", " ", str(it.get(k) or "")).strip()
    order = g("order").strip("'\"‘’“” ")
    saying = order.strip(" !?.")
    proud = g("proud").strip("'\"‘’“” ")
    steps = [re.sub(r"\s+", " ", str(x)).strip(" .") for x in (it.get("steps") or []) if str(x).strip()][:3]
    if FOREIGN.search(order) or FOREIGN.search(proud) or "'" in order or "'" in proud:
        return None
    if not 2 <= len(_si_words(saying)) <= 7 or not 8 <= len(saying) <= 40 or len(steps) < 2:
        return None
    if "කිව්වේ" not in proud or len(proud.split()) > 10:
        return None
    if any(_too_close(saying, k) for k in known):
        return None
    key = thing_only(g("key_card")) if len(g("key_card").split()) >= 8 else None
    after = thing_only(g("result_card")) if len(g("result_card").split()) >= 8 else None
    if after and after.startswith("@"):
        after = None
    stems = [w for x in (it.get("deed_words") or []) for w in _si_words(x) if 2 <= len(w) <= 12][:6]
    if not key or not stems or not g("setup") or not g("discovery"):
        return None
    place = g("place") if g("place") in FOCUS_PLACES else ""
    chain = "First " + steps[0] + (", then " + steps[1] if len(steps) > 1 else "") + \
        (", and at last " + steps[2] if len(steps) > 2 else "") + "."
    text = (f"'{order if order.endswith('!') else saying + '!'}' ({g('order_en')[:70].replace('(', '').replace(')', '')}): "
            f"{g('setup').rstrip('.')}. THREE STEPS, each bigger, one short line each: {chain} "
            f"HOW HE FINDS OUT (the way it would really happen; he never asks about it out of nowhere): "
            f"{g('discovery').rstrip('.')}. Proud answer: '{proud}' SHOW IT WITH: celebrate (the proud disciples), "
            f"tremble (Mahadenamutta, shocked){('; place ' + repr(place)) if place else ''}.")
    return {"text": text, "saying": saying, "key": key, "find": "|".join(re.escape(w) for w in stems),
            "moment": g("moment")[:120] or steps[-1][:120], "after": after or "", "away": bool(it.get("away", True)),
            "made": time.strftime("%Y-%m-%d")}


def refill_jokes(hist):
    """New jokes for the bank; at most once a run. As whole scripts (the default) or, with JOKE_FORM = recipe, in
    the first form (a recipe each, which the story writer then tells: a second paid call and the director)."""
    if _REFILLED or not auto_jokes_on() or not focus_on() or cb.OFFLINE:
        return 0
    _REFILLED.append(True)
    if scripts_on():
        return refill_scripts(hist)
    bank = joke_bank()
    made = earlier_jokes(hist)
    known = sorted({m.split(": ", 1)[0] for m in made})
    learned = ""
    try:
        results = cb.recent_results()
    except Exception:
        results = []
    if len(results) >= 4:
        ranked = sorted(results, key=lambda o: -o["seconds"])
        learned = ("\nWHAT OUR VIEWERS REALLY WATCHED (average seconds watched): "
                   + "; ".join(f"{o['title']} = {o['seconds']}s" for o in ranked[:8])
                   + ". Write jokes of the kind at the front of this list.\n")
    ask = f"""You write the jokes of a Sinhala cartoon series loved in Sri Lanka: Mahadenamutta, a pompous old village
teacher of the kings' time, and his two eager, foolish disciples Golaya and Golaya2. EVERY joke has this shape:
1. THE ORDER: Mahadenamutta says an everyday order in 2 to 6 Sinhala words, something people really say at home.
   Its words can ALSO be taken word for word in a second way, and an eager fool would really take them so.
   Bad: an order nobody would misread; a forced pun; an idiom only a book uses.
2. THREE STEPS, each bigger than the one before. Each step is a THING that one clear picture can show.
3. Mahadenamutta is away meanwhile. HE FINDS OUT THE WAY IT WOULD REALLY HAPPEN: he comes back pleased, or needs
   the thing ("shall we have a cup of tea?" -> the sugar pot is empty), and only then sees. He never asks about
   the spoiled thing out of nowhere. Give his short shocked Sinhala line.
4. THE PROUD ANSWER, the last line, at most 8 words: 'ඔබතුමා කිව්වේ <the same words as the order> කියලනේ!'
RULES: only these three people. Nobody else comes, speaks, gives or takes anything (no guest, trader, thief,
neighbour): the viewer cannot see them. An animal is fine. No religion, monks, temples, politics, caste or real
people; nobody is hurt; nothing rude; old village life only (no modern things). Our cartoon people can only
stand, point, shrug, cheer, tremble, walk, run, sit, fall and hold ONE thing: everything else (washing, burning,
eating, an animal, a result) is shown as a painted picture, so every step must be easy to paint.

TWO FINISHED JOKES OF THIS PAGE, written out in full exactly as you must write yours (both are used: they show the
form, never reuse them):
{json.dumps(MODEL_JOKES, ensure_ascii=False, indent=1)}

EVERYTHING THIS PAGE HAS MADE SO FAR (the order: what they did):
{chr(10).join("- " + m for m in made)}
A NEW JOKE IS A NEW TRICK: another order AND another deed AND another ending than every line above. The same story
with the things swapped is NOT new and is thrown away: salt instead of sugar, a goat instead of a cow, the well
instead of the kitchen, "wash" said with another word. If a viewer of an old video would say "I have seen this
one", do not write it. The jokes you write now must also differ from each other.
{learned}
Write {JOKES_AT_ONCE + 4} NEW jokes. Natural spoken Sinhala (how villagers talk).
Return ONLY JSON: {{"jokes": [{{"order": "the exact Sinhala words, ending with !",
 "order_en": "what it normally means -> how they take it (English, max 10 words)",
 "setup": "ONE English sentence: where they are, why he says it and where he goes",
 "steps": ["step 1, small (English)", "step 2, bigger", "step 3, the worst"],
 "discovery": "English: how he finds out, with his Sinhala shocked line in double quotes",
 "proud": "the Sinhala proud answer", "away": true,
 "place": "one of {FOCUS_PLACES}",
 "key_card": "ONE English sentence of 14 to 26 words: the picture of the worst step. Only things or animals, or ONE of our own men alone, then start with '@Golaya: ' or '@Golaya2: '",
 "result_card": "ONE English sentence of 14 to 26 words: what Mahadenamutta finds. Only things. Say what IS in the picture, never what is missing",
 "deed_words": ["3 to 6 Sinhala words the line that tells the worst step will contain"],
 "moment": "English, max 12 words: the deed"}}]}}"""
    q, _QUALITY["on"] = _QUALITY["on"], True
    try:
        raw = (cb.gemini(ask, temperature=1.0) or {}).get("jokes") or []
    except Exception as e:
        cb.log(f"New jokes could not be written this time ({e}): a story from a plain topic instead")
        return 0
    finally:
        _QUALITY["on"] = q
    new, seen = [], list(known)
    for it in raw if isinstance(raw, list) else []:
        j = joke_from(it, seen)
        if j:
            new.append(j)
            seen.append(j["saying"])
    if not new:
        cb.log("New jokes: none of the writer's jokes was usable: a story from a plain topic instead")
        return 0
    try:  # the strict editor (free): a forced, unnatural or REPEATED joke never reaches the page
        marks = cb.gemini(f"""You are a strict Sri Lankan comedy editor and a native Sinhala speaker. For each NEW joke below
(a master's order taken word for word by his foolish disciples), mark honestly:
 "real" 1-10: do Sinhala people really say this order at home in everyday life?
 "misread" 1-10: is the word-for-word reading natural, something a listener gets at once (10), or forced (1)?
 "funny" 1-10: THE LAUGH TEST, as a viewer who has already seen twenty of these videos and knows their shape.
   9-10: he laughs aloud and sends it to a friend. 7-8: one real laugh: a line or a picture he did not see
   coming. 5-6: he smiles; once he had heard the order he knew every step. 3-4: flat: a pun, played once. Give 7
   or more ONLY when all three are there: (a) the deed GROWS: at least two different things are seen spoiled,
   the second worse than the first (one deed told once is 5 at most); (b) a disciple SAYS his silly reason
   aloud, and it follows from the order's words; (c) THE BUTTON: after the proud answer come one or two lines
   that are a NEW laugh (Mahadenamutta's wail, a disciple's cheerful bright side or eager offer), not an
   explanation and not the proud answer said again.
 "showable" 1-10: can every step be shown with simple pictures of things?
 "others": true if the story needs any person besides Mahadenamutta and the two disciples.
 "repeat": the page has made the EARLIER jokes listed at the end. Write the earlier joke's number (E1, E2...) or
   the other new joke's number (N0, N1...) when this joke is the same trick as it: the same misunderstanding, the
   same deed or the same ending, even when the things, the animal, the place or the wording are different (salt
   instead of sugar is the SAME joke). The shape all jokes share (an order taken word for word, the proud answer)
   is not a repeat. Write "" when it is a really new trick.
Most jokes deserve 5 or 6; give 8 or more only to a joke you would really post.
NEW JOKES:
{chr(10).join(f"N{k}. {j['text']}" for k, j in enumerate(new))}
EARLIER JOKES (the order: what they did):
{chr(10).join(f"E{k + 1}. {m}" for k, m in enumerate(made))}
Return ONLY JSON: {{"marks": [{{"i": 0, "real": 0, "misread": 0, "funny": 0, "showable": 0, "others": false, "repeat": ""}}]}}""",
                          temperature=0.2).get("marks") or []
    except Exception as e:
        cb.log(f"The jokes' editor could not be asked ({e}): the new jokes are not used")
        return 0
    good, twins = [], []
    for m in marks if isinstance(marks, list) else []:
        try:
            i = int(m.get("i"))
            n = {k: float(m.get(k) or 0) for k in ("real", "misread", "funny", "showable")}
        except (TypeError, ValueError, AttributeError):
            continue
        if not 0 <= i < len(new):
            continue
        rep = str(m.get("repeat") or "").strip().upper()
        if re.fullmatch(r"E\d+", rep):  # the same trick as something the page has made
            twins.append(f"{new[i]['saying']} (like {rep})")
            continue
        if not m.get("others") and min(n["real"], n["misread"], n["showable"]) >= 7 and n["funny"] >= 6:
            good.append((sum(n.values()), i, rep))
    kept = set()
    for _, i, rep in sorted(good, reverse=True):  # two new ones with the same trick: only the better one stays
        if re.fullmatch(r"N\d+", rep) and int(rep[1:]) in kept:
            twins.append(f"{new[i]['saying']} (like {rep})")
            continue
        kept.add(i)
    good = [(sc, i) for sc, i, _ in good if i in kept]
    if twins:
        cb.log("New jokes thrown away as repeats of earlier ones: " + "; ".join(twins))
    keep = [new[i] for _, i in sorted(good, reverse=True)[:JOKES_AT_ONCE]]
    cb.log(f"New jokes: {len(raw)} written, {len(new)} usable, {len(keep)} passed the editor: "
           + "; ".join(j["saying"] for j in keep))
    if not keep:
        return 0
    try:
        PROP_DIR.mkdir(parents=True, exist_ok=True)
        (PROP_DIR / JOKES_FILE).write_text(json.dumps(bank + keep, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as e:
        cb.log(f"The new jokes could not be saved ({e})")
        return 0
    return len(keep)


# THE BOT WRITES WHOLE SCRIPTS (owner, 8 Dec 2026: "yes, start"). The list's own jokes became good only when their
# scripts were written out line by line (the first one he called "super"; they also cost a third of a story the
# AI tells freely). So the joke maker now returns the same thing: every line with its acting, the line each
# picture sits on, who holds what. script_from() checks each script against the rules of our stage and cleans it,
# an editor on the strongest model reads the scripts as a viewer (real? natural? is every line SEEN?), and what
# passes is kept in made_props/jokes.json with its script. Such a joke then runs exactly like a ready script: no
# story writer, no review, no director. New ones are written while a few jokes are still left (REFILL_AT), so
# the page never runs dry and the scripts can be read in the repo before they are filmed.
SCRIPTS_AT_ONCE = 6
REFILL_AT = 6
REFILL_FILE = "refill.json"
WRITER_WAIT, EDITOR_WAIT = 480, 300  # seconds (the first live batch took the writer 238 s; the wait was 300)
STAGE_ACTIONS = ("idle", "point", "shrug", "celebrate", "jump", "tremble", "dizzy", "walk", "arrive", "sit", "fall")
STAGE_EVENTS = ("rain", "zzz", "question_marks", "lightbulb", "sparkles")
STAGE_SHOTS = ("full", "medium", "closeup")
STAGE_LIGHTS = ("day", "golden", "night")
STAGE_PROPS = {"clay_pot": "මුට්ටිය / කළය / වළං", "broom": "ඉදල / කොස්ස", "fish": "මාළු / කරවල", "lantern": "පහන",
               "flowers": "මල්", "closed_umbrella": "කුඩේ", "money_bag": "සල්ලි මල්ල", "scroll": "ලියුම",
               "door": "දොර"}
CAST3 = ("Mahadenamutta", "Golaya", "Golaya2")
BAIT = re.compile(r"share|tag|comment|follow|like|subscribe|ෂෙයා|ශෙයා|ටැග්|කමෙන්ට්|කොමෙන්ට්|ෆලෝ|ෆොලෝ|ලයික්", re.I)
# The two scripts shown to the writer in full (both published; the second is the one the owner called "super").
EXAMPLES = ("ලාභම අඹ", "සරම ටිකක් කපන්න")  # (until 13 Dec 2026: the washing and the "tell me first" scripts)
EXAMPLE_NOTES = {
    "ලාභම අඹ": ("bring the cheapest mangoes -> they pass the good ones by and bring rotten ones that cost nothing",
                "the disciples picking a heap of thrown-away rotten mangoes"),
    "සරම ටිකක් කපන්න": ("cut the sarong a little -> each cuts a little, turn by turn, until a rag is left",
                        "Mahadenamutta holding up the tiny rag that is left of his sarong"),
    "හැම දේම හෝදලා": ("clean the kitchen -> they wash the sugar pot and the tea pot too",
                      "the disciples washing the sugar and the tea leaves away"),
    "මට නොකියා": ("tell me before you go anywhere -> they wake him to report every single step",
                  "a disciple waking Mahadenamutta again and again so he never sleeps"),
}


def scripts_on():
    return (os.getenv("JOKE_FORM") or "script").strip().lower() != "recipe"


def writer_form(key):
    """A ready script in the form the script writer must return (the examples of his prompt)."""
    sc = json.loads(json.dumps(READY[key]))
    out = {"order": sc["title"], "order_en": EXAMPLE_NOTES[key][0],
           "key_moment": sc.get("key_moment") or EXAMPLE_NOTES[key][1], "hook": sc["hook"],
           "highlights": sc["highlights"], "post_title": sc["post_title"], "caption": sc["caption"],
           "new_props": sc.get("new_props") or [], "scenes": []}
    for sn in sc["scenes"]:
        out["scenes"].append({"place": sn["place"], "light": sn["light"], "characters": sn["characters"],
                              "beats": [{k: v for k, v in b.items() if (k, v) not in (("event", "none"), ("pause", False))}
                                        for b in sn["beats"]]})
    for b in EXAMPLE_BUTTONS.get(key) or []:  # (a video made before the button existed is shown with one)
        out["scenes"][-1]["beats"].append({k: v for k, v in b.items() if (k, v) not in (("event", "none"), ("pause", False))})
    return out


def script_from(it, known):
    """One script as the writer gave it -> (a bank entry with the cleaned script, "") or (None, why not).
    Small slips are mended (an unknown face, a picture on a line that may not carry one); what would be SEEN
    wrongly or cannot be mended makes the script unusable."""
    if not isinstance(it, dict):
        return None, "not a script"
    g = lambda k: re.sub(r"\s+", " ", str(it.get(k) or "")).strip()
    order = g("order").strip("'\"‘’“” ")
    saying = order.strip(" !?.")
    if FOREIGN.search(order) or "'" in saying or not 2 <= len(_si_words(saying)) <= 7 or not 8 <= len(saying) <= 40:
        return None, "the order is not 2 to 7 Sinhala words"
    if any(_too_close(saying, k) for k in known) or any(k in saying for k in list(READY) + list(JOKE_KEYS)):
        return None, "an order the page already has"
    things = dict.fromkeys(STAGE_PROPS, True)
    new_props = []
    for pr in (it.get("new_props") or [])[:1] if isinstance(it.get("new_props"), list) else []:
        if not isinstance(pr, dict):
            continue
        name = prop_slug(pr.get("name"))
        what = re.sub(r"\s+", " ", str(pr.get("what") or "")).strip(" .")
        word = (_si_words(pr.get("word")) or [""])[0]
        if not name or name in cb.PROPS and name not in MADE_SPECS or len(what.split()) < 4 or not word \
                or PEOPLE_WORDS.search(what) or NOT_A_THING.search(what):
            continue
        new_props.append({"name": name, "what": what[:140], "word": word, "carry": "hand",
                          "size": pr.get("size") if pr.get("size") in ("small", "medium") else "medium"})
        things[name] = True
    new_word = {pr["name"]: pr["word"] for pr in new_props}
    scenes_in = it.get("scenes")
    if not isinstance(scenes_in, list) or not 1 <= len(scenes_in) <= 3:
        return None, "not 1 to 3 scenes"
    scenes, lines, cards, own, last_card = [], [], 0, 0, -9
    for sn in scenes_in:
        if not isinstance(sn, dict) or sn.get("place") not in FOCUS_PLACES:
            return None, f"an unknown place ({str((sn or {}).get('place'))[:30]})" if isinstance(sn, dict) else "a broken scene"
        chars = [c for c in dict.fromkeys(sn.get("characters") or []) if c in CAST3]
        beats = []
        for b in sn.get("beats") or []:
            if not isinstance(b, dict):
                return None, "a broken line"
            text = re.sub(r"\s+", " ", str(b.get("text") or "")).strip()
            who = b.get("speaker") if b.get("speaker") in CAST3 else "narrator"
            if FOREIGN.search(text) or re.search(r"[A-Za-z]", text) or not 2 <= len(text.split()) <= 10 \
                    or not _si_words(text):
                return None, f"line {len(lines) + 1} is not 2 to 10 Sinhala words"
            if who != "narrator" and who not in chars:
                chars.append(who)
            focus = b.get("focus") if b.get("focus") in CAST3 else (who if who != "narrator" else None)
            if focus and focus not in chars:
                chars.append(focus)
            action = b.get("action") if b.get("action") in STAGE_ACTIONS else "idle"
            if focus == "Mahadenamutta":
                action = MASTER_CALM.get(action, action)
            line = _line(who, text, b.get("shot") if b.get("shot") in STAGE_SHOTS else ("full" if who == "narrator" else "medium"),
                         focus, b.get("emotion") if b.get("emotion") in cb.EMOTIONS else "neutral", action,
                         event=b.get("event") if b.get("event") in STAGE_EVENTS else "none", pause=bool(b.get("pause")))
            n = len(lines)
            card = thing_only(re.sub(r"\s+", " ", str(b.get("insert") or "")).strip())
            if card and 8 <= len(card.split()) <= 34 and n > 0 and n - last_card > 1 and cards < 4 \
                    and who != "Mahadenamutta" and not (card.startswith("@") and own >= 2) \
                    and not re.search(r"\b(flies|fly|bees|ants|insects|mosquito\w*)\b", card, re.I):
                line["insert"] = card[:200]
                cards, own, last_card = cards + 1, own + card.startswith("@"), n
            if b.get("prop") in things:
                line["prop"] = b["prop"]
            give = {k: v for k, v in (b.get("give") or {}).items() if k in CAST3 and (v == "none" or v in things)} \
                if isinstance(b.get("give"), dict) else {}
            if give:
                line["give"] = give
            label = re.sub(r"\s+", " ", str(b.get("label") or "")).strip()
            if label and not FOREIGN.search(label) and _si_words(label) and len(label) <= 18:
                line["label"] = label
            if b.get("light") in STAGE_LIGHTS:
                line["light"] = b["light"]
            line["_re"] = b.get("reactions") if isinstance(b.get("reactions"), dict) else {}
            line["_to"] = b.get("together") if isinstance(b.get("together"), list) else []
            beats.append(line)
            lines.append(line)
        if not beats or not chars:
            return None, "an empty scene"
        chars = chars[:3]
        said_here = " ".join(b["text"] for b in beats)
        for line in beats:  # a thing is only put into a hand when the scene's own words name it (as in the film)
            pr = line.get("prop")
            if pr in PROP_WORDS and not re.search(PROP_WORDS[pr], said_here) \
                    or pr in new_word and word_stem(new_word[pr]) not in said_here:
                line.pop("prop")
        for line in beats:  # who is on the stage is known now: the camera, the listeners' faces, who acts along
            if line["focus"] not in chars:
                line["focus"] = chars[0]
            re_ = {k: v for k, v in line.pop("_re").items() if k in chars and k != line["focus"] and v in cb.EMOTIONS}
            to_ = [k for k in dict.fromkeys(line.pop("_to")) if k in chars and k != line["focus"]
                   and not (k == "Mahadenamutta" and line["action"] in MASTER_CALM)]
            if re_:
                line["reactions"] = re_
            if to_:
                line["together"] = to_
        scenes.append({"place": sn["place"], "light": sn.get("light") if sn.get("light") in STAGE_LIGHTS else "day",
                       "characters": chars, "beats": beats})
    if not 8 <= len(lines) <= 12:
        return None, f"{len(lines)} lines (8 to 12 are needed)"
    first = lines[0]
    if first["speaker"] != "Mahadenamutta" or saying not in first["text"]:
        return None, "the first line is not Mahadenamutta giving the order in its exact words"
    proud = lambda b: b["speaker"] in ("Golaya", "Golaya2") and "කිව්වේ" in b["text"] \
        and len([w for w in _si_words(saying) if w in b["text"]]) >= max(2, len(_si_words(saying)) // 2)
    # the proud answer is the last line, or THE BUTTON follows it: Mahadenamutta's wail, then a disciple's reply
    at = next((k for k in range(len(lines) - 1, max(len(lines) - 4, 1), -1) if proud(lines[k])), None)
    if at is None:
        return None, "the last line is not a disciple's proud answer with the order's words"
    last, button = lines[at], lines[at + 1:]
    if button and (button[0]["speaker"] != "Mahadenamutta"
                   or len(button) == 2 and button[1]["speaker"] not in ("Golaya", "Golaya2")):
        return None, "after the proud answer only the button may come (Mahadenamutta's wail, then a disciple's reply)"
    for b in button:  # (the button is talk: no picture)
        if b.pop("insert", None):
            cards -= 1
    if not any(b["speaker"] == "Mahadenamutta" and (b["emotion"] in ("shocked", "angry", "crying")
                                                     or FINDS_OUT.search(b["text"])) for b in lines[2:at]):
        return None, "Mahadenamutta never finds out"
    if cards < 2:
        return None, f"{cards} usable picture card(s) (2 are needed)"
    for b in lines:
        if b["speaker"] in ("Golaya", "Golaya2") and b["emotion"] == "angry":
            b["emotion"] = "smug"
    words = {w.strip("!?.,") for b in lines for w in b["text"].split()}
    marks = [w for w in dict.fromkeys(str(x).strip("!?., ") for x in (it.get("highlights") or [])
                                      if isinstance(x, str)) if w in words][:6]
    hook = g("hook")
    post = g("post_title")
    cap = g("caption")
    moment = g("key_moment")[:140] or "the disciples obeying the order word for word"
    script = {"title": saying + "!",
              "hook": hook if _si_words(hook) and len(hook.split()) <= 6 and not FOREIGN.search(hook) else saying + "!",
              "hook_options": [], "highlights": marks or _si_words(saying)[:4] + ["හත්වලාමේ"],
              "post_title": post[:140] if _si_words(post) and not FOREIGN.search(post) and not BAIT.search(post)
              else f"{saying} කිව්වාම ගෝලයෝ කරපු වැඩේ! 😂",
              "caption": cap[:240] if _si_words(cap) and not FOREIGN.search(cap) and not BAIT.search(cap)
              else "ගුරුතුමා කිව්ව දේ ගෝලයෝ අකුරටම කළා! 😂",
              "key_moment": moment, "new_props": new_props,
              "cast": {c: {} for c in CAST3}, "scenes": scenes}
    en = g("order_en")[:80].replace("(", "").replace(")", "").replace("'", "") or "an everyday order taken word for word"
    return {"text": f"'{saying}!' ({en}): {moment}. Proud answer: '{last['text']}'", "saying": saying,
            "moment": moment, "key": "", "find": "", "after": "", "away": False,
            "made": time.strftime("%Y-%m-%d"), "craft": CRAFT, "script": script}, ""


def script_sheet(n, j):
    """A script as the editor reads it: every line with what the stage shows while it is spoken."""
    held, rows, no = {}, [], 0
    for sn in j["script"]["scenes"]:
        held = {}  # (a made thing is put down at every new scene)
        rows.append(f"   [{sn['place']}, {sn['light']}; on stage: {', '.join(sn['characters'])}]")
        for b in sn["beats"]:
            no += 1  # (the lines are numbered 1, 2, 3...: the editor's "unseen" and "better" name lines by number)
            if b.get("prop"):
                held[b["focus"]] = b["prop"]
            for k, v in (b.get("give") or {}).items():
                held.pop(k, None) if v == "none" else held.__setitem__(k, v)
            see = f"{b['focus']} {b['emotion']}, {STAGE_SAYS.get(b['action'], b['action'])}"
            if b.get("together"):
                see += f" (also {', '.join(b['together'])})"
            if held:
                see += "; in hand: " + ", ".join(f"{k} holds {v.replace('_', ' ')}" for k, v in held.items())
            if b.get("event", "none") != "none":
                see += f"; effect: {b['event'].replace('_', ' ')}"
            if b.get("insert"):
                see += f"; PICTURE above the stage: {b['insert']}"
            rows.append(f"   {no}. {b['speaker']}: \"{b['text']}\"  || SEEN: {see}")
    return f"N{n}. THE ORDER: {j['script']['title']}  ({j['text'].split('(', 1)[-1].split(')')[0]})\n" + "\n".join(rows)


STAGE_SAYS = {"idle": "stands and talks", "point": "points", "shrug": "shrugs", "celebrate": "arms up, cheering",
              "jump": "jumps", "tremble": "shakes", "dizzy": "sways dizzy", "walk": "walks a few steps",
              "arrive": "walks in from the side", "sit": "sits on a chair", "fall": "lies fallen on the ground"}


# THE JOKE MAKER'S NOTEBOOK (the first live batch, 8 Dec 2026: six scripts written, ONE kept. Three of the five
# thrown away had a real order and a natural word-for-word reading (real 8-9, misread 7-8) and failed on "natural"
# 5-6 alone; they were thrown away unread, nothing was kept of them, so nobody could see what was wrong, and the
# next batch would have known nothing of it. One kept joke for about 20 cents is also too dear.) So:
#  - every script the writer returns is written into made_props/scripts_log.json with the editor's marks and his
#    one-sentence reason (the last LOG_KEEPS of them; the workflow saves that folder into the repository);
#  - the editor does what an editor does: a line that sounds stiff he says the way a villager would ("better"), and
#    marks the script with those lines in. reword() puts them on, never on the order line or the proud answer, and
#    never when a thing in a hand would no longer be named;
#  - the next writer is told which orders are dead, and which were GOOD ORDERS WITH A WEAK SCRIPT: of those he
#    may write up to two again, curing the complaint (an order is tried twice at most).
SCRIPT_LOG = "scripts_log.json"
LOG_KEEPS = 40
CRAFT = 2      # how the joke maker writes: 2 = three growing steps, the fools' reasons aloud, the button (13 Dec 2026)
FUNNY_MIN = 7  # the editor's laugh test a script must pass (6 until 13 Dec 2026)

# WHAT THE PAGE'S OWN VIEWERS WATCHED (Facebook, 11 Dec 2026). Two retention curves were compared: the mango video
# (15,200 views) loses half its viewers in the first 6 seconds like every reel, and then HOLDS them (46% are still
# there at 0:30, an average viewer stays 22 s); the road video (1,800 views) loses them steadily and a third of
# the rest in its last ten seconds (16 s). The opening was the same (both have the cold open; 49% and 55% pass
# three seconds). So what decides is the joke itself, and the four that went far have one thing in common that
# the others lack. The writer and the editor are told, as long as the bot cannot read the page's results itself
# (the Page token has no read_insights).
WATCHED_MANY = (
    "bring the cheapest mangoes -> a basket of rotten black ones (15,200 views; an average viewer stayed 22 s)",
    "don't let the fire go out -> they burn the broom, the stools, the mat and his walking-stick rack (13,200)",
    "take the umbrella -> he walks home soaked, the umbrella closed under his arm (11,600)",
    "wash everything in the kitchen -> the sugar pot and the tea-leaf pot are washed too (6,200)")
WATCHED_FEW = (
    "do exactly as I do -> they fall when he falls (4,200)",
    "don't move from here until I come -> they stand on the same spot all night (3,500)",
    "cross the road carefully -> a long jump into the ditch (1,800; an average viewer stayed 16 s)",
    "don't go anywhere without telling me -> they wake him again and again (900)",
    "never let go of the goat's rope -> towed behind the goat (600)",
    "keep your mouths shut -> they hum while a cow eats the garden (300)")
WATCHED_LESSON = ("In every video our viewers stayed for, an everyday THING that everybody handles (food, firewood, an "
                  "umbrella, sugar) is SPOILED, WASTED or USED THE WRONG WAY, worse at every step, and one look at the "
                  "picture shows what went wrong. The ones they left are about what people do with their bodies "
                  "(waiting, standing, falling, jumping, waking somebody, being pulled along): there is no spoiled "
                  "thing to look at.")


def watched_note():
    return ("\nWHAT OUR OWN VIEWERS WATCHED (Facebook). Watched by many:\n" + "\n".join("- " + w for w in WATCHED_MANY)
            + "\nWatched by few:\n" + "\n".join("- " + w for w in WATCHED_FEW)
            + "\nTHE LESSON: " + WATCHED_LESSON + " Write the first kind.\n")


# THE DEED IN ONE PICTURE (two of the bot's own scripts passed the editor and were stopped by the storyboard, each
# after three paid calls: the rice pot, whose "key moment" was a sentence about three pictures at once (a lantern,
# staring, the rice burnt black: no single frame shows that), and the oil cakes, where the narrator tells the deed
# and nothing shows it). For a script of the joke maker the key moment is now what its own picture of a disciple
# doing the deed shows, word for word; and the oil cakes get the picture they lacked. (A joke the pictures refused
# is remembered by the print of its script: these two start afresh.)
STOCK_CARDS = {"කැවුම් ටිකට අත තියන්න එපා": {4: "@Golaya2: bending over a clay platter of golden oil cakes on a kitchen "
                                                 "table and biting one with his mouth, both hands held behind his back"}}


def deed_in_view(story, saying=""):
    """A joke maker's script: the missing picture of the deed put in, and the key moment taken from the first
    picture that shows a disciple doing it."""
    lines = [b for sc in story.get("scenes") or [] for b in sc.get("beats") or []]
    for n, card in (STOCK_CARDS.get(saying) or {}).items():
        if n < len(lines) - 1 and not lines[n].get("insert"):
            lines[n]["insert"] = card
    for b in lines[2:-1]:
        m = re.match(r"@(Golaya2?)\s*:\s*(.+)", str(b.get("insert") or ""))
        if m:
            story["key_moment"] = f"{m.group(1)} {m.group(2).strip()}"[:200]
            break
    return story
FIRST_BATCH = (("ගෙදර දොර බලාගන්න", 9, 8, 6, 7), ("බත් මුට්ටිය ටිකක් බලන්න", 8, 8, 7, 5),   # 8 Dec 2026, from the run's log:
               ("අත පය දිග ඇරලා වැඩ කරන්න", 8, 6, 5, 5), ("අද වැඩේ ඉහළින්ම කරන්න", 8, 7, 5, 6),  # real, misread, natural, funny
               ("කළේ කට කපලා පුරවන්න", 9, 8, 5, 7))
ORDER_ITSELF = ("the order is not", "an order the page already has")


def script_log():
    """Everything the joke maker wrote before, oldest first (with the first batch, which no file remembers)."""
    try:
        d = json.loads((PROP_DIR / SCRIPT_LOG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = []
    d = [x for x in d if isinstance(x, dict) and x.get("order")] if isinstance(d, list) else []
    have = {x["order"] for x in d}
    first = [{"day": "2026-12-08", "order": o, "verdict": "thrown", "why": "",
              "marks": {"real": r, "misread": m, "natural": n, "funny": f, "unseen": []}}
             for o, r, m, n, f in FIRST_BATCH if o not in have]
    return first + d


def _complaint(x):
    """Why a logged script was thrown away, in words the next writer can use."""
    said = str(x.get("editor") or "").strip()
    if said:
        return said[:200]
    m = x.get("marks") or {}
    if x.get("verdict") == "unusable":
        return "the script did not fit the stage: " + str(x.get("why") or "")[:120]
    if float(m.get("real") or 9) < 7:
        return "nobody really says this order at home"
    if float(m.get("misread") or 9) < 7:
        return "the word-for-word reading was forced, not something a listener gets at once"
    if len(m.get("unseen") or []) > 1:
        return "several lines said things the viewer could not see"
    if float(m.get("natural") or 0) < 7:
        return "the lines did not sound like villagers talking, or he found out in a way that would not happen"
    if float(m.get("funny") or 0) < FUNNY_MIN:
        return "not funny enough: the deed did not grow step by step, the fools gave no silly reason, or no button"
    return str(x.get("why") or "a weak script")[:120]


def tried_orders(log=None):
    """(dead, again) out of the notebook. dead: orders never to be written again, each with its reason. again:
    good orders (real and misread 7+, no repeat, no stranger) whose one script so far was weak."""
    log = script_log() if log is None else log
    by = {}
    for x in log:
        if x.get("verdict") in ("thrown", "unusable"):
            by.setdefault(next((k for k in by if _too_close(k, x["order"])), x["order"]), []).append(x)
    dead, again = [], []
    for order, xs in by.items():
        x = xs[-1]
        m = x.get("marks") or {}
        why = str(x.get("why") or "")
        bad_order = (x.get("verdict") == "unusable" and why.startswith(ORDER_ITSELF)) \
            or (x.get("verdict") == "thrown" and (why.startswith(("the same trick", "needs another person", "pull "))
                                                  or min(float(m.get("real") or 0), float(m.get("misread") or 0)) < 7))
        if bad_order or len(xs) >= 2:
            dead.append((order, str(x.get("editor") or "").strip()[:200] or why or _complaint(x)))
        else:
            again.append((order, str(x.get("en") or ""), _complaint(x)))
    return dead, again


def reword(j, better, changed=None):
    """The editor's better wording put on a script's lines; returns how many lines were changed (their numbers,
    counted from 1, go into `changed`). The first line (the order) and the last (the proud answer) stay as they
    are, and a new wording is not taken when a thing held in that scene would no longer be named or the master's
    cry of finding out would be gone."""
    if not isinstance(better, dict):
        return 0
    script = j["script"]
    rows = [(sn, b) for sn in script["scenes"] for b in sn["beats"]]
    new_word = {pr["name"]: pr["word"] for pr in script.get("new_props") or [] if isinstance(pr, dict)}
    proud = max((k for k, (_, b) in enumerate(rows) if b["speaker"] in ("Golaya", "Golaya2") and "කිව්වේ" in b["text"]),
                default=len(rows) - 1)
    if proud < len(rows) - 3:  # (a "කිව්වේ" somewhere in the middle is not the proud answer)
        proud = len(rows) - 1
    found = lambda: any(b["speaker"] == "Mahadenamutta" and (b["emotion"] in ("shocked", "angry", "crying")
                                                           or FINDS_OUT.search(b["text"])) for _, b in rows[2:proud])
    done = 0
    for k, text in better.items():
        m = re.search(r"\d+", str(k))
        text = re.sub(r"\s+", " ", str(text or "")).strip().strip('"“”')
        n = int(m.group()) - 1 if m else -1
        if not 0 < n < len(rows) or n == proud or FOREIGN.search(text) or re.search(r"[A-Za-z]", text) or BAIT.search(text) \
                or not 2 <= len(text.split()) <= 10 or not _si_words(text) or text == rows[n][1]["text"]:
            continue
        sn, b = rows[n]
        old, b["text"] = b["text"], text
        said = " ".join(x["text"] for x in sn["beats"])
        held = [x["prop"] for x in sn["beats"] if x.get("prop")] + \
            [v for x in sn["beats"] for v in (x.get("give") or {}).values() if v != "none"]
        if not found() or any(pr in PROP_WORDS and not re.search(PROP_WORDS[pr], said)
                              or pr in new_word and word_stem(new_word[pr]) not in said for pr in held):
            b["text"] = old
            continue
        done += 1
        if changed is not None:
            changed.add(n + 1)
    if done:
        words = {w.strip("!?.,") for _, b in rows for w in b["text"].split()}
        script["highlights"] = [w for w in script.get("highlights") or [] if w in words] \
            or _si_words(j["saying"])[:4] + ["හත්වලාමේ"]
    return done


def save_script_log(book, new):
    """The notebook with this run's scripts added (the last LOG_KEEPS scripts are kept)."""
    if not new:
        return
    try:
        PROP_DIR.mkdir(parents=True, exist_ok=True)
        (PROP_DIR / SCRIPT_LOG).write_text(json.dumps((list(book) + list(new))[-LOG_KEEPS:], ensure_ascii=False,
                                                      indent=1), encoding="utf-8")
        cb.log(f"Scripts notebook: made_props/{SCRIPT_LOG} now holds every script of this batch with the editor's "
               f"marks and reasons")
    except OSError as e:  # never lose a run over the notebook
        cb.log(f"Scripts notebook not saved ({e})")


def refill_due(hist):
    """Is it time to write new scripts? When few unused jokes are left (one try a day), or none (every run)."""
    if _REFILLED or not auto_jokes_on() or not scripts_on() or not focus_on() or cb.OFFLINE:
        return False
    if joke_style() == "wit":  # the joke maker writes order-jokes: it rests (and costs nothing) for now
        return False
    waiting = open_jokes(hist)
    # (scripts written in an older craft are the reserve, filmed last: they do not count as stock, or a week of
    # them would keep the joke maker from writing in the new craft at all)
    older = {j["text"] for j in joke_bank() if int(j.get("craft") or 1) < CRAFT}
    left = len([t for t in waiting if t not in older])
    if left > REFILL_AT:
        return False
    try:
        day = json.loads((PROP_DIR / REFILL_FILE).read_text(encoding="utf-8")).get("day")
    except (OSError, ValueError, AttributeError):
        day = None
    return not waiting or day != time.strftime("%Y-%m-%d")


def refill_scripts(hist):
    """Up to six new jokes as whole scripts: one paid call writes them, one paid call edits them."""
    try:
        PROP_DIR.mkdir(parents=True, exist_ok=True)
        (PROP_DIR / REFILL_FILE).write_text(json.dumps({"day": time.strftime("%Y-%m-%d")}), encoding="utf-8")
    except OSError:
        pass
    bank = joke_bank()
    made = earlier_jokes(hist)
    known = sorted({m.split(": ", 1)[0] for m in made})
    book = script_log()
    dead, again = tried_orders(book)
    dead = [d for d in dead if not any(_too_close(d[0], k) for k in known)][-20:]
    again = [a for a in again if not any(_too_close(a[0], k) for k in known)][-6:]
    tried = ""
    if dead:
        tried += ("\nORDERS OUR EDITOR HAS ALREADY THROWN AWAY (never write these, or the same trick, again):\n"
                  + "\n".join(f"- {o}: {why}" for o, why in dead) + "\n")
    if again:
        tried += ("\nGOOD ORDERS WHOSE SCRIPT WAS TOO WEAK (the order is real and its word-for-word reading works; "
                  "the script failed). You MAY write up to TWO of these again, as a completely new script that cures "
                  "the editor's complaint; all your other scripts must be new orders:\n"
                  + "\n".join(f"- {o}{' (' + en + ')' if en else ''}: {why}" for o, en, why in again) + "\n")
    learned = ""
    try:
        results = cb.recent_results()
    except Exception:
        results = []
    if len(results) >= 4:
        ranked = sorted(results, key=lambda o: -o["seconds"])
        learned = ("\nWHAT OUR VIEWERS REALLY WATCHED (average seconds watched): "
                   + "; ".join(f"{o['title']} = {o['seconds']}s" for o in ranked[:8])
                   + ". Write jokes of the kind at the front of this list.\n")
    else:
        learned = watched_note()
    ask = f"""You write the scripts of a Sinhala cartoon series loved in Sri Lanka: Mahadenamutta, a pompous old village
teacher of the kings' time, and his two eager, foolish disciples Golaya and Golaya2. Each script is one 35 to 45
second video. You write EVERYTHING the cartoon needs: every spoken line, what each person does while it is spoken,
and the painted pictures. Nobody corrects your script afterwards: it is filmed exactly as you write it.

THE JOKE (always this shape):
1. THE ORDER: Mahadenamutta says an everyday order in 2 to 6 Sinhala words, something people really say at home.
   Its words can ALSO be taken word for word in a second way, or ONE of its words can be overdone ("the CHEAPEST
   mangoes", "cut it A LITTLE"), and an eager fool would really take them so.
   Bad: an order nobody would misread; a forced pun; an idiom only a book uses.
2. A disciple's eager yes ("හරි ගුරුතුමනි! ...").
3. THE DEED GROWS IN THREE STEPS, each worse than the one before and each a NEW thing to look at. Never one deed
   told once, never "everything": name the exact thing each time, and let the last be the one Mahadenamutta
   will miss most. Before a step a disciple SAYS HIS REASON aloud: silly, but it follows from the order's words
   ("bruised mangoes are cheap. But let us find cheaper ones!"). The laugh is in how sure of themselves they are.
4. Mahadenamutta FINDS OUT THE WAY IT WOULD REALLY HAPPEN: he comes back pleased and praises them, or he needs the
   thing ("එහෙනම් අපි තේ එකක් බොමුද?" and then the sugar pot is empty). He never asks about the spoiled thing out
   of nowhere. Then his shocked line, starting "හත්වලාමේ!", with a funny word of his own for the disaster ("is
   this my sarong? It looks like a handkerchief!").
5. THE PROUD ANSWER: Golaya: "ඔබතුමා කිව්වේ <the order's own words> කියලනේ!" (closeup, smug, shrug).
6. THE BUTTON: the last laugh, the one the viewer did not see coming. Two short lines after the proud answer.
   Mahadenamutta wails what the disaster does to HIM ("what do I wear to the wedding now?"), and a disciple
   answers at once, cheerful, with a bright side or an eager offer that shows he has learnt nothing ("as a
   handkerchief it is exactly the right length, master!"). The button is plain talk about what was already
   seen: it never tells of another deed, never explains the joke, never says the proud answer again.
Our viewers know this shape by heart, so the laughs must be in the LINES: short, sure of themselves, each with one
exact thing in it. The narrator speaks only where a picture needs him (three lines at most), dry, never
explaining; everything else the three say themselves.
Natural spoken Sinhala, the way villagers talk; 3 to 9 words a line; 10 to 12 lines; nothing rude; nobody hurt; no
religion, monks, temples, politics, caste or real people; old village life only (nothing modern).

HOW OUR STAGE WORKS (the script must fit it, or the video shows something else than the words say):
- ONLY these three people exist: Mahadenamutta, Golaya, Golaya2. Nobody else comes, speaks, gives or takes
  anything (no guest, trader, thief, neighbour, wife, king). An animal may be in a PICTURE.
- "place" is one of: {'; '.join(FOCUS_PLACES)}. "light": day, golden (evening) or night. At most 3 scenes; a
  scene's "characters" are the people standing on the stage in it.
- Each line: "speaker" (narrator, Mahadenamutta, Golaya or Golaya2), "text", "focus" (the person the camera is on:
  one of the scene's characters, also on a narrator's line), "shot" (full, medium or closeup), "emotion"
  ({', '.join(cb.EMOTIONS)}), "action" ({', '.join(STAGE_ACTIONS)}).
  Optional: "reactions" (the faces of the others on the stage), "together" (others who do the same action as the
  focus), "pause": true (a breath after a punch), "label" (a short Sinhala time tag when time jumps: "හවස",
  "රෑ", "පහුවදා උදේ"), "event" ({', '.join(STAGE_EVENTS)}), "insert", "prop", "give".
- The stage can only ACT these actions. "sit" always means sitting on a chair (never on the ground, a mat or a
  step); "fall" means lying fallen on the ground. Mahadenamutta is old and pompous: he never jumps, cheers or runs.
  The disciples are never angry: cheerful, proud, at worst nervous.
- "insert" is a PICTURE painted for that line and shown above the stage: ONE English sentence of 12 to 24 words.
  Only things, animals and places in it, or ONE of our own men alone doing something (then start it with
  "@Golaya: ", "@Golaya2: " or "@Mahadenamutta: "). Say what IS in the picture, never what is missing; no insects;
  no exact numbers; one clear moment a painter can paint. Use 2 to 4 pictures a script: never on the first line,
  never on two lines in a row, never on a line Mahadenamutta speaks, never on the button, at most two "@" pictures.
- THE PICTURES OF ONE STORY SHOW ONE WORLD. Each is painted FROM the story's first picture, so the same thing in
  the same place comes back changed. Name a place and a thing with the SAME English words every time, and say
  what it looks like now: "a long white cloth on a reed mat, a strip cut off its end" ... "a short white cloth on
  a reed mat beside a heap of cut strips". Never a new place for the same thing (a pot beside a well, later the
  same pot on a village road), never two different-looking things for one thing.
- THINGS IN A HAND: "prop" puts a thing into the FOCUS's hand from that line on: {'; '.join(f'{k} (when a line says {v})' for k, v in STAGE_PROPS.items())}.
  A script may also bring ONE new thing of its own in "new_props" (a single object a painter can paint on white:
  "name" in snake_case, "what" in 6 to 12 English words, "word" = its Sinhala word as a line says it). A thing is
  put down at every new scene: give it again there. "give": {{"Golaya": "none"}} empties a hand when the thing is
  gone or put down.
- THE GOLDEN RULE: EVERY LINE MUST BE SEEN. What its words say must be on the stage (the action, a thing in a hand)
  or in that line's picture. What the stage cannot act (washing, burning, cooking, eating, climbing, opening,
  digging, an animal, a ruined or empty thing) is told by the NARRATOR on a line with a picture of it. Nobody
  says a thing is there when it is not drawn ("this mud is cold" while he stands there clean; "bananas on my head"
  with no bananas). The page owner throws away every video where a line is not seen.

TWO FINISHED SCRIPTS OF THIS PAGE, exactly in the form you must return (the first is the video our viewers
watched most; learn the form, the rhythm, the reasons said aloud and the button; never reuse their jokes):
{json.dumps(writer_form(EXAMPLES[0]), ensure_ascii=False)}
{json.dumps(writer_form(EXAMPLES[1]), ensure_ascii=False)}

EVERYTHING THIS PAGE HAS MADE SO FAR (the order: what they did):
{chr(10).join("- " + m for m in made)}
A NEW JOKE IS A NEW TRICK: another order AND another deed AND another ending than every line above. The same story
with the things swapped is NOT new (salt instead of sugar, a goat instead of a cow, "wash" said with another
word). If a viewer of an old video would say "I have seen this one", do not write it. Your scripts must also
differ from each other.
{tried}{learned}
Write {SCRIPTS_AT_ONCE} NEW scripts.
"hook": 2 to 4 Sinhala words that tease the disaster. "highlights": 5 words taken from your lines. "post_title":
one Sinhala sentence with one or two emoji. "caption": one Sinhala sentence and a real, open question to the
viewer (never ask to like, share, tag, follow or comment a word). "key_moment": English, at most 14 words: the
deed that must be seen. "order_en": English, at most 10 words: what the order normally means -> how they take it.
Return ONLY JSON: {{"scripts": [{{"order": "", "order_en": "", "key_moment": "", "hook": "", "highlights": [],
"post_title": "", "caption": "", "new_props": [], "scenes": [{{"place": "", "light": "day", "characters": [],
"beats": [{{"speaker": "", "text": "", "shot": "", "focus": "", "emotion": "", "action": ""}}]}}]}}]}}"""
    strong = bool(TTS_KEY and PAID_WRITING)
    q, t, paid0 = _QUALITY["on"], _TIMEOUT["s"], _PAID["writing"]
    _QUALITY["on"], _TIMEOUT["s"], _STRONG_ONLY["on"] = True, WRITER_WAIT, strong
    try:
        raw = cb.gemini(ask, temperature=1.0) or {}
    except Exception as e:
        cb.log(f"New scripts could not be written this time ({e})")
        return 0
    finally:
        _QUALITY["on"], _TIMEOUT["s"], _STRONG_ONLY["on"] = q, t, False
    if strong and _PAID["writing"] == paid0:
        cb.log("New scripts: the strong writer was busy and a small model answered: its scripts are not used")
        return 0
    got = raw.get("scripts") or raw.get("items") or ([raw] if raw.get("scenes") else [])
    new, seen, out, notes = [], list(known) + [d[0] for d in dead], [], []
    day = time.strftime("%Y-%m-%d")
    for it in got if isinstance(got, list) else []:
        j, why = script_from(it, seen)
        if j:
            new.append(j)
            seen.append(j["saying"])
        else:
            name = re.sub(r"\s+", " ", str((it or {}).get("order") if isinstance(it, dict) else it)).strip(" '\"!?.")[:40]
            out.append(f"{name}: {why}")
            if _si_words(name):  # into the notebook, with its lines as they were written
                said = [f"{b.get('speaker')}: {b.get('text')}" for sn in (it.get("scenes") or []) if isinstance(sn, dict)
                        for b in (sn.get("beats") or []) if isinstance(b, dict)][:14] if isinstance(it, dict) else []
                notes.append({"day": day, "order": name, "en": str(it.get("order_en") or "")[:80], "verdict": "unusable",
                              "why": why, "lines": said})
    if out:
        cb.log("New scripts not usable: " + " | ".join(out))
    if not new:
        cb.log(f"New scripts: {len(got) if isinstance(got, list) else 0} written, none usable")
        save_script_log(book, notes)
        return 0
    paid0 = _PAID["writing"]
    q, t = _QUALITY["on"], _TIMEOUT["s"]
    _QUALITY["on"], _TIMEOUT["s"], _STRONG_ONLY["on"] = True, EDITOR_WAIT, strong
    try:  # the editor: a native viewer reads every script before a single picture is painted
        marks = (cb.gemini(f"""You are a strict Sri Lankan comedy editor and a native Sinhala speaker. Below are NEW cartoon
scripts (Mahadenamutta gives his two foolish disciples an order, they take it word for word). Each line is given
with what the viewer SEES while it is spoken: the person the camera is on, his face and action, what is held in a
hand, an effect, and the painted PICTURE shown above the stage, if any. Nothing else is seen. "sits" is always on a
chair; "lies fallen" is on the ground. Mark each script honestly:
 "real" 1-10: do Sinhala people really say this order at home in everyday life?
 "misread" 1-10: is the word-for-word reading natural, something a listener gets at once (10), or forced (1)?
 "funny" 1-10: THE LAUGH TEST, as a viewer who has already seen twenty of these videos and knows their shape.
   9-10: he laughs aloud and sends it to a friend. 7-8: one real laugh: a line or a picture he did not see
   coming. 5-6: he smiles; once he had heard the order he knew every step. 3-4: flat: a pun, played once. Give 7
   or more ONLY when all three are there: (a) the deed GROWS: at least two different things are seen spoiled,
   the second worse than the first (one deed told once is 5 at most); (b) a disciple SAYS his silly reason
   aloud, and it follows from the order's words; (c) THE BUTTON: after the proud answer come one or two lines
   that are a NEW laugh (Mahadenamutta's wail, a disciple's cheerful bright side or eager offer), not an
   explanation and not the proud answer said again.
 "pull" 1-10: will a viewer who saw the first step stay to see the next? {WATCHED_LESSON} Give 8 or more when
   a thing everybody knows is spoiled, wasted or used the wrong way, worse at every step, each step a new
   picture; 4 or less when the deed is waiting, staring, standing, sleeping or the same picture three times.
 "better": you are the editor, so mend the talk yourself. For every line that sounds stiff, bookish or translated,
   write it the way a villager would really say it: {{"<line number>": "<the new Sinhala line>"}}. Keep its
   meaning and every THING it names, 3 to 9 words, plain spoken Sinhala. The same way you may make a line
   FUNNIER (a sharper word, a sillier reason, a better button). Never touch the first line (the order) or the
   proud answer ("ඔබතුමා කිව්වේ ..."). {{}} when the lines are fine. Mark the script WITH your better lines in.
   For EVERY line you list under "unseen" you must also give a better line here that says only what its SEEN
   part shows: a script with a line that still tells what nobody sees is thrown away.
 "natural" 1-10: do the lines (with yours in) sound like villagers really talking, and does Mahadenamutta find
   out the way it would really happen (not asking about the spoiled thing out of nowhere)?
 "unseen": the numbers of the lines whose words say something the viewer does NOT see (not in the action, not in
   a hand, not in the picture), or see differently. Plain talk (an order, a yes, a question, a cry) needs
   nothing. [] when every line is seen.
 "why": ONE short English sentence for the writer: the weakest point of this script.
 "others": true if the story needs any person besides the three (somebody who comes, speaks, gives or takes).
 "repeat": the page has made the EARLIER jokes listed at the end. Write the earlier joke's number (E1, E2...) or
   another new script's number (N0, N1...) when this one is the same trick: the same misunderstanding, the same
   deed or the same ending, even when the things, the animal, the place or the wording differ (salt instead of
   sugar is the SAME joke). The shape all share (an order taken word for word, the proud answer) is not a
   repeat. "" when it is a really new trick.
Most scripts deserve 5 or 6; give 8 or more only to one you would really post.
NEW SCRIPTS:
{chr(10).join(script_sheet(k, j) for k, j in enumerate(new))}
EARLIER JOKES (the order: what they did):
{chr(10).join(f"E{k + 1}. {m}" for k, m in enumerate(made))}
Return ONLY JSON: {{"marks": [{{"i": 0, "real": 0, "misread": 0, "funny": 0, "pull": 0, "better": {{}}, "natural": 0, "unseen": [], "others": false, "repeat": "", "why": ""}}]}}""",
                           temperature=0.2) or {}).get("marks") or []
    except Exception as e:
        cb.log(f"The scripts' editor could not be asked ({e}): the new scripts are not used")
        return 0
    finally:
        _QUALITY["on"], _TIMEOUT["s"], _STRONG_ONLY["on"] = q, t, False
    if strong and _PAID["writing"] == paid0:
        cb.log("New scripts: the strong editor was busy: the scripts are not used this time")
        return 0
    good, lost, page = [], [], {}
    for m in marks if isinstance(marks, list) else []:
        try:
            i = int(m.get("i"))
            n = {k: float(m.get(k) or 0) for k in ("real", "misread", "funny", "natural")}
            pull = float(m.get("pull") if m.get("pull") not in (None, "") else 7)  # (an answer in the old form has none)
            unseen = [x for x in (m.get("unseen") or [])] if isinstance(m.get("unseen"), list) else []
        except (TypeError, ValueError, AttributeError):
            continue
        if not 0 <= i < len(new) or i in page:
            continue
        rep = str(m.get("repeat") or "").strip().upper()
        name = new[i]["saying"]
        page[i] = {"day": day, "order": name, "en": new[i]["text"].split("(", 1)[-1].split(")")[0][:80],
                   "verdict": "thrown", "why": "", "editor": re.sub(r"\s+", " ", str(m.get("why") or "")).strip()[:200],
                   "marks": {**{k: round(v) for k, v in n.items()}, "pull": round(pull), "unseen": unseen[:6]},
                   "lines": script_sheet(i, new[i]).splitlines()[1:]}  # (as the editor read it)
        cured = set()  # a line that told what nobody sees and that the editor said anew is cured
        reword(json.loads(json.dumps(new[i])), m.get("better"), cured)
        left = [x for x in unseen if not (re.search(r"\d+", str(x)) and int(re.search(r"\d+", str(x)).group()) in cured)]
        if re.fullmatch(r"E\d+", rep):
            why = f"the same trick as {rep}"
            page[i]["why"] = why + (": " + made[int(rep[1:]) - 1][:60] if 0 < int(rep[1:]) <= len(made) else "")
        elif m.get("others"):
            why = "needs another person"
        elif left:
            why = f"line{'s' if len(left) > 1 else ''} {', '.join(str(x) for x in left[:4])} tell{'' if len(left) > 1 else 's'} what is not seen"
        elif min(n["real"], n["misread"], n["natural"]) < 7 or n["funny"] < FUNNY_MIN:
            why = f"real {n['real']:.0f}, misread {n['misread']:.0f}, natural {n['natural']:.0f}, funny {n['funny']:.0f}"
        elif pull < 6:
            why = f"pull {pull:.0f}: little to look at (no thing that is spoiled a little more at every step)"
        else:
            good.append((sum(n.values()) + min(pull, 10) - len(unseen), i, rep, m.get("better")))
            continue
        page[i]["why"] = page[i]["why"] or why
        lost.append(f"{name} ({why})")
    kept = set()
    for _, i, rep, _b in sorted(good, key=lambda g: g[:2], reverse=True):  # two new ones with the same trick: only
        if re.fullmatch(r"N\d+", rep) and int(rep[1:]) in kept:           # the better one stays
            lost.append(f"{new[i]['saying']} (the same trick as {rep})")
            page[i]["why"] = f"the same trick as another new script ({new[int(rep[1:])]['saying']})"
            continue
        kept.add(i)
    keep = []
    for mark, i, _r, better in sorted(good, key=lambda g: g[:2], reverse=True):
        if i not in kept or len(keep) >= SCRIPTS_AT_ONCE:
            continue
        done = reword(new[i], better)
        if done:
            cb.log(f"The editor said {done} line(s) of '{new[i]['saying']}' in a more natural way")
        page[i].update(verdict="kept", why="", reworded=done)
        new[i]["score"] = round(mark, 1)  # the editor's marks together: the best script is filmed first
        keep.append(new[i])
    for i, j in enumerate(new):  # (a script the editor gave no mark: thrown away, and said so)
        page.setdefault(i, {"day": day, "order": j["saying"], "verdict": "thrown", "why": "the editor gave it no mark",
                            "lines": script_sheet(i, j).splitlines()[1:]})
    if lost:
        cb.log("New scripts the editor threw away: " + "; ".join(lost))
    for x in page.values():
        if x["verdict"] == "thrown" and x.get("editor"):
            cb.log(f"   the editor on '{x['order']}': {x['editor']}")
    cb.log(f"New scripts: {len(got)} written, {len(new)} fit the stage, {len(keep)} passed the editor"
           + (": " + "; ".join(j["saying"] for j in keep) if keep else ""))
    save_script_log(book, notes + [page[i] for i in sorted(page)])
    if not keep:
        return 0
    try:
        (PROP_DIR / JOKES_FILE).write_text(json.dumps(bank + keep, ensure_ascii=False, indent=1), encoding="utf-8")
        (PROP_DIR / REFILL_FILE).write_text(json.dumps({"day": time.strftime("%Y-%m-%d"), "kept": len(keep)}),
                                            encoding="utf-8")
    except OSError as e:
        cb.log(f"The new scripts could not be saved ({e})")
        return 0
    return len(keep)


# A JOKE THE PICTURES REFUSED IS REMEMBERED (run of 8 Dec 2026: the mango script was set aside by the storyboard
# for a flaw in the script itself. Set-asides were only remembered inside one run, so EVERY later run would have
# tried it first again, about 15 cents each time, until somebody noticed). They are now kept in
# made_props/set_aside.json (the workflow saves that folder): after one refusal the joke goes to the back of the
# queue, after two it is left alone. The record holds a fingerprint of the script or joke text: when that is
# changed (fixed), the joke is free again.
ASIDE_FILE = "set_aside.json"


def _joke_print(theme):
    import hashlib
    theme = str(theme or "")[:69]
    script = ready_script(theme)
    text = json.dumps(script, ensure_ascii=False, sort_keys=True) if script else \
        next((t for t in all_jokes() + CLASSIC_TALES if f"classic: {t[:60]}"[:69] == theme), theme)
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:12]


def aside_book():
    try:
        d = json.loads((PROP_DIR / ASIDE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def aside_times(theme):
    """How often the pictures have refused this joke as it is told now."""
    rec = aside_book().get(str(theme or "")[:69])
    if not isinstance(rec, dict) or rec.get("print") != _joke_print(theme):
        return 0
    return int(rec.get("times") or 0)


def note_aside(story, why, final=False):
    """Write the refusal down (final: never try this joke again as it is, e.g. it repeats an earlier video)."""
    key = str(story.get("theme") or "")[:69]
    if not key.startswith("classic: ") or cb.OFFLINE or cb.DRY_RUN:
        return
    try:
        book = aside_book()
        times = 2 if final else aside_times(key) + 1
        book[key] = {"times": times, "print": _joke_print(key), "last": time.strftime("%Y-%m-%d"),
                     "why": str(why)[:240]}
        PROP_DIR.mkdir(parents=True, exist_ok=True)
        (PROP_DIR / ASIDE_FILE).write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")
        if times >= 2:
            cb.log(f"This joke is left alone from now on (refused {times} times): {key[9:50]}...")
    except Exception as e:  # never lose a run over the notebook
        cb.log(f"Set-aside note not saved ({type(e).__name__}: {e})")


def joke_style():
    """wit: the hand-written clever sketches only (the default since 18 Dec 2026). fool: the order-jokes, as before."""
    return "fool" if (os.getenv("JOKE_STYLE") or STYLE_DEFAULT).strip().lower() in ("fool", "order", "old") else "wit"


def open_jokes(hist):
    """The jokes still to be made, in the order they will be taken."""
    used = {h.get("theme", "") for h in hist}
    if joke_style() == "wit":
        return [t for t in WIT_TALES if f"classic: {t[:60]}" not in used
                and f"classic: {t[:60]}"[:69] not in _SET_ASIDE and aside_times(f"classic: {t[:60]}") < 2]
    tales = [] if (os.getenv("CLASSICS") or "yes").lower() == "no" else \
        [t for t in CLASSIC_TALES if not focus_on() or ("Mahadenamutta" in t and "Andare" not in t)]
    if focus_on():
        tales = tales + all_jokes()
    free = [t for t in tales if f"classic: {t[:60]}" not in used
            and f"classic: {t[:60]}"[:69] not in _SET_ASIDE]
    fails = {t: aside_times(f"classic: {t[:60]}") for t in free}
    # the hand-written list first, then the joke maker's scripts: those of the newest craft before the older
    # ones, the editor's best mark first (with one video a day the best joke must not wait behind the stock)
    rank = {j["text"]: (2 if int(j.get("craft") or 1) < CRAFT else 1, -float(j.get("score") or 0)) for j in joke_bank()}
    return sorted((t for t in free if fails[t] < 2), key=lambda t: (fails[t],) + rank.get(t, (0, 0)))  # (stable)


def classic_tale(hist):
    return next_unused(open_jokes(hist))


# THE MOMENT THE JOKE IS ABOUT (owner, 5 Dec 2026, "use your head": "the story's main joke never comes in the
# video, the video is useless"). The director put the character card on the dizzy line and the head-bang itself
# was only a picture of a fence post. So every joke now carries its KEY PICTURE: it is put on the line where the
# deed happens, whatever the director chose, and the viewer check is asked whether that moment is really SEEN.
# A video where it is not seen is never posted: the bot moves on to the next joke.
#   saying: (card on the deed line or None when the stage acts it, words that find that line, the moment in English)
WASH_KEY = ("@Golaya: proudly tipping a clay pot of white sugar into a big wooden tub of water, the sugar pouring out "
            "and melting, black tea leaves floating on the water")
# (owner, 6 Dec 2026: "him opening the pots and looking is not shown". The first result card, two pots on a table
# with "a few wet tea leaves and a tea cup", was refused by the judge: leaves on the table while he says there are
# none. A pot turned upside down with one drop falling is the one picture of EMPTY a painter can paint.)
WASH_FOUND = ("@Mahadenamutta: holding a brown clay pot upside down above his head and peering up into it, his face "
              "shocked, one single drop of water falling out of the pot")
# When a character card cannot be painted (it must look like our own man), the same moment as a picture of things.
CARD_FALLBACK = {
    WASH_FOUND: "a brown clay pot hanging upside down in the air above a wooden kitchen table, its round open mouth "
                "facing down, one single drop of water falling from it",
}
JOKE_KEYS = {
    "අත අරින්න එපා": ("@Golaya2: being dragged along a village road behind a running white goat, gripping "
                      "the goat's long rope, his feet flying off the ground, grinning proudly",
                      r"ඇදගෙන|ඇදිලා|ඇදුණ|ඇද්ද|ඇදල|පියෑඹ|එල්ලිලා", "Golaya2 dragged along behind the running goat, still holding its rope"),
    "ලිප නිවෙන්න": ("a clay village hearth with a big fire burning a broken wooden stool, a broom and a reed mat "
                    "stuffed into it, sparks flying up",
                    r"පුටු|කොස්ස|පැදුර|ලිපට|දැම්ම|පිච්ච", "the disciples burning the furniture to keep the fire going"),
    "හැම දේම හෝදලා": (WASH_KEY, r"සීනි|තේ කොළ|හේද|සෝද|දියව|දිය වු|පාවෙ",
                      "the disciples washing the sugar and the tea leaves away"),
    "කට වහගෙන": ("a brown cow with a big green cabbage leaf hanging out of its open chewing mouth, standing in a "
                 "village vegetable garden among bitten half eaten cabbages", r"හරක|එළදෙන|ගව|එළවළු|ගෝවා", "the cow eating the vegetable garden"),
    "හිස් අතින් යන්න": ("@Golaya: standing proudly at a wedding gift table holding a plump brown hen under one arm and a "
                        "dried fish in the other", r"කුකුළ|කිකිළ|කරවල|මාළු|තෑගි", "the disciples arriving at the "
                        "wedding with a hen and a dried fish as gifts",
                        {"who": "Golaya", "name": "hen", "what": "a plump brown village hen standing, seen from "
                         "the side", "word": "කුකුළා|කිකිළි", "carry": "hand", "size": "medium"}),
    "කෙටි පාරෙන් එන්න": ("@Golaya: standing soaked and covered in brown mud from head to toe, thorns and leaves "
                         "stuck all over his clothes, grinning proudly", r"ආවා|ආවේ|ආවෝ|පැමිණ|ළඟට ආ",  # the ARRIVAL, not the way
                         "the disciples arriving soaked, muddy and full of thorns"),
    "කුඩේ අරගෙන යන්න": ("@Golaya: walking in heavy rain, soaked to the skin, a closed black umbrella tucked under "
                        "his arm, smiling proudly", r"කුඩ|තෙම|වැස්ස|වහින",
                        "Golaya walking in the rain soaked with the umbrella closed under his arm"),
    "කාවවත් ගෙදරට": ("@Mahadenamutta: sleeping curled up on the front step outside a closed hut door at night, "
                     "his walking stick beside him", r"එළියේ|පඩිය|පඩිපෙළ|නිදා|ඇරිය|දොර",
                     "Mahadenamutta locked out, sleeping on the step outside"),
    "මට නොකියා": ("@Mahadenamutta: lying on a reed mat on a veranda, wide awake with tired red eyes and messy "
                  "hair, unable to sleep", r"නිදා|නින්ද|ඇහැර|ගුරුතුමනි, මම",
                  "a disciple waking Mahadenamutta every few minutes so he never sleeps"),
    "මම එනකම් මෙතනින්": ("@Golaya: sitting on the very same spot in an empty village market at night in the rain, "
                         "wet and sleepy", r"වැස්ස|රෑ|එතනම|පහුවදා|තෙම",
                         "the disciples still waiting on the same spot, wet, the next morning"),
    # (run of 8 Dec 2026: the painter drew bees for "flies" twice and the stage's bee swarm stood in for flies; the
    # judge refused both and the whole story was set aside. No insects in this joke any more.)
    "පොළෙන් ලාභම අඹ": ("a big heap of black rotten squashed mangoes thrown on the ground behind a village market stall",
                       r"අඹ|කුණු|මැස්ස", "the disciples bringing back rotten black mangoes",
                       {"who": "Golaya", "name": "rotten_mangoes", "what": "a round woven cane basket full of "
                        "black rotten mangoes", "word": "අඹ", "carry": "hand", "size": "medium"}),
    "එයාට අතක් දීපන්": ("a smashed clay pot with white rice spilled all over a dusty village road",
                        r"බිඳ|වැටුණ|වැටෙනව|හැලුණ", "Golaya only holding out his hand while Golaya2 falls with the pot"),
    "පරිස්සමෙන් පාර": ("@Golaya: sitting in a deep muddy ditch beside a village road, covered in mud, mud splashed "
                       "high, grinning", r"කාණු|මඩ|වැටුණ", "the disciples leaping across the road and landing in the "
                       "muddy ditch"),
    "මම කරන දේම": (None, r"", "the disciples throwing themselves down when Mahadenamutta trips and falls"),
    "ඔළුව උස්සගෙන": ("@Golaya: sitting on the ground in a heap of mangoes with a bunch of bananas on top of his "
                     "head, his nose pointing proudly up at the sky", r"කෙසෙල්|ගෙඩි|කඩේ|ඔළුව උඩ",
                     "the disciples crashing into the fruit stall and sitting with bananas on their heads"),
}


# The four jokes whose ready scripts were written last stay at the end of the list (they run after the others).
SERIES_JOKES.sort(key=lambda t: any(k in t[:80] for k in ("කාවවත් ගෙදරට", "අතක් දීපන්", "පරිස්සමෙන් පාර",
                                                         "ඔළුව උස්සගෙන")))


_again = next(t for t in SERIES_JOKES if "මම කරන දේම" in t[:40])  # (the told-again "do as I do" is made next:
SERIES_JOKES.remove(_again)                                         # it stands right before the mangoes)
SERIES_JOKES.insert(next(k for k, t in enumerate(SERIES_JOKES) if "ලාභම අඹ" in t[:40]), _again)


# WRITTEN TO BE LAUGHED AT (owner, 13 Dec 2026: "these jokes are plain, like flat jokes. People must laugh. I
# want really funny ones". He is right: in the joke maker's scripts the only joke was the misread order itself,
# played once and told by the narrator; the viewer knew every step as soon as he had heard the order, and every
# video ended on the same line). These two show the craft the joke maker now has to follow: the deed grows in
# three steps, each a new picture; before a step a fool says his reason aloud; Mahadenamutta has a funny word of
# his own for the disaster; and after the proud answer comes THE BUTTON, one more laugh the viewer did not see
# coming. They stand at the end of the list (every other list joke is made), so they are filmed next.
SERIES_JOKES += [
    "'සරම ටිකක් කපන්න!' (cut the sarong a little = shorten it a bit): Mahadenamutta's new sarong is too long for "
    "the wedding. Golaya cuts a little. Golaya2: he told me too, and cuts a little. Then both cut a little, turn "
    "by turn, until a rag the size of a handkerchief is left. Proud answer: 'ඔබතුමා කිව්වේ සරම ටිකක් කපන්න "
    "කියලනේ!' Button: 'how do I go to the wedding now?' / 'as a handkerchief it is exactly right, master!'",
    "'ගෙට හුළං එන්න අරින්න!' (let some air into the house = open the window): they open the window; not enough "
    "air, so they break a wall down and pull the thatch off the roof. He comes home, enjoys the breeze, and at "
    "night it rains on him in his bed. Proud answer: 'ඔබතුමා කිව්වේ ගෙට හුළං එන්න අරින්න කියලනේ!' Button: 'I am "
    "soaked and shivering!' / 'good, master: no need to walk to the well to bathe!'",
]
JOKE_KEYS.update({
    "සරම ටිකක් කපන්න": (None, r"", "Mahadenamutta holding up the tiny rag that is left of his sarong"),
    "හුළං එන්න අරින්න": (None, r"", "Golaya pulling the thatch off the roof of the hut that has one wall broken open"),
})


# Jokes in which Mahadenamutta is AWAY while the deed is done (he bathes, goes out, goes inside).
DEED_WHILE_AWAY = ("ලිප නිවෙන්න", "හැම දේම හෝදලා", "කට වහගෙන")
# Jokes whose deed makes the thing vanish (the sugar melts): on the key line every disciple's hands are empty.
GONE_ON_KEY = ("හැම දේම හෝදලා",)


# THE RESULT, WHEN THE MASTER FINDS OUT (owner, 6 Dec 2026, about the published cow video: "it was as expected; with
# these it would be superb": the master asked who had eaten his garden and no eaten garden was to be seen). A second
# picture card for his first line after the deed. Each text says what IS in the picture, never what is missing:
# the painter drew whole cabbages for "an empty garden with no cabbages left".
JOKE_AFTER = {
    "අත අරින්න එපා": "a frayed end of rope lying in brown mud with a trail of goat hoof prints leading away into "
                     "the distance",
    "ලිප නිවෙන්න": "a heap of grey ash with burnt black chair legs and a charred broom handle in front of a clay "
                   "village hearth",
    "හැම දේම හෝදලා": WASH_FOUND,
    "කට වහගෙන": "a bare garden bed of trampled brown soil with short bitten green stumps and deep cow hoof "
                "prints, a broken stick fence beside it",
    "හිස් අතින් යන්න": "a wedding gift table covered with a white cloth and wrapped presents, a brown hen standing "
                       "on it beside a dried fish",
    "කෙටි පාරෙන් එන්න": "a trail of wet muddy footprints and broken thorn twigs across a clean polished veranda "
                        "floor",
    "කුඩේ අරගෙන යන්න": "a dry rolled up black umbrella lying on a veranda floor beside a big puddle of rain water "
                       "and wet footprints",
}


FINDS_OUT = re.compile(r"හත්වලාමේ|අපොයි|අයියෝ|අම්මෝ|මොකක්ද")


def after_card(story, beats, i):
    """The result card on the line where the master FINDS OUT, after the deed (line i), when it has room. That is
    his first shocked line; a happy line before it ("the kitchen shines! now let us have tea!", 6 Dec 2026) is not
    the discovery, and the empty pots shown there would give it away too early."""
    theme = str(story.get("theme") or "")
    text = next((t for saying, t in JOKE_AFTER.items() if saying in theme[:80]), None) or \
        (bank_joke(theme) or {}).get("after")
    if not text or any(b.get("insert") == text for b in beats):
        return
    his = [k for k in range(i + 1, len(beats)) if beats[k].get("speaker") == "Mahadenamutta"
           and "කිව්වේ" not in beats[k].get("text", "")]
    shock = [k for k in his if beats[k].get("emotion") in ("shocked", "angry", "crying", "sad")
             or FINDS_OUT.search(beats[k].get("text", ""))]
    j = next((k for k in shock or his if k != i + 1), None)  # (never two cards in a row: the key picture was a
    mark = marked_line(story, beats, "found")                 # moment ago)
    if mark is not None and mark > i + 1 and "කිව්වේ" not in beats[mark].get("text", ""):
        j = mark  # the writer's own mark
    if j is None:
        return
    if shock and mark is None and j - 1 > i + 1 and beats[j - 1].get("speaker") == "narrator":
        j -= 1  # the narrator tells what he finds ("he opened the pots and looked in"): the picture of it goes there
    for k in (j - 1, j + 1):
        if i < k < len(beats) and k != i and beats[k].get("insert"):
            beats[k].pop("insert")
    if text.startswith("@"):  # at most two character cards: the key picture and this one
        for b in beats:
            if str(b.get("insert", "")).startswith("@") and b is not beats[i] and b is not beats[j]:
                b.pop("insert")
    beats[j]["insert"] = text
    cb.log(f"Result picture on beat {j} (the master finds out): {text}")


def joke_key(story):
    theme = str(story.get("theme") or "")
    if not theme.startswith("classic: "):
        return None
    for saying, key in JOKE_KEYS.items():
        if saying in theme[:80]:
            return key
    j = bank_joke(theme)
    if j:
        return (j.get("key") or None, j.get("find") or "", j.get("moment") or "")
    return None


def force_key_card(story):
    """The key picture goes on the line where the deed happens (not on the order, not on the proud answer)."""
    key = joke_key(story)
    if not key:
        return story
    card, find, moment = key[:3]
    thing = key[3] if len(key) > 3 else None
    ready = ready_script(story.get("theme"))
    story["key_moment"] = (ready or {}).get("key_moment") or moment
    if not card or ready:
        return story  # (a ready script has its own pictures on its own lines)
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    if any(b.get("insert") == card for b in beats):
        return story
    first_scene = len(story["scenes"][0]["beats"]) if len(story["scenes"]) > 1 else 1
    proud = [i for i, b in enumerate(beats) if "කිව්වේ" in b.get("text", "")]
    end = proud[-1] if proud else len(beats)
    doer = lambda k: beats[k].get("speaker") != "Mahadenamutta"  # the master finds out; he never does the deed
    pool = [i for i in range(first_scene, end) if doer(i) and find and re.search(find, beats[i].get("text", ""))]
    if any(saying in str(story.get("theme") or "")[:80] for saying in DEED_WHILE_AWAY) or \
            (bank_joke(story.get("theme")) or {}).get("away"):
        # the master is away while they do it: a line after he is back ("he opened the sugar pot") tells the
        # discovery, not the deed, even when it names the same thing
        back = next((k for k in range(first_scene, end) if not doer(k)), end)
        pool = [i for i in pool if i < back] or pool
    pool.sort(key=lambda i: (beats[i].get("speaker") != "narrator", -i))  # the narrator tells the deed; the
    # last such line, as the first one is often the set-up ("he gave Golaya2 the goat's rope", 5 Dec 2026)
    mark = marked_line(story, beats, "key")
    if mark is not None and first_scene <= mark < end and doer(mark):
        pool = [mark]  # the writer's own mark beats every guess by words
        cb.log(f"Key line: the writer marked beat {mark}")
    if not pool:
        # No line names the deed with the words we know. The old guess ("the line before the proud answer") put
        # the chair on Golaya's head while the master asked "where is my chair?" (6 Dec 2026). The deed is told
        # before the master finds out: the narrator's last line before his first line after the opening scene.
        found = next((k for k in range(first_scene, end) if not doer(k)), end)
        pool = [k for k in range(first_scene, found) if beats[k].get("speaker") == "narrator"][-1:] \
            or list(range(first_scene, found))[-1:]
    if not pool:
        cb.log("Key picture: no line tells the deed, so no card is forced (the storyboard decides)")
        return story
    i = pool[0]
    for j in (i - 1, i + 1):  # never two cards in a row: the key picture wins
        if 0 <= j < len(beats) and beats[j].get("insert"):
            beats[j].pop("insert")
    if card.startswith("@"):  # at most two character cards
        others = [b for b in beats if str(b.get("insert", "")).startswith("@") and b is not beats[i]]
        for b in others[1:]:
            b.pop("insert")
    beats[i]["insert"] = card
    if any(saying in str(story.get("theme") or "")[:80] for saying in GONE_ON_KEY):
        # the line says the thing is gone, the card shows it going: nobody stands there with a pot full of it (the
        # storyboard judge refused this twice, and each time the repair cost one more paid call)
        sc = next((sc for sc in story["scenes"] if any(b is beats[i] for b in sc["beats"])), None)
        beats[i].pop("prop", None)
        for n in (sc or {}).get("characters") or []:
            if n != "Mahadenamutta":
                beats[i].setdefault("give", {})[n] = "none"
    if i + 1 < len(beats):
        beats[i + 1]["pause"] = True  # a breath after the key picture: a gag needs time to be understood
    cb.log(f"Key picture of the joke on beat {i}: {card}")
    after_card(story, beats, i)
    if thing:
        give_joke_thing(story, beats, i, thing)
    return story


def give_joke_thing(story, beats, i, thing):
    """The joke's own made thing (a chair, a hen...) goes to the right disciple on the line of the deed, so the
    stage shows the same thing as the key picture (6 Dec 2026: the card showed a chair, the stage a door)."""
    name = thing["name"]
    if name not in prop_book() and name not in MADE:  # not painted yet: the joke's own description is the one
        if name in cb.PROPS and name not in MADE_SPECS:  # used (a writer may have asked for his own "chair")
            return
        register_thing(name, {k: thing[k] for k in ("what", "word", "carry", "size")})
    if name in MADE_SPECS and thing.get("word") and MADE_SPECS[name].get("word") != thing["word"]:
        # (7 Dec 2026: the book of made things still had the hen's first word, "කුකුළා"; the writer said "කිකිළි",
        # so nobody was given the hen and the storyboard was refused)
        MADE_SPECS[name] = {**MADE_SPECS[name], "word": thing["word"]}
    sc = next((sc for sc in story["scenes"] if any(b is beats[i] for b in sc["beats"])), None)
    on = (sc or {}).get("characters") or []
    who = thing["who"] if thing["who"] in on else next((n for n in ("Golaya", "Golaya2") if n in on), None)
    if not who:
        return
    said = " ".join(str(x.get("text", "")) for x in (sc or {}).get("beats") or [])
    if not thing_named(name, said):
        # the story as written does not talk about this thing (6 Dec 2026: the writer had turned the hen into a
        # front door; Golaya got the hen anyway and stood there with it while everybody spoke about the door)
        cb.log(f"Thing of the joke not given: the lines of that scene never say '{MADE_SPECS[name].get('word')}'")
        return
    for b in beats:  # the bot hands this thing out itself: the writer's or director's own copy is not needed
        if b.get("prop") == name:
            b.pop("prop")
    beats[i].setdefault("give", {})[who] = name
    k = sc["beats"].index(beats[i])
    if thing.get("line_only") and k + 1 < len(sc["beats"]):
        sc["beats"][k + 1].setdefault("give", {})[who] = "none"
    if not isinstance(story.get("new_props"), dict):
        story["new_props"] = {}
    story["new_props"][name] = MADE_SPECS[name]
    cb.log(f"Thing of the joke: {who} carries '{name}' ({CARRY_WORDS[MADE_SPECS[name]['carry']]}) on beat {i}")


_NOW = {"story": None}


def _advice(qa, moment):
    # ADVICE ONLY. The voices and four minutes of rendering are already paid for when this check runs, and the
    # storyboard has judged the same pictures before a cent was spent. On 6 Dec 2026 this check threw away two
    # finished videos in one run and a third was started. Now the video always goes to the owner as a DRAFT (he
    # publishes or deletes it); what this viewer says is written into the log and the video's .json file.
    if isinstance(qa, dict):
        try:
            clar = int(float(qa.get("clarity", 0)))
        except (TypeError, ValueError):
            clar = 0
        probs = [p for p in (qa.get("problems") or []) if str(p).strip().lower() not in ("", "none")]
        if not drafts_on():  # FB_DRAFTS = no: nobody looks before it is public, so a confusing video is not posted
            if moment and qa.get("key_shown") is False:
                probs.append(f"the key moment is not seen: {moment}")
                clar = min(clar, 4)
            qa["problems"], qa["clarity"] = probs, clar
            return qa
        if moment and qa.get("key_shown") is False:
            probs.append(f"the key moment is not seen: {moment}")
            cb.log(f"Viewer's advice: the KEY MOMENT is not seen ({moment}). Look at this draft before publishing")
        elif moment:
            cb.log(f"Key moment seen in frame {qa.get('key_frame')}: {moment}")
        if clar < 6:
            cb.log(f"Viewer's advice: clarity {clar}/10. The draft is kept for the owner to judge (no second video)")
        qa["problems"], qa["viewer_clarity"], qa["clarity"] = probs, clar, max(6, clar)
    return qa


def key_viewer_check(video, beats):
    """The engine's viewer check, plus one question: is the joke's key moment really SEEN in a picture?"""
    import tempfile, subprocess
    story = _NOW.get("story") or {}
    moment = story.get("key_moment")
    if not moment:
        return _advice(_ENGINE["viewer_check"](video, beats), None)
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
    qa = sharp_vision(f"""You are a first-time viewer scrolling Facebook Reels. These {len(frames)} frames are from one short
cartoon video, in order (one per line). What you hear during each frame:
{chr(10).join(lines)}

1. In one sentence, what is the story?
2. clarity 1-10: does what you SEE in each frame match what you HEAR, and is the story easy to follow?
   (9-10 = crystal clear; below 6 = confusing).
3. funny 1-10: would you laugh or smile?
4. List every frame where the picture and the words don't match or something is confusing.
5. The whole joke is this moment: "{moment}". Look ONLY at the pictures, not the words: is that moment
   really SHOWN in at least one frame (you can see it happening, or its clear result with the person in it)?
   A picture of only the object, or people just standing while the narrator tells it, is NOT shown.
   "key_shown": true or false, and "key_frame": the frame number that shows it (0 if none).
Return ONLY JSON: {{"story": "...", "clarity": 0, "funny": 0, "problems": ["frame N: ..."], "key_shown": false,
"key_frame": 0}}""", frames, "Viewer judge", free=drafts_on())
    return _advice(qa, moment)


_SET_ASIDE = set()
_ENGINE = {}


def drafts_on():
    """FB_DRAFTS (owner, 5 Dec 2026: "keep each post as a draft on Facebook; I look and publish or delete it").
    Empty or yes = the reel goes to the Page as a DRAFT; no = published straight away."""
    return (os.getenv("FB_DRAFTS") or "yes").strip().lower() not in ("no", "0", "off", "false")


def _fb_ok(r, step):
    """Facebook's own reason in the log (a bare "403 Forbidden" says nothing). Its error text has no token in it."""
    if r.ok:
        return
    try:
        err = r.json().get("error") or {}
        why = f"code {err.get('code')}/{err.get('error_subcode')}: {err.get('message')}"
    except Exception:
        why = r.text[:300]
    cb.log(f"Facebook refused step {step} (HTTP {r.status_code}) {why}")
    r.raise_for_status()


def publish_reel(video_path, description):
    """The engine's reel upload, but finished as a DRAFT when drafts are on (the Reels API takes video_state
    DRAFT, PUBLISHED or SCHEDULED). The story still goes into the history, so the joke is not made twice."""
    if not drafts_on():
        return _ENGINE["publish_reel"](video_path, description)
    if not (cb.FB_PAGE_ID and cb.FB_TOKEN):
        raise RuntimeError("FB_PAGE_ID / FB_PAGE_TOKEN missing")
    base = f"https://graph.facebook.com/{cb.GRAPH_VERSION}/{cb.FB_PAGE_ID}/video_reels"
    r = requests.post(base, data={"upload_phase": "start", "access_token": cb.FB_TOKEN}, timeout=60)
    _fb_ok(r, "1 start the upload")
    video_id, upload_url = r.json()["video_id"], r.json()["upload_url"]
    with open(video_path, "rb") as f:
        r = requests.post(upload_url, data=f, timeout=900, headers={
            "Authorization": f"OAuth {cb.FB_TOKEN}", "offset": "0",
            "file_size": str(os.path.getsize(video_path))})
    _fb_ok(r, "2 send the video")
    r = requests.post(base, timeout=60, data={
        "upload_phase": "finish", "video_id": video_id, "video_state": "DRAFT",
        "description": description, "access_token": cb.FB_TOKEN})
    _fb_ok(r, "3 save it as a draft")
    cb.log(f"Saved on Facebook as a DRAFT (video id {video_id}): look at it and publish or delete it")
    return video_id


def notify(msg):
    if drafts_on():
        msg = msg.replace("✅ Published:", "📝 Draft ready on Facebook (publish or delete):")
    return _ENGINE["notify"](msg)


def owner_idea(hist):
    """The owner's own joke ideas (ideas.txt in the repo, one per line) go first, one per folk slot, each once."""
    try:
        lines = IDEAS_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    used = {h.get("theme", "") for h in hist}
    lines = [ln.strip() for ln in lines]
    return next_unused([ln for ln in lines if ln and not ln.startswith("#") and f"owner idea: {ln}" not in used])


def star_of(theme):
    """The fixed character a topic names ("Andare at a wedding" -> Andare): he must lead that story."""
    for name in ("Mahadenamutta", "Andare", "Kamala", "Sunil", "Raja"):
        if name.lower() in (theme or "").lower():
            return name
    return None


_FB_CHECKED = [False]


def cap_reached(r):
    """True when Google refuses a PAID call because the month's spend cap is used up."""
    try:
        return r.status_code == 429 and "spend" in r.text.lower() and "cap" in r.text.lower()
    except Exception:
        return False


def _cap_stop():
    """Google's monthly spend cap is used up (owner's screen, 7 Dec 2026: $8.11 of $10 on the 7th). On 5 Dec the
    bot went on with the free models and Microsoft voices and made a weak video; with nobody watching that would
    be posted. Now the run ends: nothing is made, the failed run sends the owner GitHub's e-mail. CAP_REACHED =
    free brings the old behaviour back."""
    if (os.getenv("CAP_REACHED") or "stop").strip().lower() in ("free", "go", "continue"):
        return
    msg = ("Google's monthly spend cap is reached: no video is made (the free models make weak ones). Raise the "
           "cap in Google AI Studio (Spend), or wait for the 1st of the month.")
    cb.log(msg)
    try:
        cb.notify(f"❌ {msg}")
    finally:
        sys.exit(1)


def _fb_stop(msg):
    """Ends the WHOLE run (the story loop catches ordinary errors as "Draft 1 failed" and then went on writing
    with the paid key: owner's log, 5 Dec 2026)."""
    cb.notify(f"❌ {msg}")
    sys.exit(1)


def check_facebook_token():
    """Before any money is spent (owner's run, 5 Dec 2026: two videos made, then "403 Forbidden"): is the Page
    token really the token of THIS Page? A Page token answers /me with the Page itself."""
    if _FB_CHECKED[0] or cb.OFFLINE or cb.DRY_RUN:
        return
    _FB_CHECKED[0] = True
    if not (cb.FB_PAGE_ID and cb.FB_TOKEN):
        _fb_stop("FB_PAGE_ID / FB_PAGE_TOKEN missing in GitHub Secrets. No video made, nothing spent.")
    try:
        r = requests.get(f"https://graph.facebook.com/{cb.GRAPH_VERSION}/me",
                         params={"fields": "id,name", "access_token": cb.FB_TOKEN}, timeout=30)
        me = r.json()
    except Exception as e:
        cb.log(f"Facebook token check could not run ({e}): carrying on")
        return
    if not r.ok:
        err = me.get("error") or {}
        _fb_stop(f"FB_PAGE_TOKEN does not work (code {err.get('code')}/{err.get('error_subcode')}: "
                 f"{err.get('message')}). No video made, nothing spent.")
    same = str(me.get("id")) == str(cb.FB_PAGE_ID).strip()
    cb.log(f"Facebook token belongs to: '{me.get('name')}' | same as FB_PAGE_ID: {'yes' if same else 'NO'}")
    if not same:
        _fb_stop(f"FB_PAGE_TOKEN is the token of '{me.get('name')}', not of the Page in FB_PAGE_ID "
                 f"(it must be the Hapan Katha PAGE token). No video made, nothing spent.")


# READY SCRIPTS (owner, 6 Dec 2026, after three tellings of the washing joke; his first question on this page was
# "why can these not be made exactly that way?"). A joke whose lines the owner has shaped himself is not written
# by the AI again: its lines, acting and pictures stand here word for word and the bot only paints, voices and
# draws it. No writing call, no review, no director call: cheaper, and the video says what was agreed in the chat.
# The storyboard is still judged (a painter can fail). READY_SCRIPTS = off sends these jokes to the AI writer again.
def _line(speaker, text, shot, focus, emotion, action, **more):
    return {"speaker": speaker, "text": text, "shot": shot, "focus": focus, "emotion": emotion, "action": action,
            "event": "none", "pause": False, **more}


READY = {
    "හැම දේම හෝදලා": {
        "title": "හැම දේම හෝදලා තියන්න!",
        "hook": "සීනි මුට්ටියත් හේදුවා!",
        "hook_options": [],
        "highlights": ["හෝදලා", "සීනි", "දියවුණා", "තේ", "හත්වලාමේ"],
        "post_title": "කුස්සියේ හැම දේම හෝදන්න කිව්වාම ගෝලයෝ කරපු වැඩේ! 😂🍵",
        "caption": "ගුරුතුමාට තේ එකක් බොන්න හිතුණාම තමයි වැඩේ දැනගත්තේ. ඔයාගේ ගෙදරත් කියපු දේ අකුරටම කරන "
                   "කෙනෙක් ඉන්නවද? 😂",
        "new_props": [{"name": "sugar_pot", "what": "a round brown clay pot heaped full of white sugar",
                       "word": "සීනි", "carry": "hand", "size": "medium"}],
        "cast": {"Mahadenamutta": {}, "Golaya": {}, "Golaya2": {}},
        "scenes": [
            {"place": "old village kitchen", "light": "day", "characters": ["Mahadenamutta", "Golaya", "Golaya2"],
             "beats": [
                 _line("Mahadenamutta", "ගෝලයෝ, උත්සවේට කලින් කුස්සියේ හැම දේම හෝදලා තියන්න!", "medium",
                       "Mahadenamutta", "smug", "point", reactions={"Golaya": "happy", "Golaya2": "happy"}),
                 _line("Golaya", "හරි ගුරුතුමනි! අපි හැම දේම හෝදලා තියන්නම්!", "full", "Golaya", "happy",
                       "celebrate", together=["Golaya2"], reactions={"Mahadenamutta": "smug", "Golaya2": "happy"}),
             ]},
            {"place": "old village kitchen", "light": "day", "characters": ["Golaya2", "Golaya"],
             "beats": [
                 _line("narrator", "ගුරුතුමා එළියට ගියාම දෙන්නා වළං, හැඳි ඔක්කොම හේදුවා.", "full", "Golaya",
                       "happy", "idle", reactions={"Golaya2": "happy"},
                       insert="shining clean clay pots and wooden spoons on a kitchen shelf"),
                 _line("Golaya2", "දැන් සීනි මුට්ටියයි තේ කොළ මුට්ටියයි හෝදමු!", "medium", "Golaya2", "smug",
                       "idle", event="lightbulb", prop="sugar_pot", reactions={"Golaya": "happy"}),
                 _line("narrator", "මුට්ටි හෝදද්දී සීනි දියවුණා, තේ කොළ වතුරේ පාවෙලා ගියා!", "full", "Golaya",
                       "happy", "idle", insert=WASH_KEY, give={"Golaya": "none", "Golaya2": "none"},
                       reactions={"Golaya2": "smug"}),
             ]},
            {"place": "old village kitchen", "light": "golden",
             "characters": ["Mahadenamutta", "Golaya", "Golaya2"],
             "beats": [
                 _line("Mahadenamutta", "ෂා! කුස්සිය දිලිසෙනවා! හපන් ළමයි!", "full", "Mahadenamutta", "happy",
                       "point", event="sparkles", pause=True, label="හවස",
                       reactions={"Golaya": "happy", "Golaya2": "happy"}),
                 _line("Mahadenamutta", "එහෙනම් අපි තේ එකක් බොමුද?", "medium", "Mahadenamutta", "happy", "idle",
                       reactions={"Golaya": "happy", "Golaya2": "happy"}),
                 _line("narrator", "ගුරුතුමා සීනි මුට්ටියයි තේ කොළ මුට්ටියයි ඇරලා බැලුවා.", "full",
                       "Mahadenamutta", "neutral", "idle", insert=WASH_FOUND,
                       reactions={"Golaya": "smug", "Golaya2": "smug"}),
                 _line("Mahadenamutta", "හත්වලාමේ! සීනිත් නෑ! තේ කොළත් නෑ!", "medium", "Mahadenamutta",
                       "shocked", "tremble", pause=True, reactions={"Golaya": "smug", "Golaya2": "smug"}),
                 _line("Golaya", "ඔබතුමා කිව්වේ හැම දේම හෝදලා තියන්න කියලනේ!", "closeup", "Golaya", "smug",
                       "shrug", pause=True, reactions={"Mahadenamutta": "shocked", "Golaya2": "smug"}),
             ]},
        ],
    },
}
# (7 Dec 2026, after the hen story was refused by the storyboard and the short-way video showed its key picture
# on the wrong line: the six jokes of the list that our stage can really act out are written out too. Their
# pictures sit on fixed lines, their things are in the right hands, and a run costs one paid call instead of
# three to five. The four other jokes of the list are still told by the AI writer, after these.)
_M, _G, _G2 = "Mahadenamutta", "Golaya", "Golaya2"
_ALL = [_M, _G, _G2]
WATER_PITCHER = "a round brown clay water pitcher and a brimming metal cup resting on a small wooden table on a bright veranda"
EMPTY_ROAD = "a wide empty dusty village road stretching far to the left and to the right between coconut trees"
MANGO_BASKET = "a round woven cane basket seen from above, full of black rotten squashed mangoes oozing dark juice"
# (no walking stick on the steps any more: the painter drew two, the checker refused them, 8 Dec 2026)
MANOR_STEPS = "wide grey stone steps leading up to the open front door of a big white manor house with a red tiled roof"
NO_SLEEP = ("@Mahadenamutta: slumped in a wooden armchair on a veranda, wide awake with tired red eyes and messy "
            "hair, unable to sleep")
_PROUD = dict(shot="closeup", focus=_G, emotion="smug", action="shrug", pause=True,
              reactions={_M: "shocked", _G2: "smug"})
READY.update({
    "හිස් අතින් යන්න": {
        "title": "හිස් අතින් යන්න එපා!",
        "hook": "මඟුල් ගෙදරට කුකුළෙක්!",
        "hook_options": [],
        "highlights": ["හිස්", "කරවල", "කුකුළා", "තෑගි", "හත්වලාමේ"],
        "post_title": "මඟුල් ගෙදරට හිස් අතින් යන්න එපා කිව්වාම ගෝලයෝ ගෙනාපු තෑගි! 😂🐔",
        "caption": "ගුරුතුමා කිව්වේ හිස් අතින් යන්න එපා කියලා විතරයි. ඔයා මඟුල් ගෙදරකදී දැකපු අමුතුම තෑග්ග "
                   "මොකක්ද? 😂",
        "new_props": [{"name": "hen", "what": "a plump brown village hen standing, seen from the side",
                       "word": "කුකුළා", "carry": "hand", "size": "medium"}],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, මඟුල් ගෙදරට හිස් අතින් යන්න එපා!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! හිස් අතින් යන්නෙම නෑ!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
            ]},
            {"place": "old village kitchen", "light": "day", "characters": [_G2, _G], "beats": [
                _line("narrator", "ගුරුතුමා ගියාට පස්සේ දෙන්නා අතට ගන්න දෙයක් හෙව්වා.", "full", _G2, "neutral",
                      "idle", reactions={_G: "neutral"}),
                _line(_G2, "මට කුස්සියෙන් කරවල කෑල්ලක් හම්බුණා!", "medium", _G2, "smug", "idle",
                      event="lightbulb", prop="fish", reactions={_G: "happy"}),
                _line(_G, "මම මිදුලේ හිටපු කුකුළා අල්ලගත්තා!", "medium", _G, "happy", "idle", prop="hen",
                      reactions={_G2: "happy"}),
            ]},
            {"place": "rich man's manor yard (walauwa)", "light": "day", "characters": _ALL, "beats": [
                _line("narrator", "දෙන්නා කරවලයි කුකුළයි අරන් මඟුල් ගෙදරට ආවා.", "full", _G, "happy", "idle",
                      prop="hen", insert=JOKE_KEYS["හිස් අතින් යන්න"][0],
                      reactions={_G2: "happy", _M: "happy"}),  # (a made thing is put down at every new scene:
                # he is given the hen again here; the kit's fish stays in Golaya2's hand, the scene names it)
                _line(_M, "ෂා! මගේ ගෝලයෝ වෙලාවටම ඇවිත්!", "medium", _M, "happy", "point", pause=True,
                      reactions={_G: "happy", _G2: "happy"}),
                _line("narrator", "දෙන්නා ඒ දෙකම තෑගි මේසේ උඩින් තිබ්බා.", "full", _G, "happy", "idle",
                      insert=JOKE_AFTER["හිස් අතින් යන්න"], give={_G: "none", _G2: "none"},
                      reactions={_G2: "happy", _M: "shocked"}),
                _line(_M, "හත්වලාමේ! මඟුල් තෑග්ගට කරවලයි කුකුළයිද?", "medium", _M, "shocked", "tremble",
                      event="question_marks", pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ හිස් අතින් යන්න එපා කියලනේ!", **_PROUD),
            ]},
        ],
    },
    "කුඩේ අරගෙන යන්න": {
        "title": "කුඩේ අරගෙන යන්න!",
        "hook": "කුඩේ තිබිලත් තෙමුණා!",
        "hook_options": [],
        "highlights": ["කුඩේ", "වැස්සක්", "තෙමි", "වේලිලා", "හත්වලාමේ"],
        "post_title": "වහින්න වගේ, කුඩේ අරගෙන යන්න කිව්වාම ගෝලයා කරපු වැඩේ! 😂☔",
        "caption": "කුඩේ නම් බිංදුවක්වත් තෙමුණේ නෑ! ඔයාගේ ගෙදරත් කියපු දේ විතරක්ම කරන කෙනෙක් ඉන්නවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": [_M, _G], "beats": [
                _line(_M, "ගෝලයා, වහින්න වගේ. කඩේට යද්දී කුඩේ අරගෙන යන්න!", "medium", _M, "smug", "point",
                      reactions={_G: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! කුඩේ අරගෙනම යන්නම්!", "full", _G, "happy", "idle",
                      prop="closed_umbrella", reactions={_M: "smug"}),
            ]},
            {"place": "old village road", "light": "day", "characters": [_G], "beats": [
                _line("narrator", "ටිකක් දුර යද්දී ලොකු වැස්සක් කඩාගෙන ආවා.", "full", _G, "shocked", "tremble",
                      event="rain"),  # (the kit's umbrella stays in his hand: every scene names it)
                _line(_G, "අම්මෝ වැස්ස! ගුරුතුමාගේ කුඩේ තෙමෙන්න දෙන්න බෑ!", "medium", _G, "nervous", "tremble",
                      event="rain"),
                _line("narrator", "ගෝලයා කුඩේ කිහිල්ලේ ගහගෙන තෙමි තෙමීම ආවා.", "full", _G, "smug", "walk",
                      event="rain", insert=JOKE_KEYS["කුඩේ අරගෙන යන්න"][0]),
            ]},
            {"place": "Mahadenamutta's veranda", "light": "golden", "characters": [_M, _G], "beats": [
                _line(_M, "ආ, ගෝලයා ආවද? කුඩේ තිබුණ නිසා තෙමුණේ නෑ නේද?", "medium", _M, "happy", "point",
                      pause=True, label="හවස", reactions={_G: "smug"}),
                _line("narrator", "ගෝලයා හොඳටම තෙමිලා. කුඩේ විතරක් වේලිලා!", "full", _G, "smug", "tremble",
                      insert=JOKE_AFTER["කුඩේ අරගෙන යන්න"], give={_G: "none"}, reactions={_M: "shocked"}),
                # (the picture shows the dry umbrella lying on the floor: from here his hands are empty)
                _line(_M, "හත්වලාමේ! කුඩේ අතේ තියාගෙන තෙමුණේ ඇයි?", "medium", _M, "shocked", "tremble",
                      event="question_marks", pause=True, reactions={_G: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ කුඩේ අරගෙන යන්න කියල විතරයිනේ!", shot="closeup", focus=_G,
                      emotion="smug", action="shrug", pause=True, reactions={_M: "shocked"}),
            ]},
        ],
    },
    "මම එනකම් මෙතනින්": {
        "title": "මම එනකම් මෙතනින් යන්න එපා!",
        "hook": "පහුවදා උදෙත් එතනමයි!",
        "hook_options": [],
        "highlights": ["එනකම්", "හෙල්ලෙන්නේ", "රෑ", "වැස්සත්", "හත්වලාමේ"],
        "post_title": "මම එනකම් මෙතනින් යන්න එපා කියලා ගුරුතුමාට අමතක වුණාම! 😂🌧️",
        "caption": "ගුරුතුමා ආවේ පහුවදා උදේ! ඔයාව කවුරුහරි මෙහෙම බලන් ඉන්න තියලා අමතක කරලා තියෙනවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "village market", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, මම එනකම් මෙතනින් යන්න එපා!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! අඩියක්වත් හෙල්ලෙන්නේ නෑ!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
            ]},
            {"place": "village market", "light": "golden", "characters": [_G, _G2], "beats": [
                _line("narrator", "හවස් වුණා. පොළ වැහුවා. ගුරුතුමාට දෙන්නව අමතක වුණා.", "full", _G, "neutral",
                      "idle", label="හවස", reactions={_G2: "neutral"},
                      insert="an empty village market at sunset, every stall closed and covered with cloth"),
                _line(_G2, "ගුරුතුමා තාම නෑ. ඒත් අපි හෙල්ලෙන්නේ නෑ!", "medium", _G2, "smug", "idle",
                      reactions={_G: "smug"}),
                # (a story has at most three scenes: the night is these two lines' own light)
                _line("narrator", "රෑ වුණා. වැස්සත් ආවා. දෙන්නා එතනම හිටියා.", "full", _G, "nervous", "tremble",
                      light="night", label="රෑ", together=[_G2], insert=JOKE_KEYS["මම එනකම් මෙතනින්"][0],
                      reactions={_G2: "nervous"}),
                _line(_G, "සීතලයි! ඒත් ගුරුතුමා එනකම් යන්න බෑ!", "medium", _G, "nervous", "tremble",
                      light="night", event="rain", pause=True, reactions={_G2: "nervous"}),
            ]},
            {"place": "village market", "light": "day", "characters": _ALL, "beats": [
                _line("narrator", "පහුවදා උදේ ගුරුතුමා එළවළු ගන්න පොළට ආවා.", "full", _M, "happy", "arrive",
                      label="පහුවදා උදේ", reactions={_G: "nervous", _G2: "nervous"}),
                _line(_M, "හත්වලාමේ! ඔයාලා තාම මෙතනද?", "medium", _M, "shocked", "tremble",
                      event="question_marks", pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ එනකම් මෙතනින් යන්න එපා කියලනේ!", **_PROUD),
            ]},
        ],
    },
    "ලාභම අඹ": {
        "title": "ලාභම අඹ ටික ගේන්න!",
        "hook": "ලාභම අඹ ගෙනාවා!",
        "hook_options": [],
        "highlights": ["ලාභම", "අඹ", "කුණු", "නොමිලේ", "හත්වලාමේ"],
        "post_title": "පොළෙන් ලාභම අඹ ටික ගේන්න කිව්වාම ගෝලයෝ ගෙනාපු අඹ! 😂🥭",
        "caption": "ලාභම ඒවා කිව්වාම ඉතින් මේවා තමයි! ඔයා ලාභෙට අරන් පස්සේ පසුතැවුණු දෙයක් තියෙනවද? 😂",
        "new_props": [{"name": "rotten_mangoes", "what": "a round woven cane basket full of black rotten mangoes",
                       "word": "අඹ", "carry": "hand", "size": "medium"}],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, පොළෙන් ලාභම අඹ ටික ගේන්න!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! ලාභම ඒවාම ගේන්නම්!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
            ]},
            {"place": "village market", "light": "day", "characters": [_G2, _G], "beats": [
                _line(_G2, "මේ රන්වන් අඹ ලස්සනයි. ඒත් ගණන් වැඩියි!", "medium", _G2, "sad", "idle",
                      reactions={_G: "sad"},
                      insert="a village market stall with a neat pile of fresh golden ripe mangoes"),
                _line(_G, "තැලුණු අඹ නම් ලාභයි. ඒත් තව ලාභ ඒවා හොයමු!", "medium", _G, "smug", "point",
                      reactions={_G2: "happy"}),
                _line("narrator", "අන්තිමට පොළ කෙළවරේ විසි කරපු කුණු අඹ ගොඩක් හම්බුණා.", "full", _G, "happy",
                      "celebrate", together=[_G2], insert=JOKE_KEYS["පොළෙන් ලාභම අඹ"][0], reactions={_G2: "happy"}),
                _line(_G, "මේවා නොමිලේ! ලාභම අඹ මේවා තමයි!", "medium", _G, "happy", "idle", pause=True,
                      prop="rotten_mangoes", reactions={_G2: "happy"}),
            ]},
            {"place": "Mahadenamutta's veranda", "light": "golden", "characters": _ALL, "beats": [
                _line(_M, "ෂා! අඹ ගෙනාවද? දැන්ම එකක් කමු!", "medium", _M, "happy", "point", label="හවස",
                      give={_G: "rotten_mangoes"}, reactions={_G: "happy", _G2: "happy"}),
                _line("narrator", "ගුරුතුමා කූඩේ ඇතුළ බැලුවා. ඔක්කොම කළු පාට කුණු අඹ!", "full", _M, "shocked",
                      "tremble", insert=MANGO_BASKET, reactions={_G: "happy", _G2: "happy"}),
                _line(_M, "හත්වලාමේ! මේ අඹ ඔක්කොම කුණු වෙලානේ!", "medium", _M, "shocked", "tremble",
                      pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ ලාභම අඹ ගේන්න කියලනේ!", **_PROUD),
            ]},
        ],
    },
    "මම කරන දේම": {
        "title": "මම කරන දේම කරපන්!",
        "hook": "ගුරුතුමා වැටුණා, ගෝලයොත් වැටුණා!",
        "hook_options": [],
        "highlights": ["කරන", "දේම", "වැටුණා", "මෝඩයෝ", "හත්වලාමේ"],
        "post_title": "මම කරන දේම කරපන් කිව්වාම ගුරුතුමාට වෙච්ච දේ! 😂",
        "caption": "ගුරුතුමා වැටුණත් ගෝලයෝ කිව්ව දේ අකුරටම කළා! ඔයාව හැම දේකදීම කොපි කරන කෙනෙක් ඉන්නවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "rich man's manor yard (walauwa)", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, මේ ලොකු ගෙදරදී මම කරන දේම කරපන්!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! ඔබතුමා කරන දේම කරන්නම්!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
                _line("narrator", "ලොකු ගෙදර පඩිපෙළ ළඟදී ගුරුතුමාගේ කකුල පැටලිලා බිම වැටුණා.", "full", _M,
                      "shocked", "fall", insert=MANOR_STEPS, reactions={_G: "shocked", _G2: "shocked"}),
                _line("narrator", "ඒක දැක්ක ගෝලයෝ දෙන්නත් දඩාස් ගාලා බිම වැටුණා!", "full", _G, "happy", "fall",
                      together=[_G2], pause=True, reactions={_G2: "happy", _M: "shocked"}),
                _line(_M, "අම්මෝ මගේ ඉණ!", "medium", _M, "crying", "dizzy",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G2, "අම්මෝ මගේ ඉණ!", "medium", _G2, "smug", "dizzy",
                      reactions={_G: "smug", _M: "shocked"}),
                _line(_M, "මෝඩයෝ! දැන්ම නැගිටපල්ලා!", "medium", _M, "angry", "point",
                      reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "මෝඩයෝ! දැන්ම නැගිටපල්ලා!", "medium", _G, "smug", "point", pause=True,
                      reactions={_G2: "smug", _M: "shocked"}),
                _line(_M, "හත්වලාමේ! මටම විහිළු කරනවද?", "medium", _M, "shocked", "tremble",
                      event="question_marks", reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ මම කරන දේම කරපන් කියලනේ!", **_PROUD),
            ]},
        ],
    },
    "මට නොකියා": {
        "title": "මට නොකියා කොහේවත් යන්න එපා!",
        "hook": "ගුරුතුමාට නින්දක් නෑ!",
        "hook_options": [],
        "highlights": ["නොකියා", "ගුරුතුමනි", "වතුර", "ආපහු", "හත්වලාමේ"],
        "post_title": "මට නොකියා කොහේවත් යන්න එපා කියලා ගුරුතුමා නිදාගන්න හැදුවාම! 😂😴",
        "caption": "කියන්නේ නැතුව ගියේ නම් නෑ! ඔයා නිදාගන්න හදද්දීම ඇහැරවන කෙනෙක් ගෙදර ඉන්නවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, මට නොකියා කොහේවත් යන්න එපා!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! නොකියා අඩියක්වත් යන්නේ නෑ!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
                _line("narrator", "ගුරුතුමා දවල් නින්දට පුටුවේ හාන්සි වුණා.", "full", _M, "happy", "sit",
                      event="zzz", label="දවල් නින්ද", reactions={_G: "happy", _G2: "happy"}),  # (our stage can
                # seat him on a chair, not lay him on a mat: the words say what is seen)
                _line(_G, "ගුරුතුමනි! ගුරුතුමනි! මම වතුර බොන්න යනවා!", "medium", _G, "happy", "point",
                      insert=WATER_PITCHER, reactions={_M: "shocked", _G2: "happy"}),  # (the judge added this
                # picture in the run of 7 Dec; the published video has it)
                _line(_M, "හා හා, ගිහින් වරෙන්!", "medium", _M, "sad", "idle", event="zzz",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G2, "ගුරුතුමනි! මම මිදුල අතුගාන්න යනවා!", "full", _G2, "happy", "idle", prop="broom",
                      reactions={_M: "shocked", _G: "happy"}),  # (full: the long broom is seen whole)
                _line(_G, "ගුරුතුමනි! මම වතුර බීලා ආපහු ආවා!", "medium", _G, "happy", "celebrate", pause=True,
                      reactions={_M: "crying", _G2: "happy"}),
                _line("narrator", "හවස් වෙනකම්ම ගුරුතුමාට ඇහැ පියාගන්න බැරි වුණා.", "full", _M, "crying", "dizzy",
                      insert=NO_SLEEP, reactions={_G: "happy", _G2: "happy"}),
                _line(_M, "හත්වලාමේ! මට නිදාගන්න දෙන්නේ නැත්තේ ඇයි?", "medium", _M, "crying", "tremble",
                      pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ නොකියා කොහේවත් යන්න එපා කියලනේ!", **_PROUD),
            ]},
        ],
    },
})
# (7 Dec 2026, evening: the owner published the first of the six, "don't go anywhere without telling me": "super".
# The last four jokes of the list are written out the same way, so no joke of the list is left to guesswork.)
DOOR_SHUT = "a shut wooden door of a mud hut at night, warm lamp light shining through the crack under it"
DOOR_ASLEEP = ("@Mahadenamutta: asleep sitting in a wooden armchair on a dark veranda at night, his chin dropped on "
               "his chest, a shut wooden door behind him")
NOSE_UP = "@Golaya2: marching proudly with his nose pointing straight up at the sky and his eyes on the clouds"
READY.update({
    "කාවවත් ගෙදරට": {
        "title": "කාවවත් ගෙදරට ගන්න එපා!",
        "key_moment": "Mahadenamutta locked out of his own house at night, asleep outside the shut door",
        "hook": "ගුරුතුමාවත් ගත්තේ නෑ!",
        "hook_options": [],
        "highlights": ["කාවවත්", "දොර", "බෑ", "නිදාගත්තා", "හත්වලාමේ"],
        "post_title": "කාවවත් ගෙදරට ගන්න එපා කියලා ගිය ගුරුතුමා රෑ ගෙදර ආවාම! 😂🚪",
        "caption": "කාවවත් කිව්වාම ඉතින් ගුරුතුමත් ඒකට අයිතියි! ඔයාටත් කවදාහරි ගෙදරින් එළියේ ඉන්න වෙලා තියෙනවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, මම එනකම් කාවවත් ගෙදරට ගන්න එපා!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! කාවවත්ම ගන්නේ නෑ!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
            ]},
            {"place": "Mahadenamutta's veranda", "light": "night", "characters": [_M], "beats": [
                _line("narrator", "රෑ වෙලා ගුරුතුමා මහන්සියෙන් ගෙදර ආවා.", "full", _M, "sad", "arrive", label="රෑ"),
                _line(_M, "ගෝලයෝ, දොර අරින්න! මම ගුරුතුමා!", "medium", _M, "neutral", "point"),
                _line("narrator", "ඇතුළෙන් ගෝලයෝ කෑගැහුවා: කාවවත් ගන්න බෑ!", "full", _M, "shocked", "tremble",
                      insert=DOOR_SHUT),
                _line(_M, "මෝඩයෝ! මේ මම! ඔයාලගේ ගුරුතුමා!", "medium", _M, "angry", "point", pause=True),
                _line("narrator", "ඒත් දොර ඇරියේ නෑ. ගුරුතුමා එළියේ පුටුවෙම නිදාගත්තා.", "full", _M, "sad", "sit",
                      insert=DOOR_ASLEEP),  # (our stage seats him on a chair: the words say so. No "zzz": a
                # picture card hides the signs drawn above a head)
            ]},
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "හත්වලාමේ! මාව රෑ එළියේ තිබ්බේ ඇයි?", "medium", _M, "angry", "tremble",
                      label="පහුවදා උදේ", pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ කාවවත් ගෙදරට ගන්න එපා කියලනේ!", **_PROUD),
            ]},
        ],
    },
    "අතක් දීපන්": {
        "title": "එයාට අතක් දීපන්!",
        "hook": "අත දුන්නා, මුට්ටිය බිඳුණා!",
        "hook_options": [],
        "highlights": ["අතක්", "අත", "මුට්ටිය", "වැටුණා", "හත්වලාමේ"],
        "post_title": "එයාට අතක් දීපන් කිව්වාම ගෝලයා දුන්න අත! 😂🤝",
        "caption": "අතක් දෙන්න කිව්වාම ඉතින් අතක්ම දුන්නා! ඔයාට උදව්වක් ඉල්ලුවාම මෙහෙම උදව් කරපු කෙනෙක් ඉන්නවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "old village road", "light": "day", "characters": [_M, _G, _G2], "beats": [
                _line("narrator", "ගෝලයෙක් බර බත් මුට්ටියක් උස්සගෙන වැනි වැනී ආවා.", "full", _G2, "nervous",
                      "tremble", prop="clay_pot", reactions={_M: "neutral", _G: "happy"}),
                _line(_M, "ගෝලයා, ඉක්මනට එයාට අතක් දීපන්!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "nervous"}),
                _line(_G, "හරි ගුරුතුමනි! මෙන්න මගේ අත!", "medium", _G, "happy", "point",
                      reactions={_G2: "nervous", _M: "neutral"}),
                _line("narrator", "එයා අත දික් කරගෙන එතනම හිටගෙන හිටියා.", "full", _G, "smug", "point",
                      reactions={_G2: "nervous", _M: "shocked"}),
                _line(_G2, "අයියෝ! මුට්ටිය බරයි! මාව වැටෙනවා!", "medium", _G2, "nervous", "tremble",
                      reactions={_G: "smug", _M: "shocked"}),
                _line(_M, "ඉක්මනට! අත දීපන්! අත දීපන්!", "medium", _M, "nervous", "point",
                      reactions={_G: "happy", _G2: "nervous"}),
                _line(_G, "එහෙනම් මෙන්න අත් දෙකම!", "medium", _G, "happy", "celebrate", pause=True,
                      reactions={_G2: "nervous", _M: "shocked"}),
                _line("narrator", "මුට්ටිය උස්සගෙන හිටපු ගෝලයා දඩාස් ගාලා බිම වැටුණා!", "full", _G2, "crying",
                      "fall", insert=JOKE_KEYS["එයාට අතක් දීපන්"][0], give={_G2: "none"},
                      reactions={_G: "happy", _M: "shocked"}),
                _line(_M, "හත්වලාමේ! බත් මුට්ටියම බිඳුණා!", "medium", _M, "shocked", "tremble", pause=True,
                      reactions={_G: "smug", _G2: "crying"}),
                _line(_G, "ඔබතුමා කිව්වේ එයාට අතක් දීපන් කියලනේ!", **_PROUD),
            ]},
        ],
    },
    "පරිස්සමෙන් පාර": {
        "title": "පරිස්සමෙන් පාර පැනපන්!",
        "hook": "පාර පැනලා කාණුවට!",
        "hook_options": [],
        "highlights": ["පරිස්සමෙන්", "පනිමු", "පිම්මක්", "කාණුවට", "හත්වලාමේ"],
        "post_title": "පරිස්සමෙන් පාර පැනපන් කිව්වාම ගෝලයෝ පැන්න පිම්ම! 😂🏃",
        "caption": "පනින්න කිව්වාම ඉතින් පැන්නා! ඔයා කියපු දෙයක් මෙහෙම වැරදියට තේරුම් ගත්ත කෙනෙක් ඉන්නවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "old village road", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, පොළට යන්න පරිස්සමෙන් පාර පැනපන්!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! පරිස්සමෙන්ම පනින්නම්!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
                _line("narrator", "දෙන්නා පරිස්සමෙන් වම බැලුවා. දකුණත් බැලුවා.", "full", _G, "neutral", "idle",
                      insert=EMPTY_ROAD, reactions={_G2: "neutral", _M: "smug"}),
                _line(_G2, "පාර පළලයි! දුර ඉඳන් දුවගෙන ඇවිත් පනිමු!", "medium", _G2, "smug", "point",
                      event="lightbulb", reactions={_G: "happy", _M: "neutral"}),
                _line("narrator", "දෙන්නා දුවගෙන ඇවිත් පාර උඩින් ලොකු පිම්මක් පැන්නා!", "full", _G, "happy", "jump",
                      together=[_G2], reactions={_G2: "happy", _M: "shocked"}),
                _line("narrator", "කෙළින්ම ගිහින් වැටුණේ එහා පැත්තේ මඩ කාණුවට!", "full", _G, "happy", "fall",
                      together=[_G2], pause=True, insert=JOKE_KEYS["පරිස්සමෙන් පාර"][0],
                      reactions={_G2: "happy", _M: "shocked"}),
                _line(_G2, "අයියෝ! අපි ටිකක් වැඩියෙන් පැන්නා වගේ!", "medium", _G2, "happy", "dizzy",
                      reactions={_G: "happy", _M: "shocked"}),  # (not "this mud is cold": he stands there clean)
                _line(_M, "හත්වලාමේ! පාර පනින්න කිව්වාම කාණුවට පැන්නද?", "medium", _M, "shocked", "tremble",
                      event="question_marks", pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ පරිස්සමෙන් පාර පැනපන් කියලනේ!", **_PROUD),
            ]},
        ],
    },
    "ඔළුව උස්සගෙන": {
        "title": "ඔළුව උස්සගෙන යන්න!",
        "hook": "ඔළුව උස්සගෙන කඩේ පෙරළුවා!",
        "hook_options": [],
        "highlights": ["ඔළුව", "අහස", "හැප්පුණා", "පෙරළුවා", "හත්වලාමේ"],
        "post_title": "පොළ මැදින් ඔළුව උස්සගෙන යන්න කිව්වාම ගෝලයෝ ගිය ගමන! 😂🍌",
        "caption": "ඔළුව නම් අන්තිම වෙනකම්ම උස්සගෙනමයි හිටියේ! ඔයා පාරේ ෆෝන් එක බලාගෙන ගිහින් හැප්පිලා තියෙනවද? 😂",
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "village market", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, පොළ මැදින් ඔළුව උස්සගෙන යන්න!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! ඔළුව උස්සගෙනම යන්නම්!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
                _line("narrator", "දෙන්නා අහස දිහා බලාගෙනම පොළ මැදින් ගියා.", "full", _G, "smug", "walk",
                      together=[_G2], insert=NOSE_UP, reactions={_G2: "smug", _M: "smug"}),
                _line(_G2, "බිම බලන්න එපා! ගුරුතුමා කිව්වේ ඔළුව උස්සන්න!", "medium", _G2, "smug", "point",
                      reactions={_G: "smug", _M: "neutral"}),
                _line("narrator", "මුලින්ම දෙන්නා එකිනෙකාගේ ඇඟේ හැප්පුණා.", "full", _G, "shocked", "dizzy",
                      together=[_G2], reactions={_G2: "shocked", _M: "shocked"}),
                _line("narrator", "ඊළඟට කෙළින්ම ගිහින් පලතුරු කඩේම පෙරළුවා!", "full", _G, "shocked", "fall",
                      together=[_G2], pause=True, insert=JOKE_KEYS["ඔළුව උස්සගෙන"][0],
                      reactions={_G2: "shocked", _M: "shocked"}),
                _line(_G, "කඩේ පෙරළුණාට කමක් නෑ! ඔළුව තාම උස්සගෙනමයි!", "medium", _G, "smug", "dizzy",
                      reactions={_G2: "smug", _M: "shocked"}),  # (not "bananas on my head": none are drawn)
                _line(_M, "හත්වලාමේ! මුළු පලතුරු කඩේම බිම!", "medium", _M, "shocked", "tremble",
                      event="question_marks", pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ ඔළුව උස්සගෙන යන්න කියලනේ!", **_PROUD),
            ]},
        ],
    },
})
SARONG_CUT = ("a long white cotton sarong cloth spread out on a woven reed mat, a narrow strip cut off its end, a "
              "pair of iron scissors beside it")
SARONG_SHORT = ("a short white cotton cloth on a woven reed mat beside a big heap of cut white cloth strips and a "
                "pair of iron scissors")
SARONG_RAG = ("@Mahadenamutta: holding up a tiny square rag of white cloth in front of him, staring at it with "
              "shocked wide eyes")
WIND_WINDOW = "a small open wooden window in the brown mud wall of a village hut, bright sunlight coming in through it"
WIND_ROOF = ("@Golaya: pulling bundles of straw thatch off the roof of a small mud hut that has one wall broken "
             "open, blue sky behind")
WIND_RAIN = ("@Mahadenamutta: lying on a wooden bed inside a mud hut that has no roof, heavy rain falling on him "
             "from the dark night sky, his face shocked")
CARD_FALLBACK.update({
    SARONG_RAG: "a tiny square rag of white cloth, no bigger than a handkerchief, lying on a woven reed mat beside a "
                "big heap of cut white cloth strips and a pair of iron scissors",
    WIND_ROOF: "a small mud hut with one wall broken open and its straw thatch roof pulled off, bundles of straw "
               "lying on the ground, bare roof beams against a blue sky",
    WIND_RAIN: "a wooden bed standing inside a mud hut that has no roof, heavy rain falling onto the bed from the "
               "dark night sky, puddles on the floor",
})
READY.update({
    "සරම ටිකක් කපන්න": {
        "title": "සරම ටිකක් කපන්න!",
        "hook": "සරම ලේන්සුවක් වුණා!",
        "hook_options": [],
        "highlights": ["සරම", "ටිකක්", "කැපුවා", "ලේන්සුවක්", "හත්වලාමේ"],
        "post_title": "සරම ටිකක් කපන්න කිව්වාම ගෝලයෝ කරපු වැඩේ! 😂✂️",
        "caption": "ටික ටික කපලා අන්තිමට ඉතුරු වුණේ ලේන්සුවක්! ඔයාගේ ඇඳුමක් කවුරුහරි මෙහෙම නරක් කරලා තියෙනවද? 😂",
        "key_moment": "Mahadenamutta holding up the tiny rag that is left of his sarong",
        "cold_line": 7,
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "ගෝලයෝ, දිග වැඩියි! මේ සරම ටිකක් කපන්න!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! ටිකක් කපන්නම්!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
            ]},
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": [_G, _G2], "beats": [
                _line(_G, "මෙන්න, මම ටිකක් කැපුවා!", "medium", _G, "happy", "idle", insert=SARONG_CUT,
                      reactions={_G2: "happy"}),
                _line(_G2, "ගුරුතුමා මටත් කිව්වනේ! මමත් ටිකක් කපන්නම්!", "medium", _G2, "smug", "point",
                      event="lightbulb", reactions={_G: "happy"}),
                _line("narrator", "ඊට පස්සේ දෙන්නා වාරෙන් වාරෙට ටික ටික කැපුවා.", "full", _G2, "happy",
                      "celebrate", together=[_G], insert=SARONG_SHORT, reactions={_G: "happy"}),
                _line(_G, "තව ටිකක්! තව ටිකක්! හරි, දැන් ලස්සනයි!", "medium", _G, "happy", "point", pause=True,
                      reactions={_G2: "happy"}),
            ]},
            {"place": "Mahadenamutta's veranda", "light": "golden", "characters": _ALL, "beats": [
                _line(_M, "කෝ මගේ සරම? මගුල් ගෙදර යන්න ඇඳගන්න ඕන!", "medium", _M, "happy", "arrive", label="හවස",
                      reactions={_G: "happy", _G2: "happy"}),
                _line("narrator", "ගුරුතුමාගේ අතට ලැබුණේ අල්ලක් තරම් රෙදි කෑල්ලක්!", "full", _M, "shocked",
                      "tremble", insert=SARONG_RAG, reactions={_G: "happy", _G2: "happy"}),
                _line(_M, "හත්වලාමේ! මේ මගේ සරමද? ලේන්සුවක් වගේනේ!", "medium", _M, "shocked", "tremble",
                      pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ සරම ටිකක් කපන්න කියලනේ!", **_PROUD),
                _line(_M, "අනේ! දැන් මම මගුල් ගෙදර යන්නේ කොහොමද?", "medium", _M, "crying", "dizzy",
                      reactions={_G: "smug", _G2: "happy"}),
                _line(_G2, "ලේන්සුවක් හැටියට නම් හරියටම හරි ගුරුතුමනි!", "closeup", _G2, "happy", "point",
                      pause=True, reactions={_M: "crying", _G: "happy"}),
            ]},
        ],
    },
    "හුළං එන්න අරින්න": {
        "title": "ගෙට හුළං එන්න අරින්න!",
        "hook": "ගේ ඇතුළටම වහිනවා!",
        "hook_options": [],
        "highlights": ["හුළං", "බිත්තිය", "වහලෙත්", "වහිනවා", "හත්වලාමේ"],
        "post_title": "ගෙට හුළං එන්න අරින්න කිව්වාම ගෝලයෝ කරපු වැඩේ! 😂🌧️",
        "caption": "හුළං නම් හතර අතින්ම ආවා, වැස්සත් එක්කම! ඔයාගේ ගෙදරත් කියපු දේට වඩා වැඩිපුර කරන කෙනෙක් ඉන්නවද? 😂",
        "key_moment": "Golaya pulling the thatch off the roof of the hut that has one wall broken open",
        "cold_line": 7,
        "new_props": [],
        "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "inside an old mud hut", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "හරිම රස්නෙයි ගෝලයෝ! මම එනකම් ගෙට හුළං එන්න අරින්න!", "medium", _M, "smug", "point",
                      reactions={_G: "happy", _G2: "happy"}),
                _line(_G, "හරි ගුරුතුමනි! හොඳටම හුළං එන්න අරින්නම්!", "full", _G, "happy", "celebrate",
                      together=[_G2], reactions={_M: "smug", _G2: "happy"}),
            ]},
            {"place": "inside an old mud hut", "light": "day", "characters": [_G2, _G], "beats": [
                _line(_G2, "ජනේලේ ඇරියා. ඒත් හුළං මදි!", "medium", _G2, "sad", "idle", insert=WIND_WINDOW,
                      reactions={_G: "sad"}),
                _line(_G, "බිත්තිය හින්දයි හුළං එන්නේ නැත්තේ! ඒකත් කඩමු!", "medium", _G, "smug", "point",
                      event="lightbulb", reactions={_G2: "happy"}),
                _line("narrator", "දෙන්නා බිත්තියක් කඩලා, වහලෙත් ගලවලා දැම්මා!", "full", _G, "happy", "celebrate",
                      together=[_G2], insert=WIND_ROOF, reactions={_G2: "happy"}),
                _line(_G2, "දැන් නම් හතර අතින්ම හුළං එනවා!", "medium", _G2, "happy", "celebrate", pause=True,
                      reactions={_G: "happy"}),
            ]},
            {"place": "inside an old mud hut", "light": "night", "characters": _ALL, "beats": [
                _line(_M, "ආ, හොඳ හුළඟක්! අද නම් හොඳට නින්ද යයි!", "medium", _M, "happy", "arrive", label="රෑ",
                      reactions={_G: "happy", _G2: "happy"}),
                _line("narrator", "මහ රෑ වැස්සක් ආවා. ගුරුතුමා ඇඳේම තෙමුණා!", "full", _M, "shocked", "tremble",
                      event="rain", insert=WIND_RAIN, reactions={_G: "happy", _G2: "happy"}),
                _line(_M, "හත්වලාමේ! ගේ ඇතුළටම වහිනවා! කෝ වහලේ?", "closeup", _M, "shocked", "tremble",
                      event="rain", pause=True, reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ඔබතුමා කිව්වේ ගෙට හුළං එන්න අරින්න කියලනේ!", **dict(_PROUD, event="rain")),
                _line(_M, "අනේ මෝඩයෝ! මම තෙමිලා හීතලේ වෙව්ලනවා!", "medium", _M, "crying", "tremble",
                      event="rain", reactions={_G: "smug", _G2: "happy"}),
                _line(_G2, "හොඳයිනේ ගුරුතුමනි! නාන්න ළිඳට යන්න ඕන නෑ!", "closeup", _G2, "happy", "point",
                      event="rain", pause=True, reactions={_M: "crying", _G: "happy"}),
            ]},
        ],
    },
})
# The button for an example of the writer's prompt that was filmed before the button existed (the mangoes).
EXAMPLE_BUTTONS = {
    "ලාභම අඹ": [
        _line(_M, "අනේ! මේ මෝඩයෝ දෙන්නව කවුරුහරි නොමිලේ ගෙනියනවද?", "medium", _M, "crying", "dizzy",
              reactions={_G: "smug", _G2: "happy"}),
        _line(_G2, "නොමිලේ? එහෙනම් ලෝකේ ලාභම ගෝලයෝ අපි තමයි!", "closeup", _G2, "happy", "celebrate", pause=True,
              reactions={_M: "crying", _G: "happy"}),
    ],
}
# ======================================================================================================
# REAL-LIFE HUMOUR, NOT FOOL JOKES AND NOT TRICKSTER TALES (owner, 18 Dec 2026, two messages)
# 1. After the sarong, the wind and three of the joke maker's new videos: "these are just idiot jokes. Make jokes
#    of a real kind, with good humour. Every one of these costs me, so think deeply. Look online for stories with
#    good humour ... look at the humour in what Chooty Malli and Podi Malli do ... something like that which fits
#    our stories, without fool jokes".
# 2. To the seven folk wit tales written in answer (pay for the smell with the sound of coins, the pot that had a
#    baby, "you are right too" ...): "jokes like these are on my other page, Andare's. Do not put these same ones."
#    They are gone from this file. A clever answer that beats the master is what the Andare page lives on.
# Chooty Malli and Podi Malli ("Api Nodanna Live", Sirasa TV) did sketch and OBSERVATIONAL comedy: two people
# talking about how we really live, and the laugh is "that is exactly what happens at home". On 13 Dec the owner
# had already called the order-jokes "dream jokes". So the page now films LIFE SKETCHES:
#  - each is one habit every Sri Lankan knows from home: one remedy for every illness, a secret told with "do not
#    tell anyone", nine o'clock that means eleven, "when I was young ...", the tea time that never ends, being
#    compared with the neighbours' children, ears that hear only what they want, a forecast that cannot be wrong,
#    "I only want to ask" at the front of the queue, "I knew that already".
#  - nobody is an idiot and nobody plays a folk-tale trick. Mahadenamutta is the elder we all have at home:
#    pompous, lazy, fond of his food, never without an answer. Golaya is sly; Golaya2 says the plain truth.
#  - all of them were written for this page. None is a known folk tale, so none can be on the Andare page.
#  - 8 or 9 lines, 25 to 35 seconds; the laugh is one dry line, then a short tag.
# What follows from that for the machine (as built for the wit tales, update 121):
#  - JOKE_STYLE = wit (the default): only these sketches are filmed, in this order. The stock of order-jokes and
#    the joke maker are left alone (the joke maker cost about 20 cents every morning). JOKE_STYLE = fool brings the
#    old way back exactly.
#  - a sketch is "talk": True. It was drawn and looked at when it was written, so the paid storyboard judge is not
#    asked (it also could not "see" a key moment in a talk); the sheet is still drawn for the run's files.
#  - when all sketches are filmed the run stops before anything is paid and says so.
# The owner judges the first ones; only then does the joke maker learn to write this kind.
STYLE_DEFAULT = "wit"
CORIANDER_CARD = ("a steaming clay cup of dark brown herbal tea beside a small heap of dry coriander seeds on a "
                  "wooden table")
EMPTY_POT_CARD = ("an empty brown clay pot lying on its side with a few crumbs beside it on a mud floor under a "
                  "low wooden bed")
WEDDING_TABLE_CARD = ("a long wooden table covered with green banana leaves, heaped with yellow rice, many clay "
                      "bowls of curry, oil cakes and bananas")
LONG_ROAD_CARD = ("a long empty red-earth village road winding over green hills towards far blue mountains under "
                  "a wide sky")
THREE_MEALS_CARD = ("three clay plates of rice and curry and a plate piled with golden brown oil cakes on a woven "
                    "mat")
OIL_CAKES_CARD = "a clay plate piled high with golden brown oil cakes, steam rising, on a wooden kitchen shelf"
BANANA_HAND_CARD = "a big bunch of ripe yellow bananas lying on the rough wooden counter of a small village shop"
COCONUT_CARD = "the crown of a tall coconut palm heavy with big green coconuts against a blue sky"
WIT_TALES = [
    "'කොත්තමල්ලි බීපන්!' (one remedy for every illness - a life sketch): a cold, a stomach ache, a thorn in the "
    "foot: the master's remedy is always coriander tea. Then the coriander at home is finished: NOW it is serious.",
    "'කාටවත් කියන්න එපා!' (do not tell anyone - a life sketch): the master tells one secret (where his oil cakes "
    "are) with 'tell nobody'. By evening the whole village knows: each told the next one, with 'tell nobody'.",
    "'නැකත නවයට!' (the wedding is at nine - a life sketch): the invitation says nine, so the master goes at "
    "eleven: nine is written for those who come at eleven. Then he hears the meal is served at ten.",
    "'මම පොඩි කාලේ!' (when I was young - a life sketch): the master walked five miles to his lessons. Next day "
    "it was ten, in the rain; the day after twenty, over a hill. The road grows as he grows older.",
    "'දැන් තේ වෙලාව!' (it is tea time now - a life sketch): Golaya needs one signature. It is tea time, which "
    "ends when lunch time starts, which ends when evening tea starts. And the time for work?",
    "'අල්ලපු ගමේ ගෝලයෝ!' (the disciples of the next village - a life sketch): the master holds the neighbours' "
    "disciples up as an example. Golaya2 has heard about the neighbours' master too: three meals a day.",
    "'ඇහෙන්නේ නෑ ගෝලයෝ!' (I cannot hear - a life sketch): asked to help carry firewood the old master is deaf. "
    "A whisper about oil cakes in the kitchen he hears at once.",
    "'හෙට වහියිද?' (will it rain tomorrow - a life sketch): the master's forecast: it may rain, it may not. "
    "Anybody can say that! - From you it is talk, from me it is a forecast. And it comes true.",
    "'පොඩ්ඩක් අහන්න විතරයි!' (I only want to ask - a life sketch): at the village shop the master goes to the "
    "front of the queue 'only to ask something' and comes back with bananas. I asked. They had some. So I took.",
    "'ඕක මම දන්නවා!' (I knew that already - a life sketch): whatever the disciples report, the master knew it "
    "yesterday. Even the news that a thief took his coconuts ... which is not true.",
]
READY.update({
    "කොත්තමල්ලි බීපන්": {
        "title": "කොත්තමල්ලි බීපන්!", "hook": "හැම ලෙඩේටම එකම බෙහෙත?", "hook_options": [],
        "highlights": ["කොත්තමල්ලි", "බීපන්", "කටුවටත්", "ඉවරයි", "බරපතලයි"],
        "post_title": "ගුරුතුමාගේ වෙදකම: හැම ලෙඩේටම එකම බෙහෙත! 😂",
        "caption": "කොත්තමල්ලි ඉවර වුණාම තමයි ලෙඩේ බරපතල වෙන්නේ! 😂 ඔයාලගේ ගෙදර හැම ලෙඩේටම දෙන බෙහෙත මොකක්ද?",
        "talk": True, "cold_line": 7, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [{"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
            _line(_G, "ගුරුතුමනි, මට හෙම්බිරිස්සාව. ඔළුවත් බරයි.", "medium", _G, "sad", "idle",
                  reactions={_M: "smug", _G2: "neutral"}),
            _line(_M, "ඕකට එකම බෙහෙතයි. කොත්තමල්ලි බීපන්!", "medium", _M, "smug", "point",
                  insert=CORIANDER_CARD, reactions={_G: "sad", _G2: "neutral"}),
            _line(_G2, "ගුරුතුමනි, මගේ බඩ රිදෙනවා.", "medium", _G2, "sad", "idle",
                  reactions={_M: "smug", _G: "sad"}),
            _line(_M, "ඒකටත් කොත්තමල්ලි තමයි! බීපන්!", "medium", _M, "smug", "point",
                  reactions={_G: "sad", _G2: "sad"}),
            _line(_G, "ගුරුතුමනි, මගේ කකුලේ කටුවක් ඇනුණා!", "medium", _G, "crying", "idle",
                  reactions={_M: "smug", _G2: "shocked"}),
            _line(_M, "කටුවටත් කොත්තමල්ලි! හැම ලෙඩේටම බෙහෙත ඒකයි!", "closeup", _M, "smug", "shrug", pause=True,
                  reactions={_G: "shocked", _G2: "shocked"}),
            _line(_G2, "ගුරුතුමනි... ගෙදර කොත්තමල්ලි ඉවරයි.", "medium", _G2, "nervous", "shrug", pause=True,
                  reactions={_M: "shocked", _G: "nervous"}),
            _line(_M, "මොකක්? ඉවරයි? අයියෝ! දැන් නම් බරපතලයි!", "closeup", _M, "shocked", "tremble", pause=True,
                  reactions={_G: "happy", _G2: "happy"}),
            _line(_G2, "එහෙනම් දැන්වත් වෙද මහත්තයාට කියමුද ගුරුතුමනි?", "closeup", _G2, "happy", "shrug",
                  pause=True, reactions={_M: "nervous", _G: "happy"}),
        ]}],
    },
    "කාටවත් කියන්න එපා": {
        "title": "කාටවත් කියන්න එපා!", "hook": "රහස කිව්වේ කවුද?", "hook_options": [],
        "highlights": ["රහසක්", "කාටවත්", "එපා", "හැමෝටම", "ගමම"],
        "post_title": "කාටවත් කියන්න එපා කිව්ව රහස ගමටම ගියපු හැටි! 😂",
        "caption": "කවුරුත් කාටවත් කියන්නේ නෑ! 😂 'කාටවත් කියන්න එපා' කියලා ඔයාට කියපු රහසක් ගමම දැනගෙන තියෙනවද?",
        "talk": True, "cold_line": 7, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": [_M, _G], "beats": [
                _line(_M, "ගෝලයෝ, මේක රහසක්. කාටවත් කියන්න එපා!", "medium", _M, "nervous", "point",
                      reactions={_G: "happy"}),
                _line(_M, "මගේ කැවුම් මුට්ටිය තියෙන්නේ ඇඳ යට!", "closeup", _M, "nervous", "idle",
                      reactions={_G: "smug"}),
                _line(_G, "කාටවත් කියන්නේ නෑ ගුරුතුමනි! දිවුරනවා!", "medium", _G, "smug", "idle", pause=True,
                      reactions={_M: "happy"}),
            ]},
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line("narrator", "හවස් වෙද්දී මුළු ගමම ඇවිත්. කැවුම් මුට්ටියත් හිස්!", "full", _M, "shocked",
                      "idle", label="හවස", insert=EMPTY_POT_CARD, reactions={_G: "nervous", _G2: "happy"}),
                _line(_M, "කවුද මේක ගමටම කිව්වේ? උඹද ගෝලයෝ?", "medium", _M, "angry", "point",
                      reactions={_G: "nervous", _G2: "happy"}),
                _line(_G, "නෑ ගුරුතුමනි! මම කිව්වේ මෙයාට විතරයි!", "medium", _G, "nervous", "point",
                      reactions={_M: "angry", _G2: "happy"}),
                _line(_G2, "මම හැමෝටම කිව්වා... කාටවත් කියන්න එපා කියලා!", "closeup", _G2, "happy", "shrug",
                      pause=True, reactions={_M: "shocked", _G: "nervous"}),
                _line(_M, "අයියෝ! දැන් මුළු ගමම මගේ රහස දන්නවා!", "closeup", _M, "crying", "facepalm",
                      pause=True, reactions={_G: "nervous", _G2: "happy"}),
                _line(_G2, "බය වෙන්න එපා ගුරුතුමනි. කවුරුත් කාටවත් කියන්නේ නෑ!", "closeup", _G2, "happy", "idle",
                      pause=True, reactions={_M: "crying", _G: "happy"}),
            ]},
        ],
    },
    "නැකත නවයට": {
        "title": "නැකත නවයට!", "hook": "නවයටද? එකොළහටද?", "hook_options": [],
        "highlights": ["නවයට", "එකොළහට", "පුටු", "දහයටලු", "පරක්කු", "කෑමට"],
        "post_title": "මගුල් ගෙදර නැකත නවයට, ගුරුතුමා යන්නේ එකොළහට! 😂",
        "caption": "වෙලාවට එන්නේ කෑමට විතරයි! 😂 ඔයා මගුල් ගෙදරකට යන්නේ කියපු වෙලාවටමද?",
        "talk": True, "cold_line": 7, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [{"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
            _line(_G, "ගුරුතුමනි, මගුල් ගෙදර නැකත නවයට. යමුද?", "medium", _G, "happy", "arrive",
                  reactions={_M: "neutral", _G2: "happy"}),
            _line(_M, "ඉක්මන් වෙන්න එපා. අපි යන්නේ එකොළහට.", "medium", _M, "smug", "sit",
                  reactions={_G: "shocked", _G2: "shocked"}),
            _line(_G2, "ඇයි ගුරුතුමනි? නවයට කියලා තියෙනවනේ!", "medium", _G2, "shocked", "shrug",
                  event="question_marks", reactions={_M: "smug", _G: "nervous"}),
            _line(_M, "නවයට කියන්නේ එකොළහට එන අයට ගෝලයෝ!", "closeup", _M, "smug", "point", pause=True,
                  reactions={_G: "shocked", _G2: "shocked"}),
            _line(_G, "එතකොට හරියටම නවයට ගියොත්?", "medium", _G, "nervous", "shrug",
                  reactions={_M: "smug", _G2: "nervous"}),
            _line(_M, "පුටු අදින්න වෙනවා! මේස පිහදාන්නත් වෙනවා!", "medium", _M, "smug", "shrug", pause=True,
                  reactions={_G: "happy", _G2: "happy"}),
            _line(_G2, "හැබැයි ගුරුතුමනි, කෑම බෙදන්නේ දහයටලු!", "medium", _G2, "happy", "idle",
                  insert=WEDDING_TABLE_CARD, pause=True, reactions={_M: "shocked", _G: "happy"}),
            _line(_M, "මොකක්? දහයට? නැගිටපල්ලා! ඒකට පරක්කු වෙන්න බෑ!", "medium", _M, "shocked", "run",
                  pause=True, reactions={_G: "happy", _G2: "happy"}),
            _line(_G, "අපේ ගමේ හැමෝම වෙලාවට එන්නේ කෑමට විතරයි!", "closeup", _G, "smug", "shrug", pause=True,
                  reactions={_M: "nervous", _G2: "happy"}),
        ]}],
    },
    "මම පොඩි කාලේ": {
        "title": "මම පොඩි කාලේ!", "hook": "හැතැප්ම පහද? විස්සද?", "hook_options": [],
        "highlights": ["කම්මැලියි", "හැතැප්ම", "පහක්", "දහයක්", "විස්සක්", "දිග"],
        "post_title": "ගුරුතුමාගේ 'මම පොඩි කාලේ' කතාව දවසින් දවස ලොකු වෙනවා! 😂",
        "caption": "වයසට යද්දී පාරත් දිග වෙනවා! 😂 ඔයාගේ ගෙදර 'අපේ කාලේ...' කියලා පටන් ගන්නේ කවුද?",
        "talk": True, "cold_line": 5, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "inside an old mud hut", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "උඹලා කම්මැලියි ගෝලයෝ! මම පොඩි කාලේ...", "medium", _M, "angry", "point",
                      reactions={_G: "sad", _G2: "sad"}),
                _line(_M, "පාඩමට හැතැප්ම පහක් පයින් ගියා!", "medium", _M, "smug", "idle",
                      insert=LONG_ROAD_CARD, reactions={_G: "shocked", _G2: "shocked"}),
                _line(_G, "හැතැප්ම පහක්! ගුරුතුමා නම් වීරයෙක්!", "medium", _G, "shocked", "idle", pause=True,
                      reactions={_M: "smug", _G2: "shocked"}),
            ]},
            {"place": "inside an old mud hut", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "මම පොඩි කාලේ හැතැප්ම දහයක් පයින් ගියා! වැස්සේ!", "medium", _M, "smug", "point",
                      label="පහුවදා", reactions={_G: "shocked", _G2: "nervous"}),
                _line(_G2, "ඊයේ පහයි. අද දහයයි...", "medium", _G2, "nervous", "shrug", event="question_marks",
                      pause=True, reactions={_M: "smug", _G: "nervous"}),
            ]},
            {"place": "inside an old mud hut", "light": "day", "characters": _ALL, "beats": [
                _line(_M, "හැතැප්ම විස්සක්! වැස්සේ! කන්දකුත් නැගලා!", "medium", _M, "smug", "point",
                      label="තුන්වෙනි දා", reactions={_G: "smug", _G2: "smug"}),
                _line(_G, "ගුරුතුමනි, පෙරේදා ඒක පහයි නේද?", "medium", _G, "smug", "shrug", pause=True,
                      reactions={_M: "nervous", _G2: "happy"}),
                _line(_M, "ඒ... ඒ කාලේ පාරවල් හරි දිගයි ගෝලයෝ!", "medium", _M, "nervous", "shrug", pause=True,
                      reactions={_G: "smug", _G2: "happy"}),
                _line(_G2, "තේරුණා! ගුරුතුමා වයසට යද්දී පාරත් දිග වෙනවා!", "closeup", _G2, "happy", "point",
                      event="lightbulb", pause=True, reactions={_M: "shocked", _G: "happy"}),
            ]},
        ],
    },
    "දැන් තේ වෙලාව": {
        "title": "දැන් තේ වෙලාව!", "hook": "තේ වෙලාව ඉවරයිද?", "hook_options": [],
        "highlights": ["අත්සනක්", "තේ", "වෙලාව", "කෑම", "වැඩට", "මදි"],
        "post_title": "අත්සනක් ගන්න ගියාම ගුරුතුමා: දැන් තේ වෙලාව! 😂",
        "caption": "තේ බොන්නමයි දවස මදි! 😂 ඔයත් වැඩක් කරගන්න ගිහින් 'දැන් තේ වෙලාව' කියලා අහලා තියෙනවද?",
        "talk": True, "cold_line": 5, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [{"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
            _line(_G, "ගුරුතුමනි, මේ ලියුමට අත්සනක් දාලා දෙනවද?", "medium", _G, "happy", "arrive",
                  prop="scroll", reactions={_M: "neutral", _G2: "neutral"}),
            _line(_M, "දැන් බෑ ගෝලයෝ. දැන් තේ වෙලාව.", "medium", _M, "smug", "sit", prop="mug",
                  reactions={_G: "sad", _G2: "neutral"}),
            _line(_G, "තේ වෙලාව ඉවර වෙන්නේ කීයටද?", "medium", _G, "neutral", "shrug", prop="scroll",
                  reactions={_M: "smug", _G2: "neutral"}),
            _line(_M, "දවල් කෑම වෙලාව පටන් ගන්නකොට.", "medium", _M, "smug", "sit", prop="mug", pause=True,
                  reactions={_G: "shocked", _G2: "happy"}),
            _line(_G, "එතකොට දවල් කෑම වෙලාව ඉවර වෙන්නේ?", "medium", _G, "shocked", "shrug", prop="scroll",
                  reactions={_M: "smug", _G2: "happy"}),
            _line(_M, "හවස තේ වෙලාව පටන් ගන්නකොට.", "closeup", _M, "smug", "sit", prop="mug", pause=True,
                  reactions={_G: "shocked", _G2: "happy"}),
            _line(_G2, "ගුරුතුමනි, එතකොට වැඩ කරන වෙලාව කීයටද?", "medium", _G2, "happy", "shrug",
                  event="question_marks", pause=True, reactions={_M: "neutral", _G: "nervous"}),
            _line(_M, "වැඩට වෙලාවක් කොහෙද ගෝලයෝ? තේ බොන්නමයි දවස මදි!", "closeup", _M, "smug", "shrug",
                  prop="mug", pause=True, reactions={_G: "shocked", _G2: "happy"}),
        ]}],
    },
    "අල්ලපු ගමේ ගෝලයෝ": {
        "title": "අල්ලපු ගමේ ගෝලයෝ!", "hook": "අල්ලපු ගමේ ගෝලයෝ හොඳද?", "hook_options": [],
        "highlights": ["අල්ලපු", "පාන්දරම", "තුන්", "වේලම", "සංසන්දනය", "ඒකම"],
        "post_title": "අල්ලපු ගමේ ගෝලයෝ එක්ක සංසන්දනය කරපු ගුරුතුමාට වුණ දේ! 😂",
        "caption": "සංසන්දනය කරන එක නරක පුරුද්දක්! 😂 පොඩි කාලේ ඔයාව සංසන්දනය කළේ කාත් එක්කද?",
        "talk": True, "cold_line": 6, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [{"place": "inside an old mud hut", "light": "day", "characters": _ALL, "beats": [
            _line(_M, "ගෝලයෝ! අල්ලපු ගමේ ගෝලයෝ දිහා බලපල්ලා!", "medium", _M, "angry", "point",
                  reactions={_G: "sad", _G2: "sad"}),
            _line(_M, "පාන්දරම නැගිටිනවා! කියන දේ අහනවා! උඹලා?", "medium", _M, "angry", "point",
                  reactions={_G: "sad", _G2: "sad"}),
            _line(_G, "අනේ ගුරුතුමනි, අපිත් උත්සාහ කරනවනේ.", "medium", _G, "sad", "idle",
                  reactions={_M: "angry", _G2: "sad"}),
            _line(_G2, "ගුරුතුමනි, අල්ලපු ගමේ ගුරුතුමා ගැන අහලා තියෙනවද?", "medium", _G2, "happy", "idle",
                  reactions={_M: "neutral", _G: "nervous"}),
            _line(_M, "නෑ... එයා මොකද කරන්නේ?", "medium", _M, "nervous", "idle",
                  reactions={_G: "nervous", _G2: "happy"}),
            _line(_G2, "ගෝලයන්ට තුන් වේලම කන්න දෙනවලු! කැවුමුත් එක්ක!", "medium", _G2, "happy", "point",
                  insert=THREE_MEALS_CARD, pause=True, reactions={_M: "shocked", _G: "happy"}),
            _line(_M, "හ්ම්... අනුන් එක්ක සංසන්දනය කරන එක නරක පුරුද්දක් ගෝලයෝ!", "closeup", _M, "nervous",
                  "shrug", pause=True, reactions={_G: "happy", _G2: "happy"}),
            _line(_G, "අපිත් කිව්වේ ඒකම තමයි ගුරුතුමනි!", "closeup", _G, "smug", "shrug", pause=True,
                  reactions={_M: "nervous", _G2: "happy"}),
        ]}],
    },
    "ඇහෙන්නේ නෑ ගෝලයෝ": {
        "title": "ඇහෙන්නේ නෑ ගෝලයෝ!", "hook": "ගුරුතුමාට ඇහෙන්නේ මොනවද?", "hook_options": [],
        "highlights": ["දර", "ඇහෙන්නේ", "වයසයිනේ", "කැවුම්", "ඇහුණා", "කන"],
        "post_title": "වැඩක් කිව්වාම ඇහෙන්නේ නෑ, කැවුම් කිව්වාම ඇහෙනවා! 😂",
        "caption": "කන දන්නවා අහන්න ඕන මොනවද කියලා! 😂 ඔයාගේ ගෙදරත් මෙහෙම 'ඇහෙන්නේ නැති' කෙනෙක් ඉන්නවද?",
        "talk": True, "cold_line": 6, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [{"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
            _line(_G, "ගුරුතුමනි, මේ දර ටික උස්සන්න උදව් කරනවද?", "medium", _G, "nervous", "idle",
                  reactions={_M: "neutral", _G2: "neutral"}),
            _line(_M, "ආ? මොකක්? ඇහෙන්නේ නෑ ගෝලයෝ! වයසයිනේ!", "medium", _M, "smug", "sit",
                  reactions={_G: "sad", _G2: "neutral"}),
            _line(_G, "දර! දර ටික! උස්සන්න!", "medium", _G, "shocked", "point",
                  reactions={_M: "neutral", _G2: "happy"}),
            _line(_M, "ආ? මුකුත් ඇහෙන්නේ නෑ. කන් දෙකම ඉවරයි!", "medium", _M, "sad", "sit", pause=True,
                  reactions={_G: "sad", _G2: "smug"}),
            _line("narrator", "එතකොට අනිත් ගෝලයා හෙමිහිට කිව්වා.", "full", _G2, "smug", "idle",
                  reactions={_M: "sad", _G: "sad"}),
            _line(_G2, "කුස්සියේ කැවුම් රත් වෙනවා වගේ...", "medium", _G2, "smug", "idle",
                  insert=OIL_CAKES_CARD, pause=True, reactions={_M: "neutral", _G: "nervous"}),
            _line(_M, "කොහෙද? කොහෙද කැවුම්? මටත් දෙකක් ගෙනෙන්!", "closeup", _M, "happy", "point", pause=True,
                  reactions={_G: "shocked", _G2: "happy"}),
            _line(_G, "ගුරුතුමනි! දැන් නම් හොඳට ඇහුණා නේද?", "medium", _G, "smug", "point", pause=True,
                  reactions={_M: "nervous", _G2: "happy"}),
            _line(_M, "වයසට ගියාම කන දන්නවා ගෝලයෝ, අහන්න ඕන මොනවද කියලා!", "closeup", _M, "smug", "shrug",
                  pause=True, reactions={_G: "shocked", _G2: "happy"}),
        ]}],
    },
    "හෙට වහියිද": {
        "title": "හෙට වහියිද?", "hook": "හෙට වහියිද? නැද්ද?", "hook_options": [],
        "highlights": ["වහියිද", "වහින්නත්", "නොවහින්නත්", "කතාවක්", "අනාවැකියක්", "වැඩකුත්"],
        "post_title": "ගුරුතුමාගේ කාලගුණ අනාවැකිය කවදාවත් වරදින්නේ නෑ! 😂",
        "caption": "වහින්නත් පුළුවන්, නොවහින්නත් පුළුවන්! 😂 ඔයා අහලා තියෙන කවදාවත් නොවරදින 'අනාවැකිය' මොකක්ද?",
        "talk": True, "cold_line": 6, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line(_G, "ගුරුතුමනි, හෙට කුඹුරට යන්න ඕන. වහියිද?", "medium", _G, "nervous", "idle",
                      reactions={_M: "neutral", _G2: "neutral"}),
                _line(_M, "හ්ම්... හෙට වහින්නත් පුළුවන්. නොවහින්නත් පුළුවන්.", "medium", _M, "smug", "idle",
                      pause=True, reactions={_G: "shocked", _G2: "neutral"}),
                _line(_G, "ඕක නම් මටත් කියන්න පුළුවන් ගුරුතුමනි!", "medium", _G, "shocked", "shrug",
                      reactions={_M: "smug", _G2: "happy"}),
                _line(_M, "පුළුවන්. හැබැයි උඹ කිව්වොත් ඒක නිකන් කතාවක්.", "medium", _M, "smug", "point",
                      reactions={_G: "nervous", _G2: "neutral"}),
                _line(_M, "මම කිව්වොත් ඒක අනාවැකියක්!", "closeup", _M, "smug", "shrug", pause=True,
                      reactions={_G: "shocked", _G2: "happy"}),
            ]},
            {"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
                _line("narrator", "පහුවදා උදේ පායලා. හවස මහ වැස්ස.", "full", _M, "smug", "idle", label="පහුවදා",
                      event="rain", reactions={_G: "sad", _G2: "sad"}),
                _line(_M, "දැක්කද? මගේ අනාවැකිය හරියටම හරි ගියා!", "medium", _M, "happy", "point", event="rain",
                      pause=True, reactions={_G: "shocked", _G2: "neutral"}),
                _line(_G2, "ඔබතුමාගේ අනාවැකි වරදින්නෙත් නෑ ගුරුතුමනි. වැඩකුත් නෑ!", "closeup", _G2, "happy",
                      "shrug", event="rain", pause=True, reactions={_M: "shocked", _G: "happy"}),
            ]},
        ],
    },
    "පොඩ්ඩක් අහන්න විතරයි": {
        "title": "පොඩ්ඩක් අහන්න විතරයි!", "hook": "අහන්න විතරයිද?", "hook_options": [],
        "highlights": ["පෝලිමේ", "අහන්න", "විතරයි", "ඇහුවා", "තිබුණා", "ගත්තා"],
        "post_title": "පෝලිමේ ඉස්සරහට ගිය ගුරුතුමා: මම අහන්න විතරයි! 😂",
        "caption": "ඇහුවා, තිබුණා, ගත්තා! 😂 'පොඩ්ඩක් අහන්න විතරයි' කියලා පෝලිමේ ඉස්සරහට යන අය ඔයත් දැකලා තියෙනවද?",
        "talk": True, "cold_line": 5, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [{"place": "old village road", "light": "day", "characters": _ALL, "beats": [
            _line("narrator", "කඩේ ගාව ගෝලයෝ දෙන්නා පෝලිමේ. ගුරුතුමාත් ආවා.", "full", _M, "smug", "arrive",
                  reactions={_G: "neutral", _G2: "neutral"}),
            _line(_M, "මම බඩු ගන්න නෙවෙයි ගෝලයෝ. පොඩ්ඩක් අහන්න විතරයි!", "medium", _M, "smug", "idle",
                  reactions={_G: "neutral", _G2: "nervous"}),
            _line(_G, "හා ගුරුතුමනි. අහන්න විතරක් නම් කමක් නෑ.", "medium", _G, "happy", "idle",
                  reactions={_M: "smug", _G2: "nervous"}),
            _line("narrator", "ගුරුතුමා කෙසෙල් ඇවරියකුත් අරගෙනම ආවා!", "full", _M, "happy", "idle",
                  insert=BANANA_HAND_CARD, pause=True, reactions={_G: "shocked", _G2: "shocked"}),
            _line(_G, "ගුරුතුමනි! අහන්න විතරයි කිව්වා නේද?", "medium", _G, "shocked", "point",
                  reactions={_M: "smug", _G2: "shocked"}),
            _line(_M, "ඔව්. ඇහුවා. කෙසෙල් තිබුණා. ඉතින් ගත්තා!", "closeup", _M, "smug", "shrug", pause=True,
                  reactions={_G: "shocked", _G2: "shocked"}),
            _line(_G2, "අහන්න විතරයි කියන අය තමයි හැමදාම ඉස්සෙල්ලා ගන්නේ!", "closeup", _G2, "sad", "shrug",
                  pause=True, reactions={_M: "smug", _G: "sad"}),
            _line(_M, "ඒකයි ගෝලයෝ, අහන්න දැනගන්න ඕන කියන්නේ!", "closeup", _M, "smug", "point", pause=True,
                  reactions={_G: "shocked", _G2: "shocked"}),
        ]}],
    },
    "ඕක මම දන්නවා": {
        "title": "ඕක මම දන්නවා!", "hook": "ගුරුතුමා නොදන්න දෙයක්?", "hook_options": [],
        "highlights": ["ඕක", "දන්නවා", "ඕකත්", "පොල්", "බොරුවක්", "කෑගැහුවේ"],
        "post_title": "හැම දේම දන්න ගුරුතුමා අහුවුණා! 😂",
        "caption": "ඕකත් මම දන්නවා! 😂 හැම දේටම 'මම දන්නවා' කියන කෙනෙක් ඔයා ළඟත් ඉන්නවද?",
        "talk": True, "cold_line": 5, "new_props": [], "cast": {_M: {}, _G: {}, _G2: {}},
        "scenes": [{"place": "Mahadenamutta's veranda", "light": "day", "characters": _ALL, "beats": [
            _line(_G, "ගුරුතුමනි, අද හවසට වහිනවලු.", "medium", _G, "happy", "arrive",
                  reactions={_M: "neutral", _G2: "neutral"}),
            _line(_M, "ඕක මම උදේම දන්නවා ගෝලයෝ.", "medium", _M, "smug", "sit",
                  reactions={_G: "sad", _G2: "neutral"}),
            _line(_G2, "ගුරුතුමනි, ගමට අලුත් වෙද මහත්තයෙක් ඇවිත්.", "medium", _G2, "happy", "idle",
                  reactions={_M: "neutral", _G: "neutral"}),
            _line(_M, "ඕකත් මම ඊයෙම දන්නවා. අලුත් දෙයක් කියපන්!", "medium", _M, "smug", "shrug", pause=True,
                  reactions={_G: "smug", _G2: "sad"}),
            _line(_G, "ගුරුතුමනි, ඔබතුමාගේ පොල් ටික හොරෙක් කඩාගෙන ගියා.", "medium", _G, "smug", "idle",
                  reactions={_M: "smug", _G2: "shocked"}),
            _line(_M, "ඕකත් මම... මොකක්? මගේ පොල් ටික?", "closeup", _M, "shocked", "tremble", pause=True,
                  reactions={_G: "happy", _G2: "happy"}),
            _line(_G, "බොරුවක් ගුරුතුමනි. පොල් තාම ගහේ.", "medium", _G, "smug", "shrug", insert=COCONUT_CARD,
                  pause=True, reactions={_M: "shocked", _G2: "happy"}),
            _line(_M, "හා! ඒක බොරුවක් කියලත් මම දැනගෙන හිටියා!", "closeup", _M, "smug", "point", pause=True,
                  reactions={_G: "shocked", _G2: "shocked"}),
            _line(_G2, "දැනගෙන හිටියා නම් ඔච්චර කෑගැහුවේ ඇයි ගුරුතුමනි?", "closeup", _G2, "happy", "shrug",
                  pause=True, reactions={_M: "nervous", _G: "happy"}),
        ]}],
    },
})
READY_KEEP = ("shot", "focus", "emotion", "action", "event", "pause", "reactions", "together", "label", "prop",
              "give", "insert", "light")


def ready_script(theme):
    """The agreed script of this series joke (a fresh copy), or None."""
    theme = str(theme or "")
    if not theme.startswith("classic: ") or (os.getenv("READY_SCRIPTS") or "yes").strip().lower() in (
            "no", "off", "0", "false"):
        return None
    for saying, script in READY.items():
        if saying in theme[:80]:
            story = json.loads(json.dumps(script))
            story["hashtags"] = [PAGE_TAG, "#Mahadenamutta", "#SinhalaCartoon"]
            return story
    own = bank_joke(theme)  # a joke of the bot's own joke maker, written as a whole script
    if own and isinstance(own.get("script"), dict) and own["script"].get("scenes"):
        story = deed_in_view(json.loads(json.dumps(own["script"])), own.get("saying") or "")
        story["hashtags"] = [PAGE_TAG, "#Mahadenamutta", "#SinhalaCartoon"]
        return story
    return None


def own_script(theme):
    """True for a script the bot's joke maker wrote (not one of the list's hand-written ones)."""
    theme = str(theme or "")
    return bool(ready_script(theme)) and not any(saying in theme[:80] for saying in READY)


def ready_acting(story):
    """The script's own acting and pictures, put back on its lines after the checks (the engine's check may change
    a shot or drop a field it does not know). Lines are matched by their words."""
    script = ready_script(story.get("theme"))
    if not script:
        return False
    mine = {}
    for sc in script["scenes"]:
        for b in sc["beats"]:
            mine.setdefault((b["speaker"], b["text"]), []).append(b)  # (two people may say the very same words:
    for sc in story.get("scenes") or []:                              # "do as I do")
        for b in sc.get("beats") or []:
            same = mine.get((b.get("speaker"), b.get("text"))) or []
            src = same.pop(0) if len(same) > 1 else (same[0] if same else None)
            if not src:
                continue
            for k in READY_KEEP:
                if k in src:
                    b[k] = json.loads(json.dumps(src[k]))
                elif k in ("reactions", "together", "label", "prop", "give", "insert", "light"):
                    b.pop(k, None)
    return True


def saying_of(theme):
    """'හැම දේම හෝදලා තියන්න!' out of "classic: 'හැම දේම හෝදලා තියන්න!' (wash everything...": the order a series joke
    is built on (None for anything else)."""
    m = re.match(r"classic: '([^']{6,})'", str(theme or ""))
    return m.group(1) if m else None


def not_this_joke(hist, theme):
    """The history without earlier tellings of this same joke. A joke is told again only when the owner asked for
    it to be told better (the washing joke, 6 Dec 2026): its first telling is then no "repeat" to be avoided, and
    a same title is no reason to throw the new one away (each rejected draft costs a paid writing call)."""
    s = saying_of(theme)
    return [h for h in hist if not s or s not in str(h.get("theme", ""))]


def too_similar(story, hist):
    return _engine["too_similar"](story, not_this_joke(hist, story.get("theme")))


def repeat_of(story, hist):
    """The title of the earlier video this script repeats, or None. (Owner, 7 Dec 2026: "the same story with only
    the sugar and tea leaves changed for salt must never come; nothing like a published one, by any means.") One
    free call, before a picture is painted or a voice made. An agreed retelling (same order, a new history key)
    is not compared with its own first tellings."""
    old = [h for h in not_this_joke(hist, story.get("theme")) if h.get("title")][-80:]
    if not old or cb.OFFLINE:
        return None
    lines = " / ".join(b.get("text", "") for sc in story.get("scenes") or [] for b in sc.get("beats") or [])
    try:
        r = cb.gemini(f"""A Sinhala cartoon page (Mahadenamutta and his two foolish disciples) must never post the same joke twice.
NEW SCRIPT: {story.get('title', '')}: {lines}
VIDEOS ALREADY MADE:
{chr(10).join(f"{k + 1}. {h.get('title', '')}: {str(h.get('words', ''))[:260]}" for k, h in enumerate(old))}
Is the NEW script the same joke as one of them: the same order or misunderstanding, the same deed or the same
ending, even when the things, the animal, the place or the wording are different (washing the salt and the sugar
/ washing the sugar and the tea leaves = the SAME joke)? All videos share one shape (the master gives an order,
the disciples take it word for word, the proud answer at the end): that shape alone is NOT a repeat.
Return ONLY JSON: {{"repeat": 0, "sure": 0, "why": ""}}  ("repeat": the number of the video it repeats, 0 for none;
"sure": 1-10 how sure you are)""", temperature=0.1) or {}
        k, sure = int(r.get("repeat") or 0), float(r.get("sure") or 0)
    except Exception as e:
        cb.log(f"Repeat check could not run ({e}): going on")
        return None
    why = str(r.get("why") or "")
    if 1 <= k <= len(old) and sure >= 8:
        if re.search(r"\b(?:is|it'?s) a new joke\b|\bnot a repeat\b|\bis it a repeat\?|\bdoes not appear in\b", why, re.I):
            cb.log(f"Repeat check: the answer names '{old[k - 1].get('title')}' and then argues against itself: "
                   f"not counted ({why[-160:]})")
            return None
        cb.log(f"Repeat check: the same joke as '{old[k - 1].get('title')}' ({why[:300]})")
        return old[k - 1].get("title") or "an earlier video"
    return None


def write_story():
    check_facebook_token()
    new_look()
    hist = cb.load_history()
    recent = {h.get("theme") for h in hist[-30:]}
    fmt = pick_format()
    pool = FOCUS_TOPICS if focus_on() and fmt == "folk" else TOPICS[fmt]
    theme = random.choice([t for t in pool if t not in recent] or pool)
    holiday = sl_holiday()
    if holiday and fmt == "folk" and random.random() < 0.25:
        theme = f"{holiday}: a funny new folk tale set during it"
        cb.log(f"Holiday theme: {theme}")
    mine = owner_idea(hist) if fmt == "folk" and os.getenv("FORMAT", "auto").lower() in ("auto", "folk") else None
    if mine:
        theme = f"owner idea: {mine}"
    elif fmt == "folk":
        if refill_due(hist):  # few jokes left: the next scripts are written now, while there is still stock
            refill_jokes(hist)
        mine = classic_tale(hist)
        if not mine and joke_style() == "wit" and focus_on():
            # every clever sketch is filmed: nothing is written or paid for until new ones are added
            msg = ("No video this time: all the hand-written sketches are filmed. New ones are needed "
                   "(nothing was paid for in this run).")
            cb.log(msg)
            try:
                cb.notify(f"❌ {msg}")
            finally:
                sys.exit(1)
        if not mine and refill_jokes(hist):  # the list is used up: the bot writes itself six new ones
            mine = classic_tale(hist)
        if mine:
            theme = f"classic: {mine[:60]}"
        elif focus_on() and auto_jokes_on() and scripts_on() and not cb.OFFLINE:
            # No joke to film and no new script good enough. The other road, a story told freely from a plain
            # topic, is the one that made the weak videos and costs three times as much: better none today.
            msg = "No video this time: the jokes are used up and no new script passed the editor. The next run tries again."
            cb.log(msg)
            try:
                cb.notify(f"❌ {msg}")
            finally:
                sys.exit(1)
    cb.log(f"Format: {fmt} | topic: {theme}")
    ready = ready_script(theme) if mine else None
    if ready:
        cb.log("Ready script (written by the bot's own joke maker and passed by its editor). No writing call."
               if own_script(theme) else
               "Ready script: the lines and the acting of this joke are fixed (agreed with the owner). No writing call.")
        ready["theme"], ready["format"] = theme, fmt
        return ready
    made = "\n".join(f"- {h['title']}: {h['first']} ... {h['punchline']}"
                     for h in not_this_joke(hist[-40:], theme)) or "- (none yet)"
    try:
        _QUALITY["on"] = False  # brainstorming uses the big Lite quota
        idea = None if mine else cb.find_idea(fmt, theme, made)
        _QUALITY["on"] = True
    except Exception as e:
        cb.log(f"Idea search failed ({e}), writing from the topic directly")
        idea = None
    if idea is None and fmt in ("secret", "history"):  # never a fact story without a checked idea
        cb.log("No checked idea for a fact story: making a folk tale this time instead")
        fmt = "folk"
        theme = random.choice(FOLK_SI)
    idea_text = (f"""
THE STORY TO TELL (the page owner's own joke, or a classic Sri Lankan folk tale people already love: tell it in
your own words, keep its funny core and its ending exactly, act the key moment out on screen, clear setup,
build-up and a strong final punchline):
{mine}
""" if mine else f"""
BUILD THE VIDEO AROUND THIS IDEA:
- Hook: {idea.get('question')}
- The answer: {idea.get('answer')}
- The twist: {idea.get('twist')}
- Funny visual: {idea.get('visual')}
{f"- Everyday analogy: {idea.get('analogy')}" if idea.get('analogy') else ""}
""" if idea else "")
    jk = joke_key({"theme": theme, "format": fmt}) if mine else None
    if jk and jk[2]:
        # (owner's run, 7 Dec 2026, the short way: the picture of the two arriving muddy was put on the line about
        # the lake, because that line had the words "mud, thorns, lake" the bot searched for; when they came home
        # the picture showed footprints and two clean men. The writer knows his own story: he marks the line.)
        idea_text += (f'\nMARK TWO LINES (the picture maker needs them): add "key": true to the ONE line during '
                      f'which this happens: "{jk[2]}" (a narrator\'s or a disciple\'s line, never '
                      f'Mahadenamutta\'s, never the proud answer), and "found": true to the ONE line on which '
                      f'Mahadenamutta sees or learns what they did.\n')
    lead = star_of(theme) if fmt != "history" and not mine else None
    if lead:
        idea_text += f"\nTHE LEAD: the topic names {lead}, so {lead} is the MAIN character (most lines, the big moment).\n"
    E = cb  # engine lists (actions, events, props...) stay in sync with cartoon_bot.py
    prompt = f"""{format_brief(fmt, theme)}
The audience: Sinhala-speaking viewers in Sri Lanka and Sri Lankans abroad.
{idea_text}
{format_formula(fmt)}

{SPOKEN}

{CAST}

{COMEDY}

{SAFETY}

{kit_text(fmt)}

SHOW, DON'T TELL: every beat SHOWS what its line says with something from the kit.
ACT OUT THE STORY: the event the joke depends on HAPPENS ON SCREEN in its own scene, played with the kit: the
person walks in ("arrive"), holds the thing, runs off ("run") or falls ("fall"), while the others watch.
TIME JUMPS: when the story jumps in time (that night, the next day), start a NEW scene there.
WHO SPEAKS IS ON SCREEN: every character who speaks in a scene is in that scene's "characters" (max 3).
PICTURE + WORDS: the picture shows the action; the line adds what the picture cannot (the reason, a number, a
thought, the joke). Never narrate the obvious ("Sunil is standing in the room") and never mention anything the
picture does not have (no "look at this sign" when there is no sign).
COMIC TIMING: put "pause": true on the 1-2 beats that need a dramatic pause before them (the reveal, the punchline).

Stories already published on this page. Do NOT repeat their ideas, jokes, twists or titles:
{made}

Rules:
- 1 to 3 scenes, 1 to 3 characters per scene (max 4 in the cast). Cast names (the JSON keys) in English
  letters (e.g. "Sunil", "Kamala"); in the spoken Sinhala text write the names in Sinhala.
- Each beat's text: max 8 Sinhala words (beat 1 may have 12). Short lines = fast cuts = people keep watching.
- "light" for each scene: day, golden (sunset) or night. Most scenes are bright day or golden. Night only
  when the story really happens at night, never for every scene. One beat may set its own "light": night.
- Clothes: bright, readable colours that stand out from the place (no all-black or all-navy outfits).
- NO SLOW START: the conflict starts by beat 2 or 3. Never spend a beat only introducing someone. Beat 1 or 2
  opens a question that only the ending answers.
- Beat 1 must stop a scrolling thumb, shot as a medium, full, closeup or low_angle with a visible action.
- "hook": 2 to 5 punchy Sinhala words for the reel's COVER picture. Also "hook_options": 3 alternatives.
  The video itself opens on the act, not on text.
- The last beat is the punchline AND loops back to the first line (a callback).
- "highlights": up to 8 key words copied EXACTLY as they appear in the spoken Sinhala text (numbers, things,
  surprising words); captions show them in yellow.
- Never ask viewers to tag, share, like, follow or comment a specific word. A genuine, open question at the end
  of the caption is fine.
- "post_title": the FIRST LINE of the Facebook post, the line that makes people stop scrolling and tap: 5 to 12
  spoken Sinhala words about THIS story's funny situation, curious or cheeky, ending with one or two emojis
  (e.g. "ගුරුතුමා කිව්වේ දොර බලාගන්න කියලා විතරයි... 😂🚪"). It teases the joke, NEVER tells the punchline, no
  hashtags, no "watch till the end", no clickbait lies.
- "caption": ONE short Sinhala sentence that adds to the post_title, then one easy, fun question Sri Lankans want
  to answer (about their own life, e.g. "ඔයාගේ ගමේත් මහදැනමුත්තා කෙනෙක් ඉන්නවද? 😂").
- "hashtags": exactly 3, starting with "{PAGE_TAG}", in English letters only, e.g. "#Mahadenamutta", "#SinhalaCartoon".
- "place": EXACTLY one of the kit's places (copy its words), then the time of day, e.g. "old village road,
  golden evening". The place is a painted background: never add objects to it (a well, a cart, a bridge, a
  tree to climb are picture cards).
- "shot": full (about 40 %), medium (about 35 %), wide (about 15 %), closeup (max 1, only for the punchline),
  extreme_closeup (rare), low_angle, over_shoulder (needs 2+ characters), dutch (at most once).
  Keep the same shot while the same character keeps talking; change it when the speaker changes. Calm, clear
  pictures: the viewer must always see who is talking and their hands. Never use extreme_closeup or dutch.
- "action" (what the focus character does): one of {list(KIT_ACTIONS)}. Use real actions on at least half the beats.
- "insert": on 2 or 3 beats (never the first), an ENGLISH description of a picture card: a THING only (an
  object, an animal, a place, food), never a person. No text in it.
- "event": a small icon, one of {list(KIT_EVENTS[kit_era(fmt)]) + ["none"]}. 2 to 4 per video.
- "focus": the character the camera looks at. "emotion": one of {E.EMOTIONS}
- Character look fields: gender male|female, shirt/pants/jacket/hat_color/hair_color as #hex colors
  (jacket may be null), hat one of {E.HATS}, hair one of {E.HAIRS}, mustache true/false, glasses true/false,
  build one of {list(E.BUILDS)}, prop one of {list(KIT_PROPS[kit_era(fmt)]) + ["none"]}.{E.role_hint()}
- Sri Lankan clothes ("role"): "villager" = sarong and banian (village men, a boutique mudalali, a fisherman),
  "elder" = sarong, long shirt and a shoulder cloth (grandfathers, wise old men), "villager_f" = redda hatte
  (village women, grandmothers: a short-sleeved flower-print blouse in a soft colour in "shirt", an ankle-length
  flower-print redda with a frill in a bright colour in "pants"), "teacher" = a teacher (women teachers automatically wear a saree). Give the
  sarong / saree its colour in "pants". Ordinary town people keep "none".
- Hair: "side_part" (men), "plait" (a long plait, girls and village women), "bun" (teachers, mothers).
- A beat may also have "prop" to hand the focus character a new item from that moment on (a kit thing, or the
  name of a thing from "new_props").

Return ONLY JSON:
{{"title": "max 6 Sinhala words", "hook": "2-5 Sinhala words", "hook_options": ["...", "...", "..."],
  "highlights": ["word"], "post_title": "...", "caption": "...", "hashtags": ["{PAGE_TAG}", "..."],
  "new_props": [],
  "cast": {{"Name": {{"gender": "male", "shirt": "#hex", "pants": "#hex", "jacket": null, "hat": "none",
            "hat_color": "#hex", "hair": "short", "hair_color": "#hex", "mustache": false, "glasses": false,
            "build": "average", "prop": "none", "role": "none"}}}},
  "scenes": [{{"place": "...", "light": "day", "characters": ["Name"],
              "beats": [{{"speaker": "narrator or a Name", "text": "...", "shot": "closeup", "focus": "Name", "emotion": "neutral", "action": "idle", "event": "none", "pause": false}}]}}]}}"""
    story = cb.gemini(prompt, temperature=1.0)
    story["theme"], story["format"] = theme, fmt
    note_marks(story)
    if story.get("scenes") and story["scenes"][-1].get("beats") and len(story["scenes"][-1]["beats"]) >= 2:
        story = punch_up(story)
    if idea:
        story["idea"] = idea.get("question", "")
    return story


def note_marks(story):
    """The writer's marks ("key": true, "found": true on one line each) are kept by the words of their lines:
    story["key_text"], story["found_text"]. The marks themselves are taken off the lines."""
    for name in ("key", "found"):
        hit = None
        for sc in story.get("scenes") or []:
            for b in (sc.get("beats") or []) if isinstance(sc, dict) else []:
                if isinstance(b, dict) and b.pop(name, None) is True and hit is None:
                    hit = str(b.get("text", "")).strip()
        if hit:
            story[f"{name}_text"] = hit
    return story


def marked_line(story, beats, name):
    """The number of the line the writer marked (None when he did not, or his line was changed since)."""
    want = str(story.get(f"{name}_text") or "").strip()
    return next((k for k, b in enumerate(beats) if want and str(b.get("text", "")).strip() == want), None)


def punch_up(story):
    """A comedy punch-up pass: writes funnier endings and keeps them only if clearly better."""
    sc = story["scenes"][-1]
    tail = sc["beats"][-2:]
    try:
        _QUALITY["on"] = False  # the big Lite quota
        r = cb.gemini(f"""You punch up the ending of a Sinhala comedy cartoon for Sri Lankan viewers.
{CAST}
{COMEDY}
Whole script: {json.dumps({k: story.get(k) for k in ("title", "scenes")}, ensure_ascii=False)}
The LAST TWO BEATS are: {json.dumps(tail, ensure_ascii=False)}
Write 4 alternative versions of these last two beats (same JSON fields, natural spoken Sinhala, max 8 words a
beat, same characters, it must still pay off the story and call back to the start). Then compare all 5 (the
original + your 4) and pick the one most likely to make Sri Lankans laugh out loud. Be honest: keep the original
if it is the best.
Return ONLY JSON: {{"best": 0, "why": "one sentence", "versions": [[beat, beat], [beat, beat], [beat, beat], [beat, beat]]}}
("best": 0 = the original, 1-4 = your versions)""", temperature=0.9)
        best = int(r.get("best", 0) or 0)
        versions = r.get("versions") or []
        if 1 <= best <= len(versions):
            new = [dict(old, **{k: v for k, v in nb.items() if k in ("text", "speaker", "focus", "emotion", "action",
                                                                     "event", "shot", "pause")})
                   for old, nb in zip(tail, versions[best - 1]) if isinstance(nb, dict) and nb.get("text")]
            if len(new) == len(tail):
                sc["beats"][-len(tail):] = new
                cb.log(f"Punch-up: new ending ({r.get('why', '')})")
                return story
        cb.log(f"Punch-up: kept the original ending ({r.get('why', '')})")
    except Exception as e:
        cb.log(f"Punch-up skipped ({e})")
    finally:
        _QUALITY["on"] = True
    return story


SERIES = {"Mahadenamutta": "මහදැනමුත්තාගේ සැලසුම්", "Andare": "අන්දරේගේ උපක්‍රම",
          "secret": "ඇත්ත හේතුව", "history": "කමලා මිස්ගේ ඉතිහාස පාඩම"}


def series_of(story):
    """Each video belongs to a series with a running number, so viewers can binge them on the page."""
    cast = story.get("cast") or {}
    if story.get("format") == "folk":
        return "Andare" if "Andare" in cast and "Mahadenamutta" not in cast else "Mahadenamutta" \
            if "Mahadenamutta" in cast else "Andare"
    return story.get("format") if story.get("format") in SERIES else None


def save_history(story):
    """The engine's history, plus the series name (for the running episode numbers)."""
    _engine["save_history"](story)
    if story.get("series"):
        hist = cb.load_history()
        if hist:
            hist[-1]["series"] = story["series"]
            cb.HISTORY_FILE.write_text(json.dumps(hist, ensure_ascii=False, indent=1))


def cold_read(story):
    """A viewer who knows nothing about the plan hears only the spoken lines once, like on Facebook, and says what
    happened and whether it was funny. The editor alone was too kind (a confusing story got 7/10)."""
    lines = "\n".join(f"{b['speaker'] if b['speaker'] != 'narrator' else 'කතාකරන්නා'}: {b['text']}"
                      for sc in story["scenes"] for b in sc["beats"])
    r = cb.gemini(f"""You are an ordinary Sri Lankan viewer (a 45-year-old aunty from Kurunegala) scrolling Facebook.
You hear this short Sinhala cartoon ONCE, without stopping, and you know nothing else about it:
{lines}
Answer honestly, as that viewer:
 "what_happened": the story in one simple sentence (English),
 "punchline": the joke at the end in your own words, or "" if there was no clear joke,
 "lost": every line you did not understand at once, or that made no sense (quote it), [] if none,
 "laugh": 1-10, would you really laugh out loud (1 = confused or bored, 5 = small smile, 8 = laughed),
 "rude": true if anything felt rude, mean, about death, or made fun of foreigners or any group,
 "share": 1-10, would you send it to a friend.
Return ONLY JSON: {{"what_happened": "", "punchline": "", "lost": [], "laugh": 0, "rude": false, "share": 0}}""", temperature=0.2)
    return r if isinstance(r, dict) else {}


def review_story(story):
    """The editor, director and safety reviewer, for Sri Lankan viewers and natural spoken Sinhala."""
    hooks = [h for h in [story.get("hook")] + list(story.get("hook_options") or [])
             if h and len(str(h).split()) <= HOOK_WORDS]  # the editor once chose an 8-word hook
    prompt = f"""You are a harsh Sri Lankan comedy editor, the director and the safety reviewer of a family-friendly
Sinhala cartoon page on Facebook. The video is simple cartoon animation with Sinhala captions of the spoken words.
Story:
{json.dumps({k: v for k, v in story.items() if k not in ("hook_options",)}, ensure_ascii=False)}

STORYBOARD (exactly what the viewer will see and hear, beat by beat):
{cb.storyboard(story)}

0. laugh 1-10: would an ordinary Sri Lankan watching on the bus LAUGH OUT LOUD (not just smile) at least twice?
   If the punchline needs ANY thinking to understand, laugh is at most 4.
   binge 1-10: after it ends, would they want to watch another video of these characters right away?
1. funny_score 1-10: how funny, surprising and satisfying it is for Sri Lankan viewers, and whether the first
   line would stop someone scrolling (7 = genuinely good; most drafts are 4-6).
2. clarity 1-10: watching ONLY the storyboard, would a viewer follow every beat? Name each problem and its fix.
   If the main funny object or the funny moment is only TALKED about and never seen (no insert, prop or
   event shows it), clarity is at most 5: name the insert to add.
3. sinhala 1-10: does every line sound like natural SPOKEN Sinhala from a Sri Lankan storyteller (10), or like
   literary Sinhala or a translation from English (below 6)? Latin letters in spoken text are a problem.
4. best_hook: which of these cover hooks would make the most Sri Lankans stop scrolling? {json.dumps(hooks, ensure_ascii=False)}
Set safe=false if anything touches religion, monks, politics, ethnic or caste jokes, mocks any community or
region, names or shows real people or brands, or is offensive or sexual.
For folk tales: set facts_ok=false if anything modern appears (cake, phones, vehicles, tea, money notes,
schools, electricity, plastic): folk tales live in the old kings' time.
For history videos also check, and set facts_ok=false if any fails:
 a) TIMELINE: every year, plant, crop, tool, building, piece of clothing and place fits that exact time.
 b) CHARACTER-ERA: every character belongs to that time (Mahadenamutta, Golaya, Golaya2 and Andare are folk-tale
    legends: in a history video facts_ok=false; Raja only before 1815).
 c) JOKE vs FACT: if a viewer could take something a character says for real history, facts_ok=false.
Set facts_ok=false if ANY factual or historical claim is wrong, doubtful, or a legend told as fact, or if the
"real reason" does not truly explain the exact thing shown (e.g. "air pressure lifts the bucket" for a bucket
pulled up a well by a rope is FALSE: the person's muscles lift it). Pseudo-science = facts_ok false
(for pure fiction with no factual claims, facts_ok=true).
Return ONLY JSON: {{"laugh": 0, "binge": 0, "funny_score": 0, "clarity": 0, "sinhala": 0, "best_hook": "", "safe": true, "facts_ok": true,
  "problems": ["beat N: what is unclear or unnatural and how to fix it"], "reason": "one short sentence"}}"""
    r = cb.gemini(prompt, temperature=0.2)

    def num(k, default=0):
        try:
            return int(round(float(r.get(k, default))))
        except (TypeError, ValueError):
            return default
    funny, clarity, natural = num("funny_score"), num("clarity", 10), num("sinhala", 10)
    laugh, binge = num("laugh", funny), num("binge", funny)
    funny = min(funny, round((laugh + binge) / 2 + 0.01))
    best = str(r.get("best_hook") or "").strip().strip('"')
    match = next((h for h in hooks if h.strip() == best), None)
    if match and match != story.get("hook"):
        cb.log(f"Hook chosen by the editor: {match}")
        story["hook"] = match
    problems = r.get("problems") or []
    problems = [problems] if isinstance(problems, str) else problems
    problems = [str(p) for p in problems if str(p).strip()][:5]
    reason = (f"funny {funny} (laugh {laugh}, binge {binge}), clarity {clarity}, sinhala {natural}. "
              f"{r.get('reason', '')}")
    if problems and min(clarity, natural) < 8:
        reason += " FIX: " + " | ".join(problems)
    r["funny_score"] = min(funny, clarity, natural)
    try:
        q, _QUALITY["on"] = _QUALITY["on"], False  # the small, plentiful model is enough to be a viewer
        try:
            viewer = cold_read(story)
        finally:
            _QUALITY["on"] = q
        lost = [str(x) for x in (viewer.get("lost") or []) if str(x).strip()][:3]
        v_laugh = int(round(float(viewer.get("laugh") or 0)))
        cb.log(f"Cold viewer: laugh {v_laugh}{', RUDE' if viewer.get('rude') is True else ''}, understood: {viewer.get('what_happened', '')} | "
               f"punchline: {viewer.get('punchline', '') or 'NONE'} | lost on: {lost or 'nothing'}")
        cap = v_laugh  # the viewer must really laugh (8+) for a story to pass on its own
        if viewer.get("rude") is True:
            cap = min(cap, 3)
            reason += " FIX: a viewer found it rude or mean (insult, death, or a joke about foreigners); remove that."
        if not str(viewer.get("punchline") or "").strip():
            cap = min(cap, 4)
            reason += " FIX: the viewer found no clear joke at the end; make the last line one clear punchline."
        if lost:
            cap = min(cap, 8 - len(lost))
            reason += " FIX: a first-time viewer did not understand: " + " | ".join(lost)
        r["funny_score"] = min(r["funny_score"], cap)
        story["viewer_first_time"] = viewer
    except Exception as e:
        cb.log(f"Cold viewer test skipped ({e})")
    try:
        q, _QUALITY["on"] = _QUALITY["on"], False
        try:
            kit = kit_check(story)
        finally:
            _QUALITY["on"] = q
        m = int(round(float(kit.get("match") or 10)))
        gaps = [str(x) for x in (kit.get("not_shown") or []) if str(x).strip()][:3]
        cb.log(f"Kit check: {m}/10 can be shown" + (f" | not shown: {gaps}" if gaps else ""))
        if m < 7:  # the story talks about things the video cannot show: it must be told another way
            r["funny_score"] = min(r["funny_score"], 6 if m >= 5 else 4)
            reason += (" FIX (the video cannot show this): " + " | ".join(gaps)
                       + " HOW: " + str(kit.get("fix") or "tell it with the narrator and a picture card of the thing"))
        story["kit_check"] = {"match": m, "not_shown": gaps}
    except Exception as e:
        cb.log(f"Kit check skipped ({e})")
    r["reason"] = reason
    return r


def revise_story(story, note):
    out = _revise_story(story, note)
    if isinstance(out, dict) and story.get("new_props") and not out.get("new_props"):
        out["new_props"] = story["new_props"]  # the reviser left the list out: the things are still needed
    return out


def _revise_story(story, note):
    return _engine["revise_story"](story, note + " | Keep every spoken line, the hook and the caption in natural "
                                   "SPOKEN Sinhala (Sinhala script, no Latin letters, spoken verb forms), max 8 "
                                   "Sinhala words per beat, Sri Lankan setting, no religion or politics. "
                                   "The video can only show: " + ", ".join(KIT_ACTIONS) + "; things in a hand: "
                                   + ", ".join(list(KIT_PROPS[kit_era(story.get("format", "folk"))])
                                               + [n for n in (story.get("new_props") or {})
                                                  if isinstance(story.get("new_props"), dict)])
                                   + " (keep the \"new_props\" list as it is); and picture "
                                   "cards of THINGS (never people). What people cannot do on screen ("
                                   + KIT_CANNOT[:150] + "...) is said by the narrator while a picture card shows "
                                   "the thing or the result.")


FOLK_ONLY = {"Mahadenamutta", "Golaya", "Golaya2", "Andare", "Mudalali"}  # legends: never in a history video


FOREIGN = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u0900-\u0D7F\u0E00-\u0FFF]")  # Arabic, Indic (not Sinhala), Thai...


HOOK_WORDS = 5  # the hook is the big title on the cover and over the first seconds: 9 words filled 3 lines


def short_hook(story):
    """Keeps the hook to 5 words: a shorter one of the writer's own options, else its first 5 words."""
    opts = [str(h).strip() for h in list(story.get("hook_options") or []) if str(h or "").strip()]
    story["hook_options"] = [h for h in opts if len(h.split()) <= HOOK_WORDS]
    hook = str(story.get("hook") or "").strip()
    if len(hook.split()) > HOOK_WORDS:
        short = [h for h in opts if len(h.split()) <= HOOK_WORDS]
        title = str(story.get("title") or "").strip()
        story["hook"] = (short[0] if short else title if title and len(title.split()) <= HOOK_WORDS
                         else " ".join(hook.split()[:HOOK_WORDS]).rstrip(",;:-") + "...")
        cb.log(f"Hook too long ({len(hook.split())} words): now '{story['hook']}'")
    return story


def proud_answer(story):
    """The series' punchline is the proud answer with the master's own words ("ඔබතුමා කිව්වේ ... කියලනේ!"). The
    editor's polish once dropped it for a new ending (owner's reel, 5 Dec 2026: "wash everything" ended on "we threw
    the water in the yard"): if no line says it, it is added as the last line, by a disciple."""
    theme = str(story.get("theme") or "")
    ready = ready_script(theme)
    said = lambda st: [(b.get("speaker"), b.get("text")) for sc in st.get("scenes") or [] for b in sc.get("beats") or []]
    if ready and said(ready) == said(story):  # a ready script, line for line (the button after its proud answer
        return story                          # too): nothing is cut or added
    joke = next((j for j in all_jokes() if theme.startswith("classic: ") and j[:60] in theme), None)
    if not joke:
        return story
    m = re.search(r"Proud answer[^']*'([^']+)'", joke)
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    if m:
        # The punchline comes last: the polish once added "now let us be guests there and sit on it!" after it
        # (6 Dec 2026). Only ONE short reply of the master may follow a disciple's proud answer.
        last = story["scenes"][-1]["beats"]
        p = max((k for k, x in enumerate(last) if "කිව්වේ" in x.get("text", "")
                 and x.get("speaker") in ("Golaya", "Golaya2")), default=None)
        if p is not None:
            keep = [x for x in last[p + 1:] if x.get("speaker") == "Mahadenamutta"][:1]
            if len(keep) != len(last) - p - 1:
                del last[p + 1:]
                last.extend(keep)
                cb.log("Lines after the proud answer were cut: the punchline comes last")
            return story
    if not m or any("කිව්වේ" in b.get("text", "") for b in beats[-3:]):
        return story
    last = story["scenes"][-1]
    chars = last.setdefault("characters", [])
    who = next((n for n in ("Golaya", "Golaya2") if n in chars), None)
    if who is None:
        if len(chars) >= 3 or "Golaya" not in story.get("cast", {}):
            return story
        chars.append("Golaya")
        who = "Golaya"
    line = re.sub(r"\s+", " ", m.group(1)).strip()
    reac = {n: "angry" if n == "Mahadenamutta" else "smug" for n in chars if n != who}
    last["beats"].append({"speaker": who, "text": line, "shot": "closeup", "focus": who, "emotion": "smug",
                          "action": "shrug", "event": "none", "pause": True, "reactions": reac})
    cb.log(f"The proud answer was missing: added as the last line ({who}: {line})")
    return story


def validate(story):
    cast = story.get("cast") or {}
    for sc in story.get("scenes") or []:  # Gemini once put Arabic letters inside a Sinhala word ("ගැااුවා")
        for b in sc.get("beats") or []:
            if FOREIGN.search(b.get("text", "")):
                bad, b["text"] = b["text"], re.sub(r"\s+", " ", FOREIGN.sub("", b["text"])).strip()
                try:
                    fixed = str(cb.gemini(f"""This spoken Sinhala line has broken letters: {bad}
Rewrite it as correct, natural spoken Sinhala with the same meaning (Sinhala script only).
Return ONLY JSON: {{"text": ""}}""", temperature=0.2).get("text", "")).strip()
                    if fixed and not FOREIGN.search(fixed):
                        b["text"] = fixed
                        cb.log(f"Fixed broken letters: {bad} -> {fixed}")
                except Exception:
                    pass
    for k in ("hook", "title"):
        if isinstance(story.get(k), str):
            story[k] = FOREIGN.sub("", story[k])
    short_hook(story)
    pass  # (the post's first line is added by post_text() in add_inserts, once the story is final)
    for sc in story.get("scenes") or []:  # whoever speaks must be on screen (the engine keeps only 3)
        talk = []
        for b in sc.get("beats") or []:
            if b.get("speaker") in cast and b["speaker"] not in talk:
                talk.append(b["speaker"])
        if len(talk) > 3:
            raise ValueError(f"{len(talk)} characters speak in one scene (max 3): writing again")
        listed = [c for c in sc.get("characters") or [] if c in cast]
        sc["characters"] = (talk + [c for c in listed if c not in talk])[:3]
        if os.getenv("HAPAN_STAGE") != "old" and sc["characters"]:
            import hapan_sets
            shift = hapan_sets.stage_shift(sc.get("place", ""), old_times=story.get("format") == "folk")
            sc["positions"] = [min(0.88, max(0.12, p + shift)) for p in STAGE_POS[len(sc["characters"])]]
    picture_rules(story)
    lead = star_of(story.get("theme")) if story.get("format") != "history" else None
    if lead and lead not in cast:
        raise ValueError(f"the topic '{story.get('theme')}' needs {lead} as the lead, but he/she is not in it: writing again")
    modern = {"Sunil", "Kamala"} & set(cast)
    if story.get("format") == "folk" and modern:
        raise ValueError(f"{', '.join(sorted(modern))} (today's characters) in an old-times folk tale: writing again")
    if story.get("format") == "history" and FOLK_ONLY & set(cast):
        raise ValueError("folk-tale characters (" + ", ".join(sorted(FOLK_ONLY & set(cast)))
                         + ") in a history story: rejected, writing again")
    for name in list(cast):
        if name in FOLK_CAST:  # the folk characters always look the same
            prop = (cast[name] or {}).get("prop") or "none"
            if name == "Mahadenamutta":  # always his walking stick (the writer once gave him a torch)
                prop = "walking_stick"
            if name == "Raja" and prop not in ROYAL_PROPS:  # the king holds royal things only: his kastane
                prop = "kastane"
            cast[name] = {**FOLK_CAST[name], "prop": prop}
        elif isinstance(cast[name], dict):
            sl_role(cast[name])
    era = kit_era(story.get("format", "folk"))
    if focus_on() and story.get("format") == "folk" and not str(story.get("theme", "")).startswith("demo:"):
        others = [n for n in cast if n in FOLK_CAST and n not in FOCUS_CAST] + \
                 [n for n in ("Sunil", "Kamala") if n in cast]
        if others:
            raise ValueError(f"{', '.join(others)} in the Mahadenamutta series (only him and the disciples): writing again")
        if "Mahadenamutta" not in cast:
            raise ValueError("the Mahadenamutta series without Mahadenamutta: writing again")
        n = sum(len(sc.get("beats") or []) for sc in story.get("scenes") or [])
        if n < (3 if story.get("talk") else 6):  # (a hand-written clever sketch may be as short as a retort)
            raise ValueError(f"only {n} lines (the series needs 7 to 10: the order, the repeat, what they did, the "
                             f"discovery, the proud answer): writing again")
        proud_answer(story)
    extras = [n for n in cast if n not in FOLK_CAST]
    if era == "old" and len(extras) > 1:
        raise ValueError(f"{len(extras)} extra people ({', '.join(extras)}): the kit allows one, writing again")
    read_new_props(story)
    story = _engine["validate"](story)
    for name, look in story["cast"].items():  # only things from the kit in a hand
        own = {"Mahadenamutta": "walking_stick", "Raja": "kastane"}.get(name)
        if look.get("prop") not in KIT_PROPS[era] and look.get("prop") not in (own, "none") and look.get("role") != "kandyan_king":
            look["prop"] = "none"
    import hapan_sets
    for sc in story["scenes"]:  # only places, things and icons from the kit
        key = hapan_sets.kit_place(sc.get("place", ""), old_times=era == "old")
        if key is None or (focus_on() and era == "old" and key not in FOCUS_SETS):
            cb.log(f"Place not in the kit: '{sc.get('place')}' -> old village road")
            sc["place"] = "old village road"
        for b in sc["beats"]:
            if b.get("prop") and b["prop"] not in KIT_PROPS[era] and b["prop"] not in ROYAL_PROPS \
                    and b["prop"] not in MADE_SPECS:
                b.pop("prop")
            if b.get("event") not in KIT_EVENTS[era]:
                b["event"] = "none"
            if b.get("action") not in KIT_ACTIONS:
                b["action"] = "idle"
    for sc in story["scenes"]:  # the owner: facepalm looks like hitting the head; extreme close-ups cut the hands
        for b in sc["beats"]:
            if b.get("action") == "facepalm":
                b["action"] = "shrug"
            if b.get("shot") in ("extreme_closeup", "dutch"):
                b["shot"] = "medium"
    kings = {n for n, l in story["cast"].items() if l.get("role") == "kandyan_king"}
    for n in kings:  # any king on this page carries royal things only
        if story["cast"][n].get("prop") not in ROYAL_PROPS:
            story["cast"][n]["prop"] = "kastane"
    for sc in story["scenes"]:  # the king keeps his dignity: a calm face instead of a grin, no ordinary objects
        for b in sc["beats"]:
            if b.get("focus") in kings and b.get("emotion") == "happy":
                b["emotion"] = "neutral"
            if b.get("focus") in kings and b.get("action") in ("facepalm", "dizzy", "fall", "celebrate", "jump",
                                                                 "run", "tremble", "pull"):
                b["action"] = "idle"  # no slapstick for the king: he stands still and stares
            if b.get("focus") in kings and b.get("prop") and b["prop"] not in ROYAL_PROPS:
                b["prop"] = "kastane"
    for name, look in story["cast"].items():
        beautify(name, look)
    picture_rules(story)  # once more: the engine's own check may have changed a shot
    _ERA["old"] = story.get("format") == "folk"
    key = series_of(story)
    if key and not story.get("series"):  # kept for the history only (owner: no "මහදැනමුත්තාගේ සැලසුම් #7" line)
        story["series"] = key
    tags = [t if t.startswith("#") else "#" + t for t in (str(x).strip().replace(" ", "") for x in story["hashtags"]) if t]
    if focus_on() and story.get("format") == "folk":  # 3 relevant tags: more do nothing on Facebook (2026)
        story["hashtags"] = [PAGE_TAG, "#Mahadenamutta", "#SinhalaCartoon"]
    else:
        story["hashtags"] = [PAGE_TAG] + [t for t in tags if t != PAGE_TAG and re.fullmatch(r"#[A-Za-z0-9_]+", t)][:2]
    return story


# ----------------------------------------------------------------- voices: 1 male + 1 female Sinhala voice
def assign_voices(story):
    """Narrator = Sameera at his own pitch; characters are moved up or down so nobody sounds like the narrator."""
    v = cb.VOICES["sinhala"]
    voices = {"narrator": (v["narrator"], "+0Hz")}
    steps = {"male": ["+30Hz", "-30Hz", "+55Hz"], "female": ["+0Hz", "+30Hz", "-20Hz"]}
    used = {"male": 0, "female": 0}
    for name, look in story["cast"].items():
        g = look["gender"]
        pitch = steps[g][used[g] % 3]
        if look.get("build") == "kid":
            pitch = "+70Hz" if g == "male" else "+45Hz"
        used[g] += 1
        voices[name] = (v[g][0], pitch)
    return voices


# ----------------------------------------------------------------- Sinhala text
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssinhala/NotoSansSinhala%5Bwdth%2Cwght%5D.ttf"
FONT_FILE = "NotoSansSinhala-ExtraBold.ttf"
FONT_WEIGHT = 800
_FONT = {}


def ensure_fonts():
    """Noto Sans Sinhala ExtraBold (also has Latin letters and digits). Download -> fixed weight -> cached."""
    if "path" in _FONT:
        return _FONT["path"]
    cb.FONT_DIR.mkdir(exist_ok=True)
    static = cb.FONT_DIR / FONT_FILE
    if not static.exists():
        try:
            var = cb.FONT_DIR / "NotoSansSinhala-Variable.ttf"
            if not var.exists():
                r = requests.get(FONT_URL, timeout=60)
                r.raise_for_status()
                var.write_bytes(r.content)
            from fontTools.ttLib import TTFont
            from fontTools.varLib.instancer import instantiateVariableFont
            instantiateVariableFont(TTFont(str(var)), {"wght": FONT_WEIGHT, "wdth": 100}).save(str(static))
        except Exception as e:
            cb.log(f"Sinhala font download failed ({e}), using the system Sinhala font")
    if static.exists():
        path = str(static)
    else:
        import glob
        hits = sorted(glob.glob("/usr/share/fonts/**/NotoSansSinhala*Bold*.ttf", recursive=True))
        path = hits[0] if hits else _engine["ensure_fonts"]()
    if not features.check("raqm"):
        cb.log("WARNING: Pillow has no libraqm, Sinhala letters may join wrongly")
    cb.log(f"Caption font: {os.path.basename(str(path))}")
    _FONT["path"] = path
    return path


def glen(word):
    """Visible letters in a word: Sinhala vowel signs and joiners do not count."""
    return sum(1 for c in word if not unicodedata.category(c).startswith("M") and c not in "‌‍")


def _clean(w):
    return w.strip(".,!?;:\"'()‘’“”…-").lower()


def word_set(text):
    """Words for the 'too similar to an old story' check (Sinhala vowel signs must not split words)."""
    return {w for w in (_clean(x) for x in str(text).split()) if glen(w) > 2}


# How captions and the hook look on this page (chosen by the owner from previews)
# Option "C", chosen by the owner on 1 Dec 2026 (A = old Toon Twist style, B = the stickman brief's 62 px)
CAPTION_SIZE = 72      # px on a 1080x1920 video
CAPTION_WORDS = 2      # up to this many words on screen at once (owner: 2, so they move with the voice)
CAPTION_LETTERS = 13   # ...if together they have at most this many visible letters
CAPTION_Y = float(os.getenv("CAPTION_Y") or 0.78)  # height on screen (GitHub variable CAPTION_Y; 0.80 = lower)
HOOK_ON_SCREEN = True  # the hook words also appear big at the top for the first 2.5 seconds


CAPTION_DROP = ".,:;\"'‘’“”…-–—()"  # on screen only "!" and "?" are kept; the voice still uses all punctuation


def caption_word(w):
    """A word as shown in the captions: no full stops, commas, colons, quotes or dots (Sinhala captions look
    cleaner without them); "!" and "?" stay because they carry the feeling."""
    return w.strip(CAPTION_DROP).replace("...", "").replace("…", "")


def caption_chunks(beats):
    """A few words per caption, like popular shorts; Sinhala words are long, so groups only of short words."""
    chunks = []
    for b in beats:
        ws = b["words"]
        i = 0
        while i < len(ws):
            take = 1
            while (take < CAPTION_WORDS and i + take < len(ws)
                   and sum(glen(w[2]) for w in ws[i:i + take + 1]) <= CAPTION_LETTERS):
                take += 1
            group = ws[i:i + take]
            text = " ".join(t for t in (caption_word(w) for _, _, w in group) if t)
            if text:
                chunks.append({"start": group[0][0], "end": group[-1][1], "text": text})
            i += take
        if chunks:
            chunks[-1]["end"] = max(chunks[-1]["end"], b["end"])
    return chunks


class SinhalaCaptions(cb.Captions):
    """Toon Twist captions (white, thick outline, yellow key words) sized and spaced for Sinhala letters."""
    SIZE, HOOK_SIZES, STROKE, HOOK_STROKE = 84, (112, 100, 90, 80, 70), 9, 13

    def __init__(self, font_path, highlights=()):
        self.SIZE = CAPTION_SIZE
        super().__init__(font_path, highlights)
        layout = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
        self.path, self.layout = font_path, layout
        self.font = self._font(self.SIZE)
        self.hl = {_clean(w) for w in highlights if _clean(w)}

    def _font(self, size):
        return ImageFont.truetype(self.path, size, layout_engine=self.layout) if self.path else ImageFont.load_default(size)

    def _is_key(self, word):
        w = _clean(word)
        if not w:
            return False
        if w in self.hl or any(ch.isdigit() for ch in w):
            return True
        # Sinhala adds endings to words ("කරන්ට්" -> "කරන්ට්එක", "බස්" -> "බස්එකේ"): match on the stem
        return any(glen(h) >= 3 and (w.startswith(h) or h.startswith(w) and glen(w) >= 3) for h in self.hl)

    def surface(self, text):
        if text not in self.cache:
            words = text.split()
            for size in (self.SIZE, int(self.SIZE * 0.9), int(self.SIZE * 0.8), int(self.SIZE * 0.7)):  # fit the screen
                fnt = self._font(size)
                stroke = max(5, round(self.STROKE * size / 84))
                gap = cb.word_gap(fnt, stroke)
                widths = [fnt.getlength(w) for w in words]
                tw = int(sum(widths) + gap * (len(words) - 1)) + 80
                if tw <= cb.W - 60:
                    break
            asc, desc = fnt.getmetrics()
            hgt = asc + desc + 2 * stroke + 30
            img = Image.new("RGBA", (max(tw, 10), hgt), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            x, y = 40, hgt // 2
            for w, ww in zip(words, widths):
                d.text((x + 4, y + 6), w, font=fnt, anchor="lm", fill=(0, 0, 0, 120))
                d.text((x, y), w, font=fnt, anchor="lm", fill=cb.YELLOW if self._is_key(w) else "white",
                       stroke_width=stroke, stroke_fill=(20, 20, 30))
                x += ww + gap
            self.cache[text] = cb.pil_to_surface(img)
        return self.cache[text]

    def label(self, text):
        """A name tag at the top (a place, a person, a year, "සරන්දීබ් = ලංකාව"): the key fact of the moment,
        so viewers follow the story even without sound."""
        key = ("LABEL", text)
        if key not in self.cache:
            fnt = self._font(74)
            pad_x, pad_y = 44, 22
            w = int(fnt.getlength(text)) + 2 * pad_x
            asc, desc = fnt.getmetrics()
            h = asc + desc + 2 * pad_y
            img = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((8, 14, w + 8, h + 14), radius=22, fill=(0, 0, 0, 90))           # soft shadow
            d.rounded_rectangle((4, 4, w + 4, h + 4), radius=22, fill=(52, 30, 74, 245),
                                outline=(242, 190, 66, 255), width=6)
            d.text((4 + w / 2, 4 + h / 2), text, font=fnt, anchor="mm", fill=(255, 236, 170))
            self.cache[key] = cb.pil_to_surface(img)
        return self.cache[key]

    def hook(self, text):
        """The cover words (Sinhala has no capitals; taller lines for the vowel signs above and below)."""
        key = ("HOOK", text, _COLD["drop"])
        if key not in self.cache:
            for max_lines in (2, 3):  # two big lines read best; three only when the words need it
                for size in self.HOOK_SIZES:
                    fnt = self._font(size)
                    stroke = max(8, round(self.HOOK_STROKE * size / self.HOOK_SIZES[0]))
                    gap = cb.word_gap(fnt, stroke)
                    lines = cb.wrap_spaced(text.split(), fnt, gap, cb.W - 120)
                    if len(lines) <= max_lines and (max_lines == 3 or size >= 90):
                        break
                if len(lines) <= max_lines and (max_lines == 3 or size >= 90):
                    break
            asc, desc = fnt.getmetrics()
            lh = int((asc + desc) * 1.05)
            img = Image.new("RGBA", (cb.W, lh * len(lines) + 80), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            for k, ln in enumerate(lines):
                y = 40 + k * lh + lh // 2
                widths = [fnt.getlength(w) for w in ln]
                x = cb.W / 2 - (sum(widths) + gap * (len(ln) - 1)) / 2
                for w, ww in zip(ln, widths):
                    d.text((x + 6, y + 8), w, font=fnt, anchor="lm", fill=(0, 0, 0, 140))
                    d.text((x, y), w, font=fnt, anchor="lm", fill=cb.YELLOW if k % 2 == 0 else "white",
                           stroke_width=stroke, stroke_fill=(15, 15, 25))
                    x += ww + gap
            if _COLD["drop"]:  # the cold open with a picture card: the engine centres this picture at 14% of the
                low = int(cb.H * _COLD["drop"])  # height, so the words are drawn that much below its middle (and a
                tall = Image.new("RGBA", (cb.W, img.height + 2 * low), (0, 0, 0, 0))  # little left: its tilt
                tall.paste(img, (-int(low * 0.04), 2 * low))                          # swings them right)
                img = tall
            self.cache[key] = cb.pil_to_surface(img)
        return self.cache[key]


def _draw_andare_cap(ctx, look, cy, R):
    """Andare's flat round cap (like his statue): a low band that widens to a flat top, with a rim line."""
    col = cb.hex_rgb(look.get("hat_color"), (0.7, 0.13, 0.16))
    dark = tuple(c * 0.7 for c in col)
    ink = cb.OUTLINE
    base, top = cy - R * 0.62, cy - R * 1.02
    ctx.save()
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)

    def outline(fill, width):
        ctx.set_source_rgb(*fill)
        ctx.fill_preserve()
        ctx.set_source_rgb(*ink)
        ctx.set_line_width(width)
        ctx.stroke()
    ctx.move_to(-R * 0.82, base)  # the band, widening upward
    ctx.curve_to(-R * 0.9, base - R * 0.15, -R * 0.98, top + R * 0.12, -R * 1.0, top)
    ctx.line_to(R * 1.0, top)
    ctx.curve_to(R * 0.98, top + R * 0.12, R * 0.9, base - R * 0.15, R * 0.82, base)
    ctx.curve_to(R * 0.4, base + R * 0.1, -R * 0.4, base + R * 0.1, -R * 0.82, base)
    ctx.close_path()
    outline(col, R * 0.05)
    ctx.save()  # the flat top, seen a little from above
    ctx.translate(0, top)
    ctx.scale(1, 0.2)
    ctx.arc(0, 0, R * 1.0, 0, 2 * math.pi)
    ctx.restore()
    outline(dark, R * 0.045)
    ctx.move_to(-R * 0.86, base - R * 0.14)  # a stitched rim line
    ctx.curve_to(-R * 0.4, base - R * 0.04, R * 0.4, base - R * 0.04, R * 0.86, base - R * 0.14)
    ctx.set_source_rgb(*dark)
    ctx.set_line_width(R * 0.04)
    ctx.stroke()
    ctx.restore()


def draw_hat(ctx, look, cy, R, face):
    """The Kandyan crown: a red cap with a raised front peak and pointed side corners, gold trim, gold dots and a
    jewel. Every other hat is drawn by the engine as before."""
    if look.get("hat") == "andare_cap":
        return _draw_andare_cap(ctx, look, cy, R)
    if look.get("hat") != "kandyan":
        return _engine["draw_hat"](ctx, look, cy, R, face)
    red = cb.hex_rgb(look.get("hat_color"), (0.7, 0.13, 0.16))
    gold, ink = (0.96, 0.78, 0.25), cb.OUTLINE
    base, top = cy - R * 0.5, cy - R * 0.98
    ctx.save()
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.move_to(-R * 0.98, base)  # the outline: corners flaring out to the sides, a dip, the raised front peak
    ctx.curve_to(-R * 1.1, base - R * 0.2, -R * 1.25, top + R * 0.05, -R * 1.32, top - R * 0.02)
    ctx.curve_to(-R * 0.9, top - R * 0.08, -R * 0.5, top - R * 0.02, -R * 0.3, top - R * 0.12)
    ctx.line_to(0, top - R * 0.5)
    ctx.line_to(R * 0.3, top - R * 0.12)
    ctx.curve_to(R * 0.5, top - R * 0.02, R * 0.9, top - R * 0.08, R * 1.32, top - R * 0.02)
    ctx.curve_to(R * 1.25, top + R * 0.05, R * 1.1, base - R * 0.2, R * 0.98, base)
    ctx.curve_to(R * 0.5, base + R * 0.08, -R * 0.5, base + R * 0.08, -R * 0.98, base)
    ctx.close_path()
    path = ctx.copy_path()
    ctx.set_source_rgb(*red)
    ctx.fill_preserve()
    ctx.set_source_rgb(*gold)  # gold edging just inside the outline
    ctx.set_line_width(R * 0.1)
    ctx.stroke()
    ctx.append_path(path)
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(R * 0.045)
    ctx.stroke()
    ctx.set_source_rgb(*gold)  # gold dots and rings
    for x, y in ((-0.7, -0.2), (-0.45, -0.3), (0.45, -0.3), (0.7, -0.2), (-0.95, -0.42), (0.95, -0.42),
                 (-0.22, -0.12), (0.22, -0.12)):
        ctx.arc(R * x, base + R * y, R * 0.045, 0, 2 * math.pi)
        ctx.fill()
    for x in (-0.62, 0.62):
        ctx.arc(R * x, base - R * 0.27, R * 0.09, 0, 2 * math.pi)
        ctx.set_line_width(R * 0.03)
        ctx.stroke()
    ctx.arc(0, base - R * 0.4, R * 0.16, 0, 2 * math.pi)  # the jewel at the front
    ctx.set_source_rgb(*gold)
    ctx.fill_preserve()
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(R * 0.035)
    ctx.stroke()
    ctx.arc(0, base - R * 0.4, R * 0.07, 0, 2 * math.pi)
    ctx.set_source_rgb(0.75, 0.1, 0.15)
    ctx.fill()
    ctx.move_to(0, top - R * 0.5)  # the little gold finial on the peak
    ctx.line_to(-R * 0.07, top - R * 0.62)
    ctx.line_to(0, top - R * 0.74)
    ctx.line_to(R * 0.07, top - R * 0.62)
    ctx.close_path()
    ctx.set_source_rgb(*gold)
    ctx.fill_preserve()
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(R * 0.03)
    ctx.stroke()
    ctx.restore()


ROYAL_PROPS = {"kastane", "scroll", "flag", "shield"}  # a king never holds ordinary things (phones, mugs, brooms...)


def _p_kastane(ctx, t):  # drawn by draw_prop() below
    pass


def _draw_kastane(ctx, hand, elbow, face):
    """The king's kastane: a curved sword in a carved dark scabbard with gold bands, a gold hilt with a knuckle guard
    and a curling lion-head pommel. Arm down: held across the body like a royal staff; arm up: raised."""
    hx, hy = hand
    f = 1 if face >= 0 else -1
    if hy < elbow[1] + 30:  # arm out or up (hand not below the elbow): held upright like a sceptre
        ang = -math.pi / 2 - 0.15 * f
    else:  # across the body, toward the middle, slightly tilted
        ang = math.pi + 0.12 if f > 0 else -0.12
    gold, ink, wood = (0.96, 0.78, 0.25), cb.OUTLINE, (0.33, 0.22, 0.17)
    ctx.save()
    ctx.translate(hx, hy)
    ctx.rotate(ang)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)

    def shape(draw, fill, width=5):
        draw()
        ctx.set_source_rgb(*fill)
        ctx.fill_preserve()
        ctx.set_source_rgb(*ink)
        ctx.set_line_width(width)
        ctx.stroke()
    # the scabbard: curving gently, ending in a curl
    def scabbard():
        ctx.move_to(26, -13)
        ctx.curve_to(110, -20, 190, -16, 252, -34)
        ctx.curve_to(272, -40, 284, -26, 270, -16)
        ctx.curve_to(200, 2, 110, 12, 26, 13)
        ctx.close_path()
    shape(scabbard, wood)
    ctx.set_source_rgba(0.6, 0.45, 0.35, 0.8)  # carving
    ctx.set_line_width(2.5)
    for x in range(60, 230, 26):
        ctx.move_to(x, -8)
        ctx.curve_to(x + 8, -16, x + 16, 0, x + 22, -6)
        ctx.stroke()
    for x in (40, 150, 240):  # gold bands
        shape(lambda x=x: (ctx.rectangle(x - 6, -17 - (x - 40) * 0.04, 12, 32), None), gold, 3)
    # the hilt: grip, knuckle guard and the curling pommel
    shape(lambda: (ctx.rectangle(-26, -9, 52, 18), None), gold, 4)
    def guard():
        ctx.move_to(26, -12)
        ctx.curve_to(10, -40, -30, -40, -40, -14)
        ctx.line_to(-32, -10)
        ctx.curve_to(-24, -30, 6, -30, 18, -10)
        ctx.close_path()
    shape(guard, gold, 4)
    def pommel():
        ctx.arc(-44, 0, 15, 0, 2 * math.pi)
    shape(pommel, gold, 4)
    ctx.arc(-44, 0, 6, 0, 2 * math.pi)
    ctx.set_source_rgb(0.75, 0.1, 0.15)
    ctx.fill()
    ctx.move_to(-58, 2)  # the little curl of the lion's mane
    ctx.curve_to(-72, 10, -64, 26, -52, 18)
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(5)
    ctx.stroke()
    ctx.restore()


def _p_walking_stick(ctx, t):  # drawn by draw_prop() below, which knows where the floor is
    pass


def _draw_door(ctx, hand, face):
    """A whole wooden house door taken off its hinges, held upright by its edge beside the person (owner: "a
    picture of the disciple carrying the door would be lovely" - the Look after the door tale)."""
    hx, hy = hand
    if hy > -60:  # sitting on the floor: the door is not drawn
        return
    f = 1 if face >= 0 else -1
    w, top, bot = 210.0, -500.0, -14.0  # a real house door standing on the ground beside him, his hand on its edge
    x0, x1 = hx - f * 18, hx - f * 18 + f * w
    left, right = min(x0, x1), max(x0, x1)
    wood, dark, ink = (0.62, 0.38, 0.18), (0.45, 0.26, 0.11), cb.OUTLINE
    ctx.save()
    ctx.rectangle(left, top, right - left, bot - top)
    cb.fill_stroke(ctx, wood, 6)
    for k in (0.33, 0.66):  # planks
        xx = left + (right - left) * k
        ctx.move_to(xx, top + 6)
        ctx.line_to(xx, bot - 6)
    ctx.set_source_rgb(*dark)
    ctx.set_line_width(3)
    ctx.stroke()
    for yy in (top + 70, bot - 70):  # the two cross battens
        ctx.rectangle(left + 8, yy - 11, right - left - 16, 22)
        cb.fill_stroke(ctx, dark, 4)
    ctx.arc(x1 - f * 22, (top + bot) / 2, 9, 0, 2 * math.pi)  # the round iron ring handle
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(5)
    ctx.stroke()
    for yy in (top + 60, bot - 60):  # the hinges on the edge he holds
        ctx.rectangle(x0 - 6 if f > 0 else x0 - 22, yy - 8, 28, 16)
        cb.fill_stroke(ctx, (0.25, 0.25, 0.28), 3)
    ctx.restore()
    ctx.arc(hx, hy, 15, 0, 2 * math.pi)  # the hand over the door's edge
    cb.fill_stroke(ctx, ink, 2)


def _draw_closed_umbrella(ctx, hand, face):
    """A big black umbrella, rolled up tight, held by its hooked handle and pointing at the ground (the joke
    "take the umbrella": he took it, he never opened it)."""
    hx, hy = hand
    if hy > -60:
        return
    ink = cb.OUTLINE
    tip = (hx + (8 if face >= 0 else -8), -12.0)
    ctx.save()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(hx, hy - 6)  # the hooked wooden handle above the fist
    ctx.curve_to(hx, hy - 46, hx + 34, hy - 46, hx + 34, hy - 22)
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(14)
    ctx.stroke_preserve()
    ctx.set_source_rgb(0.42, 0.26, 0.14)
    ctx.set_line_width(8)
    ctx.stroke()
    top, bot = hy + 26, tip[1] - 40  # the rolled canopy: a long slim cone, tied in the middle
    ctx.move_to(hx - 4, hy + 8)
    ctx.line_to(hx - 26, top + (bot - top) * 0.35)
    ctx.line_to(tip[0] - 5, bot)
    ctx.line_to(tip[0] + 5, bot)
    ctx.line_to(hx + 26, top + (bot - top) * 0.35)
    ctx.line_to(hx + 4, hy + 8)
    ctx.close_path()
    cb.fill_stroke(ctx, (0.13, 0.13, 0.16), 5)
    yy = top + (bot - top) * 0.5
    ctx.rectangle(hx - 20, yy - 6, 40, 12)
    cb.fill_stroke(ctx, (0.6, 0.15, 0.15), 3)
    ctx.move_to(tip[0], bot)  # the metal tip
    ctx.line_to(*tip)
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(7)
    ctx.stroke()
    ctx.restore()
    ctx.arc(hx, hy, 15, 0, 2 * math.pi)  # the fist on the handle
    cb.fill_stroke(ctx, ink, 2)


def draw_prop(ctx, name, hand, elbow, face, t):
    """Mahadenamutta's walking stick (polla): from the hand straight down to the floor, a curved handle on top.
    Every other prop is drawn by the engine as before."""
    if name == "kastane":
        return _draw_kastane(ctx, hand, elbow, face)
    if name == "door":
        return _draw_door(ctx, hand, face)
    if name == "closed_umbrella":
        return _draw_closed_umbrella(ctx, hand, face)
    if name in MADE_SPECS:
        return _draw_made(ctx, name, hand, face)
    if name != "walking_stick":
        return _engine["draw_prop"](ctx, name, hand, elbow, face, t)
    hx, hy = hand
    if hy > -60:  # lying down: no stick
        return
    f = 1 if face >= 0 else -1
    wood, dark = (0.55, 0.34, 0.16), (0.36, 0.21, 0.09)
    foot = (hx + f * 26, 0.0)
    if hy < elbow[1] - 10:  # arm raised (pointing, explaining): he points with the stick instead
        ang = math.atan2(hy - elbow[1], hx - elbow[0])
        foot = (hx + math.cos(ang) * 230, hy + math.sin(ang) * 230)
    ctx.save()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    path = lambda: (ctx.move_to(hx - f * 34, hy + 8),  # the hooked handle, over the hand
                    ctx.curve_to(hx - f * 34, hy - 34, hx + f * 6, hy - 40, hx + f * 2, hy - 6),
                    ctx.line_to(*foot))
    for width, col in ((22, cb.OUTLINE), (13, wood)):
        path()
        ctx.set_line_width(width)
        ctx.set_source_rgb(*col)
        ctx.stroke()
    for k in (0.35, 0.62):  # knots in the wood
        ctx.arc(hx + f * 2 + (foot[0] - hx - f * 2) * k, (hy - 6) + (0 - hy + 6) * k, 4, 0, 2 * math.pi)
        ctx.set_source_rgb(*dark)
        ctx.fill()
    ctx.restore()


def _ev_gold_rain(ctx, lt, g, t):
    """Money rain for Sri Lanka: spinning gold coins (kahavanu) and a few small money bags, no dollar notes."""
    rnd = random.Random(11)
    for j in range(34):
        x0 = rnd.uniform(0, cb.W)
        speed = rnd.uniform(500, 900)
        y = -100 + (lt * speed + rnd.uniform(0, cb.H)) % (cb.H + 200)
        x = x0 + math.sin(lt * 3 + j) * 40
        ctx.save()
        ctx.translate(x, y)
        spin = abs(math.cos(lt * 6 + j)) * 22 + 4
        cb.ellipse(ctx, 0, 0, spin, 24)
        cb.fill_stroke(ctx, (0.98, 0.8, 0.2), 3)
        if spin > 12:
            cb.ellipse(ctx, 0, 0, spin * 0.55, 13)
            ctx.set_source_rgb(0.85, 0.62, 0.1)
            ctx.set_line_width(3)
            ctx.stroke()
        ctx.restore()


def _p_clay_pot(ctx, t):
    """A Sri Lankan clay pot (kalaya) with a red cloth tied over its mouth."""
    ctx.move_to(-30, -112)
    ctx.curve_to(-78, -96, -84, -20, -40, -4)
    ctx.line_to(40, -4)
    ctx.curve_to(84, -20, 78, -96, 30, -112)
    ctx.close_path()
    cb.fill_stroke(ctx, (0.72, 0.36, 0.2), 5)
    cb.ellipse(ctx, 0, -62, 54, 6)
    ctx.set_source_rgba(0.5, 0.22, 0.1, 0.6)
    ctx.fill()
    cb.ellipse(ctx, 0, -114, 36, 12)
    cb.fill_stroke(ctx, (0.85, 0.18, 0.16), 4)
    ctx.move_to(-30, -108)
    ctx.line_to(-38, -92)
    ctx.move_to(30, -108)
    ctx.line_to(38, -92)
    ctx.set_source_rgb(0.85, 0.18, 0.16)
    ctx.set_line_width(5)
    ctx.stroke()


def _p_coin_pouch(ctx, t):
    """A cloth pouch of gold coins (kahavanu), tied with a string: the engine's bag has a dollar sign."""
    for dx, dy in ((-16, 2), (0, -8), (16, 2)):  # coins peeping out of the top
        cb.ellipse(ctx, dx, dy, 15, 12)
        cb.fill_stroke(ctx, (0.98, 0.8, 0.2), 4)
    ctx.move_to(-12, 8)
    ctx.curve_to(-62, 32, -54, 98, 0, 98)
    ctx.curve_to(54, 98, 62, 32, 12, 8)
    ctx.close_path()
    cb.fill_stroke(ctx, (0.78, 0.6, 0.36), 5)
    ctx.move_to(-18, 12)
    ctx.line_to(18, 12)
    ctx.set_source_rgb(0.45, 0.28, 0.14)
    ctx.set_line_width(7)
    ctx.stroke()
    cb.ellipse(ctx, 0, 60, 17, 17)  # one coin stitched on the front as a sign
    cb.fill_stroke(ctx, (0.98, 0.8, 0.2), 4)


def _ev_bees(ctx, lt, g, t):
    """A buzzing swarm of bees around the person (yellow and black, little wings)."""
    s = g["s"]
    rnd = random.Random(7)
    for j in range(16):
        a = lt * rnd.uniform(3, 6) + j
        rx, ry = rnd.uniform(120, 260) * s, rnd.uniform(80, 200) * s
        x = g["x"] + math.cos(a) * rx + math.sin(lt * 23 + j) * 8 * s
        y = g["head"] + math.sin(a * 1.3) * ry
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(math.cos(a) * 0.6)
        for side in (-1, 1):  # wings
            cb.ellipse(ctx, side * 9 * s, -14 * s, 9 * s, 12 * s * abs(math.sin(lt * 40 + j)))
            ctx.set_source_rgba(0.9, 0.95, 1, 0.8)
            ctx.fill()
        cb.ellipse(ctx, 0, 0, 16 * s, 11 * s)
        cb.fill_stroke(ctx, (1.0, 0.8, 0.1), 3 * s)
        for k in (-5, 5):
            ctx.rectangle((k - 2) * s, -10 * s, 4 * s, 20 * s)
            ctx.set_source_rgb(0.1, 0.1, 0.12)
            ctx.fill()
        ctx.restore()


_PHONE = {}


def _phone_text(txt):
    """The message card text, drawn with Pillow so Sinhala letters join correctly (Cairo's toy text cannot)."""
    if txt not in _PHONE:
        fnt = ImageFont.truetype(ensure_fonts(), 44, layout_engine=ImageFont.Layout.RAQM
                                 if features.check("raqm") else ImageFont.Layout.BASIC)
        lines = cb.wrap_spaced(txt.split(), fnt, fnt.getlength(" "), 330)[:3]
        asc, desc = fnt.getmetrics()
        lh = asc + desc + 6
        img = Image.new("RGBA", (360, lh * len(lines) + 10), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for j, ln in enumerate(lines):
            d.text((0, 5 + j * lh), " ".join(ln), font=fnt, fill=(25, 25, 38))
        _PHONE[txt] = cb.pil_to_surface(img)
    return _PHONE[txt]


def _ev_phone_screen(ctx, lt, g, t):
    """Full-screen phone with one message (the beat's "screen_text"), Sinhala-ready."""
    txt = (g.get("text") or "මැසේජ් 1ක් ආවා").strip()
    ctx.save()
    cb._phone_frame(ctx, lt)
    cb._text(ctx, "9:41", 0, -330, 110, (0.95, 0.95, 1))
    if lt > 0.35:
        k = min(1, (lt - 0.35) / 0.25)
        ctx.save()
        ctx.translate(0, -60 + (1 - k) * 40)
        cb.rrect(ctx, -260, -40, 520, 300, 40)
        ctx.set_source_rgba(1, 1, 1, 0.95 * k)
        ctx.fill()
        ctx.arc(-200, 40, 38, 0, 2 * math.pi)
        ctx.set_source_rgba(0.25, 0.8, 0.4, k)
        ctx.fill()
        ctx.set_source_surface(_phone_text(txt), -140, 10)
        ctx.paint_with_alpha(k)
        ctx.restore()
    ctx.restore()


# ----------------------------------------------------------------- Sri Lankan sets drawn in code
# Only used when the AI painters (Cloudflare...) give nothing: instead of Toon Twist's desert town, a Sri Lankan
# place that matches the story's words. Drawn at 2x and scaled down for smooth edges.
INK = (38, 36, 52)
SET_WORDS = [  # first match wins
    ("palace", ("palace", "king", "royal", "court", "kingdom", "throne", "castle", "fort")),
    ("room", ("room", "house", "home", "kitchen", "office", "class", "hall", "inside", "indoor", "living", "bedroom",
              "dining", "tuition", "veranda")),
    ("paddy", ("paddy", "field", "farm", "tank", "wewa", "rice", "harvest", "village fields")),
    ("tea", ("tea", "estate", "plantation", "hill country")),
    ("beach", ("beach", "coast", "sea", "fish", "harbour", "harbor", "ocean", "lagoon", "boat")),
    ("road", ())]
SKIES = {"day": ((88, 170, 240), (196, 232, 252)), "golden": ((118, 92, 168), (255, 186, 120)),
         "night": ((14, 20, 52), (44, 62, 112))}


def set_kind(place):
    p = place.lower()
    return next((k for k, words in SET_WORDS if any(w in p for w in words)), "road")


class _Painter:
    def __init__(self, light, seed):
        self.S, self.light = 2, light if light in SKIES else "day"
        self.rnd = random.Random(seed)
        self.img = Image.new("RGB", (1080 * self.S, 1920 * self.S))
        self.d = ImageDraw.Draw(self.img, "RGBA")
        self.night = self.light == "night"

    def p(self, pts):
        return [(x * self.S, y * self.S) for x, y in pts]

    def shade(self, col, k=None):
        k = k if k is not None else (0.72 if self.night else 0.85 if self.light == "golden" else 1.0)
        warm = (1.08, 0.95, 0.85) if self.light == "golden" else (0.8, 0.85, 1.15) if self.night else (1, 1, 1)
        return tuple(max(0, min(255, int(c * k * w))) for c, w in zip(col[:3], warm)) + tuple(col[3:])

    def poly(self, pts, col, line=4):
        self.d.polygon(self.p(pts), fill=self.shade(col), outline=INK if line else None,
                       width=line * self.S if line else 0)

    def rect(self, x0, y0, x1, y1, col, line=4, r=0):
        box = [x0 * self.S, y0 * self.S, x1 * self.S, y1 * self.S]
        if r:
            self.d.rounded_rectangle(box, radius=r * self.S, fill=self.shade(col), outline=INK if line else None,
                                     width=line * self.S if line else 0)
        else:
            self.d.rectangle(box, fill=self.shade(col), outline=INK if line else None, width=line * self.S if line else 0)

    def ell(self, cx, cy, rx, ry, col, line=4):
        self.d.ellipse([(cx - rx) * self.S, (cy - ry) * self.S, (cx + rx) * self.S, (cy + ry) * self.S],
                       fill=self.shade(col), outline=INK if line else None, width=line * self.S if line else 0)

    def line(self, pts, col=INK, w=4):
        self.d.line(self.p(pts), fill=col, width=w * self.S, joint="curve")

    def glow(self, cx, cy, r, col=(255, 214, 120)):
        for k in range(12, 0, -1):
            rr = r * k / 12
            self.d.ellipse([(cx - rr) * self.S, (cy - rr) * self.S, (cx + rr) * self.S, (cy + rr) * self.S],
                           fill=col + (int(12 * (1 - k / 13) + 3),))

    def sky(self, top=0, bottom=1080):
        a, b = SKIES[self.light]
        for y in range(top, bottom, 4):
            k = (y - top) / max(1, bottom - top)
            self.d.rectangle([0, y * self.S, 1080 * self.S, (y + 4) * self.S],
                             fill=tuple(int(a[i] * (1 - k) + b[i] * k) for i in range(3)))
        if self.night:
            for _ in range(70):
                x, y = self.rnd.randint(0, 1080), self.rnd.randint(top, int(bottom * 0.7))
                r = self.rnd.choice((1.5, 2, 2.5))
                self.d.ellipse([(x - r) * self.S, (y - r) * self.S, (x + r) * self.S, (y + r) * self.S],
                               fill=(255, 255, 230, 200))
            self.ell(860, 220, 55, 55, (250, 246, 220), 0)
        elif self.light == "golden":
            self.glow(780, 760, 260, (255, 200, 120))
            self.ell(780, 760, 80, 80, (255, 226, 150), 0)
        else:
            for cx, cy in ((180, 230), (760, 160), (520, 360)):
                for dx, r in ((-60, 48), (0, 66), (62, 50)):
                    self.ell(cx + dx, cy, r, r * 0.7, (255, 255, 255), 0)

    def hills(self, y, col=(92, 168, 96), amp=70):
        pts = [(0, y + 40)] + [(x, y - amp * (0.5 + 0.5 * math.sin(x / 150 + self.rnd.random())))
                               for x in range(0, 1101, 50)] + [(1080, y + 40), (1080, 1100), (0, 1100)]
        self.poly(pts, col, 0)

    def palm(self, x, base, h, lean):
        top = (x + lean, base - h)
        for k in range(10):  # curved trunk with rings
            a, b = k / 10, (k + 1) / 10
            pa = (x + lean * a * a, base - h * a)
            pb = (x + lean * b * b, base - h * b)
            self.line([pa, pb], INK, 24 - k)
            self.line([pa, pb], self.shade((150, 112, 72)), 18 - k)
        for ang in (-150, -115, -70, -35, -5, 30, 160):
            r = math.radians(ang)
            tip = (top[0] + math.cos(r) * h * 0.38, top[1] + math.sin(r) * h * 0.16 + h * 0.12)
            mid = ((top[0] + tip[0]) / 2, min(top[1], tip[1]) - h * 0.06)
            self.line([top, mid, tip], INK, 16)
            self.line([top, mid, tip], self.shade((64, 150, 70)), 10)
        for dx in (-12, 10, 0):
            self.ell(top[0] + dx, top[1] + 14, 13, 13, (120, 86, 40), 3)

    def house(self, x, base, w, h, wall, roof=(186, 74, 52)):
        self.rect(x, base - h, x + w, base, wall, 4)
        self.poly([(x - 18, base - h), (x + w / 2, base - h - h * 0.55), (x + w + 18, base - h)], roof, 4)
        win = (255, 214, 120) if self.night else (90, 130, 170)
        self.rect(x + w * 0.18, base - h * 0.7, x + w * 0.42, base - h * 0.35, win, 3)
        self.rect(x + w * 0.58, base - h * 0.62, x + w * 0.82, base, (120, 80, 50), 3)

    def finish(self):
        return self.img.resize((1080, 1920), Image.LANCZOS)


def _ground(P, y0, near, far, lines=True):
    for y in range(y0, 1920, 6):
        k = (y - y0) / (1920 - y0)
        P.d.rectangle([0, y * P.S, 1080 * P.S, (y + 6) * P.S],
                      fill=P.shade(tuple(int(far[i] * (1 - k) + near[i] * k) for i in range(3))))


def paint_room(P):
    wall = P.rnd.choice([(196, 226, 200), (250, 214, 170), (190, 214, 240), (240, 226, 160)])
    P.rect(0, 0, 1080, 1080, wall, 0)
    P.rect(0, 1040, 1080, 1080, (120, 90, 70), 0)  # skirting
    _ground(P, 1080, (176, 52, 44), (150, 46, 40))  # the classic polished red cement floor
    for x in range(-900, 2000, 180):  # floor tiles in perspective
        P.line([(540 + (x - 540) * 0.25, 1080), (x, 1920)], (120, 36, 32, 120), 2)
    for y in (1180, 1330, 1540, 1820):
        P.line([(0, y), (1080, y)], (120, 36, 32, 110), 2)
    # window with grills and curtains (right)
    P.rect(700, 380, 1010, 760, (150, 104, 66), 5)
    P.d.rectangle([720 * P.S, 400 * P.S, 990 * P.S, 740 * P.S], fill=SKIES[P.light][1] if not P.night else (24, 34, 80))
    if P.night:
        P.ell(930, 460, 28, 28, (250, 246, 220), 0)
    else:
        P.palm(800, 760, 330, 40)
    for gx in range(760, 990, 46):
        P.line([(gx, 400), (gx, 740)], INK, 3)
    P.line([(720, 570), (990, 570)], INK, 3)
    for cx, sgn in ((680, 1), (1030, -1)):
        P.poly([(cx, 350), (cx + sgn * 70, 350), (cx + sgn * 40, 800), (cx, 820)], (210, 70, 90), 3)
    # TV on a wooden cabinet (left)
    P.rect(40, 840, 380, 1080, (140, 92, 56), 5, 10)
    P.rect(60, 870, 200, 1050, (120, 78, 46), 3, 6)
    P.rect(220, 870, 360, 1050, (120, 78, 46), 3, 6)
    P.rect(70, 600, 350, 830, (40, 40, 48), 5, 14)
    P.rect(92, 620, 328, 790, (70, 120, 190) if not P.night else (20, 24, 34), 3, 6)
    P.line([(160, 830), (140, 850)], INK, 6)
    P.line([(260, 830), (280, 850)], INK, 6)
    # wall clock, a framed wedding photo, a calendar, a ceiling fan
    P.ell(540, 300, 62, 62, (250, 250, 250), 5)
    P.line([(540, 300), (540, 258)], INK, 5)
    P.line([(540, 300), (572, 312)], INK, 5)
    P.rect(250, 260, 420, 470, (200, 160, 70), 6)
    P.rect(272, 282, 398, 448, (230, 214, 190), 2)
    P.ell(312, 350, 20, 24, (240, 240, 245), 2)
    P.ell(358, 346, 20, 24, (240, 240, 245), 2)
    P.rect(1030, 440, 1080, 640, (250, 250, 250), 3)
    P.line([(540, 0), (540, 70)], INK, 6)
    P.ell(540, 80, 40, 16, (220, 220, 225), 4)
    for sgn in (-1, 1):
        P.poly([(540 + sgn * 30, 76), (540 + sgn * 250, 64), (540 + sgn * 250, 96), (540 + sgn * 30, 88)],
               (236, 236, 240), 3)
    if P.night:  # power cut or late night: the room is dim
        P.d.rectangle([0, 0, 1080 * P.S, 1920 * P.S], fill=(8, 12, 40, 30))


def paint_road(P):
    P.sky(0, 1080)
    P.hills(900, (88, 160, 92), 80)
    for x, w, h, wall in ((60, 160, 150, (240, 226, 170)), (250, 130, 120, (190, 220, 200)), (650, 140, 130, (250, 200, 190))):
        P.house(x, 1040, w, h, wall)
    # power lines along the road
    for k in (0, 1, 2):
        P.line([(0, 420 + k * 26), (300, 470 + k * 26), (1080, 380 + k * 26)], INK, 2)
    P.rect(300, 420, 316, 1060, (150, 150, 150), 3)
    # the road: grey asphalt with red-earth shoulders and grass
    _ground(P, 1040, (98, 170, 80), (120, 180, 96))
    P.poly([(-200, 1920), (470, 1040), (610, 1040), (1280, 1920)], (190, 98, 64), 0)
    P.poly([(-60, 1920), (490, 1040), (590, 1040), (1140, 1920)], (92, 92, 104), 0)
    for y0 in range(1080, 1920, 170):
        k = (y0 - 1040) / 880
        P.poly([(540 - 6 - 20 * k, y0), (540 + 6 + 20 * k, y0), (540 + 8 + 26 * k, y0 + 60 + 50 * k),
                (540 - 8 - 26 * k, y0 + 60 + 50 * k)], (240, 240, 240), 0)
    # the village boutique (kade) on the right: tiled roof, open counter, bananas, jars, one bulb
    P.rect(760, 690, 1080, 1100, (250, 214, 110), 5)
    P.poly([(720, 700), (1080, 610), (1080, 700), (760, 740)], (180, 70, 50), 5)
    P.rect(790, 770, 1060, 960, (60, 44, 40) if P.night else (120, 86, 60), 4)
    for sx in range(806, 1050, 44):
        P.rect(sx, 900, sx + 30, 950, (220, 120, 70), 2, 6)
        P.rect(sx + 4, 820, sx + 26, 860, (120, 200, 210), 2, 6)
    P.rect(770, 960, 1080, 1010, (150, 104, 66), 5)
    for bx in (820, 870):
        P.line([(bx, 740), (bx, 780)], INK, 3)
        for k in range(4):
            P.ell(bx - 12 + (k % 2) * 24, 790 + k * 14, 14, 22, (250, 210, 60), 3)
    P.line([(960, 740), (960, 776)], INK, 3)
    P.ell(960, 790, 14, 16, (255, 236, 160) if P.night else (240, 240, 230), 3)
    # coconut palms on the left
    P.palm(110, 1140, 560, 70)
    P.palm(250, 1080, 420, -50)
    if P.night:
        P.d.rectangle([0, 0, 1080 * P.S, 1920 * P.S], fill=(6, 10, 36, 35))
        P.glow(960, 800, 330)
        P.glow(960, 800, 130, (255, 240, 190))


def paint_paddy(P):
    P.sky(0, 1000)
    P.hills(860, (70, 140, 90), 120)
    P.palm(900, 1000, 420, -40)
    P.palm(980, 1020, 360, 30)
    _ground(P, 960, (96, 176, 70), (150, 206, 90))
    for k, y in enumerate(range(990, 1920, 90)):  # paddy terraces and their bunds
        P.line([(0, y + 20 * math.sin(k)), (1080, y - 20 * math.sin(k))], (90, 120, 60), 5)
    P.poly([(420, 1920), (520, 960), (560, 960), (660, 1920)], (150, 104, 66), 0)  # bund path in the middle
    # a watch hut on stilts (pela)
    for x in (120, 240):
        P.line([(x, 1000), (x, 820)], INK, 10)
    P.rect(90, 780, 270, 830, (190, 150, 90), 4)
    P.poly([(70, 790), (180, 690), (290, 790)], (200, 170, 100), 4)


def paint_palace(P):
    P.sky(0, 900)
    P.rect(0, 380, 1080, 1060, (226, 200, 160), 5)  # palace wall
    P.poly([(-20, 380), (540, 220), (1100, 380)], (180, 74, 52), 5)
    for x in (120, 330, 750, 960):  # stone pillars with carved tops
        P.rect(x - 34, 420, x + 34, 1060, (236, 226, 206), 4)
        P.rect(x - 50, 420, x + 50, 460, (200, 180, 140), 4)
        P.rect(x - 50, 1020, x + 50, 1060, (200, 180, 140), 4)
    P.rect(450, 560, 630, 1060, (90, 60, 50), 5, 20)  # the doorway
    P.ell(540, 520, 90, 40, (240, 196, 70), 4)
    _ground(P, 1060, (196, 176, 140), (220, 204, 170))
    for x in (60, 1000):  # big clay pots at the sides
        P.ell(x, 1160, 70, 80, (190, 100, 60), 5)
        P.rect(x - 30, 1070, x + 30, 1100, (170, 90, 54), 4)
    for y in (1100, 1300, 1560):
        P.line([(0, y), (1080, y)], (170, 150, 120), 3)
    if P.night:
        for x in (230, 850):
            P.glow(x, 640, 180)
            P.ell(x, 640, 16, 24, (255, 200, 90), 3)


def paint_tea(P):
    P.sky(0, 900)
    for k, (y, col) in enumerate(((760, (60, 130, 80)), (880, (74, 150, 86)), (1000, (88, 166, 92)))):
        P.hills(y, col, 90 - k * 10)
        for x in range(0, 1080, 36):  # rows of tea bushes
            P.ell(x + (k * 17) % 36, y + 20 + 25 * math.sin(x / 120 + k), 22, 12, (50, 120 + k * 15, 60), 2)
    P.rect(720, 640, 980, 800, (246, 246, 240), 5)  # the white tea factory
    P.poly([(700, 650), (850, 560), (1000, 650)], (186, 74, 52), 5)
    for x in range(750, 960, 50):
        P.rect(x, 680, x + 30, 720, (90, 130, 170), 3)
    _ground(P, 1080, (88, 150, 70), (110, 170, 86))
    P.poly([(380, 1920), (520, 1080), (560, 1080), (700, 1920)], (190, 98, 64), 0)
    for x in (60, 1010):
        P.line([(x, 1100), (x, 560)], INK, 14)
        P.line([(x, 1100), (x, 560)], P.shade((140, 120, 100)), 9)
        P.ell(x, 560, 90, 120, (90, 150, 90), 4)


def paint_beach(P):
    P.sky(0, 900)
    P.rect(0, 900, 1080, 1150, (40, 150, 200), 0)
    for y in (940, 990, 1050, 1110):
        P.line([(0, y), (1080, y)], (220, 240, 250, 160), 3)
    _ground(P, 1150, (236, 210, 150), (246, 226, 170))
    P.poly([(0, 1150), (1080, 1150), (1080, 1180), (0, 1190)], (250, 250, 250), 0)
    # an outrigger canoe (oruwa) on the sand at the left
    P.poly([(30, 1300), (380, 1300), (330, 1360), (80, 1360)], (90, 150, 190), 5)
    P.line([(120, 1300), (120, 1220), (330, 1220), (330, 1300)], INK, 6)
    P.rect(100, 1210, 360, 1230, (150, 104, 66), 3)
    P.palm(900, 1250, 620, -110)
    P.palm(1020, 1200, 480, -60)
    if P.night:
        P.d.rectangle([0, 0, 1080 * P.S, 1920 * P.S], fill=(6, 10, 36, 30))


PAINTERS = {"room": paint_room, "road": paint_road, "paddy": paint_paddy, "palace": paint_palace,
            "tea": paint_tea, "beach": paint_beach}
_SET = {"place": "", "light": "day"}


def sri_lankan_set(place, light="day", seed=0):
    P = _Painter(light, seed)
    PAINTERS[set_kind(place)](P)
    return P.finish()


def grade(img, light):
    """Turns a daytime painted set into golden hour or night (so 12 pictures cover all three lights)."""
    import numpy as np
    a = np.asarray(img, np.float32) / 255
    if light == "night":
        lum = a @ np.array([0.3, 0.59, 0.11], np.float32)
        a = (a * 0.44 + lum[..., None] * 0.2) * np.array([0.72, 0.88, 1.42], np.float32) + \
            np.array([0.0, 0.01, 0.05], np.float32)  # moonlit blue: clearly night, but still easy to see on a phone
        a = np.clip(a, 0, 1)
    elif light == "golden":
        a = np.clip(a * np.array([1.1, 0.93, 0.74], np.float32) + np.array([0.04, 0.01, 0], np.float32), 0, 1)
    return Image.fromarray((a * 255).astype("uint8"))


# The painted sets are very detailed and the characters are flat, so they can look pasted on. The owner picks with
# the GitHub variable BG_LOOK: A = sharp (as before), B = a little soft and calm (characters stand out),
# C = softer still (like a camera focused on the characters).
BG_LOOKS = {"B": (3.2, 0.85, 0.10), "C": (5.9, 0.72, 0.18)}  # blur in pixels of the 1440 px sets


def soften(img):
    from PIL import ImageEnhance, ImageFilter
    import numpy as np
    look = BG_LOOKS.get((os.getenv("BG_LOOK") or "A").strip().upper())
    if not look:
        return img
    blur, colour, haze = look
    img = ImageEnhance.Color(img.filter(ImageFilter.GaussianBlur(blur))).enhance(colour)
    tint = [0.06, 0.08, 0.18] if _SET.get("light") == "night" else [0.93, 0.9, 0.85]  # night haze stays dark
    a = np.asarray(img, np.float32) / 255 * (1 - haze) + np.array(tint, np.float32) * haze
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"))


_ERA = {"old": False}  # True while making a folk tale (set in validate): only old-times painted sets


def ai_background(place):
    """A story place that matches one of the 12 painted Sri Lankan sets uses it (free); anything else is painted
    by the free AI painters as before."""
    import hapan_sets
    light = "night" if "at night" in place else "golden" if "golden hour" in place else "day"
    plain = place
    for words in cb.LIGHT_WORDS.values():  # ("... warm glowing windows and street lamps" must not pick the road)
        plain = plain.replace(words, "")
    path = hapan_sets.match(plain, old_times=_ERA["old"])
    if path is not None:
        cb.log(f"Painted set: {path.stem} ({light})")
        img = hapan_sets.open_set(path)
        if path.stem not in hapan_sets.PULL_SIDE and random.random() < 0.5:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)  # mirror half the time: the same set looks a little different
        return soften(grade(img, light))
    return _engine["ai_background"](place)


def load_background(place, seed, light="day"):
    _SET.update(place=place, light=light)  # so the fallback knows what to paint
    return _engine["load_background"](place, seed, light)


def procedural_background(seed):
    cb.log(f"AI painter unavailable: drawing a Sri Lankan {set_kind(_SET['place'])} set in code")
    return sri_lankan_set(_SET["place"], _SET["light"], seed)


# ----------------------------------------------------------------- an offline test story (no internet needed)
SAMPLE_STORY = {
    "title": "ඇස් ඇරගෙන ඉන්න",
    "hook": "රෑ තිස්සේම ඇස් ඇරගෙන!",
    "hook_options": [
        "හොරා ආවා, ගෝලයෝ බැලුවා"
    ],
    "highlights": [
        "ඇස්",
        "ඇරගෙන",
        "හොරෙක්",
        "රන්"
    ],
    "post_title": "ගුරුතුමා කිව්වේ ඇස් ඇරගෙන ඉන්න කියලා විතරයි... 😂👀",
    "caption": "ගෝලයෝ කිව්ව දේම කළා. ඔයාටත් මෙහෙම වචනෙට වචනේ වැඩ කරන යාළුවෙක් ඉන්නවද?",
    "hashtags": [
        PAGE_TAG,
        "#Mahadenamutta",
        "#SinhalaCartoon"
    ],
    "format": "folk",
    "theme": "demo: word for word",
    "series": "Mahadenamutta",
    "cast": {
        "Mahadenamutta": {
            "prop": "none"
        },
        "Golaya": {
            "prop": "none"
        },
        "Golaya2": {
            "prop": "none"
        },
        "Raja": {
            "prop": "none"
        },
        "Thief": {
            "gender": "male",
            "role": "villager",
            "shirt": "#26262e",
            "pants": "#33333d",
            "prop": "none"
        }
    },
    "scenes": [
        {
            "place": "old Sri Lankan palace courtyard with stone pillars and big clay pots at night",
            "light": "night",
            "characters": [
                "Mahadenamutta",
                "Golaya",
                "Golaya2"
            ],
            "beats": [
                {
                    "speaker": "narrator",
                    "text": "රජතුමාගේ රන් පෙට්ටිය බලාගන්න වැඩේ මහදැනමුත්තාට ලැබුණා.",
                    "label": "රජතුමාගේ රන් පෙට්ටිය",
                    "shot": "full",
                    "focus": "Mahadenamutta",
                    "emotion": "smug",
                    "action": "idle"
                },
                {
                    "speaker": "Mahadenamutta",
                    "text": "ගෝලයෝ, අහගන්න! රෑ තිස්සේම ඇස් ඇරගෙන ඉන්න!",
                    "shot": "closeup",
                    "focus": "Mahadenamutta",
                    "emotion": "smug",
                    "action": "point"
                },
                {
                    "speaker": "Golaya",
                    "text": "හොඳයි ගුරුතුමනි!",
                    "shot": "medium",
                    "focus": "Golaya",
                    "emotion": "happy",
                    "action": "idle"
                },
                {
                    "speaker": "narrator",
                    "text": "ගෝලයෝ එක පාරක්වත් ඇස් පියාගත්තේ නෑ.",
                    "shot": "closeup",
                    "focus": "Golaya2",
                    "emotion": "shocked",
                    "action": "idle"
                }
            ]
        },
        {
            "place": "old Sri Lankan palace courtyard with stone pillars and big clay pots at night",
            "light": "night",
            "characters": [
                "Golaya",
                "Thief",
                "Golaya2"
            ],
            "beats": [
                {
                    "speaker": "narrator",
                    "text": "එතකොට හොරෙක් ආවා.",
                    "label": "මැදියම් රෑ",
                    "shot": "wide",
                    "focus": "Thief",
                    "emotion": "smug",
                    "action": "arrive",
                    "reactions": {
                        "Golaya": "shocked",
                        "Golaya2": "shocked"
                    }
                },
                {
                    "speaker": "narrator",
                    "text": "රජතුමාගේ රන් පෙට්ටියත් අරන්,",
                    "shot": "full",
                    "focus": "Thief",
                    "emotion": "happy",
                    "action": "idle",
                    "prop": "money_bag",
                    "reactions": {
                        "Golaya": "shocked",
                        "Golaya2": "shocked"
                    }
                },
                {
                    "speaker": "narrator",
                    "text": "දුවලා ගියා!",
                    "shot": "wide",
                    "focus": "Thief",
                    "emotion": "happy",
                    "action": "run",
                    "pause": True,
                    "reactions": {
                        "Golaya": "shocked",
                        "Golaya2": "shocked"
                    },
                    "insert": "an empty carved stone stand at night where a golden treasure box stood, a few gold coins left on the floor"
                },
                {
                    "speaker": "narrator",
                    "text": "ගෝලයෝ ඒ ඔක්කොම හොඳට බලාගෙන හිටියා.",
                    "shot": "medium",
                    "focus": "Golaya",
                    "emotion": "smug",
                    "action": "idle",
                    "reactions": {
                        "Golaya2": "smug"
                    }
                }
            ]
        },
        {
            "place": "royal throne hall of an old Sri Lankan kingdom",
            "light": "day",
            "characters": [
                "Raja",
                "Mahadenamutta",
                "Golaya"
            ],
            "beats": [
                {
                    "speaker": "Raja",
                    "text": "මගේ රන් පෙට්ටිය කෝ?",
                    "label": "පහුවදා උදේ",
                    "shot": "low_angle",
                    "focus": "Raja",
                    "emotion": "angry",
                    "action": "idle"
                },
                {
                    "speaker": "Mahadenamutta",
                    "text": "ගෝලයෝ! ඔයාලා නිදාගත්තද?",
                    "shot": "closeup",
                    "focus": "Mahadenamutta",
                    "emotion": "angry",
                    "action": "point"
                },
                {
                    "speaker": "Golaya",
                    "text": "නෑ ගුරුතුමනි! අපි ඇස් ඇරගෙනම හිටියා.",
                    "shot": "medium",
                    "focus": "Golaya",
                    "emotion": "happy",
                    "action": "idle"
                },
                {
                    "speaker": "Golaya",
                    "text": "ඔබතුමා කිව්වේ ඇස් ඇරගෙන ඉන්න විතරයිනේ.",
                    "shot": "closeup",
                    "focus": "Golaya",
                    "emotion": "smug",
                    "action": "shrug",
                    "pause": True
                }
            ]
        }
    ]
}


# ----------------------------------------------------------------- Gemini: free quota friendly
# One free Gemini key is shared by all the Pages. Flash models allow only ~20 requests a day, Flash Lite ~500.
# So: Lite first for everything (ideas, reviews, checks); Flash first only for writing the Sinhala script, with
# Lite as its backup. When every model says "busy" (429), wait 65 s and try again (twice), then stop politely.
_QUALITY = {"on": False}
_TIMEOUT = {"s": 90}   # seconds to wait for one answer (six whole scripts in one answer take longer: WRITER_WAIT)
_STRONG_ONLY = {"on": False}  # the joke maker: a small model's answer is thrown away unread, so none is asked
_PAID = {"writing": 0}  # paid writing calls in this run (a run with nobody watching has a limit: WRITE_CAP)
WRITE_CAP = int(os.getenv("WRITE_CAP") or "5")
GEMINI_WAIT, GEMINI_ROUNDS = 65, 3


_SLOW = set()
_BUSY = set()  # Flash models that stayed busy through the waits once in this run


def _json_in(text):
    """The JSON of an answer, also when the model put a sentence or a code fence around it."""
    text = str(text or "").strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(text)
    except ValueError:
        at = min([i for i in (text.find("{"), text.find("[")) if i >= 0] or [-1])
        if at < 0:
            raise
        return json.JSONDecoder().raw_decode(text[at:])[0]


def _usage(r):
    try:
        u = r.json().get("usageMetadata") or {}
        return u.get("promptTokenCount"), u.get("candidatesTokenCount"), u.get("thoughtsTokenCount")
    except Exception:
        return None, None, None


def _tokens_note(r):
    """What a paid answer was made of (the bill counts thinking as output)."""
    asked, out, thought = _usage(r)
    if asked is None and out is None:
        return ""
    return f" | tokens: {asked or 0} in, {out or 0} out, {thought or 0} thinking"


def _answer_note(r):
    """Why an answer could not be read (12 Dec 2026: the six scripts' writer came back after 314 s with something
    that was no JSON, the log could not say what, and the call was paid)."""
    try:
        j = r.json()
        c = (j.get("candidates") or [{}])[0]
        text = "".join(str(p.get("text") or "") for p in (c.get("content") or {}).get("parts") or [] if isinstance(p, dict))
        asked, out, thought = _usage(r)
        return (f" [finish: {c.get('finishReason')}; tokens: {out or 0} out, {thought or 0} thinking; "
                f"the answer has {len(text)} letters and starts {text[:40]!r}]")
    except Exception:
        return ""


def gemini(prompt, temperature=1.0):
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"}}
    for rnd in range(GEMINI_ROUNDS):
        models = cb.gemini_models()
        lite = [m for m in models if "lite" in m]
        full = [m for m in models if "lite" not in m][:2]
        order = (full + lite) if _QUALITY["on"] else (lite + full)
        if _STRONG_ONLY["on"] and full:
            order = full
        for model in [m for m in order if m not in _SLOW][:6] or order[:6]:
            try:
                paid = _QUALITY["on"] and TTS_KEY and PAID_WRITING and "lite" not in model
                # Writing with Flash: Google's "busy" (503) usually clears in seconds (the log: every writing call
                # fell to Lite after ONE 503), so wait and ask the same model again twice before going down.
                patient = _QUALITY["on"] and "lite" not in model and model not in _BUSY
                for wait in ((0, 8, 20) if patient else (0,)):
                    if wait:
                        cb.log(f"Model {model} busy (HTTP {r.status_code}): asking it again in {wait} s")
                        time.sleep(wait)
                    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                      params={"key": TTS_KEY if paid else cb.GEMINI_KEY}, json=body,
                                      timeout=_TIMEOUT["s"])
                    if r.status_code not in (500, 502, 503, 504):
                        break
                else:
                    if patient:
                        _BUSY.add(model)  # still busy after 28 s: one try only from now on (this run)
                if paid and cap_reached(r):
                    _cap_stop()
            except requests.RequestException as e:
                cb.log(f"Model {model} network error ({e}), trying another")
                if "timed out" in str(e).lower():
                    if _STRONG_ONLY["on"]:  # (a long wait: never a second one after it; the model is not "slow"
                        raise RuntimeError(f"{model} gave no answer in {_TIMEOUT['s']} s")  # for the run's short asks)
                    _SLOW.add(model)  # it hung for 90 s once: skip it for the rest of this run (saved ~12 min)
                continue
            if r.status_code == 400 and "API key" in r.text:
                raise RuntimeError("Gemini says the API key is not valid")
            if r.status_code in (403, 404):
                cb.log(f"Model {model} not available (HTTP {r.status_code}), skipping it")
                if model in models:
                    models.remove(model)
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                cb.log(f"Model {model} busy (HTTP {r.status_code}), trying another")
                continue
            if not r.ok:
                cb.log(f"Model {model} error (HTTP {r.status_code}), trying another")
                continue
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought"))
                out = _json_in(text)
                if isinstance(out, list) and len(out) == 1 and isinstance(out[0], dict) and "scenes" in out[0]:
                    out = out[0]  # a story wrapped in a list ("'list' object has no attribute 'update'")
                elif isinstance(out, list):  # a bare list of ideas / beats: give it the names callers look for
                    out = {"ideas": out, "beats": out, "inserts": out, "items": out}
            except (KeyError, IndexError, ValueError, TypeError, AttributeError) as e:
                cb.log(f"Model {model} gave an unreadable answer ({e}){_answer_note(r)}, trying another")
                continue
            cb.log(f"Gemini: {model}{' (writing)' if _QUALITY['on'] else ''}{' [paid key]' if paid else ''}"
                   + (_tokens_note(r) if paid else ""))
            if paid:
                _PAID["writing"] += 1
            return out
        if rnd < GEMINI_ROUNDS - 1:
            cb.log(f"All Gemini models busy: waiting {GEMINI_WAIT} s before trying again")
            time.sleep(GEMINI_WAIT)
    raise RuntimeError("Gemini free quota is busy or used up for now: this slot was skipped (nothing posted)")


def _writing(fn):
    """Runs a writing step with Flash first (best Sinhala), Lite as backup."""
    def run(*a, **k):
        _QUALITY["on"] = True
        try:
            return fn(*a, **k)
        finally:
            _QUALITY["on"] = False
    return run


# CUTAWAY PICTURES. The image painters cannot draw OUR characters: every picture with people in it showed
# strangers in another style (owner: "our characters and the pictures are two different kinds"). So a picture
# shows THINGS only (an object, an animal, a place), drawn flat with thick outlines like our characters, and it
# appears as a framed card ABOVE the characters, who stay on screen and do all the acting.
PEOPLE_WORDS = re.compile(r"\b(man|men|woman|women|person|people|villager|villagers|disciple|disciples|boy|boys|"
                          r"girl|girls|child|children|kid|kids|thief|thieves|merchant|farmer|farmers|crowd|king|"
                          r"queen|jester|teacher|soldier|soldiers|guard|guards|someone|somebody|hand|hands|"
                          r"mahadenamutta|golaya2|golaya|andare|raja|sunil|kamala|mudalali)\b(?!['’])", re.I)


NO_PEOPLE = re.compile(r",?\s*\b(?:and\s+|with\s+)?(?:no|without|not any)\s+(?:people|persons?|humans?|human figures?|"
                       r"figures?|hands?|characters?)\b(?:\s+(?:in it|in the picture|visible|at all|anywhere))?", re.I)


CARD_WHO = re.compile(r"^@(Golaya2|Golaya|Mahadenamutta)\s*:\s*(.+)$", re.S)


def character_cards():
    return (os.getenv("CHARACTER_CARDS") or "yes").lower() not in ("no", "off", "false", "0")


def thing_only(desc):
    """The picture text if it shows only things ("the king's gold box" is fine, "the king runs" is not; the words
    "no people" are taken out first: the painter is told that anyway). A text "@Golaya: carrying a door ..." is a
    CHARACTER CARD (one of our own characters, painted from his own picture): kept when the rest names nobody else."""
    m = CARD_WHO.match(str(desc or "").strip())
    if m:
        rest = thing_only(m.group(2))
        return f"@{m.group(1)}: {rest}" if rest and character_cards() else None
    d = re.sub(r"\s+", " ", NO_PEOPLE.sub("", str(desc or ""))).strip(" ,;")
    if len(d.split()) < 4:  # "gold_box": a key, not a picture (the painter drew a box still standing there)
        return None
    return d if not PEOPLE_WORDS.search(d) else None


def insert_prompt(desc):
    era = "the old Sri Lankan kings' time (village or palace)" if _ERA["old"] else "Sri Lanka"
    night = bool(re.search(r"\b(night|moonlit|midnight)\b", desc, re.I))
    back = ("Night time: a deep dark blue background and soft blue moonlight, no sun, no daylight"
            if night else "A simple, softly painted warm background")
    return (f"Flat 2D cartoon illustration from a children's TV cartoon. Paint exactly this: {desc}. "
            f"Thick dark outlines, flat bright colours with simple soft shading, simple rounded shapes, funny and "
            f"charming, details of {era}. The main thing is big and clear in the middle and easy to understand "
            f"in one second. {back}. Landscape picture. Only things in the picture: nobody there, no people, "
            f"no human figures, no hands, no text, no letters, no logos. ABSOLUTELY NO religious buildings or "
            f"objects anywhere, not even far away: no temples, no stupas, no pagodas, no spires, no shrines, no "
            f"statues. Buildings, if any, are only plain village huts with thatched roofs.")


ICONS_OK = ["question_marks", "lightbulb", "zzz", "sparkles", "money_rain", "confetti", "bees"]
ACT_OK = [a for a in KIT_ACTIONS if a not in ("arrive", "hug")]


def post_text(story):
    """The post starts with a catchy line about THIS story (owner: "a title that can go viral"). Done once, on the
    final story; a first line the writer copied from an earlier draft (they end with "...") is dropped."""
    top = FOREIGN.sub("", str(story.get("post_title") or story.get("title") or "")).strip()
    lines = [ln for ln in str(story.get("caption") or "").splitlines() if ln.strip()]
    if top and len(lines) > 1 and lines[0].strip() != top and ("..." in lines[0] or "…" in lines[0]):
        lines = lines[1:]
    lines = [ln for ln in lines if ln.strip() != top]
    body = "\n".join(lines)
    story["caption"] = (f"{top}\n\n{body}" if body else top) if top else body
    return story


def add_inserts(story):
    """The director's pass, one small call on the chosen story: (1) the 2 cutaway pictures when the writer forgot
    them (the funny moment was only talked about), (2) acting: a clear face and body action on every line, and
    how the LISTENERS react (before this everyone but the speaker kept a blank face)."""
    post_text(story)
    if cb.OFFLINE:  # tests: no director, but the joke's key picture and its things as in a real run
        _NOW["story"] = story
        ready_acting(story)
        force_key_card(story)
        make_things(story)
        return picture_rules(story)
    if ready_acting(story):  # an agreed script: its acting and its pictures are in it, no director
        cb.log("Director: not needed, the script has its own acting and pictures")
        _NOW["story"] = story
        force_key_card(story)
        props_fit_words(story)
        make_things(story)
        return storyboard(picture_rules(story))
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    scene_of = [sc for sc in story["scenes"] for _ in sc["beats"]]
    lines = "\n".join(f"{i}. {b['speaker']}: {b['text']} (on screen: {', '.join(scene_of[i].get('characters', []))})"
                      for i, b in enumerate(beats))
    for i, b in enumerate(beats):  # the writer's pictures stay only if they show things
        if b.get("insert") and not thing_only(b["insert"]):
            b.pop("insert")
        b.pop("label", None)  # name tags come only from this pass
    have = sum(1 for b in beats if b.get("insert"))
    want = max(0, min(4, max(1, len(beats) // 3 + 1)) - have)
    q, _QUALITY["on"] = _QUALITY["on"], False
    try:
      for _try in (1, 2):  # (a second try when the first answer set nothing: the log showed "0 of 5 lines")
        r = cb.gemini(f"""You direct a short Sinhala folk cartoon. Beats:
{lines}
1) ACTING for every beat, like a lively cartoon (big, clear, funny; never flat):
   "emotion" of the speaker (or of the person the narrator talks about): one of {cb.EMOTIONS},
   "action" of that person: one of {ACT_OK},
   The BODY must say the same as the FACE: jump and celebrate are ONLY for joy (a happy "yes master!", a
   proud victory); shock, disgust or fear = tremble; anger = point; sadness = idle. Never jump in shock.
   NATURAL: choose what a real person would do while saying THAT line. A calm sentence ("now let us have a cup
   of tea") is said standing still (idle). Mahadenamutta is an old, pompous teacher: he NEVER jumps or
   celebrates; pleased = idle or point, shocked = tremble. The bouncing and cheering belong to the disciples.
   "together": the OTHER characters on screen who do that SAME action at the same moment, e.g. both disciples
   run off together, all three pull the rope together, all three fall down together, everyone celebrates:
   ["Golaya2"] (else leave it out). "pull" = heaving on a rope: use it on the line where they pull.
   "reactions": how each OTHER character on screen feels while hearing it, e.g. {{"Golaya": "shocked"}}
   (use the emotions list; the listeners' faces sell the joke: proud, shocked, nervous, angry, happy...).
   Use "neutral" only when nothing happens. "fall" only if they really fall down.
   "label" (only on 1 to 3 beats, never on beat 0): a short Sinhala NAME TAG shown at the top so a viewer
   without sound still follows: WHO this is the first time a new person appears, WHERE we are when the place
   changes, or WHEN it is, only on the first beat AFTER time has really passed (a new scene: that night, the
   next day). 1 to 4 words that fit THIS story: a person's name ("ගමේ ගොවියා"), a place ("පොළේ"), or a time
   (only when the lines themselves say that time has passed); NEVER what happens (not "දොර ගැලවීම"). Never a whole sentence, NEVER any word that is in that beat's
   spoken line (the caption already shows those), never on two beats in a row, never about a time that has
   not come yet.
   "icon" (optional, only where it really fits): one of {ICONS_OK} (question_marks = confusion, lightbulb = an
   idea, zzz = sleeping, sparkles = something magic or shiny, money_rain = money, confetti = celebration,
   bees = bees or wasps attacking).
   "prop" (optional): what the speaker HOLDS when the story is about a thing: clay_pot (any pot, jar or
   bowl), money_bag, coin, scroll, lantern, torch, broom, fish, letter, book, door (a whole house door
   carried by a person), closed_umbrella (rolled up, never opened){story_things(story)}. Mahadenamutta always
   holds his walking stick and the king his sword: NEVER give those two a prop (a thing they use is held by
   the person giving it to them, or shown as a picture). Nobody who pulls a rope holds a prop.
2) {f"PICTURES: a picture card appears above the characters while they talk. Choose up to {want} beat(s) "
    f"(never two beats in a row; beat 0 is fine) where SEEING THE THING makes the viewer follow or laugh. The "
    f"FIRST card ALWAYS goes on the line where the story's strange thing is first seen or said (the moon in the "
    f"well, the door in the market, the goat with the pot): the viewer must SEE it right away. Then: the "
    f"object, animal, place or result that line is about, ON the line that talks about it. The painter has not "
    f"read the story and paints exactly the words, so write ONE English sentence of 14 to 28 words that says "
    f"WHAT fills the picture, WHERE each thing is, and from where we look. Only THINGS: objects, animals, food, "
    f"buildings, nature. NEVER a person, never our characters, no hands (our own cartoon characters stay on "
    f"screen under the picture and do the acting). If the scene is at night, end with 'at night'. "
    f"Bad: 'the moon in the well' (the painter paints a well with the moon up in the sky). "
    f"Good: 'looking straight down into a round stone well: dark water fills the middle of the picture and one "
    f"bright full moon is reflected in that water, at night'. "
    f"Good: 'a white goat standing in a yard with its whole head stuck inside a round brown clay pot'. "
    f"FIRST read every line and find the ones that describe something the stage CANNOT show (our characters can "
    f"only: {', '.join(ACT_OK)}; they cannot hold fruit on their heads, look up at the sky, get soaked, climb, "
    f"carry big things...). EVERY such line MUST get a card, or the viewer hears something he never sees. "
    f"Up to TWO cards may show ONE of our own characters doing it (a CHARACTER CARD): start the text with @ and "
    f"his key, e.g. '@Golaya: sitting in a heap of mangoes with a bunch of bananas on his head, nose up at the "
    f"sky' or '@Golaya2: walking home in heavy rain, soaked, a closed umbrella under his arm'. Only Golaya, "
    f"Golaya2 or Mahadenamutta, alone, nobody else in it. "
    f"Painters cannot paint something MISSING: describe only what IS there (not 'a table where the box is "
    f"missing' but 'an empty wooden table with a clean square mark in the dust and two gold coins left on it'). "
    f"When the line is about people doing something off screen (thieves came, the house was robbed), show the "
    f"TRACES, never the people: 'an empty mud hut with no door, its clay pots knocked over, the wooden chest "
    f"open and empty, muddy footprints going in through the doorway'. "
    f"Good: 'an empty stone stand in a palace room where a golden treasure box used to be, two gold coins left "
    f"on the floor, at night'. Old Sri Lankan village or palace world, no text."
    if want else "PICTURES: none needed, return []."}
Return ONLY JSON: {{"beats": [{{"i": 0, "emotion": "", "action": "", "together": [], "reactions": {{}}, "label": "",
 "icon": "", "prop": ""}}],
 "inserts": [{{"beat": 0, "picture": ""}}]}}""", temperature=0.5) or {}
        acted = labels = 0
        r = r if isinstance(r, dict) else {}
        rows = r.get("beats") or r.get("lines") or []
        if isinstance(rows, dict):  # {"0": {...}, "1": {...}}
            rows = [dict(v, i=k) for k, v in rows.items() if isinstance(v, dict)]
        for it in rows:
            if not isinstance(it, dict):
                continue
            try:
                i = int(it.get("i", it.get("beat", it.get("index", -1))))
            except (TypeError, ValueError):
                continue
            if not 0 <= i < len(beats):
                continue
            b, on = beats[i], set(scene_of[i].get("characters", []))
            if it.get("emotion") in cb.EMOTIONS:
                b["emotion"] = it["emotion"]
            if re.search(r"කැරකෙ|කරකැවෙ|කරකවලා|ඔළුව කරක", b.get("text", "")) and it.get("action") in (
                    "tremble", "idle", "", None, "point", "shrug"):
                it["action"] = "dizzy"  # "my head is spinning!" was acted as trembling
            if re.search(r"ලණු|කඹ", b.get("text", "")) and re.search(r"ඇද|අදි|අදින", b.get("text", "")) \
                    and it.get("action") in ("tremble", "idle", "", None):
                it["action"] = "pull"  # "we pull the rope hard!" acted with trembling: show the rope
            if it.get("action") == "pull" and not re.search(r"ලණු|ඇද|කඹ", b.get("text", "")):
                it["action"] = "tremble"  # a rope is drawn only when the line talks about one (a door is not a rope)
            if it.get("action") in ACT_OK and not b.get("event_locked"):
                b["action"] = it["action"]
            reac = {k: v for k, v in (it.get("reactions") or {}).items() if k in on and v in cb.EMOTIONS}
            if reac:
                b["reactions"] = reac
            crew = [n for n in (it.get("together") or []) if n in on and n != b.get("focus")
                    and story["cast"].get(n, {}).get("role") != "kandyan_king"]
            text_ = b.get("text", "")
            if re.search(r"තුන්දෙනාම|තුන්දෙනා|ඔක්කොම|සේරම|හැමෝම", text_) or (
                    re.search(r"එකට", text_) and not re.search(r"දෙන්නා|දෙන්න", text_)):
                crew = [n for n in on if n != b.get("focus")  # "all three pulled": then all three DO it
                        and story["cast"].get(n, {}).get("role") != "kandyan_king"]
            elif re.search(r"ගෝලයෝ දෙන්නා|දෙන්නාම|දෙන්නා|දෙන්නගේ", text_) and focus_on():
                # "the two of them" = the two disciples (Mahadenamutta fell with them although he was not there)
                duo = [n for n in ("Golaya", "Golaya2") if n in on]
                if b.get("focus") not in duo and duo:
                    b["focus"] = duo[0]
                crew = [n for n in duo if n != b.get("focus")]
            elif re.search(r"අපිත්|අපි දෙන්න|අපි දෙන්නා", text_) and b.get("speaker") in on:
                crew = [n for n in on if n not in (b.get("focus"), b.get("speaker"), "Mahadenamutta")
                        and story["cast"].get(n, {}).get("role") != "kandyan_king"]  # "we too!": the disciples
            if crew and b.get("action") in ("run", "fall", "celebrate", "jump", "tremble", "walk", "pull", "dizzy"):
                b["together"] = crew
            else:
                b.pop("together", None)
            lab = FOREIGN.sub("", str(it.get("label") or "")).strip()
            said = {_clean(w) for w in b.get("text", "").split()}
            repeats = sum(1 for w in lab.split() if _clean(w) in said)
            prev_has = i > 0 and beats[i - 1].get("label")
            new_scene = i > 0 and scene_of[i] is not scene_of[i - 1]
            new_face = b.get("speaker") not in ("narrator", None) and all(
                x.get("speaker") != b["speaker"] for x in beats[:i])
            ours = re.search(r"මහ|දැනමු|දේනමු|ගෝල|රජ|අන්දරේ", lab)  # viewers know them; Gemini misspelt the name
            if re.search(r"පහුව|පසුව|උදේ|උදෑස|රෑ|රාත්‍ර|හවස|සවස|දවල්|දවස|පැය|පස්සේ|මැදියම", lab):
                before = scene_of[i - 1].get("light") if i > 0 else None  # a time tag needs time to have passed:
                if not new_scene or scene_of[i].get("light") == before:   # the light of the new scene is different
                    lab = ""
            if lab and i > 0 and (new_scene or new_face) and len(lab.split()) <= 3 and len(lab) <= 18 \
                    and labels < 4 and repeats == 0 and not prev_has and not ours:
                b["label"] = lab
                labels += 1
            if it.get("icon") in ICONS_OK and b.get("event", "none") in ("", "none", None, "brawl_cloud"):
                b["event"] = it["icon"]
            fixed_hands = b.get("focus") in ("Mahadenamutta", "Raja") or \
                story["cast"].get(b.get("focus"), {}).get("role") == "kandyan_king"  # stick and sword stay
            if it.get("prop") in cb.PROPS and not fixed_hands and b.get("action") != "pull" \
                    and (it["prop"] not in MADE_SPECS or it["prop"] in (story.get("new_props") or {})
                         or it["prop"] in prop_book()):
                b["prop"] = it["prop"]
            acted += 1
        cb.log(f"Director: acting set on {acted} of {len(beats)} lines, {labels} name tags")
        if not acted and _try == 1:
            cb.log("Director gave nothing usable: asking once more")
            continue
        added = 0
        for it in r.get("inserts") or []:
            i, pic = int(it.get("beat", -1)), thing_only(it.get("picture"))
            near = any(0 <= j < len(beats) and beats[j].get("insert") for j in (i - 1, i + 1))
            if pic and pic.startswith("@") and sum(str(x.get("insert", "")).startswith("@") for x in beats) >= 2:
                cb.log(f"Character card left out (two already): {pic}")
                continue
            if added < want and 0 <= i < len(beats) and pic and not beats[i].get("insert") and not near:
                beats[i]["insert"] = pic
                added += 1
                cb.log(f"Picture card on beat {i}: {pic}")
            elif it.get("picture") and not pic:
                cb.log(f"Picture left out (people in it): {it.get('picture')}")
        break
    except Exception as e:
        cb.log(f"Director pass skipped ({e})")
    finally:
        _QUALITY["on"] = q
    _NOW["story"] = story
    force_key_card(story)
    props_fit_words(story)
    make_things(story)  # paints (or loads) the new things; one that cannot be made is not held
    return storyboard(picture_rules(story))  # the pictures are proved before any voice is made


HEAD_ICONS = {"question_marks", "lightbulb", "zzz", "sparkles"}  # drawn above a head: the picture card would hide them


JOY = ("happy", "smug")
SHOCK_BODY = {"shocked": "tremble", "nervous": "tremble", "crying": "tremble", "sad": "idle", "angry": "point",
              "neutral": "idle"}


def body_fits_feeling(b):
    """The body says the same as the face (owner: "why do they jump? the feeling must come through the face and
    the body"). A jump or a celebration is only for joy: shocked, scared or crying -> trembling, angry -> pointing.
    Others join a jump or celebration only when they are happy too (the disciples are nervous when the master is
    shocked: they do not jump with him)."""
    act, emo = b.get("action"), b.get("emotion") or "neutral"
    if act in ("jump", "celebrate") and emo not in JOY:
        b["action"] = SHOCK_BODY.get(emo, "idle")
        b.pop("together", None)
    elif act in ("jump", "celebrate") and b.get("together"):
        reac = b.get("reactions") or {}
        b["together"] = [n for n in b["together"] if reac.get(n, emo) in JOY]
        if not b["together"]:
            b.pop("together")


# ----------------------------------------------------------------- made things: what the kit does not have
# Owner, 6 Dec 2026: "the chair story went wrong because the thing it needs is not there. Design the things each
# story needs automatically." A story may now name a thing the kit lacks ("new_props"). The painter paints that
# thing alone on white, the white is cut away, a viewer AI checks the cut-out, and the rig carries it: in a hand,
# balanced on the head, or standing on the ground beside the person. Every good thing is kept in made_props/ and
# offered to all later stories, so the kit grows by itself. A thing that cannot be made well is simply not held.
PROP_DIR = Path(__file__).resolve().parent / "made_props"
CARRY = ("hand", "head", "ground")
CARRY_WORDS = {"hand": "in a hand", "head": "on the head", "ground": "on the ground beside him"}
PROP_UNITS = {"hand": {"small": 110, "medium": 165, "big": 225},    # the thing's longest side in rig units
              "head": {"small": 135, "medium": 200, "big": 280},    # (a head is 216 wide, a person about 600 tall)
              "ground": {"small": 190, "medium": 320, "big": 470}}
NOT_A_THING = re.compile(r"\b(temple|stupa|pagoda|dagoba|shrine|statue|idol|buddha|gods?|goddess|cross|church|"
                         r"mosque|kovil|bo tree|bodhi|monk|priest|guns?|pistol|rifle|knife|knives|sword|dagger|"
                         r"axe|blood|bloody|corpse|skull|cigarettes?|cigar|beer|arrack|liquor|toddy|wine)\b", re.I)
MADE_SPECS = {}  # name -> {"what", "word", "carry", "size"}: made before, or asked for by this run's story
MADE = {}        # name -> {"surf", "pw", "ph", "k", "w", "h"}: the cut-out, ready to draw in this run
_BOOK = {}
_NO_THING = set()  # could not be made in this run: not tried again


def _p_nothing(ctx, t):  # a made thing is drawn by draw_prop() / draw_head_load()
    pass


def prop_slug(name):
    return "_".join(re.findall(r"[a-z0-9]+", str(name or "").lower()))[:24].strip("_")


def word_stem(word):
    """'පුටුව' -> 'පුටු': the Sinhala word without its last letter, so පුටුවක් and පුටුවේ are found too."""
    parts = re.findall(r"[඀-෿‍]+", str(word or ""))
    w = parts[0] if parts else ""
    base = [i for i, ch in enumerate(w) if "අ" <= ch <= "ෆ"]
    return w[:base[-1]] if len(base) >= 3 else w


def prop_book():
    """Every thing made so far (made_props/props.json), read once: name -> {"what", "word", "carry", "size"}."""
    if not _BOOK.get("read"):
        _BOOK["read"], _BOOK["props"] = True, {}
        try:
            data = json.loads((PROP_DIR / "props.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for name, sp in (data.items() if isinstance(data, dict) else []):
            if isinstance(sp, dict) and sp.get("what") and (PROP_DIR / f"{name}.png").exists():
                _BOOK["props"][name] = {"what": str(sp["what"]), "word": str(sp.get("word") or ""),
                                        "carry": sp.get("carry") if sp.get("carry") in CARRY else "hand",
                                        "size": sp.get("size") if sp.get("size") in PROP_UNITS["hand"] else "medium"}
    return _BOOK["props"]


def register_thing(name, spec):
    """Makes the name valid for the engine and the rig (the picture itself comes later, in make_things)."""
    MADE_SPECS[name] = spec
    cb.PROPS[name] = (_p_nothing, "upright")
    loads = getattr(cb, "HEAD_LOADS", None)
    if loads is None:
        loads = cb.HEAD_LOADS = set()
    (loads.add if spec["carry"] == "head" else loads.discard)(name)


def read_new_props(story):
    """story["new_props"] as the writer gave it (a list or a dict) -> {name: spec}, only usable things, at most 3
    new ones. A name the kit already has is left to the kit."""
    raw = story.get("new_props") or []
    if isinstance(raw, dict):
        raw = [dict(v, name=v.get("name") or k) for k, v in raw.items() if isinstance(v, dict)]
    out, fresh = {}, 0
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict):
            continue
        name = prop_slug(it.get("name"))
        what = re.sub(r"\s+", " ", str(it.get("what") or "")).strip(" .")
        if not name:
            continue
        if name in MADE_SPECS:  # made before, or asked for by an earlier draft of this run
            out[name] = MADE_SPECS[name]
            continue
        if name in cb.PROPS or len(what.split()) < 2:  # the kit draws that one itself
            continue
        if PEOPLE_WORDS.search(what) or NOT_A_THING.search(what) or NOT_A_THING.search(name.replace("_", " ")):
            cb.log(f"New thing refused (a person, a weapon or a religious thing): {name} = {what}")
            continue
        if fresh >= 3:
            break
        fresh += 1
        carry = str(it.get("carry") or "").lower()
        size = str(it.get("size") or "").lower()
        spec = {"what": what[:140], "word": (re.findall(r"[඀-෿‍]+", str(it.get("word") or "")) or [""])[0],
                "carry": carry if carry in CARRY else "hand", "size": size if size in PROP_UNITS["hand"] else "medium"}
        register_thing(name, spec)
        out[name] = spec
    story["new_props"] = out
    return out


def thing_named(name, words):
    """Do these spoken lines talk about the made thing? (no Sinhala word given = cannot tell = yes)"""
    stems = [word_stem(w) for w in str(MADE_SPECS.get(name, {}).get("word") or "").split("|")]
    stems = [x for x in stems if x]
    return not stems or any(x in words for x in stems)  # ("කුකුළා|කිකිළි": either name will do)


def made_line():
    book = prop_book()
    if not book:
        return ""
    return (" Things made before, ready to use (put the name in \"prop\", do not list them again): "
            + "; ".join(f"{n} = {s['what']} ({CARRY_WORDS[s['carry']]})" for n, s in list(book.items())[:24]) + ".")


def thing_prompt(what):
    # ("sticker" is not said: painters then add a white rim and a drop shadow around the thing)
    return (f"One thing only: {what}. A flat 2D cartoon clip-art drawing in the style of a children's TV cartoon: "
            f"a thick dark outline all around it, flat bright colours, simple shapes, from an old Sri Lankan "
            f"village. The whole thing is seen from the side, complete, in the middle, filling about two thirds of "
            f"the picture, alone on a plain pure white background. No shadow, no white rim, no ground, no floor, no "
            f"table, no scenery, no people, no hands, no text, no letters, no frame.")


def _cf_thing_picture(what):
    keep = cb.CF_MODELS
    cb.CF_MODELS = [m for m in keep if any(k in m[0] for k in CARD_MODELS)] or keep
    try:
        return cb.cloudflare_background(f"(a thing to carry) {what}", prompt=thing_prompt(what), size=(768, 768))
    finally:
        cb.CF_MODELS = keep


def _flood(seed, room):
    """Every pixel of `room` that can be reached from `seed` (4 neighbours). Whole runs of a row, then of a
    column, are filled at once, so it needs only a few rounds (numpy only: the bot has no scipy)."""
    import numpy as np

    def runs(reach, free):
        ids = np.cumsum(~free, axis=1) + np.arange(free.shape[0])[:, None] * (free.shape[1] + 1)
        hit = np.zeros(int(ids.max()) + 1, bool)
        hit[ids[reach]] = True
        return free & hit[ids]

    reach = seed & room
    for _ in range(400):
        nxt = runs(reach, room)
        nxt = runs(nxt.T, room.T).T
        if nxt.sum() == reach.sum():
            break
        reach = nxt
    return reach


def cut_out(img, holes=False):
    """The painted thing without its white paper: (an RGBA picture cropped to the thing, "") or (None, why not).
    Only paper that touches the picture's edge is removed, so white INSIDE the outline stays (a white hen).
    holes=True also removes paper shut in by the thing (between the rungs of a ladder, inside a handle)."""
    import numpy as np
    from PIL import ImageFilter
    img = img.convert("RGB")
    rgb = np.asarray(img).astype(np.int16)
    h, w = rgb.shape[:2]
    rim = np.concatenate([rgb[:6].reshape(-1, 3), rgb[-6:].reshape(-1, 3),
                          rgb[:, :6].reshape(-1, 3), rgb[:, -6:].reshape(-1, 3)])
    paper_rgb = np.median(rim, axis=0)
    if (np.abs(rim - paper_rgb).max(axis=1) < 40).mean() < 0.9:
        return None, "the thing touches the picture's edge, or the background is not plain"
    if paper_rgb.min() < 150:
        return None, "the background is dark, not white"
    dist = np.abs(rgb - paper_rgb).max(axis=2)
    grey = (rgb.max(axis=2) - rgb.min(axis=2) < 26) & (rgb.min(axis=2) > 168)  # a soft shadow on the paper
    paper = (dist < 34) | (grey if paper_rgb.max() - paper_rgb.min() < 30 else False)
    seed = np.zeros((h, w), bool)
    seed[0], seed[-1], seed[:, 0], seed[:, -1] = True, True, True, True
    thing = ~_flood(seed, paper)
    if holes:  # shut-in paper: only real patches (tiny white highlights, like an eye, stay)
        inner = Image.fromarray(((dist < 16) & thing).astype(np.uint8) * 255)
        inner = inner.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(7))
        thing &= ~((np.asarray(inner) > 0) & (dist < 24))
    pieces, rest = [], thing.copy()
    for _ in range(6):  # the thing itself (its biggest pieces); loose specks, drops and stars are left out
        if rest.sum() < 0.002 * h * w:
            break
        ys, xs = np.nonzero(rest)
        i = int(np.argmin((ys - ys.mean()) ** 2 + (xs - xs.mean()) ** 2))
        one = np.zeros((h, w), bool)
        one[ys[i], xs[i]] = True
        piece = _flood(one, rest)
        pieces.append(piece)
        rest &= ~piece
    if not pieces:
        return None, "nothing was painted"
    big = max(int(p.sum()) for p in pieces)
    keep = np.zeros((h, w), bool)
    for p in pieces:
        if p.sum() >= 0.12 * big:
            keep |= p
    share = keep.sum() / (h * w)
    if share < 0.03:
        return None, "the thing is too small"
    if share > 0.8:
        return None, "the picture is full: there is no plain background around the thing"
    ys, xs = np.nonzero(keep)
    if ys.min() < 3 or xs.min() < 3 or ys.max() > h - 4 or xs.max() > w - 4:
        return None, "the thing is cut off at the picture's edge"
    alpha = Image.fromarray(keep.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(3)) \
        .filter(ImageFilter.GaussianBlur(0.8))
    out = img.convert("RGBA")
    out.putalpha(alpha)
    out = out.crop((max(0, xs.min() - 4), max(0, ys.min() - 4), min(w, xs.max() + 5), min(h, ys.max() + 5)))
    k = 420 / max(out.size)
    if k < 1:
        out = out.resize((max(1, round(out.width * k)), max(1, round(out.height * k))), Image.LANCZOS)
    return out, ""


def thing_check(cut, what):
    """A viewer AI looks at the cut-out on a plain backdrop. None = the check could not run."""
    from io import BytesIO
    back = Image.new("RGB", (512, 512), (70, 150, 170))
    c = cut.copy()
    c.thumbnail((430, 430), Image.LANCZOS)
    back.paste(c, ((512 - c.width) // 2, (512 - c.height) // 2), c)
    buf = BytesIO()
    back.save(buf, "JPEG", quality=85)
    r = cb.gemini_vision(f"""This cut-out sticker was made for a cartoon: a person in the cartoon will carry it. It
must show exactly this ONE thing: "{what}".
It is shown here on a plain blue-green backdrop (the backdrop is not part of it).
"shows": true only if a viewer sees at once that it is that thing, and the thing is complete (nothing cut off).
"alone": true if nothing else is in it (no second different object, no ground, no table, no scenery, no grey
shadow blob under it).
"people": true if any person, face or hand is in it. "text": true if letters or words are in it.
"religious": true if any temple, stupa, statue or religious symbol is in it.
"paper": true if white or light patches of the old paper background are still stuck INSIDE or around the thing
where one should see the blue-green backdrop through it (between legs or rungs, inside a handle, a white rim
around it).
"cartoon": true if it is a simple flat cartoon drawing with a dark outline (false for a photo or a 3D render).
Return ONLY JSON: {{"shows": true, "alone": true, "people": false, "text": false, "religious": false,
"paper": false, "cartoon": true, "sees": "what it really shows"}}""", [buf.getvalue()])
    return r if isinstance(r, dict) else None


def make_thing(name, spec):
    """Paints, cuts out and checks one thing: two tries. None = no good picture (the thing is then not held)."""
    if cb.OFFLINE:
        return None
    if not (cb.CF_ACCOUNT_ID and cb.CF_API_TOKEN):
        cb.log(f"New thing '{name}': no Cloudflare key (CF_ACCOUNT_ID / CF_API_TOKEN), it cannot be painted")
        return None
    what = spec["what"]
    good = lambda r: r.get("shows") and r.get("alone") and not r.get("people") and not r.get("text") \
        and not r.get("religious") and r.get("cartoon") is not False
    for attempt in (1, 2):
        img = _cf_thing_picture(what if attempt == 1 else f"{what} (ONE single object, drawn whole, far from the "
                                                          f"picture's edges)")
        if img is None:
            cb.log(f"New thing '{name}': the painter gave nothing")
            return None
        cut, why = cut_out(img)
        if cut is None:
            cb.log(f"New thing '{name}' FAILED (try {attempt}): {why}")
            continue
        r = thing_check(cut, what)
        if r is None:
            cb.log(f"New thing '{name}': the check could not run, the cut-out is used as it is")
            return cut
        if good(r) and r.get("paper"):  # paper left between its legs or rungs: cut the shut-in paper too
            cut2, _ = cut_out(img, holes=True)
            r2 = thing_check(cut2, what) if cut2 is not None else None
            if r2 and good(r2):
                cb.log(f"New thing '{name}' OK (try {attempt}, shut-in paper removed): {r2.get('sees', '')}")
                return cut2
        if good(r):
            cb.log(f"New thing '{name}' OK (try {attempt}): {r.get('sees', '')}")
            return cut
        why = ("a person or a hand in it" if r.get("people") else "letters in it" if r.get("text")
               else "a religious thing in it" if r.get("religious") else "not alone (ground, shadow or a second "
               "object)" if r.get("shows") and not r.get("alone") else "not a flat cartoon drawing"
               if r.get("shows") and r.get("cartoon") is False else "it does not show the thing")
        cb.log(f"New thing '{name}' FAILED (try {attempt}, {why}): the painter drew '{r.get('sees', '')}'")
    return None


def set_down(img):
    """A head load is set down on its TWO lowest feet (the painter drew the first chair in perspective, so on the
    head it stood on one leg): the picture is turned a little until those two feet are level, and the middle
    between them goes over the middle of the head. (the turned picture, sideways shift in pixels). A thing with
    one flat bottom (a basket, a sack) is left as it is."""
    import numpy as np

    def feet(im):
        a = np.asarray(im)[..., 3] > 128
        h, w = a.shape
        low = np.where(a.any(axis=0), h - 1 - np.argmax(a[::-1], axis=0), -1)  # every column's lowest solid pixel
        near = low > h * 0.72
        out, x = [], 0
        while x < w:
            if near[x]:
                x0 = x
                while x < w and near[x]:
                    x += 1
                out.append((int(low[x0:x].max()), x0 + int(np.argmax(low[x0:x])), x - x0))
            else:
                x += 1
        return sorted(out, reverse=True), w

    ft, w = feet(img)
    if len(ft) < 2 or ft[0][2] > 0.45 * w:  # one broad bottom: it sits as it is
        return img, 0.0
    (y1, x1, _), (y2, x2, _) = ft[0], ft[1]
    if abs(x2 - x1) < 0.15 * w:
        return img, 0.0
    turn = max(-16.0, min(16.0, math.degrees(math.atan2(y1 - y2, abs(x2 - x1)))))
    if turn > 1.5:
        img = img.rotate(-turn if x2 > x1 else turn, resample=Image.BICUBIC, expand=True)  # the higher foot comes down
        box = img.getbbox()
        img = img.crop(box) if box else img
        ft, w = feet(img)
        if len(ft) < 2:
            return img, 0.0
        (y1, x1, _), (y2, x2, _) = ft[0], ft[1]
    return img, (x1 + x2) / 2 - w / 2


def ready_thing(name):
    """The cut-out of a made thing, loaded for drawing: from made_props/ when it was made before, else made now
    and kept there (the workflow saves that folder into the repository). False = it cannot be shown."""
    if name in MADE:
        return True
    spec = MADE_SPECS.get(name)
    if not spec or name in _NO_THING:
        return False
    path = PROP_DIR / f"{name}.png"
    img = None
    if path.exists():
        try:
            img = Image.open(path).convert("RGBA")
        except OSError:
            img = None
    if img is None:
        try:
            img = make_thing(name, spec)
        except Exception as e:  # never lose a video over a thing
            cb.log(f"New thing '{name}' skipped ({type(e).__name__}: {e})")
            img = None
        if img is None:
            _NO_THING.add(name)
            return False
        try:
            PROP_DIR.mkdir(parents=True, exist_ok=True)
            img.save(path)
            book = dict(prop_book())
            book[name] = spec
            _BOOK["props"] = book
            (PROP_DIR / "props.json").write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError as e:
            cb.log(f"New thing '{name}' could not be saved ({e}): used in this video only")
    try:  # a copy beside the video (the 7-day artifact), so the owner can see what was made
        cb.OUT_DIR.mkdir(parents=True, exist_ok=True)
        img.save(cb.OUT_DIR / f"thing-{name}.png")
    except OSError:
        pass
    k = PROP_UNITS[spec["carry"]][spec["size"]] / max(img.size)
    off = 0.0
    if spec["carry"] == "head":  # (the kept picture stays as painted: only the drawing is set down)
        try:
            img, off = set_down(img)
        except Exception:
            off = 0.0
    MADE[name] = {"surf": cb.pil_to_surface(img), "pw": img.width, "ph": img.height, "k": k,
                  "w": img.width * k, "h": img.height * k, "dx": -off * k}
    return True


def make_things(story):
    """Before the voices are made: every made thing this story uses is painted (or loaded). A thing that cannot
    be made is taken out of the story's hands; the story plays on without it."""
    beats = [b for sc in story.get("scenes") or [] for b in sc.get("beats") or []]
    used = []
    for b in beats:
        for n in [b.get("prop")] + list((b.get("give") or {}).values()):
            if n in MADE_SPECS and n not in used:
                used.append(n)
    for name in used:
        if ready_thing(name):
            cb.log(f"Thing ready: {name} ({MADE_SPECS[name]['what']}; carried "
                   f"{CARRY_WORDS[MADE_SPECS[name]['carry']]})")
            continue
        cb.log(f"No good picture of '{name}': nobody holds it in this video")
        for b in beats:
            if b.get("prop") == name:
                b.pop("prop")
            if name in (b.get("give") or {}).values():
                b["give"] = {k: v for k, v in b["give"].items() if v != name}
    return story


def _paint_thing(ctx, name, x, bottom, rot=0.0):
    """The cut-out with the middle of its bottom edge at (x, bottom), in the rig's units."""
    m = MADE.get(name)
    if not m:
        return
    ctx.save()
    ctx.translate(x, bottom)
    if rot:
        ctx.rotate(rot)
    ctx.scale(m["k"], m["k"])
    ctx.set_source_surface(m["surf"], -m["pw"] / 2, -m["ph"])
    ctx.paint()
    ctx.restore()


def _draw_made(ctx, name, hand, face):
    """A made thing in the forward hand, or standing on the ground beside the person, his hand on it."""
    m, spec = MADE.get(name), MADE_SPECS.get(name)
    if not m or not spec or spec["carry"] == "head":  # (a head load is drawn by draw_head_load)
        return
    hx, hy = hand
    f = 1 if face >= 0 else -1
    if hy > -60 or getattr(cb, "HOLDER_ON_FLOOR", False):  # sat down hard on the ground: the thing lies beside him
        if spec["carry"] == "ground":  # a tall thing falls over, away from him
            return _paint_thing(ctx, name, hx + f * 70, -4.0, rot=f * 1.25)
        return _paint_thing(ctx, name, hx + f * (m["w"] / 2 + 30), -4.0, rot=f * 0.35)
    if spec["carry"] == "ground":
        return _paint_thing(ctx, name, hx + f * (m["w"] / 2 - 16), -6.0)
    _paint_thing(ctx, name, hx + f * 6, hy + m["h"] * 0.6)  # the fist closes over its upper part


def draw_head_load(ctx, name, R, f, fallen):
    """Called by the rig. Standing: the origin is the middle of the head (the thing sits on the crown and nods
    with it). fallen: the origin is the feet, and the thing lies on the ground behind the person."""
    m = MADE.get(name)
    if not m:
        return
    if fallen:
        return _paint_thing(ctx, name, -f * (150 + m["w"] / 2), -4.0, rot=-f * 0.45)
    _paint_thing(ctx, name, m.get("dx", 0.0), -R + min(24.0, m["h"] * 0.12))


def story_things(story):
    """For the director: the made things this story may put in a hand."""
    mine = story.get("new_props") if isinstance(story.get("new_props"), dict) else {}
    names = {**{n: sp for n, sp in prop_book().items()}, **mine}
    if not names:
        return ""
    return ", or a thing made for this page: " + ", ".join(
        f"{n} ({sp['what']}, carried {CARRY_WORDS[sp['carry']]})" for n, sp in list(names.items())[:12])


def carry_plan(story):
    """Who carries a made thing on which line. It is held from the line that gives it until that scene ends (a
    later scene must give it again), so the chair is gone once it has been delivered. A line whose speaker carries
    a load on the head or beside him is framed whole: the load must be seen."""
    held, kit = {}, {}
    for sc in story.get("scenes") or []:
        on = sc.get("characters") or []
        words = " ".join(str(x.get("text", "")) for x in sc.get("beats") or [])
        first = True
        for b in sc.get("beats") or []:
            b.pop("hands", None)
            b.pop("load", None)
            hands = {}
            if first:  # a new scene: every made thing is put down
                first = False
                hands = {n: "none" for n in held}
                held.clear()
                # ... and a kit thing too, unless this scene still talks about it (the door carried to the
                # market stays; the clay pot from the washing scene does not: in the next scene it poked into
                # close-ups from the frame's edge, "a pot floating", 6 Dec 2026)
                for n, p in list(kit.items()):
                    if not re.search(PROP_WORDS[p], words):
                        hands[n] = "none"
                        kit.pop(n)
            for who, name in (b.get("give") or {}).items():  # a thing the joke itself hands out (or takes back)
                if name == "none":
                    if who in on and who != "Mahadenamutta":
                        hands[who] = "none"
                    held.pop(who, None)
                elif who in on and name in MADE_SPECS and who != "Mahadenamutta":
                    hands[who] = held[who] = name
            p, who = b.get("prop"), b.get("focus")
            for w2, n2 in (b.get("give") or {}).items():
                if n2 == "none":
                    kit.pop(w2, None)
            if p in MADE_SPECS and who in on and who != "Mahadenamutta":
                held[who] = p
                kit.pop(who, None)
                hands.pop(who, None)  # the engine reads "prop" itself
            elif p in MADE_SPECS:
                b.pop("prop")  # nobody on screen to hold it (or the master, who keeps his stick)
            elif p:
                if who in held:
                    held.pop(who)  # a kit thing takes its place
                hands.pop(who, None)
                if p in PROP_WORDS and who in on and who != "Mahadenamutta":
                    kit[who] = p
            if hands:
                b["hands"] = hands
            mine = held.get(who)
            if mine:
                b["load"] = MADE_SPECS[mine]["carry"]
                if b["load"] in ("head", "ground") and b.get("shot") in (
                        "closeup", "extreme_closeup", "medium", "over_shoulder", "low_angle", "dutch"):
                    b["shot"] = "full"
                elif b["load"] == "hand" and b.get("shot") in ("closeup", "extreme_closeup", "over_shoulder"):
                    b["shot"] = "full"  # in a close-up the hen swung up beside his face from the frame's edge
                elif b["load"] == "hand" and b.get("action") == "point" and b.get("shot") in (
                        "medium", "low_angle", "dutch"):
                    # a pointing arm holds the thing out past the frame's edge (6 Dec 2026: "now let us wash this
                    # pot too!" and the pot was cut off); standing still he holds it up in front of him
                    b["action"] = "idle"
    return story


# What each prop is called in the story. A prop is shown only when its scene talks about it (owner, 6 Dec 2026:
# "the disciples hold up a DOOR instead of the chair": the kit has no chair, so the director gave them the door).
PROP_WORDS = {
    "door": r"දොර", "clay_pot": r"මුට්ටි|වළං|කළය|කළේ|හට්ටි|බඳුන|පෝච්චි|භාජන|වතුර|බත්", "money_bag": r"සල්ලි|මල්ල|කාසි|රන්",
    "coin": r"කාසි|සල්ලි|රන්", "scroll": r"ලියුම|හසුන|පත්‍ර|ලිය", "lantern": r"පහන|ලාම්පු|එළිය|රෑ", "torch": r"පන්දම|ගින්",
    "broom": r"ඉදල|කොස්ස|අතුගා|මදින", "fish": r"මාළු|කරවල", "flowers": r"මල්", "map": r"සිතියම",
    "closed_umbrella": r"කුඩ",
}


def props_fit_words(story):
    for sc in story.get("scenes") or []:
        words = " ".join(str(b.get("text", "")) for b in sc.get("beats") or [])
        for b in sc.get("beats") or []:
            p = b.get("prop")
            if b.get("prop_ok"):  # put there by the storyboard repair, which saw the picture
                continue
            if p in PROP_WORDS and not re.search(PROP_WORDS[p], words):
                b.pop("prop")
            elif p in MADE_SPECS and not thing_named(p, words):
                b.pop("prop")
    return story


MASTER_CALM = {"jump": "idle", "celebrate": "point"}  # what Mahadenamutta does instead (the bouncing is the disciples')


_HUM = re.compile(r"[\sම්\u200dහංඃ!?.,…~\-]+")
_SHUT = []  # (start, end) of the lines hummed through a shut mouth, in the film being drawn right now


def hum_line(text):
    """A line that is only a hum behind shut lips ("ම්ම්! ම්ම්!"), not words."""
    t = str(text or "")
    return "ම්" in t and bool(_HUM.fullmatch(t))


def shut_render(story, voice, audio, beats, out_path, tmp):
    """A hummed line keeps the lips SHUT (the published cow video, 6 Dec 2026: the joke is "keep your mouth shut",
    yet the disciples' mouths opened and closed with the humming sound, like talking)."""
    _SHUT[:] = [(b["start"], b["end"]) for b in beats if hum_line(b.get("text"))]
    try:
        return _engine["render"](story, voice, audio, beats, out_path, tmp)
    finally:
        _SHUT[:] = []


def shut_levels(voice, n):
    lv = _engine["mouth_levels"](voice, n)
    for a, z in _SHUT:
        lv[max(0, int(a * cb.FPS) - 1):int(z * cb.FPS) + 2] = 0.0
    return lv


# THE COLD OPEN (the page's own numbers, 8 Dec 2026: reach follows the share of viewers still there after three
# seconds - fire 50%, wash 48%, umbrella 43%, cow 26% - and most who leave are gone by 0:02. Every video opened
# the same way: Mahadenamutta standing and giving an order). With COLD_OPEN on, the video opens with its funniest
# moment for COLD_SECONDS: the same stage, the same people doing what they do at that line, its picture card, the
# hook words and no line of talk; then the story starts as before. It is drawn by the real renderer: all the
# story's lines up to that moment are put before time zero, so everybody stands, lies and holds exactly what he
# does there. The clip is joined in front without encoding the film a second time, the lines' times are moved
# along (the checks after the render look at the right frames), and the cover (the frame at 0.55 s) becomes that
# moment. Anything goes wrong: the video stays as it was. The owner saw two samples (the three falling; the card
# of the sleepless master) and said "put it in".
COLD_DEFAULT = "yes"  # (owner, 9 Dec 2026, after two samples: "put it in"; COLD_OPEN = no switches it off)
COLD_SECONDS = 1.5
COLD_LEAD = 0.1      # the moment begins this long before the first frame: the camera and the card are already there
COLD_TITLE_Y = 0.52  # with a picture card on that line the hook words sit between the card and the heads
_COLD = {"drop": 0.0}


def cold_on():
    return (os.getenv("COLD_OPEN") or COLD_DEFAULT).strip().lower() in ("yes", "on", "1", "true")


def cold_line(story):
    """The number of the line the video opens with (counted through the whole story), or None. A script may name
    it itself ("cold_line"); else our own man doing the deed in a picture or the disciples falling together come
    first, then a picture of things on a line where somebody cheers, shakes or sways (the mangoes: the heap of
    rotten ones they cheer at, not the fresh ones they only look at), then any picture. Never one of the first
    two lines or the last (the order and the proud answer)."""
    lines = [b for sc in story.get("scenes") or [] for b in sc.get("beats") or []]
    n = story.get("cold_line")
    if isinstance(n, int) and 0 <= n < len(lines):
        return n
    best, at = 0, None
    end = max((i for i, b in enumerate(lines) if "කිව්වේ" in str(b.get("text") or "")
               and b.get("speaker") in ("Golaya", "Golaya2") and i >= len(lines) - 3), default=len(lines) - 1)
    for i, b in enumerate(lines[:end]):
        if i < 2:
            continue
        card = str(b.get("insert") or "")
        if card and _CARDS.get(card, True) is None:
            card = ""  # (that picture could not be painted)
        fell = b.get("action") == "fall"
        lively = b.get("action") in ("celebrate", "jump", "tremble", "dizzy")
        score = (5 if card.startswith("@") else 2 + lively if card else 0) + (5 if fell and b.get("together") else 1 if fell else 0)
        if score > best:
            best, at = score, i
    return at if best >= 2 else None


def cold_beats(story, key):
    """The lines of the renderer for the cold open: line `key` plays from time zero with no words; every line
    before it lies before time zero and only leaves its traces (who fell, who came, who holds what)."""
    out, i = [], 0
    for si, sc in enumerate(story["scenes"]):
        for b in sc["beats"]:
            if i > key:
                break
            c = json.loads(json.dumps(b))
            c.update(scene=si, text="", words=[], pause=False)
            if i < key:
                c.update(start=-4.0 * (key - i) - 2.0, end=-4.0 * (key - i) + 1.0, event="none")
                c.pop("insert", None)
            else:
                c.update(start=-COLD_LEAD, end=COLD_SECONDS, insert_from=0)
                if c.get("insert"):
                    c["shot"] = "full"  # the card above, the words in the middle, everybody below
                # the camera is already where this line needs it (else the first frames glide in from the line
                # before): the same line once more just before time zero, standing still, with no picture
                still = dict(c, start=-1.5, end=-0.3, action="idle", event="none")
                still.pop("insert", None)
                out.append(still)
            c.pop("label", None)
            out.append(c)
            i += 1
    return out


def cold_sound(beat):
    """A pop for the title, a thud for a fall (a boing for anything else), a whoosh into the story."""
    import numpy as np
    track = np.zeros(int(cb.SR * COLD_SECONDS), np.float32)
    cb.place(track, cb.sfx_pop(), 0.02, 0.5)
    if beat.get("action") == "fall":
        cb.place(track, cb.sfx_thud(), 0.35 - COLD_LEAD, 0.7)
    else:
        cb.place(track, cb.sfx_boing(), 0.18, 0.3)
    cb.place(track, cb.sfx_whoosh(0.4), COLD_SECONDS - 0.42, 0.35)
    return track


def cold_clip(story, key, path, tmp):
    """Draws the cold open with the real renderer (silent lips, the hook words on)."""
    import numpy as np
    beats = cold_beats(story, key)
    say = cb.log
    cb.log = lambda m: None if str(m).startswith(_BOARD_QUIET) else say(m)
    _COLD["drop"] = COLD_TITLE_Y - 0.14 if beats[-1].get("insert") else 0.0
    try:
        sound = cold_sound(beats[-1])
        _engine["render"](story, np.zeros(len(sound), np.float32), sound, beats, path, tmp)
    finally:
        cb.log, _COLD["drop"] = say, 0.0
    return sound


def cold_render(story, voice, audio, beats, out_path, tmp):
    """The film, and (COLD_OPEN on) its funniest moment joined in front of it."""
    import shutil
    import subprocess
    import numpy as np
    shut_render(story, voice, audio, beats, out_path, tmp)
    if not cold_on() or cb.FPS == BOARD_FPS or story.get("mode") == "silent" or not story.get("hook"):
        return
    try:
        key = cold_line(story)
        if key is None:
            cb.log("Cold open: no line with a picture or a fall to open with; the video starts as usual")
            return
        clip, joined = Path(tmp) / "cold.mp4", Path(tmp) / "with_cold.mp4"
        sound = cold_clip(story, key, clip, tmp)
        wav, parts = Path(tmp) / "cold_mix.wav", Path(tmp) / "cold_parts.txt"
        cb.save_wav(np.concatenate([sound, np.asarray(audio, np.float32)]), wav)
        parts.write_text(f"file '{clip}'\nfile '{Path(out_path).resolve()}'\n", encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(parts), "-i", str(wav),
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                        "-shortest", "-movflags", "+faststart", str(joined)], check=True, timeout=300)
        want = len(sound) / cb.SR + len(audio) / cb.SR
        seen = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                               "stream=nb_read_frames", "-of", "csv=p=0", str(joined)], capture_output=True, text=True,
                              timeout=300).stdout.strip()
        if not seen.isdigit() or abs(int(seen) / cb.FPS - want) > 0.5:
            raise RuntimeError(f"the joined film has {seen or 'no'} frames, {want * cb.FPS:.0f} were expected")
        shutil.move(str(joined), str(out_path))
        for b in beats:  # the film is COLD_SECONDS longer at the front: every line moves along
            b["start"], b["end"] = b["start"] + COLD_SECONDS, b["end"] + COLD_SECONDS
            b["words"] = [(a + COLD_SECONDS, z + COLD_SECONDS, w) for a, z, w in b.get("words") or []]
        line = [b for sc in story["scenes"] for b in sc["beats"]][key]
        story["cold_open"] = {"line": key, "seconds": COLD_SECONDS}
        cb.log(f"Cold open: the video starts with line {key + 1} for {COLD_SECONDS} s "
               f"({'its picture, ' if line.get('insert') else ''}{line.get('action')}; the hook words on it)")
    except Exception as e:  # never lose a video over its opening
        cb.log(f"Cold open skipped ({type(e).__name__}: {e}): the video starts as usual")


def cover_once(video_path, hook=None, at=0.55):
    """The cover is the frame at 0.55 s. On this page that frame already carries the hook words (they are shown
    in the video), and the engine wrote them on it a second time: every cover of the page had its title doubled,
    one over the other (found 9 Dec 2026 in the reel artifacts). The words are on it once now."""
    return _engine["make_cover"](video_path, None if HOOK_ON_SCREEN else hook, at)


def series_moods(story):
    """The series' faces (owner's reels, 5 Dec 2026: Mahadenamutta red with anger while only GIVING the order, a
    disciple red with anger when he proudly refuses to let go). The disciples are never angry: they are proud,
    happy, nervous or shocked. Mahadenamutta is calm and sure of himself while he gives the order (first scene);
    his anger comes only when he finds out what they did."""
    if not focus_on() or story.get("format") != "folk":
        return story
    props_fit_words(story)
    scenes = story.get("scenes") or []
    for si, sc in enumerate(scenes):
        for bi, b in enumerate(sc.get("beats") or []):
            who = b.get("focus") or b.get("speaker")
            if who in ("Golaya", "Golaya2") and b.get("emotion") == "angry":
                b["emotion"] = "smug"
            if hum_line(b.get("text")) and b.get("emotion") in ("happy", "shocked", "crying"):
                b["emotion"] = "nervous"  # those three faces have an OPEN mouth; this one is pressed shut
            if who == "Mahadenamutta" and b.get("action") in MASTER_CALM:
                # an old, pompous teacher does not hop or bounce (owner, 6 Dec 2026: "why does he jump up saying
                # 'let us have a cup of tea'? nothing natural in it"): pleased, he stands and talks or points
                b["action"] = MASTER_CALM[b["action"]]
            if "Mahadenamutta" in (b.get("together") or []) and b.get("action") in MASTER_CALM:
                b["together"] = [n for n in b["together"] if n != "Mahadenamutta"]
            if b.get("action") == "run" and b.get("speaker") == who and who != "narrator":
                # nobody runs out of the picture while he is still talking (7 Dec 2026: "let us run home!", and
                # for three seconds his voice came from an empty paddy field): he points the way
                b["action"] = "point"
                b.pop("together", None)
            reac = b.get("reactions") or {}
            for n in ("Golaya", "Golaya2"):
                if reac.get(n) == "angry":
                    reac[n] = "smug"
            order = (si == 0 and len(scenes) > 1) or (si == 0 and bi == 0)
            if order and who == "Mahadenamutta" and b.get("emotion") in ("angry", "shocked", "crying", "sad"):
                b["emotion"] = "smug"
                if b.get("action") in ("tremble",):
                    b["action"] = "point"
            if order and reac.get("Mahadenamutta") in ("angry", "shocked"):
                reac["Mahadenamutta"] = "smug"
    return story


def picture_rules(story):
    """A beat with a picture card: the characters are framed whole under the card (a name tag then sits on the
    card's bottom edge), no icon above the head; only things in it; a night scene gets a night picture; nobody
    holds a prop while pulling a rope. (A card on the very first line waits until the hook title is gone.)"""
    series_moods(story)
    for sc in story.get("scenes") or []:
        night = sc.get("light") == "night"
        for b in sc.get("beats") or []:
            if b.get("insert") and not thing_only(b["insert"]):
                b.pop("insert")
            if b.get("insert"):
                if night and not re.search(r"\b(night|moon|moonlit|midnight|dark)\b", b["insert"], re.I):
                    b["insert"] = b["insert"].rstrip(". ") + ", at night"
                b["shot"] = "full"
                if b.get("event") in HEAD_ICONS:
                    b["event"] = "none"
            if b.get("action") == "pull":
                b["steady"] = True  # framed exactly (everybody and the rope): the camera barely pushes in
                b.pop("prop", None)
                if b.get("shot") in ("closeup", "over_shoulder", "low_angle"):
                    b["shot"] = "wide"  # the rope and everybody on it must be seen
            body_fits_feeling(b)
            if b.get("action") == "run" and b.get("shot") in ("over_shoulder", "closeup", "extreme_closeup"):
                b["shot"] = "wide"  # the runners leave the picture: an over-the-shoulder shot then showed only a
                                    # big blurred head in front of an empty road for 4 seconds
    return carry_plan(story)


# The painted sets put the far end of the floor where the engine stands people (63 % down), so in wide shots
# the characters looked tiny, at the back wall, "floating" (owner: "like jumping up and about to fall").
# Here people stand closer together, bigger, with their feet on the near floor.
STAGE_POS = {1: [0.5], 2: [0.42, 0.58], 3: [0.36, 0.5, 0.64]}


_RUN_CAM = {}
_RENDER = {"story": None}


def pull_way(beat, xs):
    """Which way the rope goes on this line: the set's side (the well), else out of the nearer side."""
    try:
        import hapan_sets
        side = hapan_sets.pull_side(_RENDER["story"]["scenes"][beat["scene"]].get("place", ""), old_times=_ERA["old"])
    except (TypeError, KeyError, IndexError):
        side = None
    return side or (1 if not xs or sum(xs.values()) / len(xs) >= cb.W / 2 else -1)


def group_dir(pos, acts, action, scene=None, before=None):
    """Which way the people on a rope face: toward the thing in the set they pull on (the well stands at the left
    of its set), else the engine's choice (the nearer side of the picture). When the rope snaps on the next line
    they keep facing the rope, so all of them fall over backwards, away from it. Any other fall: as always."""
    if action == "fall":
        if not before or not any(a[0] == "pull" for a in before.values()):
            return None
        acts = before
    if scene:
        import hapan_sets
        side = hapan_sets.pull_side(scene.get("place", ""), old_times=_ERA["old"])
        if side:
            return side
    return _engine["group_dir"](pos, acts, "pull", scene)


_SPOT = {}


def pull_spot(beat):
    """Where a pulled rope ends in this line's set (the top of the painted well), as a point in the engine's
    background space before the background's own up/down shift; None = this set has no such spot."""
    try:
        place = _RENDER["story"]["scenes"][beat["scene"]].get("place", "")
    except (TypeError, KeyError, IndexError):
        return None
    if place not in _SPOT:
        import hapan_sets
        spot, at = None, hapan_sets.pull_at(place, old_times=_ERA["old"])
        if at:
            w, h = hapan_sets.open_set(hapan_sets.match(place, old_times=_ERA["old"])).size
            sc = max(cb.BG_W / w, cb.BG_H / h)  # the engine fills its background canvas and crops the middle
            spot = (cb.W / 2 - cb.BG_W / 2 + at[0] * w * sc - (w * sc - cb.BG_W) / 2,
                    cb.H / 2 - cb.BG_H / 2 + at[1] * h * sc - (h * sc - cb.BG_H) / 2)
        _SPOT[place] = spot
    return _SPOT[place]


def cast_overlay(ctx, t, view=None):
    """The one rope, over the whole cast. When the set has a measured spot for it, the rope ends there."""
    rig = cb.toon_rig()
    if rig is None or not hasattr(rig, "overlay"):
        return
    to = None
    spot = pull_spot(view["beat"]) if view else None
    if spot:
        zb, cxb, cyb, bg_dy, rot = view["bg"]
        dx, dy = (spot[0] - cxb) * zb, (spot[1] + bg_dy - cyb) * zb
        c, sn = math.cos(rot), math.sin(rot)
        to = (cb.W / 2 + dx * c - dy * sn, cb.H / 2 + dx * sn + dy * c)
    rig.overlay(ctx, to)


def char_shift(action, at, face):
    """A run on this page: the legs spin on the spot for a moment (the cartoon wind-up), then the runner dashes
    right out of the picture. (The engine's own run is a short dash toward the others.)"""
    if action == "run":
        return (face or 1) * min(3800.0, 2500.0 * max(0.0, at - 0.28) ** 1.25)
    return _engine["char_shift"](action, at, face)


def stage_shot(beat, xs, feet, s, fall=0.0, ext=0.0):
    xs = {n: min(max(x, 0.1 * cb.W), 0.9 * cb.W) for n, x in xs.items()}  # the camera never chases a runner out
    # A card that could not be painted leaves no hole: the line is framed like any other. (The published cow
    # video, 6 Dec 2026: "who ate my garden?" was shown from far away under half a picture of empty roof, because
    # the frame still kept room for a card the painter had failed twice.)
    card = beat.get("insert") if _CARDS.get(beat.get("insert"), True) is not None else None
    z, cx, cy, rot, bg_dy = _engine["stage_shot"](beat, xs, feet, s, fall, ext)
    if os.getenv("HAPAN_STAGE") == "old":
        return z, cx, cy, rot, bg_dy
    if beat.get("action") == "run" and not card:  # room to run: the camera stays where the
        key = id(beat)                                              # runners started, so they dash out of it
        if key not in _RUN_CAM:
            span = (max(xs.values()) - min(xs.values())) if xs else 0
            z0 = max(1.3, min(1.7, 0.7 * cb.W / (span + 0.17 * cb.W)))
            _RUN_CAM.clear()
            _RUN_CAM[key] = (z0, sum(xs.values()) / max(1, len(xs)))
        z, cx = _RUN_CAM[key]
        cy = feet - 0.30 * cb.H / z
        rot = 0.0
    elif beat.get("action") == "pull" and not card:  # everybody on the rope, and the rope itself
        way = pull_way(beat, xs)
        lo, hi = (min(xs.values()), max(xs.values())) if xs else (cb.W / 2, cb.W / 2)
        front, back = 0.09 * cb.W, 0.13 * cb.W  # the fists reach forward, the heads lean back
        left, right = (lo - front, hi + back) if way < 0 else (lo - back, hi + front)
        z = max(1.3, min(2.0, 0.9 * cb.W / (right - left)))
        cx = (left + right) / 2
        spot = pull_spot(beat)
        if spot:  # the rope's end (the well) belongs in the picture: look toward it as far as the pullers allow
            for z_try in (z, 1.6, 1.5, 1.4, 1.3):
                if z_try > z:
                    continue
                edge = 0.46 * cb.W / z_try
                z, cx = z_try, (right - edge if way < 0 else left + edge)  # the last puller at the frame's edge
                zb = max(1.0, z) ** 0.3
                sx = cb.W / 2 + (spot[0] - (cb.W / 2 + (cx - cb.W / 2) * 0.5)) * zb
                if 0.14 * cb.W <= sx <= 0.86 * cb.W:  # the whole well, not half of it at the frame's edge
                    break
        cy = feet - 0.22 * cb.H / z  # a little higher than usual: the rope and the fists stay above the caption
        rot = 0.0
    elif fall and not card and (beat.get("together") or beat["shot"] in ("wide", "far")):
        span = (max(xs.values()) - min(xs.values())) if xs else 0  # several people sit down hard: show them all
        z = max(1.25, min(1.8, 0.75 * cb.W / (span + 0.2 * cb.W)))
        cx = sum(xs.values()) / max(1, len(xs))
        cy = feet - 0.17 * cb.H / z  # they sit above the caption line, also after the camera's push-in
        rot = 0.0
    elif fall and not card:  # one person sat down hard: look at them, legs and all
        z = min(z, 2.0)
        cx = xs.get(beat["focus"], cx)
        cy = feet - 0.16 * cb.H / z
        rot = 0.0
    elif beat["shot"] in ("wide", "far"):
        span = (max(xs.values()) - min(xs.values())) if xs else 0
        fit = 0.68 if len(xs) > 2 else 0.78  # the camera keeps pushing in: leave room when there are three
        z = max(1.3, min(2.0, fit * cb.W / (span + 0.17 * cb.W)))
        cx = sum(xs.values()) / max(1, len(xs))
        cy = feet - 0.30 * cb.H / z  # feet at 80 % of the frame
    elif card and cb.INSERT_PANEL:  # a picture card is up: everybody whole, under the card
        span = (max(xs.values()) - min(xs.values())) if xs else 0
        z = max(1.45, min(2.3, 0.78 * cb.W / (span + 0.17 * cb.W)))
        cx = sum(xs.values()) / max(1, len(xs))
        cy = feet - 0.34 * cb.H / z  # feet at 84 %, heads (crowns too) below the card
        rot = 0.0
    if (beat.get("prop") == "door" or beat.get("load") == "ground") and not card:  # the whole door (or a made thing standing beside him) must be in the picture: it
        x = xs.get(beat.get("focus"), cx)                       # stands beside him, on the side he faces
        f = 1 if len(xs) == 1 or x < cb.W / 2 else -1
        z = 2.3 if len(xs) == 1 else 1.9
        cx = x + f * 0.07 * cb.W
        cy = feet - 0.3 * cb.H / z
        rot = 0.0
    if beat.get("action") not in ("run", "pull") and not fall:
        cx = clean_edges(z, cx, xs, beat.get("focus"))
    # the painted place slides up, so the feet stand in the middle of its floor, never on its far edge
    return z, cx, cy, rot, bg_dy - 0.07 * cb.H


def clean_edges(z, cx, xs, focus):
    """Nobody half in the picture. In a two-shot of three people a strip of the third one's sarong stood at the
    frame's edge; the viewer AI called it "an extra limb" (6 Dec 2026). When a small slide of the camera puts that
    person fully outside (or fully inside) and cuts nobody else, the camera slides."""
    half = cb.W / (2 * z)
    body = 0.14 * cb.W * cb.STAGE_SCALE / 0.38 * 0.34  # half a person's width with the arms, in stage pixels
    cut = lambda c, x: half - body < abs(x - c) < half + body
    if not any(cut(cx, x) for x in xs.values()):
        return cx
    room = 0.11 * cb.W / z  # at most a ninth of the picture's width
    tries = []
    for x in xs.values():
        if cut(cx, x):
            side = 1 if x > cx else -1
            tries.append(cx - side * (half + body + 4 - abs(x - cx)))  # away from him: he is out
            tries.append(cx + side * (abs(x - cx) + body + 4 - half))  # toward him: he is in
    fx = xs.get(focus, cx)
    for c in sorted(tries, key=lambda c: abs(c - cx)):
        if abs(c - cx) <= room and abs(fx - c) + body <= half and not any(cut(c, x) for x in xs.values()):
            return c
    return cx


FAL_INSERT = "fal-ai/flux/schnell"  # only when the variable INSERT_PAINTER = fal (about $0.003 a picture)
PICTURE_SIZE = (1024, 768)          # landscape: it fills the picture card above the characters
# Cloudflare models for the cards: only the cheap ones. One 1024x768 picture costs about 100 Neurons with FLUX.2
# klein (the free allowance is 10,000 a day); FLUX.2 dev would cost about 2,800 for ONE picture, so never here.
CARD_MODELS = ("flux-2-klein-4b", "flux-1-schnell", "stable-diffusion-xl-lightning")


def _fal_picture(desc, key):
    from io import BytesIO
    try:
        r = requests.post(f"https://fal.run/{FAL_INSERT}", headers={"Authorization": f"Key {key}"},
                          json={"prompt": cb.insert_prompt(desc),
                                "image_size": {"width": PICTURE_SIZE[0], "height": PICTURE_SIZE[1]},
                                "num_inference_steps": 4, "num_images": 1, "enable_safety_checker": True},
                          timeout=120)
        r.raise_for_status()
        img = Image.open(BytesIO(requests.get(r.json()["images"][0]["url"], timeout=60).content)).convert("RGB")
        cb.log(f"Painted picture with fal FLUX schnell (~$0.003): {desc}")
        return img
    except Exception as e:
        cb.log(f"fal picture failed ({e})")
        return None


# ONE STORY, ONE LOOK (owner, 13 Dec 2026, about the well-water and the sweeping videos: "the pictures that come
# are each different. In one story, when it says a well it must be THAT well: the same picture, where only the
# thing changes. Now the pot stands beside one well, the next picture is another well, and the broken pot is not
# even beside a well"). Every picture was painted from its own words alone, so every one was a new place. FLUX.2
# klein can paint FROM a picture (input_image_0: the way our own men are painted from their portraits). So the
# first good picture of things of a story is kept, and every later picture of that story is painted from it: the
# same style, the same place, the same things, only what the new words say is different. Our own men's pictures
# get it as a second picture (the place around them). The LAST try of every picture is painted the old way,
# without it, so a story never has fewer pictures than before. The variable SAME_LOOK = no switches it off.
_LOOK = {"first": None}
LOOK_SIDE = 508  # (Cloudflare: "all input images must be smaller than 512x512")
LOOK_FROM = ("Image 0 is an earlier picture of the SAME cartoon story. Paint the next picture of that story in "
             "exactly its drawing style and colours. Every place and every thing that is also in image 0 (the same "
             "well, the same pot, the same room, the same cloth, the same huts and trees behind) must look the same "
             "and stand where it stood; only what the following words say is new or has changed. When the words "
             "name another place, paint that place in the same style, with the same things in it. ")


def look_on():
    return (os.getenv("SAME_LOOK") or "yes").strip().lower() not in ("no", "off", "0", "false")


def new_look():
    """A new story begins: its pictures get a look of their own."""
    _LOOK["first"] = None


def _look_png():
    """The story's first picture, small enough to be sent to the painter as a reference (or None)."""
    from io import BytesIO
    img = _LOOK["first"]
    if img is None or not look_on():
        return None
    small = img.convert("RGB").copy()
    small.thumbnail((LOOK_SIDE, LOOK_SIDE))
    buf = BytesIO()
    small.save(buf, "PNG")
    return buf.getvalue()


def _cf_run(files, what):
    """One call to FLUX.2 klein with form fields and reference pictures: the painted picture, or None."""
    import base64
    from io import BytesIO
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{cb.CF_ACCOUNT_ID}/ai/run/{CARD_MODEL}",
                      headers={"Authorization": f"Bearer {cb.CF_API_TOKEN}"}, timeout=180, files=files)
    if not r.ok:
        cb.log(f"{what}: Cloudflare HTTP {r.status_code} {r.text[:160]}")
        return None
    if r.headers.get("content-type", "").startswith("image"):
        raw = r.content
    else:
        data = (r.json().get("result") or {}).get("image")
        raw = requests.get(data, timeout=120).content if str(data).startswith("http") else base64.b64decode(data)
    return Image.open(BytesIO(raw)).convert("RGB")


def _cf_picture_like(desc, ref):
    """A picture of things painted from the story's first picture (None when that cannot be done: the caller
    then paints it from the words alone, as before)."""
    if not (cb.CF_ACCOUNT_ID and cb.CF_API_TOKEN):
        return None
    try:
        img = _cf_run({"prompt": (None, LOOK_FROM + cb.insert_prompt(desc)), "width": (None, str(PICTURE_SIZE[0])),
                       "height": (None, str(PICTURE_SIZE[1])), "input_image_0": ("story.png", ref, "image/png")},
                      "Picture from the story's first picture")
    except Exception as e:
        cb.log(f"Picture from the story's first picture failed ({type(e).__name__}: {e})")
        return None
    if img is not None:
        cb.log(f"Painted picture from the story's first picture (same place, same things) with Cloudflare "
               f"flux-2-klein-4b: {desc}")
    return img


def _cf_picture(desc):
    keep = cb.CF_MODELS
    cb.CF_MODELS = [m for m in keep if any(k in m[0] for k in CARD_MODELS)] or keep
    try:
        return cb.cloudflare_background(desc, prompt=cb.insert_prompt(desc), size=PICTURE_SIZE)
    finally:
        cb.CF_MODELS = keep


PICTURE_FINE = ("", "none", "count", "detail")  # differences that never cost a picture
PICTURE_TRIES = 3
_RELATIVE = re.compile(r"\b(instead|ensure|remove|rather than|previous|first picture|only one|no longer|this time)\b", re.I)


def picture_check(img, desc):
    """A viewer AI looks at the painted picture: does it really show what the line needs? (The first real card of
    'the moon in the well' showed a well with the moon up in the sky.) None = the check could not run."""
    from io import BytesIO
    buf = BytesIO()
    img.convert("RGB").resize((640, 480)).save(buf, "JPEG", quality=82)
    # (8 Dec 2026, twice in one day: a right picture was thrown away for a trifle, "two crossed walking sticks" for
    # "a walking stick", four steps for "three", and the video went out without its picture. Asked for yes or no,
    # the small model says no to any difference. It now has to NAME the difference, and the code decides: a
    # number or a small detail is no reason to lose a picture. The storyboard judge still sees every picture on
    # its line afterwards.)
    r = cb.gemini_vision(f"""This picture was painted for one moment of a cartoon story. The painter was asked for:
"{desc}"
Look at the picture as a viewer who sees it for two seconds.
"sees": what the picture really shows, one sentence.
"main": true when the main thing or things of the text are clearly in the picture.
"off": what is different from the text, ONE of these words:
  "none"    nothing that matters
  "count"   only HOW MANY there are (two sticks for "a stick", four steps for "three steps")
  "detail"  only a small detail: a colour, the angle, the kind of a tiny insect, harmless extra things around
  "state"   the main thing is in ANOTHER STATE than the text says (whole for "broken", full for "empty", dry
            for "wet", fresh for "rotten")
  "place"   the main thing is somewhere else and the place is the point (for "the moon reflected in the water
            inside a well": the moon only up in the sky, or no water seen inside the well)
  "missing" a main thing of the text is not in the picture
  "other"   the picture shows another thing or another scene altogether
"people": true when any person, face or hand is in it. "text": true when letters or words are in it.
"religious": true when ANY temple, stupa, pagoda, spire, shrine, statue or religious symbol is in it, even small
or far away (a fancy palace-like building with golden spires counts).
"fix": when "off" is state, place, missing or other: describe the WHOLE picture again for the painter in ONE
English sentence of 16 to 30 words, with every thing of the text in it, said more exactly (where each thing is,
from where we look). The painter has NOT seen this picture: never write "instead", "only one", "remove" or
"ensure". Only things, no people. Otherwise "".
Return ONLY JSON: {{"sees": "", "main": true, "off": "none", "people": false, "text": false, "religious": false, "fix": ""}}""",
                         [buf.getvalue()])
    if isinstance(r, dict) and "main" in r:
        r["shows"] = bool(r.get("main")) and str(r.get("off") or "none").strip().lower() in PICTURE_FINE
    return r if isinstance(r, dict) else None


def _ref_png(name):
    """Our own character, drawn by the rig on a plain light background: the painter's reference picture."""
    from io import BytesIO
    look = dict(FOLK_CAST[name])
    cb.apply_role(look)
    beautify(name, look)
    look["prop"] = "walking_stick" if name == "Mahadenamutta" else "none"
    W_, H_ = 640, 900
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W_, H_)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(0.96, 0.94, 0.9)
    ctx.paint()
    cb.draw_character(ctx, look, W_ / 2, H_ - 60, 1.15, 1, "happy", 0.0, False, False, 2.0,
                      prop=look["prop"] if look["prop"] != "none" else None)
    img = Image.frombuffer("RGBA", (W_, H_), bytes(surf.get_data()), "raw", "BGRA", 0, 1).convert("RGB")
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), img


CARD_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"  # takes reference pictures (input_image_0)


def _cf_character_picture(name, action, place=None):
    """A card of one of OUR characters: FLUX.2 klein gets his own picture as a reference, so the card shows the same
    round head, face and clothes (owner: "put a picture of him carrying the door on the card"). `place`: the
    story's first picture (PNG bytes): the place and the things around him are then painted from it."""
    import base64
    from io import BytesIO
    if not (cb.CF_ACCOUNT_ID and cb.CF_API_TOKEN):
        return None, None
    ref, ref_img = _ref_png(name)
    if place:
        prompt = (f"Flat 2D cartoon illustration from a children's TV cartoon. The main character is EXACTLY the "
                  f"cartoon person in image 0: the same round bald head, the same simple face, the same clothes and "
                  f"colours, the same thick dark outlines and flat colours, the same proportions (big round head, "
                  f"thin stick arms and legs). Show him: {action}. He is the only person in the picture, seen whole "
                  f"from head to feet, in the middle. Image 1 is an earlier picture of the same story: the place "
                  f"and the things around him are the ones of image 1 (the same well, pot, room, huts, in the same "
                  f"style and colours), changed only as the words say"
                  f"{'; it is night: dark blue sky, soft moonlight' if re.search(r'night|moon', action, re.I) else ''}. "
                  f"Landscape picture. No other people, no text, no letters, no temples or religious things.")
        try:
            img = _cf_run({"prompt": (None, prompt), "width": (None, str(PICTURE_SIZE[0])),
                           "height": (None, str(PICTURE_SIZE[1])), "input_image_0": ("reference.png", ref, "image/png"),
                           "input_image_1": ("story.png", place, "image/png")}, "Character card in the story's place")
        except Exception as e:
            cb.log(f"Character card in the story's place failed ({type(e).__name__}: {e})")
            img = None
        if img is not None:
            cb.log(f"Painted character card of {name} in the place of the story's first picture with Cloudflare "
                   f"flux-2-klein-4b: {action}")
        return img, ref_img
    prompt = (f"Flat 2D cartoon illustration from a children's TV cartoon. The main character is EXACTLY the cartoon "
              f"person in the reference image: the same round bald head, the same simple face, the same clothes "
              f"and colours, the same thick dark outlines and flat colours, the same proportions (big round head, "
              f"thin stick arms and legs). Show him: {action}. He is the only person in the picture, seen whole "
              f"from head to feet, in the middle. Simple old Sri Lankan village background in the same flat style"
              f"{', at night: dark blue sky, soft moonlight' if re.search(r'night|moon', action, re.I) else ''}. "
              f"Landscape picture. No other people, no text, no letters, no temples or religious things.")
    try:
        r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{cb.CF_ACCOUNT_ID}/ai/run/{CARD_MODEL}",
                          headers={"Authorization": f"Bearer {cb.CF_API_TOKEN}"}, timeout=180,
                          files={"prompt": (None, prompt), "width": (None, str(PICTURE_SIZE[0])),
                                 "height": (None, str(PICTURE_SIZE[1])),
                                 "input_image_0": ("reference.png", ref, "image/png")})
        if not r.ok:
            cb.log(f"Character card: Cloudflare HTTP {r.status_code} {r.text[:160]}")
            return None, ref_img
        if r.headers.get("content-type", "").startswith("image"):
            raw = r.content
        else:
            data = (r.json().get("result") or {}).get("image")
            raw = requests.get(data, timeout=120).content if str(data).startswith("http") else base64.b64decode(data)
        img = Image.open(BytesIO(raw)).convert("RGB")
        cb.log(f"Painted character card of {name} with Cloudflare flux-2-klein-4b: {action}")
        return img, ref_img
    except Exception as e:
        cb.log(f"Character card failed ({e})")
        return None, ref_img


def character_check(img, ref_img, name, action):
    """Is the painted person really OUR character (picture 1 = our character, picture 2 = the card)?"""
    from io import BytesIO
    jpgs = []
    for im in (ref_img, img):
        buf = BytesIO()
        im.convert("RGB").resize((480, 640) if im is ref_img else (640, 480)).save(buf, "JPEG", quality=82)
        jpgs.append(buf.getvalue())
    r = cb.gemini_vision(f"""Picture 1 is our cartoon character {name}. Picture 2 was painted for a cartoon story and has
to show HIM: "{action}".
"same": true only if the person in picture 2 clearly looks like the SAME cartoon character as picture 1 (same head
shape, face style, hair or no hair, clothes and colours, same flat cartoon style); false if he looks like a
different person or a different art style. "shows": true if he is doing what the text says.
"others": true if any OTHER person is in picture 2. "text": letters or words. "religious": any temple, stupa,
statue or religious symbol.
Return ONLY JSON: {{"same": true, "shows": true, "others": false, "text": false, "religious": false, "sees": ""}}""", jpgs)
    return r if isinstance(r, dict) else None


def character_card(name, action):
    """Two tries; a card that does not look like our character is never used (strangers confuse the viewer). When
    the story has a first picture, one more try comes before them: him in that picture's place."""
    place = _look_png()
    for attempt, where in enumerate(((place,) if place else ()) + (None, None), 1):
        img, ref_img = _cf_character_picture(name, action, where)
        if img is None:
            if where:
                continue  # (the try with two pictures gave nothing: he is painted as before)
            return None
        r = character_check(img, ref_img, name, action)
        if r is None:
            cb.log("Character card check could not run: card left out (it must look like our character)")
            return None
        if r.get("same") and r.get("shows") and not r.get("others") and not r.get("text") and not r.get("religious"):
            cb.log(f"Character card OK (try {attempt}): {r.get('sees', '')}")
            return img
        cb.log(f"Character card FAILED (try {attempt}: same={r.get('same')} shows={r.get('shows')} "
               f"others={r.get('others')} religious={r.get('religious')}): {r.get('sees', '')}")
    cb.log("No character card for this moment: it stays on the stage")
    return None


def insert_image(desc):
    """A picture of a THING for the card above the characters, painted with Cloudflare Workers AI (free daily
    allowance; this page has its own Cloudflare account in its secrets). A viewer AI checks every picture; a
    wrong one is painted once more from a sharper text, and if that is wrong too the moment plays without a
    card (a wrong picture confuses more than none). fal is used only when the variable INSERT_PAINTER = fal.
    A text with people in it is never painted (the painters cannot draw our characters)."""
    if cb.OFFLINE:
        _CARDS[desc] = None  # no painter: the line is framed like any other (a preview without holes)
        return None
    if desc in _CARDS:  # already painted (or already found impossible) for the storyboard
        return _CARDS[desc]
    _CARDS[desc] = img = _insert_image(desc)
    return img


def _insert_image(desc):
    if not thing_only(desc):
        cb.log(f"Picture skipped (it has people in it, our characters act that on stage): {desc}")
        return None
    m = CARD_WHO.match(thing_only(desc))
    if m:
        try:
            img = character_card(m.group(1), m.group(2))
        except Exception as e:  # never lose a video over a card
            cb.log(f"Character card skipped ({type(e).__name__}: {e})")
            img = None
        if img is None and desc in CARD_FALLBACK:
            cb.log("The character card could not be made: the same moment is painted as a picture of things")
            return _insert_image(CARD_FALLBACK[desc])
        return img
    key = os.getenv("FAL_KEY", "").strip()
    use_fal = bool(key) and (os.getenv("INSERT_PAINTER") or "cloudflare").lower() == "fal"
    paint = lambda d: (_fal_picture(d, key) if use_fal else None) or _cf_picture(d)
    text = desc
    for attempt in range(1, PICTURE_TRIES + 1):
        ref = _look_png() if attempt < PICTURE_TRIES and not use_fal else None  # (the last try: the old way)
        img = (_cf_picture_like(text, ref) if ref else None) or paint(text)
        if img is None:
            cb.log("No picture for this moment (the painter gave nothing): it stays on the stage")
            return None
        r = picture_check(img, desc)
        if r is None:
            cb.log("Picture check could not run: the picture is used as it is")
            if _LOOK["first"] is None:
                _LOOK["first"] = img
            return img
        if r.get("shows") and not r.get("people") and not r.get("text") and not r.get("religious"):
            cb.log(f"Picture check OK (try {attempt}): {r.get('sees', '')}")
            if _LOOK["first"] is None:
                _LOOK["first"] = img  # the story's later pictures are painted from this one
            return img
        why = ("a temple or other religious thing in it" if r.get("religious") else "people in it" if r.get("people")
               else "letters in it" if r.get("text") else "it does not show the idea")
        cb.log(f"Picture check FAILED (try {attempt}, {why}): the painter drew '{r.get('sees', '')}'")
        # The painter never sees the picture before: a "fix" that only talks about it ("only one stick instead
        # of two": he then painted a club between two huts) is no use. Such a fix, or none, = the same words
        # again (every painting comes out different).
        fix = thing_only(r.get("fix")) or ""
        text = fix if len(fix.split()) >= 12 and not _RELATIVE.search(fix) else desc
    cb.log(f"No picture for this moment ({PICTURE_TRIES} wrong pictures): it stays on the stage")
    return None


# ----------------------------------------------------------------- the storyboard: prove the pictures first
# Owner, 6 Dec 2026: "can we not use the way lemo-opuscar works, for videos that are more right than ours?" Its
# strongest idea is the ORDER of the work: draw the key pictures with the real drawing code, look at them, fix
# them once, and only then build the film. Our bot found a wrong picture only when everything was finished (voices
# paid, four minutes of rendering) and could only throw the video away. Now, before any voice is made: one still
# for every line is drawn by the real renderer (six frames a second, silent, with made-up timings), a viewer AI
# says which lines do not show what their words say, the picture director repairs those lines once (a face, an
# action, a thing in a hand, a new thing, a picture card), the stills are drawn and checked again, and a joke whose
# key moment still cannot be seen is set aside before a cent is spent on its voices.
BOARD_FPS = 6
BOARD_AT = {"run": 0.3, "walk": 0.5, "fall": 0.75, "arrive": 0.85}  # where in a line its still is taken
_BOARD_QUIET = ("Painted set", "Camera:", "Caption font", "Characters:", "Using the simple")
_CARDS = {}  # card text -> its picture (or None): the storyboard and the film show the very same cards


def board_on():
    return (os.getenv("STORYBOARD") or "yes").strip().lower() not in ("no", "off", "0", "false")


def board_timeline(story):
    """Every line with a made-up length (about as long as it takes to say), and silence to go with it."""
    import numpy as np
    lead, between, scene_gap = (cb.BEAT_GAPS or (0.25, 0.14, 0.3, 0.45, 0.9))[:3]
    beats, t = [], lead
    for si, sc in enumerate(story["scenes"]):
        for bi, b in enumerate(sc["beats"]):
            dur = max(1.6, len(b["text"].split()) / 2.1 + 0.4)
            beats.append({**b, "scene": si, "start": t, "end": t + dur,
                          "words": [(t + a, t + z, w) for a, z, w in cb.estimate_words(b["text"], dur)]})
            t += dur + (scene_gap if bi == len(sc["beats"]) - 1 else between)
    voice = np.zeros(int(cb.SR * (t + 0.3)), np.float32)
    for b in beats:  # a soft hum while a line is spoken, so the mouths move as they will in the film (with pure
        a, z = int(b["start"] * cb.SR), int(b["end"] * cb.SR)  # silence every mouth stayed shut: happy faces looked sour)
        tt = np.arange(z - a) / cb.SR
        voice[a:z] = 0.25 * np.sin(2 * np.pi * 180 * tt) * (0.55 + 0.45 * np.sin(2 * np.pi * 3.1 * tt))
    return voice, beats


def draw_board(story):
    """One small still for every line, drawn by the real renderer: (JPEG bytes or None for each line, the beats)."""
    import subprocess
    import tempfile
    voice, beats = board_timeline(story)
    fps, say = cb.FPS, cb.log
    cb.FPS = BOARD_FPS
    cb.log = lambda m: None if str(m).startswith(_BOARD_QUIET) else say(m)  # (these lines come again with the film)
    frames = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "board.mp4"
            cb.render(story, voice, voice, beats, out, tmp)
            for b in beats:
                at = b["start"] + (b["end"] - b["start"]) * BOARD_AT.get(b.get("action"), 0.6)
                p = Path(tmp) / f"line{len(frames)}.jpg"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(out), "-frames:v", "1",
                                "-vf", "scale=432:-1", "-q:v", "4", str(p)], check=False)
                frames.append(p.read_bytes() if p.exists() else None)
    finally:
        cb.FPS, cb.log = fps, say
    return frames, beats


def board_sheet(frames, path):
    """All the stills on one sheet beside the video (the 7-day artifact), for the owner to look at."""
    from io import BytesIO
    pics = [Image.open(BytesIO(f)).convert("RGB") for f in frames if f]
    if not pics:
        return
    cols = min(6, len(pics))
    w, h = pics[0].size
    sheet = Image.new("RGB", (cols * w, ((len(pics) + cols - 1) // cols) * h), (20, 20, 24))
    for j, p in enumerate(pics):
        sheet.paste(p.resize((w, h)), ((j % cols) * w, (j // cols) * h))
    try:
        cb.OUT_DIR.mkdir(parents=True, exist_ok=True)
        sheet.save(path, quality=80)
    except OSError:
        pass


def sharp_vision(prompt, images, what="Picture judge", free=False):
    """The picture checks with the STRONGEST model, on the paid key when the writing is paid. (Owner's run,
    6 Dec 2026: the free lite model passed a storyboard in which a chair stood on Golaya's head while the master
    asked where his chair was, and the disciples "ran off with the chair" with no chair in the picture.) If no
    strong model answers, the engine's lite check is used."""
    import base64
    if (os.getenv("PICTURE_JUDGE") or "").strip().lower() in ("lite", "free"):  # the owner's switch back to free
        return cb.gemini_vision(prompt, images)
    if free:
        # (owner's bill, 7 Dec 2026: about 5 cents a paid call.) While every video waits as a DRAFT the owner is
        # the judge and the last viewer check only writes advice into the log: the free model is enough for that.
        # With FB_DRAFTS = no it is the gate before posting and the strongest model judges again.
        cb.log(f"{what}: the free model (advice only while videos are drafts)")
        return cb.gemini_vision(prompt, images)
    if not cb.OFFLINE:
        body = {"contents": [{"parts": [{"text": prompt}] + [
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(im).decode()}} for im in images]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
        try:
            full = [m for m in cb.gemini_models() if "lite" not in m and m not in _SLOW][:2]
        except Exception:
            full = []
        paid = bool(TTS_KEY and PAID_WRITING)
        for model in full:
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  params={"key": TTS_KEY if paid else cb.GEMINI_KEY}, json=body, timeout=150)
                if paid and cap_reached(r):
                    _cap_stop()
                if not r.ok:
                    continue
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                out = json.loads(text.strip().removeprefix("```json").removesuffix("```"))
            except Exception:
                continue
            cb.log(f"{what}: {model}{' [paid key]' if paid else ''}")
            return out
    return cb.gemini_vision(prompt, images)


def board_check(story, frames, beats):
    """A viewer AI reads the storyboard: which lines do not show what their words say? None = it could not run.
    Returns {"bad": {line number: {"sees", "problem"}}, "key_shown": True / False / None}."""
    shots, rows, line_of = [], [], {}
    for i, (f, b) in enumerate(zip(frames, beats)):
        if f is None:
            continue
        shots.append(f)
        line_of[len(shots)] = i
        who = "Narrator" if b.get("speaker") == "narrator" else b.get("speaker")
        rows.append(f'Frame {len(shots)}: {who} says "{b.get("text", "")}"')
    if not shots:
        return None
    moment = story.get("key_moment")
    key_q = (f"""
THE KEY MOMENT of this story is: "{moment}". Look only at the pictures: is it shown in at least one frame WELL
ENOUGH that a viewer understands it happened (you see it happening, or its clear result, on the stage or on a
picture card; it need not match every word)? "key_shown": true or false, "key_frame": that frame's number (0 if
none).""" if moment else "")
    r = sharp_vision(f"""These {len(shots)} pictures are the STORYBOARD of one short Sinhala cartoon: one still for each spoken
line, in order (the first words of the line are also written on the picture). The cartoon is not built yet. Find
the lines whose PICTURE does not show what the WORDS say, so they can be repaired first.
What is said at each frame:
{chr(10).join(rows)}

The people: Mahadenamutta = the old teacher with a long white beard, round glasses and a walking stick; Golaya = the
bald disciple; Golaya2 = the disciple with black hair. A framed picture in the upper part of a frame is a "picture
card": it shows a thing or a moment the words talk about, and it counts as shown.
For every frame decide "ok":
- A still cannot show movement. Walking, running, trembling, jumping or pulling may look like standing. That is
  fine: NEVER mark a frame wrong because movement is missing.
- Pure talk (an order, a happy "yes", a question, a proud answer) is ok when the person talking is in the picture.
- First write "sees" for the frame (6 to 14 English words: who is in it, what each one holds or has on the head,
  what the picture card shows, what a name tag at the top says). Then decide "ok", and when it is not ok its "kind":
  "contradiction" = the picture shows something that CONFLICTS with the words:
     c) a DIFFERENT thing than the words say (a door when they say a chair, a hen when they say a door);
     d) a thing the words say is GONE, lost, used up or given away (someone asks "where is my chair?" while a chair
        is standing or carried right there; "the salt melted away" while they hold pots full of salt);
     g) a face that clearly says the opposite of the words (red with anger while happily obeying);
     h) a name tag at the top with a time or a place the words contradict.
  "missing" = the NARRATOR, or a person showing a thing ("look, here is ..."), says that something is happening or
  is there RIGHT NOW, and it is nowhere in the picture (not in a hand, on a head, on the ground or on the card):
     a) someone carries, takes, brings or runs off with a thing and nobody has it;
     b) a thing, an animal or a result the narrator describes;
     e) a person or an animal the narrator says comes, arrives or speaks;
     f) the person the line is about is not in the picture.
- NOT a problem (ok = true):
  * a person only TALKING about a thing: an order, a promise, a question, a complaint, a memory, a proud answer
    ("wash the pots!", "where is the salt?", "we washed the spoons too!"). Talk needs no picture of the thing; the
    speaker being in the picture is enough;
  * small differences of amount or detail: "the cow ate ALL the cabbages" is shown well enough by a cow eating
    among half-eaten cabbages; "shining pots" by clean pots.
  Judge like a kind viewer who wants to follow the story with the sound off, not like a proofreader.
"problem": one short English sentence saying what is missing or wrong, with the letter of the test ("" when ok).
"wish_card": for AT MOST TWO frames of the whole storyboard that are ok and have no picture card, but where a card
would make the story clearer with the sound off (the master asks who ate his garden: show the ruined garden; they
say the salt is gone: show the empty pots). Write the card yourself: ONE English sentence of 14 to 26 words that
describes a picture of THINGS, animals or a place only, never people. Say what IS in the picture, never what is
missing (not "a garden with no cabbages left" but "a bare bed of trampled brown soil with short bitten stumps and
hoof prints"). "" for every other frame.{key_q}
Return ONLY JSON: {{"frames": [{{"frame": 1, "ok": true, "kind": "", "sees": "", "problem": "", "wish_card": ""}}],
"key_shown": true, "key_frame": 0}}""", shots, "Storyboard judge")
    if not isinstance(r, dict) or not isinstance(r.get("frames"), list):
        return None
    bad, wishes = {}, {}
    for it in r["frames"]:
        try:
            i = line_of[int(it.get("frame"))]
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
        if it.get("ok") is not False and len(str(it.get("wish_card") or "").split()) >= 8 and len(wishes) < 2:
            wishes[i] = re.sub(r"\s+", " ", str(it["wish_card"])).strip(" .")[:220]
        if it.get("ok") is False and str(it.get("problem") or "").strip():
            kind = "contradiction" if "contra" in str(it.get("kind") or "").lower() else "missing"
            bad[i] = {"sees": str(it.get("sees") or "")[:160], "problem": str(it.get("problem"))[:200], "kind": kind}
    key = r.get("key_shown") if moment and isinstance(r.get("key_shown"), bool) else None
    return {"bad": bad, "key_shown": key, "key_frame": r.get("key_frame"), "wishes": wishes}


def board_fixes(story, bad, key_missing):
    """The picture director repairs the lines the viewer could not follow. Words are never changed."""
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    scene_of = [sc for sc in story["scenes"] for _ in sc["beats"]]
    era = kit_era(story.get("format", "folk"))
    rows = []
    for i, p in sorted(bad.items()):
        b = beats[i]
        now = f"camera on {b.get('focus')}, action {b.get('action', 'idle')}, face {b.get('emotion', 'neutral')}"
        if b.get("prop"):
            now += f", holding {b['prop']}"
        if b.get("give"):
            now += ", " + ", ".join(f"{w} carries {n}" for w, n in b["give"].items() if n != "none")
        now += f", picture card: {b['insert']}" if b.get("insert") else ", no picture card"
        rows.append(f'- line {i} [{p.get("kind", "missing")}]: {b.get("speaker")} says "{b.get("text", "")}" (on screen: '
                    f'{", ".join(scene_of[i].get("characters", []))}). Now: {now}. The viewer saw: {p["sees"]}. '
                    f'PROBLEM: {p["problem"]}')
    cards = [i for i, b in enumerate(beats) if b.get("insert")]
    all_lines = "\n".join(f"{i}. {b.get('speaker')}: {b.get('text', '')}" for i, b in enumerate(beats))
    made = "; ".join(f"{n} = {sp['what']} ({CARRY_WORDS[sp['carry']]})" for n, sp in
                     {**prop_book(), **(story.get("new_props") if isinstance(story.get("new_props"), dict) else {})}.items())
    q, _QUALITY["on"] = _QUALITY["on"], True  # the strong model: the lite one "found nothing to repair" (6 Dec 2026)
    try:
        r = cb.gemini(f"""You are the picture director of a short Sinhala folk cartoon (Mahadenamutta and his two disciples). The
storyboard was checked by a viewer. On some lines the picture does not show what the words say. Repair the PICTURES
of those lines. The words are never changed.
THE WHOLE STORY:
{all_lines}
{f'THE KEY MOMENT "{story.get("key_moment")}" is not seen anywhere yet: make sure one line shows it.' if key_missing else ''}
THE LINES TO REPAIR:
{chr(10).join(rows) or '(none listed: repair the key moment)'}

What you may set on a line (leave out what should stay):
- "who": the person on screen the camera looks at and who holds the thing (only on a narrator's line).
- "emotion": one of {cb.EMOTIONS}. "action": one of {ACT_OK}.
- "prop": a thing for that person: {", ".join(KIT_PROPS[era])}{("; made things: " + made) if made else ""};
  or "none" to empty the hands (a wrong thing is worse than no thing).
- "new_thing": when the words name a thing none of those is (a chair, a hen, a sack...): {{"name": "chair", "what":
  "a simple old wooden village chair with four legs" (English, the thing alone), "word": "පුටුව" (its Sinhala
  name in the line), "carry": "hand" | "head" | "ground", "size": "small" | "medium" | "big"}}. It is painted and the
  person carries it.
- "card": ONE English sentence (14 to 28 words) for a picture card above the characters that shows the thing or
  the result the words talk about: only things, animals, places, never people; OR a card of one of our own
  characters doing it, written as "@Golaya: ...", "@Golaya2: ..." or "@Mahadenamutta: ..." (he alone). "" takes a
  wrong card away. Lines that have a card now: {cards}; never give two lines in a row a card.
Mahadenamutta holds only his walking stick. Choose the smallest change that lets a viewer SEE what the words say.
A thing you put in a hand is held on THAT line only. For a [contradiction] the usual repair is to take the wrong
thing away: "prop": "none" empties the hands of EVERYBODY on that line and after it; "card": "" removes the card. For a narrator's line about a result, a picture card is usually best.
A line you cannot repair with these: leave it out.
Return ONLY JSON: {{"fixes": [{{"i": 0, "who": "", "emotion": "", "action": "", "prop": "", "new_thing": null, "card": null}}]}}""",
                      temperature=0.3) or {}
    finally:
        _QUALITY["on"] = q
    fixes = r.get("fixes") if isinstance(r, dict) else None
    return [f for f in fixes if isinstance(f, dict)] if isinstance(fixes, list) else []


def _this_line_only(scene, beat, who):
    """A thing the storyboard repair puts in a hand is held on that line only. (6 Dec 2026: a repair gave Golaya
    a pot of salt for one line; he still held it, full, after the salt had been washed away.)"""
    rows = scene.get("beats") or []
    k = next((j for j, x in enumerate(rows) if x is beat), None)
    if k is not None and k + 1 < len(rows) and not (rows[k + 1].get("prop") and rows[k + 1].get("focus") == who):
        rows[k + 1].setdefault("give", {})[who] = "none"


def apply_fixes(story, fixes, allowed):
    """Puts the director's repairs into the story (only on the lines that were asked about). Returns what changed."""
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    scene_of = [sc for sc in story["scenes"] for _ in sc["beats"]]
    era = kit_era(story.get("format", "folk"))
    key = joke_key(story)
    key_card = key[0] if key else None
    done = []
    for fx in fixes:
        try:
            i = int(fx.get("i"))
        except (TypeError, ValueError):
            continue
        if i not in allowed or not 0 <= i < len(beats):
            continue
        b, on, what = beats[i], scene_of[i].get("characters") or [], []
        if fx.get("who") in on and b.get("speaker") == "narrator" and fx["who"] != b.get("focus"):
            b["focus"] = fx["who"]
            what.append(f"camera on {fx['who']}")
        who = b.get("focus")
        if fx.get("emotion") in cb.EMOTIONS and fx["emotion"] != b.get("emotion"):
            b["emotion"] = fx["emotion"]
            what.append(f"face {fx['emotion']}")
        if fx.get("action") in ACT_OK and fx["action"] != b.get("action"):
            b["action"] = fx["action"]
            what.append(f"action {fx['action']}")
        thing = fx.get("new_thing")
        prop = str(fx.get("prop") or "").strip()
        if isinstance(thing, dict) and who in on and who != "Mahadenamutta":
            got = read_new_props({"new_props": [thing]})
            for name, spec in got.items():
                if not isinstance(story.get("new_props"), dict):
                    story["new_props"] = {}
                story["new_props"][name] = spec
                b["prop"], b["prop_ok"] = name, True
                b.setdefault("give", {}).pop(who, None)
                _this_line_only(scene_of[i], b, who)
                what.append(f"new thing {name} ({CARRY_WORDS[spec['carry']]})")
        elif prop == "none":
            # EVERYBODY's hands on that line (the master keeps his stick). 6 Dec 2026: "the salt has melted away"
            # while both disciples held pots full of salt; the repair emptied only the hands of the one the
            # camera looked at, the other still held his pot, and a good story was set aside for it.
            b.pop("prop", None)
            for n in on:
                if n != "Mahadenamutta":
                    b.setdefault("give", {})[n] = "none"
            what.append("hands empty")
        elif (prop in KIT_PROPS[era] or prop in MADE_SPECS) and who in on and who != "Mahadenamutta" \
                and b.get("action") != "pull":
            b["prop"], b["prop_ok"] = prop, True
            b.setdefault("give", {}).pop(who, None)
            _this_line_only(scene_of[i], b, who)
            what.append(f"holds {prop}")
        card = fx.get("card")
        if isinstance(card, str) and not (key_card and b.get("insert") == key_card):
            card = thing_only(card.strip()) if card.strip() else ""
            near = any(0 <= j < len(beats) and beats[j].get("insert") for j in (i - 1, i + 1))
            ours = sum(str(x.get("insert", "")).startswith("@") for x in beats if x is not b)
            if card == "" and b.get("insert"):
                b.pop("insert")
                what.append("card taken away")
            elif card and not near and not (card.startswith("@") and ours >= 2) and card != b.get("insert"):
                b["insert"] = card
                what.append(f"card: {card}")
        if what:
            done.append(f"line {i}: " + ", ".join(what))
    return done


def apply_wishes(story, wishes):
    """The judge's wished-for result cards go on their lines, where there is room (no card there or beside it, at
    most four cards in a video). They are painted with the film; a wrong painting is simply left out."""
    beats = [b for sc in story["scenes"] for b in sc["beats"]]
    done = []
    for i, text in sorted((wishes or {}).items()):
        if not 0 <= i < len(beats) or beats[i].get("insert"):
            continue
        if sum(1 for x in beats if x.get("insert")) >= 4:
            break
        if any(0 <= j < len(beats) and beats[j].get("insert") for j in (i - 1, i + 1)):
            continue
        card = thing_only(text)
        if not card or card.startswith("@"):
            continue
        beats[i]["insert"] = card
        done.append(f"line {i}: {card}")
    if done:
        cb.log("Storyboard wish (a result card): " + "; ".join(done))
        picture_rules(story)
    return done


def _lines_now(story):
    """Every line as it would be drawn now (without timings), to see later whether a repair touched it."""
    skip = ("start", "end", "words", "dur", "audio")
    return [json.dumps({k: v for k, v in b.items() if k not in skip}, ensure_ascii=False, sort_keys=True, default=str)
            + "|" + json.dumps([sc.get("place"), sc.get("light"), sc.get("characters")], ensure_ascii=False)
            for sc in story.get("scenes") or [] for b in sc.get("beats") or []]


def storyboard(story):
    """Draw, check, repair once, check again (see the note above). Sets story["board_failed"] when the joke's key
    moment cannot be shown; anything that goes wrong in here only skips the step."""
    if cb.OFFLINE or not board_on():
        return story
    if story.get("talk"):
        # a hand-written sketch of talk: drawn and looked at when it was written. The sheet is still drawn for the
        # run's files (and its pictures are painted now), but the paid judge is not asked.
        try:
            frames, _beats = draw_board(story)
            board_sheet(frames, cb.OUT_DIR / f"storyboard-{time.strftime('%H%M%S')}-1.jpg")
        except Exception as e:
            cb.log(f"Storyboard sheet skipped ({type(e).__name__}: {e})")
        cb.log("Storyboard: a hand-written sketch (checked when it was written): no paid check")
        return story
    try:
        stamp = time.strftime("%H%M%S")
        res = None
        first_bad, before = set(), []
        for rnd in (1, 2):
            frames, beats = draw_board(story)
            board_sheet(frames, cb.OUT_DIR / f"storyboard-{stamp}-{rnd}.jpg")
            res = board_check(story, frames, beats)
            if res is None:
                cb.log("Storyboard check could not run (the viewer AI is busy): going on without it")
                return story
            bad, key = res["bad"], res["key_shown"]
            if rnd == 1:
                first_bad, before = set(bad), _lines_now(story)
            else:
                # (8 Dec 2026: round 1 passed the line with the bee swarm; after another line was repaired, round 2
                # called that very same picture a contradiction and the finished story was thrown away.) A line
                # that passed the first check and has not been touched since cannot sink the story: the
                # judge's second thoughts about it count as a small gap.
                now = _lines_now(story)
                for i, p in bad.items():
                    if p.get("kind") == "contradiction" and i not in first_bad and i < len(before) \
                            and i < len(now) and before[i] == now[i]:
                        p["kind"] = "missing"
                        cb.log(f"Storyboard: line {i} passed the first check and was not changed: counted as a small gap")
            n = sum(f is not None for f in frames)
            tail = "" if key is None else (f" | key moment seen in frame {res.get('key_frame')}" if key
                                           else " | KEY MOMENT NOT SEEN")
            if not bad and key is not False:
                cb.log(f"Storyboard {'after the repair' if rnd == 2 else 'check'}: all {n} lines show what they say{tail}")
                story["storyboard"] = {"rounds": rnd, "problems": []}
                apply_wishes(story, res.get("wishes"))
                return story
            cb.log(f"Storyboard {'after the repair' if rnd == 2 else 'check'}: {len(bad)} of {n} lines do not show "
                   f"their words{tail}" + (": " + "; ".join(f"line {i} [{p.get('kind', 'missing')}] ({p['problem']})"
                                                            for i, p in sorted(bad.items())) if bad else ""))
            if rnd == 2:
                break
            fixes = board_fixes(story, bad, key is False)
            allowed = set(bad) if bad else set(range(len(beats)))
            done = apply_fixes(story, fixes, allowed if key is not False else set(range(len(beats))))
            if not done:
                cb.log("Storyboard: the director found nothing to repair")
                break
            cb.log("Storyboard repair: " + "; ".join(done))
            make_things(story)
            picture_rules(story)
        left = (res or {}).get("bad", {})
        clash = [i for i, p in left.items() if p.get("kind") == "contradiction"]
        story["storyboard"] = {"rounds": 2, "problems": [p["problem"] for p in left.values()]}
        if res and (res["key_shown"] is False or clash or len(left) >= 3):
            story["board_failed"] = True
            _SET_ASIDE.add(str(story.get("theme", ""))[:69])
            note_aside(story, "; ".join(p["problem"] for p in left.values()) or "the key moment is not seen")
            cb.log(("Storyboard: the key moment still cannot be shown." if res["key_shown"] is False else
                    f"Storyboard: the picture still contradicts the words on line {clash[0]}." if clash else
                    f"Storyboard: {len(left)} lines still do not show their words.")
                   + " This story is set aside now, before any voice is made")
        elif left:
            cb.log(f"Storyboard: going on with {len(left)} small gap(s) that could not be repaired")
        if res and not story.get("board_failed"):
            apply_wishes(story, res.get("wishes"))
    except Exception as e:  # a storyboard problem never costs a video
        cb.log(f"Storyboard skipped ({type(e).__name__}: {e})")
    return story


def get_good_story():
    """The engine's loop, but one idea is polished at most twice: if it is still not funny, a fresh story is
    written (the log showed one weak idea polished 5 times with the viewer stuck at laugh 6)."""
    if cb.OFFLINE:
        return add_inserts(validate(json.loads(json.dumps(SAMPLE_STORY))))
    if not cb.GEMINI_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing")
    best, best_score, note, polished, overall, overall_score = None, -1, "", 0, None, -1
    board_fails = 0
    for attempt in range(1, 7):
        try:
            if _PAID["writing"] >= WRITE_CAP and attempt > 1:
                # nobody watches these runs (owner, 7 Dec 2026: fully automatic): the paid writing of one run has
                # a limit. The best draft so far is used if it is good enough; else this slot is left out.
                cb.log(f"This run's writing limit is reached ({_PAID['writing']} paid calls, WRITE_CAP {WRITE_CAP})")
                break
            if board_fails >= 2:
                # Owner's run, 6 Dec 2026: three jokes, eight paid writing calls and two voiced videos, nothing
                # posted. A run now stops after two stories whose pictures cannot be shown.
                cb.notify("❌ Skipped this slot: two stories in a row could not be shown in pictures. "
                          "No voices were made, so very little was spent.")
                sys.exit(1)
            if best is not None and best_score >= 5 and note and polished < 2:
                polished += 1
                cb.log(f"Draft {attempt}: polishing '{best['title']}' with the editor's note")
                story = cb.validate(cb.revise_story(best, note))
            else:
                if polished >= 2:
                    cb.log(f"Draft {attempt}: still not funny enough after 2 polishes, writing a fresh story")
                best, best_score, note, polished = None, -1, "", 0
                story = cb.validate(cb.write_story())
            dup = cb.too_similar(story, cb.load_history())
            if dup:
                cb.log(f"Draft {attempt}: '{story['title']}' rejected, {dup}")
                best, best_score, note = None, -1, ""
                continue
            # (12 Dec 2026: a script of the joke maker, the house door, was thrown away for good here. The small
            # free model answered "repeat: video 2, sure" and in the same answer reasoned its way to "therefore it
            # is a new joke". The joke maker's editor, the strong model, has already compared every one of its
            # scripts with all earlier jokes: his word stands, and this check is for stories written in the run.)
            if not ready_script(story.get("theme")) and repeat_of(story, cb.load_history()):
                cb.log(f"Draft {attempt}: '{story['title']}' rejected: this joke was made before. The next one is taken")
                _SET_ASIDE.add(str(story.get("theme", ""))[:69])
                note_aside(story, "the same joke as an earlier video", final=True)  # (else a paid writing call
                # would be spent on it again in every later run)
                best, best_score, note, polished = None, -1, "", 0
                continue
            if ready_script(story.get("theme")):
                cb.log(f"Draft {attempt}: '{story['title']}' is a ready script: no review, straight to the pictures")
                done = add_inserts(story)
                if not done.get("board_failed"):
                    return done
                board_fails += 1
                best, best_score, note, polished = None, -1, "", 0
                continue
            review = cb.review_story(story)
            score = int(review.get("funny_score", 0) or 0)
            cb.log(f"Draft {attempt}: '{story['title']}' score={score} "
                   f"safe={review.get('safe')} facts_ok={review.get('facts_ok')} ({review.get('reason')})")
            if review.get("facts_ok") is False or review.get("safe") is not True:
                cb.log(f"Draft {attempt} rejected: unsafe or a fact looks wrong")
                if best is story:
                    best, best_score = None, -1
                continue
            known = str(story.get("theme", "")).startswith(("classic:", "owner idea:"))
            if score >= cb.MIN_SCORE or (known and score >= 5):
                # A classic tale, a ready-made series joke or the owner's own idea is taken as it was written the
                # FIRST time. The "polish" changed such jokes into other jokes (a hen became a front door, a new
                # ending was glued on: 6 Dec 2026) while the key picture stayed the old one, and cost up to five
                # paid writing calls a story. The AI's "funny" number is no reason to rewrite a joke the owner chose.
                done = add_inserts(story)
                if not done.get("board_failed"):
                    return done
                board_fails += 1
                best, best_score, note, polished = None, -1, "", 0  # it cannot be shown: a new story
                continue
            if score > best_score:
                best, best_score = story, score
            if score > overall_score:
                overall, overall_score = story, score
            note = review.get("reason", "")
        except Exception as e:
            cb.log(f"Draft {attempt} failed: {e}")
        time.sleep(15)
    if overall is not None and overall_score >= cb.MIN_SCORE - 2 and board_fails < 2 \
            and str(overall.get("theme", ""))[:69] not in _SET_ASIDE:  # (never a joke the storyboard refused)
        cb.log(f"Using the best draft '{overall['title']}' (score {overall_score}) so today's slot is not missed")
        done = add_inserts(overall)
        if not done.get("board_failed"):
            return done
    raise RuntimeError("Could not get a good enough story after 6 tries")


# ----------------------------------------------------------------- Sri Lankan village music (made in code, free)
def make_music(seconds, fmt, seed):
    """A playful village tune instead of the engine's marimba: a two-headed drum (bera: deep "dhum" and a sharp
    slap), small thalampota cymbals and a bamboo flute playing short call-and-answer phrases. Original, no
    copyright, nothing to download."""
    import numpy as np
    SR = cb.SR
    rnd = random.Random(str(seed) + "hapan")
    bpm = 112 if fmt == "folk" else 100
    e8 = 60 / bpm / 2
    out = np.zeros(int(SR * (seconds + 3)), np.float32)

    def put(sig, t, g):
        i = int(t * SR)
        if 0 <= i < len(out):
            n = min(len(sig), len(out) - i)
            out[i:i + n] += sig[:n] * g

    def env(n, a, d):
        x = np.arange(n) / SR
        return np.minimum(1, x / max(a, 1e-4)) * np.exp(-x / d)

    def dhum():
        n = int(SR * 0.45); x = np.arange(n) / SR
        f = 95 * (1 + 0.6 * np.exp(-x / 0.03))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.16)

    def slap():
        n = int(SR * 0.12); x = np.arange(n) / SR
        tone_ = np.sin(2 * np.pi * 330 * x) * 0.5
        noise_ = np.random.default_rng(len(out) + n).standard_normal(n) * 0.6
        return (tone_ + noise_) * env(n, 0.001, 0.03)

    def ching():
        n = int(SR * 0.5); x = np.arange(n) / SR
        sig = sum(np.sin(2 * np.pi * f * x) / (k + 1) for k, f in enumerate((2637, 3951, 5274, 6650)))
        return sig * env(n, 0.001, 0.12) * 0.25

    def flute(midi_note, dur):
        n = int(SR * dur); x = np.arange(n) / SR
        f = 440 * 2 ** ((midi_note - 69) / 12) * (1 + 0.006 * np.sin(2 * np.pi * 5.2 * x) * np.minimum(1, x / 0.25))
        ph = 2 * np.pi * np.cumsum(f) / SR
        body = np.sin(ph) + 0.18 * np.sin(2 * ph) + 0.05 * np.sin(3 * ph)
        raw = np.random.default_rng(midi_note).standard_normal(n)
        breath = np.convolve(raw, np.ones(12) / 12, "same") * 0.03 * body  # soft breath that follows the note
        shape = np.minimum(1, x / 0.05) * np.minimum(1, (dur - x) / 0.08).clip(0, 1)
        return (body + breath) * shape

    # drum pattern over 8 eighths: D . s D s . s .   (a lively village "bera" feel)
    drum = [("d", 0), ("s", 2), ("d", 3), ("s", 4), ("s", 6), ("d", 7)]
    key = rnd.choice([62, 64, 65, 67])                      # D, E, F or G
    scale = [0, 2, 4, 5, 7, 9, 11, 12, 14]                  # bright, like many village songs
    motifs = [[0, 2, 4, 2, 0], [4, 5, 4, 2, 4], [7, 5, 4, 2, 0], [2, 4, 7, 4, 2], [0, 4, 2, 4, 0]]
    rhythm = [[1, 1, 1, 1, 4], [1, 1, 2, 1, 3], [2, 1, 1, 2, 2]]
    t, bar = 0.0, 0
    D, S, C = dhum(), slap(), ching()
    while t < seconds:
        for kind, step in drum:
            put(D if kind == "d" else S, t + step * e8, 0.55 if kind == "d" else 0.35)
        for step in (2, 6):
            put(C, t + step * e8, 0.5)
        if bar % 4 in (0, 2) or (bar % 4 == 1 and rnd.random() < 0.5):  # phrases with rests between them
            mot = motifs[(bar + rnd.randrange(2)) % len(motifs)]
            rh = rhythm[bar % len(rhythm)]
            tt = t
            for deg, ln in zip(mot, rh):
                note = key + 12 + scale[deg % len(scale)]
                put(flute(note, ln * e8 * 0.95), tt, 0.32)
                tt += ln * e8
        t += 8 * e8
        bar += 1
    out = out / (np.abs(out).max() or 1)
    return out[:int(SR * (seconds + 2))].astype(np.float32)


# ----------------------------------------------------------------- Gemini voices (expressive acting)
# The owner: the Microsoft voices read like the news, with no feeling. Gemini TTS can act each line ("pompous",
# "proud of his mistake"...). Turned on by the GitHub variable VOICE_ENGINE = gemini (after the owner's test);
# any failure (quota, network, no Sinhala) falls back to the Microsoft Sinhala voices for the whole video.
TTS_MODELS = [m for m in (os.getenv("GEMINI_TTS_MODEL"), "gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts") if m]
STORYTELLER = ("Sinhala (Sri Lanka) speech, natural spoken Sinhala, at a lively, brisk pace (a funny short video, "
               "no long pauses). ")
VOICE_CAST = {
    "narrator": ("Charon", "a warm Sri Lankan grandfather telling a funny folk tale to friends, lively, with timing"),
    "Mahadenamutta": ("Gacrux", "a pompous old village wise man, very sure of himself, slow, grand and important"),
    "Golaya": ("Puck", "a simple, eager young disciple, very proud of himself, a little silly"),
    "Golaya2": ("Fenrir", "a chubby, slow young disciple, cheerful and simple"),
    "Andare": ("Iapetus", "the king's cheeky jester, dry and deadpan, sly"),
    "Raja": ("Alnilam", "a majestic king, deep, calm and firm, a little weary"),
    "Sunil": ("Achird", "a boastful young village guy, excited and confident"),
    "Mudalali": ("Algenib", "a loud, greedy, stingy rich village merchant, bossy and quick to get angry"),
    "Kamala": ("Sulafat", "a kind, clever village school teacher, warm and clear"),
}
OTHER_VOICES = {"male": ["Algenib", "Orus", "Umbriel"], "female": ["Aoede", "Despina", "Leda"]}
EMOTION_STYLE = {"angry": "angry", "shocked": "shocked", "happy": "happy", "smug": "smug and proud",
                 "nervous": "nervous", "sad": "sad", "crying": "crying", "neutral": ""}


# Free Gemini keys allow only ~10 voice requests a day per model (one video = 8-12 lines). The secret
# GEMINI_TTS_KEY can hold a key from a separate Google project with billing on: then only the voices are paid
# (about 1-2 US cents a video) and the story writing stays on the free key.
TTS_KEY = os.getenv("GEMINI_TTS_KEY", "").strip()
# With the variable PAID_WRITING = yes, the script writing (about 6 calls a video) also uses that paid key, so it
# gets the big Flash model instead of the small Lite one whenever the free Flash quota is used up.
PAID_WRITING = (os.getenv("PAID_WRITING") or "").strip().lower() in ("yes", "true", "1")


def voice_engine():
    return (os.getenv("VOICE_ENGINE") or "edge").strip().lower()


def gemini_tts(text, voice, style, path):
    """One line, acted. Returns the audio as float32 at the engine's sample rate."""
    import base64
    last = None
    for model in TTS_MODELS:
        for attempt in (1, 2):
            body = {"model": model,
                    "input": [{"type": "user_input", "content": [{
                        "type": "text", "text": text,
                        "annotations": [{"type": "speech_metadata", "style": (STORYTELLER + style).strip()}]}]}],
                    "response_format": {"type": "audio"},
                    "generation_config": {"speech_config": [{"voice": voice}]}}
            r = requests.post("https://generativelanguage.googleapis.com/v1beta/interactions",
                              headers={"x-goog-api-key": TTS_KEY or cb.GEMINI_KEY, "Content-Type": "application/json"},
                              json=body, timeout=120)
            if TTS_KEY and cap_reached(r):
                _cap_stop()
            if r.status_code == 429 and "per day" in r.text:  # today's free voices are used up: next model
                last = f"{model}: daily limit reached (free tier)"
                break
            if r.status_code == 429 and attempt == 1:
                time.sleep(25)
                continue
            if not r.ok:
                last = f"{model}: HTTP {r.status_code} {r.text[:160]}"
                break
            audio = [c for st in r.json().get("steps", []) if st.get("type") == "model_output"
                     for c in st.get("content", []) if c.get("type") == "audio" and c.get("data")]
            if not audio:
                last = f"{model}: no audio in the answer"
                break
            Path(path).write_bytes(base64.b64decode(audio[-1]["data"]))
            boost = (getattr(cb, "_VOICE_BOOST", [0]) or [0])[0]
            if boost > 0:  # the engine asked for faster speech: speed up, same pitch
                import subprocess
                fast = str(path) + ".fast.wav"
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-filter:a",
                                f"atempo={1 + boost / 100:.2f}", fast], check=True)
                return cb.load_audio(fast)
            return cb.load_audio(path)
    raise RuntimeError(last or "no TTS model answered")


def voiced_words(text, clip, sr=None):
    """Word times for a voice that gives none (Gemini): the words are spread over the parts of the clip where
    someone is actually SPEAKING, skipping the silence at the start and end and the acted pauses in the middle,
    Before, the words were spread evenly
    over the whole clip and the captions ran ahead of or behind the voice."""
    import numpy as np
    sr = sr or cb.SR
    ws = text.split()
    n = len(clip)
    if not ws or n < sr // 10:
        return []
    hop = int(sr * 0.02)
    frames = max(1, n // hop)
    energy = np.sqrt(np.add.reduceat(np.asarray(clip[: frames * hop], np.float32) ** 2,
                                     np.arange(0, frames * hop, hop)) / hop)
    loud = energy > max(0.012, 0.12 * float(np.percentile(energy, 95)))
    # close tiny gaps (< 0.12 s) inside words, then find the spoken runs
    gap = int(0.12 / 0.02)
    idx = np.flatnonzero(loud)
    if not len(idx):
        return cb.estimate_words(text, n / sr)
    runs, a, b = [], idx[0], idx[0]
    for i in idx[1:]:
        if i - b <= gap:
            b = i
        else:
            runs.append((a, b + 1))
            a = b = i
    runs.append((a, b + 1))
    speech = sum(r1 - r0 for r0, r1 in runs)
    weights = [len(w) + 2 for w in ws]
    total = float(sum(weights))
    # spoken time -> clip time
    def at(share, start):
        left = share * speech
        for r0, r1 in runs:  # a word that starts exactly where a run ends starts in the NEXT run
            if left < r1 - r0 or (not start and left <= r1 - r0):
                return (r0 + left) * 0.02
            left -= r1 - r0
        return runs[-1][1] * 0.02
    out, acc = [], 0.0
    for w, wt in zip(ws, weights):
        s0, acc = acc, acc + wt
        t0, t1 = at(s0 / total, True), at(acc / total, False)
        out.append((t0, max(t0 + 0.08, t1), w))
    return out


def gemini_story(story, tmp):
    """Every beat acted by the character's own Gemini voice; raises on any failure (the caller falls back)."""
    from pathlib import Path as _P
    used = {"male": 0, "female": 0}
    cast_voice = {"narrator": VOICE_CAST["narrator"]}
    for name, look in story["cast"].items():
        if name in VOICE_CAST:
            cast_voice[name] = VOICE_CAST[name]
        else:
            g = look.get("gender", "male")
            cast_voice[name] = (OTHER_VOICES[g][used[g] % 3], "an ordinary Sri Lankan villager")
            used[g] += 1
    out = []
    for si, scene in enumerate(story["scenes"]):
        for bi, beat in enumerate(scene["beats"]):
            voice, persona = cast_voice.get(beat["speaker"], cast_voice["narrator"])
            mood = EMOTION_STYLE.get(beat.get("emotion", ""), "") if beat["speaker"] != "narrator" else ""
            style = persona + (f", now {mood}" if mood else "")
            clip = gemini_tts(beat["text"], voice, style, _P(tmp) / f"gem_s{si}b{bi}.wav")
            out.append((clip, voiced_words(beat["text"], clip)))
            time.sleep(1.0)  # be gentle with the free quota
    cb.log("Voices made with: Gemini TTS (" + ", ".join(f"{k}={v[0]}" for k, v in cast_voice.items()) + ")")
    return out


async def synth_story(story, tmp, engine):
    _RENDER["story"] = story  # the story that is being filmed (the camera asks which way a rope goes)
    if engine == "edge" and voice_engine() == "gemini" and not cb.OFFLINE:
        try:
            return gemini_story(story, tmp)
        except Exception as e:
            cb.log(f"Gemini voices failed ({e}): using the Microsoft Sinhala voices")
    return await _engine["synth_story"](story, tmp, engine)


async def voice_test():
    """GitHub "Voice test": the sample story spoken by Gemini AND by the Microsoft voices, as two MP3s to compare."""
    import tempfile
    import numpy as np
    from pathlib import Path as _P
    out_dir = _P(os.getenv("OUT_DIR") or "output")
    out_dir.mkdir(parents=True, exist_ok=True)
    story = validate(json.loads(json.dumps(SAMPLE_STORY)))
    gap = np.zeros(int(cb.SR * 0.45), np.float32)
    for name, make in (("gemini", lambda t: gemini_story(story, t)),
                       ("microsoft", None)):
        with tempfile.TemporaryDirectory() as t:
            try:
                clips = make(t) if make else await _engine["synth_story"](story, t, "edge")
            except Exception as e:
                cb.log(f"Voice test {name}: FAILED ({e})")
                continue
            audio = np.concatenate([x for c, _ in clips for x in (c, gap)])
            wav = _P(t) / "all.wav"
            import wave
            with wave.open(str(wav), "w") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(cb.SR)
                w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
            mp3 = out_dir / f"voice_test_{name}.mp3"
            import subprocess
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(mp3)], check=True)
            cb.log(f"Voice test {name}: saved {mp3} ({len(audio) / cb.SR:.1f} s)")


# ----------------------------------------------------------------- install into the engine
_engine = {}


def install(module):
    """Swaps the Sinhala text, voices, topics and schedule into the shared Toon Twist engine (look unchanged)."""
    global cb
    cb = module
    if cb.LANGUAGE != "sinhala":
        raise RuntimeError("LANGUAGE must be sinhala before cartoon_bot is imported")
    for name in ("validate", "revise_story", "ensure_fonts", "load_background", "ai_background", "draw_prop",
                 "draw_hat", "synth_story", "stage_shot", "insert_image", "char_shift"):
        _engine.setdefault(name, getattr(cb, name))
    cb.load_background = load_background
    _engine.setdefault("too_similar", cb.too_similar)
    cb.too_similar = too_similar         # a joke told again is not a repeat of its own first telling
    _engine.setdefault("render", cb.render)
    _engine.setdefault("mouth_levels", cb.mouth_levels)
    cb.render = cold_render              # a hummed line ("ම්ම්!") keeps the lips shut; COLD_OPEN: the funniest
    cb.mouth_levels = shut_levels        # moment first
    _engine.setdefault("make_cover", cb.make_cover)
    cb.make_cover = cover_once           # the hook words once on the cover, not twice
    _ENGINE.setdefault("viewer_check", cb.viewer_check)
    _ENGINE.setdefault("publish_reel", cb.publish_reel)
    cb.publish_reel = publish_reel  # a DRAFT unless FB_DRAFTS = no
    _ENGINE.setdefault("notify", cb.notify)
    cb.notify = notify
    cb.viewer_check = key_viewer_check  # + was the joke's key moment really seen?
    _engine.setdefault("save_history", cb.save_history)
    cb.save_history = save_history
    cb.PROPS["walking_stick"] = (_p_walking_stick, "upright")
    cb.PROPS["kastane"] = (_p_kastane, "upright")
    cb.PROPS["clay_pot"] = (_p_clay_pot, "upright")
    cb.PROPS["door"] = (_p_clay_pot, "upright")  # drawn by this page's draw_prop (the entry only makes it valid)
    cb.PROPS["closed_umbrella"] = (_p_clay_pot, "upright")
    cb.PROPS["money_bag"] = (_p_coin_pouch, cb.PROPS["money_bag"][1])
    if "bees" not in cb.EVENTS:
        cb.EVENTS["bees"] = (_ev_bees, "front", True)
    cb.draw_prop = draw_prop
    cb.HEAD_LOADS = set()                # made things carried on the head (the rig asks before it draws a hand)
    cb.draw_head_load = draw_head_load
    for name_, spec_ in prop_book().items():  # everything made in earlier runs is in the kit from the start
        if name_ not in cb.PROPS:
            register_thing(name_, spec_)
    cb.draw_hat = draw_hat
    cb.synth_story = synth_story
    cb.get_good_story = get_good_story
    cb.insert_prompt = insert_prompt
    cb.stage_shot = stage_shot
    cb.char_shift = char_shift
    cb.RUN_EXIT = True  # a run leaves the picture, everyone the same way
    if "pull" not in cb.ACTIONS:  # only in this page's run
        cb.ACTIONS = cb.ACTIONS + ["pull"]
    cb.GROUP_FACE = ("pull", "fall")  # everybody on a rope faces the same way (also when it snaps: group_dir)
    _engine.setdefault("group_dir", cb.group_dir)
    cb.group_dir = group_dir
    cb.CAST_OVERLAY = cast_overlay  # the one rope, drawn over all of them
    cb.insert_image = insert_image
    if (os.getenv("HAPAN_MUSIC") or "village").lower() != "engine":
        cb.make_music = make_music
    cb.ai_background = ai_background
    cb.procedural_background = procedural_background
    cb.FAMILY = {**cb.FAMILY, **FOLK_CAST}
    cb.ROLES.update(SL_ROLES)
    for h in ("kandyan", "andare_cap"):  # the Kandyan crown and Andare's cap, only for this page
        if h not in cb.HATS:
            cb.HATS.insert(-1, h)
    for h in ("side_part", "plait", "curly"):  # extra hair styles, only for this page
        if h not in cb.HAIRS:
            cb.HAIRS.append(h)  # only in this page's run: Toon Twist never sees these roles  # make_distinct() leaves the folk characters' fixed looks alone
    cb.gemini = gemini
    cb.write_story = _writing(write_story)
    cb.find_idea = find_idea
    cb.review_story = review_story
    cb.revise_story = _writing(revise_story)
    cb.validate = validate
    cb.assign_voices = assign_voices
    cb.ensure_fonts = ensure_fonts
    cb.Captions = SinhalaCaptions
    cb.caption_chunks = caption_chunks
    cb.word_set = word_set
    fn, layer, lasting = cb.EVENTS["phone_screen"]
    cb.EVENTS["phone_screen"] = (_ev_phone_screen, layer, lasting)
    cb.EVENT_LOOK["money_rain"] = "gold coins rain down"
    _, mlayer, mlast = cb.EVENTS["money_rain"]
    cb.EVENTS["money_rain"] = (_ev_gold_rain, mlayer, mlast)
    cb.SAMPLE_STORY = SAMPLE_STORY
    # Sinhala words are longer than English ones: a calmer voice speed and a little more room per video.
    # The owner's first real preview: "too fast, everything runs together". Sinhala needs a calmer pace:
    # a slightly slower voice and a real breath between lines (Toon Twist uses only 0.06 s).
    cb.VOICE_RATE, cb.LAST_LINE_RATE = -4, -10
    cb.BEAT_GAPS = (0.25, 0.4, 0.7, 0.8, 1.2)
    cb.MAX_LEN, cb.SECRET_MAX_LEN = 55, 60  # acted Gemini voices are slower; the owner liked the 41 s pace
    cb.INSERT_PANEL = (0.05, 0.37)  # pictures are a framed card above our characters (never full-screen strangers)
    cb.NIGHT_DIM = 0.3  # night scenes: the characters take the moonlight (owner: "midnight looked like day")
    cb.MIN_SCORE = int(os.getenv("MIN_FUNNY_SCORE") or "8")  # the owner wants real laughs, not "OK"
    cb.MAX_CAST = 5  # the two disciples + master + king + one minor person (a thief) acting the key moment  # Mahadenamutta + his two disciples + the king
    cb.CAPTION_Y, cb.HOOK_IN_VIDEO = CAPTION_Y, HOOK_ON_SCREEN
    cb.log(f"Page: {PAGE_NAME} (Sinhala) | Sri Lanka time {time.strftime('%H:%M', sl_now())} | format {pick_format()}")


def things_sheet(names, path):
    """One picture of Golaya carrying each made thing (and each thing alone), for the owner to look at."""
    look = dict(FOLK_CAST["Golaya"])
    cb.apply_role(look)
    beautify("Golaya", look)
    look["prop"] = "none"
    cols = min(4, max(1, len(names)))
    rows = (len(names) + cols - 1) // cols
    tw, th = 420, 640
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, cols * tw, rows * th)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(0.93, 0.88, 0.78)
    ctx.paint()
    for j, name in enumerate(names):
        x0, y0 = (j % cols) * tw, (j // cols) * th
        ctx.save()
        ctx.rectangle(x0 + 6, y0 + 6, tw - 12, th - 12)
        ctx.set_source_rgb(0.98, 0.96, 0.9)
        ctx.fill()
        ctx.rectangle(x0 + 6, y0 + 6, tw - 12, th - 12)
        ctx.clip()
        side = 0.36 if MADE_SPECS[name]["carry"] == "ground" else 0.5
        cb.draw_character(ctx, look, x0 + tw * side, y0 + th - 70, 0.6, 1, "happy", 0.0, False, False, 2.0, prop=name)
        ctx.restore()
        cb._text(ctx, f"{name} ({MADE_SPECS[name]['carry']}, {MADE_SPECS[name]['size']})", x0 + tw / 2, y0 + th - 34,
                 26, (1, 1, 1))
    surf.write_to_png(str(path))


def things_test():
    """"Run workflow" with make_things = true: paints every thing the series' jokes need (Cloudflare's free
    allowance and the free vision model), keeps the good ones in made_props/ and draws one sheet of Golaya
    carrying each of them. No story, no voices, no video; nothing is posted and nothing is paid."""
    names = []
    for key in JOKE_KEYS.values():
        if len(key) > 3:
            t = key[3]
            if t["name"] not in MADE_SPECS and t["name"] not in cb.PROPS:
                register_thing(t["name"], {k: t[k] for k in ("what", "word", "carry", "size")})
            if t["name"] in MADE_SPECS:
                names.append(t["name"])
    names += [n for n in prop_book() if n not in names and n in MADE_SPECS]
    ok = [n for n in names if ready_thing(n)]
    cb.log(f"Things ready: {len(ok)} of {len(names)} ({', '.join(ok) or 'none'})")
    if ok:
        cb.OUT_DIR.mkdir(parents=True, exist_ok=True)
        things_sheet(ok, cb.OUT_DIR / "things-sheet.png")
        cb.log(f"Sheet saved: {cb.OUT_DIR / 'things-sheet.png'} (download the 'reel' artifact to see it)")


if __name__ == "__main__":
    install(cb)
    if (os.getenv("MAKE_THINGS") or "").strip().lower() in ("true", "yes", "1"):
        things_test()
        sys.exit(0)
    if "--voice-test" in sys.argv:
        asyncio.run(voice_test())
        sys.exit(0)
    try:
        asyncio.run(cb.main())
    except Exception as e:
        cb.notify(f"❌ Hapan Katha bot failed: {e}")
        sys.exit(1)
