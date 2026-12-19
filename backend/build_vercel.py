"""Stage files Django reads directly after Vercel packages the backend."""
from pathlib import Path
from shutil import copy2, copytree


def main():
    backend = Path(__file__).resolve().parent
    repo = backend.parent
    frontend = repo / "frontend"
    bundle = backend / "vercel_bundle"
    if not (frontend / "templates").is_dir():
        raise SystemExit("Enable files outside the backend root in Vercel project settings.")
    copytree(frontend / "templates", bundle / "templates", dirs_exist_ok=True)
    (bundle / "data").mkdir(exist_ok=True)
    for name in ("region.json", "thresholds.json", "events.json", "aoi_tiles.json"):
        copy2(repo / "data" / name, bundle / "data" / name)
    # collectstatic serves the browser. PDF generation and zone validation need local files.
    for name in ("fonts", "geo"):
        copytree(frontend / "assets" / name, bundle / "assets" / name, dirs_exist_ok=True)


if __name__ == "__main__":
    main()
