-- Candidate pair type/charge cohorts with explicit denominators.
WITH cohorts AS (
    SELECT concat(least(type1,type2),greatest(type1,type2)) AS muon_pair,
        CASE WHEN q1=q2 THEN 'same sign' ELSE 'opposite sign' END AS charge_pair,
        count(*) AS events, count(*) FILTER (WHERE absolute_residual > 0.01) AS flagged,
        quantile_cont(absolute_residual, 0.95) AS p95_residual
    FROM masses GROUP BY 1,2
), totals AS (SELECT count(*) AS total_events FROM masses)
SELECT muon_pair, charge_pair, events, flagged, p95_residual,
    100.0*flagged/events AS flagged_pct, 100.0*events/total_events AS share_pct
FROM cohorts CROSS JOIN totals ORDER BY muon_pair, charge_pair;
