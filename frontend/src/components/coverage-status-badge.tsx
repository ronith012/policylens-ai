import { Badge } from "@/components/ui/badge";
import type { ConfidenceLabel, CoverageItemType } from "@/lib/api";

// docs/DESIGN_SYSTEM.md §4.2. "Uncertain" always wins over the item
// type's own color — never reuse danger/success for "we're not sure",
// per the design system's explicit rule on keeping those distinct.
const ITEM_TYPE_LABEL: Record<CoverageItemType, string> = {
  covered: "Covered",
  excluded: "Excluded",
  waiting_period: "Waiting period",
  sub_limit: "Sub-limit",
  claim_condition: "Claim condition",
};

// claim_condition isn't a coverage determination at all (it's
// procedural: notification deadlines, required documents) — it gets
// a neutral, informational color, not success/danger/warning, since
// none of those semantics apply to "here's how to file a claim".
const BASE_CLASSNAME: Record<CoverageItemType, string> = {
  covered: "bg-success text-success-foreground",
  excluded: "bg-destructive text-white",
  waiting_period: "bg-warning text-warning-foreground",
  sub_limit: "bg-warning text-warning-foreground",
  claim_condition: "bg-muted text-foreground",
};

const WAITING_PERIOD_UNIT_LABEL: Record<string, string> = {
  days: "days",
  months: "months",
  years: "years",
};

export function CoverageStatusBadge({
  itemType,
  confidenceLabel,
  waitingPeriodValue,
  waitingPeriodUnit,
  subLimitAmount,
}: {
  itemType: CoverageItemType;
  confidenceLabel: ConfidenceLabel;
  waitingPeriodValue?: number | null;
  waitingPeriodUnit?: "days" | "months" | "years" | null;
  subLimitAmount?: number | null;
}) {
  if (confidenceLabel === "uncertain") {
    return (
      <Badge className="bg-uncertain text-uncertain-foreground">
        {ITEM_TYPE_LABEL[itemType]} — unverified
      </Badge>
    );
  }

  let label = ITEM_TYPE_LABEL[itemType];
  if (itemType === "waiting_period" && waitingPeriodValue && waitingPeriodUnit) {
    // Show the natural unit the source document used (e.g. "24
    // months"), not a derived day count — closer to the user's own
    // policy wording, and avoids presenting our internal conversion
    // artifact as if it were the source's own words.
    label = `Waiting period: ${waitingPeriodValue} ${WAITING_PERIOD_UNIT_LABEL[waitingPeriodUnit]}`;
  } else if (itemType === "sub_limit" && subLimitAmount) {
    label = `Sub-limit: ₹${subLimitAmount.toLocaleString("en-IN")}`;
  } else if (confidenceLabel === "conditional" && (itemType === "covered" || itemType === "excluded")) {
    label = `${label} (conditional)`;
  }

  const className =
    confidenceLabel === "conditional" && (itemType === "covered" || itemType === "excluded")
      ? "bg-warning text-warning-foreground"
      : BASE_CLASSNAME[itemType];

  return <Badge className={className}>{label}</Badge>;
}
