# Benchmark data

`smb_multiples_2026-10.csv` is the **M&A Multiples Index** by ExitValue.ai
(github.com/nickcals/multiples, DOI 10.5281/zenodo.20398222), data as of October 2026,
licensed **CC BY 4.0**. It is copied unmodified. Each cell is the median of at least 10 disclosed
completed transactions (2018–2026). Outliers are excluded by the publisher.

Use in Succed: `succed/benchmarks.py` places a proposed entry multiple against the median and
interquartile range of its sub-vertical and EV bracket. If no published cell exists (fewer than
10 deals), Succed says so and imputes nothing. The data is mostly US, so it is weaker as a
benchmark for LatAm and Spain.
