"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { PolicyStatusBadge } from "@/components/policy-status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, api, clearToken, getToken, type PolicyDocument } from "@/lib/api";

// State-aware left accent per docs/DESIGN_SYSTEM.md's "trust over polish":
// neutral while a policy is still being decoded (nothing to report yet),
// the real status color only once there's a real outcome to show.
const CARD_ACCENT: Record<PolicyDocument["status"], string> = {
  uploaded: "border-l-4 border-l-border",
  processing: "border-l-4 border-l-border",
  ready: "border-l-4 border-l-success",
  failed: "border-l-4 border-l-destructive",
};

export default function DashboardPage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [policies, setPolicies] = useState<PolicyDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPolicies = useCallback(async () => {
    try {
      setPolicies(await api.listPolicies());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearToken();
        router.push("/login");
        return;
      }
      setError("Couldn't load your policies. Please refresh.");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }
    loadPolicies();
  }, [loadPolicies, router]);

  async function handleFileSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      await api.uploadPolicy(file);
      await loadPolicies();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed. Please try again.");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  function handleSignOut() {
    clearToken();
    router.push("/login");
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-10">
      <div className="mb-8 flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Your policies</h1>
        <Button variant="ghost" onClick={handleSignOut}>
          Sign out
        </Button>
      </div>

      <Card className="mb-8">
        <CardHeader>
          <CardTitle className="text-base">Upload a policy</CardTitle>
        </CardHeader>
        <CardContent>
          <input
            ref={fileInputRef}
            type="file"
            accept="application/pdf,image/jpeg,image/png,image/heic"
            onChange={handleFileSelected}
            disabled={uploading}
            className="block w-full text-sm text-muted-foreground file:mr-4 file:rounded-md file:border-0 file:bg-primary file:px-4 file:py-2 file:text-sm file:font-medium file:text-primary-foreground"
          />
          {uploading && <p className="mt-2 text-sm text-muted-foreground">Uploading...</p>}
          {error && <p className="mt-2 text-sm text-destructive">{error}</p>}
          <p className="mt-3 text-xs text-muted-foreground">
            PDF or photo, up to 25MB. Decoding runs in the background — click a policy below once it shows
            &quot;Ready&quot; to see coverage, exclusions, and waiting periods.
          </p>
        </CardContent>
      </Card>

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading...</p>
      ) : policies.length === 0 ? (
        <p className="text-sm text-muted-foreground">No policies uploaded yet.</p>
      ) : (
        <div className="space-y-3">
          {policies.map((policy) => {
            const isPending = policy.status === "uploaded" || policy.status === "processing";
            const dateLabel = new Date(policy.created_at).toLocaleDateString();
            return (
              <Card
                key={policy.id}
                className={`cursor-pointer transition-colors hover:bg-muted/50 ${CARD_ACCENT[policy.status]}`}
                onClick={() => router.push(`/dashboard/policies/${policy.id}`)}
              >
                <CardContent className="flex items-center justify-between py-4">
                  <div className="flex-1 space-y-1.5">
                    {policy.plan_name ? (
                      <p className="font-medium">{policy.plan_name}</p>
                    ) : isPending ? (
                      <Skeleton className="h-4 w-40 bg-border" />
                    ) : (
                      <p className="font-medium text-muted-foreground">Untitled policy</p>
                    )}
                    {policy.insurer_name ? (
                      <p className="text-sm text-muted-foreground">
                        {policy.insurer_name} &middot; {dateLabel}
                      </p>
                    ) : isPending ? (
                      <Skeleton className="h-3 w-56 bg-border" />
                    ) : (
                      <p className="text-sm text-muted-foreground">Insurer not yet identified &middot; {dateLabel}</p>
                    )}
                  </div>
                  <PolicyStatusBadge status={policy.status} />
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
