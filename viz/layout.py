"""Hand-placed compact village layout (illustration only; not the engine coordinates).

LAYOUT is {landmark_id: (x, z, facing)} on the 240 grid, built from offsets around the plaza at (C, C).
Facing is radians about y: 0 = door toward +z (the default camera).
N is walls per side for buildings; FOOT gives each landmark's footprint half-extents (x, z).
"""
C = 120
_REL = {
    "central_plaza": (0, 0, 0), "agent_billboard": (0, 0, 0),
    "town_hall": (0, -14, 0),
    "central_bank": (-14, -9, 0), "agent_techhub": (-14, 3, 0), "bean_and_brew_charging_station": (-14, 15, 0),
    "police_station": (14, -9, 0), "public_library": (14, 3, 0),
    "fitlife_club": (14, -22, 0), "bookworm": (-30, 30, 0),
    "community_garden": (21, -36, 0), "central_park": (0, 30, 0), "riverside_park": (21, 32, 0),
    "victory_arch": (0, -34, 0), "sky_wheel": (-24, -40, 0),
}
for _i, _z in enumerate((-28, -19, -10, -1, 8), 1):
    _REL[f"{_i}_birch_row"] = (-32, _z, 0)
for _i, _z in enumerate((-21, -12, -3, 6, 15), 1):
    _REL[f"{_i}_maple_row"] = (25, _z, 0)
LAYOUT = {k: (C + x, C + z, f) for k, (x, z, f) in _REL.items()}

N = {"town_hall": 4, "police_station": 3, "bean_and_brew_charging_station": 3, "public_library": 3,
     "central_bank": 3, "agent_techhub": 3, "bookworm": 3, "fitlife_club": 3}
N.update({k: 2 for k in LAYOUT if k.endswith("_row")})
GREEN = ("central_park", "riverside_park", "community_garden")
_OTHER = {"central_plaza": (8, 8), "agent_billboard": (2, 1), "victory_arch": (3.5, 1.5), "sky_wheel": (12, 1.5)}


def footprint(name):
    """Half-extents (x, z); a building's roof overhangs its walls by about 1.1."""
    if name in N:
        return (N[name] + 1.1,) * 2
    return (7, 7) if name in GREEN else _OTHER[name]
