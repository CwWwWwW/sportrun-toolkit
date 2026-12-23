from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from sportrun.device_catalog import load_catalog
catalog = load_catalog()
brands = catalog.brands("android")
total = 0
for i in range(100):
    brand = brands[i % len(brands)]
    series = catalog.series("android", brand)
    if series:
        total += len(catalog.models("android", brand, series[0]))
print(total)
