"""Measure the BodyX proportions and optionally compare a local ANSUR II public male CSV."""
import argparse
import csv
from pathlib import Path
import sys

import numpy as np

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "tools/anatomy-pipeline"))
from bxm_py import read


def proportions(pack):
    _, meshes = read(pack)
    surface = {k: v["positions"] for k, v in meshes.items() if k == "head" or k.startswith("skin_")}
    chest_ids = (
        "skin_obliques", "skin_lats", "skin_rectus_ab", "skin_transvers", "skin_serratus",
        "skin_body", "skin_pec", "skin_traps", "skin_rotator",
    )
    torso = np.vstack([pts for name, pts in surface.items() if name.startswith(chest_ids)])
    waist = torso[np.abs(torso[:, 1] - 1.055) < .007]
    chest = torso[np.abs(torso[:, 1] - 1.296) < .007]
    delts = np.vstack([pts for name, pts in surface.items() if name.startswith("skin_delt")])
    shoulder_width = np.ptp(delts[:, 0])
    waist_width = np.ptp(waist[:, 0])
    return np.array([
        1000 * np.ptp(np.vstack(list(surface.values()))[:, 1]), 1000 * shoulder_width,
        1000 * waist_width, 1000 * np.ptp(waist[:, 2]), 1000 * np.ptp(chest[:, 2]),
        shoulder_width / waist_width,
    ])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--survey", type=Path, help="ANSUR II MALE Public.csv, supplied separately")
    args = cli.parse_args()
    print("Crown height, deltoid breadth, waist breadth, waist depth, chest depth (mm), breadth ratio")
    for name, folder in [("V1", "Fallback/Obsidian-V1"), ("V2", "Obsidian")]:
        result = proportions(root / "Assets" / folder / "body_obsidian.bxm")
        print(name, np.round(result, 3))
    if args.survey:
        columns = ["stature", "bideltoidbreadth", "waistbreadth", "waistdepth", "chestdepth"]
        with args.survey.open(encoding="latin1", newline="") as stream:
            values = np.array([[float(r[k]) for k in columns] for r in csv.DictReader(stream)
                               if abs(float(r["stature"]) - result[0]) <= 40])
        if not len(values):
            cli.error("No survey heights within 40 mm of the V2 crown height")
        values = np.c_[values, values[:, 1] / values[:, 2]]
        print(f"Height-matched records: {len(values)}")
        print("P10, median, P90 by column", np.round(np.percentile(values, [10, 50, 90], axis=0), 2))
