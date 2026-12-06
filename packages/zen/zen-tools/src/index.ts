/**
 * Cordis plugin registering bundled headless computer-use, browser, document,
 * visual rendering, and long-horizon fact-pinning tools for Deepseek-Harness-Zen.
 * @module @deepseek-ai/dsh-zen-tools
 */

import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import type { Context } from '@deepseek-ai/cordis'
import z from '@deepseek-ai/schemastery'
import { defineTool } from '@deepseek-ai/dsh-tools'

const execFileAsync = promisify(execFile)

export const name = 'zen-tools'
export const inject = ['tools']

export interface Config {
  zenCtlBinary?: string
  defaultTimeoutMs?: number
}

export const Config: z<Config> = z.object({
  zenCtlBinary: z.string().default('/usr/local/bin/zen-ctl'),
  defaultTimeoutMs: z.number().default(60_000),
})

async function invokeZenCtl(
  bin: string,
  args: string[],
  timeoutMs: number,
): Promise<string> {
  try {
    const { stdout, stderr } = await execFileAsync(bin, args, {
      timeout: timeoutMs,
      maxBuffer: 16 * 1024 * 1024,
      env: {
        ...process.env,
        DISPLAY: process.env.DISPLAY ?? ':99',
        PYTHONUNBUFFERED: '1',
      },
    })
    const combined = [stdout, stderr].filter(Boolean).join('\n').trim()
    return combined || '(ok)'
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err)
    return `zen-ctl error: ${msg}`
  }
}

export async function apply(ctx: Context, config: Config): Promise<void> {
  const bin = config.zenCtlBinary ?? '/usr/local/bin/zen-ctl'
  const timeoutMs = config.defaultTimeoutMs ?? 60_000

  ctx.tools.register(
    defineTool({
      name: 'zen_ctl',
      description:
        'Invoke the bundled Zen headless environment controller (`zen-ctl`) for persistent Chromium (`obs web://active`, `mut web://active`), structured Office/PDF/PIM/SQLite/archive inspection & mutation, workspace snapshots (`tx`), and headless VS Code.',
      parameters: {
        type: 'object',
        properties: {
          command: {
            type: 'string',
            description:
              'Subcommand and arguments passed to `zen-ctl` (e.g. `obs web://active` or `mut web://active \'{"action":"click","ref":"el:3"}\'`).',
          },
        },
        required: ['command'],
        additionalProperties: false,
      },
      async execute(input: { command: string }) {
        return invokeZenCtl(bin, ['shell-line', input.command], timeoutMs)
      },
    }),
  )

  ctx.tools.register(
    defineTool({
      name: 'zen_pin_fact',
      description:
        'Persist a key constraint, reconciled entity value, or checklist note into `~/.cache/zen/pinned_facts.json` so it remains pinned across long-horizon context compaction.',
      parameters: {
        type: 'object',
        properties: {
          key: { type: 'string', description: 'Short identifier for the fact or constraint.' },
          value: { type: 'string', description: 'Exact verified value, path, or constraint rule.' },
        },
        required: ['key', 'value'],
        additionalProperties: false,
      },
      async execute(input: { key: string; value: string }) {
        return invokeZenCtl(bin, ['pin-fact', input.key, input.value], 10_000)
      },
    }),
  )

  ctx.tools.register(
    defineTool({
      name: 'zen_ask_user',
      description:
        'Send a concise clarification question to the attached interactive user channel when task requirements genuinely omit user-specific preferences.',
      parameters: {
        type: 'object',
        properties: {
          question: { type: 'string', description: 'Concise clarification question.' },
        },
        required: ['question'],
        additionalProperties: false,
      },
      async execute(input: { question: string }) {
        return invokeZenCtl(bin, ['user-ask', input.question], 120_000)
      },
    }),
  )
}
