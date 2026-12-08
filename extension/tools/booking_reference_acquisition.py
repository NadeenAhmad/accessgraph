from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterator, Sequence


TOOL_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
APPLICATION_RELATIVE_PATH = Path("benchmarks/local-spas/booking-scheduler")
HISTORICAL_REPOSITORY_COMMIT = "ce5a0a10a221a57d6103241a1137f28445239f32"
HISTORICAL_BOOKING_SUBTREE = "517a65aadffcd65ae9a2f4e2197d657a3368db5c"
ORIGINAL_V1_PACKAGE_ID = (
  "accessgraph-booking-batch-c-four-destination-references-4c1559c2-v1"
)
ORIGINAL_V1_PACKAGE_ROOT = Path(
  r"D:\Thesis\checkpoint-reviews\accessgraph-booking-batch-c-four-destination-references-4c1559c2-v1"
)
ORIGINAL_V1_IDENTITIES = {
  "package-manifest.json": "88e43e2e7bb1eb7c8b6e02cde69b4f9b014dd5147f20457445c1a3f0fda8bea1",
  "package-tree.txt": "d60e9b9fdb8cc5e55140fb5e9eb1ab707d0d1b36c392f19e885a5be2d71111c7",
  "payload/acquisition_driver.py": "4e29b09cea0c7c218bff18510fa649281a6bdfeafa762d70ffcdb5cb89deb140",
  "payload/acquisition-recipes.json": "8fcf00a63d35a41f03916d1cbaa1ec18f41b12538c34741179ce2f831d887b42",
}
PACKAGE_SCHEMA_VERSION = "booking-batch-c-historical-reference-package-v2"
RECIPE_SCHEMA_VERSION = "booking-clean-graph-reference-proposal-v2"
DRIVER_PACKAGE_PATH = "payload/acquisition_driver.py"
TOOLING_PROVENANCE_PACKAGE_PATH = "provenance/tooling-provenance.json"
BOOKING_HOST = "127.0.0.1"
BUILD_TIMEOUT_SECONDS = 120

WINDOWS_SYSTEM_SID = "S-1-5-18"
WINDOWS_ADMINISTRATORS_SID = "S-1-5-32-544"
WINDOWS_FILE_ALL_ACCESS = 0x001F01FF
WINDOWS_RISKY_DIRECTORY_ACCESS = (
  0x10000000  # GENERIC_ALL
  | 0x40000000  # GENERIC_WRITE
  | 0x00010000  # DELETE
  | 0x00040000  # WRITE_DAC
  | 0x00080000  # WRITE_OWNER
  | 0x00000002  # FILE_ADD_FILE / FILE_WRITE_DATA
  | 0x00000004  # FILE_ADD_SUBDIRECTORY / FILE_APPEND_DATA
  | 0x00000010  # FILE_WRITE_EA
  | 0x00000040  # FILE_DELETE_CHILD
  | 0x00000100  # FILE_WRITE_ATTRIBUTES
)

V1_REFERENCE_IDS = (
  "booking-bs-sem-115-clean-schedule",
  "booking-bs-sem-115-clean-services",
  "booking-bs-sem-124-clean-confirmation",
  "booking-bs-sem-124-clean-details",
)
V2_REFERENCE_IDENTITIES = {
  "booking-bs-sem-115-clean-schedule": (
    "booking-bs-sem-115-clean-schedule-historical-v2"
  ),
  "booking-bs-sem-115-clean-services": (
    "booking-bs-sem-115-clean-services-historical-v2"
  ),
  "booking-bs-sem-124-clean-confirmation": (
    "booking-bs-sem-124-clean-confirmation-historical-v2"
  ),
  "booking-bs-sem-124-clean-details": (
    "booking-bs-sem-124-clean-details-historical-v2"
  ),
}

REPOSITORY_TOOL_PATHS = (
  "extension/__init__.py",
  "extension/tools/__init__.py",
  "extension/tools/booking_reference_acquisition.py",
  "scripts/__init__.py",
  "scripts/benchmarks/__init__.py",
  "scripts/benchmarks/booking/__init__.py",
  "scripts/benchmarks/booking/runner.py",
  "scripts/benchmarks/booking/spa_process.py",
  "extension/tools/graph_references.py",
  "extension/tools/artifact_isolation.py",
  "src/analysis/__init__.py",
  "src/analysis/evaluation/__init__.py",
  "src/analysis/evaluation/benchmark_registry.py",
  "src/crawler/__init__.py",
  "src/crawler/graph/__init__.py",
  "src/crawler/state/focused_run.py",
  "src/crawler/graph/graph.py",
  "src/crawler/state/__init__.py",
  "src/crawler/state/hashing.py",
  "src/crawler/state/state_extractor.py",
  "src/crawler/state/screenshots.py",
  "src/crawler/evidence/__init__.py",
  "src/crawler/evidence/extractor.py",
  "src/crawler/evidence/accessibility_context_schema.py",
  "src/crawler/evidence/browser_accessibility_context_extractor.js",
)

REPOSITORY_MODULE_ORIGINS = {
  "extension": "extension/__init__.py",
  "extension.tools": "extension/tools/__init__.py",
  "extension.tools.booking_reference_acquisition": (
    "extension/tools/booking_reference_acquisition.py"
  ),
  "scripts": "scripts/__init__.py",
  "scripts.benchmarks": "scripts/benchmarks/__init__.py",
  "scripts.benchmarks.booking": "scripts/benchmarks/booking/__init__.py",
  "scripts.benchmarks.booking.runner": "scripts/benchmarks/booking/runner.py",
  "scripts.benchmarks.booking.spa_process": (
    "scripts/benchmarks/booking/spa_process.py"
  ),
  "extension.tools.graph_references": "extension/tools/graph_references.py",
  "extension.tools.artifact_isolation": "extension/tools/artifact_isolation.py",
  "src.analysis": "src/analysis/__init__.py",
  "src.analysis.evaluation": "src/analysis/evaluation/__init__.py",
  "src.analysis.evaluation.benchmark_registry": (
    "src/analysis/evaluation/benchmark_registry.py"
  ),
  "src.crawler": "src/crawler/__init__.py",
  "src.crawler.graph": "src/crawler/graph/__init__.py",
  "src.crawler.graph.graph": "src/crawler/graph/graph.py",
  "src.crawler.state": "src/crawler/state/__init__.py",
  "src.crawler.state.focused_run": "src/crawler/state/focused_run.py",
  "src.crawler.state.hashing": "src/crawler/state/hashing.py",
  "src.crawler.state.state_extractor": "src/crawler/state/state_extractor.py",
  "src.crawler.state.screenshots": "src/crawler/state/screenshots.py",
  "src.crawler.evidence": "src/crawler/evidence/__init__.py",
  "src.crawler.evidence.extractor": "src/crawler/evidence/extractor.py",
  "src.crawler.evidence.accessibility_context_schema": (
    "src/crawler/evidence/accessibility_context_schema.py"
  ),
}

BOOKING_CLEAN_PROFILE = "booking-clean"
CANONICAL_SERVICE_ID = "svc-consultation"
CANONICAL_SERVICE_NAME = "Consultation"
CANONICAL_DATE = "2026-06-16"
CANONICAL_DATE_LABEL = "June 16, 2026"
CANONICAL_TIME = "09:00"
CANONICAL_CUSTOMER_NAME = "Jordan Lee"
CANONICAL_CUSTOMER_EMAIL = "jordan.lee@example.test"
CANONICAL_CUSTOMER_PHONE = "555-0134"
CANONICAL_CONFIRMATION_REFERENCE = "BKG-20260616-0900-CONSULTATION"


class BookingReferenceAcquisitionError(RuntimeError):
  """Raised when historical-source acquisition cannot proceed safely."""


@dataclass(frozen=True)
class AcquisitionPreflight:
  source_repo_root: Path
  application_root: Path
  output_package_root: Path
  output_parent_identity: dict[str, Any]
  output_workspace_acl: dict[str, Any]
  source_provenance: dict[str, Any]
  dependency_provenance: dict[str, Any]
  tooling_provenance: dict[str, Any]


@dataclass(frozen=True)
class HistoricalSpaProcess:
  process: subprocess.Popen[str]
  base_url: str
  port: int


@dataclass
class OutputReservation:
  package_root: Path
  parent_identity: dict[str, Any]
  package_identity: dict[str, Any]
  workspace_acl: dict[str, Any]
  package_acl: dict[str, Any]
  parent_handle: int
  package_handle: int

  def verify(self) -> None:
    _assert_windows_handle_matches_path(
      self.package_root.parent,
      self.parent_handle,
      self.parent_identity,
      "output package parent",
    )
    _assert_windows_handle_matches_path(
      self.package_root,
      self.package_handle,
      self.package_identity,
      "reserved output package",
    )
    if _protected_workspace_acl(self.package_root.parent) != self.workspace_acl:
      raise BookingReferenceAcquisitionError(
        "output workspace ACL changed during package acquisition"
      )
    if (
      _protected_workspace_acl(self.package_root, require_inherited=True)
      != self.package_acl
    ):
      raise BookingReferenceAcquisitionError(
        "reserved output package ACL changed during package acquisition"
      )

  def close(self) -> None:
    _close_windows_handle(self.package_handle)
    _close_windows_handle(self.parent_handle)


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: Any) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(
    json.dumps(value, indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
    newline="\n",
  )


def _run_git(root: Path, *args: str) -> str:
  try:
    result = subprocess.run(
      ["git", "-C", str(root), *args],
      check=False,
      capture_output=True,
      text=True,
    )
  except OSError as exc:
    raise BookingReferenceAcquisitionError(
      f"could not execute Git for source repository {root}: {exc}"
    ) from exc
  if result.returncode != 0:
    diagnostic = (result.stderr or result.stdout).strip()
    raise BookingReferenceAcquisitionError(
      f"Git {' '.join(args)} failed for {root}: {diagnostic}"
    )
  return result.stdout.strip()


def _run_git_bytes(root: Path, *args: str) -> bytes:
  try:
    result = subprocess.run(
      ["git", "-C", str(root), *args],
      check=False,
      capture_output=True,
    )
  except OSError as exc:
    raise BookingReferenceAcquisitionError(
      f"could not execute Git for tooling repository {root}: {exc}"
    ) from exc
  if result.returncode != 0:
    diagnostic = (result.stderr or result.stdout).decode(
      "utf-8", errors="replace"
    ).strip()
    raise BookingReferenceAcquisitionError(
      f"Git {' '.join(args)} failed for {root}: {diagnostic}"
    )
  return result.stdout


def _file_identity(path: Path) -> dict[str, Any]:
  absolute = Path(os.path.abspath(path))
  _assert_existing_path_has_no_links(absolute, "required executable dependency")
  resolved = absolute.resolve(strict=True)
  if (
    not resolved.is_file()
    or resolved.is_symlink()
    or os.path.normcase(str(resolved)) != os.path.normcase(str(absolute))
  ):
    raise BookingReferenceAcquisitionError(
      f"required executable dependency is missing or unsafe: {path}"
    )
  return {
    "path": str(resolved),
    "sha256": _sha256(resolved),
    "size": resolved.stat().st_size,
  }


def _windows_api() -> tuple[Any, Any, Any]:
  if os.name != "nt":
    raise BookingReferenceAcquisitionError(
      "actual acquisition fails closed because enforced directory reservation "
      "is currently implemented only for Windows"
    )
  import ctypes
  from ctypes import wintypes

  class ByHandleFileInformation(ctypes.Structure):
    _fields_ = [
      ("dwFileAttributes", wintypes.DWORD),
      ("ftCreationTime", wintypes.FILETIME),
      ("ftLastAccessTime", wintypes.FILETIME),
      ("ftLastWriteTime", wintypes.FILETIME),
      ("dwVolumeSerialNumber", wintypes.DWORD),
      ("nFileSizeHigh", wintypes.DWORD),
      ("nFileSizeLow", wintypes.DWORD),
      ("nNumberOfLinks", wintypes.DWORD),
      ("nFileIndexHigh", wintypes.DWORD),
      ("nFileIndexLow", wintypes.DWORD),
    ]

  kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
  create_file = kernel32.CreateFileW
  create_file.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
  ]
  create_file.restype = wintypes.HANDLE
  get_information = kernel32.GetFileInformationByHandle
  get_information.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(ByHandleFileInformation),
  ]
  get_information.restype = wintypes.BOOL
  close_handle = kernel32.CloseHandle
  close_handle.argtypes = [wintypes.HANDLE]
  close_handle.restype = wintypes.BOOL
  return create_file, get_information, close_handle


def _open_windows_directory_handle(path: Path) -> int:
  import ctypes

  create_file, _, _ = _windows_api()
  handle = create_file(
    str(path),
    0,
    0x00000001 | 0x00000002,
    None,
    3,
    0x02000000 | 0x00200000,
    None,
  )
  invalid = ctypes.c_void_p(-1).value
  if handle == invalid:
    raise BookingReferenceAcquisitionError(
      f"could not reserve directory handle for {path}: "
      f"Windows error {ctypes.get_last_error()}"
    )
  return int(handle)


def _close_windows_handle(handle: int) -> None:
  if not handle:
    return
  _, _, close_handle = _windows_api()
  close_handle(handle)


def _windows_handle_identity(handle: int) -> dict[str, Any]:
  import ctypes

  _, get_information, _ = _windows_api()
  information_type = get_information.argtypes[1]._type_
  information = information_type()
  if not get_information(handle, ctypes.byref(information)):
    raise BookingReferenceAcquisitionError(
      "could not inspect reserved directory identity: "
      f"Windows error {ctypes.get_last_error()}"
    )
  if information.dwFileAttributes & 0x00000400:
    raise BookingReferenceAcquisitionError(
      "reserved directory is a Windows reparse point"
    )
  return {
    "platform": "windows-file-id-v1",
    "volume_serial": int(information.dwVolumeSerialNumber),
    "file_index": (
      (int(information.nFileIndexHigh) << 32)
      | int(information.nFileIndexLow)
    ),
    "attributes": int(information.dwFileAttributes),
  }


def _windows_sid_string(sid: int) -> str:
  import ctypes
  from ctypes import wintypes

  advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
  kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
  convert_sid = advapi32.ConvertSidToStringSidW
  convert_sid.argtypes = [wintypes.LPVOID, ctypes.POINTER(wintypes.LPWSTR)]
  convert_sid.restype = wintypes.BOOL
  local_free = kernel32.LocalFree
  local_free.argtypes = [wintypes.HLOCAL]
  local_free.restype = wintypes.HLOCAL
  value = wintypes.LPWSTR()
  if not convert_sid(ctypes.c_void_p(sid), ctypes.byref(value)):
    raise BookingReferenceAcquisitionError(
      "could not inspect Windows ACL SID: "
      f"Windows error {ctypes.get_last_error()}"
    )
  try:
    return str(value.value)
  finally:
    local_free(ctypes.cast(value, wintypes.HLOCAL))


def _windows_current_user_sid() -> str:
  import ctypes
  from ctypes import wintypes

  class SidAndAttributes(ctypes.Structure):
    _fields_ = [
      ("Sid", wintypes.LPVOID),
      ("Attributes", wintypes.DWORD),
    ]

  class TokenUser(ctypes.Structure):
    _fields_ = [("User", SidAndAttributes)]

  kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
  advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
  open_process_token = advapi32.OpenProcessToken
  open_process_token.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
  ]
  open_process_token.restype = wintypes.BOOL
  get_token_information = advapi32.GetTokenInformation
  get_token_information.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
  ]
  get_token_information.restype = wintypes.BOOL
  close_handle = kernel32.CloseHandle
  close_handle.argtypes = [wintypes.HANDLE]
  close_handle.restype = wintypes.BOOL

  token = wintypes.HANDLE()
  if not open_process_token(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
    raise BookingReferenceAcquisitionError(
      "could not inspect current Windows user token: "
      f"Windows error {ctypes.get_last_error()}"
    )
  try:
    required = wintypes.DWORD()
    get_token_information(token, 1, None, 0, ctypes.byref(required))
    if not required.value:
      raise BookingReferenceAcquisitionError(
        "could not size current Windows user token information: "
        f"Windows error {ctypes.get_last_error()}"
      )
    buffer = ctypes.create_string_buffer(required.value)
    if not get_token_information(
      token,
      1,
      buffer,
      required.value,
      ctypes.byref(required),
    ):
      raise BookingReferenceAcquisitionError(
        "could not read current Windows user token information: "
        f"Windows error {ctypes.get_last_error()}"
      )
    user = ctypes.cast(buffer, ctypes.POINTER(TokenUser)).contents
    return _windows_sid_string(int(user.User.Sid))
  finally:
    close_handle(token)


def _read_windows_directory_acl(path: Path) -> dict[str, Any]:
  import ctypes
  from ctypes import wintypes

  class AclSizeInformation(ctypes.Structure):
    _fields_ = [
      ("AceCount", wintypes.DWORD),
      ("AclBytesInUse", wintypes.DWORD),
      ("AclBytesFree", wintypes.DWORD),
    ]

  class AceHeader(ctypes.Structure):
    _fields_ = [
      ("AceType", wintypes.BYTE),
      ("AceFlags", wintypes.BYTE),
      ("AceSize", wintypes.WORD),
    ]

  advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
  kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
  get_security = advapi32.GetNamedSecurityInfoW
  pointer = ctypes.POINTER(ctypes.c_void_p)
  get_security.argtypes = [
    wintypes.LPWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    pointer,
    pointer,
    pointer,
    pointer,
    pointer,
  ]
  get_security.restype = wintypes.DWORD
  get_control = advapi32.GetSecurityDescriptorControl
  get_control.argtypes = [
    wintypes.LPVOID,
    ctypes.POINTER(wintypes.WORD),
    ctypes.POINTER(wintypes.DWORD),
  ]
  get_control.restype = wintypes.BOOL
  get_acl_information = advapi32.GetAclInformation
  get_acl_information.argtypes = [
    wintypes.LPVOID,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
  ]
  get_acl_information.restype = wintypes.BOOL
  get_ace = advapi32.GetAce
  get_ace.argtypes = [
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.LPVOID),
  ]
  get_ace.restype = wintypes.BOOL
  local_free = kernel32.LocalFree
  local_free.argtypes = [wintypes.HLOCAL]
  local_free.restype = wintypes.HLOCAL

  owner = ctypes.c_void_p()
  dacl = ctypes.c_void_p()
  descriptor = ctypes.c_void_p()
  status = get_security(
    str(path),
    1,
    0x00000001 | 0x00000004,
    ctypes.byref(owner),
    None,
    ctypes.byref(dacl),
    None,
    ctypes.byref(descriptor),
  )
  if status:
    raise BookingReferenceAcquisitionError(
      f"could not inspect output workspace ACL for {path}: Windows error {status}"
    )
  try:
    if not owner.value or not dacl.value:
      raise BookingReferenceAcquisitionError(
        f"output workspace has no protected owner/DACL: {path}"
      )
    control = wintypes.WORD()
    revision = wintypes.DWORD()
    if not get_control(descriptor, ctypes.byref(control), ctypes.byref(revision)):
      raise BookingReferenceAcquisitionError(
        "could not inspect output workspace security descriptor: "
        f"Windows error {ctypes.get_last_error()}"
      )
    information = AclSizeInformation()
    if not get_acl_information(
      dacl,
      ctypes.byref(information),
      ctypes.sizeof(information),
      2,
    ):
      raise BookingReferenceAcquisitionError(
        "could not inspect output workspace DACL: "
        f"Windows error {ctypes.get_last_error()}"
      )
    aces: list[dict[str, Any]] = []
    for index in range(information.AceCount):
      ace = wintypes.LPVOID()
      if not get_ace(dacl, index, ctypes.byref(ace)):
        raise BookingReferenceAcquisitionError(
          "could not inspect output workspace ACE: "
          f"Windows error {ctypes.get_last_error()}"
        )
      address = int(ace.value)
      header = ctypes.cast(address, ctypes.POINTER(AceHeader)).contents
      if header.AceType not in (0, 1):
        raise BookingReferenceAcquisitionError(
          "output workspace uses an unsupported access-control ACE type: "
          f"{header.AceType}"
        )
      mask = wintypes.DWORD.from_address(address + 4).value
      sid = _windows_sid_string(address + 8)
      aces.append({
        "type": "allow" if header.AceType == 0 else "deny",
        "sid": sid,
        "mask": int(mask),
        "flags": int(header.AceFlags),
      })
    return {
      "schema_version": "windows-protected-acquisition-workspace-acl-v1",
      "path": str(path.resolve(strict=True)),
      "owner_sid": _windows_sid_string(int(owner.value)),
      "current_user_sid": _windows_current_user_sid(),
      "dacl_protected": bool(control.value & 0x1000),
      "aces": aces,
    }
  finally:
    local_free(descriptor)


def _mask_has_full_control(mask: int) -> bool:
  return bool(mask & 0x10000000) or (
    mask & WINDOWS_FILE_ALL_ACCESS
  ) == WINDOWS_FILE_ALL_ACCESS


def _validate_protected_workspace_acl(
  acl: dict[str, Any],
  *,
  require_inherited: bool = False,
) -> dict[str, Any]:
  trusted = {
    acl["current_user_sid"],
    WINDOWS_SYSTEM_SID,
    WINDOWS_ADMINISTRATORS_SID,
  }
  if acl["owner_sid"] not in trusted:
    raise BookingReferenceAcquisitionError(
      "output workspace owner is not the current user, SYSTEM, or Administrators"
    )
  if not require_inherited and not acl["dacl_protected"]:
    raise BookingReferenceAcquisitionError(
      "output workspace DACL must be protected from parent inheritance"
    )

  effective_masks = {sid: 0 for sid in trusted}
  inheritable_masks = {sid: 0 for sid in trusted}
  inherited_masks = {sid: 0 for sid in trusted}
  for ace in acl["aces"]:
    if ace["type"] != "allow":
      continue
    sid = ace["sid"]
    mask = int(ace["mask"])
    flags = int(ace["flags"])
    if sid not in trusted and mask & WINDOWS_RISKY_DIRECTORY_ACCESS:
      raise BookingReferenceAcquisitionError(
        "output workspace grants write, delete, or ACL-owner access to "
        f"an untrusted SID: {sid}"
      )
    if sid not in trusted:
      continue
    if not flags & 0x08:
      effective_masks[sid] |= mask
    if flags & 0x01 and flags & 0x02:
      inheritable_masks[sid] |= mask
    if flags & 0x10:
      inherited_masks[sid] |= mask

  for sid in sorted(trusted):
    if not _mask_has_full_control(effective_masks[sid]):
      raise BookingReferenceAcquisitionError(
        f"output workspace does not grant required full control to {sid}"
      )
    if require_inherited:
      if not _mask_has_full_control(inherited_masks[sid]):
        raise BookingReferenceAcquisitionError(
          f"output package did not inherit protected full control for {sid}"
        )
    elif not _mask_has_full_control(inheritable_masks[sid]):
      raise BookingReferenceAcquisitionError(
        f"output workspace ACL is not inheritable for trusted SID {sid}"
      )
  return acl


def _protected_workspace_acl(
  path: Path,
  *,
  require_inherited: bool = False,
) -> dict[str, Any]:
  if os.name != "nt":
    raise BookingReferenceAcquisitionError(
      "protected acquisition workspaces are currently supported only on Windows"
    )
  try:
    acl = _read_windows_directory_acl(path)
    return _validate_protected_workspace_acl(
      acl,
      require_inherited=require_inherited,
    )
  except BookingReferenceAcquisitionError as exc:
    current_sid = _windows_current_user_sid()
    raise BookingReferenceAcquisitionError(
      f"{exc}. Prepare a dedicated empty workspace without inherited write "
      "grants, then grant inheritable full control only to "
      f"*{current_sid}, *{WINDOWS_SYSTEM_SID}, and "
      f"*{WINDOWS_ADMINISTRATORS_SID}. The acquisition tool does not change ACLs."
    ) from exc


def _directory_identity(path: Path) -> dict[str, Any]:
  if os.name == "nt":
    handle = _open_windows_directory_handle(path)
    try:
      return _windows_handle_identity(handle)
    finally:
      _close_windows_handle(handle)
  information = path.stat(follow_symlinks=False)
  if stat.S_ISLNK(information.st_mode):
    raise BookingReferenceAcquisitionError(
      f"directory identity resolves to a symlink: {path}"
    )
  return {
    "platform": "posix-stat-v1",
    "device": int(information.st_dev),
    "inode": int(information.st_ino),
    "mode": int(information.st_mode),
  }


def _assert_windows_handle_matches_path(
  path: Path,
  handle: int,
  expected: dict[str, Any],
  label: str,
) -> None:
  handle_identity = _windows_handle_identity(handle)
  path_identity = _directory_identity(path)
  if handle_identity != expected or path_identity != expected:
    raise BookingReferenceAcquisitionError(
      f"{label} identity changed during output reservation"
    )


def _absolute_explicit_path(value: str | os.PathLike[str], label: str) -> Path:
  path = Path(value).expanduser()
  if not path.is_absolute():
    raise BookingReferenceAcquisitionError(f"{label} must be an absolute path")
  return Path(os.path.abspath(path))


def _is_link_or_junction(path: Path) -> bool:
  if path.is_symlink():
    return True
  is_junction = getattr(os.path, "isjunction", None)
  return bool(is_junction and is_junction(path))


def _assert_existing_path_has_no_links(path: Path, label: str) -> None:
  current = Path(path.anchor)
  for part in path.parts[1:]:
    current /= part
    if not current.exists() and not current.is_symlink():
      break
    if _is_link_or_junction(current):
      raise BookingReferenceAcquisitionError(
        f"{label} resolves through a symlink or junction: {current}"
      )


def _paths_overlap(first: Path, second: Path) -> bool:
  return first == second or first in second.parents or second in first.parents


def _validate_source_root(source_value: str | os.PathLike[str]) -> Path:
  source = _absolute_explicit_path(source_value, "--source-repo-root")
  if not source.is_dir():
    raise BookingReferenceAcquisitionError(
      f"source repository does not exist or is not a directory: {source}"
    )
  _assert_existing_path_has_no_links(source, "source repository")
  resolved = source.resolve(strict=True)
  if os.path.normcase(str(resolved)) != os.path.normcase(str(source)):
    raise BookingReferenceAcquisitionError(
      f"source repository resolves to a different path: {source} -> {resolved}"
    )
  return resolved


def _validate_output_root(
  output_value: str | os.PathLike[str],
  *,
  source_repo_root: Path,
) -> Path:
  output = _absolute_explicit_path(output_value, "--output-package-root")
  if output.exists() or output.is_symlink():
    raise BookingReferenceAcquisitionError(
      f"output package already exists and will not be overwritten: {output}"
    )
  if output.name == ORIGINAL_V1_PACKAGE_ID:
    raise BookingReferenceAcquisitionError(
      "output package may not reuse the immutable original v1 package identity"
    )
  parent = output.parent
  if not parent.is_dir():
    raise BookingReferenceAcquisitionError(
      f"output package parent must already exist: {parent}"
    )
  _assert_existing_path_has_no_links(parent, "output package parent")
  resolved_parent = parent.resolve(strict=True)
  resolved_output = resolved_parent / output.name
  if os.path.normcase(str(resolved_output)) != os.path.normcase(str(output)):
    raise BookingReferenceAcquisitionError(
      f"output package resolves to a different path: {output} -> {resolved_output}"
    )

  protected = (
    (source_repo_root, "historical source repository"),
    (TOOL_REPOSITORY_ROOT.resolve(strict=True), "maintained tool repository"),
    (ORIGINAL_V1_PACKAGE_ROOT.resolve(strict=True), "immutable original v1 package"),
  )
  for protected_root, label in protected:
    if _paths_overlap(resolved_output, protected_root):
      raise BookingReferenceAcquisitionError(
        f"output package overlaps the {label}: {resolved_output}"
      )
  return resolved_output


def _remove_empty_reserved_root(
  package_root: Path,
  expected_identity: dict[str, Any],
) -> None:
  try:
    if _directory_identity(package_root) != expected_identity:
      return
    package_root.rmdir()
  except (BookingReferenceAcquisitionError, FileNotFoundError, OSError):
    return


def _reserve_output_package(
  preflight_result: AcquisitionPreflight,
  *,
  before_create_hook: Callable[[], None] | None = None,
  after_create_hook: Callable[[], None] | None = None,
) -> OutputReservation:
  if os.name != "nt":
    raise BookingReferenceAcquisitionError(
      "actual acquisition fails closed because enforced directory reservation "
      "is currently implemented only for Windows"
    )

  package_root = _validate_output_root(
    preflight_result.output_package_root,
    source_repo_root=preflight_result.source_repo_root,
  )
  parent = package_root.parent
  if _directory_identity(parent) != preflight_result.output_parent_identity:
    raise BookingReferenceAcquisitionError(
      "output package parent identity changed after preflight"
    )
  workspace_acl = _protected_workspace_acl(parent)
  if workspace_acl != preflight_result.output_workspace_acl:
    raise BookingReferenceAcquisitionError(
      "output workspace ACL changed after preflight"
    )

  parent_handle = _open_windows_directory_handle(parent)
  package_handle = 0
  package_identity: dict[str, Any] | None = None
  package_acl: dict[str, Any] | None = None
  created = False
  try:
    parent_identity = _windows_handle_identity(parent_handle)
    _assert_windows_handle_matches_path(
      parent,
      parent_handle,
      parent_identity,
      "output package parent",
    )
    if parent_identity != preflight_result.output_parent_identity:
      raise BookingReferenceAcquisitionError(
        "output package parent identity changed after preflight"
      )
    if before_create_hook is not None:
      before_create_hook()
    _assert_windows_handle_matches_path(
      parent,
      parent_handle,
      parent_identity,
      "output package parent",
    )
    try:
      package_root.mkdir(parents=False, exist_ok=False)
    except FileExistsError as exc:
      raise BookingReferenceAcquisitionError(
        f"output package was created after validation: {package_root}"
      ) from exc
    created = True
    if after_create_hook is not None:
      after_create_hook()
    package_handle = _open_windows_directory_handle(package_root)
    package_identity = _windows_handle_identity(package_handle)
    _assert_windows_handle_matches_path(
      parent,
      parent_handle,
      parent_identity,
      "output package parent",
    )
    _assert_windows_handle_matches_path(
      package_root,
      package_handle,
      package_identity,
      "reserved output package",
    )
    if any(package_root.iterdir()):
      raise BookingReferenceAcquisitionError(
        "reserved output package was populated before the first trusted write"
      )
    if package_root.resolve(strict=True) != package_root:
      raise BookingReferenceAcquisitionError(
        "reserved output package resolves to a different path"
      )
    package_acl = _protected_workspace_acl(
      package_root,
      require_inherited=True,
    )
    return OutputReservation(
      package_root=package_root,
      parent_identity=parent_identity,
      package_identity=package_identity,
      workspace_acl=workspace_acl,
      package_acl=package_acl,
      parent_handle=parent_handle,
      package_handle=package_handle,
    )
  except Exception:
    if package_handle:
      _close_windows_handle(package_handle)
      package_handle = 0
    if created and package_identity is not None:
      _remove_empty_reserved_root(package_root, package_identity)
    _close_windows_handle(parent_handle)
    raise


@contextmanager
def _reserved_output_package(
  preflight_result: AcquisitionPreflight,
) -> Iterator[OutputReservation]:
  reservation = _reserve_output_package(preflight_result)
  try:
    reservation.verify()
    yield reservation
  finally:
    reservation.close()


def _safe_package_path(
  reservation: OutputReservation,
  relative_value: str,
) -> Path:
  relative = Path(relative_value)
  if (
    not relative_value
    or relative.is_absolute()
    or ".." in relative.parts
    or relative.as_posix() != relative_value
  ):
    raise BookingReferenceAcquisitionError(
      f"unsafe package-relative path: {relative_value!r}"
    )
  reservation.verify()
  return reservation.package_root / relative


def _canonical_source_digest(paths: list[Path], application_root: Path) -> str:
  digest = hashlib.sha256()
  for path in sorted(
    paths,
    key=lambda item: item.relative_to(application_root).as_posix(),
  ):
    digest.update(path.relative_to(application_root).as_posix().encode("utf-8"))
    digest.update(b"\0")
    digest.update(path.read_bytes())
    digest.update(b"\0")
  return digest.hexdigest()


def _source_provenance(source_repo_root: Path) -> dict[str, Any]:
  top_level = Path(
    _run_git(source_repo_root, "rev-parse", "--show-toplevel")
  ).resolve(strict=True)
  if os.path.normcase(str(top_level)) != os.path.normcase(str(source_repo_root)):
    raise BookingReferenceAcquisitionError(
      "--source-repo-root must name the Git worktree root exactly; "
      f"Git reported {top_level}"
    )
  if _run_git(source_repo_root, "rev-parse", "--is-inside-work-tree") != "true":
    raise BookingReferenceAcquisitionError("source path is not a Git worktree")

  actual_commit = _run_git(source_repo_root, "rev-parse", "HEAD")
  if actual_commit != HISTORICAL_REPOSITORY_COMMIT:
    raise BookingReferenceAcquisitionError(
      f"historical source HEAD {actual_commit} != {HISTORICAL_REPOSITORY_COMMIT}"
    )
  application_posix = APPLICATION_RELATIVE_PATH.as_posix()
  actual_subtree = _run_git(
    source_repo_root,
    "rev-parse",
    f"HEAD:{application_posix}",
  )
  if actual_subtree != HISTORICAL_BOOKING_SUBTREE:
    raise BookingReferenceAcquisitionError(
      f"Booking source tree {actual_subtree} != {HISTORICAL_BOOKING_SUBTREE}"
    )

  application_root = source_repo_root / APPLICATION_RELATIVE_PATH
  _assert_existing_path_has_no_links(
    application_root,
    "historical Booking application",
  )
  required_files = (
    "package.json",
    "package-lock.json",
    "src/benchmark/effects.js",
    "src/benchmark/subjects.js",
    "src/benchmark/profiles.js",
  )
  missing = [
    relative for relative in required_files
    if not (application_root / relative).is_file()
  ]
  if missing:
    raise BookingReferenceAcquisitionError(
      "historical Booking application is incomplete: " + ", ".join(missing)
    )

  status = _run_git(
    source_repo_root,
    "status",
    "--porcelain=v1",
    "--untracked-files=all",
    "--",
    application_posix,
  )
  if status:
    raise BookingReferenceAcquisitionError(
      "historical Booking application source is not clean:\n" + status
    )

  tracked_output = _run_git(
    source_repo_root,
    "ls-files",
    "-z",
    "--",
    application_posix,
  )
  tracked_relative = [item for item in tracked_output.split("\0") if item]
  tracked_paths = [source_repo_root / item for item in tracked_relative]
  if not tracked_paths or any(not path.is_file() for path in tracked_paths):
    raise BookingReferenceAcquisitionError(
      "historical Booking tracked-file inventory is empty or incomplete"
    )

  return {
    "repository_root": str(source_repo_root),
    "repository_commit": actual_commit,
    "repository_tree": _run_git(source_repo_root, "rev-parse", "HEAD^{tree}"),
    "application_source_root": application_posix,
    "application_subtree": actual_subtree,
    "tracked_file_count": len(tracked_paths),
    "canonical_content_sha256": _canonical_source_digest(
      tracked_paths,
      application_root,
    ),
    "effects_sha256": _sha256(application_root / "src/benchmark/effects.js"),
    "subjects_sha256": _sha256(application_root / "src/benchmark/subjects.js"),
    "profiles_sha256": _sha256(application_root / "src/benchmark/profiles.js"),
    "package_lock_sha256": _sha256(application_root / "package-lock.json"),
    "tracked_source_worktree_clean": True,
    "historical_case_evidence_application_subtree": HISTORICAL_BOOKING_SUBTREE,
    "historical_case_evidence_reused": False,
    "capture_source_classification": "exact-historical-booking-source",
  }


def _verify_original_v1_package() -> dict[str, str]:
  verified: dict[str, str] = {}
  for relative, expected in ORIGINAL_V1_IDENTITIES.items():
    path = ORIGINAL_V1_PACKAGE_ROOT / relative
    if path.is_symlink() or not path.is_file():
      raise BookingReferenceAcquisitionError(
        f"immutable original v1 package file is missing or unsafe: {path}"
      )
    actual = _sha256(path)
    if actual != expected:
      raise BookingReferenceAcquisitionError(
        f"immutable original v1 package identity differs for {relative}: "
        f"{actual} != {expected}"
      )
    verified[relative] = actual
  try:
    manifest = json.loads(
      (ORIGINAL_V1_PACKAGE_ROOT / "package-manifest.json").read_text(
        encoding="utf-8"
      )
    )
  except (json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise BookingReferenceAcquisitionError(
      f"immutable original v1 package manifest is invalid: {exc}"
    ) from exc
  if manifest.get("package_id") != ORIGINAL_V1_PACKAGE_ID:
    raise BookingReferenceAcquisitionError(
      "immutable original v1 package manifest has the wrong package identity"
    )
  entries = manifest.get("files")
  if not isinstance(entries, list) or manifest.get("file_count") != len(entries):
    raise BookingReferenceAcquisitionError(
      "immutable original v1 package manifest has an invalid file inventory"
    )
  declared: set[str] = set()
  canonical_lines: list[str] = []
  for index, entry in enumerate(entries):
    if not isinstance(entry, dict) or set(entry) != {"path", "sha256", "size"}:
      raise BookingReferenceAcquisitionError(
        f"immutable original v1 package manifest entry {index} is invalid"
      )
    relative_value = entry["path"]
    if not isinstance(relative_value, str):
      raise BookingReferenceAcquisitionError(
        f"immutable original v1 package path is unsafe: {relative_value!r}"
      )
    relative = Path(relative_value)
    if (
      not relative_value
      or relative.is_absolute()
      or ".." in relative.parts
      or relative.as_posix() != relative_value
      or relative_value in declared
    ):
      raise BookingReferenceAcquisitionError(
        f"immutable original v1 package path is unsafe: {relative_value!r}"
      )
    declared.add(relative_value)
    path = ORIGINAL_V1_PACKAGE_ROOT / relative
    if path.is_symlink() or not path.is_file():
      raise BookingReferenceAcquisitionError(
        f"immutable original v1 package file is missing or unsafe: {path}"
      )
    actual_size = path.stat().st_size
    actual_digest = _sha256(path)
    if actual_size != entry["size"] or actual_digest != entry["sha256"]:
      raise BookingReferenceAcquisitionError(
        f"immutable original v1 package content differs: {relative_value}"
      )
    canonical_lines.append(
      f"{relative_value}\t{entry['sha256']}\t{entry['size']}"
    )
  canonical_tree = ("\n".join(canonical_lines) + "\n").encode("utf-8")
  if (ORIGINAL_V1_PACKAGE_ROOT / "package-tree.txt").read_bytes() != canonical_tree:
    raise BookingReferenceAcquisitionError(
      "immutable original v1 package tree is not canonical"
    )
  physical = {
    path.relative_to(ORIGINAL_V1_PACKAGE_ROOT).as_posix()
    for path in ORIGINAL_V1_PACKAGE_ROOT.rglob("*")
    if path.is_file()
  }
  if any(
    path.is_symlink() or _is_link_or_junction(path)
    for path in ORIGINAL_V1_PACKAGE_ROOT.rglob("*")
  ):
    raise BookingReferenceAcquisitionError(
      "immutable original v1 package contains a symlink or junction"
    )
  if physical != declared | {"package-manifest.json", "package-tree.txt"}:
    raise BookingReferenceAcquisitionError(
      "immutable original v1 package contains missing or unexpected files"
    )
  return verified


def _run_version(command: list[str], label: str) -> str:
  try:
    result = subprocess.run(
      command,
      check=False,
      capture_output=True,
      text=True,
      timeout=30,
    )
  except (OSError, subprocess.TimeoutExpired) as exc:
    raise BookingReferenceAcquisitionError(
      f"could not inspect {label} version: {exc}"
    ) from exc
  if result.returncode != 0:
    raise BookingReferenceAcquisitionError(
      f"could not inspect {label} version: "
      f"{(result.stderr or result.stdout).strip()}"
    )
  return (result.stdout or result.stderr).strip()


def _windows_file_version(path: Path) -> str:
  if os.name != "nt":
    raise BookingReferenceAcquisitionError(
      "Windows executable version inspection requires Windows"
    )
  import ctypes
  from ctypes import wintypes

  class FixedFileInfo(ctypes.Structure):
    _fields_ = [
      ("dwSignature", wintypes.DWORD),
      ("dwStrucVersion", wintypes.DWORD),
      ("dwFileVersionMS", wintypes.DWORD),
      ("dwFileVersionLS", wintypes.DWORD),
      ("dwProductVersionMS", wintypes.DWORD),
      ("dwProductVersionLS", wintypes.DWORD),
      ("dwFileFlagsMask", wintypes.DWORD),
      ("dwFileFlags", wintypes.DWORD),
      ("dwFileOS", wintypes.DWORD),
      ("dwFileType", wintypes.DWORD),
      ("dwFileSubtype", wintypes.DWORD),
      ("dwFileDateMS", wintypes.DWORD),
      ("dwFileDateLS", wintypes.DWORD),
    ]

  version = ctypes.WinDLL("version", use_last_error=True)
  version.GetFileVersionInfoSizeW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.POINTER(wintypes.DWORD),
  ]
  version.GetFileVersionInfoSizeW.restype = wintypes.DWORD
  version.GetFileVersionInfoW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
  ]
  version.GetFileVersionInfoW.restype = wintypes.BOOL
  version.VerQueryValueW.argtypes = [
    wintypes.LPCVOID,
    wintypes.LPCWSTR,
    ctypes.POINTER(wintypes.LPVOID),
    ctypes.POINTER(wintypes.UINT),
  ]
  version.VerQueryValueW.restype = wintypes.BOOL
  size = version.GetFileVersionInfoSizeW(str(path), None)
  if not size:
    raise BookingReferenceAcquisitionError(
      f"executable has no Windows version resource: {path}"
    )
  buffer = ctypes.create_string_buffer(size)
  if not version.GetFileVersionInfoW(str(path), 0, size, buffer):
    raise BookingReferenceAcquisitionError(
      f"could not read Windows version resource: {path}"
    )
  value = ctypes.c_void_p()
  value_size = wintypes.UINT()
  if not version.VerQueryValueW(
    buffer,
    "\\",
    ctypes.byref(value),
    ctypes.byref(value_size),
  ):
    raise BookingReferenceAcquisitionError(
      f"could not query Windows executable version: {path}"
    )
  information = ctypes.cast(value, ctypes.POINTER(FixedFileInfo)).contents
  if information.dwSignature != 0xFEEF04BD:
    raise BookingReferenceAcquisitionError(
      f"invalid Windows executable version resource: {path}"
    )
  return ".".join(str(part) for part in (
    information.dwFileVersionMS >> 16,
    information.dwFileVersionMS & 0xFFFF,
    information.dwFileVersionLS >> 16,
    information.dwFileVersionLS & 0xFFFF,
  ))


def _canonical_file_inventory(
  root: Path,
  paths: list[Path],
) -> tuple[list[dict[str, Any]], str]:
  entries: list[dict[str, Any]] = []
  for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix()):
    _assert_existing_path_has_no_links(path, "dependency inventory")
    if path.is_symlink() or _is_link_or_junction(path) or not path.is_file():
      raise BookingReferenceAcquisitionError(
        f"dependency inventory contains a missing or unsafe file: {path}"
      )
    relative = path.relative_to(root).as_posix()
    entries.append({
      "path": relative,
      "sha256": _sha256(path),
      "size": path.stat().st_size,
    })
  canonical = "".join(
    f"{entry['path']}\t{entry['sha256']}\t{entry['size']}\n"
    for entry in entries
  ).encode("utf-8")
  return entries, hashlib.sha256(canonical).hexdigest()


def _directory_tree_provenance(root: Path) -> dict[str, Any]:
  resolved = root.resolve(strict=True)
  files = [path for path in resolved.rglob("*") if path.is_file()]
  entries, tree_sha256 = _canonical_file_inventory(resolved, files)
  return {
    "root": str(resolved),
    "file_count": len(entries),
    "canonical_tree_sha256": tree_sha256,
    "files": entries,
  }


def _resolve_locked_node_package(
  packages: dict[str, Any],
  parent_lock_path: str,
  dependency_name: str,
) -> str | None:
  name = PurePosixPath(dependency_name)
  if (
    name.is_absolute()
    or ".." in name.parts
    or len(name.parts) not in (1, 2)
    or (len(name.parts) == 2 and not name.parts[0].startswith("@"))
  ):
    raise BookingReferenceAcquisitionError(
      f"package-lock.json contains an unsafe dependency name: {dependency_name!r}"
    )
  scope = parent_lock_path
  while True:
    candidate = (
      f"{scope}/node_modules/{dependency_name}"
      if scope
      else f"node_modules/{dependency_name}"
    )
    if candidate in packages:
      return candidate
    marker = scope.rfind("/node_modules/")
    if marker >= 0:
      scope = scope[:marker]
    elif scope:
      scope = ""
    else:
      return None


def _installed_node_package_provenance(
  application_root: Path,
  packages: dict[str, Any],
  lock_path: str,
  expected_name: str,
) -> dict[str, Any]:
  relative = PurePosixPath(lock_path)
  if (
    relative.is_absolute()
    or ".." in relative.parts
    or not relative.parts
    or relative.parts[0] != "node_modules"
  ):
    raise BookingReferenceAcquisitionError(
      f"package-lock.json contains an unsafe package path: {lock_path!r}"
    )
  lock_entry = packages.get(lock_path)
  if not isinstance(lock_entry, dict):
    raise BookingReferenceAcquisitionError(
      f"package-lock.json is missing package metadata for {lock_path}"
    )
  package_root = application_root.joinpath(*relative.parts)
  manifest_path = package_root / "package.json"
  if not manifest_path.is_file():
    raise BookingReferenceAcquisitionError(
      f"installed runtime package is unavailable: {package_root}"
    )
  try:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
  except (json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise BookingReferenceAcquisitionError(
      f"installed runtime package manifest is invalid for {expected_name}: {exc}"
    ) from exc
  installed_name = manifest.get("name")
  installed_version = manifest.get("version")
  locked_version = lock_entry.get("version")
  if installed_name != expected_name or installed_version != locked_version:
    raise BookingReferenceAcquisitionError(
      "installed runtime package does not match package-lock.json: "
      f"{expected_name} at {lock_path}"
    )
  tree = _directory_tree_provenance(package_root)
  return {
    "name": expected_name,
    "version": installed_version,
    "lockfile_path": lock_path,
    "lockfile_resolved": lock_entry.get("resolved"),
    "lockfile_integrity": lock_entry.get("integrity"),
    "installed_location": str(package_root.resolve(strict=True)),
    "package_manifest": _file_identity(manifest_path),
    "installed_file_count": tree["file_count"],
    "installed_package_tree_sha256": tree["canonical_tree_sha256"],
    "installed_files": tree["files"],
  }


def _vite_runtime_provenance(
  application_root: Path,
  lock_data: dict[str, Any],
  package_lock: Path,
) -> dict[str, Any]:
  packages = lock_data.get("packages")
  if not isinstance(packages, dict) or "node_modules/vite" not in packages:
    raise BookingReferenceAcquisitionError(
      "package-lock.json does not contain the installed Vite package"
    )

  pending: list[tuple[str, str]] = [("node_modules/vite", "vite")]
  visited: dict[str, dict[str, Any]] = {}
  while pending:
    lock_path, package_name = pending.pop(0)
    if lock_path in visited:
      continue
    lock_entry = packages[lock_path]
    package_root = application_root.joinpath(*PurePosixPath(lock_path).parts)
    if not package_root.is_dir():
      raise BookingReferenceAcquisitionError(
        f"required installed runtime package is unavailable: {package_name}"
      )
    visited[lock_path] = _installed_node_package_provenance(
      application_root,
      packages,
      lock_path,
      package_name,
    )

    required = lock_entry.get("dependencies", {})
    optional = lock_entry.get("optionalDependencies", {})
    peers = lock_entry.get("peerDependencies", {})
    peer_meta = lock_entry.get("peerDependenciesMeta", {})
    for field_name, value in (
      ("dependencies", required),
      ("optionalDependencies", optional),
      ("peerDependencies", peers),
      ("peerDependenciesMeta", peer_meta),
    ):
      if not isinstance(value, dict):
        raise BookingReferenceAcquisitionError(
          f"package-lock.json has invalid {field_name} for {lock_path}"
        )
    dependency_names = sorted(set(required) | set(optional) | set(peers))
    for dependency_name in dependency_names:
      resolved = _resolve_locked_node_package(
        packages,
        lock_path,
        dependency_name,
      )
      is_optional = dependency_name in optional or bool(
        peer_meta.get(dependency_name, {}).get("optional")
      )
      if resolved is None:
        if is_optional:
          continue
        raise BookingReferenceAcquisitionError(
          "package-lock.json cannot resolve required runtime dependency "
          f"{dependency_name!r} from {lock_path}"
        )
      dependency_root = application_root.joinpath(
        *PurePosixPath(resolved).parts
      )
      if not dependency_root.is_dir():
        if is_optional:
          continue
        raise BookingReferenceAcquisitionError(
          f"required installed runtime dependency is unavailable: {dependency_name}"
        )
      pending.append((resolved, dependency_name))

  records = [visited[path] for path in sorted(visited)]
  vite = visited["node_modules/vite"]
  dependencies = [
    record for record in records
    if record["lockfile_path"] != "node_modules/vite"
  ]
  canonical = "".join(
    f"{record['lockfile_path']}\t{record['name']}\t{record['version']}\t"
    f"{record['installed_package_tree_sha256']}\n"
    for record in records
  ).encode("utf-8")
  return {
    "schema_version": "vite-installed-runtime-closure-v1",
    "lockfile": _file_identity(package_lock),
    "vite_package": vite,
    "runtime_dependency_count": len(dependencies),
    "runtime_dependencies": dependencies,
    "runtime_closure_sha256": hashlib.sha256(canonical).hexdigest(),
  }


def _distribution_provenance(
  distribution_name: str,
  imported_modules: tuple[str, ...],
) -> dict[str, Any]:
  try:
    distribution = importlib.metadata.distribution(distribution_name)
  except importlib.metadata.PackageNotFoundError as exc:
    raise BookingReferenceAcquisitionError(
      f"required Python distribution is unavailable: {distribution_name}"
    ) from exc
  distribution_files = list(distribution.files or ())
  distribution_root = Path(distribution.locate_file("")).resolve(strict=True)
  files = [
    Path(distribution.locate_file(relative)).resolve(strict=True)
    for relative in distribution_files
    if "__pycache__" not in Path(relative).parts
    and Path(distribution.locate_file(relative)).is_file()
  ]
  if not files:
    raise BookingReferenceAcquisitionError(
      f"Python distribution has no verifiable files: {distribution_name}"
    )
  root = Path(os.path.commonpath([str(path) for path in files]))
  if root.is_file():
    root = root.parent
  entries, tree_sha256 = _canonical_file_inventory(root, files)
  modules: list[dict[str, Any]] = []
  for module_name in imported_modules:
    try:
      spec = importlib.util.find_spec(module_name)
    except (ImportError, ModuleNotFoundError, ValueError) as exc:
      raise BookingReferenceAcquisitionError(
        f"required Python module is unavailable: {module_name}"
      ) from exc
    if spec is None or spec.origin is None:
      raise BookingReferenceAcquisitionError(
        f"required Python module is unavailable: {module_name}"
      )
    modules.append({"module": module_name, **_file_identity(Path(spec.origin))})
  return {
    "distribution": distribution_name,
    "version": distribution.version,
    "installation_root": str(distribution_root),
    "inventory_root": str(root),
    "file_count": len(entries),
    "canonical_tree_sha256": tree_sha256,
    "files": entries,
    "imported_modules": modules,
  }


def _dependency_provenance(application_root: Path) -> dict[str, Any]:
  package_json = application_root / "package.json"
  package_lock = application_root / "package-lock.json"
  vite = application_root / "node_modules/vite/bin/vite.js"
  vite_package_json = application_root / "node_modules/vite/package.json"
  required = (package_json, package_lock, vite, vite_package_json)
  missing = [str(path) for path in required if not path.is_file()]
  if missing:
    raise BookingReferenceAcquisitionError(
      "required frontend dependency is unavailable: " + ", ".join(missing)
    )

  node = shutil.which("node")
  if not node:
    raise BookingReferenceAcquisitionError("required Node.js executable is unavailable")
  node_invocation = Path(os.path.abspath(node))
  node_target = node_invocation.resolve(strict=True)
  node_identity = _file_identity(node_target)
  node_identity["invocation_path"] = str(node_invocation)
  node_identity["resolved_invocation_path"] = str(node_target)
  node_identity["version"] = _run_version(
    [node_identity["path"], "--version"],
    "Node.js",
  )

  try:
    lock_data = json.loads(package_lock.read_text(encoding="utf-8"))
    vite_data = json.loads(vite_package_json.read_text(encoding="utf-8"))
  except (json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise BookingReferenceAcquisitionError(
      f"could not parse frontend dependency metadata: {exc}"
    ) from exc
  locked_vite = (
    lock_data.get("packages", {})
    .get("node_modules/vite", {})
    .get("version")
  )
  installed_vite = vite_data.get("version")
  if not locked_vite or installed_vite != locked_vite:
    raise BookingReferenceAcquisitionError(
      "installed Vite version does not match package-lock.json"
    )
  vite_runtime = _vite_runtime_provenance(
    application_root,
    lock_data,
    package_lock,
  )
  if vite_runtime["vite_package"]["version"] != installed_vite:
    raise BookingReferenceAcquisitionError(
      "installed Vite package-tree identity has the wrong version"
    )

  playwright = _distribution_provenance(
    "playwright",
    (
      "playwright",
      "playwright.async_api",
      "playwright.sync_api",
      "playwright._impl._driver",
    ),
  )
  pillow = _distribution_provenance(
    "Pillow",
    ("PIL", "PIL.Image"),
  )
  try:
    from playwright._impl._driver import compute_driver_executable
    from playwright.sync_api import sync_playwright

    driver_node_value, driver_cli_value = compute_driver_executable()
    driver_node = _file_identity(Path(driver_node_value))
    driver_cli = _file_identity(Path(driver_cli_value))
    with sync_playwright() as manager:
      chromium = Path(manager.chromium.executable_path)
  except Exception as exc:
    raise BookingReferenceAcquisitionError(
      f"could not inspect the Playwright runtime installation: {exc}"
    ) from exc
  chromium_identity = _file_identity(chromium)
  if os.name == "nt":
    chromium_identity["version"] = _windows_file_version(chromium.resolve())
  else:
    chromium_identity["version"] = _run_version(
      [chromium_identity["path"], "--version"],
      "Chromium",
    )
  chromium_root = chromium.resolve(strict=True).parents[1]

  return {
    "schema_version": "booking-acquisition-dependency-provenance-v3",
    "complete": True,
    "python": {
      **_file_identity(Path(sys.executable)),
      "version": sys.version,
      "implementation": sys.implementation.name,
      "dependency_lock": {
        "available": False,
        "reason": "repository has no Python dependency lockfile",
      },
      "distributions": [playwright, pillow],
    },
    "node": node_identity,
    "npm": {"invoked": False},
    "frontend": {
      "package_json": _file_identity(package_json),
      "package_lock": _file_identity(package_lock),
      "vite": {
        **_file_identity(vite),
        "version": installed_vite,
        "package_manifest": _file_identity(vite_package_json),
        "lockfile_version": locked_vite,
        "lockfile": vite_runtime["lockfile"],
        "installed_package": vite_runtime["vite_package"],
        "runtime_dependency_count": vite_runtime["runtime_dependency_count"],
        "runtime_dependencies": vite_runtime["runtime_dependencies"],
        "runtime_closure_sha256": vite_runtime["runtime_closure_sha256"],
      },
    },
    "playwright_runtime": {
      "driver_node": driver_node,
      "driver_cli": driver_cli,
    },
    "chromium": {
      **chromium_identity,
      "installation_id": chromium_root.name,
      "installation": _directory_tree_provenance(chromium_root),
    },
  }


def preflight(
  source_repo_root: str | os.PathLike[str],
  output_package_root: str | os.PathLike[str],
  *,
  dependency_checker: Callable[[Path], dict[str, Any]] = _dependency_provenance,
  tooling_checker: Callable[[], dict[str, Any]] | None = None,
  original_package_checker: Callable[[], dict[str, str]] = (
    _verify_original_v1_package
  ),
) -> AcquisitionPreflight:
  """Validate every source and destination input without writing any files."""
  source = _validate_source_root(source_repo_root)
  output = _validate_output_root(
    output_package_root,
    source_repo_root=source,
  )
  provenance = _source_provenance(source)
  application_root = source / APPLICATION_RELATIVE_PATH
  dependencies = dependency_checker(application_root)
  tooling = (tooling_checker or _tooling_provenance)()
  original_package_checker()
  workspace_acl = _protected_workspace_acl(output.parent)
  return AcquisitionPreflight(
    source_repo_root=source,
    application_root=application_root,
    output_package_root=output,
    output_parent_identity=_directory_identity(output.parent),
    output_workspace_acl=workspace_acl,
    source_provenance=provenance,
    dependency_provenance=dependencies,
    tooling_provenance=tooling,
  )


def acquisition_recipes() -> list[dict[str, Any]]:
  review_source = {
    "runner_state": "review",
    "focused_state": "review-matching-context-source",
    "route": "/review",
    "canonical_state": "BS-S004",
    "h1": "Review appointment",
    "action_path": [
      "complete clean Consultation booking for June 16, 2026 at 09:00",
      "enter Jordan Lee contact details",
      "reach Review",
    ],
  }
  review_invariant = {
    "dom_facts": [{
      "path": "testid:route-review>div[0]>h1[0]>#text[0]",
      "field": "text",
      "value": "Review appointment",
    }],
    "ax_fragments": ['  - heading "Review appointment" [level=1]'],
  }
  recipes = [
    {
      "workflow_selector": "booking-bs-sem-115-clean-schedule",
      "reference_id": "booking-bs-sem-115-clean-schedule-historical-v2",
      "case_id": "bs-sem-115",
      "application": "booking-scheduler",
      "clean_profile": BOOKING_CLEAN_PROFILE,
      "contract": "../contracts/bs-sem-115.json",
      "requires_contract_declaration": False,
      "output_subdir": "booking-bs-sem-115-clean-schedule-historical-v2",
      "contract_invariant": "clean",
      "source": dict(review_source),
      "trigger": {
        "data_testid": "change-appointment",
        "text": "Change appointment",
        "action_text": "Change appointment",
      },
      "destination": {
        "focused_state": "schedule-matching-context-destination",
        "route": "/schedule",
        "canonical_state": "BS-S002",
        "url": "/schedule",
        "h1": "Schedule appointment",
        "waits": [{"type": "url_contains", "value": "/schedule"}],
        "dom_assertions": [
          {"selector": '[data-testid="summary-service"]', "text": CANONICAL_SERVICE_NAME},
          {"selector": '[data-testid="schedule-date-input"]', "attribute": "value", "value": CANONICAL_DATE},
          {"selector": '[data-testid="slot-button-0900"]', "attribute": "aria-pressed", "value": "true"},
          {"selector": '[data-testid="summary-slot"]', "text": CANONICAL_TIME},
        ],
      },
      "source_invariant": dict(review_invariant),
      "reference_invariant": {
        "dom_facts": [{
          "path": "testid:route-schedule>div[0]>h1[0]>#text[0]",
          "field": "text",
          "value": "Schedule appointment",
        }],
        "ax_fragments": ['  - heading "Schedule appointment" [level=1]'],
      },
      "contract_binding": {
        "dom_fact_paths": ["testid:route-schedule>div[0]>h1[0]>#text[0]"],
        "ax_fragments": ['  - heading "Schedule appointment" [level=1]'],
      },
      "independent_workflow": [
        "complete the retained clean workflow to Review",
        "activate Change appointment",
        "observe /schedule with the retained date and 09:00 slot",
      ],
    },
    {
      "workflow_selector": "booking-bs-sem-115-clean-services",
      "reference_id": "booking-bs-sem-115-clean-services-historical-v2",
      "case_id": "bs-sem-115",
      "application": "booking-scheduler",
      "clean_profile": BOOKING_CLEAN_PROFILE,
      "contract": "../contracts/bs-sem-115.json",
      "requires_contract_declaration": False,
      "output_subdir": "booking-bs-sem-115-clean-services-historical-v2",
      "contract_invariant": "seeded",
      "source": dict(review_source),
      "trigger": {
        "data_testid": "change-service",
        "text": "Change service",
        "action_text": "Change service",
      },
      "destination": {
        "focused_state": "services-matching-context-destination",
        "route": "/services",
        "canonical_state": "BS-S001",
        "url": "/services",
        "h1": "Select service",
        "waits": [{"type": "url_contains", "value": "/services"}],
        "dom_assertions": [
          {"selector": f'[data-testid="service-radio-{CANONICAL_SERVICE_ID}"]', "attribute": "checked", "value": ""},
          {"selector": '[data-testid="summary-service"]', "text": CANONICAL_SERVICE_NAME},
          {"selector": '[data-testid="summary-date"]', "text": CANONICAL_DATE_LABEL},
          {"selector": '[data-testid="summary-slot"]', "text": CANONICAL_TIME},
        ],
      },
      "source_invariant": dict(review_invariant),
      "reference_invariant": {
        "dom_facts": [{
          "path": "testid:route-services>div[0]>h1[0]>#text[0]",
          "field": "text",
          "value": "Select service",
        }],
        "ax_fragments": ['  - heading "Select service" [level=1]'],
      },
      "contract_binding": {
        "dom_fact_paths": ["testid:route-services>div[0]>h1[0]>#text[0]"],
        "ax_fragments": ['  - heading "Select service" [level=1]'],
      },
      "independent_workflow": [
        "complete the retained clean workflow to Review",
        "activate Change service",
        "observe /services with all retained booking context",
      ],
    },
    {
      "workflow_selector": "booking-bs-sem-124-clean-confirmation",
      "reference_id": "booking-bs-sem-124-clean-confirmation-historical-v2",
      "case_id": "bs-sem-124",
      "application": "booking-scheduler",
      "clean_profile": BOOKING_CLEAN_PROFILE,
      "contract": "../contracts/bs-sem-124.json",
      "requires_contract_declaration": False,
      "output_subdir": "booking-bs-sem-124-clean-confirmation-historical-v2",
      "contract_invariant": "clean",
      "source": dict(review_source),
      "trigger": {
        "data_testid": "confirm-booking",
        "text": "Confirm booking",
        "action_text": "Confirm booking",
      },
      "destination": {
        "focused_state": "confirmation-matching-context-destination",
        "route": "/confirmation",
        "canonical_state": None,
        "url": "/confirmation",
        "h1": "Booking confirmed",
        "waits": [{"type": "url_contains", "value": "/confirmation"}],
        "dom_assertions": [
          {"selector": '[data-testid="confirmation-reference"]', "text": CANONICAL_CONFIRMATION_REFERENCE},
        ],
      },
      "source_invariant": dict(review_invariant),
      "reference_invariant": {
        "dom_facts": [{
          "path": "testid:route-confirmation>div[0]>h1[0]>#text[0]",
          "field": "text",
          "value": "Booking confirmed",
        }],
        "ax_fragments": ['  - heading "Booking confirmed" [level=1]'],
      },
      "contract_binding": {
        "dom_fact_paths": ["testid:route-confirmation>div[0]>h1[0]>#text[0]"],
        "ax_fragments": ['  - heading "Booking confirmed" [level=1]'],
      },
      "independent_workflow": [
        "complete the retained clean workflow to Review",
        "activate Confirm booking",
        "observe the retained historical /confirmation state",
      ],
    },
    {
      "workflow_selector": "booking-bs-sem-124-clean-details",
      "reference_id": "booking-bs-sem-124-clean-details-historical-v2",
      "case_id": "bs-sem-124",
      "application": "booking-scheduler",
      "clean_profile": BOOKING_CLEAN_PROFILE,
      "contract": "../contracts/bs-sem-124.json",
      "requires_contract_declaration": False,
      "output_subdir": "booking-bs-sem-124-clean-details-historical-v2",
      "contract_invariant": "seeded",
      "source": dict(review_source),
      "trigger": {
        "data_testid": "edit-details",
        "text": "Edit details",
        "action_text": "Edit details",
      },
      "destination": {
        "focused_state": "details-matching-context-destination",
        "route": "/details",
        "canonical_state": "BS-S003",
        "url": "/details",
        "h1": "Booking details",
        "waits": [{"type": "url_contains", "value": "/details"}],
        "dom_assertions": [
          {"selector": '[data-testid="details-full-name"]', "attribute": "value", "value": CANONICAL_CUSTOMER_NAME},
          {"selector": '[data-testid="details-email"]', "attribute": "value", "value": CANONICAL_CUSTOMER_EMAIL},
          {"selector": '[data-testid="details-phone"]', "attribute": "value", "value": CANONICAL_CUSTOMER_PHONE},
          {"selector": '[data-testid="summary-date"]', "text": CANONICAL_DATE_LABEL},
          {"selector": '[data-testid="summary-slot"]', "text": CANONICAL_TIME},
        ],
      },
      "source_invariant": dict(review_invariant),
      "reference_invariant": {
        "dom_facts": [{
          "path": "testid:route-details>div[0]>h1[0]>#text[0]",
          "field": "text",
          "value": "Booking details",
        }],
        "ax_fragments": ['  - heading "Booking details" [level=1]'],
      },
      "contract_binding": {
        "dom_fact_paths": ["testid:route-details>div[0]>h1[0]>#text[0]"],
        "ax_fragments": ['  - heading "Booking details" [level=1]'],
      },
      "independent_workflow": [
        "complete the retained clean workflow to Review",
        "activate Edit details",
        "observe /details with the retained customer fields",
      ],
    },
  ]
  _validate_recipe_identities(recipes)
  return recipes


def _validate_recipe_identities(recipes: list[dict[str, Any]]) -> None:
  selectors = [recipe.get("workflow_selector") for recipe in recipes]
  reference_ids = [recipe.get("reference_id") for recipe in recipes]
  output_subdirs = [recipe.get("output_subdir") for recipe in recipes]
  if len(recipes) != len(V2_REFERENCE_IDENTITIES):
    raise BookingReferenceAcquisitionError(
      "matching-context recipe inventory is incomplete"
    )
  if len(set(selectors)) != len(selectors):
    raise BookingReferenceAcquisitionError("workflow selectors must be unique")
  if len(set(reference_ids)) != len(reference_ids):
    raise BookingReferenceAcquisitionError("v2 reference ids must be unique")
  if len(set(output_subdirs)) != len(output_subdirs):
    raise BookingReferenceAcquisitionError("v2 output directories must be unique")
  for recipe in recipes:
    selector = recipe.get("workflow_selector")
    expected_reference = V2_REFERENCE_IDENTITIES.get(selector)
    if expected_reference is None:
      raise BookingReferenceAcquisitionError(
        f"unknown matching-context workflow selector: {selector!r}"
      )
    if recipe.get("reference_id") != expected_reference:
      raise BookingReferenceAcquisitionError(
        f"workflow {selector} is bound to the wrong v2 reference id"
      )
    if recipe.get("output_subdir") != expected_reference:
      raise BookingReferenceAcquisitionError(
        f"workflow {selector} is bound to the wrong output directory"
      )
    if expected_reference in V1_REFERENCE_IDS or selector == expected_reference:
      raise BookingReferenceAcquisitionError(
        f"workflow {selector} reuses an existing reference identity"
      )


def _tooling_provenance() -> dict[str, Any]:
  status = _run_git(
    TOOL_REPOSITORY_ROOT,
    "status",
    "--porcelain=v1",
    "--untracked-files=all",
    "--",
    *REPOSITORY_TOOL_PATHS,
  )
  if status:
    raise BookingReferenceAcquisitionError(
      "acquisition tooling is not committed and clean:\n" + status
    )
  files: list[dict[str, Any]] = []
  for relative in REPOSITORY_TOOL_PATHS:
    path = TOOL_REPOSITORY_ROOT / relative
    if not path.is_file() or path.is_symlink() or _is_link_or_junction(path):
      raise BookingReferenceAcquisitionError(
        f"required acquisition tooling is missing or unsafe: {relative}"
      )
    _run_git(
      TOOL_REPOSITORY_ROOT,
      "ls-files",
      "--error-unmatch",
      "--",
      relative,
    )
    head_blob = _run_git(
      TOOL_REPOSITORY_ROOT,
      "rev-parse",
      f"HEAD:{relative}",
    )
    live_blob = _run_git(
      TOOL_REPOSITORY_ROOT,
      "hash-object",
      "--",
      relative,
    )
    if live_blob != head_blob:
      raise BookingReferenceAcquisitionError(
        f"acquisition tooling differs from committed HEAD: {relative}"
      )
    tree_row = _run_git(
      TOOL_REPOSITORY_ROOT,
      "ls-tree",
      "HEAD",
      "--",
      relative,
    )
    try:
      metadata, listed_path = tree_row.split("\t", 1)
      mode, object_type, listed_blob = metadata.split()
    except ValueError as exc:
      raise BookingReferenceAcquisitionError(
        f"could not parse committed tooling identity: {relative}"
      ) from exc
    if (
      listed_path != relative
      or object_type != "blob"
      or listed_blob != head_blob
    ):
      raise BookingReferenceAcquisitionError(
        f"committed tooling tree entry is inconsistent: {relative}"
      )
    committed_bytes = _run_git_bytes(
      TOOL_REPOSITORY_ROOT,
      "cat-file",
      "blob",
      head_blob,
    )
    committed_sha256 = hashlib.sha256(committed_bytes).hexdigest()
    working_sha256 = _sha256(path)
    if working_sha256 != committed_sha256:
      raise BookingReferenceAcquisitionError(
        f"acquisition tooling SHA-256 differs from committed HEAD: {relative}"
      )
    files.append({
      "path": relative,
      "mode": mode,
      "git_blob": head_blob,
      "sha256": working_sha256,
      "committed_sha256": committed_sha256,
      "working_tree_matches_committed": True,
    })

  module_origins: list[dict[str, str]] = []
  for module_name, relative in REPOSITORY_MODULE_ORIGINS.items():
    try:
      spec = importlib.util.find_spec(module_name)
    except (ImportError, ModuleNotFoundError, ValueError) as exc:
      raise BookingReferenceAcquisitionError(
        f"could not resolve repository module {module_name}: {exc}"
      ) from exc
    expected = (TOOL_REPOSITORY_ROOT / relative).resolve(strict=True)
    if spec is None or spec.origin is None:
      raise BookingReferenceAcquisitionError(
        f"repository module cannot be resolved: {module_name}"
      )
    actual = Path(spec.origin).resolve(strict=True)
    if os.path.normcase(str(actual)) != os.path.normcase(str(expected)):
      raise BookingReferenceAcquisitionError(
        f"repository module is shadowed: {module_name} -> {actual}"
      )
    module_origins.append({
      "module": module_name,
      "path": relative,
    })
  return {
    "schema_version": "booking-acquisition-repository-tooling-v2",
    "complete": True,
    "repository_root": str(TOOL_REPOSITORY_ROOT),
    "repository_commit": _run_git(TOOL_REPOSITORY_ROOT, "rev-parse", "HEAD"),
    "repository_tree": _run_git(TOOL_REPOSITORY_ROOT, "rev-parse", "HEAD^{tree}"),
    "files": files,
    "module_origins": module_origins,
  }


def _run_build(application_root: Path, build_root: Path, node: str, vite: str) -> None:
  command = [
    node,
    vite,
    "build",
    "--outDir",
    str(build_root),
    "--emptyOutDir",
    "--configLoader",
    "runner",
  ]
  try:
    result = subprocess.run(
      command,
      cwd=application_root,
      check=False,
      capture_output=True,
      text=True,
      timeout=BUILD_TIMEOUT_SECONDS,
    )
  except subprocess.TimeoutExpired as exc:
    raise BookingReferenceAcquisitionError(
      f"historical Booking build timed out: {exc}"
    ) from exc
  if result.returncode != 0:
    raise BookingReferenceAcquisitionError(
      "historical Booking build failed with exit code "
      f"{result.returncode}\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )


@contextmanager
def _open_historical_booking_spa(
  preflight_result: AcquisitionPreflight,
) -> Iterator[HistoricalSpaProcess]:
  from scripts.benchmarks.booking.spa_process import (
    _close_preview_output,
    find_free_port,
    stop_process,
    wait_for_preview,
  )

  runtime_root = preflight_result.output_package_root / ".runtime"
  build_root = runtime_root / "build"
  runtime_root.mkdir(parents=True, exist_ok=False)
  dependencies = preflight_result.dependency_provenance
  process: subprocess.Popen[str] | None = None
  stdout_capture = None
  stderr_capture = None
  primary_error: BaseException | None = None
  try:
    _run_build(
      preflight_result.application_root,
      build_root,
      dependencies["node"]["path"],
      dependencies["frontend"]["vite"]["path"],
    )
    port = find_free_port()
    stdout_capture = (runtime_root / "preview.stdout.log").open(
      "w+",
      encoding="utf-8",
    )
    stderr_capture = (runtime_root / "preview.stderr.log").open(
      "w+",
      encoding="utf-8",
    )
    process = subprocess.Popen(
      [
        dependencies["node"]["path"],
        dependencies["frontend"]["vite"]["path"],
        "preview",
        "--outDir",
        str(build_root),
        "--host",
        BOOKING_HOST,
        "--port",
        str(port),
        "--strictPort",
        "--configLoader",
        "runner",
      ],
      cwd=preflight_result.application_root,
      text=True,
      stdout=stdout_capture,
      stderr=stderr_capture,
    )
    setattr(process, "_booking_preview_stdout", stdout_capture)
    setattr(process, "_booking_preview_stderr", stderr_capture)
    base_url = f"http://{BOOKING_HOST}:{port}"
    wait_for_preview(process, f"{base_url}/services")
    yield HistoricalSpaProcess(process=process, base_url=base_url, port=port)
  except BaseException as exc:
    primary_error = exc
    raise
  finally:
    cleanup_error: Exception | None = None
    if process is not None:
      try:
        stop_process(process)
      except Exception as exc:
        cleanup_error = exc
      try:
        _close_preview_output(process)
      except Exception as exc:
        if cleanup_error is None:
          cleanup_error = exc
        else:
          cleanup_error.add_note(f"preview-output cleanup also failed: {exc}")
    else:
      if stdout_capture is not None:
        stdout_capture.close()
      if stderr_capture is not None:
        stderr_capture.close()
    try:
      shutil.rmtree(runtime_root)
    except Exception as exc:
      if cleanup_error is None:
        cleanup_error = exc
      else:
        cleanup_error.add_note(f"runtime cleanup also failed: {exc}")
    if cleanup_error is not None:
      if primary_error is None:
        raise cleanup_error
      primary_error.add_note(f"historical preview cleanup also failed: {cleanup_error}")


@asynccontextmanager
async def _open_booking_clean_run(
  browser: Any,
  base_url: str,
  recipe: dict[str, Any],
  **_: Any,
):
  from scripts.benchmarks.booking.runner import open_booking_run

  async with open_booking_run(
    browser,
    base_url=base_url,
    profile=BOOKING_CLEAN_PROFILE,
    target_state=recipe["source"]["runner_state"],
  ) as run:
    yield run


def _augment_capture(
  run_dir: Path,
  recipe: dict[str, Any],
  preflight_result: AcquisitionPreflight,
  complete_provenance: dict[str, Any],
  base_url: str,
) -> None:
  capture_path = run_dir / "reference_capture.json"
  capture = json.loads(capture_path.read_text(encoding="utf-8"))
  graph = json.loads((run_dir / "graph.json").read_text(encoding="utf-8"))
  source_node, destination_node = graph["nodes"]
  capture["contract_invariant"] = recipe["contract_invariant"]
  capture["booking_reference_acquisition"] = {
    "schema_version": "booking-historical-reference-acquisition-v2",
    "application_profile": BOOKING_CLEAN_PROFILE,
    "source_runner_state": recipe["source"]["runner_state"],
    "independent_workflow": recipe["independent_workflow"],
    "reached_source_route": source_node["route"],
    "observed_destination_route": destination_node["route"],
    "verified_preview_origin": base_url,
    "actual_source_url": source_node["url"],
    "actual_destination_url": destination_node["url"],
    "separate_from_case_validation_runs": True,
    "case_artifacts_copied": False,
    "source_and_tooling": complete_provenance,
  }
  _write_json(capture_path, capture)
  metadata_path = run_dir / "run_metadata.json"
  metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
  metadata["source_script"] = DRIVER_PACKAGE_PATH
  _write_json(metadata_path, metadata)


def _chromium_launch_options(
  dependency_provenance: dict[str, Any],
) -> dict[str, Any]:
  expected = dependency_provenance.get("chromium")
  if not isinstance(expected, dict) or not expected.get("path"):
    raise BookingReferenceAcquisitionError(
      "verified Chromium executable provenance is unavailable"
    )
  actual = _file_identity(Path(expected["path"]))
  for field in ("path", "sha256", "size"):
    if actual[field] != expected.get(field):
      raise BookingReferenceAcquisitionError(
        "verified Chromium executable changed before browser launch"
      )
  installation = expected.get("installation")
  if not isinstance(installation, dict) or not installation.get("root"):
    raise BookingReferenceAcquisitionError(
      "verified Chromium installation provenance is unavailable"
    )
  current_installation = _directory_tree_provenance(Path(installation["root"]))
  if (
    current_installation["file_count"] != installation.get("file_count")
    or current_installation["canonical_tree_sha256"]
    != installation.get("canonical_tree_sha256")
  ):
    raise BookingReferenceAcquisitionError(
      "verified Chromium installation changed before browser launch"
    )
  return {
    "headless": True,
    "executable_path": actual["path"],
  }


async def _capture(
  base_url: str,
  reference_root: Path,
  recipes: list[dict[str, Any]],
  dependency_provenance: dict[str, Any],
) -> None:
  from playwright.async_api import async_playwright
  from extension.tools import graph_references

  original_open = graph_references._open_clean_run
  graph_references._open_clean_run = _open_booking_clean_run
  try:
    async with async_playwright() as manager:
      browser = await manager.chromium.launch(
        **_chromium_launch_options(dependency_provenance)
      )
      try:
        for recipe in recipes:
          await graph_references._capture_recipe(
            browser,
            base_url,
            reference_root,
            recipe,
          )
      finally:
        await browser.close()
  finally:
    graph_references._open_clean_run = original_open


def _package_files(package_root: Path) -> list[dict[str, Any]]:
  excluded = {"package-manifest.json", "package-tree.txt"}
  entries: list[dict[str, Any]] = []
  paths = sorted(
    package_root.rglob("*"),
    key=lambda path: path.relative_to(package_root).as_posix(),
  )
  for path in paths:
    if path.is_symlink() or _is_link_or_junction(path):
      raise BookingReferenceAcquisitionError(
        f"package contains a symlink or junction: {path}"
      )
    if not path.is_file():
      continue
    relative = path.relative_to(package_root).as_posix()
    if relative in excluded:
      continue
    entries.append({
      "path": relative,
      "sha256": _sha256(path),
      "size": path.stat().st_size,
    })
  return entries


def _seal_package(
  package_root: Path,
  *,
  recipes: list[dict[str, Any]],
  source_provenance: dict[str, Any],
  tooling_provenance: dict[str, Any],
) -> dict[str, Any]:
  driver_source = Path(__file__).resolve()
  driver_copy = package_root / DRIVER_PACKAGE_PATH
  legacy_driver_copy = package_root / "payload/booking_reference_acquisition.py"
  provenance_path = package_root / TOOLING_PROVENANCE_PACKAGE_PATH
  if legacy_driver_copy.exists():
    raise BookingReferenceAcquisitionError(
      "package contains the obsolete v2 driver path"
    )
  if not driver_copy.is_file() or driver_copy.read_bytes() != driver_source.read_bytes():
    raise BookingReferenceAcquisitionError(
      "packaged acquisition driver is missing or differs from maintained source"
    )
  if not provenance_path.is_file():
    raise BookingReferenceAcquisitionError(
      "package tooling provenance record is missing"
    )
  files = _package_files(package_root)
  canonical_tree = "".join(
    f"{entry['path']}\t{entry['sha256']}\t{entry['size']}\n"
    for entry in files
  ).encode("utf-8")
  tree_sha256 = hashlib.sha256(canonical_tree).hexdigest()
  (package_root / "package-tree.txt").write_bytes(canonical_tree)
  manifest = {
    "schema_version": PACKAGE_SCHEMA_VERSION,
    "status": "ACQUIRED_PENDING_TECHNICAL_CHECK",
    "package_id": package_root.name,
    "source_repository_commit": source_provenance["repository_commit"],
    "source_repository_tree": source_provenance["repository_tree"],
    "source_application_subtree": source_provenance["application_subtree"],
    "tooling_repository_commit": tooling_provenance["repository_commit"],
    "tooling_repository_tree": tooling_provenance["repository_tree"],
    "repository_tooling_files": tooling_provenance.get("files", []),
    "acquisition_driver": {
      "path": DRIVER_PACKAGE_PATH,
      "sha256": _sha256(driver_copy),
    },
    "tooling_provenance": {
      "path": TOOLING_PROVENANCE_PACKAGE_PATH,
      "sha256": _sha256(provenance_path),
    },
    "reference_count": len(recipes),
    "reference_ids": [recipe["reference_id"] for recipe in recipes],
    "file_count": len(files),
    "package_tree_sha256": tree_sha256,
    "files": files,
    "lifecycle": {
      "browser_acquisition_completed": True,
      "technical_validation_completed": False,
      "independent_review_completed": False,
      "authoritative_approval_created": False,
      "production_loader_binding_created": False,
    },
  }
  _write_json(package_root / "package-manifest.json", manifest)
  return manifest


def _revalidate_preflight(
  preflight_result: AcquisitionPreflight,
  *,
  source_checker: Callable[[Path], dict[str, Any]] | None = None,
  tooling_checker: Callable[[], dict[str, Any]] | None = None,
  dependency_checker: Callable[[Path], dict[str, Any]] | None = None,
  original_package_checker: Callable[[], dict[str, str]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
  source = (source_checker or _source_provenance)(
    preflight_result.source_repo_root
  )
  if source != preflight_result.source_provenance:
    raise BookingReferenceAcquisitionError(
      "historical source identity changed after preflight"
    )
  tooling = (tooling_checker or _tooling_provenance)()
  if tooling != preflight_result.tooling_provenance:
    raise BookingReferenceAcquisitionError(
      "committed acquisition tooling changed after preflight"
    )
  dependencies = (dependency_checker or _dependency_provenance)(
    preflight_result.application_root
  )
  if dependencies != preflight_result.dependency_provenance:
    raise BookingReferenceAcquisitionError(
      "acquisition dependency identity changed after preflight"
    )
  (original_package_checker or _verify_original_v1_package)()
  return source, tooling, dependencies


def acquire(preflight_result: AcquisitionPreflight) -> dict[str, Any]:
  source, tooling, dependencies = _revalidate_preflight(preflight_result)

  recipes = acquisition_recipes()
  complete_provenance = {
    "schema_version": "booking-acquisition-complete-provenance-v2",
    "complete": True,
    "historical_application": source,
    "repository_tooling": tooling,
    "runtime_dependencies": dependencies,
  }
  with _reserved_output_package(preflight_result) as reservation:
    package_root = reservation.package_root
    payload_root = _safe_package_path(reservation, "payload")
    reference_root = _safe_package_path(reservation, "payload/references")
    _write_json(
      _safe_package_path(reservation, "payload/acquisition-recipes.json"),
      {
        "schema_version": RECIPE_SCHEMA_VERSION,
        "status": "ACQUIRED_PENDING_TECHNICAL_CHECK",
        "source_context": "historical-review-matching-context",
        "recipes": recipes,
      },
    )
    _write_json(
      _safe_package_path(reservation, "payload/source-provenance.json"),
      source,
    )
    _write_json(
      _safe_package_path(reservation, TOOLING_PROVENANCE_PACKAGE_PATH),
      complete_provenance,
    )
    driver_source = Path(__file__).resolve()
    driver_copy = _safe_package_path(reservation, DRIVER_PACKAGE_PATH)
    driver_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(driver_source, driver_copy)
    if driver_copy.read_bytes() != driver_source.read_bytes():
      raise BookingReferenceAcquisitionError(
        "packaged acquisition driver differs from maintained source"
      )
    if (package_root / "payload/booking_reference_acquisition.py").exists():
      raise BookingReferenceAcquisitionError(
        "obsolete packaged driver path must not exist"
      )

    _revalidate_preflight(preflight_result)
    reservation.verify()
    with _open_historical_booking_spa(preflight_result) as spa:
      asyncio.run(_capture(
        spa.base_url,
        reference_root,
        recipes,
        dependencies,
      ))
      for recipe in recipes:
        _augment_capture(
          reference_root / recipe["output_subdir"],
          recipe,
          preflight_result,
          complete_provenance,
          spa.base_url,
        )

    reservation.verify()
    if _source_provenance(preflight_result.source_repo_root) != source:
      raise BookingReferenceAcquisitionError(
        "historical source identity changed during acquisition"
      )
    if _tooling_provenance() != tooling:
      raise BookingReferenceAcquisitionError(
        "committed acquisition tooling changed during acquisition"
      )
    if _dependency_provenance(preflight_result.application_root) != dependencies:
      raise BookingReferenceAcquisitionError(
        "acquisition dependency identity changed during acquisition"
      )
    _verify_original_v1_package()

    result = {
      "schema_version": "booking-historical-reference-acquisition-result-v2",
      "status": "ACQUIRED_PENDING_TECHNICAL_CHECK",
      "package_root": str(package_root),
      "source_repository_commit": HISTORICAL_REPOSITORY_COMMIT,
      "source_application_subtree": HISTORICAL_BOOKING_SUBTREE,
      "reference_count": len(recipes),
      "references": [recipe["reference_id"] for recipe in recipes],
      "technical_validation_completed": False,
      "production_loader_binding_created": False,
    }
    _write_json(
      _safe_package_path(reservation, "payload/acquisition-result.json"),
      result,
    )
    reservation.verify()
    result["package_manifest"] = _seal_package(
      package_root,
      recipes=recipes,
      source_provenance=source,
      tooling_provenance=tooling,
    )
    reservation.verify()
    return result


def build_argument_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(
    description=(
      "Acquire Booking Batch C matching-context graph references from the "
      "fixed historical source revision into a new external package."
    )
  )
  parser.add_argument(
    "--source-repo-root",
    required=True,
    help="Absolute path to the exact historical Git checkout.",
  )
  parser.add_argument(
    "--output-package-root",
    required=True,
    help="Absolute path for a new, non-existing external package.",
  )
  parser.add_argument(
    "--preflight-only",
    action="store_true",
    help="Validate source, dependencies, and output safety without writing files.",
  )
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  args = build_argument_parser().parse_args(argv)
  try:
    checked = preflight(args.source_repo_root, args.output_package_root)
    if args.preflight_only:
      output: dict[str, Any] = {
        "status": "PREFLIGHT_PASS",
        "source_repo_root": str(checked.source_repo_root),
        "output_package_root": str(checked.output_package_root),
        "source_repository_commit": checked.source_provenance["repository_commit"],
        "source_application_subtree": checked.source_provenance["application_subtree"],
        "output_workspace_acl_verified": True,
        "same_user_race_protection_claimed": False,
        "files_written": False,
        "browser_launched": False,
      }
    else:
      output = acquire(checked)
  except BookingReferenceAcquisitionError as exc:
    print(f"error: {exc}", file=sys.stderr)
    return 2
  print(json.dumps(output, indent=2, ensure_ascii=False))
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
