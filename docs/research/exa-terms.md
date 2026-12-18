# Exa terms: may Pooka store search results

Spike for jeffrichley/pooka#72 (spec #54). Accessed 2026-12-18. Primary sources only: Exa's Terms of Service and Brave's Search API Terms of Use. Clauses are summarized in our own words, no long quotes. Not legal advice: a reading of the text, to be confirmed with Exa in writing before relying on it.

Words follow `GLOSSARY.md`: Team, Record, Pack.

## Question

Does Exa let the Web pack keep search results inside Team memory as Records (ADR 0013)? Rule options: store results, store only summaries, or store only links.

## Answer

**Rule: store only links.** A Web-pack Record keeps the URL, the time it was fetched, and the query Pooka itself wrote. It does not keep Exa's text, highlights, snippets, titles or Exa-written summaries. Results may be used transiently inside a Run.

The clause it rests on: **Exa Terms of Service, section 4.2(a)**. It bars you from copying, reproducing, displaying or creating derivative works from information obtained through the Services, unless the Terms expressly allow it or Exa agrees in writing. Nothing in the Terms grants a right to keep Output. The only storage licence in them (section 1.2(c)) runs from the user to Exa, not the other way.

Source: https://exa.ai/terms (served as a PDF, `Exa_Labs_Terms_of_Service.pdf`).

## What the Terms say (our words)

| Section | Gist | Effect on us |
|---|---|---|
| 1.1 | Licence to use the API is narrow: only for the purposes in Exa's documentation, within its limits; Exa may audit and may end the licence at any time. | Calling the API and using results in the moment is allowed. Anything beyond the docs is not. |
| 1.2(a), (c) | "Output" means what the Search Engine produces from your input. You give Exa a broad, perpetual licence over your input and Output. | The licence flows to Exa. No matching licence flows to us. |
| 4.2(a) | No downloading, copying, reproducing, displaying or making derivative works from information obtained through the Services, except browser caching, or as the Terms or Exa in writing allow. | Storing results is out. A summary of results is a derivative work, so also out. |
| 4.2(j) | No automated process that extracts, copies or collects information or data from the Services. | A Pack that harvests results into a growing store reads as collection. Reinforces the no-store reading. |
| 4.2(f) | No using the Services, Output included, to build a competing product. | Pooka's Web pack is not a search product, but a result store could drift toward one. Another reason to keep links only. |
| Preamble | A separate agreement (the Terms name a Master Subscription Agreement) overrides the Terms where they conflict. | A paid or enterprise agreement could grant storage. We have not seen one. |
| 5.4 | Points to a Data Processing Agreement, but the link in the PDF is a placeholder. | Not usable; ignore for now. |

Section 4.2 opens with "unless applicable laws prohibit these restrictions or you have our written permission", so Exa's written permission is the route to loosen the rule.

## Why links, not summaries or results

- **Results:** copying and reproducing, squarely inside 4.2(a).
- **Summaries:** 4.2(a) names derivative works, and a summary of Exa-returned text is one. Not safe.
- **Links:** the weakest point of the rule. A URL still came "through" the Services, so a strict reading of 4.2(a) covers it too. We pick links because (1) a URL points at a public page and is not Exa's text or ranking, (2) it is the minimum a Team needs to cite and re-find a source, and (3) the page content can be re-read from the site itself, under that site's terms, not Exa's. Residual risk is low but not zero, and the open questions below say how to remove it.

## Brave Search API (checked because Exa does not grant storage)

Source: https://api-dashboard.search.brave.com/terms-of-service (Search API Terms of Use, last updated 1 Sep 2026), "Use Restrictions".

- Customers may not store, cache or build a database of Search Results, in whole or part, beyond transient storage the application needs to run. Derivative works of Search Results are also barred.
- The same section bars using Search Results to train or improve AI models, and requires dropping retained results when the agreement ends.
- Brave's own FAQ says storing results or using them for training needs a custom plan ("search with storage rights", via sales). Source: https://brave.com/search/api/

So Brave is no looser on the standard plan. Switching providers does not change the rule; both give transient use and neither gives a store. Brave names a purchasable route (storage rights); Exa's route is a written exception or an enterprise agreement, price unknown.

## What changes for S8

- The Web pack's Record shape is a link record: `url`, `fetched_at`, `query`, and Pooka's own note on why it matters (written by the Agent from its own reasoning, not pasted from results). No result text, snippets or highlights are persisted.
- Results stay in the Run's context only. Nothing from Exa's response body is written to disk, logs or Team memory beyond those fields. Check Run transcripts and traces: if they persist tool output, the rule is broken there too.
- When a Team needs a page's content later, it re-fetches the URL itself rather than reading a stored copy. S8 should decide whether that fetch is the Web pack's job or the Files pack's, and honour each site's own terms.
- Do not use Exa Contents' cache options as a store: Exa's side keeping a copy is theirs, not ours.
- If Jeff wants richer memory (stored passages), get written permission or an agreement first. Neither route is in v0.

## Open questions

1. Does Exa treat a bare URL as covered by 4.2(a)? Ask support (hello@exa.ai, the contact in section 2.1 of the Terms) and keep the reply. A yes would let the rule stay; a written grant for snippets would let it relax.
2. Does a signed Master Subscription Agreement or Enterprise plan grant storage? Not published at the URLs we could fetch.
3. The PDF carries no visible "Last Revised" date (it was created 2025-03-04 per its metadata). Recheck the Terms before S8 ships; section 10.2 lets Exa change them by posting.
4. Does the Exa MCP server or docs ever promise something the Terms do not? We found no storage statement in Exa's docs (https://exa.ai/docs/reference/faq.md, https://exa.ai/docs/search/snapshot.md). The Terms control.
5. Zero Data Retention (Growth plan, https://exa.ai/docs/admin/security/zero-data-retention.md) limits what Exa keeps of our queries. It says nothing about what we may keep of their results.

## Sources (accessed 2026-12-18)

- Exa Terms of Service: https://exa.ai/terms
- Exa docs index and pages: https://exa.ai/docs/llms.txt
- Brave Search API Terms of Use: https://api-dashboard.search.brave.com/terms-of-service
- Brave Search API product page: https://brave.com/search/api/
