## Clinical Trial Representation Observatory

## Project goal

A reproducible, LLM-assisted pipeline that quantifies population representativeness gaps in HIV clinical trials — measuring who trials actually enroll against who the disease affects in the real world. _The first stage focuses on HIV clinical trials._

Question like "To what extent do clinical-trial participants represent the relevant real-world patient or at-risk population, and which groups are systematically underrepresented?" can be answered

## Initial scope

1. Focus on HIV prevention trials.

2. MVP demographic dimension: Sex/gender, starting with female representation

3. Planned extensions:
   - Age
   - Race and ethnicity, where categories can be validly harmonized
   - Additional disease areas, such as Alzheimer’s disease

## Product format

Dashboard-first research analytics application with a supporting RAG assistant.

- _Dashboard_: Show trial demographic composition; calculate and display participation-to-prevalence ratios; show representation gaps and trends; compare results by year, trial type, intervention, network and geography; display data completeness; allow users to inspect individual trial calculations

- _RAG assistant_: Explain trial population, eligibility, intervention and outcome context; answer questions about trials and precomputed representation results; retrieve supporting evidence and cite sources

## Data sources

Use AACT as the primary structured source. AACT contains relational tables derived from ClinicalTrials.gov and is suitable for cross-trial statistical analysis.

Use the ClinicalTrials.gov API for: Recently updated studies, Individual trial details, Long-text sections used by the RAG system, Reference population, Initially use appropriate CDC HIV surveillance data.

### HIV Clinical Trails Categories

- HIV Prevention
- HIV Treatment
- Cure/remission
- Observational/diagnostic/natural-history

### Phase I Criteria

#### Candidate Discovery

A study is considered a candidate when:

- HIV is listed as a registered condition or related MeSH term.
- The study type is `INTERVENTIONAL`.
- The registered primary purpose is `PREVENTION`.
  Network membership, such as HVTN or HPTN, is recorded as metadata but is not required for inclusion.

#### Inclusion Criteria

A candidate study is included when:

- It evaluates an intervention intended to prevent HIV acquisition or transmission.
- At least one participant was enrolled.
- The study has posted results.
- Baseline sex/gender participant data are available or extractable.
  Prevention interventions may include PrEP, vaccines, broadly neutralizing antibodies, behavioral interventions, and other biomedical or structural prevention strategies.

#### Exclusion Criteria

A study is excluded when:

- It is not an interventional study.
- It is not related to HIV prevention.
- Its primary objective is treatment, diagnosis, or cure/remission without a prevention objective.
- No participants were enrolled.
  Studies with missing results or unavailable sex/gender data remain in the cohort but are marked as `not_ppr_eligible` rather than excluded.

#### Cohort Status

Studies are tracked using separate statuses:

- `candidate`: potentially relevant HIV prevention study.
- `included`: confirmed HIV prevention trial.
- `ppr_eligible`: included trial with sufficient demographic data for PPR calculation.
- `excluded`: does not meet the inclusion criteria.
- `needs_review`: available information is incomplete or ambiguous.

## Main metric

_PPR = trial proportion of group (g) / reference-population proportion of group (g)_

## Deliver:

- AACT data extraction pipeline
- Curated HIV prevention trial cohort
- Sex/gender participant extraction
- One defensible CDC reference dataset
- Deterministic PPR calculation
- Basic dashboard with:
  - PPR distribution
  - trial ranking
  - trend or category comparison
  - trial detail view
- Basic RAG pipeline using trial descriptions, eligibility and outcomes
- Simple chatbot for questions such as:
  - Which trials have the lowest female representation?
  - What populations did these trials recruit?
  - How was this PPR calculated?
  - Approximately 20–30 evaluation questions
