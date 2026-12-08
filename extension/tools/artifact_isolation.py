"""Strict clean/seeded DOM and accessibility-artifact isolation validation.

Contracts list every permitted DOM difference and exact accessibility snapshot
replacement. A target subtree is never broadly exempted, and missing evidence
never passes.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from src.analysis.evaluation.benchmark_registry import load_benchmark_registry


CHECKOUT_VALIDATION_TARGETS = {
  "checkout.page.root": "document>html[0]",
  "checkout.page.products": "document>html[0]>head[0]>title[0]>#text[0]",
  "checkout.page.address": "document>html[0]>head[0]>title[0]>#text[0]",
  "checkout.page.payment": "document>html[0]>head[0]>title[0]>#text[0]",
  "checkout.navigation.routes": "checkout-benchmark-app",
  "checkout.products.pageHeading": "route-products",
  "checkout.products.pageSummary": "route-products",
  "checkout.products.featuredProductsHeading": "products-list-region",
  "checkout.cart.pageHeading": "route-cart",
  "checkout.cart.pageSummary": "route-cart",
  "checkout.cart.emptyHeading": "route-cart",
  "checkout.payment.methodHeading": "route-payment",
}


_ID_DOM_PATH = re.compile(
  r"id:[^>\s]+(?:>(?:[a-z][a-z0-9:-]*\[\d+\]|#text\[\d+\]))*"
)


def _is_supported_dom_path(value: str) -> bool:
  return (
    value.startswith(("document>", "testid:"))
    or _ID_DOM_PATH.fullmatch(value) is not None
  )


class Status(str, Enum):
  PASS = "PASS"
  FAIL = "FAIL"
  INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
  NOT_APPLICABLE = "NOT_APPLICABLE"


_UNSPECIFIED_CANONICAL_STATE = object()


def normalized_url_identity(value: str) -> tuple[str, str, str, int | None, str, str, str]:
  """Return a strict, comparison-ready HTTP(S) or root-relative URL identity."""
  if not isinstance(value, str) or not value or value != value.strip():
    raise ValueError("URL must be a nonempty string without surrounding whitespace")
  if any(ord(character) < 32 or character == "\\" for character in value):
    raise ValueError("URL contains unsupported control characters or backslashes")
  try:
    parsed = urlsplit(value)
    port = parsed.port
  except ValueError as exc:
    raise ValueError(f"malformed URL {value!r}: {exc}") from exc

  if parsed.scheme or parsed.netloc:
    scheme = parsed.scheme.casefold()
    if scheme not in {"http", "https"} or not parsed.netloc:
      raise ValueError(f"absolute URL must use http or https: {value!r}")
    if parsed.username is not None or parsed.password is not None:
      raise ValueError(f"URL credentials are not permitted: {value!r}")
    hostname = parsed.hostname
    if not hostname:
      raise ValueError(f"absolute URL must include a hostname: {value!r}")
    if parsed.path and not parsed.path.startswith("/"):
      raise ValueError(f"absolute URL path must be rooted: {value!r}")
    effective_port = port if port is not None else (443 if scheme == "https" else 80)
    return (
      "absolute", scheme, hostname.casefold(), effective_port,
      parsed.path or "/", parsed.query, parsed.fragment,
    )

  if parsed.netloc or not value.startswith("/") or value.startswith("//"):
    raise ValueError(f"relative URL must be a rooted path: {value!r}")
  return ("relative", "", "", None, parsed.path or "/", parsed.query, parsed.fragment)


def url_matches_expected(observed: str, expected: str, *, base_url: str | None = None) -> bool:
  """Compare a browser URL to an absolute expectation or a same-origin relative route."""
  observed_identity = normalized_url_identity(observed)
  expected_identity = normalized_url_identity(expected)
  if expected_identity[0] == "absolute":
    return observed_identity == expected_identity

  if observed_identity[4:] != expected_identity[4:]:
    return False
  if observed_identity[0] == "relative":
    return True
  if base_url is None:
    raise ValueError("relative URL comparison requires a source/base URL")
  base_identity = normalized_url_identity(base_url)
  if base_identity[0] != "absolute":
    raise ValueError("relative URL comparison requires an absolute source/base URL")
  return observed_identity[1:4] == base_identity[1:4]


@dataclass(frozen=True)
class ApprovedEffect:
  seed_id: str
  subject_id: str
  property: str
  value: Any


@dataclass(frozen=True)
class AuthoritativeMutation:
  profile: str
  seeds: tuple[str, ...]
  effects: tuple[ApprovedEffect, ...]
  targets: tuple[str, ...]
  subject_resolutions: tuple["SubjectResolution", ...] = ()


@dataclass(frozen=True)
class SubjectResolution:
  seed_id: str
  subject_id: str
  subject_exists: bool
  targets: tuple[str, ...]
  metadata_error: str | None = None
  uses_plural_metadata: bool = False


@dataclass(frozen=True)
class DomDifference:
  path: str
  kind: str
  field: str
  clean: Any
  seeded: Any

  @classmethod
  def from_dict(cls, value: dict[str, Any]) -> "DomDifference":
    return cls(**{key: value.get(key) for key in ("path", "kind", "field", "clean", "seeded")})

  def to_dict(self) -> dict[str, Any]:
    return {"path": self.path, "kind": self.kind, "field": self.field,
            "clean": self.clean, "seeded": self.seeded}


@dataclass(frozen=True)
class AxReplacement:
  clean: str
  seeded: str


@dataclass(frozen=True)
class StateContract:
  label: str
  clean_state: str
  seeded_state: str
  expected_route: str | None
  expected_canonical_state: str | None
  dom_differences: tuple[DomDifference, ...] = ()
  ax_replacements: tuple[AxReplacement, ...] = ()


@dataclass(frozen=True)
class TransitionSide:
  destination_state: str
  expected_route: str | None
  expected_canonical_state: str | None
  trigger: dict[str, Any]
  expected_url: str | None = None


@dataclass(frozen=True)
class DestinationReference:
  run: Path
  state: str
  verified_artifacts: Mapping[Path, bytes] | None = None


@dataclass(frozen=True)
class DomFact:
  path: str
  field: str
  value: Any


@dataclass(frozen=True)
class DestinationInvariant:
  state: str
  dom_facts: tuple[DomFact, ...]
  ax_fragments: tuple[str, ...]


@dataclass(frozen=True)
class TransitionContract:
  source_clean_state: str
  source_seeded_state: str
  clean: TransitionSide
  seeded: TransitionSide
  destinations_equivalent: bool
  destination_comparison_label: str | None = None
  clean_invariant: DestinationInvariant | None = None
  seeded_invariant: DestinationInvariant | None = None


@dataclass(frozen=True)
class IsolationContract:
  case_id: str
  application: str
  profile: str
  effects: tuple[ApprovedEffect, ...]
  mutation_targets: tuple[str, ...]
  states: tuple[StateContract, ...]
  transition: TransitionContract | None = None


@dataclass
class _Node:
  tag: str
  attrs: dict[str, str]
  parent: "_Node | None"
  children: list["_Node | _Text"] = field(default_factory=list)
  key: str = ""
  scopes: tuple[str, ...] = ()
  parent_key: str = ""
  child_index: int = -1


@dataclass
class _Text:
  value: str
  parent: _Node
  key: str = ""
  scopes: tuple[str, ...] = ()
  parent_key: str = ""
  child_index: int = -1


@dataclass(frozen=True)
class _RelationshipSignature:
  kind: str
  target_test_id: str
  owner_key: str
  owner_element_id: str
  referenced_id: str
  source_key: str


_VOID_ELEMENTS = {
  "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
  "meta", "param", "source", "track", "wbr",
}

_LABELABLE_ELEMENTS = {
  "button", "meter", "output", "progress", "select", "textarea",
}


def _is_labelable_element(node: _Node) -> bool:
  if node.tag == "input":
    return node.attrs.get("type", "").strip().casefold() != "hidden"
  return node.tag in _LABELABLE_ELEMENTS


class _DomParser(HTMLParser):
  def __init__(self) -> None:
    super().__init__(convert_charrefs=True)
    self.root = _Node("#document", {}, None)
    self.stack = [self.root]

  def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
    node = _Node(tag.casefold(), {name: value or "" for name, value in attrs}, self.stack[-1])
    self.stack[-1].children.append(node)
    if node.tag not in _VOID_ELEMENTS:
      self.stack.append(node)

  def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
    self.handle_starttag(tag, attrs)
    if tag.casefold() not in _VOID_ELEMENTS:
      self.stack.pop()

  def handle_endtag(self, tag: str) -> None:
    wanted = tag.casefold()
    for index in range(len(self.stack) - 1, 0, -1):
      if self.stack[index].tag == wanted:
        del self.stack[index:]
        return

  def handle_data(self, data: str) -> None:
    if data:
      self.stack[-1].children.append(_Text(data, self.stack[-1]))


def _element_index(node: _Node) -> int:
  assert node.parent is not None
  index = 0
  for child in node.parent.children:
    if child is node:
      return index
    if isinstance(child, _Node) and child.tag == node.tag:
      index += 1
  raise ValueError("node is not present in its parent")


def _index_dom(
  html: str,
  relationship_scopes: dict[str, set[_RelationshipSignature]] | None = None,
) -> tuple[dict[str, _Node | _Text], list[str]]:
  parser = _DomParser()
  parser.feed(html)
  indexed: dict[str, _Node | _Text] = {}
  errors: list[str] = []
  nodes: list[_Node] = []

  def visit(node: _Node, parent_key: str, inherited_scopes: tuple[str, ...], child_index: int) -> None:
    nodes.append(node)
    test_id = node.attrs.get("data-testid", "").strip()
    element_id = node.attrs.get("id", "").strip()
    if test_id:
      key = f"testid:{test_id}"
    elif element_id:
      key = f"id:{element_id}"
    else:
      key = f"{parent_key}>{node.tag}[{_element_index(node)}]"
    descendant_scopes = inherited_scopes + ((test_id,) if test_id else ())
    node.key, node.scopes = key, descendant_scopes + (key,)
    node.parent_key, node.child_index = parent_key, child_index
    if key in indexed:
      errors.append(f"ambiguous DOM identity {key!r}")
    else:
      indexed[key] = node
    for index, child in enumerate(node.children):
      if isinstance(child, _Node):
        visit(child, key, descendant_scopes, index)
      else:
        child.key = f"{key}>#text[{index}]"
        child.scopes = descendant_scopes + (child.key,)
        child.parent_key, child.child_index = key, index
        indexed[child.key] = child

  for index, child in enumerate(parser.root.children):
    if isinstance(child, _Node):
      visit(child, "document", (), index)
    else:
      child.key = f"document>#text[{index}]"
      child.parent_key, child.child_index = "document", index
      indexed[child.key] = child

  if relationship_scopes is not None:
    nodes_by_id: dict[str, list[_Node]] = {}
    nodes_by_test_id: dict[str, list[_Node]] = {}
    for node in nodes:
      element_id = node.attrs.get("id", "").strip()
      test_id = node.attrs.get("data-testid", "").strip()
      if element_id:
        nodes_by_id.setdefault(element_id, []).append(node)
      if test_id:
        nodes_by_test_id.setdefault(test_id, []).append(node)

    def unique_target(node: _Node) -> str | None:
      target = node.attrs.get("data-testid", "").strip()
      if target and len(nodes_by_test_id.get(target, ())) == 1:
        return target
      return None

    def assign_scope(
      node: _Node | _Text, relationship: _RelationshipSignature,
    ) -> None:
      relationship_scopes.setdefault(node.key, set()).add(relationship)
      if isinstance(node, _Node):
        for child in node.children:
          assign_scope(child, relationship)

    for label in nodes:
      if label.tag != "label":
        continue
      control_id = label.attrs.get("for", "").strip()
      controls = nodes_by_id.get(control_id, ())
      if control_id and len(controls) == 1 and _is_labelable_element(controls[0]):
        target = unique_target(controls[0])
        if target is not None:
          assign_scope(label, _RelationshipSignature(
            kind="label-for",
            target_test_id=target,
            owner_key=controls[0].key,
            owner_element_id=control_id,
            referenced_id=control_id,
            source_key=label.key,
          ))

    described_by: dict[str, list[tuple[_Node, str]]] = {}
    for control in nodes:
      target = unique_target(control)
      if target is None:
        continue
      for referenced_id in control.attrs.get("aria-describedby", "").split():
        described_by.setdefault(referenced_id, []).append((control, target))
    for referenced_id, owners in described_by.items():
      referenced = nodes_by_id.get(referenced_id, ())
      owner_nodes = {id(owner) for owner, _ in owners}
      owner_targets = {target for _, target in owners}
      if len(referenced) == 1 and len(owner_nodes) == 1 and len(owner_targets) == 1:
        owner, target = owners[0]
        assign_scope(referenced[0], _RelationshipSignature(
          kind="aria-describedby",
          target_test_id=target,
          owner_key=owner.key,
          owner_element_id=owner.attrs.get("id", "").strip(),
          referenced_id=referenced_id,
          source_key=referenced[0].key,
        ))
  return indexed, errors


def _node_signature(node: _Node | _Text) -> dict[str, Any]:
  if isinstance(node, _Text):
    return {"type": "text", "value": node.value}
  return {
    "type": "element",
    "tag": node.tag,
    "attributes": dict(sorted(node.attrs.items())),
    "children": [_node_signature(child) for child in node.children],
  }


def compare_dom(clean_html: str, seeded_html: str) -> tuple[list[DomDifference], dict[str, tuple[str, ...]], list[str]]:
  """Return exact DOM differences with stable structural and relationship scopes."""
  clean_relationships: dict[str, set[_RelationshipSignature]] = {}
  seeded_relationships: dict[str, set[_RelationshipSignature]] = {}
  clean, clean_errors = _index_dom(clean_html, clean_relationships)
  seeded, seeded_errors = _index_dom(seeded_html, seeded_relationships)
  differences: list[DomDifference] = []
  scopes: dict[str, tuple[str, ...]] = {}
  for path in sorted(set(clean) | set(seeded)):
    left, right = clean.get(path), seeded.get(path)
    structural_scopes = set(
      (left.scopes if left else ()) + (right.scopes if right else ()))
    stable_relationships = (
      clean_relationships.get(path, set())
      & seeded_relationships.get(path, set()))
    stable_relationship_scopes = {
      relationship.target_test_id for relationship in stable_relationships
    }
    scopes[path] = tuple(sorted(structural_scopes | stable_relationship_scopes))
    if left is None or right is None:
      parent = path.rsplit(">", 1)[0] if ">" in path else ""
      if parent and ((left is None and parent not in clean) or
                     (right is None and parent not in seeded)):
        continue
      differences.append(DomDifference(
        path, "element", "presence", _node_signature(left) if left else None,
        _node_signature(right) if right else None,
      ))
      continue
    if type(left) is not type(right):
      differences.append(DomDifference(path, "node", "type",
                                       _node_signature(left), _node_signature(right)))
      continue
    if left.parent_key != right.parent_key:
      differences.append(DomDifference(path, "structure", "parent",
                                       left.parent_key, right.parent_key))
    if left.child_index != right.child_index:
      differences.append(DomDifference(path, "structure", "position",
                                       left.child_index, right.child_index))
    if isinstance(left, _Text):
      assert isinstance(right, _Text)
      if left.value != right.value:
        differences.append(DomDifference(path, "text", "value", left.value, right.value))
      continue
    assert isinstance(right, _Node)
    if left.tag != right.tag:
      differences.append(DomDifference(path, "element", "tag", left.tag, right.tag))
    for name in sorted(set(left.attrs) | set(right.attrs)):
      if left.attrs.get(name) != right.attrs.get(name):
        differences.append(DomDifference(path, "attribute", name, left.attrs.get(name), right.attrs.get(name)))
  return differences, scopes, clean_errors + seeded_errors


def _normalise_ax(raw: str) -> str:
  lines = [line.rstrip() for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
  while lines and not lines[0]:
    lines.pop(0)
  while lines and not lines[-1]:
    lines.pop()
  return "\n".join(lines)


def _has_artifact(path: Path, verified: Mapping[Path, bytes] | None) -> bool:
  return path.is_file() if verified is None else path in verified


def _read_artifact_text(path: Path, verified: Mapping[Path, bytes] | None) -> str:
  if verified is None:
    return path.read_text(encoding="utf-8")
  if path not in verified:
    raise FileNotFoundError(path)
  return verified[path].decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def _read_json(path: Path, verified: Mapping[Path, bytes] | None = None) -> dict[str, Any]:
  return json.loads(_read_artifact_text(path, verified))


_RESOLVE_MUTATION_JS = r"""
const [application, profilesUrl, effectsUrl, subjectsUrl, profileId, checkoutEffectsJson] = process.argv.slice(1);
let profilesModule, effectsModule, subjectsModule, seeds, effects, subjects;
if (application === "course-portal") {
  profilesModule = await import(profilesUrl);
  effectsModule = await import(effectsUrl);
  subjectsModule = await import(subjectsUrl);
  seeds = profilesModule.resolveCourseProfile(profileId);
  effects = effectsModule.COURSE_EFFECTS;
  subjects = subjectsModule.COURSE_SUBJECT_BY_ID;
} else if (application === "finance-portal") {
  profilesModule = await import(profilesUrl);
  effectsModule = await import(effectsUrl);
  subjectsModule = await import(subjectsUrl);
  seeds = profilesModule.resolveFinanceProfile(profileId);
  effects = effectsModule.FINANCE_EFFECTS;
  subjects = subjectsModule.FINANCE_SUBJECT_BY_ID;
} else if (application === "task-manager") {
  profilesModule = await import(profilesUrl);
  effectsModule = await import(effectsUrl);
  subjectsModule = await import(subjectsUrl);
  seeds = profilesModule.resolveTaskManagerProfile(profileId);
  effects = effectsModule.TASK_MANAGER_EFFECTS;
  subjects = subjectsModule.TASK_MANAGER_SUBJECT_BY_ID;
} else if (application === "booking-scheduler") {
  profilesModule = await import(profilesUrl);
  effectsModule = await import(effectsUrl);
  subjectsModule = await import(subjectsUrl);
  seeds = profilesModule.resolveBookingProfile(profileId);
  effects = effectsModule.BOOKING_EFFECTS;
  subjects = Object.fromEntries(
    subjectsModule.BOOKING_SUBJECT_LIST.map((subject) => [subject.id, subject]),
  );
} else if (application === "checkout-flow") {
  profilesModule = await import(profilesUrl);
  subjectsModule = await import(subjectsUrl);
  seeds = profilesModule.getActiveSeeds(profileId);
  effects = JSON.parse(checkoutEffectsJson);
  subjects = subjectsModule.CHECKOUT_SUBJECT_BY_ID;
} else {
  throw new Error(`Unsupported application: ${application}`);
}
const active = effects.filter((item) => seeds.includes(item.seedId)).map((item) => {
  const subject = subjects[item.subjectId] ?? null;
  const hasValidationTargetOverride = Object.prototype.hasOwnProperty.call(
    item, "validationTargetOverride");
  const hasValidationTargetDomPathOverride = Object.prototype.hasOwnProperty.call(
    item, "validationTargetDomPathOverride");
  const hasValidationTargetDomPath = hasValidationTargetDomPathOverride || (subject
    ? Object.prototype.hasOwnProperty.call(subject, "validationTargetDomPath")
    : false);
  return {
    seed_id: item.seedId,
    subject_id: item.subjectId,
    property: item.property,
    value: item.value,
    subject_exists: Boolean(subject),
    has_validation_target: subject
      ? (!hasValidationTargetDomPath && (hasValidationTargetOverride
        || Object.prototype.hasOwnProperty.call(subject, "validationTargetTestId")
        || Boolean(item.validationTarget)))
      : false,
    validation_target: hasValidationTargetOverride
      ? item.validationTargetOverride
      : (subject?.validationTargetTestId ?? subject?.testId)
        || item.validationTarget || null,
    has_validation_targets: subject
      ? (!hasValidationTargetDomPath
        && Object.prototype.hasOwnProperty.call(subject, "validationTargetTestIds"))
      : false,
    validation_targets: subject?.validationTargetTestIds ?? null,
    has_validation_target_dom_path: Boolean(subject) && hasValidationTargetDomPath,
    validation_target_dom_path: hasValidationTargetDomPathOverride
      ? item.validationTargetDomPathOverride
      : (subject?.validationTargetDomPath ?? null),
    test_id: subject?.testId ?? null,
  };
});
console.log(JSON.stringify({profile: profileId, seeds, effects: active}));
"""


def _resolved_subject_targets(item: dict[str, Any]) -> tuple[tuple[str, ...], str | None]:
  if not item.get("subject_exists"):
    return (), None
  if item.get("has_validation_target_dom_path"):
    if item.get("has_validation_target") or item.get("has_validation_targets"):
      return (), "DOM-path and test-id validation-target metadata cannot both be declared"
    target = item.get("validation_target_dom_path")
    if not isinstance(target, str) or not target.strip():
      return (), "validationTargetDomPath must be a nonempty string"
    if target != target.strip() or not _is_supported_dom_path(target):
      return (), (
        "validationTargetDomPath must be a canonical document, testid, or id path")
    return (target,), None
  if item.get("has_validation_targets"):
    values = item.get("validation_targets")
    if item.get("has_validation_target"):
      return (), "plural and singular validation-target metadata cannot both be declared"
    if not isinstance(values, list) or not values:
      return (), "validationTargetTestIds must be a nonempty array"
    if any(not isinstance(value, str) or not value.strip() for value in values):
      return (), "validationTargetTestIds must contain only nonempty strings"
    if len(values) != len(set(values)):
      return (), "validationTargetTestIds must contain unique target IDs"
    return tuple(sorted(values)), None
  target = item.get("validation_target") if item.get("has_validation_target") else item.get("test_id")
  if not isinstance(target, str) or not target.strip():
    return (), "singular validation target must be a nonempty string"
  return (target,), None


def _resolve_authoritative_mutation(application: str, profile: str,
                                    repository_root: Path) -> AuthoritativeMutation:
  checkout_effects: list[dict[str, Any]] = []
  if application == "checkout-flow":
    registry = load_benchmark_registry(
      repository_root / "benchmarks" / "registry" / "benchmark-case-registry.json")
    variants = {
      item["variant_id"]: item for item in registry["variants"]
      if item.get("app") == application
    }
    case_id = profile.removeprefix("checkout-")
    variant = variants.get(case_id)
    if variant is None or variant.get("profile") != profile:
      raise ValueError(f"Checkout profile has no authoritative registry variant: {profile}")
    for target in variant.get("mutation_targets", []):
      subject_id = target.get("subject")
      property_name = target.get("mutation_property")
      if not isinstance(subject_id, str) or not isinstance(property_name, str):
        raise ValueError(f"Checkout mutation target is incomplete: {case_id}")
      candidate = variant.get("expected_candidate") or {}
      evidence = variant.get("expected_evidence") or {}
      selector = candidate.get("selector_hint") or evidence.get("selector_hint")
      validation_target_override = target.get("validation_target_test_id")
      validation_target_dom_path = target.get("validation_target_dom_path")
      if validation_target_override is not None and validation_target_dom_path is not None:
        raise ValueError(
          f"Checkout validation target overrides conflict: {case_id}")
      if validation_target_override is not None and (
        not isinstance(validation_target_override, str)
        or not validation_target_override.strip()
        or validation_target_override != validation_target_override.strip()
      ):
        raise ValueError(
          f"Checkout validation target override is invalid: {case_id}")
      if validation_target_dom_path is not None and (
        not isinstance(validation_target_dom_path, str)
        or not validation_target_dom_path.strip()
        or validation_target_dom_path != validation_target_dom_path.strip()
        or not _is_supported_dom_path(validation_target_dom_path)
      ):
        raise ValueError(
          f"Checkout validation DOM-path override is invalid: {case_id}")
      fallback_target = CHECKOUT_VALIDATION_TARGETS.get(subject_id)
      if fallback_target is None and (
        isinstance(selector, str) and selector.startswith('[data-testid="')
        and selector.endswith('"]')
      ):
        fallback_target = selector[len('[data-testid="'):-2]
      elif fallback_target is None and isinstance(selector, str) and "#" in selector:
        fallback_target = f"id:{selector.rsplit('#', 1)[1]}"
      elif fallback_target is None and selector == "html":
        fallback_target = "document>html[0]"
      resolved_effect = {
        "seedId": case_id,
        "subjectId": subject_id,
        "property": property_name,
        **({"validationTargetOverride": validation_target_override}
           if validation_target_override is not None else {}),
        **({"validationTargetDomPathOverride": validation_target_dom_path}
           if validation_target_dom_path is not None else {}),
        "value": {
          "seeded_behavior": variant.get("seeded_behavior"),
          "expected_candidate": variant.get("expected_candidate"),
          "expected_evidence": variant.get("expected_evidence"),
        },
      }
      if validation_target_dom_path is None:
        resolved_effect["validationTarget"] = fallback_target
      checkout_effects.append(resolved_effect)

  if application in {"booking-scheduler", "checkout-flow"}:
    app_dir = (
      repository_root / "benchmarks" / "local-spas" / application
    )
  else:
    app_dir = repository_root / "extension" / "apps" / application
  benchmark_dir = app_dir / "src" / "benchmark"
  effects_path = (
    benchmark_dir / "profiles.js"
    if application == "checkout-flow"
    else benchmark_dir / "effects.js"
  )
  result = subprocess.run(
    [
      "node", "--input-type=module", "-e", _RESOLVE_MUTATION_JS, application,
      (benchmark_dir / "profiles.js").as_uri(),
      effects_path.as_uri(),
      (benchmark_dir / "subjects.js").as_uri(),
      profile,
      json.dumps(checkout_effects, ensure_ascii=False),
    ],
    cwd=app_dir,
    capture_output=True,
    text=True,
    check=True,
    timeout=60,
  )
  data = json.loads(result.stdout)
  effects = tuple(ApprovedEffect(
    item["seed_id"], item["subject_id"], item["property"], item["value"]
  ) for item in data["effects"])
  resolved = [_resolved_subject_targets(item) for item in data["effects"]]
  resolutions = tuple(SubjectResolution(
    item["seed_id"], item["subject_id"], bool(item.get("subject_exists")),
    item_targets, metadata_error, bool(item.get("has_validation_targets")),
  ) for item, (item_targets, metadata_error) in zip(data["effects"], resolved, strict=True))
  targets = tuple(sorted({target for resolution in resolutions for target in resolution.targets}))
  return AuthoritativeMutation(
    data["profile"], tuple(data["seeds"]), effects, targets, resolutions)


def _canonical_effect(effect: ApprovedEffect) -> str:
  return json.dumps({
    "seed_id": effect.seed_id,
    "subject_id": effect.subject_id,
    "property": effect.property,
    "value": effect.value,
  }, sort_keys=True, ensure_ascii=False)


def _check_provenance(contract: IsolationContract, repository_root: Path) -> dict[str, Any]:
  profile_prefix = {
    "booking-scheduler": "booking",
    "checkout-flow": "checkout",
  }.get(contract.application, contract.application)
  expected_profile = f"{profile_prefix}-{contract.case_id}"
  if contract.profile != expected_profile:
    return _status_result(Status.FAIL, errors=[
      f"profile {contract.profile!r} != independent case profile {expected_profile!r}"
    ])
  try:
    authoritative = _resolve_authoritative_mutation(
      contract.application, contract.profile, repository_root)
  except (FileNotFoundError, subprocess.SubprocessError, json.JSONDecodeError, KeyError,
          ValueError) as exc:
    return _status_result(Status.INSUFFICIENT_EVIDENCE,
                          errors=[f"could not resolve authoritative mutation: {exc}"])
  errors = []
  if authoritative.seeds != (contract.case_id,):
    errors.append(f"active seeds {authoritative.seeds!r} != {(contract.case_id,)!r}")
  declared = Counter(_canonical_effect(item) for item in contract.effects)
  resolved = Counter(_canonical_effect(item) for item in authoritative.effects)
  if declared != resolved:
    errors.append("declared effects do not match authoritative resolved effects")
  expected_resolution_owners = Counter(
    (effect.seed_id, effect.subject_id) for effect in authoritative.effects)
  observed_resolution_owners = Counter(
    (resolution.seed_id, resolution.subject_id)
    for resolution in authoritative.subject_resolutions)
  if observed_resolution_owners != expected_resolution_owners:
    errors.append("subject resolutions do not correspond exactly to active effects")
  resolved_targets = tuple(sorted({
    target for resolution in authoritative.subject_resolutions
    for target in resolution.targets
  }))
  if resolved_targets != authoritative.targets:
    errors.append("authoritative target metadata contradicts subject resolutions")
  malformed_targets = [
    target for target in contract.mutation_targets
    if not isinstance(target, str) or not target.strip()
  ]
  duplicate_targets = sorted(
    target for target, count in Counter(
      target for target in contract.mutation_targets if isinstance(target, str)
    ).items() if count > 1)
  if malformed_targets:
    errors.append("mutation targets must be nonempty strings")
  if duplicate_targets:
    errors.append(f"duplicate mutation targets are not permitted: {duplicate_targets!r}")
  declared_targets = tuple(sorted(contract.mutation_targets)) if not malformed_targets else ()
  if not malformed_targets and not duplicate_targets and declared_targets != authoritative.targets:
    errors.append(
      f"mutation targets {list(declared_targets)!r} != authoritative targets {list(authoritative.targets)!r}"
    )
  metadata_errors = [
    f"{resolution.subject_id}: {resolution.metadata_error}"
    for resolution in authoritative.subject_resolutions if resolution.metadata_error
  ]
  errors.extend(metadata_errors)
  target_coverage_required = any(
    resolution.uses_plural_metadata for resolution in authoritative.subject_resolutions)
  if errors:
    return _status_result(
      Status.FAIL,
      errors=errors,
      profile=authoritative.profile,
      seeds=list(authoritative.seeds),
      effects=[json.loads(item) for item in resolved.elements()],
      targets=list(authoritative.targets),
      target_coverage_required=target_coverage_required,
    )
  unresolved = [
    {
      "seed_id": resolution.seed_id,
      "subject_id": resolution.subject_id,
      "subject_exists": resolution.subject_exists,
      "targets": list(resolution.targets),
      "metadata_error": resolution.metadata_error,
    }
    for resolution in authoritative.subject_resolutions
    if not resolution.subject_exists or not resolution.targets
  ]
  if unresolved:
    return _status_result(
      Status.INSUFFICIENT_EVIDENCE,
      errors=["not every active effect subject exposes a trustworthy validation target"],
      seeds=list(authoritative.seeds),
      effects=[json.loads(item) for item in resolved.elements()],
      unresolved_subjects=unresolved,
      target_coverage_required=target_coverage_required,
    )
  return _status_result(
    Status.PASS,
    errors=[],
    profile=authoritative.profile,
    seeds=list(authoritative.seeds),
    effects=[json.loads(item) for item in resolved.elements()],
    targets=list(authoritative.targets),
    target_coverage_required=target_coverage_required,
  )


def _resolve_state(run: Path, selector: str,
                   verified: Mapping[Path, bytes] | None = None) -> tuple[Path, dict[str, Any]]:
  metadata_path = run / "run_metadata.json"
  metadata = _read_json(metadata_path, verified)
  matches = [entry for entry in metadata.get("states", []) if selector in {
    entry.get("state_id"), entry.get("benchmark_state_id"), entry.get("focused_state_name")
  }]
  direct = run / "states" / selector
  if not matches and (direct.is_dir() if verified is None else direct / "metadata.json" in verified):
    matches = [{"state_id": selector}]
  if len(matches) != 1:
    raise ValueError(f"state selector {selector!r} resolved to {len(matches)} states in {run}")
  state_dir = run / "states" / matches[0]["state_id"]
  state_metadata = _read_json(state_dir / "metadata.json", verified)
  return state_dir, {**matches[0], **state_metadata.get("focused_acquisition", {}), **state_metadata}


def _status_result(status: Status, **details: Any) -> dict[str, Any]:
  return {"status": status.value, **details}


def _short_diff(clean: str, seeded: str, limit: int = 40) -> list[str]:
  lines = list(difflib.unified_diff(clean.splitlines(), seeded.splitlines(),
                                    fromfile="clean", tofile="seeded", lineterm=""))
  return lines[:limit] + ([f"... {len(lines) - limit} additional lines"] if len(lines) > limit else [])


def _replace_exact_ax_block(snapshot: str, clean: str, seeded: str) -> tuple[str, int]:
  snapshot_lines = snapshot.splitlines()
  clean_lines = clean.splitlines()
  seeded_lines = seeded.splitlines()
  if not clean_lines:
    return snapshot, 0
  matches = [
    index for index in range(len(snapshot_lines) - len(clean_lines) + 1)
    if snapshot_lines[index:index + len(clean_lines)] == clean_lines
  ]
  if len(matches) != 1:
    return snapshot, len(matches)
  index = matches[0]
  transformed = snapshot_lines[:index] + seeded_lines + snapshot_lines[index + len(clean_lines):]
  return "\n".join(transformed), 1


def _compare_ax(clean_dir: Path, seeded_dir: Path, replacements: tuple[AxReplacement, ...],
                *, verified_clean: Mapping[Path, bytes] | None = None) -> dict[str, Any]:
  clean_path, seeded_path = clean_dir / "aria_snapshot.json", seeded_dir / "aria_snapshot.json"
  missing = [str(path) for path, verified in ((clean_path, verified_clean), (seeded_path, None))
             if not _has_artifact(path, verified)]
  if missing:
    return _status_result(Status.INSUFFICIENT_EVIDENCE, missing=missing)
  try:
    capture_statuses = [
      _read_json(state_dir / "metadata.json", verified).get("aria_snapshot", {}).get("status")
      for state_dir, verified in ((clean_dir, verified_clean), (seeded_dir, None))
    ]
    if capture_statuses != ["ok", "ok"]:
      return _status_result(Status.INSUFFICIENT_EVIDENCE,
                            error="AX capture metadata does not report success",
                            capture_statuses=capture_statuses)
    clean = _normalise_ax(_read_json(clean_path, verified_clean)["raw"])
    seeded = _normalise_ax(_read_json(seeded_path)["raw"])
  except (KeyError, TypeError, json.JSONDecodeError) as exc:
    return _status_result(Status.INSUFFICIENT_EVIDENCE, error=f"invalid AX snapshot: {exc}")
  transformed = clean
  applied: list[dict[str, str]] = []
  for replacement in replacements:
    old, new = _normalise_ax(replacement.clean), _normalise_ax(replacement.seeded)
    replaced, count = _replace_exact_ax_block(transformed, old, new)
    if count > 1:
      return _status_result(Status.INSUFFICIENT_EVIDENCE, error="AX replacement is ambiguous",
                            fragment=old, occurrences=count)
    if count == 0:
      return _status_result(Status.FAIL, error="expected AX evidence was not observed", fragment=old)
    transformed = replaced
    applied.append({"clean": old, "seeded": new})
  if transformed != seeded:
    return _status_result(Status.FAIL, replacements=applied,
                          unexpected_differences=_short_diff(transformed, seeded))
  return _status_result(Status.PASS, replacements=applied, snapshots_equal=clean == seeded)


def _compare_state(clean_run: Path, seeded_run: Path, contract: StateContract,
                   targets: tuple[str, ...], *,
                   verified_clean: Mapping[Path, bytes] | None = None) -> dict[str, Any]:
  try:
    clean_dir, clean_meta = _resolve_state(clean_run, contract.clean_state, verified_clean)
    seeded_dir, seeded_meta = _resolve_state(seeded_run, contract.seeded_state)
  except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as exc:
    missing = _status_result(Status.INSUFFICIENT_EVIDENCE, error=str(exc))
    return {"label": contract.label, "dom": missing, "ax": missing, "artifact_paths": {}}
  paths = {
    "clean": str(clean_dir), "seeded": str(seeded_dir),
    "clean_dom": str(clean_dir / "dom.html"), "seeded_dom": str(seeded_dir / "dom.html"),
    "clean_ax": str(clean_dir / "aria_snapshot.json"), "seeded_ax": str(seeded_dir / "aria_snapshot.json"),
  }
  identity_errors = []
  missing_identity = []
  for side, meta in (("clean", clean_meta), ("seeded", seeded_meta)):
    if contract.expected_route is not None and meta.get("route") != contract.expected_route:
      identity_errors.append(f"{side} route {meta.get('route')!r} != {contract.expected_route!r}")
    if "benchmark_state_id" not in meta:
      missing_identity.append(f"{side} metadata does not report canonical state identity")
      continue
    actual_state = meta.get("benchmark_state_id")
    if contract.expected_canonical_state is None:
      if actual_state not in (None, ""):
        identity_errors.append(f"{side} unexpectedly declares canonical state {actual_state!r}")
    elif actual_state != contract.expected_canonical_state:
      identity_errors.append(
        f"{side} canonical state {actual_state!r} != {contract.expected_canonical_state!r}")
  if missing_identity:
    missing = _status_result(Status.INSUFFICIENT_EVIDENCE, identity_errors=missing_identity)
    return {"label": contract.label, "dom": missing, "ax": missing, "artifact_paths": paths}
  if identity_errors:
    failed = _status_result(Status.FAIL, identity_errors=identity_errors)
    return {"label": contract.label, "dom": failed, "ax": failed, "artifact_paths": paths}
  dom_paths = (clean_dir / "dom.html", seeded_dir / "dom.html")
  missing_dom = [str(path) for path, verified in zip(dom_paths, (verified_clean, None))
                 if not _has_artifact(path, verified)]
  if missing_dom:
    dom_result = _status_result(Status.INSUFFICIENT_EVIDENCE, missing=missing_dom)
  else:
    actual, scopes, parse_errors = compare_dom(
      _read_artifact_text(dom_paths[0], verified_clean), dom_paths[1].read_text(encoding="utf-8"))
    expected = list(contract.dom_differences)
    accounted_targets = sorted({
      target for item in expected for target in scopes.get(item.path, ())
      if target in targets
    })
    contract_errors = [
      f"expected DOM difference {item.path!r} is not traceable to targets {list(targets)!r}"
      for item in expected if not set(scopes.get(item.path, ())).intersection(targets)
    ]
    if parse_errors or contract_errors:
      dom_result = _status_result(Status.INSUFFICIENT_EVIDENCE,
                                  errors=parse_errors + contract_errors,
                                  actual_differences=[item.to_dict() for item in actual],
                                  accounted_targets=accounted_targets)
    else:
      actual_counter = Counter(json.dumps(item.to_dict(), sort_keys=True) for item in actual)
      expected_counter = Counter(json.dumps(item.to_dict(), sort_keys=True) for item in expected)
      unexpected = list((actual_counter - expected_counter).elements())
      missing = list((expected_counter - actual_counter).elements())
      status = Status.PASS if not unexpected and not missing else Status.FAIL
      dom_result = _status_result(
        status, actual_differences=[item.to_dict() for item in actual],
        unexpected_differences=[json.loads(item) for item in unexpected],
        missing_expected_differences=[json.loads(item) for item in missing],
        accounted_targets=accounted_targets)
  return {
    "label": contract.label, "clean_state": contract.clean_state,
    "seeded_state": contract.seeded_state, "route": contract.expected_route,
    "canonical_state": contract.expected_canonical_state, "dom": dom_result,
    "ax": _compare_ax(clean_dir, seeded_dir, contract.ax_replacements,
                      verified_clean=verified_clean),
    "artifact_paths": paths,
  }


def _is_subset(expected: Any, actual: Any) -> bool:
  if isinstance(expected, dict):
    return isinstance(actual, dict) and all(
      key in actual and _is_subset(value, actual[key]) for key, value in expected.items())
  return expected == actual


def _transition_side(run: Path, source_selector: str, side: TransitionSide,
                     verified: Mapping[Path, bytes] | None = None) -> dict[str, Any]:
  try:
    source_dir, source_meta = _resolve_state(run, source_selector, verified)
    destination_dir, destination_meta = _resolve_state(run, side.destination_state, verified)
    graph = _read_json(run / "graph.json", verified)
  except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as exc:
    return _status_result(Status.INSUFFICIENT_EVIDENCE, error=str(exc))
  source_id, destination_id = source_dir.name, destination_dir.name
  edges = [edge for edge in graph.get("edges", [])
           if edge.get("from") == source_id and edge.get("to") == destination_id]
  if len(edges) != 1:
    return _status_result(Status.INSUFFICIENT_EVIDENCE if not edges else Status.FAIL,
                          error=f"expected one observed transition, found {len(edges)}",
                          source=source_id, destination=destination_id)
  errors = []
  if side.expected_route is not None and destination_meta.get("route") != side.expected_route:
    errors.append(f"destination route {destination_meta.get('route')!r} != {side.expected_route!r}")
  if "benchmark_state_id" not in destination_meta:
    return _status_result(
      Status.INSUFFICIENT_EVIDENCE,
      error="destination metadata does not report canonical state identity",
      source=source_id, destination=destination_id,
    )
  observed_canonical = destination_meta.get("benchmark_state_id")
  if side.expected_canonical_state is None:
    if observed_canonical not in (None, ""):
      errors.append(
        f"destination unexpectedly declares canonical state {observed_canonical!r}")
  elif observed_canonical != side.expected_canonical_state:
    errors.append(
      f"destination canonical state {observed_canonical!r} != "
      f"{side.expected_canonical_state!r}")
  if side.expected_url is not None:
    observed_url = destination_meta.get("url")
    if not isinstance(observed_url, str) or not observed_url.strip():
      return _status_result(
        Status.INSUFFICIENT_EVIDENCE,
        error="destination metadata does not report its URL",
        source=source_id, destination=destination_id,
      )
    try:
      matches_url = url_matches_expected(
        observed_url, side.expected_url, base_url=source_meta.get("url"))
    except ValueError as exc:
      errors.append(f"destination URL identity is invalid: {exc}")
    else:
      if not matches_url:
        errors.append(
          f"destination URL {observed_url!r} != {side.expected_url!r}")
  trigger = edges[0].get("action", {}).get("primary_trigger", {})
  if not _is_subset(side.trigger, trigger):
    errors.append(f"transition trigger did not satisfy {side.trigger!r}; observed {trigger!r}")
  return _status_result(Status.FAIL if errors else Status.PASS, errors=errors,
                        source=source_id, destination=destination_id,
                        route=destination_meta.get("route"),
                        canonical_state=observed_canonical,
                        url=destination_meta.get("url"),
                        trigger=trigger, graph=str(run / "graph.json"))


def _dom_fact_value(entry: _Node | _Text, field: str) -> Any:
  if field == "exists":
    return True
  if field == "parent":
    return entry.parent_key
  if field == "position":
    return entry.child_index
  if field == "text":
    return entry.value if isinstance(entry, _Text) else None
  if field == "tag":
    return entry.tag if isinstance(entry, _Node) else None
  if field.startswith("attribute:") and isinstance(entry, _Node):
    return entry.attrs.get(field.removeprefix("attribute:"))
  raise ValueError(f"unsupported destination DOM fact field: {field}")


def _validate_destination_invariant(run: Path, side: TransitionSide,
                                    invariant: DestinationInvariant | None,
                                    transition_result: dict[str, Any],
                                    verified: Mapping[Path, bytes] | None = None) -> dict[str, Any]:
  if invariant is None:
    return _status_result(Status.INSUFFICIENT_EVIDENCE,
                          errors=["different destination requires an explicit content invariant"])
  if invariant.state != side.destination_state:
    return _status_result(
      Status.FAIL,
      errors=[f"invariant state {invariant.state!r} != transition destination {side.destination_state!r}"],
    )
  if not invariant.dom_facts or not invariant.ax_fragments:
    return _status_result(
      Status.INSUFFICIENT_EVIDENCE,
      errors=["destination invariant requires both DOM facts and AX fragments"],
    )
  try:
    state_dir, _ = _resolve_state(run, invariant.state, verified)
  except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as exc:
    return _status_result(Status.INSUFFICIENT_EVIDENCE, errors=[str(exc)])
  if state_dir.name != transition_result.get("destination"):
    return _status_result(
      Status.FAIL,
      errors=[f"invariant resolved {state_dir.name!r}, recorded transition reached {transition_result.get('destination')!r}"],
    )
  dom_path, ax_path = state_dir / "dom.html", state_dir / "aria_snapshot.json"
  missing = [str(path) for path in (dom_path, ax_path) if not _has_artifact(path, verified)]
  if missing:
    return _status_result(Status.INSUFFICIENT_EVIDENCE, missing=missing)
  indexed, parse_errors = _index_dom(_read_artifact_text(dom_path, verified))
  if parse_errors:
    return _status_result(Status.INSUFFICIENT_EVIDENCE, errors=parse_errors)
  failures = []
  observed_facts = []
  for fact in invariant.dom_facts:
    entry = indexed.get(fact.path)
    if entry is None:
      failures.append(f"missing destination DOM path {fact.path!r}")
      continue
    try:
      actual = _dom_fact_value(entry, fact.field)
    except ValueError as exc:
      return _status_result(Status.INSUFFICIENT_EVIDENCE, errors=[str(exc)])
    observed_facts.append({"path": fact.path, "field": fact.field, "value": actual})
    if actual != fact.value:
      failures.append(f"destination fact {fact.path}.{fact.field} is {actual!r}, expected {fact.value!r}")
  try:
    state_metadata = _read_json(state_dir / "metadata.json", verified)
    if state_metadata.get("aria_snapshot", {}).get("status") != "ok":
      return _status_result(Status.INSUFFICIENT_EVIDENCE,
                            errors=["destination AX capture metadata does not report success"])
    ax = _normalise_ax(_read_json(ax_path, verified)["raw"])
  except (FileNotFoundError, KeyError, TypeError, json.JSONDecodeError) as exc:
    return _status_result(Status.INSUFFICIENT_EVIDENCE, errors=[f"invalid destination AX evidence: {exc}"])
  observed_ax = []
  for fragment in invariant.ax_fragments:
    normalised = _normalise_ax(fragment)
    _, count = _replace_exact_ax_block(ax, normalised, normalised)
    observed_ax.append({"fragment": normalised, "occurrences": count})
    if count == 0:
      failures.append(f"missing destination AX fragment {normalised!r}")
    elif count > 1:
      return _status_result(Status.INSUFFICIENT_EVIDENCE,
                            errors=[f"ambiguous destination AX fragment {normalised!r}"],
                            occurrences=count)
  return _status_result(Status.FAIL if failures else Status.PASS,
                        errors=failures, state_id=state_dir.name,
                        dom_facts=observed_facts, ax_fragments=observed_ax,
                        artifact_paths={"dom": str(dom_path), "ax": str(ax_path)})


def validate_destination_reference(run: Path | str, source_state: str,
                                   side: TransitionSide,
                                   invariant: DestinationInvariant | None, *,
                                   source_expected_route: str | None = None,
                                   source_expected_canonical_state: object = (
                                     _UNSPECIFIED_CANONICAL_STATE),
                                   source_invariant: DestinationInvariant | None = None,
                                   verified_artifacts: Mapping[Path, bytes] | None = None) -> dict[str, Any]:
  """Validate an independently captured clean transition against an invariant.

  The reference capture may use a more descriptive focused destination name
  than the case run. Its route, canonical identity, trigger, DOM facts and AX
  fragments must still establish the same destination semantics.
  """
  run = Path(run)
  try:
    source_dir, source_meta = _resolve_state(run, source_state, verified_artifacts)
  except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as exc:
    source_identity = _status_result(Status.INSUFFICIENT_EVIDENCE, errors=[str(exc)])
    source_checked = _status_result(
      Status.NOT_APPLICABLE, reason="reference source identity did not validate")
  else:
    source_errors = []
    source_missing = []
    if (source_expected_route is not None
        and source_meta.get("route") != source_expected_route):
      source_errors.append(
        f"source route {source_meta.get('route')!r} != {source_expected_route!r}")
    canonical_required = (
      source_expected_canonical_state is not _UNSPECIFIED_CANONICAL_STATE)
    if canonical_required:
      if "benchmark_state_id" not in source_meta:
        source_missing.append(
          "source metadata does not report canonical state identity")
      else:
        actual_canonical_state = source_meta.get("benchmark_state_id")
        if source_expected_canonical_state is None:
          if actual_canonical_state not in (None, ""):
            source_errors.append(
              f"source unexpectedly declares canonical state {actual_canonical_state!r}")
        elif actual_canonical_state != source_expected_canonical_state:
          source_errors.append(
            "source canonical state "
            f"{actual_canonical_state!r} != {source_expected_canonical_state!r}")
    source_status = (
      Status.FAIL if source_errors
      else Status.INSUFFICIENT_EVIDENCE if source_missing
      else Status.PASS)
    source_identity = _status_result(
      source_status,
      errors=source_errors + source_missing,
      state_id=source_dir.name,
      route=source_meta.get("route"),
      canonical_state=source_meta.get("benchmark_state_id"),
    )
    if source_invariant is None:
      source_checked = _status_result(Status.NOT_APPLICABLE,
                                      reason="no source-content invariant required")
    elif not canonical_required:
      source_checked = _status_result(
        Status.INSUFFICIENT_EVIDENCE,
        errors=["source invariant requires an explicit canonical-state expectation"],
      )
    else:
      source_side = TransitionSide(
        destination_state=source_state,
        expected_route=source_expected_route,
        expected_canonical_state=(
          source_expected_canonical_state
          if isinstance(source_expected_canonical_state, str) else None),
        trigger={},
      )
      source_checked = _validate_destination_invariant(
        run, source_side, source_invariant, {"destination": source_dir.name}, verified_artifacts)
  transition = _transition_side(run, source_state, side, verified_artifacts)
  if transition["status"] != Status.PASS.value:
    destination_checked = _status_result(
      Status.NOT_APPLICABLE, reason="reference transition did not validate")
    return {
      "status": _combine_statuses([
        source_identity["status"], source_checked["status"], transition["status"]]).value,
      "source_identity": source_identity,
      "source_invariant": source_checked,
      "transition": transition,
      "invariant": destination_checked,
    }
  if invariant is None:
    checked = _status_result(
      Status.INSUFFICIENT_EVIDENCE,
      errors=["graph reference requires an approved destination invariant"],
    )
  else:
    reference_invariant = DestinationInvariant(
      state=side.destination_state,
      dom_facts=invariant.dom_facts,
      ax_fragments=invariant.ax_fragments,
    )
    checked = _validate_destination_invariant(
      run, side, reference_invariant, transition, verified_artifacts)
  return {
    "status": _combine_statuses([
      source_identity["status"], source_checked["status"],
      transition["status"], checked["status"]]).value,
    "source_identity": source_identity,
    "source_invariant": source_checked,
    "transition": transition,
    "invariant": checked,
  }


def _combine_statuses(statuses: list[str]) -> Status:
  if Status.FAIL.value in statuses:
    return Status.FAIL
  if Status.INSUFFICIENT_EVIDENCE.value in statuses:
    return Status.INSUFFICIENT_EVIDENCE
  return Status.PASS


def _compare_destination_to_reference(
  observed_run: Path,
  side_name: str,
  side: TransitionSide,
  transition_result: dict[str, Any],
  reference: DestinationReference | None,
) -> dict[str, Any]:
  if reference is None:
    return _status_result(
      Status.INSUFFICIENT_EVIDENCE,
      error=f"{side_name} destination lacks an independently acquired clean reference",
    )
  if transition_result.get("status") != Status.PASS.value:
    return _status_result(
      Status.INSUFFICIENT_EVIDENCE,
      error=f"{side_name} destination transition did not validate before reference comparison",
    )
  comparison = _compare_state(
    reference.run,
    observed_run,
    StateContract(
      label=f"{side_name}-destination-reference",
      clean_state=reference.state,
      seeded_state=side.destination_state,
      expected_route=side.expected_route,
      expected_canonical_state=side.expected_canonical_state,
    ),
    (),
    verified_clean=reference.verified_artifacts,
  )
  observed_state_id = Path(comparison.get("artifact_paths", {}).get("seeded", "")).name
  binding_errors = []
  if observed_state_id != transition_result.get("destination"):
    binding_errors.append(
      f"{side_name} reference comparison did not resolve the recorded destination state")
  statuses = [comparison[part]["status"] for part in ("dom", "ax")]
  if binding_errors:
    statuses.append(Status.FAIL.value)
  return _status_result(
    _combine_statuses(statuses),
    errors=binding_errors,
    reference_run=str(reference.run),
    reference_state=reference.state,
    observed_state=side.destination_state,
    dom=comparison["dom"],
    ax=comparison["ax"],
    artifact_paths=comparison.get("artifact_paths", {}),
  )


def validate_case(clean_run: Path | str, seeded_run: Path | str,
                  contract: IsolationContract,
                  destination_references: Mapping[str, DestinationReference] | None = None,
                  ) -> dict[str, Any]:
  """Validate one clean/seeded case and return a JSON-serialisable report."""
  clean_run, seeded_run = Path(clean_run), Path(seeded_run)
  try:
    observed_apps = [_read_json(run / "run_metadata.json").get("app_name")
                     for run in (clean_run, seeded_run)]
  except (FileNotFoundError, json.JSONDecodeError) as exc:
    return {"case_id": contract.case_id, "application": contract.application,
            "overall_status": Status.INSUFFICIENT_EVIDENCE.value,
            "missing_evidence": [str(exc)]}
  if observed_apps != [contract.application, contract.application]:
    return {"case_id": contract.case_id, "application": contract.application,
            "overall_status": Status.FAIL.value,
            "identity_errors": [f"run applications are {observed_apps!r}"]}
  if not contract.states:
    return {"case_id": contract.case_id, "application": contract.application,
            "overall_status": Status.INSUFFICIENT_EVIDENCE.value,
            "missing_evidence": ["at least one state contract is required"]}
  provenance = _check_provenance(contract, Path(__file__).resolve().parents[2])
  capture_identity = _check_capture_identity(clean_run, seeded_run, contract)
  states = [_compare_state(clean_run, seeded_run, item, contract.mutation_targets)
            for item in contract.states]
  accounted_targets = sorted({
    target for item in states for target in item["dom"].get("accounted_targets", [])
  })
  declared_target_set = {
    target for target in contract.mutation_targets
    if isinstance(target, str) and target.strip()
  }
  missing_accounted_targets = sorted(declared_target_set - set(accounted_targets))
  if not provenance.get("target_coverage_required", False):
    target_coverage = _status_result(
      Status.PASS,
      reason="singular-target compatibility; plural target accounting is not required",
      accounted_targets=accounted_targets,
      missing_targets=[],
    )
  elif missing_accounted_targets:
    coverage_status = (
      Status.INSUFFICIENT_EVIDENCE
      if any(item["dom"]["status"] == Status.INSUFFICIENT_EVIDENCE.value for item in states)
      else Status.FAIL
    )
    target_coverage = _status_result(
      coverage_status,
      errors=["every authorized target must account for an expected DOM difference"],
      accounted_targets=accounted_targets,
      missing_targets=missing_accounted_targets,
    )
  else:
    target_coverage = _status_result(
      Status.PASS, accounted_targets=accounted_targets, missing_targets=[])
  dom_isolation = _status_result(
    _combine_statuses([item["dom"]["status"] for item in states]),
    states=[{"label": item["label"], **item["dom"]} for item in states])
  ax_isolation = _status_result(
    _combine_statuses([item["ax"]["status"] for item in states]),
    states=[{"label": item["label"], **item["ax"]} for item in states])
  if contract.transition is None:
    transition_result = _status_result(Status.NOT_APPLICABLE, reason="state-local case")
    destination_result = _status_result(Status.NOT_APPLICABLE, reason="state-local case")
    destination_equality_status = Status.NOT_APPLICABLE.value
  else:
    clean_transition = _transition_side(clean_run, contract.transition.source_clean_state,
                                        contract.transition.clean)
    seeded_transition = _transition_side(seeded_run, contract.transition.source_seeded_state,
                                         contract.transition.seeded)
    transition_result = {
      "status": _combine_statuses([clean_transition["status"], seeded_transition["status"]]).value,
      "clean": clean_transition, "seeded": seeded_transition,
    }
    if contract.transition.destinations_equivalent:
      matched_results = [item for item in states
                         if item["label"] == contract.transition.destination_comparison_label]
      matched_contracts = [item for item in contract.states
                           if item.label == contract.transition.destination_comparison_label]
      if len(matched_results) != 1 or len(matched_contracts) != 1:
        destination_result = _status_result(
          Status.INSUFFICIENT_EVIDENCE,
          error="equivalent graph destinations require one named state comparison")
      else:
        result, state_contract = matched_results[0], matched_contracts[0]
        binding_errors = []
        if state_contract.clean_state != contract.transition.clean.destination_state:
          binding_errors.append("clean destination comparison selector does not match transition destination")
        if state_contract.seeded_state != contract.transition.seeded.destination_state:
          binding_errors.append("seeded destination comparison selector does not match transition destination")
        clean_compared = Path(result.get("artifact_paths", {}).get("clean", "")).name
        seeded_compared = Path(result.get("artifact_paths", {}).get("seeded", "")).name
        if clean_compared != clean_transition.get("destination"):
          binding_errors.append("clean destination comparison did not resolve to the recorded destination state ID")
        if seeded_compared != seeded_transition.get("destination"):
          binding_errors.append("seeded destination comparison did not resolve to the recorded destination state ID")
        destination_result = _status_result(
          Status.FAIL if binding_errors else _combine_statuses(
            [result["dom"]["status"], result["ax"]["status"]]),
          comparison_label=result["label"], errors=binding_errors,
          clean_state_id=clean_compared, seeded_state_id=seeded_compared,
          equality_status=Status.FAIL.value if binding_errors else _combine_statuses(
            [result["dom"]["status"], result["ax"]["status"]]).value)
      destination_equality_status = destination_result.get("equality_status", destination_result["status"])
    else:
      clean_invariant = _validate_destination_invariant(
        clean_run, contract.transition.clean, contract.transition.clean_invariant, clean_transition)
      seeded_invariant = _validate_destination_invariant(
        seeded_run, contract.transition.seeded, contract.transition.seeded_invariant, seeded_transition)
      references = destination_references or {}
      clean_reference = _compare_destination_to_reference(
        clean_run, "clean", contract.transition.clean, clean_transition,
        references.get("clean"))
      seeded_reference = _compare_destination_to_reference(
        seeded_run, "seeded", contract.transition.seeded, seeded_transition,
        references.get("seeded"))
      reference_status = _combine_statuses(
        [clean_reference["status"], seeded_reference["status"]])
      destination_result = _status_result(
        _combine_statuses([
          clean_invariant["status"], seeded_invariant["status"], reference_status.value]),
        equality_status=reference_status.value,
        reason=("destinations differ; outcomes use approved invariants and complete DOM/AX "
                "isolation uses independent clean references"),
        clean=clean_invariant, seeded=seeded_invariant,
        reference_comparison={
          "status": reference_status.value,
          "clean": clean_reference,
          "seeded": seeded_reference,
        })
      destination_equality_status = reference_status.value
  required = [provenance["status"], capture_identity["status"], target_coverage["status"]]
  required.extend(part[channel]["status"] for part in states for channel in ("dom", "ax"))
  if contract.transition is not None:
    required.append(transition_result["status"])
    required.append(destination_result["status"])
  overall = _combine_statuses(required)
  unexpected = []
  missing_evidence = []
  for item in states:
    for channel in ("dom", "ax"):
      check = item[channel]
      for difference in check.get("unexpected_differences", []):
        unexpected.append({"state": item["label"], "channel": channel,
                           "difference": difference})
      if check["status"] == Status.INSUFFICIENT_EVIDENCE.value:
        missing_evidence.append({"state": item["label"], "channel": channel,
                                 "details": check})
  for check_name, check in (
    ("provenance", provenance),
    ("capture_identity", capture_identity),
    ("target_coverage", target_coverage),
    ("transition", transition_result),
    ("destination", destination_result),
  ):
    if check["status"] == Status.INSUFFICIENT_EVIDENCE.value:
      missing_evidence.append({"check": check_name, "details": check})
  individual_statuses = [provenance["status"], capture_identity["status"],
                         target_coverage["status"], transition_result["status"],
                         destination_result["status"], destination_equality_status]
  individual_statuses.extend(part[channel]["status"] for part in states for channel in ("dom", "ax"))
  status_counts = {status.value: individual_statuses.count(status.value) for status in Status}
  return {
    "case_id": contract.case_id, "application": contract.application,
    "profile": contract.profile,
    "mutation_targets": list(contract.mutation_targets),
    "approved_effects": [{
      "seed_id": effect.seed_id, "subject_id": effect.subject_id,
      "property": effect.property, "value": effect.value,
    } for effect in contract.effects],
    "provenance": provenance, "capture_identity": capture_identity,
    "target_coverage": target_coverage,
    "states_compared": states, "dom_isolation_result": dom_isolation,
    "ax_isolation_result": ax_isolation, "transition": transition_result,
    "destination_isolation": destination_result, "overall_status": overall.value,
    "unexpected_differences": unexpected, "missing_evidence": missing_evidence,
    "status_counts": status_counts,
    "clean_run": str(clean_run), "seeded_run": str(seeded_run),
  }


def _check_capture_identity(
  clean_run: Path,
  seeded_run: Path,
  contract: IsolationContract,
) -> dict[str, Any]:
  if contract.application != "task-manager":
    return _status_result(
      Status.NOT_APPLICABLE,
      reason="application does not publish Task Manager acquisition metadata",
    )

  observed = []
  errors = []
  seeded_effect_ids = list(dict.fromkeys(
    effect.seed_id for effect in contract.effects
  ))
  expected = (
    (clean_run, None, []),
    (seeded_run, contract.profile, seeded_effect_ids),
  )
  for run_dir, expected_profile, expected_seeds in expected:
    metadata_path = run_dir / "task_manager_acquisition.json"
    try:
      data = _read_json(metadata_path)
      launch = data["launch"]
      phase = data["phase"]
      profile_global = launch["profile_global"]
      profile = launch["profile_value"]
      seeds = launch["active_seed_ids"]
      locked = launch["profile_locked_before_application_initialization"]
    except (FileNotFoundError, json.JSONDecodeError, KeyError, TypeError) as exc:
      return _status_result(
        Status.INSUFFICIENT_EVIDENCE,
        errors=[f"invalid Task Manager acquisition metadata: {exc}"],
      )
    observed.append({
      "phase": phase,
      "profile_global": profile_global,
      "profile": profile,
      "active_seed_ids": seeds,
      "locked": locked,
    })
    if phase != "task-manager-development-benchmark-acquisition":
      errors.append(f"capture phase {phase!r} is not Task Manager development acquisition")
    if profile_global != "__ACCESSGRAPH_SEMANTIC_PROFILE__":
      errors.append(f"capture profile global {profile_global!r} is not authoritative")
    if profile != expected_profile:
      errors.append(
        f"capture profile {profile!r} != expected profile {expected_profile!r}"
      )
    if seeds != expected_seeds:
      errors.append(
        f"capture seeds {seeds!r} != expected seeds {expected_seeds!r}"
      )
    if locked is not True:
      errors.append("capture profile was not locked before application initialization")
  return _status_result(
    Status.FAIL if errors else Status.PASS,
    errors=errors,
    clean=observed[0],
    seeded=observed[1],
  )


def contract_from_dict(data: dict[str, Any]) -> IsolationContract:
  states = tuple(StateContract(
    label=item["label"], clean_state=item["clean_state"], seeded_state=item["seeded_state"],
    expected_route=item.get("expected_route"),
    expected_canonical_state=item.get("expected_canonical_state"),
    dom_differences=tuple(DomDifference.from_dict(value) for value in item.get("dom_differences", [])),
    ax_replacements=tuple(AxReplacement(**value) for value in item.get("ax_replacements", [])),
  ) for item in data.get("states", []))
  transition_data = data.get("transition")
  transition = None
  if transition_data is not None:
    def transition_side(value: dict[str, Any]) -> TransitionSide:
      side = TransitionSide(**value)
      if side.expected_url is not None:
        normalized_url_identity(side.expected_url)
      return side

    def invariant(value: dict[str, Any] | None) -> DestinationInvariant | None:
      if value is None:
        return None
      return DestinationInvariant(
        state=value["state"],
        dom_facts=tuple(DomFact(**item) for item in value.get("dom_facts", [])),
        ax_fragments=tuple(value.get("ax_fragments", [])),
      )

    transition = TransitionContract(
      source_clean_state=transition_data["source_clean_state"],
      source_seeded_state=transition_data["source_seeded_state"],
      clean=transition_side(transition_data["clean"]),
      seeded=transition_side(transition_data["seeded"]),
      destinations_equivalent=transition_data["destinations_equivalent"],
      destination_comparison_label=transition_data.get("destination_comparison_label"),
      clean_invariant=invariant(transition_data.get("clean_invariant")),
      seeded_invariant=invariant(transition_data.get("seeded_invariant")))
  return IsolationContract(
    case_id=data["case_id"], application=data["application"],
    profile=data["profile"],
    effects=tuple(ApprovedEffect(**item) for item in data.get("effects", [])),
    mutation_targets=tuple(data.get("mutation_targets", [])),
    states=states, transition=transition)


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--clean-run", required=True, type=Path)
  parser.add_argument("--seeded-run", required=True, type=Path)
  parser.add_argument("--contract", required=True, type=Path)
  parser.add_argument("--json", type=Path)
  args = parser.parse_args()
  report = validate_case(args.clean_run, args.seeded_run,
                         contract_from_dict(_read_json(args.contract)))
  output = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
  if args.json:
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(output, encoding="utf-8")
  print(output, end="")
  raise SystemExit(0 if report["overall_status"] == Status.PASS.value else 1)


if __name__ == "__main__":
  main()
