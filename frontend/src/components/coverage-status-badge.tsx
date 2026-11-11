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
};

const BASE_CLASSNAME: Record<CoverageItemType, string> = {
  covered: "bg-success text-success-foreground",
  excluded: "bg-destructive text-white",
  waiting_period: "bg-warning text-warning-foreground",
  sub_limit: "bg-warning text-warning-foreground",
};

export function CoverageStatusBadge({
  itemType,
  confidenceLabel,
  waitingPeriodDays,
  subLimitAmount,
}: {
  itemType: CoverageItemType;
  confidenceLabel: ConfidenceLabel;
  waitingPeriodDays?: number | null;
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
  if (itemType === "waiting_period" && waitingPeriodDays) {
    label = `Waiting period: ${waitingPeriodDays} days`;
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
