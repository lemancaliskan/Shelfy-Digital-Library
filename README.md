<p align="center">
  <img src="assets/logo.png" alt="Shelfy" width="240" />
</p>

<h1 align="center">Shelfy — Digital Library Management</h1>

<p align="center">
  A free, open-source, local-first desktop library manager.<br />
  Organize your books, track your reading, and keep your notes in one place.
</p>

<p align="center">
  <strong>v3.7.2 · Security &amp; Privacy Refinement (validation candidate)</strong><br />
  Python 3.14 (recommended) · PySide6 / Qt · MIT License
</p>

<p align="center">
  <a href="https://github.com/lemancaliskan/Shelfy-Digital-Library/actions/workflows/tests.yml"><img src="https://github.com/lemancaliskan/Shelfy-Digital-Library/actions/workflows/tests.yml/badge.svg?branch=main" alt="Automated tests on main" /></a>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#development-journey">Development journey</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#data-and-privacy">Privacy</a> ·
  <a href="#development">Development</a>
</p>

<p align="center">
  <img src="https://github.com/user-attachments/assets/3f5127ca-46dc-4161-8a76-bbc7e7af4780" alt="Shelfy 3.6.3 library in light mode, with book covers, reading progress and navigation" width="100%" />
  <br />
  <sub>My library · Detailed cards · Light theme · Fictional demo library</sub>
</p>

## About Shelfy

Shelfy is designed for readers who want to manage a personal book collection without relying on an online service. It brings library organization, reading progress, personal notes, and collection management together in a single desktop application.

Originally developed as a personal library organizer, Shelfy has evolved through multiple development milestones into a more comprehensive library and reading management application. The current PySide6 implementation brings together the improvements made throughout the 3.x development series.

Your library stays on your device. No account, subscription, API key, or cloud service is required for core functionality. The interface offers 12 languages and light, dark, and system theme options.

**Interface languages:** Türkçe · English · Български · Русский · 한국어 · 日本語 · Español · Português (Brasil) · Italiano · Deutsch · Français · 简体中文.

Translations are stored locally. The additional language catalogs were prepared with AI assistance; native-speaker review and community feedback are welcome.

## Features

| Area | Capabilities |
| --- | --- |
| **Library management** | Book metadata, covers, ISBN, ratings, favorites, personal tags, advanced filters, bulk actions, and configurable card, table, and paginated bookshelf views. |
| **Collections & series** | Manual and rule-based smart collections, automatic series grouping, reading order, missing sequence detection, and progress tracking. |
| **Reading experience** | Personal reading space, reading queue, recently added and optionally recently viewed books, page progress, rereading history, reading goals, and statistics. |
| **Notes & quotes** | Personal notes, quotes, pinned notes, favorite quotes, source-attributed copying, TXT/Markdown export, and PNG quote cards. |
| **Search & data entry** | Local quick search (`Ctrl+K`), author and series suggestions, tag reuse, ISBN normalization, and similar-book creation. |
| **Ownership & loans** | Wishlist, ownership status, borrowed and loaned books, due dates, and overdue filtering. |
| **Library maintenance** | Duplicate and metadata checks, reading-progress consistency checks, and confirmed bulk metadata editing. |
| **Local discovery** | Reading recommendations, similar books, series-order analysis, earlier unread books, reading profile and smart-collection suggestions. |
| **Data protection** | CSV import/export, local ZIP backup and restore, automatic backups, deleted-book recovery, and safe unused-cover cleanup. |
| **Personalization** | Light/dark/system themes, 12-language localization, configurable card size and detail level, customizable table columns, and startup-page preference. |

## Screenshots

All screenshots showcase Shelfy v3.6.3 using a fictional, AI-assisted demonstration library. Sample book titles, author names, cover artwork, notes, quotes, and reading records were created specifically for demonstration purposes. Any resemblance to existing works or real individuals is coincidental.

AI-assisted demonstration content is used for documentation only. Shelfy's core functionality does not depend on AI services, external APIs, or an internet connection.

The screenshots showcase the English and Turkish interfaces, as well as light and dark themes.

### Library browsing

Switch between detailed book cards, a customizable metadata table and a paginated bookshelf. Use advanced filters to narrow the library or save a filter set as a smart collection.

| Table view | Bookshelf view |
| :---: | :---: |
| <img src="https://github.com/user-attachments/assets/789b2161-21a1-4dc3-b187-e968230a09d4"  alt="Light-theme library table showing book titles, authors, categories, reading status and ownership" width="100%" /> | <img src="https://github.com/user-attachments/assets/231fa011-36df-4d48-af3d-8c52358580b0" alt="Light-theme paginated bookshelf with fictional book covers and grouping controls" width="100%" /> |

<details>
<summary>Advanced filters</summary>
<br />
<img src="https://github.com/user-attachments/assets/bc87f5a2-d219-489c-9ea1-b7df5f790219" alt="Advanced filters for category, language, ownership, reading status, author, format, rating, page count, loan due and tags" width="100%" />
</details>

### Reading space

Continue current reads, manage an ordered reading queue and follow an optional yearly reading goal. The Turkish interface below also illustrates Shelfy's multilingual interface.

<p align="center">
  <img src="https://github.com/user-attachments/assets/383586e1-78e6-404d-a5f4-841c9adda472" alt="Turkish reading space with two current reads, a five-book reading queue and yearly goal progress" width="100%" />
  <br />
  <sub>My reading space · Turkish interface · Light theme</sub>
</p>

### Book details & personal journal

Manage book metadata, reading progress, ratings and series membership, or revisit personal notes and favorite quotes in the journal.

| Book details | Notes &amp; quotes |
| :---: | :---: |
| <img src="https://github.com/user-attachments/assets/0f14a6fc-07b2-4ed4-adce-f1949dbd96dd" alt="Book details dialog with a fictional cover, rating, reading progress and series information" width="100%" /> | <img src="https://github.com/user-attachments/assets/6b1541fa-66a8-41b4-94db-2460a30d796c" alt="Searchable personal journal with pinned notes, favorite quotes and export actions" width="100%" /> |

### Collections & series

Organize books into manual or rule-based smart collections and keep track of series order, recorded progress and missing entries.

| Collections | Series |
| :---: | :---: |
| <img src="https://github.com/user-attachments/assets/f9021266-3af7-40ee-9aab-03cd6f7275ee" alt="Manual and smart collections with cover previews and book counts" width="100%" /> | <img src="https://github.com/user-attachments/assets/d7dca713-9c27-4742-9bdd-8beedaba598c" alt="Three fictional book series with reading progress and missing entry information" width="100%" /> |

<details>
<summary>Appearance, data and privacy settings</summary>
<br />

| Appearance | Data &amp; privacy |
| :---: | :---: |
| <img src="https://github.com/user-attachments/assets/a560ae64-7348-419c-8784-37c42ff48315" alt="Dark-theme appearance settings with theme, language, card size and startup page preferences" width="100%" /> | <img src="https://github.com/user-attachments/assets/bf27a29d-32b1-4f45-b304-4726c4cc14f9" alt="Dark-theme settings for local backups, recovery, library review and CSV transfer" width="100%" /> |

</details>

## Development journey

Shelfy's current edition is the result of successive improvements to its desktop architecture, library organization, reading tools, data protection, and user experience. The milestones below summarize the evolution of the application rather than listing every maintenance patch.

| Development milestone | Highlights |
| --- | --- |
| **Legacy foundations** | Earlier CustomTkinter and PySide6 implementations established the original personal library management experience. |
| **3.0–3.1 · Desktop redesign** | Modern PySide6 interface, refined navigation, book cards and dialogs, application branding, and Windows launcher improvements. |
| **3.2 · Library Experience** | Richer book details, ratings, notes and quotes, smart collections, bulk editing, duplicate and ISBN checks, and persistent deletion recovery. |
| **3.3 · Reading Experience** | Page progress, reading status and history, rereading, reading goals, statistics, and configurable library card layouts. |
| **3.4 · Collection Management** | Ownership and wishlist management, borrowed and loaned books, due dates, expanded filtering, and CSV import/export with preview and validation. |
| **3.5 · Professional Polish** | Dedicated settings, appearance and behavior preferences, local ZIP backup and restore, automatic backup retention, integrity checks, and navigation refinements. |
| **3.6.0–3.6.1 · Refined Experience** | Series metadata, personal tags, centralized notes and quotes, accent-insensitive search, advanced collection rules, recovery tools, customizable tables, and background tasks. |
| **3.6.2 · Library Organization** | Dedicated Collections and Series pages, cover previews, series order and missing-entry detection, progress tracking, and collection and series management. |
| **3.6.3 · Library Intelligence** | Library health checks, safe metadata merges, local suggestions, dedicated reading space, reading queue, paginated bookshelf, quick search, and refined journal and book-detail workflows. |

Across these milestones, automated regression tests were expanded to cover library data, reading workflows, recovery, organization, and interface behavior. The current project also includes a GitHub Actions workflow for Windows and Ubuntu.

### v3.6.3 — Library Intelligence

- **Library intelligence:** consistency checks, safe metadata merges, improved book-entry suggestions and reusable metadata.
- **Reading workflow:** a dedicated reading space, ordered and paginated reading queue, local quick search, and consistent completion indicators even when page counts are unknown.
- **Library views:** grouped and paginated bookshelf browsing, improved table sizing and selection, and refined book-card and detail layouts.
- **Personal journal:** pinned notes, favorite quotes, export tools, translator and edition metadata, and expanded reading summaries.
- **Interface & quality:** unified summary styling, compact recent-book sections, improved dialog spacing, scrollbar refinements, and automated regression coverage.

### v3.7.2 — Security & Privacy Refinement

- Validate known book, journal, reading-session and goal fields before publishing or restoring a library, preserving supported legacy representations and unknown JSON fields.
- Share bounded UTF-8 JSON parsing across primary storage, recovery, archive metadata and cleanup; reject duplicate keys, excessive nesting, invalid Unicode and non-finite numbers.
- Treat dynamic Qt tooltip text literally. Apply common local-path checks to sensitive library, backup and cover maintenance operations, including Windows reparse-point checks.
- Bound cover download caller wait and concurrent workers; a timed-out worker cannot publish a late cover. OS DNS and socket calls can outlive the caller.
- Extend Git ignore rules for local exports, backups and credentials. Pin CI actions to full commit SHAs and verify the hashes of both Qt wheel packages on fresh installation.
- Add 22 security regression tests. Windows validation, hash-verified install, native GUI checks and CI remain required for this candidate. Schema 5 and the existing interface and 12 languages are retained.

### v3.7.1 — Security Hardening

- HTTPS-only user-triggered cover downloads, checked public IPs for each redirect and standard TLS certificate validation.
- Bounded raster cover imports and display; SVG and other unsupported cover types are not passed to the image decoder. Existing unsupported cover files are retained and displayed with a placeholder.
- Stricter JSON and ZIP parsing, archive entry and central-directory limits, and duplicate-key rejection.
- PySide6 Essentials 6.12.1, updated Python 3.14 environment, and additional security regression tests. The reported Windows run passed 250/250 tests and the dependency scan reported no known vulnerabilities. CI and manual acceptance are separate.
- Set `SHELFY_OFFLINE=1` before launching Shelfy to disable its cover download operation. The optional external GitHub link still opens your browser.

### v3.7.0 — Final Refinement

This validation candidate retains the existing library features, 12 languages and interface design while improving data protection, performance, discovery and accessibility.

- Bounded search normalization cache, cheaper filtered searches, and early termination for capped quick-search results.
- Reduced unnecessary copies of the library snapshot and repeated Qt filter-control updates.
- Atomic, flushed publication of recovery snapshots, ZIP archives, cover files and CSV exports; corrupted same-day automatic archives no longer prevent a replacement backup.
- Locale-aware book counts, numeric grouping and date display in reading and loan controls, with unchanged ISO date storage.
- Additional fault-injection, large-library, localization and Qt navigation regression tests.

**Phase 3 — UI/UX refinement:** preserves the established card design and bounded card pool. Long library headings and reading-home labels retain their full text while eliding to the available width. Large dialogs use the parent monitor's available geometry; smart-collection forms constrain long metadata suggestions. Normal window geometry is recovered when a monitor is disconnected or the saved window extends outside its usable area. Escape operates on the visible library/organization page and leaves filters intact when exiting selection. Native context menus use positive point-based font sizes; the Windows font-warning regression remains subject to native validation.

**Phase 2/2.1 — Performance:** reusable 48-card grid, shared cover cache, lower snapshot-copy overhead and startup reuse of the validated data manager. Grid/table and shelf page limits are unchanged.

**Phase 4 — Library intelligence:** optional local discovery, deterministic recommendations, similar books, catalog-gap and reading-profile analysis, collection suggestions and review-only duplicate/ISBN checks.

**Phase 5 — Localization & accessibility:** structural catalog auditing across the existing 12 languages, locale-aware display, keyboard navigation, form labels, chart descriptions and selection/focus contrast.

**Phase 6 — Release validation:** strict automated gate, portable backup/restore tests with real synthetic PNGs, expanded discovery benchmarks. See [CHANGELOG](CHANGELOG.md) for the version history.

Windows and Linux CI, native-language review, real-device accessibility and performance checks are required before treating the candidate as fully verified. Screenshots are from v3.6.3 and remain representative of the retained design.

## Getting started

### Requirements

- Python **3.14.11 or a newer 3.14 security/maintenance release** (recommended)
- Git, if cloning the repository
- PySide6 Essentials, installed from [`requirements.txt`](requirements.txt)
- Windows or Linux (the automated test workflow targets both; desktop appearance may vary by platform)

The current setup runs from source; a standalone installer is not required for these instructions. For existing installations, back up your data. A working Python 3.14.11 / Qt 6.12.1 environment can be retained for this update. Recreate old Python 3.11 environments using an updated Python interpreter. Fresh installs from the requirements file verify SHA-256 wheel hashes; an already installed package is not reverified by a normal pip install. See [Security notes](SECURITY.md) for limits and the optional dependency audit.

### 1. Clone the repository

```bash
git clone https://github.com/lemancaliskan/Shelfy-Digital-Library.git
cd Shelfy-Digital-Library
python -m venv .venv
```

### 2. Install dependencies and launch

**Windows — Git Bash**

```bash
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe main.py
```

**Windows — Command Prompt (CMD)**

```cmd
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

**Linux**

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

On Windows, the launcher is designed to start the graphical application without leaving a console window open. Linux systems may need additional Qt runtime libraries; see the [test workflow](.github/workflows/tests.yml) for the dependencies used on Ubuntu.

> Use the project's virtual environment when launching Shelfy or running tests. This avoids conflicts with other Python installations.

## Data and privacy

Shelfy follows a local-first approach. In source mode, book records, covers and backups are stored in `data/`, which is excluded from version control.

- Core library management and reading features work offline.
- No account, paid service, or API key is required. Shelfy does not collect telemetry.
- Downloading a cover from a URL is an optional, user-initiated HTTPS network operation; the target server receives the normal network request. The `SHELFY_OFFLINE=1` environment variable disables this operation.
- Local ZIP backups include library records, covers, notes, collections and reading history. CSV import/export is intended for data transfer, not as a substitute for a full backup.

**Before updating or downgrading:** create a full ZIP backup from Settings → Data & privacy and keep a copy outside the project folder. Do not commit personal data, backups, local configuration or virtual environments.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+N` | Add book |
| `Ctrl+F` | Search the library |
| `Ctrl+K` | Quick search |
| `Ctrl+L` | Create collection |
| `Esc` | Clear filters (in the library view) |

## Development

### Technology

Shelfy uses Python and Qt for Python (PySide6 Essentials). Local JSON storage, reusable library logic and Qt widgets form the core of the current implementation.

### Project structure

Selected modules in the root-level PySide6 implementation:

```text
Shelfy-Digital-Library/
├── .github/workflows/       # Automated tests
├── assets/                 # Logos and interface icons
├── tests/                  # Unit and UI regression tests
├── benchmarks/             # Offline synthetic-library benchmark
├── i18n/                   # Local translation catalogs
├── atomic_io.py            # Durable local file replacement
├── main.py                 # Application launcher
├── Shelfy.pyw              # Windows GUI entry point
├── shelfy_app.py           # Main window and navigation
├── data_manager.py         # Local storage
├── backup_manager.py       # Backup and recovery
├── library_features.py     # Metadata and collection rules
├── library_health.py       # Library consistency checks
├── library_tools.py        # Queue, grouping and search helpers
├── library_navigation_ui.py # Reading space, shelf and quick search
├── organization.py         # Series organization
├── reading_features.py     # Reading progress and history
├── book_details.py         # Book details dialog
├── theme.py                # Theme and widget styling
├── translations.py         # Local interface translation engine
└── requirements.txt        # Python dependencies
```

### Running tests

The automated suite uses temporary sample library data. GitHub Actions runs the test workflow on GitHub-hosted Windows and Ubuntu runners. The status badge at the top reflects the workflow on `main`.

**Windows — Git Bash**

```bash
QT_QPA_PLATFORM=offscreen ./.venv/Scripts/python.exe -m unittest discover -s tests -v
```

**Linux**

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

### Release validation

Run from the project root using the installed project virtual environment. The gate rejects missing or mismatched Qt dependencies, catalog errors, fewer than 272 tests, test failures, and skipped tests. It uses temporary fixtures, not your live library. The gate alone does not certify a release.

```bash
# Windows (Git Bash)
./.venv/Scripts/python.exe -m pip check
QT_QPA_PLATFORM=offscreen ./.venv/Scripts/python.exe -X faulthandler release_validate.py
unset QT_QPA_PLATFORM
./.venv/Scripts/python.exe benchmarks/benchmark_gui.py --books 1000 10000 --repeats 5 --intelligence
./.venv/Scripts/python.exe benchmarks/benchmark_gui.py --books 1000 --stress-cycles 100
```

On Linux use `.venv/bin/python` in place of `./.venv/Scripts/python.exe` and an available desktop Qt platform for GUI benchmarks. Manual verification of real-world migration, backup and restore, accessibility, and CI results remains separate from the automated gate. Windows EXE/installer packaging is not part of this candidate.

## Project history

Earlier CustomTkinter and PySide6 implementations are preserved under the [`legacy` tag](https://github.com/lemancaliskan/Shelfy-Digital-Library/tree/legacy), retaining the project's historical development.

- [`main`](https://github.com/lemancaliskan/Shelfy-Digital-Library/tree/main) — the current root-level PySide6 implementation and active development branch.
- [`legacy`](https://github.com/lemancaliskan/Shelfy-Digital-Library/tree/legacy) — archived earlier implementations for historical reference.
- [Commit history](https://github.com/lemancaliskan/Shelfy-Digital-Library/commits/main/) — detailed source changes and ongoing development.

The development milestones above describe the evolution of Shelfy; they are not a list of separately published GitHub Releases.

## Contributing

Bug reports, suggestions and pull requests are welcome. Please describe the relevant behavior, run the test suite before submitting changes, and keep personal library data and generated files out of the repository.

- [Report an issue](https://github.com/lemancaliskan/Shelfy-Digital-Library/issues)
- [View automated tests](https://github.com/lemancaliskan/Shelfy-Digital-Library/actions)

## License

Shelfy is released under the **MIT License**. See [LICENSE](LICENSE) for details.

The documentation uses fictional demonstration content. The software license does not grant rights to third-party book covers, artwork or other copyrighted content that users may add to their own libraries.
