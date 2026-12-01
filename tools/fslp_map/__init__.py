#!/usr/bin/env python3
"""fslp-map: a searchable dependency map of a Salesforce DX project.

Parses Apex, triggers, Flow XML, Lightning web components, objects, fields,
formulas, validation rules, permission sets, custom metadata records and the
2GP package directories in sfdx-project.json. Writes the map to .fslp/ in the
project, refreshes it incrementally from file hashes before every query, and
answers impact, search and explain questions from the terminal or a
self-contained HTML viewer.

The parser is static and deterministic. It reports what the source shows,
marks references it inferred or found only in strings, and flags behavior
that depends on org configuration or managed-package internals, so a person
or an agent knows what still needs an org check.

Standard library only. Python 3.9 or later.
"""

import argparse
import fnmatch
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
DATA_DIR = ".fslp"
GRAPH_FILE = "graph.json"
CACHE_FILE = "cache.json"
HERE = Path(__file__).resolve().parent
PROCESS_FILE_CANDIDATES = [HERE / "fsl-processes.json"]

# Standard relationships used to resolve paths such as
# WorkOrder.MaintenancePlan.Visit_Window_Days__c. Custom lookups are read
# from the project's field metadata instead. Unknown paths stay unresolved
# and are reported as such, never guessed.
STANDARD_RELATIONSHIPS = {
    ("WorkOrder", "MaintenancePlan"): "MaintenancePlan",
    ("WorkOrder", "Asset"): "Asset",
    ("WorkOrder", "Account"): "Account",
    ("WorkOrder", "Contact"): "Contact",
    ("WorkOrder", "Case"): "Case",
    ("WorkOrder", "WorkType"): "WorkType",
    ("WorkOrder", "ServiceTerritory"): "ServiceTerritory",
    ("WorkOrder", "ParentWorkOrder"): "WorkOrder",
    ("WorkOrder", "RootWorkOrder"): "WorkOrder",
    ("WorkOrder", "Location"): "Location",
    ("WorkOrder", "Owner"): "User",
    ("WorkOrderLineItem", "WorkOrder"): "WorkOrder",
    ("WorkOrderLineItem", "Asset"): "Asset",
    ("WorkOrderLineItem", "WorkType"): "WorkType",
    ("WorkOrderLineItem", "MaintenancePlan"): "MaintenancePlan",
    ("ServiceAppointment", "ServiceTerritory"): "ServiceTerritory",
    ("ServiceAppointment", "WorkType"): "WorkType",
    ("ServiceAppointment", "Account"): "Account",
    ("ServiceAppointment", "Contact"): "Contact",
    ("MaintenancePlan", "WorkType"): "WorkType",
    ("MaintenancePlan", "Account"): "Account",
    ("MaintenancePlan", "Location"): "Location",
    ("MaintenancePlan", "ServiceContract"): "ServiceContract",
    ("MaintenanceAsset", "MaintenancePlan"): "MaintenancePlan",
    ("MaintenanceAsset", "Asset"): "Asset",
    ("MaintenanceAsset", "WorkType"): "WorkType",
    ("MaintenanceWorkRule", "ParentMaintenancePlan"): "MaintenancePlan",
    ("MaintenanceWorkRule", "ParentMaintenanceRecord"): "MaintenanceAsset",
    ("MaintenanceWorkRule", "WorkType"): "WorkType",
    ("AssignedResource", "ServiceAppointment"): "ServiceAppointment",
    ("AssignedResource", "ServiceResource"): "ServiceResource",
    ("ServiceResource", "RelatedRecord"): "User",
    ("ServiceTerritoryMember", "ServiceTerritory"): "ServiceTerritory",
    ("ServiceTerritoryMember", "ServiceResource"): "ServiceResource",
    ("ProductConsumed", "WorkOrder"): "WorkOrder",
    ("ProductConsumed", "WorkOrderLineItem"): "WorkOrderLineItem",
    ("ProductConsumed", "ProductItem"): "ProductItem",
    ("ProductRequired", "Product2"): "Product2",
    ("ProductItem", "Location"): "Location",
    ("ProductItem", "Product2"): "Product2",
    ("Asset", "Account"): "Account",
    ("Asset", "Product2"): "Product2",
    ("Asset", "Location"): "Location",
    ("Case", "Account"): "Account",
}
CHILD_RELATIONSHIPS = {
    ("MaintenancePlan", "MaintenanceAssets"): "MaintenanceAsset",
    ("MaintenancePlan", "MaintenanceWorkRules"): "MaintenanceWorkRule",
    ("MaintenancePlan", "WorkOrders"): "WorkOrder",
    ("WorkOrder", "WorkOrderLineItems"): "WorkOrderLineItem",
    ("WorkOrder", "ServiceAppointments"): "ServiceAppointment",
    ("WorkOrder", "ProductsConsumed"): "ProductConsumed",
    ("WorkOrder", "ProductsRequired"): "ProductRequired",
    ("ServiceAppointment", "ServiceResources"): "AssignedResource",
    ("ServiceTerritory", "Members"): "ServiceTerritoryMember",
}
# Polymorphic lookups: the target depends on the record, so the map stops.
POLYMORPHIC = {("ServiceAppointment", "ParentRecord"), ("WorkOrder", "Owner")}

SOQL_KEYWORDS = {
    "select", "from", "where", "and", "or", "not", "in", "like", "limit", "order", "by",
    "asc", "desc", "nulls", "first", "last", "group", "having", "offset", "for", "update",
    "view", "reference", "with", "security_enforced", "user_mode", "system_mode", "includes",
    "excludes", "null", "true", "false", "typeof", "when", "then", "else", "end", "count",
    "count_distinct", "sum", "avg", "min", "max", "format", "tolabel", "convertcurrency",
    "calendar_month", "calendar_year", "day_only", "fiscal_year", "today", "yesterday",
    "tomorrow", "this_week", "last_week", "next_week", "this_month", "last_month", "next_month",
    "using", "scope", "all", "rows", "distance", "geolocation", "fields", "standard", "custom",
}
APEX_KEYWORDS = {
    "public", "private", "global", "protected", "static", "final", "void", "class", "interface",
    "enum", "extends", "implements", "virtual", "abstract", "override", "with", "without",
    "inherited", "sharing", "return", "new", "if", "else", "for", "while", "do", "try", "catch",
    "finally", "throw", "this", "super", "null", "true", "false", "trigger", "on", "insert",
    "update", "delete", "upsert", "undelete", "merge", "testmethod", "transient", "webservice",
    "string", "integer", "decimal", "double", "long", "boolean", "date", "datetime", "time",
    "id", "object", "sobject", "list", "set", "map", "blob", "system", "database", "schema",
    "trigger", "before", "after", "break", "continue", "instanceof", "switch", "when",
}
FIELD_TOKEN = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*__(?:c|r|mdt|e|x|b|s|kav))\b")
NAMESPACED = re.compile(r"\b([A-Za-z][A-Za-z0-9]*)__[A-Za-z0-9_]+__(?:c|r|mdt|e)\b")
SALESFORCE_ID = re.compile(r"'([a-zA-Z0-9]{15}|[a-zA-Z0-9]{18})'")
KNOWN_OBJECT_HINT = {(o, "") for o in {o for pair in STANDARD_RELATIONSHIPS for o in pair[:1]} | set(STANDARD_RELATIONSHIPS.values())}

# How a reference fails when the referenced field or class is renamed.
# Kept short and generic; skills explain the details with official sources.
BREAK_MODES = {
    "compile": "Checked by the platform at deploy or save: the old API name stops the deploy, compile or flow activation.",
    "schema-import": "Lightning @salesforce/schema import: Salesforce verifies the field, blocks its deletion and cascades renames made in the org into the component.",
    "runtime": "Built from a string at run time: nothing checks it at deploy, it fails only when this code path runs.",
    "access": "Grants access to this exact field or class: a new or renamed one needs its own grant.",
    "config": "Value stored in configuration records: update the record in every org, not only in source.",
}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def strip_ns(tag):
    return tag.split("}", 1)[-1]


def line_of(text, index):
    return text.count("\n", 0, max(index, 0)) + 1


def find_line(text, needle, start=0):
    idx = text.find(needle, start)
    return line_of(text, idx) if idx >= 0 else 1


def snippet(text, line):
    lines = text.splitlines()
    if 1 <= line <= len(lines):
        return lines[line - 1].strip()[:160]
    return ""


def lower_first(name):
    return name[:1].lower() + name[1:] if name else name


def kebab_to_camel(name):
    parts = name.split("-")
    return parts[0] + "".join(p[:1].upper() + p[1:] for p in parts[1:])


def is_custom(name):
    return bool(re.search(r"__(c|mdt|e|x|b|kav)$", name))


def namespace_of(name):
    m = re.match(r"^([A-Za-z][A-Za-z0-9]*)__[A-Za-z0-9_]+__(?:c|r|mdt|e)$", name)
    return m.group(1) if m else None


# --------------------------------------------------------------------------
# Apex lexer: separates code, comments and string literals so that tokens in
# comments are ignored and tokens in strings are reported as dynamic.
# --------------------------------------------------------------------------

def split_apex(text):
    """Return (code_with_blanks, strings) where comments and strings are
    replaced by spaces of the same length, and strings is a list of
    (start_index, value)."""
    out = []
    strings = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        elif c == "'":
            j = i + 1
            buf = []
            while j < n and text[j] != "'":
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                    continue
                buf.append(text[j])
                j += 1
            strings.append((i, "".join(buf)))
            out.append("'" + " " * (min(j, n - 1) - i - 1) + "'" if j < n else " " * (j - i))
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out), strings


# --------------------------------------------------------------------------
# Parsers. Each returns a "facts" dict cached per file:
#   nodes: [{id, type, name, line, attrs, flags}]
#   refs:  [{src, kind, target, line, evidence, confidence, mode, flags, access}]
# target uses symbolic names resolved at link time:
#   ("field", "Obj.Field") ("object", "Obj") ("apex", "Class")
#   ("apexmethod", "Class.method") ("flow", "Name") ("lwc", "name")
#   ("fieldname", "Field__c")  unqualified custom field name
#   ("path", "Obj|Rel.Rel.Field") relationship path from a base object
# --------------------------------------------------------------------------

def parse_soql(query, base_line, text_lines_offset=0):
    """Extract (from_object, [field paths]) pairs from a SOQL string,
    including subqueries. Paths are relative to the FROM object."""
    results = []
    q = re.sub(r"'(?:\\.|[^'])*'", " ", re.sub(r"\s+", " ", query))
    # Pull subqueries out first: (SELECT ... FROM ChildRel ...)
    subs = []

    def take_sub(m):
        subs.append(m.group(1))
        return " "

    outer = re.sub(r"\(\s*(select\b[^()]*)\)", take_sub, q, flags=re.I)
    for part, is_sub in [(outer, False)] + [(s, True) for s in subs]:
        m = re.search(r"\bselect\b(.*?)\bfrom\s+([A-Za-z0-9_]+)(.*)$", part, flags=re.I)
        if not m:
            continue
        select_part, from_obj, rest = m.group(1), m.group(2), m.group(3)
        tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", select_part + " " + rest)
        fields = []
        for tok in tokens:
            if tok.lower() in SOQL_KEYWORDS or tok[0] == ":" or re.fullmatch(r"[A-Z][A-Z0-9_]*_[A-Z0-9_]+", tok):
                continue
            fields.append(tok)
        # bind variables (:var) were stripped by the regex above only when
        # attached; remove tokens that directly follow a colon in the text
        binds = set(re.findall(r":\s*([A-Za-z_][A-Za-z0-9_.]*)", part))
        fields = [f for f in fields if f not in binds and not f.split(".")[0] in {b.split(".")[0] for b in binds}]
        results.append({"from": from_obj, "fields": fields, "child": is_sub})
    return results


def parse_apex(rel, text, is_trigger):
    facts = {"nodes": [], "refs": []}
    code, strings = split_apex(text)
    name = Path(rel).stem
    attrs = {}
    flags = []
    if is_trigger:
        m = re.search(r"\btrigger\s+(\w+)\s+on\s+(\w+)\s*\(([^)]*)\)", code, flags=re.I)
        node_id = "trigger:" + (m.group(1) if m else name)
        if m:
            events = [e.strip().lower() for e in m.group(3).split(",") if e.strip()]
            attrs["object"] = m.group(2)
            attrs["events"] = events
            facts["refs"].append({
                "src": node_id, "kind": "triggers_on", "target": ("object", m.group(2)),
                "line": line_of(code, m.start()), "evidence": "trigger on " + m.group(2) + " (" + ", ".join(events) + ")",
                "confidence": "exact", "mode": "compile", "flags": [], "events": events,
            })
        ntype = "apex_trigger"
    else:
        node_id = "apex:" + name
        ntype = "apex_class"
        if re.search(r"@\s*istest\b", code, flags=re.I):
            attrs["is_test"] = True
        sharing = re.search(r"\b(with|without|inherited)\s+sharing\b", code, flags=re.I)
        attrs["sharing"] = sharing.group(0).lower() if sharing else "not declared"
        methods = sorted(set(re.findall(
            r"\b(?:public|global|private|protected)\s+(?:static\s+|override\s+|virtual\s+|abstract\s+)*[\w<>,\s\[\]]+?\s+(\w+)\s*\(",
            code)))
        attrs["methods"] = [m for m in methods if m.lower() not in APEX_KEYWORDS][:200]
        entry = []
        for m in re.finditer(r"@\s*(InvocableMethod|AuraEnabled|RemoteAction|HttpGet|HttpPost|HttpPut|HttpPatch|HttpDelete)\b[^\n]*\n[^\n(]*?(\w+)\s*\(", code, flags=re.I):
            entry.append(m.group(1) + ":" + m.group(2))
        if entry:
            attrs["entry_points"] = entry
        if re.search(r"\bimplements\b[^{]*\b(Queueable|Database\.Batchable|Schedulable)\b", code, flags=re.I):
            attrs["async"] = re.search(r"\b(Queueable|Database\.Batchable|Schedulable)\b", code, flags=re.I).group(1)
    node = {"id": node_id, "type": ntype, "name": node_id.split(":", 1)[1], "line": 1, "attrs": attrs, "flags": flags}
    facts["nodes"].append(node)

    soql_spans = []
    # Static SOQL: [ SELECT ... ]
    for m in re.finditer(r"\[\s*(select\b.*?)\]", code, flags=re.I | re.S):
        soql_spans.append((m.start(), m.end()))
        line = line_of(code, m.start())
        for q in parse_soql(m.group(1), line):
            add_soql_refs(facts, node_id, q, line, "exact", "compile", text)
    # SOQL in string literals (dynamic SOQL)
    dynamic_query = re.search(r"Database\.(query|queryWithBinds|countQuery|getQueryLocator)\s*\(", code, flags=re.I)
    if dynamic_query:
        flags.append("dynamic")
        node["attrs"]["dynamic_soql"] = True
    for start, value in strings:
        line = line_of(text, start)
        if re.search(r"\bselect\b.*\bfrom\b", value, flags=re.I):
            for q in parse_soql(value, line):
                add_soql_refs(facts, node_id, q, line, "string", "runtime", text, dynamic=True)
            continue
        # Field or object names written as strings: sObject.get('X__c'),
        # Schema lookups, field lists, custom metadata driven names.
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)?", value):
            if "." in tok:
                obj, fld = tok.split(".", 1)
                if FIELD_TOKEN.fullmatch(fld) or FIELD_TOKEN.fullmatch(obj):
                    facts["refs"].append(ref(node_id, "references_field", ("field", tok), line, text, "string", "runtime", ["dynamic"]))
            elif FIELD_TOKEN.fullmatch(tok) and not tok.endswith("__r"):
                kind = "references_object" if re.search(r"__(mdt|e)$", tok) else "references_field"
                tgt = ("object", tok) if kind == "references_object" else ("fieldname", tok)
                facts["refs"].append(ref(node_id, kind, tgt, line, text, "string", "runtime", ["dynamic"]))
        if re.fullmatch(r"[0-9a][0-9A-Za-z]{14}(?:[0-9A-Za-z]{3})?", value) and re.search(r"[A-Za-z]", value) and re.search(r"\d{3}", value):
            facts["refs"].append({
                "src": node_id, "kind": "hardcoded_id", "target": ("org", value[:3]), "line": line,
                "evidence": snippet(text, line), "confidence": "string", "mode": "config", "flags": ["org_config"],
            })

    # Code outside SOQL brackets
    outside = list(code)
    for a, b in soql_spans:
        for k in range(a, b):
            if outside[k] != "\n":
                outside[k] = " "
    outside = "".join(outside)

    # Schema tokens: Obj.Field__c / Schema.Obj.Field__c / SObjectType.Obj.fields.Field__c
    for m in re.finditer(r"\b(?:Schema\.)?(?:SObjectType\.)?([A-Za-z][A-Za-z0-9_]*)\.(?:fields\.)?([A-Za-z][A-Za-z0-9_]*__c)\b", outside):
        facts["refs"].append(ref(node_id, "references_field", ("qualified", m.group(1) + "." + m.group(2)),
                                 line_of(outside, m.start()), text, "inferred", "compile", []))
    # Bare custom field tokens: record.Field__c, obj.Rel__r.Field__c
    for m in FIELD_TOKEN.finditer(outside):
        tok = m.group(1)
        if tok.endswith("__r") or namespace_of(tok):
            continue
        prev = outside[max(0, m.start() - 1):m.start()]
        line = line_of(outside, m.start())
        if re.search(r"__(mdt|e|x|b|kav)$", tok):
            facts["refs"].append(ref(node_id, "uses_type", ("object", tok), line, text, "exact", "compile", []))
            continue
        after = outside[m.end():m.end() + 6]
        writes = bool(re.match(r"\s*=[^=]", after))
        target = ("fieldname", tok) if prev == "." else ("custom?", tok)
        facts["refs"].append(ref(node_id, "writes_field" if writes else "references_field", target,
                                 line, text, "inferred", "compile", []))
    # Managed-package namespaces: FSL.ScheduleService, ns__Obj__c
    for m in re.finditer(r"\b(FSL)\.(\w+)", outside):
        facts["refs"].append({
            "src": node_id, "kind": "calls_managed", "target": ("managed", m.group(1) + "." + m.group(2)),
            "line": line_of(outside, m.start()), "evidence": snippet(text, line_of(outside, m.start())),
            "confidence": "exact", "mode": "compile", "flags": ["managed"],
        })
    for m in NAMESPACED.finditer(outside):
        facts["refs"].append(ref(node_id, "references_managed", ("managed", m.group(0)),
                                 line_of(outside, m.start()), text, "exact", "compile", ["managed"]))
    # DML targets and SObject types in declarations (WorkOrder wo = ...)
    for m in re.finditer(r"\b(insert|update|upsert|delete)\b\s+(\w+)", outside, flags=re.I):
        node["attrs"].setdefault("dml", []).append(m.group(1).lower())
    # Identifiers for class references, resolved at link time against the
    # project's classes.
    idents = {}
    for m in re.finditer(r"\b([A-Z][A-Za-z0-9_]*)\b", outside):
        tok = m.group(1)
        if tok.lower() in APEX_KEYWORDS or tok == node["name"]:
            continue
        idents.setdefault(tok, line_of(outside, m.start()))
    for tok, line in idents.items():
        facts["refs"].append(ref(node_id, "calls", ("apex?", tok), line, text, "exact", "compile", []))
        facts["refs"].append(ref(node_id, "uses_type", ("object?", tok), line, text, "exact", "compile", []))
    node["attrs"]["dml"] = sorted(set(node["attrs"].get("dml", [])))
    if not node["attrs"]["dml"]:
        node["attrs"].pop("dml")
    return facts


def add_soql_refs(facts, node_id, q, line, confidence, mode, text, dynamic=False):
    base = q["from"]
    flags = ["dynamic"] if dynamic else []
    if q["child"]:
        facts["refs"].append(ref(node_id, "references_object", ("childrel", base), line, text, confidence, mode, flags))
        target_base = "@child:" + base
    else:
        facts["refs"].append(ref(node_id, "references_object", ("object", base), line, text, confidence, mode, flags))
        target_base = base
    for f in q["fields"]:
        if f.lower() == base.lower():
            continue
        facts["refs"].append(ref(node_id, "references_field", ("path", target_base + "|" + f), line, text,
                                 confidence, mode, flags))


def ref(src, kind, target, line, text, confidence, mode, flags, **extra):
    r = {"src": src, "kind": kind, "target": target, "line": line, "evidence": snippet(text, line),
         "confidence": confidence, "mode": mode, "flags": list(flags)}
    r.update(extra)
    return r


def xml_root(text):
    try:
        return ET.fromstring(text)
    except ET.ParseError:
        return None


def child_text(el, name):
    for c in el:
        if strip_ns(c.tag) == name:
            return (c.text or "").strip()
    return ""


def children(el, name):
    return [c for c in el if strip_ns(c.tag) == name]


def parse_flow(rel, text):
    name = Path(rel).name.replace(".flow-meta.xml", "")
    node_id = "flow:" + name
    facts = {"nodes": [], "refs": []}
    root = xml_root(text)
    attrs = {}
    node = {"id": node_id, "type": "flow", "name": name, "line": 1, "attrs": attrs, "flags": []}
    facts["nodes"].append(node)
    if root is None:
        node["flags"].append("parse_error")
        return facts
    attrs["process_type"] = child_text(root, "processType")
    attrs["status"] = child_text(root, "status")
    start_obj = None
    for start in children(root, "start"):
        start_obj = child_text(start, "object") or None
        trig = child_text(start, "triggerType")
        rtt = child_text(start, "recordTriggerType")
        if start_obj:
            attrs["object"] = start_obj
        if trig:
            attrs["trigger_type"] = trig
        if rtt:
            attrs["record_trigger_type"] = rtt
        if start_obj and trig in ("RecordBeforeSave", "RecordAfterSave", "RecordBeforeDelete"):
            events = []
            timing = "before" if trig in ("RecordBeforeSave", "RecordBeforeDelete") else "after"
            if trig == "RecordBeforeDelete":
                events = ["before delete"]
            else:
                if rtt in ("Create", "CreateAndUpdate"):
                    events.append(timing + " insert")
                if rtt in ("Update", "CreateAndUpdate"):
                    events.append(timing + " update")
            facts["refs"].append({
                "src": node_id, "kind": "triggers_on", "target": ("object", start_obj),
                "line": find_line(text, "<start>"), "evidence": "record-triggered flow on " + start_obj + " (" + ", ".join(events) + ")",
                "confidence": "exact", "mode": "compile", "flags": [], "events": events,
            })
        for flt in children(start, "filters"):
            fld = child_text(flt, "field")
            if fld and start_obj:
                facts["refs"].append(ref(node_id, "references_field", ("path", start_obj + "|" + fld),
                                         find_line(text, "<field>" + fld + "</field>"), text, "exact", "compile", []))
    # Variables of SObject type
    var_types = {}
    for var in children(root, "variables"):
        vname = child_text(var, "name")
        otype = child_text(var, "objectType")
        if vname and otype:
            var_types[vname] = otype
    # Record elements
    for kind_tag, access in (("recordLookups", "read"), ("recordUpdates", "write"), ("recordCreates", "write"), ("recordDeletes", "write")):
        for el in children(root, kind_tag):
            obj = child_text(el, "object")
            input_ref = child_text(el, "inputReference")
            if not obj and input_ref:
                obj = start_obj if input_ref.startswith("$Record") else var_types.get(input_ref.split(".")[0])
            el_name = child_text(el, "name")
            if obj:
                facts["refs"].append(ref(node_id, "references_object", ("object", obj),
                                         find_line(text, "<name>" + el_name + "</name>"), text, "exact", "compile", []))
            out_ref = child_text(el, "outputReference")
            if kind_tag == "recordLookups" and obj and out_ref:
                var_types.setdefault(out_ref, obj)
            for sub in ("filters", "inputAssignments", "outputAssignments"):
                for a in children(el, sub):
                    fld = child_text(a, "field")
                    if fld and obj:
                        kind = "writes_field" if (sub == "inputAssignments" and access == "write") else "references_field"
                        facts["refs"].append(ref(node_id, kind, ("path", obj + "|" + fld),
                                                 find_line(text, "<field>" + fld + "</field>"), text, "exact", "compile", []))
            for q in children(el, "queriedFields"):
                fld = (q.text or "").strip()
                if fld and obj:
                    facts["refs"].append(ref(node_id, "references_field", ("path", obj + "|" + fld),
                                             find_line(text, "<queriedFields>" + fld), text, "exact", "compile", []))
    # Apex actions, subflows and screen components
    for el in children(root, "actionCalls"):
        atype = child_text(el, "actionType")
        aname = child_text(el, "actionName")
        if atype == "apex" and aname:
            facts["refs"].append(ref(node_id, "calls", ("apex", aname),
                                     find_line(text, "<actionName>" + aname), text, "exact", "compile", []))
        elif aname:
            facts["refs"].append({"src": node_id, "kind": "calls_action", "target": ("action", atype + ":" + aname),
                                  "line": find_line(text, "<actionName>" + aname), "evidence": atype + " action " + aname,
                                  "confidence": "exact", "mode": "compile",
                                  "flags": ["managed"] if atype not in ("apex", "flow") else []})
    for el in children(root, "subflows"):
        fname = child_text(el, "flowName")
        if fname:
            facts["refs"].append(ref(node_id, "embeds", ("flow", fname),
                                     find_line(text, "<flowName>" + fname), text, "exact", "compile", []))
    for m in re.finditer(r"<extensionName>([\w:]+)</extensionName>", text):
        ext = m.group(1)
        if ext.startswith("c:"):
            facts["refs"].append(ref(node_id, "embeds", ("lwc", ext[2:]), line_of(text, m.start()), text, "exact", "compile", []))
        else:
            facts["refs"].append(ref(node_id, "embeds_managed", ("managed", ext), line_of(text, m.start()), text, "exact", "compile", ["managed"]))
    # Merge fields in formulas, templates, conditions and element references
    for m in re.finditer(r"\$Record(?:__Prior)?\.([A-Za-z0-9_.]+)", text):
        if start_obj:
            facts["refs"].append(ref(node_id, "references_field", ("path", start_obj + "|" + m.group(1)),
                                     line_of(text, m.start()), text, "exact", "compile", []))
    for m in re.finditer(r"(?:\{!|<elementReference>|<leftValueReference>)([A-Za-z][A-Za-z0-9_]*)\.([A-Za-z0-9_.]+)", text):
        var, path = m.group(1), m.group(2)
        if var in var_types:
            facts["refs"].append(ref(node_id, "references_field", ("path", var_types[var] + "|" + path),
                                     line_of(text, m.start()), text, "exact", "compile", []))
    return facts


def parse_lwc(rel_dir, files):
    """files: {relative_path: text} for one bundle."""
    name = Path(rel_dir).name
    node_id = "lwc:" + name
    facts = {"nodes": [{"id": node_id, "type": "lwc", "name": name, "line": 1, "attrs": {}, "flags": []}], "refs": []}
    attrs = facts["nodes"][0]["attrs"]
    for rel, text in sorted(files.items()):
        if rel.endswith(".js-meta.xml"):
            attrs["targets"] = re.findall(r"<target>([^<]+)</target>", text)
            attrs["exposed"] = "<isExposed>true</isExposed>" in text
            continue
        if rel.endswith(".js") or rel.endswith(".ts"):
            for m in re.finditer(r"import\s+(\w+)\s+from\s+['\"]@salesforce/schema/([A-Za-z0-9_.]+)['\"]", text):
                tgt = m.group(2)
                line = line_of(text, m.start())
                if "." in tgt:
                    facts["refs"].append(dict(ref(node_id, "references_field", ("path", tgt.split(".", 1)[0] + "|" + tgt.split(".", 1)[1]),
                                                  line, text, "exact", "schema-import", []), file=rel))
                else:
                    facts["refs"].append(dict(ref(node_id, "references_object", ("object", tgt), line, text, "exact", "schema-import", []), file=rel))
            for m in re.finditer(r"['\"]@salesforce/apex/([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)['\"]", text):
                facts["refs"].append(dict(ref(node_id, "calls", ("apexmethod", m.group(1) + "." + m.group(2)),
                                              line_of(text, m.start()), text, "exact", "compile", []), file=rel))
            for m in re.finditer(r"['\"]([A-Z][A-Za-z0-9_]*)\.([A-Za-z][A-Za-z0-9_]*)['\"]", text):
                if not (is_custom(m.group(1)) or is_custom(m.group(2)) or (m.group(1), "") in KNOWN_OBJECT_HINT):
                    continue
                facts["refs"].append(dict(ref(node_id, "references_field", ("path", m.group(1) + "|" + m.group(2)),
                                              line_of(text, m.start()), text, "string", "runtime", ["dynamic"]), file=rel))
            for m in re.finditer(r"from\s+['\"]c/(\w+)['\"]", text):
                facts["refs"].append(dict(ref(node_id, "embeds", ("lwc", m.group(1)), line_of(text, m.start()), text, "exact", "compile", []), file=rel))
        if rel.endswith(".html"):
            for m in re.finditer(r"<c-([a-z0-9-]+)", text):
                facts["refs"].append(dict(ref(node_id, "embeds", ("lwc", kebab_to_camel(m.group(1))),
                                              line_of(text, m.start()), text, "exact", "compile", []), file=rel))
    return facts


def parse_object(rel, text):
    obj = Path(rel).parent.name
    root = xml_root(text)
    attrs = {"custom": is_custom(obj)}
    if root is not None:
        cst = child_text(root, "customSettingsType")
        if cst:
            attrs["custom_setting"] = cst
        label = child_text(root, "label")
        if label:
            attrs["label"] = label
    kind = "custom_metadata_type" if obj.endswith("__mdt") else "object"
    flags = ["org_config"] if (attrs.get("custom_setting") or obj.endswith("__mdt")) else []
    return {"nodes": [{"id": "object:" + obj, "type": kind, "name": obj, "line": 1, "attrs": attrs, "flags": flags}], "refs": []}


FORMULA_FUNCS = {"IF", "AND", "OR", "NOT", "ISBLANK", "ISNULL", "TODAY", "NOW", "TEXT", "VALUE", "ISPICKVAL",
                 "BLANKVALUE", "CASE", "DATE", "DATEVALUE", "YEAR", "MONTH", "DAY", "ADDMONTHS", "MAX", "MIN",
                 "ROUND", "ABS", "LEN", "LEFT", "RIGHT", "MID", "CONTAINS", "BEGINS", "PRIORVALUE",
                 "ISCHANGED", "ISNEW", "INCLUDES", "REGEX", "NULLVALUE", "HYPERLINK", "IMAGE", "TRUE", "FALSE",
                 "NULL", "AND", "WEEKDAY", "FLOOR", "CEILING", "MOD", "SUBSTITUTE", "TRIM", "UPPER", "LOWER"}


def formula_refs(node_id, obj, formula, text, tag):
    out = []
    line = find_line(text, "<" + tag + ">")
    for m in re.finditer(r"\$?[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*", formula):
        tok = m.group(0)
        if tok.startswith("$") or tok.upper() in FORMULA_FUNCS or formula[m.end():m.end() + 2].lstrip().startswith("("):
            continue
        if re.match(r"\s*\(", formula[m.end():]):
            continue
        if not (is_custom(tok.split(".")[-1]) or "." in tok or "__r" in tok or tok[:1].isupper()):
            continue
        out.append(ref(node_id, "references_field", ("path", obj + "|" + tok), line, text, "exact", "compile", []))
    return out


def parse_field(rel, text):
    obj = Path(rel).parent.parent.name
    fname = Path(rel).name.replace(".field-meta.xml", "")
    node_id = "field:" + obj + "." + fname
    root = xml_root(text)
    attrs = {"defined": True, "custom": is_custom(fname)}
    facts = {"nodes": [], "refs": []}
    if root is not None:
        for key in ("type", "referenceTo", "relationshipName", "label", "required", "externalId"):
            val = child_text(root, key)
            if val:
                attrs[key] = val
        formula = child_text(root, "formula")
        if formula:
            attrs["formula"] = formula[:400]
            facts["refs"].extend(formula_refs(node_id, obj, formula, text, "formula"))
        for key in ("summarizedField", "summaryForeignKey"):
            val = child_text(root, key)
            if val:
                facts["refs"].append(ref(node_id, "references_field", ("field", val), find_line(text, "<" + key + ">"), text, "exact", "compile", []))
    facts["nodes"].append({"id": node_id, "type": "field", "name": obj + "." + fname, "line": 1, "attrs": attrs, "flags": []})
    facts["refs"].append({"src": node_id, "kind": "field_of", "target": ("object", obj), "line": 1,
                          "evidence": "field of " + obj, "confidence": "exact", "mode": "compile", "flags": []})
    return facts


def parse_validation_rule(rel, text):
    obj = Path(rel).parent.parent.name
    vname = Path(rel).name.replace(".validationRule-meta.xml", "")
    node_id = "vr:" + obj + "." + vname
    root = xml_root(text)
    facts = {"nodes": [{"id": node_id, "type": "validation_rule", "name": obj + "." + vname, "line": 1,
                        "attrs": {"object": obj}, "flags": []}], "refs": []}
    if root is not None:
        facts["nodes"][0]["attrs"]["active"] = child_text(root, "active") == "true"
        formula = child_text(root, "errorConditionFormula")
        facts["refs"].extend(formula_refs(node_id, obj, formula, text, "errorConditionFormula"))
    facts["refs"].append({"src": node_id, "kind": "validates", "target": ("object", obj), "line": 1,
                          "evidence": "validation rule on " + obj, "confidence": "exact", "mode": "compile", "flags": []})
    return facts


def parse_permission_set(rel, text):
    name = Path(rel).name.replace(".permissionset-meta.xml", "")
    node_id = "permset:" + name
    root = xml_root(text)
    facts = {"nodes": [{"id": node_id, "type": "permission_set", "name": name, "line": 1, "attrs": {}, "flags": []}], "refs": []}
    if root is None:
        return facts
    lic = child_text(root, "license")
    if lic:
        facts["nodes"][0]["attrs"]["license"] = lic
    for fp in children(root, "fieldPermissions"):
        fld = child_text(fp, "field")
        if fld:
            access = "edit" if child_text(fp, "editable") == "true" else ("read" if child_text(fp, "readable") == "true" else "none")
            facts["refs"].append(ref(node_id, "grants", ("field", fld), find_line(text, "<field>" + fld + "</field>"), text,
                                     "exact", "access", [], access=access))
    for op in children(root, "objectPermissions"):
        obj = child_text(op, "object")
        if obj:
            facts["refs"].append(ref(node_id, "grants", ("object", obj), find_line(text, "<object>" + obj + "</object>"), text,
                                     "exact", "access", []))
    for ca in children(root, "classAccesses"):
        cls = child_text(ca, "apexClass")
        if cls:
            facts["refs"].append(ref(node_id, "grants", ("apex", cls), find_line(text, "<apexClass>" + cls), text,
                                     "exact", "access", []))
    return facts


def parse_custom_metadata_record(rel, text):
    full = Path(rel).name.replace(".md-meta.xml", "")
    mtype, _, record = full.partition(".")
    node_id = "cmdt:" + full
    facts = {"nodes": [{"id": node_id, "type": "custom_metadata_record", "name": full, "line": 1,
                        "attrs": {"type": mtype + "__mdt"}, "flags": ["org_config"]}], "refs": []}
    facts["refs"].append({"src": node_id, "kind": "record_of", "target": ("object", mtype + "__mdt"), "line": 1,
                          "evidence": "record of " + mtype + "__mdt", "confidence": "exact", "mode": "config", "flags": []})
    root = xml_root(text)
    if root is None:
        return facts
    for val in children(root, "values"):
        field = child_text(val, "field")
        value = child_text(val, "value")
        if field:
            facts["refs"].append(ref(node_id, "sets_field", ("field", mtype + "__mdt." + field),
                                     find_line(text, "<field>" + field), text, "exact", "config", []))
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)?", value or ""):
            if FIELD_TOKEN.fullmatch(tok.split(".")[-1]) and not tok.endswith("__r"):
                tgt = ("field", tok) if "." in tok else ("fieldname", tok)
                facts["refs"].append(ref(node_id, "names_field", tgt, find_line(text, value), text, "string", "config", ["dynamic"]))
    return facts


# --------------------------------------------------------------------------
# Project scanning
# --------------------------------------------------------------------------

def find_root(start):
    p = Path(start).resolve()
    for cand in [p] + list(p.parents):
        if (cand / "sfdx-project.json").is_file():
            return cand
    return None


def read_project(root):
    data = json.loads((root / "sfdx-project.json").read_text(encoding="utf-8"))
    dirs = []
    for d in data.get("packageDirectories", []):
        path = d.get("path", "").strip("/").replace("\\", "/")
        pkg = d.get("package") or path
        deps = [x.get("package", "") for x in d.get("dependencies", []) if isinstance(x, dict)]
        dirs.append({"path": path, "package": pkg, "dependencies": deps, "default": bool(d.get("default"))})
    aliases = data.get("packageAliases", {})
    return {"namespace": data.get("namespace", ""), "packages": dirs, "aliases": aliases,
            "sourceApiVersion": data.get("sourceApiVersion", "")}


def classify(rel):
    r = rel.replace("\\", "/")
    if r.endswith(".cls"):
        return "apex"
    if r.endswith(".trigger"):
        return "trigger"
    if r.endswith(".flow-meta.xml"):
        return "flow"
    if "/lwc/" in r and not r.endswith((".css", ".svg", ".json")) and "/__tests__/" not in r:
        return "lwc"
    if r.endswith(".object-meta.xml"):
        return "object"
    if r.endswith(".field-meta.xml"):
        return "field"
    if r.endswith(".validationRule-meta.xml"):
        return "vr"
    if r.endswith(".permissionset-meta.xml"):
        return "permset"
    if r.endswith(".md-meta.xml") and "/customMetadata/" in r:
        return "cmdt"
    return None


def load_ignore(root):
    patterns = ["**/node_modules/**", "**/.sfdx/**", "**/.sf/**", "**/" + DATA_DIR + "/**", "**/.git/**"]
    f = root / ".forceignore"
    if f.is_file():
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and not line.startswith("!"):
                patterns.append(line if "/" in line else "**/" + line)
    return patterns


def ignored(rel, patterns):
    return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch("/" + rel, p) for p in patterns)


def scan_files(root, project):
    patterns = load_ignore(root)
    found = {}
    for pkg in project["packages"]:
        base = root / pkg["path"]
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in ("node_modules", "__tests__", ".sfdx", ".git")]
            for fn in filenames:
                full = Path(dirpath) / fn
                rel = full.relative_to(root).as_posix()
                if ignored(rel, patterns):
                    continue
                kind = classify(rel)
                if kind:
                    found[rel] = kind
    return found


def package_of(rel, project):
    best = None
    for pkg in project["packages"]:
        if rel == pkg["path"] or rel.startswith(pkg["path"] + "/"):
            if best is None or len(pkg["path"]) > len(best["path"]):
                best = pkg
    return best["package"] if best else None


def parse_file(root, rel, kind, lwc_bundle_files=None):
    text = (root / rel).read_text(encoding="utf-8", errors="replace")
    if kind == "apex":
        return parse_apex(rel, text, False)
    if kind == "trigger":
        return parse_apex(rel, text, True)
    if kind == "flow":
        return parse_flow(rel, text)
    if kind == "object":
        return parse_object(rel, text)
    if kind == "field":
        return parse_field(rel, text)
    if kind == "vr":
        return parse_validation_rule(rel, text)
    if kind == "permset":
        return parse_permission_set(rel, text)
    if kind == "cmdt":
        return parse_custom_metadata_record(rel, text)
    return {"nodes": [], "refs": []}


# --------------------------------------------------------------------------
# Build, cache and link
# --------------------------------------------------------------------------

def build(root, quiet=True):
    root = Path(root).resolve()
    data_dir = root / DATA_DIR
    project = read_project(root)
    files = scan_files(root, project)
    cache_path = data_dir / CACHE_FILE
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        if cache.get("version") != VERSION:
            cache = {"version": VERSION, "files": {}}
    except (OSError, ValueError):
        cache = {"version": VERSION, "files": {}}
    old = cache["files"]
    new = {}
    changed, reused = [], 0
    # LWC bundles are parsed per folder, keyed by the folder.
    bundles = {}
    for rel, kind in files.items():
        if kind == "lwc":
            parts = rel.split("/")
            i = parts.index("lwc")
            bundles.setdefault("/".join(parts[:i + 2]), []).append(rel)
    for rel, kind in sorted(files.items()):
        if kind == "lwc":
            continue
        raw = (root / rel).read_bytes()
        digest = sha(raw)
        if rel in old and old[rel]["sha"] == digest:
            new[rel] = old[rel]
            reused += 1
            continue
        facts = parse_file(root, rel, kind)
        new[rel] = {"sha": digest, "kind": kind, "facts": facts}
        changed.append(rel)
    for bundle, rels in sorted(bundles.items()):
        texts = {r: (root / r).read_text(encoding="utf-8", errors="replace") for r in sorted(rels)}
        digest = sha("".join(r + "\0" + t for r, t in texts.items()).encode("utf-8"))
        key = bundle + "/"
        if key in old and old[key]["sha"] == digest:
            new[key] = old[key]
            reused += 1
            continue
        primary = next((r for r in sorted(rels) if r.endswith(".js")), sorted(rels)[0])
        facts = parse_lwc(bundle, texts)
        for r in facts["refs"]:
            r.setdefault("file", primary)
        facts["primary"] = primary
        new[key] = {"sha": digest, "kind": "lwc", "facts": facts}
        changed.append(key)
    removed = sorted(set(old) - set(new))
    graph = link(root, project, new)
    graph["meta"].update({"changed": changed, "removed": removed, "reused": reused})
    cache = {"version": VERSION, "files": new}
    try:
        data_dir.mkdir(exist_ok=True)
        gitignore = data_dir / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text("*\n", encoding="utf-8")
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
        (data_dir / GRAPH_FILE).write_text(json.dumps(graph, indent=1), encoding="utf-8")
    except OSError as error:
        # Read-only sandboxes (for example a reviewer agent) still get answers, without a saved map.
        graph["meta"]["saved"] = False
        print("fslp-map: map not saved ({}); results are computed in memory.".format(error.strerror or error),
              file=sys.stderr)
        return graph
    graph["meta"]["saved"] = True
    if not quiet:
        print("fslp-map: {} files, {} parsed, {} unchanged, {} removed -> {}".format(
            len(new), len(changed), reused, len(removed), (data_dir / GRAPH_FILE).relative_to(root)))
    return graph


def git_head(root):
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def link(root, project, files):
    nodes = {}
    pending = []
    for rel, entry in files.items():
        facts = entry["facts"]
        file_rel = facts.get("primary", rel)
        pkg = package_of(file_rel, project)
        for n in facts["nodes"]:
            n = dict(n)
            n["file"] = file_rel
            n["package"] = pkg
            prev = nodes.get(n["id"])
            if prev:
                # Same object split over files: merge attributes.
                prev["attrs"].update({k: v for k, v in n["attrs"].items() if k not in prev["attrs"]})
                continue
            nodes[n["id"]] = n
        for r in facts["refs"]:
            r = dict(r)
            r["file"] = r.get("file", file_rel)
            pending.append(r)
    # Objects referenced by fields get an object node even without metadata.
    classes = {n["name"]: n["id"] for n in nodes.values() if n["type"] == "apex_class"}
    lwcs = {n["name"]: n["id"] for n in nodes.values() if n["type"] == "lwc"}
    fields_by_name = {}
    lookups = {}
    for n in nodes.values():
        if n["type"] == "field":
            obj, fname = n["name"].split(".", 1)
            fields_by_name.setdefault(fname.lower(), []).append(n["id"])
            if n["attrs"].get("referenceTo"):
                rel_name = n["attrs"].get("relationshipName") or fname[:-3]
                lookups[(obj.lower(), (rel_name + "__r").lower())] = n["attrs"]["referenceTo"]
                lookups[(obj.lower(), fname[:-3].lower() + "__r")] = n["attrs"]["referenceTo"]
    known_objects = {n["name"].lower(): n["name"] for n in nodes.values() if n["type"] in ("object", "custom_metadata_type")}
    field_index = {n["name"].lower(): n["id"] for n in nodes.values() if n["type"] == "field"}
    standard_objects = {o for pair in STANDARD_RELATIONSHIPS for o in (pair[0],)} | set(STANDARD_RELATIONSHIPS.values()) \
        | {p[0] for p in CHILD_RELATIONSHIPS} | set(CHILD_RELATIONSHIPS.values())

    def ensure_object(name):
        oid = "object:" + name
        if oid not in nodes:
            flags = []
            if namespace_of(name) or name.startswith("FSL__"):
                flags.append("managed")
            elif is_custom(name):
                flags.append("not_in_source")
            else:
                flags.append("standard")
            nodes[oid] = {"id": oid, "type": "object", "name": name, "file": None, "package": None, "line": None,
                          "attrs": {"defined": False}, "flags": flags}
        return oid

    def ensure_field(obj, fname):
        fid = "field:" + obj + "." + fname
        if fid not in nodes:
            flags = []
            if namespace_of(fname):
                flags.append("managed")
            elif is_custom(fname):
                # Custom field the code uses but the project does not define:
                # it lives only in the org, in another package, or it was
                # renamed or deleted. Exactly what a rename leaves behind.
                flags.append("not_in_source")
            else:
                flags.append("standard")
            nodes[fid] = {"id": fid, "type": "field", "name": obj + "." + fname, "file": None, "package": None,
                          "line": None, "attrs": {"defined": False, "custom": is_custom(fname)}, "flags": flags}
            field_index[(obj + "." + fname).lower()] = fid
        return fid

    def canon_object(name):
        return known_objects.get(name.lower(), name)

    def resolve_path(base, path):
        """Walk Rel.Rel.Field from base. Returns (field_id or None, object
        ids walked, unresolved reason)."""
        walked = []
        if base.startswith("@child:"):
            return None, walked, "child relationship " + base[7:]
        obj = canon_object(base)
        walked.append(ensure_object(obj))
        parts = path.split(".")
        if parts[0].lower() == obj.lower() and len(parts) > 1:
            parts = parts[1:]
        for i, part in enumerate(parts):
            last = i == len(parts) - 1
            if last:
                fname = part
                existing = field_index.get((obj + "." + fname).lower())
                return (existing or ensure_field(obj, fname)), walked, None
            nxt = None
            if (obj, part) in POLYMORPHIC:
                return None, walked, "polymorphic " + obj + "." + part
            if part.lower().endswith("__r"):
                nxt = lookups.get((obj.lower(), part.lower()))
            else:
                nxt = STANDARD_RELATIONSHIPS.get((obj, part))
                if nxt is None:
                    for (o, r), t in STANDARD_RELATIONSHIPS.items():
                        if o.lower() == obj.lower() and r.lower() == part.lower():
                            nxt = t
                            break
            if not nxt:
                return None, walked, "relationship " + obj + "." + part + " is not in source or the built-in map"
            # The lookup field itself is referenced too
            lk = part[:-3] + "__c" if part.lower().endswith("__r") else part + "Id"
            walked.append(ensure_field(obj, lk))
            obj = canon_object(nxt)
            walked.append(ensure_object(obj))
        return None, walked, "empty path"

    edges = []
    seen = set()

    def add_edge(src, dst, r, kind=None, extra_flags=(), note=None):
        kind = kind or r["kind"]
        key = (src, dst, kind, r.get("file"), r.get("line"))
        if key in seen or src == dst:
            return
        seen.add(key)
        e = {"src": src, "dst": dst, "kind": kind, "file": r.get("file"), "line": r.get("line"),
             "evidence": r.get("evidence", ""), "confidence": r.get("confidence", "exact"),
             "mode": r.get("mode", "compile"), "flags": sorted(set(r.get("flags", [])) | set(extra_flags))}
        for k in ("events", "access"):
            if k in r:
                e[k] = r[k]
        if note:
            e["note"] = note
        edges.append(e)

    unresolved = []
    deferred = []
    for r in pending:
        src = r["src"]
        if src not in nodes:
            continue
        ttype, tval = r["target"]
        if ttype == "object":
            add_edge(src, ensure_object(canon_object(tval)), r)
        elif ttype == "childrel":
            unresolved.append({"src": src, "file": r["file"], "line": r["line"], "reason": "child relationship " + tval + " (subquery)"})
        elif ttype in ("field",):
            if "." in tval:
                obj, fname = tval.split(".", 1)
                fid, walked, why = resolve_path(obj, fname)
                if fid:
                    add_edge(src, fid, r)
                else:
                    unresolved.append({"src": src, "file": r["file"], "line": r["line"], "reason": why})
            else:
                r2 = dict(r, target=("fieldname", tval))
                pending.append(r2)
        elif ttype == "qualified":
            obj, fname = tval.split(".", 1)
            if obj.lower() in known_objects or obj in standard_objects:
                fid, walked, why = resolve_path(obj, fname)
                if fid:
                    add_edge(src, fid, r, extra_flags=())
            else:
                # Not an object: a variable such as wo.Field__c; fall back to name.
                pending.append(dict(r, target=("fieldname", fname)))
        elif ttype == "path":
            base, path = tval.split("|", 1)
            fid, walked, why = resolve_path(base, path)
            for w in walked[1:]:
                if w.startswith("field:"):
                    add_edge(src, w, r, kind="references_field", note="relationship used in a path")
            if fid:
                add_edge(src, fid, r)
            elif why:
                unresolved.append({"src": src, "file": r["file"], "line": r["line"], "reason": why + " in " + path})
        elif ttype == "custom?":
            if tval.lower() in known_objects:
                add_edge(src, ensure_object(canon_object(tval)), r, kind="uses_type")
            else:
                pending.append(dict(r, target=("fieldname", tval)))
        elif ttype == "fieldname":
            cands = fields_by_name.get(tval.lower(), [])
            if len(cands) == 1:
                add_edge(src, cands[0], r, extra_flags=() if r["confidence"] != "inferred" else (),
                         note="matched by field name")
            elif len(cands) > 1:
                for c in cands:
                    add_edge(src, c, dict(r, confidence="ambiguous"), note="field name exists on several objects")
            else:
                if namespace_of(tval):
                    continue
                deferred.append(r)
        elif ttype == "apex":
            tid = classes.get(tval)
            if tid:
                add_edge(src, tid, r)
            else:
                unresolved.append({"src": src, "file": r["file"], "line": r["line"], "reason": "Apex class " + tval + " is not in source"})
        elif ttype == "apex?":
            tid = classes.get(tval)
            if tid:
                is_test = nodes[src]["attrs"].get("is_test")
                add_edge(src, tid, r, kind="tests" if is_test else "calls")
        elif ttype == "object?":
            if tval.lower() in known_objects and nodes.get("object:" + canon_object(tval), {}).get("type") != "custom_metadata_type":
                add_edge(src, ensure_object(canon_object(tval)), r, kind="uses_type")
            elif tval in standard_objects:
                add_edge(src, ensure_object(tval), r, kind="uses_type")
        elif ttype == "apexmethod":
            cls, meth = tval.split(".", 1)
            tid = classes.get(cls)
            if tid:
                add_edge(src, tid, r, note="method " + meth)
            else:
                unresolved.append({"src": src, "file": r["file"], "line": r["line"], "reason": "Apex method " + tval + " is not in source"})
        elif ttype == "lwc":
            tid = lwcs.get(tval) or lwcs.get(lower_first(tval))
            if tid:
                add_edge(src, tid, r)
            else:
                unresolved.append({"src": src, "file": r["file"], "line": r["line"], "reason": "component c:" + tval + " is not in source"})
        elif ttype == "flow":
            tid = "flow:" + tval
            if tid in nodes:
                add_edge(src, tid, r)
            else:
                unresolved.append({"src": src, "file": r["file"], "line": r["line"], "reason": "flow " + tval + " is not in source"})
        elif ttype in ("managed", "action", "org"):
            tid = ("managed:" if ttype != "org" else "org:") + tval
            if tid not in nodes:
                nodes[tid] = {"id": tid, "type": "managed" if ttype != "org" else "org_reference", "name": tval,
                              "file": None, "package": None, "line": None, "attrs": {"defined": False},
                              "flags": ["managed"] if ttype != "org" else ["org_config"]}
            add_edge(src, tid, r)
    # Field names that match no defined field: link them to fields that other
    # components reference by a qualified name, such as a field removed or
    # renamed in source that the flow or permission set still names.
    by_name = {}
    for n in nodes.values():
        if n["type"] == "field":
            by_name.setdefault(n["name"].split(".", 1)[1].lower(), []).append(n["id"])
    for r in deferred:
        tval = r["target"][1]
        cands = by_name.get(tval.lower(), [])
        if cands:
            for c in cands:
                add_edge(r["src"], c, dict(r, confidence="ambiguous" if len(cands) > 1 else r["confidence"]),
                         note="matched by field name")
        else:
            unresolved.append({"src": r["src"], "file": r["file"], "line": r["line"],
                               "reason": "custom field " + tval + " is not defined in source", "name": tval,
                               "flags": ["not_in_source"] + r.get("flags", [])})
    # Propagate flags to source nodes so lists can show them.
    for e in edges:
        src = nodes[e["src"]]
        for f in e["flags"]:
            if f in ("dynamic", "managed", "org_config") and f not in src["flags"]:
                src["flags"].append(f)
        dst = nodes.get(e["dst"])
        if dst and "not_in_source" in dst["flags"] and "uses_missing" not in src["flags"]:
            src["flags"].append("uses_missing")
    for u in unresolved:
        n = nodes.get(u["src"])
        if n and "unresolved" not in n["flags"] and u.get("name") is None:
            n["flags"].append("unresolved")
        if n and u.get("name") and "uses_missing" not in n["flags"]:
            n["flags"].append("uses_missing")
    # Package boundaries
    pkg_nodes = []
    pkg_index = {p["package"]: p for p in project["packages"]}
    for p in project["packages"]:
        pid = "package:" + p["package"]
        nodes[pid] = {"id": pid, "type": "package", "name": p["package"], "file": "sfdx-project.json",
                      "package": p["package"], "line": None, "attrs": {"path": p["path"], "dependencies": p["dependencies"]},
                      "flags": []}
        pkg_nodes.append(pid)
    findings = []
    for e in edges:
        a, b = nodes[e["src"]], nodes.get(e["dst"])
        if not b or not a.get("package") or not b.get("package") or a["package"] == b["package"]:
            continue
        e["flags"] = sorted(set(e["flags"]) | {"cross_package"})
        deps = pkg_index.get(a["package"], {}).get("dependencies", [])
        declared = b["package"] in deps or any(project["aliases"].get(d, "") and d.startswith(b["package"]) for d in deps)
        if not declared:
            e["flags"] = sorted(set(e["flags"]) | {"undeclared_dependency"})
            findings.append({"kind": "undeclared_dependency", "src": e["src"], "dst": e["dst"], "file": e["file"],
                             "line": e["line"], "detail": "{} ({}) uses {} ({}) but sfdx-project.json does not declare a dependency on {}".format(
                                 a["name"], a["package"], b["name"], b["package"], b["package"])})
    return {
        "meta": {"tool": "fslp-map", "version": VERSION, "generatedAt": now_iso(), "root": str(root),
                 "gitHead": git_head(root), "namespace": project["namespace"], "packages": project["packages"],
                 "sourceApiVersion": project["sourceApiVersion"]},
        "nodes": sorted(nodes.values(), key=lambda n: n["id"]),
        "edges": edges,
        "unresolved": unresolved,
        "findings": findings,
    }


# --------------------------------------------------------------------------
# Queries
# --------------------------------------------------------------------------

class Graph:
    def __init__(self, data):
        self.data = data
        self.nodes = {n["id"]: n for n in data["nodes"]}
        self.out, self.inc = {}, {}
        for e in data["edges"]:
            self.out.setdefault(e["src"], []).append(e)
            self.inc.setdefault(e["dst"], []).append(e)

    def resolve(self, query):
        """Accept an id, a file path, Object.Field, a bare API name or a
        component name. Returns a list of node ids."""
        q = query.strip()
        if q in self.nodes:
            return [q]
        ql = q.lower().replace("\\", "/")
        for prefix in ("field:", "object:", "apex:", "trigger:", "flow:", "lwc:", "permset:", "vr:", "cmdt:", "package:"):
            if (prefix + ql) in {k.lower() for k in self.nodes}:
                return [k for k in self.nodes if k.lower() == prefix + ql]
        hits = [n["id"] for n in self.nodes.values() if n.get("file") and (n["file"].lower() == ql or n["file"].lower().endswith("/" + ql))]
        if hits:
            return hits
        hits = [n["id"] for n in self.nodes.values() if n["name"].lower() == ql]
        if hits:
            return hits
        hits = [n["id"] for n in self.nodes.values() if n["type"] == "field" and n["name"].lower().endswith("." + ql)]
        return hits

    def search(self, text, limit=40):
        words = text.lower().split()
        scored = []
        for n in self.nodes.values():
            hay = " ".join([n["id"], n["name"], n.get("file") or "", json.dumps(n["attrs"])]).lower()
            if all(w in hay for w in words):
                score = (0 if words and n["name"].lower() == text.lower() else 1, -len(self.inc.get(n["id"], [])), n["id"])
                scored.append((score, n))
        return [n for _, n in sorted(scored, key=lambda x: x[0])[:limit]]

    def runs_on(self, node_id):
        """Objects and DML events a component runs on (triggers, flows)."""
        return [(e["dst"].split(":", 1)[1], e.get("events", [])) for e in self.out.get(node_id, []) if e["kind"] == "triggers_on"]

    def impact(self, ids, depth=2):
        direct = []
        for tid in ids:
            for e in self.inc.get(tid, []):
                if e["kind"] in ("field_of",):
                    continue
                direct.append(e)
        levels = {}
        frontier = {e["src"] for e in direct}
        visited = set(ids) | frontier
        # A configuration record that names the target: whatever reads the
        # record's fields gets the name at run time.
        for src in list(frontier):
            if self.nodes[src]["type"] != "custom_metadata_record":
                continue
            for se in self.out.get(src, []):
                if se["kind"] != "sets_field":
                    continue
                for e in self.inc.get(se["dst"], []):
                    if e["src"] not in visited and e["kind"] in ("references_field", "writes_field"):
                        levels.setdefault(e["src"], []).append(dict(e, depth=2, kind="reads_config", via_record=src))
                        visited.add(e["src"])
                        frontier.add(e["src"])
        for d in range(1, depth):
            nxt = set()
            for nid in frontier:
                for e in self.inc.get(nid, []):
                    if e["kind"] in ("calls", "embeds", "grants", "tests") and e["src"] not in visited:
                        levels.setdefault(e["src"], []).append(dict(e, depth=d + 1))
                        nxt.add(e["src"])
            visited |= nxt
            frontier = nxt
        return direct, levels


def load_processes():
    for p in PROCESS_FILE_CANDIDATES:
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    return {"processes": []}


def process_hits(graph, node_id, processes):
    """FSL processes a component takes part in, from the objects and DML
    events it runs on and the objects it reads."""
    hits = []
    runs = graph.runs_on(node_id)
    reads = {e["dst"].split(":", 1)[1].split(".")[0] for e in graph.out.get(node_id, [])
             if e["kind"] in ("references_field", "references_object", "writes_field")}
    for proc in processes.get("processes", []):
        why = []
        for obj, events in runs:
            for ev in events:
                if ev.split()[-1] in proc.get("dml", {}).get(obj, []):
                    why.append("runs on {} {}".format(ev, obj))
        for obj in proc.get("reads", []):
            if obj in reads and runs:
                why.append("reads " + obj)
        if why:
            hits.append({"process": proc["id"], "name": proc["name"], "why": sorted(set(why))})
    return hits


def callers(graph, node_id, depth):
    """(caller_id, chain) for Apex callers up to depth levels."""
    out, frontier, seen = [], [(node_id, [node_id])], {node_id}
    for _ in range(depth):
        nxt = []
        for nid, chain in frontier:
            for e in graph.inc.get(nid, []):
                if e["kind"] == "calls" and e["src"] not in seen:
                    seen.add(e["src"])
                    item = (e["src"], chain + [e["src"]])
                    out.append(item)
                    nxt.append(item)
        frontier = nxt
    return out


def ensure_graph(root, refresh=True):
    root = Path(root)
    gp = root / DATA_DIR / GRAPH_FILE
    if refresh or not gp.is_file():
        return build(root, quiet=True)
    return json.loads(gp.read_text(encoding="utf-8"))


def changed_files(root, base=None, files=None):
    if files:
        return [f.replace("\\", "/") for f in files]
    args = ["git", "diff", "--name-only", "--find-renames"]
    if base:
        args.append(base)
    out = subprocess.run(args, cwd=root, capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("fslp-map: git diff failed: " + out.stderr.strip())
    names = set(x for x in out.stdout.split() if x)
    untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=root, capture_output=True, text=True)
    names |= set(x for x in untracked.stdout.split() if x)
    return sorted(n for n in names if not n.startswith(DATA_DIR + "/"))


def deleted_field_names(root, base, files):
    """API names of fields whose metadata file was deleted or renamed in the
    diff. The references that remain to these names are what breaks."""
    names = []
    if base is None and files is None:
        args = ["git", "diff", "--name-status", "--find-renames"]
    elif base:
        args = ["git", "diff", "--name-status", "--find-renames", base]
    else:
        return names
    out = subprocess.run(args, cwd=root, capture_output=True, text=True)
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if not parts or not parts[0]:
            continue
        status = parts[0][0]
        if status in ("D", "R") and parts[1].endswith(".field-meta.xml"):
            p = Path(parts[1])
            names.append((p.parent.parent.name, p.name.replace(".field-meta.xml", "")))
    return names


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

def loc(e_or_n, root=None):
    f = e_or_n.get("file")
    if not f:
        return "(not in source)"
    return "{}:{}".format(f, e_or_n.get("line") or 1)


def impact_report(graph, ids, depth, diff_files=None, processes=None):
    direct, indirect = graph.impact(ids, depth)
    processes = processes or load_processes()
    diff_set = set(diff_files or [])
    rows = []
    components = {}
    for e in sorted(direct, key=lambda x: (x["src"], x.get("line") or 0)):
        src = graph.nodes[e["src"]]
        rows.append({
            "component": src["id"], "type": src["type"], "location": loc(e), "kind": e["kind"],
            "confidence": e["confidence"], "breaks": e["mode"], "evidence": e["evidence"], "flags": e["flags"],
            "in_diff": bool(e.get("file") in diff_set) if diff_files is not None else None,
            "package": src.get("package"),
        })
        components.setdefault(src["id"], src)
    for nid, es in indirect.items():
        components.setdefault(nid, graph.nodes[nid])
    in_process = {}
    for nid in list(components):
        hits = process_hits(graph, nid, processes)
        for h in hits:
            in_process.setdefault(h["process"], {"name": h["name"], "components": []})["components"].append(
                {"component": nid, "why": h["why"], "location": loc(graph.nodes[nid])})
        # Apex reached from a trigger or flow that runs in a process
        for caller, chain in callers(graph, nid, 3):
            for h in process_hits(graph, caller, processes):
                entry = in_process.setdefault(h["process"], {"name": h["name"], "components": []})
                if not any(c["component"] == nid for c in entry["components"]):
                    entry["components"].append({"component": nid, "why": ["called through " + " <- ".join(chain)],
                                                "location": loc(graph.nodes[nid])})
    tests = {}
    untested = []
    for nid, n in components.items():
        if n["type"] in ("apex_class", "apex_trigger") and not n["attrs"].get("is_test"):
            ts = sorted({e["src"] for e in graph.inc.get(nid, []) if e["kind"] == "tests"})
            if n["type"] == "apex_trigger":
                obj = n["attrs"].get("object")
                ts = sorted({t for t in graph.nodes if graph.nodes[t]["type"] == "apex_class" and graph.nodes[t]["attrs"].get("is_test")
                             and any(e["dst"] == "object:" + str(obj) for e in graph.out.get(t, []))})
            if ts:
                tests[nid] = ts
            else:
                untested.append(nid)

    needs_org, confirm = [], []
    for r in rows:
        if set(r["flags"]) & {"dynamic", "managed", "org_config"} or r["breaks"] == "config":
            needs_org.append(r)
        elif r["confidence"] in ("inferred", "ambiguous"):
            confirm.append(r)
    for nid, es in indirect.items():
        n = graph.nodes[nid]
        if set(n["flags"]) & {"dynamic", "org_config"}:
            needs_org.append({"component": nid, "location": loc(es[0]), "kind": es[0]["kind"], "confidence": "string",
                              "breaks": "runtime", "evidence": es[0]["evidence"], "flags": n["flags"]})
    for nid in ids:
        n = graph.nodes.get(nid, {})
        if "not_in_source" in n.get("flags", []) or "standard" in n.get("flags", []):
            needs_org.append({"component": nid, "location": "(org)", "kind": "definition", "confidence": "unknown",
                              "breaks": "config", "evidence": "not defined in this project: it exists only in the org or another package, or it was renamed or deleted",
                              "flags": n.get("flags", [])})
    return {
        "targets": ids,
        "direct": rows,
        "indirect": [{"component": nid, "via": es[0]["dst"], "kind": es[0]["kind"], "depth": es[0]["depth"],
                      "location": loc(es[0]), "in_diff": (es[0].get("file") in diff_set) if diff_files is not None else None}
                     for nid, es in sorted(indirect.items())],
        "processes": in_process,
        "tests": tests,
        "untested": sorted(untested),
        "needs_org_check": needs_org,
        "confirm_in_code": confirm,
        "unresolved": [u for u in graph.data["unresolved"] if u["src"] in components],
        "findings": [f for f in graph.data["findings"] if f["src"] in components or f["dst"] in components],
        "break_modes": BREAK_MODES,
    }


def print_impact(rep, graph, title):
    print(title)
    print("=" * len(title))
    if not rep["direct"]:
        print("No references found in source. Check the org (reports, list views, layouts, integrations).")
    print("\nDirect references ({}):".format(len(rep["direct"])))
    for r in rep["direct"]:
        marks = []
        if r["in_diff"] is False:
            marks.append("OUTSIDE DIFF")
        if r["confidence"] != "exact":
            marks.append(r["confidence"])
        marks += [f for f in r["flags"] if f in ("dynamic", "managed", "org_config", "cross_package", "undeclared_dependency")]
        print("  - {} [{}] {}  {}{}".format(r["component"], r["kind"], r["location"],
                                           ("(" + ", ".join(marks) + ") ") if marks else "", "breaks: " + r["breaks"]))
        if r["evidence"]:
            print("      " + r["evidence"])
    if rep["indirect"]:
        print("\nAffected through calls, embedding, grants or tests:")
        for r in rep["indirect"]:
            mark = " (OUTSIDE DIFF)" if r["in_diff"] is False else ""
            print("  - {} -> {} [{}] {}{}".format(r["component"], r["via"], r["kind"], r["location"], mark))
    if rep["processes"]:
        print("\nField Service processes that run these components:")
        for pid, p in rep["processes"].items():
            print("  {} ({})".format(p["name"], pid))
            for c in p["components"]:
                print("    - {} {}: {}".format(c["component"], c["location"], "; ".join(c["why"])))
    print("\nHow each kind of reference breaks:")
    used = sorted({r["breaks"] for r in rep["direct"] + rep["needs_org_check"] if r["breaks"] in rep["break_modes"]})
    for m in used:
        print("  {}: {}".format(m, rep["break_modes"].get(m, "")))
    print("\nTests:")
    for nid, ts in sorted(rep["tests"].items()):
        print("  - {} covered by {}".format(nid, ", ".join(ts)))
    for nid in rep["untested"]:
        print("  - {} has no test class that references it".format(nid))
    if rep["needs_org_check"]:
        print("\nNeeds an org check:")
        for r in rep["needs_org_check"]:
            print("  - {} {} ({}): {}".format(r["component"], r["location"], ", ".join(r["flags"]) or r["confidence"], r["evidence"]))
    if rep.get("confirm_in_code"):
        print("\nMatched by field name only, confirm in code:")
        for r in rep["confirm_in_code"]:
            print("  - {} {}: {}".format(r["component"], r["location"], r["evidence"]))
    if rep["findings"]:
        print("\nPackage boundary findings:")
        for f in rep["findings"]:
            print("  - {}:{} {}".format(f["file"], f["line"], f["detail"]))
    if rep["unresolved"]:
        print("\nNot resolved by the static map ({}):".format(len(rep["unresolved"])))
        for u in rep["unresolved"][:15]:
            print("  - {}:{} {}".format(u["file"], u["line"], u["reason"]))


def print_node(graph, nid):
    n = graph.nodes[nid]
    print("{}  [{}]".format(n["id"], n["type"]))
    print("  file: {}  package: {}".format(loc(n), n.get("package") or "-"))
    if n["flags"]:
        print("  flags: " + ", ".join(n["flags"]))
    for k, v in sorted(n["attrs"].items()):
        print("  {}: {}".format(k, v))
    outs = graph.out.get(nid, [])
    ins = graph.inc.get(nid, [])
    if outs:
        print("  uses ({}):".format(len(outs)))
        for e in outs[:60]:
            print("    -> {} [{}] {}{}".format(e["dst"], e["kind"], loc(e), " (" + e["confidence"] + ")" if e["confidence"] != "exact" else ""))
    if ins:
        print("  used by ({}):".format(len(ins)))
        for e in ins[:60]:
            print("    <- {} [{}] {}{}".format(e["src"], e["kind"], loc(e), " (" + e["confidence"] + ")" if e["confidence"] != "exact" else ""))


def explain_process(graph, pid, processes):
    proc = next((p for p in processes.get("processes", []) if p["id"] == pid), None)
    if not proc:
        raise SystemExit("fslp-map: unknown process {}. Known: {}".format(pid, ", ".join(p["id"] for p in processes.get("processes", []))))
    order = {"before insert": 2, "before update": 2, "after insert": 4, "after update": 4}
    rows = []
    for n in graph.nodes.values():
        for obj, events in graph.runs_on(n["id"]):
            for ev in events:
                if ev.split()[-1] in proc.get("dml", {}).get(obj, []):
                    step = order.get(ev, 9)
                    if n["type"] == "flow":
                        step = 1 if ev.startswith("before") else 5
                    else:
                        step = 2 if ev.startswith("before") else 4
                    rows.append((obj, step, ev, n))
    out = {"process": proc, "steps": []}
    for obj, step, ev, n in sorted(rows, key=lambda r: (r[0], r[1], r[3]["id"])):
        calls = sorted({e["dst"] for e in graph.out.get(n["id"], []) if e["kind"] == "calls"})
        fields = sorted({e["dst"] for e in graph.out.get(n["id"], []) if e["kind"] in ("references_field", "writes_field")})
        for c in calls:
            fields += sorted({e["dst"] for e in graph.out.get(c, []) if e["kind"] in ("references_field", "writes_field")})
        out["steps"].append({"object": obj, "event": ev, "component": n["id"], "location": loc(n), "calls": calls,
                             "fields": sorted(set(fields)), "order_hint": step})
    return out


def print_process(rep):
    p = rep["process"]
    print(p["name"])
    print("=" * len(p["name"]))
    print(p.get("summary", ""))
    print("Skill: " + p.get("skill", "-"))
    if not rep["steps"]:
        print("\nNo trigger or record-triggered flow in this project runs on the records this process writes.")
    labels = {1: "before-save flow", 2: "before trigger", 4: "after trigger", 5: "after-save flow"}
    current = None
    for s in rep["steps"]:
        if s["object"] != current:
            current = s["object"]
            print("\n{} ({}):".format(current, ", ".join(p["dml"].get(current, []))))
        print("  {}. {} {} ({}) {}".format(s["order_hint"], labels.get(s["order_hint"], ""), s["component"], s["event"], s["location"]))
        if s["calls"]:
            print("       calls: " + ", ".join(s["calls"]))
        custom = [f for f in s["fields"] if f.endswith("__c")]
        if custom:
            print("       custom fields: " + ", ".join(custom))
    print("\nOrder within a save follows Salesforce's order of execution: before-save flows, before triggers,")
    print("validation rules, save, after triggers, after-save flows. Source: " + p.get("order_source", ""))
    if p.get("notes"):
        print("\nFacts to keep in mind (official sources in the skill's reference):")
        for note in p["notes"]:
            print("  - " + note)
    if p.get("org_checks"):
        print("\nCheck in the org:")
        for c in p["org_checks"]:
            print("  - " + c)


# --------------------------------------------------------------------------
# HTML viewer
# --------------------------------------------------------------------------

def write_html(graph_data, out_path, processes):
    payload = json.dumps({"graph": graph_data, "processes": processes}).replace("</", "<\\/")
    page = HTML_TEMPLATE.replace("__DATA__", payload).replace("__TITLE__", html.escape(Path(graph_data["meta"]["root"]).name))
    Path(out_path).write_text(page, encoding="utf-8")
    return out_path


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>fslp-map: __TITLE__</title>
<style>
:root{--bg:#0b1220;--panel:#111a2e;--line:#22304d;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;--warn:#fbbf24;--bad:#f87171;--ok:#4ade80}
@media (prefers-color-scheme: light){:root{--bg:#f8fafc;--panel:#ffffff;--line:#e2e8f0;--text:#0f172a;--muted:#475569;--accent:#0369a1;--warn:#b45309;--bad:#b91c1c;--ok:#15803d}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text);display:grid;grid-template-columns:320px 1fr 380px;height:100vh}
aside,section{overflow:auto;border-right:1px solid var(--line);padding:12px}section#detail{border-right:0}
h1{font-size:15px;margin:0 0 8px}h2{font-size:13px;margin:14px 0 6px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
input,select{width:100%;padding:7px 9px;border-radius:8px;border:1px solid var(--line);background:var(--panel);color:var(--text);margin-bottom:6px}
.item{padding:6px 8px;border-radius:8px;cursor:pointer;display:flex;gap:6px;align-items:baseline}.item:hover,.item.sel{background:var(--panel)}
.t{font-size:11px;color:var(--muted);min-width:64px}.f{font-size:11px;padding:1px 6px;border-radius:9px;border:1px solid var(--line);color:var(--muted)}
.f.dynamic,.f.org_config,.f.uses_missing,.f.not_in_source{color:var(--warn);border-color:var(--warn)}.f.managed{color:var(--accent);border-color:var(--accent)}.f.undeclared_dependency{color:var(--bad);border-color:var(--bad)}
.ev{border:1px solid var(--line);border-radius:8px;padding:8px;margin:6px 0;background:var(--panel)}.ev code{font-size:12px;color:var(--muted);display:block;white-space:pre-wrap}
a{color:var(--accent);text-decoration:none;cursor:pointer}svg text{fill:var(--text);font-size:12px}svg .muted{fill:var(--muted)}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:6px}.stat{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:6px 8px}.stat b{display:block;font-size:18px}
#graph{width:100%;height:calc(100vh - 80px)}.tabs a{margin-right:10px}
</style></head><body>
<aside>
<h1>fslp-map: __TITLE__</h1>
<input id="q" placeholder="Search: field, class, flow, file..." autofocus>
<select id="type"><option value="">All types</option></select>
<select id="flag"><option value="">Any flag</option></select>
<div id="list"></div>
</aside>
<section>
<div class="tabs"><a id="tabMap">Neighborhood</a><a id="tabProc">FSL processes</a><a id="tabOverview">Overview</a></div>
<div id="center"></div>
</section>
<section id="detail"><p class="t">Select a component to see what it uses, what uses it, and where.</p></section>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);const G=D.graph;const N={};G.nodes.forEach(n=>N[n.id]=n);
const OUT={},IN={};G.edges.forEach(e=>{(OUT[e.src]=OUT[e.src]||[]).push(e);(IN[e.dst]=IN[e.dst]||[]).push(e)});
const $=s=>document.querySelector(s);const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let selected=null;
const types=[...new Set(G.nodes.map(n=>n.type))].sort();types.forEach(t=>$('#type').insertAdjacentHTML('beforeend',`<option>${t}</option>`));
const flags=[...new Set(G.nodes.flatMap(n=>n.flags))].sort();flags.forEach(t=>$('#flag').insertAdjacentHTML('beforeend',`<option>${t}</option>`));
function badge(f){return `<span class="f ${esc(f)}">${esc(f)}</span>`}
function where(x){return x.file?`${esc(x.file)}:${x.line||1}`:'(not in source)'}
function list(){const q=$('#q').value.toLowerCase().split(/\s+/).filter(Boolean),t=$('#type').value,f=$('#flag').value;
 const rows=G.nodes.filter(n=>(!t||n.type===t)&&(!f||n.flags.includes(f))&&q.every(w=>(n.id+' '+n.name+' '+(n.file||'')).toLowerCase().includes(w)))
 .sort((a,b)=>(IN[b.id]||[]).length-(IN[a.id]||[]).length).slice(0,300);
 $('#list').innerHTML=rows.map(n=>`<div class="item${n.id===selected?' sel':''}" data-id="${esc(n.id)}"><span class="t">${esc(n.type)}</span><span>${esc(n.name)} ${n.flags.map(badge).join(' ')}</span></div>`).join('')||'<p class="t">No match.</p>';
 document.querySelectorAll('.item').forEach(el=>el.onclick=()=>select(el.dataset.id));}
function detail(id){const n=N[id];const outs=OUT[id]||[],ins=IN[id]||[];
 const ev=e=>`<div class="ev"><a data-id="${esc(e.src===id?e.dst:e.src)}">${esc(e.src===id?e.dst:e.src)}</a> <span class="t">${esc(e.kind)} · ${esc(e.confidence)} · breaks: ${esc(e.mode)}</span> ${e.flags.map(badge).join(' ')}<code>${where(e)}\n${esc(e.evidence)}</code></div>`;
 $('#detail').innerHTML=`<h1>${esc(n.name)}</h1><p class="t">${esc(n.type)} · ${where(n)} · package ${esc(n.package||'-')}</p><p>${n.flags.map(badge).join(' ')}</p>
 <h2>Attributes</h2><code>${esc(JSON.stringify(n.attrs,null,1))}</code><h2>Used by (${ins.length})</h2>${ins.map(ev).join('')||'<p class="t">Nothing in source uses it.</p>'}<h2>Uses (${outs.length})</h2>${outs.map(ev).join('')}`;
 document.querySelectorAll('#detail a[data-id]').forEach(a=>a.onclick=()=>select(a.dataset.id));}
function neighborhood(id){const ins=[...new Map((IN[id]||[]).map(e=>[e.src,e])).values()].slice(0,40),outs=[...new Map((OUT[id]||[]).map(e=>[e.dst,e])).values()].slice(0,40);
 const W=$('#center').clientWidth||800,rows=Math.max(ins.length,outs.length,1),H=Math.max(360,rows*28+60),cx=W/2,cy=H/2;
 const node=(x,y,nid,anchor)=>`<g data-id="${esc(nid)}" style="cursor:pointer"><circle cx="${x}" cy="${y}" r="6" fill="${N[nid]&&N[nid].flags.some(f=>['dynamic','org_config','uses_missing','not_in_source'].includes(f))?'var(--warn)':'var(--accent)'}"/><text x="${x+(anchor==='end'?-10:10)}" y="${y+4}" text-anchor="${anchor}">${esc(nid)}</text></g>`;
 let s=`<svg id="graph" viewBox="0 0 ${W} ${H}" style="height:${H}px">`;
 ins.forEach((e,i)=>{const y=40+i*(H-80)/Math.max(ins.length-1,1);s+=`<line x1="${W*0.28}" y1="${y}" x2="${cx}" y2="${cy}" stroke="var(--line)"/>`+node(W*0.28,y,e.src,'end')});
 outs.forEach((e,i)=>{const y=40+i*(H-80)/Math.max(outs.length-1,1);s+=`<line x1="${cx}" y1="${cy}" x2="${W*0.72}" y2="${y}" stroke="var(--line)"/>`+node(W*0.72,y,e.dst,'start')});
 s+=`<circle cx="${cx}" cy="${cy}" r="10" fill="var(--ok)"/><text x="${cx}" y="${cy-16}" text-anchor="middle">${esc(N[id].name)}</text><text class="muted" x="${W*0.28}" y="20" text-anchor="end">used by</text><text class="muted" x="${W*0.72}" y="20">uses</text></svg>`;
 $('#center').innerHTML=s;document.querySelectorAll('#center g[data-id]').forEach(g=>g.onclick=()=>select(g.dataset.id));}
function select(id){if(!N[id])return;selected=id;detail(id);neighborhood(id);list();location.hash=encodeURIComponent(id)}
function processes(){const P=D.processes.processes||[];$('#center').innerHTML=P.map(p=>{const comps=G.nodes.filter(n=>(OUT[n.id]||[]).some(e=>e.kind==='triggers_on'&&(e.events||[]).some(ev=>((p.dml||{})[e.dst.slice(7)]||[]).includes(ev.split(' ').pop()))));
 return `<h2>${esc(p.name)}</h2><p class="t">${esc(p.summary||'')}</p>${comps.map(n=>`<div class="item" data-id="${esc(n.id)}"><span class="t">${esc(n.type)}</span><span>${esc(n.name)}</span></div>`).join('')||'<p class="t">No component in this project runs on its records.</p>'}`}).join('');
 document.querySelectorAll('#center .item').forEach(el=>el.onclick=()=>select(el.dataset.id));}
function overview(){const by={};G.nodes.forEach(n=>by[n.type]=(by[n.type]||0)+1);const fl={};G.nodes.forEach(n=>n.flags.forEach(f=>fl[f]=(fl[f]||0)+1));
 $('#center').innerHTML=`<h2>Project</h2><p class="t">Built ${esc(G.meta.generatedAt)} · git ${esc((G.meta.gitHead||'-').slice(0,10))} · ${G.edges.length} references</p><div class="stats">${Object.entries(by).map(([k,v])=>`<div class="stat"><b>${v}</b>${esc(k)}</div>`).join('')}</div>
 <h2>Flags</h2><div class="stats">${Object.entries(fl).map(([k,v])=>`<div class="stat"><b>${v}</b>${badge(k)}</div>`).join('')}</div>
 <h2>Package findings (${G.findings.length})</h2>${G.findings.map(f=>`<div class="ev">${esc(f.detail)}<code>${esc(f.file)}:${f.line}</code></div>`).join('')}
 <h2>Not resolved (${G.unresolved.length})</h2>${G.unresolved.slice(0,50).map(u=>`<div class="ev">${esc(u.reason)}<code>${esc(u.file)}:${u.line}</code></div>`).join('')}`;}
$('#q').oninput=list;$('#type').onchange=list;$('#flag').onchange=list;$('#tabMap').onclick=()=>selected?neighborhood(selected):overview();$('#tabProc').onclick=processes;$('#tabOverview').onclick=overview;
list();const h=decodeURIComponent(location.hash.slice(1));if(N[h])select(h);else overview();
</script></body></html>
"""


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def emit(obj, as_json):
    if as_json:
        print(json.dumps(obj, indent=1, default=str))
        return True
    return False


def cmd_build(args, root):
    g = build(root, quiet=args.json)
    if args.json:
        emit({"nodes": len(g["nodes"]), "edges": len(g["edges"]), **{k: g["meta"][k] for k in ("changed", "removed", "reused")}}, True)


def cmd_status(args, root):
    gp = root / DATA_DIR / GRAPH_FILE
    if not gp.is_file():
        print("fslp-map: no map yet. Run: fslp-map build")
        return 1
    g = json.loads(gp.read_text(encoding="utf-8"))
    project = read_project(root)
    files = scan_files(root, project)
    cache = json.loads((root / DATA_DIR / CACHE_FILE).read_text(encoding="utf-8"))["files"]
    stale = []
    for rel, kind in files.items():
        if kind == "lwc":
            continue
        if rel not in cache or cache[rel]["sha"] != sha((root / rel).read_bytes()):
            stale.append(rel)
    status = {"generatedAt": g["meta"]["generatedAt"], "gitHead": g["meta"]["gitHead"], "currentHead": git_head(root),
              "nodes": len(g["nodes"]), "edges": len(g["edges"]), "staleFiles": stale}
    if not emit(status, args.json):
        print("Map built {} at git {}; HEAD is {}.".format(status["generatedAt"], (status["gitHead"] or "-")[:10], (status["currentHead"] or "-")[:10]))
        print("{} components, {} references. {}".format(status["nodes"], status["edges"],
              "Fresh." if not stale else "{} changed files; any query refreshes them.".format(len(stale))))
    return 0


def pick(graph, query):
    ids = graph.resolve(query)
    if not ids:
        hits = graph.search(query, 8)
        msg = "fslp-map: nothing named {!r}.".format(query)
        if hits:
            msg += " Did you mean: " + ", ".join(h["id"] for h in hits)
        raise SystemExit(msg)
    return ids


def cmd_search(args, root):
    g = Graph(ensure_graph(root, not args.no_refresh))
    hits = g.search(" ".join(args.text), args.limit)
    if emit([{"id": h["id"], "type": h["type"], "location": loc(h), "flags": h["flags"]} for h in hits], args.json):
        return
    for h in hits:
        print("{:<16} {:<60} {} {}".format(h["type"], h["id"], loc(h), " ".join(h["flags"])))


def cmd_show(args, root):
    g = Graph(ensure_graph(root, not args.no_refresh))
    for nid in pick(g, args.target):
        if args.json:
            emit({"node": g.nodes[nid], "uses": g.out.get(nid, []), "used_by": g.inc.get(nid, [])}, True)
        else:
            print_node(g, nid)


def cmd_impact(args, root):
    data = ensure_graph(root, not args.no_refresh)
    g = Graph(data)
    ids = pick(g, args.target)
    diff_files = None
    if args.base or args.files or args.worktree:
        diff_files = changed_files(root, args.base, args.files.split(",") if args.files else None)
    rep = impact_report(g, ids, args.depth, diff_files)
    if emit(rep, args.json):
        return
    print_impact(rep, g, "Impact of " + ", ".join(ids))


def cmd_diff(args, root):
    data = ensure_graph(root, not args.no_refresh)
    g = Graph(data)
    files = changed_files(root, args.base, args.files.split(",") if args.files else None)
    gone = deleted_field_names(root, args.base, args.files)
    removed = sorted({"field:{}.{}".format(o, f) for o, f in gone if "field:{}.{}".format(o, f) in g.nodes})
    changed = sorted({n["id"] for n in g.nodes.values() if n.get("file") in files and n["type"] != "package"} - set(removed))
    out = {"changed_files": files, "removed_fields": ["{}.{}".format(o, f) for o, f in gone]}
    out["removed_impact"] = impact_report(g, removed, args.depth, files) if removed else None
    rep = impact_report(g, changed, args.depth, files) if changed else None
    if rep:
        # The change's own lines are known to its author: keep what it reaches.
        rep["direct"] = [r for r in rep["direct"] if r["in_diff"] is False]
    out["changed_impact"] = rep
    if emit(out, args.json):
        return
    print("Changed files ({}):".format(len(files)))
    for f in files:
        print("  " + f)
    if out["removed_impact"]:
        print()
        print_impact(out["removed_impact"], g, "Still referencing the removed name " + ", ".join(out["removed_fields"]))
    if rep:
        print()
        print_impact(rep, g, "Outside the diff: components that use what changed")


def cmd_explain(args, root):
    g = Graph(ensure_graph(root, not args.no_refresh))
    processes = load_processes()
    if args.process:
        rep = explain_process(g, args.process, processes)
        if not emit(rep, args.json):
            print_process(rep)
        return
    if not args.target:
        if not emit(processes, args.json):
            for p in processes.get("processes", []):
                print("{:<32} {}".format(p["id"], p["name"]))
        return
    for nid in pick(g, args.target):
        hits = process_hits(g, nid, processes)
        if args.json:
            emit({"node": nid, "processes": hits}, True)
            continue
        print_node(g, nid)
        if hits:
            print("  Field Service processes:")
            for h in hits:
                print("    {} ({}): {}".format(h["name"], h["process"], "; ".join(h["why"])))


def cmd_html(args, root):
    data = ensure_graph(root, not args.no_refresh)
    out = Path(args.out) if args.out else root / DATA_DIR / "map.html"
    write_html(data, out, load_processes())
    print("fslp-map: wrote " + str(out))


def cmd_watch(args, root):
    print("fslp-map: watching {} (Ctrl+C to stop)".format(root))
    last = None
    out = root / DATA_DIR / "map.html"
    while True:
        project = read_project(root)
        files = scan_files(root, project)
        stamp = sorted((f, (root / f).stat().st_mtime_ns) for f in files)
        if stamp != last:
            data = build(root, quiet=True)
            write_html(data, out, load_processes())
            print("{} map refreshed: {} parsed, {} unchanged -> {}".format(
                time.strftime("%H:%M:%S"), len(data["meta"]["changed"]), data["meta"]["reused"], out))
            last = stamp
            if args.once:
                return
        time.sleep(args.interval)


def main(argv=None):
    p = argparse.ArgumentParser(prog="fslp-map", description=__doc__.split("\n\n")[0])
    p.add_argument("--root", help="Salesforce DX project root (default: nearest folder with sfdx-project.json)")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--no-refresh", action="store_true", help="use the saved map without re-reading changed files")
    p.add_argument("--version", action="version", version="fslp-map " + VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="build or refresh the map (incremental)")
    sub.add_parser("status", help="show when the map was built and which files changed since")
    s = sub.add_parser("search", help="find components by name, file or attribute")
    s.add_argument("text", nargs="+")
    s.add_argument("--limit", type=int, default=40)
    s = sub.add_parser("show", help="a component with what it uses and what uses it")
    s.add_argument("target")
    s = sub.add_parser("impact", help="what a change to this field, class, flow or component affects")
    s.add_argument("target")
    s.add_argument("--depth", type=int, default=2)
    s.add_argument("--base", help="mark which references are inside the git diff against this ref")
    s.add_argument("--worktree", action="store_true", help="compare with uncommitted changes")
    s.add_argument("--files", help="comma-separated changed files when git is not available")
    s = sub.add_parser("diff", help="impact of the files changed in git")
    s.add_argument("--base", help="git ref to compare with (default: uncommitted changes)")
    s.add_argument("--files", help="comma-separated changed files instead of git")
    s.add_argument("--depth", type=int, default=2)
    s = sub.add_parser("explain", help="explain an FSL business process or a component")
    s.add_argument("target", nargs="?")
    s.add_argument("--process", help="process id, for example preventive-maintenance-generation")
    s = sub.add_parser("html", help="write the interactive HTML map")
    s.add_argument("--out")
    s = sub.add_parser("watch", help="rebuild the map and HTML when files change")
    s.add_argument("--interval", type=float, default=2.0)
    s.add_argument("--once", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    root = Path(args.root).resolve() if args.root else find_root(os.getcwd())
    if root is None or not (root / "sfdx-project.json").is_file():
        print("fslp-map: no sfdx-project.json here or in a parent folder. Run it inside a Salesforce DX project or pass --root.", file=sys.stderr)
        return 2
    handlers = {"build": cmd_build, "status": cmd_status, "search": cmd_search, "show": cmd_show, "impact": cmd_impact,
                "diff": cmd_diff, "explain": cmd_explain, "html": cmd_html, "watch": cmd_watch}
    try:
        return handlers[args.cmd](args, root) or 0
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
