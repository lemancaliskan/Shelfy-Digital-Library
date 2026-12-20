# Shelfy 3.7.1 — Security notes

Shelfy is a local-first desktop application, not a network service. This update
reduces attack surface; it is not a penetration-test certificate or a guarantee
against future vulnerabilities.

## Updated runtime

Use a fresh project virtual environment with standard, 64-bit CPython 3.14.11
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
  environment HTTP proxy, bounded response body and socket timeout. The elapsed
  timeout is checked between operations; OS DNS and individual protocol operations
  can take longer. Some sites that require proxies or nonstandard ports will not work.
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

20 new regression tests (18 independent of Qt, 2 Qt-specific). In the authoring
Linux environment with Python 3.13.5 and no PySide6, 195 of 250 tests passed and
55 Qt tests were skipped. The strict release gate correctly rejects that
runtime. A live public HTTPS request, native Windows GUI testing with Qt 6.12.1,
current dependency audit, CI and EXE smoke testing are still required. Network
regression tests use mock replies only. The current implementation does not
claim to sandbox the native image decoder or defend against an attacker who
already controls the local account.
