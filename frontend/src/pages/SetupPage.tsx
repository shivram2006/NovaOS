import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import type { SetupProfileResponse } from "../types";

const SETUP_FIELDS = [
  { key: "master_resume", label: "Master Resume Summary / Path" },
  { key: "skills", label: "Verified Skills (comma-separated)" },
  { key: "education", label: "Education" },
  { key: "experience", label: "Experience" },
  { key: "freelance_rates", label: "Freelance Hourly / Project Rates" },
  { key: "min_budget", label: "Minimum Freelance Budget" },
  { key: "portfolio", label: "Portfolio Links" },
  { key: "dob", label: "Date of Birth (Govt job eligibility only)" },
  { key: "category", label: "Reservation Category (Govt job eligibility only)" },
  { key: "qualifications", label: "Qualifications" },
  { key: "job_roles", label: "Preferred Job Roles" },
  { key: "salary_expectation", label: "Expected Salary" },
  { key: "job_location", label: "Preferred Location / Remote" },
  { key: "brand_codesarthi", label: "Brand: CodeSarthi (audience, tone, colours, CTA)" },
  { key: "brand_codingnovas", label: "Brand: CodingNovas (audience, tone, colours, CTA)" },
  { key: "services", label: "Services & Prices" },
  { key: "business_details", label: "Business Details" },
  { key: "working_hours", label: "Working Hours" },
  { key: "timezone", label: "Timezone (default Asia/Kolkata)" },
  { key: "daily_limits", label: "Daily Limits & Notification Choices" },
];

export function SetupPage() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [missing, setMissing] = useState<Record<string, string[]>>({});
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const resp: SetupProfileResponse = await api.getSetupProfile();
      const strVals: Record<string, string> = {};
      for (const [k, v] of Object.entries(resp.fields)) {
        strVals[k] = typeof v === "string" ? v : JSON.stringify(v);
      }
      setValues(strVals);
      setMissing(resp.missing_by_agent);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load setup profile");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSavedMsg(null);
    setError(null);
    try {
      const nonEmpty: Record<string, string> = {};
      for (const f of SETUP_FIELDS) {
        const val = (values[f.key] ?? "").trim();
        if (val) nonEmpty[f.key] = val;
      }
      const res = await api.saveSetupProfile(nonEmpty);
      setSavedMsg(`Saved ${res.saved.length} field(s).`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    }
  };

  const missingAgents = Object.entries(missing);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">First-Run Setup</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Profile fields powering specialist agents. Agents lacking fields show exactly what is missing.
        </p>
      </div>

      {missingAgents.length > 0 && (
        <section className="rounded-xl border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/40 p-4 text-xs space-y-1">
          <h3 className="font-semibold text-amber-900 dark:text-amber-200">
            Missing Required Fields by Agent
          </h3>
          {missingAgents.map(([agent, keys]) => (
            <p key={agent} className="font-mono text-amber-800 dark:text-amber-300">
              {agent}: {keys.join(", ")}
            </p>
          ))}
        </section>
      )}

      {savedMsg && <p className="text-sm text-emerald-600 dark:text-emerald-400">{savedMsg}</p>}
      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      <form
        onSubmit={handleSave}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 grid md:grid-cols-2 gap-4"
      >
        {SETUP_FIELDS.map((f) => (
          <div key={f.key}>
            <label
              htmlFor={`setup-${f.key}`}
              className="block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              {f.label}
            </label>
            <input
              id={`setup-${f.key}`}
              type="text"
              value={values[f.key] ?? ""}
              onChange={(e) => setValues((prev) => ({ ...prev, [f.key]: e.target.value }))}
              className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
            />
          </div>
        ))}
        <div className="md:col-span-2">
          <button
            type="submit"
            className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500"
          >
            Save Profile
          </button>
        </div>
      </form>
    </div>
  );
}
