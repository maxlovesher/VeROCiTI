"""
plates.py - synthetic Indian number plates and a simulated OCR channel.
=======================================================================
Used only to drive the simulator and the threshold calibration. Nothing here is real ANPR
performance: results produced with this channel must be reported as *simulated observations*
(paper V-C), never as plate-reading accuracy.

Plate format (Odisha private/commercial): 2 letters, 2 digits, 2 letters, 4 digits,
e.g. OD02AB1234. FORMAT gives the character class each position must hold.
(prototype/simulate.py has a random_plate() too, but it uses the global unseeded RNG and
variable-length series, so it can't drive reproducible experiments.)
"""

import random
import string
from typing import List, Optional, Tuple

FORMAT = "LLDDLLDDDD"
LETTERS = string.ascii_uppercase
DIGITS = string.digits
# Visually confusable characters (letters and digits OCR commonly swaps).
CONFUSABLE_GROUPS = [set("0ODQ"), set("1IL"), set("2Z"), set("5S"), set("6G"), set("8B"), set("4A"), set("7T")]
CONFUSABLE = {}
for _g in CONFUSABLE_GROUPS:
    for _c in _g:
        CONFUSABLE.setdefault(_c, set()).update(_g - {_c})


def class_chars(cls: str) -> str:
    return LETTERS if cls == "L" else DIGITS


def is_valid(plate: str) -> bool:
    if len(plate) != len(FORMAT):
        return False
    return all(ch in class_chars(cls) for ch, cls in zip(plate, FORMAT))


def random_plate(rng: random.Random, state: str = "OD") -> str:
    district = f"{rng.randint(1, 35):02d}"
    series = "".join(rng.choice(LETTERS) for _ in range(2))
    number = f"{rng.randint(1, 9999):04d}"
    return state + district + series + number


def lookalike(plate: str, rng: random.Random) -> str:
    """A *different, valid* plate one confusable character away (the false-authorisation attack)."""
    options = []
    for i, (ch, cls) in enumerate(zip(plate, FORMAT)):
        for alt in CONFUSABLE.get(ch, ()):
            if alt in class_chars(cls):
                options.append((i, alt))
    if not options:
        # no same-class confusable: change one digit by one (still a near miss)
        i = len(plate) - 1
        options = [(i, str((int(plate[i]) + 1) % 10))]
    i, alt = rng.choice(sorted(options))
    return plate[:i] + alt + plate[i + 1:]


class OCRChannel:
    """
    Reads a true plate the way a camera + OCR pipeline might, with per-character confidence.

    char_error:   probability each character is misread
    unreadable:   probability the whole plate is unreadable (occlusion, glare, angle)
    confusable_share: of the misreads, the share that go to a visually similar character
    """

    def __init__(self, char_error: float = 0.03, unreadable: float = 0.10, confusable_share: float = 0.75):
        self.char_error = char_error
        self.unreadable = unreadable
        self.confusable_share = confusable_share

    def read(self, plate: str, rng: random.Random) -> Optional[Tuple[str, List[float]]]:
        if rng.random() < self.unreadable:
            return None
        out, confs = [], []
        for ch in plate:
            if rng.random() < self.char_error:
                similar = sorted(CONFUSABLE.get(ch, ()))
                if similar and rng.random() < self.confusable_share:
                    out.append(rng.choice(similar))
                else:
                    out.append(rng.choice([c for c in LETTERS + DIGITS if c != ch]))
                # OCR engines are often still fairly confident about a confusion
                confs.append(round(rng.uniform(0.35, 0.90), 3))
            else:
                out.append(ch)
                confs.append(round(rng.uniform(0.80, 0.99), 3))
        return "".join(out), confs
