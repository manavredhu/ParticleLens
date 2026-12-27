-- Grain: exactly one input record per selected dimuon event. Preserve
-- raw text in raw_input; TRY_CAST maps malformed measurements to NULL
-- for explicit quality accounting, never silent row drops.
CREATE TEMP TABLE events AS
SELECT
    row_number() OVER () AS row_id,
    CASE WHEN regexp_full_match(trim("Run"), '[0-9]+') THEN try_cast("Run" AS BIGINT) END AS run_id,
    CASE WHEN regexp_full_match(trim("Event"), '[0-9]+') THEN try_cast("Event" AS BIGINT) END AS event_id,
    trim(Type1) AS type1, trim(Type2) AS type2,
    try_cast(E1 AS DOUBLE) AS e1, try_cast(px1 AS DOUBLE) AS px1,
    try_cast(py1 AS DOUBLE) AS py1, try_cast(pz1 AS DOUBLE) AS pz1,
    try_cast(pt1 AS DOUBLE) AS pt1, try_cast(eta1 AS DOUBLE) AS eta1,
    try_cast(phi1 AS DOUBLE) AS phi1, try_cast(Q1 AS DOUBLE) AS q1,
    try_cast(E2 AS DOUBLE) AS e2, try_cast(px2 AS DOUBLE) AS px2,
    try_cast(py2 AS DOUBLE) AS py2, try_cast(pz2 AS DOUBLE) AS pz2,
    try_cast(pt2 AS DOUBLE) AS pt2, try_cast(eta2 AS DOUBLE) AS eta2,
    try_cast(phi2 AS DOUBLE) AS phi2, try_cast(Q2 AS DOUBLE) AS q2,
    try_cast(M AS DOUBLE) AS published_mass
FROM raw_input;
