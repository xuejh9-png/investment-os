def test_backup_restore_preserves_data_with_wal_enabled(repo, tmp_path):
    repo.add_account("原始账户", "bank", opening_cash=1234, cash_verified=True)
    backup = repo.backup(tmp_path / "backup.db")

    restored = type(repo)(tmp_path / "restored.db")
    restored.add_account("将被覆盖", "cash", opening_cash=1, cash_verified=True)
    restored.restore(backup)

    accounts = restored.list_accounts()
    assert [row["name"] for row in accounts] == ["原始账户"]
    assert accounts[0]["opening_cash"] == 1234
