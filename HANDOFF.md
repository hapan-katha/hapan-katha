# Cartoon Bot – Project Handoff (for a new Claude chat)

> **To Claude:** You are continuing an existing project. Read this whole file first.
> The user is in **Sri Lanka**, is **not a developer**, and prefers replies in **Sinhala** (technical terms can stay in English).
> They get lost easily: give **one small step at a time**, say exactly which button to click, and ask for a screenshot after each step.
> Never ask them to paste secrets (tokens/keys) into the chat. The latest code files are attached with this handoff.

---

## 1. What the project is

A **fully automated** system that writes, animates, voices and publishes funny cartoon Reels to a Facebook Page, **3 times a day, at zero cost**, with no human involvement.

- **Facebook Page:** "Toon Twist" — Page ID `1408738938997845` — bio: "Funny animated history, every day 📜😂"
- **Audience target:** USA, UK, Canada, Australia (higher ad rates). Content in natural American English.
- **Niches:** relatable everyday comedy (2 per day) + funny true history (1 per day). Early data: a comedy Reel got ~100x more viewers than history ones.
- **Style:** round-headed stick-figure cartoon (inspired by popular cartoon story channels, but original characters), narrator + character lines, word-by-word captions.

## 2. Accounts and where things live (no secret values here)

| Thing | Details |
|---|---|
| GitHub repo | `charithabuddhika/cartoon-bot` (**private**). Files: `cartoon_bot.py`, `requirements.txt`, `.github/workflows/cartoon-bot.yml`, plus auto-saved `backgrounds/` and `history.json` |
| GitHub Secrets | `GEMINI_API_KEY`, `FB_PAGE_ID`, `FB_PAGE_TOKEN` (never-expiring Page token), `CF_ACCOUNT_ID`, `CF_API_TOKEN` (optional, unused so far: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) |
| GitHub Variables (optional) | `LANGUAGE`, `DRY_RUN`, `GEMINI_MODEL`, `GRAPH_VERSION`, `FORMAT`, `MIN_FUNNY_SCORE`, `MUSIC_VOLUME` — none required |
| Meta App | "Toon Twist Studio", App ID `1620346932651931`, use case "Manage everything on your Page", **Published/Live**, connected to the user's **verified** Business portfolio ("Withana Gamage Charitha Buddhika"). Permissions: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `business_management` |
| Privacy policy | Published Google Doc (used as Privacy Policy URL and Data deletion URL) |
| Cloudflare | Existing account, Account ID `defecef6fa4602b6c8c4003c6c2db776`, API token from the "Workers AI" template (no expiry) |
| Gemini | Free API key from aistudio.google.com |
| cron-job.org | Job "Cartoon Bot", timezone Asia/Colombo, crontab `35 0,6,14 * * *` (12:35 AM / 6:35 AM / 2:35 PM Sri Lanka = UK / US / Australia evenings). POST to `https://api.github.com/repos/charithabuddhika/cartoon-bot/actions/workflows/cartoon-bot.yml/dispatches` with headers `Accept: application/vnd.github+json`, `Authorization: Bearer <fine-grained PAT, Actions read/write on this repo only>`, `X-GitHub-Api-Version: 2022-11-28`, `Content-Type: application/json` and body `{"ref":"main","inputs":{"scheduled":"true"}}`. Test run returns **204**. |
| Brand images | Mascot = helmet + glasses "historian" holding a scroll. Profile picture (orange) and app icon (blue, gold helmet) were made in code |

## 3. How one run works (`cartoon_bot.py`, ~2,900 lines, Python)

1. **Format + theme:** UTC hour 7–12 → history, otherwise → relatable comedy. Topic pools `HISTORY_TOPICS` (55) and `RELATABLE_TOPICS` (~45). `current_holiday()` detects Halloween, Thanksgiving, Black Friday, Christmas, New Year, Valentine's, St Patrick's, April Fools', Mother's/Father's Day, 4th of July, back-to-school; 70% of videos use the holiday while it is near.
2. **Story engine 2.0** (Gemini, free tier; `gemini_models()` auto-picks working models and skips busy/404 ones):
   - `find_idea()` brainstorms 10 ideas (question/answer/twist/visual + share & surprise scores) → a "head of content" prompt picks the best.
   - `write_story()` writes JSON with structure Hook → Setup → Escalation → Reveal → Twist; fields: title, **hook** (big on-screen title), **highlights** (yellow caption words), caption ending with a comment-question, hashtags, cast (gender, colours, hat, hair, mustache, glasses, **build**, **prop**), scenes (place, characters, beats with speaker/text/shot/focus/emotion/action/**event**/**pause**/optional prop). Max 10 words per beat, 30–45 s.
   - `review_story()` scores funniness + safety + **facts_ok** (fact checker). `revise_story()` punch-ups weak drafts with the editor's note. Up to 6 tries; falls back to best draft scoring ≥ 6.
   - `history.json` memory + `too_similar()` prevent repeats; last 40 stories are shown to the writer.
3. **Voices:** `edge-tts` (Microsoft, best) → fallback `gTTS` (Google accents + pitch shifts) → fallback `espeak-ng`. Word timings for captions. Punchline read slower; 0.45 s pause before punchline/`pause` beats.
4. **Backgrounds:** `cloudflare_background()` (Workers AI FLUX.2 klein 4b → flux-2-dev → flux-1-schnell → SDXL lightning) → Gemini image (free tier has 0 quota) → Pollinations (now returns 402) → built-in procedural. Saved to `backgrounds/` and reused after 3 per place.
5. **Animation (Cairo, 1080×1920, 30 fps):** 8 shot types (far, wide, medium, closeup, extreme_closeup, low_angle, over_shoulder with blurred foreground, dutch), parallax, ease-in-out push-ins, whip pans, IK elbows/knees (`ik()`), 5 builds, 11 actions (walk, run, jump, fall, point, shrug, facepalm, tremble, dizzy, celebrate, idle), 11 hats, **21 props** (`PROPS`), **16 visual gags** (`EVENTS`: anvil_drop, explosion, lightning, bullet, arrows, crowd, chicken, money_rain, confetti, question_marks, lightbulb, brawl_cloud, zzz, hearts, spotlight, rain) with camera shake, cel shading + rim light + scene colour tint, vignette, grain, squash & stretch, big animated hook title (first 2.6 s), word captions with yellow keywords, loop ending (no fade to black).
6. **Sound:** all generated in code (no copyright): ducked cartoon music score (`make_music`), SFX per action/gag, ba-dum-tss on the punchline.
7. **Publish:** Facebook Graph API `video_reels` (start → upload → finish), API version default `v27.0`.

## 4. Workflow (`.github/workflows/cartoon-bot.yml`)

- Triggers: GitHub `schedule` (main 01:05/09:05/19:05 UTC + backups at :52 — GitHub's schedule has **never fired** in this repo, cron-job.org is the real trigger) and `workflow_dispatch` with input `scheduled`.
- **Gate step** "Skip if this slot already has a post": for schedule runs or `scheduled=true`, skips if the last `history.json` post was < 150 min ago (prevents duplicates). Manual "Run workflow" always posts.
- Checkout uses `ref: default branch` so the gate reads the newest `history.json`.
- Installs `ffmpeg libcairo2-dev pkg-config fonts-dejavu-core espeak-ng` (man-db trigger disabled for speed), then `pip install -r requirements.txt`.
- After the run it commits `backgrounds/` and `history.json` back to the repo, and uploads the video as an artifact (7 days).
- Uses `actions/checkout@v6`, `actions/setup-python@v6`, `actions/upload-artifact@v6` (Node 24).
- `requirements.txt`: requests, numpy, pillow, edge-tts>=7.0, pycairo, gTTS.

## 5. Lessons learned (avoid repeating these problems)

- **Wrong file uploaded:** browsers save new downloads as `cartoon_bot (1).py`. Always ask the user to delete old downloads and verify with Ctrl+F for a marker string (e.g. `def find_idea`, `current_holiday`, `EVENTS = {`) both in Notepad and on GitHub after committing.
- "Re-run jobs" in GitHub re-uses the **old commit** — always use **Run workflow** after updating code.
- Meta App in Development mode = posts visible only to the admin. Fixed by connecting the app to the verified Business portfolio and publishing (Live).
- Meta "Testing" page needed 1 API call per permission (done via Graph API Explorer).
- cron-job.org: 401 = missing `Bearer ` prefix; 422 = workflow file on GitHub didn't have the `scheduled` input yet.
- GitHub API version `2022-11-28` is deprecated and sunsets **March 2028** — update the header before then.
- Free-tier limits: GitHub private repo = 2,000 min/month (one page at 3/day uses ~1,100); Gemini free models are often busy (503) — the code rotates models; Cloudflare = 10,000 neurons/day.

## 6. Results so far

- Comedy Reel "Tag that friend who always gets…": 240 views, 116 viewers, 51 three-second views, 11 s average watch.
- History Reels so far got very little reach. Hook rate (3-second views ÷ viewers) was ~44% before the "viral pack" — re-check after a week.
- The newest code (hook title, close-up opening, yellow keywords, gags, props, 36 s length) is confirmed live and working.

## 7. NEXT STEP (where we stopped)

The user wants a **second Facebook Page in a different niche**, run by the same system. Two decisions were asked and are still unanswered:

1. **Niche for Page #2:** options offered — 🔬 science / "What if?", 🐾 surprising animal facts, 💼 office comedy, 💰 money basics (not financial advice). User may suggest their own.
2. **GitHub limit:** make the repo **public** (unlimited free Actions minutes; secrets stay hidden; code and `history.json` become visible) **or** keep private and post **2 per day per page**.

Planned approach: refactor into a **multi-channel** system — one settings file per Page (niche prompts, topics, style, voice, schedule, hashtags), separate history/backgrounds per channel, one workflow with a `channel` input, one cron-job.org job per Page, one Page token secret per Page (same Meta App works for all the user's Pages; get the new Page's token via Graph API Explorer → long-lived user token → `me/accounts`).

Safety advice already given: every Page must be genuinely different (niche, characters, style); never post the same video to several Pages; no artificial cross-promotion; grow slowly (2–3 Pages first) to avoid Facebook "inauthentic network" restrictions.

**Later ideas discussed:** cross-post to YouTube Shorts / Instagram Reels, a "self-learning" loop that reads video insights and favours winning topics, a recurring mascot "Professor Toon", reviewing the Reels retention graph.

## 8. Update (25 Nov 2026)

The code on GitHub had been extended in another session: an **"emotional" silent-story format** (`FORMAT=emotional`, recurring `FAMILY` characters, piano score, on-screen `top_text`/`turn_text`), new actions `hug`/`arrive`, emotion `crying`, props umbrella/cake/gift/flowers/letter, scene weather, and an **engagement-bait filter** (`is_bait`/`strip_bait`). The file is now ~3,650 lines. On top of that version these were added:

- **Hook title never cuts words** (it shrinks to fit 3 lines). Before, "Turkey disaster created TV dinners" showed as "...CREATED TV".
- **AI cutaway pictures** (`insert` field on 2–3 beats, `insert_image()` via Cloudflare at 768×1344): a full-screen illustration that shows what the narrator talks about, with a slow push-in.
- **`make_distinct()`**: characters in one video get clearly different colours and body shapes.
- **No rain indoors**: the `rain` gag is dropped when the place is a room, office, factory, etc. (`INDOOR`).

## 9. Update (27 Nov 2026): ideas brought over from Tiny Heart Tales (Page #2)

Page #2 ("Tiny Heart Tales") is built as a style plug-in, `heart_style.py`, that swaps its own look into the shared engine (`heart_style.install(cb)` / `install_talking(cb)`), plus `rml_character.py` (a Cairo renderer for Rive-text RML rigs with bones and a state machine) and `make_family.py` (builds the family rigs from `characters/sam.rml`). Its LOOK (movie-style faces, skin tones, family, text card, soft 3D shading, piano, clean cuts, Max the dog) must stay on Page #2 so the two Pages never look alike (Facebook "inauthentic network" risk).

Brought into Toon Twist, all inside functions that `heart_style` replaces or bypasses (tested: Page #2 still installs and draws in its own style):

- **Director review on a storyboard** (`storyboard()`, `EVENT_LOOK`, `ACTION_LOOK`): the reviewer also scores **clarity** of exactly what will be on screen; the score is min(funny, clarity); problems go into the punch-up note ("FIX: ..."). The writer gives 3 `hook_options` and the editor picks the best hook.
- **AI viewer check after rendering** (`viewer_check()`, `gemini_vision()`, lite models first): one frame per line + the words; clarity < 6 → one new story and render (max 2 renders per run); best posted if clarity ≥ 5, else the slot is skipped. Not run for silent stories.
- **Length:** `MAX_LEN` 46 s; a draft up to 30% longer is re-voiced faster (`_VOICE_BOOST`) instead of rewritten.
- **Natural talking gestures** (`gesture_hands()`, `TALK_GESTURES`): explain / offer / beat / both-up, changing every ~0.85 s, smoothly blended per character (no snapping).
- **Sitting:** actions `sit` and `sit_desk` with a flat Toon Twist chair and desk (`draw_chair`, `draw_desk`, `seat_height`), hands on knees or on the desk; camera follows the lower head (only when Toon Twist's own `draw_character` is active).
- **Mouth shapes** while talking ("ah", "ee", "oo", tongue on wide vowels).
- `validate()` now adds any speaker/focus missing from a scene's characters.

Possible next step: a Toon Twist RML rig (bones + state machine) for `rml_character.py`, designed in Toon Twist's round-head style (not built from `sam.rml`, which would copy Page #2's look).

## 10. Update (28 Nov 2026): Toon Twist skeleton rig (built)

The user shared Page #2's rigs (`sam.rml`, `dad.rml`, `mom.rml`, `lily.rml`, `grandma.rml`, `grandpa.rml`: identical to what `make_family.py` builds). They were used only as a reference for the rig FORMAT; no art from them was copied.

- **New file `toon_rig.py`** (~860 lines): generates a Toon Twist rig in RML for each character's look (build, shirt/jacket/pants colours, hair, mustache, glasses), cached in the temp folder (cache key includes a hash of the file, so edits rebuild rigs). Same look as the classic drawing (round white head, stick limbs, white gloves, belt and buckle; hats and props still drawn by the engine's `draw_hat`/`draw_prop` on the rig's head/hand positions).
- Rig contents: bones for arms (72+72) and legs (2-bone IK baked into every pose), locomotion states Stand/Walk/Run/Sit/Air, 17 gesture states (Rest, Explain, Offer, Beat, Explain2, Both Up, Point, Shrug, Celebrate, Facepalm, Hug, Rest Seated, Desk, Jump Arms, Flail, Run Arms, Sprawl), 8 emotion states (the classic faces, blended 0.18 s), 9 visemes with tongue/teeth, talking head bob, glove hand shapes (relaxed, fist, point, mitten, flat), a front copy of the forward arm for the facepalm (drawn over the hat too), cel shading and rim light that follow the scene's light.
- **Inputs:** `talking`, `viseme`, `emotion`, `gesture`, `loco`. The driver `toon_rig.draw()` has the same arguments as `draw_character` and maps actions to states; body rotation, jumps, squash, shadows, dust, speed lines, stars and shake stay in Python like before.
- **`cartoon_bot.py`:** the classic drawing is now `draw_classic_character()`; `draw_character()` uses the rig when `toon_rig.py` and `rml_character.py` are in the repo and `TOON_RIG` is not "off". Missing files or any rig error → classic drawing automatically (logged once: "Characters: skeleton rig (toon_rig.py)" / "classic drawing (...)" / "Skeleton rig failed ..."). Page #2 is untouched (heart_style replaces `draw_character`).
- Render cost: about +10% time vs classic (52.7 s vs 47.3 s for an 11.8 s test video).
- Repo files needed for Toon Twist: `cartoon_bot.py`, `toon_rig.py`, `rml_character.py` (the same renderer Page #2 uses). To go back to the classic drawing: delete `toon_rig.py` from the repo.
- Preview: `sample/rig-before-after.png` and `sample/rig-before-after.mp4` (silent side-by-side).

## 11. Update (28 Nov 2026): the "big channel recipe" (from github.com/mromidev/claude-animated-shorts)

That repo is a Claude Code skill (Remotion + three.js, run by hand on a PC with a GPU) that measured 20 shorts of the same kind of channel as our reference. Not usable for a free, automatic pipeline, but its measured rules were ported into `cartoon_bot.py`. Everything below runs only when `toon_twist()` is true (Toon Twist's own `draw_character` is active), so Page #2 is unchanged (tested).

1. **Sound:** voice +20 % (last line +8 %, never above +35 % with the length boost); the quiet start/end of every voice clip is trimmed (`trim_silence`); gaps 0.06 s between lines, 0.18 s between scenes, 0.35 s comic pause, 0.6 s tail; log line "Pace: X words/s" (target ~3.7). `master_loudness()`: compressor + two-pass loudnorm to **-14 LUFS**, true peak -1.5 dB (log "Sound mastered to -14 LUFS").
2. **Script formula** in the writer prompt (`formula`): paradox hook stated as a fact (beat 1 up to 14 words) → setting with a named everyman → 3-5 escalation beats with doubters and one exaggeration joke → "Wait, ...?" mystery → **"You see,"** pivot with an everyday analogy (history; optional for comedy) → short ironic payoff ending on the last word.
3. **Camera** (`plan_transitions`, `emphasis`, `smootherstep`): small reframes in the same place GLIDE (≤0.7 s, smootherstep), big ones cut (whip on every other cut), new places cross-fade 7 frames; every hold pushes in 0.16 %/frame, punch beats 0.6 %/frame for 35 frames plus a ~3.4° roll; impact kicks that flip side every frame for 7 frames (explosion, anvil, lightning, falls); a 4-frame white flash after the hook. Log "Camera: N glides, N cuts, ...".
4. **Backgrounds:** new prompt `toon3d_prompt()` = stylized 3D toon world with hand-painted textures, thin black ink outlines, warm sun + violet-blue shadows, haze. Saved in `backgrounds/toon3d/` (a fresh library; the old 2D ones stay as a fallback). Cutaway pictures use the same style.
5. **Light follows the story:** scenes have `"light": day|golden|night` (beats may override, e.g. night-blue for the "You see," explanation). Golden/night backgrounds are painted in that light (`LIGHT_WORDS`, own cache key `<place>_golden`); `grade_light()` applies colour curves (`GRADE_LUTS`) at full strength when a beat's light differs from its scene, lightly otherwise, blended over 0.5 s.
6. **QA before publishing** (`video_qa`): blackdetect + freezedetect + EBU R128 loudness; a black (>0.4 s) or frozen (≥1.5 s) picture counts as a failed take (score ≤4, so it is remade when a second render is allowed). Log "QA: ... -> all good".

Not tested here (no internet from this workspace): real edge-tts pacing and the new Cloudflare 3D-style backgrounds. Check the first videos' logs and look.

## 12. Update (28 Nov 2026): staging like the big channels (measured shot sizes)

Side-by-side of our published frames vs the reference showed the main gap: our characters were always big at the bottom of the frame in front of a heavily blurred backdrop; theirs stand INSIDE the place (feet in the mid-ground) and the place stays sharp and tells the story. Ported the measured numbers from `references/reports/depth.md` (shot mix CU 3 %, MS 27 %, FS 28 %, WS 12 %, EWS 8 %, inserts 22 %; head-top 0.28/0.35/0.38/0.50; DOF mostly off; dutch 2 %). Toon Twist only (`toon_twist()`), Page #2 unchanged (tested).

- **World:** floor line `STAGE_FEET` = 0.63 H, character scale `STAGE_SCALE` = 0.38 (13 % of the frame tall at zoom 1); people stand closer together (2: 0.41/0.59 W, 3: 0.33/0.5/0.67 W); walking distances scale with size; arrivals enter from just outside the frame and the camera widens while someone walks in.
- **Shots** (`stage_shot`, `STAGE_ZOOM`): far 1.0, wide 1.45 (feet at 70 %), new **full** 2.7 (feet at 78 %, auto two-shot of the focus and the nearest person), dutch 3.0 (±0.07 rad, max once per video), low_angle 4.2, medium 6.0 (head top 32 %), over_shoulder 5.5, closeup 8.5, extreme_closeup 13.
- **Long lens:** the background zooms only `z ** 0.3` (and follows the camera at 0.5/0.35), clamped to stay covered, so it stays sharp; blur per shot `BLUR_STAGE` (0 for far/wide, 0.8 full, 2.2 medium, 3 closeup).
- **Scene light on characters:** `scene_light()` now gives `key` (brightest 5 %) and `shade` (darkest third mixed with violet-blue); a lit-to-shade gradient is laid over the character layer.
- **Writer:** new shot mix and descriptions, `full` shot, 3-4 inserts (cap 4), vivid places with 2-3 story props at the sides and one strong light source, mood variety between videos, dutch at most once (validate turns extra ones into `full`).
- Glides allowed up to a 2.0x zoom change (full → medium becomes a push-in).
- Preview: `sample/staging-before-after.png` (test background = one of our own painted ship decks with the old characters removed, so a smudge shows where they stood).
- Possible next step (not done, the user decides): character redesign toward the reference proportions (bean head, slimmer body, ink-dot hands, outfit details) on the rig.

## 13. Update (28 Nov 2026): fixes after the first video of the new build ("Cops invented Black Friday?!")

The video confirmed the new build works (-14.1 LUFS, LRA 2.9; staging, 3 cutaways, night-blue explanation). Problems seen and fixed (Toon Twist only, Page #2 unchanged and re-tested):
- **Foggy, blurred AI backgrounds:** the 3D prompt's "soft blue haze and gentle blur in the far distance" made FLUX paint fog and bokeh everywhere, so the street looked out of focus even in far shots and everything turned blue. New `toon3d_prompt`: crisp ink outlines, bright saturated colours, strong contrast, "everything in sharp focus: no fog, no mist, no haze, no depth-of-field blur, no bokeh", clear floor with perspective. Day scenes add "in bright clear daylight". New folder `backgrounds/toon3d_v2/` (`BG_STYLE`) so the foggy v1 set (`backgrounds/toon3d/`) is no longer used (it can be deleted from the repo).
- **Less blur on top:** `BLUR_STAGE` far/wide/full 0, medium 1.2, closeup 2.0.
- **A long line on a tiny-character shot:** far and wide shots now push in faster (0.35 % / 0.25 % a frame, up to 1.6x / 1.45x) so they become a wider "full" view while the line runs; closeup push capped at 1.12x (the shocked closeup had pushed into a giant face).
- **Shot variety enforced** (`vary_shots`): no two far/wide in a row, far max 2 (and only for lines of ≤9 words), closeups max 2, extreme closeup max 1, never the same shot 3 times in a row.
- **Readable clothes** (`readable_colors`): near-black or navy outfits are lifted (hue kept), and the shirt must differ from the trousers (the all-navy officer disappeared into the blue night).
- **Writer:** most scenes bright day or golden; night only when the story really happens at night (never every scene) plus the single "You see," beat; bright clothes that stand out from the place.

## 14. Update (28 Nov 2026): low views, diagnosis and fixes

Content library (Nov 25-28, 11 reels): every reel stops at ~200 impressions (Facebook's first test audience), average watch time 3-10 s on 35-55 s videos, 3-second views 28-57 % of impressions, engagement 0-2, distribution -0.5x to +0.5x. The two reels whose cover showed an empty blurry background had the worst numbers (3 s and 5 s average, 28 % and 35 % hold). Conclusion: viewers leave in the first ~7 s, so Facebook stops pushing. Fixes (Toon Twist only):
- `MAX_LEN` 46 → **30 s**; writer targets 8-11 beats / 70-90 words (history) and 7-10 beats / 60-80 words (comedy), 20-30 s; SETTING 1 beat, ESCALATION 3-4.
- **No slow start** rule in the writer prompt: conflict by beat 2-3, never a "Meet X." beat, beat 1 or 2 opens a question only the ending answers.
- **First frame = cover:** beat 1 never has a cutaway picture, never walks in/runs/falls, and is a closeup, medium or low_angle.
- **Custom cover:** `set_cover()` posts the hook frame (0.55 s: big face + hook title) to `POST /{video-id}/thumbnails` (`is_preferred=true`), 4 tries 20 s apart; never fails the run.
- **History keeps `video_id`.** `recent_results()` reads `/{video-id}/video_insights` (`post_video_avg_time_watched`, `fb_reels_total_plays`, `post_impressions_unique`) for the last 12 reels and the idea judge sees them ranked ("prefer ideas and openings like the best ones"). It needs the `read_insights` permission on the Page token; without it the bot logs "Results not readable yet" once and carries on.
- Optional next steps discussed: add `read_insights` to the token (turns on the learning loop); cross-post to YouTube Shorts for more reach and data.

## 15. Update (28 Nov 2026): caption spacing fix

The video "First Black Friday had zero discounts" (26.9 s, -14.1 LUFS, crisp golden-hour 3D backgrounds, staged characters, gold cutaways) showed captions with no visible space ("Twogreedy", "richguys") and a tight hook title: the thick outline (11 px captions, 16 px hook) swallowed the font's narrow space. Fix (all Pages, it is a pure bug fix): `word_gap(font, stroke)` = space width + 2 × outline; `Captions.surface` places words with that gap; `Captions.hook` now wraps with `wrap_spaced()` and draws each line word by word, centred. Preview: `sample/caption-spacing-fix.png`.

## 16. Update (28 Nov 2026): A + B from five 10M+ videos (the "secret" format, the picture is the hook)

The user sent five reference videos with more than 10 million views each (Random Numbers, Mine Salting, Target Fixation, Railroad Gaps, Second Draw). They share one formula: the hidden, real reason behind something that looks crazy, told as a tiny story in an Old West world. The hook is a strange act on frame 0 with no title text. Then come a skeptic, an escalation in threes, "So how...?", "Well, it's called / You see," + an everyday analogy, and an ironic payoff. They use exact numbers, one exaggeration joke, last 47-65 s, and change the picture every 0.6-1.0 s. Patch `patch_v6.py` (applies after v5). Toon Twist only (`toon_twist()`); Page #2 unchanged.

**A. New "secret" format**
- `FORMAT` accepts `secret`; `SECRET_MAX_LEN = 45` s (other formats stay at `MAX_LEN` 30); `SECRET_TOPICS` (Old West cons, gunfights, mining, railroads, banks, casinos, magicians, crowds, design and more).
- Schedule (auto): **2 secret : 1 comedy a day**. The 01:05 and 19:05 UTC runs make secret stories; the 09:05 UTC run (07-13 UTC) makes relatable comedy. Holiday themes 20 % of runs (70 % only for emotional), with a secret-style holiday theme.
- `find_idea`: secret branch. The prompt cites the five hits as style only ("do NOT reuse"). Ideas carry an `analogy`. The judge rejects ideas whose fact or mechanism it is not sure is true (history and secret).
- `write_story` secret brief: a real mechanism, an Old West / 1800s world by default, nicknames, present tense or "Imagine you're...", exact numbers, short attitude lines, one exaggeration joke; 11-15 beats, 110-140 words, 35-45 s.
- Secret 7-step formula:
  1. Hook act stated as fact on beat 1, with an action and a prop, and a beat-1 close-up insert of the key object.
  2. Stakes.
  3. Skeptic.
  4. Escalation in threes.
  5. The question.
  6. The reason ("Well, it's called" / "You see," + the analogy, or shown by events).
  7. Ironic payoff, ending on the last word.
- Music 104 bpm for secret and history.

**B. The picture hooks, the words go on the cover**
- No on-screen hook title in Toon Twist videos (the gag-delay check is gated too). In the writer prompt, "hook" is now the cover text, and beat 1's picture must SHOW the act.
- Beat 1: the character does the act on frame 0 (shot full / closeup / medium / low_angle). Its insert is kept and cuts in at `insert_from = 0.45` of the line.
- `make_cover(video_path, hook, at=0.55)`: the opening frame + a dark top gradient + the hook words (`Captions.hook`) at 9 % from the top → PNG. `set_cover(video_id, video_path, at=0.55, hook=...)` uploads it as image/png. Log: "Cover set: the opening frame with the hook words".
- Preview: `sample/secret-hook-and-cover.png` (frames at 0.0 / 0.6 / 1.2 / 1.9 / 2.6 s from an offline test, then the cover). The insert picture there is a test placeholder because Cloudflare is not reachable from this workspace.

**What to check in the first runs:** "Idea chosen" with a secret-style idea; the story's format is secret on the 01:05 / 19:05 UTC runs; no hook title in the video; "Cover set: the opening frame with the hook words".

**Next phases (not done, the user decides):**
- C: picture change every ~1 s (sub-shots on key words, 8-12 inserts, reaction shots).
- D: more expressive voice (Gemini TTS / Kokoro) and real music (Meta Sound Collection).
- E: grow length toward 50-60 s if retention holds.

## 17. Update (28 Nov 2026): character light polish (same look, cleaner) + hands with fingers + shoes

The user asked for more attractive characters but rejected new styles: the look must stay the same Toon Twist character (round white head, stick limbs, belt), only cleaner, "not sweeter" (no blush, no bigger eyes). Patch `patch_rig2.py` changes `toon_rig.py` only (`RIG_VERSION = "2"`); `cartoon_bot.py` is untouched, Page #2 does not use this file.

- **Hands** (`_glove`, `_capsule`): palm + thumb + three fingers, merged into one outlined white shape (all fills sit on top of all ink shapes). Shapes: Relaxed, Open, Point, Fist; a folded thumb lies over the front for Point and Fist. Facepalm's "Flat" hand is unchanged. Constants `HAND`, `HAND_X`, `FINGER`, `HAND_LINE`.
- **Shoes** (`_shoe`): dark shoe with a white sole, laces and a shine; brown **cowboy boots** with a heel when the look's hat is `cowboy`. The ground is at foot y = 14, as before.
- **Limbs** (`_stick`): thin ink outline. Draw order inside each limb is upper fill, then the lower bone (hand/shoe, lower fill, lower outline), then upper outline, so no ink line crosses the elbow or knee.
- **Face:** a white shine in the open and shocked eyes; the neutral mouth is a soft small smile instead of a flat line.
- **Head and body:** a lighter highlight arc on the hair cap; rounder body corners (radius 60); the belt now ends at the body's sides (`belt_w`).
- Not done (would need new gestures in the state machine and writer prompt): thumbs-up and a visible "holding" grip; bare feet.
- Previews: `sample/rig-polish-before-after.png` (six poses, old vs new, real rig), `sample/rig-polish-hands-closeup.png`, `sample/rig-polish-test.mp4` (offline test story; the cutaway picture is a placeholder).
- Earlier concept sheets the user saw: `sample/character-looks-preview.png` (rejected: different styles), `sample/character-polish-preview.png` (chose 1, light polish), `sample/character-hands-feet-preview.png`.

## 18. Update (29 Nov 2026): polish reverted; black hands with fingers (final choice)

The user asked to revert section 17's light polish ("revert to previous version") and to add fingers "with black". From three options rendered on the real rig (`sample/hands-finger-options.png`) the user chose **B: an all-black hand with fingers**. `toon_rig.py` is now the original rig plus `patch_rig3.py` with `HAND_STYLE = "black"` (`RIG_VERSION = "3"`). Nothing else on the character changed (no shoes, no limb outlines, flat neutral mouth, no eye shine). `cartoon_bot.py` is untouched.
- `_fingers()` builds each hand: palm ellipse + thumb + three finger capsules, all filled with the ink colour. Shapes: Relaxed, Open, Point (one long finger, two curled), Fist (three knuckles). The facepalm "Flat" hand is black too.
- `HAND_STYLE` also supports `"lines"` (old round white hand + black line fingers) and `"white"` (white glove with outlined fingers), kept for a quick switch.
- Previews: `sample/black-hands.png`, `sample/black-hands-test.mp4`.
- **Holding fix (29 Nov):** when a character held a prop, `_draw` still painted the old plain white ball over the grip, so the palm never changed. With `HAND_STYLE = "black"` it now draws a black hand closed around the grip (palm, three knuckles, thumb, thin creases), turned along the forearm. Preview: `sample/black-hands-holding.png`.

## 19. Update (29 Nov 2026): role costumes, chosen automatically from the story

The user wanted a character's dress to follow their role in the story (a policeman gets a police uniform and cap), decided automatically. Patches: `patch_v7.py` (cartoon_bot.py, after v6) and `patch_rig4.py` (toon_rig.py, after rig3; `RIG_VERSION = "4"`). Toon Twist only; Page #2 unchanged (`role_hint()` returns "" and `apply_role` is not called there).

- **Writer:** each cast member may carry `"role"`: police, sheriff, doctor, chef, king, knight, business, farmer, robber, pirate, firefighter, judge or none (`role_hint()` in the look-fields part of the prompt; `"role": "none"` in the JSON example).
- **`ROLES`** maps a role to its uniform colours and hat; **`ROLE_ALIASES`** maps what the writer may say instead (cop, policeman, officer, queen, soldier, cook, nurse, banker, boss, thief, fireman, marshal...). `apply_role(look)` runs in `validate` after `readable_colors`, so the uniform wins over the writer's colours; unknown roles are dropped. Robber and pirate lose glasses (mask / eye patch).
- **New hats** in `draw_hat` (set only by roles, not in the `HATS` list given to the writer): `police` (peaked cap, visor, gold badge) and `straw` (farmer).
- **Rig details** (`_costume(role, S, shirt)` in toon_rig.py, clipped to a new "Torso Clip" shape; `role` is part of the rig cache key):
  - police: shield badge, buttons, epaulettes, pocket
  - sheriff: vest, star, red bandana
  - doctor: stethoscope, red-cross pocket on the white coat
  - chef: double buttons, red neckerchief
  - king: ermine collar, gold chain and medallion
  - knight: breastplate with a red cross, rivets
  - business: red tie, lapels, pocket square
  - farmer: blue overalls with straps
  - robber: black stripes, eye mask
  - pirate: red stripes, sash, eye patch
  - firefighter: reflective bands
  - judge: white collar tabs
- To add a role: one entry in `ROLES` (+ aliases), one `elif` in `_costume`, and a hat branch in `draw_hat` if it needs a new hat.
- Previews: `sample/role-costumes.png` (all 12 on the real rig), `sample/role-costumes-test.mp4` (sheriff + policeman, offline test).

## 20. Page #3 plan (Sinhala page): BUILT on 29 Nov - 1 Dec 2026, see section 21

The user wants a new Facebook Page in Sinhala using this engine, started in a new chat. Nothing is built yet. Plan agreed so far:
- **Same engine and files** (`cartoon_bot.py`, `toon_rig.py`, `rml_character.py`): the Toon Twist character (round white head, stick limbs, black hands with fingers, role costumes), camera, sound and QA stay. Add the Sinhala page the way Page #2 was added: its own workflow file, its own Page token secret, its own history and schedule. Toon Twist and Tiny Heart Tales must not change.
- **What has to change for Sinhala:**
  - Story: Gemini writes the story, caption and hashtags in Sinhala (a language switch, e.g. an env var such as `PAGE_LANG=si`).
  - Voice: edge-tts has two Sinhala voices, `si-LK-SameeraNeural` (male) and `si-LK-ThiliniNeural` (female); separate characters by pitch. gTTS supports `si` as the fallback. Real voice quality cannot be heard from the sandbox; the user must judge the first video.
  - Captions: Poppins has no Sinhala letters. Use a free Sinhala font (e.g. Noto Sans Sinhala, bold) and make sure Pillow shapes Sinhala correctly (conjuncts and vowel signs need libraqm / FriBiDi; check on GitHub Actions, add an apt package if needed). Check `word_gap`, `wrap_spaced`, the keyword highlight and the hook/cover text with Sinhala words. Test this offline first and show a picture.
  - Speech rate / length limits (`VOICE_RATE`, words per beat, `MAX_LEN`) were tuned for English; re-measure for Sinhala.
  - Topics: not Old West. Ideas discussed: village life, folk tales (Andare, Mahadenamutta), Sri Lankan history, everyday relatable comedy. Possible extra role costumes: farmer, monk, king, trader, teacher.
- **Open questions for the user:** the Page name; which content type; posting times; whether Sinhala content is eligible for Facebook monetization (not verified: check Meta's current list).
- **User-side steps (as for Page #2):** create the Page; put its Page token into GitHub Secrets under a new name (never in chat); upload the new workflow file; add the schedule on cron-job.org.


## 21. Update (29 Nov - 1 Dec 2026): Page #3 "හපන් කතා" (Hapan Katha), Sinhala: BUILT, waiting for setup

**Decisions by the owner:** name හපන් කතා (Hapan Katha); a NEW PUBLIC GitHub repo (no Actions minute limit);
3 reels a day at 7:30 AM, 12:30 PM, 8:30 PM Sri Lanka time; content = ONLY three formats: "the real reason"
(`secret`), Andare / Mahadenamutta folk tales (`folk`), funny true Sri Lankan history (`history`) (everyday comedy
and the phone-call style were dropped); narrator voice Sameera (male); captions option "C"; new character look;
Sri Lankan costumes; 12 Seedream backgrounds (paid once). The owner also sent a stickman starter-kit brief
(NEW-PAGE-BRIEF.md): NOT a new page, its lessons were applied to Hapan Katha instead (below).

**Files** (repo = the `hapan-repo/` folder in the zip, upload exactly those):
- `hapan_katha.py` (new, ~1,200 lines): the Sinhala plug-in and runner (`python hapan_katha.py`, offline test
  `--offline`). Like heart_style.py for Page #2, it swaps functions inside `cartoon_bot` at `install()`:
  `write_story`, `find_idea`, `review_story`, `revise_story`, `validate`, `assign_voices`, `ensure_fonts`,
  `Captions` (subclass `SinhalaCaptions`), `caption_chunks`, `word_set`, `gemini`, `load_background`,
  `procedural_background`, `ai_background`, the `phone_screen` event. Toon Twist look is kept (`toon_twist()` is True).
- `hapan_sets.py` (new): one-time Seedream 4.5 painter (`fal-ai/bytedance/seedream/v4.5/text-to-image`,
  $0.04 each, max 12 per run) for 12 Sri Lankan sets; `paint` / `approve` with a numbered check sheet; `match(place)`.
- `toon_rig.py` (changed, all new parts gated by look keys only Page #3 sets): Sri Lankan costumes and `beauty` look.
- `cartoon_bot.py` (changed, 2 settings only): `CAPTION_Y = 0.70` and `HOOK_IN_VIDEO = None` (None = old Toon
  Twist behaviour). Toon Twist output verified unchanged (offline run, 1 Dec).
- `.github/workflows/hapan-katha.yml` (video bot; backups 02:45, 07:45, 15:45 UTC; gate 150 min; vars
  `DRY_RUN` (`preview` = make, never post; video in the "reel" artifact), `FORMAT`); `hapan-sets.yml` (paint/approve).
- `requirements.txt` = Toon Twist's + `fonttools` (static ExtraBold cut of the variable Noto Sans Sinhala).
- Do NOT put `cartoon-bot.yml` (Toon Twist's workflow) in the Hapan repo.

**Sinhala text:** Noto Sans Sinhala variable font from google/fonts (has Latin + digits) -> instanced at wght 800
with fontTools -> `fonts/NotoSansSinhala-ExtraBold.ttf`; fallback apt `fonts-noto-core`. Pillow wheels include
libraqm, so conjuncts/vowel signs shape correctly (checked). Cairo toy text cannot shape Sinhala, so the phone
screen text is drawn with Pillow. Keyword highlight also matches Sinhala stems (word + endings). `glen()` counts
visible letters (vowel signs and ZWJ excluded). Captions option C: 72 px, y = 0.78, up to 3 words / 13 letters;
the hook appears big at the top for the first 2.5 s (Page #2 animation) AND on the cover.

**Writer:** prompts in English, output in casual SPOKEN Sinhala (spoken verb forms, English loanwords in Sinhala
script, no Latin letters: mixed-language reels may lose monetization). Safety rules: no religion at all (no monks,
temples...), no politics, no ethnic/caste jokes, no real people or brands. Review adds a `sinhala` naturalness score
(funny_score = min(funny, clarity, sinhala)). Folk: recurring fixed looks `FOLK_CAST` (Andare: red check sarong,
yellow banian, headband; Mahadenamutta: green sarong, white shirt, shoulder cloth, glasses, short white hair;
Raja: king). Lessons from the brief: "wrongly blamed, then the truth" shape for folk; narration must not repeat the
picture or name things not on screen. Limits: 8 Sinhala words per beat, `MAX_LEN` 34, `SECRET_MAX_LEN` 48,
`VOICE_RATE` +8 %, last line +0 %.

**Schedule:** `pick_format()` by Sri Lanka hour: slot 0 (<10h), 1 (<16h), 2; format = FORMATS[(slot + day of
year) % 3], FORMATS = (secret, folk, history): one of each every day, rotating through the times. Holidays
(Avurudu, Christmas, New Year's Eve, Valentine's): 25 % of folk stories only.

**Voices:** Sameera narrator +0 Hz; men +30/-30/+55 Hz, women (Thilini) +0/+30/-20 Hz, kids +70/+45 Hz.

**Gemini (lesson from the brief):** one key is shared by all Pages; Flash ~20/day, Flash Lite ~500/day. Own
`gemini()`: Lite first for ideas/review/checks; Flash first only for writing/revising the Sinhala script (Lite as
backup); all busy -> wait 65 s, 3 rounds, then stop politely ("slot skipped, nothing posted"). Tested with a mock.

**Look (`beauty=True` on every Page #3 character, gated in toon_rig.py):** warm skin tones (`SKINS`, chosen from
the name so a character never changes), ears, rosy cheeks, small nose, eye shine, lashes for women, hair
`side_part` (default for adult men) and `plait` (with a jasmine flower); bare arms/legs in skin colour for
banian/blouse/saree. Preview: `sample_hapan_new_look.png`.
**Costumes (`SL_ROLES`, roles mapped by gender in `sl_role`):** villager (sarong + banian), elder (sarong, long
shirt, shoulder cloth), villager_f (redda hatte), teacher (shirt, pen), teacher_saree (saree with pallu and gold
border). Skirts are drawn in the "Lower" node, with a seated copy ("Skirt Sit") swapped in `_draw` when seated.
Preview: `sample_hapan_costumes.png`.

**Backgrounds:** 1) approved Seedream set whose keywords match the story's place (`hapan_sets.match`), mirrored
50 %, graded to golden/night in code (`grade()`); 2) otherwise Cloudflare/Gemini/Pollinations as Toon Twist;
3) if all fail: Sri Lankan sets drawn in code (room, road+kade, paddy, palace, tea, beach), never the desert town.

**Monetization:** Sri Lanka is listed for Content Monetization (invite-only, no public follower target; the old
"10k followers + 600k minutes" rule from the brief was the retired in-stream ads programme). Whether Sinhala is an
eligible language was NOT verified: owner to check Professional Dashboard -> Monetization.

**Owner setup (status: not done yet):** new public repo; secrets GEMINI_API_KEY, CF_ACCOUNT_ID, CF_API_TOKEN,
FB_PAGE_ID, FB_PAGE_TOKEN (Hapan Katha's own), FAL_KEY (optional TELEGRAM_*); variable DRY_RUN=preview for the
first runs; paint + approve backgrounds; cron-job.org job (Asia/Colombo, 30 7,12,20 * * *) calling the
workflow_dispatch API of hapan-katha.yml with `{"ref":"main","inputs":{"scheduled":"true"}}` and its own
fine-grained token (Actions: read and write on that repo only).

**Previews made:** `sample_hapan_captions_options.png` (+ option clips), `sample_hapan_folk_test.mp4`,
`sample_hapan_sets.png` (code-drawn fallback sets), `sample_hapan_costumes.png`, `sample_hapan_new_look.png`.
The voice in all offline tests is a robot/espeak placeholder; the real Sameera voice is heard only on GitHub.

**Update 3 Dec 2026, Mahadenamutta's new look:** the owner sent a picture of a 3D Mahadenamutta (someone else's
design, not copied); our own version uses only generic old-sage traits. New look key `beard` (toon_rig.py, gated):
long white beard with strands over the chest, big white moustache, bushy white brows (`_brow(col, thick)`), a big
round nose, thicker glasses, bald head with white hair only above the ears. Set automatically for every `elder`
(Mahadenamutta and grandfathers) in `beautify()`. `FOLK_CAST["Mahadenamutta"]`: hair none, hair_color #f4f4f6.
Preview: `sample_hapan_mahadenamutta.png`.
Same day: the owner asked for his comb. New look key `comb` (toon_rig.py, gated): the traditional Sinhala
tortoise-shell comb (konde katuwa) arched over the crown, rounded ends curling up, light mottling. Set only for
"Mahadenamutta" in `beautify()`, so he stands out from other bearded elders.

**Update 3 Dec 2026 (2), konde katuwa:** the owner asked for Mahadenamutta's traditional comb and said "no horn-like
shapes on the head"; they also asked for an exact copy of the picture they sent (declined: someone else's design).
Look key `comb` (set for Mahadenamutta in `beautify()`): a tortoiseshell half-round comb as one smooth arch across
the crown (no raised ends), with a white hair knot (konde) on top; white hair above the ears. Preview updated:
`sample_hapan_mahadenamutta.png`.

**Update 3 Dec 2026 (3), comb seen from the front:** the owner sent a close-up: the konde katuwa sits BEHIND the
crown, so from the front only its two dark ends show above the head, one on each side. `comb` now draws exactly
that (two slim dark tips behind the head ball, curving a little outward); the arch on top and the white knot were
removed; the top of the head is bald. Owner: "we are not building the same character, it's his (traditional) design".

**Update 3 Dec 2026 (4), walking stick (polla):** Mahadenamutta always holds a walking stick unless the story gives
him another prop (`validate`: prop "none" -> "walking_stick"). New prop `walking_stick` registered in `cb.PROPS`
only on this page; `draw_prop` is wrapped in hapan_katha.py: a brown stick with a hooked handle from the hand
straight down to the floor (works standing, walking, sitting); if the hand is raised above the elbow he points with
the stick; no stick while lying down. Preview: `sample_hapan_mahadenamutta.png`.

**Update 3 Dec 2026 (5), comb ends reshaped:** the owner said the comb ends still looked like two horns. Now smaller,
pointed and dark, set closer to the top of the head (x = +-0.34..0.66 R), the outer edge almost upright and the tip
leaning a little outward, matching the owner's close-up. Comparison: `sample_hapan_comb_options.png`.

**Update 3 Dec 2026 (6), a Sri Lankan king:** the owner sent a stock drawing of a Kandyan king (watermarked, not
copied). New role `kandyan_king` (SL_ROLES; aliases king / raja / royal, so EVERY king on this page wears it):
hat `kandyan` (drawn by the `draw_hat` wrapper in hapan_katha.py: red cap, corners flaring out to the sides,
raised front peak with a gold finial, gold edging, dots, rings and a jewel), red tunic with gold dots, gold collar
and pendant, wide gold belt with a round buckle, puffed red shoulders with gold rings (toon_rig.py `_costume`), a
white wrap with folds and a gold hem (`SKIRT_ROLES`), red trousers below. Look key `beard: "short"` = a trimmed
dark beard along the jaw (Raja); `beard: True` stays the long white sage beard. Raja holds a sword unless the story
gives him another prop. Preview: `sample_hapan_raja.png`.

**Update 3 Dec 2026 (7), the king's beard and dignity:** the owner asked for a proper beard WITH sideburns and a
more majestic, serious king. `beard: "short"` now: sideburns from under the crown down the cheeks into a full,
neat beard with a pointed chin and a few hair strands; strong dark straight brows (thick 15); no rosy cheeks.
Dignity: the folk brief tells the writer the king is calm, serious, proud, never silly; `validate` turns a
"happy" grin on beats focused on Raja into "neutral". Preview: `sample_hapan_raja.png` (faces: neutral, angry,
shocked, smug; body: standing, pointing, shocked, walking, seated).

**Update 3 Dec 2026 (8), beard fixed to the head:** the owner pointed at a strip of skin and the white rim showing
outside the left sideburn. Cause: the Face node slides sideways (x = 0.13 R) when the character looks to one side,
and the beard was inside it. Now the `beard: "short"` shapes live in `beard_kids`, placed in `head_kids` right after
the face (below the face features, above the rim/shade/hair cap/head ball), so the sideburns always hug the head's
edge; the outer edge goes slightly past the head outline and the upper sideburns are slimmer (inner edge 0.8 R).

**Update 3 Dec 2026 (9), the king's wrap:** reshaped after the owner's close-up. Standing: a soft hem that rises
toward one side, a pleated front panel down the middle with a zig-zag hem and fold lines, U-shaped folds sweeping
across from the hips, a small knot at the waist, no gold border; red trousers below. Seated: the lap copy with
folds. Preview: `sample_hapan_raja_wrap.png` (next to the owner's picture), `sample_hapan_raja.png`.

**Update 3 Dec 2026 (10), royal details and royal-only props:** after the owner's marked-up close-up:
- Shoulders: big rounded-square puffs (RECT 96x108) with a centre dot, a ring, a ring of 12 gold dots and an outer
  ring; tunic: standing red collar, two gold straps in a V from the collar to a round gold plate over the belly
  (three rings + dots), a wide patterned gold belt with a round buckle; wide gold cuffs on every forearm
  (`_arm(..., cuff)`, toon_rig.py).
- New prop `kastane` (drawn by `_draw_kastane` in hapan_katha.py): carved dark curved scabbard with gold bands and a
  curled tip, gold grip, knuckle guard and a lion-head pommel. Hand below the elbow: held across the body (like the
  owner's picture); hand at/above elbow height: held upright like a sceptre, clear of the face.
- Kings carry only `ROYAL_PROPS` (kastane, scroll, flag, shield): `validate` replaces anything else (cast prop and
  beat props of beats focused on a king) with the kastane; the writer is told the same.

**Update 3 Dec 2026 (11), Andare like his statue:** the owner sent a photo of Andare's statue. Role `andare`
(SL_ROLES): flat round cap `andare_cap` (red; `_draw_andare_cap` in hapan_katha.py: band widening to a flat top
seen slightly from above, stitched rim), court jacket (yellow) with standing collar, a row of buttons, puffed
gathered sleeve tops and long sleeves in the jacket colour, a wide cream waist sash, and the king-style wrap with
the pleated front panel in his own colour (red); bare legs. New `beard: "goatee"`: a pointed beard from the lower
cheeks to the chin (no sideburns), so Andare never looks like the king. Kings: also no slapstick actions
(facepalm, dizzy, fall, celebrate, jump -> idle). Full offline folk run checked (all three folk characters).
Preview: `sample_hapan_andare.png` (statue photo + Andare in 5 poses).

**Update 3 Dec 2026 (12), Mahadenamutta's black coat:** `FOLK_CAST["Mahadenamutta"]["jacket"] = "#25232b"`, re-set
in `beautify()` after `validate` (the engine's `readable_colors` would lighten a near-black outfit). The `elder` role
no longer forces `jacket: None`. Open black coat over the white long shirt, shoulder cloth on top, sleeves a shade
lighter than the black hands (`arm_col`, beauty looks with a dark jacket only). Preview updated.

**Update 3 Dec 2026 (13), white sarong:** after the owner's old drawing (black coat, white sarong, stick):
Mahadenamutta's sarong (`pants`) is now `#f5f3ec` (re-set in `beautify()`); a very light sarong (`sum(col) > 2.6`)
is drawn plain with soft folds and a waist knot instead of checks (any villager/elder in white gets the same).

**Update 3 Dec 2026 (14), redda hatte for village women:** after the owner's photo (a woman in a redda hatte; the
photo itself is NOT stored in the project). Role `villager_f`: fitted blouse with a small five-petal flower print
(`_flowers()` helper, clipped), round neck, short puffed printed sleeves; ankle-length redda (hem 0.97 leg) with the
same print and a ruffled frill (rali) from the waist over one hip with a wavy edge; no belt for `villager_f` and
`teacher_saree` (the engine's belt + buckle are dropped). The writer is told: soft blouse colour in "shirt",
bright redda colour in "pants". Preview: `sample_hapan_village_woman.png`.

**Update 3 Dec 2026 (15), Sunil, the recurring young man (80s style):** after the owner's photo (not stored).
`FOLK_CAST["Sunil"]` (fixed look whenever a story's cast has "Sunil"): role `retro` = cream short-sleeved shirt with
a dense print of teal/maroon/navy shards, open collar, pocket, gold chain, bare forearms, a dark wristwatch on the
front arm (`watch` in `_arm`), the brown belt; beige wide trousers (`_leg(..., w=34)` for `retro`); hair `curly` =
curls on top, a curly fringe, a mullet behind the ears and neck. Preview: `sample_hapan_sunil.png`.

**Update 3 Dec 2026 (16), Kamala, the village beauty:** `FOLK_CAST["Kamala"]` (fixed look whenever the cast has
"Kamala"): role `villager_f` (pink flower-print hatte, saffron-yellow flower-print redda with the frill), a long
plait with a jasmine flower, warm skin `#c98e60` (beauty is NOT shown by lighter skin), and the new look key
`pretty` (toon_rig.py, gated): fine arched brows (thick 7), gold drop earrings under the ears, a fine gold chain with
a small pendant on the blouse (`_costume(..., pretty)`), gold bangles on both wrists. Preview: `sample_hapan_kamala.png`.
Fixed recurring looks now: Raja, Mahadenamutta, Andare, Sunil, Kamala.

**Update 3 Dec 2026 (17), Kamala Miss, and every woman teacher neat:** the owner asked for Kamala to be a fair,
beautiful, neat teacher, and all teachers likewise. `FOLK_CAST["Kamala"]`: role `teacher_saree`, sky-blue saree
(`pants` #8ec5e8), blue blouse (`shirt` #3f6fb0), hair `bun`, skin `#ecc49e` (fair, the owner's choice for this one
character; the other characters keep the full range of tones), `pretty`. In `beautify()` every `teacher_saree`
gets `pretty` and a bun. Saree (toon_rig.py): pallu with a gold border and pleat lines, short neat blouse sleeves,
a fine gold chain when pretty; `bun` + `pretty` = a string of jasmine flowers round the bun. (The redda-hatte
village woman look from update 14 stays for every other `villager_f`.) Preview: `sample_hapan_kamala.png`.

**Update 3 Dec 2026 (18), stories built around the recurring cast + demo with all five:**
- New `CAST` block in hapan_katha.py (Raja, Mahadenamutta, Andare, Sunil, Kamala Miss: personality + look) is put
  in the writer prompt and the idea search. Secret: Sunil meets the strange thing, Kamala Miss gives the real reason
  (+ one invented extra). History: Sunil asks/doubts, Kamala Miss tells the true story, Raja when a king is needed.
  Folk: Andare / Mahadenamutta / Raja, sometimes Sunil or Kamala in modern crossovers. Max 3 characters per video.
- cartoon_bot.py: new setting `MAX_CAST = 3` (the cast-size check used a fixed 3; same behaviour for Toon Twist).
  The demo raised it to 5 only inside the test script.
- Money rain on this page = spinning gold coins (`_ev_gold_rain`), no dollar notes.
- Fallback set matching: "palace" words are checked before "room" (a "throne hall" got the house set).
- Sunil's trousers wider (46). Toon Twist offline run re-checked after these changes (OK).
- Demo: `sample_hapan_all_characters.mp4` (34 s, "රජතුමාගේ හොඳම ගුරුවරයා": the king offers 100 gold coins to the
  best teacher; Mahadenamutta can't add 1+1, Andare mocks, Kamala Miss answers, Sunil boasts, the king pays her;
  Mahadenamutta: "1+1 = 0"). Voice = espeak placeholder, backgrounds = code-drawn fallback sets.

**Update 3 Dec 2026 (19), owner's notes on the demo:**
- Captions show no punctuation except "!" and "?" (`caption_word()` strips . , : ; quotes, dots, dashes); the
  voice still gets the full text. The writer is told: only commas, full stops, ! and ?, never colons or quotes.
- Celebrate / jump arms hid behind the head (hands at +-120 px, inside the head + hair). `spec()` now carries
  `wide_cheer` (= the page's `beauty` look); with it, "Celebrate" and "Jump Arms" raise the arms in a wide V
  (hands at +-205..215 px), clear of the head. Toon Twist (no `beauty`) keeps the old pose.
- Demo re-rendered: `sample_hapan_all_characters.mp4`; checks: `sample_hapan_fixes.png`.

**Update 3 Dec 2026 (20), funnier, binge-worthy stories** (owner: "real laughs, people want to watch another and
visit the page"):
- `COMEDY` block in the writer prompt: character-driven comedy (each character reacts only their way), a laugh at
  least every 3 beats, classic devices (rule of three, misunderstanding, too-literal orders, confident wrong expert,
  tiny cause / huge disaster, deadpan, exact-number exaggeration), Sinhala wordplay/proverbs twisted, twist + one
  short "button" line, never mean. Running gags (max one per video): Mahadenamutta "ගෝලයෝ, අහගන්න!", Andare
  "එහෙමද රජතුමනි?", Raja "අන්දරේ...", Sunil "මම නම් ඉතින්...", Kamala Miss "ළමයි, හිතලා බලන්න.".
  The idea search is told the same; captions end with a fun question about the viewer's own life.
- `punch_up()` (Lite quota): after writing, 4 alternative versions of the last two beats; a judge keeps the
  original unless one is clearly funnier.
- Review: new `laugh` (would a Sri Lankan on the bus laugh out loud twice?) and `binge` (want the next video right
  away?) scores; funny_score = min(funny, round((laugh + binge) / 2)), so a story that only makes people smile
  fails the MIN_SCORE 7 gate and is rewritten.
- Series with episode numbers on the caption's first line: "මහදැනමුත්තාගේ සැලසුම් #N", "අන්දරේගේ උපක්‍රම #N",
  "ඇත්ත හේතුව #N", "කමලා මිස්ගේ ඉතිහාස පාඩම #N" (`series_of()`; the series name is stored in history.json by a
  `save_history` wrapper so numbers keep counting).
- Tested with a fake Gemini (no network here). Sample in the new style written by hand:
  (removed: the owner did not laugh) ("වහලෙන් වතුර": Mahadenamutta wants to turn the palace upside down so the roof is
  underneath; Andare fixes one roof tile; Mahadenamutta: "that's exactly what I said!").

**Update 3 Dec 2026 (21), what made the owner laugh:** three joke ideas were tested in text. A (word-for-word
obedience: "keep your eyes open all night" -> the disciples watch the thief carry the treasure away; "you only
said keep our eyes open") = funny. B (Mahadenamutta and WhatsApp) and C (Sunil "no hands" on a bicycle) = "I did
not understand". The "palace upside down" sample = not funny. Changes:
- COMEDY now starts with this tested lesson, a GOLDEN RULE (a 10-year-old and a grandmother get the punchline in one
  second; one short punchline by the character proud of the mistake) and story A as the model (never copied).
- Judge: if the punchline needs any thinking, laugh <= 4 (so it fails and is rewritten).
- New fixed characters `Golaya` (bald, short, brown sarong) and `Golaya2` (round, blue sarong): Mahadenamutta's
  disciples who obey WORD FOR WORD. Folk brief: this is the best shape. `MAX_CAST = 4` on this page (3 per scene).
- Sample: `sample_hapan_eyes_open.mp4` (story A, 29 s; espeak voice, fallback sets, hand-drawn thief cutaway).
