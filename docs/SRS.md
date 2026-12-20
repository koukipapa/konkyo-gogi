# システム要件定義書（SRS）— KonkyoGogi v1.0

## 1. 構成
| 層 | 技術 |
|----|------|
| CLI | Python 3.11+, `konkyo-gogi` |
| スキーマ | Pydantic (`schemas/state.py`) |
| LLM | Mock / Vertex Gemini 2.5 (lite, flash, pro) |
| 出力 | JSON, python-pptx |

## 2. 機能要件
| ID | 要件 |
|----|------|
| FR-01 | `theme.md` パース（問い・制約・骨子・期限） |
| FR-02 | sources 読込 PDF/MD/TXT/CSV |
| FR-03 | パイプライン asyncio 並列（02-04） |
| FR-04 | JSON抽出・Pydantic検証 |
| FR-05 | state/decision/slides JSON 保存 |
| FR-06 | proposal.pptx 6枚生成 |
| FR-07 | packet + HANDOFF 生成 |
| FR-08 | `sync-gemini` で prompts 同期 |

## 3. 非機能
| ID | 要件 |
|----|------|
| NFR-01 | temperature=0 デフォルト |
| NFR-02 | meta.estimated_cost_usd 記録 |
| NFR-03 | .env はgitignore、秘密情報コミット禁止 |

## 4. CLI
```bash
konkyo-gogi run --mock --debate-rounds 2
konkyo-gogi run --mock --with-review
konkyo-gogi run --provider vertex
konkyo-gogi review --run-id <id> --mock
konkyo-gogi reconcile --run-id <id> --mock
konkyo-gogi sync-gemini
```

## 5. ディレクトリ
`prompts/` 正本、`gemini-enterprise/agents/` 同期先、`docs/note/` 記事・UATログ。