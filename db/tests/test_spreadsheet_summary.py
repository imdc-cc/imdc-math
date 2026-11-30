from decimal import Decimal

import pytest

from db.deprecated.utils import engine_to_psycopg_conn
from db.records import list_records_from_table
from db.spreadsheet_summary import summarize_records


@pytest.fixture
def deliveries(engine):
    with engine_to_psycopg_conn(engine) as conn:
        conn.execute('CREATE TEMP TABLE deliveries (id int PRIMARY KEY, vendor text, period date, units numeric)')
        # The three Aster records in the release acceptance fixture, separated
        # by enough Birch deliveries to put Aster's last record on another page.
        conn.execute("""
            INSERT INTO deliveries VALUES (1,'Aster','2025-01-03',12), (2,'Aster','2025-01-04',5),
                                          (1200,'Aster','2024-01-01',100);
            INSERT INTO deliveries SELECT i,'Birch','2025-02-02',NULL FROM generate_series(3,1199) i;
        """)
        oid = conn.execute("SELECT 'deliveries'::regclass::oid").fetchone()[0]
        yield conn, oid


def test_summaries_span_grid_pages_and_respect_filters(deliveries):
    conn, oid = deliveries
    grouping = {"columns": [2], "preproc": [None]}
    assert len(list_records_from_table(conn, oid, limit=1000)["results"]) == 1000
    aster, birch = summarize_records(conn, oid, measure=4, grouping=grouping)["groups"]
    assert aster["keys"] == ["Aster"]
    assert (aster["count"], Decimal(aster["sum"]), Decimal(aster["avg"])) == (3, 117, 39)
    assert (birch["count"], birch["sum"], birch["avg"]) == (1197, None, None)

    current_year = {"type": "greater_or_equal", "args": [
        {"type": "attnum", "value": 3}, {"type": "literal", "value": "2025-01-01"}
    ]}
    groups = summarize_records(conn, oid, measure=4, filter=current_year, grouping=grouping)["groups"]
    assert (groups[0]["count"], Decimal(groups[0]["sum"]), Decimal(groups[0]["avg"])) == (2, 17, Decimal("8.5"))
    total, = summarize_records(conn, oid, measure=4, filter=current_year)["groups"]
    assert (total["keys"], total["count"], total["sum"]) == ([], 1199, "17")


def test_summary_pages_contain_complete_groups(deliveries):
    conn, oid = deliveries
    grouping = {"columns": [1], "preproc": [None]}
    first = summarize_records(conn, oid, grouping=grouping)
    second = summarize_records(conn, oid, grouping=grouping, offset=first["next_offset"])
    assert len(first["groups"]) == 50
    assert second["groups"][0]["keys"] == ["51"]
    years = summarize_records(conn, oid, grouping={"columns": [2, 3], "preproc": [None, "truncate_to_year"]})
    assert [g["count"] for g in years["groups"]] == [1, 2, 1197]


def test_summary_respects_column_privileges_and_row_security(engine):
    with engine_to_psycopg_conn(engine) as conn:
        conn.execute("""CREATE TABLE grid_rls (id int, vendor text, units numeric, private numeric);
                        INSERT INTO grid_rls VALUES (1,'Aster',2,123), (2,'Birch',8,456);
                        CREATE ROLE grid_summary_reader;
                        GRANT SELECT (id, vendor, units) ON grid_rls TO grid_summary_reader;
                        ALTER TABLE grid_rls ENABLE ROW LEVEL SECURITY;
                        CREATE POLICY own_vendor ON grid_rls FOR SELECT USING (vendor = 'Aster');""")
        oid = conn.execute("SELECT 'grid_rls'::regclass::oid").fetchone()[0]
        conn.execute("SET LOCAL ROLE grid_summary_reader")
        row, = summarize_records(conn, oid, measure=3)["groups"]
        assert (row["count"], row["sum"]) == (1, "2")
        with pytest.raises(ValueError, match="numeric column"):
            summarize_records(conn, oid, measure=4)
        conn.rollback()
