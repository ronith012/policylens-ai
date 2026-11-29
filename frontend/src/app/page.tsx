import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background px-4 text-center">
      <p className="mb-2 text-sm font-medium text-foreground">PolicyLens AI</p>
      <h1 className="max-w-xl text-3xl font-semibold tracking-tight sm:text-4xl">
        Understand your insurance before you need it.
      </h1>
      <p className="mt-4 max-w-md text-muted-foreground">
        Upload your health insurance policy and see what&apos;s covered, what&apos;s excluded, and when you can
        claim — in plain English, with every answer traced back to the actual clause.
      </p>
      <Link href="/login" className={buttonVariants({ size: "lg", className: "mt-8" })}>
        Upload your policy
      </Link>
    </div>
  );
}
