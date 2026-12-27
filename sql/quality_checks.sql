-- Count distinct affected rows per rule; flags can overlap.
-- Use finite checks before any calculation. Do not interpret same-sign
-- events or source rounding differences as corruption.
WITH key_groups AS (
    SELECT run_id, event_id, count(*) AS n
    FROM events GROUP BY run_id, event_id HAVING count(*) > 1
), checks AS (
    SELECT 'invalid_identifier' AS rule, 'blocking' AS severity,
        count(*) FILTER (WHERE run_id IS NULL OR event_id IS NULL OR run_id <= 0 OR event_id <= 0) AS affected
    FROM events
    UNION ALL
    SELECT 'duplicate_event_key', 'blocking', coalesce(sum(n), 0)::BIGINT FROM key_groups
    UNION ALL
    SELECT 'missing_or_nonfinite_measurement', 'blocking', count(*) FILTER (
        WHERE NOT coalesce(isfinite(e1) AND isfinite(px1) AND isfinite(py1) AND isfinite(pz1)
            AND isfinite(pt1) AND isfinite(eta1) AND isfinite(phi1) AND isfinite(q1)
            AND isfinite(e2) AND isfinite(px2) AND isfinite(py2) AND isfinite(pz2)
            AND isfinite(pt2) AND isfinite(eta2) AND isfinite(phi2) AND isfinite(q2)
            AND isfinite(published_mass), false))
    FROM events
    UNION ALL
    SELECT 'invalid_muon_type', 'blocking', count(*) FILTER (
        WHERE NOT coalesce(type1 IN ('G','T') AND type2 IN ('G','T')
            AND ('G' IN (type1,type2)), false)) FROM events
    UNION ALL
    SELECT 'impossible_domain_value', 'blocking', count(*) FILTER (
        WHERE e1 <= 0 OR e2 <= 0 OR pt1 < 0 OR pt2 < 0
            OR q1 NOT IN (-1,1) OR q2 NOT IN (-1,1)
            OR abs(phi1) > 3.14160 OR abs(phi2) > 3.14160
            OR published_mass < 0) FROM events
    UNION ALL
    SELECT 'outside_documented_mass_window', 'blocking',
        count(*) FILTER (WHERE published_mass < 2 OR published_mass > 110) FROM events
    UNION ALL
    SELECT 'same_sign_pair', 'info', count(*) FILTER (WHERE q1=q2) FROM events
)
SELECT rule, severity, affected FROM checks ORDER BY severity, rule;
