import {
  Button,
  Callout,
  Card,
  CardBody,
  CardHeader,
  CollapsibleSection,
  Divider,
  H1,
  Link,
  Stack,
  Table,
  Text,
  useCanvasState,
} from "cursor/canvas";

type DocId = "readme" | "brd" | "srs" | "note" | "uat" | "runbook" | "github";

const DOCS: Record<
  DocId,
  { title: string; path: string; summary: string }
> = {
  readme: {
    title: "README",
    path: "/Users/apple/Projects/konkyo-gogi/README.md",
    summary: "セットアップ、konkyo-gogi run、入出力パス",
  },
  brd: {
    title: "業務要件 BRD",
    path: "/Users/apple/Projects/konkyo-gogi/docs/BRD.md",
    summary: "個人利用、パイプライン範囲、案件パケット、成功指標",
  },
  srs: {
    title: "システム要件 SRS",
    path: "/Users/apple/Projects/konkyo-gogi/docs/SRS.md",
    summary: "Python CLI、Pydantic、Mock/Vertex、FR/NFR",
  },
  note: {
    title: "note下書き",
    path: "/Users/apple/Projects/konkyo-gogi/docs/note/article-draft.md",
    summary: "記事構成、有料/無料切り分け、スクショ差し込み位置",
  },
  uat: {
    title: "UAT",
    path: "/Users/apple/Projects/konkyo-gogi/docs/note/uat/UAT.md",
    summary: "モックE2E・sync-gemini 検証表（2026-12-20 OK）",
  },
  runbook: {
    title: "Gemini RUNBOOK",
    path: "/Users/apple/Projects/konkyo-gogi/gemini-enterprise/RUNBOOK.md",
    summary: "会社エージェント4体、HANDOFF、sync-gemini",
  },
  github: {
    title: "GitHub",
    path: "https://github.com/koukipapa/konkyo-gogi",
    summary: "公開リポジトリ（機密データは含めない）",
  },
};

const BRD_EXCERPT = `目的: お題・骨子・資料から根拠付き合議→判断JSON→6枚PPT→会社Geminiへ引き継ぎ。
利用者: 本人のみ。自宅は非社内資料、packet/ で HANDOFF。`;

const SRS_EXCERPT = `CLI: konkyo-gogi run --mock | --provider vertex
同期: konkyo-gogi sync-gemini → gemini-enterprise/agents/`;

export default function KonkyoGogiDocsHub() {
  const [active, setActive] = useCanvasState<DocId>("activeDoc", "readme");
  const doc = DOCS[active];

  return (
    <Stack gap={16} style={{ maxWidth: 720, padding: 4 }}>
      <H1>根拠合議 KonkyoGogi — 文書ハブ</H1>
      <Callout tone="info">
        左のボタンで文書を選び、パスをクリックしてエディタで開いてください。チャット横の Canvas 用です。
      </Callout>

      <Stack gap={8}>
        {(Object.keys(DOCS) as DocId[]).map((id) => (
          <Button
            key={id}
            variant={active === id ? "primary" : "secondary"}
            onClick={() => setActive(id)}
          >
            {DOCS[id].title}
          </Button>
        ))}
      </Stack>

      <Divider />

      <Card>
        <CardHeader>{doc.title}</CardHeader>
        <CardBody>
          <Stack gap={10}>
            <Text tone="secondary">{doc.summary}</Text>
            {doc.path.startsWith("http") ? (
              <Link href={doc.path}>{doc.path}</Link>
            ) : (
              <Text>
                ファイル:{" "}
                <Link href={`file://${doc.path}`}>{doc.path}</Link>
              </Text>
            )}
          </Stack>
        </CardBody>
      </Card>

      <CollapsibleSection title="BRD 抜粋">
        <Text>{BRD_EXCERPT}</Text>
      </CollapsibleSection>

      <CollapsibleSection title="SRS 抜粋">
        <Text>{SRS_EXCERPT}</Text>
      </CollapsibleSection>

      <Table
        headers={["種別", "パス"]}
        rows={[
          ["質疑ログ", "/Users/apple/Projects/konkyo-gogi/docs/note/conversation-log.md"],
          ["テストログ", "/Users/apple/Projects/konkyo-gogi/docs/note/test-log.md"],
          ["プロンプト正本", "/Users/apple/Projects/konkyo-gogi/prompts/"],
          ["Gemini agents", "/Users/apple/Projects/konkyo-gogi/gemini-enterprise/agents/"],
        ]}
      />
    </Stack>
  );
}