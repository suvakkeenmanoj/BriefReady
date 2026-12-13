import type {
  ClarificationQuestion,
  CustomChecklistItem,
  DeliverableItem,
  EvidenceSourceId,
  ImpactLevel,
  RequirementItem,
  StoredProjectRecord,
} from "@/types/brief";

function formatExportSeverity(level: ImpactLevel | null | undefined): string {
  if (level === "HIGH") return "High severity";
  if (level === "MEDIUM") return "Medium severity";
  if (level === "LOW") return "Low severity";
  return "";
}

function formatExportSourceLabel(sourceId: EvidenceSourceId): string {
  if (sourceId === "latest_clarification_response") return "Latest clarification";
  if (sourceId === "previous_accepted_stage") return "Previous accepted stage";
  return "Original request";
}

function formatRequirementTraceabilityNote(item: RequirementItem): string {
  const passages =
    item.evidence_items && item.evidence_items.length > 0
      ? item.evidence_items
      : item.evidence_quote
        ? [
            {
              source_id: "original_request" as EvidenceSourceId,
              quote: item.evidence_quote,
              start_offset: null,
              end_offset: null,
              verification_status: item.evidence_status,
            },
          ]
        : [];
  if (passages.length === 0) return "";
  return passages
    .map((ev) => `${formatExportSourceLabel(ev.source_id)}: "${ev.quote}"`)
    .join(" | ");
}

export const BRIEF_EXPORT_FILENAME = "briefready-project-brief.md";
export const BRIEF_EXPORT_MIME_TYPE = "text/markdown;charset=utf-8";

export const WORKSPACE_EXPORT_MD_FILENAME = "briefready-workspace-summary.md";
export const WORKSPACE_EXPORT_TXT_FILENAME = "briefready-workspace-summary.txt";

export const QUESTIONS_EXPORT_FILENAME = "briefready-clarification-questions.txt";
export const QUESTIONS_EXPORT_MIME_TYPE = "text/plain;charset=utf-8";

export const DELIVERABLES_EXPORT_FILENAME = "briefready-deliverables.txt";
export const DELIVERABLES_EXPORT_MIME_TYPE = "text/plain;charset=utf-8";

export interface ActionFeedback {
  kind: "success" | "error";
  message: string;
}

export interface ChecklistProgress {
  completed: number;
  total: number;
  percent: number;
}

export type CopyResult =
  | { ok: true }
  | { ok: false; error: string };

export type DownloadResult =
  | { ok: true }
  | { ok: false; error: string };

export function validateBriefDraft(draft: string): string | null {
  if (!draft.trim()) {
    return "Project brief content cannot be empty. Enter Markdown text or restore the generated brief.";
  }
  return null;
}

export function isBriefEdited(draft: string, generatedMarkdown: string): boolean {
  return draft !== generatedMarkdown;
}

export function toggleDeliverableById(
  deliverables: readonly DeliverableItem[],
  deliverableId: string
): DeliverableItem[] {
  return deliverables.map((item) =>
    item.id === deliverableId ? { ...item, completed: !item.completed } : item
  );
}

export function calculateChecklistProgress(
  deliverables: readonly DeliverableItem[],
  customTasks: readonly CustomChecklistItem[] = []
): ChecklistProgress {
  const total = deliverables.length + customTasks.length;
  if (total === 0) {
    return { completed: 0, total: 0, percent: 0 };
  }

  let completed = 0;
  for (const item of deliverables) {
    if (item.completed) {
      completed += 1;
    }
  }
  for (const task of customTasks) {
    if (task.completed) {
      completed += 1;
    }
  }

  return {
    completed,
    total,
    percent: Math.round((completed / total) * 100),
  };
}

export function formatBriefMarkdownForExport(draft: string): string {
  const validationError = validateBriefDraft(draft);
  if (validationError) {
    throw new Error(validationError);
  }
  return draft;
}

function isFuturePhaseRequirement(item: RequirementItem): boolean {
  return (
    item.is_future_phase === true &&
    item.status !== "CONFIRMED" &&
    item.change_status !== "SUPERSEDED" &&
    item.change_status !== "CONFLICTED"
  );
}

function filterExportableClientQuestions(
  questions: readonly ClarificationQuestion[],
  requirementMap: ReadonlyMap<string, RequirementItem>
): ClarificationQuestion[] {
  return questions.filter((question) => {
    const target = requirementMap.get(question.target_item_id);
    if (!target) {
      return true;
    }
    return (
      target.decision_owner !== "DEVELOPER" &&
      target.status !== "CONFIRMED" &&
      target.change_status !== "SUPERSEDED" &&
      !isFuturePhaseRequirement(target)
    );
  });
}

export function formatClarificationQuestionsText(
  questions: readonly ClarificationQuestion[],
  requirementMap: ReadonlyMap<string, RequirementItem>
): string {
  const clientQuestions = filterExportableClientQuestions(questions, requirementMap);

  if (clientQuestions.length === 0) {
    return "BriefReady Clarification Questions\n==================================\n\nNo clarification questions are needed for this request.";
  }

  const lines: string[] = [
    "BriefReady Clarification Questions",
    "==================================",
    "",
  ];

  clientQuestions.forEach((question, index) => {
    const target = requirementMap.get(question.target_item_id);
    const statusLabel = question.target_status === "UNCLEAR" ? "Unclear" : "Missing";
    const targetLabel = target ? target.title : question.target_item_id;
    const priorityTag = question.impact_level ? `[${question.impact_level}] ` : "";

    lines.push(`${index + 1}. ${priorityTag}[${statusLabel} — ${targetLabel}]`);
    lines.push(`   ${question.question}`);
    if (question.rationale) {
      lines.push(`   Context: ${question.rationale}`);
    } else if (question.impact_reason) {
      lines.push(`   Why it matters: ${question.impact_reason}`);
    }
    if (question.risk_if_unresolved) {
      lines.push(`   Risk if unresolved: ${question.risk_if_unresolved}`);
    }
    lines.push("");
  });

  return lines.join("\n").trimEnd();
}

export function formatDeliverablesText(
  deliverables: readonly DeliverableItem[],
  requirementMap: ReadonlyMap<string, RequirementItem>,
  customTasks: readonly CustomChecklistItem[] = []
): string {
  const progress = calculateChecklistProgress(deliverables, customTasks);
  const lines: string[] = [
    "BriefReady Confirmed Deliverables Checklist",
    "===========================================",
    `Progress: ${progress.completed} of ${progress.total} checked (workspace progress only; not verified delivery)`,
    "",
  ];

  if (deliverables.length === 0 && customTasks.length === 0) {
    lines.push("No committed deliverables yet. Deliverables require confirmed requirements.");
    return lines.join("\n");
  }

  deliverables.forEach((item, index) => {
    const marker = item.completed ? "[x]" : "[ ]";
    const sourceReq = requirementMap.get(item.source_requirement_id);
    const sourceLabel = sourceReq ? sourceReq.title : item.source_requirement_id;

    lines.push(`${marker} ${index + 1}. ${item.title} (Source: ${sourceLabel})`);
    lines.push(`       ${item.description}`);
    lines.push("");
  });

  if (customTasks.length > 0) {
    lines.push("Custom Workspace Tasks (Developer Notes — Not Client Evidence):");
    customTasks.forEach((task, index) => {
      const marker = task.completed ? "[x]" : "[ ]";
      lines.push(`${marker} C${index + 1}. ${task.title}`);
      if (task.description.trim()) {
        lines.push(`       ${task.description}`);
      }
      lines.push("");
    });
  }

  return lines.join("\n").trimEnd();
}

export function formatWorkspaceExportMarkdown(project: StoredProjectRecord): string {
  const snapshot = project.current_project_snapshot;
  const lines: string[] = [
    `# ${project.name} — BriefReady Workspace Export`,
    "",
    `- **Updated:** ${project.updated_at}`,
    `- **Schema Version:** ${project.schema_version}`,
    "- **Storage Note:** Browser-local workspace snapshot (unencrypted; not a cloud backup or security boundary).",
    "",
    "## Original Client Request",
    project.original_request.trim() ? project.original_request : "_No original request recorded yet._",
  ];

  if (project.latest_clarification_response) {
    lines.push("", "## Latest Clarification Response", project.latest_clarification_response);
  }

  if (project.change_summary) {
    const summary = project.change_summary;
    lines.push(
      "",
      "## Latest Reconciliation Summary",
      summary.concise_summary,
      `- Question Outcomes: ${summary.answered_count} answered, ${summary.partially_answered_count} partially answered, ${summary.unanswered_count} unanswered, ${summary.superseded_count} superseded.`
    );
    if (summary.new_requirements.length > 0) {
      lines.push(`- New Requirements: ${summary.new_requirements.join(", ")}`);
    }
    if (summary.changed_requirements.length > 0) {
      lines.push(`- Updated Requirements: ${summary.changed_requirements.join(", ")}`);
    }
    if (summary.superseded_requirements.length > 0) {
      lines.push(`- Superseded / Removed: ${summary.superseded_requirements.join(", ")}`);
    }
  }

  if (snapshot) {
    const analysis = snapshot.analysis;
    const reqMap = new Map(analysis.requirements.map((req) => [req.id, req]));
    const confirmedItems = analysis.requirements.filter(
      (req) => req.status === "CONFIRMED" && req.change_status !== "SUPERSEDED"
    );
    const openClientItems = analysis.requirements.filter(
      (req) =>
        req.status !== "CONFIRMED" &&
        req.change_status !== "SUPERSEDED" &&
        req.decision_owner !== "DEVELOPER" &&
        !isFuturePhaseRequirement(req)
    );
    const deferredItems = analysis.requirements.filter(isFuturePhaseRequirement);
    const supersededItems = analysis.requirements.filter(
      (req) => req.change_status === "SUPERSEDED"
    );
    const developerItems = analysis.requirements.filter(
      (req) =>
        req.status !== "CONFIRMED" &&
        req.change_status !== "SUPERSEDED" &&
        req.decision_owner === "DEVELOPER" &&
        !isFuturePhaseRequirement(req)
    );
    const clientQuestions = filterExportableClientQuestions(
      analysis.clarification_questions,
      reqMap
    );
    const riskByReqId = new Map<string, string>();
    for (const decision of analysis.prioritized_decisions ?? []) {
      if (decision.related_requirement_id && decision.risk_if_unresolved) {
        riskByReqId.set(decision.related_requirement_id, decision.risk_if_unresolved);
      }
    }

    lines.push("", "## Current Project Brief", snapshot.brief_draft);

    lines.push("", "## Confirmed Requirements & Evidence Traceability");
    if (confirmedItems.length > 0) {
      for (const item of confirmedItems) {
        const trace = formatRequirementTraceabilityNote(item);
        const subfacetTag = item.subfacet_key ? ` [Subfacet: ${item.subfacet_key}]` : "";
        lines.push(`- **${item.title}**${subfacetTag}: ${item.description}`);
        if (trace) {
          lines.push(`  - Evidence: ${trace}`);
        }
      }
    } else {
      lines.push("- [To be confirmed] No requirements have been confirmed with verified evidence yet.");
    }

    lines.push("", "## Open Client Decisions & Risks");
    if (openClientItems.length > 0) {
      for (const item of openClientItems) {
        const sev = formatExportSeverity(item.impact_level);
        const sevPrefix = sev ? `[${sev}] ` : "";
        const trace = formatRequirementTraceabilityNote(item);
        const riskText = item.risk_if_unresolved ?? riskByReqId.get(item.id);
        lines.push(`- ${sevPrefix}**${item.title}** — [To be confirmed]: ${item.description}`);
        if (riskText) {
          lines.push(`  - Risk if unresolved: ${riskText}`);
        }
        if (trace) {
          lines.push(`  - Evidence: ${trace}`);
        }
      }
    } else {
      lines.push("- None.");
    }

    if (deferredItems.length > 0) {
      lines.push("", "## Future-Phase Scope Notes");
      for (const item of deferredItems) {
        const trace = formatRequirementTraceabilityNote(item);
        lines.push(`- **${item.title}** — [Deferred to future phase]: ${item.description}`);
        if (trace) {
          lines.push(`  - Evidence: ${trace}`);
        }
      }
    }

    if (supersededItems.length > 0) {
      lines.push("", "## Superseded or Removed from Scope");
      for (const item of supersededItems) {
        const trace = formatRequirementTraceabilityNote(item);
        lines.push(`- **${item.title}** — [Superseded / Removed]: ${item.description}`);
        if (trace) {
          lines.push(`  - Evidence: ${trace}`);
        }
      }
    }

    if (developerItems.length > 0) {
      lines.push("", "## Developer Implementation Notes");
      for (const item of developerItems) {
        const sev = formatExportSeverity(item.impact_level);
        const sevPrefix = sev ? `[${sev}] ` : "";
        const riskText = item.risk_if_unresolved ?? riskByReqId.get(item.id);
        lines.push(
          `- ${sevPrefix}**${item.title}** — [Developer responsibility]: ${item.description}`
        );
        if (riskText) {
          lines.push(`  - Engineering impact: ${riskText}`);
        }
      }
    }

    if (clientQuestions.length > 0) {
      lines.push("", "## Client Clarification Questions");
      lines.push(formatClarificationQuestionsText(clientQuestions, reqMap));
    }

    lines.push("", "## Deliverables & Custom Checklist");
    lines.push(
      formatDeliverablesText(
        analysis.project_brief.deliverables,
        reqMap,
        project.custom_tasks
      )
    );
  } else {
    lines.push("", "## Current Project Brief", "_[To be confirmed] No analysis has been run yet._");
    if (project.custom_tasks.length > 0) {
      lines.push(
        "",
        "## Deliverables & Custom Checklist",
        formatDeliverablesText([], new Map(), project.custom_tasks)
      );
    }
  }

  return lines.join("\n").trimEnd();
}

export function formatWorkspaceExportText(project: StoredProjectRecord): string {
  const snapshot = project.current_project_snapshot;
  const lines: string[] = [
    `${project.name} — BriefReady Workspace Summary`,
    "==========================================",
    `Updated: ${project.updated_at}`,
    "Storage Note: Browser-local workspace snapshot (unencrypted; not a cloud backup or security boundary).",
    "",
    "Original Client Request:",
    project.original_request.trim() ? project.original_request : "(None yet)",
  ];

  if (project.latest_clarification_response) {
    lines.push("", "Latest Clarification Response:", project.latest_clarification_response);
  }

  if (project.change_summary) {
    const summary = project.change_summary;
    lines.push(
      "",
      "Latest Reconciliation Summary:",
      summary.concise_summary,
      `Questions: ${summary.answered_count} answered, ${summary.partially_answered_count} partially answered, ${summary.unanswered_count} unanswered, ${summary.superseded_count} superseded.`
    );
  }

  if (snapshot) {
    const analysis = snapshot.analysis;
    const reqMap = new Map(analysis.requirements.map((req) => [req.id, req]));
    const confirmedItems = analysis.requirements.filter(
      (req) => req.status === "CONFIRMED" && req.change_status !== "SUPERSEDED"
    );
    const openClientItems = analysis.requirements.filter(
      (req) =>
        req.status !== "CONFIRMED" &&
        req.change_status !== "SUPERSEDED" &&
        req.decision_owner !== "DEVELOPER" &&
        !isFuturePhaseRequirement(req)
    );
    const deferredItems = analysis.requirements.filter(isFuturePhaseRequirement);
    const supersededItems = analysis.requirements.filter(
      (req) => req.change_status === "SUPERSEDED"
    );
    const developerItems = analysis.requirements.filter(
      (req) =>
        req.status !== "CONFIRMED" &&
        req.change_status !== "SUPERSEDED" &&
        req.decision_owner === "DEVELOPER" &&
        !isFuturePhaseRequirement(req)
    );
    const clientQuestions = filterExportableClientQuestions(
      analysis.clarification_questions,
      reqMap
    );
    const riskByReqId = new Map<string, string>();
    for (const decision of analysis.prioritized_decisions ?? []) {
      if (decision.related_requirement_id && decision.risk_if_unresolved) {
        riskByReqId.set(decision.related_requirement_id, decision.risk_if_unresolved);
      }
    }

    lines.push("", "Project Brief Draft:", snapshot.brief_draft);

    lines.push("", "Confirmed Requirements & Evidence Traceability:");
    if (confirmedItems.length > 0) {
      for (const item of confirmedItems) {
        const trace = formatRequirementTraceabilityNote(item);
        lines.push(`- ${item.title}: ${item.description}`);
        if (trace) {
          lines.push(`  Evidence: ${trace}`);
        }
      }
    } else {
      lines.push("- [To be confirmed] No confirmed requirements yet.");
    }

    if (openClientItems.length > 0) {
      lines.push("", "Open Client Decisions ([To be confirmed]) & Risks:");
      for (const req of openClientItems) {
        const sev = formatExportSeverity(req.impact_level);
        const sevTag = sev ? `[${sev}] ` : "";
        const trace = formatRequirementTraceabilityNote(req);
        const riskText = req.risk_if_unresolved ?? riskByReqId.get(req.id);
        lines.push(`- ${sevTag}${req.title} — [To be confirmed]: ${req.description}`);
        if (riskText) {
          lines.push(`  Risk if unresolved: ${riskText}`);
        }
        if (trace) {
          lines.push(`  Evidence: ${trace}`);
        }
      }
    }

    if (deferredItems.length > 0) {
      lines.push("", "Future-Phase Scope Notes:");
      for (const req of deferredItems) {
        const trace = formatRequirementTraceabilityNote(req);
        lines.push(`- ${req.title} — [Deferred to future phase]: ${req.description}`);
        if (trace) {
          lines.push(`  Evidence: ${trace}`);
        }
      }
    }

    if (supersededItems.length > 0) {
      lines.push("", "Superseded or Removed from Scope:");
      for (const req of supersededItems) {
        const trace = formatRequirementTraceabilityNote(req);
        lines.push(`- ${req.title} — [Superseded / Removed]: ${req.description}`);
        if (trace) {
          lines.push(`  Evidence: ${trace}`);
        }
      }
    }

    if (developerItems.length > 0) {
      lines.push("", "Developer Implementation Notes:");
      for (const req of developerItems) {
        const sev = formatExportSeverity(req.impact_level);
        const sevTag = sev ? `[${sev}] ` : "";
        const riskText = req.risk_if_unresolved ?? riskByReqId.get(req.id);
        lines.push(`- ${sevTag}${req.title} — [Developer responsibility]: ${req.description}`);
        if (riskText) {
          lines.push(`  Risk if unresolved: ${riskText}`);
        }
      }
    }

    if (clientQuestions.length > 0) {
      lines.push("", formatClarificationQuestionsText(clientQuestions, reqMap));
    }

    lines.push(
      "",
      formatDeliverablesText(
        analysis.project_brief.deliverables,
        reqMap,
        project.custom_tasks
      )
    );
  } else if (project.custom_tasks.length > 0) {
    lines.push("", formatDeliverablesText([], new Map(), project.custom_tasks));
  }

  return lines.join("\n").trimEnd();
}

export async function copyTextToClipboard(
  text: string,
  clipboardOverride?: Pick<Clipboard, "writeText">
): Promise<CopyResult> {
  if (!text.trim()) {
    return {
      ok: false,
      error: "Nothing to copy because the content is empty.",
    };
  }

  const clipboard =
    clipboardOverride ??
    (typeof navigator !== "undefined" ? navigator.clipboard : undefined);

  if (!clipboard || typeof clipboard.writeText !== "function") {
    return {
      ok: false,
      error: "Clipboard access is unavailable in this browser. Use Download instead.",
    };
  }

  try {
    await clipboard.writeText(text);
    return { ok: true };
  } catch {
    return {
      ok: false,
      error: "Copy was blocked by browser permissions. Use Download instead.",
    };
  }
}

export function downloadTextFile(
  content: string,
  filename: string,
  mimeType: string
): DownloadResult {
  if (!content.trim()) {
    return {
      ok: false,
      error: "Nothing to download because the content is empty.",
    };
  }

  if (
    typeof document === "undefined" ||
    typeof Blob === "undefined" ||
    typeof URL === "undefined" ||
    typeof URL.createObjectURL !== "function"
  ) {
    return {
      ok: false,
      error: "File download is unavailable in this environment.",
    };
  }

  let objectUrl: string | null = null;
  let anchor: HTMLAnchorElement | null = null;

  try {
    const blob = new Blob([content], { type: mimeType });
    objectUrl = URL.createObjectURL(blob);
    anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.rel = "noopener noreferrer";
    anchor.style.display = "none";
    document.body.appendChild(anchor);
    anchor.click();
    return { ok: true };
  } catch {
    return {
      ok: false,
      error: "Failed to trigger the file download.",
    };
  } finally {
    if (anchor && anchor.parentNode) {
      anchor.parentNode.removeChild(anchor);
    }
    if (objectUrl) {
      const urlToRevoke = objectUrl;
      setTimeout(() => URL.revokeObjectURL(urlToRevoke), 1000);
    }
  }
}
