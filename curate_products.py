#!/usr/bin/env python3
"""
WorthItGoods — PAAPI Product Curation Pipeline
Finds hidden-gem products via Amazon Creators API and outputs a batch JSON.

Strategy:
  - Query by category with discovery-friendly keywords
  - Filter for high ratings (4.5+) and sufficient reviews (100+)
  - Exclude obvious/boring products (brand-name commodities, consumables)
  - Skip duplicates (same product type already on site)
  - **Ensure at least 1-2 "fun/interesting/unique" products per batch**
    - Dedicated FUN_QUERIES target novelty, clever design, conversation-starters
    - fun_score() measures novelty/uniqueness/cool-factor from title keywords
    - Phase 1: search fun queries (ALL 3 tiers run every time), score candidates, reserve top picks
    - Phase 2: fill remaining slots from standard category queries
    - Every batch includes at least 1 fun product before filling with staples
  - **Rating pre-filter:** ALL products checked for star rating BEFORE final batch
  - Output ready for add_batch.sh

Usage:
  python3 curate_products.py [--count 2]
"""

import json, os, random, sys, re, time
from pathlib import Path
from datetime import date

for _cp in ("/home/pi/chipradar",
            "/home/rock/.openclaw/workspace/chipradar",
            "/home/rock/workspace/chipradar",
            str(Path.home() / "chipradar"),
            str(Path.home() / "workspace" / "chipradar")):
    if os.path.isdir(_cp):
        sys.path.insert(0, _cp)
from amazon_creators_api_v3 import AmazonCreatorsAPI

PARTNER_TAG = "worthitgoods-20"
OUTPUT_DIR = Path("data")
# Scratch-output override (owner batch-review workflow 2026-12-08): when
# WIG_CURATED_OUTPUT is set, the candidate batch is written there instead of the
# live data/ tree, so an UNPUBLISHED batch can be reviewed before publishing.
OUTPUT_FILE = (Path(os.environ["WIG_CURATED_OUTPUT"])
               if os.environ.get("WIG_CURATED_OUTPUT")
               else OUTPUT_DIR / f"curated_batch_{date.today():%Y-%m-%d}.json")

MIN_STAR_RATING = 4.5
MIN_REVIEW_COUNT = 100
FUN_MIN_STAR_RATING = 4.3
FUN_MIN_REVIEW_COUNT = 100

CURATION_QUERIES = {
    "kitchen": ["unique kitchen gadget","clever kitchen tool","silicone kitchen accessory","baking tool","chef recommended kitchen","kitchen organization","food storage solution","kitchen tool you did not know"],
    "home": ["smart home gadget","home organization","desk organization","phone stand","cable management","home office setup","clever home solution"],
    "tools": ["home improvement tool","DIY gadget","multi tool","tool organizer","garage organization","quality hand tool professional"],
    "outdoor": ["camping essential","outdoor gear","hiking accessory","backyard game","travel gadget","compact outdoor gear unique"],
    "lifestyle": ["everyday carry","EDC gear","travel essential","phone accessory","desk organizer"],
    "automotive": ["vehicle interior organizer premium","car detailing tool professional","truck accessory useful","car tech gadget","vehicle organization system","auto interior upgrade","car seat organizer","garage storage solution"],
    "pets": ["clever pet product","innovative pet toy","interactive pet feeder","travel pet accessory","pet grooming tool","unique cat product","puzzle toy dog","pet travel essential","dog enrichment toy","cat window perch unique"],
    "fitness_recovery": ["muscle recovery tool","posture corrector innovative","massage gun compact","balance trainer home","resistance band system","exercise gadget unique","fitness accessory clever","stretching device"],
    "desk_gaming": ["ergonomic desk accessory unique","cable management clever","monitor arm premium","gaming desk organizer","standing desk accessory","wrist rest ergonomic","desk lamp innovative","mouse pad large premium"],
    "tech_gadgets": ["USB hub premium design","wireless charger unique stand","bluetooth gadget clever useful","desk toy functional adult","tech organizer compact travel","eInk display gadget unique","mini projector portable personal","digital gadget minimal design"],
    "audio_video": ["bluetooth speaker unique design","headphone stand premium material","microphone accessory clever","webcam cover premium slider","earbuds case unique leather","cable organizer audio premium","dac portable high resolution","vinyl record accessory cleaning"],
    "lighting_decor": ["LED lamp unique sculptural","smart light bulb non standard","night light kids adults unique","string light clever outdoor","desk lamp architect design","reading light clip on premium","mood light color changing creative","sensor light closet cabinet"],
}

FUN_QUERIES = {
    "tech_gadgets_fun": [
        "cool desk toy",
        "fun tech gadget gift",
        "bluetooth gadget clever",
        "USB gadget unique small",
        "desk accessory cool gadget",
        "solar powered gadget portable",
        "smart home gadget unique",
        "LED gadget creative desk",
        "kitchen gadget cool unique",
        "camping gadget useful small",
    ],
    "edc_interesting": [
        "titanium EDC pen",
        "pocket tool multitool",
        "minimalist wallet RFID",
        "keychain gadget useful",
        "EDC gear unique gift",
        "pocket organizer leather",
        "multitool award design",
        "titanium carry flashlight",
    ],
    "retro_vintage_nostalgia": [
        "retro bluetooth speaker",
        "vintage style desk lamp",
        "mechanical keyboard retro",
        "classic design modern tech",
        "retro game console mini",
        "cassette tape bluetooth",
        "throwback gadget gift",
        "vinyl record accessory",
    ],
    "kitchen_curious": [
        "unique kitchen tool",
        "clever kitchen gadget",
        "silicone kitchen helper",
        "baking gadget cool",
        "chef recommended gadget",
        "magnetic kitchen tool",
        "space saving kitchen gadget",
        "not your typical kitchen tool",
    ],
    "home_quirky": [
        "unique home decor gadget",
        "conversation piece home",
        "interesting wall art",
        "smart home unique gadget",
        "LED lamp desk decoration",
        "multifunctional home gadget",
        "unusual decorative accessory",
        "handmade artisan decor",
    ],
    "outdoor_adventure": [
        "camping essential unique",
        "outdoor gear cool gadget",
        "travel gadget compact",
        "hiking accessory useful",
        "portable hammock travel",
        "backpack gadget organizer",
        "emergency gear multiuse",
        "solar camping light",
    ],
    "car_tech_gear": [
        "car gadget useful cool",
        "vehicle organizer clever",
        "car accessory tech unique",
        "dashboard gadget magnetic",
        "car interior accessory premium",
        "garage tool organizer",
        "road trip essential gadget",
        "automotive gadget small",
    ],
    "pet_lover_gadgets": [
        "cool pet gadget",
        "dog toy interactive",
        "cat accessory clever",
        "smart pet feeder",
        "pet grooming tool",
        "travel pet gadget",
        "cat window perch",
        "dog enrichment toy",
    ],
    "health_fitness_gadget": [
        "massage gun mini",
        "posture corrector comfortable",
        "fitness tracker gadget",
        "resistance band set",
        "yoga accessory unique",
        "gadget for back pain",
        "balance trainer compact",
        "exercise gadget home gym",
    ],
    "viral_discovery_engagement": [
        "tiktok viral gadget",
        "instagram worthy desk accessory",
        "weird amazon find cool",
        "i didnt know i needed this",
        "oddly satisfying gadget",
        "mind blowing gift idea",
        "hilarious gift unique",
        "conversation starter desk",
        "cool thing under 30 dollars",
        "genius product design",
        "must have car accessory clever",
        "kitchen tool you never knew",
        "fascinating gadget small",
        "head turning office accessory",
        "unique gift they actually want",
        "unusual home gadget clever",
        "clever problem solving tool",
        "product that makes you look twice",
    ],
}

FUN_KEYWORDS = ["innovative","patented","unique","award","genius","clever","ingenious","unusual","creative","one-of-a-kind","conversation","novel","original","reusable","multifunctional","2-in-1","3-in-1","multi-functional","titanium","premium","handmade","artisan","compact","portable","transforms","converts","folds","collapsible","solar","rechargeable","bamboo","ceramic","copper","solid wood","leather","magnetic","glass","stainless","retro","vintage","modern","minimalist","DIY","kit","build","assemble","custom","modular","adjustable","universal","compatible","smart","app","bluetooth","LED","sensor","award-winning","as seen on","shark tank","dragon's den","kickstarter","indiegogo","upgrade","next generation","version 2",
    "solid wood","walnut","oak","maple","aluminum","brass","copper","silicone","carbon fiber","marble","stone","resin","wool","canvas",
    "patented","mechanical","analog","gear","spring","tension","magnet","suction","portable","folding","collapsible","magnetic",
    "heirloom","generation","built to last","lifetime","timeless","classic","throwback","nostalgic","retro design","heritage",
    "creative","imaginative","whimsical","playful","fun","delight","surprising","unexpected","charming",
    "viral","tiktok","instagram","must-have","mind-blowing","life-changing","game-changer","hilarious","funny","weird","bizarre","fascinating","jaw-dropping","addictive","satisfying","oddly satisfying","head-turning","eye-catching","showstopper","wow factor","you need this","never knew you needed","life hack","genius design","not your average","reimagined","reinvented"]

# Additional fun query tiers for retry — broader angles to find fun products
# when the primary queries don't yield anything that passes the rating threshold
FUN_QUERIES_TIER_2 = {
    "gifts_fun_under_50": [
        "gift for gadget lover",
        "unique gift under 50",
        "impressive present gadget",
        "birthday gift unique cool",
        "white elephant gift useful",
        "gift for dad gadget",
        "secret santa gadget unique",
    ],
    "trending_viral_products": [
        "trending gadget viral",
        "shark tank product gadget",
        "instagram worthy gadget",
        "viral tiktok gadget amazon",
        "product hunt gadget amazon",
        "popular unique find",
    ],
    "problem_solver_clever": [
        "actually useful gadget",
        "life hack product",
        "problem solving tool clever",
        "smart solution annoying problem",
        "everyday object redesigned",
        "multifunctional product space saving",
    ],
    "diy_maker_stem": [
        "DIY electronics kit",
        "raspberry pi accessory",
        "STEM kit for adults",
        "maker gift gadget",
        "soldering kit beginner",
        "electronics project kit",
        "3D printer accessory",
    ],
}

FUN_QUERIES_TIER_3 = {
    "niche_desk_office": [
        "cable management desk",
        "wrist rest ergonomic",
        "wireless charger stand",
        "desk lamp LED",
        "pen holder unique",
        "mouse pad premium large",
        "monitor riser stand",
    ],
    "bathroom_grooming": [
        "electric razor travel",
        "bathroom organizer space saving",
        "shower speaker waterproof",
        "electric toothbrush travel",
        "nail care kit",
        "hair clipper cordless",
        "grooming bag travel",
    ],
    "garden_outdoor_living": [
        "self watering planter",
        "indoor garden kit",
        "garden tool ergonomic",
        "smart plant sensor",
        "LED grow light",
        "outdoor string light",
        "plant pot decorative",
    ],
    "audio_video_gadget": [
        "portable bluetooth speaker unique",
        "headphone stand premium",
        "cable organizer travel",
        "webcam cover slider",
        "turntable vinyl accessory",
        "USB DAC portable",
        "projector mini portable",
    ],
    "travel_adventure": [
        "packing cube organizer",
        "travel adapter universal",
        "portable espresso maker",
        "travel towel quick dry",
        "luggage tag tracker",
        "portable water bottle",
        "travel jewelry case",
    ],
}

FUN_BORING_PATTERNS = [r"basic",r"standard",r"ordinary",r"plain",r"simple",r"generic",r"replacement",r"refill",r"bulk",r"value pack",r"economy",r"set of \d",r"pack of \d",r"\d+ pack",r"combo pack",r"variety pack"]

# ── Christmas-gift query tier (owner request 2026-12-08) ─────────────────────
# Gift-SHAPED, varied terms layered on top of the existing tiers. Deliberately
# NOT a copy of Amazon's generic 'gift' recommendation surfaces — these favor
# our lanes (weird-but-useful, Made-in-USA, artisan, high-review-value) and the
# real shopper framings (dad, new homeowner, college student, white elephant).
GIFT_QUERIES = {
    "gift_for_dad": [
        "unique gift for dad under $50",
        "gift for dad gadget",
        "practical gift for dad",
    ],
    "gift_that_gets_used": [
        "practical gift that actually gets used",
        "useful gift they will use everyday",
        "gift for someone who has everything",
    ],
    "stocking_stuffer": [
        "stocking stuffer for adults",
        "white-elephant gift",
        "white elephant gift useful",
        "small gift under 20",
    ],
    "made_in_usa_gift": [
        "made-in-usa gift",
        "made in usa gift artisan",
        "american made gift unique",
    ],
    "new_homeowner_gift": [
        "gift for a new homeowner",
        "housewarming gift useful",
        "first apartment gift",
    ],
    "college_student_gift": [
        "gift for a college student",
        "dorm room gift useful",
        "practical gift for student",
    ],
    "weird_but_useful": [
        "weird but useful gift",
        "funny useful gift",
        "unusual gift under 30",
    ],
}

# Rotating order so MULTIPLE VARIED-TERM PASSES search different gift angles
# (each pass re-runs every group but the pool of seen ASINs grows, surfacing
# new candidate products until the full-batch target is met).
_GIFT_GROUP_ORDER = list(GIFT_QUERIES.keys())

def _rotated_gift_queries(pass_index=0):
    """GIFT_QUERIES with group order rotated per pass (varied-term passes)."""
    n = len(_GIFT_GROUP_ORDER)
    if n == 0:
        return dict(GIFT_QUERIES)
    start = (pass_index * 2) % n
    order = _GIFT_GROUP_ORDER[start:] + _GIFT_GROUP_ORDER[:start]
    return {k: GIFT_QUERIES[k] for k in order}


def fun_score(title, brand=""):
    t = title.lower()
    score = 0.3
    for kw in FUN_KEYWORDS:
        if kw in t: score += 0.12
    for pat in FUN_BORING_PATTERNS:
        if re.search(pat, t): score -= 0.15
    if re.search(r"\b(patent|award|design|invention|shark tank|dragon|kickstarter|indiegogo|reddot|iF design|good design)\b", t, re.I): score += 0.30
    if re.search(r"\b(2-in-1|3-in-1|4-in-1|multi|universal|adjustable|folding|collapsible|rechargeable|solar)\b", t, re.I): score += 0.10
    if re.search(r"\b(titanium|bamboo|copper|solid wood|ceramic|leather|carbon fiber|marble|walnut|oak|brass|aluminum|wool|canvas)\b", t, re.I): score += 0.10
    if re.search(r"\b(kit|DIY|build|assemble|custom|maker|craft)\b", t, re.I): score += 0.08
    if re.search(r"\b(bluetooth|smart|app|sensor|LED|digital|eink|analog|mechanical)\b", t, re.I): score += 0.06
    if re.search(r"\b(retro|vintage|nostalgia|classic|modern|minimalist|unique)\b", t, re.I): score += 0.06
    if re.search(r"\b(heirloom|lifetime|timeless|heritage|generation)\b", t, re.I): score += 0.10
    if re.search(r"\b(whimsical|playful|delight|surprising|unexpected|charming)\b", t, re.I): score += 0.08
    if re.search(r"\b(shark tank|dragon's den|as seen on tv|kickstarter|indiegogo|funded)\b", t, re.I): score += 0.20
    return max(0.0, min(1.0, score))

# ── Gift-suitability signal (owner request 2026-12-08) ───────────────────────
# SOFT, RANKING-ONLY. This is NOT a filter — every existing quality gate
# (rating/review floors, title guard, copy lint, brand/type/category caps,
# full-batch defer guard, taste gate) stays authoritative. It only nudges gift-
# shaped products up the sort order so a gift batch favors things that *read as
# gifts* (novelty/useful, price sweet-spot, reusable/2-in-1/artisan/made-in-usa)
# and de-prioritizes boring commodities/consumables.
GIFT_POSITIVE_PATTERNS = [
    r"\b(gift|gifts|present|presents|christmas|holiday|stocking\s*stuffer|white\s*elephant|secret\s*santa)\b",
    r"\b(reusable|2-in-1|3-in-1|multi-?functional|artisan|handmade|hand-?crafted|made\s*in\s*usa|made\s*in\s*the\s*usa|american\s*made)\b",
    r"\b(novelty|unique|clever|practical|useful|must-?have|conversation|gadget)\b",
    r"\b(personalized|custom|monogram|engraved)\b",
]
GIFT_NEGATIVE_PATTERNS = [
    r"\b(refill|replacement|consumable|subscription|gift\s*card|bulk|value\s*pack|economy|pack\s*of|\d+\s*pack|set\s*of\s*\d+)\b",
    r"\b(batteries|paper\s*towel|toilet\s*paper|trash\s*bag|diaper|snack|supplement|vitamin)\b",
]

def gift_fit_score(title, brand="", price=None):
    """Soft 0..1 gift-suitability score (ranking-only, never a hard filter).

    Rewards gift framing + our lanes (reusable / 2-in-1 / artisan / made-in-usa)
    and a gift price sweet-spot; penalizes boring commodities/consumables.
    Price is optional (candidate stage usually lacks it; enrichment adds it
    later) and never required.
    """
    t = (title or "").lower()
    s = 0.0
    for pat in GIFT_POSITIVE_PATTERNS:
        if re.search(pat, t):
            s += 0.18
    for pat in GIFT_NEGATIVE_PATTERNS:
        if re.search(pat, t):
            s -= 0.22
    # Price sweet-spot (only if we actually have a price — never invented).
    if price is not None:
        try:
            pv = float(re.sub(r"[^0-9.]", "", str(price).split("-")[0]) or 0)
            if 15 <= pv <= 75:
                s += 0.20          # classic gift range
            elif pv < 15:
                s += 0.05          # stocking-stuffer range
            elif pv > 150:
                s -= 0.10          # above impulse-gift range
        except Exception:
            pass
    return max(0.0, min(1.0, round(s, 2)))

# ALWAYS hard-banned: Amazon's own devices (literal self-preference), software/
# services (not shippable gifts), and overplayed commodity staples.
HARD_EXCLUDE_PATTERNS = [r"^Amazon\s+(Echo|Fire|Kindle|Smart)",r"Windows\s+11",r"Microsoft\s+Office",r"TurboTax",r"QuickBooks"]
# FRONT-PAGE GIANTS: banned from the STANDARD fill path by default so a batch can
# never mirror Amazon's suggested page. Owner ruling 2026-11-17: giants MAY appear
# in some batches when they surface through the FUN/hidden-gem path (genuinely
# novel items that clear fun_score + the taste gate) and in deal-driven posts.
FRONT_PAGE_PATTERNS = [r"^Apple\s+",r"^Samsung\s+",r"^Sony\s+",r"^Google\s+(Nest|Pixel|Home)",r"^Microsoft\s+(Surface|Xbox)",r"iPhone\s+\d+",r"AirPods",r"iPad",r"MacBook",r"iMac",r"Apple\s+Watch",r"^Nintendo\s+Switch",r"^PlayStation",r"Fitbit\s+",r"^Dyson\s+",r"^KitchenAid\s+(Stand\s+Mixer|Artisan)",r"Vitamin\s*ix\s+",r"Yeti\s+",r"Ninja\s+(Foodi|Professional|\d)",r"iRobot\s+"]
EXCLUDE_TITLE_PATTERNS = FRONT_PAGE_PATTERNS + HARD_EXCLUDE_PATTERNS
_GIANT_ALLOWANCE = {"n": 0}   # reset per run; cap so giants stay rare, not the page
BORING_KEYWORDS = ["batteries","light bulb","paper towel","toilet paper","trash bag","cleaning supply","laundry","diaper","baby wipe","dog food","cat food","vitamin","supplement","ink cartridge","toner","filter replacement","tape refill","label tape refill"]

EXISTING_CACHE = None
def load_existing():
    global EXISTING_CACHE
    if EXISTING_CACHE is None:
        try:
            with open("data/sample_products.json") as f: EXISTING_CACHE = json.load(f)
        except: EXISTING_CACHE = []
    return EXISTING_CACHE

import string as _string

def _clean_tokens(title):
    """Split title into lowercase tokens with punctuation stripped."""
    t = title.lower().strip()
    for ch in _string.punctuation:
        t = t.replace(ch, ' ')
    return [w for w in t.split() if w]

PRODUCT_NOUNS = {'rest','spoon','cup','bowl','knife','ladle','spatula','grater','zester','shears','skillet','mold','scale','timer','board','rack','holder','bag','pack','case','hat','shirt','pants','socks','gloves','lamp','light','fan','charger','cable','stand','mount','tool','pouch','organizer','mat','towel','kit','set','caddy','scoop','shooter','launcher','disc','puzzle','game','tumbler','mug','glass','bottle','jar','container','blanket','pillow','plush','coaster','vase','journal','brush','comb','mirror','tray','basket','bin','screwdriver','socket','wrench','hammer','level','camera','lens','tripod','speaker','adapter','hub','dock','flag','banner','windsock','bunting','paddleboard','hammock','cooler','lunchbox','plug','registration','purifier','filter','trimmer','shaver','sander','detector','monitor','tracker','alarm','lock','straps','harness','leash','collar','bowl','feeder','brush','clipper','dryer','heater','humidifier','diffuser','projector','keyboard','mouse','tablet','laptop','monitor','headphones','earbuds','microphone','webcam','router','backpack','duffle','tote','sling','pouch','wallet','stool','chair','desk','shelf','cabinet','drawer','curtain','blind','rug','mat','cushion','throw','flashlight','flash','beacon','outlet','socket','power','battery','strap','rope','tie','tape','glue','adhesive','clip','hook','nail','screw','bolt','nut','washer','keychain','lanyard','badge','sheath','holster','sleeve','cover','skin','wrap','grip','pad','cloth','foam','wire','tube','hose','connector','coupler','splitter','converter','sensor','indicator','gauge','meter','thermometer','compass','gps','transmitter','receiver','antenna','telescope','microscope','binoculars','sight','laser','bulb','ribbon','cord','usb','hdmi','ethernet','audio','video'}

def is_duplicate_by_content(title, check_asins=None):
    """Check if title is a duplicate of any existing product (by content or ASIN)."""
    existing = load_existing()
    # ASIN check
    if check_asins:
        for p in existing:
            existing_url = p.get("affiliate_url","")
            for new_asin in check_asins:
                if new_asin and new_asin in existing_url:
                    return True
    t = _clean_tokens(title)
    t_set = set(t)
    stop_words = {"and","the","for","with","in","of","to","a","an","is"}
    for p in existing:
        et = _clean_tokens(p.get("title",""))
        if not et: continue
        exist_set = set(et)
        common = t_set & exist_set
        meaningful = [w for w in common if len(w) > 3 and w not in stop_words]
        shared_nouns = set(meaningful) & PRODUCT_NOUNS
        if shared_nouns and len(meaningful) >= 2: return True
        if len(meaningful) >= 4: return True
    return False

def is_excluded(title, brand="", allow_giants=False):
    t = title.lower()
    for pat in HARD_EXCLUDE_PATTERNS:
        if re.search(pat, title): return True
    if any(re.search(pat, title) for pat in FRONT_PAGE_PATTERNS):
        # owner ruling 2026-11-17: up to 2 giant-brand items may ride the FUN path
        # per run (they still must clear fun_score + taste gate); standard path stays clean
        if allow_giants and _GIANT_ALLOWANCE["n"] < 2:
            _GIANT_ALLOWANCE["n"] += 1
            print(f"  [giant-allowance {_GIANT_ALLOWANCE['n']}/2] {title[:50]}")
        else:
            return True
    for kw in BORING_KEYWORDS:
        if kw in t: return True
    return False

ALL_CATEGORIES = list(CURATION_QUERIES.keys())

# Owner fix 2026-12-07: word-boundary pet detector. Checked FIRST in _broad_cat so
# a pet product can never be reclassified by an incidental keyword (e.g. a "cat
# window perch hammock" matching 'hammock' -> outdoor and dodging the pet cap).
_PET_RE = re.compile(
    r'\b(pet|pets|dog|dogs|cat|cats|puppy|puppies|kitten|kittens|leash|leashes|'
    r'collar|collars|feeder|feeders|kennel|litter|aquarium)\b'
)

def _broad_cat(p):
    """Map a product to one broad category for intra-batch diversity caps."""
    t = p.get("title", "").lower()
    if _PET_RE.search(t): return 'pets'
    if any(k in t for k in ['kitchen','cook','egg','scissors','herb','gadget','pan','pot','knife','spatula','bowl','measur','spoon','grater','baking','freezer']): return 'kitchen'
    if any(k in t for k in ['benadryl','itch','motion','insect repellent','first aid','bandaid','pain','muscle','massage','tens']): return 'health'
    if any(k in t for k in ['monitor','keyboard','tablet','charging','cable','usb','desk','mouse','lamp','plug','fan','charger','phone']): return 'desk_electronics'
    if any(k in t for k in ['camping','wipe','hammock','cooler','lantern','flashlight','backpack','hiking','tent','paddle','survival']): return 'outdoor'
    if any(k in t for k in ['car','automotive','truck','vehicle','dashboard','seat cover']): return 'automotive'
    if any(k in t for k in ['tool','screwdriver','drill','hammer','wrench','level','saw','sander','multitool']): return 'tools'
    if any(k in t for k in ['yoga','exercise','fitness','gym','workout','posture']): return 'fitness'
    if any(k in t for k in ['toy','game','puzzle','craft','art','stem','educational']): return 'toys_games'
    return 'other'

# ── Per-brand + per-product-type identity (owner fix 2026-12-08) ──
# The homepage shipped 3 same-kind lanterns (2 Streamlight) because the only
# diversity cap was per-broad-category and PER-BATCH — the lanterns landed in
# different weekly batches and the cap keyed off a product "category" field that
# is null for the whole catalog. These helpers are title-derived so they apply
# regardless of any missing/None category field.
def _brand_of(p):
    """Best-effort brand key: PAAPI brand if present, else the first title token."""
    b = (p.get("brand") or "").strip().lower()
    if b:
        return b
    t = (p.get("title") or "").strip().lower()
    return t.split()[0] if t else ""

# Product-type families (word-boundary, ordered — first match wins). Generalizes
# the pet cap into a guardrail against ANY same-type adjacent cluster
# (lantern/flashlight/headlamp, knife, bottle, ...). A product matching no
# family returns None and is never type-capped.
_TYPE_FAMILIES = [
    ("lantern", r"\b(lantern|lanterns)\b"),
    # band family FIRST (before light/bag/fitness): a FlexPro wristband title contains
    # "Light Pink" (-> light) and the multicolor set contains "Carry Bag" (-> bag);
    # both must resolve to one band family so <=1 holds across band/wristband/bands.
    ("band",    r"\b(band|bands|wristband|wristbands|resistance\s*band|resistance\s*bands)\b"),
    # ── gift-batch families (v2, owner 2026-12-08) ──
    # Placed BEFORE the coarse light/bag/fitness buckets so gift-type clusters
    # (books, puzzles, maker kits, audiophile, bar, graters, coffee) resolve to
    # ONE family each and the <=1/type cap actually bites. Most-specific first:
    # "maker kit" precedes "book" (an Arduino title contains "Projects Book")
    # and "puzzle" precedes "book" (crossword-puzzle books are puzzles).
    ("maker kit", r"\b(starter\s*kit|diy\s*kit|electronics\s*kit|solder\w*|breadboard|arduino|raspberry\s*pi|circuit|circuits)\b"),
    ("puzzle",  r"\b(puzzle|puzzles|crossword|crosswords|sudoku|sudokus|word\s*search|brain\s*teaser|brain\s*teasers|riddle|riddles)\b"),
    ("book",    r"\b(book|books|cookbook|paperback|hardcover|novel|memoir|biography|journal|journals|notebook|notebooks|diary|handbook|almanac|guide|guides|trivia)\b"),
    ("audiophile", r"\b(turntable|turntables|cartridge|cartridges|record\s*weight|record\s*stabilizer|vinyl|phonograph|stylus|phono|rice\s*wax|hifi|hi-?fi|audiophile)\b"),
    ("bar",     r"\b(whiskey|whisky|cocktail|cocktails|smoker|decanter|jigger|bourbon|wine|corkscrew|aerator|stopper|stopper\s*set|champagne)\b"),
    ("grater",  r"\b(grater|graters|peeler|peelers|zester|zesters|mandoline|mandolin|slicer|slicers)\b"),
    ("coffee",  r"\b(coffee|espresso|percolator|moka|french\s*press|tea\s*pot|teapot|kettle)\b"),
    ("light",   r"\b(flashlight|flashlights|headlamp|headlamps|beacon|spotlight|worklight|work\s*light|torch|light|lights|lighting|lamp|lamps|bulb|projector)\b"),
    ("knife",   r"\b(knife|knives|cleaver|shears|scissors|multitool|multi-?tool)\b"),
    ("bottle",  r"\b(bottle|bottles|tumbler|tumblers|mug|flask|thermos|cup|cups)\b"),
    ("power",   r"\b(charger|power\s*bank|powerbank|adapter|hub|dock|charging\s*station)\b"),
    ("cable",   r"\b(cable|cables|cord|usb|hdmi|ethernet)\b"),
    ("fan",     r"\b(fan|fans|heater|humidifier|diffuser|purifier|dehumidifier)\b"),
    ("bag",     r"\b(bag|bags|backpack|duffle|tote|sling|pouch|pack|case|holster|caddy|organizer|organiser)\b"),
    ("pet",     r"\b(pet|pets|dog|dogs|cat|cats|puppy|puppies|kitten|kittens|leash|leashes|collar|collars|feeder|feeders|kennel|litter|aquarium)\b"),
    ("toy",     r"\b(toy|toys|game|games|puzzle|plush|squishy|squishies|fidget)\b"),
    ("tool",    r"\b(drill|hammer|wrench|screwdriver|saw|sander|pliers|level|clamp|multimeter)\b"),
    ("camping", r"\b(camping|tent|hammock|sleeping\s*bag|cooler|paddle|survival)\b"),
    ("fitness", r"\b(yoga|exercise|fitness|gym|workout|posture|resistance\s*band)\b"),
]

def _ptype(p):
    """Product-type family key for a product, or None if it matches no family."""
    # Books use their ISBN-10/13 AS the ASIN (all-numeric) — decisive signal. Titles
    # like "Project 333" / "Solve It!" carry no book word, and 3 such books shipped in
    # the 2026-12-14 batch on title-only matching (owner 12-18: cap 1/batch, not our focus).
    a = str(p.get("asin") or "")
    if not a:
        m = re.search(r"/dp/([A-Z0-9]{10})", str(p.get("affiliate_url", "") or p.get("url", "")))
        a = m.group(1) if m else ""
    if re.fullmatch(r"\d{9}[\dXx]|978\d{10}", a):
        return "book"
    t = (p.get("title") or "").lower()
    for name, pat in _TYPE_FAMILIES:
        if re.search(pat, t):
            return name
    return None

# ── Intra-batch diversity caps (owner fixes 2026-12-07 / 2026-12-08) ──
MAX_PER_CATEGORY = 2      # <=2 products from any broad category per batch (pets stricter)
MAX_PETS_PER_BATCH = 1    # pet/dog/cat hard cap
MAX_PER_BRAND = 1         # <=1 product per brand per batch
MAX_PER_TYPE = 1          # <=1 product per product-type family per batch

def _cat_cap(cat):
    """Per-batch cap for a broad category (pets are stricter)."""
    return MAX_PETS_PER_BATCH if cat == 'pets' else MAX_PER_CATEGORY

def _cap_violation(p, brand_counts, type_counts, cat_counts):
    """Return a human reason if p breaks a per-batch cap, else None. Pure."""
    brand = _brand_of(p)
    if brand and brand_counts.get(brand, 0) >= MAX_PER_BRAND:
        return f"brand '{brand}'"
    pt = _ptype(p)
    if pt and type_counts.get(pt, 0) >= MAX_PER_TYPE:
        return f"type '{pt}'"
    cat = _broad_cat(p)
    if cat_counts.get(cat, 0) >= _cat_cap(cat):
        return f"category '{cat}'"
    return None

def _note_cap(p, brand_counts, type_counts, cat_counts):
    """Record an accepted product against the per-batch cap counters."""
    brand = _brand_of(p)
    if brand:
        brand_counts[brand] = brand_counts.get(brand, 0) + 1
    pt = _ptype(p)
    if pt:
        type_counts[pt] = type_counts.get(pt, 0) + 1
    cat = _broad_cat(p)
    cat_counts[cat] = cat_counts.get(cat, 0) + 1

def _cap_rank(p):
    """Higher = better gift candidate. Used to choose WHICH member of a
    family/brand survives the final cross-pass cap (keep-best, not keep-first)."""
    return ((p.get('_gift_fit') or 0)
            + 0.5 * (p.get('_fun_score') or 0)
            + 0.5 * (p.get('_gift_score') or 0)
            + 0.3 * (p.get('_utility_score') or 0))

def _apply_batch_caps(products, max_per_type=MAX_PER_TYPE,
                      max_per_brand=MAX_PER_BRAND, max_per_category=None,
                      keep_best=False):
    """Enforce per-batch brand / product-type / category caps across a WHOLE
    product list, keeping the first occurrence and dropping later ones.

    Called twice: (a) inside a single curation pass, and (b) in save() on the
    FINAL post-taste multi-pass batch. (b) always uses the strict <=1 caps, so
    the shipped batch can never carry two of a family/brand. (a) may pass
    looser caps (see WIG_RELAX_PASS_CAPS) so each pass still surfaces breadth;
    the strict final cap is what actually guarantees diversity — loosening (a)
    does NOT relax any shipped gate.
    """
    bc, tc, cc = {}, {}, {}
    out = []
    seq = sorted(products, key=_cap_rank, reverse=True) if keep_best else products
    for p in seq:
        brand = _brand_of(p)
        if brand and max_per_brand is not None and bc.get(brand, 0) >= max_per_brand:
            print(f"  [cap] dropping extra product (brand '{brand}'): {str(p.get('title',''))[:50]}")
            continue
        pt = _ptype(p)
        if pt and max_per_type is not None and tc.get(pt, 0) >= max_per_type:
            print(f"  [cap] dropping extra product (type '{pt}'): {str(p.get('title',''))[:50]}")
            continue
        cat = _broad_cat(p)
        _mcat = _cat_cap(cat) if max_per_category is None else max_per_category
        if cc.get(cat, 0) >= _mcat:
            print(f"  [cap] dropping extra product (category '{cat}'): {str(p.get('title',''))[:50]}")
            continue
        if brand: bc[brand] = bc.get(brand, 0) + 1
        if pt: tc[pt] = tc.get(pt, 0) + 1
        cc[cat] = cc.get(cat, 0) + 1
        out.append(p)
    return out

def _selftest():
    """Dry-run proof that the new brand + product-type caps bite.

    Synthetic pool = 2 Streamlight lanterns + 1 Goal Zero lantern (the exact
    2026-12-08 homepage cluster). Expected: only the first lantern survives —
    Streamlight #2 is blocked by the brand cap and the Goal Zero by the
    (same-type) lantern cap.
    """
    pool = [
        {"title": "Streamlight 44931 Siege Coyote LED Lantern", "brand": "Streamlight"},
        {"title": "Streamlight 44945 Super Siege USB Rechargeable Lantern", "brand": "Streamlight"},
        {"title": "Goal Zero Crush Light Chroma Collapsible Lantern", "brand": "Goal Zero"},
        # v2 gift families — each pair must collapse to <=1:
        {"title": "The Book of Unusual Knowledge: Big Book of Fascinating Facts"},
        {"title": "Forbidden Knowledge for Curious Minds: 500+ Strange Trivia"},
        {"title": "Freenove Ultimate Starter Kit for Raspberry Pi 5", "brand": "Freenove"},
        {"title": "Official Arduino Starter Kit [K000007] - Projects Book", "brand": "Official"},
        {"title": "Hudson Hi-Fi Turntable Cartridge Alignment Kit", "brand": "Hudson"},
        {"title": "Pro-Ject Vinyl Record Weight Stabilizer", "brand": "Pro-Ject"},
        {"title": "Remember That?! Crossword Puzzle Book for Adults", "brand": "Remember"},
        {"title": "Advent Calendar Sudoku Riddles & Brain Teasers", "brand": "Advent"},
        {"title": "Electric Whiskey Smoker Kit with Heating System", "brand": "Electric"},
        {"title": "Rabbit Wine Aerator and Pourer", "brand": "Rabbit"},
        {"title": "Stansport Enamel Percolator Coffee Pot & 4 Mug Set", "brand": "Stansport"},
        {"title": "Onebttl Coffee Mug With Wrench Spanner Handle", "brand": "Onebttl"},
        {"title": "Microplane Specialty Spice Grater", "brand": "Microplane"},
        {"title": "Deiss PRO Lemon Zester & Heavy Duty Grater", "brand": "Deiss"},
    ]
    bc, tc, cc = {}, {}, {}
    kept, dropped = [], []
    for p in pool:
        why = _cap_violation(p, bc, tc, cc)
        if why:
            dropped.append((p["title"], why))
            continue
        kept.append(p["title"])
        _note_cap(p, bc, tc, cc)
    print("SELFTEST synthetic pool: 3 lanterns + v2 gift pairs (book/maker/puzzle/audiophile/bar/coffee/grater)")
    print(f"  kept ({len(kept)}):")
    for t in kept:
        print(f"    + {t}")
    print(f"  dropped ({len(dropped)}):")
    for t, why in dropped:
        print(f"    - [{why}] {t}")
    # 8 families in the pool, brand+type caps => exactly 8 kept, 9 dropped.
    ok = len(kept) == 8 and len(dropped) == 9
    print("SELFTEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1

def get_active_categories(active_count=9):
    """Return which categories to curate this week.
    
    Default now uses ALL categories (9) so every niche gets covered each
    week and we have a bigger pool to filter from. Kept the week-seeded
    shuffle so ordering varies, but nothing is dropped.
    """
    week_num = date.today().isocalendar()[1]
    rng = random.Random(week_num)
    shuffled = ALL_CATEGORIES[:]
    rng.shuffle(shuffled)
    return shuffled[:active_count]

def scrape_batch(candidates, label, fetcher_path):
    """Scrape ratings for a batch of candidate products.
    
    Chunks the batch (12 ASINs per subprocess call) so we never hit the
    fetch_rating.py 300s subprocess timeout. Each ASIN takes ~15-18s
    (curl scrape + 2.5s delay), so a full 12-ASIN chunk stays well under
    the limit. Without chunking, large candidate batches were silently
    losing ratings for ASINs past #17, which filtered out valid products.
    """
    need = [p for p in candidates if p.get("asin") and (not p.get("rating") or not p.get("reviews_count"))]
    if not need:
        return 0
    import subprocess, json as json_mod
    total_ok = 0
    CHUNK = 12
    for start in range(0, len(need), CHUNK):
        chunk = need[start:start + CHUNK]
        scrape_asins = [p["asin"] for p in chunk]
        result = subprocess.run(
            [sys.executable, fetcher_path, '--batch'] + scrape_asins,
            capture_output=True, text=True, timeout=900
        )
        if result.stdout.strip():
            try:
                ratings = json_mod.loads(result.stdout.strip())
                for r in ratings:
                    asin = r.get("asin")
                    if r.get("star_rating") and r.get("review_count"):
                        for p in chunk:
                            if p.get("asin") == asin:
                                p["rating"] = r["star_rating"]
                                p["reviews_count"] = r["review_count"]
                                total_ok += 1
                                break
            except json_mod.JSONDecodeError:
                print(f"    Failed to parse rating fetch output for {label} (chunk {start // CHUNK + 1})")
        if result.stderr:
            print(f"    stderr: {result.stderr[:200]}")
    print(f"    Got {total_ok}/{len(need)} ratings for {label}")
    return len(need)

def generate_diverse_queries(api, fun_queries, max_new=12):
    """Use LLM to generate fresh, creative PAAPI search queries for hidden-gem discovery.

    Each week this produces new query angles so the pipeline doesn't stagnate on
    the same search terms. Queries are designed to surface non-obvious products
    on Amazon (not the front-page bestsellers). Falls back gracefully if LLM is
    unreachable — the static queries still run.

    Returns augmented dict of fun_queries (mutates the passed-in dict).
    """
    llm_api_key = os.environ.get("OPENROUTER_API_KEY", os.environ.get("LLM_API_KEY", ""))
    if not llm_api_key:
        print("  LLM query gen: no API key, skipping")
        return fun_queries

    existing = []
    for cat, qs in fun_queries.items():
        existing.append(f"- {cat}: {', '.join(str(q) for q in qs[:3])}...")
    context = "\n".join(existing)

    prompt = f"""You are a product scout for WorthItGoods.com, an affiliate site that finds hidden-gem products on Amazon.

Your job is to generate SEARCH QUERIES for Amazon's product database. CRITICAL RULE: The queries MUST be short, natural, conversational phrases that a REAL HUMAN would type into Amazon's search bar.

EXAMPLES OF GOOD queries: "cool desk toy", "unique kitchen gadget", "bluetooth speaker small", "titanium wallet", "camping essential gift"

EXAMPLES OF BAD queries (too abstract): "multifunctional home object", "patented innovation desk" -- these return no results on Amazon.

EXISTING search categories and sample queries:
{context}

Generate {max_new} fresh Amazon PAAPI search queries. Each query must be:
- 2-4 words, natural conversational language
- Something a shopper would actually type into Amazon
- Likely to surface interesting products from small/unique brands
- Avoiding bestseller/popular/wishlist/front-page terms
- Covering DIFFERENT categories than the existing ones

Return ONLY a JSON object where keys are category names and values are arrays of 1-3 search query strings per category.
Generate 4-6 categories total.

Example correct output:
{{\n  "gaming_gadgets": ["mini retro game console", "mechanical keyboard under 100"],\n  "home_gadgets": ["smart plug voice control", "LED desk lamp touch"],\n  "travel_essentials": ["packable daypack", "travel adapter universal"]\n}}

Return ONLY valid JSON, no explanation, no markdown."""

    payload = json.dumps({
        "model": "moonshotai/kimi-k3",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1000,
        "temperature": 0.9,
        "response_format": {"type": "json_object"}
    }).encode()

    try:
        import urllib.request
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {llm_api_key}",
            },
            method="POST",
        )
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read())
        raw = result["choices"][0]["message"]["content"].strip()

        try:
            new_queries = json.loads(raw)
        except json.JSONDecodeError:
            import re as _re
            m = _re.search(r'\{.*\}', raw, _re.DOTALL)
            if m:
                new_queries = json.loads(m.group())
            else:
                raise

        if isinstance(new_queries, dict):
            added = 0
            for cat, qs in new_queries.items():
                if isinstance(qs, list) and len(qs) > 0:
                    clean = [str(q).strip() for q in qs if isinstance(q, str) and len(q.strip()) > 5]
                    if clean:
                        cat_key = f"llm_{cat}"
                        fun_queries[cat_key] = clean[:4]
                        added += len(clean)
                        for q in clean:
                            print(f"  [LLM] : {cat_key}: {q}")
            print(f"  LLM query gen: added {added} new queries across {len(new_queries)} categories")
    except Exception as e:
        print(f"  LLM query gen: {type(e).__name__}: {e} (will use static queries)")

    return fun_queries


def api_search_with_backoff(api, query, attempts=3, base=5):
    """Search PAAPI with backoff + retry on 429/rate-limit (owner fix 2026-12-07).

    A transient 429 previously just dropped the query (starving the pool); now
    rate-limit errors back off exponentially and retry before giving up. The
    caller widens the pool via the top-up loop / extra fun tiers.
    """
    for i in range(attempts):
        try:
            return api.search_items(query)
        except Exception as e:
            msg = str(e).lower()
            rate = any(t in msg for t in ("429", "too many requests", "throttl", "rate"))
            if i < attempts - 1:
                wait = base * (2 ** i) if rate else base
                print(f"    [api] {'429/rate-limit ' if rate else ''}retry {i + 1}/{attempts - 1} in {wait}s: {e}")
                time.sleep(wait)
                continue
            print(f"    [api] giving up on '{query}' after {attempts}: {e}")
            raise
    return []


def search_fun_tier(api, seen_asins, tier_queries, fun_target=5, item_count=30, tier_label=""):
    """Search a tier of fun queries and collect candidates.
    
    Returns list of candidate product dicts with _fun_score set.
    Updates seen_asins in-place to avoid re-searching same ASINs.
    item_count controls how many PAAPI results to fetch per query (default 30
    to improve odds of finding hidden gems through the rating gate, image, and exclusion checks).
    """
    candidates = []
    for category, queries in tier_queries.items():
        hits = 0
        print(f"  [{category}]")
        for query in queries:
            if hits >= fun_target: break
            print(f"    '{query}'...", end=" ", flush=True)
            try:
                results = api_search_with_backoff(api, query)
            except Exception as e:
                print(f"error: {e}")
                continue
            if not results:
                print("no results")
                continue
            new_count = 0
            for r in results:
                if hits >= fun_target: break
                asin = r.get("asin","")
                if not asin or asin in seen_asins: continue
                title = r.get("title","") or ""
                brand = r.get("brand","") or ""
                if is_excluded(title,brand,allow_giants=True): continue
                if is_duplicate_by_content(title, [asin]): continue
                images = r.get("images",{})
                primary = (images.get("primary",{}) if isinstance(images,dict) else {})
                large = (primary.get("large",{}) if isinstance(primary,dict) else {})
                img = large.get("url","") if isinstance(large,dict) else ""
                if not img: continue
                score = fun_score(title,brand)
                product = {
                    "title":title,"image":img,
                    "description":"(edit me - write genuine why-it-is-worth-it description)",
                    "blurb":"(edit me - one-line hook)",
                    "affiliate_url":f"https://www.amazon.com/dp/{asin}?tag={PARTNER_TAG}",
                    "asin":asin,"brand":brand,"_fun_score":round(score,2),
                    "_gift_fit":gift_fit_score(title,brand),
                    "_found_in":tier_label or "fun",
                }
                candidates.append(product)
                seen_asins.add(asin)
                hits += 1; new_count += 1
                print(f"\n      + [fun={score:.2f}] {title[:60]}")
            if new_count == 0: print("(no new)")
            else: print(f"      +{new_count}")
            time.sleep(0.3)
        print(f"    total fun candidates: {hits}")
    candidates.sort(key=lambda p: p["_fun_score"], reverse=True)
    return candidates


def curate_products(count_per_category=2, exclude_asins=None, pass_index=0):
    _GIANT_ALLOWANCE["n"] = 0
    api = AmazonCreatorsAPI(partner_tag=PARTNER_TAG)
    fun_candidates = []
    standard_candidates = []
    # exclude_asins lets a top-up iteration skip products already curated
    # in an earlier attempt (dedup across iterations, not just vs the site)
    seen_asins = set(exclude_asins or [])
    batch_titles = set()
    active_categories = get_active_categories(active_count=9)
    total_target = count_per_category * len(active_categories)

    print(f"\n{'='*60}")
    print(f"WorthItGoods Product Curation Pipeline")
    print(f"Target: {total_target} products ({count_per_category} per category)")
    print(f"Active categories: {', '.join(active_categories)}")
    print(f"{'='*60}")

    # Phase 0: LLM query diversity — generate fresh search angles each week
    # This augments the static FUN_QUERIES with LLM-generated queries that
    # target hidden-gem products. Falls back gracefully if LLM unavailable.
    print(f"\n{'─'*60}\n  PHASE 0: LLM Query Diversity Generation\n{'─'*60}")
    try:
        generate_diverse_queries(api, FUN_QUERIES)
    except Exception as e:
        print(f"  LLM query diversity skipped: {e}")
    print()

    # Phase 1: Fun products (3 tiers, ALL run every time)
    # Each tier uses different search queries to find fun products.
    # No early exit: we search all 3 tiers and pool every candidate that
    # passes the rating filter, then sort by fun_score and pick the best.
    # This maximizes the chance of finding 1-2 genuinely great fun picks
    # instead of settling for the first product that clears the bar.
    print(f"\n{'─'*60}\n  PHASE 1: Fun Product Search (3 tiers, no early exit)\n{'─'*60}\n")
    rating_fetcher = os.path.join(os.path.dirname(__file__),'scripts','fetch_rating.py')
    fun_passing = []
    fun_query_tiers = [
        ("Tier 0 — Christmas Gift", _rotated_gift_queries(pass_index)),
        ("Tier 1 — Primary", FUN_QUERIES),
        ("Tier 2 — Broader", FUN_QUERIES_TIER_2),
        ("Tier 3 — Safety Net", FUN_QUERIES_TIER_3),
    ]

    for tier_label, tier_queries in fun_query_tiers:
        print(f"\n  \u203a {tier_label}")
        tier_candidates = search_fun_tier(api, seen_asins, tier_queries, fun_target=5, item_count=30, tier_label=tier_label)
        if not tier_candidates:
            print(f"  No candidates found in {tier_label}")
            continue

        fun_candidates.extend(tier_candidates)

        # Scrape ratings for this tier's candidates immediately
        print(f"  Scraping ratings for {len(tier_candidates)} fun candidates...")
        scrape_batch(tier_candidates, f"{tier_label} fun", rating_fetcher)

        # Filter by fun rating threshold — sliding scale: highly novel products
        # can clear a slightly lower bar (still quality-gated at 4.0☆/50 reviews).
        # This lets genuinely unique/conversation-starting products through
        # even if they haven't accumulated thousands of reviews yet.
        tier_passing = 0
        for p in tier_candidates:
            rating = p.get("rating") or 0
            reviews = p.get("reviews_count") or 0
            fun = p.get("_fun_score", 0)
            # Highly novel: 4.0☆ / 50 reviews  |  Moderately novel: 4.2☆ / 75  |  Standard fun: 4.3☆ / 100
            if fun > 0.7:
                passes = rating >= 4.0 and reviews >= 50
            elif fun > 0.55:
                passes = rating >= 4.2 and reviews >= 75
            else:
                passes = rating >= FUN_MIN_STAR_RATING and reviews >= FUN_MIN_REVIEW_COUNT
            if passes:
                fun_passing.append(p)
                tier_passing += 1
                print(f"    ✔ FUN PASS: {rating}☆ / {reviews} reviews [fun={fun:.2f}] | {p['title'][:60]}")
            else:
                print(f"    ✘ FUN FAIL: {rating}☆ / {reviews} reviews [fun={fun:.2f}] | {p['title'][:50]}")

        # Cooldown before next tier (all tiers run every time)
        if tier_label != fun_query_tiers[-1][0]:
            print(f"  Tier done: {len(fun_passing)} passing so far. Trying next tier in 5s...")
            time.sleep(5)

    if not fun_passing:
        print(f"\n  \u26a0\ufe0f No fun products passed threshold after all 3 tiers. Accepting 0 fun products this week.")

    # Sort fun passers by combined score: rating/reviews dominate (70%) but
    # fun_score still rewards genuinely interesting products (30%).
    # This way a 4.3* / 100review product with fun keywords doesn't beat
    # a 4.9* / 3000review product with a plain name.
    def fun_quality_score(p):
        rating = p.get("rating") or 0
        base = (rating * 2000 + (p.get("reviews_count") or 0)) * 0.7 + (p.get("_fun_score", 0) * 1000) * 0.3
        # Soft gift-suitability nudge (ranking-only, owner request 2026-12-08).
        # Adds at most the equivalent of ~0.15★ so it can reorder close calls
        # but can never smuggle in a low-rated product past the gates above.
        return base + (p.get("_gift_fit", 0) * 250) * 0.3
    fun_passing.sort(key=fun_quality_score, reverse=True)
    print(f"\n  Phase 1 complete: {len(fun_candidates)} total fun candidates, {len(fun_passing)} passing filter")

    # Phase 2: Standard products
    standard_needed = total_target + 6
    print(f"\n{'─'*60}\n  PHASE 2: Standard Product Search (need ~{standard_needed} candidates)\n{'─'*60}\n")
    for category in active_categories:
        queries = CURATION_QUERIES[category]
        if len(standard_candidates) >= standard_needed: break
        hits = 0
        print(f"\n--- {category.upper()} ---")
        for query in queries:
            if hits >= count_per_category or len(standard_candidates) >= standard_needed: break
            print(f"  '{query}'...", end=" ", flush=True)
            try:
                results = api_search_with_backoff(api, query)
            except Exception as e:
                print(f"error: {e}")
                continue
            if not results:
                print("no results")
                continue
            new_count = 0
            for r in results:
                if hits >= count_per_category or len(standard_candidates) >= standard_needed: break
                asin = r.get("asin","")
                if not asin or asin in seen_asins: continue
                title = r.get("title","") or ""
                brand = r.get("brand","") or ""
                if is_excluded(title,brand): continue
                if is_duplicate_by_content(title, [asin]): continue
                images = r.get("images",{})
                primary = (images.get("primary",{}) if isinstance(images,dict) else {})
                large = (primary.get("large",{}) if isinstance(primary,dict) else {})
                img = large.get("url","") if isinstance(large,dict) else ""
                if not img: continue
                score = fun_score(title,brand)
                # Intra-batch similarity guard: skip if title tokens strongly
                # overlap an already-found candidate (same product type from
                # different ASIN, e.g. "6 piece kitchen set" vs "5 piece...")
                t_tokens = frozenset(w for w in title.lower().split() if len(w) > 2)
                is_similar = any(len(t_tokens & st) >= max(2, min(len(t_tokens), len(st)) // 2) for st in batch_titles)
                if is_similar:
                    continue
                if re.fullmatch(r"\d{9}[\dXx]|978\d{10}", str(asin)):
                    continue  # ISBN-ASIN = book: never fills a standard category slot (owner 12-18)
                product = {
                    "title":title,"image":img,
                    "description":"(edit me - write genuine why-it-is-worth-it description)",
                    "blurb":"(edit me - one-line hook)",
                    "affiliate_url":f"https://www.amazon.com/dp/{asin}?tag={PARTNER_TAG}",
                    "asin":asin,
                    "brand":brand,
                    "_fun_score":round(score,2),
                    "_gift_fit":gift_fit_score(title,brand),
                    "_found_in":f"standard:{category}",
                }
                standard_candidates.append(product)
                seen_asins.add(asin)
                batch_titles.add(t_tokens)
                hits += 1; new_count += 1
                fun_indicator = f" [fun={score:.2f}]" if score >= 0.5 else ""
                print(f"\n    + {title[:60]}{fun_indicator}")
            if new_count == 0: print("(no new)")
            else: print(f"    +{new_count}")
            time.sleep(0.3)
        print(f"  total: {hits}")

    print(f"\n  Phase 2 complete: {len(standard_candidates)} standard candidates")

    # Phase 3: Rating filter for standard products only (fun already filtered in Phase 1)
    print(f"\n{'─'*60}\n  PHASE 3: Standard Product Rating Filter\n  Standard >= {MIN_STAR_RATING}\u2606 / {MIN_REVIEW_COUNT} reviews\n{'─'*60}")

    rating_fetcher = os.path.join(os.path.dirname(__file__),'scripts','fetch_rating.py')

    # Scrape standard products
    if standard_candidates:
        if fun_candidates:
            print(f"  Cooldown 5s before scraping standard products...")
            time.sleep(5)
        scrape_batch(standard_candidates, "standard products", rating_fetcher)

    # Filter standard candidates and sort by quality (highest rated first)
    standard_passing = []
    for p in standard_candidates:
        rating = p.get("rating") or 0
        reviews = p.get("reviews_count") or 0
        if rating >= MIN_STAR_RATING and reviews >= MIN_REVIEW_COUNT:
            standard_passing.append(p)
            print(f"    PASS: {rating}\u2606 / {reviews} reviews | {p['title'][:60]}")
        else:
            print(f"    FAIL: {rating}\u2606 / {reviews} reviews | {p['title'][:50]}")

    # Sort passing standard products by rating + reviews so we pick the best
    # products for the site, not just whatever PAAPI returned first
    standard_passing.sort(key=lambda p: (p.get("rating") or 0) * 2000 + (p.get("reviews_count") or 0), reverse=True)

    # Build final curated list
    fun_slots = min(2, len(fun_passing))
    curated = []
    curated_asins = set()

    # ── Intra-batch diversity guard (category + brand + product-type) ──
    # Caps (see module constants) prevent adjacent products like 4 OTC health
    # items, 3 kitchen tools, or — the 2026-12-08 complaint — 2 Streamlights /
    # 3 lanterns. Counts apply BOTH to fun products added first AND standard
    # added second. Owner fix 2026-12-08: also <=1 product per BRAND and <=1 per
    # product TYPE per batch. Caps are title-derived (see _brand_of/_ptype) so
    # they bite even when a record's "category" field is null.
    brand_counts = {}
    type_counts = {}
    cat_counts = {}

    for p in fun_passing:
        if len(curated) >= fun_slots: break
        why = _cap_violation(p, brand_counts, type_counts, cat_counts)
        if why:
            print(f"  [cap] skipping fun product ({why}): {p['title'][:50]}")
            continue
        curated.append({
            "title":p["title"],"image":p["image"],
            "description":p["description"],"blurb":p["blurb"],
            "affiliate_url":p["affiliate_url"],"asin":p["asin"],
            "_found_in":p.get("_found_in","fun"),"_gift_fit":p.get("_gift_fit",0),
            "_fun_score":p.get("_fun_score",0),
            "_gift_score":p.get("_gift_score",0),
            "_utility_score":p.get("_utility_score",0),
            "_rating":p.get("rating"),"_reviews_count":p.get("reviews_count"),
        })
        curated_asins.add(p["asin"])
        _note_cap(p, brand_counts, type_counts, cat_counts)

    for p in standard_passing:
        if len(curated) >= total_target: break
        if p.get("asin") in curated_asins: continue
        why = _cap_violation(p, brand_counts, type_counts, cat_counts)
        if why:
            print(f"  [cap] skipping product ({why}): {p['title'][:50]}")
            continue
        curated.append({
            "title":p["title"],"image":p["image"],
            "description":p["description"],"blurb":p["blurb"],
            "affiliate_url":p["affiliate_url"],"asin":p["asin"],
            "_found_in":p.get("_found_in","standard"),"_gift_fit":p.get("_gift_fit",0),
            "_fun_score":p.get("_fun_score",0),
            "_gift_score":p.get("_gift_score",0),
            "_utility_score":p.get("_utility_score",0),
            "_rating":p.get("rating"),"_reviews_count":p.get("reviews_count"),
        })
        curated_asins.add(p["asin"])
        _note_cap(p, brand_counts, type_counts, cat_counts)

    # ── Top-up from the fun/gift pool (owner request 2026-12-08) ──
    # The classic build takes at most 2 fun/gift products and fills the rest
    # from standard category queries. On weeks where the standard pool is thin
    # (most standard hits miss the 4.5★/100 bar) that starves the batch and
    # forces a defer — exactly what the gift tier is meant to fix. So we top up
    # the remaining slots from fun_passing, using ONLY products that already
    # cleared the fun rating gate (4.3★/100, or the sliding novelty bar).
    # No quality gate is relaxed here.
    if len(curated) < total_target:
        _before = len(curated)
        for p in fun_passing:
            if len(curated) >= total_target: break
            if p.get("asin") in curated_asins: continue
            why = _cap_violation(p, brand_counts, type_counts, cat_counts)
            if why:
                continue
            curated.append({
                "title":p["title"],"image":p["image"],
                "description":p["description"],"blurb":p["blurb"],
                "affiliate_url":p["affiliate_url"],"asin":p["asin"],
                "_found_in":p.get("_found_in","fun"),"_gift_fit":p.get("_gift_fit",0),
                "_fun_score":p.get("_fun_score",0),
                "_gift_score":p.get("_gift_score",0),
                "_utility_score":p.get("_utility_score",0),
                "_rating":p.get("rating"),"_reviews_count":p.get("reviews_count"),
            })
            curated_asins.add(p["asin"])
            _note_cap(p, brand_counts, type_counts, cat_counts)
        if len(curated) > _before:
            print(f"  [top-up] filled +{len(curated) - _before} from fun/gift pool -> {len(curated)}/{total_target}")

    print(f"\n  After rating filter: {len(curated)}/{total_target} products")

    # ── Fun product enforcement: every batch needs at least 1 engaging product ──
    if fun_slots == 0 and standard_passing:
        # No fun products passed — pick the most interesting standard candidate
        # by fun_score as a fallback (still quality-gated by standard thresholds).
        best_fun = max(standard_passing, key=lambda p: p.get("_fun_score", 0) if p.get("asin") not in curated_asins else 0)
        if best_fun.get("_fun_score", 0) > 0.35:
            curated.insert(0, {
                "title": best_fun["title"], "image": best_fun["image"],
                "description": best_fun["description"], "blurb": best_fun["blurb"],
                "affiliate_url": best_fun["affiliate_url"], "asin": best_fun["asin"],
                "_found_in": best_fun.get("_found_in","standard"), "_gift_fit": best_fun.get("_gift_fit",0),
            })
            curated_asins.add(best_fun["asin"])
            print(f"  ⚡ Fun fallback: injected most interesting standard product [fun={best_fun.get('_fun_score',0):.2f}]")
        else:
            print(f"  ⚠️  No fun products AND no interesting standard candidates — batch may be flat")
    elif fun_slots == 0:
        print(f"  ⚠️  No fun products found — batch may lack engagement hooks")

    # ── Defensive cap pass (owner fixes 2026-12-07 / 2026-12-08): no code path
    # (fun picks, standard fill, or the fun-fallback injection above) may exceed
    # the per-batch brand / product-type / category caps. Subsumes the earlier
    # pet-only pass. Keeps first occurrence, drops later ones.
    if os.environ.get("WIG_RELAX_PASS_CAPS"):
        # Accumulation mode: within a single pass keep breadth (no type/brand
        # cap) so successive varied-term passes surface MORE families; the
        # strict <=1/type & <=1/brand guarantees are enforced on the FINAL
        # post-taste batch in save(). No shipped gate is relaxed.
        curated = _apply_batch_caps(curated, max_per_type=None, max_per_brand=None)
    else:
        curated = _apply_batch_caps(curated)

    # Enrichment: PAAPI prices
    if curated:
        print(f"\n  ENRICHMENT: PAAPI prices for {len(curated)} products")
        for asin in [p["asin"] for p in curated]:
            try:
                ed = api.get_item(asin)
                if ed and "error" not in ed and ed.get("price"):
                    for p in curated:
                        if p.get("asin") == asin:
                            p["price"] = ed["price"]
                            break
            except Exception as ee:
                print(f"  Warning: Enrichment failed for {asin}: {ee}")
            time.sleep(0.2)
        for p in curated:
            p.pop("asin", None)
        print(f"  Enrichment complete")

    print(f"\n  Final batch: {len(curated)} products (target {total_target})")
    if not curated:
        print("  No products passed rating filter!")
    return curated

def asin_from_url(url):
    """Extract ASIN from an affiliate URL for cross-iteration dedup."""
    if url and '/dp/' in url:
        return url.split('/dp/')[1].split('?')[0]
    return ''

def save(products):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # STEP 1: Auto-generate descriptions via LLM before saving
    # The pipeline previously relied on manual editing, which often got skipped.
    # Now we auto-generate so every curated product ships with real descriptions.
    print(f"\n{'='*60}")
    print(f"  GENERATING DESCRIPTIONS via LLM ({len(products)} products)")
    print(f"{'='*60}")
    
    llm_api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("LLM_API_KEY") or ""
    headers = {"Content-Type": "application/json"}
    llm_url = "https://openrouter.ai/api/v1/chat/completions"
    if llm_api_key:
        headers["Authorization"] = f"Bearer {llm_api_key}"
    
    def _build_prompt(chunk, offset):
        info = "\n".join(
            f"PRODUCT {i}: ${p.get('price','?')} — {p['title']}\n  ASIN: {asin_from_url(p.get('affiliate_url',''))}\n  Image: {p.get('image','')}"
            for i, p in enumerate(chunk, start=offset)
        )
        return f"""You are writing product descriptions for WorthItGoods.com, an honest product curation site.
Voice: direct, slightly irreverent, no hype. Use contractions.
Keep blurbs under 15 words and descriptions under 60 words.

For each product below, generate:
1. A one-line blurb (hook) — short, punchy, honest
2. A genuine "why it's worth it" description (2-4 sentences)

Format EXACTLY as:
PRODUCT [i]:
BLURB: <one line>
DESCRIPTION: <2-4 sentences>

---
{info}
"""

    def _parse_desc(text):
        current_idx = None
        for line in (text or "").split("\n"):
            m = re.match(r"PRODUCT\s+(\d+):", line)
            if m:
                current_idx = int(m.group(1))
                continue
            m = re.match(r"BLURB:\s*(.+)", line)
            if m and current_idx is not None and 0 <= current_idx < len(products):
                products[current_idx]["blurb"] = m.group(1).strip()
                continue
            m = re.match(r"DESCRIPTION:\s*(.+)", line)
            if m and current_idx is not None and 0 <= current_idx < len(products):
                if "description" not in products[current_idx] or "edit me" in str(products[current_idx].get("description","")):
                    products[current_idx]["description"] = m.group(1).strip()

    updated = 0
    # Model list: primary configurable, with a known-good non-reasoning fallback.
    # (2026-12-08: moonshotai/kimi-k3 is a REASONING model that returns
    # content=null when its token budget is spent on reasoning, silently
    # zeroing every batch at the validation gate. Prefer an instruct model and
    # fall back if a model yields null/empty content.)
    desc_models = [os.environ.get("WIG_DESC_MODEL", "deepseek/deepseek-chat"),
                   "deepseek/deepseek-chat",
                   "qwen/qwen-2.5-72b-instruct"]
    import urllib.request
    # Chunk small: a single call for a 20+ product batch exceeds the model's
    # output budget and silently truncates (only the first ~11 got descriptions,
    # so the validation gate dropped the rest — 2026-12-08 fix).
    DESC_CHUNK = 4
    for _start in range(0, len(products), DESC_CHUNK):
        _chunk = products[_start:_start + DESC_CHUNK]
        _prompt = _build_prompt(_chunk, _start)
        _ok = False
        for _model in desc_models:
            try:
                data_bytes = json.dumps({
                    "model": _model,
                    "messages": [{"role": "user", "content": _prompt}],
                    "max_tokens": 4000,
                }).encode()
                req = urllib.request.Request(llm_url, data=data_bytes, headers=headers, method="POST")
                resp = urllib.request.urlopen(req, timeout=180)
                llm_result = json.loads(resp.read())
                _content = (llm_result.get("choices", [{}])[0].get("message", {}) or {}).get("content")
                if _content and _content.strip():
                    _parse_desc(_content.strip())
                    print(f"  descriptions {_start + 1}-{_start + len(_chunk)} via {_model}")
                    _ok = True
                    break
                print(f"  desc model '{_model}' returned empty content; trying next")
            except Exception as e:
                print(f"  desc model '{_model}' failed: {e}")
        if not _ok:
            print(f"  chunk {_start + 1}-{_start + len(_chunk)}: no description generated")

    updated = sum(1 for p in products if "edit me" not in str(p.get("description","")) and "edit me" not in str(p.get("blurb","")))
    print(f"  Generated descriptions for {updated}/{len(products)} products")
    
    # ── Validation gate: runs AFTER description generation. (2026-11-17 fix:
    # it previously ran BEFORE, so every product still carrying the "edit me"
    # placeholder failed on title/description overlap and the weekly batch was
    # silently zeroed since the gate was introduced.)
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "scripts"))
    from validate_product_record import validate_products
    from curation_policy import fun_gate
    vres = validate_products(products, rejects_log=Path("logs/validation_rejects.log"))
    if vres["invalid"]:
        print(f"  Validation gate: dropped {len(vres['invalid'])} invalid product(s); see logs/validation_rejects.log")
        products = vres["valid"]
    if not products:
        try:
            import requests as _rq
            _tok = os.environ.get("TELEGRAM_WIG_BOT_TOKEN", "")
            if _tok:
                _rq.post(f"https://api.telegram.org/bot{_tok}/sendMessage",
                         json={"chat_id": os.environ.get("WIG_ALERT_CHAT_ID", "8645083973"),
                               "text": f"\u26a0\ufe0f WIG curation {date.today():%Y-%m-%d}: validation gate "
                                       f"dropped ALL candidates post-description \u2014 batch saved empty. "
                                       f"See logs/validation_rejects.log."},
                         timeout=10)
                print("  empty-batch Telegram alert sent")
        except Exception as _e:
            print(f"  empty-batch alert failed: {_e}")

    # ── Taste gate (2026-11-17): hard restock-block + LLM browse-appeal review.
    # Keyword boring lists alone shipped tongue-phones and battery 2-packs.
    products = fun_gate(products)

    # ── Final cross-batch diversity cap (owner 2026-12-08 v2) ──
    # Per-pass caps only guarantee <=1/type WITHIN a single pass; a multi-pass
    # accumulation could otherwise smuggle two books (one per pass). Re-apply the
    # brand/type/category caps to the WHOLE post-taste batch so <=1/type and
    # <=1/brand hold across ALL passes. Runs AFTER the taste gate so the kept
    # survivor of each family is a browse-worthy one, not a boring one.
    _pre_cap = len(products)
    products = _apply_batch_caps(products, keep_best=True)  # keep best-ranked per family/brand
    if len(products) != _pre_cap:
        print(f"  [final cap] {_pre_cap} -> {len(products)} after cross-pass diversity caps")

    # STEP 2: Assign badges (Hidden Gem / Under $10) based on fun_score + price
    try:
        import importlib.util
        badge_path = os.path.join(os.path.dirname(__file__), 'scripts', 'add_badges.py')
        spec = importlib.util.spec_from_file_location('add_badges', badge_path)
        badge_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(badge_mod)
        badge_stats = badge_mod.process_products(products)
        badged = badge_stats.get('hidden_gem', 0) + badge_stats.get('under_10', 0)
        if badged > 0:
            print(f"  Badges assigned: {badged}/{len(products)} ({badge_stats.get('hidden_gem',0)} Hidden Gems, {badge_stats.get('under_10',0)} Under $10)")
    except Exception as be:
        print(f"  Badge assignment skipped: {be}")
    
    # STEP 3: Write the curated batch file
    with open(OUTPUT_FILE, "w") as f:
        json.dump(products, f, indent=2)
    print(f"\nSaved {len(products)} products to {OUTPUT_FILE}")
    print(f"Descriptions {'auto-generated' if updated else 'need editing'} — run ./add_batch.sh {OUTPUT_FILE} to merge")

def defer_partial_batch(output_file):
    """Move a below-minimum checkpoint aside so publishers skip it (owner fix 2026-12-07).

    A rate-limited run that only surfaced a handful of candidates must not
    overwrite the site with a thin batch; the partial file is renamed so
    add_batch.sh / the publisher never pick it up, and the next scheduled run
    starts clean.
    """
    try:
        if Path(output_file).exists():
            deferred = Path(str(output_file) + ".deferred")
            os.replace(str(output_file), str(deferred))
            print(f"  [defer] partial batch -> {deferred.name} (not committed)")
            return str(deferred)
    except Exception as e:
        print(f"  [defer] could not defer partial batch: {e}")
    return None


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=2)
    parser.add_argument("--min-target", type=int, default=14,
                        help="Keep iterating until we have at least this many products (default 8)")
    parser.add_argument("--selftest", action="store_true",
                        help="Run the offline diversity-cap dry-run and exit (no API calls)")
    args = parser.parse_args()

    # Offline dry-run: prove the brand/type caps bite without touching PAAPI.
    if args.selftest:
        return _selftest()

    # TOP-UP LOOP: run up to 3 curation passes. Each pass searches ALL 9
    # categories with a slightly deeper per-category target (2 -> 3 -> 4).
    # Rating/review thresholds NEVER relax — we only dig for more candidates
    # that still clear the same 4.5*/100 (standard) / 4.3*/100 (fun) bars.
    # Weekly floor: net ~10-12 products land after dedup/variety/validation
    # trims (~20-30% raw loss), so raw target floors at 14 regardless of the
    # CLI arg — callers can ask for MORE, never less. Gates never relax.
    args.min_target = max(args.min_target, 14)
    max_passes = 5
    all_products = []
    all_asins = set()

    # CHECKPOINT/RESUME (2026-12-02, owner-approved): weekly runs were losing
    # ALL pass work on exec timeout because the batch file only materialized in
    # save() at the very end. Each pass now checkpoints atomically; a re-run
    # of the exact same command resumes from today's file and keeps digging.
    def _checkpoint(products):
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        tmp = Path(str(OUTPUT_FILE) + ".part")
        with open(tmp, "w") as tf:
            json.dump(products, tf, indent=2)
        os.replace(str(tmp), str(OUTPUT_FILE))
        print(f"  [checkpoint] {len(products)} products -> {OUTPUT_FILE.name}")

    if OUTPUT_FILE.exists():
        try:
            _ck = json.load(open(OUTPUT_FILE))
            if isinstance(_ck, list) and _ck:
                for p in _ck:
                    _a = asin_from_url(p.get("affiliate_url", ""))
                    if _a and _a in all_asins:
                        continue
                    all_products.append(p)
                    if _a:
                        all_asins.add(_a)
                print(f"[resume] loaded {len(all_products)} checkpointed products from {OUTPUT_FILE.name}")
                if len(all_products) >= args.min_target:
                    print(f"[resume] target already met ({len(all_products)} >= {args.min_target}); skipping to save()")
                    max_passes = 0
        except Exception as _e:
            print(f"  [resume] checkpoint unreadable ({_e}); starting fresh")
            all_products, all_asins = [], set()

    for attempt in range(max_passes):
        count = args.count + attempt
        print(f"\n{'='*60}")
        print(f"  CURATION PASS {attempt + 1}/{max_passes} (count_per_category={count})")
        print(f"{'='*60}")
        try:
            products = curate_products(count_per_category=count, exclude_asins=all_asins, pass_index=attempt)
        except Exception as e:
            print(f"\N{cross mark} Pass {attempt+1}/{max_passes} failed: {e}")
            if attempt < max_passes - 1:
                time.sleep(30)
            continue

        if not products:
            print(f"\N{cross mark} Pass {attempt+1}/{max_passes}: No products passed filter")
            if attempt < max_passes - 1:
                time.sleep(30)
            continue

        new_count = 0
        for p in products:
            asin = asin_from_url(p.get("affiliate_url", ""))
            if asin and asin in all_asins:
                continue
            all_products.append(p)
            if asin:
                all_asins.add(asin)
            new_count += 1
        print(f"\N{check mark} Pass {attempt+1}: {new_count} new products (running total {len(all_products)})")
        _checkpoint(all_products)

        if len(all_products) >= args.min_target:
            print(f"\n\N{check mark} Reached target ({len(all_products)} >= {args.min_target}). Stopping early.")
            break
        if attempt < max_passes - 1:
            wait = 30 * (attempt + 1)
            print(f"  Only {len(all_products)}/{args.min_target} — digging deeper in {wait}s (count -> {count + 1})...")
            time.sleep(wait)

    # ── FULL-BATCH GUARD (owner fix 2026-12-07) ──
    # A rate-limited run (429s starving the candidate pool) that yields fewer
    # than min_target products is ABORTED and DEFERRED to the next run instead
    # of committing a thin batch (the 2026-12-01 run committed just 2 products).
    if len(all_products) < args.min_target:
        print(f"\N{cross mark} THIN BATCH GUARD: {len(all_products)} products < min_target "
              f"{args.min_target} — ABORTING (no commit), deferring to next run.")
        defer_partial_batch(OUTPUT_FILE)
        try:
            import requests as _rq
            _tok = os.environ.get("TELEGRAM_WIG_BOT_TOKEN", "")
            if _tok:
                _rq.post(f"https://api.telegram.org/bot{_tok}/sendMessage",
                         json={"chat_id": os.environ.get("WIG_ALERT_CHAT_ID", "8645083973"),
                               "text": f"\u26a0\ufe0f WIG weekly curation {date.today():%Y-%m-%d}: only "
                                       f"{len(all_products)} products (< min {args.min_target}) after all "
                                       f"passes \u2014 likely PAAPI rate-limiting. Batch NOT committed; "
                                       f"deferred to next run. Check API quota/keys.",
                               "disable_web_page_preview": True}, timeout=10)
                print("  thin-batch Telegram alert sent")
        except Exception as _e:
            print(f"  thin-batch alert failed: {_e}")
        return 1

    if all_products:
        save(all_products)
        print(f"\N{check mark} Curation complete: {len(all_products)} products")
        return 0
    print("\N{cross mark} No products found after all passes.")
    try:
        import requests as _rq
        _tok = os.environ.get("TELEGRAM_WIG_BOT_TOKEN", "")
        if _tok:
            _rq.post(f"https://api.telegram.org/bot{_tok}/sendMessage",
                     json={"chat_id": os.environ.get("WIG_ALERT_CHAT_ID", "8645083973"),
                           "text": f"\u26a0\ufe0f WIG weekly curation {date.today():%Y-%m-%d}: 0 new products "
                                   f"after all passes (min-target {getattr(args, 'min_target', '?')}). Site NOT "
                                   f"updated \u2014 check PAAPI/gates. (loud-zero alert added 2026-11-17 so "
                                   f"silent no-op weeks can't recur)",
                           "disable_web_page_preview": True}, timeout=10)
            print("  loud-zero Telegram alert sent")
    except Exception as _e:
        print(f"  loud-zero alert failed: {_e}")
    return 1

if __name__ == "__main__":
    sys.exit(main())