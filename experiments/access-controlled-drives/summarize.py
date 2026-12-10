"""Count evidence from a complete or interrupted run, preserving unmeasured stages."""
import argparse
import json
from collections import Counter
from pathlib import Path

from run import CATALOG, expected_labels, load_scenes, norm


def summarize(folder):
    counts = Counter()
    by_scene = {case:(digest,targets) for case,_,digest,targets in load_scenes()}
    scheduled = {(block,case,viewer) for block in (1,2) for case in by_scene for viewer in ("alice","bob")}
    seen = set()
    with (folder/"trials.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            key = row["block"],row["scene"],row["viewer"]
            if key not in scheduled or key in seen:
                raise ValueError(f"Unexpected or duplicate trial: {key}")
            seen.add(key)
            viewer = row["viewer"]
            digest,targets = by_scene[row["scene"]]
            counts[row["status"]] += 1
            counts["committed"] += row["device"]=="committed"
            counts["wearer_scored"] += row["wearer"] in ("pass","fail")
            counts["wearer_pass"] += row["wearer"]=="pass"
            counts["optical_pass"] += row["wearer"]=="pass" and row["status"]=="pass" and bool(row.get("final_clear"))
            if viewer=="bob":
                counts["bob_checked"] += "private_disclosure" in row
                counts["bob_disclosures"] += bool(row.get("private_disclosure"))
            if "payload" not in row:
                continue
            payload = row["payload"]
            regions = payload["regions"]
            labels = expected_labels(targets,viewer)
            exposed = viewer=="bob" and any(note.casefold() in json.dumps([row["api_objects"],payload]).casefold()
                                          for _,note in CATALOG.values())
            counts["software_pass"] += (not exposed and payload["sourceSha256"]==digest
                and regions==[dict(box=norm(t[2]),label=s) for t,s in zip(targets,labels) if s])
            for (_,alias,box),label in zip(targets,labels):
                observed = [r["label"] for r in regions if r["box"]==norm(box)]
                if alias in CATALOG:
                    counts[viewer+"_registered_observed"] += 1
                    counts[viewer+"_registered_correct"] += observed==[label]
                else:
                    counts["unfamiliar_observed"] += 1
                    counts["unfamiliar_labeled"] += bool(observed)
    return {"scheduled_views":len(scheduled), "logged_views":len(seen), "uncollected":len(scheduled-seen),
            "failed_logged_views":counts["fail"], "incomplete_logged_views":counts["incomplete"],
            "exact_software_views":counts["software_pass"],
            "registered_payloads":{u:{"correct":counts[u+"_registered_correct"],
                "observed":counts[u+"_registered_observed"],"scheduled":40} for u in ("alice","bob")},
            "bob_disclosures":{"observed":counts["bob_disclosures"],"views_checked":counts["bob_checked"],"scheduled":12},
            "unfamiliar_overlays":{"observed":counts["unfamiliar_labeled"],"appearances_checked":counts["unfamiliar_observed"],"scheduled":4},
            "device_committed_views":counts["committed"],"wearer_views_scored":counts["wearer_scored"],
            "wearer_exact_views":counts["wearer_pass"],"complete_physical_passes":counts["optical_pass"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    print(json.dumps(summarize(parser.parse_args().folder),indent=2))
