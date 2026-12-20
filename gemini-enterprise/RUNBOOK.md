# 会社 Gemini Enterprise — 運用手順

## エージェント4体（推奨）

| エージェント | システムプロンプトファイル |
|--------------|---------------------------|
| A 根拠書記 | `agents/A_evidence_system.txt` |
| B 合議（3回実行） | B1/B2/B3 |
| C 討論・ジャッジ | `C_debate_system.txt` → `C_judge_system.txt` |
| D スライド | `D_slides_system.txt` + 社内PPTテンプレ添付 |

同期: `konkyo-gogi sync-gemini`

## 自宅から会社へ

1. 自宅CLIで `packet/` まで作成
2. 社内許可経路で `HANDOFF.md` + JSON を共有
3. 会社チャットで「HANDOFFのステップ2から」と入力

## ユーザーメッセージ雛形

`user_templates/handoff_user_message.md` を参照。