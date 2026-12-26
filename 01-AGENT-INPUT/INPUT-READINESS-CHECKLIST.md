# INPUT READINESS CHECKLIST (DoR Operator — IssueTrack Lite v2 POC)

## A. Kelengkapan dokumen (`01-AGENT-INPUT/`)
- [x] `01-PRODUCT-SPEC.md` — visi + scope in/out eksplisit + aturan bisnis
- [x] `02-REQUIREMENTS-AND-AC.md` — 41 AC testable, format Gherkin per blok, ID stabil (`AC-1.1`..`AC-7.3`)
- [x] `03-SECURITY-AND-NFR.md` — SEC-001..033 + NFR-001..010 berangka & berunit terukur
- [x] `04-TECHNICAL-CONSTRAINTS.md` — Python 3.12 + FastAPI + SQLite + versi di-pin + larangan `.pyc`/`.db`
- [x] `05-PUBLIC-AGENT-INSTRUCTIONS.md` — alur otonom + larangan mutlak + DoD
- [x] `06-API-CONTRACT-REFERENCE.md` — seluruh endpoint + kolom auth (`public`/`bearer`/`admin`) eksplisit
- [x] `UAT-SCENARIOS.md` — 8 skenario UAT mencakup 100% ID `AC-1.1`..`AC-7.3`
- [x] `manifest-agent-input.sha256` — dibuat ulang setelah lolos `doc_gate.py`

## B. Konsistensi lintas dokumen
- [x] Tidak ada kontradiksi antar dokumen (seluruh aturan v0.2.0 terjaga utuh)
- [x] Semua AC terpetakan ke endpoint kontrak dan skenario UAT
- [x] Tidak ada secret nyata maupun placeholder sisa di dokumen mana pun
