"""Classify an aligned 16 × 12 color plan by nearest RGB palette and center patches."""
import argparse
from atlas.core import Warehouse
from .layouts import validate, save

PALETTE = dict(floor=(255,255,255), shelves=(35,46,60), obstacles=(230,48,48),
               rough=(243,205,103), dock=(26,185,95), charger=(149,69,239),
               package=(40,110,230))


def recognize(path):
    from PIL import Image, ImageStat
    with Image.open(path) as src:
        if src.width%16 or src.height%12 or src.width<128 or src.height<96:
            raise ValueError("Expected a 16 × 12 plan with whole cells at least 8 px wide and high.")
        img = src.convert("RGB")
    dx,dy = img.width//16, img.height//12
    features = {kind:[] for kind in PALETTE}
    for y in range(12):
        for x in range(16):
            patch = img.crop((x*dx+dx//4,y*dy+dy//4,(x+1)*dx-dx//4,(y+1)*dy-dy//4))
            rgb = ImageStat.Stat(patch).median
            distance, label = min((sum((v-c)**2 for v,c in zip(rgb,color)),k)
                                  for k,color in PALETTE.items())
            if distance > 60**2:
                raise ValueError(f"Ambiguous color at {(x,y)}")
            features[label].append((x,y))
    if len(features["dock"]) != 1 or len(features["charger"]) != 1:
        raise ValueError("Expected exactly one dock and one charger.")
    return validate(Warehouse(shelves=set(features["shelves"]), rough=set(features["rough"]),
                              obstacles=set(features["obstacles"]), dock=features["dock"][0],
                              charger=features["charger"][0],
                              packages={f"P{i:02}":q for i,q in enumerate(features["package"],1)}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image")
    p.add_argument("output")
    a = p.parse_args()
    save(recognize(a.image),a.output)
    print("Recognized layout saved to",a.output)
