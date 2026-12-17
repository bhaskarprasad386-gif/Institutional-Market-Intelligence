"""Require explicit immutable provenance for external OHLC and benchmark CSVs.

Manifest is a local audit contract, not independent proof that corporate
actions were correctly adjusted. The operator must independently verify source.
"""
import hashlib
import json
from pathlib import Path

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

def verify_manifest(manifest_path, stock_csv, benchmark_csv, *, symbol):
    manifest=json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    errors=[]
    if manifest.get("schema_version")!=1:
        errors.append("UNSUPPORTED_MANIFEST_SCHEMA")
    if manifest.get("symbol")!=symbol:
        errors.append("SYMBOL_MISMATCH")
    for label,path in (("stock",stock_csv),("benchmark",benchmark_csv)):
        entry=manifest.get(label)
        if not isinstance(entry,dict):
            errors.append(label.upper()+"_PROVENANCE_MISSING")
            continue
        if not isinstance(entry.get("source_url"),str) or not entry["source_url"].strip():
            errors.append(label.upper()+"_SOURCE_MISSING")
        if not isinstance(entry.get("retrieved_at"),str) or not entry["retrieved_at"].strip():
            errors.append(label.upper()+"_RETRIEVAL_MISSING")
        expected=entry.get("sha256")
        if not isinstance(expected,str) or len(expected)!=64:
            errors.append(label.upper()+"_HASH_MISSING")
        elif sha256(path)!=expected.lower():
            errors.append(label.upper()+"_HASH_MISMATCH")
    adjustment=manifest.get("corporate_actions")
    if not isinstance(adjustment,dict) or adjustment.get("verified") is not True:
        errors.append("CORPORATE_ACTION_VERIFICATION_MISSING")
    elif not adjustment.get("verification_reference"):
        errors.append("CORPORATE_ACTION_REFERENCE_MISSING")
    return {"eligible":not errors,"errors":errors,"symbol":symbol,
            "limitations":"Manifest declarations and hashes do not independently prove adjustment correctness."}
