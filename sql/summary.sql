SELECT count(*) AS events, count(DISTINCT run_id) AS runs,
    count(*) FILTER (WHERE mass_squared < 0) AS negative_mass_squared,
    count(*) FILTER (WHERE NOT isfinite(mass_squared)) AS nonfinite_mass_squared,
    count(*) FILTER (WHERE absolute_residual>0.01) AS residual_gt_001,
    count(*) FILTER (WHERE absolute_residual>0.1) AS residual_gt_01,
    quantile_cont(absolute_residual,0.5) AS median_residual,
    quantile_cont(absolute_residual,0.95) AS p95_residual,
    quantile_cont(absolute_residual,0.99) AS p99_residual,
    max(absolute_residual) AS max_residual
FROM masses;
