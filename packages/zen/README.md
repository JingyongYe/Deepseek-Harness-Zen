---
description: "Zen multimodal agent tools, persistent headless browser/office/document bridges, and long-horizon state pinning."
kind: "package-group"
---

# packages/zen

English | [中文](README.zh.md)

## Summary

`packages/zen` extends DeepSeek Harness with bundled headless execution tools (`@deepseek-ai/dsh-zen-tools`) for operating web applications, Office suites, PDF forms, databases, multimedia files, and virtual X11 desktops without requiring a human GUI screen loop.

## Packages

| Package | Role | ctx key |
|---|---|---|
| [`zen-tools`](zen-tools/README.md) | Model-facing headless browser, document, visual render, fact-pinning, and clarification tools | `ctx.tools` |
