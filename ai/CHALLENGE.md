# Turkish reporting challenge

Run python challenge.py in ai. A local SQLite database and the deterministic planner are used. No external LLM is enabled. The 200 synthetic inputs use new templates separately from the original 72 checks. This is not a human-authored blind sample.

145 reports are checked against Python aggregates computed directly from the fixture. Group labels, values, differences and applicable sales totals must match. Twenty short conversations have hand-calculated results. Twenty ambiguous prompts and fifteen unsupported requests require HTTP 422. The latter do not count as correct SQL execution.

The first run at 86a95fd scored 118/145 report results plus 20/20 context and 35/35 rejection checks. Keep challenge-baseline.json frozen. Any subsequent score on the same questions is regression coverage after error analysis. Unsupported year requests should remain rejected until a year dimension is available.
