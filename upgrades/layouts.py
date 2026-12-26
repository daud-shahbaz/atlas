"""Create or validate saved layouts. One playfield geometry keeps Canvas cells square."""
import argparse
import json
from pathlib import Path
import re
from atlas.core import Warehouse, SCENARIOS, search


def validate(w):
    special = [w.dock, w.charger, *w.packages.values()]
    if not 1 <= len(w.packages) <= 8 or not all(re.fullmatch(r"P[0-9]{2}", k) for k in w.packages):
        raise ValueError("Use one to eight package IDs of the form P01.")
    if len(set(special)) != len(special):
        raise ValueError("Dock, charger and packages need distinct cells.")
    if w.shelves & (w.obstacles | w.rough) or w.rough.intersection(special):
        raise ValueError("Overlapping floor features.")
    for x,y in [*special, *w.shelves, *w.rough, *w.obstacles]:
        if type(x) is not int or type(y) is not int or not (0 <= x < 16 and 0 <= y < 12):
            raise ValueError("Expected integer coordinates within the 16 × 12 grid.")
    if not all(search(w, w.dock, p).found for p in special):
        raise ValueError("A station or package is unreachable.")
    return w


def save(w, path):
    validate(w)
    data = dict(dock=w.dock, charger=w.charger, packages=w.packages,
                shelves=sorted(w.shelves), rough=sorted(w.rough), obstacles=sorted(w.obstacles))
    # Never overwrite an existing design implicitly.
    with Path(path).open("x", encoding="utf8") as file:
        json.dump(data, file, separators=(", ", ": "))


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf8"))
    try:
        def point(p):
            if not isinstance(p, list) or len(p) != 2 or any(type(v) is not int for v in p):
                raise ValueError("Expected [x, y].")
            return tuple(p)
        if set(data) != {"dock","charger","packages","shelves","rough","obstacles"}:
            raise ValueError("Expected dock, charger, packages, shelves, rough and obstacles.")
        return validate(Warehouse(dock=point(data["dock"]), charger=point(data["charger"]),
                                  packages={k:point(v) for k,v in data["packages"].items()},
                                  **{k:set(map(point,data[k])) for k in ("shelves","rough","obstacles")}))
    except (KeyError, AttributeError, TypeError) as e:
        raise ValueError("Invalid layout structure.") from e


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output")
    p.add_argument("--preset", choices=SCENARIOS, default="standard")
    p.add_argument("--input", help="Existing JSON layout to extend")
    for kind in ("shelf","rough","block"):
        p.add_argument("--"+kind, nargs=2, type=int, action="append", default=[])
    a = p.parse_args()
    w = load(a.input) if a.input else Warehouse.scenario(a.preset)
    for items, cells in [(a.shelf,w.shelves),(a.rough,w.rough),(a.block,w.obstacles)]:
        cells.update(map(tuple,items))
    save(w,a.output)
    print("Saved",a.output)
