from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from src.config import MODELS, PRICE_TABLE, ModelConfig


@dataclass
class UsageLog:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    models_used: dict[str, str] = field(default_factory=dict)

    def add(self, model: str, inp: int, out: int) -> None:
        self.calls += 1
        self.input_tokens += inp
        self.output_tokens += out
        pin, pout = PRICE_TABLE.get(model, (0.0, 0.0))
        self.estimated_cost_usd += (inp / 1_000_000) * pin + (out / 1_000_000) * pout


class LLMClient(ABC):
    usage: UsageLog

    @abstractmethod
    async def complete(self, *, system: str, user: str, model: str, step: str = "") -> str:
        ...


class MockLLMClient(LLMClient):
  def __init__(self) -> None:
      self.usage = UsageLog()

  async def complete(self, *, system: str, user: str, model: str, step: str = "") -> str:
      inp = len(system) // 4 + len(user) // 4
      out = 800
      self.usage.add("mock", inp, out)
      if step == "01_evidence" or "書記" in system:
          payload = {
              "evidences": [
                  {"id": "E01", "source": "sample.md", "fact": "市場調査メモ: 需要は中程度", "confidence": "estimated"},
                  {"id": "E02", "source": "sample.md", "fact": "予算上限は300万円", "confidence": "verified"},
                  {"id": "E03", "source": "sample.md", "fact": "既存代替は無料アプリが主流", "confidence": "verified"},
              ]
          }
      elif step == "02_proponent" or ("proponent" in system and "独立" in system):
          payload = {
              "role": "proponent",
              "stance": "conditional_go",
              "confidence_score": 7,
              "claim": "小規模実証から開始し、差別化指標を3ヶ月で検証する案が最短。",
              "cited_evidence_ids": ["E02", "E03"],
              "missing_info": ["顧客の支払意欲の定量"],
          }
      elif step == "03_customer" or ("customer" in system and "独立" in system):
          payload = {
              "role": "customer",
              "stance": "hold",
              "confidence_score": 5,
              "claim": "無料代替があるため、明確な追加価値がなければ選ばれにくい。",
              "cited_evidence_ids": ["E03"],
              "missing_info": ["価格感度調査"],
          }
      elif step == "04_risk" or "risk_auditor" in system:
          payload = {
              "role": "risk_auditor",
              "stance": "conditional_go",
              "confidence_score": 6,
              "claim": "予算超過と検証未了のまま本開発に進むリスクが大きい。",
              "cited_evidence_ids": ["E02", "E03"],
              "missing_info": ["撤退ラインの数値合意"],
          }
      elif step.startswith("05_debate") or ("05" in step and "debate" in step):
          if step.endswith("r2"):
              payload = {
                  "critiques": [
                      {
                          "from_role": "risk_auditor",
                          "target_role": "proponent",
                          "argument_text": "R2: 撤退ラインの数値が次アクションに未リンク。",
                          "acknowledged_point": "R1の差別化指摘は反映余地あり。",
                          "challenge_point": "kill criteria と success_metric を対応付けること。",
                      }
                  ]
              }
          else:
              payload = {
                  "critiques": [
                      {
                          "from_role": "customer",
                          "target_role": "proponent",
                          "argument_text": "無料代替に対する差別化が弱い。",
                          "acknowledged_point": "小規模実証先行は妥当。",
                          "challenge_point": "E03のみでは選好を証明できない。",
                      }
                  ]
              }
      elif step == "08_review" or "プレゼン資料レビュー" in system:
          payload = {
              "reviews": [
                  {"slide_num": 1, "severity": "ok", "comment": "verdictと一致"},
                  {"slide_num": 4, "severity": "warn", "comment": "kill criteriaをもう1 bullet追加推奨"},
              ]
          }
      elif step == "09_reconcile" or "会議後" in system:
          payload = {
              "issues": [
                  {
                      "kind": "wording",
                      "slide_num": 1,
                      "detail": "mock: 会議で強調した表現がdecision.summaryと微差",
                  }
              ]
          }
      elif step == "06_judge" or "議長" in system or "ジャッジ" in system:
          payload = {
              "verdict": "small_test_first",
              "summary": "小さく試してから本判断。",
              "overall_confidence": 6,
              "options_compared": [
                  {"option": "案A: 実証先行", "pros": "リスク低", "cons": "収益遅延", "evidence_ids": ["E02"], "score": 75},
                  {"option": "案B: 一気開発", "pros": "早い", "cons": "予算超過", "evidence_ids": ["E02"], "score": 35},
                  {"option": "何もしない", "pros": "コストゼロ", "cons": "機会損失", "evidence_ids": ["E01"], "score": 40},
              ],
              "unresolved_risks": ["価格感度未検証"],
              "kill_criteria": ["3ヶ月で有料転換5%未満なら中止", "累計コスト300万超で停止"],
              "next_actions": [
                  {"action": "実証計画作成", "owner": "企画", "deadline": "2週間", "success_metric": "承認取得"},
              ],
          }
      elif step == "07_slides" or "6枚" in system:
          payload = {
              "slides": [
                  {"slide_num": 1, "title": "結論", "bullets": ["small_test_first", "確度6", "まず実証"]},
                  {"slide_num": 2, "title": "根拠", "bullets": ["E02予算", "E03代替", "E01需要"]},
                  {"slide_num": 3, "title": "比較", "bullets": ["A実証75点", "B一気35点", "無40点"]},
                  {"slide_num": 4, "title": "リスク", "bullets": ["価格感度未検証"]},
                  {"slide_num": 5, "title": "撤退", "bullets": ["転換5%未満中止", "300万超停止"]},
                  {"slide_num": 6, "title": "次", "bullets": ["実証計画2週間"]},
              ]
          }
      else:
          payload = {"ok": True}
      return json.dumps(payload, ensure_ascii=False)


class VertexLLMClient(LLMClient):
    def __init__(self, project: str, location: str, cfg: ModelConfig = MODELS) -> None:
        self.project = project
        self.location = location
        self.cfg = cfg
        self.usage = UsageLog()
        try:
            import vertexai
            from vertexai.generative_models import GenerationConfig, GenerativeModel
        except ImportError as e:
            raise RuntimeError("Install vertex extra: pip install -e '.[vertex]'") from e
        vertexai.init(project=project, location=location)
        self._GenerationConfig = GenerationConfig
        self._GenerativeModel = GenerativeModel

    async def complete(self, *, system: str, user: str, model: str, step: str = "") -> str:
        generation_config = self._GenerationConfig(
            temperature=self.cfg.temperature,
            response_mime_type="application/json",
        )
        gm = self._GenerativeModel(model, system_instruction=system)
        response = gm.generate_content(user, generation_config=generation_config)
        text = response.text or "{}"
        inp = len(system) // 4 + len(user) // 4
        out = len(text) // 4
        self.usage.add(model, inp, out)
        return text


def build_client(provider: str) -> LLMClient:
    if provider == "mock":
        return MockLLMClient()
    if provider == "vertex":
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "asia-northeast1")
        if not project:
            raise RuntimeError("Set GOOGLE_CLOUD_PROJECT for vertex provider")
        return VertexLLMClient(project, location)
    raise ValueError(f"unknown provider: {provider}")