---
description: |
  [TOPIC] Citation claims
  [DETAILS] Every compile registers one Clew citation claim per cited entry; where they are shown and what the states mean.
tags: [scitex-writer-citation-claims]
---

# Citation claims

A citation is its own kind of claim: its source is the cited work. Before
`clew export-tex`, every compile registers one Clew citation claim per key the
document cites (`register_citation_claims.py`; its sources and `00_shared`,
with the file and line of the first citation; bibliographies from
`\bibliography`, then `00_shared/bib_files/*.bib`). Clew records the entry's
file and hash and checks its DOI in the installed offline corpora
(crossref-local / openalex-local). A compile asks no web service; set
`SCITEX_CLEW_CITATION_RESOLVER=auto` to also ask Crossref, PubMed and DataCite.
Verified = resolves and title, first author and year match; suspect = no DOI or
not checkable; failed = does not resolve, differs, or the entry is gone.
Citations are never counted among the claims:

- the "Provenance marks" box adds one line, "K citations, M checked against
  their source" (`\clewCitationSummary`, Clew's wording);
- `<pdf>-anchors.json` has `citations[<bib key>]` (`page`, `bbox`,
  `occurrences`), from hyperref's `cite.<key>` links in the PDF;
- the Live Paper bundle's `claims.json` lists them under `citations`, and the
  reader shows a Citations tab with its own verified/total.
