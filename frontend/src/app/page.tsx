import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

export default function Home() {
  return (
    <div className="min-h-screen bg-background">
      <header className="border-b border-border">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-5">
          <span className="text-sm font-semibold tracking-tight text-foreground">PolicyLens AI</span>
          <Link href="/login" className={buttonVariants({ variant: "outline", size: "sm" })}>
            Sign in
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-6 py-24 text-center sm:py-32">
        <p className="mb-4 text-xs font-medium tracking-[0.2em] text-primary uppercase">
          Health insurance, decoded
        </p>
        <h1 className="text-3xl font-semibold tracking-tight text-foreground sm:text-5xl">
          Understand your insurance before you need it.
        </h1>
        <p className="mx-auto mt-6 max-w-xl text-base text-muted-foreground">
          Upload your health insurance policy and see what&apos;s covered, what&apos;s excluded, and when you can
          claim — in plain English, with every answer traced back to the actual clause.
        </p>
        <div className="mt-10 flex justify-center">
          <Link href="/login" className={buttonVariants({ size: "lg" })}>
            Upload your policy
          </Link>
        </div>

        <dl className="mt-16 grid grid-cols-1 gap-8 border-t border-border pt-10 text-left sm:grid-cols-3">
          <div>
            <dt className="text-sm font-medium text-foreground">Clause-level citations</dt>
            <dd className="mt-1 text-sm text-muted-foreground">
              Every answer traces back to the exact page and clause of your policy.
            </dd>
          </div>
          <div>
            <dt className="text-sm font-medium text-foreground">Built for Indian health policies</dt>
            <dd className="mt-1 text-sm text-muted-foreground">
              Sum insured, co-pay, room rent limits, and waiting periods — read the way your insurer writes them.
            </dd>
          </div>
          <div>
            <dt className="text-sm font-medium text-foreground">No password needed</dt>
            <dd className="mt-1 text-sm text-muted-foreground">
              Sign in with a one-time code sent to your email.
            </dd>
          </div>
        </dl>
      </main>
    </div>
  );
}
