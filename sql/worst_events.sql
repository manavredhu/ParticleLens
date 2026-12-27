SELECT run_id, event_id, published_mass, recomputed_mass, absolute_residual
FROM masses ORDER BY absolute_residual DESC, run_id, event_id LIMIT 10;
