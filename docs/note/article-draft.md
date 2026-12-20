# 【下書き】根拠合議を自分用CLIと会社Geminiで回す — 作り方ログ

> 有料/無料の切り分けは執筆時に決定。本ファイルは開発と同時更新する。

## はじめに（無料向け予定）

- 企画職が「白紙→稟議パック」まで時間がかかる課題
- SaaSは売らず、**個人CLI + 会社エージェント**二刀流にした理由

## アーキテクチャ

（リポジトリ `docs/SRS.md` 参照 — 図はUATスクショを挿入）

## 開発ログ

- 質疑: `conversation-log.md`
- UAT: `uat/UAT.md`

## 有料向け（予定）

- `gemini-enterprise/agents/*.txt` 全文
- `user_templates/` 貼り付け雛形
- HANDOFF テンプレ

## スクリーンショット挿入位置

| ファイル | 内容 |
|----------|------|
| `uat/screenshots/01-cli-run-mock.png` | `konkyo-gogi run --mock` 成功 |
| `uat/screenshots/02-output-folder.png` | output/run_xxx 一覧 |
| `uat/screenshots/03-pptx-preview.png` | proposal.pptx |
| `uat/screenshots/04-gemini-sync.png` | sync-gemini 後の agents |