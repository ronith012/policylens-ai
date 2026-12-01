"use client";

import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { AppHeader } from "@/components/app-header";
import { SimulatorResultPanel } from "@/components/simulator-result-panel";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, api, clearToken, getToken, type SimulationResult } from "@/lib/api";

export default function SimulatorPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-3xl px-4 py-10 text-sm text-muted-foreground">Loading...</div>}>
      <SimulatorPageInner />
    </Suspense>
  );
}

function SimulatorPageInner() {
  const router = useRouter();
  const params = useParams<{ id: string }>();

  const [scenarioText, setScenarioText] = useState("");
  const [billAmount, setBillAmount] = useState("");
  const [sumInsured, setSumInsured] = useState("");
  const [deductible, setDeductible] = useState("0");
  const [coPayPct, setCoPayPct] = useState("0");
  const [policyStartDate, setPolicyStartDate] = useState("");

  const [history, setHistory] = useState<SimulationResult[]>([]);
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }
    api
      .listSimulations(params.id)
      .then(setHistory)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          clearToken();
          router.push("/login");
        }
      })
      .finally(() => setLoading(false));
  }, [params.id, router]);

  function handleFeedbackSubmitted(updated: SimulationResult) {
    setResult((prev) => (prev?.id === updated.id ? updated : prev));
    setHistory((prev) => prev.map((h) => (h.id === updated.id ? updated : h)));
  }

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    if (!scenarioText.trim() || !billAmount || !sumInsured) return;

    setError(null);
    setRunning(true);
    try {
      const sim = await api.runSimulation(params.id, {
        scenario_text: scenarioText,
        bill_amount: billAmount,
        sum_insured: sumInsured,
        deductible: deductible || "0",
        co_pay_pct: coPayPct || "0",
        policy_start_date: policyStartDate || null,
      });
      setResult(sim);
      setHistory((prev) => [sim, ...prev]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong running this scenario.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <div className="mx-auto max-w-3xl px-4 py-12">
      <div className="mb-8">
        <Button variant="ghost" className="mb-2 -ml-2.5" onClick={() => router.push(`/dashboard/policies/${params.id}`)}>
          ← Back to policy
        </Button>
        <h1 className="text-2xl font-semibold">What-If Claim Simulator</h1>
        <p className="text-sm text-muted-foreground">
          Estimate what your policy might pay for a treatment scenario. Illustrative only — see the disclaimer
          below each result.
        </p>
      </div>

      <Card className="mb-6">
        <CardHeader>
          <CardTitle className="text-base">Describe your scenario</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleRun} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="scenario">Treatment / condition</Label>
              <Input
                id="scenario"
                placeholder="e.g. knee replacement surgery"
                value={scenarioText}
                onChange={(e) => setScenarioText(e.target.value)}
                required
              />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="bill">Estimated hospital bill (₹)</Label>
                <Input
                  id="bill"
                  type="number"
                  inputMode="decimal"
                  value={billAmount}
                  onChange={(e) => setBillAmount(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="si">Your sum insured (₹)</Label>
                <Input
                  id="si"
                  type="number"
                  inputMode="decimal"
                  value={sumInsured}
                  onChange={(e) => setSumInsured(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="deductible">Deductible (₹, if any)</Label>
                <Input
                  id="deductible"
                  type="number"
                  inputMode="decimal"
                  value={deductible}
                  onChange={(e) => setDeductible(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="copay">Co-payment (%, if any)</Label>
                <Input
                  id="copay"
                  type="number"
                  inputMode="decimal"
                  value={coPayPct}
                  onChange={(e) => setCoPayPct(e.target.value)}
                />
              </div>
              <div className="col-span-2 space-y-2">
                <Label htmlFor="startdate">Policy start date (for waiting-period checks)</Label>
                <Input
                  id="startdate"
                  type="date"
                  value={policyStartDate}
                  onChange={(e) => setPolicyStartDate(e.target.value)}
                />
              </div>
            </div>
            <p className="text-xs text-muted-foreground">
              Sum insured, deductible, and co-payment aren&apos;t always a single number in the decoded policy
              document — enter the figures from your actual policy schedule for an accurate estimate.
            </p>
            {error && <p className="text-sm text-destructive">{error}</p>}
            <Button type="submit" disabled={running}>
              {running ? "Calculating..." : "Estimate my coverage"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {result && (
        <div className="mb-6">
          <SimulatorResultPanel result={result} policyId={params.id} onFeedbackSubmitted={handleFeedbackSubmitted} />
        </div>
      )}

      {!loading && history.length > 0 && (
        <div>
          <h2 className="mb-4 text-sm font-medium text-muted-foreground">Past scenarios</h2>
          <div className="space-y-4">
            {history
              .filter((h) => h.id !== result?.id)
              .map((h) => (
                <SimulatorResultPanel
                  key={h.id}
                  result={h}
                  policyId={params.id}
                  onFeedbackSubmitted={handleFeedbackSubmitted}
                />
              ))}
          </div>
        </div>
      )}
      </div>
    </div>
  );
}
