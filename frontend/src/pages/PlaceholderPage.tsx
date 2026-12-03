import { Badge, Card, PageHeader } from "../components/ui";

export function PlaceholderPage({
  title,
  phase,
  description,
}: {
  title: string;
  phase: number;
  description: string;
}) {
  return (
    <div>
      <PageHeader title={title} subtitle={`Planned for implementation in Phase ${phase}.`} />
      <Card className="p-6">
        <Badge tone="warn">Not implemented</Badge>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-slate-400">{description}</p>
        <p className="mt-3 text-xs text-slate-600">
          This screen is intentionally a placeholder. AEGIS does not display synthetic data to
          imply that a module exists.
        </p>
      </Card>
    </div>
  );
}
