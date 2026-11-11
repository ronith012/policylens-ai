"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { cn } from "cn";
import type { ConfidenceLabel } from "@/lib/api";

// The one required rendering path for AI-derived text — docs/DESIGN_SYSTEM.md
// §4.1 and .cursorrules §1. No page should render a field_value, a
// coverage_item description, or a chat answer through a plain <p> —
// always through this component, so the confidence chip and source
// excerpt are never optional afterthoughts.

const CONFIDENCE_CONFIG: Record<ConfidenceLabel, { label: string; className: string }> = {
  confirmed: { label: "Confirmed", className: "bg-success text-success-foreground" },
  conditional: { label: "Conditional", className: "bg-warning text-warning-foreground" },
  uncertain: { label: "Uncertain — verify", className: "bg-uncertain text-uncertain-foreground" },
};

export interface ClauseCitationProps {
  text: string;
  confidenceLabel: ConfidenceLabel;
  sourcePage: number | null;
  sourceClauseExcerpt: string | null;
  className?: string;
}

export function ClauseCitation({
  text,
  confidenceLabel,
  sourcePage,
  sourceClauseExcerpt,
  className,
}: ClauseCitationProps) {
  const [expanded, setExpanded] = useState(false);
  const confidence = CONFIDENCE_CONFIG[confidenceLabel];
  const hasSource = Boolean(sourceClauseExcerpt);

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm">{text}</span>
        <Badge className={confidence.className}>{confidence.label}</Badge>
      </div>
      {hasSource ? (
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="text-xs text-primary underline-offset-2 hover:underline"
        >
          {expanded ? "Hide source clause" : `View source clause${sourcePage ? ` (page ${sourcePage})` : ""}`}
        </button>
      ) : (
        <p className="text-xs text-muted-foreground">Not addressed in your policy</p>
      )}
      {expanded && hasSource && (
        <blockquote className="rounded-md border border-border bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
          {sourceClauseExcerpt}
        </blockquote>
      )}
    </div>
  );
}
