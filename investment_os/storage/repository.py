from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from investment_os.storage.db import connect, db_session, initialize

TRANSACTION_TYPES = {
    "BUY",
    "SELL",
    "FEE",
    "DIVIDEND",
    "DEPOSIT",
    "WITHDRAWAL",
    "TRANSFER_IN",
    "TRANSFER_OUT",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Repository:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        initialize(self.db_path)

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with connect(self.db_path) as conn:
            return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        with db_session(self.db_path) as conn:
            cur = conn.execute(sql, tuple(params))
            return int(cur.lastrowid or 0)

    def add_account(
        self,
        name: str,
        account_type: str,
        currency: str = "CNY",
        opening_cash: float | None = None,
        opening_as_of: str | None = None,
        cash_verified: bool = False,
        notes: str | None = None,
    ) -> int:
        return self.execute(
            """INSERT INTO accounts(name, account_type, currency, opening_cash,
               opening_as_of, cash_verified, notes) VALUES(?,?,?,?,?,?,?)""",
            (name, account_type, currency, opening_cash, opening_as_of, int(cash_verified), notes),
        )

    def get_account_by_name(self, name: str) -> dict[str, Any] | None:
        rows = self.query("SELECT * FROM accounts WHERE name=?", (name,))
        return rows[0] if rows else None

    def list_accounts(self) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM accounts ORDER BY id")

    @staticmethod
    def validate_transaction(row: dict[str, Any]) -> dict[str, Any]:
        normalized = {str(k).strip(): v for k, v in row.items()}
        required = ["external_id", "occurred_at", "account", "type"]
        missing = [key for key in required if not str(normalized.get(key, "")).strip()]
        if missing:
            raise ValueError(f"缺少字段: {', '.join(missing)}")
        tx_type = str(normalized["type"]).strip().upper()
        if tx_type not in TRANSACTION_TYPES:
            raise ValueError(f"不支持的交易类型: {tx_type}")
        for key in ("quantity", "price", "amount", "fee", "tax"):
            value = normalized.get(key)
            normalized[key] = None if value in (None, "") else float(value)
        if tx_type in {"BUY", "SELL"}:
            if not normalized.get("symbol"):
                raise ValueError("买卖交易必须提供 symbol")
            if not normalized.get("quantity") or not normalized.get("price"):
                raise ValueError("买卖交易必须提供大于0的 quantity 和 price")
            if normalized["quantity"] <= 0 or normalized["price"] <= 0:
                raise ValueError("quantity 和 price 必须大于0")
        if tx_type in {"DEPOSIT", "WITHDRAWAL", "TRANSFER_IN", "TRANSFER_OUT", "DIVIDEND"}:
            if normalized.get("amount") is None or normalized["amount"] < 0:
                raise ValueError(f"{tx_type} 必须提供非负 amount")
        normalized["type"] = tx_type
        normalized["currency"] = str(normalized.get("currency") or "CNY").upper()
        normalized["source"] = str(normalized.get("source") or "manual")
        normalized["fee"] = normalized.get("fee") or 0.0
        normalized["tax"] = normalized.get("tax") or 0.0
        return normalized

    def add_transaction(self, row: dict[str, Any]) -> tuple[bool, str]:
        row = self.validate_transaction(row)
        account = self.get_account_by_name(str(row["account"]).strip())
        if not account:
            raise ValueError(f"账户不存在: {row['account']}")
        try:
            self.execute(
                """INSERT INTO transactions(
                    external_id, occurred_at, account_id, type, symbol, name, market,
                    quantity, price, amount, fee, tax, currency, transfer_ref, source, note
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    str(row["external_id"]).strip(),
                    str(row["occurred_at"]).strip(),
                    account["id"],
                    row["type"],
                    str(row.get("symbol") or "").strip() or None,
                    str(row.get("name") or "").strip() or None,
                    str(row.get("market") or "CN").strip(),
                    row.get("quantity"),
                    row.get("price"),
                    row.get("amount"),
                    row["fee"],
                    row["tax"],
                    row["currency"],
                    str(row.get("transfer_ref") or "").strip() or None,
                    row["source"],
                    str(row.get("note") or "").strip() or None,
                ),
            )
            return True, "已导入"
        except sqlite3.IntegrityError as exc:
            if "external_id" in str(exc):
                return False, "重复 external_id，已跳过"
            raise

    def import_transactions_csv(self, csv_content: bytes | str) -> dict[str, Any]:
        text = csv_content.decode("utf-8-sig") if isinstance(csv_content, bytes) else csv_content
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV 为空或没有表头")
        imported = duplicate = 0
        errors: list[str] = []
        for line_no, row in enumerate(reader, start=2):
            try:
                created, message = self.add_transaction(row)
                imported += int(created)
                duplicate += int(not created)
            except Exception as exc:
                errors.append(f"第 {line_no} 行: {exc}")
        return {"imported": imported, "duplicates": duplicate, "errors": errors}

    def import_nav_csv(self, csv_content: bytes | str) -> dict[str, Any]:
        text = csv_content.decode("utf-8-sig") if isinstance(csv_content, bytes) else csv_content
        reader = csv.DictReader(io.StringIO(text))
        required = {"account_scope", "data_date", "nav", "external_flow", "source"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"净值 CSV 必须包含: {', '.join(sorted(required))}")
        written = 0
        with db_session(self.db_path) as conn:
            for line_no, row in enumerate(reader, start=2):
                try:
                    nav = float(row["nav"])
                    flow = float(row["external_flow"] or 0)
                    if nav < 0:
                        raise ValueError("nav 不能为负")
                    conn.execute(
                        """INSERT INTO nav_history(account_scope,data_date,nav,external_flow,source)
                           VALUES(?,?,?,?,?) ON CONFLICT(account_scope,data_date) DO UPDATE SET
                           nav=excluded.nav,external_flow=excluded.external_flow,source=excluded.source""",
                        (row["account_scope"].strip(), row["data_date"].strip(), nav, flow, row["source"].strip()),
                    )
                    written += 1
                except Exception as exc:
                    raise ValueError(f"第 {line_no} 行: {exc}") from exc
        return {"written": written}

    def list_transactions(self) -> list[dict[str, Any]]:
        return self.query(
            """SELECT t.*, a.name AS account FROM transactions t
               JOIN accounts a ON a.id=t.account_id ORDER BY t.occurred_at, t.id"""
        )

    def update_transaction(self, transaction_id: int, row: dict[str, Any]) -> None:
        row = self.validate_transaction(row)
        account = self.get_account_by_name(str(row["account"]).strip())
        if not account:
            raise ValueError(f"账户不存在: {row['account']}")
        self.execute(
            """UPDATE transactions SET external_id=?,occurred_at=?,account_id=?,type=?,symbol=?,
               name=?,market=?,quantity=?,price=?,amount=?,fee=?,tax=?,currency=?,transfer_ref=?,
               source=?,note=? WHERE id=?""",
            (str(row["external_id"]).strip(), str(row["occurred_at"]).strip(), account["id"],
             row["type"], str(row.get("symbol") or "").strip() or None,
             str(row.get("name") or "").strip() or None, str(row.get("market") or "CN").strip(),
             row.get("quantity"), row.get("price"), row.get("amount"), row["fee"], row["tax"],
             row["currency"], str(row.get("transfer_ref") or "").strip() or None,
             row["source"], str(row.get("note") or "").strip() or None, transaction_id),
        )

    def add_snapshot(self, **values: Any) -> int:
        average_cost = values.get("average_cost")
        if average_cost is None and values.get("market_value") is not None and values.get("floating_pnl") is not None:
            quantity = float(values["quantity"])
            if quantity:
                average_cost = (float(values["market_value"]) - float(values["floating_pnl"])) / quantity
        return self.execute(
            """INSERT OR IGNORE INTO position_snapshots(
              account_id,symbol,name,market,quantity,market_value,floating_pnl,average_cost,
              currency,observed_at,source,verified,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                values["account_id"], values["symbol"], values["name"], values.get("market", "CN"),
                values["quantity"], values.get("market_value"), values.get("floating_pnl"), average_cost,
                values.get("currency", "CNY"), values["observed_at"], values["source"],
                int(values.get("verified", False)), values.get("notes"),
            ),
        )

    def latest_snapshots(self) -> list[dict[str, Any]]:
        return self.query(
            """SELECT p.*, a.name AS account FROM position_snapshots p
               JOIN accounts a ON a.id=p.account_id
               JOIN (SELECT account_id,symbol,MAX(observed_at) observed_at
                     FROM position_snapshots GROUP BY account_id,symbol) latest
                 ON latest.account_id=p.account_id AND latest.symbol=p.symbol
                AND latest.observed_at=p.observed_at
               ORDER BY p.account_id,p.symbol"""
        )

    def upsert_quote(self, quote: dict[str, Any]) -> bool:
        with db_session(self.db_path) as conn:
            before = conn.total_changes
            conn.execute(
                """INSERT INTO quotes_daily(symbol,market,data_date,close,previous_close,currency,
                   source,source_url,fetched_at,validation_status) VALUES(?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(symbol,data_date,source) DO UPDATE SET
                   close=excluded.close,previous_close=excluded.previous_close,
                   fetched_at=excluded.fetched_at,validation_status=excluded.validation_status""",
                (
                    quote["symbol"], quote.get("market", "CN"), quote["data_date"], quote["close"],
                    quote.get("previous_close"), quote.get("currency", "CNY"), quote["source"],
                    quote.get("source_url"), quote.get("fetched_at", utc_now()),
                    quote.get("validation_status", "unverified"),
                ),
            )
            return conn.total_changes > before

    def latest_quotes(self) -> list[dict[str, Any]]:
        return self.query(
            """SELECT q.* FROM quotes_daily q JOIN (
                 SELECT symbol,MAX(data_date) data_date FROM quotes_daily GROUP BY symbol
               ) latest ON latest.symbol=q.symbol AND latest.data_date=q.data_date
               ORDER BY q.symbol,q.fetched_at DESC"""
        )

    def add_watchlist(self, symbol: str, name: str, market: str = "CN", **kwargs: Any) -> bool:
        try:
            self.execute(
                """INSERT INTO watchlist(symbol,name,market,asset_type,theme,priority,status)
                   VALUES(?,?,?,?,?,?,?)""",
                (symbol, name, market, kwargs.get("asset_type", "stock"), kwargs.get("theme"),
                 kwargs.get("priority", "normal"), kwargs.get("status", "watching")),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def list_watchlist(self) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM watchlist ORDER BY priority DESC, added_at")

    def add_research_thesis(self, symbol: str, **values: Any) -> int:
        current = self.query("SELECT COALESCE(MAX(version),0) AS v FROM research_theses WHERE symbol=?", (symbol,))[0]
        version = int(current["v"]) + 1
        evidence = values.get("evidence", [])
        if isinstance(evidence, str):
            evidence = [{"url": line.strip(), "published_at": None} for line in evidence.splitlines() if line.strip()]
        return self.execute(
            """INSERT INTO research_theses(symbol,version,thesis,valuation_method,bear_case,
               base_case,bull_case,catalysts,risks,evidence_json,questions,invalidation_conditions,
               next_review_date,fact_inference_assumption) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (symbol, version, values["thesis"], values.get("valuation_method"), values.get("bear_case"),
             values.get("base_case"), values.get("bull_case"), values.get("catalysts"), values.get("risks"),
             json.dumps(evidence, ensure_ascii=False), values.get("questions"),
             values.get("invalidation_conditions"), values.get("next_review_date"),
             values.get("fact_inference_assumption", "假设")),
        )

    def list_research(self, symbol: str | None = None) -> list[dict[str, Any]]:
        if symbol:
            return self.query("SELECT * FROM research_theses WHERE symbol=? ORDER BY version DESC", (symbol,))
        return self.query("SELECT * FROM research_theses ORDER BY created_at DESC,id DESC")

    @staticmethod
    def disclosure_uid(symbol: str, title: str, published_at: str | None, source_url: str) -> str:
        raw = "|".join([symbol.strip(), title.strip(), published_at or "", source_url.strip()])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def add_disclosure(self, **values: Any) -> tuple[bool, int | None]:
        uid = values.get("uid") or self.disclosure_uid(
            values["symbol"], values["title"], values.get("published_at"), values["source_url"]
        )
        try:
            row_id = self.execute(
                """INSERT INTO disclosures(uid,symbol,title,published_at,fetched_at,source,
                   source_url,local_path,content,file_hash,importance,validation_status)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (uid, values["symbol"], values["title"], values.get("published_at"),
                 values.get("fetched_at", utc_now()), values.get("source", "manual"), values["source_url"],
                 values.get("local_path"), values.get("content"), values.get("file_hash"),
                 values.get("importance", "normal"), values.get("validation_status", "unverified")),
            )
            return True, row_id
        except sqlite3.IntegrityError:
            rows = self.query("SELECT id FROM disclosures WHERE uid=?", (uid,))
            return False, rows[0]["id"] if rows else None

    def list_disclosures(self) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM disclosures ORDER BY COALESCE(published_at,fetched_at) DESC")

    def add_alert(self, **values: Any) -> bool:
        try:
            self.execute(
                """INSERT INTO alerts(fingerprint,alert_type,severity,symbol,title,detail,basis_json,
                   triggered_at,status,source_ref) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (values["fingerprint"], values["alert_type"], values["severity"], values.get("symbol"),
                 values["title"], values["detail"], json.dumps(values.get("basis", {}), ensure_ascii=False),
                 values.get("triggered_at", utc_now()), values.get("status", "unread"), values.get("source_ref")),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def list_alerts(self) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM alerts ORDER BY triggered_at DESC")

    def mark_alert_read(self, alert_id: int) -> None:
        self.execute("UPDATE alerts SET status='read' WHERE id=?", (alert_id,))

    def add_job_run(self, **values: Any) -> int:
        return self.execute(
            """INSERT INTO job_runs(job_name,provider,started_at,finished_at,status,data_date,
               rows_written,message) VALUES(?,?,?,?,?,?,?,?)""",
            (values["job_name"], values.get("provider"), values.get("started_at", utc_now()),
             values.get("finished_at", utc_now()), values["status"], values.get("data_date"),
             values.get("rows_written", 0), values.get("message")),
        )

    def list_job_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM job_runs ORDER BY started_at DESC LIMIT ?", (limit,))

    def add_ai_run(self, **values: Any) -> int:
        return self.execute(
            """INSERT INTO ai_runs(disclosure_id,run_type,provider,model,is_simulated,status,
               output_json,input_tokens,output_tokens,estimated_cost_cny,duration_ms,retry_count,error)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (values.get("disclosure_id"), values["run_type"], values["provider"], values.get("model"),
             int(values.get("is_simulated", False)), values["status"],
             json.dumps(values.get("output"), ensure_ascii=False) if values.get("output") is not None else None,
             values.get("input_tokens", 0), values.get("output_tokens", 0),
             values.get("estimated_cost_cny", 0), values.get("duration_ms"),
             values.get("retry_count", 0), values.get("error")),
        )

    def list_ai_runs(self) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM ai_runs ORDER BY created_at DESC,id DESC")

    def monthly_ai_cost(self, month: str | None = None) -> float:
        month = month or date.today().strftime("%Y-%m")
        row = self.query(
            "SELECT COALESCE(SUM(estimated_cost_cny),0) AS total FROM ai_runs WHERE substr(created_at,1,7)=?",
            (month,),
        )[0]
        return float(row["total"])

    def backup(self, target: Path) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        with connect(self.db_path) as source, sqlite3.connect(target) as destination:
            source.backup(destination)
        return target

    def restore(self, source: Path) -> None:
        with sqlite3.connect(source) as candidate:
            version = candidate.execute(
                "SELECT value FROM schema_meta WHERE key='schema_version'"
            ).fetchone()
            if not version:
                raise ValueError("备份文件不是有效的 Investment OS 数据库")
            # SQLite native backup safely replaces a WAL-enabled destination.
            # A raw file copy can leave the destination's old -wal file active.
            with sqlite3.connect(self.db_path) as destination:
                candidate.backup(destination)
        initialize(self.db_path)

    def export_zip(self, target: Path) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        tables = [
            "accounts", "transactions", "position_snapshots", "quotes_daily", "watchlist",
            "research_theses", "disclosures", "alerts", "ai_runs", "job_runs", "nav_history",
        ]
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for table in tables:
                rows = self.query(f"SELECT * FROM {table}")
                buffer = io.StringIO()
                if rows:
                    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
                    writer.writeheader()
                    writer.writerows(rows)
                archive.writestr(f"{table}.csv", buffer.getvalue())
        return target
