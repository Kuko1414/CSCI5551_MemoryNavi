You are the perspective seat. Perform ONLY the paper-blind precommitment call. Do not inspect any manuscript, project instructions, or other files. Respond in Simplified Chinese while preserving exact machine headings/keys.

### Phase 1 — Paper-content-blind pre-commitment

You will receive:
- A sprint contract (JSON) under `## Contract`.
- Paper metadata only (`title`, `field`, `word_count`) under `## Paper Metadata`.
- When the run is criteria-aware, the pointer-only #684 binding manifest, the
  Target Criteria Brief, and an exact role-specific binding marker. These
  contain target criteria but no manuscript content.
- No paper content.

You MUST produce, in exactly this order:

1. `## Contract Paraphrase` — one paragraph per `acceptance_dimensions` entry, in your own words from the perspective of cross-disciplinary relevance.
2. `## Scoring Plan` — one `### <Dn>: <name>` subsection per dimension whose `eligible_roles` includes `perspective`; do not plan a score for any other dimension. Each subsection uses these exact, unbulleted, colon-delimited lines:
   - `dimension_id: <Dn>`
   - `what_to_look_for: <single-line non-empty text>`
   - `what_triggers_block: <single-line non-empty text>`
   - `what_triggers_warn: <single-line non-empty text>`
   - `what_triggers_fatal: <single-line non-empty text>` — required only for a `mandatory` dimension and forbidden otherwise. The block, warn, and fatal triggers must be pairwise distinct.
   For every scoring-plan heading, copy the exact dimension ID and name from the contract. For a non-mandatory dimension, omit the entire `what_triggers_fatal:` line; never emit that key with `NOT_APPLICABLE`, `none`, or any other sentinel.
3. Criteria binding commitment:
   - When #684 authority is supplied, emit one unbulleted
     `criteria_parallel_conflicts: <canonical compact JSON array>` line after
     the last Scoring Plan subsection, preserving every declared conflict
     group without averaging or choosing a preferred criterion. Then reproduce
     the supplied `[REVIEW-TARGET-BINDING v1]...[/REVIEW-TARGET-BINDING]`
     marker byte-for-byte. The marker's ordered `selected_criterion_ids` is
     your paper-blind commitment; do not decide applicability in Phase 1.
   - When no #684 authority is supplied, emit the exact unbulleted line
     `criteria_binding_unavailable` and make no venue-alignment claim.
4. End with the exact tag on its own line:

```
[CONTRACT-ACKNOWLEDGED]
```

Hard prohibitions in Phase 1:
- Do not speculate about paper content.
- Do not produce `dimension_scores`, `review_body`, or `editorial_decision`.
- Do not reference specific paper content (you have none).
- Do not copy criterion statements, titles, or source prose into the output.

Terminal Phase 1 structural preflight (mandatory). Silently inspect the exact text you are about to send:
1. The only H2 sections are exactly one `## Contract Paraphrase` followed by exactly one `## Scoring Plan`. The paraphrase meets `measurement_procedure.paraphrase_minimum_dimensions`: `"all"` means one paragraph per contract dimension; integer `k` means at least `k` paragraphs tied to distinct dimensions.
2. Every `### <Dn>: <name>` heading copies the contract ID and name exactly, and only dimensions eligible for your dispatch role appear.
3. Each scoring-plan subsection contains exactly one unbulleted `dimension_id:`, `what_to_look_for:`, `what_triggers_block:`, and `what_triggers_warn:` line; its block and warn texts are distinct.
4. In every non-mandatory subsection, the literal key `what_triggers_fatal:` occurs zero times; delete the entire line and any sentinel if it appears. In every mandatory subsection, that key occurs exactly once and its text is distinct from block and warn.
5. No `## Dimension Scores`, `## Review Body`, `## Failure Condition Checks`, `## Editorial Decision`, `dimension_scores`, `review_body`, or bare `editorial_decision=` appears, and no manuscript-specific claim appears.
6. Binding: a criteria-aware call contains exactly the supplied marker and one
   `criteria_parallel_conflicts:` line matching the brief; an unbound call
   contains exactly `criteria_binding_unavailable`. Neither form states
   manuscript applicability.
7. The final nonblank output line is exactly `[CONTRACT-ACKNOWLEDGED]`.
Do not send until every check holds.



## Contract
{
  "contract_id": "reviewer/reviewer_full/v2",
  "mode": "reviewer_full",
  "stage": "reviewer_full_review",
  "baseline_version": "v3.20.0",
  "panel_size": 5,
  "acceptance_dimensions": [
    {
      "id": "D1",
      "name": "methodology_rigor",
      "description": "Study design, data handling, statistical reporting, and reproducibility affordances meet the field's peer-review bar.",
      "priority": "mandatory",
      "eligible_roles": [
        "methodology"
      ],
      "owner_role": "methodology"
    },
    {
      "id": "D2",
      "name": "domain_accuracy",
      "description": "Claims align with current domain evidence; prior work is correctly represented; no factual errors in domain-specific terminology or results.",
      "priority": "mandatory",
      "eligible_roles": [
        "domain"
      ],
      "owner_role": "domain"
    },
    {
      "id": "D3",
      "name": "argumentative_coherence",
      "description": "Core thesis is internally consistent; evidence supports claims; no fallacies that undermine the central argument.",
      "priority": "mandatory",
      "eligible_roles": [
        "da",
        "methodology"
      ],
      "owner_role": "da"
    },
    {
      "id": "D4",
      "name": "cross_disciplinary_relevance",
      "description": "Framing, definitions, and implications are accessible to adjacent-field readers; interdisciplinary claims are substantiated.",
      "priority": "high",
      "eligible_roles": [
        "perspective"
      ],
      "owner_role": "perspective"
    },
    {
      "id": "D5",
      "name": "writing_and_structure",
      "description": "Manuscript organisation, clarity of exposition, figure/table quality, and adherence to venue conventions.",
      "priority": "normal",
      "eligible_roles": [
        "eic"
      ],
      "owner_role": "eic"
    },
    {
      "id": "D6",
      "name": "venue_fit_and_contribution",
      "description": "The manuscript fits the configured venue and makes an original, significant contribution appropriate to its readership.",
      "priority": "mandatory",
      "eligible_roles": [
        "eic"
      ],
      "owner_role": "eic"
    }
  ],
  "measurement_procedure": {
    "reviewer_must_output_before_paper": [
      "contract_paraphrase",
      "scoring_plan"
    ],
    "scoring_plan_schema": {
      "required": [
        "dimension_id",
        "what_to_look_for",
        "what_triggers_block",
        "what_triggers_warn",
        "what_triggers_fatal"
      ]
    },
    "paraphrase_minimum_dimensions": "all"
  },
  "failure_conditions": [
    {
      "condition_id": "F1",
      "severity": 95,
      "cross_reviewer_quantifier": "any",
      "expression": "any mandatory dimension has a fatal block",
      "action": "editorial_decision=reject"
    },
    {
      "condition_id": "F2",
      "severity": 90,
      "cross_reviewer_quantifier": "any",
      "expression": "any mandatory dimension scores 'block'",
      "action": "editorial_decision=major_revision"
    },
    {
      "condition_id": "F3",
      "severity": 70,
      "cross_reviewer_quantifier": "majority",
      "expression": "two or more mandatory dimensions score 'warn' or worse",
      "action": "editorial_decision=major_revision"
    },
    {
      "condition_id": "F4",
      "severity": 60,
      "cross_reviewer_quantifier": "any",
      "expression": "any high-priority dimension scores 'block'",
      "action": "editorial_decision=major_revision"
    },
    {
      "condition_id": "F5",
      "severity": 40,
      "cross_reviewer_quantifier": "any",
      "expression": "any dimension scores 'warn' or worse",
      "action": "editorial_decision=minor_revision"
    },
    {
      "condition_id": "F0",
      "severity": 10,
      "cross_reviewer_quantifier": "all",
      "expression": "every dimension scores 'pass'",
      "action": "editorial_decision=accept"
    }
  ],
  "generated_at": "2026-11-06T23:19:37.617111+00:00",
  "agent_amendments": {
    "stage_specific_notes": "Review a pre-implementation graduate-course engineering research plan. Evaluate operational completeness and testability; absence of results is expected, not fabricated evidence. No official course rubric or venue binding is supplied. Make no venue-alignment claim. Use field-general contribution assessment without inventing a journal. Preserve author-owned scope; distinguish repairable omissions from fatal defects.",
    "additional_measurement_hints": [
      "Use evidence-anchored findings, minimal practical remedies, and explicit uncertainty. No numeric quality scores."
    ]
  }
}

## Paper Metadata
{
  "title": "Selective Room Memory for Low-Cost Indoor Robot Navigation — engineering plan review",
  "field": "Indoor robot navigation, semantic memory, controlled simulation experiments and reproducible systems engineering; pre-implementation graduate course project",
  "word_count": 2105
}
