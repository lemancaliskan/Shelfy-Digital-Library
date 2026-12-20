# Changelog

This document records major development milestones in Shelfy. Entries are ordered from newest to oldest. Earlier milestones are summarized from the documented development history; they are not necessarily individually tagged GitHub releases.

## 3.7.2 — Security & Privacy Refinement (validation candidate)

### Security and privacy
- Extend private export, recovery, credential and development-report ignore rules.
- Validate known persisted record types and reject malformed active/deleted records, journals, reading sessions and goals before replacing live data.
- Share bounded JSON parsing; reject duplicate keys, excessive depth, invalid Unicode and non-finite numeric values.
- Escape dynamic Qt tooltips and share local-path/reparse-point checks across sensitive persistence and maintenance operations.
- Bound cover download caller wait and the number of outstanding workers; late results cannot publish a cover.
- Pin GitHub Actions commits and both Qt wheel packages with published SHA-256 hashes.
- Add 22 regression tests (21 non-Qt, one Qt); update the strict gate to 272 tests.

### Compatibility
- No new end-user features, external services, dependencies, schema migration or visual redesign. Retains the 12 languages and supported legacy data representations. Invalid or linked storage requires recovery using a trusted local copy; no automatic destructive repair.
- Windows/Qt, hash-verified installation, manual workflows and CI validation are pending for 3.7.2.

## 3.7.1 — Security Hardening (source published)

### Security
- Require HTTPS on port 443 for cover URLs, reject credentials and local/private/special-use destinations, revalidate redirects and pin each connection to a checked IP while preserving TLS hostname verification.
- Bound new raster cover imports and existing cover rendering; block network/device paths and unsupported image formats before decoding.
- Tighten ZIP/ZIP64 archive directory, metadata and entry limits; reject non-regular, encrypted and unsupported compression entries and duplicate JSON keys.
- Update the Qt dependency to 6.12.1 and the release gate to Python 3.14.11 or newer.
- Add 20 security regression tests, including two Qt tests; The reported Windows validation passed all 250 tests and the dependency audit reported no known vulnerabilities.

### Compatibility
- Existing schema and UI identity are unchanged. Unsupported legacy cover files are retained, not decoded. No automatic data deletion, encryption migration or online service was introduced.

## 3.7.0 — Final Refinement (source published)

### Added
- Local reading recommendations, related books, series analysis, reading profile, earlier unread books and smart-collection suggestions.
- Review-only equivalent ISBN and title-variant checks.
- Catalog structural audit for the existing 12 languages, keyboard navigation, accessible form labels and reading-chart descriptions.
- Data/GUI benchmarks, bounded card-reuse stress test, optional discovery/health benchmark, strict release gate and portable backup regression tests.

### Improved
- Atomic JSON/CSV/cover/archive writes, validated backup retention, recovery safety and failed-write cleanup.
- Lower data-copy overhead, bounded search cache, startup reuse of validated storage, reusable grid cards and shared cover cache.
- Long headings, screen-aware dialog and normal-window geometry, Escape behavior and localized number/date presentation.
- Selection contrast and keyboard-focus visibility in both themes.

### Compatibility
- Retains the 3.6.3 visual identity, 12 languages, schema 5, local JSON, existing page limits and Python/Qt architecture.
- No new dependency or mandatory network service. Cover URL downloads remain optional and user-initiated.
- Source-mode update; EXE/installer remains outside this release scope.

### Known validation items
- Offscreen Qt font-size warning persists in the full suite; native Windows menu test previously passed without it. Root cause is not established.
- Local Windows release validation passed: 230 automated tests, with no failures, errors or skips; structural localization audit and native Windows text-menu tests passed.
- Final data, GUI and discovery benchmarks completed, including a 100-cycle card-reuse stress test. These synthetic workloads do not establish performance or reliability under every real-world condition.
- Native-language review, manual restore on an isolated copy, screen reader/high-DPI checks, dependency vulnerability review and new CI run remain open. No claim of complete accessibility compliance or security audit certification.

## 3.6.3 — Library Intelligence

### Added
- Local library consistency review, duplicate and metadata checks, and confirmed metadata merges.
- Dedicated reading space and ordered, paginated reading queue.
- Quick search (`Ctrl+K`) and grouped, paginated bookshelf browsing.
- Personal journal tools for pinned notes, favorite quotes and export; expanded bibliographic metadata and reading summaries.

### Improved
- Book-card and detail layouts, table sizing and row selection, and compact recent-book sections.
- Book-entry suggestions and reuse of existing metadata.
- Completion indicators, including books with unknown page counts.
- Dialog spacing, summary styling, scrollbars and regression coverage.

## 3.6.2 — Library Organization

### Added
- Dedicated Collections and Series pages with cover previews and book counts.
- Series reading order, missing-entry detection and progress tracking.
- Collection and series management tools.

## 3.6.0–3.6.1 — Refined Experience

### Added
- Series metadata and personal tags.
- Centralized notes and quotes, advanced smart-collection rules and recovery tools.
- Customizable table columns and background tasks.

### Improved
- Accent-insensitive search and library organization.

## 3.5.x — Professional Polish

### Added
- Dedicated settings page with appearance and behavior preferences.
- Local ZIP backup and restore, automatic backup retention and integrity checks.

### Improved
- Navigation and overall desktop interface consistency.
- Data protection and maintenance workflows.

## 3.4.x — Collection Management

### Added
- Ownership tracking and wishlist management.
- Borrowed and loaned book tracking, due dates and overdue filtering.
- CSV import and export with preview and validation.
- Expanded library filters.

## 3.3.x — Reading Experience

### Added
- Page progress, reading status and history, and rereading support.
- Reading goals and statistics.
- Configurable library card layouts.

## 3.2.x — Library Experience

### Added
- Expanded book details, ratings, notes and quotes.
- Rule-based smart collections and bulk editing.
- Duplicate detection and ISBN checks.
- Persistent deleted-book recovery.

## 3.0–3.1 — Desktop Redesign

### Improved
- Modern PySide6 desktop interface with refined navigation, book cards and dialogs.
- Application branding and Windows launcher behavior.
- Theming and overall desktop interaction.

## Legacy Edition — Original Foundations

- Original CustomTkinter and PySide6 implementations of Shelfy, preserved before the redesign and source-code refactoring.
- Established the initial personal library management experience, including book organization, local storage and library browsing.
- Archived for historical reference under the [`legacy` release](https://github.com/lemancaliskan/Shelfy-Digital-Library/releases/tag/legacy).

---

For the original project history and installation instructions, see [README.md](README.md).
