"""Aggregate the same filtered rows and group keys as the table grid."""
from psycopg import sql
from psycopg.types.json import Jsonb


GROUP_PAGE_SIZE = 50


def summarize_records(conn, table_oid, measure=None, filter=None, grouping=None, offset=0):
    if type(offset) is not int or not 0 <= offset <= 2147483647:
        raise ValueError("Invalid summary offset")
    columns = grouping["columns"] if grouping else []
    if not isinstance(columns, list) or any(type(col) is not int for col in columns):
        raise ValueError("Invalid grouping columns")

    # The installed 0.12 SQL builders quote the same filter literals, column
    # identifiers and preprocessing expressions used by records.list.
    schema, table, selectable, keys, where, measure_name = conn.execute(
        """
        SELECT msar.get_relation_schema_name(%(table)s), msar.get_relation_name(%(table)s),
               msar.get_selectable_columns(%(table)s),
               msar.build_grouping_columns_expr(%(table)s, %(grouping)s),
               msar.build_where_clause(%(table)s, %(filter)s),
               (SELECT attname FROM pg_catalog.pg_attribute
                WHERE attrelid = %(table)s AND attnum = %(measure)s AND NOT attisdropped
                  AND has_column_privilege(attrelid, attnum, 'SELECT')
                  AND atttypid IN ('int2'::regtype, 'int4'::regtype, 'int8'::regtype,
                                   'numeric'::regtype, 'float4'::regtype, 'float8'::regtype))
        """,
        dict(table=table_oid, grouping=Jsonb(grouping) if grouping else None,
             filter=Jsonb(filter) if filter is not None else None, measure=measure),
    ).fetchone()
    if not schema or not selectable or any(str(col) not in selectable for col in columns):
        raise ValueError("Table or group column unavailable")
    if measure is not None and measure_name is None:
        raise ValueError("Select an available numeric column")
    if filter is not None and not where:
        raise ValueError("Invalid summary filter")

    targets = [sql.SQL(keys)] if columns else []
    targets.append(sql.SQL("count(*)"))
    if measure_name is not None:
        value = sql.Identifier(measure_name)
        targets.extend([sql.SQL("sum({})::text").format(value), sql.SQL("avg({})::text").format(value)])
    group_order = sql.SQL("")
    if columns:
        positions = sql.SQL(", ").join(sql.Literal(i + 1) for i in range(len(columns)))
        group_order = sql.SQL("GROUP BY {0} ORDER BY {0}").format(positions)
    query = sql.SQL("SELECT {} FROM {} {} {} LIMIT {} OFFSET {}").format(
        sql.SQL(", ").join(targets), sql.Identifier(schema, table), sql.SQL(where or ""),
        group_order, sql.Literal(GROUP_PAGE_SIZE + 1), sql.Literal(offset),
    )
    rows = conn.execute(query).fetchall()
    n = len(columns)
    return {
        "groups": [
            dict(keys=[None if k is None else str(k) for k in row[:n]], count=row[n],
                 sum=row[n + 1] if measure is not None else None,
                 avg=row[n + 2] if measure is not None else None)
            for row in rows[:GROUP_PAGE_SIZE]
        ],
        "next_offset": offset + GROUP_PAGE_SIZE if len(rows) > GROUP_PAGE_SIZE else None,
    }
