import { chat } from '@forge/llm';
import type { AskJson } from '../core/types';

/**
 * Calls a Forge LLM and forces exactly one tool call, returning the tool arguments.
 * Never logs prompt or ticket text: only model name, timing and token usage.
 */
export const askForJson: AskJson = async (model, system, user, name, schema) => {
  const started = Date.now();
  let res;
  try {
    res = await chat({
      model,
      messages: [
        { role: 'system', content: system },
        { role: 'user', content: user },
      ],
      max_completion_tokens: 1500,
      tools: [
        {
          type: 'function',
          function: { name, description: `Report the result with ${name}.`, parameters: schema as Record<string, unknown> },
        },
      ],
      tool_choice: { type: 'function', function: { name } },
    });
  } catch (err: any) {
    console.error(
      `[llm] ${model} ${name} failed after ${Date.now() - started} ms: ${err?.message ?? err}`,
      err?.context?.responseText ?? '',
    );
    throw new Error(`The model call failed (${model}). ${err?.message ?? ''}`.trim());
  }
  const usage = res.usage ?? {};
  console.log(
    `[llm] ${model} ${name} ${Date.now() - started} ms, tokens in=${usage.input_tokens ?? '?'} out=${usage.output_tokens ?? '?'}`,
  );
  const call = res.choices?.[0]?.message?.tool_calls?.[0];
  if (!call || !call.function) {
    throw new Error(`The model (${model}) returned no ${name} tool call.`);
  }
  const args: unknown = call.function.arguments;
  if (typeof args === 'string') {
    try {
      return JSON.parse(args);
    } catch {
      throw new Error(`The model (${model}) returned tool arguments that are not valid JSON.`);
    }
  }
  return args;
};
