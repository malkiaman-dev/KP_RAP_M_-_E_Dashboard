import type { HhGirlsRow } from "./hh-girls-metrics";
import {
  analyzeParentSlot,
  isCaretakerMarkedUnavailable,
  isCaretakerSurveyComplete,
  isPermanentGirlUnavailable,
  isPermanentParentUnavailable,
  isTemporaryGirlUnavailable,
  isTemporaryParentUnavailable,
  girlUnavailableLabel,
  maxAttemptForSlot,
  parentUnavailableLabel,
  type HhGirlsRevisitSlot,
} from "./hh-girls-completion";
import {
  isCaretakerRespondent,
  isFatherRespondent,
  isMotherRespondent,
} from "./hh-girls-metrics";
import { submissionTimestamp } from "../utils";

export type HhGirlsSurveySlot = "father" | "mother" | "caretaker" | "girls";

/** Pending follow-up: SurveyCTO attempt 2 (1st revisit) or attempt 3 (2nd revisit). */
export type HhGirlsPendingRevisit = "2nd" | "3rd";

export interface HhGirlsExportRow {
  keyId: string;
  girlId: string;
  girlName: string;
  district: string;
  village: string;
  surveyType: string;
  respondent: string;
  attempt: string;
  availability: string;
  consent: string;
  consentLabel: string;
  surveyStatus: string;
  surveyStatusLabel: string;
  enumeratorId: string;
  enumeratorName: string;
  submissionDate: string;
  category: string;
  /** Clear label for revisit exports: Father / Mother / Girl / Caretaker */
  revisitFor?: string;
  duplicateType?: string;
  exportReason?: string;
  fatherSlotStatus?: string;
  motherSlotStatus?: string;
  caretakerSlotStatus?: string;
  girlsSurveyDone?: string;
  girlsSurveyStatus?: string;
  girlsSurveyStatusLabel?: string;
  girlAvailable?: string;
  parentalConsent?: string;
  childConsent?: string;
  girlsSurveyKeyId?: string;
  girlsSurveyDate?: string;
  /** KPI "not available" exports: the unavailability code and its meaning. */
  unavailableCode?: string;
  unavailableReason?: string;
  unavailableOther?: string;
  /** Revisit exports only, e.g. "2nd attempt (1st revisit)". */
  revisitStage?: string;
  /** Revisit exports only: "Still needed", "Completed", "Consent refused", … */
  revisitResult?: string;
  /** Revisit exports only: consent of the person revisited, not the form's respondent. */
  revisitConsent?: string;
  /** Revisit exports only: why each parent was not at home, from the HH form. */
  motherUnavailabilityReason?: string;
  fatherUnavailabilityReason?: string;
}

export type HhGirlsRevisitListKey =
  | "revisitsNeedToBeDone"
  | "revisitsNeed2nd"
  | "revisitsNeed3rd"
  | "girls2ndRevisited"
  | "girls3rdRevisited"
  | "slotsCompletedOn2ndRevisit"
  | "slotsCompletedOn3rdRevisit"
  | "slotsNotCompletedOn2ndRevisit"
  | "slotsNotCompletedOn3rdRevisit"
  | "totalRevisitedGirls"
  | "notFoundAfter2nd"
  | "notFoundAfter3rd"
  | "consentRefusedOn2ndRevisit"
  | "consentRefusedOn3rdRevisit";

export interface HhGirlsRevisitDetailMetrics {
  revisitsNeedToBeDone: number;
  revisitsNeed2nd: number;
  revisitsNeed3rd: number;
  totalRemainingRevisits: number;
  girls2ndRevisited: number;
  girls3rdRevisited: number;
  slotsCompletedOn2ndRevisit: number;
  slotsCompletedOn3rdRevisit: number;
  slotsNotCompletedOn2ndRevisit: number;
  slotsNotCompletedOn3rdRevisit: number;
  totalRevisitedGirls: number;
  revisitSubmissions: number;
  /** Not found on attempt 2 with no revisit left (father), or found permanently away → permanently not found. */
  notFoundAfter2nd: number;
  /** Not found on attempt 3 (last revisit), or found permanently away → permanently not found. */
  notFoundAfter3rd: number;
  /** How each attempt-2 / attempt-3 submission ended; each sums to that attempt's revisited count. */
  revisit2Outcomes: Record<RevisitOutcome, number>;
  revisit3Outcomes: Record<RevisitOutcome, number>;
}

export type RevisitOutcome =
  | "completed"
  | "notFound"
  | "nextAttempt"
  | "consentRefused"
  | "other";

export interface HhGirlsRevisitDetailData extends HhGirlsRevisitDetailMetrics {
  lists: Record<HhGirlsRevisitListKey, HhGirlsExportRow[]>;
}

function districtLabel(d: string): string {
  const map: Record<string, string> = {
    "1": "D.I. Khan",
    "2": "Hangu",
    "3": "Lakki Marwat",
    "4": "Torghar",
  };
  return map[d] || `District ${d}`;
}

function emptyRevisitLists(): Record<HhGirlsRevisitListKey, HhGirlsExportRow[]> {
  return {
    revisitsNeedToBeDone: [],
    revisitsNeed2nd: [],
    revisitsNeed3rd: [],
    girls2ndRevisited: [],
    girls3rdRevisited: [],
    slotsCompletedOn2ndRevisit: [],
    slotsCompletedOn3rdRevisit: [],
    slotsNotCompletedOn2ndRevisit: [],
    slotsNotCompletedOn3rdRevisit: [],
    totalRevisitedGirls: [],
    notFoundAfter2nd: [],
    notFoundAfter3rd: [],
    consentRefusedOn2ndRevisit: [],
    consentRefusedOn3rdRevisit: [],
  };
}

function cleanEnumeratorName(name?: string): string {
  if (!name) return "";
  return name.replace(/\(.*\)/, "").trim();
}

function parseAttempt(row: HhGirlsRow): number {
  const n = Number(row.attempt);
  return Number.isFinite(n) && n > 0 ? n : 1;
}

function surveySlot(row: HhGirlsRow): HhGirlsSurveySlot | null {
  if (row.survey_type === "girls") return "girls";
  if (isCaretakerRespondent(row)) return "caretaker";
  if (isFatherRespondent(row.respondent)) return "father";
  if (isMotherRespondent(row.respondent)) return "mother";
  return null;
}

function slotLabel(slot: HhGirlsSurveySlot): string {
  if (slot === "father") return "HH Father";
  if (slot === "mother") return "HH Mother";
  if (slot === "caretaker") return "HH Caretaker";
  return "Girls Survey";
}

/** Short label used in Excel "Revisit For" column. */
function revisitForLabel(slot: HhGirlsSurveySlot): string {
  if (slot === "father") return "Father";
  if (slot === "mother") return "Mother";
  if (slot === "caretaker") return "Caretaker";
  return "Girl";
}

/**
 * Why the person revisited was not interviewed, from that submission's own
 * answers, e.g. "Other (specify) — He is disabled cannot talk".
 */
function revisitReason(row: HhGirlsRow, slot: HhGirlsRevisitSlot): string {
  const [label, other] =
    slot === "father"
      ? [parentUnavailableLabel(row.father_unavailable1), row.father_unavailable_other]
      : slot === "mother"
        ? [parentUnavailableLabel(row.mother_unavailable1), row.mother_unavailable_other]
        : [girlUnavailableLabel(row.girl_available_reason), row.girl_available_reason_other];
  const extra = (other || "").trim();
  return label && extra ? `${label} — ${extra}` : label;
}

/** Consent of the person revisited (not whoever answered the form). */
function revisitConsentText(row: HhGirlsRow, slot: HhGirlsRevisitSlot): string {
  if (slot === "girls") {
    if (row.parental_consent_agree === "0") return "Parent refused";
    if (row.child_consent_agree === "0") return "Girl refused";
    if (row.parental_consent_agree === "1" && row.child_consent_agree === "1") {
      return "Agreed";
    }
    return "";
  }
  const v = slot === "father" ? row.agree_consent_father : row.agree_consent_mother;
  if (v === "1") return "Agreed";
  if (v === "0") return "Refused";
  return "";
}

/** HH `available`: "1" father, "2" mother, "1 2" both, "3" neither. */
function parentMarkedAvailable(row: HhGirlsRow, code: "1" | "2"): boolean {
  return (row.available || "").trim().split(/\s+/).includes(code);
}

/** Why a parent was not at home on this HH form, e.g. "Lives in another city". */
function parentUnavailabilityText(
  row: HhGirlsRow | undefined,
  role: "father" | "mother"
): string {
  if (!row) return "";
  const code = (
    (role === "father" ? row.father_unavailable1 : row.mother_unavailable1) || ""
  ).trim();
  const other = (
    (role === "father"
      ? row.father_unavailable_other
      : row.mother_unavailable_other) || ""
  ).trim();
  if (code) {
    const label = parentUnavailableLabel(code);
    return other ? `${label} — ${other}` : label;
  }
  return parentMarkedAvailable(row, role === "father" ? "1" : "2")
    ? "Available"
    : "";
}

/**
 * @param hhRow HH form the parent columns are read from: the row
 *   itself for HH slots, the girl's latest HH form for the girls survey.
 */
function toRevisitExportRow(
  row: HhGirlsRow,
  slot: HhGirlsRevisitSlot,
  category: string,
  hhRow: HhGirlsRow | undefined
): HhGirlsExportRow {
  const base = toHhGirlsExportRow(row, category);
  const who = revisitForLabel(slot);
  return {
    ...base,
    surveyType: slotLabel(slot),
    revisitFor: who,
    category: category.startsWith(who) ? category : `${who} revisit · ${category}`,
    revisitConsent: revisitConsentText(row, slot),
    exportReason: revisitReason(row, slot),
    motherUnavailabilityReason: parentUnavailabilityText(hhRow, "mother"),
    fatherUnavailabilityReason: parentUnavailabilityText(hhRow, "father"),
  };
}

function consentLabel(row: HhGirlsRow): string {
  if (row.survey_type === "girls") {
    if (row.parental_consent_agree === "0" || row.child_consent_agree === "0") {
      return "Consent refused";
    }
    if (row.parental_consent_agree === "1" && row.child_consent_agree === "1") {
      return "Both consents";
    }
    return "";
  }
  if (isCaretakerRespondent(row)) {
    if (row.agree_consent_caregiver === "1") return "Caretaker agreed";
    if (row.agree_consent_caregiver === "0") return "Caretaker refused";
  }
  if (isMotherRespondent(row.respondent)) {
    if (row.agree_consent_mother === "1") return "Mother agreed";
    if (row.agree_consent_mother === "0") return "Mother refused";
  }
  if (isFatherRespondent(row.respondent)) {
    if (row.agree_consent_father === "1") return "Father agreed";
    if (row.agree_consent_father === "0") return "Father refused";
  }
  return "";
}

function surveyStatusLabel(v?: string): string {
  if (v === "1") return "Complete";
  if (v === "2") return "Incomplete";
  return v?.trim() || "";
}

function availabilityLabel(row: HhGirlsRow): string {
  if (row.survey_type === "girls") {
    if (row.girl_available === "1") return "Girl available";
    if (row.girl_available === "0") {
      const reason = girlUnavailableLabel(row.girl_available_reason);
      if (!reason) return "Girl not available";
      const revisit = isTemporaryGirlUnavailable(
        row.girl_available,
        row.girl_available_reason
      )
        ? "revisit required"
        : "no revisit";
      return `Girl not available — ${reason} (${revisit})`;
    }
    return "";
  }
  const a = (row.available || "").trim();
  if (!a) return "";
  if (a.includes("1") && a.includes("2")) return "Both parents available";
  if (a === "2" || a.startsWith("2 ")) return "Mother only";
  if (a === "1" || a.endsWith(" 1")) return "Father only";
  return a;
}

function caretakerSlotStatusLabel(hhSubs: HhGirlsRow[]): string {
  if (isCaretakerSurveyComplete(hhSubs)) return "Interviewed (complete)";
  if (isCaretakerMarkedUnavailable(hhSubs)) {
    return "Not available (no revisit)";
  }
  const father = analyzeParentSlot(hhSubs, "father");
  const mother = analyzeParentSlot(hhSubs, "mother");
  if (father.isPermanentlyUnavailable && mother.isPermanentlyUnavailable) {
    return "Required (both parents permanently unavailable)";
  }
  return "";
}

function parentSlotStatusLabel(
  hhSubs: HhGirlsRow[],
  role: "father" | "mother"
): string {
  const status = analyzeParentSlot(hhSubs, role);
  const field =
    role === "father" ? "father_unavailable1" : "mother_unavailable1";

  if (status.hasCompleteInterview) return "Interviewed (complete)";

  if (status.hasRefusedConsent) return "Consent refused";

  if (status.isPermanentlyUnavailable) {
    const reason =
      status.unavailableLabel ||
      parentUnavailableLabel(
        hhSubs
          .map((s) => (s[field] || "").trim())
          .find((c) => isPermanentParentUnavailable(c))
      );
    return reason
      ? `Permanently unavailable — ${reason}`
      : "Permanently unavailable";
  }

  if (status.hasPendingTemporaryUnavailable) {
    const reason = status.unavailableLabel;
    return reason
      ? `Revisit pending — ${reason}`
      : "Revisit pending";
  }

  if (status.temporaryRevisitsExhausted) {
    const reason = status.unavailableLabel;
    return reason
      ? `Revisits exhausted — still unavailable (${reason})`
      : "Revisits exhausted — still unavailable";
  }

  return "Not interviewed";
}

function consentOutcomeLabel(value?: string): string {
  if (value === "1") return "Agreed";
  if (value === "0") return "Refused";
  return value?.trim() || "Not recorded";
}

export function toCompletedHouseholdExportRow(
  hhSubs: HhGirlsRow[],
  gsRow: HhGirlsRow | undefined
): HhGirlsExportRow {
  const anchor = gsRow || hhSubs[0];
  const girlsDone =
    gsRow?.girl_available === "1" &&
    gsRow.parental_consent_agree === "1" &&
    gsRow.child_consent_agree === "1";

  return {
    keyId: (anchor?.KEY || "").trim(),
    girlId: (anchor?.girl || hhSubs[0]?.girl || "").trim(),
    girlName: (anchor?.girlname_label || hhSubs[0]?.girlname_label || "").trim(),
    district: districtLabel(anchor?.district || hhSubs[0]?.district || ""),
    village: (
      anchor?.village_label ||
      anchor?.village ||
      hhSubs[0]?.village_label ||
      hhSubs[0]?.village ||
      ""
    ).trim(),
    surveyType: "Completed household",
    respondent: "",
    attempt: gsRow ? String(parseAttempt(gsRow)) : "",
    availability: gsRow ? availabilityLabel(gsRow) : "",
    consent: gsRow
      ? `${gsRow.parental_consent_agree || ""}/${gsRow.child_consent_agree || ""}`
      : "",
    consentLabel: gsRow ? consentLabel(gsRow) : "",
    surveyStatus: gsRow?.survey_status?.trim() || "",
    surveyStatusLabel: gsRow
      ? surveyStatusLabel(gsRow.survey_status)
      : "No girls survey",
    enumeratorId: (gsRow?.enumerator_id || anchor?.enumerator_id || "").trim(),
    enumeratorName: cleanEnumeratorName(
      gsRow?.enumerator_name || anchor?.enumerator_name
    ),
    submissionDate: (gsRow?.SubmissionDate || anchor?.SubmissionDate || "").trim(),
    category: "Completed household",
    fatherSlotStatus: parentSlotStatusLabel(hhSubs, "father"),
    motherSlotStatus: parentSlotStatusLabel(hhSubs, "mother"),
    caretakerSlotStatus: caretakerSlotStatusLabel(hhSubs),
    girlsSurveyDone: girlsDone ? "Yes" : "No",
    girlsSurveyStatus: gsRow?.survey_status?.trim() || "",
    girlsSurveyStatusLabel: gsRow
      ? surveyStatusLabel(gsRow.survey_status)
      : "No girls survey",
    girlAvailable: !gsRow
      ? "No survey"
      : gsRow.girl_available === "1"
        ? "Yes"
        : "No",
    parentalConsent: gsRow
      ? consentOutcomeLabel(gsRow.parental_consent_agree)
      : "No survey",
    childConsent: gsRow
      ? consentOutcomeLabel(gsRow.child_consent_agree)
      : "No survey",
    girlsSurveyKeyId: (gsRow?.KEY || "").trim(),
    girlsSurveyDate: (gsRow?.SubmissionDate || "").trim(),
  };
}

export function toHhGirlsExportRow(
  row: HhGirlsRow,
  category: string
): HhGirlsExportRow {
  const slot = surveySlot(row);
  return {
    keyId: (row.KEY || "").trim(),
    girlId: (row.girl || "").trim(),
    girlName: (row.girlname_label || "").trim(),
    district: districtLabel(row.district || ""),
    village: (row.village_label || row.village || "").trim(),
    surveyType: slot ? slotLabel(slot) : row.survey_type,
    respondent: (row.respondent || "").trim(),
    attempt: String(parseAttempt(row)),
    availability: availabilityLabel(row),
    consent:
      row.survey_type === "girls"
        ? `${row.parental_consent_agree || ""}/${row.child_consent_agree || ""}`
        : isCaretakerRespondent(row)
          ? row.agree_consent_caregiver || ""
          : isMotherRespondent(row.respondent)
            ? row.agree_consent_mother || ""
            : row.agree_consent_father || "",
    consentLabel: consentLabel(row),
    surveyStatus: row.survey_status?.trim() || "",
    surveyStatusLabel: surveyStatusLabel(row.survey_status),
    enumeratorId: (row.enumerator_id || "").trim(),
    enumeratorName: cleanEnumeratorName(row.enumerator_name),
    submissionDate: (row.SubmissionDate || "").trim(),
    category,
  };
}

function priorAttemptRequiresRevisit(
  row: HhGirlsRow,
  slot: HhGirlsRevisitSlot
): boolean {
  if (slot === "girls") {
    return isTemporaryGirlUnavailable(
      row.girl_available,
      row.girl_available_reason
    );
  }
  if (slot === "father") {
    return isTemporaryParentUnavailable(row.father_unavailable1);
  }
  return isTemporaryParentUnavailable(row.mother_unavailable1);
}

function isSlotComplete(row: HhGirlsRow, slot: HhGirlsRevisitSlot): boolean {
  if (slot === "girls") {
    return (
      row.girl_available === "1" &&
      row.parental_consent_agree === "1" &&
      row.child_consent_agree === "1"
    );
  }
  if (slot === "mother") {
    return (
      isMotherRespondent(row.respondent) && row.agree_consent_mother === "1"
    );
  }
  return (
    isFatherRespondent(row.respondent) && row.agree_consent_father === "1"
  );
}

function slotKey(girl: string, slot: HhGirlsRevisitSlot): string {
  return `${girl}|${slot}`;
}

/**
 * Submissions per girl for each slot that can be revisited: father, mother and
 * girl. The caretaker has no revisit under the protocol, so it is not a slot.
 */
function groupSlotSubmissions(
  household: HhGirlsRow[],
  girls: HhGirlsRow[]
): Map<string, HhGirlsRow[]> {
  const groups = new Map<string, HhGirlsRow[]>();
  const girlIds = new Set<string>();

  for (const row of [...household, ...girls]) {
    if (row.girl) girlIds.add(row.girl);
  }

  for (const girl of girlIds) {
    const hhRows = household.filter((r) => r.girl === girl);
    const gsRows = girls.filter((r) => r.girl === girl);

    const fatherRows = hhRows.filter((r) => isFatherRespondent(r.respondent));
    const fatherProxyRows = hhRows.filter(
      (r) =>
        !isFatherRespondent(r.respondent) &&
        isTemporaryParentUnavailable(r.father_unavailable1)
    );
    const fatherSlot = fatherRows.length > 0 ? fatherRows : fatherProxyRows;
    if (fatherSlot.length > 0) {
      groups.set(slotKey(girl, "father"), fatherSlot);
    }

    const motherRows = hhRows.filter((r) => isMotherRespondent(r.respondent));
    const motherProxyRows = hhRows.filter(
      (r) =>
        !isMotherRespondent(r.respondent) &&
        isTemporaryParentUnavailable(r.mother_unavailable1)
    );
    const motherSlot = motherRows.length > 0 ? motherRows : motherProxyRows;
    if (motherSlot.length > 0) {
      groups.set(slotKey(girl, "mother"), motherSlot);
    }

    if (gsRows.length > 0) {
      groups.set(slotKey(girl, "girls"), gsRows);
    }
  }

  for (const subs of groups.values()) {
    subs.sort(
      (a, b) =>
        parseAttempt(a) - parseAttempt(b) ||
        submissionTimestamp(a.SubmissionDate) -
          submissionTimestamp(b.SubmissionDate)
    );
  }

  return groups;
}

function latestSubmissionForAttempt(
  subs: HhGirlsRow[],
  attempt: number
): HhGirlsRow | undefined {
  const matches = subs.filter((s) => parseAttempt(s) === attempt);
  return matches[matches.length - 1];
}

function slotIsComplete(
  subs: HhGirlsRow[],
  slot: HhGirlsRevisitSlot
): boolean {
  return subs.some((row) => isSlotComplete(row, slot));
}

function slotPendingRevisit(
  subs: HhGirlsRow[],
  slot: HhGirlsRevisitSlot
): HhGirlsPendingRevisit | null {
  if (slotIsComplete(subs, slot)) return null;
  const attempts = [...new Set(subs.map(parseAttempt))].sort((a, b) => a - b);
  const maxAttempt = attempts[attempts.length - 1] || 1;
  const latest = latestSubmissionForAttempt(subs, maxAttempt);
  if (!latest) return null;
  if (!priorAttemptRequiresRevisit(latest, slot)) return null;

  if (maxAttempt >= maxAttemptForSlot(slot)) return null;

  if (maxAttempt === 1) return "2nd";
  if (maxAttempt === 2) return "3rd";
  return null;
}

function isPermanentlyAway(row: HhGirlsRow, slot: HhGirlsRevisitSlot): boolean {
  if (slot === "father") return isPermanentParentUnavailable(row.father_unavailable1);
  if (slot === "mother") return isPermanentParentUnavailable(row.mother_unavailable1);
  return row.girl_available === "0" && isPermanentGirlUnavailable(row.girl_available_reason);
}

function isSlotConsentRefused(row: HhGirlsRow, slot: HhGirlsRevisitSlot): boolean {
  if (slot === "girls") {
    return row.parental_consent_agree === "0" || row.child_consent_agree === "0";
  }
  if (slot === "father") return row.agree_consent_father === "0";
  return row.agree_consent_mother === "0";
}

/**
 * How a revisit submission ended. Not found = still temporarily unavailable
 * with no revisit left, or found to be permanently away (another city /
 * country, passed away); either way no further revisit.
 */
function revisitOutcome(
  row: HhGirlsRow,
  slot: HhGirlsRevisitSlot,
  attempt: number
): RevisitOutcome {
  if (isSlotComplete(row, slot)) return "completed";
  if (isPermanentlyAway(row, slot)) return "notFound";
  if (priorAttemptRequiresRevisit(row, slot)) {
    return attempt < maxAttemptForSlot(slot) ? "nextAttempt" : "notFound";
  }
  if (isSlotConsentRefused(row, slot)) return "consentRefused";
  return "other";
}

const REVISIT_OUTCOME_LABELS: Record<RevisitOutcome, string> = {
  completed: "Completed",
  notFound: "Not found (no revisit left)",
  nextAttempt: "Not found (next revisit needed)",
  consentRefused: "Consent refused",
  other: "Not completed",
};

function emptyOutcomes(): Record<RevisitOutcome, number> {
  return { completed: 0, notFound: 0, nextAttempt: 0, consentRefused: 0, other: 0 };
}

export function computeHhGirlsRevisitDetail(
  household: HhGirlsRow[],
  girls: HhGirlsRow[]
): HhGirlsRevisitDetailData {
  const lists = emptyRevisitLists();
  const slotGroups = groupSlotSubmissions(household, girls);
  const revisitedGirls = new Map<string, HhGirlsExportRow>();

  let revisitsNeed2nd = 0;
  let revisitsNeed3rd = 0;
  let girls2ndRevisited = 0;
  let girls3rdRevisited = 0;
  let slotsCompletedOn2ndRevisit = 0;
  let slotsCompletedOn3rdRevisit = 0;
  let slotsNotCompletedOn2ndRevisit = 0;
  let slotsNotCompletedOn3rdRevisit = 0;
  let notFoundAfter2nd = 0;
  let notFoundAfter3rd = 0;
  const revisit2Outcomes = emptyOutcomes();
  const revisit3Outcomes = emptyOutcomes();

  const revisitSubmissions = [...household, ...girls].filter(
    (r) => parseAttempt(r) > 1
  ).length;

  // Girls survey rows carry no parent fields: take them from the latest HH form.
  const latestHhByGirl = new Map<string, HhGirlsRow>();
  for (const r of household) {
    if (!r.girl) continue;
    const current = latestHhByGirl.get(r.girl);
    if (
      !current ||
      submissionTimestamp(r.SubmissionDate) >=
        submissionTimestamp(current.SubmissionDate)
    ) {
      latestHhByGirl.set(r.girl, r);
    }
  }
  /** outcome omitted = the revisit is still to be done. */
  const toRevisitRow = (
    row: HhGirlsRow,
    slot: HhGirlsRevisitSlot,
    attempt: 2 | 3,
    outcome?: RevisitOutcome
  ) => {
    const stage =
      attempt === 2 ? "2nd attempt (1st revisit)" : "3rd attempt (2nd revisit)";
    const exportRow = toRevisitExportRow(
      row,
      slot,
      outcome ? stage : `${stage} still needed`,
      slot === "girls" ? latestHhByGirl.get(row.girl || "") : row
    );
    exportRow.revisitStage = stage;
    exportRow.revisitResult = outcome
      ? REVISIT_OUTCOME_LABELS[outcome]
      : "Still needed";
    return exportRow;
  };

  for (const [key, subs] of slotGroups.entries()) {
    const girl = subs[0]?.girl || "";
    const slot = key.split("|")[1] as HhGirlsRevisitSlot;
    const pending = slotPendingRevisit(subs, slot);

    if (pending === "2nd") {
      revisitsNeed2nd += 1;
      const exportRow = toRevisitRow(subs[0]!, slot, 2);
      lists.revisitsNeed2nd.push(exportRow);
      lists.revisitsNeedToBeDone.push(exportRow);
    } else if (pending === "3rd") {
      revisitsNeed3rd += 1;
      const row = latestSubmissionForAttempt(subs, 2) || subs[subs.length - 1]!;
      const exportRow = toRevisitRow(row, slot, 3);
      lists.revisitsNeed3rd.push(exportRow);
      lists.revisitsNeedToBeDone.push(exportRow);
    }

    const second = latestSubmissionForAttempt(subs, 2);
    if (second) {
      girls2ndRevisited += 1;
      const outcome = revisitOutcome(second, slot, 2);
      const exportRow = toRevisitRow(second, slot, 2, outcome);
      lists.girls2ndRevisited.push(exportRow);
      if (girl) revisitedGirls.set(girl, exportRow);
      revisit2Outcomes[outcome] += 1;
      if (outcome === "consentRefused") lists.consentRefusedOn2ndRevisit.push(exportRow);
      if (isSlotComplete(second, slot)) {
        slotsCompletedOn2ndRevisit += 1;
        lists.slotsCompletedOn2ndRevisit.push(exportRow);
      } else {
        slotsNotCompletedOn2ndRevisit += 1;
        lists.slotsNotCompletedOn2ndRevisit.push(exportRow);
        if (outcome === "notFound") {
          notFoundAfter2nd += 1;
          lists.notFoundAfter2nd.push(exportRow);
        }
      }
    }

    const third = latestSubmissionForAttempt(subs, 3);
    if (third) {
      girls3rdRevisited += 1;
      const outcome = revisitOutcome(third, slot, 3);
      const exportRow = toRevisitRow(third, slot, 3, outcome);
      lists.girls3rdRevisited.push(exportRow);
      if (girl) revisitedGirls.set(girl, exportRow);
      revisit3Outcomes[outcome] += 1;
      if (outcome === "consentRefused") lists.consentRefusedOn3rdRevisit.push(exportRow);
      if (isSlotComplete(third, slot)) {
        slotsCompletedOn3rdRevisit += 1;
        lists.slotsCompletedOn3rdRevisit.push(exportRow);
      } else {
        slotsNotCompletedOn3rdRevisit += 1;
        lists.slotsNotCompletedOn3rdRevisit.push(exportRow);
        if (outcome === "notFound") {
          notFoundAfter3rd += 1;
          lists.notFoundAfter3rd.push(exportRow);
        }
      }
    }
  }

  lists.totalRevisitedGirls = [...revisitedGirls.values()];

  const revisitsNeedToBeDone = revisitsNeed2nd + revisitsNeed3rd;
  const concludedViaRevisit =
    slotsCompletedOn2ndRevisit + slotsCompletedOn3rdRevisit;

  return {
    revisitsNeedToBeDone,
    revisitsNeed2nd,
    revisitsNeed3rd,
    totalRemainingRevisits: Math.max(0, revisitsNeedToBeDone - concludedViaRevisit),
    girls2ndRevisited,
    girls3rdRevisited,
    slotsCompletedOn2ndRevisit,
    slotsCompletedOn3rdRevisit,
    slotsNotCompletedOn2ndRevisit,
    slotsNotCompletedOn3rdRevisit,
    totalRevisitedGirls: revisitedGirls.size,
    revisitSubmissions,
    notFoundAfter2nd,
    notFoundAfter3rd,
    revisit2Outcomes,
    revisit3Outcomes,
    lists,
  };
}
