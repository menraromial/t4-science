# Test data

[Français](GUIDE.fr.md)

Names, machines and measurements are all invented. This guide stays outside `test-data` so that the agent cannot read the answers.

## Start

```bash
# from the root of the repository
uv run t4 examples/test-data
```

With the desktop application, click **New project** and choose the `examples/test-data` folder.

To start again from scratch, delete `examples/test-data`, then run `uv run python examples/generate.py`. The values will be the same.

## Style edits to try

On the latency figure described below, click a curve and change its colour, drag the legend, then open **Adjust** above the figure and pick another look. Every panel and the legend should follow.

## Files, requests and expected results

### machines/ (9 YAML files)

Request: “Plot performance against power for all the machines. Does the shape depend on the architecture?”

Three shapes appear. Zephyr (orion) rises in an S and then saturates. Boreal (vega) follows a double Hill law, with a plateau near 35% of the performance between 35 and 50% of the power. Cirrus (lyra) follows a power law with exponent 0.8. These files will also serve to test the function search.

### latencies.csv.gz (60,000 rows)

Request: “Show how the median latency and the 99th percentile change with the load, for each policy.”

The adaptive policy is the fastest and fifo the slowest. Their medians are about 8 and 14 ms below 20% load, 41 and 127 ms above 85%. About 1% of the latencies are missing, and the agent should say so.

### energy.parquet (160 rows)

Request: “Which power cap minimises the energy of each program, and at what cost in duration?”

The minimum is at 200 W for the four programs, 18 to 21% below the energy at 300 W. The duration is 20 to 25% longer there.

### methods.xlsx (24 programs)

Request: “Compare the error of the three methods.”

The median errors are 19.4% (linear), 8.6% (trees) and 5.4% (proposed).

### telemetry.jsonl.zst (3,600 rows)

Request: “Show power and temperature over time.”

The power alternates between 140 and 185 W every ten minutes. The temperature follows with a lag of about two minutes.

### scheduler.log (1,500 lines)

Request: “How many times did each machine exceed its power cap?”

The log has 63 WARN lines, spread at random among the machines. In Protected mode, the agent only sees the shape of the lines.

### campaign.zip (3 CSV files)

Request: “In campaign.zip, compare the throughput against the number of clients for the three days.”

The throughput gains about 10% a day. Its growth slows down with the number of clients: from 32 to 64 clients it gains less than 30%.
