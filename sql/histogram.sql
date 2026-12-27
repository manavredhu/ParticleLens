-- Use the same fixed 2 GeV mass bins across published and computed data.
-- Join aggregated histograms, rather than joining raw events and
-- multiplying counts. The final computed overflow bin remains visible.
WITH published AS (
    SELECT floor(published_mass/2)::INTEGER*2 AS bin_start, count(*) AS n
    FROM masses GROUP BY 1
), computed AS (
    SELECT floor(recomputed_mass/2)::INTEGER*2 AS bin_start, count(*) AS n
    FROM masses GROUP BY 1
)
SELECT coalesce(p.bin_start,c.bin_start) AS bin_start,
    coalesce(p.n,0) AS published_count, coalesce(c.n,0) AS computed_count
FROM published p FULL JOIN computed c USING (bin_start) ORDER BY 1;
