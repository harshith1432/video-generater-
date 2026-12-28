"""The names of the ready-made drawings, and the line that tells the video model which of them fit its scene. No Manim here."""
import json
import re
from pathlib import Path

NAMES = json.loads((Path(__file__).resolve().parent / "icons.json").read_text(encoding="utf-8"))  # every name -> its picture
OWN = {  # drawn by code in icons.py
    "glass": ["glass of water", "water glass", "tumbler", "drinking glass", "empty glass"], "pizza": ["whole pizza"], "leaf": ["green leaf", "leaves"],
    "cell": ["animal cell", "plant cell", "living cell"], "road": ["street", "way", "path"], "bottle": ["water bottle", "bottle of water", "plastic bottle", "glass bottle"],
    "beaker": ["measuring cup", "measuring glass"], "table": ["desk", "wooden table", "bench"], "shelf": ["bookshelf", "rack", "shelves"], "blackboard": ["board", "chalkboard", "whiteboard", "school board"],
    "spring": ["coil", "metal spring"], "pendulum": ["swinging pendulum", "swing"], "tap": ["faucet", "water tap"], "weight": ["mass", "kilogram", "load"], "switch": ["light switch", "electric switch"],
    "fan": ["electric fan"], "pulley": [], "ramp": ["inclined plane", "slope"], "cupboard": ["wardrobe", "locker", "almirah"], "fridge": ["refrigerator"],
    "seed": ["seeds", "bean", "grain of seed"], "calculator": ["pocket calculator"], "virus": ["viruses"], "flask": ["conical flask", "chemical flask", "erlenmeyer flask"],
    "bag": ["paper bag", "shopping bag", "carry bag"], "bridge": ["stone bridge", "arch bridge"], "ball": ["red ball", "rubber ball"], "wall": ["brick wall", "stone wall"], "lake": ["pond", "reservoir"], "river": ["stream"], "straw": ["drinking straw", "straw in a glass", "straw in water"],
    "stack of coins": ["coin stack", "pile of coins", "pile of money"], "soil": ["ground", "earth with grass", "mud"],
    "sugar": ["sugar cube", "sugar cubes", "sugar grain", "jaggery"], "sack": ["fertilizer", "sack of grain", "sack of fertilizer", "cement"], "chip": ["cpu", "processor", "computer chip", "microchip", "gpu"],
    "server": ["data center", "server rack", "web server"], "code": ["code editor", "terminal", "source code", "code window", "command line", "python code", "script window"], "pipe": ["water pipe", "drain pipe", "pipeline", "tube"],
    "canal": ["water canal", "irrigation canal"], "samosa": ["samosas"], "laddu": ["laddus", "ladoo", "ladoos"], "coal": ["charcoal", "lump of coal"], "molecule": ["molecules", "water molecule"], "forest": ["woods", "jungle", "trees together"],
    "stall": ["tea stall", "street stall", "market stall", "food stall"], "spices": ["spice", "spice box", "masala", "turmeric", "cumin"], "stove": ["gas stove", "burner"], "wire": ["copper wire", "electric wire", "cable"],
    "cloth": ["fabric", "silk", "cloths", "textile"], "fingerprint": ["thumbprint", "finger print"], "memory chip": ["memory", "computer memory", "ram", "ram stick", "memory stick"], "network": ["computer network", "networks of computers"], "mouse pointer": ["cursor", "mouse cursor", "mouse click", "click"],
    "web link": ["link", "hyperlink", "suspicious link", "url", "web address", "bad link"], "web page": ["webpage", "browser", "browser window", "website"], "error message": ["error", "error window", "crash report"],
    "deleted folder": ["lost folder", "deleted file", "deleted files", "lost file", "folder with a cross"], "barrier tape": ["barrier", "crime scene tape", "police tape", "crime scene", "cordon"], "unplugged cable": ["pulled cable", "disconnected cable", "cut cable", "pulled out cable"],
    "binary code": ["binary", "bits", "bit", "digital data", "data", "ones and zeros"], "hash code": ["hash", "hash value", "checksum", "digital fingerprint"], "photo": ["photograph", "printed photo", "snapshot"], "arrow": ["right arrow"], "sand": ["pile of sand", "sand dune", "sand pile"],
    "farm field": ["field", "crop field", "farmland", "farm land", "plot of land", "land"], "river bank": ["riverbank", "bank of the river", "bank of a river"], "blank book": ["empty book", "empty notebook", "blank page"], "computer switched off": ["black screen", "empty screen", "blank screen", "switched off computer", "computer off"],
    "power button": ["restart button", "start button", "restart"], "data table": ["spreadsheet", "dataframe", "table of data", "rows and columns"], "sun rays": ["sunrays", "sun ray", "ray of light", "rays of light", "light rays", "light ray", "sunbeam", "sunbeams", "radiation", "shortwave radiation"],
    "locked file": ["encrypted file", "locked document", "encrypted files", "locked data"], "hard disk": ["hard drive", "external drive", "usb drive", "usb stick", "drive", "disk", "backup", "backup drive", "storage"], "network cable": ["ethernet cable", "internet cable", "lan cable"],
    "explosion": ["chaos", "big mess"], "station": ["train station", "railway station"], "gold medal": ["first place medal"], "silver medal": ["second place medal"], "bronze medal": ["third place medal"], "silver coin": ["silver coins", "silver"], "letters": ["alphabet", "characters", "string of letters", "word"], "numbers": ["digits", "number", "digit"],
    "cycle": ["circular arrows", "loop", "repeat", "cycle arrows"], "spiral": ["swirl", "vortex", "whirlpool", "corkscrew"], "steam": ["vapour", "vapor", "water vapour", "water vapor"], "pot lid": ["lid"], "podium": ["winners podium"], "stool": ["wooden stool", "empty stool"], "watering can": [], "pipette": ["dropper", "medicine dropper", "serum"],
    "left arrow": ["arrow left", "arrow to the left"], "up arrow": ["upward arrow", "arrow up"], "down arrow": ["downward arrow", "arrow down"], "diagonal arrow": ["diagonal path", "slanted arrow", "diagonal line"], "times sign": ["multiplication sign", "multiplication", "multiply sign", "multiply"], "equals sign": ["equal sign"], "eye wash station": ["eye wash", "eyewash", "eyewash station"],
    "chat message": ["message", "text message", "chat"], "database": ["data store"], "gold": ["gold bar", "gold bars"], "solar panel": ["solar panels", "solar cell"], "blood vessel": ["artery", "vein", "blood vessels"],
}  # fmt: skip
NAMES |= {x: name for name, others in OWN.items() for x in (name, *others)}
NAMES |= {x: name for name, others in {  # other names for ready-made pictures, and names that had led to a wrong one
    "unlocked": ["broken lock", "open padlock", "unlocked lock"], "plant": ["flower pot", "flowerpot", "plant pot"], "school": ["school building"], "web page": ["pop-up", "popup", "pop-up window", "popup window", "app window"], "plus": ["plus sign", "addition sign", "addition"],
    "clipboard": ["medical chart", "patient chart", "patients chart", "patient s chart", "instruction card", "recipe card", "note card", "index card", "guest list"], "canned food": ["tin", "tin can"]}.items() for x in others}  # fmt: skip
# These words usually mean something else in the description of a scene, so they are not offered. A scene can still ask for them.
OTHER_SENSE = set(
    "way path slope board load mass weight table swing coil ground box list map note notes card drop face head figure page document sheet paper file "
    "correct yes no wrong question goal air sound class team bill bolt tube print sweet drink engine vessel light signal pan plate dish net screen monitor "
    "tower office power chart graph target pin location tick cross writing letter letters peak crop grain cap king record stone nut key chain ring spark "
    "wave waves air brush change orange cell switch star folder ruler scale scales balance check mark flag school fan link signal cash pointer arm track line wall water box boxes fly seal plus minus link document cooking crash impact blast voice court boss station barrel lift growth security protection defence fog mist stream infinity controls settings actor signals bookmark straw court bat meal degree cycle arrow sand field land data memory error restart click bit bits hash record photo browser radiation chat binary".split()
)


COLOUR_WORDS = set("red blue green yellow orange purple pink white grey gray brown black golden gold".split())  # as in icons.py


def words_of(name: str) -> list[str]:
    """OpenBook, open_book and "an open book" are the same."""
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", str(name).strip())
    return re.sub(r"[^a-z\- ]+", " ", name.replace("_", " ").lower()).split()


def known(words: list[str]) -> str | None:
    """The drawing for exactly these words, also in the plural, or in the singular."""
    text = " ".join(words)
    forms = [text, re.sub(r"s$", "", text), re.sub(r"es$", "", text), re.sub(r"ies$", "y", text), re.sub(r"ves$", "f", text), text + "s"]
    return next((NAMES[x] for x in forms if x in NAMES), None)


def uncoloured(words: list[str]) -> list[str]:
    """red car is a car: icons.py paints it. A colour alone stays."""
    words = [w.lower() for w in words]
    return words[1:] if len(words) > 1 and words[0] in COLOUR_WORDS else words


def mentioned(text: str, most: int = 6) -> list[str]:
    """The drawings whose names are in a text, in its order. The longest name wins: "balance scale", not "scale"."""
    found: list[str] = []
    for part in re.split(r"[.,;:!?()\"\n]+", text):
        words, i = words_of(part), 0
        while i < len(words):
            for n in (4, 3, 2, 1):
                name = known(words[i : i + n]) if i + n <= len(words) else None
                if name and (n > 1 or not {words[i], re.sub(r"s$", "", words[i])} & OTHER_SENSE):
                    if name not in found:
                        found.append(name)
                    i += n - 1
                    break
            i += 1
    return found[:most]


def asked(text: str) -> list[tuple[str, str]]:
    """Every "icon: jar" of a lesson plan: the words as they stand there, and the name."""
    found = []
    for hit in re.finditer(r"\b[Ii]con: *(?=([A-Za-z]+(?: [A-Za-z]+){0,3}))", text):  # only looks ahead, so "icon: jar and an icon: ball" gives both
        words = hit[1].split()
        n = next((n for n in range(len(words), 0, -1) if known(uncoloured(words[:n])) or " ".join(words[:n]).lower() in NAMES), 1)  # the longest: "orange car" is not an orange
        name = " ".join(words[:n])
        found.append((text[hit.start() : hit.start(1)] + name, name))
    return found


def ready(request: str) -> str:
    """The request as the video model gets it: "icon: jar" becomes Icon("jar"), and the last line explains Icon."""
    if "Icon(" in request:
        return request
    line = hint(request)
    for words, name in sorted(asked(request), key=lambda x: -len(x[0])):
        request = re.sub(re.escape(words) + r"\b", f'Icon("{name}")', request)
    return f"{request}\n{line}".strip()


def hint(text: str) -> str:
    """One line for the end of a request. Empty when no drawing fits."""
    names = list(dict.fromkeys(name for _, name in asked(text))) or mentioned(text)
    if not names:
        return ""
    calls = ", ".join(f'Icon("{x}")' for x in names)
    return f"Ready-made drawings you can use: {calls}. Each is one object, 2 units high, with nothing written on it: move and scale it like a Square, and use Text for words. Do not import or define Icon."
