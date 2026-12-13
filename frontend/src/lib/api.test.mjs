import assert from "node:assert/strict";
import test from "node:test";
import {
  clarifyClientProject,
  extractHighlightSegments,
  formatEvidenceSourceLabel,
  isAnalysisResponse,
  isClarificationSummary,
  isConflictItem,
  isEvidenceItem,
  isImpactFactorScores,
  isImpactLevel,
  isPrioritizedDecision,
  reclassifyRequirement,
  validateClarificationResponse,
} from "./api.ts";

function makeBaseBrief() {
  return {
    summary: "Brief summary",
    confirmed_scope: ["Catalog: Searchable product catalog"],
    unresolved_decisions: [],
    deliverables: [
      {
        id: "del-1",
        title: "Catalog",
        description: "Searchable product catalog.",
        source_requirement_id: "req-1",
        completed: false,
      },
    ],
    rendered_markdown: "# Project Brief",
  };
}

test("isAnalysisResponse accepts M1 payloads with evidence_items, conflicts, and linked_conflict_id", () => {
  const m1Payload = {
    original_request:
      "Build a store. Shipping is free for all orders. Shipping costs ₹50 below ₹2,000.",
    requirements: [
      {
        id: "req-1",
        title: "Storefront",
        description: "Build a store.",
        status: "CONFIRMED",
        evidence_quote: "Build a store.",
        evidence_status: "VERIFIED",
        evidence_items: [
          {
            source_id: "original_request",
            quote: "Build a store.",
            start_offset: 0,
            end_offset: 14,
            verification_status: "VERIFIED",
          },
        ],
        evidence_note: null,
      },
      {
        id: "req-free",
        title: "Free Shipping",
        description: "Free shipping for all orders.",
        status: "UNCLEAR",
        evidence_quote: "Shipping is free for all orders.",
        evidence_status: "VERIFIED",
        evidence_items: [
          {
            source_id: "original_request",
            quote: "Shipping is free for all orders.",
            start_offset: 15,
            end_offset: 47,
            verification_status: "VERIFIED",
          },
        ],
        evidence_note: "Downgraded from CONFIRMED due to contradiction.",
      },
    ],
    clarification_questions: [
      {
        id: "q-1",
        question: "Should shipping be free on all orders or ₹50 below ₹2,000?",
        target_item_id: "req-free",
        target_status: "UNCLEAR",
        rationale: "Conflicting rules in the request.",
        linked_conflict_id: "conf-1",
      },
    ],
    conflicts: [
      {
        conflict_id: "conf-1",
        title: "Free Shipping vs. Order Fee",
        involved_requirement_ids: ["req-free"],
        relationship: "CONTRADICTION",
        explanation: "Free shipping for all orders contradicts the ₹50 under-₹2,000 fee.",
        evidence_items: [
          {
            source_id: "original_request",
            quote: "Shipping is free for all orders.",
            start_offset: 15,
            end_offset: 47,
            verification_status: "VERIFIED",
          },
          {
            source_id: "original_request",
            quote: "Shipping costs ₹50 below ₹2,000.",
            start_offset: 48,
            end_offset: 80,
            verification_status: "VERIFIED",
          },
        ],
        resolution_status: "UNRESOLVED",
        linked_question_id: "q-1",
      },
    ],
    project_brief: makeBaseBrief(),
    warnings: [],
  };

  assert.equal(isAnalysisResponse(m1Payload), true);
  assert.equal(formatEvidenceSourceLabel("original_request"), "Original request");
  assert.equal(
    formatEvidenceSourceLabel("latest_clarification_response"),
    "Latest clarification"
  );
});

test("isAnalysisResponse remains compatible with Round 2 payloads omitting M1 fields", () => {
  const r2Payload = {
    original_request: "Build a booking portal.",
    requirements: [
      {
        id: "req-1",
        title: "Booking portal",
        description: "Build a booking portal.",
        status: "CONFIRMED",
        evidence_quote: "booking portal",
        evidence_status: "VERIFIED",
        evidence_note: null,
      },
    ],
    clarification_questions: [
      {
        id: "q-2",
        question: "What is your budget?",
        target_item_id: "req-gap-budget",
        target_status: "MISSING",
        rationale: null,
      },
    ],
    project_brief: makeBaseBrief(),
    warnings: [],
  };

  assert.equal(isAnalysisResponse(r2Payload), true);
});

test("runtime guards reject malformed evidence_items and conflicts", () => {
  assert.equal(
    isEvidenceItem({
      source_id: "unknown_source",
      quote: "hello",
      start_offset: 0,
      end_offset: 5,
      verification_status: "VERIFIED",
    }),
    false
  );
  assert.equal(
    isEvidenceItem({
      source_id: "original_request",
      quote: "hello",
      start_offset: 5,
      end_offset: 5,
      verification_status: "VERIFIED",
    }),
    false
  );
  assert.equal(
    isEvidenceItem({
      source_id: "original_request",
      quote: "hello",
      start_offset: 1.5,
      end_offset: 5,
      verification_status: "VERIFIED",
    }),
    false
  );
  assert.equal(
    isEvidenceItem({
      source_id: "original_request",
      quote: "hello",
      start_offset: 0,
      end_offset: 5,
      verification_status: "UNSUPPORTED",
    }),
    false
  );

  const ev1 = {
    source_id: "original_request",
    quote: "one",
    start_offset: 0,
    end_offset: 3,
    verification_status: "VERIFIED",
  };
  const ev2 = {
    source_id: "original_request",
    quote: "two",
    start_offset: 4,
    end_offset: 7,
    verification_status: "VERIFIED",
  };

  assert.equal(
    isConflictItem({
      conflict_id: "conf-1",
      title: "Conflict",
      involved_requirement_ids: ["req-1"],
      relationship: "INVALID_REL",
      explanation: "Bad relationship.",
      evidence_items: [ev1, ev2],
      resolution_status: "UNRESOLVED",
      linked_question_id: null,
    }),
    false
  );
  assert.equal(
    isConflictItem({
      conflict_id: "conf-1",
      title: "Conflict",
      involved_requirement_ids: ["req-1"],
      relationship: "CONTRADICTION",
      explanation: "Only one passage.",
      evidence_items: [ev1],
      resolution_status: "UNRESOLVED",
      linked_question_id: null,
    }),
    false
  );
  assert.equal(
    isConflictItem({
      conflict_id: "conf-1",
      title: "Conflict",
      involved_requirement_ids: ["req-1"],
      relationship: "CONDITIONAL_OVERLAP",
      explanation: "Invalid resolution.",
      evidence_items: [ev1, ev2],
      resolution_status: "BAD_STATUS",
      linked_question_id: null,
    }),
    false
  );
});

test("extractHighlightSegments prevents astral emoji surrogate drift and disambiguates repeated phrases", () => {
  // Each 🚀 has UTF-16 length 2 in JS strings, but codepoint length 1 in Python
  const emojiText = "🚀🔥 Launch faster! Accept UPI payments now.";
  const codepoints = Array.from(emojiText);
  const quote = "Accept UPI";
  const startCodepoint = codepoints.slice(0, codepoints.indexOf("A")).length;
  const endCodepoint = startCodepoint + Array.from(quote).length;

  const emojiSegments = extractHighlightSegments(emojiText, {
    source_id: "original_request",
    quote,
    start_offset: startCodepoint,
    end_offset: endCodepoint,
  });
  assert.deepEqual(emojiSegments, {
    before: "🚀🔥 Launch faster! ",
    match: "Accept UPI",
    after: " payments now.",
  });

  // Repeated phrase: highlight the second occurrence rather than indexOf's first hit
  const repeatedText = "Shipping is free here. Later policy says: Shipping is free.";
  const secondOffset = Array.from(repeatedText.slice(0, repeatedText.lastIndexOf("Shipping is free"))).length;
  const repeatedQuote = "Shipping is free";
  const secondSegments = extractHighlightSegments(repeatedText, {
    source_id: "original_request",
    quote: repeatedQuote,
    start_offset: secondOffset,
    end_offset: secondOffset + Array.from(repeatedQuote).length,
  });
  assert.deepEqual(secondSegments, {
    before: "Shipping is free here. Later policy says: ",
    match: "Shipping is free",
    after: ".",
  });

  // Null offsets or stale offset fallback gracefully via indexOf
  assert.deepEqual(
    extractHighlightSegments(repeatedText, {
      source_id: "original_request",
      quote: repeatedQuote,
      start_offset: null,
      end_offset: null,
    }),
    {
      before: "",
      match: "Shipping is free",
      after: " here. Later policy says: Shipping is free.",
    }
  );
  assert.deepEqual(
    extractHighlightSegments(emojiText, {
      source_id: "original_request",
      quote: "Accept UPI",
      start_offset: 0,
      end_offset: 3,
    }),
    {
      before: "🚀🔥 Launch faster! ",
      match: "Accept UPI",
      after: " payments now.",
    }
  );
  assert.equal(
    extractHighlightSegments(emojiText, {
      source_id: "original_request",
      quote: "Not present anywhere",
      start_offset: null,
      end_offset: null,
    }),
    null
  );
});

test("isPrioritizedDecision and isAnalysisResponse validate M2 priorities and reject CONFIRMED leakage", () => {
  assert.equal(isImpactLevel("HIGH"), true);
  assert.equal(isImpactLevel("CRITICAL"), false);

  const validFactors = {
    scope: 2,
    budget_cost: 3,
    timeline: 2,
    architecture: 1,
    operational_risk: 2,
    total_score: 10,
  };
  assert.equal(isImpactFactorScores(validFactors), true);
  assert.equal(isImpactFactorScores({ ...validFactors, scope: 4, total_score: 12 }), false);
  assert.equal(isImpactFactorScores({ ...validFactors, total_score: 9 }), false);

  const validDecision = {
    decision_id: "prio-req-budget",
    rank: 1,
    priority: "HIGH",
    score: 11,
    factor_scores: validFactors,
    title: "Total project budget",
    target_type: "REQUIREMENT",
    target_status: "MISSING",
    related_requirement_id: "req-budget",
    related_conflict_id: null,
    linked_question_id: "q-budget",
    dimension_id: "budget",
    reason: "Budget defines feasible build scope.",
    risk_if_unresolved: "Proposed architecture may exceed client budget.",
    dependency_notes: ["Depends on resolving core scope."],
  };
  assert.equal(isPrioritizedDecision(validDecision), true);
  assert.equal(
    isPrioritizedDecision({ ...validDecision, target_status: "CONFIRMED" }),
    false
  );
  assert.equal(
    isPrioritizedDecision({
      ...validDecision,
      target_type: "CONFLICT",
      target_status: "RESOLVED",
      related_conflict_id: "conf-1",
    }),
    false
  );

  const m2Payload = {
    original_request: "Build a store.",
    requirements: [
      {
        id: "req-cat",
        title: "Catalog",
        description: "Store catalog.",
        status: "CONFIRMED",
        evidence_quote: "Build a store.",
        evidence_status: "VERIFIED",
        evidence_items: [
          {
            source_id: "original_request",
            quote: "Build a store.",
            start_offset: 0,
            end_offset: 14,
            verification_status: "VERIFIED",
          },
        ],
        evidence_note: null,
        impact_level: null,
        impact_reason: null,
        risk_if_unresolved: null,
      },
      {
        id: "req-budget",
        title: "Total project budget",
        description: "Target budget unspecified.",
        status: "MISSING",
        evidence_quote: null,
        evidence_status: "NOT_APPLICABLE",
        evidence_items: [],
        evidence_note: "Budget gap.",
        impact_level: "HIGH",
        impact_reason: "Budget defines feasible build scope.",
        risk_if_unresolved: "Proposed architecture may exceed client budget.",
      },
    ],
    clarification_questions: [
      {
        id: "q-budget",
        question: "What is your target budget?",
        target_item_id: "req-budget",
        target_status: "MISSING",
        rationale: "Defines scope boundaries.",
        linked_conflict_id: null,
        impact_level: "HIGH",
        impact_score: 11,
        impact_reason: "Budget defines feasible build scope.",
        risk_if_unresolved: "Proposed architecture may exceed client budget.",
      },
    ],
    conflicts: [],
    prioritized_decisions: [validDecision],
    project_brief: makeBaseBrief(),
    warnings: [],
  };
  assert.equal(isAnalysisResponse(m2Payload), true);

  // CONFIRMED requirement with impact_level or cited in prioritized_decisions is rejected
  const leakedConfirmedPayload = structuredClone(m2Payload);
  leakedConfirmedPayload.requirements[0].impact_level = "HIGH";
  assert.equal(isAnalysisResponse(leakedConfirmedPayload), false);

  const leakedRankPayload = structuredClone(m2Payload);
  leakedRankPayload.prioritized_decisions = [
    {
      ...validDecision,
      related_requirement_id: "req-cat",
    },
  ];
  assert.equal(isAnalysisResponse(leakedRankPayload), false);
});

test("M3 clarification validators, source labels, and /api/clarify + /api/reclassify clients", async () => {
  assert.equal(formatEvidenceSourceLabel("previous_accepted_stage"), "Previous accepted stage");

  for (const okReply of ["No", "No COD", "AWS", "Use UPI", "₹50,000"]) {
    assert.equal(validateClarificationResponse(okReply), null);
  }
  for (const badReply of ["", "   ", "?", "a", "bad\u0000text", "x".repeat(15001)]) {
    assert.notEqual(validateClarificationResponse(badReply), null);
  }

  const m3Payload = {
    original_request: "Build an online shop with online payments and cash on delivery.",
    requirements: [
      {
        id: "req-online",
        title: "Online Payments Only",
        description: "Customers pay online.",
        status: "CONFIRMED",
        evidence_quote: "online payments",
        evidence_status: "VERIFIED",
        evidence_items: [
          {
            source_id: "original_request",
            quote: "online payments",
            start_offset: 26,
            end_offset: 41,
            verification_status: "VERIFIED",
          },
          {
            source_id: "previous_accepted_stage",
            quote: "Customers must pay online only.",
            start_offset: 0,
            end_offset: 31,
            verification_status: "VERIFIED",
          },
        ],
        evidence_note: null,
        change_status: "CHANGED",
      },
    ],
    clarification_questions: [],
    conflicts: [],
    prioritized_decisions: [],
    project_brief: {
      summary: "Confirmed online payments.",
      confirmed_scope: ["Online Payments Only: Customers pay online."],
      unresolved_decisions: [],
      deliverables: [
        {
          id: "del-1",
          title: "Online Payments Only",
          description: "Customers pay online.",
          source_requirement_id: "req-online",
          completed: false,
        },
      ],
      rendered_markdown: "# Brief",
    },
    warnings: [],
    latest_clarification_response: "Customers must pay online only.",
    clarification_summary: {
      answered_count: 1,
      partially_answered_count: 0,
      unanswered_count: 0,
      superseded_count: 1,
      new_requirements: [],
      changed_requirements: ["Online Payments Only"],
      superseded_requirements: ["Cash on Delivery"],
      question_resolutions: [
        {
          question_id: "q-cod",
          previous_question: "Keep COD?",
          target_item_id: "req-cod",
          resolution_status: "SUPERSEDED",
          evidence_items: [
            {
              source_id: "latest_clarification_response",
              quote: "Customers must pay online only.",
              start_offset: 0,
              end_offset: 31,
              verification_status: "VERIFIED",
            },
          ],
          explanation: "COD removed by online-only instruction.",
        },
      ],
      requirement_changes: [
        {
          requirement_id: "req-online",
          title: "Online Payments Only",
          change_status: "CHANGED",
          previous_status: "CONFIRMED",
          current_status: "CONFIRMED",
          summary: "Updated per clarification.",
        },
      ],
      concise_summary: "COD superseded; Online Payments updated.",
    },
  };
  assert.equal(isClarificationSummary(m3Payload.clarification_summary), true);
  assert.equal(isAnalysisResponse(m3Payload), true);

  const originalFetch = globalThis.fetch;
  try {
    const requestedUrls = [];
    globalThis.fetch = async (url, init) => {
      requestedUrls.push({ url: String(url), method: init?.method });
      return new Response(JSON.stringify(m3Payload), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };

    const clarified = await clarifyClientProject({
      original_request: m3Payload.original_request,
      latest_clarification_response: "No COD",
      previous_analysis: m3Payload,
    });
    assert.equal(clarified.latest_clarification_response, "Customers must pay online only.");
    assert.equal(requestedUrls[0].url.endsWith("/api/clarify"), true);

    const reclassified = await reclassifyRequirement({
      original_request: m3Payload.original_request,
      current_analysis: m3Payload,
      requirement_id: "req-online",
      target_status: "UNCLEAR",
    });
    assert.equal(reclassified.requirements[0].id, "req-online");
    assert.equal(requestedUrls[1].url.endsWith("/api/reclassify"), true);

    await assert.rejects(
      () =>
        clarifyClientProject({
          original_request: m3Payload.original_request,
          latest_clarification_response: "?",
          previous_analysis: m3Payload,
        }),
      (err) => err.status === 422 && err.errorCode === "client_validation_error"
    );

    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({ error_code: "rate_limited", message: "Quota limit hit", details: [] }),
        { status: 429, headers: { "Content-Type": "application/json" } }
      );
    await assert.rejects(
      () =>
        clarifyClientProject({
          original_request: m3Payload.original_request,
          latest_clarification_response: "Use AWS",
          previous_analysis: m3Payload,
        }),
      (err) => err.status === 429 && err.errorCode === "rate_limited"
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
