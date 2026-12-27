-- A run is an acquisition group, not a timestamp. Rank by discrepancy
-- rate, not count, and expose denominators so small runs are not overread.
WITH runs AS (
    SELECT run_id, count(*) AS events,
        count(*) FILTER (WHERE absolute_residual > 0.01) AS flagged,
        quantile_cont(absolute_residual, 0.95) AS p95_residual,
        avg(absolute_residual) AS mean_residual
    FROM masses GROUP BY run_id
), rates AS (
    SELECT *, 100.0*flagged/events AS flagged_pct FROM runs
)
SELECT *, dense_rank() OVER (ORDER BY flagged_pct DESC) AS rate_rank
FROM rates ORDER BY rate_rank, run_id;
