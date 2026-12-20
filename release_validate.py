"""Strict offline release gate. Never opens a user's live library."""
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import sys
import unittest

from localization_audit import audit_catalogs
from library_features import APP_VERSION

MIN_TESTS = 250
QT_VERSION = '6.12.1'
ROOT = Path(__file__).resolve().parent


def suite_passed(result, minimum=MIN_TESTS):
    return (result.testsRun >= minimum and result.wasSuccessful() and
            not result.skipped and not result.expectedFailures and
            not result.unexpectedSuccesses)


def main():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    audit = audit_catalogs()
    versions = {}
    problems = list(audit['errors'])
    if sys.version_info < (3, 14, 11):
        problems.append('Use an updated Python 3.14 release (at least 3.14.11) for the security release gate.')
    for name in ('PySide6-Essentials', 'shiboken6'):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
        if versions[name] != QT_VERSION:
            problems.append(f'{name}: expected {QT_VERSION}, found {versions[name]}')
    if APP_VERSION != '3.7.1':
        problems.append(f'Unexpected candidate version: {APP_VERSION}')
    if not problems:
        try:
            from PySide6.QtCore import qVersion
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance() or QApplication([])
            versions['Qt'] = qVersion()
            if qVersion() != QT_VERSION:
                problems.append('Unexpected Qt runtime version')
        except Exception as exc:
            problems.append(f'Qt initialization failed: {exc}')
    summary = {'version': APP_VERSION, 'python': platform.python_version(),
               'platform': platform.platform(), 'dependencies': versions,
               'catalog_errors': audit['errors'], 'preflight_errors': problems}
    if problems:
        summary['automated_gate'] = 'FAIL'
        print(json.dumps(summary, indent=2, ensure_ascii=True))
        return 1
    suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    ok = suite_passed(result)
    summary.update(tests_run=result.testsRun, minimum_tests=MIN_TESTS,
                   failures=len(result.failures), errors=len(result.errors),
                   skipped=len(result.skipped), expected_failures=len(result.expectedFailures),
                   unexpected_successes=len(result.unexpectedSuccesses),
                   automated_gate='PASS' if ok else 'FAIL')
    summary['note'] = 'Automated gate only; manual release checklist, benchmarks and CI evidence are separate.'
    print(json.dumps(summary, indent=2, ensure_ascii=True))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
