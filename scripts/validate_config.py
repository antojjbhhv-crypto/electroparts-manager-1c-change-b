#!/usr/bin/env python3
"""Structural validation of the ElectroParts Manager Change B package.

This is a static repository check, not a 1C:Enterprise runtime test. It
verifies XML well-formedness, package manifest hashes, required metadata
objects and the documented dual structure of the Wareneingang document.
"""

from __future__ import annotations

import hashlib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config-xml"
MANIFEST = ROOT / "MANIFEST_SHA256.txt"
MD_NS = "http://v8.1c.ru/8.3/MDClasses"
NS = {"md": MD_NS}

REQUIRED = [
    "Configuration.xml",
    "AccumulationRegisters/Bestaende.xml",
    "Catalogs/Komponenten.xml",
    "Catalogs/Lieferanten.xml",
    "DataProcessors/Korrektur.xml",
    "DataProcessors/Korrektur/Ext/ObjectModule.bsl",
    "DataProcessors/Korrektur/Forms/Форма.xml",
    "Documents/Verbrauch.xml",
    "Documents/Wareneingang.xml",
    "Ext/ManagedApplicationModule.bsl",
    "InformationRegisters/KorrekturJournal.xml",
    "Roles/Korrektur.xml",
    "Roles/Korrektur/Ext/Rights.xml",
    "Subsystems/Lager.xml",
]


def text(element: ET.Element | None) -> str:
    return "" if element is None or element.text is None else element.text.strip()


def names(parent: ET.Element | None, path: str) -> set[str]:
    if parent is None:
        return set()
    return {text(node) for node in parent.findall(path, NS)}


def main() -> int:
    errors: list[str] = []

    for relative in REQUIRED:
        if not (CONFIG / relative).is_file():
            errors.append(f"missing file: config-xml/{relative}")

    xml_files = sorted(CONFIG.rglob("*.xml"))
    for xml_file in xml_files:
        try:
            ET.parse(xml_file)
        except ET.ParseError as exc:
            errors.append(f"invalid XML {xml_file.relative_to(ROOT)}: {exc}")

    if MANIFEST.is_file():
        entries = 0
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            digest, _, relative = line.partition("  ")
            path = ROOT / relative.strip()
            entries += 1
            if not path.is_file():
                errors.append(f"manifest entry missing: {relative}")
                continue
            raw = path.read_bytes()
            actual = hashlib.sha256(raw).hexdigest()
            if actual != digest:
                # Git checkouts on Windows may convert LF to CRLF; hashes in the
                # manifest were computed over LF text files.
                normalized = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
                if normalized != digest:
                    errors.append(f"manifest hash mismatch: {relative}")
        if entries == 0:
            errors.append("manifest is empty")
    else:
        errors.append("MANIFEST_SHA256.txt is missing")

    wareneingang = CONFIG / "Documents" / "Wareneingang.xml"
    if wareneingang.is_file():
        document = ET.parse(wareneingang).getroot().find("md:Document", NS)
        attributes = names(
            document, "md:ChildObjects/md:Attribute/md:Properties/md:Name"
        )
        tabulars = names(
            document, "md:ChildObjects/md:TabularSection/md:Properties/md:Name"
        )
        if not {"Komponenten", "Menge"} <= attributes:
            errors.append("Wareneingang header attributes Komponenten/Menge are missing")
        if "Компоненты" not in tabulars:
            errors.append("Wareneingang tabular section Компоненты is missing")
        section = document.find(
            "md:ChildObjects/md:TabularSection/md:ChildObjects"
            "/md:Attribute/md:Properties/md:Name",
            NS,
        ) if document is not None else None
        if text(section) != "Komponente":
            # fall back to a direct scan of the tabular section attributes
            row_attributes = names(
                document,
                "md:ChildObjects/md:TabularSection/md:ChildObjects"
                "/md:Attribute/md:Properties/md:Name",
            )
            if not {"Komponente", "Menge"} <= row_attributes:
                errors.append("Wareneingang tabular rows must define Komponente and Menge")

    rights = CONFIG / "Roles" / "Korrektur" / "Ext" / "Rights.xml"
    if rights.is_file():
        rights_text = rights.read_text(encoding="utf-8")
        if "<name>Posting</name>" not in rights_text:
            errors.append("Korrektur role must grant Posting")
        if "Verrauch" in rights_text:
            errors.append("Korrektur role contains the Verrauch typo")

    module = CONFIG / "DataProcessors" / "Korrektur" / "Ext" / "ObjectModule.bsl"
    if module.is_file():
        module_text = module.read_text(encoding="utf-8")
        for marker in ("Документы.Wareneingang", "Документы.Verbrauch", "KorrekturJournal"):
            if marker not in module_text:
                errors.append(f"Korrektur module does not reference {marker}")

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(f"OK: {len(xml_files)} XML files parsed, manifest and structure checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
