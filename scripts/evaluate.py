"""Run the pilot conversations locally. No customer text is printed."""
import argparse
import collections
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent

EVAL_DATE = dt.date(2026, 12, 28)  # Monday, so the pilot's relative slots are reproducible.


def evaluate(path):
    counts = collections.Counter()
    confusion = collections.Counter()
    details = []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        state = {"lang": item["language"]}
        for turn in item["customer_turns"]:
            state, _ = agent.decide(turn, state, item["reason_code"], item["city"],
                                    lambda pin: len(pin) == 6 and pin.isdigit(),
                                    ["reattempt", "address_update", "prepaid", "rto"], now=EVAL_DATE)
        action = state.get("final")
        if not item["customer_turns"]:
            action = "no_reply"
        elif not action:
            action = {"redirect": "redirect", "promise": "no_promise"}.get(state.get("last_intent"), "unresolved")
        gold = item["gold"]
        correct = action == gold["action"]
        payload = state.get("payload", {})
        if correct and action == "reattempt":
            correct = ((dt.date.fromisoformat(payload["date"]) - EVAL_DATE).days == gold["day_offset"]
                       and payload["slot"] == gold["slot"])
        if correct and action == "address_update":
            correct = all(payload.get(k, "").casefold().strip(" ,.") ==
                          str(gold.get(k, "")).casefold().strip(" ,.")
                          for k in ("line1", "landmark", "pincode"))
        counts["total"] += 1
        counts["correct"] += int(correct)
        confusion[(gold["action"], action)] += 1
        if not correct:
            details.append({"id": item["conversation_id"], "expected": gold["action"], "actual": action})
    return {"total": counts["total"], "correct": counts["correct"],
            "accuracy": round(counts["correct"] / max(1, counts["total"]), 4),
            "confusion": [{"expected": k[0], "actual": k[1], "count": v} for k,v in sorted(confusion.items())],
            "failures": details}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", help="Path to pilot sample_conversations.jsonl")
    parser.add_argument("--output", help="Optional aggregate JSON report path")
    args = parser.parse_args()
    result = json.dumps(evaluate(args.dataset), indent=2)
    if args.output:
        Path(args.output).write_text(result + "\n", encoding="utf-8")
    print(result)
