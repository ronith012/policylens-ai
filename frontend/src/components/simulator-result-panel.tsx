"use client";

import { useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, api, type ConfidenceLabel, type SimulationResult, type SimulationTraceStep } from "@/lib/api";

const CONFIDENCE_CONFIG: Record<ConfidenceLabel, { label: string; className: string }> = {
  confirmed: { label: "Confirmed", className: "bg-success text-success-foreground" },
  conditional: { label: "Conditional", className: "bg-warning text-warning-foreground" },
  uncertain: { label: "Uncertain — verify", className: "bg-uncertain text-uncertain-foreground" },
};

function formatRupees(value: string): string {
  const n = Number(value);
  return Number.isFinite(n) ? `₹${n.toLocaleString("en-IN")}` : value;
}

function TraceRow({ step }: { step: SimulationTraceStep }) {
  const [expanded, setExpanded] = useState(false);
  const confidence = step.confidence_label ? CONFIDENCE_CONFIG[step.confidence_label] : null;

  return (
    <div className="space-y-1.5 border-b border-border py-3 last:border-0">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-medium">{step.label}</p>
          <p className="text-sm text-muted-foreground">{step.detail}</p>
        </div>
        {confidence && <Badge className={`shrink-0 ${confidence.className}`}>{confidence.label}</Badge>}
      </div>
      {step.source_clause_excerpt && (
        <div>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="text-xs text-primary underline-offset-2 hover:underline"
          >
            {expanded ? "Hide source clause" : `View source clause${step.source_page ? ` (page ${step.source_page})` : ""}`}
          </button>
          {expanded && (
            <blockquote className="mt-1 rounded-md border border-border bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
              {step.source_clause_excerpt}
            </blockquote>
          )}
        </div>
      )}
    </div>
  );
}

function FeedbackPrompt({
  policyId,
  result,
  onSubmitted,
}: {
  policyId: string;
  result: SimulationResult;
  onSubmitted: (updated: SimulationResult) => void;
}) {
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState<"matched" | "not_matched" | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (result.feedback_matched_expectation !== null) {
    return (
      <p className="text-xs text-muted-foreground">
        Thanks for the feedback — you said this{" "}
        {result.feedback_matched_expectation ? "matched" : "didn't match"} what you expected.
      </p>
    );
  }

  async function submit(matched: boolean) {
    setSubmitting(matched ? "matched" : "not_matched");
    setError(null);
    try {
      const updated = await api.submitSimulationFeedback(policyId, result.id, {
        matched_expectation: matched,
        comment: comment.trim() || null,
      });
      onSubmitted(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't save your feedback. Please try again.");
    } finally {
      setSubmitting(null);
    }
  }

  return (
    <div className="space-y-2 border-t border-border pt-3">
      <p className="text-sm font-medium">Did this match what you expected?</p>
      <textarea
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Optional: tell us why (not required)"
        rows={2}
        className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-sm placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
      />
      <div className="flex gap-2">
        <Button type="button" size="sm" variant="outline" disabled={submitting !== null} onClick={() => submit(true)}>
          {submitting === "matched" ? "Saving..." : "Yes, matched"}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={submitting !== null}
          onClick={() => submit(false)}
        >
          {submitting === "not_matched" ? "Saving..." : "No, it didn't"}
        </Button>
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

export function SimulatorResultPanel({
  result,
  policyId,
  onFeedbackSubmitted,
}: {
  result: SimulationResult;
  policyId: string;
  onFeedbackSubmitted?: (updated: SimulationResult) => void;
}) {
  const [traceOpen, setTraceOpen] = useState(result.has_unresolved_warning);

  // One-time count-up animation on the main payable amount when a new result
  // renders. Keyed on result.id so it only runs once per fresh result, not on
  // every re-render (e.g. feedback submission) and not for past scenarios
  // being viewed again.
  const targetAmount = Number(result.estimated_payable_amount);
  const [displayedAmount, setDisplayedAmount] = useState(
    Number.isFinite(targetAmount) ? targetAmount : 0
  );
  const animatedResultId = useRef<string | null>(null);

  useEffect(() => {
    if (!Number.isFinite(targetAmount)) return;
    if (animatedResultId.current === result.id) return;
    animatedResultId.current = result.id;

    const durationMs = 600;
    const startTime = performance.now();
    let rafId: number;

    function tick(now: number) {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / durationMs, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplayedAmount(targetAmount * eased);
      if (progress < 1) {
        rafId = requestAnimationFrame(tick);
      } else {
        setDisplayedAmount(targetAmount);
      }
    }

    setDisplayedAmount(0);
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result.id]);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">
          {result.matched_category ? `Scenario: ${result.matched_category}` : `Scenario: "${result.scenario_text}"`}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Persistent, non-dismissible — docs/DESIGN_SYSTEM.md §4.4 */}
        <div className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-foreground">
          Illustrative estimate only. Not a guaranteed insurer decision.
        </div>

        {result.has_unresolved_warning && (
          <div className="rounded-md border border-uncertain/40 bg-uncertain/10 px-3 py-2 text-xs text-foreground">
            Part of this estimate depends on a condition we can&apos;t verify automatically — see &quot;Why this
            number&quot; below before relying on it.
          </div>
        )}

        <div className="flex flex-wrap gap-8">
          <div>
            <p className="text-xs text-muted-foreground">Estimated payable amount</p>
            <p className="text-4xl font-bold tabular-nums">
              {Number.isFinite(targetAmount)
                ? formatRupees(String(Math.round(displayedAmount)))
                : formatRupees(result.estimated_payable_amount)}
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Your estimated out-of-pocket</p>
            <p className="text-xl font-medium tabular-nums text-muted-foreground">
              {formatRupees(result.estimated_out_of_pocket)}
            </p>
          </div>
        </div>

        <div>
          <button
            type="button"
            onClick={() => setTraceOpen((v) => !v)}
            className="text-sm font-medium text-primary underline-offset-2 hover:underline"
          >
            {traceOpen ? "Hide why this number" : "Why this number?"}
          </button>
          {traceOpen && (
            <div className="mt-2">
              {result.calculation_trace.map((step, i) => (
                <TraceRow key={i} step={step} />
              ))}
            </div>
          )}
        </div>

        <FeedbackPrompt
          policyId={policyId}
          result={result}
          onSubmitted={(updated) => onFeedbackSubmitted?.(updated)}
        />
      </CardContent>
    </Card>
  );
}
