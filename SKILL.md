---
name: pollinations-image
description: Use when generating images with Pollinations (free, no key) or removing its watermark by cropping.
---

# Pollinations images: generate free, crop the watermark

Pollinations is the keyless image backend: no account, no key, and the price is a
burned-in `⬢ pollinations.ai` wordmark plus a per-IP throttle.

**Standing deliverable:** whenever an image came from the keyless route, run the
crop tool on it before showing it, and say in the reply that the watermark was
cropped. Never answer "this one can't be de-watermarked" — the band is a fixed
pixel size and cropping removes it.

## Two routes

| route | host | key | watermark | notes |
|---|---|---|---|---|
| classic free | `https://image.pollinations.ai/prompt/<urlencoded prompt>?model=&width=&height=&seed=` | none | yes | what you get with no `POLLINATIONS_API_KEY` |
| enter (paid/credit) | `https://gen.pollinations.ai/image/<prompt>` | `POLLINATIONS_API_KEY` | **no** | free account credits exist at https://enter.pollinations.ai/keys — a key is the clean way to kill the watermark |

Raw call (nothing else installed):

```bash
curl -L -o out.jpg "https://image.pollinations.ai/prompt/a%20red%20fox?width=768&height=768&model=turbo&seed=42"
curl -s https://image.pollinations.ai/models     # what the free route advertises right now
```

## Hermes plugin `pollinations`

Catalog id `pollinations` (community/tools, kind `backend`), installed under
`$HERMES_HOME/plugins/pollinations`, registers image_gen provider `pollinations`.
It is enabled in `plugins.enabled`; select it with:

```bash
hermes config set image_gen.provider pollinations      # back to agnes: hermes config set image_gen.provider agnes
```

`image_generate` has no provider argument — the config line is the only lever.
The plugin's `SIZES` table asks for 1024x1024 / 1280x768 / 768x1280; the free
route frequently answers those with HTTP 402 under load and then serves them
fine a minute later.

### Auto-crop patch applied locally

The installed copy at `$HERMES_HOME/plugins/pollinations/__init__.py` was patched
on top of catalog v1.4.4 (plugin.yaml bumped with a `strip_watermark` setting,
default **true**). In `generate()`, right after the response is validated and
**before** `save_b64_image`, keyless (`extra["mode"] == "free"`) images go through
`_strip_free_watermark()`: it finds the wordmark with Pillow-only bright/dark
edge analysis in the bottom-right 64px, crops 4px above it, and stores the
measurements in `extra["watermark_crop"]`. A measured 34px bottom band is the
fallback; crops over 12% of the height are rejected. The returned file is the
clean one — no watermarked original ever reaches the user. Paid/keyed route is
untouched. Offline-tested on 512², 768², 886×665 outputs; `plugins validate`
and `plugins doctor` pass.

A catalog `hermes plugins update pollinations` will overwrite this patch —
reapply it from `references/plugin-autocrop-patch.md`, or get a key so the
watermark never exists.

**The gateway caches plugin modules.** Editing the file changes nothing until
gateway restart. On Windows restart from a detached delayed process (a direct
`gateway restart` from inside a live turn interrupts it):

```powershell
Start-Sleep -Seconds 12
& "<hermes python>" -m hermes_cli.main --profile default gateway restart --detach -y
```

Launch that .ps1 with `Win32_Process.Create` so it survives the calling shell.

### Known plugin bug (do not misdiagnose it as a dead network)

A 402 from the classic route carries an **image/jpeg body**, and the plugin's
error path tries to read that body through a 64KB ceiling → `ValueError` →
surfaced as the misleading `"could not be completed (api_error)"`. The real
message is "free classic route is throttled per IP". Verify upstream directly
before blaming the route:

```bash
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" \
  "https://image.pollinations.ai/prompt/a%20cat?model=sana&width=1024&height=1024&seed=1"
```

402 = wait and retry (a minute is usually enough); 200 = the route is fine and
the failure was the plugin's error handling.

Also: requested sizes are not honoured exactly — 1024x1024 came back as 768x768,
1024x768 as 886x665. Read the real size off the file, never assume.

## Removing the watermark: crop the band

Measured on 512x512, 768x768 and 886x665 outputs: the glyphs sit ~3px from the
right edge and their **top edge is 26-31px above the bottom edge at every
size** — the overlay is a fixed pixel size, so it does not scale with the image.

`scripts/dewatermark.py` needs `pillow` + `numpy`. The bundled Hermes interpreter
ships with neither, and plain PyPI can stall past a three-minute timeout on this
network — install from the mirror:

```bash
python3 -m pip install -q -i https://pypi.tuna.tsinghua.edu.cn/simple pillow numpy
```

Only the crop tool needs them; `image_generate` itself does not.

```bash
python3 scripts/dewatermark.py IN.jpg [-o OUT.jpg] [--keep-size] [--dry-run]
python3 scripts/dewatermark.py *.jpg --suffix _clean     # batch
python3 scripts/dewatermark.py IN.jpg --pixels 768        # manual: keep top 768px
```

How it decides, in order:

1. `--pixels` / `--percent` given → obey them.
2. multi-scale NCC of `assets/watermark_template.png` over the bottom-right
   46x380px band; if the score is ≥ 0.75 the cut goes exactly at the detected
   glyph top (`--pad`, default 4px above it).
3. otherwise the deterministic band: crop `max(34, 3% of height)` px off the
   bottom.

The template was cut from a 512x512 render, and the server draws the artwork
slightly differently per size — a 768 render only scores ~0.3-0.6 against it.
That is expected; path 3 is the workhorse and path 2 only tightens the crop by a
few pixels. Both land within 4px of each other in practice.

Guard: it refuses to drop more than 15% of the height unless `--force`, so a
false match cannot eat the picture.

Confirm the result before claiming success. Prefer `vision_analyze` on the
output, asking about the bottom-right corner. When visual inspection is not
available, run `scripts/verify_no_watermark.py IMG...` — a deterministic probe
that counts white-on-dark glyph edges in the bottom 20 rows of the right 45%.
Zero transitions means the band is gone. Never infer "watermark gone" from the
cropper's exit code alone.

## Verifying a fresh install

```bash
hermes config get image_gen.provider
python3 -c "from PIL import Image; print(Image.open('out.jpg').size)"
```

A generated file lands in `$HERMES_HOME/cache/generated/images/pollinations_<ts>_<hash>.jpg`.
