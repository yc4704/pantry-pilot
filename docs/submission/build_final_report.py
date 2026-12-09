"""Build the English course report from versioned project evidence; no model calls."""
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

OUT = Path(__file__).resolve().parent
doc = Document()
section = doc.sections[0]
section.page_width, section.page_height = Inches(8.5), Inches(11)
section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(1)
for name in ('Normal', 'Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Caption', 'Header', 'Footer'):
    style = doc.styles[name]
    style.font.name = 'Times New Roman'
    style.font.color.rgb = RGBColor(0, 0, 0)
    style.font.size = Pt(12)
    style.paragraph_format.space_after = Pt(6)
    style.paragraph_format.line_spacing = 1.1
    for theme in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
        style.element.get_or_add_rPr().get_or_add_rFonts().attrib.pop(qn('w:' + theme), None)
doc.styles['Title'].font.size = Pt(19)
doc.styles['Heading 1'].font.size = Pt(15)
doc.styles['Heading 2'].font.size = Pt(12)
for name in ('Heading 1', 'Heading 2'):
    doc.styles[name].paragraph_format.space_before = Pt(12)
    doc.styles[name].paragraph_format.keep_with_next = True
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'), 'nil')
footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
footer.add_run('PantryPilot   ')
field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)
doc.core_properties.title = 'PantryPilot: Verified Meal Planning with Generative AI'
doc.core_properties.subject = 'APAN PS5560 final project report'
doc.core_properties.author = 'PantryPilot project team'
doc.core_properties.keywords = 'meal planning, constrained search, generative AI, evaluation'

def p(text, style=None):
    return doc.add_paragraph(text, style)

def h(text):
    doc.add_heading(text, 1)

def page(title):
    heading = doc.add_heading(title, 1)
    heading.paragraph_format.page_break_before = True

def table(headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.autofit = False
    for cell, text, width in zip(t.rows[0].cells, headers, widths):
        cell.text = text; cell.width = Inches(width)
    repeat = OxmlElement('w:tblHeader'); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for values in rows:
        cells = t.add_row().cells
        for cell, text, width in zip(cells, values, widths):
            cell.text = str(text); cell.width = Inches(width)
    for i, row in enumerate(t.rows):
        pr = row._tr.get_or_add_trPr()
        cant = OxmlElement('w:cantSplit'); pr.append(cant)
        for cell in row.cells:
            tcpr = cell._tc.get_or_add_tcPr()
            borders = OxmlElement('w:tcBorders')
            for edge in ('top', 'left', 'bottom', 'right'):
                el = OxmlElement('w:' + edge); el.set(qn('w:val'), 'single'); el.set(qn('w:sz'), '4'); el.set(qn('w:color'), 'D9D9D9'); borders.append(el)
            tcpr.append(borders)
            if i == 0:
                sh = OxmlElement('w:shd'); sh.set(qn('w:fill'), 'EEEEEE'); tcpr.append(sh)
            for para in cell.paragraphs:
                para.paragraph_format.space_after = Pt(5)
                para.paragraph_format.space_before = Pt(3)
                para.paragraph_format.line_spacing = 1.0
                for run in para.runs:
                    run.font.size = Pt(10.5); run.bold = i == 0
    return t

p('PantryPilot', 'Title')
p('Verified Meal Planning with Generative AI', 'Subtitle')
p('APAN PS5560 — Applied Generative AI\nYirui Chen (yc4704) and Xinyue Fan (xf2301)\nFinal project report draft for team review\nDecember 8, 2026')
h('Abstract')
p('PantryPilot helps students turn nutrition targets, cooking constraints and available ingredients into a weekly meal plan and grocery list. Its main contribution is a separation of responsibilities: deterministic code constructs and checks plans, while a language model interprets requests and selects among verified options. The default weekly workflow does not ask the model to invent twenty-one meals and their quantities. It searches a reviewed catalog first, then permits the model to choose a schedule; a verified schedule remains available when model selection fails.')
p('The current catalog contains 64 recipe records, including 49 standalone planning options, and 186 ingredient records. A separate archive retains 612 recipe candidates that are not automatically eligible for planning. In a small, earlier development pilot, both Flash and FlashX returned qualified plans in all six planning trials per model, but actual model selection succeeded in zero Flash trials and five FlashX trials. This difference matters: system completion was supported by fallback behavior, not uniformly reliable inference. Later regression and hosted checks verified inventory editing, explicit meal-replacement approval and weekly-plan persistence. A later 12-source photo pilot exposed mixed-scene errors and continued rate limits. Six additional nutrition comparisons returned valid estimates, but only four calorie ranges contained their references. Independent meal acceptability and broader accuracy remain unverified. [10] [1–5]')
h('1. Problem and project scope')
p('A student planning meals must reconcile several practical constraints at once: daily calories and protein, training and rest days, preparation time, dietary exclusions, pantry quantities and a grocery budget. A fluent text answer alone does not ensure that ingredient quantities, nutritional totals and purchases agree. PantryPilot makes these relationships inspectable and requires the user to confirm changes before a plan or food log is saved.')
p('The delivered prototype includes a mobile interface, a desktop interface, a FastAPI service and SQLite state. It supports planning, meal swaps, training check-ins, food logs and undo, pantry editing, photo-assisted ingredient entry, custom dishes and off-plan food estimates. It is an application of pretrained models, not a newly trained language or vision model. Budget and waste reduction are design goals; this project has not measured actual financial savings or food waste avoided.')

page('2. Data: discovery is separate from planning admission')
p('Data volume was not a sufficient criterion for selecting a recipe source. Grocery arithmetic requires food identity, quantity, unit, recipe yield and preparation state to align. The initial Food.com audit found quantity/unit and alignment problems, so those records were not used for production calculations. Instead, the project combined reviewed MedlinePlus recipes, selected HowToCook variants and explicitly authored combinations supported by archived USDA nutrient references. [1]')
table(['Layer', 'Current contents', 'Role'], [
 ('Candidate archive', '612 candidates from 613 imported documents; one template quarantined', 'Discovery and review only; not an automatic planning pool.'),
 ('Production catalog', '64 records; 49 standalone options', 'Reviewed recipes and combinations with explicit eligibility and portion policies.'),
 ('Ingredient catalog', '186 records', 'Stable identities, units, preparation states, allergen annotations and scenario prices.'),
 ('User state', 'Profiles, pantry, plans, dishes and logs', 'Mutable SQLite records, kept separate from the reviewed source catalog.')], [1.2,2.05,3.25])
p('The imported source documents comprise 238 MedlinePlus pages and 375 HowToCook Markdown files. The latter collection includes multiple cuisines; it is not a set of 374 independently verified Chinese meals. Source snapshots, URLs, hashes and review decisions preserve provenance. Original Chinese content is retained for traceability, while an English display layer supplies interface names without changing numeric values. [1]')
p('A recipe admitted to computed planning needs a stable identifier, source or derivation record, quantified ingredients in compatible units, positive source yield, usable nutrient values, preparation time, dietary metadata and an allowed portion range. Missing quantities are not guessed. Side dishes and reference records can remain in the catalog while being excluded from standalone meal slots. Eight recent plant-based plates are authored combinations using weighed ingredients and archived USDA data; they have not been kitchen-tested. [1]')
p('Two forms of nutrition evidence coexist. Published recipes use their stated per-serving labels. Authored combinations use documented ingredient-level nutrient arithmetic with matching raw or cooked food identities. These are estimates, not laboratory measurements. A source serving may be a slice or cup rather than a full meal, so the planner also applies meal-specific portion policies.')
p('Prices are classroom scenarios or user quotes. Grocery costs subtract compatible pantry stock and exclude package rounding, tax, delivery and cooking energy. They test budget consistency, not supermarket price accuracy. No generic cup-to-gram or dry-to-cooked conversion is assumed. [1]')

page('3. Workflow and the role of generative AI')
p('The default weekly workflow is a bounded orchestration implemented in Python. It does not require LangGraph or a vector database. Catalog filtering and structured search provide the retrieval mechanism; the project does not claim embedding-based retrieval or fine-tuning. The language model contributes natural-language interaction and preference-based selection within explicit boundaries. [2]')
table(['Step', 'Responsibility', 'Failure behavior'], [
 ('Confirm inputs', 'Store user-confirmed targets, constraints and pantry quantities.', 'Reject malformed values and outdated versions.'),
 ('Search', 'Construct a week from eligible recipes and reviewed portions.', 'Return an unapproved draft if bounded search finds no valid week.'),
 ('Check', 'Compute nutrition, ingredient need, budget and practical constraints.', 'Do not lower targets to obtain a passing result.'),
 ('Select', 'GLM chooses an index from up to three verified schedules.', 'Invalid output or model failure selects the verified base schedule.'),
 ('Approve', 'Show the proposal and persist only after explicit confirmation.', 'Stale or invalid proposals cannot silently overwrite saved state.')], [1.0,2.8,2.7])
p('Candidate schedules are generated by a bounded search rather than exhaustive global optimization. Alternate schedules currently preserve the base recipe quantities and mainly reorder days. Every alternative is rechecked before it is offered to GLM. The model returns a structured choice index and cannot rewrite recipe identifiers, portions or nutrition targets in this step. A failed bounded search does not prove that no feasible plan exists. [2]')
p('Portion scaling remains transparent: ingredient need equals the source recipe quantity multiplied by planned servings divided by source servings. Meal nutrient totals scale the per-serving label by planned servings. Weekly needs are aggregated before subtracting compatible pantry stock. Current meal-prep defaults allow a recipe or family up to four times per week, at most two consecutive days in one meal slot and different families within a day. These are product defaults rather than clinical dietary recommendations.')
p('The surrounding controls constitute the application harness: strict schemas, catalog identity checks, deterministic arithmetic, bounded model calls, proposal versions, approval gates and error traces. The weekly selection request has a 25-second HTTP timeout and no selection retry. Chat and estimation have separate request paths, so this does not create a 25-second bound on all user interactions. Long chat waits remain a limitation. [2,3]')
p('The hosted text configuration uses glm-4.7-flashx. Vision remains glm-4.6v-flash. The repository defaults to the free text model unless explicitly configured otherwise. Quick actions such as deterministic meal swaps can work without inference. API keys stay on the server and are not distributed to browser clients.')

page('4. Evaluation design and model comparison')
p('Evaluation separates four kinds of evidence: deterministic and mocked regression tests, real model requests, hosted browser checks, and human judgments. Their denominators are not added together. A passing constraint check means the returned menu agrees with the catalog and rules; it does not independently validate recipe nutrition or prove that a person wants to eat that menu.')
p('An earlier search-first pilot at commit f982fa6 tested twelve search-only scenarios and 36 application-level model requests. Planning used two profiles with three repeats per model; chat used four intents with three repeats per model. Model order alternated between repeats. The experiment used local API execution and temporary state, not Render browser latency. It is a development pilot with a small sample, not a held-out benchmark. [3]')
table(['Task and model', 'Task pass', 'Model selection', 'Median seconds'], [
 ('Planning: Flash', '6/6', '0/6', '5.044'),
 ('Planning: FlashX', '6/6', '5/6', '13.129'),
 ('Chat: Flash', '3/12', 'Not applicable', '17.731'),
 ('Chat: FlashX', '11/12', 'Not applicable', '36.486')], [2.5,1.0,1.5,1.5])
p('Planning pass means a qualified menu was returned, including a verified fallback. Chat pass means the expected action was selected without changing approved state in successful calls; it is not a score for conversational helpfulness or full swap completion. Median latency includes failures. Flash often failed quickly, so its lower median does not demonstrate faster useful answers. [3]')
p('Flash planning encountered five provider rejections and one timeout. Execution logs identified the rejections as HTTP 429 with provider code 1305, although the structured planning trace used a broader rejection label. FlashX selected a schedule in five trials and timed out once. In chat, Flash had eight rate-limit failures and one timeout; FlashX had one timeout. These results support the decision to use FlashX for the tested deployment, but they do not establish universal model superiority. Token usage and monetary cost were not captured in this pilot. [3]')
p('Search-only planning produced qualified weeks in eight of twelve scenarios. Four failures included zero budget, a ten-minute limit, a high-target boundary and a milk-free coverage gap. These cases should not be collapsed into a single general-purpose success rate: some intentionally probe unsupported boundaries. The milk-free failure had an identifiable bottleneck—only one eligible breakfast under a four-repeat rule. Later catalog expansion passed fifteen targeted dietary scenarios; this is a later-version result, not a retroactive change to the original pilot. [3,5]')

page('5. Functional results and improvements')
p('The latest regression after the catalog and allergen changes passed 476 Python tests and 50 JavaScript tests. The first full run had two source-metadata failures; these were corrected before the final run. Review also exposed product-form mismatches and an unsupported volume-to-mass assumption, both covered by new regression tests and fixed. These counts measure software behavior, not model predictions. Earlier failures remain recorded. [4,10]')
table(['Check', 'Observed result', 'Interpretation'], [
 ('Local search optimization', '5.470 s to 2.159 s; the same 21 meals', 'About 61% less time in one matched comparison, not a latency distribution.'),
 ('Inventory editing', '95.5 g saved; stale two-tab edit rejected', 'Direct quantity editing and same-item conflict protection were exercised.'),
 ('Hosted dinner replacement', 'Confirmed meal persisted after reload; 2,302 kcal and 159 g for the day', 'Passed unchanged rest-day targets of 2,000–2,600 kcal and at least 100 g protein.'),
 ('Hosted weekly plan', '7/7 days on target; confirmed week remained saved after reload', 'Training targets remained 2,300–2,900 kcal and at least 110 g protein.'),
 ('Hosted generation wait', 'Still waiting at 23.3 s; result visible at 48.0 s', 'Completion lies between observations; 48 s is not a precise API timing.')], [1.55,2.5,2.45])
p('The search optimization preserved the candidate range, ranking, portion rules and search bounds. It delayed expensive feasibility checks until candidates were considered in ranked order. In the retained fixture, 699,554 ranked options required 1,352 feasibility checks and produced the identical twenty-one-meal plan. This supports a targeted efficiency improvement without lowering nutrition requirements. [4]')
p('A separate real-API follow-up tested one English and one Chinese three-turn replacement conversation. Both completed clarification, proposal review, approval and reload with exactly the intended dinner changed. Twelve checkpoints passed, six of which involved model requests. Duplicate approval did not create a second revision. One successful text request still took almost 68 seconds. Dismissing the card was tested as withholding approval; it does not revoke the stored draft permanently. [6]')
p('Later v1 tests passed six named-dish cases after routing corrections. Off-plan estimation produced calorie values in five of six scheduled cases; the remaining request timed out. Five measured cases passed their defined checks, but this must not be reported as six successful answers. English and Chinese prompts about two cookies returned 33.6–42 versus 176–208 kcal, without a matched reference portion. Successful parsing therefore is not evidence of nutrition accuracy. [5]')

page('6. Photo recognition, estimates and remaining uncertainty')
p('Photo-assisted entry proposes ingredient identities, not food weights. The user reviews catalog matches, corrects mistakes and supplies quantities before pantry storage. This confirmation step prevents a raw visual guess from directly changing computed stock. Unmatched foods and ambiguous units require explicit handling rather than invented conversions. [6,7]')
p('Earlier hosted recognition and saving succeeded in one smoke case, while two subsequent banana/tomato requests returned 429/1305 and left stock unchanged. Availability failures provide no recognition-accuracy measurement. [5,6]')
p('A later pilot exercised 12 distinct public photo sources, with nine reason-specific retests. Five clean-background foods ultimately matched their labels and persisted after confirmation. Three returned mixed-scene outputs all missed or misidentified ingredients; three other complex images remained rate-limited. The 21 calls are not 21 independent photos. Labels came from source names and developer visual review, not independent annotators. Controlled low-light and packaging tests remain incomplete. [10]')
p('Nutrition estimation has a similar evidence boundary. User dishes, catalog values, USDA lookup and model estimates have different provenance. The interface can show an estimate as a range, but a range does not guarantee that the true value lies within it. A subsequent six-food comparison against fixed USDA records found calorie-range coverage of 4/6 and mean absolute protein error of 0.518 g per 100 g. This small batch does not validate brand-specific foods or calibrate the displayed ranges. [10] The project does not claim clinically reliable nutrition estimation.')
table(['Uncertainty', 'What the project can currently claim', 'Next evidence needed'], [
 ('Meal practicality', 'Constraint-compliant plans in tested scenarios', 'Independent judgments of portions, combinations and repeat burden.'),
 ('Visual accuracy', 'A working integration with intermittent provider availability', 'Independent labels, controlled low light and occlusion; retain rate-limit failures.'),
 ('Nutrition accuracy', 'Consistent arithmetic on stated catalog or estimate values', 'Broader portion-matched references and package-label checks beyond small pilots.'),
 ('Real-world budget', 'Constraint checks using explicit scenario prices', 'Dated store quotes and package-level purchase totals.')], [1.25,2.65,2.6])
p('Known bilingual food names now contribute deterministic allergen flags even when the model omits them. Unknown foods are not treated as allergen-free. Flags remain screening metadata, not brand-level or cross-contact certification. [10] User-authored dishes can involve editable uncertainty annotations, so their provenance must remain visible. No health outcome or allergy-safety guarantee follows from a passing planner check. The application is a classroom prototype for user-confirmed targets, not a medical nutrition service.')

page('7. Deployment, reproducibility and course delivery')
p('The application branch is feature/v1. Render deployment 04d3486 was observed Live on December 8 at 20:40 ET, followed by authenticated catalog and inventory checks. Raw apple and avocado gram entries were available; 100 g avocado persisted after reload and was then restored to its original zero quantity. The displayed week remained on target for all seven days. This was an inventory smoke test, not a fresh hosted model-quality test. Report-only commits after this deployment do not change the tested application. [10]')
p('Docker uses pinned Python and dependencies, a non-root user and one Uvicorn worker. API schemas are exposed at /docs and /openapi.json. Production data ships with the application; weights and secrets do not. Live GLM and USDA requests require server-side keys. [8]')
table(['Action', 'Reproduction step'], [
 ('Retrieve current version', 'Clone yc4704/pantry-pilot and switch to feature/v1. Record the commit used.'),
 ('Configure', 'Copy .env.example only if .env does not exist. Add private keys locally; choose FlashX explicitly for paid text calls.'),
 ('Start', 'Run docker compose up --build -d app. Open localhost:8000/mobile or localhost:8000/docs.'),
 ('Check software', 'Install requirements-dev.txt; run python -m pytest -q and node --test tests/*.cjs.'),
 ('Review evidence', 'Open the combined evaluation report and its linked, versioned result files. Rebuilding the report does not call a model.')], [1.5,5.0])
p('The hosted service uses a passcode and two shared modes, Demo data and My data. Neither mode is an individual account. Visitors using the same mode can affect the same state. The local Compose configuration uses a named state volume; free hosted ephemeral storage does not provide equivalent durability. Startup can rebuild demonstration content but cannot recover prior user logs. This limits the deployment to supervised demonstration and testing.')
p('At the earlier 286da1b baseline, a fresh, no-cache Docker build completed during submission preparation; that cold-build check was not rerun for the catalog follow-up. Sixteen checks in a new container passed without model credentials, including page/API access, qualified fallback generation, unchanged targets, approval and read-back, inventory editing and stale-write rejection. The twenty-one-meal fallback took 2.803 seconds in this one local container run. A separate host request reached the mapped health endpoint. An earlier native-Python isolated startup timed out and remains recorded; it is not counted as a pass. No external model calls were made. [9]')
p('Course delivery comprises the repository, this report and a five-to-ten-minute presentation with the required slides or recording. The demonstration should connect a confirmed plan, a meal change and inventory effects. AI tools assisted development and documentation; the team did not train GLM.')

page('8. Conclusions and next steps')
p('PantryPilot demonstrates an application-level contribution beyond an unconstrained chat response: recipe admission rules, structured quantities, deterministic planning checks, inventory-aware arithmetic and explicit approval are integrated into one usable workflow. The most consequential design change was moving feasibility search before model selection. This makes a verified weekly plan available even when inference fails, provided that the bounded search finds a valid schedule.')
p('The evidence supports qualified conclusions. The pilot shows a benefit from FlashX availability in that test window, while the fallback explains why system planning success can exceed model-selection success. Later engineering and hosted tests show that inventory changes and approved plans can be read back correctly. A targeted local optimization reduced search time while preserving the meal sequence. None of these results establishes broad nutritional accuracy, visual recognition accuracy or user preference satisfaction.')
p('Further development should prioritize measurement over feature breadth. Independent reviewers should evaluate actual menus, photo evaluation should extend the mixed-scene pilot with independent labels and controlled lighting, and nutrition comparisons should extend to package labels and more portion-matched references. Repeated hosted timings should separate search, model and cold-start delays. Longer-term deployment also requires user isolation and persistent storage. Catalog expansion should respond to observed coverage gaps rather than raw record-count targets.')
page('References and evidence guide')
p('The numbered sources below are repository evidence unless otherwise stated. Their dates and commit identifiers matter: historical failures and later retests are not pooled into one final-version score. Source URLs and original licensing records for third-party recipe data remain in the repository. The supplied course assignment screenshots define the delivery requirements.')
refs = [
 '[1] PantryPilot team. Recipe sources, cleaning and promotion; MVP data card with current-scope notice. data_import/README.md and data/DATA_CARD.md. Source records: MedlinePlus Healthy Recipes; HowToCook snapshot 58c1b9af7900a9489c340bca39ef94a9a62314b1; archived USDA SR Legacy references.',
 '[2] PantryPilot team. Default search-first workflow and constraints. app/search_first.py, app/practical.py, app/core.py, app/quality.py and app/schemas.py. Application evidence baseline: 113dd5e.',
 '[3] PantryPilot team. Development evaluation: search-first planning and GLM. docs/evaluation-current-pilot-20261208.md; artifacts/current-pilot-20261208.json. Pilot code: f982fa6.',
 '[4] PantryPilot team. Planner and inventory verification. docs/planner-inventory-verification-20261208.md; evaluation/v1/release_followup_20261208.json. Application code: 113dd5e. Combined record evidence S55–S57.',
 '[5] PantryPilot team. Consolidated v1 evaluation report, December 8, 2026. docs/evaluation/ (combined HTML report); generator evaluation/v1/build_report.py. Later retests S46, S47 and S54 retain their own commits and denominators.',
 '[6] PantryPilot team. Multi-turn workflow and real-photo follow-up. docs/workflow-and-photo-evaluation-20261208.md; artifacts/workflow-pilot-20261208.json; artifacts/photo-smoke-20261208.json. Code baseline: 898a471.',
 '[7] PantryPilot team. Photo recognition workflow. docs/photo-recognition.md; app/vision.py. These describe the implementation, not an independent accuracy benchmark.',
 '[8] PantryPilot team. Dockerfile, compose.yaml, QUICKSTART.md and docs/deploy-render-v1.md. Current branch: feature/v1.',
 '[9] PantryPilot team. Submission readiness record, December 8, 2026. artifacts/submission-readiness-20261208.json and docs/submission-readiness-20261208.md. Fresh checks are recorded separately from historical evaluations.',
 '[10] PantryPilot team. Catalog, allergen and evaluation follow-up, December 8, 2026. Combined report section 17 (S63-S66); evaluation/v1/catalog_followup_20261208.json; artifacts/photo-expanded-20261208.json and prepared-retest counterpart; artifacts/nutrition-reference-batch-20261208-heldout.json; artifacts/catalog-followup-release-20261208.json. Application changes: 7458925; hosted deployment: 04d3486. USDA references: data/usda_pantry_reference.json and evaluation/v1/nutrition-heldout-reference.json.'
]
for text in refs:
    para = p(text)
    para.paragraph_format.line_spacing = 1.0
    for run in para.runs: run.font.size = Pt(10)

page('Earlier validation: December 8 evening')
p('This earlier batch is retained for comparison; the later catalog follow-up below supersedes its catalog-coverage status. It does not replace historical failures or the independent human study still needed. Local checks used repository baseline 803cfeb; the hosted commit was not rechecked for this batch. Models and nutrition targets were unchanged.')
table(['Check', 'Observed result', 'Interpretation'], [
 ('Real photographs', 'Four new Fruits-360 photos: 4/4 names matched source labels; 2/4 directly mapped to the catalog.', 'Clean 100-by-100 images of apple, avocado, carrot and cauliflower. This is not an independent human benchmark or a mixed-scene evaluation.'),
 ('Recognition to inventory', 'Carrot and cauliflower: 2/2 explicit confirmations persisted after app recreation. All four recognition requests left inventory unchanged.', 'Apple required catalog selection; avocado had no match. Quantities were entered by the test harness, not inferred from pixels.'),
 ('Reference nutrition', 'Six fixed USDA foods in one real FlashX batch: 6/6 parsed; calorie intervals covered 5/6 reference values.', 'Cooked green soybeans: 8.9 versus 12.35 g protein per 100 g, a 3.45 g shortfall. The model also omitted the soy allergen flag.'),
 ('Hosted plan generation', 'Three sequential UI runs ended displaying drafts with 7/7 days on target. Completion was observed by 56.622, 53.353 and 56.186 seconds.', 'These are observation upper bounds, not exact request times. The first was still pending at 38.093 seconds. Model selection versus fallback was not distinguished; regeneration response success was not independently verified.')], [1.25,2.65,2.6])
p('Apple and carrot recognition each encountered an initial 429/1305 response and succeeded after the existing retry. End-to-end local recognition times were 7.372, 2.323, 7.664 and 4.783 seconds respectively. Availability therefore remains intermittent even when the final response succeeds.')
p('Nutrition inputs fixed food identity, cooked state and a 100 g basis. Five protein errors were 0–0.42 g; soybeans were the outlier. Prefer matched database values for known foods, retain estimate labels, and check recognized allergens against deterministic metadata. This pilot covers only six plant foods and cannot establish general nutritional accuracy.')
p('The hosted service showed a cold-start interstitial before these trials; its startup duration was not measured. Training targets remained 2,300–2,900 kcal and at least 110 g protein, and rest targets 2,000–2,600 kcal and at least 100 g. No confirmation was submitted; reload still displayed a draft requiring confirmation. The three repeated schedules are not evidence of menu diversity.')
p('Evidence: combined evaluation section 16, S60–S62; artifacts/photo-followup-20261208.json; artifacts/nutrition-reference-batch-20261208-network-retry.json; artifacts/hosted-latency-followup-20261208.json. The initial sandbox network failure is retained separately. Photo sources and hashes are recorded per image; USDA reference records are retained in data/usda_plant_reference.json.')

page('Latest validation: catalog and allergen follow-up')
p('This follow-up addresses observed catalog and estimation failures without changing the text or vision model or reducing nutrition targets. The production catalog now has 186 ingredients, with 64 recipe records and 49 standalone planning options unchanged. Raw apple and avocado entries have gram-based edible-portion references; bilingual aliases improve matching. Product qualifiers and raw/cooked distinctions are preserved, and millilitres are no longer assumed to equal grams. [10]')
table(['Check', 'Observed result', 'Limit and next step'], [
 ('Real-photo requests', '12 distinct sources; 12 initial calls and 9 targeted retests. Initially: 3 successes, 3 rate limits, 6 format rejections. Retest: 6 successes, 3 rate limits.', 'Six files were two-frame MPO images despite their .jpg names. Retests used documented first-frame JPEG exports, not a deployed MPO-support fix.'),
 ('Recognition and saving', 'Five clean-background foods ultimately matched labels; 5/5 explicit saves persisted. Non-food retest returned no items. All 21 recognition calls left stock unchanged.', 'All 3 returned mixed-scene outputs had label omissions or errors. Quantities were entered explicitly, not inferred. Source/developer labels are not independent human ground truth.'),
 ('Six nutrition references', 'Milk, egg, chicken, peanut, bread and salmon: 6/6 parsed in 25.815 s. Calorie-range coverage 4/6; mean midpoint relative error 2.20%; protein MAE 0.518 g/100 g.', 'Peanut: 570-580 vs 587 kcal; salmon: 208-220 vs 206 kcal. Salmon protein: 20 vs 22.1 g. Peanut also received a tree-nut flag. These are post-rule system outputs.'),
 ('Regression and release', '476 Python and 50 JavaScript checks passed. Render Live 04d3486; new catalog search and avocado save/reload verified. Test stock restored.', 'No fresh hosted vision batch or cold Docker build in this follow-up. Earlier records are retained with their original versions.')], [1.25,2.65,2.6])
p('The evidence supports safer matching and confirmed persistence, not reliable recognition of arbitrary refrigerator scenes. Keep manual correction and confirmation, prioritize catalog values for exact matches, and retain warnings for unknown foods. Independent menu ratings, controlled low-light photos, broader allergen coverage and brand-label nutrition comparisons remain unfinished. The photo batches overlap earlier clean-image controls and must not be pooled as independent accuracy samples. [10]')

doc.save(OUT / 'PantryPilot_Final_Report_Draft.docx')
print(OUT / 'PantryPilot_Final_Report_Draft.docx')
