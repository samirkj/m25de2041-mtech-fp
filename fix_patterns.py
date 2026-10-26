PATTERNS = [
    # --- Schema drift ---
    {"id": "fix1", "text": "Schema drift: a column was renamed upstream (e.g. customer_id became cust_id). Root cause: the source team changed field naming without notice. Fix: rename the new column back to the expected name (rename_column_back), then re-run dependent joins."},
    {"id": "fix6", "text": "Schema drift: a column disappeared from a source table and no new column appeared. Root cause: upstream removed a field. Fix: renaming cannot recover missing data, so escalate_to_human instead of guessing."},
    {"id": "fix7", "text": "Schema drift: several columns changed at once, with multiple missing and multiple new columns. Root cause: a major upstream schema migration. Fix: automatic renaming is ambiguous here, so escalate_to_human with the list of changes."},
    {"id": "fix8", "text": "Schema drift: a new unexpected column was added while every expected column is still present. Root cause: an additive upstream change. Fix: usually harmless, so escalate_to_human for review rather than altering the table."},

    # --- Null spike ---
    {"id": "fix2", "text": "Null spike: a numeric column suddenly has over 20% null values because of a partial upstream outage. Fix: apply impute_nulls (median fill) to keep downstream aggregates usable, and flag the batch for follow-up."},
    {"id": "fix9", "text": "Null spike in a text or categorical column: the upstream system stopped populating the field. Fix: impute_nulls fills the gaps with 'unknown' so downstream grouping and joins do not break."},
    {"id": "fix10", "text": "Null spike in an identifier or key column (names ending in _id) used for joins: imputing would fabricate keys and corrupt joins. Fix: escalate_to_human, or reingest_table only if the source is confirmed healthy."},

    # --- Type mismatch ---
    {"id": "fix3", "text": "Type mismatch: a numeric column starts arriving as text (e.g. '1200' instead of 1200) after a source format change. Fix: apply cast_type_back to restore the expected numeric type, and verify the null rate afterwards."},
    {"id": "fix11", "text": "Type mismatch: a date or timestamp column arrives as text after a format change. Fix: cast_type_back to the expected type. Values that fail to parse become null, so re-check the null rate after casting."},
    {"id": "fix12", "text": "Type mismatch where many values are non-numeric garbage: casting would silently turn them into nulls. Fix: if more than 5% of values would fail the cast, escalate_to_human instead of casting."},

    # --- Volume drop ---
    {"id": "fix4", "text": "Volume drop: the row count fell far below the baseline, indicating a broken upstream extract. Fix: pause downstream consumers and re-load the table with reingest_table once the source is confirmed healthy."},
    {"id": "fix13", "text": "Volume drop of 10-40% caused by a timed-out or partial extract. Fix: reingest_table to backfill the missing rows. This is the most expensive action, so consider the cost on large tables."},
    {"id": "fix14", "text": "Volume drop to zero or near-zero rows: usually a complete source outage, and re-loading would pull nothing useful. Fix: escalate_to_human and check the source system before any reingest."},

    # --- Categorical inconsistency ---
    {"id": "fix5", "text": "Categorical inconsistency: a category column shows many more distinct values than expected because of inconsistent casing or formatting (e.g. 'electronics' vs 'ELECTRONICS'). Fix: normalize_categories to standardize casing and formatting."},
    {"id": "fix15", "text": "Categorical inconsistency from spaces versus underscores or stray whitespace in category labels. Root cause: a source system changed its label formatting. Fix: normalize_categories to lowercase and use underscores consistently."},
    {"id": "fix16", "text": "Distinct category count rose because genuinely new categories were introduced (e.g. a new product line). Normalizing would merge real categories and destroy information. Fix: escalate_to_human to confirm before changing anything."},

    # --- General guidance ---
    {"id": "fix17", "text": "Multiple simultaneous failures: handle each affected table separately and verify after each fix, because one fix can resolve others (reingest_table on a table clears most issues in that table)."},
    {"id": "fix18", "text": "Cost-sensitive remediation: reingest_table is the most expensive action. Prefer targeted fixes (rename_column_back, cast_type_back, impute_nulls, normalize_categories) when they fully resolve the issue, and reserve reingest_table for missing rows."},
]