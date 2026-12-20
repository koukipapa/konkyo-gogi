# 業務要件定義書（BRD）— 根拠合議 KonkyoGogi v1.0

## 1. 目的
企画職がお題・骨子・資料から、根拠付きの合議結果・判断JSON・6枚PPTを短期間で作成し、会社Gemini Enterpriseへ引き継ぐ。

## 2. 利用者
- 本人のみ（個人利用）

## 3. スコープ
### In
- 資料取込（MD/TXT/CSV/PDF）
- 根拠抽出 → 独立合議 → 討論(最大2R) → ジャッジ → スライド文言 → PPTX
- 任意: 08 プレゼン審査 / 09 会議後整合（CLI サブコマンド）
- 案件パケット出力（HANDOFF）
- Gemini Enterprise 向けシステムプロンプト同期

### Out
- マルチテナントSaaS、課金、他者提供
- 社内機密のクラウド外持ち出し（本ツールは自宅は非社内資料のみ）

## 4. 業務フロー
1. `input/theme.md` + `sources/` 配置
2. CLI `konkyo-gogi run --mock|--provider vertex`
3. `output/<run_id>/` 確認
4. `packet/` を会社メール/Drive経由で会社エージェントに継続

## 5. 成功指標
- 1案件あたり60分以内に判断JSON+草案PPT（モック除く）
- 根拠ID未引用の主張がバリデーションで検出される

## 6. 制約
- debate max 2（v1.0 で2ラウンド実装、`--debate-rounds 1` で短縮可）
- LLM呼出し上限は設計上 ~11回/案件