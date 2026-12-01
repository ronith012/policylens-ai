import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

export default function Home() {
  return (
    <div className="min-h-screen bg-background px-6 py-24 sm:px-12 sm:py-32">
      <div className="mx-auto grid max-w-6xl grid-cols-1 gap-12 sm:grid-cols-12">
        <p className="col-span-full text-xs font-medium tracking-[0.2em] text-muted-foreground uppercase">
          PolicyLens AI
        </p>

        <h1 className="col-span-full font-sans text-2xl leading-[0.95] font-semibold tracking-tight text-foreground sm:col-span-8 sm:text-4xl">
          Understand your
          <br />
          insurance before
          <br />
          you need it.
        </h1>

        {/* Offset down from the headline's baseline, in a narrower column — the asymmetry is deliberate, not a missed centering. */}
        <div className="col-span-full flex flex-col gap-6 sm:col-span-4 sm:col-start-9 sm:mt-6">
          <p className="text-sm text-muted-foreground">
            Upload your health insurance policy and see what&apos;s covered, what&apos;s excluded, and when you can
            claim — in plain English, with every answer traced back to the actual clause.
          </p>
          <Link href="/login" className={buttonVariants({ size: "lg", className: "self-start" })}>
            Upload your policy
          </Link>
        </div>
      </div>
    </div>
  );
}
