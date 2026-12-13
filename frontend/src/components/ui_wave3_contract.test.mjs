import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const COMPONENTS_DIR = path.dirname(fileURLToPath(import.meta.url));

function readComponent(filename) {
  return fs.readFileSync(path.join(COMPONENTS_DIR, filename), "utf8");
}

test("DecisionPrioritiesPanel removes numeric scores/factor chips and separates client vs developer severity cards", () => {
  const source = readComponent("DecisionPrioritiesPanel.tsx");

  // Numerical score badges and X/3 chips must be completely removed from UI
  assert.doesNotMatch(source, /Score\s*\{decision\.score\}/);
  assert.doesNotMatch(source, /factor_scores\.scope\}\/3/);
  assert.doesNotMatch(source, /factor_scores\.budget_cost\}\/3/);
  assert.doesNotMatch(source, /factor_scores\.timeline\}\/3/);
  assert.doesNotMatch(source, /factor_scores\.architecture\}\/3/);
  assert.doesNotMatch(source, /factor_scores\.operational_risk\}\/3/);

  // Severity labels replace impact labels
  assert.match(source, /"High severity"/);
  assert.match(source, /"Medium severity"/);
  assert.match(source, /"Low severity"/);
  assert.doesNotMatch(source, /"High impact"|"Medium impact"|"Low impact"/);

  // Consequence summary & Risk if unresolved preserved
  assert.match(source, /decision\.reason/);
  assert.match(source, /Risk if unresolved:/);
  assert.match(source, /decision\.risk_if_unresolved/);

  // Ownership separation & subtle Developer responsibility label
  assert.match(source, /resolveDecisionOwner/);
  assert.match(source, /Developer responsibility/);
  assert.match(source, /Developer responsibilities/);
  assert.match(source, /Client decisions needed/);
  assert.match(source, /!isDeveloperOwned && Boolean\(decision\.linked_question_id\)/);
});

test("ClarificationQuestionsPanel filters DEVELOPER targets and displays severity labels", () => {
  const source = readComponent("ClarificationQuestionsPanel.tsx");

  assert.match(source, /"High severity"/);
  assert.match(source, /"Medium severity"/);
  assert.match(source, /"Low severity"/);
  assert.doesNotMatch(source, /"High impact"|"Medium impact"|"Low impact"/);

  assert.match(source, /requirementMap\.get\(question\.target_item_id\)\?\.decision_owner !== "DEVELOPER"/);
  assert.match(source, /clientQuestions\.map\(/);
});

test("RequirementCard and RequirementsBoard support severity labels, developer ownership, and Chocolate subfacet presentation", () => {
  const cardSource = readComponent("RequirementCard.tsx");
  const boardSource = readComponent("RequirementsBoard.tsx");

  assert.match(cardSource, /"High severity"/);
  assert.match(cardSource, /"Medium severity"/);
  assert.match(cardSource, /"Low severity"/);
  assert.doesNotMatch(cardSource, /"High impact"|"Medium impact"|"Low impact"/);

  assert.match(cardSource, /item\.decision_owner === "DEVELOPER"/);
  assert.match(cardSource, /Developer responsibility/);
  assert.match(cardSource, /responsive_support:\s*"Responsive layout"/);
  assert.match(cardSource, /design_simplicity:\s*"Design simplicity"/);
  assert.match(cardSource, /visual_aesthetic:\s*"Visual aesthetic"/);
  assert.match(cardSource, /brand_guidelines:\s*"Brand identity"/);
  assert.match(cardSource, /item\.subfacet_key/);
  assert.match(cardSource, /item\.parent_requirement_id/);

  assert.match(boardSource, /Developer responsibilities/);
  assert.match(boardSource, /titleById\.get\(item\.parent_requirement_id\)/);
});

test("BriefReadyWorkspace aligns top nav clarification count with client-only filtered questions", () => {
  const workspaceSource = readComponent("BriefReadyWorkspace.tsx");

  assert.match(workspaceSource, /const clientClarificationQuestions = useMemo\(/);
  assert.match(workspaceSource, /requirementMap\.get\(question\.target_item_id\)\?\.decision_owner !== "DEVELOPER"/);
  assert.match(workspaceSource, /is_future_phase !== true/);
  assert.match(workspaceSource, /Clarification questions \(\{clientClarificationQuestions\.length\}\)/);
  assert.match(workspaceSource, /questions=\{clientClarificationQuestions\}/);
  assert.match(workspaceSource, /deferred=\{groupedRequirements\.deferred\}/);

  const boardSource = readComponent("RequirementsBoard.tsx");
  const cardSource = readComponent("RequirementCard.tsx");
  const questionsSource = readComponent("ClarificationQuestionsPanel.tsx");
  assert.match(boardSource, /Future-phase scope notes/);
  assert.match(cardSource, /"Future phase"/);
  assert.match(questionsSource, /is_future_phase !== true/);
});

test("EditableBriefPanel and BriefReadyWorkspace enforce canonical ProjectBrief consistency and custom draft preservation", () => {
  const briefPanelSource = readComponent("EditableBriefPanel.tsx");
  const workspaceSource = readComponent("BriefReadyWorkspace.tsx");

  assert.match(briefPanelSource, /Future-phase scope notes/);
  assert.match(briefPanelSource, /Superseded or removed from scope/);
  assert.match(briefPanelSource, /Client clarification questions/);
  assert.match(briefPanelSource, /Developer implementation notes/);
  assert.match(briefPanelSource, /Deliverables checklist/);
  assert.match(briefPanelSource, /Custom draft \(edits preserved\)/);
  assert.match(briefPanelSource, /Restore generated brief/);

  assert.match(workspaceSource, /isBriefEdited\(briefDraft,\s*analysis\.project_brief\.rendered_markdown\)/);
  assert.match(workspaceSource, /briefDraft:\s*hasCustomDraft \? briefDraft : undefined/);
  assert.match(workspaceSource, /analysisRequirements=\{analysis\.requirements\}/);
  assert.match(workspaceSource, /analysisQuestions=\{analysis\.clarification_questions\}/);
  assert.match(workspaceSource, /deliverables=\{deliverables\}/);
});
