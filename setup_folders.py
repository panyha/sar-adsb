from pathlib import Path

for name in ["data/bronze", "data/silver", "data/gold", "data/manifests", "reference", "src", "tests"]:
    folder = Path(name)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitkeep").touch()
    print("สร้างแล้ว:", folder)
