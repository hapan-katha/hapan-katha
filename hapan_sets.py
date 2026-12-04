"""Hapan Katha: the 19 Sri Lankan backgrounds, painted ONCE with Seedream 4.5 (fal.ai, $0.04 each) and then reused
for free in every video. Run from GitHub: Actions -> "Hapan Katha - paint backgrounds" -> Run workflow.

  python hapan_sets.py paint            paints every not-yet-approved set into backgrounds/hapan_sets/pending/ + a numbered sheet
  python hapan_sets.py paint 3,7        paints only numbers 3 and 7 again (2 x $0.04)
  python hapan_sets.py approve          moves every pending picture into use
  python hapan_sets.py approve 3,7      moves all EXCEPT 3 and 7 (those stay in pending/ to be painted again)

Nothing is painted twice by accident: "paint" with no numbers skips sets that are already approved.
"""
import json
import os
import re
import shutil
import sys
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SET_DIR = HERE / "backgrounds" / "hapan_sets"
PENDING = SET_DIR / "pending"
MODEL = "fal-ai/bytedance/seedream/v4.5/text-to-image"
PRICE = 0.04
MAX_PICTURES = 12  # a hard stop: one run can never spend more than 12 x $0.04 = $0.48

# number, key, what to paint (English, for the painter), words in a story's "place" that pick this set
SETS = [
    (1, "palace_courtyard", "an ancient Sri Lankan royal palace courtyard: carved stone pillars, a wide stone floor, "
        "big clay water pots and flowering trees at the sides, palace walls with clay-tiled roofs behind",
     "palace courtyard king royal kingdom castle"),
    (2, "royal_hall", "the king's audience hall of an old Sri Lankan kingdom: a golden throne on a low stage at the "
        "back, carved wooden pillars at the sides, brass oil lamps, red and gold cloth hangings",
     "throne hall court audience minister ministers"),
    (3, "village_road", "an old Sri Lankan village path from the days of the kings: a wide red-earth road with no tar, "
        "no road markings, NO electric poles, NO wires or cables anywhere, no vehicles, coconut palms, a small "
        "thatched boutique shop with bananas hanging at the front on one side, a big shady tree with a plain "
        "wooden bench under it on the other side, green hills far away",
     "road junction boutique kade bus lane roadside path"),
    (4, "village_house", "inside a Sri Lankan village house: a polished red cement floor, wooden chairs at the "
        "sides, a window with wooden shutters, framed family photos on pastel walls, a doorway to the kitchen",
     "house home room kitchen inside indoor living bedroom"),
    (5, "paddy_field", "green Sri Lankan paddy fields with narrow mud bunds, a small watch hut on stilts at one "
        "side, coconut palms and blue mountains far away",
     "paddy field fields farm rice harvest farmer farmers"),
    (6, "tank_bund", "an ancient Sri Lankan irrigation reservoir: a long grassy earth embankment along calm water "
        "with water lilies, an old stone sluice at one side, big shady trees",
     "tank wewa lake reservoir sluice bund irrigation embankment"),
    (7, "tea_estate", "a Sri Lankan hill country tea estate: rows of tea bushes on rolling green hills, a white tea "
        "factory with a red roof at one side, silver oak trees, a winding path",
     "tea estate plantation hills"),
    (8, "fishing_beach", "a Sri Lankan south coast fishing beach: the whole ground right down to the bottom edge of "
        "the picture is soft golden sand (no tiles, no paving, no wooden deck, no boardwalk, no platform), outrigger canoes pulled up on the sand at the sides, fishing nets drying, coconut palms "
        "leaning over a turquoise sea",
     "beach sea coast fishing fisherman fishermen ocean boat boats harbour harbor shore"),
    (9, "village_market", "a Sri Lankan village market (pola) with no people: wooden stalls at the sides with piles "
        "of vegetables, fruits and coconuts, colourful umbrellas and tarpaulin roofs, packed red-earth ground, "
        "coconut palms and blue sky at the far end",
     "market pola stall stalls vegetables fair bazaar fruit"),
    (10, "classroom", "a Sri Lankan school classroom: rows of plain wooden desks and benches at the sides (nothing on "
         "the desks), a big blank green chalkboard on the back wall, tall windows with trees outside, a wall clock",
     "class classroom school tuition teacher lesson"),
    (11, "railway_station", "an old colonial-era railway station in the Sri Lankan hill country: a stone platform, "
         "a small wooden station building with a round clock, a vintage steam train at the side of the platform, "
         "green mountains",
     "railway station train platform locomotive"),
    (12, "ancient_town", "a street of an ancient Sri Lankan kingdom town: clay-tiled mud houses, traders' stalls with "
         "clay pots and cloth at the sides, a bullock cart, big shady trees",
     "ancient town old city traders trader cart"),
]
SETS += [
    (13, "old_hut", "inside an old Sri Lankan village hut from the days of the kings: smooth mud walls, a thatched "
         "coconut-leaf roof on rough wooden beams, a polished clay floor with a woven mat at one side, clay pots and "
         "a wooden chest at the sides, a small wooden window letting in warm light; no pictures, no modern things",
     "hut mud thatched old house home room inside indoor"),
    (14, "jungle_path", "a path through the jungle in old Sri Lanka: a wide sandy footpath through tall green forest, "
         "huge trees with hanging vines, ferns and wild flowers at the sides, beams of sunlight",
     "jungle forest path woods journey trail wilderness"),
    (15, "river_bank", "a calm river bank in old Sri Lanka: a wide green river, a small wooden canoe tied at the bank "
         "on one side, bamboo clumps and big trees, a sandy bank in front",
     "river riverbank bank stream ferry crossing canoe"),
    (16, "teacher_veranda", "the front veranda of an old Sri Lankan village teacher's house: a clay-tiled roof on "
         "carved wooden pillars, a smooth raised mud floor, a wooden easy chair and a low wooden bench at the "
         "sides, a small table with palm-leaf books at one side, a garden with a jak tree and coconut palms beyond",
     "veranda mahadenamutta teacher disciples lesson garden porch"),
]
SETS += [  # added for the classic folk tales (a story needs a place the kit did not have: paint it ONCE here)
    (17, "village_well", "a wide open village ground in old Sri Lanka in the days of the kings, with the village "
         "well in the background: ONE small round old stone well with a low mossy stone wall and a wooden frame "
         "with a rope and a wooden bucket over it. The well is FAR from the camera, in the middle distance, in the "
         "LEFT third of the picture (not touching the left edge, not in the centre). It is small in the picture, "
         "only about one eighth of the picture's width, and stands on the ground just below the horizon. NOTHING "
         "in the foreground: the whole lower half of the picture, from the left edge to the right edge, is only "
         "empty flat red earth. Coconut palms, banana trees and one mud hut with a thatched roof far behind",
     "well stone water bucket linda"),
    (18, "walauwa", "the front yard of a rich man's old manor house (walauwa) in old Sri Lanka: a long white house "
         "with a clay-tiled roof and a veranda with round white pillars across the far side, a wide sandy front "
         "yard, flower bushes and a big mango tree at the sides, a bullock cart parked at the far side",
     "walauwa manor mansion rich mudalali merchant landlord yard house"),
    (19, "old_kitchen", "INDOORS, inside the closed kitchen room of an old Sri Lankan village house in the days of "
         "the kings: a low thatched coconut-leaf roof on rough wooden beams covers the whole top of the picture, a "
         "smoke-darkened mud back wall goes across the whole width; NO sky, no open top, no outdoor view (only "
         "one small wooden window in a side wall). At one side a clay hearth of three stones with a clay cooking "
         "pot over a small fire and firewood stacked beside it; at the other side clay pots and coconut-shell "
         "spoons on a rough wooden shelf and a grinding stone; a smooth clay floor",
     "kitchen hearth cooking cook fire stove"),
]
OLD_TIMES_SKIP = {"village_house", "classroom", "railway_station", "tea_estate"}  # modern sets: never in folk tales
# Until a new set is painted and approved, its stories play in the nearest old one
FALLBACK = {"village_well": "village_road", "walauwa": "ancient_town", "old_kitchen": "old_hut"}
# Where the thing people PULL on stands in a set: -1 = at the left (the rope goes out to the left), 1 = right.
# These sets are never mirrored.
PULL_SIDE = {"village_well": -1}
# The exact spot in the painted picture where a pulled rope ends (the top of the well), as shares of its width
# and height. MEASURED from the approved picture, so it is filled in after a set is approved (None = the rope
# just leaves the picture on PULL_SIDE).
PULL_AT = {}
# People stand this much further from the pulled thing (a share of the frame's width), so they never stand on it
STAGE_SHIFT = {"village_well": 0.12}
# A painter sometimes draws a thin dark frame around the picture: this share is cut off every edge
TRIM = {"walauwa": 0.02}

NO_RELIGION = (" ABSOLUTELY NO religious buildings or objects anywhere, not even small or far away: no temples, no "
               "stupas, no dagobas, no pagodas, no white or golden domes or spires, no shrines, no statues, no Buddha, "
               "no lamps on altars, no religious symbols, no flags. The skyline shows only trees, hills, houses and sky.")


GROUND = {  # outdoor natural sets: the ground the characters stand on (the painter otherwise adds tiles or a deck)
    "village_road": "red earth",
    "fishing_beach": "soft golden sand",
    "jungle_path": "a sandy forest footpath",
    "river_bank": "a natural sandy river bank with grass",
    "village_well": "red earth",
    "walauwa": "a wide sandy front yard",
}


def prompt_for(place, key=""):
    """The Toon Twist 3D-toon look (same words as cartoon_bot.toon3d_prompt), for a Sri Lankan place."""
    floor = (f"the natural ground of {GROUND[key]} fills the bottom half right down to the bottom edge of the "
             f"picture, open air with no roof or frame overhead, no tiles, no paving, no wooden deck, no platform, "
             f"no steps, no pillars in the foreground"
             if key in GROUND else "a clear floor with visible perspective fills the bottom half")
    return (f"Stylized 3D cartoon environment, {place}. Vertical 9:16 frame from a modern animated short film: "
            f"chunky simplified 3D shapes with hand-painted textures, crisp thin black ink outlines on every edge "
            f"and silhouette, bright rich saturated colours with strong contrast, clear light from one side with "
            f"coloured shadows (never muddy brown or grey). Everything in sharp focus from front to back: no fog, "
            f"no mist, no haze, no depth-of-field blur, no bokeh. Eye-level camera, {floor}, the horizon a little below the middle. Keep the centre of "
            f"the floor and the whole bottom third completely clear: no furniture, tables, tools or objects in the "
            f"middle, put all props at the left and right edges and in the far background, so characters can stand "
            f"in the empty middle. Empty scene: no people, no characters, no animals, no text, no letters, no logos."
            + NO_RELIGION)


def numbers(arg):
    return {int(n) for n in re.findall(r"\d+", arg or "")}


def approved(key):
    return (SET_DIR / f"{key}.jpg").exists()


def paint_one(key, place, fal_key):
    r = requests.post(f"https://fal.run/{MODEL}", headers={"Authorization": f"Key {fal_key}"},
                      json={"prompt": prompt_for(place, key), "image_size": {"width": 1440, "height": 2560},
                            "num_images": 1, "enable_safety_checker": True}, timeout=300)
    if r.status_code in (401, 403):
        raise SystemExit("fal.ai refused the key (check the FAL_KEY secret, and that the account has credit)")
    r.raise_for_status()
    url = r.json()["images"][0]["url"]
    img = Image.open(BytesIO(requests.get(url, timeout=120).content)).convert("RGB")
    PENDING.mkdir(parents=True, exist_ok=True)
    img.save(PENDING / f"{key}.jpg", quality=92)
    return img


def sheet():
    """One picture with every set and its number, to check them all at a glance."""
    items = []
    for n, key, _, _ in SETS:
        p = PENDING / f"{key}.jpg"
        state = "NEW - check me" if p.exists() else "in use"
        if not p.exists():
            p = SET_DIR / f"{key}.jpg"
        if p.exists():
            items.append((n, key, state, Image.open(p).convert("RGB").resize((360, 640))))
    if not items:
        return None
    cols = 6
    rows = (len(items) + cols - 1) // cols
    out = Image.new("RGB", (cols * 370 + 10, rows * 720 + 10), (245, 245, 248))
    d = ImageDraw.Draw(out)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
    except OSError:
        font = ImageFont.load_default()
    for i, (n, key, state, im) in enumerate(items):
        x, y = 10 + (i % cols) * 370, 10 + (i // cols) * 720
        out.paste(im, (x, y))
        d.rectangle([x, y, x + 64, y + 52], fill=(20, 20, 30))
        d.text((x + 32, y + 26), str(n), font=font, fill=(255, 214, 10), anchor="mm")
        d.text((x + 4, y + 650), f"{key}", font=font, fill=(30, 30, 40))
        d.text((x + 4, y + 682), state, font=font, fill=(200, 40, 40) if state.startswith("NEW") else (40, 140, 60))
    path = SET_DIR / "_check_sheet.jpg"
    SET_DIR.mkdir(parents=True, exist_ok=True)
    out.save(path, quality=88)
    return path


def paint(arg):
    fal_key = os.environ.get("FAL_KEY", "").strip()
    if not fal_key:
        raise SystemExit("The FAL_KEY secret is missing (Settings -> Secrets and variables -> Actions)")
    wanted = numbers(arg)
    todo = [s for s in SETS if (s[0] in wanted if wanted else not approved(s[1]))][:MAX_PICTURES]
    if not todo:
        print("Nothing to paint: every set is already approved. To repaint, give the numbers, e.g. 3,7")
        return
    print(f"Painting {len(todo)} picture(s), about ${len(todo) * PRICE:.2f} of fal.ai credit")
    spent = 0
    for n, key, place, _ in todo:
        for attempt in (1, 2):
            try:
                paint_one(key, place, fal_key)
                spent += 1
                print(f"  {n:>2}. {key}: painted")
                break
            except SystemExit:
                raise
            except Exception as e:
                print(f"  {n:>2}. {key}: failed ({e})" + (", trying once more" if attempt == 1 else ", skipped"))
                time.sleep(5)
    print(f"Done: {spent} picture(s), about ${spent * PRICE:.2f}. Check sheet: {sheet()}")
    print("Next: open backgrounds/hapan_sets/_check_sheet.jpg, then run the workflow again with action = approve")


def approve(arg):
    reject = numbers(arg)
    moved, kept = [], []
    for n, key, _, _ in SETS:
        p = PENDING / f"{key}.jpg"
        if not p.exists():
            continue
        if n in reject:
            kept.append(n)
            continue
        shutil.move(str(p), str(SET_DIR / f"{key}.jpg"))
        moved.append(n)
    print(f"In use now: {sorted(moved) or 'none'} | left in pending (paint again): {sorted(kept) or 'none'}")
    if kept:
        print(f"To repaint them: action = paint, numbers = {','.join(map(str, sorted(kept)))}")
    sheet()
    (SET_DIR / "sets.json").write_text(json.dumps({k: approved(k) for _, k, _, _ in SETS}, indent=1))


WEAK = {"old", "ancient", "kingdom", "village", "home", "inside", "path"}  # words in almost every place: weak hints
EXTRA = {"village_road": "village street lane fence", "tank_bund": "pond", "old_hut": "hut cottage",
         "royal_hall": "palace"}  # more words for a set, without repainting it


def _ranked(place, old_times):
    """Every set whose words match a place, best first (ties: the earlier set)."""
    words = set(re.findall(r"[a-z]+", (place or "").lower()))
    out = []
    for _, key, _, kw in SETS:
        if old_times and key in OLD_TIMES_SKIP:
            continue
        hit = sum(0.3 if w in WEAK else 1.0 for w in words & (set(kw.split()) | set(EXTRA.get(key, "").split())))
        if hit > 0:
            out.append((hit, key))
    return sorted(out, key=lambda x: -x[0])


def match(place, old_times=False):
    """The approved set whose words best match a story's place, or None. Folk tales (old_times) never get the
    modern sets (a house with photo frames, a classroom, a railway, a tea estate). Words that are in almost every
    place ("old Sri Lankan kingdom village ...") count little, so "kingdom village road" is the road, not the
    palace; "village" alone leans to the village road. A set that is not painted yet gives its FALLBACK set."""
    for _, key in _ranked(place, old_times):
        for k in (key, FALLBACK.get(key)):
            if k and approved(k):
                return SET_DIR / f"{k}.jpg"
    return None


def kit_place(place, old_times=False):
    """The set a place's words point to (its key), whether or not its picture is approved yet; None = no set."""
    r = _ranked(place, old_times)
    return r[0][1] if r and r[0][0] >= 1 else None


def pull_side(place, old_times=False):
    """Which way a rope goes in this place (-1 left, 1 right), or None when the set in use has nothing to pull on."""
    p = match(place, old_times)
    return PULL_SIDE.get(p.stem) if p else None


def pull_at(place, old_times=False):
    """The spot in the set in use where a rope ends, as (share of width, share of height), or None."""
    p = match(place, old_times)
    return PULL_AT.get(p.stem) if p else None


def stage_shift(place, old_times=False):
    """How far the people stand away from the thing they pull on, as a signed share of the frame's width."""
    p = match(place, old_times)
    if not p or p.stem not in PULL_SIDE:
        return 0.0
    return -PULL_SIDE[p.stem] * STAGE_SHIFT.get(p.stem, 0.0)


def open_set(path):
    """The painted picture of a set, ready to use (a painted frame around it cut off)."""
    img = Image.open(path).convert("RGB")
    cut = TRIM.get(Path(path).stem, 0)
    if cut:
        w, h = img.size
        img = img.crop((int(w * cut), int(h * cut), int(w * (1 - cut)), int(h * (1 - cut))))
    return img


if __name__ == "__main__":
    action = (sys.argv[1] if len(sys.argv) > 1 else "paint").lower()
    arg = sys.argv[2] if len(sys.argv) > 2 else ""
    {"paint": paint, "approve": approve}.get(action, lambda a: sys.exit(f"Unknown action: {action}"))(arg)
