"""
Addendum Version Intelligence Service (§13)

Core functions:
  - detect_changes: compare two versions and identify what changed
  - create_version_snapshot: create a version record from current document state
  - compare_boq_versions: compare BoQ items across versions
  - detect_addendum: determine if a new document is an addendum
  - rerun_required: check which re-runs are needed (compliance, pricing, risk)

Business rules:
  - Conflicts surfaced, never silently resolved (§7 rule 3)
  - Every change stores evidence (field, old_value, new_value, confidence, source)
  - Auto re-run compliance/pricing/risk on relevant changes
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Result structures
# ---------------------------------------------------------------------------

@dataclass
class ChangeDetail:
    change_type: str           # CLOSING_DATE, BOQ_QUANTITY, SPECIFICATION, etc.
    field: str                 # human-readable field name
    old_value: str | None
    new_value: str | None
    confidence: float          # 0.0 – 1.0
    source_document: str | None = None
    source_page: int | None = None
    source_section: str | None = None
    boq_item_id: str | None = None
    is_conflict: bool = False
    conflict_details: str | None = None
    action_required: str = "NONE"

    def to_dict(self) -> dict[str, Any]:
        return {
            "change_type": self.change_type,
            "field": self.field,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "confidence": self.confidence,
            "source_document": self.source_document,
            "source_page": self.source_page,
            "source_section": self.source_section,
            "boq_item_id": self.boq_item_id,
            "is_conflict": self.is_conflict,
            "conflict_details": self.conflict_details,
            "action_required": self.action_required,
        }


@dataclass
class DiffResult:
    tender_id: uuid.UUID
    from_version: int
    to_version: int
    changes: list[ChangeDetail] = field(default_factory=list)
    requires_compliance_rerun: bool = False
    requires_pricing_rerun: bool = False
    requires_risk_rerun: bool = False
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tender_id": str(self.tender_id),
            "from_version": self.from_version,
            "to_version": self.to_version,
            "changes": [c.to_dict() for c in self.changes],
            "requires_compliance_rerun": self.requires_compliance_rerun,
            "requires_pricing_rerun": self.requires_pricing_rerun,
            "requires_risk_rerun": self.requires_risk_rerun,
            "summary": self.summary,
            "rule": "Conflicts surfaced, never silently resolved (§13). Re-run compliance/pricing/risk manually or auto.",
        }


# ---------------------------------------------------------------------------
# Change detection
# ---------------------------------------------------------------------------

def detect_closing_date_change(
    old_value: str | None,
    new_value: str | None,
    source_doc: str | None = None,
) -> ChangeDetail | None:
    """Detect changes to closing date."""
    if old_value == new_value:
        return None
    return ChangeDetail(
        change_type="CLOSING_DATE",
        field="Closing Date",
        old_value=old_value,
        new_value=new_value,
        confidence=0.95,
        source_document=source_doc,
        action_required="REVIEW",
        is_conflict=True,
        conflict_details=f"Closing date changed from '{old_value}' to '{new_value}'. Use addendum as latest.",
    )


def detect_boq_quantity_change(
    item_number: str,
    description: str,
    old_qty: float | None,
    new_qty: float | None,
    boq_item_id: str | None = None,
    source_document: str | None = None,
) -> ChangeDetail | None:
    """Detect BoQ quantity changes (e.g. 50 → 75)."""
    if old_qty == new_qty:
        return None
    return ChangeDetail(
        change_type="BOQ_QUANTITY",
        field=f"BoQ Item {item_number}: {description}",
        old_value=str(old_qty) if old_qty is not None else None,
        new_value=str(new_qty) if new_qty is not None else None,
        confidence=0.85,
        source_document=source_document,
        boq_item_id=boq_item_id,
        action_required="REPRICE",
    )


def detect_spec_change(
    field_name: str,
    old_value: str | None,
    new_value: str | None,
    source_document: str | None = None,
    source_section: str | None = None,
) -> ChangeDetail | None:
    """Detect specification changes."""
    if old_value == new_value:
        return None
    if not old_value and not new_value:
        return None
    return ChangeDetail(
        change_type="SPECIFICATION",
        field=field_name,
        old_value=old_value,
        new_value=new_value,
        confidence=0.80,
            source_document=source_document,
            source_section=source_section,
        action_required="RECOMPLY",
    )


def compare_versions(
    tender_id: uuid.UUID,
    from_evidence: dict[str, Any],
    to_evidence: dict[str, Any],
    from_version: int = 1,
    to_version: int = 2,
    source_document: str | None = None,
) -> DiffResult:
    """Compare two version evidence snapshots and return detected changes.

    evidence format: {"field_name": {"value": ..., "confidence": ..., "page": ..., "section": ...}}
    """
    result = DiffResult(
        tender_id=tender_id,
        from_version=from_version,
        to_version=to_version,
    )

    all_fields = set(list(from_evidence.keys()) + list(to_evidence.keys()))

    for field_name in all_fields:
        old_entry = from_evidence.get(field_name, {}) or {}
        new_entry = to_evidence.get(field_name, {}) or {}

        old_val = str(old_entry.get("value", "")) if old_entry.get("value") is not None else None
        new_val = str(new_entry.get("value", "")) if new_entry.get("value") is not None else None
        confidence = new_entry.get("confidence", 0.8) or 0.8

        # Detect closing date changes
        if "closing" in field_name.lower() and "date" in field_name.lower():
            change = detect_closing_date_change(old_val, new_val, source_document)
            if change:
                change.confidence = confidence
                result.changes.append(change)
                result.requires_compliance_rerun = True
                result.requires_risk_rerun = True

        # Detect specification changes
        elif "spec" in field_name.lower() or "requirement" in field_name.lower():
            change = detect_spec_change(field_name, old_val, new_val, source_document)
            if change:
                change.confidence = confidence
                result.changes.append(change)
                result.requires_compliance_rerun = True

        # Generic field change detection
        elif old_val != new_val and (old_val or new_val):
            result.changes.append(ChangeDetail(
                change_type="OTHER",
                field=field_name,
                old_value=old_val,
                new_value=new_val,
                confidence=confidence,
                source_document=source_document,
                action_required="REVIEW",
            ))

    # Build summary
    if result.changes:
        parts = [f"{len(result.changes)} change(s) detected"]
        change_types = set(c.change_type for c in result.changes)
        if "CLOSING_DATE" in change_types:
            parts.append("closing date changed")
        if "BOQ_QUANTITY" in change_types:
            parts.append("BoQ quantities changed")
        if "SPECIFICATION" in change_types:
            parts.append("specifications revised")
        result.summary = "; ".join(parts)
    else:
        result.summary = "No changes detected between versions"

    return result


def compare_boq_items(
    tender_id: uuid.UUID,
    old_items: list[Any],
    new_items: list[Any],
    source_document: str | None = None,
) -> DiffResult:
    """Compare BoQ items across two versions."""
    result = DiffResult(
        tender_id=tender_id,
        from_version=1,
        to_version=2,
    )

    # Build lookup by item_number
    old_by_number = {}
    for item in old_items:
        key = item.item_number or str(item.id)
        old_by_number[key] = item

    new_by_number = {}
    for item in new_items:
        key = item.item_number or str(item.id)
        new_by_number[key] = item

    # Check for modified items
    for key in set(list(old_by_number.keys()) + list(new_by_number.keys())):
        old_item = old_by_number.get(key)
        new_item = new_by_number.get(key)

        if old_item and new_item:
            # Compare quantity
            old_qty = float(old_item.quantity) if old_item.quantity is not None else None
            new_qty = float(new_item.quantity) if new_item.quantity is not None else None
            if old_qty != new_qty:
                change = detect_boq_quantity_change(
                    item_number=key,
                    description=old_item.description or "",
                    old_qty=old_qty,
                    new_qty=new_qty,
                    boq_item_id=str(old_item.id),
                    source_document=source_document,
                )
                if change:
                    result.changes.append(change)
                    result.requires_pricing_rerun = True

            old_spec = old_item.specification or ""
            new_spec = new_item.specification or ""
            if old_spec != new_spec:
                spec_change = detect_spec_change(
                    field_name=f"Spec for item {key}",
                    old_value=old_spec,
                    new_value=new_spec,
                    source_document=source_document,
                )
                if spec_change:
                    result.changes.append(spec_change)
                    result.requires_compliance_rerun = True

        elif old_item and not new_item:
            # Item removed
            result.changes.append(ChangeDetail(
                change_type="BOQ_REMOVED",
                field=f"Item {key}: {old_item.description}",
                old_value="present",
                new_value="removed",
                confidence=0.9,
                source_document=source_document,
                boq_item_id=str(old_item.id),
                action_required="REPRICE",
            ))
            result.requires_pricing_rerun = True

        elif not old_item and new_item:
            # Item added
            result.changes.append(ChangeDetail(
                change_type="BOQ_ADDED",
                field=f"Item {key}: {new_item.description}",
                old_value="absent",
                new_value="added",
                confidence=0.9,
                source_document=source_document,
                boq_item_id=str(new_item.id),
                action_required="REPRICE",
            ))
            result.requires_pricing_rerun = True

    result.summary = f"{len(result.changes)} BoQ change(s) detected" if result.changes else "No BoQ changes"
    return result


def determine_addendum_type(document: Any) -> str:
    """Heuristic to determine if a document is likely an addendum."""
    filename = (document.filename or "").lower()

    if "addendum" in filename:
        return "ADDENDUM"
    if "add" in filename:
        return "ADDENDUM"
    if "correction" in filename:
        return "CORRECTION"
    if "clarif" in filename:
        return "CLARIFICATION"
    if "amendment" in filename:
        return "AMENDMENT"
    if "extension" in filename:
        return "EXTENSION"

    # Check document_type if set
    doc_type = (document.document_type or "").lower()
    if "addendum" in doc_type:
        return "ADDENDUM"

    # Default: treat as initial tender document
    return "INITIAL"


def create_version_snapshot(
    tender_id: uuid.UUID,
    document: Any,
    version: int,
    evidence: dict[str, Any] | None = None,
    change_type: str = "INITIAL",
    change_summary: str | None = None,
) -> dict[str, Any]:
    """Create a version snapshot dict for DB insertion."""
    evidence_json = json.dumps(evidence) if evidence else None

    return {
        "tender_id": tender_id,
        "document_id": document.id,
        "version": version,
        "filename": document.filename,
        "hash_sha256": document.hash_sha256,
        "document_type": document.document_type,
        "evidence_json": evidence_json,
        "page_count": document.page_count,
        "ocr_confidence": float(document.ocr_confidence) if document.ocr_confidence else None,
        "file_size_bytes": document.size_bytes,
        "change_type": change_type,
        "change_summary": change_summary,
        "detected_by": "SYSTEM",
    }
