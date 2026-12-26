"""Read a printed Pnn label with the optional local Tesseract executable."""
import argparse
import re
import subprocess
from .layouts import load, save, validate


def register(w, image, point):
    from copy import deepcopy
    proc = subprocess.run(["tesseract", str(image), "stdout", "-l", "eng",
                           "--psm", "7", "-c", "tessedit_char_whitelist=P0123456789"],
                          capture_output=True, check=True, text=True, timeout=15)
    code = proc.stdout.strip()
    if not re.fullmatch(r"P[0-9]{2}",code) or code in w.packages:
        raise ValueError(f"Unrecognized or duplicate label {code!r}.")
    result = deepcopy(w)
    result.packages[code] = point
    return validate(result),code


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout")
    p.add_argument("image")
    p.add_argument("x",type=int)
    p.add_argument("y",type=int)
    p.add_argument("output")
    a = p.parse_args()
    w,code = register(load(a.layout), a.image, (a.x,a.y))
    save(w,a.output)
    print("Read",code,"at",a.x,a.y,"— verify against the label before use.")
