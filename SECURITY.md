# Shelfy 3.7.2 — Security notes

Shelfy is a local-first desktop application, not a network service. This update
reduces attack surface; it is not a penetration-test certificate or a guarantee
against future vulnerabilities.

## Updated runtime

Use a project virtual environment with standard, 64-bit CPython 3.14.11
or a newer supported security/maintenance release, and the pinned Qt dependency
in `requirements.txt` (PySide6 Essentials 6.12.1). Do not use the old 3.11.9
interpreter to package the security release. Both runtime and application tests
must pass before building an EXE. The public releases were checked on 2026-12-20:

- https://www.python.org/downloads/release/python-31411/
- https://pypi.org/project/PySide6-Essentials/6.12.1/
- https://www.qt.io/security-advisories

## Cover handling

- HTTPS only, port 443, no embedded URL credentials; public IP address policy,
  standard certificate and hostname validation, at most four redirects, no
  environment HTTP proxy, bounded response body and socket timeout. The caller
  waits at most approximately 30 seconds for the network worker. At most two
  outstanding workers can exist, each buffering at most 12 MiB of response data
  (plus transient copies and protocol overhead). A late worker cannot write to
  the caller's file. OS DNS and protocol operations may continue after the
  caller times out; this is not forced cancellation. A stalled worker can hold
  a slot until it exits. Some sites that require proxies or nonstandard ports
  will not work.
- New covers: at most 12 MiB; supported formats PNG/JPEG/BMP/WebP (subject to
  available Qt plugins). Raster dimensions are limited to 30 million pixels and
  16,384 pixels per side. The GUI uses explicit raster decoders. Headless data
  tests can check signatures and selected raster headers without Qt; full image
  validation requires the Qt runtime. Legacy rendering permits at most 32 MiB.
- Unsafe or unsupported legacy images show a placeholder; their original bytes
  and references are preserved. Network/device paths and linked/reparse-point
  cover paths are rejected. This may disallow some cloud-synced or mapped paths;
  use a regular local file instead.
- Optional `SHELFY_OFFLINE=1` disables Shelfy's cover download requests. It does
  not prevent the operating system or a browser opened by an external link from
  accessing the internet. Use the Windows firewall for OS-enforced isolation.

## Supply chain

`requirements.txt` pins both packages and allows only the published wheel hashes
for the five listed platform builds of each package. Sources:
- https://pypi.org/pypi/PySide6-Essentials/6.12.1/json
- https://pypi.org/pypi/shiboken6/6.12.1/json

A fresh install checks these hashes. An already installed package is not
revalidated by an ordinary pip install; use a separate fresh environment or
force reinstall if verification of the downloaded wheel is desired. Hashes
verify the selected artifact, not the absence of vulnerabilities. CI pins
checkout v6.0.2 and setup-python v6.2.0 to their full commit IDs; CI uses
Python 3.14.11. Review and update pins and hashes when upgrading dependencies.

## Recovery and privacy

The existing archive schema is retained. Limits: 64 MiB library JSON, 16 MiB
manifest, 32 MiB per legacy cover entry, 4 GiB total library payload, 100,000
entries and 64 MiB central directory. Archives with disallowed entries or sizes
are rejected before replacing live records. Large legacy archives can require
manual recovery using a trusted copy; no automatic deletion or conversion is
performed by the upgrade. Backup cover bytes are treated as opaque recovery
content and only the guarded display path decodes images. SHA-256 detects
integrity mismatches but does not authenticate the sender. Restore only trusted
backups. Local JSON and ZIP files remain unencrypted; OS account permissions,
full-disk encryption and trusted offline backups are the appropriate protections
against local access. Keep Defender enabled and do not run as administrator.

3.7.2 validates known fields in active and deleted books, journals, reading
sessions and reading goals before publishing a snapshot. Missing optional fields,
legacy scalar journal text, numeric ISBN/year values, and unknown valid JSON
fields remain supported. JSON parsing is bounded to 100 levels of nesting,
UTF-8 (optional BOM), finite numbers and unique object keys. Invalid legacy
records may require repair of a copy or restoring a valid backup, not silent
conversion. Dynamic tooltips are escaped for Qt rich-text rendering. Common
local-path checks reject network/device paths, symlinks and Windows reparse
points in sensitive library/cover/backup/cleanup paths; this can reject mapped,
cloud-synced or linked directories. Use ordinary local files. These checks do
not eliminate races with an attacker who already controls the local account.
Git ignore rules reduce accidental sharing of common root-level exports and
backup paths, but do not protect every possible file or erase Git history.

## Optional dependency scan (development only)

From the project directory, install the free pip-audit utility into a separate
virtual environment. It contacts a public vulnerability database with package
names and versions, not library files. It cannot guarantee that bundled native
Qt/OpenSSL libraries or Python itself have no vulnerabilities; also consult
upstream security advisories. A clean `pip check` is not a vulnerability audit.

```bash
py -3.14 -m venv .security-audit
./.security-audit/Scripts/python.exe -m pip install pip-audit
./.security-audit/Scripts/python.exe -m pip_audit -r requirements.txt
```

## Validation status

The 3.7.1 user-reported Windows run with Python 3.14.11 / Qt 6.12.1 passed
250/250 tests, native Windows menu tests (2/2), and pip-audit reported no known
vulnerabilities for the scanned requirements.

3.7.2 adds 22 regression tests (21 non-Qt, one Qt). The authoring Linux
Python 3.13.5 environment without PySide6 ran 272 tests: 216 passed, 56 were
skipped, zero failures/errors. Structural localization audit and Python
compilation passed. The strict gate correctly rejects this incomplete runtime.
Windows validation with the pinned environment, a fresh hash-verified install,
real public HTTPS download, native GUI/manual migration and recovery checks,
performance and CI evidence are still required. Network tests use mock replies;
Windows reparse-point tests simulate the file attribute. These tests do not
certify the native image decoder, actual junction behavior or all attack paths.
