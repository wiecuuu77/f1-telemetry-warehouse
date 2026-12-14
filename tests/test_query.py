from query import split_statements


def test_split_statements_ignores_semicolons_in_comments():
    sql = """
    -- komentarz; z średnikiem
    CREATE OR REPLACE VIEW a AS SELECT 1;  -- jeszcze jeden; komentarz
    CREATE OR REPLACE VIEW b AS SELECT 2;
    """
    assert split_statements(sql) == [
        "CREATE OR REPLACE VIEW a AS SELECT 1",
        "CREATE OR REPLACE VIEW b AS SELECT 2",
    ]


def test_split_statements_single_query_without_trailing_semicolon():
    assert split_statements("SELECT 1") == ["SELECT 1"]
