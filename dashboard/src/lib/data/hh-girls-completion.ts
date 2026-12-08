import type { HhGirlsRow } from "./hh-girls-metrics";
import { submissionTimestamp } from "../utils";
import {
  isCaretakerRespondent,
  isFatherRespondent,
  isMotherRespondent,
} from "./hh-girls-metrics";

/**
 * Parent unavailable codes from HH survey `unavailable_reason` choices
 * (fields: father_unavailable1 / mother_unavailable1).
 *
 * 1 – Gone for work within the village  → revisit
 * 2 – Gone for work outside the village → revisit
 * 3 – Lives in another city             → permanent (no revisit)
 * 4 – Lives in another country          → permanent (no revisit)
 * 5 – Have passed away                  → permanent (no revisit)
 * 6 – Other (specify)                   → revisit
 */
export const PERMANENT_PARENT_UNAVAILABLE_CODES = new Set(["3", "4", "5"]);
export const TEMPORARY_PARENT_UNAVAILABLE_CODES = new Set(["1", "2", "6"]);

/**
 * SurveyCTO `attempt` values are 1, 2, 3 only.
 * Attempt 1 = first visit · Attempt 2 = 1st revisit · Attempt 3 = 2nd revisit.
 *
 * Father: 1 revisit → max attempt 2
 * Mother / girl: up to 2 revisits → max attempt 3
 * Caretaker: no revisit. No protocol document (KPRAP protocol, QA workplan,
 * survey instructions, SurveyCTO form) sets one, so a caretaker not available
 * leaves the household incomplete with nothing left to revisit.
 */
export const MAX_ATTEMPTS_BY_SLOT = {
  father: 2,
  mother: 3,
  girls: 3,
} as const;

/** Revisits after the first visit (attempt − 1). */
export const REQUIRED_REVISITS_BY_SLOT = {
  father: 1,
  mother: 2,
  girls: 2,
} as const;

export type HhGirlsRevisitSlot = keyof typeof MAX_ATTEMPTS_BY_SLOT;

export function maxAttemptForSlot(slot: HhGirlsRevisitSlot): number {
  return MAX_ATTEMPTS_BY_SLOT[slot];
}

export const PARENT_UNAVAILABLE_LABELS: Record<string, string> = {
  "1": "Gone for work within the village",
  "2": "Gone for work outside the village",
  "3": "Lives in another city",
  "4": "Lives in another country",
  "5": "Have passed away",
  "6": "Other (specify)",
};

/**
 * Girl unavailable codes from girls survey `availability_reason`
 * (fields: girl_available_reason / girl_available_reason_other).
 *
 * girl_available: 1 = yes at home, 0 = no
 * 1 – Gone to school              → temporary, revisit (attempts 2–3)
 * 2 – Lives in another city       → permanent, incomplete, no revisit
 * 3 – Lives in another country    → permanent, incomplete, no revisit
 * 4 – Other                       → temporary, revisit (attempts 2–3)
 */
export const PERMANENT_GIRL_UNAVAILABLE_CODES = new Set(["2", "3"]);
export const TEMPORARY_GIRL_UNAVAILABLE_CODES = new Set(["1", "4"]);

export const GIRL_UNAVAILABLE_LABELS: Record<string, string> = {
  "1": "Gone to school",
  "2": "Lives in another city",
  "3": "Lives in another country",
  "4": "Other",
};

export function girlUnavailableLabel(code?: string): string {
  const c = (code || "").trim();
  if (!c) return "";
  return GIRL_UNAVAILABLE_LABELS[c] || `Code ${c}`;
}

export function parentUnavailableLabel(code?: string): string {
  const c = (code || "").trim();
  if (!c) return "";
  return PARENT_UNAVAILABLE_LABELS[c] || `Code ${c}`;
}

export function isPermanentParentUnavailable(code?: string): boolean {
  return PERMANENT_PARENT_UNAVAILABLE_CODES.has((code || "").trim());
}

export function isTemporaryParentUnavailable(code?: string): boolean {
  const c = (code || "").trim();
  if (!c) return false;
  return !isPermanentParentUnavailable(c);
}

export function latestParentUnavailableCode(
  hhSubs: HhGirlsRow[],
  role: "father" | "mother"
): string {
  const field =
    role === "father" ? "father_unavailable1" : "mother_unavailable1";
  for (let i = hhSubs.length - 1; i >= 0; i -= 1) {
    const code = (hhSubs[i]?.[field] || "").trim();
    if (code) return code;
  }
  return "";
}

export function latestParentUnavailableOther(
  hhSubs: HhGirlsRow[],
  role: "father" | "mother"
): string {
  const field =
    role === "father" ? "father_unavailable_other" : "mother_unavailable_other";
  for (let i = hhSubs.length - 1; i >= 0; i -= 1) {
    const value = (hhSubs[i]?.[field] || "").trim();
    if (value) return value;
  }
  return "";
}

/**
 * True when an HH visit recorded an unavailable reason for this parent and
 * no visit has a complete interview with them (a later complete form clears it).
 */
export function isParentMarkedUnavailable(
  hhSubs: HhGirlsRow[],
  role: "father" | "mother"
): boolean {
  if (hhSubs.some((s) => isParentSlotComplete(s, role))) return false;
  return Boolean(latestParentUnavailableCode(hhSubs, role));
}

/**
 * True when a girls survey visit recorded the girl unavailable and no visit
 * has a complete girls form (a later complete form clears it).
 */
export function isGirlMarkedUnavailable(gsSubs: HhGirlsRow[]): boolean {
  if (gsSubs.some((s) => isGirlsFormComplete(s))) return false;
  return gsSubs.some((s) => s.girl_available === "0");
}

export function isPermanentGirlUnavailable(reason?: string): boolean {
  return PERMANENT_GIRL_UNAVAILABLE_CODES.has((reason || "").trim());
}

export function isTemporaryGirlUnavailable(
  girlAvailable?: string,
  reason?: string
): boolean {
  if (girlAvailable !== "0") return false;
  return TEMPORARY_GIRL_UNAVAILABLE_CODES.has((reason || "").trim());
}

/** Permanent / non-revisit unavailability (codes 2, 3, or other non-1/4 reasons). */
export function isGirlUnavailableWithoutRevisit(
  girlAvailable?: string,
  reason?: string
): boolean {
  if (girlAvailable !== "0") return false;
  return !isTemporaryGirlUnavailable(girlAvailable, reason);
}

function parseAttempt(row: HhGirlsRow): number {
  const n = Number(row.attempt);
  return Number.isFinite(n) && n > 0 ? n : 1;
}

function maxAttemptAmong(rows: HhGirlsRow[]): number {
  if (rows.length === 0) return 0;
  return Math.max(...rows.map(parseAttempt));
}

/**
 * Form-level completion is judged by the data (respondent + consent), not
 * `survey_status`: enumerators sometimes mark fully filled forms as 2/99.
 *
 * HH form: father (1) / mother (2) / caretaker (3) with that respondent's
 * consent agreed. Blank respondent or consent refused → incomplete.
 */
export function isHouseholdFormComplete(row: HhGirlsRow): boolean {
  if (isFatherRespondent(row.respondent)) return row.agree_consent_father === "1";
  if (isMotherRespondent(row.respondent)) return row.agree_consent_mother === "1";
  if (isCaretakerRespondent(row)) return row.agree_consent_caregiver === "1";
  return false;
}

/**
 * Girls form: girl available and BOTH parental and child consent agreed.
 * Either consent refused → incomplete (no data collected after consent).
 */
export function isGirlsFormComplete(row: HhGirlsRow): boolean {
  return (
    row.girl_available === "1" &&
    row.parental_consent_agree === "1" &&
    row.child_consent_agree === "1"
  );
}

/**
 * HH form closed before a respondent was chosen because the available
 * parents/caretaker refused consent (e.g. both parents available, both
 * agree_consent = 0). A refusal is final: no revisit.
 */
export function isHouseholdRefusalWithoutRespondent(row: HhGirlsRow): boolean {
  if (row.survey_type === "girls") return false;
  if (
    isFatherRespondent(row.respondent) ||
    isMotherRespondent(row.respondent) ||
    isCaretakerRespondent(row)
  ) {
    return false;
  }
  const consents = [
    row.agree_consent_father,
    row.agree_consent_mother,
    row.agree_consent_caregiver,
  ].map((v) => (v || "").trim());
  return consents.includes("0") && !consents.includes("1");
}

export type ConsentPerson = "father" | "mother" | "caretaker" | "girl";

interface ConsentAnswer {
  person: ConsentPerson;
  agreed: boolean;
  /** True when the person is this form's respondent (girls: always). */
  own: boolean;
}

/** Every consent answer (agree / refuse) this form recorded, per person. */
function consentAnswers(row: HhGirlsRow): ConsentAnswer[] {
  // Girls survey: only the girl's own consent counts; parental consent asked
  // in the girls survey is not counted for anyone.
  if (row.survey_type === "girls") {
    const c = (row.child_consent_agree || "").trim();
    if (c === "0") return [{ person: "girl", agreed: false, own: true }];
    if (c === "1") return [{ person: "girl", agreed: true, own: true }];
    return [];
  }
  const respondent: ConsentPerson | null = isFatherRespondent(row.respondent)
    ? "father"
    : isMotherRespondent(row.respondent)
      ? "mother"
      : isCaretakerRespondent(row)
        ? "caretaker"
        : null;
  const fields: [ConsentPerson, string | undefined][] = [
    ["father", row.agree_consent_father],
    ["mother", row.agree_consent_mother],
    ["caretaker", row.agree_consent_caregiver],
  ];
  const answers: ConsentAnswer[] = [];
  for (const [person, value] of fields) {
    const v = (value || "").trim();
    if (v !== "0" && v !== "1") continue;
    answers.push({ person, agreed: v === "1", own: person === respondent });
  }
  return answers;
}

/** When the form was filled (end, then start, then upload time). */
function consentAnswerTime(row: HhGirlsRow): number {
  return (
    submissionTimestamp(row.endtime) ||
    submissionTimestamp(row.starttime) ||
    submissionTimestamp(row.SubmissionDate)
  );
}

/**
 * Each person's consent decision, keyed `girl|person`, with the deciding form.
 * A person's own forms (as respondent) decide when they exist; otherwise their
 * answers on other people's forms do. Among the deciding forms the latest
 * answer wins (refused then agreed = agreed).
 */
export function consentDecisions(
  rows: HhGirlsRow[]
): Map<string, { person: ConsentPerson; agreed: boolean; row: HhGirlsRow }> {
  type Latest = { agreed: boolean; row: HhGirlsRow; time: number };
  type Tally = { person: ConsentPerson; own?: Latest; other?: Latest };
  const byPerson = new Map<string, Tally>();
  for (const row of rows) {
    if (!row.girl) continue;
    const time = consentAnswerTime(row);
    for (const a of consentAnswers(row)) {
      const key = `${row.girl}|${a.person}`;
      if (!byPerson.has(key)) byPerson.set(key, { person: a.person });
      const t = byPerson.get(key)!;
      const slot = a.own ? "own" : "other";
      const prev = t[slot];
      if (!prev || time >= prev.time) {
        t[slot] = { agreed: a.agreed, row, time };
      }
    }
  }

  const decisions = new Map<
    string,
    { person: ConsentPerson; agreed: boolean; row: HhGirlsRow }
  >();
  for (const [key, t] of byPerson) {
    const deciding = t.own ?? t.other;
    if (deciding) {
      decisions.set(key, { person: t.person, agreed: deciding.agreed, row: deciding.row });
    }
  }
  return decisions;
}

/** Unique people counted as consent refused (see `consentDecisions`). */
export function consentRefusedPeople(
  rows: HhGirlsRow[]
): Map<string, { person: ConsentPerson; row: HhGirlsRow }> {
  const refused = new Map<string, { person: ConsentPerson; row: HhGirlsRow }>();
  for (const [key, d] of consentDecisions(rows)) {
    if (!d.agreed) refused.set(key, { person: d.person, row: d.row });
  }
  return refused;
}

/** Form-level completion for any HH/Girls row, by survey type. */
export function isHhGirlsFormComplete(row: HhGirlsRow): boolean {
  return row.survey_type === "girls"
    ? isGirlsFormComplete(row)
    : isHouseholdFormComplete(row);
}

function isParentSlotComplete(row: HhGirlsRow, role: "father" | "mother"): boolean {
  if (role === "mother" && isMotherRespondent(row.respondent)) {
    return row.agree_consent_mother === "1";
  }
  if (role === "father" && isFatherRespondent(row.respondent)) {
    return row.agree_consent_father === "1";
  }
  return false;
}

export interface ParentSlotStatus {
  hasCompleteInterview: boolean;
  isPermanentlyUnavailable: boolean;
  /** Temporary unavailable and required revisits not yet exhausted. */
  hasPendingTemporaryUnavailable: boolean;
  /** Temporary unavailable and all required revisits already filed (still not interviewed). */
  temporaryRevisitsExhausted: boolean;
  /** Parent was available but refused consent on some visit (agree_consent_<role> = 0). */
  hasRefusedConsent: boolean;
  unavailableCode: string;
  unavailableOther: string;
  unavailableLabel: string;
}

export function analyzeParentSlot(
  hhSubs: HhGirlsRow[],
  role: "father" | "mother"
): ParentSlotStatus {
  const isParent =
    role === "father" ? isFatherRespondent : isMotherRespondent;
  const field =
    role === "father" ? "father_unavailable1" : "mother_unavailable1";

  const parentSubs = hhSubs.filter((s) => isParent(s.respondent));
  const hasCompleteInterview = parentSubs.some((s) =>
    isParentSlotComplete(s, role)
  );
  const consentField =
    role === "father" ? "agree_consent_father" : "agree_consent_mother";
  const hasRefusedConsent =
    !hasCompleteInterview &&
    hhSubs.some((s) => (s[consentField] || "").trim() === "0");

  // A parent interviewed on any visit is not permanently unavailable, even if
  // an earlier form recorded a permanent code (e.g. "lives in another city").
  let isPermanentlyUnavailable = false;
  let hasTemporaryUnavailable = false;
  for (const s of hhSubs) {
    const code = (s[field] || "").trim();
    if (isPermanentParentUnavailable(code) && !hasCompleteInterview) {
      isPermanentlyUnavailable = true;
    }
    if (isTemporaryParentUnavailable(code)) hasTemporaryUnavailable = true;
  }

  const unavailableCode = latestParentUnavailableCode(hhSubs, role);
  const unavailableOther = latestParentUnavailableOther(hhSubs, role);
  const unavailableLabel = parentUnavailableLabel(unavailableCode);

  const attemptRows =
    parentSubs.length > 0
      ? parentSubs
      : hhSubs.filter((s) => isTemporaryParentUnavailable(s[field]));
  const attemptsUsed = maxAttemptAmong(attemptRows);
  const revisitsExhausted =
    attemptsUsed >= maxAttemptForSlot(role) && hasTemporaryUnavailable;

  const hasPendingTemporaryUnavailable =
    hasTemporaryUnavailable &&
    !hasCompleteInterview &&
    !isPermanentlyUnavailable &&
    !revisitsExhausted;

  return {
    hasCompleteInterview,
    isPermanentlyUnavailable,
    hasPendingTemporaryUnavailable,
    temporaryRevisitsExhausted:
      revisitsExhausted && !hasCompleteInterview && !isPermanentlyUnavailable,
    hasRefusedConsent,
    unavailableCode,
    unavailableOther,
    unavailableLabel,
  };
}

export function isCaretakerSurveyComplete(hhSubs: HhGirlsRow[]): boolean {
  return hhSubs.some(
    (s) =>
      isCaretakerRespondent(s) &&
      s.agree_consent_caregiver === "1"
  );
}

/** Caretaker marked unavailable on any visit (available_caretaker = 0). */
export function isCaretakerMarkedUnavailable(hhSubs: HhGirlsRow[]): boolean {
  return hhSubs.some((s) => (s.available_caretaker || "").trim() === "0");
}

/**
 * The girls survey row that represents a girl: a complete form wins over any
 * incomplete one (file order does not matter); otherwise the latest form.
 */
export function pickGirlsRow(
  current: HhGirlsRow | undefined,
  row: HhGirlsRow
): HhGirlsRow {
  if (current && isGirlsFormComplete(current) && !isGirlsFormComplete(row)) {
    return current;
  }
  return row;
}

function isGirlSurveyComplete(gsRow: HhGirlsRow | undefined): boolean {
  if (!gsRow) return false;
  return (
    isGirlsFormComplete(gsRow)
  );
}

/**
 * A household is completed when the girls survey is complete with consents, and
 * one of these HH respondent paths is satisfied:
 *
 * - Mother permanently unavailable (3/4/5) → father interview + girl survey
 * - Father permanently unavailable (3/4/5) → mother interview + girl survey
 * - Both permanently unavailable → caretaker interview + girl survey
 * - Both parents interviewed → + girl survey
 * - One parent refused consent, other parent interviewed → + girl survey
 *
 * Temporary girl unavailability (gone to school / other — codes 1, 4) requires
 * revisits through attempt 3 (2nd revisit). Permanent girl unavailability
 * (another city/country — codes 2, 3) leaves the HH incomplete with no revisit.
 * Parental or child consent refused also leaves the girl survey incomplete.
 */
export function isCompletedHouseholdForGirl(
  hhSubs: HhGirlsRow[],
  gsRow: HhGirlsRow | undefined
): boolean {
  if (!gsRow) return false;

  // Girl must be successfully surveyed — missing or temp-unavailable girl = incomplete
  if (!isGirlSurveyComplete(gsRow)) {
    return false;
  }

  const father = analyzeParentSlot(hhSubs, "father");
  const mother = analyzeParentSlot(hhSubs, "mother");

  // Required revisits still outstanding for a temporary parent → incomplete
  // (a consent refusal is final, so it does not wait on revisits)
  if (father.hasPendingTemporaryUnavailable && !father.hasRefusedConsent) return false;
  if (mother.hasPendingTemporaryUnavailable && !mother.hasRefusedConsent) return false;

  const bothParentsPermanent =
    father.isPermanentlyUnavailable && mother.isPermanentlyUnavailable;

  if (bothParentsPermanent) {
    if (isCaretakerMarkedUnavailable(hhSubs) && !isCaretakerSurveyComplete(hhSubs)) {
      return false;
    }
    return isCaretakerSurveyComplete(hhSubs);
  }

  // Mother permanent → father + girl; father permanent → mother + girl;
  // one parent refused consent → other parent's interview + girl;
  // otherwise both parent slots must be interviewed or permanent, with ≥1 interview.
  const fatherSatisfied =
    father.hasCompleteInterview ||
    father.isPermanentlyUnavailable ||
    father.hasRefusedConsent;
  const motherSatisfied =
    mother.hasCompleteInterview ||
    mother.isPermanentlyUnavailable ||
    mother.hasRefusedConsent;
  const atLeastOneParentInterviewed =
    father.hasCompleteInterview || mother.hasCompleteInterview;

  return fatherSatisfied && motherSatisfied && atLeastOneParentInterviewed;
}
