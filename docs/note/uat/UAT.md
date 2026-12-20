# UAT — KonkyoGogi v0.1.0

実施者: （本人）  
環境: macOS / Python 3.11+

## ケース1: モックE2E

| 手順 | 期待結果 | 結果 | 証跡 |
|------|----------|------|------|
| `pip install -e ".[dev]"` | 成功 | OK | test-log.md |
| `pytest` | pass | OK | test-log.md |
| `konkyo-gogi run --mock` | output/run_* 生成 | OK run_e1da5b2d | screenshots/01-cli-run-mock.png |
| `proposal.pptx` 存在 | 6スライド | OK | screenshots/03-pptx-preview.png |
| `packet/HANDOFF.md` | 存在 | OK | |

## ケース2: Gemini同期

| 手順 | 期待結果 | 結果 | 証跡 |
|------|----------|------|------|
| `konkyo-gogi sync-gemini` | agents/*.txt 9本 | | screenshots/04-gemini-sync.png |

## ケース3: Vertex（任意・社内）

| 手順 | 期待結果 | 結果 | 証跡 |
|------|----------|------|------|
| `GOOGLE_CLOUD_PROJECT=... konkyo-gogi run --provider vertex` | decision.json 妥当 | | |

## 不具合・メモ

- （UAT実施後に追記）