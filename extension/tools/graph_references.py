"""Acquire and verify independent clean graph-destination references."""
from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import urlsplit

from extension.tools.artifact_isolation import (
  DestinationInvariant,
  DomFact,
  IsolationContract,
  Status,
  TransitionSide,
  contract_from_dict,
  normalized_url_identity,
  url_matches_expected,
  validate_destination_reference,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
COURSE_CLEAN_PROFILE = "course-portal-clean"
FINANCE_CLEAN_PROFILE = "finance-portal-clean"
CHECKOUT_CLEAN_PROFILE = "checkout-clean-v1"
BOOKING_CLEAN_PROFILE = "booking-clean"
CHECKOUT_LEGACY_WINDOWS_RUNNER_PATH = r"scripts\benchmarks\checkout\runner.py"
SUPPORTED_CLEAN_PROFILES = {
  "course-portal": COURSE_CLEAN_PROFILE,
  "finance-portal": FINANCE_CLEAN_PROFILE,
  "checkout-flow": CHECKOUT_CLEAN_PROFILE,
  "booking-scheduler": BOOKING_CLEAN_PROFILE,
}

APPLICATION_SOURCE_ROOTS = {
  "course-portal": Path("extension/apps/course-portal"),
  "finance-portal": Path("extension/apps/finance-portal"),
  "checkout-flow": Path("extension/apps/checkout-flow"),
  "booking-scheduler": Path("benchmarks/local-spas/booking-scheduler"),
}

BOOKING_BATCH_C_REFERENCE_PACKAGE: dict[str, Any] = {
  "package_id": (
    "accessgraph-booking-batch-c-four-destination-references-4c1559c2-v1"),
  "manifest_sha256": (
    "88e43e2e7bb1eb7c8b6e02cde69b4f9b014dd5147f20457445c1a3f0fda8bea1"),
  "package_tree_sha256": (
    "d60e9b9fdb8cc5e55140fb5e9eb1ab707d0d1b36c392f19e885a5be2d71111c7"),
  "repository_commit": "4c1559c2927e27ce7dd7f10240a58e470778d4de",
  "repository_tree": "8e07db4f9b01e3dacc79bb7696bff8fd1ca36309",
  "file_count": 62,
  "reference_ids": (
    "booking-bs-sem-115-clean-schedule",
    "booking-bs-sem-115-clean-services",
    "booking-bs-sem-124-clean-confirmation",
    "booking-bs-sem-124-clean-details",
  ),
  "required_files": {
    "payload/acquisition-recipes.json": (
      "8fcf00a63d35a41f03916d1cbaa1ec18f41b12538c34741179ce2f831d887b42"),
    "payload/acquisition_driver.py": (
      "4e29b09cea0c7c218bff18510fa649281a6bdfeafa762d70ffcdb5cb89deb140"),
    "payload/source-provenance.json": (
      "9715df760a06e17eaf3f24f74e4e8e0541d8a797ae7250b697f061cf79246710"),
    "payload/technical-check-results.json": (
      "f51a3558e23a9c9b389e539a71c7a61af3d49948251b2570f4f9ce0544cbe524"),
  },
  "tooling": {
    "runner_path": "scripts/benchmarks/booking/runner.py",
    "runner_sha256": (
      "78932b1f858cf13171045a716f2c065fb37a032a5bc11d44e4c4186a2e458fd1"),
    "spa_process_path": "scripts/benchmarks/booking/spa_process.py",
    "spa_process_sha256": (
      "8b2cfa6e704a3731293b58d3eebf8fafd82899ee7b516b405edbb3f85a33327d"),
    "focused_capture_path": "extension/tools/graph_references.py",
    "focused_capture_sha256": (
      "cf241466d5f6dc468db088340dcd4a852e0ffea02acede3f3d60130e81851781"),
  },
}

BOOKING_BATCH_C_HISTORICAL_REFERENCE_PACKAGE_V2: dict[str, Any] = {
  "format": "historical-v2",
  "package_id": "accessgraph-booking-batch-c-matching-context-historical-v2",
  "manifest_sha256": (
    "5fe2fb8ebd2408f8779082ac090065eefcc590886625a13e595331c2f16825d1"),
  "package_tree_sha256": (
    "20220abd137a7a4d93a8d00c3e5340d86de63f82c2be81b6dee673c343b89831"),
  "file_count": 61,
  "reference_ids": (
    "booking-bs-sem-115-clean-schedule-historical-v2",
    "booking-bs-sem-115-clean-services-historical-v2",
    "booking-bs-sem-124-clean-confirmation-historical-v2",
    "booking-bs-sem-124-clean-details-historical-v2",
  ),
  "manifest_fields": {
    "schema_version": "booking-batch-c-historical-reference-package-v2",
    "status": "ACQUIRED_PENDING_TECHNICAL_CHECK",
    "package_id": "accessgraph-booking-batch-c-matching-context-historical-v2",
    "source_repository_commit": "ce5a0a10a221a57d6103241a1137f28445239f32",
    "source_repository_tree": "efd73a9830c46631ba7657664767d54032a94099",
    "source_application_subtree": "517a65aadffcd65ae9a2f4e2197d657a3368db5c",
    "tooling_repository_commit": "e6f146d9e511ff57e5a5cfefd5e9005fa01267eb",
    "tooling_repository_tree": "c17e0daffcebdacaff0fbc7389a5e6963e124236",
    "reference_count": 4,
    "file_count": 61,
    "package_tree_sha256": (
      "20220abd137a7a4d93a8d00c3e5340d86de63f82c2be81b6dee673c343b89831"),
  },
  "required_files": {
    "payload/acquisition_driver.py": (
      "74998da48d99b1b63101b5c81c2bafdec070166cb299a9c86564b0ea06a1cb17"),
    "payload/acquisition-recipes.json": (
      "25802dc3eb4e998b9859ec562c551d12c89ca1e760f3bcd483cc331f5a10616f"),
    "payload/acquisition-result.json": (
      "09bedf7945f89e5d7e06ca6283f0c598953f8d4edfa69fb52c2b3c9443935dcd"),
    "payload/source-provenance.json": (
      "d621b5d202c49f21bcba38584e9365afe085e1a85ec17d1fa0e213a6b8c6991d"),
    "provenance/tooling-provenance.json": (
      "04f04a3eb1de1f1aad65fc53abf5138b7279958592b047be84cb06c58cb59c73"),
  },
  "driver": {
    "package_path": "payload/acquisition_driver.py",
    "repository_path": "extension/tools/booking_reference_acquisition.py",
    "sha256": (
      "74998da48d99b1b63101b5c81c2bafdec070166cb299a9c86564b0ea06a1cb17"),
  },
  "source_provenance": {
    "repository_root": r"D:\Thesis\accessgraph-booking-historical-source-ce5a0a10",
    "repository_commit": "ce5a0a10a221a57d6103241a1137f28445239f32",
    "repository_tree": "efd73a9830c46631ba7657664767d54032a94099",
    "application_source_root": "benchmarks/local-spas/booking-scheduler",
    "application_subtree": "517a65aadffcd65ae9a2f4e2197d657a3368db5c",
    "tracked_file_count": 29,
    "canonical_content_sha256": (
      "ceffff91e127341a2f0d60c470a98a6532c5732af113bf7ba949122e9fd0ea1c"),
    "effects_sha256": (
      "252e75d3bb39026785580f409eece7f7ab4893b89afd3e9ea303bca4354bb593"),
    "subjects_sha256": (
      "9731192749a472022d076ab2abca24aa2d3213ca7268cfb13054a1a9c725e1d1"),
    "profiles_sha256": (
      "e70976b5e9479873ad54a0d13263bd37dc7d11222cffcc4edee3ee13dfe6d3b8"),
    "package_lock_sha256": (
      "8f06a3c291293d2162fa6a1b0a2c7474110958fb507bc0868ad9743b43333f06"),
    "tracked_source_worktree_clean": True,
    "historical_case_evidence_application_subtree": (
      "517a65aadffcd65ae9a2f4e2197d657a3368db5c"),
    "historical_case_evidence_reused": False,
    "capture_source_classification": "exact-historical-booking-source",
  },
  "tooling": {
    "repository_commit": "e6f146d9e511ff57e5a5cfefd5e9005fa01267eb",
    "repository_tree": "c17e0daffcebdacaff0fbc7389a5e6963e124236",
    "provenance_path": "provenance/tooling-provenance.json",
  },
}

BOOKING_BS_SEM_115_CURRENT_REFERENCE_PACKAGE: dict[str, Any] = {
  "format": "current-source-v1",
  "package_id": "booking-bs-sem-115-change-service-matching-context-v1",
  "manifest_sha256": "9b5d49a1735301d6b80475608a752fab49e3d588dc9a08315120e89d1ec6efe3",
  "package_tree_sha256": "7fe29d0d94890bb0eb39d1f5e56dc2ffa5f32e17cb4d3afd3f2902d8bc44aa0a",
  "file_count": 33,
  "reference_ids": [
    "booking-bs-sem-115-clean-services-change-service-v1",
    "booking-bs-sem-115-clean-schedule-change-service-v1"
  ],
  "required_files": {
    "acquisition-recipes.json": "5e9724a470de8eefc1933af079e463560b6f9a6f7924742b9faaeb1a6c4f6bd6",
    "provenance/acquire.py": "faa8ff0eb61bd15ac9b646d4dab2f6083f100294dddd246ba87d81383b673ba1",
    "provenance/source-and-tooling.json": "f9685744d01ea36041989c71e3b8e33898744a4c3563e4951431146680eeb988",
    "reference-verification.json": "dbc415bdb12b2452aefbd70b827f52e9cb47d3ed64b45c49564c090be73128da",
    "runs/booking-bs-sem-115-clean-services-change-service-v1/reference_capture.json": "fe7d888454d94b4594bfa19017b66a0df1ca2e6698e6368b0553855c745799f7",
    "runs/booking-bs-sem-115-clean-services-change-service-v1/run_metadata.json": "b2c0a8aef8b33d3608c99722c9b82ff921f28509bf351f1271cde36ff9795fcf",
    "runs/booking-bs-sem-115-clean-services-change-service-v1/graph.json": "4ecb57a0101a0de8303d1fda0148156fb715ba85d17da90334f312a9165366be",
    "runs/booking-bs-sem-115-clean-services-change-service-v1/transitions.json": "a3bcf908bd696f7b5877f27cefe0bfaaaf151e04875c813991fbf4c62d2b1c89",
    "runs/booking-bs-sem-115-clean-schedule-change-service-v1/reference_capture.json": "34932fbc1daf7bcac10d0f63c4aa334f9338136e50700a834d8957b1fad61687",
    "runs/booking-bs-sem-115-clean-schedule-change-service-v1/run_metadata.json": "804877c1782f093a12eacb5ec713ffc04b893691c4129299441e6eb7e298536c",
    "runs/booking-bs-sem-115-clean-schedule-change-service-v1/graph.json": "a9bebc06128b5266b98ef09331165b1354308da72d80db4fceffa698cdca5354",
    "runs/booking-bs-sem-115-clean-schedule-change-service-v1/transitions.json": "7b3885d06337ba99d58ca6333a2fbbeb1ecee9286c5d0c65bbaa0c447b554ed8"
  },
  "case_id": "bs-sem-115",
  "application": "booking-scheduler",
  "profile": "booking-clean",
  "revision": "bs-sem-115-change-service-schedule-v1",
  "benchmark_package_id": "accessgraph-booking-bs-sem-115-change-service-schedule-v1",
  "benchmark_action": "change-service",
  "source": {
    "stage_a_acquisition_manifest_sha256": "d5ed2b6bbc46f21629f48bab014ed0918dab02791b094e6c658eccffa7aeac68",
    "stage_a_source_identity_sha256": "e8c41c827cfc36d508c9a7b2b6e68a7da9376298269543c79b6d1772afeb9d9e",
    "application_source_revision": {
      "repository_head": "3192922043e5359d533d8119ae7bbd0ac9393cf0",
      "source_root": "benchmarks/local-spas/booking-scheduler",
      "file_count": 29,
      "sha256": "580659b6508a476fbf71d15cbefd53f0b3488cae0aeaf04006a83d9efd2068f3"
    },
    "effects_sha256": "e0e333bb9f958f7cd68343ee56eb309ed1b0c3cb93b92e35c55f822537cd6bc1",
    "lockfile_sha256": "8f06a3c291293d2162fa6a1b0a2c7474110958fb507bc0868ad9743b43333f06",
    "build_output_sha256": {
      "index.html": "a6bff491a6fa53f5f97d5b14dbc4b1f1cc0e4f8dbf86ec883365bc0925b60e7b",
      "assets/index-CIh5XBnm.js": "98176394c52dac391c1c59baeb9692800f2b13876dfd68c6f4a69539711ff987",
      "assets/index-DU7cZd5k.css": "5c9059d4656dd72a796b24bd9364d5c6eb7dac12c32d0bb0229b3783329cff54"
    }
  },
  "references": {
    "booking-bs-sem-115-clean-services-change-service-v1": {
      "contract_invariant": "clean",
      "run_path": "runs/booking-bs-sem-115-clean-services-change-service-v1",
      "source": {
        "state_id": "state_0000",
        "route": "/review",
        "canonical_state": "BS-S004"
      },
      "destination": {
        "state_id": "state_0001",
        "route": "/services",
        "canonical_state": "BS-S001"
      },
      "reference_trigger": {
        "type": "click",
        "selector": "[data-testid=\"change-service\"]",
        "data_testid": "change-service",
        "dom_path": "div#root>div>main>div:nth-of-type(2)>section>div:nth-of-type(2)>section:nth-of-type(1)>a",
        "href": "/services",
        "text": "Change service",
        "accessible_name": "Change service",
        "tag_name": "a"
      }
    },
    "booking-bs-sem-115-clean-schedule-change-service-v1": {
      "contract_invariant": "seeded",
      "run_path": "runs/booking-bs-sem-115-clean-schedule-change-service-v1",
      "source": {
        "state_id": "state_0000",
        "route": "/review",
        "canonical_state": "BS-S004"
      },
      "destination": {
        "state_id": "state_0001",
        "route": "/schedule",
        "canonical_state": "BS-S002"
      },
      "reference_trigger": {
        "type": "click",
        "selector": "[data-testid=\"change-appointment\"]",
        "data_testid": "change-appointment",
        "dom_path": "div#root>div>main>div:nth-of-type(2)>section>div:nth-of-type(2)>section:nth-of-type(2)>a",
        "href": "/schedule",
        "text": "Change appointment",
        "accessible_name": "Change appointment",
        "tag_name": "a"
      }
    }
  },
  "manifest_fields": {
    "schema_version": "booking-current-source-graph-reference-package-v1",
    "status": "ACQUIRED_PENDING_INDEPENDENT_REVIEW",
    "package_id": "booking-bs-sem-115-change-service-matching-context-v1",
    "case_id": "bs-sem-115",
    "revision": "bs-sem-115-change-service-schedule-v1",
    "reference_count": 2,
    "reference_ids": [
      "booking-bs-sem-115-clean-services-change-service-v1",
      "booking-bs-sem-115-clean-schedule-change-service-v1"
    ],
    "file_count": 33,
    "package_tree_sha256": "7fe29d0d94890bb0eb39d1f5e56dc2ffa5f32e17cb4d3afd3f2902d8bc44aa0a"
  }
}


APPLICATION_SOURCE_REVISION_FIELDS = {
  "repository_head", "source_root", "file_count", "sha256",
}


def _canonical_json_sha256(value: Any) -> str:
  encoded = json.dumps(
    value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
  return hashlib.sha256(encoded).hexdigest()


def _sha256_file(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _application_source_revision(application: str) -> dict[str, Any]:
  """Identify the app source used to render an initialized clean reference."""
  source_root = APPLICATION_SOURCE_ROOTS.get(application)
  if source_root is None:
    raise GraphReferenceError(f"unsupported application source: {application}")
  app_root = REPOSITORY_ROOT / source_root
  if not app_root.is_dir():
    raise GraphReferenceError(f"application source directory does not exist: {app_root}")
  if application == "booking-scheduler":
    try:
      tracked = subprocess.run(
        ["git", "ls-files", "--", source_root.as_posix()],
        cwd=REPOSITORY_ROOT, check=True, capture_output=True, text=True,
      ).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError) as exc:
      raise GraphReferenceError(
        f"could not resolve Booking application source files: {exc}") from exc
    files = [REPOSITORY_ROOT / path for path in tracked if path]
  else:
    files = [
      path for path in (
        app_root / "index.html",
        app_root / "package.json",
        app_root / "package-lock.json",
        app_root / "vite.config.js",
      ) if path.is_file()
    ]
    files.extend(path for path in (app_root / "src").rglob("*") if path.is_file())
  files = sorted(set(files), key=lambda path: path.relative_to(app_root).as_posix())
  digest = hashlib.sha256()
  for path in files:
    relative = path.relative_to(app_root).as_posix().encode("utf-8")
    digest.update(relative)
    digest.update(b"\0")
    digest.update(path.read_bytes())
    digest.update(b"\0")
  try:
    repository_head = subprocess.run(
      ["git", "rev-parse", "HEAD"], cwd=REPOSITORY_ROOT,
      check=True, capture_output=True, text=True,
    ).stdout.strip()
  except (OSError, subprocess.CalledProcessError) as exc:
    raise GraphReferenceError(f"could not resolve application source revision: {exc}") from exc
  return {
    "repository_head": repository_head,
    "source_root": app_root.relative_to(REPOSITORY_ROOT).as_posix(),
    "file_count": len(files),
    "sha256": digest.hexdigest(),
  }


def _application_source_compatibility_errors(
  captured: Any, current: dict[str, Any],
) -> list[str]:
  """Compare source content while retaining the capture HEAD as history."""
  if not isinstance(captured, dict):
    return ["provenance application_source_revision is missing or invalid"]
  if set(captured) != APPLICATION_SOURCE_REVISION_FIELDS:
    return [
      "provenance application_source_revision must contain exactly "
      + ", ".join(sorted(APPLICATION_SOURCE_REVISION_FIELDS))
    ]
  repository_head = captured["repository_head"]
  if (not isinstance(repository_head, str) or len(repository_head) != 40
      or any(character not in "0123456789abcdef" for character in repository_head)):
    return ["provenance application_source_revision repository_head is invalid"]
  errors = []
  for field in ("source_root", "file_count", "sha256"):
    if captured[field] != current[field]:
      errors.append(
        f"provenance application_source_revision {field} "
        f"{captured[field]!r} != {current[field]!r}")
  return errors


class GraphReferenceError(ValueError):
  """Raised when a recipe or clean reference is unsafe or inconsistent."""


def _checkout_preview_url_matches(
  observed: str,
  expected: str,
  *,
  verified_preview_origin: str,
) -> bool:
  """Match one Checkout page URL while allowing only the historical preview port."""
  observed_identity = normalized_url_identity(observed)
  expected_identity = normalized_url_identity(expected)
  preview_identity = normalized_url_identity(verified_preview_origin)
  if preview_identity[0] != "absolute" or preview_identity[4:] != ("/", "", ""):
    raise ValueError("verified Checkout preview origin must be an absolute origin URL")
  if observed_identity[0] != "absolute":
    return False
  if observed_identity[1:4] != preview_identity[1:4]:
    return False
  if expected_identity[0] == "absolute":
    if expected_identity[1:3] != preview_identity[1:3]:
      return False
  return observed_identity[4:] == expected_identity[4:]


def _read_json(path: Path) -> dict[str, Any]:
  return json.loads(path.read_text(encoding="utf-8"))


def _required_string(data: dict[str, Any], key: str, label: str) -> str:
  value = data.get(key)
  if not isinstance(value, str) or not value.strip():
    raise GraphReferenceError(f"{label}.{key} must be a nonempty string")
  return value.strip()


def _required_object(data: dict[str, Any], key: str, label: str) -> dict[str, Any]:
  value = data.get(key)
  if not isinstance(value, dict):
    raise GraphReferenceError(f"{label}.{key} must be an object")
  return value


def _canonical_state(data: dict[str, Any], key: str, label: str) -> str | None:
  if key not in data:
    raise GraphReferenceError(f"{label}.{key} must be present")
  value = data[key]
  if value is None:
    return None
  if not isinstance(value, str) or not value.strip():
    raise GraphReferenceError(f"{label}.{key} must be a nonempty string or null")
  return value.strip()


def _safe_relative_path(value: str, label: str) -> Path:
  path = Path(value)
  if path.is_absolute() or not path.parts or ".." in path.parts:
    raise GraphReferenceError(f"{label} must be a safe relative path")
  return path


def _offline_https_response(
  item: dict[str, Any], recipe_path: Path, destination: dict[str, Any],
  trigger: dict[str, Any], label: str, application: str,
) -> dict[str, Any] | None:
  destination_url = destination.get("url")
  destination_identity = (
    normalized_url_identity(destination_url) if destination_url is not None else None)
  raw = item.get("offline_https_response")
  checkout_local_http = (
    application == "checkout-flow"
    and destination_identity is not None
    and destination_identity[:3] == ("absolute", "http", "127.0.0.1")
  )
  if (destination_identity is not None
      and destination_identity[0] == "absolute"
      and raw is None
      and not checkout_local_http):
    raise GraphReferenceError(
      f"{label} absolute destination URL requires offline_https_response")
  if raw is None:
    return None
  if not isinstance(raw, dict):
    raise GraphReferenceError(f"{label}.offline_https_response must be an object")
  expected_keys = {"url", "fixture", "content_type", "sha256"}
  if set(raw) != expected_keys:
    raise GraphReferenceError(
      f"{label}.offline_https_response must contain exactly "
      + ", ".join(sorted(expected_keys)))

  url = _required_string(raw, "url", f"{label}.offline_https_response")
  identity = normalized_url_identity(url)
  if identity[0] != "absolute" or identity[1] != "https":
    raise GraphReferenceError(
      f"{label}.offline_https_response.url must be an absolute HTTPS URL")
  if destination_url is None or not url_matches_expected(url, destination_url):
    raise GraphReferenceError(
      f"{label}.offline_https_response.url must equal destination.url")
  trigger_href = trigger.get("href")
  if not isinstance(trigger_href, str) or not url_matches_expected(trigger_href, url):
    raise GraphReferenceError(
      f"{label}.offline_https_response.url must equal trigger.href")

  fixture_value = _required_string(raw, "fixture", f"{label}.offline_https_response")
  fixture_relative = _safe_relative_path(
    fixture_value, f"{label}.offline_https_response.fixture")
  fixture_path = (recipe_path.parent / fixture_relative).resolve()
  try:
    fixture_path.relative_to(recipe_path.parent)
  except ValueError as exc:
    raise GraphReferenceError(
      f"{label}.offline_https_response.fixture escapes the recipe directory") from exc
  if not fixture_path.is_file():
    raise GraphReferenceError(
      f"{label}.offline_https_response.fixture does not exist: {fixture_path}")
  try:
    body = fixture_path.read_text(encoding="utf-8")
  except (OSError, UnicodeDecodeError) as exc:
    raise GraphReferenceError(
      f"{label}.offline_https_response.fixture is not valid UTF-8: {exc}") from exc
  content_type = _required_string(
    raw, "content_type", f"{label}.offline_https_response")
  if content_type != "text/html":
    raise GraphReferenceError(
      f"{label}.offline_https_response.content_type must be 'text/html'")
  declared_hash = _required_string(raw, "sha256", f"{label}.offline_https_response").casefold()
  if len(declared_hash) != 64 or any(character not in "0123456789abcdef" for character in declared_hash):
    raise GraphReferenceError(
      f"{label}.offline_https_response.sha256 must be a lowercase SHA-256 digest")
  observed_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()
  if observed_hash != declared_hash:
    raise GraphReferenceError(
      f"{label}.offline_https_response fixture hash {observed_hash} != {declared_hash}")
  hostname = identity[2]
  authority_host = f"[{hostname}]" if ":" in hostname else hostname
  default_port = 443
  authority = (
    authority_host if identity[3] == default_port
    else f"{authority_host}:{identity[3]}")
  return {
    "url": url,
    "route_pattern": f"https://{authority}/**",
    "fixture": fixture_relative.as_posix(),
    "fixture_path": fixture_path,
    "content_type": content_type,
    "sha256": declared_hash,
    "body": body,
  }


def load_graph_reference_recipes(
  path: Path, *, resolution_root: Path | None = None,
) -> dict[str, dict[str, Any]]:
  """Load and structurally validate source-controlled clean-reference recipes."""
  try:
    recipe_path = path.resolve(strict=True)
    data = _read_json(recipe_path)
  except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise GraphReferenceError(f"invalid graph-reference recipe file {path}: {exc}") from exc
  default_recipe_root = (
    resolution_root.resolve(strict=True) if resolution_root is not None
    else recipe_path.parent)
  booking_recipe_roots = data.get("booking_recipe_roots", {}) if isinstance(data, dict) else {}
  if not isinstance(booking_recipe_roots, dict):
    raise GraphReferenceError("booking_recipe_roots must be an object")
  items = data.get("recipes") if isinstance(data, dict) else None
  if not isinstance(items, list) or not items:
    raise GraphReferenceError("graph-reference recipe file must contain a nonempty recipes array")
  recipes: dict[str, dict[str, Any]] = {}
  case_sides: set[tuple[str, str]] = set()
  output_subdirs: set[Path] = set()
  used_booking_roots: set[str] = set()
  for index, item in enumerate(items):
    label = f"recipe {index}"
    if not isinstance(item, dict):
      raise GraphReferenceError(f"{label} must be an object")
    reference_id = _required_string(item, "reference_id", label)
    if reference_id in recipes:
      raise GraphReferenceError(f"duplicate graph-reference recipe id: {reference_id}")
    application = _required_string(item, "application", label)
    clean_profile = _required_string(item, "clean_profile", label)
    if SUPPORTED_CLEAN_PROFILES.get(application) != clean_profile:
      raise GraphReferenceError(
        f"{label} must use clean profile {SUPPORTED_CLEAN_PROFILES.get(application)!r}")
    initial_state = item.get("initial_state")
    if initial_state is not None:
      if not isinstance(initial_state, dict):
        raise GraphReferenceError(f"{label}.initial_state must be an object")
      if application in {"checkout-flow", "booking-scheduler"}:
        raise GraphReferenceError(
          f"{label}.initial_state is not permitted for {application} "
          "clean-reference capture")
    case_id = _required_string(item, "case_id", label)
    side = _required_string(item, "contract_invariant", label)
    if side not in {"clean", "seeded"}:
      raise GraphReferenceError(f"{label}.contract_invariant must be clean or seeded")
    case_side = (case_id, side)
    if case_side in case_sides:
      raise GraphReferenceError(
        f"duplicate graph-reference recipe case side: {case_id} {side}")
    case_sides.add(case_side)
    if not isinstance(item.get("requires_contract_declaration", True), bool):
      raise GraphReferenceError(
        f"{label}.requires_contract_declaration must be boolean")
    recipe_root = default_recipe_root
    package = _booking_reference_package(reference_id) if booking_recipe_roots else None
    if package is not None and package["package_id"] in booking_recipe_roots:
      package_id = package["package_id"]
      relative_root = booking_recipe_roots[package_id]
      if not isinstance(relative_root, str) or not relative_root.strip():
        raise GraphReferenceError(f"{label} Booking recipe root must be a relative path")
      if relative_root != ".":
        _safe_relative_path(relative_root, f"{label} Booking recipe root")
      recipe_root = (REPOSITORY_ROOT / relative_root).resolve()
      if not recipe_root.is_relative_to(REPOSITORY_ROOT.resolve()) or not recipe_root.is_dir():
        raise GraphReferenceError(f"{label} Booking recipe root is not a repository directory")
      used_booking_roots.add(package_id)
    contract_value = _required_string(item, "contract", label)
    contract_path = (recipe_root / contract_value).resolve()
    if not contract_path.is_file():
      raise GraphReferenceError(f"{label} contract does not exist: {contract_path}")
    output_subdir = _safe_relative_path(
      _required_string(item, "output_subdir", label), f"{label}.output_subdir")
    if output_subdir in output_subdirs:
      raise GraphReferenceError(
        f"duplicate graph-reference output directory: {output_subdir}")
    output_subdirs.add(output_subdir)
    source = _required_object(item, "source", label)
    destination = _required_object(item, "destination", label)
    trigger = _required_object(item, "trigger", label)
    for key in ("runner_state", "focused_state", "route", "h1"):
      _required_string(source, key, f"{label}.source")
    _canonical_state(source, "canonical_state", f"{label}.source")
    if application == "checkout-flow":
      from scripts.benchmarks.checkout.runner import CHECKOUT_REFERENCE_SOURCE_ACTIONS
      if source["runner_state"] not in CHECKOUT_REFERENCE_SOURCE_ACTIONS:
        raise GraphReferenceError(
          f"{label}.source.runner_state is not a supported Checkout "
          "clean-reference source state")
    elif application == "booking-scheduler":
      from scripts.benchmarks.booking.runner import SUPPORTED_FUNCTIONAL_STATES
      if source["runner_state"] not in SUPPORTED_FUNCTIONAL_STATES:
        raise GraphReferenceError(
          f"{label}.source.runner_state is not a supported Booking "
          "clean-reference source state")
    for key in ("focused_state", "route", "h1"):
      _required_string(destination, key, f"{label}.destination")
    _canonical_state(destination, "canonical_state", f"{label}.destination")
    if destination.get("url") is not None:
      _required_string(destination, "url", f"{label}.destination")
    for key in ("text", "action_text"):
      _required_string(trigger, key, f"{label}.trigger")
    _action_selector(trigger)
    try:
      offline_response = _offline_https_response(
        item, recipe_root / recipe_path.name, destination, trigger, label, application)
    except ValueError as exc:
      raise GraphReferenceError(f"{label} has invalid URL identity: {exc}") from exc
    reference_invariant = _required_object(item, "reference_invariant", label)
    if not isinstance(reference_invariant.get("dom_facts"), list) or not reference_invariant["dom_facts"]:
      raise GraphReferenceError(f"{label}.reference_invariant.dom_facts must be nonempty")
    if not isinstance(reference_invariant.get("ax_fragments"), list) or not reference_invariant["ax_fragments"]:
      raise GraphReferenceError(f"{label}.reference_invariant.ax_fragments must be nonempty")
    source_invariant = _required_object(item, "source_invariant", label)
    if not isinstance(source_invariant.get("dom_facts"), list) or not source_invariant["dom_facts"]:
      raise GraphReferenceError(f"{label}.source_invariant.dom_facts must be nonempty")
    if not isinstance(source_invariant.get("ax_fragments"), list) or not source_invariant["ax_fragments"]:
      raise GraphReferenceError(f"{label}.source_invariant.ax_fragments must be nonempty")
    binding = _required_object(item, "contract_binding", label)
    if not isinstance(binding.get("dom_fact_paths"), list) or not binding["dom_fact_paths"]:
      raise GraphReferenceError(f"{label}.contract_binding.dom_fact_paths must be nonempty")
    if not isinstance(binding.get("ax_fragments"), list) or not binding["ax_fragments"]:
      raise GraphReferenceError(f"{label}.contract_binding.ax_fragments must be nonempty")
    recipe = dict(item)
    recipe["_contract_path"] = contract_path
    if offline_response is not None:
      recipe["_offline_https_response"] = offline_response
    recipes[reference_id] = recipe
  if used_booking_roots != set(booking_recipe_roots):
    raise GraphReferenceError("booking_recipe_roots must identify selected sealed Booking packages")
  return recipes


def _booking_package_run_relative(package: dict[str, Any], output_subdir: str) -> Path:
  relative = _safe_relative_path(output_subdir, "output_subdir")
  if package.get("format") == "historical-v2":
    return Path("payload", "references") / relative
  return relative


def _reference_run_path(root: Path, recipe: dict[str, Any], *, booking_bundle: bool = False) -> Path:
  root = root.resolve()
  relative = _safe_relative_path(recipe["output_subdir"], "output_subdir")
  run_path = root / relative
  package = _booking_reference_package(recipe["reference_id"]) if booking_bundle else None
  if package is not None and (root / package["package_id"]).is_dir():
    if run_path.exists():
      raise GraphReferenceError("ambiguous Booking reference locations")
    run_path = root / package["package_id"] / _booking_package_run_relative(
      package, recipe["output_subdir"])
  run = run_path.resolve()
  try:
    run.relative_to(root)
  except ValueError as exc:
    raise GraphReferenceError(f"reference output escapes configured root: {run}") from exc
  return run


def _combined_status(*statuses: str) -> str:
  if Status.FAIL.value in statuses:
    return Status.FAIL.value
  if Status.INSUFFICIENT_EVIDENCE.value in statuses:
    return Status.INSUFFICIENT_EVIDENCE.value
  return Status.PASS.value


def _is_lower_hex(value: Any, length: int) -> bool:
  return (
    isinstance(value, str)
    and len(value) == length
    and all(character in "0123456789abcdef" for character in value)
  )


def _checkout_reference_provenance_errors(
  captured: Any,
  recipe: dict[str, Any],
) -> list[str]:
  from scripts.benchmarks.checkout.runner import (
    CHECKOUT_RUNNER_REPOSITORY_PATH,
    CHECKOUT_REFERENCE_SOURCE_ACTIONS,
    CONTROLLED_SUPPORT_ORIGIN,
    TARGETED_CLEAN_FROZEN_SOURCE,
    checkout_reference_requires_controlled_support,
  )

  if not isinstance(captured, dict):
    return ["provenance checkout_reference_acquisition is missing or invalid"]
  expected_fields = {
    "application_profile", "contract_invariant", "source_runner_state",
    "executed_actions", "reached_route", "controlled_support_origin",
    "source_and_tooling", "verified_preview_origin", "actual_source_url",
    "actual_destination_url", "destination_origin_role",
  }
  errors = []
  if set(captured) != expected_fields:
    errors.append(
      "provenance checkout_reference_acquisition fields are incomplete or unexpected")
  expected_values = {
    "application_profile": CHECKOUT_CLEAN_PROFILE,
    "contract_invariant": recipe["contract_invariant"],
    "source_runner_state": recipe["source"]["runner_state"],
    "executed_actions": list(CHECKOUT_REFERENCE_SOURCE_ACTIONS[
      recipe["source"]["runner_state"]]),
    "reached_route": recipe["source"]["route"],
    "controlled_support_origin": (
      CONTROLLED_SUPPORT_ORIGIN
      if checkout_reference_requires_controlled_support(recipe)
      else None
    ),
  }
  for key, value in expected_values.items():
    if captured.get(key) != value:
      errors.append(
        f"provenance checkout_reference_acquisition {key} "
        f"{captured.get(key)!r} != {value!r}")

  preview_origin = captured.get("verified_preview_origin")
  actual_source_url = captured.get("actual_source_url")
  actual_destination_url = captured.get("actual_destination_url")
  requires_support = checkout_reference_requires_controlled_support(recipe)
  expected_role = "controlled_support" if requires_support else "checkout_preview"
  if captured.get("destination_origin_role") != expected_role:
    errors.append(
      "provenance checkout_reference_acquisition destination_origin_role "
      f"{captured.get('destination_origin_role')!r} != {expected_role!r}")
  try:
    if not _checkout_preview_url_matches(
      actual_source_url,
      recipe["source"].get("url", recipe["source"]["route"]),
      verified_preview_origin=preview_origin,
    ):
      errors.append("provenance Checkout source URL is outside the verified preview origin")
  except (TypeError, ValueError) as exc:
    errors.append(f"provenance Checkout source URL identity is invalid: {exc}")
  destination_requirement = recipe["destination"].get("url")
  if destination_requirement is None:
    destination_requirement = recipe["destination"]["route"]
  try:
    destination_matches = (
      url_matches_expected(actual_destination_url, destination_requirement)
      if requires_support
      else _checkout_preview_url_matches(
        actual_destination_url,
        destination_requirement,
        verified_preview_origin=preview_origin,
      )
    )
  except (TypeError, ValueError) as exc:
    errors.append(f"provenance Checkout destination URL identity is invalid: {exc}")
  else:
    if not destination_matches:
      errors.append(
        "provenance Checkout destination URL does not satisfy its declared origin and route")

  source_and_tooling = captured.get("source_and_tooling")
  if not isinstance(source_and_tooling, dict):
    errors.append("provenance Checkout source_and_tooling is missing or invalid")
    return errors
  if source_and_tooling.get("reviewed_frozen_application_source") != (
    TARGETED_CLEAN_FROZEN_SOURCE
  ):
    errors.append("provenance Checkout frozen application identity is incorrect")
  if source_and_tooling.get("reviewed_application_content_match") is not True:
    errors.append("provenance Checkout application content was not verified")

  application_source = source_and_tooling.get("application_source")
  if not isinstance(application_source, dict):
    errors.append("provenance Checkout application_source is missing or invalid")
  else:
    expected_source = {
      "checkout_subtree": TARGETED_CLEAN_FROZEN_SOURCE["checkout_subtree"],
      "tracked_file_count": TARGETED_CLEAN_FROZEN_SOURCE["tracked_file_count"],
      "canonical_content_sha256": (
        TARGETED_CLEAN_FROZEN_SOURCE["canonical_content_sha256"]),
      "checkout_lockfile_sha256": TARGETED_CLEAN_FROZEN_SOURCE["lockfile_sha256"],
      "checkout_source_worktree_clean": True,
    }
    for key, value in expected_source.items():
      if application_source.get(key) != value:
        errors.append(
          f"provenance Checkout application_source {key} "
          f"{application_source.get(key)!r} != {value!r}")
    for key in ("repository_commit", "repository_tree", "checkout_subtree"):
      if not _is_lower_hex(application_source.get(key), 40):
        errors.append(f"provenance Checkout application_source {key} is invalid")
    if not isinstance(application_source.get("exact_frozen_repository_match"), bool):
      errors.append(
        "provenance Checkout application_source exact_frozen_repository_match is invalid")
    for key in ("repository_root", "checkout_source_root"):
      if not isinstance(application_source.get(key), str) or not application_source[key]:
        errors.append(f"provenance Checkout application_source {key} is invalid")

  tooling = source_and_tooling.get("tooling")
  if not isinstance(tooling, dict):
    errors.append("provenance Checkout tooling is missing or invalid")
  else:
    if tooling.get("runner_path") not in {
      CHECKOUT_RUNNER_REPOSITORY_PATH,
      CHECKOUT_LEGACY_WINDOWS_RUNNER_PATH,
    }:
      errors.append("provenance Checkout runner path is incorrect")
    if not _is_lower_hex(tooling.get("repository_commit"), 40):
      errors.append("provenance Checkout tooling repository_commit is invalid")
    if not _is_lower_hex(tooling.get("repository_tree"), 40):
      errors.append("provenance Checkout tooling repository_tree is invalid")
    if not _is_lower_hex(tooling.get("runner_sha256"), 64):
      errors.append("provenance Checkout runner_sha256 is invalid")
    if not isinstance(tooling.get("repository_root"), str) or not tooling["repository_root"]:
      errors.append("provenance Checkout tooling repository_root is invalid")
  return errors


def _booking_reference_package(reference_id: str) -> dict[str, Any] | None:
  packages = (
    BOOKING_BATCH_C_REFERENCE_PACKAGE,
    BOOKING_BATCH_C_HISTORICAL_REFERENCE_PACKAGE_V2,
    BOOKING_BS_SEM_115_CURRENT_REFERENCE_PACKAGE,
  )
  matches = [
    package for package in packages
    if reference_id in package["reference_ids"]
  ]
  return matches[0] if len(matches) == 1 else None


def _public_recipe(recipe: dict[str, Any]) -> dict[str, Any]:
  return {key: value for key, value in recipe.items() if not key.startswith("_")}


def _booking_reference_package_errors(
  run: Path,
  recipe: dict[str, Any],
  package: dict[str, Any],
) -> tuple[list[str], dict[str, Any], dict[str, Any]]:
  """Verify one explicitly trusted Booking Batch C package."""
  errors: list[str] = []
  records: dict[str, Any] = {}
  context: dict[str, Any] = {}
  current_source = package.get("format") == "current-source-v1"
  try:
    resolved_run = run.resolve(strict=True)
    package_root = resolved_run.parents[1 if current_source else 2]
    relative_run = resolved_run.relative_to(package_root).as_posix()
  except (FileNotFoundError, IndexError, ValueError) as exc:
    return ([f"Booking reference package layout is invalid: {exc}"], records, context)

  if current_source:
    binding = package["references"].get(recipe["reference_id"])
    if binding is None:
      return (["Booking reference id is not part of the reviewed package"], records, context)
    expected_run = binding["run_path"]
  else:
    expected_run = f"payload/references/{recipe['reference_id']}"
  if package_root.name != package["package_id"]:
    errors.append(
      f"Booking reference package {package_root.name!r} != {package['package_id']!r}")
  if relative_run != expected_run:
    errors.append(f"Booking reference run {relative_run!r} != {expected_run!r}")
  if recipe["reference_id"] not in package["reference_ids"]:
    errors.append("Booking reference id is not part of the reviewed package")

  manifest_path = package_root / "package-manifest.json"
  tree_path = package_root / "package-tree.txt"
  missing = [str(path) for path in (manifest_path, tree_path) if not path.is_file()]
  if missing:
    errors.append("Booking reference package lacks its manifest or tree")
    return errors, records, context

  manifest_bytes = manifest_path.read_bytes() if current_source else None
  tree_bytes = tree_path.read_bytes() if current_source else None
  manifest_sha256 = (
    hashlib.sha256(manifest_bytes).hexdigest() if manifest_bytes is not None
    else _sha256_file(manifest_path))
  tree_file_sha256 = (
    hashlib.sha256(tree_bytes).hexdigest() if tree_bytes is not None
    else _sha256_file(tree_path))
  context.update({
    "package_root": str(package_root),
    "package_id": package_root.name,
    "manifest_sha256": manifest_sha256,
    "package_tree_sha256": tree_file_sha256,
  })
  if manifest_sha256 != package["manifest_sha256"]:
    errors.append("Booking reference package manifest identity is incorrect")
  if tree_file_sha256 != package["package_tree_sha256"]:
    errors.append("Booking reference package tree identity is incorrect")
  if current_source and errors:
    return errors, records, context

  try:
    manifest = json.loads(manifest_bytes) if manifest_bytes is not None else _read_json(manifest_path)
  except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
    errors.append(f"Booking reference package manifest is invalid: {exc}")
    return errors, records, context
  expected_manifest = package.get("manifest_fields") or {
    "package_id": package["package_id"],
    "repository_commit": package["repository_commit"],
    "repository_tree": package["repository_tree"],
    "reference_count": len(package["reference_ids"]),
    "file_count": package["file_count"],
    "package_tree_sha256": package["package_tree_sha256"],
  }
  for key, expected in expected_manifest.items():
    if manifest.get(key) != expected:
      errors.append(
        f"Booking reference package manifest {key} "
        f"{manifest.get(key)!r} != {expected!r}")

  entries = manifest.get("files")
  if not isinstance(entries, list) or len(entries) != package["file_count"]:
    errors.append("Booking reference package manifest has the wrong file count")
    entries = []
  declared_paths: set[str] = set()
  canonical_lines: list[str] = []
  entry_hashes: dict[str, str] = {}
  verified: dict[Path, bytes] = {}
  for index, entry in enumerate(entries):
    if not isinstance(entry, dict) or set(entry) != {"path", "sha256", "size"}:
      errors.append(f"Booking reference package manifest entry {index} is invalid")
      continue
    path_value = entry.get("path")
    digest = entry.get("sha256")
    size = entry.get("size")
    try:
      relative = _safe_relative_path(path_value, f"package manifest entry {index}")
    except (GraphReferenceError, TypeError) as exc:
      errors.append(f"Booking reference package path is invalid: {exc}")
      continue
    relative_posix = relative.as_posix()
    if relative_posix in declared_paths:
      errors.append(f"Booking reference package repeats {relative_posix}")
      continue
    declared_paths.add(relative_posix)
    if not _is_lower_hex(digest, 64) or not isinstance(size, int) or size < 0:
      errors.append(f"Booking reference package metadata for {relative_posix} is invalid")
      continue
    canonical_lines.append(f"{relative_posix}\t{digest}\t{size}")
    entry_hashes[relative_posix] = digest
    unresolved_path = package_root / relative
    if unresolved_path.is_symlink():
      errors.append(f"Booking reference package file is a symlink: {relative_posix}")
      continue
    file_path = unresolved_path.resolve()
    try:
      file_path.relative_to(package_root)
    except ValueError:
      errors.append(f"Booking reference package path escapes its root: {relative_posix}")
      continue
    if not file_path.is_file():
      errors.append(f"Booking reference package file is missing: {relative_posix}")
      continue
    if current_source:
      data = file_path.read_bytes()
      actual_size, actual_digest = len(data), hashlib.sha256(data).hexdigest()
    else:
      actual_size, actual_digest = file_path.stat().st_size, _sha256_file(file_path)
    if actual_size != size or actual_digest != digest:
      errors.append(f"Booking reference package file identity differs: {relative_posix}")
    elif current_source:
      verified[unresolved_path] = data

  canonical_tree = ("\n".join(canonical_lines) + "\n").encode("utf-8")
  if (tree_bytes if tree_bytes is not None else tree_path.read_bytes()) != canonical_tree:
    errors.append("Booking reference package tree is not the canonical manifest inventory")
  if hashlib.sha256(canonical_tree).hexdigest() != package["package_tree_sha256"]:
    errors.append("Booking reference package canonical tree digest is incorrect")

  physical_paths = {
    path.relative_to(package_root).as_posix()
    for path in package_root.rglob("*") if path.is_file()
  }
  expected_paths = declared_paths | {"package-manifest.json", "package-tree.txt"}
  if physical_paths != expected_paths:
    errors.append("Booking reference package contains missing or unexpected files")
  for relative_posix, expected_digest in package["required_files"].items():
    if entry_hashes.get(relative_posix) != expected_digest:
      errors.append(
        f"Booking reference package required identity differs: {relative_posix}")

  if current_source:
    if not errors:
      errors.extend(_booking_current_source_package_errors(package_root, recipe, package, verified))
    if not errors:
      context["current_source"] = package["source"]
      records["verified_artifacts"] = verified
    return errors, records, context

  source_provenance_path = package_root / "payload" / "source-provenance.json"
  try:
    source_provenance = _read_json(source_provenance_path)
  except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
    errors.append(f"Booking reference source provenance is invalid: {exc}")
    source_provenance = None
  records["source_provenance"] = source_provenance

  if package.get("format") == "historical-v2":
    if manifest.get("reference_ids") != list(package["reference_ids"]):
      errors.append("Booking v2 package reference identities are incorrect")
    expected_driver = {
      "path": package["driver"]["package_path"],
      "sha256": package["driver"]["sha256"],
    }
    if manifest.get("acquisition_driver") != expected_driver:
      errors.append("Booking v2 package driver declaration is incorrect")
    expected_tooling = {
      "path": package["tooling"]["provenance_path"],
      "sha256": package["required_files"][package["tooling"]["provenance_path"]],
    }
    if manifest.get("tooling_provenance") != expected_tooling:
      errors.append("Booking v2 package tooling declaration is incorrect")
    if source_provenance != package["source_provenance"]:
      errors.append("Booking v2 historical application provenance is incorrect")

    tooling_path = package_root / package["tooling"]["provenance_path"]
    try:
      tooling_provenance = _read_json(tooling_path)
    except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
      errors.append(f"Booking v2 tooling provenance is invalid: {exc}")
      tooling_provenance = None
    records["tooling_provenance"] = tooling_provenance
    if isinstance(tooling_provenance, dict):
      repository_tooling = tooling_provenance.get("repository_tooling")
      if not isinstance(repository_tooling, dict):
        errors.append("Booking v2 repository tooling provenance is invalid")
      else:
        for key in ("repository_commit", "repository_tree"):
          if repository_tooling.get(key) != package["tooling"][key]:
            errors.append(f"Booking v2 tooling {key} is incorrect")
        files = repository_tooling.get("files")
        driver_entries = [
          item for item in files or []
          if isinstance(item, dict)
          and item.get("path") == package["driver"]["repository_path"]
        ]
        if len(driver_entries) != 1:
          errors.append("Booking v2 tooling does not bind exactly one acquisition driver")
        elif driver_entries[0].get("sha256") != package["driver"]["sha256"]:
          errors.append("Booking v2 tooling acquisition driver identity is incorrect")
        if manifest.get("repository_tooling_files") != files:
          errors.append("Booking v2 manifest tooling inventory differs from provenance")
      if tooling_provenance.get("historical_application") != source_provenance:
        errors.append("Booking v2 tooling historical application differs from source record")

    recipes_path = package_root / "payload" / "acquisition-recipes.json"
    try:
      package_recipes = _read_json(recipes_path).get("recipes")
    except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
      errors.append(f"Booking v2 acquisition recipes are invalid: {exc}")
      package_recipes = None
    matching_recipes = [
      item for item in package_recipes or []
      if isinstance(item, dict)
      and item.get("reference_id") == recipe["reference_id"]
    ]
    if len(matching_recipes) != 1:
      errors.append("Booking v2 package does not contain exactly one matching recipe")
    elif matching_recipes[0] != _public_recipe(recipe):
      errors.append("Booking v2 runtime recipe differs from the reviewed package recipe")

  return errors, records, context


def _read_pinned_booking_file(root: Path, relative: str, expected_digest: str) -> bytes:
  path = root / relative
  if not path.resolve(strict=True).is_relative_to(root) or path.resolve() != path:
    raise GraphReferenceError(f"Booking provenance path is redirected: {relative}")
  data = path.read_bytes()
  if hashlib.sha256(data).hexdigest() != expected_digest:
    raise GraphReferenceError(f"Booking provenance digest differs: {relative}")
  return data


def _booking_current_source_package_errors(
  root: Path, recipe: dict[str, Any], package: dict[str, Any], verified: dict[Path, bytes],
) -> list[str]:
  """Bind the reviewed clean-reference recipe to the separately sealed build."""
  pins = package["source"]
  benchmark_root = root.parent / package["benchmark_package_id"]
  source_path = "provenance/source-identity.json"
  effects_path = "provenance/effects.js"
  try:
    sealed_recipes = json.loads(verified[root / "acquisition-recipes.json"])["recipes"]
    provenance = json.loads(verified[root / "provenance/source-and-tooling.json"])
    benchmark = json.loads(_read_pinned_booking_file(
      benchmark_root, "acquisition-manifest.json", pins["stage_a_acquisition_manifest_sha256"]))
    source = json.loads(_read_pinned_booking_file(
      benchmark_root, source_path, pins["stage_a_source_identity_sha256"]))
    _read_pinned_booking_file(benchmark_root, effects_path, pins["effects_sha256"])
    for path, digest in pins["build_output_sha256"].items():
      _read_pinned_booking_file(benchmark_root, f"build/{path}", digest)
  except (OSError, ValueError, UnicodeDecodeError, KeyError, TypeError) as exc:
    return [f"Booking current-source package provenance is invalid: {exc}"]

  errors = []
  matching = [item for item in sealed_recipes if item["reference_id"] == recipe["reference_id"]]
  if matching != [_public_recipe(recipe)]:
    errors.append("Booking current-source runtime recipe differs from the reviewed package recipe")
  expected_provenance = {
    "schema_version": "booking-current-source-reference-provenance-v1",
    "revision": package["revision"],
    "stage_a_manifest_sha256": pins["stage_a_acquisition_manifest_sha256"],
    "stage_a_source_identity_sha256": pins["stage_a_source_identity_sha256"],
    "exact_working_app_source": pins["application_source_revision"],
    "build_output_sha256": pins["build_output_sha256"],
    "effects_sha256": pins["effects_sha256"],
    "profile_effects": {"seed_ids": [], "effects": {}},
    "build_reused_without_rebuild": True,
  }
  for key, expected in expected_provenance.items():
    if provenance.get(key) != expected:
      errors.append(f"Booking current-source reference provenance {key} differs")
  if (benchmark.get("revision") != package["revision"]
      or benchmark.get("case_id") != package["case_id"]
      or benchmark.get("status") != "CAPTURED_AND_OFFLINE_VERIFIED"
      or benchmark.get("source_identity", {}).get("path") != source_path
      or benchmark.get("source_identity", {}).get("sha256") != pins["stage_a_source_identity_sha256"]):
    errors.append("Booking current-source benchmark source identity differs")
  # The pinned Stage A source record commits to every working application-file digest.
  app_files = source.get("app_working_files_sha256")
  expected_source = pins["application_source_revision"]
  if (not isinstance(app_files, dict) or len(app_files) != expected_source["file_count"]
      or app_files != provenance.get("app_working_files_sha256")
      or app_files.get(expected_source["source_root"] + "/src/benchmark/effects.js") != pins["effects_sha256"]
      or app_files.get(expected_source["source_root"] + "/package-lock.json") != pins["lockfile_sha256"]
      or source.get("application_source_revision") != expected_source
      or source.get("build_output_sha256") != pins["build_output_sha256"]):
    errors.append("Booking current-source working-file or build identity differs")
  return errors


def _booking_current_source_run_errors(
  run: Path, metadata: dict[str, Any], recipe: dict[str, Any], package: dict[str, Any],
  verified: dict[Path, bytes],
) -> list[str]:
  binding = package["references"][recipe["reference_id"]]
  errors = []
  for key, expected in (("case_id", package["case_id"]),
                        ("contract_invariant", binding["contract_invariant"]),
                        ("output_subdir", binding["run_path"])):
    if recipe.get(key) != expected:
      errors.append(f"Booking current-source reference {key} differs")
  expected_states = []
  for role, parent in (("source", None), ("destination", binding["source"]["state_id"])):
    state = binding[role]
    if (recipe[role].get("route") != state["route"]
        or recipe[role].get("canonical_state") != state["canonical_state"]):
      errors.append(f"Booking current-source reference {role} identity differs")
    expected_states.append({
      "state_id": state["state_id"],
      "benchmark_state_id": state["canonical_state"],
      "focused_state_name": recipe[role]["focused_state"],
      "route": state["route"],
      "parent_state_id": parent,
    })
  if metadata.get("run_id") != recipe["reference_id"] or metadata.get("states") != expected_states:
    errors.append("Booking current-source run metadata does not identify the reviewed states")
  try:
    transitions = json.loads(verified[run / "transitions.json"])
    graph = json.loads(verified[run / "graph.json"])
  except (KeyError, ValueError, TypeError) as exc:
    return [*errors, f"Booking current-source transition evidence is invalid: {exc}"]
  edge = transitions[0] if isinstance(transitions, list) and len(transitions) == 1 else {}
  trigger = binding["reference_trigger"]
  if (recipe["trigger"].get("data_testid") != trigger["data_testid"]
      or not isinstance(edge, dict)
      or edge.get("from") != binding["source"]["state_id"]
      or edge.get("to") != binding["destination"]["state_id"]
      or edge.get("action", {}).get("primary_trigger") != trigger
      or graph.get("edges") != transitions):
    errors.append("Booking current-source acquisition action or graph edge differs")
  return errors


def _booking_v2_reference_acquisition_errors(
  captured: Any,
  metadata: dict[str, Any],
  recipe: dict[str, Any],
  records: dict[str, Any],
  package: dict[str, Any],
) -> list[str]:
  if not isinstance(captured, dict):
    return ["provenance booking_reference_acquisition is missing or invalid"]
  expected_fields = {
    "schema_version", "application_profile", "source_runner_state",
    "independent_workflow",
    "reached_source_route", "observed_destination_route", "verified_preview_origin",
    "actual_source_url", "actual_destination_url", "separate_from_case_validation_runs",
    "case_artifacts_copied", "source_and_tooling",
  }
  errors: list[str] = []
  if set(captured) != expected_fields:
    errors.append(
      "provenance booking_reference_acquisition fields are incomplete or unexpected")
  expected_values = {
    "schema_version": "booking-historical-reference-acquisition-v2",
    "application_profile": BOOKING_CLEAN_PROFILE,
    "source_runner_state": recipe["source"]["runner_state"],
    "independent_workflow": recipe.get("independent_workflow"),
    "reached_source_route": recipe["source"]["route"],
    "observed_destination_route": recipe["destination"]["route"],
    "separate_from_case_validation_runs": True,
    "case_artifacts_copied": False,
  }
  for key, expected in expected_values.items():
    if captured.get(key) != expected:
      errors.append(
        f"provenance booking_reference_acquisition {key} "
        f"{captured.get(key)!r} != {expected!r}")

  preview_origin = captured.get("verified_preview_origin")
  for key, expected in (
    ("actual_source_url", recipe["source"]["route"]),
    ("actual_destination_url", recipe["destination"]["route"]),
  ):
    try:
      matches = _checkout_preview_url_matches(
        captured.get(key), expected, verified_preview_origin=preview_origin)
    except (TypeError, ValueError) as exc:
      errors.append(f"provenance Booking {key} identity is invalid: {exc}")
    else:
      if not matches:
        errors.append(f"provenance Booking {key} is outside the verified preview origin")

  source_and_tooling = captured.get("source_and_tooling")
  if source_and_tooling != records.get("tooling_provenance"):
    errors.append("provenance Booking v2 source and tooling differs from the package record")
  if isinstance(source_and_tooling, dict):
    if source_and_tooling.get("historical_application") != records.get(
      "source_provenance"):
      errors.append("provenance Booking v2 historical application differs from the package record")
    repository_tooling = source_and_tooling.get("repository_tooling")
    if not isinstance(repository_tooling, dict):
      errors.append("provenance Booking v2 repository tooling is missing or invalid")
    else:
      for key in ("repository_commit", "repository_tree"):
        if repository_tooling.get(key) != package["tooling"][key]:
          errors.append(f"provenance Booking v2 tooling {key} is incorrect")
  else:
    errors.append("provenance Booking v2 source and tooling is missing or invalid")

  expected_states = (
    ("state_0000", recipe["source"]["focused_state"],
     recipe["source"]["route"], recipe["source"]["canonical_state"], None),
    ("state_0001", recipe["destination"]["focused_state"],
     recipe["destination"]["route"], recipe["destination"]["canonical_state"],
     "state_0000"),
  )
  expected_metadata = {
    "schema_version": "1",
    "run_id": recipe["reference_id"],
    "generator": "focused_scripted_state_normalizer",
    "acquisition_method": "focused_scripted",
    "source_script": package["driver"]["package_path"],
    "source_assertion_run_dir": None,
    "ordinary_crawler_policy_changed": False,
    "semantic_judgments_included": False,
  }
  for key, expected in expected_metadata.items():
    if metadata.get(key) != expected:
      errors.append(f"Booking v2 run metadata {key} does not identify the reviewed acquisition")
  states = metadata.get("states")
  if not isinstance(states, list) or len(states) != 2:
    errors.append("Booking v2 run metadata must identify exactly two states")
  else:
    for actual, expected in zip(states, expected_states):
      state_id, focused_state, route, canonical_state, parent = expected
      if not isinstance(actual, dict):
        errors.append("Booking v2 run metadata state is invalid")
        continue
      expected_state = {
        "state_id": state_id,
        "focused_state_name": focused_state,
        "route": route,
        "parent_state_id": parent,
      }
      for key, value in expected_state.items():
        if actual.get(key) != value:
          errors.append(f"Booking v2 run metadata {key} does not identify the recipe")
      if "benchmark_state_id" not in actual:
        errors.append("Booking v2 run metadata canonical state is missing")
        continue
      actual_canonical = actual["benchmark_state_id"]
      canonical_matches = (
        actual_canonical == ""
        if canonical_state is None else actual_canonical == canonical_state)
      if not canonical_matches:
        errors.append("Booking v2 run metadata canonical state does not identify the recipe")
  return errors


def _booking_reference_acquisition_errors(
  captured: Any,
  metadata: dict[str, Any],
  recipe: dict[str, Any],
  records: dict[str, Any],
  package: dict[str, Any],
) -> list[str]:
  if package.get("format") == "historical-v2":
    return _booking_v2_reference_acquisition_errors(
      captured, metadata, recipe, records, package)
  source_provenance = records.get("source_provenance")
  if not isinstance(captured, dict):
    return ["provenance booking_reference_acquisition is missing or invalid"]
  expected_fields = {
    "application_profile", "source_runner_state", "independent_workflow",
    "reached_source_route", "observed_destination_route", "verified_preview_origin",
    "actual_source_url", "actual_destination_url", "separate_from_case_validation_runs",
    "case_artifacts_copied", "source_and_tooling",
  }
  errors: list[str] = []
  if set(captured) != expected_fields:
    errors.append(
      "provenance booking_reference_acquisition fields are incomplete or unexpected")
  expected_values = {
    "application_profile": BOOKING_CLEAN_PROFILE,
    "source_runner_state": recipe["source"]["runner_state"],
    "independent_workflow": recipe.get("independent_workflow"),
    "reached_source_route": recipe["source"]["route"],
    "observed_destination_route": recipe["destination"]["route"],
    "separate_from_case_validation_runs": True,
    "case_artifacts_copied": False,
  }
  for key, expected in expected_values.items():
    if captured.get(key) != expected:
      errors.append(
        f"provenance booking_reference_acquisition {key} "
        f"{captured.get(key)!r} != {expected!r}")

  preview_origin = captured.get("verified_preview_origin")
  for key, expected in (
    ("actual_source_url", recipe["source"]["route"]),
    ("actual_destination_url", recipe["destination"]["route"]),
  ):
    try:
      matches = _checkout_preview_url_matches(
        captured.get(key), expected, verified_preview_origin=preview_origin)
    except (TypeError, ValueError) as exc:
      errors.append(f"provenance Booking {key} identity is invalid: {exc}")
    else:
      if not matches:
        errors.append(f"provenance Booking {key} is outside the verified preview origin")

  source_and_tooling = captured.get("source_and_tooling")
  if not isinstance(source_and_tooling, dict) or set(source_and_tooling) != {
    "application_source", "runner_path", "runner_sha256", "spa_process_path",
    "spa_process_sha256", "focused_capture_path", "focused_capture_sha256",
  }:
    errors.append("provenance Booking source_and_tooling is missing or invalid")
  else:
    application_source = source_and_tooling.get("application_source")
    if application_source != source_provenance:
      errors.append("provenance Booking application source differs from the package record")
    tooling = package["tooling"]
    for key, expected in tooling.items():
      if source_and_tooling.get(key) != expected:
        errors.append(
          f"provenance Booking {key} {source_and_tooling.get(key)!r} != {expected!r}")
    if isinstance(application_source, dict):
      try:
        current = _application_source_revision("booking-scheduler")
      except GraphReferenceError as exc:
        errors.append(f"current Booking application source is unavailable: {exc}")
      else:
        source_compatibility = {
          "application_source_root": current["source_root"],
          "tracked_file_count": current["file_count"],
          "canonical_content_sha256": current["sha256"],
        }
        for key, expected in source_compatibility.items():
          if application_source.get(key) != expected:
            errors.append(
              f"provenance Booking application source {key} "
              f"{application_source.get(key)!r} != {expected!r}")
    for path_key, digest_key in (
      ("runner_path", "runner_sha256"),
      ("spa_process_path", "spa_process_sha256"),
    ):
      relative_path = Path(tooling[path_key])
      current_path = REPOSITORY_ROOT / relative_path
      if (not current_path.is_file()
          or _sha256_file(current_path) != tooling[digest_key]):
        errors.append(f"current Booking {path_key} content differs from acquisition tooling")

  expected_states = (
    ("state_0000", recipe["source"]["focused_state"],
     recipe["source"]["route"], recipe["source"]["canonical_state"], None),
    ("state_0001", recipe["destination"]["focused_state"],
     recipe["destination"]["route"], recipe["destination"]["canonical_state"],
     "state_0000"),
  )
  states = metadata.get("states")
  expected_metadata = {
    "schema_version": "1",
    "run_id": recipe["reference_id"],
    "generator": "focused_scripted_state_normalizer",
    "acquisition_method": "focused_scripted",
    "source_assertion_run_dir": None,
    "ordinary_crawler_policy_changed": False,
    "semantic_judgments_included": False,
  }
  for key, expected in expected_metadata.items():
    if metadata.get(key) != expected:
      errors.append(f"Booking run metadata {key} does not identify the reviewed acquisition")
  if not isinstance(states, list) or len(states) != 2:
    errors.append("Booking run metadata must identify exactly two states")
  else:
    for actual, expected in zip(states, expected_states):
      state_id, focused_state, route, canonical_state, parent = expected
      if not isinstance(actual, dict):
        errors.append("Booking run metadata state is invalid")
        continue
      expected_state = {
        "state_id": state_id,
        "focused_state_name": focused_state,
        "route": route,
        "parent_state_id": parent,
      }
      for key, value in expected_state.items():
        if actual.get(key) != value:
          errors.append(f"Booking run metadata {key} does not identify the recipe")
      actual_canonical = actual.get("benchmark_state_id")
      canonical_matches = (
        actual_canonical in (None, "")
        if canonical_state is None else actual_canonical == canonical_state)
      if not canonical_matches:
        errors.append("Booking run metadata canonical state does not identify the recipe")
  return errors


def _validate_reference_provenance(
  run: Path, recipe: dict[str, Any], *,
  verified_artifacts_out: dict[Path, bytes] | None = None,
) -> dict[str, Any]:
  selected_booking_package = _booking_reference_package(recipe["reference_id"])
  current_source = (selected_booking_package is not None
                    and selected_booking_package.get("format") == "current-source-v1")
  booking_package: dict[str, Any] = {}
  verified: dict[Path, bytes] = {}
  if current_source:
    run = run.resolve()
    try:
      package_errors, records, booking_package = _booking_reference_package_errors(
        run, recipe, selected_booking_package)
    except (OSError, ValueError) as exc:
      return {"status": Status.INSUFFICIENT_EVIDENCE.value,
              "errors": [f"invalid clean-reference provenance: {exc}"]}
    if package_errors:
      return {"status": Status.FAIL.value, "errors": package_errors,
              "booking_package": booking_package}
    verified = records["verified_artifacts"]

  required = [
    run / "reference_capture.json",
    run / "run_metadata.json",
    run / "graph.json",
    run / "transitions.json",
  ]
  missing = [str(path) for path in required
             if not (path in verified if current_source else path.is_file())]
  if missing:
    return {"status": Status.INSUFFICIENT_EVIDENCE.value,
            "errors": ["missing required clean-reference artifacts"], "missing": missing}
  try:
    if current_source:
      capture = json.loads(verified[run / "reference_capture.json"])
      metadata = json.loads(verified[run / "run_metadata.json"])
    else:
      capture = _read_json(run / "reference_capture.json")
      metadata = _read_json(run / "run_metadata.json")
  except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
    return {"status": Status.INSUFFICIENT_EVIDENCE.value,
            "errors": [f"invalid clean-reference provenance: {exc}"]}

  required_capture = {
    "reference_id", "case_id", "application", "profile", "source",
    "destination", "trigger", "seeded_mutations_activated",
  }
  absent = sorted(required_capture - capture.keys())
  if absent:
    return {"status": Status.INSUFFICIENT_EVIDENCE.value,
            "errors": [f"clean-reference provenance lacks: {', '.join(absent)}"]}
  expected_destination = {
    "focused_state": recipe["destination"]["focused_state"],
    "route": recipe["destination"]["route"],
    "canonical_state": recipe["destination"]["canonical_state"],
  }
  if "url" in recipe["destination"]:
    expected_destination["url"] = recipe["destination"]["url"]
  expected = {
    "schema_version": (
      "clean-graph-reference-capture-v2"
      if recipe.get("initial_state") is not None
      else "clean-graph-reference-capture-v1"
    ),
    "reference_id": recipe["reference_id"],
    "case_id": recipe["case_id"],
    "application": recipe["application"],
    "profile": recipe["clean_profile"],
    "source": {
      "focused_state": recipe["source"]["focused_state"],
      "route": recipe["source"]["route"],
      "canonical_state": recipe["source"]["canonical_state"],
    },
    "destination": expected_destination,
    "trigger": recipe["trigger"],
    "seeded_mutations_activated": False,
  }
  if recipe["application"] in {"checkout-flow", "booking-scheduler"} and not current_source:
    expected["contract_invariant"] = recipe["contract_invariant"]
  expected_initialization = None
  if recipe.get("initial_state") is not None:
    expected_initialization = {
      "requested": recipe["initial_state"],
      "normalized": recipe["initial_state"],
      "sha256": _canonical_json_sha256(recipe["initial_state"]),
      "applied_route": recipe["destination"]["route"],
      "applied_canonical_state": recipe["destination"]["canonical_state"],
    }
  if recipe["destination"].get("actions"):
    expected["destination_actions"] = recipe["destination"]["actions"]
  offline_response = recipe.get("_offline_https_response")
  if offline_response is not None:
    expected["offline_https_response"] = {
      "url": offline_response["url"],
      "fixture": offline_response["fixture"],
      "content_type": offline_response["content_type"],
      "sha256": offline_response["sha256"],
      "request_count": 1,
      "unexpected_request_count": 0,
      "fulfilled_locally": True,
    }
  errors = [
    f"provenance {key} {capture.get(key)!r} != {value!r}"
    for key, value in expected.items() if capture.get(key) != value
  ]
  if expected_initialization is not None:
    captured_initialization = capture.get("clean_state_initialization")
    if not isinstance(captured_initialization, dict):
      errors.append("provenance clean_state_initialization is missing or invalid")
    else:
      expected_keys = set(expected_initialization) | {"application_source_revision"}
      if set(captured_initialization) != expected_keys:
        errors.append(
          "provenance clean_state_initialization fields are incomplete or unexpected")
      for key, value in expected_initialization.items():
        if captured_initialization.get(key) != value:
          errors.append(
            f"provenance clean_state_initialization {key} "
            f"{captured_initialization.get(key)!r} != {value!r}")
      errors.extend(_application_source_compatibility_errors(
        captured_initialization.get("application_source_revision"),
        _application_source_revision(recipe["application"]),
      ))
  if offline_response is None and "offline_https_response" in capture:
    errors.append("provenance contains an undeclared offline HTTPS response")
  if recipe["application"] == "checkout-flow":
    errors.extend(_checkout_reference_provenance_errors(
      capture.get("checkout_reference_acquisition"), recipe))
  if metadata.get("app_name") != recipe["application"]:
    errors.append(
      f"run metadata app {metadata.get('app_name')!r} != {recipe['application']!r}")
  if metadata.get("benchmark_name") != f"clean-reference-{recipe['reference_id']}":
    errors.append("run metadata benchmark name does not identify the recipe")
  source_script = metadata.get("source_script")
  booking_provenance_required = (
    selected_booking_package is not None
    or recipe["application"] == "booking-scheduler"
    or recipe["clean_profile"] == BOOKING_CLEAN_PROFILE
  )
  if booking_provenance_required:
    if selected_booking_package is None:
      errors.append("Booking reference id is not part of the reviewed package")
      try:
        candidate_root = run.resolve(strict=True).parents[2]
      except (FileNotFoundError, IndexError):
        pass
      else:
        booking_package = {
          "package_root": str(candidate_root),
          "package_id": candidate_root.name,
        }
    if recipe["application"] != "booking-scheduler":
      errors.append("Booking reference application is not booking-scheduler")
    if recipe["clean_profile"] != BOOKING_CLEAN_PROFILE:
      errors.append("Booking reference profile is not booking-clean")
    expected_source_script = "payload/acquisition_driver.py"
    if current_source:
      expected_source_script = "extension/tools/capture_graph_references.py"
    elif selected_booking_package is not None:
      expected_source_script = selected_booking_package.get("driver", {}).get(
        "package_path", expected_source_script)
    if source_script != expected_source_script:
      errors.append(
        "Booking run metadata source script is not the reviewed acquisition driver")
    if current_source:
      # This capture format omits the side; the pinned recipe and reference ID bind it.
      errors.extend(_booking_current_source_run_errors(
        run, metadata, recipe, selected_booking_package, verified))
    elif selected_booking_package is not None:
      package_errors, package_records, booking_package = (
        _booking_reference_package_errors(run, recipe, selected_booking_package))
      errors.extend(package_errors)
      errors.extend(_booking_reference_acquisition_errors(
        capture.get("booking_reference_acquisition"), metadata, recipe,
        package_records, selected_booking_package))
  elif source_script != "extension/tools/capture_graph_references.py":
    errors.append("run metadata source script is not the packaged clean-reference tool")
  if metadata.get("state_count") != 2 or metadata.get("transition_count") != 1:
    errors.append("clean-reference run must contain exactly two states and one transition")
  if current_source and not errors and verified_artifacts_out is not None:
    verified_artifacts_out.update(
      (path, data) for path, data in verified.items() if path.is_relative_to(run))
  return {
    "status": Status.FAIL.value if errors else Status.PASS.value,
    "errors": errors,
    "capture": str(run / "reference_capture.json"),
    "run_metadata": str(run / "run_metadata.json"),
    **({"booking_package": booking_package} if booking_package else {}),
  }


def validate_graph_reference(recipes: dict[str, dict[str, Any]], reference_id: str,
                             reference_root: Path, contract: IsolationContract,
                             _contract_data: dict[str, Any] | None = None,
                             *, require_contract_declaration: bool | None = None,
                             verified_artifacts_out: dict[Path, bytes] | None = None) -> dict[str, Any]:
  """Validate one regenerated clean reference against an approved invariant."""
  recipe = recipes.get(reference_id)
  if recipe is None:
    raise GraphReferenceError(f"unknown graph-reference recipe: {reference_id}")
  package = _booking_reference_package(reference_id)
  current_ids = BOOKING_BS_SEM_115_CURRENT_REFERENCE_PACKAGE["reference_ids"]
  if ((reference_id in current_ids or recipe["reference_id"] in current_ids)
      and recipe["reference_id"] != reference_id):
    raise GraphReferenceError(f"recipe identity differs from requested reference {reference_id}")
  if recipe["case_id"] != contract.case_id:
    raise GraphReferenceError(
      f"recipe {reference_id} belongs to {recipe['case_id']}, not {contract.case_id}")
  if recipe["application"] != contract.application:
    raise GraphReferenceError(
      f"recipe {reference_id} application does not match contract {contract.case_id}")
  if contract.transition is None:
    raise GraphReferenceError(f"contract {contract.case_id} has no graph transition")
  if _contract_data is None:
    _contract_data = _read_json(recipe["_contract_path"])
  if require_contract_declaration is None:
    require_contract_declaration = recipe.get("requires_contract_declaration", True)
  draft_review = (_contract_data or {}).get("draft_review", {})
  declared_reference = (
    draft_review.get("independent_clean_reference")
    if isinstance(draft_review, dict) else None
  )
  expected_declared_reference = (
    Path(".validation-artifacts") / "clean-references" / recipe["output_subdir"])
  if (require_contract_declaration
      and (not isinstance(declared_reference, str)
           or Path(declared_reference).as_posix() != expected_declared_reference.as_posix())):
    raise GraphReferenceError(
      f"contract {contract.case_id} does not declare recipe {reference_id}'s reviewed reference")
  side_name = recipe["contract_invariant"]
  approved_side = getattr(contract.transition, side_name)
  if (package is not None and package.get("format") == "current-source-v1"
      and approved_side.trigger.get("data_testid") != package["benchmark_action"]):
    raise GraphReferenceError(
      f"recipe {reference_id} does not match the reviewed benchmark action")
  approved_invariant = getattr(contract.transition, f"{side_name}_invariant")
  if approved_invariant is None:
    raise GraphReferenceError(
      f"contract {contract.case_id} has no approved {side_name} destination invariant")
  destination = recipe["destination"]
  run = _reference_run_path(reference_root, recipe, booking_bundle=True)
  verified: dict[Path, bytes] | None = {} if reference_id in current_ids else None
  provenance = _validate_reference_provenance(run, recipe, verified_artifacts_out=verified)
  checkout_acquisition: dict[str, Any] = {}
  if recipe["application"] == "checkout-flow" and provenance["status"] == Status.PASS.value:
    checkout_acquisition = _read_json(run / "reference_capture.json").get(
      "checkout_reference_acquisition", {})
  if destination["route"] != approved_side.expected_route:
    raise GraphReferenceError(
      f"recipe {reference_id} route differs from the approved {side_name} destination")
  if _canonical_state(destination, "canonical_state", "destination") != approved_side.expected_canonical_state:
    raise GraphReferenceError(
      f"recipe {reference_id} canonical state differs from the approved {side_name} destination")
  recipe_url = destination.get("url")
  reference_expected_url = recipe_url
  if recipe["application"] == "checkout-flow":
    from scripts.benchmarks.checkout.runner import (
      checkout_reference_requires_controlled_support,
    )
    requires_support = checkout_reference_requires_controlled_support(recipe)
    if requires_support:
      url_matches_contract = recipe_url == approved_side.expected_url
    elif recipe_url == approved_side.expected_url:
      url_matches_contract = True
    else:
      actual_url = checkout_acquisition.get("actual_destination_url")
      preview_origin = checkout_acquisition.get("verified_preview_origin")
      try:
        url_matches_contract = (
          actual_url == recipe_url
          and _checkout_preview_url_matches(
            actual_url,
            approved_side.expected_url,
            verified_preview_origin=preview_origin,
          )
        )
      except (TypeError, ValueError):
        url_matches_contract = False
    if checkout_acquisition and not requires_support:
      actual_url = checkout_acquisition["actual_destination_url"]
      try:
        actual_matches_contract = _checkout_preview_url_matches(
          actual_url,
          approved_side.expected_url,
          verified_preview_origin=checkout_acquisition["verified_preview_origin"],
        )
      except (TypeError, ValueError):
        actual_matches_contract = False
      if not actual_matches_contract:
        url_matches_contract = False
      else:
        reference_expected_url = actual_url
  else:
    url_matches_contract = recipe_url == approved_side.expected_url
  if not url_matches_contract:
    raise GraphReferenceError(
      f"recipe {reference_id} URL differs from the approved {side_name} destination")
  trigger = recipe["trigger"]
  expected_trigger = {"text": trigger["text"]}
  if trigger.get("data_testid") is not None:
    expected_trigger["data_testid"] = trigger["data_testid"]
  if trigger.get("selector") is not None:
    expected_trigger["selector"] = trigger["selector"]
  if trigger.get("href") is not None:
    expected_trigger["href"] = trigger["href"]
  reference_side = TransitionSide(
    destination_state=destination["focused_state"],
    expected_route=destination["route"],
    expected_canonical_state=_canonical_state(destination, "canonical_state", "destination"),
    trigger=expected_trigger,
    expected_url=reference_expected_url,
  )
  raw_reference_invariant = recipe["reference_invariant"]
  try:
    reference_invariant = DestinationInvariant(
      state=destination["focused_state"],
      dom_facts=tuple(DomFact(**fact) for fact in raw_reference_invariant["dom_facts"]),
      ax_fragments=tuple(raw_reference_invariant["ax_fragments"]),
    )
  except (KeyError, TypeError) as exc:
    raise GraphReferenceError(f"invalid reference invariant for {reference_id}: {exc}") from exc
  raw_source_invariant = recipe["source_invariant"]
  try:
    source_invariant = DestinationInvariant(
      state=recipe["source"]["focused_state"],
      dom_facts=tuple(DomFact(**fact) for fact in raw_source_invariant["dom_facts"]),
      ax_fragments=tuple(raw_source_invariant["ax_fragments"]),
    )
  except (KeyError, TypeError) as exc:
    raise GraphReferenceError(f"invalid source invariant for {reference_id}: {exc}") from exc

  reference_dom = {(fact.path, fact.field, json.dumps(fact.value, sort_keys=True))
                   for fact in reference_invariant.dom_facts}
  approved_dom = {(fact.path, fact.field, json.dumps(fact.value, sort_keys=True))
                  for fact in approved_invariant.dom_facts}
  binding_errors = []
  for path in recipe["contract_binding"]["dom_fact_paths"]:
    shared = [fact for fact in reference_dom & approved_dom if fact[0] == path]
    if len(shared) != 1:
      binding_errors.append(
        f"contract binding path {path!r} is not one identical unique DOM fact")
  for fragment in recipe["contract_binding"]["ax_fragments"]:
    if fragment not in reference_invariant.ax_fragments:
      binding_errors.append(f"reference invariant lacks bound AX fragment {fragment!r}")
    if fragment not in approved_invariant.ax_fragments:
      binding_errors.append(f"approved invariant lacks bound AX fragment {fragment!r}")
  if binding_errors:
    raise GraphReferenceError(
      f"graph-reference recipe {reference_id} does not bind to its approved invariant: "
      + "; ".join(binding_errors))
  result = validate_destination_reference(
    run,
    recipe["source"]["focused_state"],
    reference_side,
    reference_invariant,
    source_expected_route=recipe["source"]["route"],
    source_expected_canonical_state=_canonical_state(
      recipe["source"], "canonical_state", "source"),
    source_invariant=source_invariant,
    verified_artifacts=verified,
  )
  status = _combined_status(provenance["status"], result["status"])
  if status == Status.PASS.value and verified is not None and verified_artifacts_out is not None:
    verified_artifacts_out.update(verified)
  return {
    "reference_id": reference_id,
    "run": str(run),
    "destination_state": destination["focused_state"],
    **result,
    "status": status,
    "provenance": provenance,
  }


def _action_selector(action: dict[str, Any]) -> str:
  selector = action.get("selector")
  data_testid = action.get("data_testid")
  if selector is not None and data_testid is not None:
    raise GraphReferenceError(
      "clean-reference action must use either selector or data_testid, not both")
  if selector is None and data_testid is not None:
    if not isinstance(data_testid, str) or not data_testid.strip():
      raise GraphReferenceError("clean-reference action data_testid must be a nonempty string")
    selector = f'[data-testid="{data_testid.strip()}"]'
  if not isinstance(selector, str) or not selector.strip():
    raise GraphReferenceError(
      f"clean-reference action requires a selector or data_testid: {action!r}")
  return selector.strip()


async def _unique_action_locator(page, action: dict[str, Any]):
  selector = _action_selector(action)
  locator = page.locator(selector)
  count = await locator.count()
  if count != 1:
    raise GraphReferenceError(
      f"clean-reference action target {selector!r} matched {count}, expected 1")
  return locator


async def _assert_action_expectation(page, expectation: object) -> None:
  if expectation is None:
    return
  if not isinstance(expectation, dict):
    raise GraphReferenceError("clean-reference action expect must be an object")
  supported = {
    "selector", "data_testid", "visible", "value", "checked",
    "text", "text_contains", "attribute",
  }
  unknown = sorted(set(expectation) - supported)
  if unknown:
    raise GraphReferenceError(
      f"unsupported action expectation keys: {', '.join(unknown)}")
  checks = {"visible", "value", "checked", "text", "text_contains", "attribute"}
  if not checks & expectation.keys():
    raise GraphReferenceError("clean-reference action expect requires a supported condition")
  locator = await _unique_action_locator(page, expectation)
  if "visible" in expectation:
    expected = expectation["visible"]
    if not isinstance(expected, bool) or await locator.is_visible() != expected:
      raise GraphReferenceError(f"action expectation visibility did not match: {expectation!r}")
  if "value" in expectation:
    if not isinstance(expectation["value"], str):
      raise GraphReferenceError("action expectation value must be a string")
    actual = await locator.input_value()
    if actual != expectation["value"]:
      raise GraphReferenceError(
        f"action expectation value {actual!r} != {expectation['value']!r}")
  if "checked" in expectation:
    expected = expectation["checked"]
    if not isinstance(expected, bool) or await locator.is_checked() != expected:
      raise GraphReferenceError(f"action expectation checked state did not match: {expectation!r}")
  if "text" in expectation:
    if not isinstance(expectation["text"], str):
      raise GraphReferenceError("action expectation text must be a string")
    actual = (await locator.inner_text()).strip()
    if actual != expectation["text"]:
      raise GraphReferenceError(
        f"action expectation text {actual!r} != {expectation['text']!r}")
  if "text_contains" in expectation:
    actual = (await locator.inner_text()).strip()
    expected = expectation["text_contains"]
    if not isinstance(expected, str) or expected not in actual:
      raise GraphReferenceError(
        f"action expectation text {actual!r} does not contain {expected!r}")
  if "attribute" in expectation:
    attribute = expectation["attribute"]
    if not isinstance(attribute, dict):
      raise GraphReferenceError("action expectation attribute must be an object")
    unknown_attribute = sorted(set(attribute) - {"name", "value"})
    if unknown_attribute:
      raise GraphReferenceError(
        f"unsupported action expectation attribute keys: {', '.join(unknown_attribute)}")
    name = _required_string(attribute, "name", "action expectation attribute")
    if not isinstance(attribute.get("value"), str):
      raise GraphReferenceError("action expectation attribute.value must be a string")
    actual = await locator.get_attribute(name)
    if actual != attribute.get("value"):
      raise GraphReferenceError(
        f"action expectation attribute {name} {actual!r} != {attribute.get('value')!r}")


async def apply_declared_actions(page, actions: object) -> None:
  """Execute the bounded setup vocabulary used by clean-reference recipes."""
  if not isinstance(actions, list):
    raise GraphReferenceError("clean-reference actions must be an array")
  for action in actions:
    if not isinstance(action, dict):
      raise GraphReferenceError(f"clean-reference action must be an object: {action!r}")
    kind = action.get("type")
    if kind not in {"click", "fill", "select_option", "check"}:
      raise GraphReferenceError(f"unsupported clean-reference action: {action!r}")
    locator = await _unique_action_locator(page, action)
    if kind == "click":
      await locator.click()
    elif kind == "fill":
      value = _required_string(action, "value", "fill action")
      await locator.fill(value)
      if await locator.input_value() != value:
        raise GraphReferenceError("fill action did not establish its declared value")
    elif kind == "select_option":
      value = _required_string(action, "value", "select_option action")
      selected = await locator.select_option(value=value)
      if selected != [value] or await locator.input_value() != value:
        raise GraphReferenceError("select_option action did not establish its declared value")
    else:
      checked = action.get("checked", True)
      if not isinstance(checked, bool):
        raise GraphReferenceError("check action checked value must be boolean")
      if checked:
        await locator.check()
      else:
        await locator.uncheck()
      if await locator.is_checked() != checked:
        raise GraphReferenceError("check action did not establish its declared state")
    await _assert_action_expectation(page, action.get("expect"))


async def _apply_waits(page, waits: list[dict[str, Any]]) -> None:
  for wait in waits:
    kind = wait.get("type")
    if kind == "url_contains":
      value = _required_string(wait, "value", "wait")
      await page.wait_for_url(lambda url, value=value: value in str(url))
    elif kind == "selector_state":
      selector = _required_string(wait, "selector", "wait")
      state = _required_string(wait, "state", "wait")
      await page.locator(selector).wait_for(state=state)
    else:
      raise GraphReferenceError(f"unsupported clean-reference wait: {wait!r}")


async def _assert_page_identity(
  page, expected: dict[str, Any], label: str, *, base_url: str,
  checkout_preview_origin: bool = False,
) -> None:
  route = urlsplit(page.url).path
  if route != expected["route"]:
    raise GraphReferenceError(f"{label} route {route!r} != {expected['route']!r}")
  h1 = (await page.locator("main h1").inner_text()).strip()
  if h1 != expected["h1"]:
    raise GraphReferenceError(f"{label} h1 {h1!r} != {expected['h1']!r}")
  expected_url = expected.get("url")
  if checkout_preview_origin:
    expected_url = expected_url or expected["route"]
  if expected_url is not None:
    try:
      matches_url = (
        _checkout_preview_url_matches(
          page.url, expected_url, verified_preview_origin=base_url)
        if checkout_preview_origin
        else url_matches_expected(page.url, expected_url, base_url=base_url)
      )
    except ValueError as exc:
      raise GraphReferenceError(f"{label} has invalid URL identity: {exc}") from exc
    if not matches_url:
      raise GraphReferenceError(
        f"{label} URL {page.url!r} != {expected_url!r}")


async def install_offline_https_response(page, recipe: dict[str, Any]) -> dict[str, Any] | None:
  """Install one exact, locally fulfilled HTTPS response declared by a clean recipe."""
  offline_response = recipe.get("_offline_https_response")
  if offline_response is None:
    return None
  state: dict[str, Any] = {
    "request_count": 0,
    "requested_urls": [],
    "unexpected_urls": [],
  }

  async def fulfill(route) -> None:
    request_url = route.request.url
    if not url_matches_expected(request_url, offline_response["url"]):
      state["unexpected_urls"].append(request_url)
      await route.abort()
      return
    state["request_count"] += 1
    state["requested_urls"].append(request_url)
    await route.fulfill(
      status=200,
      content_type=offline_response["content_type"],
      body=offline_response["body"],
    )

  await page.route(offline_response["route_pattern"], fulfill)
  return state


async def _assert_destination_dom(page, assertions: list[dict[str, Any]]) -> None:
  for assertion in assertions:
    selector = _required_string(assertion, "selector", "destination DOM assertion")
    locator = page.locator(selector)
    count = await locator.count()
    expected_count = assertion.get("count", 1)
    if count != expected_count:
      raise GraphReferenceError(
        f"destination selector {selector!r} matched {count}, expected {expected_count}")
    if "text" in assertion:
      actual = (await locator.inner_text()).strip()
      if actual != assertion["text"]:
        raise GraphReferenceError(
          f"destination text for {selector!r} is {actual!r}, expected {assertion['text']!r}")
    if "attribute" in assertion:
      attribute = _required_string(assertion, "attribute", "destination DOM assertion")
      actual = await locator.get_attribute(attribute)
      if actual != assertion.get("value"):
        raise GraphReferenceError(
          f"destination attribute {selector!r}.{attribute} is {actual!r}, "
          f"expected {assertion.get('value')!r}")


@asynccontextmanager
async def _open_clean_run(browser, base_url: str,
                          recipe: dict[str, Any], *,
                          checkout_application_source: Any = None,
                          controlled_support_origin: str | None = None) -> AsyncIterator[Any]:
  if recipe["application"] == "course-portal":
    from extension.scripts.course_portal.runner import open_course_portal_run
    context = open_course_portal_run(
      browser, base_url=base_url, profile=recipe["clean_profile"],
      target_state=recipe["source"]["runner_state"],
      initial_state=recipe.get("initial_state"))
  elif recipe["application"] == "finance-portal":
    from extension.scripts.finance_portal.runner import open_finance_run
    context = open_finance_run(
      browser, base_url=base_url, profile=recipe["clean_profile"],
      target_state=recipe["source"]["runner_state"],
      initial_state=recipe.get("initial_state"))
  elif recipe["application"] == "checkout-flow":
    from scripts.benchmarks.checkout.runner import open_checkout_run
    context = open_checkout_run(
      browser, base_url=base_url, profile=recipe["clean_profile"],
      target_state=recipe["source"]["runner_state"],
      initial_state=recipe.get("initial_state"),
      application_source=checkout_application_source,
      controlled_support_origin=controlled_support_origin)
  elif recipe["application"] == "booking-scheduler":
    from scripts.benchmarks.booking.runner import open_booking_run
    context = open_booking_run(
      browser, base_url=base_url, profile=recipe["clean_profile"],
      target_state=recipe["source"]["runner_state"])
  else:
    raise GraphReferenceError(f"unsupported application: {recipe['application']}")
  async with context as run:
    yield run


def _build_reference_capture(
  recipe: dict[str, Any],
  run: Any,
  offline_state: dict[str, Any] | None,
  *,
  actual_source_url: str,
  actual_destination_url: str,
) -> dict[str, Any]:
  source = recipe["source"]
  destination = recipe["destination"]
  captured_destination = {
    "focused_state": destination["focused_state"],
    "route": destination["route"],
    "canonical_state": destination["canonical_state"],
  }
  if "url" in destination:
    captured_destination["url"] = destination["url"]
  capture_provenance = {
    "schema_version": (
      "clean-graph-reference-capture-v2"
      if recipe.get("initial_state") is not None
      else "clean-graph-reference-capture-v1"
    ),
    "reference_id": recipe["reference_id"],
    "case_id": recipe["case_id"],
    "application": recipe["application"],
    "profile": recipe["clean_profile"],
    "source": {
      "focused_state": source["focused_state"],
      "route": source["route"],
      "canonical_state": source["canonical_state"],
    },
    "destination": captured_destination,
    "trigger": recipe["trigger"],
    "seeded_mutations_activated": False,
  }
  if recipe["application"] == "checkout-flow":
    from scripts.benchmarks.checkout.runner import (
      checkout_reference_requires_controlled_support,
    )
    requires_support = checkout_reference_requires_controlled_support(recipe)
    capture_provenance["contract_invariant"] = recipe["contract_invariant"]
    capture_provenance["checkout_reference_acquisition"] = {
      "application_profile": recipe["clean_profile"],
      "contract_invariant": recipe["contract_invariant"],
      "source_runner_state": source["runner_state"],
      "executed_actions": list(run.executed_actions),
      "reached_route": run.reached_route,
      "controlled_support_origin": run.controlled_support_origin,
      "verified_preview_origin": run.verified_preview_origin,
      "actual_source_url": actual_source_url,
      "actual_destination_url": actual_destination_url,
      "destination_origin_role": (
        "controlled_support" if requires_support else "checkout_preview"),
      "source_and_tooling": run.source_and_tooling,
    }
  if recipe.get("initial_state") is not None:
    capture_provenance["clean_state_initialization"] = {
      "requested": run.requested_initial_state,
      "normalized": run.normalized_initial_state,
      "sha256": _canonical_json_sha256(run.normalized_initial_state),
      "application_source_revision": _application_source_revision(recipe["application"]),
      "applied_route": destination["route"],
      "applied_canonical_state": destination["canonical_state"],
    }
  if destination.get("actions"):
    capture_provenance["destination_actions"] = destination["actions"]
  offline_response = recipe.get("_offline_https_response")
  if offline_response is not None:
    capture_provenance["offline_https_response"] = {
      "url": offline_response["url"],
      "fixture": offline_response["fixture"],
      "content_type": offline_response["content_type"],
      "sha256": offline_response["sha256"],
      "request_count": offline_state["request_count"],
      "unexpected_request_count": len(offline_state["unexpected_urls"]),
      "fulfilled_locally": True,
    }
  return capture_provenance


def _write_reference_capture(
  run_dir: Path,
  recipe: dict[str, Any],
  run: Any,
  offline_state: dict[str, Any] | None,
  *,
  actual_source_url: str,
  actual_destination_url: str,
) -> Path:
  path = run_dir / "reference_capture.json"
  path.write_text(
    json.dumps(
      _build_reference_capture(
        recipe, run, offline_state,
        actual_source_url=actual_source_url,
        actual_destination_url=actual_destination_url,
      ),
      indent=2,
      ensure_ascii=False,
    ) + "\n",
    encoding="utf-8",
  )
  return path


async def _capture_recipe(browser, base_url: str, output_root: Path,
                          recipe: dict[str, Any], *,
                          checkout_application_source: Any = None,
                          controlled_support_origin: str | None = None) -> Path:
  from src.crawler.state.focused_run import (
    FocusedRunRecorder,
    FocusedStateSpec,
    capture_focused_transition_trigger,
  )

  run_dir = _reference_run_path(output_root, recipe)
  if run_dir.exists():
    raise GraphReferenceError(
      f"reference output already exists; choose a fresh output root: {run_dir}")
  source, destination, trigger_recipe = recipe["source"], recipe["destination"], recipe["trigger"]
  checkout_preview_source = recipe["application"] == "checkout-flow"
  checkout_preview_destination = checkout_preview_source
  if checkout_preview_source:
    from scripts.benchmarks.checkout.runner import (
      checkout_reference_requires_controlled_support,
    )
    checkout_preview_destination = not checkout_reference_requires_controlled_support(recipe)
  async with _open_clean_run(
    browser, base_url, recipe,
    checkout_application_source=checkout_application_source,
    controlled_support_origin=controlled_support_origin,
  ) as run:
    offline_state = await install_offline_https_response(run.page, recipe)
    await apply_declared_actions(run.page, source.get("pre_actions", []))
    await _assert_page_identity(
      run.page, source, "source", base_url=base_url,
      checkout_preview_origin=checkout_preview_source)
    actual_source_url = run.page.url
    recorder = FocusedRunRecorder(
      run_dir=run_dir,
      app_name=recipe["application"],
      benchmark_name=f"clean-reference-{recipe['reference_id']}",
      source_script="extension/tools/capture_graph_references.py",
    )
    trigger_selector = _action_selector(trigger_recipe)
    source_record = await recorder.capture_page_state(
      run.page,
      FocusedStateSpec(
        benchmark_state_id=source["canonical_state"],
        focused_state_name=source["focused_state"],
        action_path=source.get("action_path", [f"open {source['runner_state']}"]),
        key_validated_selectors=[trigger_selector],
      ),
    )
    target = run.page.locator(trigger_selector)
    if await target.count() != 1:
      raise GraphReferenceError(f"transition trigger is not unique: {trigger_selector}")
    observed_text = (await target.inner_text()).strip()
    if observed_text != trigger_recipe["text"]:
      raise GraphReferenceError(
        f"transition trigger text {observed_text!r} != {trigger_recipe['text']!r}")
    trigger = await capture_focused_transition_trigger(
      target, action_type="click", selector=trigger_selector)
    await target.click()
    await _apply_waits(run.page, destination.get("waits", []))
    await _assert_page_identity(
      run.page, destination, "destination", base_url=base_url,
      checkout_preview_origin=checkout_preview_destination)
    await apply_declared_actions(run.page, destination.get("actions", []))
    if offline_state is not None and offline_state["request_count"] != 1:
      raise GraphReferenceError(
        "offline HTTPS response must be activated exactly once; observed "
        f"{offline_state['request_count']} requests")
    if offline_state is not None and offline_state["unexpected_urls"]:
      raise GraphReferenceError(
        "offline HTTPS fixture requested undeclared same-origin resources: "
        + ", ".join(offline_state["unexpected_urls"]))
    await _assert_destination_dom(run.page, destination.get("dom_assertions", []))
    actual_destination_url = run.page.url
    await recorder.capture_page_state(
      run.page,
      FocusedStateSpec(
        benchmark_state_id=destination["canonical_state"] or "",
        focused_state_name=destination["focused_state"],
        action_path=[trigger_recipe["action_text"]],
        key_validated_selectors=[],
        parent_focused_state_name=source["focused_state"],
        transition_text=trigger_recipe["action_text"],
        transition_trigger=trigger,
      ),
    )
    recorder.write_run_artifacts()
  _write_reference_capture(
    run_dir, recipe, run, offline_state,
    actual_source_url=actual_source_url,
    actual_destination_url=actual_destination_url,
  )
  return run_dir


async def _capture_application(recipes: list[dict[str, Any]], base_url: str,
                               output_root: Path, *,
                               checkout_application_source: Any = None,
                               controlled_support_origin: str | None = None) -> None:
  from playwright.async_api import async_playwright
  async with async_playwright() as manager:
    browser = await manager.chromium.launch(headless=True)
    try:
      for recipe in recipes:
        recipe_support_origin = controlled_support_origin
        if recipe["application"] == "checkout-flow":
          from scripts.benchmarks.checkout.runner import (
            checkout_reference_requires_controlled_support,
          )
          if not checkout_reference_requires_controlled_support(recipe):
            recipe_support_origin = None
        await _capture_recipe(
          browser, base_url, output_root, recipe,
          checkout_application_source=checkout_application_source,
          controlled_support_origin=recipe_support_origin)
    finally:
      await browser.close()


def capture_graph_references(recipes: dict[str, dict[str, Any]], output_root: Path,
                             reference_ids: list[str]) -> dict[str, dict[str, Any]]:
  """Capture selected recipes and verify them against their reviewed contracts."""
  selected = []
  for reference_id in reference_ids:
    if reference_id not in recipes:
      raise GraphReferenceError(f"unknown graph-reference recipe: {reference_id}")
    selected.append(recipes[reference_id])
  if len(set(reference_ids)) != len(reference_ids):
    raise GraphReferenceError("reference ids must be unique")
  output_root = output_root.resolve()
  output_root.mkdir(parents=True, exist_ok=True)
  by_app: dict[str, list[dict[str, Any]]] = {
    "course-portal": [],
    "finance-portal": [],
    "checkout-flow": [],
    "booking-scheduler": [],
  }
  for recipe in selected:
    by_app[recipe["application"]].append(recipe)

  if by_app["course-portal"]:
    from extension.scripts.course_portal.spa_process import open_course_portal_spa
    with open_course_portal_spa() as server:
      asyncio.run(_capture_application(by_app["course-portal"], server.base_url, output_root))
  if by_app["finance-portal"]:
    from extension.scripts.finance_portal.spa_process import open_finance_spa
    with open_finance_spa() as server:
      asyncio.run(_capture_application(by_app["finance-portal"], server.base_url, output_root))
  if by_app["checkout-flow"]:
    from scripts.benchmarks.checkout.runner import (
      checkout_reference_requires_controlled_support,
      open_checkout_reference_spa,
    )
    require_controlled_support = any(
      checkout_reference_requires_controlled_support(recipe)
      for recipe in by_app["checkout-flow"]
    )
    with open_checkout_reference_spa(
      require_controlled_support=require_controlled_support,
    ) as server:
      asyncio.run(_capture_application(
        by_app["checkout-flow"], server.base_url, output_root,
        checkout_application_source=server.application_source,
        controlled_support_origin=server.controlled_support_origin))
  if by_app["booking-scheduler"]:
    from scripts.benchmarks.booking.spa_process import open_booking_spa
    with open_booking_spa(build=True) as server:
      asyncio.run(_capture_application(
        by_app["booking-scheduler"], server.base_url, output_root))

  results = {}
  for recipe in selected:
    contract_data = _read_json(recipe["_contract_path"])
    contract = contract_from_dict(contract_data)
    result = validate_graph_reference(
      recipes, recipe["reference_id"], output_root, contract, contract_data)
    if result["status"] != Status.PASS.value:
      raise GraphReferenceError(
        f"regenerated reference {recipe['reference_id']} did not validate: {result}")
    results[recipe["reference_id"]] = result
  return results
