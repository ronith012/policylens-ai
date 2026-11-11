import { Badge } from "@/components/ui/badge";
import type { PolicyDocument } from "@/lib/api";

// Maps policy_document.status (docs/DATABASE_SCHEMA.md) to the status
// vocabulary in docs/DESIGN_SYSTEM.md §4.2. This is deliberately a
// separate, small component from the eventual CoverageStatusBadge
// (which will cover per-clause Covered/Excluded/Conditional/Uncertain,
// not document-level ingestion status) — don't merge the two later.
const STATUS_CONFIG: Record<PolicyDocument["status"], { label: string; className: string }> = {
  uploaded: { label: "Uploaded — queued", className: "bg-muted text-muted-foreground" },
  processing: { label: "Processing", className: "bg-warning text-warning-foreground" },
  ready: { label: "Ready", className: "bg-success text-success-foreground" },
  failed: { label: "Failed — retry upload", className: "bg-destructive text-white" },
};

export function PolicyStatusBadge({ status }: { status: PolicyDocument["status"] }) {
  const config = STATUS_CONFIG[status];
  return <Badge className={config.className}>{config.label}</Badge>;
}
