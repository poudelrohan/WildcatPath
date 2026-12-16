# Data audit

Phase 1 deliverable. Started 2026-12-15 (first pass by Claude, browsing the live site). **Your job:** verify these, fill in the "Still to check" items, and write the question list at the bottom.

## Key findings (read these first)

1. **The catalog is the gold mine, and it's easy to parse.** `catalog.cookman.edu` runs **Acalog** (a common catalog system). Pages are plain server-rendered HTML with no JavaScript needed. Each program page has a semester-by-semester plan ("vertical curriculum") with course codes and credit hours.
2. **⚠️ The catalog asks crawlers to wait 120 seconds between requests** (`crawl-delay: 120` in its robots.txt). That's at most 30 pages an hour. This is the biggest constraint on the scraper design: crawl once slowly, cache everything, and re-crawl rarely. The catalog only changes every 1–2 years.
3. **The main site has a sitemap** (`www.cookman.edu/sitemap.xml`) with 12,261 URLs, but only ~1,800 are real pages. About 7,000 are duplicates under `/_migration/`, plus image files and test pages. **Filter before crawling.**
4. **Requirements depend on the catalog year.** Catalogs go back to 2013–14, and the current one is **2025–2027 Undergraduate**. A student follows the catalog from the year they entered, so the database needs a `catalog_year` on everything.
5. **B-CU already has an official chatbot called "WildcatBot"**, a "Let's Chat" widget on cookman.edu. Our project is different: degree-requirement tracking and a progress journey. But the names are close, so make WildcatPath's "unofficial" label very clear, and be ready to explain how it differs (good interview material).

## robots.txt rules

| Site | Rule | What it means for us |
|---|---|---|
| `www.cookman.edu` | Blocks only `/_training`, `/_qa`, `/_dev` | Fine to crawl politely |
| `catalog.cookman.edu` | Blocks `/portfolio.php`, `/portfolio_nopop.php`, `/ajax/`, `/search_advanced.php`; **crawl-delay 120s** | Slow crawl only. Never hit the blocked paths. |

Consider emailing the Registrar to ask if there's a data export or if they're OK with the project. It's polite, and a "yes" might get you cleaner data.

## Source 1: Academic catalog (catalog.cookman.edu)

### Catalog IDs (`catoid`)

| Catalog | catoid |
|---|---|
| **2025–2027 Undergraduate (current)** | 51 |
| 2025–2027 Graduate | 55 |
| 2024–2025 Undergraduate (archived) | 52 |
| 2022–2024 Undergraduate (archived) | 50 |
| Older years | 1–46 (see the dropdown on the catalog home page) |

### URL patterns

| Page type | URL pattern | Contains |
|---|---|---|
| Catalog home | `index.php?catoid=51` | Navigation to all sections |
| Content page | `content.php?catoid=51&navoid=NNNN` | Policies, admissions, gen ed, college overviews |
| **Program** | `preview_program.php?catoid=51&poid=NNNN` | Description, admission rules, grade rules, semester-by-semester course plan, total credits |
| **Course** | `preview_course_nopop.php?catoid=51&coid=NNNNN` | Code, title, credit hours, description, prerequisites (as text, e.g. "Prerequisite: MAT 134.") |

On program pages, course links carry their course ID inside `onclick="showCourse('51', '58172', ...)"`. That's how to find each course's `coid`.

### Important content pages (2025–2027 Undergraduate)

| Page | URL | Why it matters |
|---|---|---|
| **Academic Programs (list of all programs)** | https://catalog.cookman.edu/content.php?catoid=51&navoid=3481 | Index of every major and minor: the crawl starting point |
| **General Education Curriculum** | https://catalog.cookman.edu/content.php?catoid=51&navoid=3512 | Program plans list gen ed slots like "Reasoning Skill GE 3 Credits"; this page says which courses fill them |
| Degree Offerings | https://catalog.cookman.edu/content.php?catoid=51&navoid=3488 | Degree list by college |
| Course Descriptions | https://catalog.cookman.edu/content.php?catoid=51&navoid=3482 | All courses |
| Academic Programs, Courses, and Policies | https://catalog.cookman.edu/content.php?catoid=51&navoid=3510 | GPA, grading, probation, graduation rules |
| Registration | https://catalog.cookman.edu/content.php?catoid=51&navoid=3517 | Registration policies |
| Admissions and Enrollment Services | https://catalog.cookman.edu/content.php?catoid=51&navoid=3484 | Admission rules |
| Financial Aid Services | https://catalog.cookman.edu/content.php?catoid=51&navoid=3516 | Aid policies |
| Student Account Services | https://catalog.cookman.edu/content.php?catoid=51&navoid=3485 | Billing policies |
| Student Life and Support Services | https://catalog.cookman.edu/content.php?catoid=51&navoid=3486 | Campus services |
| Accreditation | https://catalog.cookman.edu/content.php?catoid=51&navoid=3507 | |
| Our Legacy and History | https://catalog.cookman.edu/content.php?catoid=51&navoid=3483 | General "about B-CU" questions |
| Veterans Administration | https://catalog.cookman.edu/content.php?catoid=51&navoid=3523 | |
| College of Arts and Humanities | https://catalog.cookman.edu/content.php?catoid=51&navoid=3492 | |
| College of Business & Entrepreneurship | https://catalog.cookman.edu/content.php?catoid=51&navoid=3489 | |
| College of Nursing and Health Sciences | https://catalog.cookman.edu/content.php?catoid=51&navoid=3491 | |
| College of Science, Engineering, and Mathematics | https://catalog.cookman.edu/content.php?catoid=51&navoid=3493 | |

### Programs in the 2025–2027 Undergraduate catalog: 88 total

53 majors, 30 minors, 3 certificates (Paralegal, Practical Nursing, Teacher Certification), and 2 Air Force ROTC programs. The full list with links is on the Academic Programs page above. Examples:

| Program | URL |
|---|---|
| Computer Science, B.S. (121 credits) | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5017 |
| Computer Science Minor | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5018 |
| Cybersecurity, B.S. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5288 |
| Applied Artificial Intelligence, B.S. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5284 |
| Computer Information Systems, B.S. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5020 |
| Business Administration, B.S. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=4970 |
| Nursing B.S.N. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=4987 |
| Biology, B.S. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5013 |
| Psychology, B.S. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=4988 |
| Mathematics, B.S. | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5022 |

### What a program page looks like (Computer Science, B.S.)

- Intro paragraph, then **admission rules** ("admitted to upper-division after CS 231 and gen ed")
- **Grade rule:** "C or better in all required courses"
- **Extra requirement:** EN 250 Technical Communication
- **Plan:** Freshman → Senior, two semesters each, listing course code, title, and credit hours, with a semester total
- **Gen ed slots** appear as placeholders ("Faith and Wellness Awareness GE 3 Credits"), not specific courses
- 38 linked courses on the page

**Implication for the schema:** a requirement is either a specific course (CS 333) or a slot (e.g. "Free Elective" or "Historical and Cultural Perspectives GE"), each with credits, year, and semester.

### Catalog scale and crawl time

| Item | Count | At 120s/page |
|---|---|---|
| Program pages (current undergrad) | 88 | ~3 hours |
| Content pages | ~20 | ~40 min |
| Course pages | ~1,000? (to verify) | ~33 hours |

Course pages are the expensive part. Options to compare in Phase 2: (a) crawl them slowly in the background over two days, (b) only fetch courses referenced by the programs you support, or (c) see whether the Course Descriptions list pages show full descriptions for many courses at once.

## Source 2: Main website (www.cookman.edu)

**CMS:** Modern Campus (OmniCMS). Plain HTML, no JavaScript needed for content.

**Sitemap:** https://www.cookman.edu/sitemap.xml
- 12,261 URLs total
- After removing `/_migration/` (7,175 duplicates), `/_migrated-binaries/`, `/uat-testing/`, `_nav.ounav`, `_images`, `_resources`, and image/CSS/JS files: **~1,789 URLs: ~1,309 HTML pages + ~395 PDFs**
- Biggest real sections: `news` (530), `directory` (460), `ie`, `provost`, `events`, college sites (`coah`, `cnhsem`, `cobe`, `conh`), `currentstudents`

### Useful pages for "general questions"

| Topic | URL | Format / notes |
|---|---|---|
| **Tuition & cost of attendance (2026–27)** | https://www.cookman.edu/osas/tuition.html | HTML tables (18 of them) ✅ |
| Payment methods | https://www.cookman.edu/osas/methods-of-payment.html | HTML |
| Financial deadlines | https://www.cookman.edu/osas/financial-requirements-and-deadlines.html | HTML |
| Drop and withdrawal | https://www.cookman.edu/osas/drop-and-withdrawal.html | HTML |
| Refund policy | https://www.cookman.edu/osas/refund-policy.html | HTML |
| Student accounts FAQs | https://www.cookman.edu/osas/faqs.html | HTML |
| Financial aid | https://www.cookman.edu/aid/financial-aid-services.html | HTML |
| Financial aid FAQs | https://www.cookman.edu/aid/faqs.html | HTML |
| FAFSA | https://www.cookman.edu/aid/fafsa-application.html | HTML |
| Scholarships | https://www.cookman.edu/aid/scholarships/index.html | + academic, nursing, Florida grant subpages |
| **Academic calendars** | https://www.cookman.edu/registrar/calendars.html | ⚠️ The calendars themselves are **PDFs**: `official-2025-2026-academic-calendar2.pdf`, `official-2026-2027-academic-calendar.pdf`, `spring-2026-summer-2026.pdf` |
| Registrar FAQ | https://www.cookman.edu/registrar/general-info/registrar-faq.html | HTML |
| Registrar general info | https://www.cookman.edu/registrar/general-info-faqs.html | HTML |
| Transfer credit equivalency | https://www.cookman.edu/registrar/transfer-equivalency-information.html | Useful for transfer students |
| Student forms | https://www.cookman.edu/registrar/general-info/student-forms.html | Links to PDF forms (withdrawal, drop/add, grade forgiveness…) |
| Admissions | https://www.cookman.edu/admissionsaid/index.html | HTML |
| Admission deadlines | https://www.cookman.edu/admissionsaid/admissions/deadlines/admissions-dates-and-deadlines.html | HTML |
| Freshman / transfer / international / GED admission | `/admissionsaid/admissions/classifications/{freshman,transfer,international,ged}.html` | HTML |
| Current students hub | https://www.cookman.edu/currentstudents/index.html | Links to health, housing, career services, accessibility |
| Student handbook | https://www.cookman.edu/studentexperience/_files/studenthandbook.pdf | PDF |
| Academics overview | https://www.cookman.edu/academics/index.html | Links to the 5 colleges |
| Distance & online learning | https://www.cookman.edu/distance/index.html | |
| Library | https://www.cookman.edu/library/index.html | |

### Probably skip (low value or noisy)

- `/news/` (530 pages): not about requirements, and they go stale
- `/directory/` (460 staff pages): personal info; leave it out
- `/events/`: dated. Exception: academic deadline events like "last day to withdraw", but the academic calendar PDF covers those
- `/covid-19/`, `/registrar/fall-2022.html`, and other outdated pages
- `/presidential-search/`, `/donate/`, `/hr/`

## Gotchas found so far

- **Duplicate pages** under `/_migration/2026-03-31/...` mirror real pages. Always filter them out, or answers will cite duplicates.
- **Outdated content** lives next to current content (old tuition PDFs from 2021–2024, old calendars). Store the year with each document and prefer the newest.
- **Gen ed requirements are indirect:** program pages say "Reasoning Skill GE 3 Credits", and you must join that to the Gen Ed page to know which courses count.
- **Prerequisites are free text** ("Prerequisite: MAT 134."). Parse them with regex or LLM extraction, and expect messy cases ("MAT 134 or placement").
- **The main site homepage link in the catalog breadcrumbs is broken** (`https://www.cookman.edu/https://...`). Your link checker will flag it, and it's not your bug.

## Still to check (your turn)

- [ ] Open your own major's program page. Does it match your real degree audit?
- [ ] Graduate catalog (catoid=55): is it in scope for v1? (Suggestion: no.)
- [ ] Count the courses: how many are in the Course Descriptions section, and can its list pages show full descriptions in bulk?
- [ ] Look at the Gen Ed Curriculum page. How are the GE categories and their course lists laid out?
- [ ] Open the 2026–2027 academic calendar PDF. Is it a real text PDF or a scanned image? (This decides whether we need OCR.)
- [ ] Look at one minor and one certificate page. Same structure as majors?
- [ ] Pick the MVP programs (suggestion: your major plus 1–2 related ones)

## Question list (eval set seed): your turn

Write 20–30 questions real students would ask. For each, find the page with the answer. These become the Phase 8 eval set.

| # | Question | Answer (short) | Source URL | Type |
|---|---|---|---|---|
| 1 | How many credits is the Computer Science B.S.? | 121 | https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5017 | requirement |
| 2 | What's the prerequisite for CS 215? | MAT 134 | https://catalog.cookman.edu/preview_course_nopop.php?catoid=51&coid=58172 | course |
| 3 | What grade do I need in CS major courses? | C or better | (CS program page) | requirement |
| 4 | | | | |

Types: `requirement`, `course`, `policy`, `cost`, `deadline`, `general`, `should-refuse` (questions the bot should *not* answer, e.g. "what's my GPA?" or anything not on the site).
