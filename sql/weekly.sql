-- Country is residence, not a recorded shipping node. "hub" is a planning scenario.
CREATE TEMP TABLE weekly AS
SELECT date_diff('week', DATE '2009-12-07', sold_at)::INTEGER AS week, hub, sku,
       count(*)::INTEGER AS lines, sum(units)::BIGINT AS units,
       sum(units * round(price * 100)::BIGINT)::BIGINT AS pence
FROM tagged JOIN targets USING(market)
WHERE disposition='kept'
GROUP BY 1,2,3;
