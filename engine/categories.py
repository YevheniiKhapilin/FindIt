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
GROUPS = {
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
