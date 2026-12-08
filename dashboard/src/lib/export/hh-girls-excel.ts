import type { HhGirlsExportRow } from "@/lib/data/hh-girls-revisit";

function toSheetRows(rows: HhGirlsExportRow[]) {
  const includeDuplicateType = rows.some((r) => r.duplicateType);
  const includeReason = rows.some((r) => r.exportReason);
  const includeHouseholdSummary = rows.some(
    (r) => r.fatherSlotStatus || r.girlsSurveyDone
  );
  const includeRevisitFor = rows.some((r) => r.revisitFor);
  const includeUnavailable = rows.some(
    (r) => r.unavailableCode || r.unavailableReason
  );

  return rows.map((row) => {
    const base: Record<string, string> = {
      "Key ID": row.keyId,
      "Girl ID": row.girlId,
      "Girl Name": row.girlName,
      District: row.district,
      Village: row.village,
    };

    if (includeRevisitFor) {
      const isMissing = (row.category || "").toLowerCase().includes("missing");
      base[isMissing ? "Missing Survey" : "Revisit For"] = row.revisitFor || "";
    }

    base["Survey Type"] = row.surveyType;
    base.Respondent = row.respondent;
    base.Attempt = row.attempt;
    base.Availability = row.availability;
    base.Consent = row.consent;
    base["Consent Label"] = row.consentLabel;
    base.survey_status = row.surveyStatus;
    base["Survey Status Label"] = row.surveyStatusLabel;
    base["Enumerator ID"] = row.enumeratorId;
    base.Enumerator = row.enumeratorName;
    base["Submission Date"] = row.submissionDate;
    base.Category = row.category;

    if (includeHouseholdSummary) {
      base["Father Slot"] = row.fatherSlotStatus || "";
      base["Mother Slot"] = row.motherSlotStatus || "";
      base["Caretaker Slot"] = row.caretakerSlotStatus || "";
      base["Girls Survey Done"] = row.girlsSurveyDone || "";
      base["Girls Survey Status"] = row.girlsSurveyStatusLabel || "";
      base["Girl Available"] = row.girlAvailable || "";
      base["Parental Consent"] = row.parentalConsent || "";
      base["Child Consent"] = row.childConsent || "";
      base["Girls Survey Key ID"] = row.girlsSurveyKeyId || "";
      base["Girls Survey Date"] = row.girlsSurveyDate || "";
    }

    if (includeDuplicateType) {
      base["Duplicate Type"] = row.duplicateType || "";
    }
    if (includeReason) {
      base.Reason = row.exportReason || "";
    }
    if (includeUnavailable) {
      base["Unavailable Code"] = row.unavailableCode || "";
      base["Unavailable Reason"] = row.unavailableReason || "";
      base["Unavailable Other"] = row.unavailableOther || "";
    }

    return base;
  });
}

export async function downloadHhGirlsExcel(rows: HhGirlsExportRow[], filename: string) {
  const XLSX = await import("xlsx");
  const sheet = XLSX.utils.json_to_sheet(toSheetRows(rows));
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, sheet, "Records");
  XLSX.writeFile(workbook, filename);
}

/**
 * Revisit (follow-up) download: one row per person to revisit, readable
 * labels only. Consent and girl reason appear only when a row has them;
 * the mother / father reason columns always come last.
 */
function toRevisitSheet(rows: HhGirlsExportRow[]) {
  const includeConsent = rows.some((r) => r.revisitConsent);
  const includeGirlReason = rows.some(
    (r) => r.revisitFor === "Girl" && r.exportReason
  );

  const headers = [
    "Girl ID",
    "Girl Name",
    "District",
    "Village",
    "Revisit For",
    "Revisit Stage",
    "Outcome",
    "Attempt",
    "Submission Date",
    "Enumerator ID",
    "Enumerator",
    "Key ID",
    ...(includeConsent ? ["Consent"] : []),
    ...(includeGirlReason ? ["Girl Unavailability Reason"] : []),
    "Mother Unavailability Reason",
    "Father Unavailability Reason",
  ];

  const data = rows.map((row) => {
    const out: Record<string, string> = {
      "Girl ID": row.girlId,
      "Girl Name": row.girlName,
      District: row.district,
      Village: row.village,
      "Revisit For": row.revisitFor || "",
      "Revisit Stage": row.revisitStage || "",
      Outcome: row.revisitResult || "",
      Attempt: row.attempt,
      "Submission Date": row.submissionDate,
      "Enumerator ID": row.enumeratorId,
      Enumerator: row.enumeratorName,
      "Key ID": row.keyId,
    };
    if (includeConsent) out.Consent = row.revisitConsent || "";
    if (includeGirlReason) {
      out["Girl Unavailability Reason"] =
        row.revisitFor === "Girl" ? row.exportReason || "" : "";
    }
    out["Mother Unavailability Reason"] = row.motherUnavailabilityReason || "";
    out["Father Unavailability Reason"] = row.fatherUnavailabilityReason || "";
    return out;
  });

  // Wide enough that dates and reasons do not wrap; long free text is capped.
  const widths = headers.map((h) => ({
    wch: Math.min(
      60,
      Math.max(h.length, ...data.map((r) => (r[h] || "").length)) + 2
    ),
  }));

  return { headers, data, widths };
}

export async function downloadHhGirlsRevisitExcel(
  rows: HhGirlsExportRow[],
  filename: string
) {
  const XLSX = await import("xlsx");
  const { headers, data, widths } = toRevisitSheet(rows);
  const sheet = XLSX.utils.json_to_sheet(data, { header: headers });
  sheet["!cols"] = widths;
  if (sheet["!ref"]) sheet["!autofilter"] = { ref: sheet["!ref"] };
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, sheet, "Revisits");
  XLSX.writeFile(workbook, filename);
}
