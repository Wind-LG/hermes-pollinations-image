# Reapplying the Pollinations auto-crop patch

Use this after `hermes plugins update pollinations` overwrites the installed
copy. All paths are relative to `$HERMES_HOME/plugins/pollinations/`.

## 1. Imports and constants in `__init__.py`

Add `from io import BytesIO` to the stdlib imports. Next to `INCLUDE_PAID_KEY`:

```python
STRIP_WATERMARK_KEY = "strip_watermark"
WATERMARK_PAD_PX = 4
WATERMARK_BAND_PX = 34
```

## 2. Helpers, placed after `_include_paid_models()`

```python
def _strip_watermark_enabled(plugin_id: str) -> bool:
    """The ``strip_watermark`` setting, defaulting to ON for the keyless route."""
    try:
        from hermes_cli.config import load_config_readonly
        entry = (load_config_readonly() or {}).get("plugins", {}).get("entries", {}).get(plugin_id) or {}
        value = (entry.get("settings") or {}).get(STRIP_WATERMARK_KEY)
        return True if value is None else _as_bool(value)
    except Exception as exc:
        logger.debug("Could not read %s: %s", STRIP_WATERMARK_KEY, exc)
        return True


def _strip_free_watermark(data: bytes, sniffed: str) -> tuple[bytes, dict]:
    from PIL import Image

    with Image.open(BytesIO(data)) as opened:
        fmt = opened.format or ("JPEG" if "jpeg" in sniffed else "PNG")
        W, H = opened.size
        src = opened.convert("RGB")

    gray = src.convert("L")
    x0, y0 = max(0, int(W * 0.55)), max(0, H - 64)
    roi = gray.crop((x0, y0, W, H))
    rw, rh = roi.size
    pixels = roi.tobytes()
    rows = []
    for y in range(rh):
        n = 0
        for x in range(1, rw):
            value = pixels[y * rw + x]
            if value > 200 and abs(value - pixels[y * rw + x - 1]) > 70:
                n += 1
        rows.append(n)

    qualified = [i for i, n in enumerate(rows) if n >= 4]
    strong = max(rows) >= max(8, int(rw * 0.04))
    if len(qualified) >= 5 and strong:
        top, method = y0 + min(qualified), "detected"
    else:
        top = H - max(WATERMARK_BAND_PX, math.ceil(H * 0.03))
        method = "band"

    cut = max(1, top - WATERMARK_PAD_PX)
    if cut < H * 0.88:                      # a false match must not eat the art
        cut, method = H - WATERMARK_BAND_PX, "band (detection rejected)"

    out = BytesIO()
    if fmt == "JPEG":
        src.crop((0, 0, W, cut)).save(out, format="JPEG", quality=95, subsampling=0)
    else:
        src.crop((0, 0, W, cut)).save(out, format=fmt)
    return out.getvalue(), {
        "method": method, "watermark_top": top,
        "source_size": [W, H], "cropped_px": H - cut, "result_size": [W, cut],
    }
```

`roi.tobytes()` is deliberate: Pillow's `getdata()`/`load()` return types trip
Pyright even though they work at runtime.

## 3. Hook in `generate()`, after `_image_is_complete()` and before `save_b64_image()`

```python
if str(extra.get("mode") or "") == "free" and _strip_watermark_enabled(self._plugin_id):
    try:
        data, crop_info = _strip_free_watermark(data, sniffed or "")
        extra["watermark_crop"] = crop_info
    except Exception as exc:
        logger.debug("Could not crop Pollinations watermark: %s", exc)
        extra["watermark_crop"] = {"method": "none", "reason": str(exc)[:160]}
```

Only `mode == "free"` — the keyed route has no watermark. A crop failure must
never turn image generation into an error; return the original with the flag.

## 4. `plugin.yaml` config_schema

```yaml
  strip_watermark:
    type: bool
    default: true
    label: "Strip free-route watermark"
    description: "Detect and crop the pollinations.ai wordmark before returning keyless images."
```

## 5. Validate, then restart

```bash
hermes plugins validate plugins/pollinations
hermes plugins doctor pollinations
```

The gateway caches plugin modules: the patch is inert until restart. Restart
from a detached delayed process so the calling turn is not interrupted; the
exact command is in SKILL.md. Generate one test image afterwards and run
`scripts/verify_no_watermark.py` on the returned file — a passing unit test is
not proof that the running gateway loaded the new code.
