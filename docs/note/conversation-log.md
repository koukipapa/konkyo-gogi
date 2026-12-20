# note用 — 開発チャット質疑ログ（要約）

記事化用に、Cursor上の検討経緯を時系列で記録する。

## 2025-12-20 企画・設計

| # | 質問・論点 | 結論 |
|---|------------|------|
| 1 | Cursorで精度の高いマルチエージェント企画アプリは作れるか | 可能。根拠ID・独立並列・討論上限・JSON強制が鍵 |
| 2 | ニッチはあるか | 「根拠付き決裁パッケージ」に絞れば差別化可 |
| 3 | Gemini Enterprise 併用 | `llm_client`差替え＋システムプロンプト資産化 |
| 4 | PPT先 vs ラウンド0先 | **ラウンド0（合議）→PPT** が精度向き |
| 5 | ネーミング | Deliberaは既存SaaSと衝突 → **根拠合議 / KonkyoGogi** |
| 6 | SaaS販売 | リスク高 → **個人利用＋プロンプト資産**に pivot |
| 7 | 添付ファイル・NDA | 社内Enterprise利用なら案件毎NDAは不要になりやすい |
| 8 | note掲載リスク | フルSaaSより手順＋プロンプトパッケージなら低リスク |
| 9 | 自宅→会社継続 | **案件パケット（JSON+HANDOFF）** でメール/Drive連携 |
| 10 | APIコスパ | Flash-Lite/Flash + Proをジャッジのみ |

## 実装決定（本リポジトリ）

- GitHub: `konkyo-gogi`（個人private想定）
- MVP: CLI + mock E2E + Vertex optional
- 記事: `docs/note/article-draft.md` に作り方・UATを追記