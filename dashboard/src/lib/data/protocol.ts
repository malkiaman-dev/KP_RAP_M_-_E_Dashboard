/**
 * Completed household (HH + Girls) survey targets by district, set
 * 8 Dec 2026. Keys match SurveyCTO district codes.
 */
const DISTRICT_HH_TARGETS = {
  "1": 1806, // D.I. Khan
  "2": 447, // Hangu
  "3": 1566, // Lakki Marwat
  "4": 125, // Torghar
} as const;

/** KPRAP protocol targets — district baseline / endline tracking targets. */
export const PROTOCOL = {
  DISTRICT_HH_TARGETS,
  /** Completed household survey target (N): sum of the district targets (3,944). */
  HH_SURVEY_TARGET: Object.values(DISTRICT_HH_TARGETS).reduce(
    (sum, n) => sum + n,
    0
  ),
  /**
   * District successful-tracking targets (Baseline = 2022-23 cohort,
   * Endline = 2023-24 new-sample cohort).
   * Keys match SurveyCTO district codes.
   */
  // Counts match Tracking_Targets Excel assignment frame (girlid rows).
  DISTRICT_TRACKING_TARGETS: {
    "1": { label: "D.I. Khan", baseline: 638, endline: 1532 },
    "2": { label: "Hangu", baseline: 148, endline: 368 },
    "3": { label: "Lakki Marwat", baseline: 441, endline: 1060 },
    "4": { label: "Torghar", baseline: 7, endline: 139 },
  },
  /** Baseline successful-tracking target (sum of district baseline) */
  BASELINE_SUCCESS_TARGET: 1234,
  /** Endline / new-sample successful-tracking target */
  ENDLINE_SUCCESS_TARGET: 3099,
  /** Primary outcome target — successfully tracked girls */
  SUCCESSFUL_TRACKING_TARGET: 4333,
  /** Baseline listed / assignment pool (aligned to baseline success target) */
  BASELINE_GIRLS_TO_TRACK: 1234,
  /** New sample listed / assignment pool (aligned to endline success target) */
  NEW_SAMPLE_GIRLS_TO_TRACK: 3099,
  /** Total girls in the tracking assignment pool */
  GIRLS_TO_TRACK: 4333,
  TRACKING_BUFFER_PERCENT: 100,
  /** Per-enumerator daily tracking target (girls to track per working day) */
  DAILY_TRACKING_TARGET_PER_ENUMERATOR: 10,
  /**
   * Per-enumerator daily HH survey target (completed households per working day).
   * Implies 3 mother + 3 father + 3 girls forms = 9 forms/day.
   */
  DAILY_HH_TARGET_PER_ENUMERATOR: 3,
  /** Per-enumerator daily form target for HH+Girls surveys (3 HH × 3 forms). */
  DAILY_HH_FORMS_TARGET_PER_ENUMERATOR: 9,
} as const;

export type DistrictCode = keyof typeof PROTOCOL.DISTRICT_TRACKING_TARGETS;

/** Per-enumerator daily tracking target - girls to track per working day */
export const DAILY_TRACKING_TARGET_PER_ENUMERATOR =
  PROTOCOL.DAILY_TRACKING_TARGET_PER_ENUMERATOR;

/** Completed households per enumerator per working day */
export const DAILY_HH_TARGET_PER_ENUMERATOR =
  PROTOCOL.DAILY_HH_TARGET_PER_ENUMERATOR;

/** HH + Girls forms per enumerator per working day (3×3) */
export const DAILY_HH_FORMS_TARGET_PER_ENUMERATOR =
  PROTOCOL.DAILY_HH_FORMS_TARGET_PER_ENUMERATOR;

/**
 * Completed-household target for the selected districts (sum of their
 * targets). No districts selected = all districts.
 */
export function hhSurveyTarget(districts: readonly string[] = []): number {
  if (districts.length === 0) return PROTOCOL.HH_SURVEY_TARGET;
  const targets: Record<string, number> = PROTOCOL.DISTRICT_HH_TARGETS;
  return [...new Set(districts)].reduce((sum, d) => sum + (targets[d] ?? 0), 0);
}

/** Baseline cohort successful-tracking target */
export function baselineSuccessTarget(): number {
  return PROTOCOL.BASELINE_SUCCESS_TARGET;
}

/** Endline / new-sample cohort successful-tracking target */
export function newSampleSuccessTarget(): number {
  return PROTOCOL.ENDLINE_SUCCESS_TARGET;
}

export function districtTrackingTarget(district: string): {
  baseline: number;
  endline: number;
  total: number;
  label: string;
} | null {
  const entry =
    PROTOCOL.DISTRICT_TRACKING_TARGETS[
      district as DistrictCode
    ];
  if (!entry) return null;
  return {
    baseline: entry.baseline,
    endline: entry.endline,
    total: entry.baseline + entry.endline,
    label: entry.label,
  };
}

/** Resolve success / assignment targets for the active district + cohort filters. */
export function resolveTrackingTargets(options?: {
  /** Selected districts. Empty (or omitted) means "all districts". */
  district?: string[];
  cohort?: "all" | "baseline" | "new-sample";
}): {
  assignmentPool: number;
  successTarget: number;
  baselineAssignment: number;
  newSampleAssignment: number;
  baselineSuccessTarget: number;
  newSampleSuccessTarget: number;
} {
  const cohort = options?.cohort ?? "all";
  const districtEntries = (options?.district ?? [])
    .map((d) => districtTrackingTarget(d))
    .filter((entry): entry is NonNullable<typeof entry> => entry !== null);

  const baselineSuccess =
    districtEntries.length > 0
      ? districtEntries.reduce((sum, d) => sum + d.baseline, 0)
      : PROTOCOL.BASELINE_SUCCESS_TARGET;
  const endlineSuccess =
    districtEntries.length > 0
      ? districtEntries.reduce((sum, d) => sum + d.endline, 0)
      : PROTOCOL.ENDLINE_SUCCESS_TARGET;
  const baselineAssignment = baselineSuccess;
  const newSampleAssignment = endlineSuccess;

  if (cohort === "baseline") {
    return {
      assignmentPool: baselineAssignment,
      successTarget: baselineSuccess,
      baselineAssignment,
      newSampleAssignment,
      baselineSuccessTarget: baselineSuccess,
      newSampleSuccessTarget: endlineSuccess,
    };
  }

  if (cohort === "new-sample") {
    return {
      assignmentPool: newSampleAssignment,
      successTarget: endlineSuccess,
      baselineAssignment,
      newSampleAssignment,
      baselineSuccessTarget: baselineSuccess,
      newSampleSuccessTarget: endlineSuccess,
    };
  }

  return {
    assignmentPool: baselineAssignment + newSampleAssignment,
    successTarget: baselineSuccess + endlineSuccess,
    baselineAssignment,
    newSampleAssignment,
    baselineSuccessTarget: baselineSuccess,
    newSampleSuccessTarget: endlineSuccess,
  };
}

export const DEFAULT_TRACKING_TARGETS = resolveTrackingTargets();
