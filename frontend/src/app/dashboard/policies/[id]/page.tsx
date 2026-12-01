"use client";

import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { AppHeader } from "@/components/app-header";
import { ClauseCitation } from "@/components/clause-citation";
import { CoverageStatusBadge } from "@/components/coverage-status-badge";
import { PolicyStatusBadge } from "@/components/policy-status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiError,
  api,
  clearToken,
  getToken,
  type CoverageItemType,
  type PolicyCoverageItem,
  type PolicyDecoded,
  type PolicyDocument,
} from "@/lib/api";

const FIELD_LABELS: Record<string, string> = {
  sum_insured: "Sum insured",
  deductible: "Deductible",
  co_pay_pct: "Co-payment",
  room_rent_limit: "Room rent limit",
  premium_amount: "Premium",
  free_look_period_days: "Free-look period",
};

const SECTION_ORDER: { type: CoverageItemType; title: string }[] = [
  { type: "covered", title: "What's covered" },
  { type: "excluded", title: "Exclusions" },
  { type: "waiting_period", title: "Waiting periods" },
  { type: "sub_limit", title: "Sub-limits" },
  { type: "claim_condition", title: "Claim conditions" },
];

// Below this, the decoder shows an "we had trouble reading parts of
// this document" banner (docs/APP_FLOW.md §7) instead of presenting
// the numbers as settled fact. Chosen loosely; revisit once the
// manual accuracy audit (docs/BUILD_ORDER.md) runs against real
// policies, not just this app's own synthetic test fixtures.
const LOW_CONFIDENCE_THRESHOLD = 0.7;

export default function PolicyDecoderPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-3xl px-4 py-10 text-sm text-muted-foreground">Loading...</div>}>
      <PolicyDecoderPageInner />
    </Suspense>
  );
}

function PolicyDecoderPageInner() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const [policy, setPolicy] = useState<PolicyDocument | null>(null);
  const [decoded, setDecoded] = useState<PolicyDecoded | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }

    let cancelled = false;

    async function load() {
      try {
        const policyData = await api.getPolicy(params.id);
        if (cancelled) return;
        setPolicy(policyData);

        if (policyData.status === "ready" || policyData.status === "processing") {
          const decodedData = await api.getDecodedPolicy(params.id);
          if (!cancelled) setDecoded(decodedData);
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearToken();
          router.push("/login");
          return;
        }
        setError(
          err instanceof ApiError && err.status === 404
            ? "Policy not found."
            : "Couldn't load this policy. Please refresh."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [params.id, router]);

  if (loading) {
    return <div className="mx-auto max-w-3xl px-4 py-10 text-sm text-muted-foreground">Loading...</div>;
  }

  if (error || !policy) {
    return (
      <div className="min-h-screen bg-background">
        <AppHeader />
        <div className="mx-auto max-w-3xl px-4 py-10">
          <p className="mb-4 text-sm text-destructive">{error ?? "Policy not found."}</p>
          <Button variant="ghost" onClick={() => router.push("/dashboard")}>
            Back to dashboard
          </Button>
        </div>
      </div>
    );
  }

  const groupedCoverage: Record<CoverageItemType, PolicyCoverageItem[]> = {
    covered: [],
    excluded: [],
    waiting_period: [],
    sub_limit: [],
    claim_condition: [],
  };
  decoded?.coverage_items.forEach((item) => groupedCoverage[item.item_type].push(item));

  const showLowConfidenceBanner =
    policy.extraction_confidence_overall !== null && policy.extraction_confidence_overall < LOW_CONFIDENCE_THRESHOLD;

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <div className="mx-auto max-w-3xl px-4 py-12">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <Button variant="ghost" className="mb-2 -ml-2.5" onClick={() => router.push("/dashboard")}>
            ← Back
          </Button>
          <h1 className="text-2xl font-semibold">{policy.plan_name ?? "Untitled policy"}</h1>
          <p className="text-sm text-muted-foreground">{policy.insurer_name ?? "Insurer not yet identified"}</p>
        </div>
        <div className="flex items-center gap-3">
          {(policy.status === "ready" || policy.status === "processing") && (
            <>
              <Button variant="outline" onClick={() => router.push(`/dashboard/policies/${policy.id}/simulate`)}>
                What-If Simulator
              </Button>
              <Button variant="outline" onClick={() => router.push(`/dashboard/policies/${policy.id}/chat`)}>
                Ask Your Policy AI
              </Button>
            </>
          )}
          <PolicyStatusBadge status={policy.status} />
        </div>
      </div>

      {showLowConfidenceBanner && (
        <Card className="mb-6 border-warning/40 bg-warning/10">
          <CardContent className="py-3 text-sm text-foreground">
            We had trouble reading parts of this document. Numbers and clauses below marked{" "}
            <span className="font-medium">Uncertain — verify</span> should be checked against the original policy.
          </CardContent>
        </Card>
      )}

      {policy.status === "uploaded" && (
        <p className="text-sm text-muted-foreground">
          This policy hasn&apos;t started processing yet. Check back shortly.
        </p>
      )}

      {policy.status === "processing" && (!decoded || (decoded.fields.length === 0 && decoded.coverage_items.length === 0)) && (
        <p className="text-sm text-muted-foreground">
          Still decoding this policy — extraction is running in the background.
        </p>
      )}

      {policy.status === "failed" && (
        <p className="text-sm text-destructive">
          We couldn&apos;t process this file. Please try re-uploading it from the dashboard.
        </p>
      )}

      {decoded && decoded.fields.length > 0 && (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle className="text-base">Key numbers</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {decoded.fields.map((field) => (
              <ClauseCitation
                key={field.id}
                text={`${FIELD_LABELS[field.field_key] ?? field.field_key}: ${field.field_value}`}
                confidenceLabel={field.confidence_label}
                sourcePage={field.source_page}
                sourceClauseExcerpt={field.source_clause_excerpt}
              />
            ))}
          </CardContent>
        </Card>
      )}

      {decoded &&
        SECTION_ORDER.map(({ type, title }) =>
          groupedCoverage[type].length > 0 ? (
            <Card key={type} className="mb-6">
              <CardHeader>
                <CardTitle className="text-base">{title}</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                {groupedCoverage[type].map((item) => (
                  <div key={item.id} className="space-y-2 border-b border-border pb-4 last:border-0 last:pb-0">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-medium capitalize">{item.category}</span>
                      <CoverageStatusBadge
                        itemType={item.item_type}
                        confidenceLabel={item.confidence_label}
                        waitingPeriodValue={item.waiting_period_value}
                        waitingPeriodUnit={item.waiting_period_unit}
                        subLimitAmount={item.sub_limit_amount}
                      />
                    </div>
                    <ClauseCitation
                      text={item.description}
                      confidenceLabel={item.confidence_label}
                      sourcePage={item.source_page}
                      sourceClauseExcerpt={item.source_clause_excerpt}
                    />
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null
        )}
      </div>
    </div>
  );
}
