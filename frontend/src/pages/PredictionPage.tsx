import { CircleAlert, Info, RotateCcw, TriangleAlert, Wand2, Zap } from "lucide-react";
import { type FormEvent, useId, useRef, useState } from "react";
import { Link } from "react-router";

import { ApiError } from "@/api/client";
import { useInputSchema, usePredict } from "@/api/queries";
import type {
  InputSchema,
  NumericFieldSchema,
  PredictionInput,
  PredictionResult,
} from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { LabelBadge, RiskGauge } from "@/components/RiskScore";
import { EmptyState, ErrorState, LoadingState, QueryView } from "@/components/states/States";
import { Button, Card, KeyValueList } from "@/components/ui/primitives";
import { cx } from "@/lib/cx";
import { formatDateTime, formatDecimal, formatPercent, shortHash } from "@/lib/format";
import {
  EMPTY_FORM,
  type FormErrors,
  type FormValues,
  outsideTrainingRange,
  serverFieldErrors,
  toFormValues,
  validateForm,
} from "@/lib/predictionForm";

export function PredictionPage() {
  const schema = useInputSchema();
  return (
    <>
      <PageHeader
        title="Prediction"
        description="Enter the six machine readings. The served model returns a risk score and a predicted class; every prediction is stored in the history."
      />
      <QueryView query={schema} loading={<LoadingState label="Loading input schema" lines={6} />}>
        {(data) => <PredictionWorkspace schema={data} />}
      </QueryView>
    </>
  );
}

function PredictionWorkspace({ schema }: { schema: InputSchema }) {
  const [values, setValues] = useState<FormValues>(EMPTY_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitted, setSubmitted] = useState<PredictionInput | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const predict = usePredict();

  const outside = outsideTrainingRange(values, schema);

  function update(field: keyof FormValues, value: string) {
    setValues((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
  }

  function focusFirstError(found: FormErrors) {
    const first = Object.keys(found)[0];
    if (!first) return;
    const el = formRef.current?.querySelector<HTMLElement>(`[name="${first}"]`);
    el?.focus();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const { errors: found, input } = validateForm(values, schema);
    setErrors(found);
    if (!input) {
      focusFirstError(found);
      return;
    }
    setSubmitted(input);
    predict.mutate(input, {
      onError: (error) => {
        if (error instanceof ApiError && error.status === 422) {
          const fromServer = serverFieldErrors(error);
          setErrors(fromServer);
          focusFirstError(fromServer);
        }
      },
    });
  }

  function reset() {
    setValues(EMPTY_FORM);
    setErrors({});
    predict.reset();
    setSubmitted(null);
  }

  return (
    <div className="grid gap-6 xl:grid-cols-5">
      <Card
        title="Machine readings"
        description="Bounds come from the API. Values outside the training range are accepted but flagged."
        className="xl:col-span-3"
      >
        <form ref={formRef} noValidate onSubmit={onSubmit} aria-label="Prediction input">
          <ProductTypeField
            schema={schema}
            value={values.product_type}
            error={errors.product_type}
            onChange={(v) => update("product_type", v)}
          />
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            {schema.numeric.map((field) => (
              <NumericInput
                key={field.name}
                field={field}
                value={values[field.name]}
                error={errors[field.name]}
                outside={outside[field.name]}
                onChange={(v) => update(field.name, v)}
              />
            ))}
          </div>
          <div className="mt-6 flex flex-wrap items-center gap-2">
            <Button type="submit" variant="primary" disabled={predict.isPending}>
              <Zap size={16} aria-hidden="true" />
              {predict.isPending ? "Predicting…" : "Predict"}
            </Button>
            <Button
              onClick={() => {
                setValues(toFormValues(schema.reference_input));
                setErrors({});
              }}
            >
              <Wand2 size={16} aria-hidden="true" />
              Use reference values
            </Button>
            <Button variant="ghost" onClick={reset}>
              <RotateCcw size={16} aria-hidden="true" />
              Clear
            </Button>
          </div>
          <p className="mt-3 text-xs text-muted">
            Reference values: training medians and the most frequent variant
            {schema.profile_source.rows ? ` (${schema.profile_source.rows} training rows)` : ""}.
          </p>
        </form>
      </Card>

      <div className="xl:col-span-2">
        <ResultPanel
          pending={predict.isPending}
          error={
            predict.error instanceof ApiError && predict.error.status === 422 ? null : predict.error
          }
          invalid={predict.error instanceof ApiError && predict.error.status === 422}
          result={predict.data}
          input={submitted}
          schema={schema}
          onRetry={() => submitted && predict.mutate(submitted)}
        />
      </div>
    </div>
  );
}

function ProductTypeField({
  schema,
  value,
  error,
  onChange,
}: {
  schema: InputSchema;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}) {
  const errorId = useId();
  return (
    <fieldset aria-describedby={error ? errorId : undefined}>
      <legend className="text-sm font-medium text-ink">{schema.product_type.label}</legend>
      <div role="radiogroup" className="mt-2 grid grid-cols-3 gap-2">
        {schema.product_type.options.map((option) => (
          <label
            key={option.value}
            className={cx(
              "flex cursor-pointer flex-col rounded-lg border px-3 py-2 text-sm transition-colors",
              "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-primary",
              value === option.value
                ? "border-primary bg-primary-soft text-ink"
                : "border-line bg-surface hover:bg-surface-2",
              error && "border-critical",
            )}
          >
            <input
              type="radio"
              name="product_type"
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
              className="sr-only"
            />
            <span className="font-medium">
              {option.value} · {option.label}
            </span>
            <span className="text-xs text-muted">
              {option.training_share === null
                ? "Training share unknown"
                : `${formatPercent(option.training_share, 0)} of training data`}
            </span>
          </label>
        ))}
      </div>
      {error && <FieldError id={errorId} message={error} />}
    </fieldset>
  );
}

function NumericInput({
  field,
  value,
  error,
  outside,
  onChange,
}: {
  field: NumericFieldSchema;
  value: string;
  error?: string;
  outside?: { min: number; max: number };
  onChange: (value: string) => void;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  return (
    <div>
      <label htmlFor={id} className="text-sm font-medium text-ink">
        {field.label}
      </label>
      <div
        className={cx(
          "mt-1 flex items-center rounded-lg border bg-surface focus-within:outline-2 focus-within:outline-primary",
          error ? "border-critical" : "border-line",
        )}
      >
        <input
          id={id}
          name={field.name}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={cx(hintId, error && errorId)}
          placeholder={String(field.observed.median)}
          className="tabular w-full min-w-0 rounded-lg bg-transparent px-3 py-2 text-sm text-ink outline-none placeholder:text-muted/60"
        />
        <span className="shrink-0 pr-3 text-xs text-muted">{field.unit}</span>
      </div>
      <p id={hintId} className="mt-1 text-xs text-muted">
        Training range {field.observed.min}–{field.observed.max} · accepted {field.min}–{field.max}
      </p>
      {error ? (
        <FieldError id={errorId} message={error} />
      ) : (
        outside && (
          <p className="mt-1 flex items-start gap-1 text-xs text-warning-text">
            <TriangleAlert size={14} className="mt-px shrink-0" aria-hidden="true" />
            Outside the training range: the prediction will be an extrapolation.
          </p>
        )
      )}
    </div>
  );
}

function FieldError({ id, message }: { id: string; message: string }) {
  return (
    <p id={id} className="mt-1 flex items-start gap-1 text-xs text-critical-text">
      <CircleAlert size={14} className="mt-px shrink-0" aria-hidden="true" />
      {message}
    </p>
  );
}

function ResultPanel({
  pending,
  error,
  invalid,
  result,
  input,
  schema,
  onRetry,
}: {
  pending: boolean;
  error: unknown;
  invalid: boolean;
  result: PredictionResult | undefined;
  input: PredictionInput | null;
  schema: InputSchema;
  onRetry: () => void;
}) {
  let body;
  if (pending) body = <LoadingState label="Waiting for the model" lines={5} />;
  else if (error) body = <ErrorState error={error} onRetry={onRetry} />;
  else if (invalid)
    body = (
      <EmptyState
        icon={<CircleAlert size={28} />}
        title="Input rejected by the API"
        message="Fix the highlighted fields and submit again. Nothing was stored."
      />
    );
  else if (!result)
    body = (
      <EmptyState
        icon={<Zap size={28} />}
        title="No prediction yet"
        message="Fill in the form, or use the reference values, then press Predict."
      />
    );
  else body = <PredictionOutcome result={result} input={input} schema={schema} />;

  return (
    <Card title="Result" className="xl:sticky xl:top-6">
      <div aria-live="polite">{body}</div>
    </Card>
  );
}

function PredictionOutcome({
  result,
  input,
  schema,
}: {
  result: PredictionResult;
  input: PredictionInput | null;
  schema: InputSchema;
}) {
  const flagged = result.label === "failure_risk";
  const band = result.score_band;
  const labels = Object.fromEntries(schema.numeric.map((f) => [f.name, f]));
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <LabelBadge label={result.label} />
        <span className="text-xs text-muted">
          {result.stored && result.id !== null ? `Stored as #${result.id}` : "Not stored"}
        </span>
      </div>

      <RiskGauge score={result.risk_score} threshold={result.decision_threshold} />

      <p className="text-sm text-ink">
        {flagged
          ? `The score is at or above the decision threshold (${result.decision_threshold}): the machine is flagged as a failure risk.`
          : `The score is below the decision threshold (${result.decision_threshold}): the machine is classified as normal.`}
      </p>

      <div className="flex gap-2 rounded-lg border border-line bg-surface-2 p-3 text-xs text-muted">
        <Info size={16} className="shrink-0 text-ink" aria-hidden="true" />
        <div className="space-y-1">
          <p>
            <strong className="text-ink">Not a probability.</strong> The risk score ranks machines
            but is not calibrated: on validation data the model over-estimates risk.
          </p>
          {band && band.n > 0 && (
            <p>
              Validation context: of {band.n} validation machines with a score between{" "}
              {formatDecimal(band.low)} and {formatDecimal(band.high)}, {band.failures} failed (
              {formatPercent(band.observed_failure_rate)}). Small samples: indicative only.
            </p>
          )}
        </div>
      </div>

      {result.out_of_range.length > 0 && (
        <div
          role="alert"
          className="rounded-lg border border-line bg-warning-soft p-3 text-xs text-warning-text"
        >
          <p className="flex items-center gap-1 font-medium">
            <TriangleAlert size={14} aria-hidden="true" /> Inputs outside the training range
          </p>
          <ul className="mt-1 list-disc pl-5">
            {result.out_of_range.map((item) => (
              <li key={item.field}>
                {labels[item.field]?.label ?? item.field}: {item.value} (seen in training:{" "}
                {item.observed_min}–{item.observed_max})
              </li>
            ))}
          </ul>
        </div>
      )}

      {!result.stored && (
        <div
          role="alert"
          className="rounded-lg border border-line bg-warning-soft p-3 text-xs text-warning-text"
        >
          The prediction is valid but could not be saved in the history database.
        </div>
      )}

      <KeyValueList
        items={[
          { label: "Model version", value: result.model_version, mono: true },
          {
            label: "Artifact SHA-256",
            value: shortHash(result.artifact_sha256),
            mono: true,
            title: result.artifact_sha256,
          },
          { label: "Predicted at", value: formatDateTime(result.created_at) },
          ...(input
            ? [
                {
                  label: "Inputs",
                  wrap: true,
                  value: `${input.product_type} · ${input.air_temperature} K · ${input.process_temperature} K · ${input.rotational_speed} rpm · ${input.torque} Nm · ${input.tool_wear} min`,
                },
              ]
            : []),
        ]}
      />
      {result.stored && (
        <Link
          to="/history"
          className="inline-block text-sm font-medium text-primary hover:underline"
        >
          View in the prediction history
        </Link>
      )}
    </div>
  );
}
