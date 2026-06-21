"""
Location Normalization Engine.

CAP source files store fragmented location values ("Dist Pune", "PCMC",
"Talegaon", "Pune City", "Mumbai Suburban"…). This module maps every raw value
to a single clean canonical city/region so the Student Profile only ever shows
clean options, while colleges from nearby towns/sub-regions are still included.

The raw value is preserved separately in the DB (institutes.city); the
normalized value goes in institutes.normalized_city.
"""
from __future__ import annotations

import re
from typing import Dict, List

# Canonical city list shown in the dropdown (order preserved in the UI).
CANONICAL: List[str] = [
    "Pune", "Mumbai", "Navi Mumbai", "Thane", "Nashik", "Nagpur", "Aurangabad",
    "Kolhapur", "Ahmednagar", "Jalgaon", "Solapur", "Sangli", "Satara",
    "Amravati", "Akola", "Nanded", "Latur", "Dhule", "Chandrapur",
]

# Canonical -> distinctive sub-region / alias keywords (lowercase, >=3 chars).
CITY_ALIASES: Dict[str, List[str]] = {
    "Pune": ["pune", "pimpri", "chinchwad", "pcmc", "talegaon", "chakan",
             "hinjewadi", "hinjawadi", "wagholi", "akurdi", "nigdi", "bhosari",
             "baramati", "shirur", "lonavala", "lonavla", "daund", "indapur",
             "junnar", "maval", "mulshi", "khed", "bhor", "ambegaon", "purandar",
             "saswad", "varale", "lavale", "kondhwa", "katraj", "hadapsar",
             "kharadi", "balewadi", "warje", "dhayari", "ravet", "moshi", "dehu",
             "alandi", "manjari", "pirangut", "narhe", "pisoli", "avasari",
             "someshwar", "sasewadi", "haveli", "dumbarwadi", "kuran", "uruli",
             "urawade", "sus", "mahalunge", "nanded city", "pirangut", "vadgaon",
             "wadgaon", "ambethan", "rajgurunagar", "nere", "kanhe"],
    "Mumbai": ["mumbai", "andheri", "bandra", "dadar", "borivali", "kurla",
               "goregaon", "malad", "mulund", "ghatkopar", "chembur", "sion",
               "worli", "colaba", "byculla", "vile parle", "santacruz",
               "kandivali", "dahisar", "powai", "vikhroli", "matunga", "parel",
               "fort", "churchgate", "wadala", "mahim", "kalina"],
    "Navi Mumbai": ["navi mumbai", "vashi", "nerul", "belapur", "kharghar",
                    "panvel", "airoli", "ghansoli", "kopar khairane", "sanpada",
                    "turbhe", "kamothe", "kalamboli", "taloja", "ulwe",
                    "dronagiri", "seawoods", "rabale", "juinagar"],
    "Thane": ["thane", "kalyan", "dombivli", "dombivali", "ambernath",
              "badlapur", "ulhasnagar", "bhiwandi", "mira road", "bhayandar",
              "mira-bhayandar", "mira bhayandar", "murbad", "shahapur",
              "vasai", "virar", "nala sopara", "nalasopara", "palghar", "boisar"],
    "Nashik": ["nashik", "nasik", "sinnar", "igatpuri", "dindori", "malegaon",
               "manmad", "niphad", "yeola", "satana", "kalwan", "deolali",
               "ozar", "trimbak", "nashik road", "chandwad", "nandgaon"],
    "Nagpur": ["nagpur", "kamptee", "hingna", "katol", "ramtek", "umred",
               "butibori", "koradi", "kalmeshwar", "saoner", "mauda", "narkhed"],
    "Aurangabad": ["aurangabad", "chhatrapati sambhajinagar", "sambhajinagar",
                   "paithan", "gangapur", "vaijapur", "kannad", "sillod",
                   "waluj", "khuldabad", "phulambri"],
    "Kolhapur": ["kolhapur", "ichalkaranji", "gokulshirgaon", "kagal",
                 "hatkanangale", "shirol", "panhala", "gadhinglaj", "jaysingpur",
                 "warananagar", "shiroli", "rukadi"],
    "Ahmednagar": ["ahmednagar", "ahilyanagar", "shrirampur", "sangamner",
                   "kopargaon", "rahuri", "rahata", "shirdi", "shevgaon",
                   "pathardi", "newasa", "akole", "parner", "loni", "pravaranagar",
                   "nepti", "vilad", "savedi"],
    "Jalgaon": ["jalgaon", "bhusawal", "amalner", "chalisgaon", "pachora",
                "jamner", "chopda", "faizpur", "raver", "yawal", "bhadgaon"],
    "Solapur": ["solapur", "sholapur", "pandharpur", "barshi", "akkalkot",
                "mangalwedha", "karmala", "madha", "mohol", "kurduwadi",
                "akluj", "sangola", "paniv", "mohol"],
    "Sangli": ["sangli", "miraj", "kupwad", "tasgaon", "vita", "islampur",
               "ashta", "palus", "kavathe mahankal", "jath", "shirala"],
    "Satara": ["satara", "karad", "phaltan", "wai", "koregaon", "mahabaleshwar",
               "panchgani", "rahimatpur", "vaduj", "dahiwadi", "khatav", "patan"],
    "Amravati": ["amravati", "achalpur", "paratwada", "anjangaon", "daryapur",
                 "morshi", "warud", "chandur", "dharni", "badnera"],
    "Akola": ["akola", "akot", "balapur", "murtizapur", "telhara", "patur",
              "barshitakli"],
    "Nanded": ["nanded", "deglur", "biloli", "kandhar", "mukhed", "hadgaon",
               "kinwat", "dharmabad", "bhokar", "ardhapur"],
    "Latur": ["latur", "udgir", "ausa", "nilanga", "ahmedpur", "chakur",
              "renapur", "deoni", "jalkot"],
    "Dhule": ["dhule", "dhulia", "sakri", "shirpur", "sindkheda", "dondaicha"],
    "Chandrapur": ["chandrapur", "ballarpur", "chimur", "warora", "bhadravati",
                   "bhadrawati", "rajura", "mul", "brahmapuri", "gondpipri"],
    "Kolhapur_extra": [],  # placeholder kept for clarity; real Kolhapur above
}

# Remaining Maharashtra districts (not in the featured-20 list, but real places
# with colleges). Mapping their towns/variants here collapses the long tail into
# clean district labels instead of dozens of village names. Appended AFTER the
# canonical cities so canonical aliases win on any overlap.
_DISTRICT_ALIASES: Dict[str, List[str]] = {
    "Nandurbar": ["nandurbar", "nadurbar", "akkalkuwa", "navapur", "shahada", "taloda"],
    "Beed": ["beed", "ambejogai", "georai", "parli", "majalgaon", "ashti", "kaij"],
    "Jalna": ["jalna", "ambad", "partur", "bhokardan", "ghansawangi", "badnapur"],
    "Parbhani": ["parbhani", "gangakhed", "jintur", "selu", "pathri", "manwath"],
    "Dharashiv": ["dharashiv", "osmanabad", "tuljapur", "omerga", "paranda", "kalamb"],
    "Buldhana": ["buldhana", "khamgaon", "shegaon", "malkapur", "chikhli",
                 "deulgaon", "mehkar", "nandura", "sindkhed"],
    "Washim": ["washim", "risod", "mangrulpir", "karanja", "manora"],
    "Yavatmal": ["yavatmal", "pusad", "wani", "darwha", "pandharkawda", "ghatanji",
                 "umarkhed", "digras"],
    "Wardha": ["wardha", "sevagram", "hinganghat", "arvi", "pulgaon", "deoli", "samudrapur"],
    "Bhandara": ["bhandara", "tumsar", "sakoli", "pauni", "lakhandur", "mohadi"],
    "Gondia": ["gondia", "tirora", "amgaon", "deori", "sadak arjuni"],
    "Gadchiroli": ["gadchiroli", "desaiganj", "aheri", "chamorshi", "armori", "wadsa"],
    "Ratnagiri": ["ratnagiri", "chiplun", "dapoli", "sangameshwar", "rajapur",
                  "guhagar", "lanja", "khed ratnagiri"],
    "Sindhudurg": ["sindhudurg", "kankavli", "kudal", "sawantwadi", "vengurla",
                   "malvan", "devgad", "oros", "kankavali"],
    "Raigad": ["raigad", "karjat", "khalapur", "lonere", "pen", "alibag", "mahad",
               "roha", "mangaon", "khopoli", "murud", "uran", "mhasla"],
    "Hingoli": ["hingoli", "basmath", "kalamnuri", "sengaon", "aundha"],
    "Palghar": ["palghar", "boisar", "dahanu", "jawhar", "vada", "mokhada", "talasari"],
}
for _k, _v in _DISTRICT_ALIASES.items():
    CITY_ALIASES.setdefault(_k, _v)
CITY_ALIASES.pop("Kolhapur_extra", None)
CITY_ALIASES["Kolhapur"].extend(["yadrav", "yedrav", "vadgaon kolhapur"])

# Tokens to strip before matching (administrative qualifiers).
_NOISE = re.compile(
    r"\b(district|dist|distt|city|taluka|tahsil|tahasil|tal|rural|urban|"
    r"suburban|mahanagarpalika|municipal|corporation|m\s*corp|mc|"
    r"nagar parishad|np|division|region|maharashtra|m\.?s\.?|"
    r"khurd|budruk|bk|mouza|village|post)\b",
    re.IGNORECASE,
)
# Canonical names sorted longest-first so "Navi Mumbai" wins over "Mumbai".
_CANON_BY_LEN = sorted(CANONICAL, key=len, reverse=True)


def _clean(raw: str) -> str:
    s = (raw or "").lower()
    s = re.sub(r"[.,;:/\\()\-]", " ", s)
    s = _NOISE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def normalize(raw: str) -> str | None:
    """Map a raw location string to a clean canonical city.

    Unknown locations are returned title-cased (cleaned) rather than dropped, so
    far-flung towns still get a single consistent label instead of duplicates.
    """
    if not raw or not str(raw).strip():
        return None
    s = _clean(str(raw))
    if not s:
        return None
    # reject pincodes / pure-numeric / no-alpha tokens that leak from name parsing
    if not re.search(r"[a-z]", s) or re.fullmatch(r"\d[\d\s]*", s):
        return None

    # 1) exact canonical match
    for canon in CANONICAL:
        if s == canon.lower():
            return canon

    # 2) alias keyword (substring) match — most specific keywords are distinctive
    for canon, kws in CITY_ALIASES.items():
        for kw in kws:
            if re.search(rf"\b{re.escape(kw)}\b", s):
                return canon

    # 3) contains a canonical name (longest-first to prefer "Navi Mumbai")
    for canon in _CANON_BY_LEN:
        if canon.lower() in s:
            return canon

    # 4) fallback: clean, title-cased original
    return s.title()


def search_aliases() -> Dict[str, List[str]]:
    """Canonical -> alias keywords, for alias-aware search in the UI."""
    return CITY_ALIASES


def order_key(city: str) -> int:
    """Sort helper: canonical cities first (in list order), then others A-Z."""
    try:
        return CANONICAL.index(city)
    except ValueError:
        return len(CANONICAL) + 1
