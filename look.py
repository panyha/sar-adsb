import duckdb

print(duckdb.sql("""
    SELECT source_type, count(*) AS points, count(DISTINCT icao) AS aircraft
    FROM read_parquet('data/silver/north_th/2026-12-01.parquet')
    GROUP BY source_type ORDER BY points DESC
"""))