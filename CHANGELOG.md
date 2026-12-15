# Changelog

## 0.4.0 · Unreleased

- Added optional flat-floor projection for stills or aligned PNG sequences.
- Floor shadows keep their contact row as the light turns, with independent
  length keyframes, opacity and blur, plus a synthetic example.

## 0.3.0 · 2026-12-15

- Render moving light to transparent PNG frames from a still or aligned PNG sequence.
- Add optional, manually masked cast shadows and a same-alpha neutral base for still character art.
- Export a matte-backed H.264 preview with optional FFmpeg.

## 0.2.0 · 2026-12-14

- Added JPEG output for the CLI composite, including WebP input with silhouette bands.

## 0.1.0 · 2026-12-14

This repository changed scope from a browser-based reference sheet organizer
to Silhouette Light Engine, a Python image compositor. The engine starts its
own version history here. The previous browser app and ZIP export remain
available in the [Character Sheet Kit archive](https://github.com/sena90s/character-sheet-kit/tree/01b74b9bf5a42cd92613793a4b7947d80fc0eaa0).

- Added directional light and shadow bands, variable outlines and optional floor shadows.
- Added CLI and Python interfaces, JSON presets and optional rembg segmentation.
- Protected CLI output paths against accidental overwrites.
- Added a reproducible geometric example and core tests for GitHub Actions.
