# Can your agent see the future?

On January 15, a lookup says a 600 MW block at Khavda-II received grid connectivity on January 2. The date matches the outcome. The citation points to the right page. Would you give the agent credit?

Run this from the root of a Joulewise Grid checkout with Python 3.9 or later. The demo uses the standard library and a [ten-row CSV](../../examples/western_region.csv). It works offline without a model or API key.

```sh
python3 -m demos.agent_replay.replay --trace
```

## Read the trace

For application `1200003331`, compare the dates on the two records.

| Evidence available in the replay | What the source reports | Citation |
| --- | --- | --- |
| December 3, 2025 | Scheduled for December 31, 2025 | WR meeting 49, page 92 |
| February 10, 2026 | Connectivity effective January 2, 2026 | WR meeting 50, page 91 |

The January answer uses February evidence. On January 15 the tool can cite the schedule, but it cannot confirm the outcome. The [source notes](../../SOURCES.md) explain how the example uses letter dates as proxies for availability. An effective connectivity date alone does not establish commercial operation.

## Two checks for a retrieval tool

1. **Hold the clock still.** Freeze five calls from the January 15 snapshot. Append February records and repeat the calls at the same cutoff. Compare the full responses, including source URLs and dates.
2. **Advance the clock.** Repeat the 600 MW call on February 9 and 10. A tool that always returns `unknown` would pass the first check and fail this one.

| Lookup in [replay.py](replay.py) | January responses changed | February 9 → 10 |
| --- | --- | --- |
| Deliberately flawed, filters on `event_date` | 4/5 | confirmed → confirmed |
| Filters on `known_on` | 0/5 | scheduled → confirmed |

The fifth block, 1,000 MW, only gets a revised target. Passing that date cannot confirm an outcome. These five handpicked calls isolate retrieval behavior. They do not measure model accuracy or how often leakage occurs in other datasets.

## Run the regression tests

```sh
python3 -m unittest discover -s tests -p 'test_agent_replay.py' -v
python3 -m demos.agent_replay.replay --check fixed
```

The fixed check exits 0. Run `python3 -m demos.agent_replay.replay --check leaky` separately to see the deliberate failure (exit 1). The [tests](../../tests/test_agent_replay.py) also cover a request that tries to set its own clock and a block that appears only in later evidence.

To adapt this to incident search, capture the query and the report as it stood at 09:15. Append the 11:00 root-cause update. A replay at 09:15 must still cite the original version. Advance the cutoff to 11:00 and check that the tool can now retrieve the diagnosis. Keep the evidence versions and their first observable timestamps so both checks are possible.
