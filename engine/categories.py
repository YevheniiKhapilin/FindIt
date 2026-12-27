"""Common search terms that cover multiple LVIS proposal labels."""

CARS = ("car", "cab", "convertible", "minivan", "race car", "police cruiser")
TRUCKS = ("truck", "pickup truck", "tow truck", "trailer truck", "garbage truck")
BUSES = ("bus", "school bus")
BOATS = ("boat", "river boat", "houseboat", "sailboat", "canoe", "kayak", "motorboat")
PLANES = ("airplane", "jet plane", "seaplane")
TRAINS = ("train", "bullet train")
ROAD = (
    "motor vehicle",
    "ambulance",
    "fire engine",
    "van",
    "taxi",
    "motorcycle",
    "motor scooter",
    "dirt bike",
    "camper",
    *CARS,
    *TRUCKS,
    *BUSES,
)
AUDIO = ("headphone", "headset", "earphone", "earpiece")
GROUPS = {
    "headphone": AUDIO,
    "headset": AUDIO,
    "earphone": AUDIO,
    "phone": ("cellular telephone", "telephone"),
    "camera": ("camera", "camcorder"),
    "box": (
        "box",
        "carton",
        "crate",
        "pencil box",
        "cigar box",
        "hatbox",
        "toolbox",
        "matchbox",
    ),
    "car": CARS,
    "truck": TRUCKS,
    "bus": BUSES,
    "airplane": PLANES,
    "train": TRAINS,
    "boat": BOATS,
    "motor vehicle": ROAD,
    "vehicle": (*ROAD, "bicycle", "helicopter", *BOATS, *PLANES, *TRAINS),
}
TERMS = {
    "laptop": "laptop computer",
    "laptops": "laptop computer",
    "phones": "phone",
    "smartphone": "cellular telephone",
    "cell phone": "cellular telephone",
    "computer monitor": "monitor",
    "earbuds": "earphone",
    "earbud": "earphone",
    "earphones": "earphone",
    "sunglass": "sunglasses",
    "head phones": "headphone",
    "boxes": "box",
    "buses": "bus",
    "automobile": "car",
    "motorbike": "motorcycle",
    "vehicles": "vehicle",
    "lorry": "truck",
    "plane": "airplane",
}


def proposals(name, aliases):
    key = TERMS.get(name, name)
    if key not in GROUPS and key not in aliases and key.endswith("s"):
        key = key[:-1]
    return tuple(word for word in GROUPS.get(key, (key,)) if word in aliases)


# These items often occupy only a small fraction of a cluttered desk.
DESK_ITEMS = frozenset(
    (
        "headphone",
        "headset",
        "earphone",
        "laptop computer",
        "monitor",
        "camera",
        "sunglasses",
        "cellular telephone",
        "computer keyboard",
    )
)
