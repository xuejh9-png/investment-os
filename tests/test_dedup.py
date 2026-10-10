def test_csv_duplicate_import_is_idempotent(repo):
    repo.add_account("A", "brokerage", opening_cash=0, cash_verified=True)
    csv_text = """external_id,occurred_at,account,type,symbol,name,market,quantity,price,amount,fee,tax,currency,transfer_ref,source,note
same-1,2026-10-10T10:00:00+08:00,A,BUY,600000,测试,CN,100,10,,5,0,CNY,,test,
"""
    first = repo.import_transactions_csv(csv_text)
    second = repo.import_transactions_csv(csv_text)
    assert first == {"imported": 1, "duplicates": 0, "errors": []}
    assert second == {"imported": 0, "duplicates": 1, "errors": []}
    assert len(repo.list_transactions()) == 1


def test_disclosure_duplicate_is_idempotent(repo):
    payload = {
        "symbol": "000538", "title": "年度报告", "published_at": "2026-10-09T18:00:00+08:00",
        "fetched_at": "2026-10-09T18:01:00+08:00", "source": "manual",
        "source_url": "https://example.com/report.pdf", "importance": "major",
    }
    first, first_id = repo.add_disclosure(**payload)
    second, second_id = repo.add_disclosure(**payload)
    assert first is True and second is False
    assert first_id == second_id
    assert len(repo.list_disclosures()) == 1

