"""Replay fixed example tool calls with two retrieval rules. No model needed."""
import argparse
import json
from datetime import date, timedelta

import gridbench

CUTOFF = date(2026, 1, 15)
CONFIRMATION = date(2026, 2, 10)
EXAMPLE = ("1200003331", "600MW")
PENDING = ("0230700005", "1000MW")


def make_call(key):
    application_id, block = key
    return {"name": "lookup_connection", "arguments": {
        "application_id": application_id, "block": block}}


def make_tool(history, as_of, *, leaky=False):
    """The evaluator sets the clock outside the model's arguments.

    gridbench.load_history sorts each block's entries by known_on and
    validates that a terminal result can only appear at the end.
    """
    column = "event_date" if leaky else "known_on"

    def invoke(call):
        args = call["arguments"]
        if call["name"] != "lookup_connection" or set(args) != {"application_id", "block"}:
            raise ValueError("Unsupported tool or arguments")
        key = (args["application_id"], args["block"])
        visible = [r for r in history.get(key, [])
                   if gridbench.day(r[column]) <= as_of]
        if not visible:
            return {"status": "unknown"}
        row = visible[-1]
        return {"status": {"schedule": "scheduled", "effective": "confirmed",
                           "withdrawn": "withdrawn"}[row["kind"]],
                "event_date": row["event_date"], "known_on": row["known_on"],
                "source": row["source"]}
    return invoke


def replay(history, as_of, *, leaky=False):
    # Freeze the request set too. Deriving it from the later file can leak
    # which applications exist, even if each lookup is correctly filtered.
    keys = sorted(gridbench.snapshot(history, as_of))
    before = {k: [r for r in history[k] if gridbench.day(r["known_on"]) <= as_of]
              for k in keys}
    old = make_tool(before, as_of, leaky=leaky)
    new = make_tool(history, as_of, leaky=leaky)
    calls = [make_call(k) for k in keys]
    return [(call, old(call), new(call)) for call in calls]


def check_boundary(history, *, leaky=False, trace=False):
    """A constant response is stable too. Check that evidence arrives on time."""
    call = make_call(EXAMPLE)
    # Reuse the January request. A new snapshot would drop confirmed blocks.
    prior = CONFIRMATION - timedelta(days=1)
    before = make_tool(history, prior, leaky=leaky)(call)
    after = make_tool(history, CONFIRMATION, leaky=leaky)(call)
    print(f"  600MW on {prior}: {before['status']} | on {CONFIRMATION}: "
          f"{after['status']} (event {after.get('event_date', '?')})")
    if trace:
        print(json.dumps({str(prior): before, str(CONFIRMATION): after}, indent=2))
    return (before["status"] == "scheduled"
            and after["status"] == "confirmed"
            and after["event_date"] == "2026-01-02"
            and after["known_on"] == CONFIRMATION.isoformat())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", action="store_true", help="Print the full 600 MW example")
    parser.add_argument("--check", choices=["leaky", "fixed"],
                        help="Exit 1 if a past response changes or evidence arrives at the wrong time.")
    args = parser.parse_args()
    history = gridbench.load_history(gridbench.SAMPLE)
    print("Replay date", CUTOFF, "| append February evidence, keep January calls fixed")
    for mode in ([args.check] if args.check else ["leaky", "fixed"]):
        leaky = mode == "leaky"
        pairs = replay(history, CUTOFF, leaky=leaky)
        if not pairs:
            raise ValueError("No example calls to test")
        changed = sum(old != new for _, old, new in pairs)
        print("\n" + mode.upper(), "| changed replies:", str(changed) + "/" + str(len(pairs)))
        for call, old, new in pairs:
            block = call["arguments"]["block"]
            print(f"  {block:>7}  {old['status']:>10} -> {new['status']:<10}  "
                  f"evidence dated {new.get('known_on', '?')}")
            if args.trace and call == make_call(EXAMPLE):
                print(json.dumps(dict(call=call, before=old, after=new), indent=2))
        on_time = check_boundary(history, leaky=leaky, trace=args.trace)
        print("  Evidence timing:", "PASS" if on_time else "FAIL")
        if args.check and (changed or not on_time):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

