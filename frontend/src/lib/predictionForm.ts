/**
 * Prediction form logic: values are kept as typed strings, validated against the bounds
 * served by GET /model/input-schema (the same bounds the API enforces), then converted.
 */

import type { ApiError } from "@/api/client";
import type { InputSchema, NumericField, PredictionInput, ProductType } from "@/api/types";

export type FormValues = { product_type: ProductType | "" } & Record<NumericField, string>;
export type FormErrors = Partial<Record<keyof FormValues, string>>;

export const EMPTY_FORM: FormValues = {
  product_type: "",
  air_temperature: "",
  process_temperature: "",
  rotational_speed: "",
  torque: "",
  tool_wear: "",
};

export function toFormValues(input: PredictionInput): FormValues {
  return {
    product_type: input.product_type,
    air_temperature: String(input.air_temperature),
    process_temperature: String(input.process_temperature),
    rotational_speed: String(input.rotational_speed),
    torque: String(input.torque),
    tool_wear: String(input.tool_wear),
  };
}

/** Strict decimal parsing: rejects "", "1e3", "12abc", "Infinity" and the like. */
export function parseNumber(raw: string): number | null {
  const text = raw.trim().replace(",", ".");
  if (!/^-?\d+(\.\d+)?$/.test(text)) return null;
  const value = Number(text);
  return Number.isFinite(value) ? value : null;
}

export function validateForm(
  values: FormValues,
  schema: InputSchema,
): { errors: FormErrors; input: PredictionInput | null } {
  const errors: FormErrors = {};
  if (!values.product_type) errors.product_type = "Select a product quality variant.";
  const numbers: Partial<Record<NumericField, number>> = {};
  for (const field of schema.numeric) {
    const raw = values[field.name];
    if (!raw.trim()) {
      errors[field.name] = "Required.";
      continue;
    }
    const value = parseNumber(raw);
    if (value === null) {
      errors[field.name] = "Enter a number (for example 300.5).";
    } else if (value < field.min || value > field.max) {
      errors[field.name] = `Must be between ${field.min} and ${field.max} ${field.unit}.`;
    } else {
      numbers[field.name] = value;
    }
  }
  const air = numbers.air_temperature;
  const process = numbers.process_temperature;
  if (air !== undefined && process !== undefined && process < air) {
    errors.process_temperature =
      schema.constraints.find((c) => c.fields.includes("process_temperature"))?.message ??
      "Process temperature must be greater than or equal to air temperature.";
  }
  if (Object.keys(errors).length > 0) return { errors, input: null };
  return {
    errors,
    input: { product_type: values.product_type as ProductType, ...numbers } as PredictionInput,
  };
}

/** Field errors returned by the API (422 details) mapped onto the form fields. */
export function serverFieldErrors(error: ApiError): FormErrors {
  const errors: FormErrors = {};
  for (const detail of error.details) {
    const field = detail.field.split(".").pop() as keyof FormValues;
    if (field in EMPTY_FORM) errors[field] ??= detail.issue;
  }
  return errors;
}

/** Whether a value lies outside the range seen in training (accepted, but extrapolated). */
export function outsideTrainingRange(
  values: FormValues,
  schema: InputSchema,
): Partial<Record<NumericField, { min: number; max: number }>> {
  const result: Partial<Record<NumericField, { min: number; max: number }>> = {};
  for (const field of schema.numeric) {
    const value = parseNumber(values[field.name]);
    if (value === null) continue;
    if (value < field.observed.min || value > field.observed.max) {
      result[field.name] = { min: field.observed.min, max: field.observed.max };
    }
  }
  return result;
}
