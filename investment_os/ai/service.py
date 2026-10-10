from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Callable

import requests

from investment_os.config import Settings
from investment_os.monitoring.rules import disclosure_triggers_ai
from investment_os.storage.repository import Repository


REQUIRED_FIELDS = {
    "event",
    "thesis_impact",
    "bull_evidence",
    "bear_evidence",
    "risks_uncertainties",
    "next_checks",
    "citations",
}


def validate_ai_output(payload: dict[str, Any]) -> dict[str, Any]:
    missing = sorted(REQUIRED_FIELDS - payload.keys())
    citations = payload.get("citations") or []
    payload["validation_status"] = (
        "pending_verification" if missing or not citations else "source_cited_pending_human_review"
    )
    payload["validation_notes"] = {
        "missing_fields": missing,
        "has_citations": bool(citations),
        "independent_fact_confirmation": False,
    }
    return payload


@dataclass
class AIResearchService:
    repo: Repository
    settings: Settings
    request_fn: Callable[..., Any] = requests.post

    def enabled(self) -> bool:
        return bool(self.settings.ai_api_key and self.settings.ai_model and self.settings.ai_base_url)

    def _estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens * self.settings.ai_input_cny_per_million_tokens
            + output_tokens * self.settings.ai_output_cny_per_million_tokens
        ) / 1_000_000

    def _call(self, system: str, user: str) -> tuple[dict[str, Any], dict[str, Any]]:
        started = time.perf_counter()
        endpoint = f"{self.settings.ai_base_url.rstrip('/')}/chat/completions"
        response = self.request_fn(
            endpoint,
            headers={"Authorization": f"Bearer {self.settings.ai_api_key}", "Content-Type": "application/json"},
            json={
                "model": self.settings.ai_model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
            },
            timeout=60,
        )
        response.raise_for_status()
        body = response.json()
        content = body["choices"][0]["message"]["content"]
        usage = body.get("usage", {})
        meta = {
            "input_tokens": int(usage.get("prompt_tokens", 0)),
            "output_tokens": int(usage.get("completion_tokens", 0)),
            "duration_ms": round((time.perf_counter() - started) * 1000),
        }
        return json.loads(content), meta

    def process(self, disclosure: dict[str, Any], *, simulate: bool = False) -> dict[str, Any]:
        if not disclosure_triggers_ai(disclosure):
            return {"status": "skipped_no_event", "calls": 0}
        if self.repo.monthly_ai_cost() >= self.settings.ai_monthly_budget_cny:
            return {"status": "blocked_budget", "calls": 0}
        if simulate:
            output = validate_ai_output(
                {
                    "event": f"【模拟演示】检测到事件：{disclosure['title']}",
                    "thesis_impact": "模拟内容，不构成事实或投资建议；需由用户结合原文更新研究假设。",
                    "bull_evidence": [],
                    "bear_evidence": [],
                    "risks_uncertainties": ["当前记录为无模型密钥时的流程演示"],
                    "next_checks": ["打开原始链接，核对发布日期、报告期、数字单位和上下文"],
                    "citations": ([{"url": disclosure["source_url"], "paragraph": "未提取"}]
                                  if disclosure.get("source_url") else []),
                }
            )
            self.repo.add_ai_run(
                disclosure_id=disclosure["id"], run_type="analysis", provider="simulation",
                model=None, is_simulated=True, status=output["validation_status"], output=output,
            )
            review = {
                "review": "【模拟复核】尚未完成外部事实验证。",
                "checks": ["来源真实性", "报告期与披露时间", "数字单位", "一次性利润", "反方证据"],
                "validation_status": "pending_human_verification",
            }
            self.repo.add_ai_run(
                disclosure_id=disclosure["id"], run_type="review", provider="simulation",
                model=None, is_simulated=True, status="pending_human_verification", output=review,
            )
            return {"status": "simulated", "calls": 0, "records": 2, "analysis": output, "review": review}
        if not self.enabled():
            return {"status": "skipped_not_configured", "calls": 0}

        source = {
            "title": disclosure["title"], "published_at": disclosure.get("published_at"),
            "source_url": disclosure.get("source_url"), "content": disclosure.get("content"),
        }
        system = (
            "你是审慎的投资研究助手。只根据提供的原始材料返回JSON。证据不足就明确说不能下结论。"
            "不得给出交易指令。字段必须包含 event, thesis_impact, bull_evidence, bear_evidence, "
            "risks_uncertainties, next_checks, citations。"
        )
        try:
            output, meta = self._call(system, json.dumps(source, ensure_ascii=False))
            output = validate_ai_output(output)
            cost = self._estimate_cost(meta["input_tokens"], meta["output_tokens"])
            self.repo.add_ai_run(
                disclosure_id=disclosure["id"], run_type="analysis", provider="openai_compatible",
                model=self.settings.ai_model, status=output["validation_status"], output=output,
                estimated_cost_cny=cost, **meta,
            )
            review_prompt = json.dumps({"source": source, "analysis": output}, ensure_ascii=False)
            review, review_meta = self._call(
                "独立复核所给分析，仅返回JSON。检查来源、数字口径、报告期、披露时间、一次性利润、遗漏反证和引用真实性。",
                review_prompt,
            )
            review_cost = self._estimate_cost(review_meta["input_tokens"], review_meta["output_tokens"])
            self.repo.add_ai_run(
                disclosure_id=disclosure["id"], run_type="review", provider="openai_compatible",
                model=self.settings.ai_model, status="pending_human_verification", output=review,
                estimated_cost_cny=review_cost, **review_meta,
            )
            return {"status": "completed", "calls": 2, "analysis": output, "review": review}
        except Exception as exc:
            self.repo.add_ai_run(
                disclosure_id=disclosure["id"], run_type="analysis", provider="openai_compatible",
                model=self.settings.ai_model, status="failed", error=str(exc),
            )
            return {"status": "failed", "calls": 1, "error": str(exc)}

