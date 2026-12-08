"""Conservative presentation of coordinates already present in saved evidence."""
from __future__ import annotations

import math
from html.parser import HTMLParser

DOM_FIELDS = {
  "autocomplete-purpose-mismatch": ("autocomplete",),
  "language-of-parts-mismatch": ("lang",),
  "aria-state-mismatch": ("aria-pressed", "aria-expanded", "aria-selected", "aria-checked",
                         "aria-current", "aria-disabled", "aria-hidden", "aria-invalid",
                         "aria-valuenow", "aria-valuetext"),
}


def recorded_dom_attributes(html, locators, fields):
  """Read only attributes on uniquely matched captured IDs; never execute HTML."""
  matches = {locator: [] for locator in locators}

  class CapturedHTML(HTMLParser):
    def handle_starttag(self, tag, attributes):
      attrs = dict(attributes)
      for locator in {attrs.get("id"), attrs.get("data-testid")} & matches.keys():
        matches[locator].append(attrs)

  CapturedHTML().feed(html)
  return [{"locator": locator, "attributes": {field: rows[0][field] for field in fields if field in rows[0]}}
          for locator, rows in sorted(matches.items()) if len(rows) == 1]


def _numeric(value):
  return type(value) in (int, float) and math.isfinite(value)


def highlight_box(context, locators, dimensions):
  """Return an image-pixel box only when the capture transform is evidenced."""
  try:
    coordinates = context["extraction_metadata"]["coordinate_space"]
    if coordinates.get("schema_version") != "coordinate_space_v1" or coordinates.get("warnings"):
      return None
    if coordinates["bounding_boxes"]["units"] != "css_pixels" or coordinates["bounding_boxes"]["origin"] != "viewport":
      return None
    shot, evidence = coordinates["screenshot_capture"], coordinates["evidence_capture"]
    image = coordinates["screenshot"]["image"]
    width, height = dimensions
    if (image["width"], image["height"]) != dimensions:
      return None
    if shot["viewport"] != evidence["viewport"] or shot["scroll_offset"] != evidence["scroll_offset"]:
      return None
    mode = coordinates["screenshot"]["mode"]
    if mode == "full_page":
      shot_width, shot_height = (shot["document"][key] for key in ("scroll_width", "scroll_height"))
      offset_x, offset_y = (evidence["scroll_offset"][key] for key in ("x", "y"))
    elif mode == "viewport":
      shot_width, shot_height = (shot["viewport"][key] for key in ("width", "height"))
      offset_x = offset_y = 0
    else:
      return None
    if not all(_numeric(v) for v in (shot_width, shot_height, offset_x, offset_y)):
      return None
    if min(shot_width, shot_height, width, height) <= 0:
      return None
    sx, sy = width / shot_width, height / shot_height
    if abs(sx - sy) > .01:
      return None
  except (KeyError, TypeError):
    return None

  matches = {}
  for key in ("referenced_elements", "images", "videos", "links", "buttons", "forms", "form_controls",
              "headings", "landmarks", "tables", "language_samples", "visual_cues", "focusables"):
    for row in context.get(key, []):
      names = (row.get(k) for k in ("data_testid", "id", "selector", "dom_path", "xpath", "element_id"))
      if not row.get("visible") or not any(name in locators for name in names):
        continue
      box = row.get("bounding_box") or {}
      x, y, w, h = (box.get(k) for k in ("x", "y", "width", "height"))
      if not all(_numeric(v) for v in (x, y, w, h)):
        continue
      x, y, w, h = (x + offset_x) * sx, (y + offset_y) * sy, w * sx, h * sy
      if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
        continue
      key = (x, y, w, h)
      matches[key] = row.get("accessible_name") or row.get("text") or ", ".join(sorted(locators))
  if len(matches) != 1:
    return None
  (x, y, w, h), label = next(iter(matches.items()))
  return {"x": x, "y": y, "width": w, "height": h, "image_width": width, "image_height": height,
          "label": label}
