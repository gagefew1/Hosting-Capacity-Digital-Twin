import pathlib
ROOT = pathlib.Path(__file__).resolve().parent
SKIP = ("9_Not_Used_Exploration_and_Dead_Ends", "5_Earlier_Experiments_Jan_day", ".git", "__pycache__")
def find(name, prefer=None):
    hits = [p for p in ROOT.rglob(name) if p.is_file() and not any(s in p.parts for s in SKIP)]
    if not hits:
        raise FileNotFoundError(f"{name} not found under {ROOT}")
    if prefer:
        own = [p for p in hits if p.parent == pathlib.Path(prefer).resolve().parent]
        if own: return str(own[0])
    if len(hits) > 1:
        raise FileNotFoundError(f"{name} found {len(hits)} times: " + "; ".join(str(h) for h in hits)
                                + " - delete or rename the stale copy")
    return str(hits[0])
