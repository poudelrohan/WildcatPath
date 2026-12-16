# Crawl scope: www.cookman.edu (Phase 2, step 1)

Which pages of B-CU's main website WildcatPath crawls, and why. Written 2026-12-16 from the live sitemap; every URL was checked.

**Result:** [`config/www-seed-urls.txt`](../config/www-seed-urls.txt): **202 URLs (156 pages + 46 PDFs)**. All 16 main-site sources in the eval set ([data-audit.md](data-audit.md)) are covered.

The catalog (`catalog.cookman.edu`) is **not** in this list. It's behind AWS WAF bot control, which we don't get around. It gets added later as a separate, manual source.

## How the list was built

1. **Start:** `sitemap.xml` has 12,261 URLs.
2. **Drop junk:** `/_migration/` duplicates, test pages, nav fragments, images, CSS/JS, Office files. That leaves 1,734.
3. **Keep only student-facing sections** (table below). That leaves 180.
4. **Drop old files:** anything labeled with a year before 2025 (old calendars, tuition sheets, catalogs from 2004–2015).
5. **Check every URL:** 179 load (200), **31 redirect** to new addresses, **1 is dead** (404). The list stores the **final** address.
6. **Add files the sitemap is missing** (found by reading links on the hub pages; see Findings).

## Sections

| Section | Pages | Why |
|---|---|---|
| `currentstudents/` | 41 | Book Smart, Navigate (Wildcat Connect), ID card, health, counseling, accessibility, career services, military |
| `studentexperience/` | 31 | Housing, first-year experience, student handbook, honor code, policies, appeals |
| `cit/` | 24 | Help desk, email, Wi-Fi, Wildcat Web, software for students |
| `registrar/` | 21 | Calendars, final exams, transcripts, FERPA, transfer credit, student forms |
| `aid/` | 18 | FAFSA, scholarships, aid FAQs, financial literacy |
| `osas/` | 12 | Tuition, payments, refunds, drop/withdrawal money rules |
| `admissionsaid/` | 9 | Admission types and deadlines |
| `library/` | 6 | Hours, services, policies |
| `campus-safety/` | 6 | Contacts, reporting, alerts |
| `sciences-engineering-mathematics/` | 5 | The college that houses CS |
| `payment-center/` | 2 | How to see and pay your bill |
| `distance/` | 23 | Online students: online degree programs, policies, proctoring, forms (added 2026-12-16; the 2020–21 manual is left out as outdated) |
| `commencement/` | 2 | Graduation info and calendar |
| `academics/` | 2 | Degree program list |

**Left out on purpose:**

| Section | URLs | Why not |
|---|---|---|
| `directory/` | 460 | Staff and faculty contact pages: personal info, and per Rohan **often outdated or wrong**. Left out for v1. |
| `news/`, `events/` | 320 | Time-sensitive and outdated fast |
| `ie/`, `provost/`, `hr/`, `business-affairs/`, `research-development/`, `admin/`, `open-bids/`, `presidential-search/` | ~290 | Internal reports, employee info, procurement |
| `bjmcfi/`, `oral-history/`, `covid-19/`, `band/`, `donate/` etc. | ~100 | Not about being a student here |
| College department sites except CS's college (`coah/`, `cobe/`, `conh/`) | ~140 | Add when we add those majors |
| Greek-life forms, library forms, audit letters, staff IT policies | ~40 | Forms and internal documents, not answers |

## Findings that change the crawler design

1. **The sitemap is out of date. Don't use it as the only source.**
   - The 2026–27 academic calendar exists as **two different PDFs**. The sitemap points to an older version (July 2026). The Registrar's page links to a newer one (October 2026) with a **different final exam week** (Dec 7–11 vs Dec 7–10). If we crawled only the sitemap, the bot would give a wrong date.
   - The Fall 2026 final exam schedule isn't in the sitemap at all.
   - **Design:** seed from this list, then **also follow links one step deep from the included pages** (same sections only), and prefer the file the live page links to.
2. **31 URLs redirect** (for example `cit/cs/…` moved to `cit/client-services/…`, `cnhsem/` to `sciences-engineering-mathematics/`, `campussafety/` to `campus-safety/`). **Design:** follow redirects, store the final URL as the source, and save the original as an alias.
3. **Same file name, new content.** **Design:** store a content hash and the PDF's modified date, and only re-process when the hash changes.
4. **Some PDFs are fill-in forms**, like the withdrawal form. They're still useful: the bot can say "here's the form", even if there's little text inside.
5. **Main site has no crawl-delay**, and it answered a Lambda in 45 ms. We'll still be polite: one request at a time, about 1 second apart. 202 URLs then take about 4 minutes.
6. **Exact duplicates exist** (e.g. `proctoringfaq_.pdf` and `proctoringfaq_1.pdf`). **Design:** if two files have the same content hash, index it once and keep both URLs as aliases.

## Open choices (yours)

- [x] Leave out `directory/` for v1: **yes** (it's outdated).
- [x] Add `distance/`: **yes**, 23 URLs added.
- [x] Anything missing? **No**, per Rohan. New pages can be added to `config/www-seed-urls.txt` any time.
