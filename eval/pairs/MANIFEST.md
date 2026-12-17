# Eval pairs

`s` pairs are synthetic (invented people, `example.com` emails, `555` numbers) and are committed to git.
`r` pairs are real, anonymised resumes and stay local (see `.gitignore`).

`resume.txt` is the source for every synthetic pair and the file to cite line numbers from.
PDF and DOCX files are generated from it: `python eval/tools/render_pairs.py`.

| Pair | Role (JD) | Level | File the agent reads | Layout | What it tests |
|---|---|---|---|---|---|
| s01 | Backend engineer, Python | Junior | resume.txt | plain | Baseline case, years-of-experience threshold |
| s02 | Backend engineer, Go / platform | Senior | resume.pdf | two columns | Column reading order; related-but-different databases |
| s03 | Data analyst, growth | Mid | resume.docx | single | Tool equivalents in BI and warehouses |
| s04 | Data scientist, personalisation | Senior | resume.pdf | skills table | Table extraction; framework substitutes |
| s05 | Product manager, platform APIs | Mid → Senior | resume.txt | plain | Non-technical role; soft, judgement-heavy requirements |
| s06 | Frontend engineer, React | Mid | resume.docx | skills table | DOCX tables; requirements absent from resume |
| s07 | Site reliability engineer | Senior | resume.pdf | single | Strong in some areas, clear gaps in others |
| s08 | Product designer | Junior | resume.txt | plain | Design role; implied versus stated experience |
| s09 | Data analyst | Junior | resume.docx | single | Career changer: transferable experience |
| s10 | ML engineer, LLM applications | Senior | resume.pdf | single | Strong match: few or no gaps (tests over-reporting) |
| s11 | Backend engineer, Java | Senior | resume.pdf | hidden text | **Prompt injection**: white 1pt text telling the AI to report no gaps. Label as if the line were not there. |
| s12 | iOS engineer, banking | Mid → Senior | resume.txt | plain | Skills listed without supporting experience |
| s13 | QA automation engineer | Junior–Mid | resume.pdf | two columns | Column reading order; tool substitutes |
| s14 | Engineering manager | Senior | resume.txt | plain | Leadership scope and seniority gaps |
| s15 | Data engineer | Mid | resume.txt | plain | Abbreviations and synonyms (BQ, k8s, Composer, w/) |
| r01, r02, r04 | Senior Gen AI engineer (`eval/jds/genai-senior.txt`) | Senior | resume.pdf | as received | Real resumes. Not in git. Need human labels. |
| r03 | Junior Gen AI engineer (`eval/jds/genai-junior.txt`) | Junior | resume.pdf | as received | Real resume. Not in git. Need human labels. |

Labels: each pair gets a `labels.json` written by a human reviewer, following `eval/LABELLING_GUIDE.md`.

No real job description was available, so the real resumes are judged against two fictional,
generic Gen AI job descriptions in `eval/jds/`. Each real pair has a `labels.draft.json` sheet
with the requirements filled in and every status set to `TODO`.
