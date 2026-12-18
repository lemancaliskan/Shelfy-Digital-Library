# Shelfy — Digital Library Management

Shelfy is a free, open-source, local-first desktop library manager for book enthusiasts. Organize your collection, track your reading, and keep your personal notes and quotes in one place.

**Current version: 3.6.3 — Library Intelligence** · PySide6 (Qt for Python)

## Features

- Card, table and paginated shelf views, configurable card sizes and display modes, light and dark themes, and English/Turkish localization.
- Book search, advanced filters, personal tags, ratings, notes and quotes.
- Manual and smart collections, automatic series grouping and series reading order.
- Reading progress, reading history, goals and statistics, optional reading home and personal reading queue.
- Local quick search (Ctrl+K), journal favorites and pinned notes, and TXT/Markdown/PNG export.
- Wishlist, ownership and loan management.
- Library health checks, bulk metadata editing and book-entry suggestions.
- CSV import/export, local ZIP backup and restore, automatic backups, and deleted-book recovery.

## Screenshots

Earlier PySide6 screenshots (the current interface may differ):

<img width="770" alt="image" src="https://github.com/user-attachments/assets/e973bb90-b4f5-4076-8aa1-37fbf42b8526" />
<img width="770" alt="image" src="https://github.com/user-attachments/assets/470fa11c-0c99-45b3-aaf7-5b6980f7ff9b" />

## What changed in 3.6.3

- Library consistency checks and safe bulk metadata editing.
- Author and series completion, series number suggestions, and similar-book entry.
- Refined book cards and consistent completed-book progress, even when page counts are unknown.
- Improved table selection, column fitting and sidebar notification layout.
- Reading home with compact metrics, next reads, recent books and optional local viewing history.
- Shelf browsing with a group selector and 24 books per page to keep large collections manageable.
- Local global search, reading queue, improved book details and cover enlargement.
- Translator and edition metadata, journal controls and dated reading summaries.
- Regression tests for the new workflows and reading-state consistency.

## Installation and usage

Python 3.11 is recommended. On Windows, open a terminal in the project directory:

```bash
git clone https://github.com/lemancaliskan/Shelfy-Digital-Library.git
cd Shelfy-Digital-Library
python -m venv .venv
```

Install dependencies and start Shelfy using the project environment.

**Windows (Git Bash):**

```bash
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe main.py
```

**Linux:**

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

The Windows launcher starts the graphical application without leaving a console window open. Linux may require system Qt runtime libraries; see the test workflow for the Ubuntu dependencies used in CI.

## Data and privacy

In source mode, library records, covers and backups are stored locally in `data/`, which is excluded from version control. Shelfy does not require an account, subscription or API key. Core library features work offline; downloading a cover from a URL is an optional network operation initiated by the user.

Create a ZIP backup before updating or downgrading. Do not commit personal data, backups, local configuration or virtual environments.

## Project structure

```text
Shelfy-Digital-Library/
├── assets/                 # Application logos and icons
├── tests/                  # Automated regression tests
├── .github/workflows/       # GitHub Actions test workflow
├── main.py                 # Application launcher
├── Shelfy.pyw              # Windows GUI entry point
├── shelfy_app.py           # Main window and navigation
├── data_manager.py         # Local library storage
├── backup_manager.py       # Backup and recovery
├── library_features.py     # Library metadata and rules
├── reading_features.py     # Reading progress and history
├── organization.py         # Series organization
├── library_health.py       # Library consistency checks
├── library_tools.py        # Local queue, grouping and search helpers
├── library_navigation_ui.py # Reading home, shelf and search views
├── theme.py                # Appearance and styling
└── requirements.txt        # Python dependencies
```

## Testing

The automated test suite uses temporary sample data. GitHub Actions runs tests on GitHub-hosted Windows and Ubuntu runners.

Windows (Git Bash):

```bash
QT_QPA_PLATFORM=offscreen ./.venv/Scripts/python.exe -m unittest discover -s tests -v
```

Linux:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

## Legacy versions

The previous CustomTkinter and PySide6 implementations are archived under the [`legacy` tag](https://github.com/lemancaliskan/Shelfy-Digital-Library/tree/legacy). The current `main` branch uses the root-level PySide6 implementation.

<details>
<summary>Archived CustomTkinter screenshots</summary>

<img width="770" alt="image" src="https://github.com/user-attachments/assets/f405d231-1211-4bea-ac7e-57872a519e23" />
<img width="770" alt="image" src="https://github.com/user-attachments/assets/2b643011-e60c-454c-b0ff-38171670985f" />

</details>

## Contributing

Issues and pull requests are welcome. Please run the tests before submitting changes, and keep personal library data and generated files out of the repository.

## License

Shelfy is licensed under the MIT License. See [LICENSE](LICENSE) for details.
