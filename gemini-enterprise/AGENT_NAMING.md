# Gemini Enterprise エージェント命名（9体）

**プレフィックス `KG` = 根拠合議（KonkyoGogi）**  
表示名の **01/09〜09/09** で利用順が分かるようにしています。

| # | エージェント表示名（推奨） | 管理用ID（英小文字可） | システムプロンプト |
|---|---------------------------|------------------------|-------------------|
| 01 | **KG-01/09｜根拠書記** | `kg-01-evidence` | `A_evidence_system.txt` |
| 02 | **KG-02/09｜合議・推進** | `kg-02-proponent` | `B1_proponent_system.txt` |
| 03 | **KG-03/09｜合議・顧客** | `kg-03-customer` | `B2_customer_system.txt` |
| 04 | **KG-04/09｜合議・リスク** | `kg-04-risk` | `B3_risk_system.txt` |
| 05 | **KG-05/09｜討論** | `kg-05-debate` | `C_debate_system.txt` |
| 06 | **KG-06/09｜最終判断** | `kg-06-judge` | `C_judge_system.txt` |
| 07 | **KG-07/09｜スライド化** | `kg-07-slides` | `D_slides_system.txt` |
| 08 | **KG-08/09｜プレゼン審査** | `kg-08-review` | `D_reviewer_system.txt` |
| 09 | **KG-09/09｜整合検証** | `kg-09-reconcile` | `D_reconciler_system.txt` |

## 標準の利用順

```text
01 → 02・03・04（この3つは互いの出力を見せずに別チャットで実行）→ 05 → 06 → 07
会議前後: 08（任意）→ 会議後 09（任意）
```

## 05 討論エージェントの補足

1体のシステムプロンプトを、**推進・顧客・リスクの3視点でチャットを3回**実行してください。  
ユーザーメッセージ先頭に `あなたの role は proponent`（customer / risk_auditor）を明記します。

## 一括コピー用

メール・情シス依頼用: [`ALL_AGENTS_SYSTEM_PROMPTS_BUNDLE.txt`](ALL_AGENTS_SYSTEM_PROMPTS_BUNDLE.txt)

再生成: `konkyo-gogi sync-gemini`