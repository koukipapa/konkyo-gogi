# 根拠合議 KonkyoGogi — 個人 CLI + 会社9体 運用（v1.0）

## ローカル常駐（おすすめ）

```bash
pip install -e ".[server]"
konkyo-gogi serve --open    # http://127.0.0.1:18765
```

ブラウザから「合議を実行」。ターミナルを開いたまま常駐。

## 自宅（CLI）

```bash
konkyo-gogi run --mock
konkyo-gogi run --mock --with-review
```

成果物: `output/<run_id>/proposal.pptx`, `packet/HANDOFF.md`

## 自宅（本番 API）

```bash
cp .env.example .env   # 編集して source または export
konkyo-gogi run --provider vertex --debate-rounds 2
```

## 会社 Gemini（9体）

| # | エージェント | ファイル |
|---|-------------|----------|
| 01 | KG-01/09｜根拠書記 | `agents/A_evidence_system.txt` |
| 02–04 | 合議（別チャット×3） | B1/B2/B3 |
| 05 | 討論（最大2R） | `C_debate_system.txt` |
| 06 | 最終判断 | `C_judge_system.txt` |
| 07 | スライド | `D_slides_system.txt` |
| 08 | プレゼン審査（任意） | `D_reviewer_system.txt` |
| 09 | 整合検証（任意） | `D_reconciler_system.txt` |

`konkyo-gogi sync-gemini` → `ALL_AGENTS_SYSTEM_PROMPTS_BUNDLE.txt` を情シスへ

## CLI 08 / 09（既存案件）

```bash
konkyo-gogi review --mock --run-id run_xxxxxxxx
konkyo-gogi reconcile --mock --run-id run_xxxxxxxx
konkyo-gogi reconcile --mock --run-id run_xxxxxxxx --revised-slides ./meeting-edits.txt
```

## 引き継ぎ

1. 自宅で `packet/` まで
2. 社内経路で JSON + `HANDOFF.md`
3. `user_templates/handoff_user_message.md` で KG-05 以降を継続