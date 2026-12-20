# 根拠合議（KonkyoGogi）

**GitHub:** https://github.com/koukipapa/konkyo-gogi（public）

個人利用向けの企画合議パイプライン。資料とお題から根拠ID付きの合議→判断JSON→6枚PPTXを生成します。  
会社の Gemini Enterprise 用システムプロンプトは `gemini-enterprise/` に正本と同期しています。

## セットアップ

```bash
cd /Users/apple/Projects/konkyo-gogi
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,server]"
```

## ローカル常駐アプリ（個人専用）

```bash
konkyo-gogi serve --open
# → http://127.0.0.1:18765/ （ターミナルを開いたまま常駐）
```

## 実行（モックLLMでE2E・v1.0）

```bash
konkyo-gogi run --mock                  # 討論2R + PPTX（既定）
konkyo-gogi run --mock --with-review    # + 08 プレゼン審査
konkyo-gogi review --mock --run-id <run_id>
konkyo-gogi reconcile --mock --run-id <run_id>
```

## 実行（Vertex Gemini）

```bash
export GOOGLE_CLOUD_PROJECT=your-project
export GOOGLE_CLOUD_LOCATION=asia-northeast1
konkyo-gogi run --provider vertex
```

## ドキュメント

- [一覧（DOCUMENT_INDEX）](docs/DOCUMENT_INDEX.md)
- Cursor Canvas: `canvases/konkyo-gogi-docs-hub.canvas.tsx`（チャット右で文書ハブ）

- [業務要件定義](docs/BRD.md)
- [システム要件定義](docs/SRS.md)
- [note下書き](docs/note/note-draft.md)
- [note投稿パッケージ](docs/note/NOTE_ARTICLE_PUBLISH.md)
- [UAT](docs/note/uat/UAT.md)

## 入力

- `input/theme.md` … お題・制約
- `input/sources/` … PDF / MD / TXT / CSV

## 出力

`output/<run_id>/state.json`, `decision.json`, `proposal.pptx`, `packet/`

運用手順: [gemini-enterprise/RUNBOOK.md](gemini-enterprise/RUNBOOK.md)