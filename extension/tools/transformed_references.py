"""Build and verify narrowly transformed references from pinned clean captures."""
from __future__ import annotations

import copy
import hashlib
import html
import json
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from extension.tools.artifact_isolation import (
  IsolationContract,
  Status,
  _DomParser,
  _Node,
  _Text,
  _VOID_ELEMENTS,
  _element_index,
  url_matches_expected,
)
from src.crawler.state.hashing import (
  html_hash,
  raw_html_state_identity_hash,
  state_dedup_key,
)


SCHEMA_VERSION = "transformed-clean-reference-requirements-v1"
APPROVAL_SCHEMA_VERSION = "transformed-clean-reference-approval-v1"
CAPTURE_SCHEMA_VERSION = "transformed-clean-reference-capture-v1"
REFERENCE_KIND = "transformed_clean_reference"
BUILDER_SOURCE = "extension/tools/build_transformed_references.py"


class TransformedReferenceError(ValueError):
  """Raised when transformed-reference authorization or evidence is unsafe."""


def _read_json(path: Path) -> dict[str, Any]:
  value = json.loads(path.read_text(encoding="utf-8"))
  if not isinstance(value, dict):
    raise TransformedReferenceError(f"JSON object required: {path}")
  return value


def _canonical_bytes(value: Any) -> bytes:
  return json.dumps(
    value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
  ).encode("utf-8")


def _digest(value: bytes) -> str:
  return hashlib.sha256(value).hexdigest()


def _json_digest(value: Any) -> str:
  return _digest(_canonical_bytes(value))


def _required_string(value: object, label: str) -> str:
  if not isinstance(value, str) or not value.strip():
    raise TransformedReferenceError(f"{label} must be a nonempty string")
  return value.strip()


def _digest_string(value: object, label: str) -> str:
  digest = _required_string(value, label)
  if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
    raise TransformedReferenceError(f"{label} must be a lowercase SHA-256 digest")
  return digest


def _exact_keys(value: object, required: set[str], optional: set[str], label: str) -> dict[str, Any]:
  if not isinstance(value, dict):
    raise TransformedReferenceError(f"{label} must be an object")
  missing = sorted(required - set(value))
  unknown = sorted(set(value) - required - optional)
  if missing or unknown:
    raise TransformedReferenceError(
      f"{label} has invalid keys: missing={missing}, unknown={unknown}")
  return value


def _safe_relative_path(value: object, label: str) -> Path:
  path = Path(_required_string(value, label))
  if path.is_absolute() or not path.parts or ".." in path.parts:
    raise TransformedReferenceError(f"{label} must be a safe relative path")
  return path


def _path_within(root: Path, relative: Path, label: str) -> Path:
  root = root.resolve()
  candidate = (root / relative).resolve()
  try:
    candidate.relative_to(root)
  except ValueError as exc:
    raise TransformedReferenceError(f"{label} escapes its configured root") from exc
  return candidate


def tree_sha256(root: Path) -> str:
  """Hash every regular file path and byte digest in a captured reference tree."""
  root = root.resolve(strict=True)
  records: list[dict[str, str]] = []
  for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
    if path.is_symlink():
      raise TransformedReferenceError(f"reference trees may not contain symlinks: {path}")
    if path.is_file():
      records.append({
        "path": path.relative_to(root).as_posix(),
        "sha256": _digest(path.read_bytes()),
      })
  if not records:
    raise TransformedReferenceError(f"reference tree contains no files: {root}")
  return _json_digest(records)


def _validate_identity(value: object, label: str, *, allow_url: bool = False) -> dict[str, Any]:
  optional = {"url"} if allow_url else set()
  data = _exact_keys(
    value, {"focused_state", "route", "canonical_state"}, optional, label)
  _required_string(data["focused_state"], f"{label}.focused_state")
  _required_string(data["route"], f"{label}.route")
  canonical = data["canonical_state"]
  if canonical is not None:
    _required_string(canonical, f"{label}.canonical_state")
  if "url" in data:
    _required_string(data["url"], f"{label}.url")
  return dict(data)


def _validate_dom_transform(value: object, label: str) -> dict[str, Any]:
  data = _exact_keys(value, {"operation", "target_path", "before", "after"}, set(), label)
  operation = _required_string(data["operation"], f"{label}.operation")
  if operation not in {"replace_text", "insert_text"}:
    raise TransformedReferenceError(
      f"{label}.operation must be replace_text or insert_text")
  _required_string(data["target_path"], f"{label}.target_path")
  if operation == "replace_text":
    if not isinstance(data["before"], str) or not isinstance(data["after"], str):
      raise TransformedReferenceError(f"{label} replacement before/after must be strings")
    if data["before"] == data["after"]:
      raise TransformedReferenceError(f"{label} replacement must change text")
  else:
    if data["before"] is not None:
      raise TransformedReferenceError(f"{label} insertion before must be null")
    _required_string(data["after"], f"{label}.after")
  return dict(data)


def _validate_ax_transform(value: object, label: str) -> dict[str, Any]:
  if not isinstance(value, dict):
    raise TransformedReferenceError(f"{label} must be an object")
  operation = _required_string(value.get("operation"), f"{label}.operation")
  if operation == "replace_line":
    data = _exact_keys(value, {"operation", "before", "after"}, set(), label)
    before = _required_string(data["before"], f"{label}.before")
    after = _required_string(data["after"], f"{label}.after")
    if "\n" in before or "\r" in before or "\n" in after or "\r" in after:
      raise TransformedReferenceError(f"{label} replacement values must be single AX lines")
    if before == after:
      raise TransformedReferenceError(f"{label} replacement must change an AX line")
  elif operation == "replace_line_in_context":
    data = _exact_keys(value, {"operation", "before", "after"}, set(), label)
    before, after = data["before"], data["after"]
    if (not isinstance(before, list) or not isinstance(after, list)
        or len(before) < 3 or len(after) != len(before)):
      raise TransformedReferenceError(
        f"{label} contextual replacement requires equal before/after blocks "
        "with at least three lines")
    if any(not isinstance(line, str) or not line for line in before + after):
      raise TransformedReferenceError(
        f"{label} contextual replacement lines must be nonempty strings")
    if any("\n" in line or "\r" in line for line in before + after):
      raise TransformedReferenceError(
        f"{label} contextual replacement values must be complete AX lines")
    changed = [index for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1]]
    if len(changed) != 1:
      raise TransformedReferenceError(
        f"{label} contextual replacement must change exactly one AX line")
    if changed[0] in {0, len(before) - 1}:
      raise TransformedReferenceError(
        f"{label} contextual replacement must preserve surrounding AX lines")
  elif operation == "insert_line":
    data = _exact_keys(value, {"operation", "before", "after"}, set(), label)
    before, after = data["before"], data["after"]
    if (not isinstance(before, list) or not before
        or not isinstance(after, list) or len(after) != len(before) + 1):
      raise TransformedReferenceError(
        f"{label} insertion requires nonempty before lines and exactly one added after line")
    if any(not isinstance(line, str) or not line for line in before + after):
      raise TransformedReferenceError(f"{label} insertion lines must be nonempty strings")
    if any("\n" in line or "\r" in line for line in before + after):
      raise TransformedReferenceError(f"{label} insertion values must be complete AX lines")
    candidates = [index for index in range(len(after)) if after[:index] + after[index + 1:] == before]
    if len(candidates) != 1:
      raise TransformedReferenceError(
        f"{label} after must equal before with exactly one unambiguous inserted line")
  else:
    raise TransformedReferenceError(
      f"{label}.operation must be replace_line, replace_line_in_context, or insert_line")
  return dict(data)


def _validate_consequence(value: object, label: str) -> dict[str, Any]:
  data = _exact_keys(
    value, {"consequence_id", "dom", "accessibility"}, set(), label)
  consequence_id = _required_string(data["consequence_id"], f"{label}.consequence_id")
  dom = _validate_dom_transform(data["dom"], f"{label}.dom")
  accessibility = data["accessibility"]
  if not isinstance(accessibility, dict):
    raise TransformedReferenceError(f"{label}.accessibility must be an object")
  mode = _required_string(accessibility.get("mode"), f"{label}.accessibility.mode")
  if mode == "transform":
    accessibility = _exact_keys(
      accessibility, {"mode", "association", "operations"}, set(),
      f"{label}.accessibility")
    association = _exact_keys(
      accessibility["association"],
      {"basis", "dom_target_path", "reviewed_context"}, set(),
      f"{label}.accessibility.association")
    if association["basis"] != "independent_review":
      raise TransformedReferenceError(
        f"{label}.accessibility.association.basis must be independent_review")
    if association["dom_target_path"] != dom["target_path"]:
      raise TransformedReferenceError(
        f"{label} AX consequence is associated with a different DOM target")
    _required_string(
      association["reviewed_context"],
      f"{label}.accessibility.association.reviewed_context")
    operations = accessibility["operations"]
    if not isinstance(operations, list) or not operations:
      raise TransformedReferenceError(
        f"{label}.accessibility.operations must be nonempty")
    normalized_operations = [
      _validate_ax_transform(operation, f"{label}.accessibility.operations[{index}]")
      for index, operation in enumerate(operations)
    ]
    for index, operation in enumerate(normalized_operations):
      if operation["operation"] != "replace_line_in_context":
        continue
      operation_label = f"{label}.accessibility.operations[{index}]"
      if dom["operation"] != "insert_text":
        raise TransformedReferenceError(
          f"{operation_label} requires an insert_text DOM consequence")
      inserted_text = dom["after"]
      if (not isinstance(inserted_text, str) or not inserted_text
          or inserted_text != inserted_text.strip()
          or "\n" in inserted_text or "\r" in inserted_text):
        raise TransformedReferenceError(
          f"{operation_label} requires one exact inserted DOM text value")
      changed = [
        offset for offset, pair in enumerate(zip(operation["before"], operation["after"]))
        if pair[0] != pair[1]
      ]
      assert len(changed) == 1
      changed_before = operation["before"][changed[0]]
      indentation = changed_before[:len(changed_before) - len(changed_before.lstrip(" "))]
      if changed_before != f"{indentation}- status":
        raise TransformedReferenceError(
          f"{operation_label} must change an empty AX status node")
      if operation["after"][changed[0]] != f"{changed_before}: {inserted_text}":
        raise TransformedReferenceError(
          f"{operation_label} AX status text must equal the inserted DOM text")
    normalized_accessibility = {
      **accessibility,
      "association": dict(association),
      "operations": normalized_operations,
    }
  elif mode == "unchanged":
    accessibility = _exact_keys(
      accessibility, {"mode", "reviewed_justification"}, set(),
      f"{label}.accessibility")
    _required_string(
      accessibility["reviewed_justification"],
      f"{label}.accessibility.reviewed_justification")
    normalized_accessibility = dict(accessibility)
  else:
    raise TransformedReferenceError(
      f"{label}.accessibility.mode must be transform or unchanged")
  return {
    "consequence_id": consequence_id,
    "dom": dom,
    "accessibility": normalized_accessibility,
  }


def _consequence_operations(
  authorization: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
  dom_operations = [value["dom"] for value in authorization["consequences"]]
  ax_operations = [
    operation
    for value in authorization["consequences"]
    if value["accessibility"]["mode"] == "transform"
    for operation in value["accessibility"]["operations"]
  ]
  return dom_operations, ax_operations


def _authorization_recipe(authorization: dict[str, Any]) -> dict[str, Any]:
  return {
    key: value for key, value in authorization.items()
    if key != "expected" and not key.startswith("_")
  }


def recipe_sha256(authorization: dict[str, Any]) -> str:
  return _json_digest(_authorization_recipe(authorization))


def requirements_sha256(path: Path) -> str:
  """Digest the exact reviewed requirements document bytes."""
  return _digest(path.resolve(strict=True).read_bytes())


def approval_record_sha256(path: Path) -> str:
  """Digest the exact independently reviewed approval record bytes."""
  return _digest(path.resolve(strict=True).read_bytes())


def _validate_review_approval(
  requirements_path: Path, approval_path: Path,
  authorizations: dict[str, dict[str, Any]],
) -> dict[str, str]:
  requirements_source = requirements_path.resolve(strict=True)
  approval_source = approval_path.resolve(strict=True)
  if approval_source == requirements_source:
    raise TransformedReferenceError(
      "the reviewed approval record must be separate from transformation requirements")
  try:
    document = _read_json(approval_source)
  except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise TransformedReferenceError(
      f"invalid transformed-reference approval {approval_path}: {exc}") from exc
  _exact_keys(document, {
    "schema_version", "approval_id", "review_status", "review_marker",
    "requirements_sha256", "authorizations",
  }, set(), "transformed-reference approval")
  if document["schema_version"] != APPROVAL_SCHEMA_VERSION:
    raise TransformedReferenceError("unsupported transformed-reference approval schema")
  approval_id = _required_string(document["approval_id"], "approval_id")
  if document["review_status"] != "independently-reviewed":
    raise TransformedReferenceError(
      "transformed-reference approval has not completed independent review")
  review_marker = _required_string(document["review_marker"], "approval review_marker")
  expected_requirements_digest = requirements_sha256(requirements_source)
  if (_digest_string(document["requirements_sha256"], "approval requirements_sha256")
      != expected_requirements_digest):
    raise TransformedReferenceError(
      "transformation requirements differ from the independently reviewed document")
  records = document["authorizations"]
  if not isinstance(records, list) or not records:
    raise TransformedReferenceError("approval authorizations must be a nonempty array")
  approved: dict[str, dict[str, Any]] = {}
  for index, raw in enumerate(records):
    label = f"approval authorization {index}"
    record = _exact_keys(raw, {
      "transformation_id", "case_id", "application", "contract_invariant",
      "source_reference_id", "source_tree_sha256", "recipe_sha256",
    }, set(), label)
    transformation_id = _required_string(
      record["transformation_id"], f"{label}.transformation_id")
    if transformation_id in approved:
      raise TransformedReferenceError(
        f"duplicate approved transformation id: {transformation_id}")
    approved[transformation_id] = record
  if set(approved) != set(authorizations):
    raise TransformedReferenceError(
      "approval record transformation ids do not exactly match the requirements")
  for transformation_id, authorization in authorizations.items():
    record = approved[transformation_id]
    expected = {
      "transformation_id": transformation_id,
      "case_id": authorization["case_id"],
      "application": authorization["application"],
      "contract_invariant": authorization["contract_invariant"],
      "source_reference_id": authorization["source_reference"]["reference_id"],
      "source_tree_sha256": authorization["source_reference"]["tree_sha256"],
      "recipe_sha256": recipe_sha256(authorization),
    }
    if record != expected:
      raise TransformedReferenceError(
        f"approval record contradicts transformation {transformation_id}")
  return {
    "approval_id": approval_id,
    "record_sha256": approval_record_sha256(approval_source),
    "review_marker": review_marker,
    "requirements_sha256": expected_requirements_digest,
  }


def transformed_reference_digest(
  authorization: dict[str, Any], dom_sha256: str, ax_sha256: str,
) -> str:
  return _json_digest({
    "source_tree_sha256": authorization["source_reference"]["tree_sha256"],
    "recipe_sha256": recipe_sha256(authorization),
    "dom_sha256": dom_sha256,
    "ax_sha256": ax_sha256,
    "source_association": authorization["source_association"],
    "target_association": authorization["target_association"],
  })


def load_transformation_authorizations(
  path: Path, approval_path: Path | None = None, *, allow_test_only: bool = False,
) -> dict[str, dict[str, Any]]:
  """Load strict recipes, requiring a separately trusted approval in production."""
  try:
    source = path.resolve(strict=True)
    document = _read_json(source)
  except (FileNotFoundError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise TransformedReferenceError(f"invalid transformed-reference requirements {path}: {exc}") from exc
  _exact_keys(
    document, {"schema_version", "review_status", "review_marker", "authorizations"},
    set(), "transformed-reference requirements")
  if document["schema_version"] != SCHEMA_VERSION:
    raise TransformedReferenceError("unsupported transformed-reference requirements schema")
  review_status = _required_string(document["review_status"], "review_status")
  if review_status not in {"approved", "test-only"}:
    raise TransformedReferenceError("review_status must be approved or test-only")
  if review_status == "test-only" and not allow_test_only:
    raise TransformedReferenceError("test-only transformed-reference requirements are not approved")
  if review_status == "approved" and approval_path is None:
    raise TransformedReferenceError(
      "approved transformed-reference requirements require a separate reviewed approval record")
  _required_string(document["review_marker"], "review_marker")
  items = document["authorizations"]
  if not isinstance(items, list) or not items:
    raise TransformedReferenceError("authorizations must be a nonempty array")

  authorizations: dict[str, dict[str, Any]] = {}
  outputs: set[Path] = set()
  case_sides: set[tuple[str, str]] = set()
  for index, raw in enumerate(items):
    label = f"authorization {index}"
    item = _exact_keys(raw, {
      "transformation_id", "recipe_version", "case_id", "application",
      "contract_invariant", "output_subdir", "source_reference", "source_association",
      "target_association", "consequences", "authoritative_evidence", "expected",
    }, set(), label)
    transformation_id = _required_string(item["transformation_id"], f"{label}.transformation_id")
    if transformation_id in authorizations:
      raise TransformedReferenceError(f"duplicate transformation id: {transformation_id}")
    if item["recipe_version"] != 1:
      raise TransformedReferenceError(f"{label}.recipe_version must be 1")
    case_id = _required_string(item["case_id"], f"{label}.case_id")
    application = _required_string(item["application"], f"{label}.application")
    if application not in {"course-portal", "finance-portal"}:
      raise TransformedReferenceError(f"{label}.application is unsupported")
    side = _required_string(item["contract_invariant"], f"{label}.contract_invariant")
    if side not in {"clean", "seeded"}:
      raise TransformedReferenceError(f"{label}.contract_invariant must be clean or seeded")
    if (case_id, side) in case_sides:
      raise TransformedReferenceError(f"duplicate transformed reference for {case_id} {side}")
    case_sides.add((case_id, side))
    output = _safe_relative_path(item["output_subdir"], f"{label}.output_subdir")
    if output in outputs:
      raise TransformedReferenceError(f"duplicate transformed-reference output: {output}")
    outputs.add(output)

    source_reference = _exact_keys(item["source_reference"], {
      "reference_id", "run_subdir", "destination_state", "tree_sha256",
      "clean_profile", "seeded_mutations_activated",
    }, set(), f"{label}.source_reference")
    _required_string(source_reference["reference_id"], f"{label}.source_reference.reference_id")
    _safe_relative_path(source_reference["run_subdir"], f"{label}.source_reference.run_subdir")
    _required_string(
      source_reference["destination_state"], f"{label}.source_reference.destination_state")
    _digest_string(source_reference["tree_sha256"], f"{label}.source_reference.tree_sha256")
    clean_profile = _required_string(
      source_reference["clean_profile"], f"{label}.source_reference.clean_profile")
    expected_profile = f"{application}-clean"
    if clean_profile != expected_profile:
      raise TransformedReferenceError(
        f"{label} must use clean profile {expected_profile!r}")
    if source_reference["seeded_mutations_activated"] is not False:
      raise TransformedReferenceError(f"{label} source must declare mutations inactive")

    associations: dict[str, dict[str, Any]] = {}
    for association_name in ("source_association", "target_association"):
      association = _exact_keys(
        item[association_name], {"source", "trigger", "destination"}, set(),
        f"{label}.{association_name}")
      _validate_identity(
        association["source"], f"{label}.{association_name}.source")
      _validate_identity(
        association["destination"], f"{label}.{association_name}.destination",
        allow_url=True)
      trigger = association["trigger"]
      if not isinstance(trigger, dict) or not trigger:
        raise TransformedReferenceError(
          f"{label}.{association_name}.trigger must be nonempty")
      for key, value in trigger.items():
        _required_string(key, f"{label}.{association_name}.trigger key")
        _required_string(value, f"{label}.{association_name}.trigger.{key}")
      associations[association_name] = association
    for part in ("source", "destination"):
      source_identity = associations["source_association"][part]
      target_identity = associations["target_association"][part]
      for key in ("route", "canonical_state"):
        if source_identity.get(key) != target_identity.get(key):
          raise TransformedReferenceError(
            f"{label} may transform content only; {part}.{key} must remain unchanged")
      if source_identity.get("url") != target_identity.get("url"):
        raise TransformedReferenceError(
          f"{label} may transform content only; {part}.url must remain unchanged")

    consequences = item["consequences"]
    if not isinstance(consequences, list) or not consequences:
      raise TransformedReferenceError(f"{label}.consequences must be nonempty")
    normalized_consequences = [
      _validate_consequence(value, f"{label}.consequences[{offset}]")
      for offset, value in enumerate(consequences)
    ]
    consequence_ids = [value["consequence_id"] for value in normalized_consequences]
    if len(consequence_ids) != len(set(consequence_ids)):
      raise TransformedReferenceError(f"{label} repeats a consequence id")
    targets = [value["dom"]["target_path"] for value in normalized_consequences]
    if len(targets) != len(set(targets)):
      raise TransformedReferenceError(f"{label} repeats a DOM transformation target")
    evidence = item["authoritative_evidence"]
    if (not isinstance(evidence, list) or not evidence
        or any(not isinstance(value, str) or not value.strip() for value in evidence)):
      raise TransformedReferenceError(f"{label}.authoritative_evidence must be nonempty strings")
    expected = _exact_keys(
      item["expected"], {"dom_sha256", "ax_sha256", "reference_digest"}, set(),
      f"{label}.expected")
    for key in expected:
      _digest_string(expected[key], f"{label}.expected.{key}")
    normalized = dict(item)
    normalized["consequences"] = normalized_consequences
    normalized["_requirements_path"] = source
    normalized["_review_status"] = review_status
    normalized["_review_marker"] = document["review_marker"]
    authorizations[transformation_id] = normalized
  if review_status == "approved":
    assert approval_path is not None
    approval = _validate_review_approval(path, approval_path, authorizations)
    for authorization in authorizations.values():
      authorization["_approval"] = approval
  return authorizations


def _index_tree(html_text: str) -> tuple[_Node, dict[str, _Node | _Text]]:
  parser = _DomParser()
  parser.feed(html_text)
  indexed: dict[str, _Node | _Text] = {}
  ambiguous: set[str] = set()

  def add(key: str, node: _Node | _Text) -> None:
    if key in indexed:
      ambiguous.add(key)
    else:
      indexed[key] = node

  def visit(node: _Node, parent_key: str, scopes: tuple[str, ...], child_index: int) -> None:
    test_id = node.attrs.get("data-testid", "").strip()
    element_id = node.attrs.get("id", "").strip()
    child_scopes = scopes + ((test_id,) if test_id else ())
    if test_id:
      key = f"testid:{test_id}"
    elif element_id:
      key = f"id:{element_id}"
    else:
      key = f"{parent_key}>{node.tag}[{_element_index(node)}]"
    node.key, node.scopes = key, child_scopes
    node.parent_key, node.child_index = parent_key, child_index
    add(key, node)
    for index, child in enumerate(node.children):
      if isinstance(child, _Node):
        visit(child, key, child_scopes, index)
      else:
        child.key = f"{key}>#text[{index}]"
        child.scopes = child_scopes
        child.parent_key, child.child_index = key, index
        add(child.key, child)

  for index, child in enumerate(parser.root.children):
    if isinstance(child, _Node):
      visit(child, "document", (), index)
    else:
      child.key = f"document>#text[{index}]"
      child.parent_key, child.child_index = "document", index
      add(child.key, child)
  if ambiguous:
    raise TransformedReferenceError(
      "source DOM has ambiguous identities: " + ", ".join(sorted(ambiguous)))
  return parser.root, indexed


def _serialize_dom(node: _Node | _Text) -> str:
  if isinstance(node, _Text):
    return html.escape(node.value, quote=False)
  if node.tag == "#document":
    return "".join(_serialize_dom(child) for child in node.children)
  attributes = "".join(
    f' {html.escape(name, quote=True)}="{html.escape(value, quote=True)}"'
    for name, value in sorted(node.attrs.items()))
  opening = f"<{node.tag}{attributes}>"
  if node.tag in _VOID_ELEMENTS:
    return opening
  return opening + "".join(_serialize_dom(child) for child in node.children) + f"</{node.tag}>"


def _node_text(node: _Node) -> str:
  values: list[str] = []

  def collect(value: _Node | _Text) -> None:
    if isinstance(value, _Text):
      values.append(value.value)
      return
    for child in value.children:
      collect(child)

  collect(node)
  return " ".join(" ".join(values).split())


def _labelled_region_name(
  node: _Node, indexed: dict[str, _Node | _Text], label: str,
) -> str | None:
  aria_label = node.attrs.get("aria-label", "").strip()
  labelledby = node.attrs.get("aria-labelledby", "").strip()
  region_role = node.attrs.get("role", "").strip().casefold()
  is_region = region_role == "region" or node.tag == "section"
  if not is_region or not (aria_label or labelledby):
    return None
  if aria_label and labelledby:
    raise TransformedReferenceError(
      f"{label} region has ambiguous accessible-name sources")
  if aria_label:
    region_name = aria_label
  else:
    ids = labelledby.split()
    labelled_nodes = [indexed.get(f"id:{element_id}") for element_id in ids]
    if (not ids or any(not isinstance(value, _Node) for value in labelled_nodes)):
      raise TransformedReferenceError(
        f"{label} region has unresolved aria-labelledby evidence")
    region_name = " ".join(
      _node_text(value) for value in labelled_nodes if isinstance(value, _Node)).strip()
  if not region_name or any(character in region_name for character in {'"', "\n", "\r"}):
    raise TransformedReferenceError(
      f"{label} region name cannot be represented exactly in AX context")
  return region_name


def _labelled_region_for_status(
  target: _Node, indexed: dict[str, _Node | _Text], label: str,
) -> tuple[_Node, str]:
  ancestor = target.parent
  while ancestor is not None:
    region_name = _labelled_region_name(ancestor, indexed, label)
    if region_name is not None:
      return ancestor, region_name
    ancestor = ancestor.parent
  raise TransformedReferenceError(
    f"{label} status target is not inside a uniquely labelled region")


def _is_semantic_status(node: _Node, label: str) -> bool:
  role_tokens = node.attrs.get("role", "").strip().casefold().split()
  if node.tag == "output":
    if not role_tokens:
      return True
    if role_tokens == ["status"]:
      return True
    if role_tokens == ["note"]:
      return False
    raise TransformedReferenceError(
      f"{label} output has an unsupported explicit role override")
  if len(role_tokens) > 1:
    raise TransformedReferenceError(
      f"{label} cannot resolve multiple explicit role tokens conservatively")
  if role_tokens:
    return role_tokens[0] == "status"
  return False


def _inline_style_excludes_accessibility(node: _Node) -> bool:
  declarations = node.attrs.get("style", "").split(";")
  for declaration in declarations:
    if ":" not in declaration:
      continue
    name, value = declaration.split(":", 1)
    name = name.strip().casefold()
    value = value.strip().casefold().removesuffix("!important").strip()
    if name == "display" and value == "none":
      return True
    if name == "visibility" and value in {"hidden", "collapse"}:
      return True
    if name == "content-visibility" and value == "hidden":
      return True
  return False


def _validate_status_target_exposure(target: _Node, label: str) -> None:
  current: _Node | None = target
  while current is not None:
    if "hidden" in current.attrs:
      raise TransformedReferenceError(
        f"{label} DOM status target is hidden by an HTML hidden attribute")
    if current.attrs.get("aria-hidden", "").strip().casefold() == "true":
      raise TransformedReferenceError(
        f"{label} DOM status target is excluded by aria-hidden")
    if "inert" in current.attrs:
      raise TransformedReferenceError(
        f"{label} DOM status target is inside inert content")
    if _inline_style_excludes_accessibility(current):
      raise TransformedReferenceError(
        f"{label} DOM status target is hidden by an inline style")
    current = current.parent


def _ax_role(line: str) -> str | None:
  content = line.lstrip(" ")
  if not content.startswith("- "):
    return None
  role_and_value = content[2:]
  if not role_and_value:
    return None
  role_token = role_and_value.split(maxsplit=1)[0]
  return role_token.split(":", 1)[0]


def _validate_contextual_ax_source(
  source_dom: str, source_ax: str, authorization: dict[str, Any],
) -> None:
  root, indexed = _index_tree(source_dom)
  for consequence_index, consequence in enumerate(authorization["consequences"]):
    accessibility = consequence["accessibility"]
    if accessibility["mode"] != "transform":
      continue
    for operation_index, operation in enumerate(accessibility["operations"]):
      if operation["operation"] != "replace_line_in_context":
        continue
      label = (
        f"consequence {consequence_index} contextual AX operation {operation_index}")
      target = indexed.get(consequence["dom"]["target_path"])
      if not isinstance(target, _Node):
        raise TransformedReferenceError(
          f"{label} DOM target is not a uniquely identified element")
      if target.attrs.get("role", "").strip().casefold() != "status":
        raise TransformedReferenceError(
          f"{label} DOM target must have role=status")
      _validate_status_target_exposure(target, label)
      if target.children:
        raise TransformedReferenceError(
          f"{label} clean DOM status target must be empty")
      region, region_name = _labelled_region_for_status(target, indexed, label)

      dom_region_names: list[str] = []

      def collect_regions(node: _Node) -> None:
        name = _labelled_region_name(node, indexed, label)
        if name is not None:
          dom_region_names.append(name)
        for child in node.children:
          if isinstance(child, _Node):
            collect_regions(child)

      collect_regions(root)
      if dom_region_names.count(region_name) != 1:
        raise TransformedReferenceError(
          f"{label} target DOM region name is not globally unique")

      expected_ax_region = f'- region "{region_name}":'
      ax_region_count = sum(
        line.lstrip(" ") == expected_ax_region
        for line in source_ax.replace("\r\n", "\n").replace("\r", "\n").split("\n")
      )
      if ax_region_count != 1:
        raise TransformedReferenceError(
          f"{label} target AX region name is not globally unique")

      status_descendants: list[_Node] = []

      def collect_statuses(node: _Node) -> None:
        if _is_semantic_status(node, label):
          status_descendants.append(node)
        for child in node.children:
          if isinstance(child, _Node):
            collect_statuses(child)

      collect_statuses(region)
      if len(status_descendants) != 1 or status_descendants[0] is not target:
        raise TransformedReferenceError(
          f"{label} DOM status target is not unique within its labelled region")

      source_ax_lines = source_ax.replace("\r\n", "\n").replace("\r", "\n").split("\n")
      ax_region_matches = [
        offset for offset, line in enumerate(source_ax_lines)
        if line.lstrip(" ") == expected_ax_region
      ]
      assert len(ax_region_matches) == 1
      region_offset = ax_region_matches[0]
      region_indent = len(source_ax_lines[region_offset]) - len(
        source_ax_lines[region_offset].lstrip(" "))
      region_end = len(source_ax_lines)
      for offset in range(region_offset + 1, len(source_ax_lines)):
        line = source_ax_lines[offset]
        if line and len(line) - len(line.lstrip(" ")) <= region_indent:
          region_end = offset
          break
      ax_statuses = [
        (offset, line)
        for offset, line in enumerate(
          source_ax_lines[region_offset + 1:region_end], start=region_offset + 1)
        if _ax_role(line) == "status"
      ]
      if len(ax_statuses) != 1:
        raise TransformedReferenceError(
          f"{label} AX target region does not contain exactly one status node")

      changed = [
        offset for offset, pair in enumerate(zip(operation["before"], operation["after"]))
        if pair[0] != pair[1]
      ]
      assert len(changed) == 1
      changed_line = operation["before"][changed[0]]
      if ax_statuses[0][1] != changed_line:
        raise TransformedReferenceError(
          f"{label} contextual replacement does not change the unique AX status node")
      changed_indent = len(changed_line) - len(changed_line.lstrip(" "))
      ancestor_lines = [
        (offset, line) for offset, line in enumerate(operation["before"][:changed[0]])
        if len(line) - len(line.lstrip(" ")) < changed_indent
      ]
      if (not ancestor_lines
          or ancestor_lines[-1][1].lstrip(" ") != expected_ax_region):
        raise TransformedReferenceError(
          f"{label} AX context does not identify the target's labelled DOM region")


def apply_dom_transformations(source: str, transformations: list[dict[str, Any]]) -> str:
  root, indexed = _index_tree(source)
  for index, transformation in enumerate(transformations):
    target_path = transformation["target_path"]
    target = indexed.get(target_path)
    if target is None:
      raise TransformedReferenceError(
        f"DOM transformation {index} target is missing: {target_path}")
    if transformation["operation"] == "replace_text":
      if not isinstance(target, _Text):
        raise TransformedReferenceError(
          f"DOM transformation {index} target is not a text node: {target_path}")
      if target.value != transformation["before"]:
        raise TransformedReferenceError(
          f"DOM transformation {index} before text does not match {target_path}")
      target.value = transformation["after"]
    else:
      if not isinstance(target, _Node):
        raise TransformedReferenceError(
          f"DOM transformation {index} insertion target is not an element: {target_path}")
      if target.children:
        raise TransformedReferenceError(
          f"DOM transformation {index} insertion target is not empty: {target_path}")
      target.children.append(_Text(transformation["after"], target))
  return _serialize_dom(root)


def apply_ax_transformations(source: str, transformations: list[dict[str, Any]]) -> str:
  lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
  for index, transformation in enumerate(transformations):
    before, after = transformation["before"], transformation["after"]
    if transformation["operation"] == "replace_line":
      matches = [offset for offset, line in enumerate(lines) if line == before]
      if len(matches) != 1:
        raise TransformedReferenceError(
          f"AX transformation {index} expected one exact line, found {len(matches)}")
      lines[matches[0]] = after
    elif transformation["operation"] in {"replace_line_in_context", "insert_line"}:
      width = len(before)
      matches = [
        offset for offset in range(len(lines) - width + 1)
        if lines[offset:offset + width] == before
      ]
      if len(matches) != 1:
        raise TransformedReferenceError(
          f"AX transformation {index} expected one exact context, found {len(matches)}")
      offset = matches[0]
      lines[offset:offset + width] = after
    else:
      raise TransformedReferenceError(
        f"AX transformation {index} has unsupported operation")
  return "\n".join(lines)


def _state_entry(metadata: dict[str, Any], selector: str) -> dict[str, Any]:
  matches = [entry for entry in metadata.get("states", []) if isinstance(entry, dict) and selector in {
    entry.get("state_id"), entry.get("benchmark_state_id"), entry.get("focused_state_name"),
  }]
  if len(matches) != 1:
    raise TransformedReferenceError(
      f"source destination state {selector!r} resolved {len(matches)} times")
  return matches[0]


def _url_matches(actual: object, expected: object) -> bool:
  if not isinstance(actual, str) or not isinstance(expected, str):
    return False
  parsed = urlsplit(actual)
  base_url = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else None
  return url_matches_expected(actual, expected, base_url=base_url)


def _validate_source_reference(
  authorization: dict[str, Any], source_root: Path,
) -> tuple[Path, dict[str, Any], dict[str, Any], dict[str, Any], Path]:
  source_definition = authorization["source_reference"]
  run = _path_within(
    source_root, _safe_relative_path(source_definition["run_subdir"], "source run_subdir"),
    "source reference")
  required = [
    run / "reference_capture.json", run / "run_metadata.json", run / "graph.json",
    run / "transitions.json",
  ]
  missing = [str(path) for path in required if not path.is_file()]
  if missing:
    raise TransformedReferenceError(
      "source reference lacks required natural-capture artifacts: " + ", ".join(missing))
  if (run / "transformed_reference.json").exists():
    raise TransformedReferenceError("a transformed reference cannot be used as a clean source")
  observed_tree = tree_sha256(run)
  if observed_tree != source_definition["tree_sha256"]:
    raise TransformedReferenceError(
      f"source reference tree digest {observed_tree} != {source_definition['tree_sha256']}")
  capture = _read_json(run / "reference_capture.json")
  metadata = _read_json(run / "run_metadata.json")
  graph = _read_json(run / "graph.json")
  transitions_raw = json.loads((run / "transitions.json").read_text(encoding="utf-8"))
  if not isinstance(transitions_raw, list):
    raise TransformedReferenceError("source transitions must be an array")
  expected_capture = {
    "reference_id": source_definition["reference_id"],
    "case_id": authorization["case_id"],
    "application": authorization["application"],
    "profile": source_definition["clean_profile"],
    "source": authorization["source_association"]["source"],
    "destination": authorization["source_association"]["destination"],
    "trigger": authorization["source_association"]["trigger"],
    "seeded_mutations_activated": False,
  }
  errors = [
    f"source provenance {key} does not match authorization"
    for key, value in expected_capture.items() if capture.get(key) != value
  ]
  if capture.get("schema_version") != "clean-graph-reference-capture-v1":
    errors.append("source provenance is not a natural clean-reference capture")
  if metadata.get("app_name") != authorization["application"]:
    errors.append("source run application does not match authorization")
  if metadata.get("state_count") != 2 or metadata.get("transition_count") != 1:
    errors.append("source run must contain exactly two states and one transition")
  if metadata.get("source_script") != "extension/tools/capture_graph_references.py":
    errors.append("source run was not produced by the packaged clean-reference tool")
  source = authorization["source_association"]["source"]
  source_entry = _state_entry(metadata, source["focused_state"])
  if (source_entry.get("route") != source["route"]
      or source_entry.get("benchmark_state_id") != source["canonical_state"]):
    errors.append("source state metadata does not match authorization")
  source_state_id = _required_string(source_entry.get("state_id"), "source state_id")
  destination_entry = _state_entry(metadata, source_definition["destination_state"])
  destination = authorization["source_association"]["destination"]
  if (destination_entry.get("focused_state_name") != destination["focused_state"]
      or destination_entry.get("route") != destination["route"]
      or destination_entry.get("benchmark_state_id") != destination["canonical_state"]):
    errors.append("source destination metadata does not match authorization")
  state_id = _required_string(destination_entry.get("state_id"), "source destination state_id")
  state_dir = run / "states" / state_id
  state_metadata = _read_json(state_dir / "metadata.json")
  if state_metadata.get("route") != destination["route"]:
    errors.append("source destination artifact route does not match authorization")
  focused = state_metadata.get("focused_acquisition", {})
  if (not isinstance(focused, dict)
      or focused.get("focused_state_name") != destination["focused_state"]
      or focused.get("benchmark_state_id") != destination["canonical_state"]):
    errors.append("source destination focused identity does not match authorization")
  if "url" in destination and not _url_matches(state_metadata.get("url"), destination["url"]):
    errors.append("source destination URL does not match authorization")
  nodes = graph.get("nodes", [])
  graph_nodes = [node for node in nodes if isinstance(node, dict) and node.get("state_id") == state_id]
  if len(graph_nodes) != 1:
    errors.append("source graph does not contain exactly one destination node")
  transitions = [
    item for item in transitions_raw
    if isinstance(item, dict) and item.get("to") == state_id
  ]
  if len(transitions) != 1:
    errors.append("source graph does not contain exactly one destination transition")
  else:
    if transitions[0].get("from") != source_state_id:
      errors.append("source transition does not originate at the authorized source state")
    primary = transitions[0].get("action", {}).get("primary_trigger", {})
    trigger = authorization["source_association"]["trigger"]
    for key, value in trigger.items():
      if key == "action_text":
        if transitions[0].get("action", {}).get("text") != value:
          errors.append("source transition action text does not match authorization")
      elif not isinstance(primary, dict) or primary.get(key) != value:
        errors.append(f"source transition trigger {key} does not match authorization")
  if errors:
    raise TransformedReferenceError("; ".join(errors))
  for artifact in (state_dir / "dom.html", state_dir / "aria_snapshot.json"):
    if not artifact.is_file():
      raise TransformedReferenceError(f"source destination artifact is missing: {artifact}")
  return run, capture, metadata, state_metadata, state_dir


def _derive_artifacts(
  authorization: dict[str, Any], source_root: Path,
) -> tuple[dict[str, Any], str, dict[str, Any], dict[str, Any], dict[str, Any], Path]:
  run, capture, metadata, state_metadata, state_dir = _validate_source_reference(
    authorization, source_root)
  source_dom = (state_dir / "dom.html").read_text(encoding="utf-8")
  source_ax = _read_json(state_dir / "aria_snapshot.json")
  raw_ax = source_ax.get("raw")
  if not isinstance(raw_ax, str):
    raise TransformedReferenceError("source AX artifact lacks a raw string")
  _validate_contextual_ax_source(source_dom, raw_ax, authorization)
  dom_operations, ax_operations = _consequence_operations(authorization)
  derived_dom = apply_dom_transformations(source_dom, dom_operations)
  derived_ax = dict(source_ax)
  derived_ax["raw"] = apply_ax_transformations(raw_ax, ax_operations)
  dom_digest = _digest(derived_dom.encode("utf-8"))
  ax_digest = _digest(_canonical_bytes(derived_ax))
  reference_digest = transformed_reference_digest(
    authorization, dom_digest, ax_digest)
  expected = authorization["expected"]
  observed = {
    "dom_sha256": dom_digest,
    "ax_sha256": ax_digest,
    "reference_digest": reference_digest,
  }
  if observed != expected:
    raise TransformedReferenceError(
      f"derived artifact digests do not match reviewed expectations: {observed!r}")
  return capture, derived_dom, derived_ax, metadata, state_metadata, run


def compute_expected_digests(
  authorization: dict[str, Any], source_root: Path,
) -> dict[str, str]:
  """Compute review-time digests for a draft authorization."""
  draft = dict(authorization)
  draft["expected"] = {
    "dom_sha256": "0" * 64,
    "ax_sha256": "0" * 64,
    "reference_digest": "0" * 64,
  }
  run, _capture, _metadata, _state_metadata, state_dir = _validate_source_reference(
    draft, source_root)
  del run
  source_dom = (state_dir / "dom.html").read_text(encoding="utf-8")
  source_ax = _read_json(state_dir / "aria_snapshot.json")
  raw_ax = source_ax.get("raw")
  if not isinstance(raw_ax, str):
    raise TransformedReferenceError("source AX artifact lacks a raw string")
  _validate_contextual_ax_source(source_dom, raw_ax, draft)
  dom_operations, ax_operations = _consequence_operations(draft)
  derived_dom = apply_dom_transformations(source_dom, dom_operations)
  derived_ax = dict(source_ax)
  derived_ax["raw"] = apply_ax_transformations(raw_ax, ax_operations)
  dom_digest = _digest(derived_dom.encode("utf-8"))
  ax_digest = _digest(_canonical_bytes(derived_ax))
  return {
    "dom_sha256": dom_digest,
    "ax_sha256": ax_digest,
    "reference_digest": transformed_reference_digest(draft, dom_digest, ax_digest),
  }


def _output_run(root: Path, authorization: dict[str, Any]) -> Path:
  return _path_within(
    root, _safe_relative_path(authorization["output_subdir"], "output_subdir"),
    "transformed reference")


def _update_derived_metadata(
  output_run: Path, authorization: dict[str, Any], derived_dom: str,
  derived_ax: dict[str, Any], source_capture: dict[str, Any], source_metadata: dict[str, Any],
  source_state_metadata: dict[str, Any], source_run: Path,
) -> dict[str, Any]:
  del source_run
  state_entry = _state_entry(
    source_metadata, authorization["source_reference"]["destination_state"])
  state_id = state_entry["state_id"]
  target_destination = authorization["target_association"]["destination"]
  state_dir = output_run / "states" / state_id
  (state_dir / "dom.html").write_text(derived_dom, encoding="utf-8")
  (state_dir / "aria_snapshot.json").write_text(
    json.dumps(derived_ax, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

  result_html_hash = html_hash(derived_dom)
  result_dom_identity = raw_html_state_identity_hash(derived_dom)
  url = source_state_metadata.get("url", "")
  result_state_key = state_dedup_key(dom_identity_hash=result_dom_identity, url=url)
  state_metadata = copy.deepcopy(source_state_metadata)
  focused = state_metadata.get("focused_acquisition")
  if not isinstance(focused, dict):
    raise TransformedReferenceError(
      "source destination lacks focused-state metadata required for transformation")
  focused["focused_state_name"] = target_destination["focused_state"]
  focused["benchmark_state_id"] = target_destination["canonical_state"]
  state_metadata.update({
    "html_hash": result_html_hash,
    "dom_identity_hash": result_dom_identity,
    "derived_reference": True,
    "reference_kind": REFERENCE_KIND,
    "transformation_id": authorization["transformation_id"],
  })
  (state_dir / "metadata.json").write_text(
    json.dumps(state_metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

  graph = _read_json(output_run / "graph.json")
  graph_matches = [
    node for node in graph.get("nodes", [])
    if isinstance(node, dict) and node.get("state_id") == state_id
  ]
  if len(graph_matches) != 1:
    raise TransformedReferenceError("derived graph destination identity is ambiguous")
  graph_matches[0].update({
    "html_hash": result_html_hash,
    "dom_identity_hash": result_dom_identity,
    "stable_state_key": result_state_key,
    "focused_state_name": target_destination["focused_state"],
  })
  (output_run / "graph.json").write_text(
    json.dumps(graph, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

  metadata = copy.deepcopy(source_metadata)
  metadata_entry = _state_entry(metadata, state_id)
  metadata_entry["focused_state_name"] = target_destination["focused_state"]
  metadata_entry["benchmark_state_id"] = target_destination["canonical_state"]
  metadata.update({
    "run_dir": authorization["output_subdir"],
    "benchmark_name": f"transformed-reference-{authorization['transformation_id']}",
    "source_script": BUILDER_SOURCE,
    "reference_kind": REFERENCE_KIND,
    "derived_reference": True,
  })
  (output_run / "run_metadata.json").write_text(
    json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

  source_reference = authorization["source_reference"]
  provenance = {
    "schema_version": CAPTURE_SCHEMA_VERSION,
    "reference_kind": REFERENCE_KIND,
    "derived": True,
    "transformation_id": authorization["transformation_id"],
    "case_id": authorization["case_id"],
    "application": authorization["application"],
    "contract_invariant": authorization["contract_invariant"],
    "profile": source_reference["clean_profile"],
    "seeded_mutations_activated": False,
    "source_reference": {
      "reference_id": source_reference["reference_id"],
      "run_subdir": source_reference["run_subdir"],
      "tree_sha256": source_reference["tree_sha256"],
    },
    "source_association": authorization["source_association"],
    "target_association": authorization["target_association"],
    "recipe": {
      "version": authorization["recipe_version"],
      "sha256": recipe_sha256(authorization),
      "requirements_file": Path(authorization["_requirements_path"]).name,
      "requirements_sha256": requirements_sha256(authorization["_requirements_path"]),
      "review_status": authorization["_review_status"],
      "review_marker": authorization["_review_marker"],
      "approval": authorization.get("_approval"),
      "consequences": authorization["consequences"],
      "authoritative_evidence": authorization["authoritative_evidence"],
    },
    "result": {
      "destination_state": target_destination["focused_state"],
      **authorization["expected"],
    },
    "derived_artifacts": [
      f"states/{state_id}/dom.html", f"states/{state_id}/aria_snapshot.json",
    ],
  }
  (output_run / "source_reference_capture.json").write_text(
    json.dumps(source_capture, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  portable_source_metadata = copy.deepcopy(source_metadata)
  portable_source_metadata["run_dir"] = source_reference["run_subdir"]
  (output_run / "source_run_metadata.json").write_text(
    json.dumps(portable_source_metadata, indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8")
  for name in ("reference_capture.json", "transformed_reference.json"):
    (output_run / name).write_text(
      json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  return provenance


def build_transformed_reference(
  authorizations: dict[str, dict[str, Any]], transformation_id: str,
  source_root: Path, output_root: Path,
) -> dict[str, Any]:
  """Materialize one reviewed derived DOM/AX reference without running an app."""
  authorization = authorizations.get(transformation_id)
  if authorization is None:
    raise TransformedReferenceError(f"unknown transformed-reference authorization: {transformation_id}")
  capture, dom, ax, metadata, state_metadata, source_run = _derive_artifacts(
    authorization, source_root)
  output_run = _output_run(output_root, authorization)
  if output_run.exists():
    raise TransformedReferenceError(
      f"transformed-reference output already exists; choose a fresh root: {output_run}")
  output_run.parent.mkdir(parents=True, exist_ok=True)
  shutil.copytree(source_run, output_run)
  try:
    provenance = _update_derived_metadata(
      output_run, authorization, dom, ax, capture, metadata, state_metadata, source_run)
  except Exception:
    shutil.rmtree(output_run, ignore_errors=True)
    raise
  return {
    "transformation_id": transformation_id,
    "run": str(output_run),
    "destination_state": authorization["target_association"]["destination"]["focused_state"],
    "status": Status.PASS.value,
    "provenance": provenance,
  }


def _bind_contract(
  authorization: dict[str, Any], contract: IsolationContract, side_name: str,
) -> None:
  if authorization["case_id"] != contract.case_id:
    raise TransformedReferenceError("transformed authorization belongs to another case")
  if authorization["application"] != contract.application:
    raise TransformedReferenceError("transformed authorization belongs to another application")
  if authorization["contract_invariant"] != side_name:
    raise TransformedReferenceError("transformed authorization belongs to another contract side")
  if contract.transition is None:
    raise TransformedReferenceError("transformed destination reference requires a graph contract")
  side = getattr(contract.transition, side_name)
  target = authorization["target_association"]
  source = target["source"]
  destination = target["destination"]
  contract_source = getattr(contract.transition, f"source_{side_name}_state")
  if contract_source != source["focused_state"]:
    raise TransformedReferenceError("transformed source identity contradicts the contract")
  source_contracts = [
    state for state in contract.states
    if getattr(state, f"{side_name}_state") == contract_source
  ]
  if (len(source_contracts) != 1
      or source_contracts[0].expected_route != source["route"]
      or source_contracts[0].expected_canonical_state != source["canonical_state"]):
    raise TransformedReferenceError("transformed source route/state contradicts the contract")
  if (side.destination_state != destination["focused_state"]
      or side.expected_route != destination["route"]
      or side.expected_canonical_state != destination["canonical_state"]
      or side.expected_url != destination.get("url")):
    raise TransformedReferenceError("transformed destination identity contradicts the contract")
  for key, value in side.trigger.items():
    if target["trigger"].get(key) != value:
      raise TransformedReferenceError(
        f"transformed trigger {key!r} contradicts the contract")


def validate_transformed_reference(
  authorizations: dict[str, dict[str, Any]], transformation_id: str,
  source_root: Path, transformed_root: Path,
  contract: IsolationContract | None = None, side_name: str | None = None,
) -> dict[str, Any]:
  """Rebuild expected artifacts and verify a materialized derived reference exactly."""
  authorization = authorizations.get(transformation_id)
  if authorization is None:
    raise TransformedReferenceError(f"unknown transformed-reference authorization: {transformation_id}")
  if contract is not None:
    if side_name is None:
      raise TransformedReferenceError("contract-bound transformed validation requires a side")
    _bind_contract(authorization, contract, side_name)
  run = _output_run(transformed_root, authorization)
  target_destination = authorization["target_association"]["destination"]
  state = target_destination["focused_state"]
  try:
    _capture, expected_dom, expected_ax, _metadata, _state_metadata, _source_run = (
      _derive_artifacts(authorization, source_root))
  except TransformedReferenceError as exc:
    return {
      "transformation_id": transformation_id,
      "run": str(run),
      "destination_state": state,
      "status": Status.INSUFFICIENT_EVIDENCE.value,
      "errors": [f"transformed-reference evidence is not uniquely resolvable: {exc}"],
    }
  try:
    run_metadata = _read_json(run / "run_metadata.json")
    entry = _state_entry(run_metadata, state)
    state_dir = run / "states" / entry["state_id"]
    observed_dom = (state_dir / "dom.html").read_text(encoding="utf-8")
    observed_ax = _read_json(state_dir / "aria_snapshot.json")
    state_metadata = _read_json(state_dir / "metadata.json")
    graph = _read_json(run / "graph.json")
    provenance = _read_json(run / "transformed_reference.json")
    capture_provenance = _read_json(run / "reference_capture.json")
  except (FileNotFoundError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
    return {
      "transformation_id": transformation_id,
      "run": str(run),
      "destination_state": state,
      "status": Status.INSUFFICIENT_EVIDENCE.value,
      "errors": [f"missing or invalid transformed-reference evidence: {exc}"],
    }
  expected_provenance = {
    "schema_version": CAPTURE_SCHEMA_VERSION,
    "reference_kind": REFERENCE_KIND,
    "derived": True,
    "transformation_id": transformation_id,
    "case_id": authorization["case_id"],
    "application": authorization["application"],
    "contract_invariant": authorization["contract_invariant"],
    "profile": authorization["source_reference"]["clean_profile"],
    "seeded_mutations_activated": False,
  }
  errors = []
  if observed_dom != expected_dom:
    errors.append("derived DOM differs from the authorized complete result")
  if observed_ax != expected_ax:
    errors.append("derived AX differs from the authorized complete result")
  for key, value in expected_provenance.items():
    if provenance.get(key) != value:
      errors.append(f"derived provenance {key} does not match authorization")
  if capture_provenance != provenance:
    errors.append("reference_capture.json and transformed_reference.json disagree")
  expected_source_reference = {
    "reference_id": authorization["source_reference"]["reference_id"],
    "run_subdir": authorization["source_reference"]["run_subdir"],
    "tree_sha256": authorization["source_reference"]["tree_sha256"],
  }
  if provenance.get("source_reference") != expected_source_reference:
    errors.append("derived source-reference identity does not match authorization")
  if provenance.get("source_association") != authorization["source_association"]:
    errors.append("derived clean-source association does not match authorization")
  if provenance.get("target_association") != authorization["target_association"]:
    errors.append("derived target association does not match authorization")
  recipe = provenance.get("recipe", {})
  if (not isinstance(recipe, dict)
      or recipe.get("version") != authorization["recipe_version"]
      or recipe.get("sha256") != recipe_sha256(authorization)
      or recipe.get("requirements_file") != Path(authorization["_requirements_path"]).name
      or recipe.get("requirements_sha256") != requirements_sha256(
        authorization["_requirements_path"])
      or recipe.get("review_status") != authorization["_review_status"]
      or recipe.get("review_marker") != authorization["_review_marker"]
      or recipe.get("approval") != authorization.get("_approval")
      or recipe.get("consequences") != authorization["consequences"]
      or recipe.get("authoritative_evidence") != authorization["authoritative_evidence"]):
    errors.append("derived recipe provenance does not match authorization")
  if provenance.get("result") != {
    "destination_state": target_destination["focused_state"],
    **authorization["expected"],
  }:
    errors.append("derived result digests do not match authorization")
  if (run_metadata.get("source_script") != BUILDER_SOURCE
      or run_metadata.get("reference_kind") != REFERENCE_KIND
      or run_metadata.get("derived_reference") is not True
      or run_metadata.get("run_dir") != authorization["output_subdir"]
      or entry.get("focused_state_name") != target_destination["focused_state"]
      or entry.get("benchmark_state_id") != target_destination["canonical_state"]):
    errors.append("derived run metadata does not identify the transformed-reference builder")
  expected_html_hash = html_hash(expected_dom)
  expected_dom_identity = raw_html_state_identity_hash(expected_dom)
  focused = state_metadata.get("focused_acquisition")
  if (state_metadata.get("html_hash") != expected_html_hash
      or state_metadata.get("dom_identity_hash") != expected_dom_identity
      or state_metadata.get("reference_kind") != REFERENCE_KIND
      or state_metadata.get("transformation_id") != transformation_id
      or not isinstance(focused, dict)
      or focused.get("focused_state_name") != target_destination["focused_state"]
      or focused.get("benchmark_state_id") != target_destination["canonical_state"]):
    errors.append("derived destination metadata hashes or identity are stale")
  graph_nodes = [
    node for node in graph.get("nodes", [])
    if isinstance(node, dict) and node.get("state_id") == entry["state_id"]
  ]
  if (len(graph_nodes) != 1
      or graph_nodes[0].get("html_hash") != expected_html_hash
      or graph_nodes[0].get("dom_identity_hash") != expected_dom_identity
      or graph_nodes[0].get("focused_state_name") != target_destination["focused_state"]):
    errors.append("derived graph destination hashes are stale or ambiguous")
  return {
    "transformation_id": transformation_id,
    "run": str(run),
    "destination_state": target_destination["focused_state"],
    "status": Status.FAIL.value if errors else Status.PASS.value,
    "errors": errors,
    "provenance": str(run / "transformed_reference.json"),
  }
