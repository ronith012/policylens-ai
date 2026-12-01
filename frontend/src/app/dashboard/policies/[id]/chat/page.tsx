"use client";

import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { AppHeader } from "@/components/app-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  api,
  clearToken,
  getToken,
  type ChatMessage,
  type ConfidenceLabel,
} from "@/lib/api";

// Mirrors ClauseCitation's confidence styling (docs/DESIGN_SYSTEM.md §4.1)
// — a chat answer isn't a single field/coverage item, so it doesn't
// reuse that component directly, but the color contract must match.
const CONFIDENCE_CONFIG: Record<ConfidenceLabel, { label: string; className: string }> = {
  confirmed: { label: "Confirmed", className: "bg-success text-success-foreground" },
  conditional: { label: "Conditional", className: "bg-warning text-warning-foreground" },
  uncertain: { label: "Uncertain — verify", className: "bg-uncertain text-uncertain-foreground" },
};

function AssistantMessage({ message }: { message: ChatMessage }) {
  const [expandedIndex, setExpandedIndex] = useState<number | null>(null);
  const confidence = message.confidence_label ? CONFIDENCE_CONFIG[message.confidence_label] : null;

  return (
    <div className="max-w-[85%] space-y-2 rounded-lg bg-muted px-4 py-3">
      <div className="flex flex-wrap items-start gap-2">
        <p className="text-sm">{message.content}</p>
        {confidence && <Badge className={`shrink-0 ${confidence.className}`}>{confidence.label}</Badge>}
      </div>
      {message.citations.length === 0 ? (
        <p className="text-xs text-muted-foreground">Not addressed in your policy</p>
      ) : (
        <div className="space-y-1">
          {message.citations.map((citation, i) => (
            <div key={i}>
              <button
                type="button"
                onClick={() => setExpandedIndex(expandedIndex === i ? null : i)}
                className="text-xs text-primary underline-offset-2 hover:underline"
              >
                {expandedIndex === i
                  ? "Hide source clause"
                  : `View source clause${citation.source_page ? ` (page ${citation.source_page})` : ""}`}
              </button>
              {expandedIndex === i && (
                <blockquote className="mt-1 rounded-md border border-border bg-background px-3 py-2 text-xs text-muted-foreground">
                  {citation.source_clause_excerpt}
                </blockquote>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function AskYourPolicyChatPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-3xl px-4 py-10 text-sm text-muted-foreground">Loading...</div>}>
      <AskYourPolicyChatPageInner />
    </Suspense>
  );
}

function AskYourPolicyChatPageInner() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }
    api
      .listChatMessages(params.id)
      .then(setMessages)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          clearToken();
          router.push("/login");
          return;
        }
        setError("Couldn't load this conversation. Please refresh.");
      })
      .finally(() => setLoading(false));
  }, [params.id, router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    const text = question.trim();
    if (!text || sending) return;

    setError(null);
    setSending(true);
    setQuestion("");

    const optimisticUser: ChatMessage = {
      id: `pending-${Date.now()}`,
      role: "user",
      content: text,
      confidence_label: null,
      citations: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const assistantMessage = await api.askPolicyQuestion(params.id, text);
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <AppHeader />
      <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-4 py-8">
      <div className="mb-6 flex items-center justify-between">
        <Button variant="ghost" className="-ml-2.5" onClick={() => router.push(`/dashboard/policies/${params.id}`)}>
          ← Back to policy
        </Button>
        <h1 className="text-lg font-semibold">Ask Your Policy AI</h1>
        <div className="w-24" />
      </div>

      <Card className="flex flex-1 flex-col overflow-hidden">
        <CardContent className="flex flex-1 flex-col gap-3 overflow-y-auto py-4">
          {loading ? (
            <p className="text-sm text-muted-foreground">Loading...</p>
          ) : messages.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Ask anything about this policy — e.g. &quot;Is knee surgery covered?&quot; or &quot;What&apos;s my
              waiting period for pre-existing diseases?&quot;
            </p>
          ) : (
            messages.map((message) =>
              message.role === "user" ? (
                <div
                  key={message.id}
                  className="ml-auto max-w-[85%] animate-in fade-in slide-in-from-bottom-1 rounded-lg bg-secondary px-4 py-3 duration-200 ease-out"
                >
                  <p className="text-sm text-secondary-foreground">{message.content}</p>
                </div>
              ) : (
                <div key={message.id} className="animate-in fade-in slide-in-from-bottom-1 duration-200 ease-out">
                  <AssistantMessage message={message} />
                </div>
              )
            )
          )}
          {sending && <p className="animate-in fade-in text-sm text-muted-foreground duration-200">Thinking...</p>}
          <div ref={bottomRef} />
        </CardContent>
      </Card>

      {error && <p className="mt-2 text-sm text-destructive">{error}</p>}

      <form onSubmit={handleSend} className="mt-4 flex gap-2">
        <Input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question about this policy..."
          disabled={sending}
        />
        <Button type="submit" disabled={sending || !question.trim()}>
          Send
        </Button>
      </form>
      </div>
    </div>
  );
}
