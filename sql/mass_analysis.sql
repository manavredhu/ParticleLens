-- The recorded four-vector components are in GeV. Parenthesize sums
-- and multiply explicitly so precision behavior is easy to reproduce.
CREATE TEMP TABLE masses AS
WITH combined AS (
    SELECT *, e1+e2 AS energy, px1+px2 AS x, py1+py2 AS y, pz1+pz2 AS z
    FROM events
), squared AS (
    SELECT *, energy*energy - (x*x + y*y + z*z) AS mass_squared
    FROM combined
)
SELECT row_id, run_id, event_id, type1, type2, q1, q2, published_mass,
    mass_squared,
    CASE WHEN mass_squared>=0 THEN sqrt(mass_squared) END AS recomputed_mass,
    CASE WHEN mass_squared>=0 THEN abs(sqrt(mass_squared)-published_mass) END AS absolute_residual
FROM squared;
