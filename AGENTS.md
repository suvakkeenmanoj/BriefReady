
# BriefReady — Engineering Instructions

## 1. Product Overview

BriefReady is an AI-powered project brief generation
workspace.

It converts vague client requests into structured,
evidence-verified project briefs.

The application must help users distinguish:
- Confirmed requirements
- Unclear requirements
- Missing decisions

It must also generate:
- Original request quotation
- Deliverables checklist
- clarification questions
- Editable project brief

## 2. Technology Stack

### Frontend
- Next.js App Router
- React
- TypeScript
- Tailwind CSS
- shadcn/ui where useful

### Backend
- Python 3.12
- FastAPI
- Pydantic
- Pytest

### AI
- Google Gemini API
- Structured JSON output
- Server-side API integration

### Deployment
- Frontend: Vercel
- Backend: Render
- Source control: GitHub

## 3. Core Product Workflow

1. User pastes a vague client request.
2. Backend validates the input.
3. Gemini extracts requirements.
4. Requirements are classified.
5. Backend verifies supporting quotations.
6. Invalid evidence is rejected or downgraded.
7. Missing decisions are identified.
8. Clarification questions are generated.
9. An editable project brief is returned.
10. User can edit and copy the outputs.

## 4. Evidence Verification Rules

These rules are critical.

- Preserve the original request exactly.
- Every confirmed requirement must have evidence.
- Every unclear requirement must have evidence.
- Evidence must originate from the original request.
- Never invent client quotations.
- Never treat assumptions as confirmed requirements.
- Verify evidence deterministically in Python.
- Normalize whitespace and Unicode carefully.
- Use case-insensitive matching where appropriate.
- Reject unsupported evidence.
- Missing requirements must not be presented as
  confirmed client decisions.

## 5. AI Engineering Rules

- Use structured output.
- Validate all AI responses with Pydantic.
- Handle malformed responses.
- Handle rate limits and API failures.
- Never expose API credentials in frontend code.
- Do not trust AI output without validation.
- Do not make unnecessary LLM calls.

## 6. Frontend Design Rules

Follow the installed frontend-design skill.

The interface should:
- Look like a distinctive professional SaaS product.
- Have strong visual hierarchy.
- Be responsive.
- Support keyboard navigation.
- Respect reduced-motion preferences.
- Provide useful loading and error states.
- Use consistent terminology.
- Avoid generic dashboard templates.

Use the installed Vercel React best practices
when developing React and Next.js components.

## 7. Backend Engineering Rules

Follow the installed FastAPI Python skill.

- Use modular architecture.
- Separate API routes, schemas and services.
- Use type hints.
- Use Pydantic request and response models.
- Handle exceptions properly.
- Keep business logic outside route handlers.
- Write automated tests.

## 8. Security

Follow the installed security-best-practices skill.

- Never commit .env files.
- Never expose Gemini API keys.
- Validate user input.
- Limit request sizes.
- Configure CORS explicitly.
- Avoid logging sensitive user content.
- Treat AI output as untrusted input.
- Never bypass security checks to make a demo work.

## 9. Testing

Follow python-testing-patterns.

Test:
- Evidence verification
- Requirement classification
- Invalid AI responses
- Empty requests
- Malformed input
- API error handling
- Complete analysis workflow

Do not claim a test passed unless it was executed.

## 10. Project Constraints

- No authentication in Round 2 MVP.
- No database required for Round 2 MVP.
- No unnecessary microservices.
- No autonomous client communication.
- Human review and editing are mandatory.
- Prioritize a working end-to-end workflow.

## 11. Agentic Coding Workflow

Before implementation:
1. Inspect existing files.
2. Understand the requirements.
3. Present an implementation plan.
4. Identify affected files.

During implementation:
1. Work in small milestones.
2. Reuse existing code where appropriate.
3. Avoid unnecessary dependencies.
4. Never overwrite working code blindly.

After implementation:
1. Run relevant tests.
2. Check for lint and type errors.
3. Review security implications.
4. Report modified files.
5. Report actual test results.

Never claim completion without verification.

## 12. Hackathon Roadmap and Scope of Work

This section defines the authoritative implementation roadmap for BriefReady. All implementation decisions must respect the distinction between Round 2 MVP requirements and Round 3 planned enhancements.

The AI coding agent must not silently introduce, remove, or claim features outside the defined scope.

### 12.1 Round 2 — Functional MVP (Current Priority)

**Objective:** Build and deploy a complete, functional BriefReady application that transforms vague client messages into evidence-verified project briefs.

The complete workflow must work end-to-end without requiring assistance from the judges.

#### Required Features

1. **Client Request Input**
   - Allow users to paste informal client messages.
   - Validate empty, malformed, and excessively long inputs.
   - Preserve the original client message.

2. **Three-State Evidence Classification**
   - CONFIRMED: Explicitly stated requirements supported by source evidence.
   - UNCLEAR: Subjective, ambiguous, or open-to-interpretation statements.
   - MISSING: Important project decisions not mentioned in the original request.

3. **Original Request and Evidence Verification**
   - Preserve the original request exactly.
   - Attach source quotations to Confirmed and Unclear requirements.
   - Verify quotations deterministically against the original input.
   - Never fabricate client quotations.
   - Reject or flag unsupported evidence.

4. **Clarification Questions**
   - Generate relevant questions from Unclear and Missing items.
   - Ensure questions are understandable, relevant, and suitable for asking the client.
   - Connect questions to the corresponding unclear requirements or missing decisions.
   - Present questions in a clear, organized format.
   - Do not implement advanced impact-based prioritization or High/Medium/Low impact scoring in the Round 2 MVP.

5. **Confirmed-Only Editable Project Brief**
   - Generate a structured brief using verified, confirmed requirements.
   - Clearly identify unresolved decisions using '[To be confirmed]'.
   - Never silently convert assumptions into confirmed requirements.
   - Allow users to edit the generated brief.

6. **Actionable Deliverables Checklist**
   - Generate checklist items from confirmed requirements.
   - Avoid presenting unconfirmed assumptions as committed deliverables.
   - Allow users to review and edit checklist items.

7. **Human Review and Approval**
   - Users must be able to review, edit, and reclassify generated results where supported.
   - AI suggestions must never automatically become approved client commitments.
   - Users must control the final output.

8. **Copy and Export**
   - Allow users to copy clarification questions.
   - Allow users to copy the approved project brief and deliverables checklist.
   - Support useful plain-text or Markdown formatting.

#### Round 2 Completion Criteria

The application is not complete merely because its landing page, dashboard, or input form works.

The complete workflow must function:

Client Message → AI Analysis → Three-State Classification → Evidence Verification → Clarification Questions → Editable Brief → Deliverables Checklist → Copy/Export.

The application must handle invalid inputs, malformed AI responses, unsupported evidence, and API failures gracefully.

### 12.2 Round 3 — Planned Enhancements (Not Round 2 MVP Commitments)

Round 3 focuses on improving intelligence, reliability, and product refinement.

These features are planned enhancements. Do not claim that they are implemented until the functionality has actually been developed and tested.

#### Enhancement 1 — Evidence Intelligence and Conflict Detection

- Identify contradictory requirements in the same client request.
- Support multiple evidence passages for a single requirement.
- Flag conflicting statements for clarification.
- Example: A client mentions both 'Free shipping' and '₹50 delivery charge'. BriefReady should detect the contradiction and flag it.

#### Enhancement 2 — Impact-Based Clarification Question Prioritization

- Evaluate clarification questions according to their potential effects on project scope, cost, timeline, and technical decisions.
- Prioritize questions using High, Medium, and Low impact levels.
- Explain why each question needs clarification.
- Explain the potential risks of leaving important decisions unresolved.
- Present high-impact questions before medium- and low-impact questions.
- Example: An undecided payment provider may have High impact because it affects payment integration, while a button colour preference may have Low impact.

#### Enhancement 3 — Interactive Refinement and Reclassification

- Allow developers to update and reclassify requirements after receiving new client clarifications.
- Track changes and their sources.
- Synchronize the project brief, clarification questions, and deliverables checklist after updates.
- Support custom checklist tasks.
- Support Markdown and plain-text exports.

### 12.3 Explicit Scope Boundaries

Unless explicitly approved as a roadmap change, do not introduce the following into the hackathon MVP:

- User authentication and multi-tenant accounts.
- Persistent project history or PostgreSQL storage.
- Direct WhatsApp Business API, Gmail OAuth, or Slack integrations.
- Automated client communication.
- Automated financial quotations.
- Legal contract generation.
- Gantt charts.
- Advanced impact-based clarification question prioritization.
- Unnecessary microservices or infrastructure.

The MVP is intentionally stateless and focused on reliable analysis, evidence verification, human review, and useful exports.

### 12.4 Implementation Status and Truthfulness Rules

- Distinguish clearly between proposed, in-progress, implemented, and tested functionality.
- Never describe a Round 3 enhancement as an existing Round 2 feature unless it has actually been implemented.
- Never claim deployment, integration, or test success without verification.
- When a feature is incomplete, report what is missing.
- When requirements are ambiguous, identify the ambiguity instead of inventing a decision.
- Preserve the original Round 1 product direction unless a deliberate, documented change is made.
- Do not silently expand the MVP scope.
- Follow this roadmap when planning, implementing, testing, and reviewing the application.
