# Workflow permissions

Who may do what in the Carbon Intelligence weekly workflow. Recorded 2026-12-22.

## Roles
- **Owner**: approves topic selection, approves the review package, gives the explicit publish go-ahead, approves any public release of workflow documents, and approves scorecard publication.
- **Assistant (automation)**: screens and scores topics, drafts posts, runs independent figure verification, prepares image text lists and prompts, records engagement (likes/comments/views) one week after publishing, and maintains this repository's docs, tests and CI.
- **Independent verifier**: receives only the source text, the draft post and the image text list; marks each claim SUPPORTED / PARTLY SUPPORTED / UNSUPPORTED; proposes minimal fixes; does not edit files.

## Hard rules
1. Nothing is published without the owner's explicit go-ahead on the exact version reviewed. Any change after approval needs re-approval.
2. Every number in a post or image must trace to a sentence or table in the original source.
3. Publishing happens in a session the owner starts; scheduled runs only prepare and remind.
4. No employer-internal information, no investment advice, no naming of clients, no third-party logos implying endorsement.
5. Drafts are scored against the benchmark standard (Theme 25 / Text 30 / Visuals 15 / Credibility 20 / Timing 10); below threshold (75, later 80; no dimension under 60% of max) the weakest dimension is strengthened and re-scored before publishing.
6. Repository changes go to the cloud main branch first; local copies are backup only. Validation (tests + CI) must pass before a change is treated as published.
7. Public documents are redacted: no personal accounts, internal identifiers, unpublished topics or client information.

## Access boundaries
- Source material: free, readable originals preferred; paywalled items are marked and capped in topic scoring.
- Engagement data is recorded from the public post page only; unavailable metrics are recorded as not obtained, never estimated.
