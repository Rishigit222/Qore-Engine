"use client";
import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  FileText,
  ShieldCheck,
} from "lucide-react";
import { PageHeading, useAccount } from "../shell";
import { Button } from "../ui/button";
import {
  problemsApi,
  problemKey,
  parseJson,
  errorMessage,
  type CompileResult,
  type Draft,
  type Stored,
  type ParseRequest,
} from "@/lib/problems";
import { DocumentView } from "./document";
import { ReviewActions } from "./review-actions";

export function ProblemCreate() {
  const account = useAccount(),
    cache = useQueryClient();
  const [text, setText] = useState("");
  const [seconds, setSeconds] = useState("");
  const [budget, setBudget] = useState("");
  const [currency, setCurrency] = useState("");
  const [placement, setPlacement] = useState("");
  const [answers, setAnswers] = useState("");
  const [result, setResult] = useState<CompileResult | null>(null);
  const [mode, setMode] = useState<"describe" | "review" | "saved">("describe");
  const [editor, setEditor] = useState("");
  const [normalized, setNormalized] = useState<Draft | null>(null);
  const [edited, setEdited] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [stored, setStored] = useState<Stored | null>(null);
  const [busy, setBusy] = useState<
    "parse" | "clarify" | "validate" | "save" | null
  >(null);
  const [error, setError] = useState("");

  function resetReview() {
    setEditor("");
    setNormalized(null);
    setEdited(false);
    setAccepted(false);
    setError("");
  }
  function draftFrom(doc: Draft) {
    setEditor(JSON.stringify(doc, null, 2));
    setNormalized(doc);
    setAccepted(false);
    setMode("review");
  }
  async function compile(e: FormEvent, clarify: boolean) {
    e.preventDefault();
    if (busy) return;
    setError("");
    setBusy(clarify ? "clarify" : "parse");
    try {
      const extra = clarify
        ? answers
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean)
        : [];
      if (extra.length > 10)
        throw Error("Provide up to 10 additional clauses.");
      if (!text.trim() || [...[text, ...extra].join("; ")].length > 1024)
        throw Error(
          "Enter a description with up to 1024 combined characters, including answers.",
        );
      const payload: ParseRequest = {
        text: text.trim(),
        policy: {
          time_limit_seconds: seconds === "" ? null : Number(seconds),
          budget: budget === "" ? null : Number(budget),
          currency:
            currency.trim() === "" ? null : currency.trim().toUpperCase(),
          // Defaulted fields are optional at the request boundary. Let the
          // compiler enumerate applied defaults in its assumptions.
        } as ParseRequest["policy"],
      };
      if (
        seconds !== "" &&
        (!Number.isSafeInteger(Number(seconds)) || Number(seconds) <= 0)
      )
        throw Error("Time limit must be a positive whole number of seconds.");
      if (
        budget !== "" &&
        (!Number.isFinite(Number(budget)) ||
          Number(budget) < 0 ||
          (Number.isInteger(Number(budget)) &&
            !Number.isSafeInteger(Number(budget))))
      )
        throw Error(
          "Budget must be a nonnegative number in the browser’s safe range.",
        );
      if (currency.trim() && !/^[A-Z]{3}$/.test(currency.trim().toUpperCase()))
        throw Error("Use a three-letter currency code, such as USD.");
      if (placement.trim())
        payload.placement = parseJson(placement) as ParseRequest["placement"];
      // A failed compile must not leave an older response eligible for review.
      resetReview();
      const compiled = clarify
        ? await problemsApi.clarify(account, { ...payload, answers: extra })
        : await problemsApi.parse(account, payload);
      if (compiled.status === "compiled" && !compiled.problem)
        throw Error("The compiler returned no structured document.");
      setResult(compiled);
      if (compiled.status === "compiled" && compiled.problem) {
        if (extra.length) {
          setText([text, ...extra].join("\n"));
          setAnswers("");
        }
        draftFrom(compiled.problem);
      }
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }
  async function validate() {
    if (busy) return;
    setBusy("validate");
    setError("");
    setNormalized(null);
    setAccepted(false);
    try {
      draftFrom(await problemsApi.validate(account, parseJson(editor)));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }
  async function save() {
    if (busy || !normalized || !accepted) return;
    setBusy("save");
    setError("");
    try {
      const saved = await problemsApi.create(account, normalized);
      setStored(saved);
      setMode("saved");
      cache.setQueryData(
        [...problemKey(account), "detail", saved.problem_id],
        saved,
      );
      void cache.invalidateQueries({
        queryKey: [...problemKey(account), "list"],
      });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }
  if (account.role === "viewer")
    return (
      <>
        <PageHeading
          title="New problem"
          description="Viewer access is read-only."
        />
        <Button asChild variant="outline">
          <Link href="/problems">All problems</Link>
        </Button>
      </>
    );
  return (
    <>
      <Link href="/problems" className="problem-back">
        <ArrowLeft size={16} />
        All problems
      </Link>
      <PageHeading
        title={mode === "saved" ? "Review saved problem" : "New problem"}
        description="Describe the problem, review the structured formulation and confirm the exact inputs."
      />
      <ol className="creation-steps" aria-label="Creation progress">
        {[
          ["Describe", "describe"],
          ["Review draft", "review"],
          ["Confirm saved problem", "saved"],
        ].map(([label, step], i) => (
          <li key={step} aria-current={mode === step ? "step" : undefined}>
            <span>{i + 1}</span>
            {label}
          </li>
        ))}
      </ol>
      {mode === "describe" && (
        <div className="problem-grid">
          <form
            className="panel pad problem-stack"
            onSubmit={(e) =>
              compile(e, !!(result?.status === "needs_clarification"))
            }
            aria-busy={!!busy}
          >
            <h2>Describe your problem</h2>
            <label className="problem-field">
              Problem description
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                maxLength={1024}
                rows={6}
                disabled={!!busy}
                placeholder="Describe your goal, variable bounds and constraints using known values."
                required
              />
            </label>
            <p className="-mt-2 text-right">
              {[...text].length}/1024 characters
            </p>
            <h3>Compute policy</h3>
            <p>
              Enter your own time limit and budget. Leave a field blank to
              request clarification.
            </p>
            <div className="policy-fields">
              <label className="problem-field">
                Time limit (seconds)
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={seconds}
                  onChange={(e) => setSeconds(e.target.value)}
                  disabled={!!busy}
                  placeholder="Seconds"
                />
              </label>
              <label className="problem-field">
                Budget
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  disabled={!!busy}
                  placeholder="Amount"
                />
              </label>
              <label className="problem-field">
                Currency
                <input
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  disabled={!!busy}
                  maxLength={3}
                  placeholder="USD"
                />
              </label>
            </div>
            <details>
              <summary className="cursor-pointer font-semibold">
                Cloud inventory (optional JSON)
              </summary>
              <p className="my-2">
                For cloud placement, supply known workloads, resources and
                explicit affinity rules. CPU is in millicores, memory in MiB.
                Leave unknown values out. No capacities are inferred.
              </p>
              <label className="problem-field">
                Placement JSON
                <textarea
                  className="qx-editor"
                  rows={7}
                  value={placement}
                  onChange={(e) => setPlacement(e.target.value)}
                  disabled={!!busy}
                  placeholder={
                    '{"workloads": [...], "resources": [...], "affinities": []}'
                  }
                />
              </label>
            </details>
            {result?.status === "needs_clarification" && (
              <section
                className="clarification-panel problem-stack"
                aria-label="Clarification required"
              >
                <div className="flex items-center gap-2">
                  <AlertCircle className="warning" size={20} />
                  <h3>More information needed</h3>
                </div>
                <p role="status">
                  Provider: {result.provider}
                  {result.provider.toLowerCase().includes("mock")
                    ? " (local mock)"
                    : ""}
                  . No valid draft or problem has been saved.
                </p>
                <ul className="question-list">
                  {result.questions.map((q, i) => (
                    <li key={i}>
                      <strong>{q}</strong>
                      {result.missing_fields[i] && (
                        <code className="block break-all">
                          {result.missing_fields[i]}
                        </code>
                      )}
                    </li>
                  ))}
                </ul>
                <label className="problem-field">
                  Additional clauses (one per line)
                  <textarea
                    rows={4}
                    value={answers}
                    disabled={!!busy}
                    onChange={(e) => setAnswers(e.target.value)}
                    placeholder="Add missing facts, or edit the description and policy above."
                  />
                </label>
              </section>
            )}
            {error && (
              <p role="alert" className="auth-error">
                {error}
              </p>
            )}
            <div className="between flex-wrap">
              <Button
                type="button"
                variant="outline"
                disabled={!!busy}
                onClick={() => {
                  resetReview();
                  setResult(null);
                  setMode("review");
                }}
              >
                Enter QX-IR JSON
              </Button>
              <Button type="submit" disabled={!!busy}>
                {busy === "clarify"
                  ? "Clarifying…"
                  : busy === "parse"
                    ? "Compiling…"
                    : result?.status === "needs_clarification"
                      ? "Submit clarification"
                      : "Generate draft"}
                <ArrowRight size={16} />
              </Button>
            </div>
          </form>
          <aside className="problem-stack">
            <section className="panel pad problem-stack">
              <div className="flex gap-2 items-center">
                <FileText size={20} />
                <h2>Write with known facts</h2>
              </div>
              <p>
                The compiler supports explicit linear objectives, variable
                domains and constraints. Separate clauses with newlines or
                semicolons.
              </p>
              <div className="example-copy">
                <p className="caption">Illustrative example</p>
                <p>
                  Minimize 4 workers; workers is an integer from 0 to 10;
                  workers must be at least 3
                </p>
              </div>
              <p>
                Use the structured input option for graph, scheduling, search or
                scientific formulations. Example values are illustrative and
                never submitted automatically.
              </p>
            </section>
            <section className="panel pad problem-stack">
              <div className="flex gap-2 items-center">
                <ShieldCheck size={20} />
                <h2>Review before execution</h2>
              </div>
              <p>
                Quantum and physical QPU permissions start disabled. You can
                review and change the full QX-IR before saving.
              </p>
              <p>
                Text is sent to the backend’s configured compiler provider. In
                Bedrock mode this can incur model charges separate from the
                solving budget. Local mock output is labeled.
              </p>
            </section>
          </aside>
        </div>
      )}
      {mode === "review" && (
        <div className="problem-grid">
          <section className="problem-stack">
            {result && (
              <section className="panel pad problem-stack">
                <div className="between flex-wrap">
                  <h2>Compiler assumptions</h2>
                  <span className="version-label">
                    {result.provider}
                    {result.provider.toLowerCase().includes("mock")
                      ? " · local mock"
                      : ""}
                  </span>
                </div>
                {result.assumptions.length ? (
                  <ul className="question-list">
                    {result.assumptions.map((a, i) => (
                      <li key={i}>{a}</li>
                    ))}
                  </ul>
                ) : (
                  <p>No assumptions returned by the compiler.</p>
                )}
                <p>
                  {edited
                    ? "The original assumptions are historical after edits. Review every changed field in the new normalized document."
                    : "Check the extracted values against your request. Schema validation does not establish feasibility."}
                </p>
                <details>
                  <summary className="cursor-pointer font-semibold">
                    Compiler interpretation
                  </summary>
                  <ul className="question-list mt-3">
                    {result.plan.clauses.map((c, i) => (
                      <li key={i}>
                        <strong>{c.role}</strong> — {c.quote}
                      </li>
                    ))}
                  </ul>
                </details>
              </section>
            )}
            <section className="panel pad problem-stack">
              <div className="between flex-wrap">
                <h2>Edit structured problem</h2>
                {normalized && (
                  <span role="status" className="status verified">
                    <CheckCircle2 size={16} />
                    Schema validated
                  </span>
                )}
              </div>
              <p>
                Change title, variables, domains, constraints, input references,
                inventory or permissions directly in the JSON. Validate after
                each edit. No data is saved yet.
              </p>
              <label className="problem-field">
                QX-IR JSON
                <textarea
                  className="qx-editor"
                  rows={18}
                  value={editor}
                  onChange={(e) => {
                    setEditor(e.target.value);
                    setNormalized(null);
                    setEdited(true);
                    setAccepted(false);
                    setError("");
                  }}
                  disabled={!!busy}
                  spellCheck={false}
                />
              </label>
              <div className="between flex-wrap">
                <Button
                  variant="outline"
                  disabled={!!busy}
                  onClick={() => {
                    resetReview();
                    setResult(null);
                    setMode("describe");
                  }}
                >
                  Back to description
                </Button>
                <Button
                  variant="outline"
                  disabled={!!busy || !editor.trim()}
                  onClick={validate}
                >
                  {busy === "validate" ? "Validating…" : "Validate JSON"}
                </Button>
              </div>
              {error && (
                <p role="alert" className="auth-error">
                  {error}
                </p>
              )}
            </section>
            {normalized && <DocumentView doc={normalized} />}
          </section>
          <aside className="panel pad problem-stack self-start">
            <h2>Save reviewed draft</h2>
            <p>
              Check all normalized inputs and the assumptions above. Saving
              creates a new problem ID. It does not approve any execution.
            </p>
            <label className="check-field">
              <input
                type="checkbox"
                checked={accepted}
                disabled={!normalized || !!busy}
                onChange={(e) => setAccepted(e.target.checked)}
              />
              I reviewed the normalized draft and any assumptions.
            </label>
            <Button
              disabled={!normalized || !accepted || !!busy}
              onClick={save}
            >
              {busy === "save" ? "Saving…" : "Save problem"}
              <ArrowRight size={16} />
            </Button>
            {!normalized && <p>Validate your edited JSON to continue.</p>}
            <p>
              If a save times out, check the problem library before retrying to
              avoid duplicate problems.
            </p>
          </aside>
        </div>
      )}
      {mode === "saved" && stored && (
        <div className="problem-stack">
          <section className="panel pad between flex-wrap">
            <div>
              <p role="status" className="status verified">
                <CheckCircle2 size={16} />
                Problem saved
              </p>
              <p className="mt-1 break-all">
                <code>{stored.problem_id}</code>
              </p>
            </div>
            <Button variant="outline" asChild>
              <Link href={`/problems/${stored.problem_id}`}>
                Open problem details
                <ArrowRight size={16} />
              </Link>
            </Button>
          </section>
          {result?.assumptions.length ? (
            <section className="panel pad">
              <h2>Compiler assumptions {edited ? "(before edits)" : ""}</h2>
              <ul className="question-list mt-3">
                {result.assumptions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </section>
          ) : null}
          <div className="problem-grid">
            <DocumentView doc={stored} />
            <ReviewActions doc={stored} />
          </div>
        </div>
      )}
    </>
  );
}
