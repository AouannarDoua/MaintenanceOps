/** Display names for the model identifiers used in the evaluation reports. */

import type { ModelCard } from "@/api/types";

const NAMES: [RegExp, string][] = [
  [/^LogisticRegression/, "Logistic Regression"],
  [/^RandomForestClassifier/, "Random Forest"],
  [/^RandomForest/, "Random Forest"],
  [/^XGBClassifier/, "XGBoost"],
  [/^XGBoost/, "XGBoost"],
];

export function displayModelName(name: string): string {
  let result = name;
  for (const [pattern, label] of NAMES) {
    if (pattern.test(result)) {
      result = result.replace(pattern, label);
      break;
    }
  }
  return result
    .replace(/\+physics/g, " + physics features")
    .replace(/\+sigmoid calibration/g, " + sigmoid calibration")
    .replace(/ C1 \+/, " C1 +")
    .replace(/\s+/g, " ")
    .trim();
}

/** Name of the loaded model's configuration in the phase 3 comparison table. */
export function loadedComparisonName(
  card: Pick<ModelCard, "architecture" | "feature_engineering">,
): string {
  return `${card.architecture}${card.feature_engineering?.enabled ? "+physics" : ""}`;
}
