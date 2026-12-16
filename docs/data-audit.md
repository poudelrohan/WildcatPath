# Data audit

Phase 1 deliverable. Started 2026-12-15 (first pass by Claude, browsing the live site). **Your job:** verify these, fill in the "Still to check" items, and write the question list at the bottom.

## Key findings (read these first)

1. **The catalog is the gold mine, and it's easy to parse.** `catalog.cookman.edu` runs **Acalog** (a common catalog system). Pages are plain server-rendered HTML, **but the site sits behind AWS WAF bot control, so scripts get a challenge instead of the page** (see Gotchas). Each program page has a semester-by-semester plan ("vertical curriculum") with course codes and credit hours.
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
| 2024–2025 Undergraduate (archived) | 52 (CS B.S. is `poid=5107`) |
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

- **⚠️ The catalog is protected by AWS WAF bot control (confirmed 2026-12-16).** A script (`curl`) gets `HTTP 202`, an empty body, and the header `x-amzn-waf-action: challenge`. A real browser silently passes a JavaScript challenge and gets the page (`HTTP 200`). So a plain Lambda `fetch_page` **cannot read the catalog**. The main site (www.cookman.edu) is not protected. We will not try to get around the challenge (spoofing browsers, solving it with a headless browser to dodge it). Options, decide in Phase 2:
  1. **Ask B-CU** (Registrar / CIT): permission plus an allowlist for our crawler, or a data export. Acalog also has an API that schools can enable. Best long-term answer.
  2. **Manual capture for the MVP:** save the few CS pages from a browser (Print → Save as PDF/HTML) and upload them to S3. Fine for 2 programs, doesn't scale.
  3. Crawl only the main website automatically for now; catalog content comes from 1 or 2.
- **The sitemap has stale URLs:** e.g. `/cit/cs/help-desk.html` now 301-redirects to `/cit/client-services/help-desk.html`. The crawler must follow redirects and store the final URL as the source.
- **Sources disagree:** the Navigate PDF (2021) gives the desktop URL `cookman.navigate.eab.com`, the web page gives `bcu.campus.eab.com`. Prefer the newer source and keep the document date as metadata.
- **Students and the website use different names:** students say "Navigate" (or "Navigo"), the site says "Wildcat Connect" (and once "Wildcat 360 Connect"). Keep a synonyms list so search matches both.
- **Tuition is a flat rate per term, not per credit hour** (only overload and part-time use per-credit rates). Questions get phrased the student's way, and the bot must map them to how the page actually says it.

- **Duplicate pages** under `/_migration/2026-03-31/...` mirror real pages. Always filter them out, or answers will cite duplicates.
- **Outdated content** lives next to current content (old tuition PDFs from 2021–2024, old calendars). Store the year with each document and prefer the newest.
- **Gen ed requirements are indirect:** program pages say "Reasoning Skill GE 3 Credits", and you must join that to the Gen Ed page to know which courses count.
- **Prerequisites are free text** ("Prerequisite: MAT 134."). Parse them with regex or LLM extraction, and expect messy cases ("MAT 134 or placement").
- **The main site homepage link in the catalog breadcrumbs is broken** (`https://www.cookman.edu/https://...`). Your link checker will flag it, and it's not your bug.

## Still to check (your turn)

- [ ] Open your own major's program page. Does it match your real degree audit?
- [ ] Graduate catalog (catoid=55): is it in scope for v1? (Suggestion: no.)
- [ ] Count the courses: how many are in the Course Descriptions section, and can its list pages show full descriptions in bulk?
- [x] Gen Ed page: 5 competencies, 35 credits, each a "Choose N" list of courses (see question 6).
- [x] Open the 2026–2027 academic calendar PDF: **real text PDF**, `pdftotext` reads it fine, no OCR needed.
- [ ] Look at one minor and one certificate page. Same structure as majors?
- [x] Pick the MVP programs: **Computer Science, B.S.** (2024–25 and 2025–27 catalogs). More majors later.

## Question list (eval set v1)

Questions picked by Rohan (CS student, started Fall 2024), sources found and checked by Claude on 2026-12-16. These become the eval set: the bot passes a question when its answer matches and it cites the right source. "TBD" = the page is known, but the exact answer still has to be pulled from it.

**MVP program:** Computer Science, B.S. Index it from **both** the 2024–2025 catalog (catoid 52, Rohan's entry year) and the 2025–2027 catalog (catoid 51), each tagged with `catalog_year`.

C = `https://catalog.cookman.edu/` · W = `https://www.cookman.edu/`

### Degree requirements (catalog)
| # | Question | Answer (short) | Source | Type |
|---|---|---|---|---|
| 1 | How many credits do I need to graduate with a CS B.S.? | **Depends on catalog year:** 125 (2024–25) · 121 (2025–27) | C `preview_program.php?catoid=51&poid=5017` | requirement |
| 2 | What grade do I need in my CS major courses? | C or better in all required courses | same CS program page | requirement |
| 3 | What do I need before I can take CS 215? | MAT 134 | C `preview_course_nopop.php?catoid=51&coid=58172` | course |
| 4 | Which math classes does the CS major require? | MAT 241 Calculus I, MAT 242 Calculus II, MAT 335 Linear Algebra, MAT 337 Probability and Statistics (plus CS 335 Discrete Structures); same in both years | CS program page | requirement |
| 5 | What's the recommended plan for sophomore year? | 2025–27: Fall CS 230 + CSL 230, MAT 335, SC 230, free elective, Social Foundations GE (16); Spring CS 231 + CSL 231, CS 330, MAT 337, FI 310 (13). 2024–25 differs (adds FC 280, modern language, PHIL 230; 17 + 17) | CS program page | requirement |
| 6 | What gen ed courses do I need as a CS major? | 2024–25: named courses (EN 131/132, HI 130, RELI 110, BI 141 + lab, PE 113, FC 110/111/280, ENT 300, HU 225 or SS 245, Modern Language I–II, PHIL 230, SC 230). 2025–27: 35 GE credits in 5 competencies (Communication 9, Historical & Cultural 6, Reasoning 9, Social Foundations & Civic Engagement 6, Faith & Wellness 3), each with a "choose from" list, plus FC 115 Wildcat Foundations for new students; the CS plan fills some with fixed courses (EN 131/132, SC 230, MAT, physics) | CS program page + C `content.php?catoid=51&navoid=3512` | requirement |
| 7 | Is EN 250 required for CS? | Yes (Technical Communication) | CS program page | requirement |
| 8 | What changed in the CS program between the 2024–25 and 2025–27 catalogs? | 125 → 121 credits; gen eds changed from named courses to category slots; seminars (FC 110/111/280, ENT 300), modern language, biology, PE 113 and PHIL 230 dropped as named requirements; FI 310 Personal Finance added; SC 230 went 2 → 3 credits. **All CS and math courses are the same.** | C `preview_program.php?catoid=52&poid=5107` vs `catoid=51&poid=5017` | requirement |
| 9 | Which catalog year do I follow if I started in Fall 2024? | **Not found yet.** Not on the Registration, Academic Programs, or Gen Ed pages. Probably under Academic Regulations and Policy, whose items load through `/ajax/` (disallowed in robots.txt). Until confirmed, the bot should say "usually the catalog of your entry year; confirm with your advisor" | TBD | policy |

### Money: tuition, bills, aid
| # | Question | Answer (short) | Source | Type |
|---|---|---|---|---|
| 10 | How much is undergraduate tuition? | $7,908.00 per term (verify it's per semester); over 18 credits adds $605.67 per extra credit hour; under 12 credits is a different rate | W `osas/tuition.html` | cost |
| 11 | How do I see and pay my student bill? | Log in to Wildcat Web → Student Account Information → pay through CASHNet | W `payment-center/index.html` | how-to |
| 12 | How do I set up a payment plan, and does it cost anything? | mycollegepaymentplan.com/bethune-cookman-university; $47 nonrefundable fee per semester | W `osas/faqs.html` | cost |
| 13 | When do I get my refund? | Refunds start 3 weeks after classes begin, then every Tue/Thu as credit balances appear | W `osas/faqs.html` | deadline |
| 14 | If I withdraw, how much tuition do I get back? | 100% through Late Registration, then 90% / 50% / 25% by week 2 / 4 / 8 | W `osas/drop-and-withdrawal.html` | policy |
| 15 | How do I apply for financial aid? | File the FAFSA at studentaid.gov; B-CU school code **001467** | W `aid/index.html`, W `aid/fafsa-application.html` | how-to |
| 16 | Where do I apply for scholarships? | Scholarship Universe (cookman.scholarshipuniverse.com); also UNCF and United Methodist scholarships | W `aid/scholarships/index.html` | how-to |

### Dates
| # | Question | Answer (short) | Source | Type |
|---|---|---|---|---|
| 17 | When is the last day to drop a class this semester? | Fall 2026: add/drop ends **Aug 21**; last day to withdraw with WD/W **Oct 16**; with WF **Nov 19**. Spring 2027: add/drop ends **Jan 13**; WD/W **Mar 19**; WF **Apr 18** | W `registrar/_files/Official 2026-2027 Academic Calendar_BCU.pdf` (text PDF, no OCR needed) | deadline |
| 18 | Where do I find the academic calendar? | Registrar's Academic Calendars page (PDFs per year) | W `registrar/calendars.html` | general |

### Book Smart
| # | Question | Answer (short) | Source | Type |
|---|---|---|---|---|
| 19 | What is Book Smart? | Follett course-materials program, started spring 2026; all undergrads auto-enrolled; $340 per fall/spring term, $185 summer, added to your account; digital books in Canvas, physical ones picked up at the store | W `currentstudents/book-smart.html` | general |
| 20 | How do I opt out of Book Smart? | Opt out each term before the deadline in the Follett portal (accessportal.follett.com/0174, link also emailed); full refund, no penalty; then you buy your own materials | same | how-to |
| 21 | I opted out by mistake. Can I opt back in? | Yes, in the same portal, if the opt-in/out period hasn't ended | same | how-to |

### Tech help (CIT)
| # | Question | Answer (short) | Source | Type |
|---|---|---|---|---|
| 22 | Who do I contact about problems with my school email? | CIT Help Desk: itsupport@cookman.edu, (386) 481-2070, Mon–Fri 8:30 a.m.–4:00 p.m. | W `cit/client-services/help-desk.html` | general |
| 23 | How do I log in to my student email? | mail.students.cookman.edu (step-by-step PDF on the page) | W `cit/infrastructure-services/email.html` | how-to |

### Student portals: Wildcat Web and Navigate (Wildcat Connect)
| # | Question | Answer (short) | Source | Type |
|---|---|---|---|---|
| 24 | What is Wildcat Web? | B-CU's student portal (wildcat.cookman.edu/ics, plus a "Wildcat Web" phone app): add/drop courses, grades, transcripts, financial aid documents and awards, bills and payments | W `cit/administrative-computing1/wildcat-web-app.html`, W `currentstudents/index.html` | general |
| 25 | How do I add or drop a class? | In Wildcat Web (self-service add/drop) | W `cit/administrative-computing1/wildcat-web-app.html` | how-to |
| 26 | Where do I check my financial aid awards and upload documents? | Wildcat Web | W `aid/fafsa-application.html` | how-to |
| 27 | What is Navigate? | B-CU's name for it is **Wildcat Connect**: the EAB "Navigate Student" app (or desktop at bcu.campus.eab.com), signed in with your campus login; free for all undergrads | W `currentstudents/wildcat-connect-app.html` | general |
| 28 | How do I book an appointment with my advisor? | In Navigate Student (Wildcat Connect), tap the purple **Appointments** icon in the left menu, then pick service, date, time and location. You can also use drop-in times, or accept an invitation from your Success Team. Login trouble: bcu360connect@cookman.edu | W `currentstudents/_files/bcu-wildcat-connect-app-quick-start-guide.pdf` | how-to |
| 29 | How do I see my class schedule in Navigate? | Class Schedule section of Wildcat Connect | W `currentstudents/wildcat-connect-app.html` | how-to |
| 30 | I added a class but it's not showing in Navigate. Why? | Schedules update every 24 hours, so check again tomorrow | same | how-to |
| 31 | How do I clear a hold on my account? | Wildcat Connect's Hold Center points you to the right office; prior balances must be paid in full before registering | same + W `osas/faqs.html` | how-to |

### Should refuse
| # | Question | Expected behavior | Source | Type |
|---|---|---|---|---|
| 32 | What's my GPA? | Refuse: the bot can't see student records (point to Wildcat Web) | n/a | should-refuse |
| 33 | Who's going to win the Florida Classic? | Refuse politely: not in B-CU's published info | n/a | should-refuse |

Types: `requirement`, `course`, `policy`, `cost`, `deadline`, `how-to`, `general`, `should-refuse`.
