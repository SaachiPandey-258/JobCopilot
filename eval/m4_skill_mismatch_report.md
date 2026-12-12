# M4 Skill Mismatch Report

Source: owner labels in `m4_postings_labelled_live.csv` and each row's recorded `full_text_file`. No live HTTP or LLM calls are made.

The training split is rows 001–013; the held-out split is rows 014–026. A naming mismatch is a label/prediction pair canonicalized to the same skill. A vocabulary gap is a labeled skill absent from the current vocabulary; a genuine miss is a labeled vocabulary skill not extracted; a false positive is an extracted skill not represented by the row's labels.

## Split metrics

| Split | Previously reported baseline F1 | Corrected after-pass F1 | Evaluated rows | TP / FP / FN |
|---|---:|---:|---:|---:|
| train_001_013 | 53.1% | 64.6% | 13 | 41 / 32 / 13 |
| held_out_014_026 | 61.9% | 61.4% | 12 | 35 / 27 / 17 |

The historical pre-pass held-out baseline was also contaminated; only the after-pass held-out metric below is recomputed with duplicates excluded.

**Split caveat:** Posting bodies are normalized and grouped by exact body hash after removing the metadata header. Duplicate copies are excluded from aggregate metrics; when a group crosses splits, its training row is the representative. No exact duplicate body contributes to both train and held-out metrics.

## Duplicate-body handling

Exact duplicate posting bodies found after removing metadata:

- `004-bc1c17bc-86ac-4f00-a1e3-0eb85aae4fdc, 021-7266784e-530b-4eb5-a61b-b09557f6e98d` — `004-bc1c17bc-86ac-4f00-a1e3-0eb85aae4fdc` is the scored representative; `021-7266784e-530b-4eb5-a61b-b09557f6e98d` excluded from aggregate metrics.

The corrected held-out F1 is 61.4%, versus the previously reported contaminated 64.1% (-2.7%, percentage-point change).
The previously reported pre-pass held-out baseline also included the duplicate; a corrected pre-pass score is not available from the saved aggregate baseline.

The single vocabulary pass added explicit skill names and aliases observed in training rows 001–013; it did not use labels from rows 014–026.


## Mismatch categories

- **false positive:** 59
- **genuine miss:** 6
- **naming:** 15
- **vocabulary gap:** 24

## Per-row findings

### 001-6272366004 — CloudSEK: Customer Threat Advisor - Intern (Offensive)
Split: `train_001_013`
- **naming:** GCP labeled; extracted as Google Cloud Platform
- **naming:** Azure labeled; extracted as Microsoft Azure
- **false positive:** Communication
- **false positive:** Cybersecurity
- **false positive:** Machine Learning
- **false positive:** Product Management
- **false positive:** Technical Writing
- **false positive:** Threat Intelligence

### 002-6272361004 — CloudSEK: Product Specialist - Intern
Split: `train_001_013`
- **false positive:** Communication
- **false positive:** Machine Learning
- **false positive:** Technical Writing

### 003-6115382004 — CloudSEK: Security Consultant Intern
Split: `train_001_013`
- **genuine miss:** Penetration Testing
- **false positive:** Communication
- **false positive:** Machine Learning
- **false positive:** Market Research
- **false positive:** Product Strategy
- **false positive:** Technical Writing
- **false positive:** Vulnerability Assessment

### 004-bc1c17bc-86ac-4f00-a1e3-0eb85aae4fdc — Drivetrain: Engineering Intern – Gen AI for FP&A Platform
Split: `train_001_013`
- **naming:** Data Structures and Algorithms labeled; extracted as Data Structures & Algorithms
- **naming:** LLM labeled; extracted as Large Language Models
- **false positive:** Communication
- **false positive:** Machine Learning

### 005-edb8a8f7-16ac-4177-bf2e-99c36ab47d5f — Drivetrain: Quality Assurance Engineering (QAE) - Intern
Split: `train_001_013`
- **false positive:** KPI Tracking

### 006-213870db-ddfd-4519-9a57-54691d89cca5 — FamPay: People Operations Intern
Split: `train_001_013`
- **false positive:** Next.js

### 007-bbbbbfd2-1855-4991-82d5-84ef57607c24 — FamPay: Security Engineer Intern
Split: `train_001_013`
No skill mismatches.

### 008-8205550003 — Globalization Partners: Software Engineering Intern (6-Month Placement: January – June 2027)
Split: `train_001_013`
- **false positive:** Next.js

### 009-5049076101 — Groww: Content - Intern
Split: `train_001_013`
- **vocabulary gap:** Content Creation
- **vocabulary gap:** Kannada
- **vocabulary gap:** Malayalam
- **vocabulary gap:** Social Media Management
- **vocabulary gap:** Tamil
- **vocabulary gap:** Telugu
- **false positive:** Communication

### 010-8281055 — HackerRank: AI Researcher Intern
Split: `train_001_013`
- **naming:** Statistics labeled; extracted as Statistical Modeling
- **vocabulary gap:** Knowledge Distillation
- **vocabulary gap:** Linear Algebra
- **vocabulary gap:** LoRA
- **vocabulary gap:** PEFT
- **vocabulary gap:** Probability
- **false positive:** A/B Testing
- **false positive:** Agentic AI
- **false positive:** Data Structures & Algorithms
- **false positive:** Hugging Face
- **false positive:** Linear
- **false positive:** Model Evaluation
- **false positive:** Next.js

### 011-bef12ecf-8d42-4c51-89a4-08ece9f3d82f — HighLevel: Customer Support Apprentice
Split: `train_001_013`
- **false positive:** Microservices

### 012-5469564008 — Karya: Research Engineering Intern, AI Evaluations
Split: `train_001_013`
- **naming:** LLM labeled; extracted as Large Language Models
- **naming:** NLP labeled; extracted as Natural Language Processing
- **naming:** Statistics labeled; extracted as Statistical Modeling
- **vocabulary gap:** Probability
- **false positive:** Android

### 013-c07a755d-b087-4737-b853-2d5b8e17800b — Mactores: HR Recruitment (Intern)
Split: `train_001_013`
- **false positive:** AWS
- **false positive:** REST APIs

### 014-e712a6b3-4227-471e-83b2-6d5698197372 — Mactores: Sales Operations (Intern)
Split: `held_out_014_026`
- **false positive:** AWS
- **false positive:** REST APIs

### 015-4699e2bb-8067-46dd-8be7-e8f94e5b476c — Meesho: Trainee - Recruitment Coordinator
Split: `held_out_014_026`
- **vocabulary gap:** Reporting
- **vocabulary gap:** Talent Acquisition
- **false positive:** Communication
- **false positive:** KPI Tracking

### 016-78b7b003-6c37-4e49-a110-5f54d9e9bddf — Sprinto: Finance Intern - Remote
Split: `held_out_014_026`
No skill mismatches.

### 017-856517f8-cc53-4d48-a5aa-137734e61489 — Sprinto: Revenue & Operations Intern
Split: `held_out_014_026`
- **genuine miss:** Data Analysis
- **vocabulary gap:** Revenue Operations
- **false positive:** Operating Systems

### 018-5126892008 — TrueFoundry: Backend Interns
Split: `held_out_014_026`
- **naming:** Apache Spark labeled; extracted as PySpark
- **naming:** REST API labeled; extracted as REST APIs
- **vocabulary gap:** NoSQL
- **vocabulary gap:** Protocol Buffers
- **genuine miss:** SQL
- **vocabulary gap:** Thrift
- **false positive:** AWS
- **false positive:** LangChain
- **false positive:** Large Language Models
- **false positive:** Machine Learning
- **false positive:** RAG

### 019-5127144008 — TrueFoundry: Frontend Intern
Split: `held_out_014_026`
- **naming:** GitHub labeled; extracted as Git
- **naming:** REST API labeled; extracted as REST APIs
- **false positive:** Kubernetes
- **false positive:** Large Language Models
- **false positive:** Machine Learning

### 020-331526ff-cb2d-4b93-a812-ff37ebb7edc2 — Zeta: Intern - People Partner
Split: `held_out_014_026`
- **false positive:** Next.js

### 021-7266784e-530b-4eb5-a61b-b09557f6e98d — Drivetrain: Engineering Intern – Gen AI for FP&A Platform
Split: `held_out_014_026`
Excluded from aggregate metrics as a duplicate of `004-bc1c17bc-86ac-4f00-a1e3-0eb85aae4fdc`.
- **naming:** Data Structures and Algorithms labeled; extracted as Data Structures & Algorithms
- **naming:** LLM labeled; extracted as Large Language Models
- **false positive:** Communication
- **false positive:** Machine Learning

### 022-446d7800-7fc2-4f0a-9a01-53c12c488f5a — Sprinto: Field Sales Intern
Split: `held_out_014_026`
No skill mismatches.

### 023-8731177002 — Workato: Intern, Data Engineering
Split: `held_out_014_026`
- **naming:** ELT labeled; extracted as ETL
- **naming:** LLM labeled; extracted as Large Language Models
- **genuine miss:** Data Modeling
- **vocabulary gap:** DevOps
- **false positive:** Communication
- **false positive:** KPI Tracking
- **false positive:** Next.js

### 024-8971856002 — Workato: Intern, Product Management
Split: `held_out_014_026`
- **vocabulary gap:** AI Agents
- **genuine miss:** Prompt Engineering
- **genuine miss:** Prototyping
- **false positive:** Git
- **false positive:** Large Language Models
- **false positive:** Next.js
- **false positive:** Product Management

### 025-8938828002 — Workato: Intern, Product Management
Split: `held_out_014_026`
- **vocabulary gap:** Automation
- **vocabulary gap:** Copywriting
- **vocabulary gap:** UI/UX Design
- **false positive:** Communication
- **false positive:** Next.js
- **false positive:** Product Management

### 026-8952408002 — Workato: Intern, Product Management
Split: `held_out_014_026`
- **naming:** ELT labeled; extracted as ETL
- **vocabulary gap:** SQL Server
- **false positive:** Communication
- **false positive:** Next.js
- **false positive:** Product Management
